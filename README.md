# Vibration trend classification and onset estimation

A pure-Python 3.13 program that reads an irregularly sampled vibration series
and decides whether its baseline moved, how, and when.

Built for the make.fun bounty
[Vibration Trend Classification and Onset Estimation](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08).

## Protocol

The grader runs `python3 -P -s /bot/main.py`. The program reads every `*.in`
file in `MAKEFUN_INPUT_DIR` (default `/input`), each one UTF-8 JSON on a single
line:

```json
{"timestamps": [0.0, 0.87, 1.63, ...], "values": [8.53, 9.16, 8.08, ...]}
```

Timestamps are strictly increasing elapsed days in `[0, 3650]`; values are
finite positive amplitudes. For each input it writes the matching `*.out` file
in `MAKEFUN_OUTPUT_DIR` (default `/output`):

```json
{"label":"step_stable","onset_time":74.08798658564815}
```

`label` is one of `sustained_rise`, `step_stable`, `spike_recovery`,
`no_change`, `insufficient_data`. `onset_time` is a finite number inside the
input time range for the three change labels and `null` otherwise.

## How it works

Everything is done on `z = log(amplitude)`, because vibration noise is
multiplicative: a 10% wobble costs the same whether the machine sits at 0.3 or
at 30, and a baseline shift becomes a level shift instead of a
scale-dependent one.

1. **`preprocessing.py` — which readings are the machine running.**
   An idle machine logs a low noise floor that is a different physical regime,
   so it must not be averaged into the baseline. The floor is the widest gap
   between consecutive log-values, accepted only when the two sides really look
   like different operating regimes: interleaved modes (a duty cycle) need
   little separation, a lone block of low readings needs more, and a plain
   before/after split needs a lot — because that is also what a baseline step
   looks like. Readings that jump away from both neighbours and straight back
   are glitches: they stay in the reading counts, as the brief asks, but are
   left out of every level estimate.

2. **`detection.py` — where the baseline could have moved.**
   Four structures are scanned with O(1) segment costs from prefix sums: a
   *step* (level, level), a *ramp* (level, straight line), a *rampstep*
   (level, line, level) and a *pulse* (level, raised level, back). Only upward
   pulses are searched — every label in the brief is the baseline going up or
   staying put. The scans locate candidates; they do not pick the label.

3. **`classification.py` — which label, and when.**
   The brief draws its lines on physical behaviour, not on p-values, so the
   decisions are explicit. A quiet sensor can make a 9% wobble overwhelmingly
   significant and the brief still calls it negligible drift, so a shift counts
   only when the baseline moves by a real fraction of itself. A shift is
   `spike_recovery` when most of the excursion is given back, `sustained_rise`
   when the baseline is still climbing at the end, `step_stable` otherwise.
   Rules A, B and C and the confirmation counts are applied as written.

   The onset is found by walking back from the detected break to the last
   reading still inside the pre-change band, re-deriving that band from the
   readings before each new estimate until it settles, and reporting the
   midpoint between that reading and the first changed one.

Full details, and why each alternative was rejected, are in
[METHODOLOGY.md](METHODOLOGY.md); measured results are in
[EVALUATION.md](EVALUATION.md).

## Running it

```sh
# one shot, the way the grader does it
mkdir -p /tmp/in /tmp/out && cp <kit>/examples/input/*.in /tmp/in/
MAKEFUN_INPUT_DIR=/tmp/in MAKEFUN_OUTPUT_DIR=/tmp/out python3 -P -s main.py

# 28 unit tests (stdlib only); VTC_KIT also re-checks the public examples
python3 -m unittest discover -s tests
VTC_KIT=<unpacked kit> python3 -m unittest discover -s tests

# scoring, using the pack checker's own pass rule
python3 tools/evaluate.py --kit <unpacked kit>
python3 tools/evaluate.py --kit <unpacked kit> --synthetic
```

`tools/evaluate.py` reports the public examples; `--synthetic` adds four seeded
batteries from `tools/synthetic.py` and the trap battery from
`tools/adversarial.py`. Everything is seeded, so runs repeat exactly.

## Layout

| file | what it holds |
| --- | --- |
| `main.py` | entrypoint: read `*.in`, write `*.out`, never raise |
| `robust.py` | median, quantile, MAD, Theil-Sen, prefix-sum segment costs |
| `preprocessing.py` | active/idle split, glitch marking |
| `detection.py` | step / ramp / rampstep / pulse scans |
| `classification.py` | the brief's rules, label choice, onset estimation |
| `tools/` | synthetic generators and the scoring harness |
| `tests/` | unit tests |

No third-party dependencies; the standard library only.

## Licence

MIT — see [LICENSE](LICENSE).
