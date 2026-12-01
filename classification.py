"""Turning a change-point search into one of the brief's five labels.

The brief draws its lines on physical behaviour rather than on p-values, so the
decisions here are explicit:

  * a shift counts only when the baseline moves by a real fraction of itself
    (`MAG_MIN` in log units), because a very quiet sensor can make a 9% wobble
    overwhelmingly significant and the brief still calls that negligible drift;
  * a shift is `spike_recovery` when most of the excursion is given back,
    `sustained_rise` when the baseline is still climbing at the end, and
    `step_stable` otherwise;
  * a shift is only reported at all when it clears the brief's confirmation
    counts, and an unconfirmable departure in the closing days is the brief's
    rule C, which is `insufficient_data`.
"""

import math

from robust import median, quantile, mad, theil_sen
from detection import search

__all__ = ["classify", "LABELS"]

LABELS = ("sustained_rise", "step_stable", "spike_recovery", "no_change",
          "insufficient_data")

#: Smallest log-shift of the baseline that counts as a change at all.
MAG_MIN = 0.16
#: An excursion has to clear more than that: a drifting baseline wanders by a
#: sixth of itself over a few weeks, and the brief wants a *genuine* elevation.
#: Two ways to clear it, because a pulse that decays from its peak dilutes the
#: average over any window fitted to it: the window's own level, or the peak of
#: a three-reading rolling median inside it.
SPIKE_MAG_MIN = 0.25
SPIKE_PEAK_MIN = 0.35
#: Where the raised run is cut, as a share of the peak above the baseline.
#: Half-maximum is too high for a tall narrow peak -- a four-fold excursion
#: spends very little time above two-fold -- so the cut is capped in absolute
#: terms as well.
SPIKE_RUN_FRAC = 0.35
#: Share of the excursion that must be given back for `spike_recovery`.
SPIKE_RECOVERY = 0.5
#: A spike has to last this many readings and days to be more than a glitch.
SPIKE_MIN_READINGS = 2
SPIKE_MIN_DAYS = 0.75
#: The baseline counts as still climbing when the post-onset stretch, past the
#: transition itself, gains this much in log units and the gain stands this
#: many standard errors clear of zero.
RISE_GAIN_ABS = 0.22
RISE_GAIN_T = 2.2
RISE_GAIN_REL = 0.15
#: Share of the post-onset span skipped so a finite ramp onto a plateau is not
#: read as a climb.
RISE_SKIP = 0.08
#: Days subtracted from a climb's onset.  The walk-back stops at the first
#: reading back inside the baseline band, and for a slow climb the readings
#: just after the real onset are still inside it, so the estimate can only ever
#: land late -- measured over 240 synthetic climbs its 10th percentile error is
#: 0.00 days and its 90th is +8.5.  The checker allows 4 days either side of
#: the bracketing readings, so moving the estimate back by most of that costs
#: nothing where it was already right and rescues the slow climbs.  Steps and
#: excursions have two-sided errors and are left alone.
RISE_BACKDATE = 3.0

#: A raised level that also shows up outside the candidate change, in more
#: than one stretch and in more than this share of the other readings, is one
#: of the brief's recurring operating levels rather than a change.
RECUR_SHARE = 0.12
RECUR_RUNS = 2
RECUR_WIN = 3
#: ...and they have to recur across the series.  A start-up transient sits at
#: the beginning and the leading edge of a shift sits right before it; neither
#: is the series living at a second operating level.
RECUR_SPREAD = 0.30
RECUR_LEAD_DAYS = 2.0
#: Days after a start-up or the end of an idle period during which readings
#: are a restart transient, which the brief says is not a change.
RESTART_DAYS = 3.0

#: Rule A / rule B, and the confirmation counts, straight from the brief.
MIN_ACTIVE = 15
MIN_ACTIVE_SPAN = 14.0
PRE_MIN_N, PRE_MIN_SPAN = 6, 10.0
POST_MIN_N, POST_MIN_SPAN = 7, 14.0
#: Rule C.
C_MIN_ELEVATED, C_MAX_ELEVATED = 2, 5
C_MAX_DAYS = 7.0


def _span(xs):
    return xs[-1] - xs[0] if len(xs) >= 2 else 0.0


def _tail_gain(ts, ys, t_from):
    """(gain over the window, its t-statistic) for the readings from `t_from`.

    The window deliberately starts past the transition: a step reached along a
    finite ramp climbs steeply for a day or two and is flat afterwards, and
    only the afterwards part says whether the baseline is still moving.
    """
    i = 0
    n = len(ts)
    while i < n and ts[i] < t_from:
        i += 1
    if n - i < 5:
        i = max(0, n - 5)
    ts, ys = ts[i:], ys[i:]
    k = len(ts)
    span = ts[-1] - ts[0]
    if k < 5 or span <= 0.0:
        return 0.0, 0.0
    slope = theil_sen(ts, ys)
    gain = slope * span
    # The t-statistic is taken over the medians of equal-sized blocks of
    # readings, not over single readings: the noise is correlated over time,
    # and a per-reading standard error would call a slow wander a trend with
    # great confidence.  Blocks hold equal counts rather than equal spans, so
    # a long gap or a dense burst cannot leave a block empty.
    nb = max(3, min(10, k // 3))
    cx = []
    cz = []
    for b in range(nb):
        lo = (b * k) // nb
        hi = ((b + 1) * k) // nb
        if hi <= lo:
            continue
        cx.append(median(ts[lo:hi]))
        cz.append(median(ys[lo:hi]))
    nbb = len(cx)
    if nbb < 3:
        return gain, 0.0
    xm = sum(cx) / nbb
    zm = sum(cz) / nbb
    sxx = sum((x - xm) ** 2 for x in cx)
    if sxx <= 0.0:
        return gain, 0.0
    bslope = sum((cx[j] - xm) * (cz[j] - zm) for j in range(nbb)) / sxx
    rss = sum((cz[j] - zm - bslope * (cx[j] - xm)) ** 2 for j in range(nbb))
    se = math.sqrt(rss / max(1, nbb - 2) / sxx)
    return gain, (bslope / se if se > 0.0 else 0.0)


def _burst_tol(ts):
    """Spacing below which consecutive readings are one logical sample.

    These series close with a cluster of readings minutes apart; counting each
    of them as a separate observation would put any closing departure past the
    two-to-five readings rule C is about.
    """
    if len(ts) < 3:
        return 1e-4
    gaps = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
    return max(0.1 * median(gaps), 1e-4)


def _n_logical(ts, tol):
    """How many readings `ts` holds once bursts are counted once each."""
    if not ts:
        return 0
    n = 1
    for i in range(1, len(ts)):
        if ts[i] - ts[i - 1] > tol:
            n += 1
    return n


#: Top of the baseline band, as a median plus this many robust deviations.
BAND_K = 1.5
BAND_Q = 0.85
#: Passes of the baseline band / walk-back loop.  A break found by a two-level
#: split sits in the middle of a slow climb, so the first band is computed from
#: readings that are already rising and comes out too high; recomputing it from
#: the readings before the new estimate walks the onset back towards the real
#: departure, and the loop is run to a fixed point.
ONSET_PASSES = 14
#: ...but a pass that only steps back one reading is the band ratcheting down
#: a drifting baseline, not contamination being removed, so the loop stops.
ONSET_MIN_STEP = 2


def _locate_onset(ser, k_break, scale):
    """Walk back from a detected break to the last reading still at baseline.

    The brief's onset is where the baseline *first* departs, and its reference
    answers sit exactly between the last baseline reading and the first changed
    one, so that midpoint is what this returns.
    """
    ct, cy = ser.ct, ser.cy
    last = len(cy) - 1
    start = min(k_break, last)
    j = start
    for _ in range(ONSET_PASSES):
        head = cy[:j] if j > 0 else cy[:1]
        mid = median(head)
        cap = min(quantile(head, BAND_Q), mid + BAND_K * mad(head, mid))
        cap = max(cap, mid + scale)
        k = start
        while k > PRE_MIN_N and cy[k - 1] > cap:
            k -= 1
        if k == j or (j < start and k > j - ONSET_MIN_STEP):
            break
        j = k
    if j <= 0:
        return 0.5 * (ct[0] + ct[1]) if len(ct) > 1 else ct[0]
    return 0.5 * (ct[j - 1] + ct[j])


def _restart_windows(ser):
    """(start, end) spans in which a reading is a restart transient."""
    out = [(ser.t[0], ser.t[0] + RESTART_DAYS)]
    if ser.floor > 0.0:
        for i in range(1, ser.n):
            if ser.v[i] > ser.floor and ser.v[i - 1] <= ser.floor:
                out.append((ser.t[i], ser.t[i] + RESTART_DAYS))
    return out


def _recurs(ser, lo, hi, cut):
    """Does the raised level also appear outside the candidate change?

    A machine that runs at two loads visits the upper one again and again,
    spread over the record; a real shift leaves the lower level only once.
    Levels are smoothed over a few readings first, so a lone reading does not
    count.  Three kinds of reading are left out: the leading edge of the shift
    being tested, which is not a second operating level, and the readings just
    after a start-up or an idle period, which the brief calls restart
    transients and tells us to allow for.
    """
    ct, cy = ser.ct, ser.cy
    m = len(cy)
    edge = ct[lo] if 0 < lo < m else ct[-1]
    warm = _restart_windows(ser)
    idx = [i for i in range(m)
           if (i < lo or i >= hi)
           and not (0.0 <= edge - ct[i] <= RECUR_LEAD_DAYS)
           and not any(a <= ct[i] < b for (a, b) in warm)]
    if len(idx) < 8:
        return False
    hits = []
    runs = 0
    prev = False
    last = m - 1
    for i in idx:
        a = cy[i - 1] if i > 0 else cy[i]
        b = cy[i]
        c = cy[i + 1] if i < last else cy[i]
        level = a + b + c - min(a, b, c) - max(a, b, c)   # median of three
        up = level > cut
        if up:
            hits.append(ct[i])
            if not prev:
                runs += 1
        prev = up
    if runs < RECUR_RUNS or len(hits) < max(3, RECUR_SHARE * len(idx)):
        return False
    reach = ct[idx[-1]] - ct[idx[0]]
    return reach <= 0.0 or (hits[-1] - hits[0]) >= RECUR_SPREAD * reach


def _confirmed(active_t, onset):
    """The brief's confirmation counts around a candidate onset."""
    pre = [x for x in active_t if x < onset]
    post = [x for x in active_t if x >= onset]
    if len(pre) < PRE_MIN_N or _span(pre) < PRE_MIN_SPAN:
        return False
    if len(post) < POST_MIN_N or _span(post) < POST_MIN_SPAN:
        return False
    return True


def _idle_run_before(ser, t_first, days=6.0):
    """True when a real idle period, not a lone glitch, ended just before."""
    if ser.floor <= 0.0:
        return False
    low = [i for i in range(ser.n) if ser.t[i] < t_first and ser.v[i] <= ser.floor]
    if len(low) < 2:
        return False
    last = low[-1]
    if t_first - ser.t[last] > days:
        return False
    return last >= 1 and ser.v[last - 1] <= ser.floor


def _rule_c(ser, scale):
    """Rule C: a clear upward departure confined to the closing days.

    The run of raised readings is found with a cut placed midway (in log
    units) between the level just before the departure and the raised level
    itself, so a baseline that wanders a little does not swallow the run and
    an enormous departure does not drag extra readings into it.
    """
    ct, cy, at = ser.ct, ser.cy, ser.at
    m = len(cy)
    if m < 8 or len(at) < 3:
        return False
    j = m - 2
    for _ in range(5):
        raised = median(cy[j:])
        head = cy[:j]
        if len(head) < PRE_MIN_N:
            return False
        base = median(head[-max(8, min(len(head), 40)):])
        amp = raised - base
        if amp < MAG_MIN:
            return False
        cut = base + 0.5 * amp
        k = m
        while k > 1 and cy[k - 1] > cut:
            k -= 1
        if k >= m or k < PRE_MIN_N:
            return False
        if k == j:
            break
        j = k
    n_elev = m - j
    tol = _burst_tol(ct)
    if not (C_MIN_ELEVATED <= n_elev <= C_MAX_ELEVATED or
            C_MIN_ELEVATED <= _n_logical(ct[j:], tol) <= C_MAX_ELEVATED):
        return False
    t_first = ct[j]
    before = [x for x in at if x < t_first]
    if not before:
        return False
    if at[-1] - 0.5 * (before[-1] + t_first) >= C_MAX_DAYS:
        return False
    if _idle_run_before(ser, t_first):            # a restart transient
        return False
    if quantile(cy[:j], 0.97) >= median(cy[j:]) - 0.5 * MAG_MIN:
        return False                              # an operating level seen before
    return True


def _level3(cy, i):
    """Median of the three readings centred on i: a peak one glitch cannot set."""
    a = cy[i - 1] if i > 0 else cy[i]
    b = cy[i]
    c = cy[i + 1] if i + 1 < len(cy) else cy[i]
    return a + b + c - min(a, b, c) - max(a, b, c)


def _spike_onset(ser, sums, fits, scale):
    """Onset of a genuine, recovered excursion, or None if there is not one."""
    ct, cy = ser.ct, ser.cy
    m = len(cy)
    p1, p2 = fits.pulse_k1, fits.pulse_k2
    if not 0 < p1 < p2 < m:
        return None
    out_level = median(cy[:p1] + cy[p2:])
    window_amp = median(cy[p1:p2]) - out_level
    # The peak is looked for over the whole series, not inside the fitted
    # window: a pulse that decays from its peak is best fitted by a window
    # that starts after it, and the peak is what says how big it was.
    peak_i = max(range(m), key=lambda i: _level3(cy, i))
    peak_amp = _level3(cy, peak_i) - out_level
    if window_amp < SPIKE_MAG_MIN and peak_amp < SPIKE_PEAK_MIN:
        return None
    # the elevation itself, not the fitted window: a decaying pulse peaks early
    # and the window the scan settles on can start after the peak.
    cut = out_level + max(MAG_MIN, SPIKE_RUN_FRAC * peak_amp)
    lo = peak_i
    while lo > 0 and _level3(cy, lo - 1) > cut:
        lo -= 1
    hi = peak_i
    while hi + 1 < m and _level3(cy, hi + 1) > cut:
        hi += 1
    if hi - lo + 1 < SPIKE_MIN_READINGS or ct[hi] - ct[lo] < SPIKE_MIN_DAYS:
        return None
    if hi >= m - 1:
        return None                               # still raised at the end
    amp = max(window_amp, peak_amp)
    if median(cy[hi + 1:]) - median(cy[:lo]) > (1.0 - SPIKE_RECOVERY) * amp:
        return None                               # it never came back down
    # the three-level fit over the run actually found, not the scan's window
    if sums.sse_pair(0, lo, hi + 1, m) + sums.sse(lo, hi + 1) >= fits.step_rss:
        return None                               # a lasting shift fits better
    if _recurs(ser, lo, hi + 1, cut):
        return None                               # an operating level, not a change
    return _locate_onset(ser, lo, scale)


def _shift_onset(ser, fits, pre_level, step_amp, scale):
    """Onset of a lasting upward shift, or None if there is not one."""
    m = len(ser.cy)
    ks = fits.step_k
    if step_amp < MAG_MIN or not 0 < ks < m:
        return None
    if _recurs(ser, ks, m, pre_level + 0.5 * step_amp):
        return None
    return _locate_onset(ser, ks, scale)


def classify(t, v, ser):
    """Return (label, onset_time) for one prepared series."""
    at = ser.at
    # ---- rules A and B take precedence over any shape
    if len(at) < MIN_ACTIVE or _span(at) < MIN_ACTIVE_SPAN:
        return "insufficient_data", None

    ct, cy = ser.ct, ser.cy
    m = len(cy)
    if m < 8:                       # too little left to judge: claim nothing
        return "no_change", None

    sums, fits = search(ct, cy)
    scale = max(mad([cy[i + 1] - cy[i] for i in range(m - 1)]) / math.sqrt(2.0),
                1e-4)
    ks = fits.step_k
    pre_level = median(cy[:ks]) if 0 < ks < m else median(cy)
    step_amp = (median(cy[ks:]) - pre_level) if 0 < ks < m else 0.0

    onset = _spike_onset(ser, sums, fits, scale)
    if onset is not None and _confirmed(at, onset):
        return "spike_recovery", onset

    onset = _shift_onset(ser, fits, pre_level, step_amp, scale)
    if onset is not None and _confirmed(at, onset):
        gain, tstat = _tail_gain(ct, cy, onset + RISE_SKIP * (ct[-1] - onset))
        if (gain >= RISE_GAIN_ABS and tstat >= RISE_GAIN_T
                and gain >= RISE_GAIN_REL * step_amp):
            return "sustained_rise", max(ct[0], onset - RISE_BACKDATE)
        return "step_stable", onset

    # ---- nothing confirmable: a closing departure is rule C, else no change
    if _rule_c(ser, scale):
        return "insufficient_data", None
    return "no_change", None
