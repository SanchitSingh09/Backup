"""Derive stand-in normal and roughness maps from the colour maps Rocketbox actually shipped.

The FBX files reference seven maps each; three were shipped (body.jpg, head.jpg, opacity.png).  The
crowd renders flat because the missing ones were never supplied (§139).  Nothing can recover the
originals, but a colour atlas carries a lot of *height* information -- seams, fabric weave, hair,
lips -- and a luminance-to-height conversion recovers some of it as relief.

This is explicitly a stand-in and is named as one: the maps land next to the colour maps as
`<part>_normal.png` and `<part>_rough.png`, and any avatar that later gains real maps should simply
have these deleted, because the wiring prefers real files over derived ones when both exist.

    python3 3d/make_pax_maps.py            # every avatar folder that lacks them
    python3 3d/make_pax_maps.py --force    # regenerate
"""
import math
import os
import sys

from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "creature_asset", "avatars"))
SIZE = 512          # plenty at the distances the crowd is seen at, and keeps the repo small
RELIEF = 2.2        # how strongly luminance is read as height; tuned by looking, not by theory


def _height(path):
    im = Image.open(path).convert("L").resize((SIZE, SIZE), Image.LANCZOS)
    return im.filter(ImageFilter.GaussianBlur(1.1))


def normal_from_height(h):
    px = h.load()
    out = Image.new("RGB", (SIZE, SIZE))
    o = out.load()
    for y in range(SIZE):
        y0, y1 = max(0, y - 1), min(SIZE - 1, y + 1)
        for x in range(SIZE):
            x0, x1 = max(0, x - 1), min(SIZE - 1, x + 1)
            dx = (px[x1, y] - px[x0, y]) / 255.0
            dy = (px[x, y1] - px[x, y0]) / 255.0
            nx, ny, nz = -dx * RELIEF, -dy * RELIEF, 1.0
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            o[x, y] = (int((nx / ln * 0.5 + 0.5) * 255),
                       int((ny / ln * 0.5 + 0.5) * 255),
                       int((nz / ln * 0.5 + 0.5) * 255))
    return out


def rough_from_colour(path):
    im = Image.open(path).convert("L").resize((SIZE, SIZE), Image.LANCZOS)
    # Let it stay a look decision rather than a lie: skin sits around 0.55, dark fabric and hair
    # read glossier, and nothing goes fully mirror or fully matte.
    lut = [int(max(0.28, min(0.72, 0.66 - 0.34 * (v / 255.0))) * 255) for v in range(256)]
    return im.point(lut).convert("RGB")


def main(force=False):
    made = skipped = 0
    for name in sorted(os.listdir(ROOT)):
        folder = os.path.join(ROOT, name)
        if not os.path.isdir(folder):
            continue
        for part in ("body", "head"):
            src = os.path.join(folder, part + ".jpg")
            if not os.path.exists(src):
                continue
            nmap = os.path.join(folder, part + "_normal.png")
            rmap = os.path.join(folder, part + "_rough.png")
            if force or not os.path.exists(nmap):
                h = _height(src)
                normal_from_height(h).save(nmap, optimize=True)
                made += 1
            else:
                skipped += 1
            if force or not os.path.exists(rmap):
                rough_from_colour(src).save(rmap, optimize=True)
                made += 1
    print("[maps] %d generated, %d already present, under %s" % (made, skipped, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(force="--force" in sys.argv))
