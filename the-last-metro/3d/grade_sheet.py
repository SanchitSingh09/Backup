"""Evidence images for the reel's exposure grade.

usage:
  python3 3d/grade_sheet.py [pregrade_dir] [graded_dir]

Writes two PNGs next to this file:

  MH_SHOTLIST_480p.png   one frame per shot, graded, labelled `<shot> measured/target`
  MH_GRADE_PLOT.png      the whole reel as a bar chart: before (grey), after (green),
                         target (white tick) -- the picture of "one curve"

Both are read out of the frames themselves, so neither can disagree with the render.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grade_targets import TARGET  # noqa: E402

ROOT = os.path.dirname(HERE)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def shot_frames(directory):
    """{shot: [(mean, path), ...]} in frame order."""
    out = {}
    for path in sorted(glob.glob(os.path.join(directory, "s*_*.png"))):
        sid = os.path.basename(path).split("_")[0]
        grey = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
        out.setdefault(sid, []).append((grey.mean(), path))
    return out


def shotlist(graded, path_out, cols=5, tile=(320, 180)):
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    font = ImageFont.truetype(FONT, 13)
    shots = sorted(graded)
    rows = (len(shots) + cols - 1) // cols
    pad, label_h = 6, 17
    W = cols * (tile[0] + pad) + pad
    H = rows * (tile[1] + label_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (16, 16, 16))
    d = ImageDraw.Draw(sheet)
    for i, sid in enumerate(shots):
        col, row = i % cols, i // cols
        x = pad + col * (tile[0] + pad)
        y = pad + row * (tile[1] + label_h + pad)
        frame = graded[sid][min(1, len(graded[sid]) - 1)][1]
        sheet.paste(Image.open(frame).convert("RGB").resize(tile), (x, y + label_h))
        got = sum(m for m, _ in graded[sid]) / len(graded[sid])
        want = TARGET.get(sid)
        label = "%s  %.1f / %.0f" % (sid, got, want) if want else sid
        d.text((x + 1, y + 2), label, font=font, fill=(235, 235, 235))
    sheet.save(path_out)
    print("wrote", path_out, sheet.size)


def plot(before, after, path_out):
    font = ImageFont.truetype(FONT, 13)
    shots = sorted(after)
    row_h, bar_max, left, right = 22, 200.0, 52, 430
    W, H = right + 190, 34 + row_h * len(shots)
    img = Image.new("RGB", (W, H), (16, 16, 16))
    d = ImageDraw.Draw(img)
    d.text((left, 8), "mean luminance  grey=before  green=after  tick=target",
           font=font, fill=(210, 210, 210))
    for i, sid in enumerate(shots):
        y = 30 + i * row_h
        b = sum(m for m, _ in before.get(sid, [(0, None)])) / max(1, len(before.get(sid, [1])))
        a = sum(m for m, _ in after[sid]) / len(after[sid])
        d.text((6, y + 2), sid, font=font, fill=(200, 200, 200))
        d.rectangle([left, y + 2, left + min(bar_max, b * 2), y + 8], fill=(90, 90, 90))
        d.rectangle([left, y + 10, left + min(bar_max, a * 2), y + 18], fill=(90, 200, 130))
        t = TARGET.get(sid)
        if t:
            tx = left + min(bar_max, t * 2)
            d.line([tx, y, tx, y + 20], fill=(255, 255, 255), width=1)
        d.text((left + bar_max + 8, y + 3), "%.1f -> %.1f (%.0f)"
               % (b, a, t), font=font, fill=(170, 170, 170))
    img.save(path_out)
    print("wrote", path_out, img.size)


if __name__ == "__main__":
    pre = sys.argv[1] if len(sys.argv) > 1 else "/tmp/frames4_pregrade"
    post = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "frames4")
    before, after = shot_frames(pre), shot_frames(post)
    shotlist(after, os.path.join(ROOT, "MH_SHOTLIST_480p.png"))
    plot(before, after, os.path.join(ROOT, "MH_GRADE_PLOT.png"))
