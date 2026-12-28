#!/usr/bin/env python3
"""Build a contact sheet from the rendered take-3 shots (3d/frames3)."""
import glob, os
from PIL import Image, ImageDraw

ROOT = "/home/user/Backup/the-last-metro"
FR = os.path.join(ROOT, "3d/frames3")
OUT = os.path.join(ROOT, "creature_asset/TAKE3_CONTACT_SHEET.png")

picks = []
for shot in ["s1", "s2", "s3", "s4", "s5", "s6"]:
    files = sorted(glob.glob(os.path.join(FR, f"{shot}_*.png")))
    if not files:
        continue
    for frac in (0.25, 0.75):
        picks.append((shot, files[int(len(files) * frac)]))
if not picks:
    raise SystemExit("no frames")

cols = 3
tw, th = 460, 260
rows = (len(picks) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (tw + 12) + 12, rows * (th + 30) + 44), (10, 10, 12))
d = ImageDraw.Draw(sheet)
d.text((14, 12), "THE LAST METRO — TAKE 3 work print: primary GLB creature, "
                 "rig v2, Cycles", fill=(200, 206, 216))
for i, (shot, p) in enumerate(picks):
    im = Image.open(p).convert("RGB")
    im = im.resize((tw, th), Image.LANCZOS)
    x = 12 + (i % cols) * (tw + 12)
    y = 44 + (i // cols) * (th + 30)
    sheet.paste(im, (x, y))
    d.text((x + 4, y + th + 4), f"{shot}  {os.path.basename(p)}", fill=(140, 148, 160))
sheet.save(OUT)
print("wrote", OUT, sheet.size)
