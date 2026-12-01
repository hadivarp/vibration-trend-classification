"""Score the classifier the way the competition's checker does.

    python3 tools/evaluate.py                # the eight public examples
    python3 tools/evaluate.py --synthetic    # plus the synthetic batteries

A case passes only when the label matches and, for a change, the onset falls
within 4 days of the closed interval between the readings bracketing the
reference onset -- the rule in the pack's own checker.
"""

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from classification import classify            # noqa: E402
from preprocessing import prepare              # noqa: E402

TOL_DAYS = 4.0
EPS = 1e-9


def bracket(timestamps, onset):
    """The readings either side of `onset`, or the reading it lands on."""
    lo, hi = timestamps[0], timestamps[-1]
    for x in timestamps:
        if x == onset:
            return onset, onset
        if x < onset:
            lo = x
        else:
            hi = x
            break
    return lo, hi


def judge(timestamps, want_label, want_onset, got_label, got_onset):
    if got_onset is not None and not (timestamps[0] <= got_onset <= timestamps[-1]):
        return False, "onset_time is outside the input time range"
    if got_label != want_label:
        return False, "the label is wrong (%s, wanted %s)" % (got_label, want_label)
    if want_onset is None:
        return (got_onset is None), "onset_time should be null"
    if got_onset is None:
        return False, "onset_time is null"
    lo, hi = bracket(timestamps, want_onset)
    if got_onset < lo - TOL_DAYS - EPS or got_onset > hi + TOL_DAYS + EPS:
        return False, "onset %.4f is outside [%.3f, %.3f]" % (
            got_onset, lo - TOL_DAYS, hi + TOL_DAYS)
    return True, ""


def run(cases, name, verbose=False):
    passed = {}
    total = {}
    worst = 0.0
    for case_id, payload, want, group in cases:
        t = payload["timestamps"]
        v = payload["values"]
        started = time.perf_counter()
        label, onset = classify(t, v, prepare(t, v))
        worst = max(worst, time.perf_counter() - started)
        ok, why = judge(t, want["label"], want["onset_time"], label, onset)
        total[group] = total.get(group, 0) + 1
        passed[group] = passed.get(group, 0) + ok
        if verbose and not ok:
            print("    FAIL %-22s %s" % (case_id, why))
    got, all_ = sum(passed.values()), sum(total.values())
    print("%s: %d/%d (%.1f%%), slowest case %.0f ms"
          % (name, got, all_, 100.0 * got / max(1, all_), worst * 1000.0))
    for group in sorted(total):
        print("    %-18s %3d/%3d" % (group, passed.get(group, 0), total[group]))
    return got, all_


def examples(kit):
    ref = os.path.join(kit, "examples", "reference")
    out = []
    for i in range(1, 9):
        with open(os.path.join(ref, "dev-%d.in" % i)) as fh:
            payload = json.load(fh)
        with open(os.path.join(ref, "dev-%d.out" % i)) as fh:
            want = json.load(fh)
        out.append(("dev-%d" % i, payload, want, want["label"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default=os.path.join(ROOT, "examples"),
                    help="unpacked competition kit (holds examples/reference)")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--per-label", type=int, default=60)
    ap.add_argument("--seeds", default="1000,50000,90000,123456")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    if os.path.isdir(os.path.join(args.kit, "examples", "reference")):
        run(examples(args.kit), "public examples", args.verbose)
    else:
        print("public examples: kit not found at %s (pass --kit)" % args.kit)

    if args.synthetic:
        import adversarial
        import synthetic
        for seed in [int(s) for s in args.seeds.split(",")]:
            run(synthetic.make_suite(args.per_label, seed),
                "synthetic seed %d" % seed, args.verbose)
        run(adversarial.suite(args.per_label), "adversarial traps", args.verbose)


if __name__ == "__main__":
    main()
