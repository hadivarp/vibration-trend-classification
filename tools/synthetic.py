"""Synthetic vibration series built from the brief's own description.

Written against the wording of the brief (sampling irregularity, inactive
periods, restart transients, recurring operating levels, glitches, heavy tails,
cycles, correlation over time) rather than against the classifier, so it can
expose failures instead of confirming the design.

Every case is returned with the ground-truth idle mask, so the brief's
confirmation counts can be checked exactly and invalid draws rejected.
"""
import math
import random

_C_START = [0.0]
#: set by make_suite(hard=True) to keep the undetectable climbs in
_HARD = [False]

KINDS = ('no_change', 'sustained_rise', 'step_stable', 'spike_recovery',
         'insufficient_B', 'insufficient_C')


def _times(rng, T, dens, n_gaps, burst=True):
    t = [0.0]
    cur = 0.0
    while True:
        cur += rng.expovariate(1.0 / dens) * rng.uniform(0.6, 1.6)
        if cur >= T:
            break
        t.append(round(cur, 2))
    for _ in range(n_gaps):
        if len(t) < 14:
            break
        i = rng.randrange(5, len(t) - 5)
        g = rng.uniform(5.0, 45.0)
        t = [x for x in t[:i]] + [x + g for x in t[i:]]
        t = [x for x in t if x <= T]
    if burst and len(t) > 8:
        k = rng.randint(5, 11)
        w = rng.uniform(0.002, 0.2)
        base = t[-1]
        t += [base + w * (j + 1) / (k + 1) for j in range(k)]
    return sorted(set(round(x, 6) for x in t))


def _ar1(rng, t, rho, sd, amp, per, heavy):
    out = []
    e = 0.0
    prev = t[0]
    for x in t:
        dt = max(x - prev, 0.0)
        prev = x
        a = rho ** min(dt, 10.0)
        e = a * e + math.sqrt(max(1e-9, 1.0 - a * a)) * rng.gauss(0.0, sd)
        z = e + amp * math.sin(2.0 * math.pi * x / per + 1.1)
        if heavy and rng.random() < 0.05:
            z += rng.gauss(0.0, 3.0 * sd)
        out.append(z)
    return out


def _idle_mask(rng, t, mode, forced=()):
    n = len(t)
    idle = [False] * n
    blocks = list(forced)
    if mode == 'duty':
        p = rng.uniform(0.2, 0.45)
        for i in range(n):
            if rng.random() < p:
                idle[i] = True
    elif mode == 'block':
        T = t[-1]
        for _ in range(rng.randint(1, 3)):
            s = rng.uniform(0.05 * T, 0.8 * T)
            blocks.append((s, s + rng.uniform(1.5, 18.0)))
    for (a, b) in blocks:
        for i, x in enumerate(t):
            if a <= x < b:
                idle[i] = True
    return idle, blocks


def _shape(kind, rng, T):
    """(multiplier fn, true onset or None)."""
    if kind == 'no_change':
        d = rng.uniform(-0.06, 0.06)
        return (lambda x: 1.0 + d * x / T), None
    on = rng.uniform(0.22 * T, 0.62 * T)
    if kind == 'sustained_rise':
        r = rng.uniform(1.6, 9.0)
        form = rng.choice(['lin', 'exp', 'two', 'slow'])

        def f(x, on=on, r=r, form=form):
            if x <= on:
                return 1.0
            u = (x - on) / (T - on)
            if form == 'lin':
                return 1.0 + (r - 1.0) * u
            if form == 'exp':
                return 1.0 + (r - 1.0) * u ** 1.5
            if form == 'two':
                return 1.0 + (r - 1.0) * (min(1.0, u / 0.35) * 0.45 +
                                          max(0.0, (u - 0.6) / 0.4) * 0.55)
            return 1.0 + (r - 1.0) * math.sqrt(u)
        return f, on
    if kind == 'step_stable':
        r = rng.uniform(1.25, 4.5)
        ramp = rng.choice([0.0, 0.0, rng.uniform(0.5, 4.0)])
        over = rng.choice([0.0, 0.0, rng.uniform(0.1, 0.5)])

        def f(x, on=on, r=r, ramp=ramp, over=over):
            if x <= on:
                return 1.0
            if ramp > 0.0 and x < on + ramp:
                return 1.0 + (r - 1.0) * (x - on) / ramp
            if over > 0.0 and x < on + ramp + 2.0:
                return r * (1.0 + over * (1.0 - (x - on - ramp) / 2.0))
            return r
        return f, on
    if kind == 'spike_recovery':
        r = rng.uniform(1.7, 5.0)
        up = rng.uniform(0.5, 3.0)
        dur = rng.uniform(4.0, 16.0)
        back = rng.uniform(0.0, 0.18)

        def f(x, on=on, r=r, up=up, dur=dur, back=back):
            if x <= on:
                return 1.0
            if x < on + up:
                return 1.0 + (r - 1.0) * (x - on) / up
            if x < on + dur:
                u = (x - on - up) / max(1e-6, dur - up)
                return 1.0 + (r - 1.0) * (1.0 - u) + back * u
            return 1.0 + back
        return f, on
    raise ValueError(kind)


def generate(seed, kind):
    """One case: (timestamps, values, label, onset, idle mask) or None if invalid."""
    rng = random.Random(seed)
    T = rng.uniform(55.0, 190.0)
    dens = rng.uniform(0.25, 1.6)
    scale = math.exp(rng.uniform(math.log(0.02), math.log(600.0)))
    sd = rng.uniform(0.02, 0.15)
    rho = rng.uniform(0.2, 0.9)
    amp = rng.choice([0.0, rng.uniform(0.02, 0.10)])
    per = rng.choice([1.0, 7.0])
    heavy = rng.random() < 0.5
    floor_ratio = rng.uniform(0.012, 0.13)
    idle_mode = rng.choice(['none', 'block', 'block', 'duty'])

    forced = ()
    onset = None
    if kind == 'insufficient_B':
        t = _times(rng, T, dens, rng.randint(0, 1))
        if len(t) < 20:
            return None
        forced = ((0.0, t[-1] - rng.uniform(3.0, 12.0)),)
        idle_mode = 'none'
        fn = (lambda x: 1.0)
        label = 'insufficient_data'
    elif kind == 'insufficient_C':
        t = _times(rng, T, dens, rng.randint(0, 1))
        if len(t) < 25:
            return None
        nel = rng.randint(2, 5)
        start = 0.5 * (t[-nel - 1] + t[-nel])
        r = rng.uniform(1.5, 4.0)
        _C_START[0] = start
        fn = (lambda x, s=start, r=r: r if x > s else 1.0)
        idle_mode = rng.choice(['none', 'none', 'block'])
        label = 'insufficient_data'
    else:
        t = _times(rng, T, dens, rng.randint(0, 2))
        fn, onset = _shape(kind, rng, T)
        label = kind
    if len(t) < 6 or len(t) > 30000:
        return None

    idle, _ = _idle_mask(rng, t, idle_mode, forced)
    if idle_mode != 'duty' and rng.random() < 0.7:          # idle logs sparsely
        thin = rng.uniform(0.15, 0.8)
        keep = [i for i in range(len(t)) if not idle[i] or rng.random() < thin]
        if len(keep) >= 10:
            t = [t[i] for i in keep]
            idle = [idle[i] for i in keep]
    z = _ar1(rng, t, rho, sd, amp, per, heavy)
    v = []
    last_idle_end = None
    for i, x in enumerate(t):
        if idle[i]:
            v.append(max(scale * floor_ratio * math.exp(rng.gauss(0.0, 0.18)), 1e-7))
            last_idle_end = x
            continue
        boost = 1.0
        if last_idle_end is not None and idle_mode == 'block' and x - last_idle_end < 3.0:
            boost = 1.0 + rng.uniform(0.15, 0.8) * math.exp(-(x - last_idle_end) / 1.2)
        val = scale * fn(x) * boost * math.exp(z[i])
        if rng.random() < 0.012:
            val = scale * floor_ratio * math.exp(rng.gauss(0.0, 0.2))   # low glitch
        v.append(max(val, 1e-7))
    return t, v, label, onset, idle, fn


def _span(xs):
    return xs[-1] - xs[0] if len(xs) >= 2 else 0.0


def _smooth_range(t, v, idle):
    """Log-range of a 5-reading rolling median over the active readings."""
    ay = [math.log(v[i]) for i in range(len(v)) if not idle[i]]
    if len(ay) < 7:
        return 0.0
    lv = []
    for i in range(len(ay) - 4):
        lv.append(sorted(ay[i:i + 5])[2])
    return max(lv) - min(lv)


def valid(case, kind):
    """Keep only draws that really are the label they were asked for.

    The brief calls no_change "essentially unchanged", a spike "a genuine
    multi-reading, multi-day elevation", and a confirmed change something with
    readings either side of the onset; a random draw need not be any of those,
    and scoring against a mislabelled draw teaches nothing.
    """
    t, v, label, onset, idle, fn = case
    at = [t[i] for i in range(len(t)) if not idle[i]]
    if kind == 'insufficient_B':
        return len(at) >= 15 and _span(at) < 13.0
    if kind == 'insufficient_C':
        if len(at) < 18 or _span(at) < 16.0:
            return False
        hi = [x for x in at if x > _C_START[0]]
        lo = [x for x in at if x <= _C_START[0]]
        if not (2 <= len(hi) <= 5) or not lo:
            return False
        mid = 0.5 * (lo[-1] + hi[0])
        return at[-1] - mid < 6.0
    if len(at) < 18 or _span(at) < 16.0:
        return False
    if kind == 'no_change':
        return _smooth_range(t, v, idle) < 0.26
    pre = [x for x in at if x < onset]
    post = [x for x in at if x >= onset]
    if not (len(pre) >= 8 and _span(pre) >= 12.0 and
            len(post) >= 9 and _span(post) >= 16.0):
        return False
    # the pack's checker states that every case's onset has active readings on
    # both sides with no glitch or floor reading near it
    bi = max(i for i in range(len(t)) if t[i] <= onset)
    if bi + 1 >= len(t) or idle[bi] or idle[bi + 1]:
        return False
    if kind == 'spike_recovery':
        raised = [x for x in at if fn(x) >= 1.4]
        if len(raised) < 3 or _span(raised) < 2.0:
            return False
        tail = [x for x in at if x > raised[-1] and fn(x) <= 1.25]
        return len(tail) >= 5 and _span(tail) >= 5.0
    if kind == 'step_stable':
        return len([x for x in post if fn(x) >= 1.2]) >= 7
    if kind == 'sustained_rise' and not _HARD[0]:
        # the onset tolerance is +/- 4 days, so the brief's cases must show the
        # departure within days of it; a climb that is still within 10% of
        # baseline a week later pins no onset for anybody.
        return fn(min(onset + 7.0, t[-1])) >= 1.10
    return True


def make_suite(n_per, seed0=1000, hard=False):
    """A reproducible battery: n_per valid cases of every kind."""
    _HARD[0] = hard
    out = []
    for kind in KINDS:
        got = 0
        s = seed0
        while got < n_per:
            s += 1
            c = generate(s * 7919 + 101 * (KINDS.index(kind) + 1), kind)
            if c is None or not valid(c, kind):
                continue
            t, v, label, onset, idle, fn = c
            ref = None
            if onset is not None:
                lo = max([x for x in t if x <= onset], default=t[0])
                hi = min([x for x in t if x > onset], default=t[-1])
                ref = 0.5 * (lo + hi)
            out.append((f'{kind}-{got}', {'timestamps': t, 'values': v},
                        {'label': label, 'onset_time': ref}, kind))
            got += 1
    return out
