#!/usr/bin/env python3
"""
Assemble a playable clip from frames that are ALREADY on disk, on the film's real
timeline, with the film's existing audio.  No rendering, no re-rendering, and no
existing file is touched: everything is written to new paths.

Timeline: the 24-shot frame counts from the approved cut (24 fps, 2,808 frames,
1:57.00).  For each shot that has frames, its frames are distributed evenly across
that shot's true frame count, so the clip runs at the film's own timing.

    python3 3d/assemble_existing.py --frames 3d/frames_preview \
        --audio THE_LAST_METRO_TAKE4_motion.mp4 \
        --out THE_LAST_METRO_NEWLOOK_TRUE_TIMING.mp4
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# the approved cut's shot lengths, in frames at 24 fps
SHOT_FRAMES = {
    "s01": 108, "s02": 84, "s03": 120, "s04": 132, "s05": 84, "s06": 108,
    "s07": 96, "s08": 132, "s09": 108, "s10": 132, "s11": 96, "s12": 120,
    "s13": 108, "s14": 132, "s15": 96, "s16": 120, "s17": 132, "s18": 144,
    "s19": 120, "s20": 96, "s21": 120, "s22": 132, "s23": 120, "s24": 168,
}
FPS = 24
# frames this dark are fades, not content: s01 opens on a fade from black and
# holding that frame for half the shot put 2 s of black at the head of the cut
NEAR_BLACK = 8.0
GRADE = ("scale=560:316:flags=lanczos,scale=in_range=full:out_range=tv,"
         "eq=contrast=1.09:saturation=0.90,vignette=PI/4.6,noise=alls=5:allf=t+u")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=os.path.join(ROOT, "3d", "frames_preview"))
    ap.add_argument("--audio", default=os.path.join(ROOT, "THE_LAST_METRO_TAKE4_motion.mp4"))
    ap.add_argument("--out", default=os.path.join(ROOT, "THE_LAST_METRO_NEWLOOK_TRUE_TIMING.mp4"))
    a = ap.parse_args()

    try:
        import imageio_ffmpeg
    except ImportError:
        sys.exit("imageio-ffmpeg missing: pip install --break-system-packages imageio-ffmpeg")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    tmp = os.path.join(ROOT, "3d", "_assemble_tmp")
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)

    written, covered = 0, []
    for sid, real in SHOT_FRAMES.items():
        fs = sorted(glob.glob(os.path.join(a.frames, sid + "_*.png")))
        if not fs:
            break                      # timeline is contiguous: stop at the gap
        covered.append(sid)
        src = [Image.open(f).convert("RGB") for f in fs]
        bright = [im for im in src
                  if ImageStat.Stat(im.convert("L")).mean[0] >= NEAR_BLACK]
        if bright:
            if len(bright) != len(src):
                print("  %s: dropped %d near-black fade frame(s)"
                      % (sid, len(src) - len(bright)))
            src = bright
        for i in range(real):
            src[min(len(src) - 1, i * len(src) // real)].save(
                os.path.join(tmp, "%05d.png" % written))
            written += 1

    if not written:
        sys.exit("no frames found in %s" % a.frames)

    secs = written / FPS
    print("covered %s -> %d frames = %.2f s at %d fps"
          % (",".join(covered), written, secs, FPS))
    print("shots on disk but not used:", ", ".join(
        s for s in SHOT_FRAMES if s not in covered) or "none")

    cmd = [ffmpeg, "-y",
           "-framerate", str(FPS), "-i", os.path.join(tmp, "%05d.png"),
           "-ss", "0", "-t", "%.3f" % secs, "-i", a.audio,
           "-map", "0:v:0", "-map", "1:a:0",
           "-vf", GRADE, "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           # x264 picks 4:4:4 from RGB input, which browsers refuse to decode
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.0",
           "-c:a", "aac", "-b:a", "192k", "-shortest",
           "-movflags", "+faststart", a.out]
    subprocess.run(cmd, check=True)
    print("wrote %s  %.1f MB" % (a.out, os.path.getsize(a.out) / 1e6))
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
