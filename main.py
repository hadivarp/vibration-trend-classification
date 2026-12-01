"""Entrypoint: label a vibration series and estimate when its baseline moved.

Reads one JSON object per `.in` file in MAKEFUN_INPUT_DIR and writes
`{"label": ..., "onset_time": ...}` to the matching `.out` file in
MAKEFUN_OUTPUT_DIR.  The grader runs this as `python3 -P -s /bot/main.py` from
`/`, so the repository is put on the path explicitly and every path used is
absolute.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from classification import classify          # noqa: E402
from preprocessing import prepare            # noqa: E402

SAFE = {"label": "no_change", "onset_time": None}


def analyse(payload):
    """(label, onset) for one parsed input, never raising on odd input."""
    if not isinstance(payload, dict):
        return SAFE["label"], None
    t = payload.get("timestamps")
    v = payload.get("values")
    if not isinstance(t, list) or not isinstance(v, list):
        return SAFE["label"], None
    n = min(len(t), len(v))
    pairs = []
    for i in range(n):
        a, b = t[i], v[i]
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            continue
        if isinstance(a, bool) or isinstance(b, bool):
            continue
        a = float(a)
        b = float(b)
        if a != a or a in (float("inf"), float("-inf")):
            continue
        if b != b or b in (float("inf"), float("-inf")) or b <= 0.0:
            continue
        pairs.append((a, b))
    if len(pairs) < 2:
        return "insufficient_data", None
    pairs.sort(key=lambda p: p[0])
    ts = [p[0] for p in pairs]
    vs = [p[1] for p in pairs]
    label, onset = classify(ts, vs, prepare(ts, vs))
    if onset is not None:
        onset = min(max(float(onset), ts[0]), ts[-1])
        if onset != onset:
            return "no_change", None
    return label, onset


def solve(raw):
    """The answer for one input file's bytes, as a JSON line."""
    try:
        label, onset = analyse(json.loads(raw))
    except Exception:
        label, onset = SAFE["label"], None
    return json.dumps({"label": label, "onset_time": onset},
                      allow_nan=False, separators=(",", ":")) + "\n"


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return 0
    for name in names:
        if not name.endswith(".in"):
            continue
        src = os.path.join(in_dir, name)
        try:
            with open(src, "rb") as fh:
                raw = fh.read().decode("utf-8", "replace")
        except OSError:
            raw = ""
        dst = os.path.join(out_dir, name[:-3] + ".out")
        with open(dst, "w", encoding="utf-8") as fh:
            fh.write(solve(raw))
        try:
            os.chmod(dst, 0o644)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
