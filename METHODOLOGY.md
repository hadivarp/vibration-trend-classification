# Methodology

## What the task actually asks

The brief defines five labels and three numeric gates, and the pack's checker
makes the scoring exact:

* a case passes only when the label is right, and for a change the reported
  onset must also fall within **4 days of the closed interval between the
  readings bracketing the true onset**;
* the reference onsets in the public examples are, to the last digit, the
  **midpoint between the last pre-change reading and the first changed one**
  (dev-1 `42.0869` = ½(42.0244 + 42.1494), and likewise dev-4, dev-6, dev-7);
* the checker's own comment states that every case's onset has active readings
  on both sides with no glitch or floor reading near it.

So the estimator should return that midpoint, and the tolerance is generous
enough that being one or two readings out is usually still a pass — but not
more than that on a 90-day series.

The final phase runs 10 hidden cases, 2 per label. That makes
`insufficient_data` worth as much as `step_stable`, so rules A, B and C were
implemented literally rather than approximated.

## Working in log space

Every design decision below is made on `z = log(amplitude)`. The public
examples show relative noise that is roughly constant across a 10x change in
level (dev-1 scatters ±10% at an amplitude of 10 and ±10% at 50), which is
multiplicative noise. In log space the noise is additive and homoscedastic, a
baseline shift is a level shift, and the ratio thresholds the brief implies
become plain differences.

## Separating the machine running from the machine idle

The brief says inactive periods "may log low floor readings or no readings",
and rules A and B count only *active* readings. Getting this wrong is
expensive: dev-3 is `insufficient_data` purely because its active window is
5.15 days once the idle prefix is removed, and would otherwise look like a
large step.

The floor is the widest gap between consecutive sorted log-values. The hard
part is deciding whether a gap is an idle floor at all, because a baseline step
produces the same picture. The run structure of the low/high indicator over
time settles it:

| layout | reading | ratio needed |
| --- | --- | --- |
| interleaved (≥4 runs) | a duty cycle | 2.5x |
| one low block inside a running series | an idle period | 4x |
| one high block inside a low series | an *excursion*, never a floor | — |
| plain before/after split | ambiguous with a step | a gap of at least 1.0 log units *and* 8x, or 3x when the high side is under 14 days or under 15 readings — too short to be a confirmable step anyway |

The last row is the only judgement call in the table, and it is tied to the
brief's own confirmation counts: if the high side could be a confirmed step, it
is treated as one; if it could not, the machine starting up is the better
reading. dev-3 (35x, 5 days of active data) lands on the idle side; dev-6's 4.2x
step and a clean 3x step over three weeks land on the step side.

The width of the gap itself matters as much as the ratio, and leaving it out
was the worst bug found during development. A steeply climbing series has a
sparse upper tail, so its widest gap can fall anywhere in the climb with the
medians either side far apart: a baseline of 5 climbing to 410 was split at
14.5, half the series was declared idle, what was left looked flat, and the
answer came back `no_change`. On quadratic climbs the rate of fully correct
answers was 3/40 at the steep end. Requiring the gap itself to span at least
1.0 log units — a machine coming out of idle jumps, a climb walks — took the
same cases to 38/40 without costing anything elsewhere.

Glitches are readings that jump away from both neighbours **and straight back**
— a one-sided jump is a step edge, not a glitch. They stay in the reading
counts, which is what "count glitches during active periods" asks, but are
dropped from every level estimate. A lone reading that drops to the floor
while the machine is plainly running is one of those glitches and is counted
too, but only where such drops are rare: where most of the record sits below
the floor the machine is duty cycling and those readings are idle, not
glitches.

## Locating the change

Four structures are scanned over the glitch-free active readings, each with
O(1) segment costs from prefix sums, so the whole search is linear (plus a
thinned grid, then local refinement, for the two two-dimensional scans):

```
step      a level, then another level
ramp      a level, then a straight line
rampstep  a level, a straight line, then a level
pulse     a level, a raised level, then back
```

Only upward pulses are scanned. All five labels describe the baseline going up
or staying put, and leaving dips in the search let a quiet stretch out-fit the
elevation that mattered — on dev-7 the unrestricted scan preferred a downward
excursion and lost the spike.

These scans only *locate* candidates. The label is decided from the levels
themselves, because the noise is autocorrelated and a model-selection criterion
that assumes independence over-detects badly.

## Choosing the label

* **Is there a change at all?** Only if the baseline moves by at least 0.16 in
  log units (≈17%). This is a magnitude test, not a significance test, and
  deliberately so: dev-2 shifts 14.5 → 15.9 with noise under 1%, which is
  overwhelmingly significant and which the brief labels `no_change`
  ("negligible drift"). dev-4's genuine step is 0.21. The threshold sits
  between the two.
* **`spike_recovery`** when the excursion clears 0.25 in log units (or its
  peak clears 0.35), lasts at least two readings and 0.75 days, gives back at
  least half of itself, fits better than a lasting shift, and is not a level
  the series visits elsewhere. The elevation is measured from its peak, found
  as the highest three-reading rolling median anywhere in the series, rather
  than from the fitted window: an excursion that decays from its peak is best
  fitted by a window that *starts after the peak*, and averaging over that
  window understates how big the excursion was. The raised run is then grown
  outward from the peak, and the three-level fit that has to beat the step is
  the one over *that* run, so the gate and the measurement agree.
* **`sustained_rise` vs `step_stable`** from the post-onset tail, skipping the
  first 8% of the span so a finite ramp onto a plateau is not read as a climb.
  The tail must gain at least 0.22 in log units with a t-statistic over 2.2 —
  and that statistic is computed over the medians of equal-count blocks, not
  over single readings. With correlated noise a per-reading standard error
  calls a slow wander a trend with great confidence; blocks of equal count
  (rather than equal span) also survive long gaps and dense bursts, which
  empty-time-block versions did not.
* **Recurring operating levels.** A machine that runs at two loads visits the
  upper one again and again, spread across the record; a real shift leaves the
  lower level once. A candidate change is rejected when its raised level also
  appears outside it, in more than one stretch, in over 12% of the other
  readings, and spread over at least 30% of their span. Readings in the first
  three days after a start-up or an idle period are excluded from that count:
  the brief calls those restart transients, and without the exclusion dev-4's
  two transients made its real step look like a second operating level.
* **Rules A and B** are applied first and take precedence over any shape.
* **Rule C** is checked only when nothing confirmable was found, which is safe:
  a confirmed change needs at least 14 days of post-onset readings and rule C
  needs under 7, so they cannot both hold. The run of raised readings is found
  with a cut placed midway in log units between the level just before the
  departure and the raised level itself, iterated to a fixed point, so a
  wandering baseline does not swallow the run and a huge departure does not
  drag extra readings into it. Because these series close with a burst of
  readings minutes apart, the 2-to-5 count is tested both on raw readings and
  on burst-collapsed ones.

## Estimating the onset

A two-level split lands in the *middle* of a slow climb, not at its start, so
the break position is only a starting point. From it the algorithm walks back
to the last reading still inside the pre-change band, where the band is the
lower of the 85th percentile and median + 1.5 MAD of the readings before the
current estimate. Each pass recomputes the band from the readings before the
new estimate, so a band that was inflated by already-rising readings shrinks
and the estimate walks back further; the loop runs to a fixed point. The answer
is the midpoint between that last baseline reading and the first changed one.

On dev-1 one pass gives 46.84 (outside the allowed window), two give 44.7, and
the fixed point is 42.0869 — the reference answer exactly. dev-4 and dev-6
reproduce their references the same way.

The loop needs one guard. Where the baseline drifts upward before the change,
every pass trims the band just enough to step back one more reading, and the
estimate walks off to the start of the series — on one synthetic excursion it
reported 4.7 days for an onset at 33.6. A pass that moves the estimate by only
one reading is that ratchet rather than contamination being removed, so the
loop stops there; over 3840 cases the guard is worth ten of them.

### What was tried and rejected

| approach | why it lost |
| --- | --- |
| CUSUM (last zero before the alarm), reference shift swept 0–1.5σ | 95/118 against the walk-back's 103/118; the drift term either pulls the estimate into the change or lets pre-change wander set the minimum |
| continuous hinge (flat, then a line) in log space | dev-1 → 31.0, needed ≥38; a wandering baseline drags the knee early |
| the same hinge in amplitude space | dev-1 → 46.84, needed ≤46.15 |
| extrapolating the fitted climb back to the baseline level | 63/118: the sign of its bias flips with the shape of the climb (a decelerating rise reads far too early, an accelerating one too late) |
| blending the walk-back with either hinge, at five weights | every blend was worse than the walk-back alone |
| smoothing before the walk-back (3-, 5-, 7-reading medians) | 90–98/118; the smoothing blurs exactly the edge being located |

## Honest limits

The weakest class is `sustained_rise`, and nearly all of its misses are onsets
rather than labels. Sweeping the steepness of a climb shows where the cliff
is: on quadratic climbs the answer is right 36–39 times in 40 from the point
where the baseline has moved about 7% five days after the onset, and falls to
13/40 below it; on linear climbs the same cliff sits between 7% and 15% at
five days. A climb that has moved 4% a week after it began pins no onset to
±4 days for anybody. The public example dev-1 has moved 44% five days in, so
the official cases may well sit on the easy side of that cliff.

Second weakest is the `sustained_rise`/`step_stable` boundary for shallow
climbs, where a decelerating rise and a step with a slow drift genuinely
overlap, and third is an excursion whose peak falls inside a sampling gap —
which arguably is not the brief's "genuine multi-reading elevation" at all.
