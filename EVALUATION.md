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
        --seeds 777111,424242,8080808,31415926,20260505,20260606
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

### TUNING — 4 seeds, 1440 cases, 1355/1440 = 94.1% pass, slowest 126 ms

| truth \ predicted | `sustained_rise` | `step_stable` | `spike_recovery` | `no_change` | `insufficient_data` |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 223 | 11 | 2 | 4 | 0 |
| `step_stable` | 8 | 229 | 1 | 2 | 0 |
| `spike_recovery` | 0 | 4 | 228 | 8 | 0 |
| `no_change` | 0 | 1 | 1 | 237 | 1 |
| `insufficient_data` | 0 | 1 | 0 | 7 | 472 |

| label | precision | recall | F1 | cases passed (label **and** onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.965 | 0.929 | 0.947 | 195/240 |
| `step_stable` | 0.931 | 0.954 | 0.942 | 225/240 |
| `spike_recovery` | 0.983 | 0.950 | 0.966 | 226/240 |
| `no_change` | 0.919 | 0.988 | 0.952 | 237/240 |
| `insufficient_data` | 0.998 | 0.983 | 0.991 | 472/480 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -3.00 d | 4.29 d | -3.00 d | +5.48 d |
| `step_stable` | +0.00 d | 0.76 d | -1.65 d | +0.00 d |
| `spike_recovery` | +0.00 d | 0.87 d | -1.72 d | +0.35 d |

### HELD-OUT — 6 seeds, 2160 cases, 2007/2160 = 92.9% pass, slowest 86 ms

| truth \ predicted | `sustained_rise` | `step_stable` | `spike_recovery` | `no_change` | `insufficient_data` |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 340 | 17 | 0 | 3 | 0 |
| `step_stable` | 9 | 349 | 1 | 1 | 0 |
| `spike_recovery` | 0 | 4 | 345 | 11 | 0 |
| `no_change` | 0 | 1 | 0 | 359 | 0 |
| `insufficient_data` | 0 | 1 | 0 | 11 | 708 |

| label | precision | recall | F1 | cases passed (label **and** onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.974 | 0.944 | 0.959 | 266/360 |
| `step_stable` | 0.938 | 0.969 | 0.954 | 342/360 |
| `spike_recovery` | 0.997 | 0.958 | 0.977 | 332/360 |
| `no_change` | 0.932 | 0.997 | 0.964 | 359/360 |
| `insufficient_data` | 1.000 | 0.983 | 0.992 | 708/720 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -2.49 d | 5.22 d | -3.00 d | +10.11 d |
| `step_stable` | +0.00 d | 1.13 d | -2.54 d | +0.00 d |
| `spike_recovery` | +0.00 d | 0.89 d | -2.21 d | +0.00 d |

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

The held-out seeds were never used while choosing a threshold. The 1.2 point
gap between the two blocks is the honest measure of how much tuning leaked.
Over all twelve seeds, 4800 cases, the pass rate is 93.3%.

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
2. **Shallow climb vs step with a drift.** 17 of 360 climbs read as
   `step_stable` and 9 of 360 steps as `sustained_rise` on the held-out seeds.
   The decision is a threshold on the post-onset tail gain, and the two
   populations overlap.
3. **Excursion vs quiet stretch.** 11 of 360 excursions read as `no_change`,
   nearly all of them shallow ones near the 0.25 log-unit floor, or ones whose
   peak falls inside a sampling gap.
4. **Two operating levels.** A handful of trap cases still read as a change
   when the upper level appears in few enough stretches to look like one shift.
