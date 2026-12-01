"""Unit tests: run with `python3 -m unittest discover -s tests`.

Pass --kit <unpacked kit> through the VTC_KIT environment variable to also
re-check the eight public examples; without it those tests skip.
"""

import json
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import main as entry                                       # noqa: E402
from classification import classify                        # noqa: E402
from preprocessing import floor_threshold, mark_glitches, prepare   # noqa: E402
from robust import mad, median, quantile, theil_sen, Prefix  # noqa: E402

LABELS = {"sustained_rise", "step_stable", "spike_recovery", "no_change",
          "insufficient_data"}
KIT = os.environ.get("VTC_KIT")


def answer(timestamps, values):
    return json.loads(entry.solve(json.dumps(
        {"timestamps": timestamps, "values": values})))


def steady(n, level=1.0, dt=2.5, seed=1, sd=0.05):
    rng = random.Random(seed)
    t = [round(i * dt, 4) for i in range(n)]
    v = [level * math.exp(rng.gauss(0.0, sd)) for _ in range(n)]
    return t, v


class TestRobust(unittest.TestCase):
    def test_median_and_quantile(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([4, 1, 3, 2]), 2.5)
        self.assertEqual(median([]), 0.0)
        self.assertEqual(quantile([1, 2, 3, 4, 5], 0.0), 1)
        self.assertEqual(quantile([1, 2, 3, 4, 5], 1.0), 5)
        self.assertAlmostEqual(quantile([0, 10], 0.25), 2.5)

    def test_mad_ignores_one_wild_value(self):
        clean = [1.0, 1.1, 0.9, 1.05, 0.95]
        self.assertAlmostEqual(mad(clean), mad(clean + [1000.0]), delta=0.25)

    def test_theil_sen_tracks_a_line_through_outliers(self):
        t = [float(i) for i in range(30)]
        y = [2.0 * x + 1.0 for x in t]
        y[7] = 500.0
        self.assertAlmostEqual(theil_sen(t, y), 2.0, places=6)

    def test_prefix_matches_direct_computation(self):
        rng = random.Random(3)
        t = sorted(rng.uniform(0, 50) for _ in range(40))
        z = [rng.gauss(0, 1) for _ in range(40)]
        p = Prefix(t, z)
        seg = z[5:25]
        mean = sum(seg) / len(seg)
        self.assertAlmostEqual(p.mean(5, 25), mean)
        self.assertAlmostEqual(p.sse(5, 25), sum((x - mean) ** 2 for x in seg))
        slope, rss = p.fit_line(5, 25)
        self.assertGreaterEqual(rss, 0.0)
        self.assertLessEqual(rss, p.sse(5, 25) + 1e-9)


class TestPreprocessing(unittest.TestCase):
    def test_duty_cycle_floor_is_found(self):
        t = [float(i) for i in range(40)]
        v = [0.05 if i % 3 == 0 else 1.0 for i in range(40)]
        thr = floor_threshold(t, v)
        self.assertTrue(0.05 < thr < 1.0)

    def test_a_modest_step_is_not_read_as_an_idle_floor(self):
        t = [float(i) for i in range(40)]
        v = [1.0] * 20 + [3.0] * 20          # a 3x shift, not a machine idling
        self.assertEqual(floor_threshold(t, v), 0.0)

    def test_a_single_high_excursion_is_not_an_idle_floor(self):
        t = [float(i) for i in range(40)]
        v = [1.0] * 15 + [9.0] * 8 + [1.0] * 17
        self.assertEqual(floor_threshold(t, v), 0.0)

    def test_a_steep_climb_is_not_read_as_an_idle_floor(self):
        # a climbing series has a sparse upper tail, so its widest gap can sit
        # anywhere with the medians either side far apart; that is not a floor
        rng = random.Random(8)
        t = [round(i * 0.9, 4) for i in range(100)]
        v = [5.0 * (1.0 if x < 45.0 else 1.0 + 0.04 * (x - 45.0) ** 2)
             * math.exp(rng.gauss(0.0, 0.06)) for x in t]
        self.assertEqual(floor_threshold(t, v), 0.0)
        self.assertEqual(answer(t, v)["label"], "sustained_rise")

    def test_isolated_outliers_are_glitches_and_runs_are_not(self):
        y = [0.0] * 20
        y[7] = 3.0                            # one reading away and back
        flags = mark_glitches(y)
        self.assertTrue(flags[7])
        self.assertEqual(sum(flags), 1)
        y2 = [0.0] * 10 + [3.0] * 10          # a lasting shift
        self.assertEqual(sum(mark_glitches(y2)), 0)

    def test_glitches_stay_in_the_active_count(self):
        t, v = steady(40, 1.0)
        v[20] = 40.0
        ser = prepare(t, v)
        self.assertEqual(len(ser.at), 40)     # counted ...
        self.assertEqual(len(ser.ct), 39)     # ... but not used for levels


class TestLabels(unittest.TestCase):
    def test_flat_series_is_no_change(self):
        t, v = steady(60, 2.0)
        self.assertEqual(answer(t, v), {"label": "no_change", "onset_time": None})

    def test_negligible_drift_is_no_change(self):
        t, v = steady(60, 1.0, sd=0.02)
        v = [x * (1.0 + 0.08 * i / 60) for i, x in enumerate(v)]
        self.assertEqual(answer(t, v)["label"], "no_change")

    def test_a_clear_step_is_step_stable_with_a_bracketed_onset(self):
        t, v = steady(80, 1.0, dt=1.5, seed=5)
        v = [x * (1.0 if t[i] < 60.0 else 2.2) for i, x in enumerate(v)]
        got = answer(t, v)
        self.assertEqual(got["label"], "step_stable")
        self.assertLess(abs(got["onset_time"] - 60.0), 4.0)

    def test_a_climb_that_never_stops_is_sustained_rise(self):
        t, v = steady(90, 1.0, dt=1.2, seed=9)
        v = [x * (1.0 + 0.06 * max(0.0, t[i] - 40.0)) for i, x in enumerate(v)]
        got = answer(t, v)
        self.assertEqual(got["label"], "sustained_rise")
        self.assertLess(abs(got["onset_time"] - 40.0), 5.0)

    def test_an_excursion_that_recovers_is_spike_recovery(self):
        t, v = steady(90, 1.0, dt=1.2, seed=11)
        v = [x * (3.0 if 40.0 <= t[i] <= 50.0 else 1.0) for i, x in enumerate(v)]
        got = answer(t, v)
        self.assertEqual(got["label"], "spike_recovery")
        self.assertLess(abs(got["onset_time"] - 40.0), 5.0)

    def test_an_excursion_that_decays_from_its_peak_is_still_a_spike(self):
        # the best-fitting window for a decaying pulse starts after the peak,
        # so the window's own average understates how big the excursion was
        rng = random.Random(23)
        t = [round(i * 0.7, 4) for i in range(130)]
        v = [5.0 * (1.0 + 2.0 * math.exp(-(x - 40.0) / 4.0) if x >= 40.0 else 1.0)
             * math.exp(rng.gauss(0.0, 0.05)) for x in t]
        got = answer(t, v)
        self.assertEqual(got["label"], "spike_recovery")
        self.assertLess(abs(got["onset_time"] - 40.0), 5.0)

    def test_rule_a_too_few_active_readings(self):
        t, v = steady(12, 1.0, dt=3.0)
        self.assertEqual(answer(t, v)["label"], "insufficient_data")

    def test_rule_b_active_window_shorter_than_two_weeks(self):
        t, v = steady(40, 1.0, dt=0.2)        # 40 readings inside 8 days
        self.assertEqual(answer(t, v)["label"], "insufficient_data")

    def test_rule_b_after_a_long_idle_start(self):
        rng = random.Random(4)
        t = [round(i * 2.0, 4) for i in range(45)]          # 0 .. 88 days
        v = [0.03 * math.exp(rng.gauss(0, 0.15)) for _ in t]
        tail = [round(84.0 + i * 0.25, 4) for i in range(24)]
        t = sorted(set([x for x in t if x < 84.0] + tail))
        v = [(0.03 if x < 84.0 else 1.0) * math.exp(rng.gauss(0, 0.1)) for x in t]
        self.assertEqual(answer(t, v)["label"], "insufficient_data")

    def test_rule_c_a_departure_only_in_the_closing_days(self):
        t, v = steady(50, 1.0, dt=2.0, seed=13)
        for i in range(47, 50):
            v[i] *= 3.0
        self.assertEqual(answer(t, v), {"label": "insufficient_data",
                                        "onset_time": None})

    def test_a_lone_glitch_at_the_end_is_not_rule_c(self):
        t, v = steady(50, 1.0, dt=2.0, seed=17)
        v[-1] *= 8.0
        self.assertEqual(answer(t, v)["label"], "no_change")

    def test_recurring_operating_levels_are_not_a_change(self):
        rng = random.Random(21)
        t = [round(i * 1.5, 4) for i in range(90)]
        high = set()
        for start in (10, 28, 46, 64, 86):
            high.update(range(start, start + 4))
        v = [(2.5 if i in high else 1.0) * math.exp(rng.gauss(0, 0.05))
             for i in range(90)]
        self.assertEqual(answer(t, v)["label"], "no_change")


class TestOddInput(unittest.TestCase):
    CASES = [
        ("empty", [], []),
        ("one reading", [0.0], [1.0]),
        ("four readings", [0.0, 1.0, 2.0, 3.0], [1.0, 1.0, 1.0, 1.0]),
        ("constant", [i * 2.5 for i in range(40)], [7.0] * 40),
        ("duplicate stamps", [0, 0, 1, 1, 2, 2], [1, 2, 1, 2, 1, 2]),
        ("unsorted", [3, 1, 2, 0], [4, 2, 3, 1]),
        ("huge gap", [0, 1, 2, 3, 3000, 3001, 3002, 3003], [5] * 8),
        ("tiny amplitudes", [i * 3.0 for i in range(40)], [1e-7] * 40),
        ("largest amplitudes", [i * 3.0 for i in range(40)], [1e6] * 40),
        ("one wild outlier", [i * 3.0 for i in range(40)],
         [1.0] * 20 + [1e6] + [1.0] * 19),
    ]

    def test_every_odd_input_still_answers(self):
        for name, t, v in self.CASES:
            with self.subTest(name):
                got = answer(t, v)
                self.assertEqual(set(got), {"label", "onset_time"})
                self.assertIn(got["label"], LABELS)
                if got["label"] in ("no_change", "insufficient_data"):
                    self.assertIsNone(got["onset_time"])
                else:
                    self.assertTrue(t[0] <= got["onset_time"] <= t[-1])

    def test_malformed_payloads_answer_rather_than_raise(self):
        for raw in ["", "not json", "[]", "null", "{", '{"timestamps": null}',
                    '{"timestamps": ["a"], "values": [1]}',
                    '{"timestamps": [0,1], "values": [1]}',
                    '{"timestamps": [0,1,2], "values": [1, 0, -3]}']:
            with self.subTest(raw[:20]):
                got = json.loads(entry.solve(raw))
                self.assertIn(got["label"], LABELS)

    def test_non_finite_values_are_dropped(self):
        raw = '{"timestamps": [0,1,2,3], "values": [1, 1e999, 3, 4]}'
        self.assertIn(json.loads(entry.solve(raw))["label"], LABELS)


class TestDeterminism(unittest.TestCase):
    def test_same_input_gives_the_same_bytes(self):
        t, v = steady(120, 1.0, dt=0.8, seed=29)
        v = [x * (1.0 if t[i] < 50 else 1.8) for i, x in enumerate(v)]
        payload = json.dumps({"timestamps": t, "values": v})
        first = entry.solve(payload)
        for _ in range(4):
            self.assertEqual(entry.solve(payload), first)

    def test_output_is_one_json_line(self):
        t, v = steady(40, 1.0)
        line = entry.solve(json.dumps({"timestamps": t, "values": v}))
        self.assertTrue(line.endswith("\n"))
        self.assertEqual(line.count("\n"), 1)


@unittest.skipUnless(KIT, "set VTC_KIT to the unpacked competition kit")
class TestPublicExamples(unittest.TestCase):
    def test_every_public_example_passes_the_checker_rule(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        from evaluate import examples, judge
        for case_id, payload, want, _ in examples(KIT):
            with self.subTest(case_id):
                t, v = payload["timestamps"], payload["values"]
                label, onset = classify(t, v, prepare(t, v))
                ok, why = judge(t, want["label"], want["onset_time"], label, onset)
                self.assertTrue(ok, "%s: %s" % (case_id, why))


if __name__ == "__main__":
    unittest.main()
