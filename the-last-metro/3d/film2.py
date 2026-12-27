"""
THE LAST METRO — 3D pass 2
One continuous 12s Steadicam take: high wide platform -> descend -> track
through the crowd -> train arrives -> creature emerges from the tunnel.

usage: python3 film2.py [--test]
"""
import bpy, sys, os, math, random, time
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geom import (mesh_object, update_mesh, mat_basic, mat_emit, mat_creature,
                  mat_concrete, tube, merge, smooth_curve, lerp_profile)
import creature as CR

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEST = "--test" in ARGS
OUTDIR = "/home/user/the-last-metro/3d/frames2"
os.makedirs(OUTDIR, exist_ok=True)

FPS = 24
NFRAMES = 288                       # 12.0 s
RES = (800, 450)

# ---------------------------------------------------------------- scene setup
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 10
sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.06
sc.cycles.max_bounces = 3
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 1
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
bpy.context.view_layer.use_pass_mist = True


def setup_world(color, strength=1.0):
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength
    sc.world = w


def setup_fog(fog_color, mist_start, mist_depth, glare=True, fog_max=0.8):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        out = ng.nodes.new("NodeGroupOutput")
        rl = ng.nodes.new("CompositorNodeRLayers")
        last = rl.outputs["Image"]
        if glare:
            gl = ng.nodes.new("CompositorNodeGlare")
            gl.inputs["Type"].default_value = 'Fog Glow'
            gl.inputs["Quality"].default_value = 'Medium'
            gl.inputs["Threshold"].default_value = 1.0
            gl.inputs["Size"].default_value = 7
            ng.links.new(last, gl.inputs["Image"])
            last = gl.outputs["Image"]
        mr = ng.nodes.new("ShaderNodeMapRange")
        mr.inputs[1].default_value = mist_start
        mr.inputs[2].default_value = mist_start + mist_depth
        mr.inputs[3].default_value = 0.0
        mr.inputs[4].default_value = fog_max
        ng.links.new(rl.outputs["Mist"], mr.inputs[0])
        mix = ng.nodes.new("ShaderNodeMix")
        mix.data_type = 'RGBA'
        mix.inputs[6].default_value = (0, 0, 0, 1)
        mix.inputs[7].default_value = (*fog_color, 1)
        ng.links.new(last, mix.inputs[6])
        ng.links.new(mr.outputs[0], mix.inputs[0])
        last = mix.outputs[2]
        ng.links.new(last, out.inputs[0])
        sc.render.use_compositing = True
    except Exception as e:
        print("fog skipped:", e)


def add_area(loc, rot, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L = bpy.context.object
    L.data.energy = energy; L.data.size = size; L.data.color = color
    return L


def add_point(loc, energy, color=(1, 1, 1), radius=0.2):
    bpy.ops.object.light_add(type='POINT', location=loc)
    L = bpy.context.object
    L.data.energy = energy; L.data.color = color; L.data.shadow_soft_size = radius
    return L


def box(name, loc, size, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.scale = (size[0]/2, size[1]/2, size[2]/2)
    ob.data.materials.append(mat)
    return ob


# ---------------------------------------------------------------- materials
def mat_tiled(name, base=(0.34, 0.35, 0.36), grout=0.10, scale=(7.0, 26.0)):
    """glazed wall tiles with grout lines + grime"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.34
    coord = nt.nodes.new("ShaderNodeTexCoord")
    # tile grid
    check = nt.nodes.new("ShaderNodeTexChecker")
    check.inputs["Scale"].default_value = 1.0
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale[0], scale[1], 1.0)
    nt.links.new(coord.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], check.inputs["Vector"])
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.02
    brick.inputs["Color1"].default_value = (*base, 1)
    brick.inputs["Color2"].default_value = (base[0]*0.86, base[1]*0.87, base[2]*0.9, 1)
    brick.inputs["Mortar"].default_value = (grout, grout, grout, 1)
    nt.links.new(mp.outputs["Vector"], brick.inputs["Vector"])
    # grime overlay
    grime = nt.nodes.new("ShaderNodeTexNoise")
    grime.inputs["Scale"].default_value = 3.5
    grime.inputs["Detail"].default_value = 8.0
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = 'RGBA'
    mixc.inputs[0].default_value = 0.45
    nt.links.new(brick.outputs["Color"], mixc.inputs[6])
    nt.links.new(grime.outputs["Fac"], mixc.inputs[7])
    nt.links.new(mixc.outputs[2], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    nt.links.new(brick.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_wet_floor(name):
    """polished concrete with damp patches -> reflective, reads as wet"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.14, 0.14, 0.15, 1)
    bsdf.inputs["Roughness"].default_value = 0.12
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 6.0
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs[1].default_value = 0.40
    rough.inputs[2].default_value = 0.62
    rough.inputs[3].default_value = 0.06     # wet -> glossy
    rough.inputs[4].default_value = 0.55     # dry -> matte
    nt.links.new(noise.outputs["Fac"], rough.inputs[0])
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_stainless(name, color=(0.42, 0.44, 0.47)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = 0.90
    bsdf.inputs["Roughness"].default_value = 0.22
    return m


def build_platform(y0=-16.0, y1=80.0):
    """platform spanning y0..y1 so the camera never sees past the geometry"""
    ycen = (y0 + y1) / 2
    ylen = y1 - y0
    setup_world((0.004, 0.006, 0.011), 1.0)
    setup_fog((0.030, 0.042, 0.056), 8.0, 62.0, fog_max=0.75)

    m_floor = mat_wet_floor("floor")
    m_wall = mat_tiled("wall")
    m_conc = mat_concrete("conc", (0.16, 0.16, 0.17))
    m_steel = mat_stainless("steel")
    m_ceil = mat_concrete("ceil", (0.10, 0.10, 0.11), scale=4.0)

    box("slab", (0, ycen, -0.15), (26, ylen, 0.3), m_floor)
    box("wall_far", (-9.6, ycen, 2.7), (0.4, ylen, 5.4), m_wall)
    box("wall_near", (8.2, ycen, 2.7), (0.4, ylen, 5.4), m_conc)
    box("ceil", (0, ycen, 5.35), (26, ylen, 0.3), m_ceil)
    box("back_wall", (0, y0 - 0.3, 2.7), (26, 0.5, 5.4), m_conc)

    for i in range(21):
        box(f"beam{i}", (0, y0 + 2 + i*4.6, 5.05), (24, 0.35, 0.55), m_ceil)

    # pillars
    n_pil = 21
    for i in range(n_pil):
        y = y0 + 3 + i*4.6
        for x in (-1.55, 3.55):
            box(f"pilA{i}{x}", (x, y, 2.6), (0.72, 0.72, 5.2), m_conc)
            box(f"pilB{i}{x}", (x, y, 2.6), (0.86, 0.86, 0.16), m_conc)

    # ceiling light troughs
    tube_m = mat_emit("tube", (0.80, 0.88, 1.0), 7.0)
    housing = mat_concrete("housing", (0.09, 0.09, 0.10))
    for i in range(n_pil):
        y = y0 + 3 + i*4.6
        for x in (0.55, 2.0):
            box(f"hous{i}{x}", (x, y, 4.92), (0.38, 3.6, 0.16), housing)
            box(f"lamp{i}{x}", (x, y, 4.80), (0.26, 3.3, 0.06), tube_m)
    for i in range(10):
        add_area((1.3, y0 + 4 + i*9.0, 4.65), (0, 0, 0), 150, 4.5, (0.70, 0.82, 1.0))
    # dimmer pools deep down the platform so the far end still reads
    for i in range(4):
        add_point((1.0, 46 + i*8, 4.2), 55, (0.60, 0.76, 1.0), 0.8)

    # tactile strip + edge
    m_tact = mat_concrete("tactile", (0.30, 0.28, 0.16), scale=40)
    box("tactile", (-1.35, ycen, 0.02), (0.55, ylen, 0.04), m_tact)
    box("edge", (-1.95, ycen, 0.05), (0.25, ylen, 0.12),
        mat_emit("edgey", (0.75, 0.60, 0.14), 0.5))
    box("edgegap", (-2.35, ycen, -0.30), (0.9, ylen, 0.5),
        mat_basic("gap", (0.01, 0.01, 0.012), rough=1.0))

    # track
    box("bed", (-5.4, ycen, 0.14), (6.6, ylen, 0.28),
        mat_concrete("ballast", (0.08, 0.08, 0.09), scale=26))
    for i in range(36):
        box(f"sl{i}", (-5.4, y0 + 2 + i*2.6, 0.28), (2.4, 0.28, 0.12), m_conc)
    for dx in (-0.72, 0.72):
        box(f"rail{dx}", (-5.4+dx, ycen, 0.42), (0.11, ylen, 0.15), m_steel)

    # advertising lightboxes
    adcols = [(0.30, 0.52, 0.72), (0.72, 0.44, 0.24), (0.42, 0.68, 0.52)]
    for i in range(11):
        y = y0 + 3 + i*8.6
        box(f"adframe{i}", (-9.32, y, 3.05), (0.12, 2.9, 2.2),
            mat_basic(f"adf{i}", (0.05, 0.05, 0.055), rough=0.6, metal=0.7))
        box(f"ad{i}", (-9.24, y, 3.05), (0.06, 2.7, 2.0),
            mat_emit(f"adm{i}", adcols[i % 3], 1.1))

    # signage
    box("signbox", (1.3, 6.0, 3.95), (2.6, 0.16, 0.62),
        mat_basic("signb", (0.03, 0.03, 0.035), rough=0.5))
    box("signdisp", (1.3, 5.90, 3.95), (2.4, 0.04, 0.44),
        mat_emit("signm", (0.95, 0.62, 0.10), 2.6))
    for i in range(6):
        box(f"hang{i}", (2.4, y0 + 8 + i*16, 4.30), (1.8, 0.10, 0.42),
            mat_emit(f"hangm{i}", (0.72, 0.80, 0.95), 1.3))

    # benches
    for i in range(6):
        y = y0 + 6 + i*13.0
        box(f"bench{i}", (4.4, y, 0.46), (0.66, 2.6, 0.10), m_steel)
        for dy in (-1.0, 1.0):
            box(f"bl{i}{dy}", (4.4, y+dy, 0.23), (0.10, 0.10, 0.46), m_steel)

    # tunnel mouth
    box("tun_lip", (-2.0, y1 - 8, 2.7), (22, 1.0, 5.4), m_conc)
    box("tun_void", (-5.4, y1 - 8.4, 2.3), (7.4, 0.6, 4.6),
        mat_basic("void", (0.0, 0.0, 0.0), rough=1.0))
    add_point((-5.4, y1 - 6.0, 2.4), 60, (0.5, 0.7, 1.0), 0.6)
    return y1


def build_train(length=26.0, x=-5.4):
    m_body = mat_basic("tbody", (0.30, 0.32, 0.34), rough=0.28, metal=0.55)
    m_win = mat_emit("twin", (0.88, 0.92, 0.99), 1.25)
    m_skirt = mat_basic("tskirt", (0.05, 0.05, 0.06), rough=0.7)
    objs = []
    objs.append(box("train_body", (x, 0, 2.10), (2.95, length, 3.05), m_body))
    objs.append(box("train_roof", (x, 0, 3.66), (2.55, length*0.94, 0.16), m_skirt))
    objs.append(box("train_skirt", (x, 0, 0.55), (2.75, length*0.98, 0.5), m_skirt))
    # door recesses + windows on platform side
    for i in range(8):
        y = -length/2 + 2.0 + i*3.05
        objs.append(box(f"win{i}", (x+1.49, y, 2.40), (0.05, 2.1, 1.05), m_win))
        objs.append(box(f"dcol{i}", (x+1.50, y+1.5, 2.10), (0.06, 0.12, 2.7), m_skirt))
    objs.append(box("train_face", (x, -length/2-0.12, 2.10), (2.95, 0.22, 3.05), m_body))
    objs.append(box("face_win", (x, -length/2-0.25, 2.85), (2.1, 0.05, 0.65), m_win))
    h1 = add_point((x-0.88, -length/2-0.5, 1.02), 900, (1.0, 0.96, 0.86), 0.14)
    h2 = add_point((x+0.88, -length/2-0.5, 1.02), 900, (1.0, 0.96, 0.86), 0.14)
    objs += [h1, h2]
    for y in (-length/2+4, length/2-4):
        objs.append(box(f"bog{y}", (x, y, 0.5), (2.1, 2.0, 0.66), m_skirt))
    return objs


def build_crowd(n=16, length=52.0, seed=5):
    """commuters with subtle idle animation (sway + micro head turns)"""
    rnd = random.Random(seed)
    v, f = CR.passenger_mesh()
    mats = [mat_basic(f"coat{i}", (0.040+0.018*i, 0.045+0.018*i, 0.055+0.02*i), rough=0.9)
            for i in range(5)]
    people = []
    for i in range(n):
        ob = mesh_object(f"pax{i}", v, f, mats[i % 5])
        ob.location = (rnd.uniform(-0.6, 3.2), rnd.uniform(15.0, length), 0.0)
        ob.rotation_euler = (0, 0, rnd.uniform(-math.pi, math.pi))
        people.append(dict(ob=ob, phase=rnd.uniform(0, 6.28),
                           base=Vector(ob.location), speed=rnd.uniform(0.0, 0.9)))
    return people


# ---------------------------------------------------------------- build scene
L = build_platform()
train = build_train()
train_base = {ob.name: ob.location.y for ob in train}
people = build_crowd(16)

# creature: emerges from the tunnel near the end of the take
cv, cf = CR.build_creature(0.0, 1.0, "walk")
cre = mesh_object("Creature", cv, cf, mat_creature("flesh"))
cobj = CR.Creature("cre", None, cre)
cre.rotation_euler = (0, 0, math.pi)      # walking toward the camera

# a dedicated key light that finds the creature as it emerges
cre_key = add_area((0.0, 40.0, 4.6), (0, 0, 0), 1100, 7.0, (0.62, 0.78, 1.0))

# ---------------------------------------------------------------- camera
bpy.ops.object.camera_add(location=(0, -9.5, 4.3))
cam = bpy.context.object
sc.camera = cam


def look_at(c, target):
    d = Vector(target) - c.location
    c.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def ease(u):
    return u*u*(3-2*u)


def smoothstep(a, b, u):
    x = min(max((u - a) / max(b - a, 1e-6), 0.0), 1.0)
    return x*x*(3-2*x)


def camera_at(u):
    """one continuous move: high wide -> descend -> track along platform ->
       settle and face the tunnel as the train arrives"""
    down = smoothstep(0.0, 0.42, u)
    fwd = smoothstep(0.10, 0.85, u)
    turn = smoothstep(0.55, 1.0, u)

    x = 0.9 - 0.5*down + 0.9*turn
    y = -9.5 + 15.0*fwd
    z = 4.3 - 2.55*down
    cam.location = (x, y, z)

    tx = 0.2 - 0.9*turn
    ty = 18.0 + 26.0*fwd
    tz = 2.6 - 0.5*down
    look_at(cam, (tx, ty, tz))

    cam.data.lens = 25 + 9*down
    # gentle handheld drift
    n = 0.02
    cam.location.x += n*math.sin(u*9.1)
    cam.location.z += n*0.7*math.cos(u*7.3)


# ---------------------------------------------------------------- render loop
t0 = time.time()
if TEST:
    FRAME_LIST = [268]
else:
    FRAME_LIST = list(range(NFRAMES))
for fi, i in enumerate(FRAME_LIST):
    u = i / max(NFRAMES - 1, 1)
    camera_at(u)

    # train glides in from the tunnel and brakes
    arrive = smoothstep(0.45, 0.92, u)
    ty = 62.0 - 50.0*ease(arrive)
    for ob in train:
        ob.location.y = train_base[ob.name] + ty

    # creature follows behind, emerging between the pillars
    emerge = smoothstep(0.62, 1.0, u)
    cre.location = (-5.2 + 4.5*emerge, 72.0 - 60.0*ease(emerge), 0.0)
    cobj.update(i/FPS*0.9, 0.85, "walk")
    cre_key.location = (cre.location.x + 0.5, cre.location.y - 3.0, 4.5)

    # commuters: idle sway, a few drift along the platform
    for p in people:
        ob = p["ob"]
        ph = p["phase"] + i*0.055
        ob.rotation_euler.z += 0.0016*math.sin(ph)
        ob.location.z = 0.006*math.sin(ph*1.7)
        if p["speed"] > 0.45:
            ob.location.y = p["base"].y + 0.012*p["speed"]*i
        if ob.location.y > 60:
            ob.location.y = 2.0

    sc.frame_set(i)
    sc.render.filepath = os.path.join(OUTDIR, f"f_{i:04d}.png")
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {i} {(time.time()-t0)/(fi+1):.1f}s/f", flush=True)
print("TAKE DONE", round(time.time()-t0, 1))
