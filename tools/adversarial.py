"""Traps the brief names explicitly, each of which must NOT become a change.

  restart   an idle period ends and the machine runs hot for a day or two
  regime    the series has two operating levels and ends on the higher one
  glitch    one wild reading at the very end
  cycle     a strong weekly cycle whose last readings sit on a crest
  gapjump   a long sampling gap with the same baseline either side
  heavy     heavy-tailed noise with no baseline movement
"""
import math, random

KINDS = ('restart', 'regime', 'glitch', 'cycle', 'gapjump', 'heavy')


def _times(rng, T, dens, burst=True):
    t, cur = [0.0], 0.0
    while True:
        cur += rng.expovariate(1.0 / dens) * rng.uniform(0.6, 1.6)
        if cur >= T:
            break
        t.append(round(cur, 2))
    if burst and len(t) > 8:
        k = rng.randint(5, 11)
        w = rng.uniform(0.002, 0.2)
        t += [t[-1] + w * (j + 1) / (k + 1) for j in range(k)]
    return sorted(set(round(x, 6) for x in t))


def generate(seed, kind):
    rng = random.Random(seed * 7717 + 37 * (KINDS.index(kind) + 1))
    T = rng.uniform(60.0, 170.0)
    scale = math.exp(rng.uniform(math.log(0.05), math.log(400.0)))
    sd = rng.uniform(0.03, 0.12)
    floor = scale * rng.uniform(0.02, 0.1)
    t = _times(rng, T, rng.uniform(0.3, 1.3), burst=(kind != 'glitch'))
    if len(t) < 22:
        return None
    v = []
    n = len(t)
    if kind == 'restart':
        idle_end = t[-rng.randint(3, 6)]
        idle_start = idle_end - rng.uniform(4.0, 20.0)
        for x in t:
            if idle_start <= x < idle_end:
                v.append(floor * math.exp(rng.gauss(0, 0.2)))
            elif x >= idle_end:
                boost = 1.0 + rng.uniform(0.6, 1.6) * math.exp(-(x - idle_end) / 1.5)
                v.append(scale * boost * math.exp(rng.gauss(0, sd)))
            else:
                v.append(scale * math.exp(rng.gauss(0, sd)))
    elif kind == 'regime':
        hi = rng.uniform(1.6, 3.2)
        marks = sorted(rng.sample(range(2, n - 8), max(3, n // 8)))
        high = set()
        for m in marks:
            for j in range(m, min(n, m + rng.randint(2, 5))):
                high.add(j)
        for j in range(n - rng.randint(2, 5), n):
            high.add(j)
        for i, x in enumerate(t):
            lvl = scale * (hi if i in high else 1.0)
            v.append(lvl * math.exp(rng.gauss(0, sd)))
    elif kind == 'glitch':
        for x in t:
            v.append(scale * math.exp(rng.gauss(0, sd)))
        v[-1] = scale * rng.uniform(4.0, 15.0)
    elif kind == 'cycle':
        amp = rng.uniform(0.15, 0.35)
        per = rng.choice([7.0, 14.0])
        ph = -2.0 * math.pi * t[-1] / per + math.pi / 2          # crest at the end
        for x in t:
            v.append(scale * math.exp(amp * math.sin(2 * math.pi * x / per + ph)
                                      + rng.gauss(0, sd)))
    elif kind == 'gapjump':
        cut = n // 2
        g = rng.uniform(20.0, 60.0)
        t = t[:cut] + [x + g for x in t[cut:]]
        for x in t:
            v.append(scale * math.exp(rng.gauss(0, sd)))
    else:                                                        # heavy
        for x in t:
            z = rng.gauss(0, sd)
            if rng.random() < 0.08:
                z += rng.gauss(0, 5 * sd)
            v.append(scale * math.exp(z))
    return t, [max(x, 1e-7) for x in v]


def suite(n_per=40, seed0=7):
    out = []
    for kind in KINDS:
        got = s = 0
        while got < n_per:
            s += 1
            c = generate(seed0 + s, kind)
            if c is None:
                continue
            out.append((f'{kind}-{got}', {'timestamps': c[0], 'values': c[1]},
                        {'label': 'no_change', 'onset_time': None}, kind))
            got += 1
    return out
