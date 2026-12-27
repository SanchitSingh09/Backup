"""
THE LAST METRO — 3D scene builder + shot renderer.
Real geometry, real lights, real camera animation, Cycles CPU.

usage: python3 film.py <shot_id> [--test]
"""
import bpy, sys, os, math, random, time
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geom import (mesh_object, update_mesh, mat_basic, mat_emit, mat_creature,
                  mat_concrete, tube, merge, smooth_curve)
from creature import Creature, build_creature, passenger_mesh

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SHOT = ARGS[0] if ARGS else "s1"
TEST = "--test" in ARGS

OUTDIR = "/home/user/the-last-metro/3d/frames"
os.makedirs(OUTDIR, exist_ok=True)

FPS = 24
RES = (720, 405)

# ----------------------------------------------------------------- scene init
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 8
sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.08
sc.cycles.max_bounces = 3
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 1
sc.cycles.caustics_reflective = False
sc.cycles.caustics_refractive = False
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'
sc.render.film_transparent = False
sc.view_settings.view_transform = 'AgX'
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass

# mist for atmospheric depth
vl = bpy.context.view_layer
vl.use_pass_mist = True


def setup_world(color=(0.004, 0.006, 0.010), strength=1.0):
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength
    sc.world = w


def setup_fog(fog_color, mist_start, mist_depth, glare=True, fog_max=0.85):
    """compositor (Blender 5.x node-group API): fog by depth + soft glow"""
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
            except Exception as e:
                print("glare skipped:", e)

        if fog_color is not None:
            mr = ng.nodes.new("ShaderNodeMapRange")
            mr.inputs[1].default_value = mist_start    # From Min
            mr.inputs[2].default_value = mist_start + mist_depth
            mr.inputs[3].default_value = 0.0
            mr.inputs[4].default_value = fog_max
            ng.links.new(rl.outputs["Mist"], mr.inputs[0])
            mix = ng.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.inputs[0].default_value = 0.0          # Factor (driven below)
            mix.inputs[6].default_value = (0, 0, 0, 1)  # A
            mix.inputs[7].default_value = (*fog_color, 1)  # B
            ng.links.new(last, mix.inputs[6])
            ng.links.new(mr.outputs[0], mix.inputs[0])
            last = mix.outputs[2]
        ng.links.new(last, out.inputs[0])
        sc.render.use_compositing = True
    except Exception as e:
        print("fog setup failed (continuing without):", e)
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


# ----------------------------------------------------------------- materials
M_CONC = None
M_FLOOR = None
M_TILE = None
M_METAL = None
M_GLASS = None
M_COAT = None


def init_materials():
    global M_CONC, M_FLOOR, M_TILE, M_METAL, M_GLASS, M_COAT
    M_CONC = mat_concrete("concrete", (0.17, 0.17, 0.18))
    M_FLOOR = mat_concrete("floor", (0.20, 0.20, 0.21), scale=14.0)
    M_TILE = mat_concrete("tile", (0.30, 0.31, 0.32), scale=26.0)
    M_METAL = mat_basic("metal", (0.34, 0.36, 0.38), rough=0.28, metal=0.85)
    M_GLASS = mat_basic("glass", (0.05, 0.07, 0.09), rough=0.12, metal=0.2)
    M_COAT = mat_basic("coat", (0.055, 0.06, 0.07), rough=0.85)


# ----------------------------------------------------------------- sets
def build_station(length=70.0):
    """underground platform: pillars, ceiling lights, tiled wall, track bed"""
    init_materials()
    setup_world((0.005, 0.007, 0.012), 1.0)
    setup_fog((0.035, 0.048, 0.062), 6.0, 55.0)

    # floor + platform
    box("floor", (0, length / 2 - 5, -0.1), (26, length, 0.2), M_FLOOR)
    # tiled back wall
    box("wall", (-9.5, length / 2 - 5, 2.6), (0.4, length, 5.2), M_TILE)
    # ceiling
    box("ceil", (0, length / 2 - 5, 5.15), (26, length, 0.3), M_CONC)

    # pillars, two rows
    for i in range(13):
        y = i * 4.6 - 2
        for x in (-1.4, 3.4):
            box(f"pil_{i}_{x}", (x, y, 2.55), (0.62, 0.62, 5.1), M_CONC)

    # ceiling strip lights (emissive geometry + soft area light)
    lm = mat_emit("strip", (0.78, 0.88, 1.0), 6.0)
    for i in range(13):
        y = i * 4.6 - 2
        for x in (0.6, 1.9):
            box(f"strip_{i}_{x}", (x, y, 4.96), (0.30, 3.4, 0.08), lm)
    for i in range(6):
        add_area((1.2, i * 9.5 - 2, 4.7), (0, 0, 0), 260, 5.0, (0.72, 0.84, 1.0))

    # track bed + rails + platform edge
    box("bed", (-5.2, length / 2 - 5, 0.18), (7.0, length, 0.36),
        mat_concrete("ballast", (0.10, 0.10, 0.11), scale=30))
    for dx in (-0.72, 0.72):
        r = box(f"rail{dx}", (-5.2 + dx, length / 2 - 5, 0.44), (0.12, length, 0.14), M_METAL)
    edge = box("edge", (-1.85, length / 2 - 5, 0.02), (0.22, length, 0.06),
               mat_emit("yellow", (0.85, 0.72, 0.18), 0.55))
    # sleepers
    for i in range(24):
        box(f"sl_{i}", (-5.2, i * 3.0 - 2, 0.24), (2.2, 0.30, 0.12), M_CONC)

    # advertising panels on the wall
    ad_cols = [(0.35, 0.55, 0.75), (0.75, 0.45, 0.25), (0.45, 0.70, 0.55)]
    for i in range(7):
        c = ad_cols[i % 3]
        box(f"ad_{i}", (-9.2, i * 9.0 - 1, 3.0), (0.10, 2.6, 2.0), mat_emit(f"adm{i}", c, 0.9))

    # arrival display
    box("disp", (2.0, 6.0, 4.2), (2.2, 0.12, 0.5), mat_emit("dispmat", (0.9, 0.6, 0.1), 2.2))

    # benches
    for i in range(4):
        box(f"bench_{i}", (2.9, i * 14.0, 0.42), (0.7, 2.4, 0.10), M_METAL)

    # tunnel mouth at far end (dark opening)
    box("tunnel_lip", (0, length - 6, 2.6), (24, 1.0, 5.2), M_CONC)
    box("tunnel_hole", (-5.2, length - 6.4, 2.2), (7.6, 0.5, 4.4),
        mat_basic("void", (0.0, 0.0, 0.0), rough=1.0))
    return length


def crowd(n=20, length=50.0, seed=3):
    """static commuter silhouettes distributed along the platform"""
    rnd = random.Random(seed)
    v, f = passenger_mesh()
    objs = []
    mats = [mat_basic(f"coat{i}", (0.045 + 0.02 * i, 0.05 + 0.02 * i, 0.062 + 0.02 * i),
                      rough=0.9) for i in range(4)]
    for i in range(n):
        ob = mesh_object(f"pax{i}", v, f, mats[i % 4])
        ob.location = (rnd.uniform(-1.2, 3.0), rnd.uniform(2.0, length - 12),
                       rnd.choice([0.0, 0.0, 0.0]))
        ob.rotation_euler = (0, 0, rnd.uniform(-math.pi, math.pi))
        objs.append(ob)
    return objs


def build_train(length=26.0, x=-5.2):
    """modern metro set: body, lit windows, headlights, red tail lights"""
    init_materials()
    body_m = mat_basic("trainbody", (0.26, 0.28, 0.30), rough=0.32, metal=0.6)
    win_m = mat_emit("trainwin", (0.85, 0.90, 0.98), 1.15)
    objs = []
    b = box("train_body", (x, 0, 2.05), (2.9, length, 3.0), body_m)
    objs.append(b)
    # roof detail
    objs.append(box("train_roof", (x, 0, 3.62), (2.5, length * 0.92, 0.18), M_METAL))
    # side windows (facing platform, +x side)
    for i in range(9):
        y = -length / 2 + 1.6 + i * 2.9
        objs.append(box(f"win{i}", (x + 1.47, y, 2.35), (0.06, 2.2, 1.0), win_m))
    # end face + headlights on near end
    objs.append(box("train_face", (x, -length / 2 - 0.1, 2.05), (2.9, 0.2, 3.0), body_m))
    h1 = add_point((x - 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16)
    h2 = add_point((x + 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16)
    objs.extend([h1, h2])
    # red tail lights on far end
    t1 = add_point((x - 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14)
    t2 = add_point((x + 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14)
    objs.extend([t1, t2])
    # bogies
    for y in (-length / 2 + 4, length / 2 - 4):
        objs.append(box(f"bogie{y}", (x, y, 0.55), (2.2, 2.0, 0.7),
                        mat_basic("bogie", (0.06, 0.06, 0.07), rough=0.7)))
    return objs


def build_tunnel(length=90.0):
    """concrete tunnel with cables, walkway and rails"""
    init_materials()
    setup_world((0.003, 0.004, 0.007), 1.0)
    setup_fog((0.012, 0.016, 0.022), 4.0, 40.0)

    # tunnel shell (large cylinder, open ends, inverted normals via scaling)
    cyl = cylinder("shell", (0, length / 2, 2.6), 6.2, length,
                   mat_concrete("tun", (0.13, 0.13, 0.14), scale=8.0),
                   rot=(math.pi / 2, 0, 0), verts=28)
    cyl.scale = (-1, 1, 1)

    # floor / trackbed
    box("tfloor", (0, length / 2, 0.1), (12, length, 0.2),
        mat_concrete("tfloor", (0.09, 0.09, 0.10), scale=18))
    # rails
    for dx in (-0.72, 0.72):
        box(f"trail{dx}", (dx, length / 2, 0.42), (0.12, length, 0.14), M_METAL)
    # maintenance walkway beside the track
    box("walk", (2.9, length / 2, 0.55), (1.8, length, 0.5),
        mat_concrete("walkm", (0.12, 0.12, 0.13), scale=12))
    # handrail
    box("rail_bar", (3.75, length / 2, 1.35), (0.07, length, 0.07), M_METAL)

    # cable bundles along the wall
    for k in range(4):
        pts = [(4.9, y, 1.9 + k * 0.16) for y in range(0, int(length), 3)]
        v, f = tube(pts, [0.045] * len(pts), sides=5)
        mesh_object(f"cable{k}", v, f, mat_basic(f"cab{k}", (0.05, 0.05, 0.055), rough=0.8))

    # sparse tunnel lights (dim, alternating)
    lm = mat_emit("tlight", (0.55, 0.78, 1.0), 3.2)
    for i in range(11):
        y = i * 8.0 + 2
        box(f"tl{i}", (-4.4, y, 5.4), (0.5, 0.18, 0.12), lm)
        if i % 2 == 0:
            add_point((-4.0, y, 5.0), 90, (0.55, 0.75, 1.0), 0.4)
    return length


def build_city(length=260.0):
    """burning city: towers, firelight, smoke haze"""
    init_materials()
    setup_world((0.020, 0.010, 0.006), 1.0)
    setup_fog((0.30, 0.12, 0.05), 30.0, 220.0, fog_max=0.90)

    rnd = random.Random(11)
    tower_m = mat_concrete("tower", (0.07, 0.068, 0.07), scale=3.0)
    win_m = mat_emit("towerwin", (1.0, 0.55, 0.18), 1.1)

    # ground
    box("cground", (0, length / 2, -0.2), (900, length * 1.6, 0.4),
        mat_concrete("cg", (0.045, 0.04, 0.04), scale=6))

    # towers on both sides, leaving a corridor for the train
    for i in range(16):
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
                # lit windows band
                for lvl in range(int(h // 7)):
                    if rnd.random() < 0.35:
                        bpy.ops.mesh.primitive_cube_add(
                            location=(x - side * (wdep / 2 + 0.1), y, 4 + lvl * 7))
                        w = bpy.context.object
                        w.scale = (0.15, wdep * 0.36, 0.9)
                        w.data.materials.append(win_m)

    # fires + glow
    fire_m = mat_emit("fire", (1.0, 0.42, 0.10), 9.0)
    for i in range(14):
        y = rnd.uniform(10, length - 20)
        x = rnd.choice([-1, 1]) * rnd.uniform(16, 70)
        bpy.ops.mesh.primitive_ico_sphere_add(location=(x, y, rnd.uniform(2, 26)),
                                              radius=rnd.uniform(2.5, 7), subdivisions=2)
        bpy.context.object.data.materials.append(fire_m)
        add_point((x, y, rnd.uniform(4, 20)), rnd.uniform(2500, 9000),
                  (1.0, 0.45, 0.12), 3.0)

    # elevated rail deck for the train
    box("deck", (0, length / 2, 6.2), (9, length, 0.6),
        mat_concrete("deckm", (0.09, 0.085, 0.09), scale=5))
    return length


# ----------------------------------------------------------------- camera rigs
def cam_new():
    bpy.ops.object.camera_add(location=(0, -10, 2))
    c = bpy.context.object
    sc.camera = c
    c.data.lens = 32
    c.data.sensor_width = 36
    return c


def look_at(cam, target):
    d = Vector(target) - cam.location
    rq = d.to_track_quat('-Z', 'Y')
    cam.rotation_euler = rq.to_euler()


def ease(u):
    return u * u * (3 - 2 * u)


# ----------------------------------------------------------------- shots
def shot_station(nframes):
    L = build_station()
    crowd(22, length=L - 8)
    cam = cam_new()
    cam.data.lens = 30

    # start wide and high, descend to passenger level, push forward
    for f in range(nframes):
        u = ease(f / (nframes - 1))
        cam.location = (0.9 - 0.2 * u, -6.0 + 9.0 * u, 3.4 - 1.5 * u)
        look_at(cam, (0.2, 26.0, 2.4 - 0.3 * u))
        yield f

    # NOTE: yields happen after we position; caller renders


def shot_arrival(nframes):
    L = build_station()
    crowd(10, length=L - 8)
    train = build_train()
    base_y = {ob.name: ob.location.y for ob in train}
    cam = cam_new()
    cam.data.lens = 38

    # creature waits deep in the tunnel, behind the arriving train
    v, fcs = build_creature(0.0, 0.25, "walk")
    cre = mesh_object("Creature", v, fcs, mat_creature("flesh"))
    cobj = Creature("c", None, cre)
    cre.scale = (1.15, 1.15, 1.15)

    for f in range(nframes):
        u = f / (nframes - 1)
        delta = 52.0 - 46.0 * ease(u)          # train slides toward the platform
        for ob in train:
            ob.location.y = base_y[ob.name] + (delta if ob.name != "deck" else 0)
        cobj.update(f / FPS * 0.5, 0.3, "walk")
        cre.location = (-4.4, 66.0 - 4.0 * u, 0.0)   # follows behind, in the dark
        cam.location = (1.55, 1.0 + 2.5 * u, 2.05)
        look_at(cam, (-5.2, 40.0, 2.10))
        yield f


def shot_platform(nframes):
    L = build_station()
    pax = crowd(8, length=30)
    cam = cam_new()
    cam.data.lens = 40

    v, fcs = build_creature(0.0, 1.0, "walk")
    cre = mesh_object("Creature", v, fcs, mat_creature("flesh"))
    cre.rotation_euler = (0, 0, math.pi)   # facing the camera
    cobj = Creature("c", None, cre)

    for f in range(nframes):
        u = f / (nframes - 1)
        cobj.update(f / FPS * 0.8, 1.0, "walk")
        cre.location = (0.4, 30.0 - 9.0 * ease(u), 0.0)
        for i, ob in enumerate(pax):     # commuters scatter away
            ob.location.y += 0.02
            ob.location.x += 0.006 * (1 if i % 2 else -1)
        cam.location = (1.9 - 0.6 * u, 5.0, 2.30)
        look_at(cam, (0.2, 26.0, 1.75))
        yield f


def shot_pursuit(nframes):
    L = build_tunnel()
    train = build_train()
    base_y = {ob.name: ob.location.y for ob in train}
    cam = cam_new()
    cam.data.lens = 65

    v, fcs = build_creature(0.0, 1.0, "run")
    cre = mesh_object("Creature", v, fcs, mat_creature("flesh"))
    cre.rotation_euler = (0, 0, math.pi)      # running away, after the train
    cobj = Creature("c", None, cre)
    chase = add_area((0.3, 40.0, 4.6), (0, 0, 0), 900, 5.0, (0.60, 0.76, 1.0))

    for f in range(nframes):
        u = f / (nframes - 1)
        cobj.update(f / FPS * 1.1, 1.0, "run")
        cre.location = (0.3, 46.0 - 13.0 * ease(u), 0.0)
        chase.location = (0.3, cre.location.y - 1.0, 4.4)
        for ob in train:
            ob.location.y = base_y[ob.name] - 16.0 * u
        cam.location = (0.9, 20.0, 2.55)
        look_at(cam, (0.15, 40.0, 2.3))
        yield f


def shot_city(nframes):
    L = build_city()
    cam = cam_new()
    cam.data.lens = 50

    # giant creature moving between the towers
    v, fcs = build_creature(0.0, 1.0, "walk")
    giant = mesh_object("Giant", v, fcs, mat_creature("flesh"))
    giant.scale = (5.0, 5.0, 5.0)
    gc = Creature("g", None, giant)

    for f in range(nframes):
        u = f / (nframes - 1)
        gc.update(f / FPS * 0.35, 1.0, "walk")
        giant.location = (-7.0 + 3.0 * u, 128.0 - 14.0 * u, 0.0)
        giant.rotation_euler = (0, 0, math.pi * 0.75)
        cam.location = (2.2 - 0.8 * u, 20.0 + 26.0 * u, 9.5 + 3.0 * u)
        look_at(cam, (0.0, 132.0, 13.0))
        yield f


def shot_final(nframes):
    build_tunnel()
    setup_fog((0.010, 0.012, 0.016), 2.0, 14.0)
    cam = cam_new()
    cam.data.lens = 62

    v, fcs = build_creature(0.0, 0.4, "walk")
    cre = mesh_object("Creature", v, fcs, mat_creature("flesh"))
    cre.rotation_euler = (0, 0, math.pi * 1.15)
    cobj = Creature("c", None, cre)
    cre.location = (0, 10.0, 0)

    # hard flicker light
    key = add_point((1.3, 8.3, 3.7), 1500, (0.72, 0.84, 1.0), 0.35)

    for f in range(nframes):
        u = f / (nframes - 1)
        cobj.update(f / FPS * 0.35, 0.4, "walk")
        key.data.energy = 900 * (0.12 if (f % 17 in (0, 1)) else 1.0)
        cam.location = (0.10, 1.0 + 1.2 * u, 2.35)
        look_at(cam, (0.0, 10.0, 2.95))
        yield f


SHOTS = {
    "s1": (shot_station, 64),
    "s2": (shot_arrival, 64),
    "s3": (shot_platform, 64),
    "s4": (shot_pursuit, 64),
    "s5": (shot_city, 64),
    "s6": (shot_final, 56),
}

fn, nframes = SHOTS[SHOT]
if TEST:
    nframes = 2

gen = fn(nframes)
t0 = time.time()
for i, f in enumerate(gen):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUTDIR, f"{SHOT}_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    el = time.time() - t0
    print(f"FRAME {f+1}/{nframes} {el/(i+1):.1f}s/f", flush=True)
print("SHOT DONE", SHOT, round(time.time() - t0, 1))
