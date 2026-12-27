"""
THE LAST METRO — 3D film, take 3: the PRIMARY CREATURE is in the scene.

Difference to film.py / film2.py (preserved, untouched):
  * the creature is no longer procedural tube geometry — every shot loads the
    supplied Tripo PBR sculpt through creature_rigged_v2.glb and drives it with
    the v2 skeleton (creature_perf.Creature)
  * sets, lighting, fog compositor, colour management and camera language are
    carried over from the previous takes

usage: python3 film3.py -- <shot> [--test]
       shots: s1 s2 s3 s4 s5 s6
"""
import bpy, sys, os, math, random, time
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from geom import mesh_object, mat_basic, mat_emit, mat_concrete, tube
from creature import passenger_mesh
from creature_perf import Creature
import lookdev

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SHOT = ARGS[0] if ARGS else "s1"
TEST = "--test" in ARGS
ONLY = None
if "--frames" in ARGS:
    a, b = ARGS[ARGS.index("--frames") + 1].split(":")
    ONLY = (int(a), int(b))

ROOT = "/home/user/Backup/the-last-metro"
OUTDIR = os.path.join(ROOT, "3d/frames3")
os.makedirs(OUTDIR, exist_ok=True)
FPS = 24
RES = tuple(int(x) for x in os.environ.get("LMM_RES", "720x405").split("x"))

# ------------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = int(os.environ.get("LMM_SAMPLES", "10"))
sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.08
sc.cycles.max_bounces = 3
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 2
sc.cycles.volume_bounces = 1
sc.cycles.transparent_max_bounces = 4
try:
    sc.cycles.volume_step_rate = 8.0      # coarser volume marching = cheaper haze
    sc.cycles.volume_max_steps = 64
    sc.cycles.volume_preview_step_rate = 6.0
except Exception:
    pass
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
bpy.context.view_layer.use_pass_mist = True
sc.view_settings.exposure = -0.25


def setup_world(color=(0.004, 0.006, 0.010), strength=1.0):
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength
    sc.world = w


def setup_fog(fog_color, mist_start, mist_depth, fog_max=0.85, glare=True):
    """depth-based atmospheric fog + soft glow in the compositor.

    Blender 5 no longer exposes a Mist output on Render Layers, so the Depth
    pass is remapped instead (metres from camera -> fog amount)."""
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        out = ng.nodes.new("NodeGroupOutput")
        rl = ng.nodes.new("CompositorNodeRLayers")
        last = rl.outputs["Image"]
        if glare:
            try:
                gl = ng.nodes.new("CompositorNodeGlare")
                gl.inputs["Type"].default_value = 'Fog Glow'
                gl.inputs["Quality"].default_value = 'Medium'
                gl.inputs["Threshold"].default_value = 0.9
                gl.inputs["Size"].default_value = 7
                ng.links.new(last, gl.inputs["Image"])
                last = gl.outputs["Image"]
            except Exception:
                pass
        if fog_color is not None:
            depth = rl.outputs.get("Mist") or rl.outputs.get("Depth")
            mr = ng.nodes.new("ShaderNodeMapRange")
            mr.inputs[1].default_value = mist_start      # From Min (m)
            mr.inputs[2].default_value = mist_start + mist_depth
            mr.inputs[3].default_value = 0.0
            mr.inputs[4].default_value = fog_max
            mr.clamp = True
            ng.links.new(depth, mr.inputs[0])
            mix = ng.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.inputs[6].default_value = (0, 0, 0, 1)
            mix.inputs[7].default_value = (*fog_color, 1)
            ng.links.new(last, mix.inputs[6])
            ng.links.new(mr.outputs[0], mix.inputs[0])
            last = mix.outputs[2]
        ng.links.new(last, out.inputs[0])
        sc.render.use_compositing = True
        print("[fog] enabled", fog_color, mist_start, mist_depth)
    except Exception as e:
        print("[fog] setup failed:", e)
        sc.render.use_compositing = False


def add_area(loc, rot, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L = bpy.context.object
    L.data.energy = energy
    L.data.size = size
    L.data.color = color
    return L


def add_point(loc, energy, color=(1, 1, 1), radius=0.2):
    bpy.ops.object.light_add(type='POINT', location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.color = color
    L.data.shadow_soft_size = radius
    return L


def box(name, loc, size, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    ob.data.materials.append(mat)
    return ob


def cylinder(name, loc, r, depth, mat, rot=(0, 0, 0), verts=20):
    bpy.ops.mesh.primitive_cylinder_add(location=loc, radius=r, depth=depth,
                                        rotation=rot, vertices=verts)
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(mat)
    return ob


M_CONC = M_FLOOR = M_TILE = M_METAL = M_GLASS = M_COAT = None


def init_materials():
    global M_CONC, M_FLOOR, M_TILE, M_METAL, M_GLASS, M_COAT
    M_CONC = lookdev.concrete("concrete", (0.105, 0.108, 0.116))
    M_FLOOR = lookdev.wet_floor("platform_floor", (0.040, 0.042, 0.050),
                                puddle=0.62, scale=2.6)
    M_TILE = lookdev.concrete("tile", (0.150, 0.155, 0.166), bump_scale=40.0,
                              bump_strength=0.3, dirt=0.45)
    M_METAL = mat_basic("metal", (0.34, 0.36, 0.38), rough=0.28, metal=0.85)
    M_GLASS = mat_basic("glass", (0.05, 0.07, 0.09), rough=0.12, metal=0.2)
    M_COAT = mat_basic("coat", (0.055, 0.06, 0.07), rough=0.85)


# --------------------------------------------------------------------- sets
def build_station(length=70.0, flicker_lights=True):
    init_materials()
    setup_world((0.005, 0.007, 0.012), 1.0)
    setup_fog((0.030, 0.043, 0.058), 4.0, 40.0, fog_max=0.93)
    box("floor", (0, length / 2 - 5, -0.1), (26, length, 0.2), M_FLOOR)
    box("wall", (-9.5, length / 2 - 5, 2.6), (0.4, length, 5.2), M_TILE)
    box("ceil", (0, length / 2 - 5, 5.15), (26, length, 0.3), M_CONC)
    for i in range(13):
        y = i * 4.6 - 2
        for x in (-1.4, 3.4):
            box(f"pil_{i}_{x}", (x, y, 2.55), (0.62, 0.62, 5.1), M_CONC)
    # ceiling luminaires: visible tubes + their own light, a few dead/flickering
    lights = []
    dead = {3, 8, 11}
    for i in range(13):
        y = i * 4.6 - 2
        for x in (1.25,):
            box(f"fixture_{i}", (x, y, 5.02), (0.9, 3.6, 0.12),
                mat_basic("fixture_mat", (0.06, 0.062, 0.07), rough=0.45))
            if i in dead:
                continue
            L = lookdev.practical((x, y, 4.90), length=3.3,
                                  color=(0.78, 0.87, 1.0), power=120.0,
                                  radius=0.05)
            lights.append(L)
    # a couple of warm wall practicals for colour separation
    for i in (2, 7, 10):
        L = lookdev.practical((-9.2, i * 8.0, 3.2), length=1.1,
                              color=(1.0, 0.72, 0.42), power=90.0, radius=0.05,
                              fixture=True)
    lookdev.haze(size=(25, length + 4, 9), loc=(0, length / 2 - 5, 4.5),
                 density=float(os.environ.get("LMM_HAZE", "0.016")))
    box("bed", (-5.2, length / 2 - 5, 0.18), (7.0, length, 0.36),
        mat_concrete("ballast", (0.10, 0.10, 0.11), scale=30))
    for dx in (-0.72, 0.72):
        box(f"rail{dx}", (-5.2 + dx, length / 2 - 5, 0.44), (0.12, length, 0.14), M_METAL)
    box("edge", (-1.85, length / 2 - 5, 0.02), (0.22, length, 0.06),
        mat_emit("yellow", (0.85, 0.72, 0.18), 0.55))
    for i in range(24):
        box(f"sl_{i}", (-5.2, i * 3.0 - 2, 0.24), (2.2, 0.30, 0.12), M_CONC)
    ad_cols = [(0.35, 0.55, 0.75), (0.75, 0.45, 0.25), (0.45, 0.70, 0.55)]
    for i in range(7):
        box(f"ad_{i}", (-9.2, i * 9.0 - 1, 3.0), (0.10, 2.6, 2.0),
            mat_emit(f"adm{i}", ad_cols[i % 3], 0.9))
    box("disp", (2.0, 6.0, 4.2), (2.2, 0.12, 0.5), mat_emit("dispmat", (0.9, 0.6, 0.1), 2.2))
    for i in range(4):
        box(f"bench_{i}", (2.9, i * 14.0, 0.42), (0.7, 2.4, 0.10), M_METAL)
    box("tunnel_lip", (0, length - 6, 2.6), (24, 1.0, 5.2), M_CONC)
    box("tunnel_hole", (-5.2, length - 6.4, 2.2), (7.6, 0.5, 4.4),
        mat_basic("void", (0.0, 0.0, 0.0), rough=1.0))
    return length, lights


def crowd(n=20, length=50.0, seed=3):
    rnd = random.Random(seed)
    v, f = passenger_mesh()
    objs = []
    mats = [mat_basic(f"coat{i}", (0.045 + 0.02 * i, 0.05 + 0.02 * i, 0.062 + 0.02 * i),
                      rough=0.9) for i in range(4)]
    for i in range(n):
        ob = mesh_object(f"pax{i}", v, f, mats[i % 4])
        ob.location = (rnd.uniform(-1.2, 3.0), rnd.uniform(4.0, length - 12), 0.0)
        ob.rotation_euler = (0, 0, rnd.uniform(-math.pi, math.pi))
        objs.append(ob)
    return objs


def build_train(length=26.0, x=-5.2):
    init_materials()
    body_m = mat_basic("trainbody", (0.26, 0.28, 0.30), rough=0.32, metal=0.6)
    win_m = mat_emit("trainwin", (0.85, 0.90, 0.98), 1.15)
    objs = []
    objs.append(box("train_body", (x, 0, 2.05), (2.9, length, 3.0), body_m))
    objs.append(box("train_roof", (x, 0, 3.62), (2.5, length * 0.92, 0.18), M_METAL))
    for i in range(9):
        y = -length / 2 + 1.6 + i * 2.9
        objs.append(box(f"win{i}", (x + 1.47, y, 2.35), (0.06, 2.2, 1.0), win_m))
    objs.append(box("train_face", (x, -length / 2 - 0.1, 2.05), (2.9, 0.2, 3.0), body_m))
    objs.append(add_point((x - 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16))
    objs.append(add_point((x + 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16))
    objs.append(add_point((x - 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14))
    objs.append(add_point((x + 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14))
    for y in (-length / 2 + 4, length / 2 - 4):
        objs.append(box(f"bogie{y}", (x, y, 0.55), (2.2, 2.0, 0.7),
                        mat_basic("bogie", (0.06, 0.06, 0.07), rough=0.7)))
    return objs


def build_tunnel(length=90.0, seed=1):
    init_materials()
    setup_world((0.003, 0.004, 0.007), 1.0)
    setup_fog((0.012, 0.016, 0.022), 4.0, 40.0)
    cyl = cylinder("shell", (0, length / 2, 2.6), 6.2, length,
                   mat_concrete("tun", (0.13, 0.13, 0.14), scale=8.0),
                   rot=(math.pi / 2, 0, 0), verts=28)
    cyl.scale = (-1, 1, 1)
    box("tfloor", (0, length / 2, 0.1), (12, length, 0.2),
        lookdev.wet_floor("tunnel_floor", (0.032, 0.034, 0.040), puddle=0.45,
                          scale=1.8))
    lookdev.haze(size=(13, length + 4, 10), loc=(0, length / 2, 3.6),
                 density=float(os.environ.get("LMM_HAZE", "0.016")) * 1.6,
                 color=(0.45, 0.58, 0.80))
    for dx in (-0.72, 0.72):
        box(f"trail{dx}", (dx, length / 2, 0.42), (0.12, length, 0.14), M_METAL)
    box("walk", (2.9, length / 2, 0.55), (1.8, length, 0.5),
        mat_concrete("walkm", (0.12, 0.12, 0.13), scale=12))
    box("rail_bar", (3.75, length / 2, 1.35), (0.07, length, 0.07), M_METAL)
    for k in range(4):
        pts = [(4.9, y, 1.9 + k * 0.16) for y in range(0, int(length), 3)]
        v, f = tube(pts, [0.045] * len(pts), sides=5)
        mesh_object(f"cable{k}", v, f, mat_basic(f"cab{k}", (0.05, 0.05, 0.055), rough=0.8))
    lm = mat_emit("tlight", (0.55, 0.78, 1.0), 3.2)
    pts = []
    for i in range(11):
        y = i * 8.0 + 2
        box(f"tl{i}", (-4.4, y, 5.4), (0.5, 0.18, 0.12), lm)
        if i % 2 == 0:
            pts.append(add_point((-4.0, y, 5.0), 90, (0.55, 0.75, 1.0), 0.4))
    return length, pts


def build_city(length=260.0):
    init_materials()
    setup_world((0.020, 0.010, 0.006), 1.0)
    setup_fog((0.30, 0.12, 0.05), 30.0, 220.0, fog_max=0.90)
    rnd = random.Random(11)
    tower_m = mat_concrete("tower", (0.07, 0.068, 0.07), scale=3.0)
    win_m = mat_emit("towerwin", (1.0, 0.55, 0.18), 1.1)
    box("cground", (0, length / 2, -0.2), (900, length * 1.6, 0.4),
        mat_concrete("cg", (0.045, 0.04, 0.04), scale=6))
    for i in range(14):
        y = i * 15.0 + rnd.uniform(-3, 3)
        for side in (-1, 1):
            for k in range(3):
                h = rnd.uniform(24, 95)
                x = side * (42 + k * 30 + rnd.uniform(-4, 4))
                wdep = rnd.uniform(14, 24)
                bpy.ops.mesh.primitive_cube_add(location=(x, y, h / 2))
                ob = bpy.context.object
                ob.scale = (wdep / 2, wdep / 2, h / 2)
                ob.data.materials.append(tower_m)
                for lvl in range(int(h // 7)):
                    if rnd.random() < 0.35:
                        bpy.ops.mesh.primitive_cube_add(
                            location=(x - side * (wdep / 2 + 0.1), y, 4 + lvl * 7))
                        w = bpy.context.object
                        w.scale = (0.15, wdep * 0.36, 0.9)
                        w.data.materials.append(win_m)
    fire_m = mat_emit("fire", (1.0, 0.42, 0.10), 9.0)
    for i in range(12):
        y = rnd.uniform(10, length - 20)
        x = rnd.choice([-1, 1]) * rnd.uniform(16, 70)
        bpy.ops.mesh.primitive_ico_sphere_add(location=(x, y, rnd.uniform(2, 26)),
                                              radius=rnd.uniform(2.5, 7), subdivisions=2)
        bpy.context.object.data.materials.append(fire_m)
        add_point((x, y, rnd.uniform(4, 20)), rnd.uniform(2500, 9000),
                  (1.0, 0.45, 0.12), 3.0)
    lookdev.haze(size=(110, length, 34), loc=(0, length / 2, 17),
                 density=0.0055, color=(0.95, 0.55, 0.30), anisotropy=0.2)
    box("deck", (0, length / 2, 6.2), (9, length, 0.6),
        mat_concrete("deckm", (0.09, 0.085, 0.09), scale=5))
    return length


# ------------------------------------------------------------------ camera
def cam_new(loc=(0, -10, 2), lens=32):
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.object
    sc.camera = c
    c.data.lens = lens
    c.data.sensor_width = 36
    return c


def look_at(cam, target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def ease(u):
    return u * u * (3 - 2 * u)


def shake(cam, f, amp=0.0, seed=0):
    if amp <= 0:
        return
    cam.location.x += amp * 0.012 * math.sin(f * 1.7 + seed)
    cam.location.z += amp * 0.009 * math.cos(f * 2.3 + seed * 1.7)


# ------------------------------------------------------------------- shots
def shot_station(n):
    L, lights = build_station()
    crowd(20, length=L - 8)
    cam = cam_new(lens=30)
    for f in range(n):
        u = ease(f / (n - 1))
        cam.location = (0.9 - 0.2 * u, -6.0 + 9.0 * u, 3.4 - 1.5 * u)
        look_at(cam, (0.2, 26.0, 2.4 - 0.3 * u))
        for i, Lt in enumerate(lights):
            Lt.data.energy = 260 * (0.25 if (f + i * 7) % 41 < 2 else 1.0)
        yield f


def shot_arrival(n):
    L, lights = build_station()
    crowd(10, length=L - 8)
    train = build_train()
    base = {o.name: o.location.y for o in train}
    cam = cam_new(lens=38)
    cre = Creature(location=(-2.9, 58.0, 0.0), yaw=math.pi, scale=1.05)
    rim = lookdev.creature_rim(lambda: (cre.arm.location.x, cre.arm.location.y, 1.9),
                               power=700, size=1.2, offset=(0.2, 3.0, 2.2))
    for f in range(n):
        u = f / (n - 1)
        delta = 52.0 - 46.0 * ease(u)
        for ob in train:
            ob.location.y = base[ob.name] + delta
        cre.arm.location.y = 58.0 - 13.0 * ease(u)     # emerges from the tunnel
        cre.perform(f / FPS * 0.5, "stalk")
        rim.location = (cre.arm.location.x + 0.2, cre.arm.location.y + 3.0, 4.1)
        d = Vector((cre.arm.location.x, cre.arm.location.y, 1.9)) - rim.location
        rim.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cam.location = (1.55, 1.0 + 2.5 * u, 2.05)
        look_at(cam, (-5.0, 42.0, 2.10))
        shake(cam, f, 0.2)
        yield f


def shot_platform(n):
    L, lights = build_station()
    pax = crowd(9, length=34)
    cam = cam_new(lens=40)
    cre = Creature(location=(0.4, 30.0, 0.0), yaw=0.0, scale=1.0)
    rim = lookdev.creature_rim(lambda: (cre.arm.location.x, cre.arm.location.y, 1.9),
                               power=1400, offset=(0.4, 2.0, 2.4))
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 30.0 - 11.0 * ease(u)
        cre.perform(f / FPS * 0.8, "walk")
        for i, ob in enumerate(pax):
            ob.location.y += 0.02
            ob.location.x += 0.006 * (1 if i % 2 else -1)
        rim.location = (cre.arm.location.x + 0.4, cre.arm.location.y + 2.0, 4.3)
        d = Vector((cre.arm.location.x, cre.arm.location.y, 1.9)) - rim.location
        rim.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cam.location = (1.9 - 0.5 * u, 5.0, 2.30 - 0.2 * u)
        look_at(cam, (0.2, 24.0, 1.80))
        shake(cam, f, 0.35)
        yield f


def shot_pursuit(n):
    L, pts = build_tunnel()
    cam = cam_new(lens=58)
    cre = Creature(location=(0.3, 40.0, 0.0), yaw=math.pi, scale=1.0)
    chase = add_area((0.3, 34.0, 4.6), (0, 0, 0), 900, 5.0, (0.60, 0.76, 1.0))
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 40.0 - 15.0 * ease(u)
        cre.perform(f / FPS * 1.2, "run")
        chase.location = (0.3, cre.arm.location.y - 1.2, 4.4)
        cam.location = (0.9, 20.0 + 4.0 * u, 2.55)
        look_at(cam, (0.15, 34.0, 2.2))
        shake(cam, f, 0.9)
        yield f


def shot_city(n):
    L = build_city()
    cam = cam_new(lens=50)
    giant = Creature(location=(-7.0, 128.0, 0.0), yaw=math.pi * 0.75, scale=5.0)
    rim = add_point((-4.0, 120.0, 26.0), 24000, (1.0, 0.48, 0.16), 4.0)
    for f in range(n):
        u = f / (n - 1)
        giant.arm.location = (-7.0 + 3.0 * u, 128.0 - 14.0 * u, 0.0)
        giant.perform(f / FPS * 0.45, "walk")
        cam.location = (2.2 - 0.8 * u, 20.0 + 26.0 * u, 9.5 + 3.0 * u)
        look_at(cam, (0.0, 132.0, 13.0))
        shake(cam, f, 0.25)
        yield f


def shot_final(n):
    L, pts = build_tunnel(40.0)
    hz = bpy.data.objects.get("haze")
    if hz:                                    # keep the close-up readable
        for m in hz.data.materials:
            if m.use_nodes:
                for nd in m.node_tree.nodes:
                    if nd.type == 'PRINCIPLED_VOLUME':
                        nd.inputs["Density"].default_value = 0.009
    cam = cam_new(lens=62)
    cre = Creature(location=(0.0, 10.0, 0.0), yaw=math.pi * 1.12, scale=1.0)
    key = add_point((1.3, 8.3, 3.7), 520, (0.72, 0.84, 1.0), 0.30)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 10.0 - 1.2 * ease(u)
        cre.perform(f / FPS * 0.55, "stalk", reach=0.25 * ease(max(0.0, u - 0.55) * 2))
        key.data.energy = 520 * (0.12 if (f % 17 in (0, 1)) else 1.0)
        cam.location = (0.10, 1.0 + 1.35 * u, 2.35)
        look_at(cam, (0.0, 9.4, 2.9))
        shake(cam, f, 0.1)
        yield f


SHOTS = {
    "s1": (shot_station, 96),
    "s2": (shot_arrival, 96),
    "s3": (shot_platform, 96),
    "s4": (shot_pursuit, 96),
    "s5": (shot_city, 96),
    "s6": (shot_final, 88),
}

if SHOT not in SHOTS:
    raise SystemExit(f"unknown shot {SHOT}")
fn, nframes = SHOTS[SHOT]
SCALE = float(os.environ.get("LMM_SHOT_SCALE", "1"))
nframes = max(2, int(nframes * SCALE))
if TEST:
    nframes = 2

t0 = time.time()
for i, f in enumerate(fn(nframes)):
    if ONLY and not (ONLY[0] <= f < ONLY[1]):
        continue
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUTDIR, f"{SHOT}_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    el = time.time() - t0
    print(f"FRAME {f+1}/{nframes} {el/max(1, i+1):.1f}s/f", flush=True)
print("SHOT DONE", SHOT, round(time.time() - t0, 1))
