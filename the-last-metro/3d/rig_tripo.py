"""
Rig the supplied Tripo creature sculpt.

The sculpt is static (no skeleton in the GLB), so the armature is derived FROM
THE GEOMETRY:
  * body centre-line traced by horizontal slice centroids, following the coil
  * limb chains grown geodesically from the extremities (arm tips / tentacles)
  * skinning weights: distance-to-bone-segment falloff (top 4 influences)

The mesh vertices are never edited — only weights are added.

usage: python3 rig_tripo.py [probe|rig]
"""
import bpy, sys, os, math, time, json
import numpy as np
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = ARGS[0] if ARGS else "probe"
GLB = "/tmp/creature_lite.glb"
OUT = "/home/user/the-last-metro/creature_asset"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ load
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
ob = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]

# normalise: 3.5 m tall, feet on z=0, centred in x/y
h = ob.dimensions.z
ob.scale = (3.5 / h,) * 3
bpy.context.view_layer.update()
bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
zmin = min(v.z for v in bb); zmax = max(v.z for v in bb)
cx = sum(v.x for v in bb) / 8; cy = sum(v.y for v in bb) / 8
ob.location.x -= cx; ob.location.y -= cy; ob.location.z -= zmin
bpy.context.view_layer.update()

me = ob.data
n = len(me.vertices)
V = np.empty((n, 3), dtype=np.float64)
me.vertices.foreach_get("co", V.ravel())
V = V * (3.5 / h)
V[:, 0] -= cx; V[:, 1] -= cy; V[:, 2] -= zmin
Z0, Z1 = V[:, 2].min(), V[:, 2].max()
print(f"verts {n}  height {Z1-Z0:.2f}")

# ------------------------------------------------------------------ edges
E = np.empty((len(me.edges), 2), dtype=np.int64)
me.edges.foreach_get("vertices", E.ravel())

adj = [[] for _ in range(n)]
for a, b in E:
    adj[a].append(b); adj[b].append(a)


def bfs(start, max_nodes=4000):
    seen = np.zeros(n, dtype=bool); seen[start] = True
    frontier = [start]; got = [start]
    while frontier and len(got) < max_nodes:
        nxt = []
        for u in frontier:
            for w in adj[u]:
                if not seen[w]:
                    seen[w] = True; got.append(w); nxt.append(w)
                    if len(got) >= max_nodes:
                        break
            if len(got) >= max_nodes:
                break
        frontier = nxt
    return np.array(got)


# ------------------------------------------------- body centre-line (slices)
NS = 26
centre = []
prev = V[np.argmin(V[:, 2])]
for k in range(NS):
    zc = Z0 + (k + 0.5) * (Z1 - Z0) / NS
    band = V[np.abs(V[:, 2] - zc) < (Z1 - Z0) / NS * 0.75]
    if len(band) == 0:
        continue
    d = np.linalg.norm(band - prev, axis=1)
    near = band[d < 0.75]
    if len(near) < 20:
        near = band[d < 1.5] if (d < 1.5).sum() > 20 else band
    c = near.mean(axis=0)
    centre.append(c); prev = c
centre = np.array(centre)
print("centre-line points", len(centre))

# ------------------------------------------------------- extremities
def principal_chain(idx, nseg, radius):
    """order a vertex cloud along its principal axis, return segment centroids"""
    P = V[idx]
    c0 = P.mean(axis=0)
    Q = P - c0
    w, vec = np.linalg.eigh(Q.T @ Q)
    axis = vec[:, -1]
    t = Q @ axis
    lo, hi = t.min(), t.max()
    pts = []
    for s in range(nseg + 1):
        a = lo + (hi - lo) * s / nseg
        m = np.abs(t - a) < (hi - lo) / nseg * 1.2
        pts.append(P[m].mean(axis=0) if m.sum() > 5 else c0 + axis * a)
    return np.array(pts)


mid_lo, mid_hi = Z0 + 0.26 * (Z1 - Z0), Z0 + 0.58 * (Z1 - Z0)
band_mask = (V[:, 2] > mid_lo) & (V[:, 2] < mid_hi)

# arms = extreme +x / -x in the upper torso band
xl = np.where(band_mask)[0]
arm_L_tip = xl[np.argmax(V[xl, 0])]
arm_R_tip = xl[np.argmin(V[xl, 0])]
armL = principal_chain(bfs(arm_L_tip, 6000), 4, 0.1)
armR = principal_chain(bfs(arm_R_tip, 6000), 4, 0.1)

# tentacles = furthest backward (-y) points in the shoulder band
sh_lo, sh_hi = Z0 + 0.62 * (Z1 - Z0), Z0 + 0.95 * (Z1 - Z0)
sh = np.where((V[:, 2] > sh_lo) & (V[:, 2] < sh_hi))[0]
sh_sorted = sh[np.argsort(V[sh, 1])]
tent_tips = []
for idx in sh_sorted:
    if all(np.linalg.norm(V[idx] - V[j]) > 0.28 for j in tent_tips):
        tent_tips.append(idx)
    if len(tent_tips) >= 4:
        break
tents = [principal_chain(bfs(t, 2000), 3, 0.1) for t in tent_tips]
print("arm L", armL[0].round(2), "->", armL[-1].round(2))
print("arm R", armR[0].round(2), "->", armR[-1].round(2))
print("tentacles", len(tents))

# ------------------------------------------------------------------ bones
bones = []   # (name, head, tail, parent, connect)

# spine split along the centre-line
NSP = 7
idx = np.linspace(0, len(centre) - 1, NSP + 1).astype(int)
parent = None
for i in range(NSP):
    nm = f"spine_{i+1}"
    bones.append((nm, tuple(centre[idx[i]]), tuple(centre[idx[i + 1]]), parent, i > 0))
    parent = nm

# head = last centre segment extended upward
head_base = centre[-1]
top = V[np.argmax(V[:, 2])]
bones.append(("head", tuple(head_base), tuple(top), parent, True))

# arms (parented to the upper spine)
for tag, ch in (("L", armL), ("R", armR)):
    prevp = "spine_5"
    for i in range(len(ch) - 1):
        nm = f"arm_{tag}_{i+1}"
        bones.append((nm, tuple(ch[i]), tuple(ch[i + 1]), prevp, i > 0))
        prevp = nm

# tentacles
for ti, ch in enumerate(tents):
    prevp = "spine_6"
    for i in range(len(ch) - 1):
        nm = f"tent_{ti}_{i+1}"
        bones.append((nm, tuple(ch[i]), tuple(ch[i + 1]), prevp, i > 0))
        prevp = nm

print("BONES", len(bones))

# ------------------------------------------------------------------ armature
arm_data = bpy.data.armatures.new("creature_rig")
arm_obj = bpy.data.objects.new("creature_rig", arm_data)
bpy.context.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode='EDIT')
for name, hpos, tpos, par, conn in bones:
    eb = arm_data.edit_bones.new(name)
    eb.head = Vector(hpos); eb.tail = Vector(tpos)
    eb.use_connect = False
for name, hpos, tpos, par, conn in bones:
    if par:
        arm_data.edit_bones[name].parent = arm_data.edit_bones[par]
        arm_data.edit_bones[name].use_connect = bool(conn)
bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ weights
segs = [(nm, np.array(h, dtype=np.float64), np.array(t, dtype=np.float64))
        for nm, h, t, p, c in bones]
D = np.zeros((n, len(segs)))
for j, (nm, a, b) in enumerate(segs):
    ab = b - a
    L2 = float(ab @ ab) + 1e-12
    t = np.clip(((V - a) @ ab) / L2, 0.0, 1.0)
    D[:, j] = np.linalg.norm(V - (a + t[:, None] * ab), axis=1)

POW = 2.6
W = 1.0 / (D ** POW + 1e-9)
keep = np.argsort(-W, axis=1)[:, :4]
Wk = np.zeros_like(W)
rows = np.arange(n)[:, None]
Wk[rows, keep] = W[rows, keep]
Wk /= Wk.sum(axis=1, keepdims=True)

for j, (nm, a, b) in enumerate(segs):
    vg = ob.vertex_groups.new(name=nm)
    idxs = np.where(Wk[:, j] > 1e-4)[0]
    for vi in idxs:
        vg.add([int(vi)], float(Wk[vi, j]), 'REPLACE')
print("SKINNED")

ob.parent = arm_obj
mod = ob.modifiers.new("Armature", 'ARMATURE')
mod.object = arm_obj
for pb in arm_obj.pose.bones:
    pb.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ save + test
if MODE == "rig":
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "creature_rigged.blend"))
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "creature_rigged.glb"),
                              export_format='GLB', export_skins=True,
                              export_animations=False)
    print("SAVED rigged blend + glb")

# quick deformation proof: rest pose vs posed
from mathutils import Matrix
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.06
sc.cycles.max_bounces = 2
sc.render.resolution_x, sc.render.resolution_y = 640, 640
sc.view_settings.view_transform = 'AgX'

w = bpy.data.worlds.new("W"); w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.020, 0.026, 0.038, 1)
sc.world = w

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.01))
fl = bpy.context.object
fm = bpy.data.materials.new("fl"); fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.05, 0.055, 1)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.3
fl.data.materials.append(fm)

bpy.ops.object.empty_add(location=(0, 0, 0))
orbit = bpy.context.object
bpy.ops.object.camera_add(location=(0, -8.6, 1.95))
cam = bpy.context.object; sc.camera = cam; cam.data.lens = 50
cam.parent = orbit
cam.rotation_euler = (Vector((0, 0, 1.8)) - cam.location).to_track_quat('-Z', 'Y').to_euler()

def addL(loc, rot, e, size, col):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    o = bpy.context.object; o.data.energy = e; o.data.size = size; o.data.color = col
    o.parent = orbit

addL((-2.4, -3.6, 4.8), (math.radians(38), 0, math.radians(-34)), 3000, 3.6, (0.78, 0.87, 1.0))
addL((3.2, -2.2, 2.0), (0, math.radians(60), math.radians(34)), 700, 3.4, (0.46, 0.60, 0.90))
addL((0.8, 4.2, 3.6), (math.radians(-56), 0, math.radians(190)), 3600, 2.2, (0.64, 0.80, 1.0))

orbit.rotation_euler.z = math.radians(150)
bpy.context.view_layer.update()

def clear():
    for pb in arm_obj.pose.bones:
        pb.rotation_euler = (0, 0, 0)

t0 = time.time()
# 1) rest pose
clear(); bpy.context.view_layer.update()
sc.render.filepath = os.path.join(OUT, "rig_rest.png")
bpy.ops.render.render(write_still=True); print("rest", round(time.time()-t0,1))

# 2) posed: gentle tail sweep, slight arm lift, head turn
clear()
for pb in arm_obj.pose.bones:
    nm = pb.name
    i = 0
    if nm.startswith("spine_"):
        i = int(nm.split("_")[1])
        pb.rotation_euler.z = 0.045 * i * 0.4
    elif nm.startswith("arm_L"):
        pb.rotation_euler.x = -0.22
    elif nm.startswith("arm_R"):
        pb.rotation_euler.x = 0.18
    elif nm.startswith("tent_"):
        pb.rotation_euler.z = 0.18
    elif nm == "head":
        pb.rotation_euler.z = 0.22
bpy.context.view_layer.update()
sc.render.filepath = os.path.join(OUT, "rig_posed.png")
bpy.ops.render.render(write_still=True); print("posed", round(time.time()-t0,1))
print("RIG DONE")
