"""Measure a rendered pass against the reel's exposure targets.

usage:
  python3 3d/grade_check.py [frames_dir]        # default: 3d/frames4
  python3 3d/grade_check.py --pairs            # also show the frames themselves

Reads every `<shot>_<frame>.png` in the directory, averages the frames of each
shot into one mean luminance -- the statistic the targets were built from -- and
prints the deviation from `3d/grade_targets.TARGET`.  A shot passes inside
TOL.  Exit status is the number of shots out of tolerance, so a render pass can
be gated on it.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grade_targets import TARGET, TOL, worst_cut  # noqa: E402


def measure(frames_dir):
    per = {}
    for path in sorted(glob.glob(os.path.join(frames_dir, "s*_*.png"))):
        sid = os.path.basename(path).split("_")[0]
        grey = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
        per.setdefault(sid, []).append(grey.mean())
    return per


def report(frames_dir, show_pairs=False):
    per = measure(frames_dir)
    if not per:
        raise SystemExit("no frames in %s" % frames_dir)
    bad = 0
    print("%-4s %8s %8s %7s  %s" % ("shot", "measured", "target", "err", "frames"))
    for sid in sorted(per):
        got = sum(per[sid]) / len(per[sid])
        want = TARGET.get(sid)
        if want is None:
            print("%-4s %8.1f %8s %7s  %s" % (sid, got, "-", "-",
                                              ",".join("%.1f" % m for m in per[sid])))
            continue
        err = got / want - 1.0
        bad += abs(err) > TOL
        print("%-4s %8.1f %8.1f %+6.0f%%  %s%s"
              % (sid, got, want, 100 * err,
                 ",".join("%.1f" % m for m in per[sid]) if show_pairs else "",
                 "" if abs(err) <= TOL else "   <<< out"))
    got = [sum(v) / len(v) for v in per.values()]
    print("\n%d shots, mean %.1f, range %.1f..%.1f (%.2fx), %d out of tolerance (+/-%d%%)"
          % (len(per), sum(got) / len(got), min(got), max(got),
             max(got) / min(got), bad, int(100 * TOL)))
    r, where = worst_cut()
    print("targets: range %.2fx, worst cut %.2fx at %s"
          % (max(TARGET.values()) / min(TARGET.values()), r, where))
    return bad


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    directory = args[0] if args else os.path.join(HERE, "frames4")
    raise SystemExit(report(directory, show_pairs="--pairs" in sys.argv))
