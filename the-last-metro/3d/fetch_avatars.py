#!/usr/bin/env python3
"""
Fetch CC0/MIT human avatars for THE LAST METRO.

Source: github.com/microsoft/Microsoft-Rocketbox — 3ds Max Biped avatars,
MIT licensed (see `avatars/README.md`).  Each avatar is a single skinned mesh
(4k verts, body + head + hair-card materials) on an 80-bone Biped rig with
2048² body/head/opacity texture sets.

Downloads via the GitHub blob API (raw.githubusercontent is not reachable from
this sandbox), converts the 12–17 MB TGAs to compact JPEG/PNG at 1024² so the
repository stays small, and leaves `creature_asset/avatars/<Name>/` with:

    <Name>.fbx      body + rig
    body.jpg        body colour    (1024², JPEG q88)
    head.jpg        head colour    (1024², JPEG q92)
    opacity.png     hair-card mask (512²,  RGBA)

usage:
  python3 fetch_avatars.py                 # the standard metro crowd
  python3 fetch_avatars.py Male_Adult_02   # specific avatars
"""
import bpy, sys, os, json, base64, subprocess

REPO = "microsoft/Microsoft-Rocketbox"
ROOT = "/home/user/Backup/the-last-metro/creature_asset/avatars"
CACHE = "/tmp/rb_cache"
DEFAULT = ["Male_Adult_01", "Male_Adult_04", "Male_Adult_09", "Female_Adult_01",
           "Female_Adult_03", "Female_Adult_07", "Business_Male_01",
           "Business_Female_02"]


def tree():
    path = os.path.join(CACHE, "tree.json")
    if os.path.exists(path):
        return json.load(open(path))
    out = subprocess.run(["gh", "api",
                          "repos/%s/git/trees/HEAD?recursive=1" % REPO],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    os.makedirs(CACHE, exist_ok=True)
    json.dump(d, open(path, "w"))
    return d


def blob(sha, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    raw = subprocess.run(["gh", "api",
                          "repos/%s/git/blobs/%s" % (REPO, sha),
                          "--jq", ".content"],
                         capture_output=True, check=True).stdout
    with open(dest, "wb") as f:
        f.write(base64.b64decode(raw))
    return dest


def convert(src, dest, size, fmt, quality=90, channels=4):
    im = bpy.data.images.load(src)
    im.scale(size, size)
    if fmt == "JPEG" and channels == 3:
        im.file_format = "JPEG"
        bpy.context.scene.render.image_settings.quality = quality
    else:
        im.file_format = "PNG"
    im.filepath_raw = dest
    im.save()
    bpy.data.images.remove(im)
    return dest


def fetch(folder, name, entries):
    fbx = entries.get("%s/Export/%s.fbx" % (folder, name))
    if not fbx:
        print("  !! no fbx for", folder, name)
        return False
    out = os.path.join(ROOT, name)
    os.makedirs(out, exist_ok=True)
    blob(fbx["sha"], os.path.join(CACHE, name + ".fbx"))
    tex = {}
    for role in ("body_color", "head_color", "opacity_color"):
        hit = next((p for p in entries if p.startswith(folder + "/Textures/")
                    and p.endswith("_" + role + ".tga")), None)
        if not hit:
            print("  !! missing", role)
            continue
        tmp = blob(entries[hit]["sha"], os.path.join(CACHE, os.path.basename(hit)))
        tex[role] = tmp

    # the fbx keeps its own folder-local reference to ../Textures/*.tga, so copy
    # the fbx next to the converted maps and let avatars.py drive the materials
    dst_fbx = os.path.join(out, name + ".fbx")
    if not os.path.exists(dst_fbx):
        with open(os.path.join(CACHE, name + ".fbx"), "rb") as s, open(dst_fbx, "wb") as d:
            d.write(s.read())
    if "body_color" in tex:
        convert(tex["body_color"], os.path.join(out, "body.jpg"), 1024, "JPEG", 88, 3)
    if "head_color" in tex:
        convert(tex["head_color"], os.path.join(out, "head.jpg"), 1024, "JPEG", 92, 3)
    if "opacity_color" in tex:
        convert(tex["opacity_color"], os.path.join(out, "opacity.png"), 512, "PNG")
    print("  ok", name, sorted(os.listdir(out)))
    return True


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith("-")] or DEFAULT
    d = tree()
    entries = {t["path"]: t for t in d["tree"] if t["type"] == "blob"}
    entries_f = {p: v for p, v in entries.items()}
    ok = 0
    for name in wanted:
        for kind in ("Adults/", "Professions/"):
            key = "Assets/Avatars/%s%s" % (kind, name)
            if key + "/Export/%s.fbx" % name in entries:
                if fetch(key, name, entries_f):
                    ok += 1
                break
        else:
            print("  !! unknown avatar", name)
    os.makedirs(ROOT, exist_ok=True)
    readme = os.path.join(ROOT, "README.md")
    if not os.path.exists(readme):
        open(readme, "w").write(
            "# Avatars\n\n"
            "Passenger base meshes from [microsoft/Microsoft-Rocketbox]"
            "(https://github.com/microsoft/Microsoft-Rocketbox) — MIT licensed,\n"
            "3ds Max Biped rigs, single skinned mesh per character.\n\n"
            "`fetch_avatars.py` downloads them and rescales the 2048² TGA maps to\n"
            "1024² JPEG (`body.jpg`, `head.jpg`) and a 512² PNG hair mask\n"
            "(`opacity.png`) so the repository stays small. Re-run it to restore\n"
            "the folder after a clean checkout.\n")
    print("fetched %d/%d avatars into %s" % (ok, len(wanted), ROOT))


main()
