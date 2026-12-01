"""Change-point search over the glitch-free active readings.

Everything here works on z = log(amplitude): vibration noise is multiplicative,
so a 10% wobble costs the same in log units whether the machine sits at 0.3 or
at 30, and a baseline shift is a level shift rather than a scale-dependent one.

Three structures are searched, each by a scan with O(1) segment costs:

  step      a level, then another level
  ramp      a level, then a straight line (an onset that keeps climbing)
  rampstep  a level, a straight line, then a level (a finite ramp onto a plateau)
  pulse     a level, a different level, then back (an excursion that recovers)

The scans only *locate* candidate onsets.  Which label the series gets is
decided from the baseline levels themselves in `classification`, because the
brief draws its lines on the size and persistence of a shift, not on how well a
model happens to fit noise that is autocorrelated anyway.
"""

from robust import Prefix

__all__ = ["Fits", "search"]

#: Fewest clean readings a fitted segment may hold.
MIN_SEG = 3
#: Most candidate break positions scanned per axis before local refinement.
GRID = 420
#: ... and for the two-dimensional scans, where the cost is the square of it.
GRID2 = 190


def _candidates(lo, hi, grid=GRID):
    """Break positions in [lo, hi), thinned to at most `grid` of them."""
    span = hi - lo
    if span <= 0:
        return []
    if span <= grid:
        return list(range(lo, hi))
    step = span / grid
    out = []
    last = -1
    for g in range(grid):
        i = lo + int(g * step)
        if i != last:
            out.append(i)
            last = i
    return out


class Fits:
    """The best break positions found for each structure, with their costs."""

    __slots__ = ("m", "rss0", "step_k", "step_rss", "ramp_k", "ramp_rss",
                 "ramp_slope", "rs_k1", "rs_k2", "rs_rss", "pulse_k1",
                 "pulse_k2", "pulse_rss")

    def __init__(self, m, rss0):
        self.m = m
        self.rss0 = rss0
        self.step_k = self.ramp_k = self.rs_k1 = self.rs_k2 = -1
        self.pulse_k1 = self.pulse_k2 = -1
        self.step_rss = self.ramp_rss = self.rs_rss = self.pulse_rss = rss0
        self.ramp_slope = 0.0


def _scan1(lo, hi, cost):
    """Lowest-cost break in [lo, hi): a thinned sweep, then a local sweep.

    The thinned pass keeps the work linear in GRID rather than in the number
    of readings, and the local pass puts the break back on the exact reading,
    which the two-level split needs because the levels either side are read
    straight off it.
    """
    if hi <= lo:
        return -1, float("inf")
    best_rss = float("inf")
    best_k = -1
    cands = _candidates(lo, hi)
    for k in cands:
        rss = cost(k)
        if rss < best_rss:
            best_rss = rss
            best_k = k
    if best_k < 0:
        return -1, float("inf")
    stride = max(1, (hi - lo) // GRID + 1)
    for k in range(max(lo, best_k - stride), min(hi, best_k + stride + 1)):
        rss = cost(k)
        if rss < best_rss:
            best_rss = rss
            best_k = k
    return best_k, best_rss


def _best_step(P, m):
    return _scan1(MIN_SEG, m - MIN_SEG + 1,
                  lambda k: P.sse(0, k) + P.sse(k, m))


def _best_ramp(P, m):
    k, rss = _scan1(MIN_SEG, m - MIN_SEG - 1,
                    lambda k: P.sse(0, k) + P.fit_line(k, m)[1])
    slope = P.fit_line(k, m)[0] if k >= 0 else 0.0
    return k, rss, slope


def _best_rampstep(P, m):
    """A level, a straight ramp, then a level.  Grid search, then refine."""
    if m < 3 * MIN_SEG + 2:
        return -1, -1, float("inf")
    lo1, hi1 = MIN_SEG, m - 2 * MIN_SEG
    c1 = _candidates(lo1, hi1, GRID2)
    best = (float("inf"), -1, -1)
    pre = [P.sse(0, k) for k in c1]
    for a, k1 in enumerate(c1):
        base = pre[a]
        if base >= best[0]:
            continue
        for k2 in _candidates(k1 + 2, m - MIN_SEG + 1, GRID2):
            rss = base + P.fit_line(k1, k2)[1] + P.sse(k2, m)
            if rss < best[0]:
                best = (rss, k1, k2)
    rss, k1, k2 = best
    if k1 < 0:
        return -1, -1, float("inf")
    for a in range(max(lo1, k1 - 6), min(hi1, k1 + 7)):
        base = P.sse(0, a)
        for b in range(max(a + 2, k2 - 6), min(m - MIN_SEG + 1, k2 + 7)):
            r = base + P.fit_line(a, b)[1] + P.sse(b, m)
            if r < rss:
                rss, k1, k2 = r, a, b
    return k1, k2, rss


def _best_pulse(P, m):
    """A level, a raised excursion, then the same level again.

    Only upward excursions are searched.  All five labels describe the baseline
    going up or staying put, so a dip is never the answer, and leaving dips in
    the search lets a quiet stretch out-fit the elevation that matters.
    """
    if m < 3 * MIN_SEG:
        return -1, -1, float("inf")
    lo1, hi1 = MIN_SEG, m - 2 * MIN_SEG + 1
    best = (float("inf"), -1, -1)

    def scan(c1, c2_of):
        nonlocal best
        for k1 in c1:
            for k2 in c2_of(k1):
                if P.mean(k1, k2) <= P.mean2(0, k1, k2, m):
                    continue
                rss = P.sse_pair(0, k1, k2, m) + P.sse(k1, k2)
                if rss < best[0]:
                    best = (rss, k1, k2)

    scan(_candidates(lo1, hi1, GRID2),
         lambda k1: _candidates(k1 + MIN_SEG, m - MIN_SEG + 1, GRID2))
    rss, k1, k2 = best
    if k1 < 0:
        return -1, -1, float("inf")
    scan(range(max(lo1, k1 - 6), min(hi1, k1 + 7)),
         lambda a: range(max(a + MIN_SEG, k2 - 6), min(m - MIN_SEG + 1, k2 + 7)))
    return best[1], best[2], best[0]


def search(ct, cy):
    """Run every structure search over the clean active series."""
    m = len(cy)
    P = Prefix(ct, cy)
    fits = Fits(m, P.sse(0, m))
    if m < 2 * MIN_SEG + 1:
        return P, fits
    fits.step_k, fits.step_rss = _best_step(P, m)
    if m >= 2 * MIN_SEG + 3:
        fits.ramp_k, fits.ramp_rss, fits.ramp_slope = _best_ramp(P, m)
    fits.rs_k1, fits.rs_k2, fits.rs_rss = _best_rampstep(P, m)
    fits.pulse_k1, fits.pulse_k2, fits.pulse_rss = _best_pulse(P, m)
    return P, fits
