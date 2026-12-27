#!/usr/bin/env python3
"""Assemble creature asset previews + reference comparison sheet."""
import subprocess, os, glob
from PIL import Image, ImageDraw

FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()
ROOT = "/home/user/the-last-metro"
OUT = os.path.join(ROOT, "3d", "asset_out")
DELIV = os.path.join(ROOT, "creature_asset")
os.makedirs(DELIV, exist_ok=True)

def encode(pattern, out, fps=24, crf=18, size=None):
    files = sorted(glob.glob(os.path.join(OUT, pattern)))
    if not files:
        print("no frames for", pattern); return None
    vf = ["pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    cmd = [FF, "-y", "-framerate", str(fps), "-pattern_type", "glob",
           "-i", os.path.join(OUT, pattern.replace("%04d", "*")),
           "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "slow",
           "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("ENCODE FAIL", pattern, r.stderr[-400:]); return None
    print("encoded", os.path.basename(out), len(files), "frames")
    return out

clips = []
clips.append(encode("tt_*.png", os.path.join(DELIV, "01_turntable.mp4")))
clips.append(encode("stalk_*.png", os.path.join(DELIV, "02_stalk.mp4")))
clips.append(encode("walk_*.png", os.path.join(DELIV, "03_walk.mp4")))
clips.append(encode("lunge_*.png", os.path.join(DELIV, "04_lunge.mp4")))
clips = [c for c in clips if c]

# combined preview
if clips:
    lst = os.path.join(OUT, "list.txt")
    open(lst, "w").write("\n".join(f"file '{c}'" for c in clips) + "\n")
    combined = os.path.join(DELIV, "CREATURE_ASSET_PREVIEW.mp4")
    subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", combined], capture_output=True, check=True)
    print("combined:", combined)

# ---------------- comparison sheet ----------------
ref = os.path.join(ROOT, "uploads", "image-1.png")
front = os.path.join(OUT, "still_180.png")
side = os.path.join(OUT, "still_090.png")

if os.path.exists(ref) and os.path.exists(front):
    W = 1500
    panel_h = 760
    sheet = Image.new("RGB", (W, panel_h + 90), (12, 12, 14))
    d = ImageDraw.Draw(sheet)

    def fit(path, w, h):
        im = Image.open(path).convert("RGB")
        im.thumbnail((w, h), Image.LANCZOS)
        return im

    r_im = fit(ref, 460, panel_h)
    f_im = fit(front, 460, panel_h)
    s_im = fit(side, 460, panel_h)

    xs = [20, 510, 1000]
    for x, im in zip(xs, [r_im, f_im, s_im]):
        yy = 60 + (panel_h - im.height) // 2
        sheet.paste(im, (x, yy))

    labels = ["REFERENCE  (uploaded image-1)", "RECONSTRUCTION  (front)", "RECONSTRUCTION  (profile)"]
    for x, lab in zip(xs, labels):
        d.text((x + 8, 24), lab, fill=(190, 195, 205))

    sheet.save(os.path.join(DELIV, "comparison_sheet.png"))
    print("comparison sheet written")

# copy reusable asset files
for f in ("creature_asset.blend", "creature_asset.glb"):
    src = os.path.join(OUT, f)
    if os.path.exists(src):
        dst = os.path.join(DELIV, f)
        with open(src, "rb") as a, open(dst, "wb") as b:
            b.write(a.read())
        print("copied", f, round(os.path.getsize(dst)/1e6, 2), "MB")
