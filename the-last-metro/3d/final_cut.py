#!/usr/bin/env python3
"""
Assemble the final showcase: cards, per-behaviour captions, the two deformation
tests, and the measured numbers.  Facts only -- every figure on screen comes from
validate_quad.py or the tables in CREATURE_PIPELINE_STATUS.md.
"""
import glob
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540          # cards and output
CAP = 62                 # caption band height
FPS = 24

CAPTIONS = {
    "idle":   "IDLE   breathing bob 11.6 mm",
    "walk":   "WALK   0.37 m/s, four-beat",
    "run":    "RUN   0.73 m/s, 99 frames airborne",
    "turn":   "TURN   0.30 m radius, at the ceiling cadence",
    "crawl":  "CRAWL   0.15 m/s, belly lowest here",
    "stalk":  "STALK   0.27 m/s, head carried low",
    "settle": "SETTLE   weight shifted back",
    "strike": "STRIKE   0.19 m reach",
}

NUMBERS = [
    ("slide while planted", "21.1 mm   both inside blends"),
    ("planted foot off floor", "4.8 mm"),
    ("torso through the floor", "never: +12.5 mm minimum"),
    ("tail through the floor", "never: +5.8 mm minimum"),
    ("chain strain", "0.95 of length"),
    ("worst edge stretch", "3.9 : 1   at the strike"),
]

LIMITS = [
    "no joint loops: the shoulder takes 3.9:1, visible on close inspection",
    "claw tips reach 50 mm below the sole plane; that is contact, not burial",
    "a full raised strike is impossible at 0.53 m of height; it stays a lunge",
]


def font(sz, bold=False):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"
              % ("-Bold" if bold else ""),
              "/usr/share/fonts/truetype/liberation/LiberationSans%s.ttf"
              % ("-Bold" if bold else "")):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


F_TITLE, F_SUB = font(40, True), font(17)
F_CAP, F_SM, F_MONO = font(19, False), font(14), font(15)


def card_title():
    im = Image.new("RGB", (W, H), (10, 11, 13))
    d = ImageDraw.Draw(im)
    d.text((60, 196), "THE LAST METRO", font=F_TITLE, fill=(226, 228, 232))
    d.line([(62, 250), (250, 250)], fill=(120, 128, 140), width=2)
    d.text((60, 268), "creature study 01", font=F_SUB, fill=(150, 158, 170))
    d.text((60, 296), "scanned mesh, 25-bone rig, eight behaviours, 14.9 s",
           font=F_SM, fill=(120, 128, 140))
    return im


def card_end():
    im = Image.new("RGB", (W, H), (10, 11, 13))
    d = ImageDraw.Draw(im)
    d.text((60, 54), "MEASURED", font=F_TITLE, fill=(226, 228, 232))
    d.line([(62, 108), (196, 108)], fill=(120, 128, 140), width=2)
    for i, (k, v) in enumerate(NUMBERS):
        y = 140 + i * 30
        d.text((60, y), k, font=F_MONO, fill=(140, 148, 160))
        d.text((300, y), v, font=F_MONO, fill=(215, 218, 224))
    d.text((60, 356), "WHAT IS STILL WRONG", font=F_SM, fill=(150, 158, 170))
    for i, line in enumerate(LIMITS):
        d.text((60, 380 + i * 24), "- " + line, font=F_SM, fill=(120, 128, 140))
    return im


def caption_frame(src, text, small=None):
    base = Image.open(src).convert("RGB").resize((W, H - CAP), Image.LANCZOS)
    im = Image.new("RGB", (W, H), (8, 9, 11))
    im.paste(base, (0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H - CAP, W, H], fill=(8, 9, 11))
    d.text((34, H - CAP + 12), text, font=F_CAP, fill=(228, 231, 236))
    if small:
        d.text((34, H - CAP + 36), small, font=F_SM, fill=(112, 120, 132))
    return im


def main():
    root = "/home/user/Backup/the-last-metro/creature_asset"
    tmp = "/tmp/cut"
    os.makedirs(tmp, exist_ok=True)
    for f in glob.glob(os.path.join(tmp, "*.png")):
        os.remove(f)

    n = 0
    def put(img, count=1):
        nonlocal n
        for _ in range(count):
            img.save(os.path.join(tmp, "c%05d.png" % n))
            n += 1

    put(card_title(), 2 * FPS)

    # hero pass with per-behaviour captions
    hero = os.path.join(root, "_final_hero_960")
    if not glob.glob(os.path.join(hero, "f*.png")):
        hero = os.path.join(root, "_final_hero")
    tl = {}
    with open(os.path.join(hero, "timeline.txt")) as fh:
        for line in fh:
            m = re.match(r"(\d+)\s+([\d.]+)\s*s\s+(\w+)", line)
            if m:
                tl[int(m.group(1))] = m.group(3)
    for f in sorted(glob.glob(os.path.join(hero, "f*.png"))):
        idx = int(re.search(r"f(\d+)\.png", f).group(1))
        beat = tl.get(idx, "idle")
        put(caption_frame(f, CAPTIONS[beat]), 1)

    put(caption_frame(sorted(glob.glob(os.path.join(
        root, "_final_shoulder", "f*.png")))[0],
        "DEFORMATION TEST   foreleg shoulder, mid-run",
        "no joint loops: this joint does the work of a whole shoulder girdle"),
        2 * FPS)
    for f in sorted(glob.glob(os.path.join(root, "_final_shoulder", "f*.png"))):
        put(caption_frame(f, "DEFORMATION TEST   foreleg shoulder, mid-run"), 1)
    for f in sorted(glob.glob(os.path.join(root, "_final_hip", "f*.png"))):
        put(caption_frame(f, "DEFORMATION TEST   hip through the turn"), 1)

    put(card_end(), 4 * FPS)

    out = os.path.join(root, "CREATURE_FINAL_SHOWCASE.mp4")
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [exe, "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "c%05d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17",
           "-preset", "slow", out]
    subprocess.run(cmd, check=True, capture_output=True)
    print("wrote %s  (%d frames, %.1f s)" % (out, n, n / FPS))


if __name__ == "__main__":
    sys.exit(main())
