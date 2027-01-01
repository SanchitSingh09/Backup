"""
THE LAST METRO — carriage interior, built as a constructed object.

Replaces the block-out in `sets3.build_carriage()` (steel boxes, one box per
seat, a tube per pole) with the parts a real metro car is assembled from:

  shell      floor with a lino wear layer, kick plates, skirt panels, wall
             panels split by a waist rail, window band with rubber seals and
             mullions, ceiling with diffuser panels and ducts;
  seats      tubular frame, moquette cushion and back with a bolster and piping,
             seat-back grab handles, cantilever brackets, floor anchors;
  doors      two leaves each with a window, rubber edge seals, a threshold
             plate, door-edge detection strips, indicator lamps and an emergency
             release handle;
  hardware   stanchions with floor and ceiling brackets, continuous ceiling
             handrail with hanging straps and loops, luggage rack tubes;
  graphics   lit ad frames above the windows with an inner poster and a bezel,
             LED route display, line diagram strip, safety stickers;
  services   louvred air vents, speaker grilles, fire extinguisher, emergency
             intercom, interior end doors, cab partition.

Every surface comes from `materials2.build_palette()`, so the seat moquette has
woven pile and worn patches, the steel has brushed streaks and edge wear, the
glass has fingerprint smears and the rubber has its own grain.

API mirrors the block-out so shots do not change:

    objs = interior.build_carriage(length=18.0, origin=(0,0,0), clear_glass=True)
"""
import bpy, math, os, random
import materials2 as M2
import detail

TAU = math.pi * 2


# ------------------------------------------------------------------ helpers
def _add(name, v, f, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = smooth
    return ob


def box(name, loc, size, mat, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.scale = size
    if mat:
        ob.data.materials.append(mat)
    if bevel:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width = bevel
        m.segments = 2
    return ob


def cyl(name, loc, r, depth, mat, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth,
                                        location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def sphere(name, loc, r, mat, scale=(1, 1, 1), seg=12, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings,
                                         radius=r, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def area(name, loc, rot, power, size, colour):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
    L = bpy.context.object
    L.name = name
    L.data.energy = power
    L.data.size = size
    L.data.color = colour
    return L


# ------------------------------------------------------------------ builder
def build_carriage(length=18.0, origin=(0.0, 0.0, 0.0), clear_glass=False,
                   city_outside=None, detailed=True, worn=0.65):
    ox, oy, oz = origin
    P = M2.build_palette(worn)
    P["moquette"] = M2.fabric("car_moquette", (0.017, 0.026, 0.030), weave=300)
    P["moquette_red"] = M2.fabric("car_moquette_red", (0.040, 0.016, 0.017),
                                  weave=240)
    for key in ("plastic_cream", "steel_paint", "steel", "plastic", "leather"):
        m = P[key]
        nt = m.node_tree
        for n in nt.nodes:
            if n.type == "MIX" and n.data_type == "RGBA":
                for idx in (6, 7):
                    sock = n.inputs[idx]
                    if not sock.links:
                        c = sock.default_value
                        sock.default_value = (c[0] * 0.32, c[1] * 0.32,
                                              c[2] * 0.32, 1.0)
            if n.type == "VALTORGB":
                for el in n.color_ramp.elements:
                    el.color = (el.color[0] * 0.40, el.color[1] * 0.40,
                                el.color[2] * 0.40, 1.0)
    rnd = random.Random(19)

    W, H = 3.0, 2.55            # internal width / height
    T = 0.06                    # panel thickness
    o = []                      # returned object list
    half = length / 2.0

    # ------------------------------------------------------------- shell
    o.append(box("fl_floor", (ox, oy, oz - 0.04), (W, length, 0.08), P["steel_dark"]))
    # lino wear layer with the aisle polish
    o.append(box("fl_lino", (ox, oy, oz + 0.005), (W - 0.16, length - 0.1, 0.012),
                 P["plastic"], bevel=0.004))
    for side in (-1, 1):        # kick plates + skirt panels
        x = ox + side * (W / 2 - 0.02)
        o.append(box("fl_kick%d" % side, (x, oy, oz + 0.09), (0.02, length, 0.16),
                     P["steel"]))
        o.append(box("fl_skirt%d" % side, (ox + side * (W / 2 - 0.05), oy, oz + 0.34),
                     (0.04, length, 0.34), P["steel_paint"], bevel=0.006))
        # waist rail
        o.append(box("fl_rail%d" % side, (ox + side * (W / 2 - 0.055), oy, oz + 0.695),
                     (0.03, length, 0.045), P["steel"], bevel=0.006))

    # ceiling: panels, diffusers, ducts
    o.append(box("ce_panel", (ox, oy, oz + H), (W, length, 0.07), P["steel_paint"]))
    # coves drop from the ceiling each side of the light line: the ceiling stops
    # reading as one pale plane and the diffusers gain a housing
    for side in (-1, 1):
        o.append(box("ce_cove%d" % side, (ox + side * 1.14, oy, oz + H - 0.11),
                     (0.38, length, 0.22), P["plastic_cream"], bevel=0.02))
        o.append(box("ce_cove_lip%d" % side, (ox + side * 0.90, oy, oz + H - 0.30),
                     (0.06, length, 0.04), P["steel"], bevel=0.008))
    for side in (-1, 1):
        o.append(box("ce_duct%d" % side, (ox + side * 0.92, oy, oz + H - 0.09),
                     (0.30, length * 0.94, 0.10), P["steel_paint"], bevel=0.02))

    # ceiling lighting: emissive diffusers with matching area lights, the same
    # levels as the look-dev pass so the carriage keeps its approved exposure
    for i in range(5):
        y = oy - half + 2.4 + i * 3.4
        o.append(box("ce_tube%d" % i, (ox, y, oz + H - 0.16), (1.35, 2.0, 0.05),
                     M2.sign("ct_%d" % i, (0.86, 0.92, 1.0), 1.65, 0.30)))
        for ey in (-1, 1):                  # frame strips, not a slab
            o.append(box("ce_bezy%d_%d" % (i, ey), (ox, y + ey * 1.05,
                                                    oz + H - 0.20),
                         (0.70, 0.06, 0.06), P["steel_dark"], bevel=0.008))
        for ex in (-1, 1):
            o.append(box("ce_bezx%d_%d" % (i, ex), (ox + ex * 0.70, y,
                                                    oz + H - 0.20),
                         (0.05, 1.05, 0.06), P["steel_dark"], bevel=0.008))
        # point 3 of the brief: the car read near-black, so the seats, straps and
        # door hardware were invisible.  17 W per fitting in a 3 x 2.55 m section
        # is under a third of what a lit metro car needs.
        o.append(area("ce_area%d" % i, (ox, y, oz + H - 0.26), (0, 0, 0), 210, 1.9,
                      (0.80, 0.88, 1.0)))
        # upward wash so the ceiling is not a black void between fittings
        o.append(area("ce_up%d" % i, (ox, y, oz + H - 0.06), (math.pi, 0, 0), 9.0,
                      1.6, (0.72, 0.80, 0.95)))

    # wall construction: sill panel / window band / header panel
    for side in (-1, 1):
        x = ox + side * (W / 2)
        o.append(box("wl_sill%d" % side, (x, oy, oz + 0.45), (T, length, 0.62),
                     P["steel_paint"], bevel=0.006))
        o.append(box("wl_head%d" % side, (x, oy, oz + H - 0.30), (T, length, 0.66),
                     P["steel_paint"], bevel=0.006))
        # window band: rubber surround, glass or open, mullions
        for i in range(7):
            y = oy - half + 1.30 + i * 2.55
            o.append(box("mw_seal%d_%d" % (side, i), (x - side * 0.03, y, oz + 1.35),
                         (0.05, 0.10, 0.92), P["rubber"]))
            o.append(box("mw_mull%d_%d" % (side, i), (x, y, oz + 1.35),
                         (0.05, 0.06, 0.92), P["steel"]))
        o.append(box("mw_top%d" % side, (x - side * 0.02, oy, oz + 1.79),
                     (0.05, length, 0.06), P["rubber"]))
        o.append(box("mw_bot%d" % side, (x - side * 0.02, oy, oz + 0.91),
                     (0.05, length, 0.06), P["rubber"]))
        if not clear_glass:
            o.append(box("mw_glass%d" % side, (x - side * 0.035, oy, oz + 1.35),
                         (0.012, length - 0.1, 0.86), P["glass"]))
        # header: ad frame with a lit poster
        for i in range(4):
            y = oy - half + 2.6 + i * 4.4
            o.append(box("ad_bez%d_%d" % (side, i), (x - side * 0.02, y, oz + H - 0.66),
                         (0.02, 3.0, 0.50), P["steel"], bevel=0.004))
            o.append(box("ad_poster%d_%d" % (side, i),
                         (x - side * 0.032, y, oz + H - 0.66), (0.01, 2.86, 0.42),
                         M2.sign("ad_%d_%d" % (side, i),
                                 colour=rnd.choice([(0.62, 0.72, 0.86),
                                                    (0.86, 0.55, 0.36),
                                                    (0.55, 0.80, 0.66)]),
                                 strength=0.75, dirty=0.5)))
            o.append(area("ad_lt%d_%d" % (side, i), (x - side * 0.16, y,
                                                     oz + H - 0.66),
                          (0, side * math.pi / 2, 0), 3.2, 0.55,
                          (0.85, 0.90, 1.0)))
        # louvred vents above the doors
        for i in range(2):
            y = oy + (1 if i else -1) * (half - 1.0)
            for k in range(5):
                o.append(box("vent%d_%d_%d" % (side, i, k),
                             (x - side * 0.04, y, oz + H - 0.25 + 0.045 * k),
                             (0.012, 0.62, 0.008), P["steel_dark"]))

    # ------------------------------------------------------------- seats
    seat_y = [oy - half + 2.0 + i * 2.6 for i in range(6)]
    for i, y in enumerate(seat_y):
        for side in (-1, 1):
            cx = ox + side * 1.06          # cushion centre
            bx = ox + side * 1.33          # back panel against the wall
            # cantilever frame under the cushion + floor anchor
            o.append(box("st_frm%d%d" % (i, side), (cx, y, oz + 0.40),
                         (0.34, 0.80, 0.025), P["steel_dark"]))
            o.append(box("st_brk%d%d" % (i, side), (ox + side * 1.44, y, oz + 0.24),
                         (0.045, 0.045, 0.23), P["steel_dark"]))
            o.append(box("st_anch%d%d" % (i, side), (ox + side * 1.44, y, oz + 0.02),
                         (0.14, 0.14, 0.03), P["steel_dark"]))
            # cushion, bolster lip on the aisle edge
            o.append(box("st_cush%d%d" % (i, side), (cx, y, oz + 0.455),
                         (0.34, 0.80, 0.045), P["moquette"], bevel=0.032))
            o.append(box("st_bols%d%d" % (i, side), (cx - side * 0.32, y, oz + 0.465),
                         (0.028, 0.79, 0.038), P["moquette"], bevel=0.026))
            # raked back + piping along the top.
            # box() takes HALF extents, so the old 0.70 half-height was a 1.4 m
            # back -- taller than the 1.07 m window sill, which is what filled the
            # window band with dark upholstery and made the glass read black.
            o.append(box("st_back%d%d" % (i, side), (bx, y, oz + 0.78),
                         (0.055, 0.81, 0.26), P["moquette"],
                         rot=(0, side * 0.09, 0), bevel=0.03))
            o.append(box("st_pipe%d%d" % (i, side), (bx - side * 0.028, y, oz + 1.02),
                         (0.023, 0.82, 0.016), P["leather"], bevel=0.011))
            # grab handle on the aisle face of the back
            o.append(cyl("st_grab%d%d" % (i, side),
                         (bx - side * 0.05, y + 0.37, oz + 0.92), 0.013, 0.20,
                         P["steel"], rot=(math.pi / 2, 0, 0), verts=10))
            # side bolsters: the cushion edges roll up, which is what makes a
            # seat read as upholstery rather than a bench
            for sy in (-1, 1):
                o.append(box("st_side%d%d%d" % (i, side, sy),
                             (cx, y + sy * 0.75, oz + 0.485),
                             (0.34, 0.045, 0.038), P["moquette"], bevel=0.03))
            # stitching inlays across the cushion
            for k in (-1, 0, 1):
                o.append(box("st_st%d%d%d" % (i, side, k + 1),
                             (cx, y + k * 0.50, oz + 0.499), (0.32, 0.010, 0.005),
                             P["rubber"]))
            # seat number plate under the bolster
            o.append(box("st_plate%d%d" % (i, side),
                         (cx - side * 0.335, y - 0.55, oz + 0.40),
                         (0.008, 0.10, 0.05), P["steel"], bevel=0.002))

    # ------------------------------------------------------------- doors
    for end, ny in ((0, oy - half), (1, oy + half)):
        sgn = -1 if end == 0 else 1
        o.append(box("dr_frame%d" % end, (ox, ny, oz + H / 2), (1.94, 0.10, H),
                     P["steel_paint"], bevel=0.01))
        # The car is 3.0 m wide and the door pair only 1.94, so the ends were open
        # either side of the doorway and above it: the far end had no wall of its own
        # and read as a black rectangle across the middle of the frame.  Probe
        # evidence: /tmp/probe_car2/carriage_s13.png (§157), same in s09 and s16.
        dw = 1.94 / 2.0
        sw = (W / 2.0 - dw)
        for side in (-1, 1):
            o.append(box("ew_side%d_%d" % (end, side),
                         (ox + side * (dw + sw / 2.0), ny, oz + H / 2),
                         (sw, T, H), P["steel_paint"], bevel=0.006))
        # header panel above the doorway (door leaves top out at 2.05 m)
        o.append(box("ew_head%d" % end, (ox, ny, oz + 2.30), (1.94, T, 0.50),
                     P["steel_paint"], bevel=0.006))
        for leaf in (-1, 1):
            lx = ox + leaf * 0.48
            o.append(box("dr_leaf%d%d" % (end, leaf), (lx, ny + sgn * 0.02, oz + 1.05),
                         (0.92, 0.05, 2.0), P["steel"], bevel=0.008))
            o.append(box("dr_win%d%d" % (end, leaf),
                         (lx, ny + sgn * 0.05, oz + 1.62), (0.62, 0.02, 0.62),
                         P["glass"]))
            o.append(box("dr_seal%d%d" % (end, leaf), (lx + leaf * 0.47,
                                                       ny + sgn * 0.06, oz + 1.05),
                         (0.03, 0.06, 2.0), P["rubber"]))
            # door-edge detection strip + emergency handle
            o.append(box("dr_edge%d%d" % (end, leaf), (lx - leaf * 0.46,
                                                       ny + sgn * 0.08, oz + 1.05),
                         (0.02, 0.04, 1.9), P["rubber"]))
            o.append(box("dr_kick%d%d" % (end, leaf),
                         (lx, ny + sgn * 0.055, oz + 0.22), (0.88, 0.02, 0.34),
                         P["kerb"] if "kerb" in P else P["steel_paint"], bevel=0.006))
            o.append(box("dr_glz%d%d" % (end, leaf),
                         (lx, ny + sgn * 0.052, oz + 1.62), (0.70, 0.02, 0.70),
                         P["steel_dark"], bevel=0.006))
            o.append(box("dr_vision%d%d" % (end, leaf),
                         (lx, ny + sgn * 0.060, oz + 1.62), (0.58, 0.02, 0.58),
                         P["glass"]))
            o.append(box("dr_rub%d%d" % (end, leaf),
                         (lx, ny + sgn * 0.055, oz + 0.62), (0.86, 0.02, 0.06),
                         P["rubber"], bevel=0.004))
            o.append(box("dr_handle%d%d" % (end, leaf),
                         (lx + leaf * 0.30, ny + sgn * 0.09, oz + 1.05),
                         (0.05, 0.03, 0.30), P["steel"], bevel=0.008))
        # threshold plate + indicator lamps
        o.append(box("dr_thresh%d" % end, (ox, ny + sgn * 0.10, oz + 0.015),
                     (1.90, 0.22, 0.03), P["steel"], bevel=0.004))
        for leaf in (-1, 1):
            o.append(box("dr_indi%d%d" % (end, leaf),
                         (ox + leaf * 0.48, ny + sgn * 0.06, oz + 2.18),
                         (0.10, 0.02, 0.03),
                         M2.sign("di_%d_%d" % (end, leaf), (0.55, 0.85, 0.55),
                                 1.6, 0.2)))
        # intercom + emergency release above the door
        o.append(box("dr_inter%d" % end, (ox + 0.72, ny + sgn * 0.07, oz + 1.55),
                     (0.14, 0.03, 0.20), P["plastic_cream"], bevel=0.008))
        o.append(box("dr_erel%d" % end, (ox + 0.72, ny + sgn * 0.08, oz + 1.30),
                     (0.10, 0.02, 0.07), M2.sign("er_%d" % end, (0.9, 0.35, 0.3),
                                                 0.9, 0.3)))
        # glare-free ceiling light over each doorway
        # the doorway light sat *outside* the end wall and aimed out of the car, so the
        # one place the eye lands (the far doorway) was the one place that was lit
        # from behind.  It now sits inside the car and washes the doors (§157).
        # the doorway light sat *outside* the end wall and aimed out of the car, so the
        # one place the eye lands (the far doorway) was the only surface lit from behind.
        # It now sits inside the car, 0.45 m off the end wall, and washes the doors: the
        # last ceiling fitting is 2 m short of the end, so without this the whole end of
        # the car is inside the falloff and reads as a black rectangle (§157).
        o.append(box("dr_light%d" % end, (ox, ny - sgn * 0.06, oz + H - 0.06),
                     (1.1, 0.18, 0.03),
                     M2.sign("dl_%d" % end, (0.82, 0.90, 1.0), 1.4, 0.25)))
        o.append(area("dr_area%d" % end, (ox, ny - sgn * 0.45, oz + H - 0.10),
                      (math.pi / 2 * sgn, 0, 0), 34, 1.3, (0.62, 0.74, 0.92)))
        # and a floor bounce under it, so the threshold plate and kick plates read
        o.append(area("dr_silll%d" % end, (ox, ny - sgn * 0.55, oz + 1.35),
                      (0.0, math.pi, 0), 6.0, 0.9, (0.58, 0.68, 0.86)))

    # ------------------------------------------------ poles, straps, rails
    for i in range(5):
        y = oy - half + 2.6 + i * 3.2
        for side in (-1, 1):
            px = ox + side * 0.70
            o.append(cyl("pl_pole%d%d" % (i, side), (px, y, oz + H / 2), 0.022, H,
                         P["steel"], verts=12))
            o.append(cyl("pl_brk%d%d" % (i, side), (px, y, oz + 0.03), 0.05, 0.03,
                         P["steel"], verts=12))
            o.append(cyl("pl_cap%d%d" % (i, side), (px, y, oz + H - 0.03), 0.05, 0.03,
                         P["steel"], verts=12))
    # twin ceiling rails + hanging straps
    for side in (-1, 1):
        o.append(cyl("rl_rail%d" % side, (ox + side * 0.42, oy, oz + H - 0.30),
                     0.016, length - 0.4, P["steel"],
                     rot=(math.pi / 2, 0, 0), verts=10))
        for i in range(9):
            y = oy - half + 1.5 + i * 1.9
            o.append(box("rl_strap%d%d" % (side, i),
                         (ox + side * 0.42, y, oz + H - 0.46),
                         (0.028, 0.012, 0.28), P["rubber"]))
            o.append(cyl("rl_loop%d%d" % (side, i),
                         (ox + side * 0.42, y, oz + H - 0.63), 0.055, 0.016,
                         P["plastic"], rot=(0, math.pi / 2, 0), verts=12))
    # luggage rack: parallel tubes with end brackets
    for side in (-1, 1):
        for k in range(3):
            o.append(cyl("lg_t%d%d" % (side, k),
                         (ox + side * (0.86 + k * 0.075), oy,
                          oz + H - 0.42 - k * 0.012), 0.011, length * 0.62,
                         P["steel"], rot=(math.pi / 2, 0, 0), verts=8))

    # ------------------------------------------------ displays and services
    # LED route display under the ceiling, centre car
    o.append(box("ds_body", (ox, oy + half - 3.1, oz + H - 0.20), (0.9, 0.10, 0.14),
                 P["steel_dark"], bevel=0.008))
    o.append(box("ds_face", (ox, oy + half - 3.16, oz + H - 0.20), (0.84, 0.02, 0.10),
                 M2.sign("ds_face", (0.95, 0.62, 0.20), 1.8, 0.25)))
    # line diagram strip along one header
    o.append(box("dm_strip", (ox - (W / 2) + 0.03, oy - half + 5.0, oz + H - 0.34),
                 (0.012, 2.2, 0.16), M2.sign("dm_strip", (0.70, 0.78, 0.90), 0.7, 0.4)))
    # extinguisher + bracket
    o.append(cyl("sv_ext", (ox + 1.34, oy + half - 1.2, oz + 0.62), 0.075, 0.52,
                 M2.metal("ext_m", (0.32, 0.05, 0.05), rough=0.5), verts=14))
    o.append(box("sv_extb", (ox + 1.38, oy + half - 1.2, oz + 0.62),
                 (0.03, 0.10, 0.20), P["steel_dark"]))
    # speaker grilles at the ceiling corners
    for side in (-1, 1):
        for end in (-1, 1):
            o.append(cyl("sv_spk%d%d" % (side, end),
                         (ox + side * 1.1, oy + end * (half - 2.4), oz + H - 0.10),
                         0.085, 0.02, P["steel_dark"], verts=14))

    # ---------------------------------------------- practical light vocabulary
    # The approved block-out carried two signature glows: a warm yellow line at
    # waist height and a cool band above the windows.  They are what identifies
    # this carriage on screen, so the constructed car keeps them.
    for side in (-1, 1):
        o.append(box("warm_line%d" % side,
                     (ox + side * (W / 2 - 0.085), oy, oz + 0.72),
                     (0.012, length - 0.1, 0.075),
                     M2.sign("warm_line_m%d" % side, (0.85, 0.70, 0.15), 0.9, 0.3)))
        o.append(box("ad_band%d" % side,
                     (ox + side * (W / 2 - 0.075), oy, oz + 1.98),
                     (0.010, length - 0.1, 0.13),
                     M2.sign("ad_band_m%d" % side, (0.55, 0.68, 0.85), 0.55, 0.3)))


    # ------------------------------------------------ wall relief at eye level
    # Large flat panels were the reason the car read as scaffolding from inside:
    # at camera height there was one uninterrupted surface.  Horizontal rails and
    # vertical seams give the eye something to catch, and the darker groove line
    # breaks up the highlight rolloff under the diffusers.
    for side in (-1, 1):
        wx = ox + side * (W / 2 - 0.035)
        for zz, hh in ((1.30, 0.035), (1.62, 0.025), (0.95, 0.030)):
            o.append(box("wall_rail%d_%d" % (side, int(zz * 100)),
                         (wx - side * 0.012, oy, oz + zz),
                         (0.024, length - 0.1, hh), P["steel_paint"],
                         bevel=0.004))
        n_seam = int((length - 0.2) / 0.65)
        for i in range(n_seam):
            yy = oy - (length - 0.2) / 2 + 0.325 + i * 0.65
            o.append(box("wall_seam%d_%d" % (side, i), (wx, yy, oz + 1.28),
                         (0.016, 0.012, 0.62), P["rubber"]))
        # knee-height scuff band: wear where bags and shoes hit the panel
        o.append(box("wall_scuff%d" % side, (wx - side * 0.008, oy, oz + 0.40),
                     (0.012, length - 0.4, 0.22), P["concrete_dark"]))
        # window reveals, so the glass sits in a frame instead of a slot
        for i in range(int((length - 1.0) / 2.05)):
            yy = oy - (length - 1.0) / 2 + 1.02 + i * 2.05
            o.append(box("win_rev%d_%d" % (side, i), (wx - side * 0.030, yy, oz + 1.62),
                         (0.05, 0.045, 0.72), P["steel_dark"], bevel=0.005))

    # ------------------------------------------------------ outside the glass
    if city_outside:
        kind, col = city_outside
        em = M2.sign("outside", col, 1.5 if kind == "city" else 0.45, 0.25)
        for side in (-1, 1):
            o.append(box("os_band%d" % side, (ox + side * 6.0, oy, oz + 1.6),
                         (0.1, length * 2.2, 3.2), em))
    detail.carriage_deep(P, length, origin)
    return o
