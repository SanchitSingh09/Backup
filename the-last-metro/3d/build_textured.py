"""
Bring the ORIGINAL uploaded creature image into 3D as a projected skin.

The reference PNG is projected front-on onto the rigged mesh, so the skull,
face, ribbing, mottling and colour come from the user's own pixels. Side and
back facing polygons fall back to sampled reference colour to avoid smearing.

usage: python3 build_textured.py [frames]
"""
import bpy, sys, os, math, time
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asset as A
from geom import mesh_object

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NFRAMES = int(ARGS[0]) if ARGS else 120
TEST = "--test" in ARGS

REF = "/home/user/the-last-metro/3d/ref_matte.png"
OUT = "/home/user/the-last-metro/3d/textured_out"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 16
sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.06
sc.cycles.max_bounces = 3
sc.render.resolution_x, sc.render.resolution_y = 800, 450
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
bpy.context.view_layer.use_pass_mist = True

# ------------------------------------------------------------------ mesh + rig
verts, faces = A.build_mesh()
img = bpy.data.images.load(REF)

m = bpy.data.materials.new("creature_projected")
m.use_nodes = True
nt = m.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 0.52
if "Subsurface Weight" in bsdf.inputs:
    bsdf.inputs["Subsurface Weight"].default_value = 0.12

# --- planar front projection of the reference onto object space (X,Z)
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Object"], sep.inputs[0])

mx = nt.nodes.new("ShaderNodeMapRange")
mx.inputs[1].default_value = -1.15      # model X min
mx.inputs[2].default_value = 1.15       # model X max
mx.inputs[3].default_value = 0.10
mx.inputs[4].default_value = 0.92
nt.links.new(sep.outputs["X"], mx.inputs[0])

mz = nt.nodes.new("ShaderNodeMapRange")
mz.inputs[1].default_value = -0.05
mz.inputs[2].default_value = 3.60
mz.inputs[3].default_value = 0.05
mz.inputs[4].default_value = 0.97
nt.links.new(sep.outputs["Z"], mz.inputs[0])

comb = nt.nodes.new("ShaderNodeCombineXYZ")
nt.links.new(mx.outputs[0], comb.inputs["X"])
nt.links.new(mz.outputs[0], comb.inputs["Y"])

tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
tex.extension = 'CLIP'
tex.interpolation = 'Cubic'
nt.links.new(comb.outputs[0], tex.inputs["Vector"])

# --- fallback flesh colour for surfaces facing away (avoids smearing)
fallback = nt.nodes.new("ShaderNodeRGB")
fallback.outputs[0].default_value = (0.24, 0.175, 0.165, 1)

# mask: 1 where the surface faces the projection direction (-Y)
geo = nt.nodes.new("ShaderNodeNewGeometry")
nsep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(geo.outputs["Normal"], nsep.inputs[0])
mask = nt.nodes.new("ShaderNodeMapRange")
mask.inputs[1].default_value = 0.15
mask.inputs[2].default_value = -0.25
mask.inputs[3].default_value = 0.0
mask.inputs[4].default_value = 1.0
nt.links.new(nsep.outputs["Y"], mask.inputs[0])

# combine the facing mask with the reference matte alpha
mul = nt.nodes.new("ShaderNodeMath")
mul.operation = 'MULTIPLY'
nt.links.new(mask.outputs[0], mul.inputs[0])
nt.links.new(tex.outputs["Alpha"], mul.inputs[1])

mixc = nt.nodes.new("ShaderNodeMix")
mixc.data_type = 'RGBA'
nt.links.new(fallback.outputs[0], mixc.inputs[6])
nt.links.new(tex.outputs["Color"], mixc.inputs[7])
nt.links.new(mul.outputs[0], mixc.inputs[0])
nt.links.new(mixc.outputs[2], bsdf.inputs["Base Color"])

# roughness from the reference's luminance variation
bw = nt.nodes.new("ShaderNodeRGBToBW")
nt.links.new(tex.outputs["Color"], bw.inputs[0])
rmap = nt.nodes.new("ShaderNodeMapRange")
rmap.inputs[1].default_value = 0.1
rmap.inputs[2].default_value = 0.8
rmap.inputs[3].default_value = 0.32
rmap.inputs[4].default_value = 0.60
nt.links.new(bw.outputs[0], rmap.inputs[0])
nt.links.new(rmap.outputs[0], bsdf.inputs["Roughness"])

bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.35
bump.inputs["Distance"].default_value = 0.014
nt.links.new(bw.outputs[0], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

cre = mesh_object("Creature", verts, faces, m, smooth=True)

bones_def = A.build_bones()
arm_data = bpy.data.armatures.new("rig")
arm_obj = bpy.data.objects.new("rig", arm_data)
bpy.context.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode='EDIT')
for name, h, t, parent, conn in bones_def:
    eb = arm_data.edit_bones.new(name)
    eb.head, eb.tail = Vector(h), Vector(t)
    eb.use_connect = False
for name, h, t, parent, conn in bones_def:
    if parent:
        arm_data.edit_bones[name].parent = arm_data.edit_bones[parent]
        arm_data.edit_bones[name].use_connect = bool(conn)
bpy.ops.object.mode_set(mode='OBJECT')

segs = A.bone_segments(bones_def)
W = A.compute_weights(verts, segs)
for j, (name, a, b) in enumerate(segs):
    vg = cre.vertex_groups.new(name=name)
    for vi in np.where(W[:, j] > 1e-4)[0]:
        vg.add([int(vi)], float(W[vi, j]), 'REPLACE')
cre.parent = arm_obj
mod = cre.modifiers.new("Armature", 'ARMATURE')
mod.object = arm_obj
for pb in arm_obj.pose.bones:
    pb.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ set: tunnel
world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.003, 0.004, 0.007, 1)
sc.world = world

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.02))
fl = bpy.context.object
fm = bpy.data.materials.new("wetfloor")
fm.use_nodes = True
fb = fm.node_tree.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value = (0.035, 0.035, 0.04, 1)
fb.inputs["Roughness"].default_value = 0.22
fb.inputs["Metallic"].default_value = 0.35
fl.data.materials.append(fm)

def add_light(kind, loc, rot, energy, size, color):
    if kind == 'AREA':
        bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
        L = bpy.context.object; L.data.energy = energy; L.data.size = size
    else:
        bpy.ops.object.light_add(type='POINT', location=loc)
        L = bpy.context.object; L.data.energy = energy; L.data.shadow_soft_size = size
    L.data.color = color
    return L

# cold key from above, strong rim from behind, faint fill
key = add_light('AREA', (1.3, -3.0, 5.0), (math.radians(34), 0, math.radians(20)),
                2600, 3.2, (0.76, 0.86, 1.0))
rim = add_light('AREA', (-1.6, 4.2, 3.4), (math.radians(-58), 0, math.radians(195)),
                3400, 2.4, (0.62, 0.80, 1.0))
add_light('AREA', (3.2, -1.8, 1.6), (0, math.radians(62), math.radians(30)),
          420, 3.0, (0.42, 0.58, 0.88))

# ------------------------------------------------------------------ fog pass
try:
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = ng
    ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    out = ng.nodes.new("NodeGroupOutput")
    rl = ng.nodes.new("CompositorNodeRLayers")
    last = rl.outputs["Image"]
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = 'Fog Glow'
    gl.inputs["Quality"].default_value = 'Medium'
    gl.inputs["Threshold"].default_value = 1.0
    gl.inputs["Size"].default_value = 7
    ng.links.new(last, gl.inputs["Image"]); last = gl.outputs["Image"]
    mr = ng.nodes.new("ShaderNodeMapRange")
    mr.inputs[1].default_value = 3.0; mr.inputs[2].default_value = 22.0
    mr.inputs[3].default_value = 0.0; mr.inputs[4].default_value = 0.65
    ng.links.new(rl.outputs["Mist"], mr.inputs[0])
    mix = ng.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'
    mix.inputs[6].default_value = (0, 0, 0, 1)
    mix.inputs[7].default_value = (0.018, 0.024, 0.032, 1)
    ng.links.new(last, mix.inputs[6]); ng.links.new(mr.outputs[0], mix.inputs[0])
    ng.links.new(mix.outputs[2], out.inputs[0])
    sc.render.use_compositing = True
except Exception as e:
    print("fog skipped", e)

# ------------------------------------------------------------------ camera
bpy.ops.object.camera_add(location=(0.4, -9.2, 1.9))
cam = bpy.context.object
sc.camera = cam
cam.data.lens = 42

def look_at(target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

# ------------------------------------------------------------------ animation
def pose_walk(t):
    P = arm_obj.pose.bones
    for pb in P:
        pb.rotation_euler = (0, 0, 0)
    ph = t * 2.8
    for i in range(1, 7):
        P[f"tail_{i}"].rotation_euler.z = 0.18 * math.sin(ph - i * 0.6)
    P["spine_1"].rotation_euler.x = 0.04 * math.sin(ph * 2)
    P["spine_2"].rotation_euler.z = 0.045 * math.sin(ph - 0.5)
    P["head"].rotation_euler.z = 0.14 * math.sin(ph * 0.45)
    P["head"].rotation_euler.x = -0.06 + 0.05 * math.sin(ph * 2)
    P["jaw"].rotation_euler.x = 0.10 + 0.05 * math.sin(ph)
    for tag, sgn in (("L", 0.0), ("R", math.pi)):
        P[f"upperarm_{tag}"].rotation_euler.x = 0.28 * math.sin(ph + sgn)
        P[f"forearm_{tag}"].rotation_euler.x = 0.16 * math.sin(ph + 0.8 + sgn)
    for i in range(6):
        for j in (1, 2, 3):
            P[f"tent_{i}_{j}"].rotation_euler.z = 0.13 * math.sin(ph * 0.85 + i + j * 0.7)

# ------------------------------------------------------------------ render
t0 = time.time()
total = 2 if TEST else NFRAMES
for i in range(total):
    u = i / max(total - 1, 1)
    pose_walk(i / 24.0)
    # slow push-in from mid to close, slight lateral drift
    cam.location = (0.45 - 0.20 * u, -9.4 + 2.2 * u, 1.95 + 0.08 * u)
    look_at((0.0, 0.15, 1.72 + 0.18 * u))
    cam.data.lens = 42 + 10 * u
    key.data.energy = 2600 * (0.25 if (i % 19 in (0, 1)) else 1.0)
    sc.frame_set(i)
    sc.render.filepath = os.path.join(OUT, f"tx_{i:04d}.png")
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {i+1}/{total} {(time.time()-t0)/(i+1):.1f}s/f", flush=True)
print("TEXTURED DONE", round(time.time() - t0, 1))
