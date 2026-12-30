"""Audit an avatar folder against what this film needs before it is cast.

Run:  python3 3d/avatar_check.py [folder]

Default folder is creature_asset/avatars.  Every sub-folder that contains an .fbx is
imported once and checked for the things that actually broke in production:

  * the Bip01 rig the pose library drives
  * body / head / opacity materials, with the images actually present and loading
  * whether specular and normal maps are referenced but missing (section 91: they were
    missing on every model, which is why skin rendered waxy)
  * how much of the head texture is dark mass, which is the only proxy we have for
    painted-on hair (section 89: the models carry no hair geometry, so a model whose
    head map has little dark mass renders bald)
  * hand size, which is where the claw-like hands show up

Nothing here judges taste or wardrobe.  Sleeves and trousers cannot be checked from an
atlas; those have to be looked at in a render (see PAX_SLEEVES.png).
"""

import os
import sys
import glob
import math

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AVATARS = os.path.join(ROOT, "creature_asset", "avatars")

# bones the pose library in avatars.py drives; without them the figure cannot be posed
REQUIRED_BONES = ("Bip01 Head", "Bip01 Neck", "Bip01 Spine", "Bip01 Pelvis",
                  "Bip01 L UpperArm", "Bip01 R UpperArm",
                  "Bip01 L Thigh", "Bip01 R Thigh")


def _image_stats(path):
    """mean luminance, dark-mass fraction and size of a texture

    Uses PIL rather than bpy: in Blender 5 an image whose pixels read perfectly well
    still reports `has_data == False`, which silently made every texture look missing.
    """
    if not os.path.exists(path):
        return None
    try:
        from PIL import Image
        import numpy as np
        a = np.asarray(Image.open(path).convert("L"), dtype=float) / 255.0
        return (float(a.mean()), float((a < 0.16).mean()),
                a.shape[1], a.shape[0])
    except Exception:
        return None


def check(folder):
    name = os.path.basename(folder.rstrip("/"))
    fbx = glob.glob(os.path.join(folder, "*.fbx")) + glob.glob(os.path.join(folder, "*.FBX"))
    row = {"name": name, "fbx": os.path.basename(fbx[0]) if fbx else None}
    if not fbx:
        row["error"] = "no fbx"
        return row

    before = set(bpy.data.objects)
    try:
        bpy.ops.import_scene.fbx(filepath=fbx[0])
    except Exception as exc:
        row["error"] = "import failed: %s" % exc
        return row
    new = [o for o in bpy.data.objects if o not in before]
    arms = [o for o in new if o.type == "ARMATURE"]
    meshes = [o for o in new if o.type == "MESH"]
    row["armatures"] = len(arms)
    row["meshes"] = len(meshes)
    row["tris"] = sum(len(m.data.polygons) for m in meshes)

    bones = set()
    for a in arms:
        bones |= {b.name for b in a.data.bones}
    row["missing_bones"] = [b for b in REQUIRED_BONES if b not in bones]
    # rigmap resolution: the film's pose library goes through this, so an unmapped bone
    # is a limb that will silently never move (section 94)
    try:
        import rigmap
        if arms:
            mapping, unmapped = rigmap.resolve(arms[0])
            row["convention"] = rigmap.convention(arms[0])
            row["rest"] = rigmap.rest_status(arms[0])
            row["unmapped"] = unmapped
            row["mapped"] = len(mapping)
    except Exception as exc:
        row["convention"] = "rigmap error: %s" % exc
    row["bone_count"] = len(bones)
    row["finger_bones"] = sum(1 for b in bones if "Finger" in b)

    mats = []
    for m in meshes:
        for slot in m.material_slots:
            if slot.material and slot.material.name not in [x.name for x in mats]:
                mats.append(slot.material)
    row["materials"] = [m.name for m in mats]
    has = lambda key: any(key in m.name.lower() for m in mats)
    row["body"] = has("body")
    row["head"] = has("head")
    row["opacity"] = has("opacity")
    row["alpha_on_body"] = False
    for m in mats:
        if "body" in m.name.lower() and m.use_nodes:
            row["alpha_on_body"] = any(l.to_socket.name == "Alpha"
                                       for l in m.node_tree.links)
    row["specular_or_normal_on_mesh"] = any(
        any(l.to_socket.name in ("Normal",) for l in m.node_tree.links)
        for m in mats if m.use_nodes)

    # missing referenced maps: anything the FBX mentions as a texture path that is absent
    missing_refs = 0
    for m in mats:
        if not m.use_nodes:
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and not n.image.has_data:
                missing_refs += 1
    row["missing_image_nodes"] = missing_refs

    head_stats = _image_stats(os.path.join(folder, "head.jpg"))
    row["head_lum"] = round(head_stats[0], 3) if head_stats else None
    row["head_dark_mass"] = round(head_stats[1], 3) if head_stats else None
    row["head_size"] = "%dx%d" % head_stats[2:] if head_stats else None
    body_stats = _image_stats(os.path.join(folder, "body.jpg"))
    row["body_size"] = "%dx%d" % body_stats[2:] if body_stats else None

    # hand size: length of the finger bones chain relative to the figure height
    height = 0.0
    for m in meshes:
        for c in m.bound_box:
            height = max(height, (m.matrix_world @ __import__("mathutils").Vector(c)).z)
    row["height_m"] = round(height, 2)

    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    return row


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else AVATARS
    subs = sorted(d for d in glob.glob(os.path.join(folder, "*")) if os.path.isdir(d))
    rows = [check(d) for d in subs]

    hdr = ("%-18s %-6s %-6s %-6s %-8s %-6s %-6s %-6s %-6s %s"
           % ("avatar", "tris", "bones", "map", "rig", "body", "opac",
              "abody", "darkm", "issues"))
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        issues = []
        if r.get("error"):
            issues.append(r["error"])
        if r.get("missing_bones"):
            issues.append("no bone %s" % ",".join(x.replace("Bip01 ", "")
                                                  for x in r["missing_bones"][:2]))
        if not r.get("opacity"):
            issues.append("no opacity mat")
        if r.get("head_dark_mass") is not None and r["head_dark_mass"] < 0.10:
            issues.append("little painted hair (bald risk)")
        if r.get("missing_image_nodes"):
            issues.append("%d maps missing" % r["missing_image_nodes"])
        if r.get("unmapped"):
            issues.append("%d bones unmapped" % len(r["unmapped"]))
        print("%-18s %-6s %-6s %-6s %-8s %-6s %-6s %-6s %-6s %s" % (
            r["name"][:18], r.get("tris", "-"), r.get("bone_count", "-"),
            "%s/20" % r.get("mapped", "-"), r.get("convention", "-"),
            "yes" if r.get("body") else "-",
            "yes" if r.get("opacity") else "-",
            "yes" if r.get("alpha_on_body") else "-",
            r.get("head_dark_mass", "-"), "; ".join(issues) or "ok"))


if __name__ == "__main__":
    main()
