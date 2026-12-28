#!/usr/bin/env python3
"""
Assemble the preview cut from per-shot motion frames.

Reads `3d/frames_preview/sXX_*.png` (LMM_FRAMES_PER_SHOT frames per shot, rendered
at 400x225 / 12 spp), lays the shots end to end at a steady frame rate, applies the
same grade chain the delivery uses, and encodes an MP4 with the ffmpeg that ships
inside imageio-ffmpeg (the sandbox has no system ffmpeg).

    python3 3d/preview_cut.py [--fps 4] [--out THE_LAST_METRO_PREVIEW.mp4]

Each shot gets `frames / fps` seconds, so 12 frames at 4 fps is 3 s per shot and
about 72 s for all 24.  This is a *preview*: it samples motion rather than
playing every frame of the 2,808-frame cut.  It exists so the look can be watched
moving instead of inferred from stills.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "3d", "frames_preview")
SEQ = os.path.join(ROOT, "3d", "frames_preview_seq")
SHOTS = ["s%02d" % i for i in range(1, 25)]

GRADE = ("scale=960:540:flags=lanczos,"
         "scale=in_range=full:out_range=tv,"
         "eq=contrast=1.09:saturation=0.90,"
         "vignette=PI/4.6,"
         "noise=alls=5:allf=t+u")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(ROOT, "THE_LAST_METRO_PREVIEW.mp4"))
    a = ap.parse_args()

    try:
        import imageio_ffmpeg
    except ImportError:
        sys.exit("imageio-ffmpeg missing: pip install --break-system-packages imageio-ffmpeg")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    if os.path.isdir(SEQ):
        shutil.rmtree(SEQ)
    os.makedirs(SEQ)

    n, shots_used, missing = 0, [], []
    for s in SHOTS:
        fs = sorted(glob.glob(os.path.join(SRC, s + "_*.png")))
        if not fs:
            missing.append(s)
            continue
        shots_used.append(s)
        for f in fs:
            shutil.copyfile(f, os.path.join(SEQ, "seq_%05d.png" % n))
            n += 1

    if not n:
        sys.exit("no preview frames in %s" % SRC)

    dur = n / a.fps
    print("%d frames from %d shots -> %.1f s at %d fps" % (n, len(shots_used), dur, a.fps))
    if missing:
        print("missing shots:", ", ".join(missing))

    fade_out = max(0.0, dur - 1.0)
    vf = ("%s,fade=t=in:st=0:d=1,fade=t=out:st=%.2f:d=1,format=yuv420p"
          % (GRADE, fade_out))
    cmd = [ffmpeg, "-y", "-framerate", str(a.fps), "-i",
           os.path.join(SEQ, "seq_%05d.png"),
           "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-movflags", "+faststart", a.out]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)
    print("wrote", a.out, "%.1f MB" % (os.path.getsize(a.out) / 1e6))


if __name__ == "__main__":
    main()
