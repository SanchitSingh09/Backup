#!/usr/bin/env python3
"""
Build the master-quality contact sheet from the hero-frame render.

Reads `3d/frames_master/sXX_*.png` (one 1280x720 frame per shot) and writes
`creature_asset/MASTER_CONTACT_SHEET.png` — a 4x6 sheet of 640x360 halves, which
is large enough to judge grain and detail without being a 100 MB image.

    python3 3d/master_sheet.py [--full]

`--full` writes each shot at 1280x720 in the sheet (2456x4400 px, slow to open).
Reports which shots are still missing so it is obvious how far the render got.
"""
import glob
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "3d", "frames_master")
OUT = os.path.join(ROOT, "creature_asset", "MASTER_CONTACT_SHEET.png")
SHOTS = ["s%02d" % i for i in range(1, 25)]


def main():
    full = "--full" in sys.argv
    tile = (1280, 720) if full else (640, 360)
    rows, missing = [], []
    for s in SHOTS:
        fs = sorted(glob.glob(os.path.join(SRC, s + "_*.png")))
        if not fs:
            missing.append(s)
            continue
        rows.append((Image.open(fs[-1]).convert("RGB").resize(tile, Image.LANCZOS), s))

    if not rows:
        raise SystemExit("no master frames yet in %s" % SRC)

    cols = 4
    nrows = (len(rows) + cols - 1) // cols
    w, h = tile
    pad = 10
    sheet = Image.new("RGB", (w * cols + pad * (cols + 1),
                              (h + 26) * nrows + 40), (8, 8, 10))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 10), "THE LAST METRO — hero master frames  1280x720 / 32 spp  "
                      "(%d of 24)" % len(rows), fill=(210, 218, 230))
    for i, (im, s) in enumerate(rows):
        x = pad + (i % cols) * (w + pad)
        y = 40 + (i // cols) * (h + 26)
        sheet.paste(im, (x, y))
        d.text((x + 2, y - 14), s, fill=(190, 225, 190))
    sheet.save(OUT)
    print("wrote %s  %s" % (OUT, sheet.size))
    if missing:
        print("missing:", ", ".join(missing))


if __name__ == "__main__":
    main()
