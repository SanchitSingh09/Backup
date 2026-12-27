#!/usr/bin/env python3
"""
Assemble the creature asset deliverables from rendered frame folders:
  01_turntable_360.mp4   48f @24fps   full 360 turntable
  02_stalk.mp4 / 03_walk.mp4 / 04_lunge.mp4   movement tests
  CREATURE_ASSET_PREVIEW.mp4            all four clips in sequence
  TURNTABLE_CONTACT_SHEET.png           8-angle sheet vs. the supplied concept
"""
import subprocess, os, glob, json
from PIL import Image, ImageDraw

ROOT = "/home/user/Backup/the-last-metro"
AO = os.path.join(ROOT, "3d/asset_out")
DELIV = os.path.join(ROOT, "creature_asset")
FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()

os.makedirs(DELIV, exist_ok=True)


def encode(folder, out, fps=24, crf=17):
    files = sorted(glob.glob(os.path.join(AO, folder, "f_*.png")))
    if not files:
        print("no frames in", folder)
        return None
    cmd = [FF, "-y", "-framerate", str(fps), "-pattern_type", "glob",
           "-i", os.path.join(AO, folder, "f_*.png"),
           "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
           "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print("encode failed", folder, r.stderr[-300:])
        return None
    print("encoded", os.path.basename(out), len(files), "frames")
    return out


clips = []
clips.append(encode("turntable", os.path.join(DELIV, "01_turntable_360.mp4")))
clips.append(encode("stalk", os.path.join(DELIV, "02_stalk.mp4")))
clips.append(encode("walk", os.path.join(DELIV, "03_walk.mp4")))
clips.append(encode("lunge", os.path.join(DELIV, "04_lunge.mp4")))
clips = [c for c in clips if c]

if clips:
    lst = os.path.join(AO, "clips.txt")
    open(lst, "w").write("\n".join(f"file '{c}'" for c in clips) + "\n")
    prev = os.path.join(DELIV, "CREATURE_ASSET_PREVIEW.mp4")
    subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", prev], capture_output=True, check=True)
    print("preview:", prev, round(os.path.getsize(prev) / 1e6, 2), "MB")

# ------------------------------------------------------------ contact sheet
frames = sorted(glob.glob(os.path.join(AO, "contact", "c_*.png")))
if frames:
    tiles = []
    for p in frames:
        im = Image.open(p).convert("RGB")
        im.thumbnail((360, 450), Image.LANCZOS)
        tiles.append((os.path.basename(p)[2:5] + "deg", im))
    ref = os.path.join(ROOT, "uploads/image-1.png")
    W = 4 * 370 + 30
    H = 2 * 470 + 110
    sheet = Image.new("RGB", (W, H), (10, 10, 12))
    d = ImageDraw.Draw(sheet)
    d.text((16, 12), "THE LAST METRO - primary creature, rig v2 turntable "
                     "(uploaded GLB, unchanged anatomy / textures)", fill=(198, 204, 214))
    for i, (lab, im) in enumerate(tiles):
        x = 20 + (i % 4) * 370
        y = 44 + (i // 4) * 470
        sheet.paste(im, (x, y))
        d.text((x + 4, y - 14), lab, fill=(150, 156, 166))
    if os.path.exists(ref):
        r = Image.open(ref).convert("RGB")
        r.thumbnail((300, 380), Image.LANCZOS)
        sheet.paste(r, (W - 330, H - 400))
        d.text((W - 330, H - 416), "supplied concept", fill=(150, 156, 166))
    out = os.path.join(DELIV, "TURNTABLE_CONTACT_SHEET.png")
    sheet.save(out)
    print("contact sheet:", out)
print("ASSEMBLY DONE")
