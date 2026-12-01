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
        --seeds 777111,424242,8080808,31415926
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

**8/8, 100 points**, slowest case 5 ms. Eight cases is far too few to measure
anything, which is why the synthetic batteries below exist.

## Synthetic batteries

`tools/synthetic.py` builds series from the brief's own wording — irregular
sampling, gaps of days to weeks, idle periods as blocks or as a duty cycle,
restart transients, sensor glitches, heavy tails, daily and weekly cycles,
noise correlated over time — and keeps only draws that really are the label
asked for, judged against the ground truth it holds (the brief's confirmation
counts, "essentially unchanged" for `no_change`, a genuine multi-reading
multi-day elevation for `spike_recovery`, and the checker's own guarantee that
an onset has active readings either side).

These are **not** official results. They are a proxy, and they are harder than
the public examples in at least one respect: they include climbs so gradual
that no estimator could pin their onset to ±4 days.

### TUNING seeds [1000, 50000, 90000, 123456]  n=1440  pass 1352/1440 = 93.9%  slowest 54 ms
| truth \ predicted | sustained_rise | step_stable | spike_recovery | no_change | insufficient_data |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 224 | 11 | 0 | 4 | 1 |
| `step_stable` | 8 | 229 | 2 | 1 | 0 |
| `spike_recovery` | 0 | 6 | 226 | 8 | 0 |
| `no_change` | 0 | 1 | 2 | 236 | 1 |
| `insufficient_data` | 0 | 1 | 0 | 7 | 472 |

| label | precision | recall | F1 | cases passed (label + onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.966 | 0.933 | 0.949 | 196/240 |
| `step_stable` | 0.923 | 0.954 | 0.939 | 225/240 |
| `spike_recovery` | 0.983 | 0.942 | 0.962 | 223/240 |
| `no_change` | 0.922 | 0.983 | 0.952 | 236/240 |
| `insufficient_data` | 0.996 | 0.983 | 0.990 | 472/480 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -2.94 d | 4.28 d | -3.00 d | +5.48 d |
| `step_stable` | +0.00 d | 0.76 d | -1.65 d | +0.00 d |
| `spike_recovery` | +0.00 d | 1.20 d | -1.76 d | +0.48 d |

### HELD-OUT seeds [777111, 424242, 8080808, 31415926]  n=1440  pass 1336/1440 = 92.8%  slowest 66 ms
| truth \ predicted | sustained_rise | step_stable | spike_recovery | no_change | insufficient_data |
| --- | --- | --- | --- | --- | --- |
| `sustained_rise` | 226 | 11 | 0 | 2 | 1 |
| `step_stable` | 5 | 232 | 2 | 1 | 0 |
| `spike_recovery` | 0 | 5 | 227 | 8 | 0 |
| `no_change` | 0 | 0 | 1 | 239 | 0 |
| `insufficient_data` | 0 | 1 | 0 | 6 | 473 |

| label | precision | recall | F1 | cases passed (label + onset) |
| --- | --- | --- | --- | --- |
| `sustained_rise` | 0.978 | 0.942 | 0.960 | 179/240 |
| `step_stable` | 0.932 | 0.967 | 0.949 | 229/240 |
| `spike_recovery` | 0.987 | 0.946 | 0.966 | 216/240 |
| `no_change` | 0.934 | 0.996 | 0.964 | 239/240 |
| `insufficient_data` | 0.998 | 0.985 | 0.992 | 473/480 |

| change label | onset median | onset MAE | p10 | p90 |
| --- | --- | --- | --- | --- |
| `sustained_rise` | -2.58 d | 5.59 d | -3.00 d | +10.83 d |
| `step_stable` | +0.00 d | 0.92 d | -1.17 d | +0.00 d |
| `spike_recovery` | +0.00 d | 0.98 d | -2.21 d | +0.00 d |

The held-out seeds were never used while choosing a threshold. The 1.1 point
gap between the two blocks is the honest measure of how much tuning leaked.

## Trap battery

`tools/adversarial.py` builds the six situations the brief warns about, each of
which must come back `no_change`. 60 cases of each.

| trap | correct |
| --- | --- |
| `cycle` — a weekly cycle whose last readings sit on a crest | 60/60 |
| `gapjump` — a long sampling gap, same baseline either side | 60/60 |
| `glitch` — one wild reading at the very end | 60/60 |
| `restart` — an idle period ends and the machine runs hot | 58/60 |
| `regime` — two operating levels, ending on the higher one | 56/60 |
| `heavy` — heavy-tailed noise, no baseline movement | 55/60 |
| **total** | **349/360 (96.9%)** |

## Runtime

The cap is 1.2 s per case, 1 CPU, 1024 MB. Measured on inputs at the limits
the brief allows (30000 readings over 3650 days):

| input | time |
| --- | --- |
| 30000 readings, flat | 131 ms |
| 30000 readings, climbing | 143 ms |
| 30000 readings, stepped | 137 ms |
| 30000 readings, duty-cycled | 109 ms |
| 30000 readings, one in ten a dense burst | 129 ms |

Memory is a handful of float lists. The program is deterministic: no clock, no
randomness, no network, no unordered iteration.

## Where it is weakest

1. **Onsets of slow climbs.** `sustained_rise` is the only class whose onset
   error has a long tail (p90 about +5 to +11 days against a ±4 day window).
   Nearly every `sustained_rise` miss is an onset miss, not a wrong label — its
   label recall is 0.94. A climb whose baseline has moved 3% five days after it
   began pins no onset for anybody; dev-1 has moved 44% by then, so the
   official cases may be kinder than the hardest draws here.
2. **Shallow climb vs step with a drift.** 11 of 240 climbs read as
   `step_stable` and 5 of 240 steps as `sustained_rise`. The decision is a
   threshold on the post-onset tail gain, and the two populations overlap.
3. **Excursion vs quiet stretch.** 8 of 240 excursions read as `no_change`,
   nearly all of them shallow ones near the 0.25 log-unit floor.
4. **Two operating levels.** 4 of 60 trap cases still read as a change when the
   upper level appears in few enough stretches to look like one shift.
