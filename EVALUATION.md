# Evaluation

Everything below is measured by `tools/evaluate.py`, which applies the pack
checker's own pass rule: the label must match, and for a change the onset must
fall within 4 days of the closed interval between the readings bracketing the
reference onset.

Reproduce with:

```sh
python3 tools/evaluate.py --kit <unpacked kit>
python3 tools/evaluate.py --kit <unpacked kit> --synthetic --per-label 60
python3 tools/evaluate.py --kit <unpacked kit> --synthetic --per-label 60 \
        --seeds 98765,1357911,246810,31337,60606,777111,424242,8080808
python3 -m unittest discover -s tests          # 28 unit tests
```

## Official development examples

The only official data available before the final phase is the kit's eight
public examples.

| case | reference | answer | result |
| --- | --- | --- | --- |
| dev-1 | `sustained_rise` @ 42.0869 | `sustained_rise` @ 39.0869 | pass |
| dev-2 | `no_change` | `no_change` | pass |
| dev-3 | `insufficient_data` | `insufficient_data` | pass |
| dev-4 | `step_stable` @ 74.088 | `step_stable` @ 74.0880 | pass |
| dev-5 | `no_change` | `no_change` | pass |
| dev-6 | `step_stable` @ 50.9925 | `step_stable` @ 49.2000 | pass |
| dev-7 | `spike_recovery` @ 38.9931 | `spike_recovery` @ 38.7081 | pass |
| dev-8 | `no_change` | `no_change` | pass |

**8/8, 100 points**, slowest case 5 ms. The same 100/100 comes back from the
kit's own grader in the competition's pinned sandbox
(`makefun grade-local --kit . --bot <repo> --driver docker`), deterministic
across its two executions. Eight cases is far too few to measure anything,
which is why the batteries below exist.

## Synthetic batteries

`tools/synthetic.py` builds series from the brief's own wording — irregular
sampling, gaps of days to weeks, idle periods as blocks or as a duty cycle,
restart transients, sensor glitches, heavy tails, daily and weekly cycles,
noise correlated over time — and keeps only draws that really are the label
asked for, judged against the ground truth it holds (the brief's confirmation
counts, "essentially unchanged" for `no_change`, a genuine multi-reading
multi-day elevation for `spike_recovery`, and the checker's own guarantee that
an onset has active readings either side).

These are **not** official results. They are a proxy, and in one respect they
are harder than the public examples: they include climbs so gradual that no
estimator could pin their onset to ±4 days.

### TUNING — 8 seeds, 2880 cases, 2701/2880 = 93.8% pass, slowest 102 ms

| truth \ predicted | `sustained_rise` | `step_stable` | `spike_recovery` | `no_change` | `insufficient_data` |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 447 | 21 | 3 | 9 | 0 |
| `step_stable` | 13 | 462 | 1 | 4 | 0 |
| `spike_recovery` | 0 | 11 | 459 | 9 | 1 |
| `no_change` | 0 | 1 | 1 | 477 | 1 |
| `insufficient_data` | 0 | 2 | 0 | 16 | 942 |

| label | precision | recall | F1 | cases passed (label **and** onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.972 | 0.931 | 0.951 | 375/480 |
| `step_stable` | 0.930 | 0.963 | 0.946 | 454/480 |
| `spike_recovery` | 0.989 | 0.956 | 0.972 | 453/480 |
| `no_change` | 0.926 | 0.994 | 0.959 | 477/480 |
| `insufficient_data` | 0.998 | 0.981 | 0.989 | 942/960 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -2.35 d | 4.38 d | -3.00 d | +7.07 d |
| `step_stable` | +0.00 d | 0.93 d | -2.08 d | +0.00 d |
| `spike_recovery` | +0.00 d | 0.69 d | -1.31 d | +0.36 d |

### HELD-OUT — 8 seeds, 2880 cases, 2676/2880 = 92.9% pass, slowest 128 ms

| truth \ predicted | `sustained_rise` | `step_stable` | `spike_recovery` | `no_change` | `insufficient_data` |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 448 | 25 | 0 | 6 | 1 |
| `step_stable` | 7 | 468 | 2 | 3 | 0 |
| `spike_recovery` | 0 | 8 | 460 | 12 | 0 |
| `no_change` | 0 | 1 | 1 | 478 | 0 |
| `insufficient_data` | 0 | 2 | 1 | 14 | 943 |

| label | precision | recall | F1 | cases passed (label **and** onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.985 | 0.933 | 0.958 | 352/480 |
| `step_stable` | 0.929 | 0.975 | 0.951 | 460/480 |
| `spike_recovery` | 0.991 | 0.958 | 0.975 | 443/480 |
| `no_change` | 0.932 | 0.996 | 0.963 | 478/480 |
| `insufficient_data` | 0.999 | 0.982 | 0.991 | 943/960 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -1.91 d | 5.25 d | -3.00 d | +10.25 d |
| `step_stable` | +0.00 d | 1.13 d | -1.73 d | +0.00 d |
| `spike_recovery` | +0.00 d | 0.80 d | -1.93 d | +0.00 d |

### Trap battery (every case must come back `no_change`), 100 of each

| trap | correct |
| --- | --- |
| `cycle` — a weekly cycle whose last readings sit on a crest | 100/100 |
| `gapjump` — a long sampling gap, same baseline either side | 100/100 |
| `glitch` — one wild reading at the very end | 100/100 |
| `restart` — an idle period ends and the machine runs hot | 98/100 |
| `regime` — two operating levels, ending on the higher one | 96/100 |
| `heavy` — heavy-tailed noise, no baseline movement | 95/100 |
| **total** | **589/600 (98.2%)** |

The held-out seeds were never used while choosing a threshold. The 0.9 point
gap between the two blocks is the honest measure of how much tuning leaked.

## Where the onset limit actually lies

Sweeping the steepness of a climb (40 seeds each, 90-day series, 5% noise,
mean spacing 0.9 days) shows a cliff rather than a gradient:

| climb | growth 5 days after onset | correct |
| --- | --- | --- |
| quadratic, a=0.0015 | 1.038x | 13/40 |
| quadratic, a=0.003 | 1.075x | 36/40 |
| quadratic, a=0.006 | 1.150x | 39/40 |
| quadratic, a=0.04 | 2.000x | 38/40 |
| quadratic, a=0.1 | 3.500x | 35/40 |
| linear, b=0.015 | 1.075x | 8/40 |
| linear, b=0.03 | 1.150x | 37/40 |
| linear, b=0.4 | 3.000x | 38/40 |

Below roughly a 7–10% departure five days in, the onset cannot be pinned to
±4 days by anything. Above it the answer is right 36–39 times in 40 across two
and a half orders of magnitude of steepness. dev-1 has moved 44% five days in.

## Runtime

The cap is 1.2 s per case, 1 CPU, 1024 MB. Measured on inputs at the limits
the brief allows (30000 readings over 3650 days):

| input | in-process | in the pinned sandbox |
| --- | --- | --- |
| one public example | 5 ms | 0.22 s wall, including container and interpreter start |
| 30000 readings, climbing | 114 ms | — |
| 30000 readings, stepped | 106 ms | — |
| two 30000-reading cases in one container | — | 0.61 s wall |

Memory is a handful of float lists. The program is deterministic: no clock, no
randomness, no network, no unordered iteration.

## Where it is weakest

1. **Onsets of slow climbs.** `sustained_rise` is the only class whose onset
   error has a long tail (p90 about +10 days against a ±4 day window). Nearly
   every `sustained_rise` miss is an onset miss, not a wrong label — its label
   recall is 0.94. The table above says exactly where that happens.
2. **Shallow climb vs step with a drift.** The confusion matrix's two largest
   off-diagonal entries are climbs read as `step_stable` and steps read as
   `sustained_rise`. The decision is a threshold on the post-onset tail gain,
   and the two populations genuinely overlap.
3. **Excursion vs quiet stretch.** Excursions read as `no_change` are nearly
   all shallow ones near the elevation floor, or ones whose peak falls inside
   a sampling gap — which arguably are not the brief's "genuine multi-reading
   elevation" at all.
4. **A baseline that drifts upward before the change.** The band the onset
   walk-back uses is recomputed from the readings before each new estimate,
   and on a drifting baseline it can ratchet down one reading at a time; the
   loop stops when a pass moves by only one reading, which bounds the damage
   but does not remove it.
5. **Two operating levels.** A handful of trap cases still read as a change
   when the upper level appears in few enough stretches to look like one
   shift.
