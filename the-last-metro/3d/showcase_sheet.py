#!/usr/bin/env python3
"""
Turn a showcase frame directory into the two things worth reviewing: an MP4 you
can watch, and a labelled contact sheet you can read the numbers against.

    python3 3d/showcase_sheet.py creature_asset/_showcase_hero \
        --mp4 creature_asset/CREATURE_SHOWCASE.mp4 \
        --sheet creature_asset/REALISM_QUAD_SHOWCASE.png
"""
import argparse
import os
import subprocess
import sys

import imageio_ffmpeg
from PIL import Image, ImageDraw

# one still per behaviour, taken from the middle of each segment
BEATS = [("idle", 0.8), ("walk", 2.9), ("run", 5.1), ("turn", 7.1),
         ("crawl", 9.0), ("stalk", 11.3), ("settle", 13.0), ("strike", 14.35)]


def video(frames, out, fps=24):
    files = sorted(f for f in os.listdir(frames) if f.endswith(".png"))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-y", "-loglevel", "error", "-framerate", str(fps),
           "-i", os.path.join(frames, "f%04d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17",
           "-preset", "slow", out]
    subprocess.run(cmd, check=True)
    print("wrote %s (%d frames, %.1f s)" % (out, len(files), len(files) / fps))


def sheet(frames, out, cols=4):
    ims = []
    for nm, t in BEATS:
        f = int(round(t * 24))
        p = os.path.join(frames, "f%04d.png" % f)
        if not os.path.exists(p):
            print("  missing %s" % p)
            continue
        ims.append((nm, t, Image.open(p).convert("RGB")))
    if not ims:
        return
    w, h = ims[0][2].size
    sc = 2
    w, h = w * sc, h * sc
    rows = (len(ims) + cols - 1) // cols
    pad = 6
    lab = 18
    W = cols * (w + pad) + pad
    H = rows * (h + lab + pad) + pad
    out_im = Image.new("RGB", (W, H), (12, 12, 14))
    d = ImageDraw.Draw(out_im)
    for i, (nm, t, im) in enumerate(ims):
        r, c = divmod(i, cols)
        x = pad + c * (w + pad)
        y = pad + r * (h + lab + pad)
        out_im.paste(im.resize((w, h), Image.LANCZOS), (x, y))
        d.text((x + 4, y + h + 4), "%s  %.2fs" % (nm.upper(), t),
               fill=(215, 215, 220))
    out_im.save(out)
    print("wrote %s (%dx%d)" % (out, W, H))


def multi(dirs, out, fps=24):
    """one row per behaviour, one column per camera

    The same instant seen from every angle: a foot that looks planted from the
    three-quarter rear is not necessarily planted, and this is the sheet that
    shows it.
    """
    cams = [d for d in dirs if os.path.isdir(d)]
    if not cams:
        return
    rows = []
    for nm, t in BEATS:
        f = int(round(t * fps))
        ims = []
        for d in cams:
            p = os.path.join(d, "f%04d.png" % f)
            if os.path.exists(p):
                ims.append(Image.open(p).convert("RGB"))
            else:
                ims.append(None)
        rows.append((nm, t, ims))
    first = next((i for _, _, ims in rows for i in ims if i), None)
    if first is None:
        return
    w, h = first.size
    sc = 2
    w, h = w * sc, h * sc
    pad, lab = 6, 16
    ncol = len(cams)
    W = pad + ncol * (w + pad)
    H = pad + len(rows) * (h + lab + pad)
    im = Image.new("RGB", (W, H), (10, 10, 12))
    d = ImageDraw.Draw(im)
    for r, (nm, t, ims) in enumerate(rows):
        y = pad + r * (h + lab + pad)
        for c, src in enumerate(ims):
            x = pad + c * (w + pad)
            if src is not None:
                im.paste(src.resize((w, h), Image.LANCZOS), (x, y))
            d.text((x + 3, y + h + 3), "%s  %.2fs" % (nm.upper(), t)
                   if c == 0 else nm.upper(), fill=(210, 210, 215))
    # column titles
    im.save(out)
    print("wrote %s (%dx%d, %d angles)" % (out, W, H, ncol))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames", nargs="+")
    ap.add_argument("--mp4", default=None)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--multi", default=None)
    a = ap.parse_args()
    if a.mp4:
        video(a.frames[0], a.mp4)
    if a.sheet:
        sheet(a.frames[0], a.sheet)
    if a.multi:
        multi(a.frames, a.multi)


if __name__ == "__main__":
    sys.exit(main())
