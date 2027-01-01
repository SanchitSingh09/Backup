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
import detail
from geom import mat_basic
from setkit import box, cyl

PLATFORM_EDGE = -1.85
TRACK_X = -5.2
WALL_X = -9.5


def _practical(loc, length, color, power, radius=0.05):
    return lookdev.practical(loc, length=length, color=color, power=power,
                             radius=radius)


def _accent(loc, length, color, power, radius=0.05):
    """light only — no visible tube.  Accent practicals are hidden inside their
    fitting; a visible emissive tube up close reads as a glowing pill."""
    return lookdev.practical(loc, length=length, color=color, power=power,
                             radius=radius, fixture=False)


def _text_panel(name, loc, size, colour, strength, rot=(0, 0, 0)):
    """emissive sign face"""
    return box(name, loc, size, M2.sign(name + "_m", colour, strength, 0.35),
               rot=rot)


P_POST = {}


def _text3d(name, body, loc, size, mat, rot=(math.pi / 2, 0, 0), align="CENTER",
            extrude=0.004, space=1.0):
    """real lettering — signage that is legible at close range instead of an
    emissive slab standing in for letters"""
    bpy.ops.object.text_add(location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.data.body = body
    ob.data.size = size
    ob.data.align_x = align
    ob.data.align_y = "CENTER"
    ob.data.extrude = extrude
    ob.data.space_character = space
    ob.data.materials.append(mat)
    return ob


def _poster(name, loc, size, base, art, accent, facing=1, lit=0.0):
    """backlit poster: lightbox, image block, headline bar and text rules.
    `facing` is +1 for a face looking toward +x, -1 for -x — the artwork has to
    land on the same side as the viewer, which is exactly what the first
    version got wrong (every poster was printed on the back of its own frame)."""
    x, y, z = loc
    w, h = size
    box(name + "_box", (x, y, z), (0.04, w, h), P_POST["steel_dark"])
    fx = x + facing * 0.024
    box(name + "_face", (fx, y, z), (0.010, w - 0.06, h - 0.06),
        M2.sign(name + "_base", base, 0.5, 0.4))
    fa = x + facing * 0.032
    box(name + "_art", (fa, y, z + h * 0.16),
        (0.006, (w - 0.14) * 0.9, h * 0.42),
        M2.sign(name + "_art", art, 0.62, 0.45))
    box(name + "_head", (fa, y, z - h * 0.16),
        (0.006, (w - 0.14) * 0.72, h * 0.09),
        M2.sign(name + "_acc", accent, 0.75, 0.3))
    for k in range(3):
        box(name + "_rule%d" % k, (fa, y + 0.02, z - h * 0.27 - k * h * 0.05),
            (0.005, (w - 0.14) * (0.62 - 0.09 * k), h * 0.022),
            M2.sign(name + "_r%d" % k, (0.78, 0.80, 0.84), 0.45, 0.5))


# ------------------------------------------------------------------ portal
def _soot(name, base=(0.055, 0.052, 0.048)):
    """Concrete that has been breathing tunnel air for forty years: soot blotches
    over an uneven base, roughness high so it never catches a highlight."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Metallic"].default_value = 0.0
    coord = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 11.0
    n1.inputs["Detail"].default_value = 9.0
    n1.inputs["Roughness"].default_value = 0.72
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.34
    ramp.color_ramp.elements[0].color = (0.012, 0.011, 0.011, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*base, 1)
    nt.links.new(coord.outputs["Object"], n1.inputs["Vector"])
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _dress_portal(end, length, P):
    """The tunnel mouth had a bare concrete face behind it.

    Adds the things a real portal carries: a projecting surround with jambs and a
    lintel, soot staining that darkens toward the opening, service ducts running
    in overhead, cable bundles hanging down into the tunnel, a grime band at the
    floor, and the warning plate nobody reads.
    """
    y = -4.0 if end == 0 else length - 6.0
    face = y + (0.46 if end == 0 else -0.46)      # platform-facing side
    inward = 1.0 if end == 0 else -1.0
    soot = _soot("soot_%d" % end)
    dark = P["concrete_dark"]

    # stain collar: three nested frames stepping darker toward the opening, which
    # reads as a gradient at distance without a translucent shader
    for k, (w, h, tone) in enumerate([(9.4, 6.2, 0.9), (8.4, 5.6, 0.72), (7.6, 5.1, 0.55)]):
        mm = mat_basic("stain_%d_%d" % (end, k), (0.02 * tone, 0.019 * tone, 0.018 * tone), rough=0.95)
        box("stain_%d_%d" % (end, k), (TRACK_X, face + inward * 0.012 * (k + 1), 2.35),
            (w, 0.02, h), mm)

    # projecting surround
    box("port_lintel_%d" % end, (TRACK_X, face + inward * 0.14, 4.62),
        (10.2, 0.30, 0.42), dark)
    for sx in (-1, 1):
        box("port_jamb_%d_%d" % (end, sx), (TRACK_X + sx * 4.6, face + inward * 0.14, 2.30),
            (0.42, 0.30, 4.7), dark)
    box("port_key_%d" % end, (TRACK_X, face + inward * 0.30, 4.28), (1.5, 0.16, 0.30),
        P["steel_dark"])

    # service ducts crossing the face, with hangers, running into the tunnel
    for k, (z, r, col) in enumerate([(4.15, 0.11, P["rust"]), (3.86, 0.08, P["steel_dark"])]):
        box("duct_%d_%d" % (end, k), (0, face + inward * 0.05, z), (16.0, 0.16, 2 * r), col)
        for i in range(6):
            box("duct_h_%d_%d_%d" % (end, k, i), (-9.0 + i * 3.6, face + inward * 0.10, z + r + 0.10),
                (0.05, 0.10, 0.24), P["steel_dark"])

    # cable bundles hanging down the jamb into the tunnel, sagging
    for k in range(5):
        x = TRACK_X - 3.0 + k * 0.13
        for i in range(7):
            z = 4.0 - i * 0.42
            sag = 0.06 * math.sin(i / 6.0 * math.pi)
            box("cb_%d_%d_%d" % (end, k, i), (x + sag, face + inward * (0.05 + 0.02 * k), z),
                (0.045, 0.045, 0.44), P["rubber"])

    # grime band where the platform meets the wall, and a drain channel
    box("grime_%d" % end, (0, face + inward * 0.03, 0.20), (16.0, 0.03, 0.40), soot)
    box("drain_%d" % end, (TRACK_X, face + inward * 0.05, 0.03), (6.0, 0.30, 0.06),
        P["steel_dark"])

    # warning plate + plan number plate beside the mouth
    box("warn_%d" % end, (TRACK_X + 4.05, face + inward * 0.06, 1.55), (0.44, 0.02, 0.34),
        mat_basic("warnm_%d" % end, (0.62, 0.42, 0.06), rough=0.5))
    box("warn_ink_%d" % end, (TRACK_X + 4.05, face + inward * 0.08, 1.62), (0.30, 0.01, 0.05),
        mat_basic("warnink_%d" % end, (0.03, 0.03, 0.03), rough=0.4))
    box("warn_ink2_%d" % end, (TRACK_X + 4.05, face + inward * 0.08, 1.50), (0.34, 0.01, 0.04),
        mat_basic("warnink2_%d" % end, (0.03, 0.03, 0.03), rough=0.4))

    # --- the platform-side end wall: what actually fills the frame here -------
    px = TRACK_X + 5.2                     # start of the platform-side wall run
    box("end_duct_%d" % end, (px + 3.6, face + inward * 0.10, 3.34),
        (8.4, 0.14, 0.22), P["steel_dark"])
    for i in range(5):
        box("end_ducth_%d_%d" % (end, i), (px + 0.4 + i * 1.9, face + inward * 0.16, 3.20),
            (0.05, 0.12, 0.26), P["steel_dark"])
    for i in range(4):                     # conduit drops to the fittings below
        x = px + 0.8 + i * 2.1
        box("end_conduit_%d_%d" % (end, i), (x, face + inward * 0.06, 1.95),
            (0.05, 0.05, 2.6), P["steel_dark"])
    box("end_cab_%d" % end, (px + 1.1, face + inward * 0.12, 1.30), (0.62, 0.22, 0.86),
        mat_basic("end_cabm_%d" % end, (0.32, 0.045, 0.045), rough=0.55))
    box("end_cab_x_%d" % end, (px + 1.1, face + inward * 0.24, 1.30), (0.34, 0.01, 0.12),
        mat_basic("end_cabxm_%d" % end, (0.82, 0.82, 0.80), rough=0.4))
    box("end_cab_y_%d" % end, (px + 1.1, face + inward * 0.24, 1.30), (0.12, 0.01, 0.34),
        mat_basic("end_cabym_%d" % end, (0.82, 0.82, 0.80), rough=0.4))
    # notice boards: paper that has been re-pinned for years
    for i in range(2):
        nx = px + 3.0 + i * 1.5
        box("end_notice_f_%d_%d" % (end, i), (nx, face + inward * 0.10, 2.05),
            (1.10, 0.10, 0.78), P["steel_dark"])
        box("end_notice_p_%d_%d" % (end, i), (nx, face + inward * 0.16, 2.05),
            (1.00, 0.02, 0.68), mat_basic("end_noticepm_%d_%d" % (end, i),
                                          (0.72, 0.70, 0.64), rough=0.85))
        for k in range(4):
            box("end_notice_s_%d_%d_%d" % (end, i, k),
                (nx, face + inward * 0.175, 2.30 - k * 0.15),
                (0.72 - 0.12 * (k % 2), 0.006, 0.05),
                mat_basic("end_noticesm_%d_%d_%d" % (end, i, k), (0.14, 0.14, 0.16), rough=0.7))
    # vent grille and a services door
    box("end_vent_%d" % end, (px + 6.6, face + inward * 0.10, 3.55), (1.20, 0.10, 0.44),
        P["steel_dark"])
    for k in range(6):
        box("end_ventl_%d_%d" % (end, k), (px + 6.6, face + inward * 0.16, 3.40 + k * 0.06),
            (1.10, 0.02, 0.02), mat_basic("end_ventm_%d_%d" % (end, k), (0.05, 0.05, 0.055), rough=0.8))
    box("end_door_%d" % end, (px + 8.3, face + inward * 0.09, 1.10), (0.92, 0.12, 2.10),
        P["steel_dark"])
    box("end_door_h_%d" % end, (px + 8.62, face + inward * 0.20, 1.05), (0.05, 0.05, 0.22),
        P["rust"])
    box("end_skirt_%d" % end, (px + 4.4, face + inward * 0.05, 0.09), (9.6, 0.05, 0.18),
        P["steel_dark"])


def build_station(length=70.0, detailed=True):
    P = M2.build_palette(0.62)
    P_POST.update(P)
    cy = length / 2 - 5           # centre of the platform along y
    lookdev.grade_world((0.005, 0.007, 0.012), 1.0, -0.25)

    # ------------------------------------------------------------- structure
    box("floor", (0, cy, -0.1), (26, length, 0.2), P.get("floor", P["concrete"]))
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
        for x, side in ((-1.4, 1), (3.4, -1)):
            cols = [((0.42, 0.52, 0.66), (0.62, 0.30, 0.22), (0.90, 0.86, 0.70)),
                    ((0.50, 0.46, 0.38), (0.28, 0.46, 0.40), (0.85, 0.62, 0.30)),
                    ((0.34, 0.42, 0.50), (0.55, 0.55, 0.62), (0.88, 0.40, 0.35))][i % 3]
            _poster("pil_ad_%d_%d" % (i, side), (x + side * 0.335, y, 3.45),
                    (1.05, 1.45), *cols, facing=side)
            _accent((x + side * 0.55, y, 3.9), 0.7, (0.85, 0.88, 1.0), 4.0)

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
        box("sgn_face_a_%d" % i, (1.19, y, 4.05), (0.006, 2.5, 0.54),
            M2.sign("sgn_m_%d" % i, (0.60, 0.66, 0.74), 0.55, 0.3))
        _text3d("sgn_txt_%d" % i, "PLATFORM 2", (1.184, y, 4.12), 0.20,
                M2.sign("sgn_ink_%d" % i, (0.92, 0.94, 0.97), 0.9, 0.2),
                rot=(math.pi / 2, 0, -math.pi / 2))
        _text3d("sgn_sub_%d" % i, "NORTHBOUND  -  CITY LOOP", (1.184, y, 3.94),
                0.095, M2.sign("sgn_ink2_%d" % i, (0.72, 0.76, 0.82), 0.7, 0.2),
                rot=(math.pi / 2, 0, -math.pi / 2))
        # The other side.  The camera pushes down the platform at x ~ 1.4, i.e. *behind*
        # these signs, so single-sided lettering meant the establishing shot was a large
        # blank steel slab with a rod through it -- invisible at 400 px, the first thing
        # the eye lands on at 1080p (§148).  Hanging signs are two-sided anyway.
        box("sgn_face_b_%d" % i, (1.31, y, 4.05), (0.006, 2.5, 0.54),
            M2.sign("sgn_mb_%d" % i, (0.60, 0.66, 0.74), 0.55, 0.3))
        _text3d("sgn_txt_b_%d" % i, "PLATFORM 2", (1.316, y, 4.12), 0.20,
                M2.sign("sgn_inkb_%d" % i, (0.92, 0.94, 0.97), 0.9, 0.2),
                rot=(math.pi / 2, 0, math.pi / 2))
        _text3d("sgn_sub_b_%d" % i, "NORTHBOUND  -  CITY LOOP", (1.316, y, 3.94),
                0.095, M2.sign("sgn_ink2b_%d" % i, (0.72, 0.76, 0.82), 0.7, 0.2),
                rot=(math.pi / 2, 0, math.pi / 2))
    for y in (0.5, length - 8.0):
        box("exit_%d" % int(y), (-1.15, y, 4.55), (0.9, 0.16, 0.34),
            P["steel_dark"])
        box("exit_face_%d" % int(y), (-1.15, y - 0.09, 4.55), (0.8, 0.01, 0.26),
            M2.sign("exit_m_%d" % int(y), (0.25, 0.95, 0.45), 1.1, 0.2))
        _text3d("exit_txt_%d" % int(y), "WAY OUT", (-1.15, y - 0.10, 4.55),
                0.15, M2.sign("exit_ink_%d" % int(y), (0.05, 0.12, 0.07), 0.1, 0.3),
                rot=(math.pi / 2, 0, 0))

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
    # the platform read as an empty corridor.  A station in use has clutter: a
    # vending bank, a ticket machine, timetable cases on the wall.
    box("vend", (3.55, 24.5, 0.95), (0.95, 1.95, 1.90), P["steel_dark"], bevel=0.02)
    box("vend_face", (3.06, 24.5, 1.10), (0.08, 1.70, 1.30),
        M2.sign("vend_m", (0.66, 0.74, 0.88), 1.0, 0.35))
    # A machine full of crisps, not a lightbox.  The face above is the glass; behind it
    # there has to be stock, or at HD the vending bank is one more uniform emissive
    # rectangle (§136's lesson, and §149's -- a plain emissive slab reads as a blank card
    # at every resolution above 400 px).
    _prod = [(0.86, 0.34, 0.30), (0.90, 0.72, 0.30), (0.35, 0.58, 0.86),
             (0.52, 0.80, 0.44), (0.80, 0.55, 0.74), (0.72, 0.70, 0.66)]
    for _r in range(3):
        for _c in range(5):
            box("vend_p%d_%d" % (_r, _c),
                (3.00, 23.80 + _c * 0.33, 1.50 - _r * 0.30),
                (0.035, 0.24, 0.22),
                mat_basic("vend_pm%d_%d" % (_r % 2, _c % 3),
                          _prod[(_r * 5 + _c) % len(_prod)], rough=0.55))
    box("vend_band", (3.02, 24.5, 0.62), (0.03, 1.70, 0.34), P["steel_dark"])
    box("vend_flap", (2.99, 24.5, 0.56), (0.04, 0.44, 0.20), P["steel"])
    box("vend_pay", (2.99, 25.14, 0.98), (0.04, 0.15, 0.26),
        M2.sign("vend_pay_m", (0.55, 0.85, 0.65), 1.2, 0.3))
    box("vend_base", (3.55, 24.5, 0.05), (1.00, 2.00, 0.10), P["steel_dark"])
    box("tvm", (3.50, 30.0, 0.80), (0.62, 1.05, 1.60), P["steel_dark"], bevel=0.02)
    box("tvm_face", (3.18, 30.0, 1.05), (0.06, 0.72, 0.62),
        M2.sign("tvm_m", (0.30, 0.42, 0.58), 1.4, 0.3))
    # the same object problem: a lit card where a screen, a keypad and a slot should be
    box("tvm_scr", (3.14, 30.0, 1.22), (0.02, 0.54, 0.26),
        M2.sign("tvm_scr_m", (0.14, 0.22, 0.30), 0.85, 0.25))
    _text3d("tvm_txt", "TICKETS", (3.126, 30.0, 1.22), 0.075,
            M2.sign("tvm_ink", (0.72, 0.84, 0.96), 0.85, 0.2),
            rot=(math.pi / 2, 0, -math.pi / 2))
    box("tvm_keys", (3.15, 30.0, 0.92), (0.02, 0.46, 0.16), P["steel"])
    box("tvm_slot", (3.14, 30.0, 0.76), (0.02, 0.22, 0.035),
        M2.sign("tvm_slot_m", (0.90, 0.76, 0.34), 0.6, 0.4))
    for i in range(3):
        y = 15.0 + i * 9.5
        box("tt_%d" % i, (WALL_X + 0.28, y, 3.05), (0.10, 1.5, 0.90), P["steel_dark"])
        box("tt_face_%d" % i, (WALL_X + 0.34, y, 3.05), (0.02, 1.36, 0.78),
            M2.sign("tt_m_%d" % i, (0.72, 0.78, 0.86), 0.5, 0.4))
    # the next-train display used to be a bare emissive card floating at 4.2 m --
    # in s01 it read as a slab pasted into the sky.  It gets a housing, a bezel and
    # two hangers to the ceiling, like every other fitting in the station.
    box("disp_housing", (2.0, 6.06, 4.2), (2.34, 0.16, 0.64), P["steel_dark"],
        bevel=0.012)
    box("disp", (2.0, 6.0, 4.2), (2.2, 0.12, 0.5),
        M2.sign("disp_m", (0.9, 0.6, 0.1), 1.6, 0.3))
    # The bezel was one solid 2.28 x 0.58 plate 1 cm in front of the screen -- a lid on it,
    # not a frame around it.  The next-train display therefore never rendered: what the
    # platform actually showed at 4.2 m was a blank steel slab, which read as signage at
    # 400 px and as an unfinished prop at 1080p (§148, found at full resolution).
    # A bezel is a frame.  Four bars, nothing across the glass.
    _bz = 0.04
    box("disp_bezel_t", (2.0, 5.93, 4.2 + 0.25 + _bz / 2), (2.28, 0.03, _bz),
        P["steel"], bevel=0.006)
    box("disp_bezel_b", (2.0, 5.93, 4.2 - 0.25 - _bz / 2), (2.28, 0.03, _bz),
        P["steel"], bevel=0.006)
    for _sx in (-1, 1):
        box("disp_bezel_%d" % _sx, (2.0 + _sx * (1.1 + _bz / 2), 5.93, 4.2),
            (_bz, 0.03, 0.58), P["steel"], bevel=0.006)
    # and the board is a board: two lines of dark ink on the amber glass, so at 1080p it
    # reads as a service display rather than a lit rectangle
    _text3d("disp_txt", "NORTHBOUND   2 MIN", (2.0, 5.935, 4.28), 0.100,
            M2.sign("disp_ink", (0.05, 0.045, 0.03), 0.05, 0.4), rot=(math.pi / 2, 0, 0))
    _text3d("disp_sub", "CITY LOOP   PLATFORM 2", (2.0, 5.935, 4.10), 0.062,
            M2.sign("disp_ink2", (0.08, 0.07, 0.05), 0.05, 0.4), rot=(math.pi / 2, 0, 0))
    for dx in (-0.85, 0.85):
        box("disp_hang%d" % int(dx * 10), (2.0 + dx, 6.06, 4.62),
            (0.035, 0.035, 0.52), P["steel"])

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


    # --------------------------------------------------------- portal dressing
    for end in (0, 1):
        _dress_portal(end, length, P)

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
        _accent((x - 0.9, y, 1.9), 0.6, (0.80, 0.88, 1.0), 5.0)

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
        _text3d("roundel_digit_%d" % i, str(2 + i % 3), (WALL_X + 0.285, y, 2.35),
                0.34, M2.sign("roundel_ink_%d" % i, (0.95, 0.95, 0.95), 1.0, 0.2),
                rot=(math.pi / 2, 0, 0))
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
        _accent((TRACK_X - 2.2, i * 9.0 + 2, 1.35), 0.4, (1.0, 0.85, 0.6), 6.0)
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


    # ------------------------------------------------------------ ticket machines
    for i, y in enumerate((11.5, 12.9)):
        x = WALL_X + 0.75
        box("tvm_%d" % i, (x, y, 0.88), (0.62, 0.86, 1.76), P["steel_dark"],
            bevel=0.025)
        box("tvm_front_%d" % i, (x + 0.33, y, 0.88), (0.03, 0.80, 1.68),
            P["steel_paint"], bevel=0.012)
        box("tvm_bez_%d" % i, (x + 0.345, y, 1.20), (0.020, 0.50, 0.38),
            P["rubber"], bevel=0.008)
        box("tvm_screen_%d" % i, (x + 0.356, y, 1.20), (0.010, 0.40, 0.28),
            M2.sign("tvm_scr_%d" % i, (0.16, 0.30, 0.42), 0.55, 0.35))
        for k in range(3):
            box("tvm_ui_%d_%d" % (i, k), (x + 0.362, y - 0.10 + k * 0.09,
                                          1.24 - k * 0.05),
                (0.004, 0.22, 0.028),
                M2.sign("tvm_ui_m%d_%d" % (i, k), (0.55, 0.72, 0.85), 0.7, 0.2))
        box("tvm_key_%d" % i, (x + 0.356, y, 0.99), (0.008, 0.30, 0.09),
            M2.sign("tvm_key_m%d" % i, (0.35, 0.55, 0.62), 0.35, 0.3))
        box("tvm_reader_%d" % i, (x + 0.35, y + 0.28, 0.86), (0.02, 0.12, 0.18),
            P["plastic"])
        box("tvm_tray_%d" % i, (x + 0.35, y - 0.16, 0.62), (0.03, 0.30, 0.10),
            P["steel"])
        box("tvm_foot_%d" % i, (x, y, 0.03), (0.66, 0.90, 0.06),
            P["steel_dark"])
        _accent((x + 0.55, y, 1.6), 0.5, (0.80, 0.88, 1.0), 4.5)

    # ------------------------------------------------------ wear at floor level
    # Grime rises from the floor and concentrates where people stand, so the
    # wall base and the strip by the edge get their own darkened bands.
    for i in range(int(length / 1.0)):
        y = i * 1.0 - 2
        box("grime_%d" % i, (WALL_X + 0.215, y, 0.32), (0.03, 0.98, 0.50),
            P["concrete_dark"])
    _rnd2 = _rnd
    for i in range(60):
        x = _rnd2.uniform(-1.4, 6.0)
        y = _rnd2.uniform(0, 40)
        cyl("gum_%d" % i, (x, y, 0.004), _rnd2.uniform(0.012, 0.028), 0.004,
            P["rubber"], verts=6)
    for i in range(10):
        y = i * 8.0 + 3.0
        box("scuff_%d" % i, (PLATFORM_EDGE + _rnd2.uniform(0.5, 1.4), y, 0.006),
            (_rnd2.uniform(0.5, 1.6), _rnd2.uniform(1.0, 3.0), 0.006),
            P["concrete_dark"])
    # bench slat wear where hands and hips land
    for i in range(4):
        y = i * 14.0
        for k in (0, 4):
            box("bench_wear_%d_%d" % (i, k), (2.9 + k * 0.07, y, 0.472),
                (0.05, 2.2, 0.012), P["rust"])

    lookdev.haze(size=(25, length + 4, 9), loc=(0, cy, 4.5),
                 density=float(os.environ.get("LMM_HAZE", "0.006")))
    detail.station_deep(P, length)
    return length, lights
