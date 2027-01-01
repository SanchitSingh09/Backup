"""Final exposure calibration, done on the delivered pixels instead of at render time.

The `EXPOSURE` table in `film4.py` was solved at 400x225 with 3 samples, because that is
what the blocking pass could afford.  It does not transfer exactly: the first 1080p frame
of s01 measures **58.1**, where the same shot measured **52.4** at blocking resolution.
Sampling changes how much noise the tone-mapper eats, and the noise sits mostly in the
shoulder, so 16 samples comes out brighter than 3.

Rather than re-render a 4-day pass to correct 11 %, the correction is applied to the parts,
where measuring is cheap: decode a sample of each part's frames, take the mean, and scale
the luma by target/measured.  That is one lookup per frame, no generation loss beyond the
single re-encode, and it is calibrated on the pixels that will actually be delivered.

usage:
  python3 3d/grade_post.py <parts_dir> <out_dir>     # write graded copies of every part
  python3 3d/grade_post.py <parts_dir> --report      # measure only
"""
import glob
import json
import os
import re
import subprocess
import sys

import imageio_ffmpeg
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grade_targets import TARGET, TOL  # noqa: E402

FF = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_EVERY = 6          # frames sampled per part when measuring


def shot_order():
    return re.findall(r'\("(s\d\d)",\s*\w+,\s*(\d+)\)', open(os.path.join(HERE, "film4.py")).read())


def measure_part(path, every=SAMPLE_EVERY, width=256, height=144):
    """Mean luma of every `every`-th frame, decoded small and greyscale."""
    # a part short enough to have no frame matching `every` still has to be measurable
    cmd = [FF, "-loglevel", "error", "-i", path,
           "-vf", "select='not(mod(n\\,%d))',scale=%d:%d" % (max(1, every), width, height),
           "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    if len(raw) < width * height and every > 1:      # short part: take every frame
        return measure_part(path, every=1, width=width, height=height)
    frame_bytes = width * height
    n = len(raw) // frame_bytes
    if not n:
        return 0.0, 0
    a = np.frombuffer(raw[:n * frame_bytes], dtype=np.uint8).reshape(n, frame_bytes)
    return float(a.mean()), n


def grade_part(src, dst, k):
    """One luma scale about the 16-count pedestal, clamped; chroma untouched.

    The pedestal matters: scaling raw Y by k also scales the 16-count black level, which
    lands 6-7 % dark.  Measured on s01: raw scale -> 45.7, pedestal-aware -> 48.6 for a
    49.2 target.
    """
    lut = "clip((val-16)*%.4f+16\\,16\\,235)" % k
    cmd = [FF, "-y", "-loglevel", "error", "-i", src,
           "-vf", "lutyuv=y='%s'" % lut,
           "-c:v", "libx264", "-preset", "medium", "-crf", "16",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("grade failed on %s: %s" % (src, p.stderr[-800:]))


def main():
    parts = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") \
        else os.path.join(HERE, "film_final/parts")
    report_only = "--report" in sys.argv
    out = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") \
        else os.path.join(parts, "graded")
    if not report_only:
        os.makedirs(out, exist_ok=True)

    rows, worst = [], 0.0
    for sid, _ in shot_order():
        src = os.path.join(parts, sid + ".mp4")
        if not os.path.exists(src):
            continue
        got, n = measure_part(src)
        want = TARGET.get(sid, got)
        k = want / got if got else 1.0
        err = got / want - 1.0
        worst = max(worst, abs(err))
        rows.append({"shot": sid, "measured": round(got, 1), "target": want,
                     "gain": round(k, 4), "err": round(err, 3), "sampled": n})
        print("%s  measured %6.1f  target %5.1f  %+5.0f%%  gain x%.3f  (%d frames sampled)"
              % (sid, got, want, 100 * err, k, n))
        if report_only or abs(err) <= 0.005:
            continue
        dst = os.path.join(out, sid + ".mp4")
        grade_part(src, dst, k)
        for _ in range(2):                     # measure the correction, not the intent
            got2, _n = measure_part(dst)
            err2 = got2 / want - 1.0
            if abs(err2) <= 0.02:
                break
            k *= want / got2
            grade_part(src, dst, k)
        got3, _n = measure_part(dst)
        print("      graded -> %6.1f  (%+4.0f%% vs target, gain x%.3f)"
              % (got3, 100 * (got3 / want - 1.0), k))

    print("\nworst deviation from target (pre-correction): %+.0f%%" % (100 * worst))
    with open(os.path.join(parts, "_post_grade.json"), "w") as f:
        json.dump(rows, f, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
