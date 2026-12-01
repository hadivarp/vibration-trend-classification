"""Separating duty-cycle floor readings and isolated sensor glitches.

A vibration channel on an idle machine logs a low noise floor that is a
different physical regime from the running machine, so those readings are not
part of the baseline and must not be averaged into it.  The brief also asks for
isolated glitches to be ignored while still being counted as readings.
"""

import math
from bisect import bisect_right

from robust import median

__all__ = ["Series", "prepare"]

#: Smallest log-gap between the floor mode and the active mode that counts.
FLOOR_GAP_MIN = 0.35
#: Level ratios the two modes must stand apart by, depending on how they are
#: laid out in time.  Interleaved modes are a duty cycle and need little; one
#: block of low readings inside a running series needs more; a plain
#: before/after split needs most of all, because that is also what a baseline
#: step looks like, and a step is a change rather than an idle period.
FLOOR_RATIO_INTERLEAVED = 2.5
FLOOR_RATIO_BLOCK = 4.0
FLOOR_RATIO_SPLIT = 8.0
#: ...unless the active side is too short or too sparse to be a confirmable
#: step anyway (the brief's confirmation counts), in which case a plain split
#: is read as a machine starting up or shutting down rather than as a shift.
FLOOR_SPLIT_MIN_DAYS = 14.0
FLOOR_SPLIT_MIN_READINGS = 15
FLOOR_RATIO_SPLIT_SHORT = 3.0
#: A plain before/after split also needs the gap itself to be wide, not just
#: the two medians to be far apart.  A steeply climbing series has a sparse
#: upper tail, so its widest gap can fall anywhere with the medians either
#: side far apart; a machine coming out of idle jumps across a real gap.
FLOOR_GAP_SPLIT = 1.0
#: An isolated reading this far (in log units) either side of both of its
#: neighbours is a glitch, not a real excursion.
GLITCH_ABS = 0.45
GLITCH_REL = 3.0
#: A lone reading that drops to the floor while the machine is plainly running
#: is a glitch, and the brief counts glitches during active periods as
#: readings.  Only where such drops are rare, though: where most of the record
#: is below the floor the machine is duty cycling, and those are idle readings.
LOW_GLITCH_SHARE = 0.15


class Series:
    """A parsed series with its active / clean subsets already indexed."""

    __slots__ = ("t", "v", "y", "n", "floor", "active", "at", "ay",
                 "glitch", "ct", "cy", "ci")

    def __init__(self, t, v, y, floor, active, glitch):
        self.t = t
        self.v = v
        self.y = y
        self.n = len(t)
        self.floor = floor
        self.active = active                       # indices into t of active readings
        self.at = [t[i] for i in active]           # active timestamps (glitches kept)
        self.ay = [y[i] for i in active]
        self.glitch = glitch                       # parallel to `active`
        keep = [k for k in range(len(active)) if not glitch[k]]
        self.ci = keep                             # positions within `active`
        self.ct = [self.at[k] for k in keep]       # clean active timestamps
        self.cy = [self.ay[k] for k in keep]


def _runs(flags):
    """[(value, start, stop)] for each maximal run of equal flags."""
    out = []
    start = 0
    for i in range(1, len(flags) + 1):
        if i == len(flags) or flags[i] != flags[start]:
            out.append((flags[start], start, i))
            start = i
    return out


def floor_threshold(t, v):
    """Geometric cut between an inactive floor mode and the active mode.

    Returns 0.0 when the series shows no separate floor.  The cut is the widest
    gap between consecutive log-values; it is only accepted when the two sides
    look like different operating regimes rather than the two sides of a
    baseline step or a single large excursion.
    """
    n = len(v)
    if n < 6:
        return 0.0
    s = sorted(v)
    best_gap = 0.0
    best_i = -1
    prev = math.log(s[0])
    for i in range(n - 1):
        cur = math.log(s[i + 1])
        gap = cur - prev
        prev = cur
        if gap > best_gap:
            best_gap = gap
            best_i = i
    if best_i < 0 or best_gap < FLOOR_GAP_MIN:
        return 0.0
    n_low = best_i + 1
    if n_low < 2 or n - n_low < 4:
        return 0.0
    thr = math.sqrt(s[best_i] * s[best_i + 1])
    lo = median(s[:n_low])
    hi = median(s[n_low:])
    ratio = hi / lo if lo > 0 else float("inf")

    runs = _runs([x <= thr for x in v])
    if len(runs) >= 4:
        return thr if ratio >= FLOOR_RATIO_INTERLEAVED else 0.0
    if len(runs) == 3:
        # a lone block of high readings inside a low series is an excursion,
        # not the machine running; only a low block in between is idle time.
        if runs[1][0] is False:
            return 0.0
        return thr if ratio >= FLOOR_RATIO_BLOCK else 0.0
    if len(runs) == 2:
        act = runs[0] if runs[0][0] is False else runs[1]
        a, b = act[1], act[2]
        if best_gap < FLOOR_GAP_SPLIT:
            return 0.0
        short = ((t[b - 1] - t[a]) < FLOOR_SPLIT_MIN_DAYS
                 or (b - a) < FLOOR_SPLIT_MIN_READINGS)
        if ratio >= FLOOR_RATIO_SPLIT:
            return thr
        if short and ratio >= FLOOR_RATIO_SPLIT_SHORT:
            return thr
    return 0.0


def mark_glitches(ay):
    """Flag readings that jump away from both neighbours and straight back."""
    m = len(ay)
    flags = [False] * m
    if m < 7:
        return flags
    steps = [abs(ay[i + 1] - ay[i]) for i in range(m - 1)]
    scale = median(steps)
    tol = max(GLITCH_REL * scale, GLITCH_ABS)
    for i in range(1, m - 1):
        a = ay[i] - ay[i - 1]
        b = ay[i] - ay[i + 1]
        if abs(a) > tol and abs(b) > tol and (a > 0) == (b > 0):
            flags[i] = True
    return flags


def prepare(t, v):
    """Split a raw series into active readings and glitch-free active readings."""
    y = [math.log(x) if x > 0 else -40.0 for x in v]
    floor = floor_threshold(t, v)
    active = [i for i in range(len(t)) if v[i] > floor]
    if len(active) < 3:                 # a floor cut that leaves nothing is no cut
        floor = 0.0
        active = list(range(len(t)))
    if floor > 0.0:
        low = [i for i in range(len(t)) if v[i] <= floor]
        if len(low) <= LOW_GLITCH_SHARE * len(t):
            lone = {i for i in low
                    if (i - 1) not in low and (i + 1) not in low
                    and 0 < i < len(t) - 1}
            if lone:
                active = sorted(set(active) | lone)
    ay = [y[i] for i in active]
    glitch = mark_glitches(ay)
    if floor > 0.0:                      # a floor reading is never a level
        for k, i in enumerate(active):
            if v[i] <= floor:
                glitch[k] = True
    return Series(t, v, y, floor, active, glitch)
