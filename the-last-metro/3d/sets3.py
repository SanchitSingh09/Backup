"""
THE LAST METRO — set library for take 4 (full length).

Carries the station / train / tunnel / city sets from take 3 unchanged in
layout, and adds the interior locations the full cut needs:

    build_carriage()   metro carriage interior: seats, poles, strip lights,
                       window bands, sliding doors, aisle
    build_city_street() ground-level burning street for the crawler / clinger

Everything is real geometry lit by Cycles and dressed with 3d/lookdev.py
(wet floor, concrete, haze, practicals).
"""
import bpy, math, random, os
import numpy as np
from mathutils import Vector

from geom import mesh_object, mat_basic, mat_emit, mat_concrete, tube
from creature import passenger_mesh
import lookdev
import materials2 as M2
import detail


# ------------------------------------------------------------------ helpers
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


def add_spot(loc, target, energy, color=(1, 1, 1), angle=0.5, blend=0.4):
    bpy.ops.object.light_add(type='SPOT', location=loc)
    L = bpy.context.object
    L.data.energy = energy
    L.data.color = color
    L.data.spot_size = angle
    L.data.spot_blend = blend
    d = Vector(target) - L.location
    L.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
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


def look_at(c, target):
    d = Vector(target) - c.location
    c.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def ease(u):
    return u * u * (3 - 2 * u)


def shake(cam, f, amp=0.0, seed=0):
    if amp <= 0:
        return
    cam.location.x += amp * 0.012 * math.sin(f * 1.7 + seed)
    cam.location.z += amp * 0.009 * math.cos(f * 2.3 + seed * 1.7)


M = {}


def init_materials():
    if M:
        return M
    M["conc"] = lookdev.concrete("concrete", (0.105, 0.108, 0.116))
    M["floor"] = lookdev.wet_floor("platform_floor", (0.040, 0.042, 0.050),
                                   puddle=0.62, scale=2.6)
    M["tile"] = lookdev.concrete("tile", (0.150, 0.155, 0.166), bump_scale=40.0,
                                 bump_strength=0.3, dirt=0.45)
    M["metal"] = mat_basic("metal", (0.34, 0.36, 0.38), rough=0.28, metal=0.85)
    M["steel"] = lookdev.concrete("train_steel", (0.16, 0.17, 0.185),
                                  bump_scale=18, bump_strength=0.1, dirt=0.2)
    M["coat"] = mat_basic("coat", (0.055, 0.06, 0.07), rough=0.85)
    M["seat"] = mat_basic("seat", (0.030, 0.048, 0.062), rough=0.62)
    M["seat"] = mat_basic("seat", (0.030, 0.048, 0.062), rough=0.62)
    M["glass"] = mat_basic("car_glass", (0.015, 0.018, 0.022), rough=0.05, metal=0.85)


def glass_clear(name="car_glass_clear"):
    """see-through pane for the window-runner / window-strike shots"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.72, 0.78, 0.82, 1)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 1.0
    elif "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = 1.45
    return m
    return M


# ------------------------------------------------------------------ station
def build_station(length=70.0):
    # LMM_SET=blockout keeps the original block-out for A/B frames.
    if os.environ.get("LMM_SET", "detailed") == "detailed":
        try:
            import station
            return station.build_station(length=length)
        except Exception as exc:            # never lose a shot to the new set
            print("[station] constructed build failed (%s) - block-out" % exc)
    init_materials()
    lookdev.grade_world((0.005, 0.007, 0.012), 1.0, -0.25)
    box("floor", (0, length / 2 - 5, -0.1), (26, length, 0.2), M["floor"])
    box("wall", (-9.5, length / 2 - 5, 2.6), (0.4, length, 5.2), M["tile"])
    box("ceil", (0, length / 2 - 5, 5.15), (26, length, 0.3), M["conc"])
    for i in range(13):
        y = i * 4.6 - 2
        for x in (-1.4, 3.4):
            box(f"pil_{i}_{x}", (x, y, 2.55), (0.62, 0.62, 5.1), M["conc"])
    lights = []
    dead = {3, 8, 11}
    for i in range(13):
        y = i * 4.6 - 2
        box(f"fixture_{i}", (1.25, y, 5.02), (0.9, 3.6, 0.12),
            mat_basic("fixture_mat", (0.06, 0.062, 0.07), rough=0.45))
        if i in dead:
            continue
        lights.append(lookdev.practical((1.25, y, 4.90), length=3.3,
                                        color=(0.78, 0.87, 1.0), power=120.0,
                                        radius=0.05))
    for i in (2, 7, 10):
        lookdev.practical((-9.2, i * 8.0, 3.2), length=1.1,
                          color=(1.0, 0.72, 0.42), power=90.0, radius=0.05)
    box("bed", (-5.2, length / 2 - 5, 0.18), (7.0, length, 0.36),
        lookdev.concrete("ballast", (0.07, 0.07, 0.08), bump_scale=40))
    for dx in (-0.72, 0.72):
        box(f"rail{dx}", (-5.2 + dx, length / 2 - 5, 0.44), (0.12, length, 0.14), M["metal"])
    box("edge", (-1.85, length / 2 - 5, 0.02), (0.22, length, 0.06),
        mat_emit("yellow", (0.85, 0.72, 0.18), 0.55))
    for i in range(24):
        box(f"sl_{i}", (-5.2, i * 3.0 - 2, 0.24), (2.2, 0.30, 0.12), M["conc"])
    ad_cols = [(0.35, 0.55, 0.75), (0.75, 0.45, 0.25), (0.45, 0.70, 0.55)]
    for i in range(7):
        box(f"ad_{i}", (-9.2, i * 9.0 - 1, 3.0), (0.10, 2.6, 2.0),
            mat_emit(f"adm{i}", ad_cols[i % 3], 0.9))
    box("disp", (2.0, 6.0, 4.2), (2.2, 0.12, 0.5), mat_emit("dispmat", (0.9, 0.6, 0.1), 2.2))
    for i in range(4):
        box(f"bench_{i}", (2.9, i * 14.0, 0.42), (0.7, 2.4, 0.10), M["metal"])
    box("tunnel_lip", (0, length - 6, 2.6), (24, 1.0, 5.2), M["conc"])
    box("tunnel_hole", (-5.2, length - 6.4, 2.2), (7.6, 0.5, 4.4),
        mat_basic("void", (0.0, 0.0, 0.0), rough=1.0))
    lookdev.haze(size=(25, length + 4, 9), loc=(0, length / 2 - 5, 4.5),
                 density=float(os.environ.get("LMM_HAZE", "0.016")))
    return length, lights


def crowd(n=20, length=50.0, seed=3, xr=(-1.2, 3.0), yr=(4.0, None),
          scale_r=(0.93, 1.07), real=None):
    """Passengers.  Default: Rocketbox avatar characters (`avatars.py`).
    Set LMM_PAX=silhouette (or pass real=False) for the old lofted crowd."""
    use_real = (os.environ.get("LMM_PAX", "avatars") != "silhouette") if real is None else real
    if use_real:
        try:
            import avatars
            return avatars.roots(avatars.crowd(n, seed=seed, length=length,
                                               xr=xr, yr=yr,
                                               scale_r=scale_r))
        except Exception as e:                      # avatars not fetched
            print("[pax] avatars unavailable (%s) — falling back" % e)
    return _crowd_silhouette(n, length, seed, xr, yr, scale_r)


def _crowd_silhouette(n=20, length=50.0, seed=3, xr=(-1.2, 3.0), yr=(4.0, None),
                      scale_r=(0.93, 1.07)):
    """commuter silhouettes: varied height, build, hat and bag so the crowd
    reads as people instead of repeated slabs"""
    rnd = random.Random(seed)
    v, f = passenger_mesh()
    objs = []
    coats = []
    for i in range(5):
        g = 0.052 + 0.016 * i
        coats.append(mat_basic(f"coat{i}", (g * 0.92, g, g * 1.18), rough=0.88))
    hats = [mat_basic(f"hat{i}", (0.030, 0.030, 0.036), rough=0.95) for i in range(2)]
    bags = [mat_basic(f"bag{i}", (0.055, 0.042, 0.034), rough=0.85) for i in range(2)]
    y1 = length - 12 if yr[1] is None else yr[1]
    for i in range(n):
        sc = rnd.uniform(*scale_r)
        ob = mesh_object(f"pax{i}", v, f, coats[i % 5])
        ob.location = (rnd.uniform(*xr), rnd.uniform(yr[0], y1), 0.0)
        ob.rotation_euler = (0, 0, rnd.choice([rnd.uniform(-1.0, 1.0),
                                               math.pi + rnd.uniform(-0.7, 0.7)]))
        ob.scale = (sc * rnd.uniform(0.92, 1.08), sc * rnd.uniform(0.92, 1.08),
                    sc * rnd.uniform(0.96, 1.06))
        if rnd.random() < 0.45:                       # hat
            h = box(f"hatm{i}", (0, 0, 0), (0.115, 0.115, 0.075),
                    hats[i % 2])
            h.parent = ob
            h.location = (0, 0.02, 1.70)
        if rnd.random() < 0.4:                        # bag / briefcase
            b = box(f"bagm{i}", (0, 0, 0), (0.07, 0.14, 0.17), bags[i % 2])
            b.parent = ob
            b.location = (0.26, 0.02, 0.78)
        objs.append(ob)
    return objs


# -------------------------------------------------------------------- train
_TRAIN_P = None


def build_train(length=26.0, x=-5.2, city=False):
    init_materials()
    global _TRAIN_P
    _TRAIN_P = M2.build_palette(0.7)
    body_m = mat_basic("trainbody", (0.26, 0.28, 0.30), rough=0.32, metal=0.6)
    # Two brightnesses, alternated per window: a carriage of identical white cards reads as a
    # strip light, not as people sitting inside (the §136 lesson, applied to the train).
    win_ms = [mat_emit("trainwin", (0.85, 0.90, 0.98), 1.15),
              mat_emit("trainwin_b", (0.85, 0.90, 0.98), 0.45)] if not city else \
        [mat_emit("trainwin_city", (0.66, 0.80, 1.0), 1.0),
         mat_emit("trainwin_city_b", (0.66, 0.80, 1.0), 0.38)]
    objs = [box("train_body", (x, 0, 2.05), (2.9, length, 3.0), body_m)]
    objs.append(box("train_roof", (x, 0, 3.62), (2.5, length * 0.92, 0.18), M["metal"]))
    for i in range(9):
        y = -length / 2 + 1.6 + i * 2.9
        objs.append(box(f"win{i}", (x + 1.47, y, 2.35), (0.06, 2.2, 1.0), win_ms[i % 2]))
        # Glazing bars.  A 2.2 x 1.0 emissive box seen side-on is a floating white card at HD --
        # the §136 lesson, applied to the outside of the train (found on s22's parked train, §153).
        for ob_ in (box(f"winf{i}t", (x + 1.52, y, 2.87), (0.04, 2.20, 0.08), M["metal"]),
                    box(f"winf{i}b", (x + 1.52, y, 1.83), (0.04, 2.20, 0.08), M["metal"]),
                    box(f"winf{i}l", (x + 1.52, y - 1.13, 2.35), (0.04, 0.08, 1.00), M["metal"]),
                    box(f"winf{i}r", (x + 1.52, y + 1.13, 2.35), (0.04, 0.08, 1.00), M["metal"]),
                    box(f"winf{i}m", (x + 1.52, y, 2.35), (0.04, 0.10, 1.00), M["metal"])):
            objs.append(ob_)
    objs.append(box("train_face", (x, -length / 2 - 0.1, 2.05), (2.9, 0.2, 3.0), body_m))
    objs.append(add_point((x - 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16))
    objs.append(add_point((x + 0.85, -length / 2 - 0.4, 1.05), 700, (1.0, 0.96, 0.86), 0.16))
    objs.append(add_point((x - 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14))
    objs.append(add_point((x + 0.85, length / 2 + 0.4, 1.1), 260, (1.0, 0.10, 0.06), 0.14))
    for y in (-length / 2 + 4, length / 2 - 4):
        objs.append(box(f"bogie{y}", (x, y, 0.55), (2.2, 2.0, 0.7),
                        mat_basic("bogie", (0.06, 0.06, 0.07), rough=0.7)))
    detail.train_exterior(_TRAIN_P, length, x)
    return objs


def build_carriage(length=18.0, origin=(0.0, 0.0, 0.0), city_outside=None,
                   clear_glass=False):
    """metro carriage interior.  Floor at origin z, aisle along +y.

    city_outside: ('tunnel', color) or ('city', (r,g,b)) - what the windows
    show, as an emissive band outside the carriage.
    """
    # LMM_CAR=blockout keeps the original block-out available for A/B frames;
    # anything else (the default) uses the constructed carriage.
    if os.environ.get("LMM_CAR", "detailed") == "detailed":
        try:
            import interior
            return interior.build_carriage(length=length, origin=origin,
                                           clear_glass=clear_glass,
                                           city_outside=city_outside)
        except Exception as exc:            # never lose a shot to the new set
            print("[carriage] constructed build failed (%s) - block-out" % exc)
    init_materials()
    ox, oy, oz = origin
    W, H, L = 3.0, 2.55, length
    WALL = 0.08
    objs = []

    objs.append(box("car_floor", (ox, oy, oz - 0.05), (W, L, 0.1), M["steel"]))
    objs.append(box("car_ceil", (ox, oy, oz + H), (W, L, 0.12), M["steel"]))

    # side walls: split into sill / band / header so the window band is open
    for side in (-1, 1):
        x = ox + side * W / 2
        objs.append(box(f"car_sill{side}", (x, oy, oz + 0.35), (WALL, L, 0.7), M["steel"]))
        objs.append(box(f"car_head{side}", (x, oy, oz + H - 0.28), (WALL, L, 0.56), M["steel"]))
        # window mullions
        for i in range(7):
            y = oy - L / 2 + 1.3 + i * 2.55
            objs.append(box(f"mull{side}{i}", (x, y, oz + 1.35), (WALL, 0.12, 0.9), M["steel"]))
        # glass band
        if not clear_glass:                        # open window: reliable read
            objs.append(box(f"glass{side}", (x, oy, oz + 1.35), (0.02, L, 0.9),
                            M["glass"]))
        # ad strip above the window band + floor edge stripe
        objs.append(box(f"adband{side}", (x - side * 0.06, oy, oz + H - 0.72),
                        (0.03, L * 0.9, 0.34),
                        mat_emit(f"adbandm{side}", (0.55, 0.68, 0.85), 0.55)))
        objs.append(box(f"strip{side}", (x - side * 0.03, oy, oz + 0.72),
                        (0.02, L, 0.035),
                        mat_emit(f"stripm{side}", (0.85, 0.70, 0.15), 0.9)))
    # hand straps
    for i in range(9):
        y = oy - L / 2 + 1.4 + i * 1.9
        for side in (-1, 1):
            objs.append(box(f"strap{i}{side}", (ox + side * 0.42, y, oz + H - 0.62),
                            (0.04, 0.06, 0.30), M["metal"]))

    # seats: two rows facing the aisle
    for i in range(6):
        y = oy - L / 2 + 2.0 + i * 2.6
        for side in (-1, 1):
            x = ox + side * 1.02
            objs.append(box(f"seat{i}{side}", (x, y, oz + 0.45), (0.9, 1.7, 0.12), M["seat"]))
            objs.append(box(f"seatback{i}{side}", (x + side * 0.42, y, oz + 0.80),
                            (0.1, 1.7, 0.66), M["seat"]))
    # grab poles + ceiling lamps
    for i in range(5):
        y = oy - L / 2 + 2.6 + i * 3.2
        for side in (-1, 1):
            cylinder(f"pole{i}{side}", (ox + side * 0.55, y, oz + H / 2), 0.028, H,
                     M["metal"], verts=10)
    tubes = []
    for i in range(6):
        y = oy - L / 2 + 1.6 + i * 2.9
        objs.append(box(f"ctube{i}", (ox, y, oz + H - 0.14), (1.5, 1.9, 0.05),
                        mat_emit(f"ctube{i}_m", (0.86, 0.92, 1.0), 1.7)))
        tubes.append(add_area((ox, y, oz + H - 0.2), (0, 0, 0), 26, 1.8,
                              (0.80, 0.88, 1.0)))
    # end walls + sliding doors
    for end, ny in ((0, oy - L / 2), (1, oy + L / 2)):
        objs.append(box(f"endwall{end}", (ox, ny, oz + H / 2), (W, 0.1, H), M["steel"]))
        objs.append(box(f"doors{end}", (ox, ny, oz + 1.0), (1.5, 0.06, 2.0),
                        mat_emit(f"doorglow{end}", (0.30, 0.42, 0.55), 0.18)))
        objs.append(add_area((ox, ny + (0.35 if end else -0.35), oz + 1.9),
                             (math.pi / 2 if end else -math.pi / 2, 0, 0),
                             18, 1.2, (0.55, 0.70, 0.90)))

    # what the windows show
    if city_outside:
        kind, col = city_outside
        em = mat_emit("outside", col, 2.2 if kind == "city" else 0.7)
        for side in (-1, 1):
            x = ox + side * 6.0
            objs.append(box(f"outside{side}", (x, oy, oz + 1.6), (0.1, L * 2.2, 3.2), em))
    return objs


# ------------------------------------------------------------------- tunnel
def build_tunnel(length=90.0):
    init_materials()
    lookdev.grade_world((0.003, 0.004, 0.007), 1.0, -0.25)
    cyl = cylinder("shell", (0, length / 2, 2.6), 6.2, length,
                   lookdev.concrete("tun", (0.11, 0.11, 0.12), bump_scale=12),
                   rot=(math.pi / 2, 0, 0), verts=28)
    cyl.scale = (-1, 1, 1)
    box("tfloor", (0, length / 2, 0.1), (12, length, 0.2),
        lookdev.wet_floor("tunnel_floor", (0.032, 0.034, 0.040), puddle=0.45, scale=1.8))
    for dx in (-0.72, 0.72):
        box(f"trail{dx}", (dx, length / 2, 0.42), (0.12, length, 0.14), M["metal"])
    box("walk", (2.9, length / 2, 0.55), (1.8, length, 0.5),
        lookdev.concrete("walkm", (0.10, 0.10, 0.11), bump_scale=16))
    box("rail_bar", (3.75, length / 2, 1.35), (0.07, length, 0.07), M["metal"])
    # The walkway was one 1.8 m slab under a handrail with no posts.  At 400 px that is a
    # maintenance walk; at 1080p it is a pale plinth, and a creature standing on it looks
    # pasted onto a studio table -- which is exactly what s05 read as (§155).  Kerb, expansion
    # joints, grime along the track edge and posts under the rail cost thirty boxes and give
    # the thing a scale and a surface.  No rnd() draws here, so the tunnel is otherwise unchanged.
    _joint = lookdev.concrete("walkjoint", (0.030, 0.031, 0.034), bump_scale=24)
    for i in range(int(length / 3.0)):
        box("walkj%d" % i, (2.9, i * 3.0 + 1.0, 0.802), (1.8, 0.05, 0.008), _joint)
    box("walk_kerb", (2.05, length / 2, 0.83), (0.10, length, 0.06), _joint)
    box("walk_grime", (2.28, length / 2, 0.801), (0.34, length, 0.006),
        lookdev.concrete("walkgrime", (0.044, 0.042, 0.041), bump_scale=30))
    for i in range(int(length / 4.0)):
        box("railpost%d" % i, (3.75, i * 4.0 + 2.0, 1.07), (0.05, 0.05, 0.56), M["metal"])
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
    lookdev.haze(size=(13, length + 4, 10), loc=(0, length / 2, 3.6),
                 density=float(os.environ.get("LMM_HAZE", "0.016")) * 1.6,
                 color=(0.45, 0.58, 0.80))
    return length, pts


# -------------------------------------------------------------------- city
def build_city(length=260.0):
    init_materials()
    lookdev.grade_world((0.004, 0.011, 0.030), 1.0, -0.15)
    rnd = random.Random(11)
    tower_m = lookdev.concrete("tower", (0.050, 0.056, 0.068), bump_scale=6)   # blue-grey
    # Three brightnesses instead of one, picked by index rather than by rnd() so the street's
    # layout is untouched (§135).  A single emissive strength on every window in a tower makes
    # them read as one white card each; variation is most of what makes them read as windows.
    win_ms = [mat_emit("towerwin%d" % j, (0.60, 0.75, 1.0), 0.30 + 0.15 * j)
              for j in range(3)]
    box("cground", (0, length / 2, -0.2), (900, length * 1.6, 0.4),
        lookdev.concrete("cg", (0.030, 0.040, 0.058), bump_scale=8))
    # Tunnel mouth: the street starts at a portal with a dark bore behind it, so a train can come
    # OUT of somewhere instead of already being there (§137's missing piece).  Nothing lights the
    # bore -- what makes it read as a tunnel is that it is the only place with no light in it.
    portal_m = lookdev.concrete("portal", (0.045, 0.050, 0.060), bump_scale=8)
    bore_m = mat_basic("tunnel_bore", (0.010, 0.011, 0.013), rough=0.92)
    _op_hw = 4.6                                    # half width of the opening
    box("portal_l", (-(20.0 + _op_hw) / 2.0 - 0.0, -4.0, 5.0),
        (20.0 - _op_hw, 1.4, 10.0), portal_m)
    box("portal_r", ((20.0 + _op_hw) / 2.0, -4.0, 5.0), (20.0 - _op_hw, 1.4, 10.0), portal_m)
    box("portal_top", (0, -4.0, 8.6), (2 * _op_hw, 1.4, 2.8), portal_m)
    box("bore_floor", (0, -20.0, -0.05), (2 * _op_hw, 32.0, 0.10), bore_m)
    box("bore_ceil", (0, -20.0, 7.2), (2 * _op_hw, 32.0, 0.20), bore_m)
    box("bore_l", (-_op_hw, -20.0, 3.6), (0.25, 32.0, 7.2), bore_m)
    box("bore_r", (_op_hw, -20.0, 3.6), (0.25, 32.0, 7.2), bore_m)
    box("bore_end", (0, -36.0, 3.6), (2 * _op_hw + 1.0, 0.30, 7.2), bore_m)
    # A hole in a wall is not a tunnel mouth (§142).  What makes one legible is the edge: a
    # two-step moulding proud of the wall, a keystone over the centre, pilasters at the jambs and a
    # row of rivets along the lintel -- all of which exist to catch light the wall behind them
    # cannot.  Everything here is a constant; no rnd() draws, so the street is unchanged (§135).
    frame_m = lookdev.concrete("portal_frame", (0.085, 0.090, 0.100), bump_scale=14)
    dark_m = lookdev.concrete("portal_recess", (0.030, 0.032, 0.036), bump_scale=20)
    _fy = -3.30                                             # front face of the portal wall
    _w = 0.45                                               # outer moulding width
    box("pm_l", (-(_op_hw + _w / 2), _fy + 0.09, (7.2 + _w) / 2),
        (_w, 0.18, 7.2 + _w), frame_m)
    box("pm_r", ((_op_hw + _w / 2), _fy + 0.09, (7.2 + _w) / 2),
        (_w, 0.18, 7.2 + _w), frame_m)
    box("pm_t", (0, _fy + 0.09, 7.2 + _w / 2), (2 * (_op_hw + _w), 0.18, _w), frame_m)
    # second, recessed step: reads as a shadow line all the way round the opening
    box("ps_l", (-(_op_hw + 0.07), _fy - 0.03, 3.6), (0.14, 0.06, 7.2), dark_m)
    box("ps_r", ((_op_hw + 0.07), _fy - 0.03, 3.6), (0.14, 0.06, 7.2), dark_m)
    box("ps_t", (0, _fy - 0.03, 7.2 - 0.07), (2 * _op_hw, 0.06, 0.14), dark_m)
    # keystone, proud of the moulding
    box("key_stone", (0, _fy + 0.19, 7.2 + _w / 2 + 0.10), (0.95, 0.28, 0.62), frame_m)
    # jamb pilasters, taller than the opening so the mouth sits inside something
    for _s in (-1, 1):
        box("pilaster_%d" % _s, (_s * (_op_hw + _w + 0.36), _fy + 0.16, 3.85),
            (0.72, 0.24, 7.7), frame_m)
    # rivets along the lintel: they are why a lit edge reads as plate rather than as a strip
    for _i in range(13):
        box("rivet_%d" % _i, (-4.2 + _i * 0.7, _fy + 0.19, 7.2 + _w / 2 + 0.10),
            (0.075, 0.075, 0.075), dark_m)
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
                        w.data.materials.append(
                            win_ms[(i * 3 + k * 5 + lvl + (side + 1)) % 3])
    fire_m = mat_emit("fire", (0.95, 0.58, 0.30), 3.5)   # accent, not key light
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
        lookdev.concrete("deckm", (0.08, 0.076, 0.08), bump_scale=10))
    return length


def build_city_street(length=140.0):
    """ground level: road, wrecks, burning shopfronts — crawler / clinger beat"""
    init_materials()
    lookdev.grade_world((0.004, 0.012, 0.032), 1.0, -0.1)   # was sodium-tinted (R/B 3.75)
    rnd = random.Random(23)
    box("road", (0, length / 2, 0.0), (26, length, 0.2),
        lookdev.wet_floor("road_wet", (0.028, 0.026, 0.026), puddle=0.5, scale=1.4))
    for side in (-1, 1):
        box(f"front{side}", (side * 20, length / 2, 6.0), (14, length, 12.0),
            lookdev.concrete(f"frontm{side}", (0.052, 0.062, 0.078), bump_scale=6))
        # lit shopfront bands
        mull_m = lookdev.concrete(f"mullionm{side}", (0.035, 0.037, 0.042), bump_scale=30)
        for i in range(9):
            y = 4 + i * 15
            # Deterministic variation, NOT another rnd() draw: every draw here shifts the wrecks
            # and the fires below it and silently relayouts the street (§135).
            k = ((i * 7 + (side + 1) * 5) % 11) / 11.0
            box(f"shop{side}{i}", (side * 12.9, y, 2.2), (0.1, 6.0, 3.2),
                mat_emit(f"shopm{side}{i}", (0.80, 0.84, 0.95), 0.34 + 0.34 * k))
            # Glazing in front of the band.  A bare emissive slab the size of a shop reads as a
            # blank white card no matter how dim it is: what makes it a window is the frame
            # cutting it up, and a stall riser to stop it reaching the pavement (§134/§135).
            for m in range(4):
                box(f"mullion{side}{i}_{m}", (side * 12.84, y - 2.1 + m * 1.4, 2.35),
                    (0.07, 0.10, 2.9), mull_m)
            box(f"transom{side}{i}", (side * 12.84, y, 3.30), (0.07, 6.0, 0.12), mull_m)
            box(f"stall{side}{i}", (side * 12.84, y, 0.85), (0.08, 6.0, 0.70), mull_m)
    # wrecks
    wreck_m = lookdev.concrete("wreck", (0.05, 0.048, 0.05), bump_scale=20)
    for i in range(7):
        y = 12 + i * 18 + rnd.uniform(-4, 4)
        x = rnd.uniform(-8, 8)
        bpy.ops.mesh.primitive_cube_add(location=(x, y, 0.75),
                                        rotation=(0, 0, rnd.uniform(-1, 1)))
        ob = bpy.context.object
        ob.scale = (0.95, 2.2, 0.7)
        ob.data.materials.append(wreck_m)
        if rnd.random() < 0.6:
            add_point((x, y, 1.6), 420, (0.62, 0.76, 1.0), 1.0)
    # fires along the street
    fire_m = mat_emit("streetfire", (0.95, 0.58, 0.30), 4.0)
    for i in range(8):
        y = 10 + i * 16
        x = rnd.choice([-1, 1]) * rnd.uniform(6, 12)
        # A fire is a small irregular mass near the ground, not a 2-5 m sphere hanging at head
        # height: at those sizes the emissive ball blooms through the haze and reads as an
        # unfocused orb rather than anything burning (found in s20-s22, §134).  The illumination
        # is carried by the point light, which is why shrinking the geometry does not darken the
        # street.
        bpy.ops.mesh.primitive_ico_sphere_add(location=(x, y, rnd.uniform(0.18, 0.55)),
                                              radius=rnd.uniform(0.20, 0.48), subdivisions=2)
        ob = bpy.context.object
        ob.scale = (1.0, 1.0, 0.55)
        ob.rotation_euler = (0, 0, y * 0.37)   # derived, not drawn: an extra rnd() here
        # would shift every later placement in the street and silently relayout the set
        ob.data.materials.append(fire_m)
        # The 2-5 m emissive spheres were also the street's main light source: shrinking them
        # took the warmth out of the frame as well as the bloom (measured: the frame went
        # pale and flat).  The fire now lights through a warm point light instead of
        # through its own surface area, which is also the physically honest way round.
        add_point((x, y, 0.75), rnd.uniform(500, 1100), (0.92, 0.55, 0.30), 1.2)
    add_area((0, length * 0.5, 24.0), (0, 0, 0), 900, 40.0, (0.30, 0.42, 0.62))
    lookdev.haze(size=(56, length, 22), loc=(0, length / 2, 10),
                 density=0.0032, color=(0.95, 0.48, 0.24), anisotropy=0.15)
    return length


# --------------------------------------------------------------- seated pax
def seated_figure(name, mat, rnd):
    """one seated commuter, facing -x (aisle).  Primitives joined into one mesh."""
    parts = []
    bpy.ops.object.select_all(action='DESELECT')

    def prim(fn, loc, scale=None, rot=(0, 0, 0), **kw):
        fn(**kw)
        o = bpy.context.object
        o.location = loc
        if scale: o.scale = scale
        o.rotation_euler = rot
        o.data.materials.append(mat)
        parts.append(o)
        return o

    # torso (leaning back a touch)
    prim(bpy.ops.mesh.primitive_cube_add, (0.03, 0, 0.82),
         scale=(0.19, 0.20, 0.34), rot=(0, -0.10, 0))
    # shoulders / coat top
    prim(bpy.ops.mesh.primitive_cube_add, (0.05, 0, 1.10),
         scale=(0.20, 0.24, 0.10))
    # head + neck
    prim(bpy.ops.mesh.primitive_uv_sphere_add, (0.02, 0, 1.34), radius=0.115,
         segments=12, ring_count=8)
    prim(bpy.ops.mesh.primitive_cylinder_add, (0.03, 0, 1.22), radius=0.055,
         depth=0.12, vertices=8)
    # thighs forward, shins down
    for sy in (1, -1):
        prim(bpy.ops.mesh.primitive_cylinder_add, (-0.20, 0.083 * sy, 0.52),
             radius=0.075, depth=0.42, vertices=8, rot=(0, math.pi / 2, 0))
        prim(bpy.ops.mesh.primitive_cylinder_add, (-0.40, 0.083 * sy, 0.28),
             radius=0.062, depth=0.46, vertices=8, rot=(0, 0.08, 0))
        prim(bpy.ops.mesh.primitive_cube_add, (-0.41, 0.083 * sy, 0.06),
             scale=(0.115, 0.055, 0.05))
        # arm resting on the thigh
        prim(bpy.ops.mesh.primitive_cylinder_add, (0.0 + 0.08, 0.205 * sy, 1.00),
             radius=0.046, depth=0.30, vertices=8, rot=(0, 0.35, 0))
        prim(bpy.ops.mesh.primitive_cylinder_add, (-0.16, 0.205 * sy, 0.80),
             radius=0.042, depth=0.30, vertices=8, rot=(0, 0.9, 0))
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = bpy.context.object
    ob.name = name
    # the active part carries its own scale; bake it or the body is 5x too big
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.scale = (rnd.uniform(0.94, 1.06), rnd.uniform(0.94, 1.06),
                rnd.uniform(0.95, 1.05))
    return ob


def crowd_seated(count=8, length=18.0, origin=(0.0, 0.0, 0.0), seed=5):
    if os.environ.get("LMM_PAX", "avatars") != "silhouette":
        try:
            import avatars
            return avatars.roots(avatars.crowd_seated(count, seed=seed,
                                                      length=length,
                                                      origin=origin))
        except Exception as e:
            print("[pax] seated avatars unavailable (%s)" % e)
    """seated passengers in the two seat rows of `build_carriage`"""
    rnd = random.Random(seed)
    init_materials()
    ox, oy, oz = origin
    mats = [mat_basic(f"scoat{i}", (0.05 + 0.014 * i, 0.055 + 0.014 * i,
                                    0.07 + 0.016 * i), rough=0.9) for i in range(4)]
    seats = []
    for i in range(6):
        y = oy - length / 2 + 2.0 + i * 2.6
        for side in (-1, 1):
            seats.append((side * 1.02, y))
    rnd.shuffle(seats)
    objs = []
    for k in range(min(count, len(seats))):
        sx, sy = seats[k]
        side = 1 if sx > 0 else -1
        ob = seated_figure(f"sit{k}", mats[k % 4], rnd)
        ob.location = (sx + side * 0.04, sy + rnd.uniform(-0.45, 0.45), oz + 0.76)
        ob.rotation_euler = (0, 0, 0 if side > 0 else math.pi)
        objs.append(ob)
    return objs
