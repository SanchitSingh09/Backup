"""Assemble the rendered parts into the film: picture, then a soundtrack under it.

usage:
  python3 3d/assemble_final.py                 # parts in 3d/film_final/parts
  python3 3d/assemble_final.py --allow-missing # assemble what exists (rough cut)

Each part is one shot, encoded by `3d/render_final.sh`.  They are cut together in
shot order with the concat demuxer (stream copy -- no re-encode, no generation loss),
then `3d/sound_bed.py` writes a bed exactly as long as the assembled picture and it is
muxed in as AAC.  Missing shots are named, never silently dropped: with --allow-missing
the film is assembled from what is there and the report says what is not.
"""
import os
import subprocess
import sys

import imageio_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sound_bed import SHOTS  # noqa: E402

FF = imageio_ffmpeg.get_ffmpeg_exe()
PARTS = os.environ.get("FINAL_PARTS") or os.path.join(HERE, "film_final/parts")
OUT = os.environ.get("FINAL_OUT") or os.path.join(ROOT, "THE_LAST_METRO_1080p.mp4")


def present():
    out = []
    for sid, _ in SHOTS:
        path = os.path.join(PARTS, sid + ".mp4")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            out.append(sid)
    return out


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        print(p.stdout[-2000:])
        print(p.stderr[-4000:])
        raise SystemExit("ffmpeg failed: %s" % " ".join(cmd[:4]))
    return p.stdout + p.stderr


def main():
    allow_missing = "--allow-missing" in sys.argv
    have = present()
    missing = [sid for sid, _ in SHOTS if sid not in have]
    print("%d of %d shots rendered%s" % (len(have), len(SHOTS),
                                         (", missing: " + " ".join(missing)) if missing else ""))
    if not have:
        raise SystemExit("nothing to assemble")
    if missing and not allow_missing:
        raise SystemExit("refusing to assemble an incomplete film (use --allow-missing)")

    listfile = os.path.join(PARTS, "_concat.txt")
    with open(listfile, "w") as f:
        for sid in have:
            f.write("file '%s'\n" % os.path.join(PARTS, sid + ".mp4"))

    rough = os.path.join(PARTS, "_picture.mp4")
    run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", listfile, "-c", "copy", "-movflags", "+faststart", rough])
    secs = imageio_ffmpeg.count_frames_and_secs(rough)[1]
    print("picture: %.2f s (%.0f frames at 24 fps)" % (secs, secs * 24))

    bed = os.path.join(PARTS, "_bed.wav")
    subprocess.run([sys.executable, os.path.join(HERE, "sound_bed.py"), bed,
                    "--seconds=%.3f" % secs], check=True)

    run([FF, "-y", "-loglevel", "error", "-i", rough, "-i", bed,
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", OUT])
    print("wrote %s  %.1f MB" % (OUT, os.path.getsize(OUT) / 1e6))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
