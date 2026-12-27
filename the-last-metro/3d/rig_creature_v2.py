"""
THE LAST METRO — creature rig v2  (skeleton rebuilt from geometry)

WHY THIS EXISTS
---------------
`rig_tripo.py` (previous session) left a skeleton whose limb chains are
degenerate.  Measured on `creature_rigged.glb`:

    arm_L_1..4 : 4 cm long, all bunched at (1.54, 0.65, 1.0)
    tent_1_* / tent_2_* : identical 10 cm chains
    -> arm + tentacle geometry ended up weighted to the spine, so the creature
       could not be posed at all.  That is where the previous workflow stopped.

This script rebuilds the skeleton from the geometry the asset already has.
Nothing about the sculpt changes: same vertices, UVs, single PBR material,
same textures, same proportions.  Only bones + skin weights are written.

METHOD
  1. weld coincident verts (the Tripo export is an unwelded triangle soup:
     72 135 verts / mean degree 5.3 / several shells -> geodesics were dead)
  2. normalise: height 3.5 m, base on z=0, torso centred on the origin
  3. one Dijkstra pass over the mesh surface from a torso root vertex gives
     a geodesic field + predecessor tree
  4. extremities = far geodesic maxima (claw tips, tentacle tips, tail fin,
     skull tip); paths that share >50 % of their vertices are one limb
  5. bone chains = those shortest surface paths, re-centred onto the local
     medial axis and arc-length resampled
  6. skinning = geodesic Voronoi candidate sets (4 masked Dijkstra passes)
     followed by a distance-to-segment falloff, top-4 influences, smoothed
     twice over the mesh graph

usage: python3 rig_creature_v2.py [rig|probe]
"""
import bpy, bmesh, sys, os, math, time, json, heapq
import numpy as np
from mathutils import Vector, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = ARGS[0] if ARGS else "rig"

ROOT_DIR = "/home/user/Backup/the-last-metro"
SRC = os.path.join(ROOT_DIR, "creature_asset/creature_tripo_lite.glb")
OUT = os.path.join(ROOT_DIR, "creature_asset")
HEIGHT = 3.5


# --------------------------------------------------------------------- load
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
ob = max(meshes, key=lambda o: len(o.data.vertices))
for o in meshes:
    if o is not ob:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()

me = ob.data
me.transform(ob.matrix_world)           # bake object transform into the mesh
ob.matrix_world = Matrix.Identity(4)

V = np.empty((len(me.vertices), 3), dtype=np.float64)
me.vertices.foreach_get("co", V.ravel())
h = V[:, 2].max() - V[:, 2].min()
V *= HEIGHT / h
V[:, 2] -= V[:, 2].min()
band = (V[:, 2] > 0.45 * HEIGHT) & (V[:, 2] < 0.85 * HEIGHT)
V[:, 0] -= (V[band, 0].min() + V[band, 0].max()) / 2
V[:, 1] -= (V[band, 1].min() + V[band, 1].max()) / 2
me.vertices.foreach_set("co", V.ravel())
me.update()
print(f"[norm] verts={len(V)} height={V[:,2].max():.2f}")

# ------------------------------------------------------------------- weld
bm = bmesh.new()
bm.from_mesh(me)
before = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=HEIGHT * 1e-4)
bm.to_mesh(me)
bm.free()
me.update()
V = np.empty((len(me.vertices), 3), dtype=np.float64)
me.vertices.foreach_get("co", V.ravel())
n = len(V)
print(f"[weld] {before} -> {n} verts")

# --------------------------------------------------------------- mesh graph
E = np.empty((len(me.edges), 2), dtype=np.int64)
me.edges.foreach_get("vertices", E.ravel())
L = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
if len(E) == 0:
    raise SystemExit("no edges after weld")
nbr = np.concatenate([E[:, 1], E[:, 0]])
wgt = np.concatenate([L, L])
src = np.concatenate([E[:, 0], E[:, 1]])
o = np.argsort(src, kind="stable")
nbr, wgt, src = nbr[o], wgt[o], src[o]
start = np.concatenate(([0], np.cumsum(np.bincount(src, minlength=n))))
NB = [nbr[start[i]:start[i + 1]] for i in range(n)]
NW = [wgt[start[i]:start[i + 1]] for i in range(n)]
print(f"[graph] edges={len(E)} avg deg={2*len(E)/n:.1f}")


def dijkstra(sources, want_pred=False):
    dist = np.full(n, np.inf)
    label = np.full(n, -1, dtype=np.int64)
    pred = np.full(n, -1, dtype=np.int64) if want_pred else None
    h = []
    for si, (v0, d0) in enumerate(sources):
        if d0 < dist[v0]:
            dist[v0] = d0
            label[v0] = si
            if want_pred:
                pred[v0] = -1
            heapq.heappush(h, (d0, v0))
    while h:
        d, u = heapq.heappop(h)
        if d > dist[u] + 1e-12:
            continue
        nb, nw = NB[u], NW[u]
        for j in range(len(nb)):
            v = nb[j]
            nd = d + nw[j]
            if nd < dist[v] - 1e-12:
                dist[v] = nd
                label[v] = label[u]
                if want_pred:
                    pred[v] = u
                heapq.heappush(h, (nd, v))
    return dist, label, pred


# ------------------------------------------------------------------- root
target = np.array([0.0, 0.0, 0.62 * HEIGHT])
root = int(np.argmin(np.linalg.norm(V - target, axis=1)))
GD, _, PRED = dijkstra([(root, 0.0)], want_pred=True)
print(f"[geodesic] root={V[root].round(2)} max={GD.max():.2f}")


def path_to(v):
    out = [int(v)]
    while PRED[out[-1]] >= 0:
        out.append(int(PRED[out[-1]]))
    return np.array(out[::-1])        # root -> tip


# --------------------------------------------------- polyline utilities
def resample(path, npts):
    """arc-length resample a vertex path into npts points"""
    P = V[np.asarray(path)]
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    keep = np.concatenate(([True], seg > 1e-6))
    P = P[keep]
    seg = seg[seg > 1e-6]
    if len(seg) == 0:
        return np.repeat(P[:1], npts, axis=0)
    s0 = np.concatenate(([0.0], np.cumsum(seg)))
    s0 /= s0[-1]
    t = np.linspace(0, 1, npts)
    return np.stack([np.interp(t, s0, P[:, k]) for k in range(3)], axis=1)


def recentre(P, radius, iters=2):
    """push polyline points toward the local medial axis of the sculpt"""
    out = P.copy()
    for _ in range(iters):
        new = []
        for p0 in out:
            d = np.linalg.norm(V - p0, axis=1)
            m = d < radius
            if m.sum() < 8:
                new.append(p0)
                continue
            w = np.exp(-(d[m] / (radius * 0.6)) ** 2)[:, None]
            new.append((V[m] * w).sum(0) / w.sum())
        out = np.array(new)
        out[1:-1] = 0.25 * out[:-2] + 0.5 * out[1:-1] + 0.25 * out[2:]
    return out


# ----------------------------------------------------------- extremities
# The sculpt is a fixed asset, so the limb roots are identified once (below)
# from a probe run and then used as landmarks: every chain is still the real
# shortest surface path between the torso root and that landmark, i.e. it
# follows the modelled limb rather than a bounding-box guess.
LANDMARKS = [
    ("tail",  (0.35, 1.14, 0.44)),    # blade fin at the end of the tail coil
    ("arm",   (1.69, 0.64, 0.90)),    # clawed hand, +x side
    ("arm",   (-1.09, -1.22, 0.35)),  # clawed hand, -x side
    ("arm",   (0.31, -0.95, 0.57)),   # clawed hand, centre/front
    ("tent",  (-0.36, 0.77, 1.60)),   # back tentacle, upper +y
    ("tent",  (-0.28, -1.20, 2.01)),  # back tentacle, upper -y
]


def nearest_vertex(p):
    return int(np.argmin(np.linalg.norm(V - np.asarray(p), axis=1)))


seeds = [(nm, nearest_vertex(p)) for nm, p in LANDMARKS]
for nm, v in seeds:
    print(f"[seed] {nm:5s} v={v} pos={V[v].round(2)} geo={GD[v]:.2f}")

tail_tip = seeds[0][1]
skull_tip = int(np.argmax(V[:, 2]))

# radius[i] = distance to the 600th nearest vertex (local mesh scale)
from mathutils.kdtree import KDTree
_kd = KDTree(n)
for _i in range(n):
    _kd.insert(Vector(V[_i]), _i)
_kd.balance()
RAD = np.empty(n)
for _i in range(n):
    RAD[_i] = _kd.find_n(Vector(V[_i]), 600)[-1][2]
print(f"[radius] median={np.median(RAD):.3f}")

chains = []
for nm, v in seeds[1:]:
    chains.append({"name": nm, "tip": v, "len": float(GD[v]),
                   "path": path_to(v)})

# extra strands: far extremities that no chain claims yet (the back tentacles
# branch, and several strands sit close to the arms, so they are found by
# "far from every claimed path" rather than by the geodesic tip ranking)
claimed = np.concatenate([V[c["path"]] for c in chains] + [V[path_to(tail_tip)]])
extra = 0
for v in np.argsort(-GD):
    if extra >= 6:
        break
    if GD[v] < 1.30 or v in (skull_tip, tail_tip):
        continue
    if np.linalg.norm(V[v] - V[skull_tip]) < 0.45:
        continue
    dmin = np.min(np.linalg.norm(claimed - V[v], axis=1))
    if dmin < 0.42:
        continue
    chains.append({"name": "tent", "tip": int(v), "len": float(GD[v]),
                   "path": path_to(int(v))})
    claimed = np.concatenate([claimed, V[chains[-1]["path"]]])
    extra += 1

print(f"[chains] {len(chains)} limbs (+{extra} extra strands)")
for c in chains:
    print(f"   {c['name']:5s} tip={V[c['tip']].round(2)} len={c['len']:.2f}")

# body + neck chains
body_pts = recentre(resample(path_to(tail_tip), 10), 0.26)
neck_pts = recentre(resample(path_to(skull_tip), 7), 0.24)

bones = []


def add_bone(name, h, t, par, connect=False):
    bones.append({"name": name, "head": np.array(h), "tail": np.array(t),
                  "parent": par, "connect": connect})


# --- tail/trunk: 6 bones fin -> root
NSEG = 6
seg = np.linspace(0, len(body_pts) - 1, NSEG + 1).astype(int)
for i in range(NSEG):
    a, b = body_pts[seg[i]], body_pts[seg[i + 1]]
    add_bone(f"spine_{i+1}", a, b, f"spine_{i}" if i else None, i > 0)
prev = f"spine_{NSEG}"

# --- torso up from the root: 4 bones root -> neck base
up = neck_pts
zneck = 0.78 * HEIGHT
cut = np.where(up[:, 2] >= zneck)[0]
up_pts = up[: cut[0] + 1] if len(cut) else up
NUP = 3
seg = np.linspace(0, len(up_pts) - 1, NUP + 1).astype(int)
for i in range(NUP):
    a, b = up_pts[seg[i]], up_pts[seg[i + 1]]
    add_bone(f"torso_{i+1}", a, b, prev, i > 0)
    prev = f"torso_{i+1}"

# --- skull/head: neck base -> skull tip
head_pts = recentre(resample(path_to(skull_tip), 5), 0.22)
hi = np.where(head_pts[:, 2] >= zneck)[0]
hpts = head_pts[hi[0] - 1:] if len(hi) else head_pts[-2:]
add_bone("head", hpts[0], hpts[max(1, len(hpts) // 2)], prev, False)
add_bone("skull", hpts[max(1, len(hpts) // 2)], hpts[-1], "head", True)

# --- limbs
limb_info = []
for li, c in enumerate(chains):
    pts = recentre(resample(c["path"], 6), 0.16)
    # attachment: nearest existing bone (geometrically) to the chain start
    best, bd = None, 1e9
    for bn in bones:
        for p in (bn["head"], bn["tail"]):
            d = np.linalg.norm(pts[0] - p)
            if d < bd:
                bd, best = d, bn["name"]
    tipz = pts[-1][2]
    tag = "arm" if tipz < 0.40 * HEIGHT else "tent"
    side = "L" if pts[-1][0] > 0 else "R"
    name = f"{tag}_{side}{li}"
    for i in range(len(pts) - 1):
        add_bone(f"{name}_{i+1}", pts[i], pts[i + 1],
                 best if i == 0 else f"{name}_{i}", i > 0)
    limb_info.append((name, best, pts[0].round(2), pts[-1].round(2),
                      float(np.linalg.norm(pts[-1] - pts[0]))))
print(f"[bones] {len(bones)}")
for li in limb_info:
    print("   limb", li[0], "->", li[1], "attach", li[2], "tip", li[3],
          f"len {li[4]:.2f}")

# ---------------------------------------------------------------- armature
arm_data = bpy.data.armatures.new("creature_rig")
arm_obj = bpy.data.objects.new("creature_rig", arm_data)
bpy.context.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
arm_obj.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for b in bones:
    eb = arm_data.edit_bones.new(b["name"])
    eb.head = Vector(b["head"])
    eb.tail = Vector(b["tail"])
    eb.use_connect = False
for b in bones:
    if b["parent"]:
        arm_data.edit_bones[b["name"]].parent = arm_data.edit_bones[b["parent"]]
        arm_data.edit_bones[b["name"]].use_connect = bool(b["connect"])
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------- weights
segs = [(b["name"], b["head"], b["tail"]) for b in bones]
nseg = len(segs)

# anchors: vertices closest to each bone's head and tail
anchors = []
for j, (nm, a, b) in enumerate(segs):
    for p in (a, b, (a + b) / 2):
        anchors.append((j, int(np.argmin(np.linalg.norm(V - p, axis=1)))))

# 4 masked geodesic passes -> per-vertex candidate bones
cand = -np.ones((n, 4), dtype=np.int64)
avail = np.ones(nseg, dtype=bool)
mask = np.zeros(n, dtype=bool)
for k in range(4):
    srcs = [(v, 0.0) for (j, v) in anchors if avail[j]]
    if not srcs:
        break
    d, lab, _ = dijkstra(srcs)
    # lab indexes srcs -> map back to bone ids
    bone_of_src = [j for (j, v) in anchors if avail[j]]
    for vi in range(n):
        if np.isfinite(d[vi]) and cand[vi, k] < 0:
            cand[vi, k] = bone_of_src[lab[vi]]
    # remove bones already used as candidates in this pass? no: mask vertices
    # that got a finite distance, then re-run for the rest
    if np.all(cand[:, k] >= 0):
        continue
    # next pass: only bones not yet nearest anywhere
    used = set(cand[np.isfinite(d), k].tolist())
    avail = np.ones(nseg, dtype=bool)
    for j in used:
        avail[j] = False
    if not avail.any():
        break

# Euclidean falloff among candidates
W = np.zeros((n, nseg), dtype=np.float64)
for j, (nm, a, b) in enumerate(segs):
    ab = b - a
    L2 = float(ab @ ab) + 1e-12
    t = np.clip(((V - a) @ ab) / L2, 0.0, 1.0)
    W[:, j] = np.linalg.norm(V - (a + t[:, None] * ab), axis=1)
W = 1.0 / (W ** 2.5 + 1e-9)

Wc = np.zeros_like(W)
for k in range(cand.shape[1]):
    idx = np.where(cand[:, k] >= 0)[0]
    Wc[idx, cand[idx, k]] = W[idx, cand[idx, k]]
# fall back to the plain falloff for any vertex without candidates
missing = Wc.sum(1) <= 0
if missing.any():
    Wc[missing] = W[missing]
    top = np.argsort(-Wc[missing], axis=1)[:, :3]
    keep = np.zeros_like(Wc[missing])
    rows = np.arange(missing.sum())[:, None]
    keep[rows, top] = Wc[missing][rows, top]
    Wc[missing] = keep
Wc /= Wc.sum(1, keepdims=True)

# keep the 4 strongest influences (glTF skinning limit - keeps the exported
# asset identical to what is previewed here)
top4 = np.argsort(-Wc, axis=1)[:, :4]
keep = np.zeros_like(Wc)
rows = np.arange(n)[:, None]
keep[rows, top4] = Wc[rows, top4]
Wc = keep / keep.sum(1, keepdims=True)
Wc[Wc < 2e-3] = 0.0
Wc /= Wc.sum(1, keepdims=True)

# smooth weights twice across the mesh graph (removes speckle / hard seams)
for _ in range(5):
    acc = Wc.copy()
    np.add.at(acc, E[:, 0], Wc[E[:, 1]])
    np.add.at(acc, E[:, 1], Wc[E[:, 0]])
    cnt = np.bincount(E[:, 0], minlength=n) + np.bincount(E[:, 1], minlength=n) + 1
    Wc = (Wc + acc) / (cnt[:, None] + 1)
    Wc /= Wc.sum(1, keepdims=True)

top4 = np.argsort(-Wc, axis=1)[:, :4]
keep = np.zeros_like(Wc)
rows = np.arange(n)[:, None]
keep[rows, top4] = Wc[rows, top4]
Wc = keep / keep.sum(1, keepdims=True)

for j, (nm, a, b) in enumerate(segs):
    vg = ob.vertex_groups.new(name=nm)
    col = Wc[:, j]
    idxs = np.where(col > 2e-3)[0]
    for vi in idxs:
        vg.add([int(vi)], float(col[vi]), 'REPLACE')
print("[skin] groups", len(ob.vertex_groups),
      "min sum", round(float(Wc.sum(1).min()), 4),
      "max influences", int((Wc > 2e-3).sum(1).max()))

ob.parent = arm_obj
mod = ob.modifiers.new("Armature", 'ARMATURE')
mod.object = arm_obj
for pb in arm_obj.pose.bones:
    pb.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ save
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "creature_rigged_v2.blend"))
ob.select_set(True)
arm_obj.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "creature_rigged_v2.glb"),
                          export_format='GLB', use_selection=True,
                          export_skins=True, export_animations=False,
                          export_yup=True)
print("[save] creature_rigged_v2.blend / .glb")

json.dump([{k: (v.tolist() if isinstance(v, np.ndarray) else v)
            for k, v in b.items()} for b in bones],
          open(os.path.join(OUT, "rig_v2_bones.json"), "w"), indent=1)
print("RIG V2 DONE", len(bones), "bones")
