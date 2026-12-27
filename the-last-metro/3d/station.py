"""
Underground station, built rather than blocked out.

The light rig is copied *exactly* from the approved block-out in sets3:
thirteen ceiling fixtures at x=1.25 every 4.6 m with three deliberately dead,
three warm wall practicals, the same world grade and the same haze call.  The
architecture is new; the atmosphere is not touched.

    whatever = station.build_station(length=70.0)

Returns (length, lights) like sets3.build_station so the shots are unchanged.
"""
import math
import os

import bpy

import lookdev
import materials2 as M2
from geom import mat_basic
from setkit import box, cyl

PLATFORM_EDGE = -1.85
TRACK_X = -5.2
WALL_X = -9.5


def _practical(loc, length, color, power, radius=0.05):
    return lookdev.practical(loc, length=length, color=color, power=power,
                             radius=radius)


def _text_panel(name, loc, size, colour, strength, rot=(0, 0, 0)):
    """emissive sign face"""
    return box(name, loc, size, M2.sign(name + "_m", colour, strength, 0.35),
               rot=rot)


def build_station(length=70.0, detailed=True):
    P = M2.build_palette(0.62)
    cy = length / 2 - 5           # centre of the platform along y
    lookdev.grade_world((0.005, 0.007, 0.012), 1.0, -0.25)

    # ------------------------------------------------------------- structure
    box("floor", (0, cy, -0.1), (26, length, 0.2), P["concrete"])
    box("wall", (WALL_X, cy, 2.6), (0.4, length, 5.2), P["tile"])
    box("ceil", (0, cy, 5.15), (26, length, 0.3), P["concrete_dark"])

    # tiled wall: dado, skirting, hand rail and a cable tray overhead, so the
    # wall has a section instead of reading as one flat sheet of tile
    box("skirt", (WALL_X + 0.22, cy, 0.09), (0.06, length, 0.18), P["steel_dark"])
    for i in range(int(length / 1.2)):
        y = i * 1.2 - 2
        box("dado_%d" % i, (WALL_X + 0.21, y, 1.35), (0.05, 1.18, 1.1),
            P["tile_warm"])
        box("dado_grout_%d" % i, (WALL_X + 0.235, y + 0.59, 1.35),
            (0.012, 0.02, 1.1), P["concrete_dark"])
    box("cable_tray", (WALL_X + 0.30, cy, 3.05), (0.34, length, 0.10),
        P["steel_dark"])
    for i in range(int(length / 2.4)):
        box("tray_br_%d" % i, (WALL_X + 0.20, i * 2.4 - 2, 3.0),
            (0.16, 0.06, 0.06), P["steel"])

    # --------------------------------------------------------------- pillars
    for i in range(13):
        y = i * 4.6 - 2
        for x in (-1.4, 3.4):
            box("pil_%d_%d" % (i, int(x * 10)), (x, y, 2.55),
                (0.62, 0.62, 5.1), P["concrete"])
            box("pil_dado_%d_%d" % (i, int(x * 10)), (x, y, 0.72),
                (0.66, 0.66, 1.44), P["tile"])
            box("pil_band_%d_%d" % (i, int(x * 10)), (x, y, 1.50),
                (0.68, 0.68, 0.12), P["tile_warm"])
            box("pil_cap_%d_%d" % (i, int(x * 10)), (x, y, 4.78),
                (0.74, 0.74, 0.22), P["concrete_dark"], bevel=0.02)
            box("pil_num_%d_%d" % (i, int(x * 10)), (x + 0.34, y, 3.10),
                (0.012, 0.16, 0.10), P["plastic_cream"])

    # poster frames on a few pillars, lit from a small practical inside
    for i in (1, 4, 6, 9):
        y = i * 4.6 - 2
        for x, side in ((-1.4, -1), (3.4, 1)):
            box("pil_ad_%d_%d" % (i, side), (x + side * 0.335, y, 3.45),
                (0.03, 1.05, 1.45), P["steel_dark"])
            _text_panel("pil_ad_face_%d_%d" % (i, side),
                        (x + side * 0.352, y, 3.45), (0.006, 0.92, 1.32),
                        (0.52, 0.60, 0.72), 0.55)
            _practical((x + side * 0.55, y, 3.9), 0.7, (0.85, 0.88, 1.0),
                       4.0, radius=0.04)

    # ------------------------------------------------------------- lighting
    lights = []
    dead = {3, 8, 11}
    for i in range(13):
        y = i * 4.6 - 2
        box("fixture_%d" % i, (1.25, y, 5.02), (0.9, 3.6, 0.12), P["steel_dark"])
        box("fixture_lens_%d" % i, (1.25, y, 4.955), (0.72, 3.4, 0.02),
            P["plastic_cream"])
        if i in dead:
            continue
        lights.append(_practical((1.25, y, 4.90), 3.3, (0.78, 0.87, 1.0), 120.0))
    for i in (2, 7, 10):
        _practical((-9.2, i * 8.0, 3.2), 1.1, (1.0, 0.72, 0.42), 90.0)

    # ceiling coffers: beams between the fixtures give the ceiling a rhythm and
    # stop it reading as one slab over the whole platform
    for i in range(13):
        y = i * 4.6 - 2 + 2.3
        box("coffer_cross_%d" % i, (0, y, 5.0), (26, 0.34, 0.34),
            P["concrete_dark"])
    for x in (-6.5, -0.9, 2.0, 5.6, 9.5):
        box("coffer_long_%d" % int(x * 10), (x, cy, 5.01), (0.28, length, 0.30),
            P["concrete_dark"])

    # --------------------------------------------------------------- signage
    for i in (2, 6, 10):
        y = i * 4.6 - 2
        box("sgn_rod_%d" % i, (1.25, y, 4.60), (0.04, 0.04, 0.85),
            P["steel"])
        box("sgn_box_%d" % i, (1.25, y, 4.05), (0.10, 2.6, 0.62),
            P["steel_dark"])
        box("sgn_face_a_%d" % i, (1.20, y, 4.05), (0.006, 2.5, 0.54),
            M2.sign("sgn_m_%d" % i, (0.72, 0.78, 0.86), 0.75, 0.3))
    for y in (0.5, length - 8.0):
        box("exit_%d" % int(y), (-1.15, y, 4.55), (0.9, 0.16, 0.34),
            P["steel_dark"])
        box("exit_face_%d" % int(y), (-1.15, y - 0.09, 4.55), (0.8, 0.01, 0.26),
            M2.sign("exit_m_%d" % int(y), (0.25, 0.95, 0.45), 1.1, 0.2))

    # ----------------------------------------------------- platform furniture
    box("edge_strip", (PLATFORM_EDGE, cy, 0.02), (0.22, length, 0.06),
        M2.sign("edge_yellow", (0.85, 0.72, 0.18), 0.55, 0.3))
    # tactile paving: studs only where the camera can resolve them
    for i in range(int(length / 0.10)):
        y = i * 0.10 - 2
        if not (2.0 < y < 22.0):
            continue
        for dx in (-0.16, 0.0, 0.16):
            cyl("tact_%d_%d" % (i, int(dx * 100)),
                (PLATFORM_EDGE + 0.42 + dx, y, 0.012), 0.022, 0.012,
                P["concrete"], verts=8)
    for i in range(int(length / 1.2)):
        y = i * 1.2 - 2
        box("drain_%d" % i, (-8.55, y, 0.005), (0.30, 1.0, 0.02),
            P["steel"], bevel=0.004)

    # benches with slats
    for i in range(4):
        y = i * 14.0
        for k in range(5):
            box("bench_%d_%d" % (i, k), (2.9 + k * 0.07, y, 0.44),
                (0.05, 2.4, 0.06), P["steel"])
        for dy in (-1.0, 1.0):
            box("bench_leg_%d_%d" % (i, int(dy * 10)), (2.9, y + dy, 0.22),
                (0.5, 0.06, 0.44), P["steel_dark"])
    for i in range(3):
        box("bin_%d" % i, (4.6, 6.0 + i * 18.0, 0.42), (0.55, 0.55, 0.84),
            P["steel_dark"], bevel=0.03)
    box("fire_point", (WALL_X + 0.5, 18.0, 1.1), (0.28, 0.5, 0.7),
        M2.sign("fire_m", (0.55, 0.10, 0.08), 0.15, 0.4))
    box("clock", (1.25, 9.0, 4.35), (0.5, 0.06, 0.5), P["plastic_cream"],
        rot=(0, math.pi / 2, 0))
    box("disp", (2.0, 6.0, 4.2), (2.2, 0.12, 0.5),
        M2.sign("disp_m", (0.9, 0.6, 0.1), 1.6, 0.3))

    # -------------------------------------------------------- track and tunnel
    box("bed", (TRACK_X, cy, 0.18), (7.0, length, 0.36),
        lookdev.concrete("ballast", (0.07, 0.07, 0.08), bump_scale=40))
    for dx in (-0.72, 0.72):
        box("rail_%d" % int(dx * 100), (TRACK_X + dx, cy, 0.44),
            (0.12, length, 0.14), P["steel"])
    for i in range(24):
        box("sl_%d" % i, (TRACK_X, i * 3.0 - 2, 0.24), (2.2, 0.30, 0.12),
            P["concrete"])
    # conductor rail with its wooden cover, cable bundles on the far wall
    box("cond_rail", (TRACK_X + 1.55, cy, 0.50), (0.10, length, 0.10), P["rust"])
    box("cond_cover", (TRACK_X + 1.60, cy, 0.60), (0.26, length, 0.06), P["rust"])
    for k, z in enumerate((1.30, 1.46, 1.62)):
        box("cbl_%d" % k, (WALL_X - 0.6, cy, z), (0.10, length, 0.10),
            P["rubber"])
    for i in range(int(length / 3.0)):
        box("cbl_br_%d" % i, (WALL_X - 0.5, i * 3.0 - 2, 1.46),
            (0.16, 0.05, 0.5), P["steel_dark"])

    # tunnel portal: arch ring + signal + a black void beyond
    for end in (0, 1):
        y = -4.0 if end == 0 else length - 6.0
        box("tun_face_%d" % end, (0, y, 2.6), (26, 0.9, 5.2), P["concrete"])
        box("tun_void_%d" % end, (TRACK_X, y + (0.35 if end == 0 else -0.35),
                                  2.2), (7.6, 0.6, 4.4),
            mat_basic("void_%d" % end, (0.0, 0.0, 0.0), rough=1.0))
        for k in range(14):
            a = math.pi * k / 13.0
            bx = TRACK_X + 3.9 * math.cos(a)
            bz = 2.2 + 3.9 * math.sin(a) * 0.95
            box("arch_%d_%d" % (end, k), (bx, y, bz), (0.42, 1.0, 0.42),
                P["concrete_dark"], rot=(0, a, 0))
        box("signal_%d" % end, (TRACK_X + 3.2, y - 1.4 * (1 if end == 0 else -1),
                                2.9), (0.28, 0.3, 0.7), P["steel_dark"])
        _practical((TRACK_X + 3.2, y - 1.4 * (1 if end == 0 else -1), 3.05),
                   0.25, (1.0, 0.25, 0.12) if end else (0.3, 1.0, 0.4), 14.0,
                   radius=0.06)


    # ------------------------------------------------- platform edge warnings
    # Nosing, white line, dashed warning paint and stencilled text.  These are
    # the details that tell you instantly this is a working platform.
    box("edge_nosing", (PLATFORM_EDGE + 0.02, cy, 0.035), (0.10, length, 0.05),
        P["rubber"])
    box("edge_white", (PLATFORM_EDGE + 0.30, cy, 0.006), (0.10, length, 0.012),
        P["plastic_cream"])
    for i in range(int(length / 1.6)):
        box("edge_dash_%d" % i, (PLATFORM_EDGE + 0.62, i * 1.6 - 2, 0.006),
            (0.30, 0.9, 0.012), M2.sign("dash_m", (0.85, 0.72, 0.18), 0.25, 0.5))
    for i in range(int(length / 12.0)):
        y = i * 12.0 + 2.0
        box("edge_text_%d" % i, (PLATFORM_EDGE + 0.95, y, 0.006),
            (1.5, 3.4, 0.010), P["plastic_cream"])

    # --------------------------------------------------------- vending machines
    for i, (x, y) in enumerate(((5.4, 4.0), (5.4, 5.1), (-8.2, 26.0))):
        box("vend_%d" % i, (x, y, 0.92), (0.85, 1.25, 1.84), P["steel_dark"],
            bevel=0.02)
        box("vend_face_%d" % i, (x - 0.44, y, 1.20), (0.03, 1.05, 1.10),
            P["glass"])
        _text_panel("vend_glow_%d" % i, (x - 0.46, y, 1.20),
                    (0.012, 0.98, 1.02), (0.55, 0.72, 0.85), 0.85)
        box("vend_btn_%d" % i, (x - 0.45, y + 0.5, 0.62), (0.02, 0.22, 0.30),
            P["plastic"])
        _practical((x - 0.9, y, 1.9), 0.6, (0.80, 0.88, 1.0), 5.0, radius=0.05)

    # ------------------------------------------------------------ wayfinding
    for i in (0, 5, 11):
        y = i * 4.6 - 2
        box("gantry_rod_%d" % i, (2.0, y, 4.62), (0.05, 0.05, 0.75), P["steel"])
        box("gantry_%d" % i, (2.0, y, 4.20), (0.12, 3.2, 0.50), P["steel_dark"])
        box("gantry_face_%d" % i, (1.94, y, 4.20), (0.010, 3.0, 0.42),
            M2.sign("gantry_m_%d" % i, (0.78, 0.84, 0.92), 0.70, 0.3))
        box("gantry_arrow_%d" % i, (1.92, y - 1.2, 4.20), (0.010, 0.35, 0.20),
            M2.sign("gantry_a_%d" % i, (0.30, 0.95, 0.55), 1.0, 0.2))
    # wall-mounted line-name roundels and direction plates
    for i in range(int(length / 8.0)):
        y = i * 8.0 + 1.0
        cyl("roundel_%d" % i, (WALL_X + 0.24, y, 2.35), 0.42, 0.05,
            P["steel_dark"], rot=(0, math.pi / 2, 0), verts=24)
        box("roundel_face_%d" % i, (WALL_X + 0.27, y, 2.35), (0.012, 0.62, 0.62),
            M2.sign("roundel_m_%d" % i, (0.75, 0.15, 0.18), 0.45, 0.35))
        box("plate_%d" % i, (WALL_X + 0.25, y + 1.4, 2.35), (0.012, 1.1, 0.26),
            M2.sign("plate_m_%d" % i, (0.70, 0.76, 0.84), 0.40, 0.35))

    # ------------------------------------------------- structure and wear
    for i in range(int(length / 7.0)):
        y = i * 7.0
        box("expan_%d" % i, (2.0, y, 0.006), (12, 0.05, 0.010),
            P["concrete_dark"])
        box("expan_wall_%d" % i, (WALL_X + 0.22, y, 2.6), (0.02, 0.05, 5.2),
            P["concrete_dark"])
        box("patch_%d" % i, (0.2, y + 3.2, 0.004), (2.4, 3.4, 0.010),
            P["concrete_dark"])
    # emergency alcove with a telephone and a fire reel
    box("alcove_back", (WALL_X + 0.36, 40.0, 1.5), (0.10, 1.6, 2.2),
        P["concrete_dark"])
    box("phone_box", (WALL_X + 0.46, 40.0, 1.55), (0.22, 0.42, 0.55),
        M2.sign("phone_m", (0.70, 0.20, 0.12), 0.12, 0.4))
    box("hose_reel", (WALL_X + 0.52, 38.6, 1.30), (0.30, 0.55, 0.55),
        P["rust"], bevel=0.03)

    # --------------------------------------------------- track level detailing
    for i in range(int(length / 6.0)):
        box("pw_trunk_%d" % i, (TRACK_X - 2.2, i * 6.0 - 2, 0.62),
            (0.34, 5.6, 0.22), P["steel_dark"])
    for i in range(int(length / 9.0)):
        box("relay_%d" % i, (TRACK_X - 2.6, i * 9.0 + 2, 0.75), (0.5, 0.8, 0.9),
            P["steel_dark"], bevel=0.02)
        _practical((TRACK_X - 2.2, i * 9.0 + 2, 1.35), 0.4, (1.0, 0.85, 0.6),
                   6.0, radius=0.05)
    box("speed_sign", (TRACK_X - 1.5, 30.0, 1.9), (0.06, 0.55, 0.55),
        M2.sign("speed_m", (0.80, 0.78, 0.20), 0.20, 0.45))
    # litter and standing water in the track bed: cheap, but they break the
    # machined look of a block-out track
    import random as _r
    _rnd = _r.Random(11)
    for i in range(26):
        x = TRACK_X + _rnd.uniform(-2.6, 2.6)
        y = _rnd.uniform(0, length - 10)
        box("litter_%d" % i, (x, y, 0.375), (_rnd.uniform(0.10, 0.26),
                                            _rnd.uniform(0.08, 0.22), 0.006),
            P["plastic_cream"], rot=(0, 0, _rnd.uniform(0, 3.1)))
    for i in range(7):
        x = TRACK_X + _rnd.uniform(-2.2, 2.2)
        y = _rnd.uniform(2, length - 8)
        box("puddle_%d" % i, (x, y, 0.362), (_rnd.uniform(0.8, 2.2),
                                             _rnd.uniform(0.7, 2.0), 0.004),
            P["glass"])

    lookdev.haze(size=(25, length + 4, 9), loc=(0, cy, 4.5),
                 density=float(os.environ.get("LMM_HAZE", "0.016")))
    return length, lights
