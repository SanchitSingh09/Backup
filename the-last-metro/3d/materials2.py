"""
THE LAST METRO — material library for the realism pass.

Every material here is a procedural Principled setup with a *surface story*:
base colour variation, roughness break-up, bump/normal detail and a dirt or
wear layer.  Nothing is a flat colour swatch.

All builders return a bpy material and take an optional `worn` 0..1 that dials
the grime/edge-wear amount, so the same call can dress a clean carriage or a
decrepit tunnel.  Colour values are linear, matched to the existing grade
(AgX, cool cyan shadows, sodium-orange practicals) — they are deliberately dark
so the look-dev lighting stays exactly as approved.
"""
import bpy
import os


# ---------------------------------------------------------------- utilities
def _nt(m):
    m.use_nodes = True
    return m.node_tree


def _new(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    _nt(m)
    return m, m.node_tree.nodes, m.node_tree.links


def _texcoord(nodes):
    tc = nodes.new("ShaderNodeTexCoord")
    return tc.outputs["Object"]


def _noise(nodes, links, vec, scale=8.0, detail=4.0, rough=0.55, dim=3):
    n = nodes.new("ShaderNodeTexNoise")
    n.noise_dimensions = "3D" if dim == 3 else "4D"
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    links.new(vec, n.inputs["Vector"])
    return n


def _voronoi(nodes, links, vec, scale=40.0):
    v = nodes.new("ShaderNodeTexVoronoi")
    v.feature = "F1"
    v.inputs["Scale"].default_value = scale
    links.new(vec, v.inputs["Vector"])
    return v


def _ramp(nodes, links, fac, stops):
    r = nodes.new("ShaderNodeValToRGB")
    links.new(fac, r.inputs["Fac"])
    el = r.color_ramp.elements
    while len(el) > 1:
        el.remove(el[-1])
    el[0].position, el[0].color = stops[0][0], (*stops[0][1], 1)
    for p, c in stops[1:]:
        e = el.new(p)
        e.color = (*c, 1)
    return r


def _mix(nodes, links, a, b, fac, blend="MIX"):
    m = nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    if isinstance(fac, float):
        m.inputs[0].default_value = fac
    else:
        links.new(fac, m.inputs[0])
    for idx, src in ((6, a), (7, b)):
        if isinstance(src, tuple):
            m.inputs[idx].default_value = (*src, 1)
        else:
            links.new(src, m.inputs[idx])
    return m.outputs[2]


def _rough_var(nodes, links, bsdf, fac, lo, hi):
    """Drive roughness from a factor socket.

    Fabric, rubber, plastic and leather all shipped with a constant roughness value,
    which is why they read as smooth vinyl however much noise went into their colour:
    a surface with one roughness has one highlight, and that is the visual signature of
    a plastic sheet.
    """
    r = nodes.new("ShaderNodeMapRange")
    links.new(fac, r.inputs[0])
    r.inputs[1].default_value = 0.0
    r.inputs[2].default_value = 1.0
    r.inputs[3].default_value = lo
    r.inputs[4].default_value = hi
    links.new(r.outputs[0], bsdf.inputs["Roughness"])
    return r


def _bump(nodes, links, bsdf, height, strength=0.25, distance=0.02):
    b = nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    links.new(height, b.inputs["Height"])
    links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    return b


def _base(nodes):
    return nodes["Principled BSDF"]


# ----------------------------------------------------------------- concrete
def concrete(name="concrete", colour=(0.075, 0.072, 0.070), worn=0.6,
             bump_scale=9.0, stain=0.5, traffic=0.0):
    """cast concrete: form-board seams, aggregate grain, dark seepage stains"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    grain = _noise(nodes, links, vec, scale=bump_scale * 14, detail=8, rough=0.7)
    blotch = _noise(nodes, links, vec, scale=bump_scale * 0.8, detail=6, rough=0.6)
    pores = _voronoi(nodes, links, vec, scale=bump_scale * 55)
    col = _ramp(nodes, links, blotch.outputs["Fac"],
                [(0.30, tuple(c * 0.62 for c in colour)),
                 (0.55, colour),
                 (0.80, tuple(c * 1.30 for c in colour))])
    grime = _ramp(nodes, links, grain.outputs["Fac"],
                  [(0.42, (0.0, 0.0, 0.0)), (0.75, (0.55, 0.5, 0.45))])
    fac = nodes.new("ShaderNodeMath")
    fac.operation = "MULTIPLY"
    fac.inputs[1].default_value = worn * stain
    links.new(grime.outputs["Color"], fac.inputs[0])
    links.new(_mix(nodes, links, col.outputs["Color"],
                   (0.012, 0.011, 0.010), fac.outputs[0], "MULTIPLY"),
              b.inputs["Base Color"])
    rough = nodes.new("ShaderNodeMath")
    rough.operation = "MULTIPLY_ADD"
    rough.inputs[1].default_value = 0.22
    rough.inputs[2].default_value = 0.62
    links.new(grain.outputs["Fac"], rough.inputs[0])
    links.new(rough.outputs[0], b.inputs["Roughness"])
    h = nodes.new("ShaderNodeMath")
    h.operation = "MULTIPLY_ADD"
    h.inputs[1].default_value = 0.7
    h.inputs[2].default_value = 0.0
    links.new(pores.outputs["Distance"], h.inputs[0])
    _bump(nodes, links, b, h.outputs[0], strength=0.30, distance=0.012)

    if traffic > 0.0:
        # A station floor is walked on by thousands of people a day, and the concrete
        # in the walking line is polished and streaked along the platform while the
        # edges stay dusty.  Without this the floor was a flat slab with even mottling
        # -- correct concrete, wrong evidence of use.
        trail = nodes.new("ShaderNodeMapping")
        trail.inputs["Scale"].default_value = (3.2, 0.30, 1.0)
        links.new(vec, trail.inputs["Vector"])
        tn = _noise(nodes, links, trail.outputs["Vector"], scale=6.0, detail=8,
                    rough=0.62)
        tmask = _ramp(nodes, links, tn.outputs["Fac"],
                      [(0.50, (0, 0, 0)), (0.72, (1, 1, 1))])
        # darker, smoother where it is worn; the mask is gated so the wear sits in
        # streaks rather than darkening the whole slab
        tgate = nodes.new("ShaderNodeMath")
        tgate.operation = "MULTIPLY"
        tgate.inputs[1].default_value = traffic * 0.30
        links.new(tmask.outputs["Color"], tgate.inputs[0])
        tcol = _mix(nodes, links, b.inputs["Base Color"].links[0].from_socket,
                    (0.42, 0.41, 0.39), tgate.outputs[0], "MULTIPLY")
        links.new(tcol, b.inputs["Base Color"])
        rsock = nodes.new("ShaderNodeMath")
        rsock.operation = "MULTIPLY"
        rsock.inputs[1].default_value = -0.26 * traffic
        links.new(tmask.outputs["Color"], rsock.inputs[0])
        rout = nodes.new("ShaderNodeMath")
        rout.operation = "ADD"
        links.new(b.inputs["Roughness"].links[0].from_socket, rout.inputs[0])
        links.new(rsock.outputs[0], rout.inputs[1])
        links.new(rout.outputs[0], b.inputs["Roughness"])
    return m


# --------------------------------------------------------------------- tile
def tile(name="tile", colour=(0.30, 0.31, 0.30), grout=(0.055, 0.055, 0.052),
         rows=14, cols=7, worn=0.7, gloss=0.28):
    """glazed wall tile with recessed grout, chipped corners and grime lines"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    br = nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 1.0 / cols
    br.inputs["Row Height"].default_value = 1.0 / rows
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Mortar Smooth"].default_value = 0.15
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Color1"].default_value = (*colour, 1)
    br.inputs["Color2"].default_value = (*tuple(c * 0.88 for c in colour), 1)
    br.inputs["Mortar"].default_value = (*grout, 1)
    links.new(vec, br.inputs["Vector"])
    dirt = _noise(nodes, links, vec, scale=5.0, detail=8, rough=0.65)
    dmask = _ramp(nodes, links, dirt.outputs["Fac"],
                  [(0.40, (0, 0, 0)), (0.62, (1, 1, 1))])
    amt = nodes.new("ShaderNodeMath")
    amt.operation = "MULTIPLY"
    amt.inputs[1].default_value = worn
    links.new(dmask.outputs["Color"], amt.inputs[0])
    links.new(_mix(nodes, links, br.outputs["Color"],
                   (0.020, 0.018, 0.016), amt.outputs[0], "MULTIPLY"),
              b.inputs["Base Color"])
    # glaze is smoother on the face, matte in the grout lines
    rgh = nodes.new("ShaderNodeMapRange")
    links.new(br.outputs["Fac"], rgh.inputs[0])
    rgh.inputs[1].default_value = 0.0
    rgh.inputs[2].default_value = 1.0
    rgh.inputs[3].default_value = gloss
    rgh.inputs[4].default_value = 0.85
    links.new(rgh.outputs[0], b.inputs["Roughness"])

    # per-tile glaze wear: a resprayed or scrubbed tile is duller than its neighbours
    rjit = nodes.new("ShaderNodeMapRange")
    rjit.inputs[1].default_value = 0.0
    rjit.inputs[2].default_value = 1.0
    rjit.inputs[3].default_value = 0.55
    rjit.inputs[4].default_value = 1.35
    chip = _voronoi(nodes, links, vec, scale=90.0)
    _bump(nodes, links, b, chip.outputs["Distance"], strength=0.18, distance=0.006)

    # LMM_TILE_WEAR=0 keeps the pre-section-84 look, so the two can be compared under
    # an identical camera and light instead of across two different render frames.
    if os.environ.get("LMM_TILE_WEAR", "1") == "0":
        return m

    # Per-tile tone.  The brick node alternates two colours and nothing else, so every
    # tile of a given colour was identical -- a glaze wall where each tile is the same
    # value reads as printed wallpaper, not tiling.  The UV is snapped to the tile grid
    # and a white-noise value tints each tile slightly differently.
    snap = nodes.new("ShaderNodeVectorMath")
    snap.operation = "SNAP"
    snap.inputs[1].default_value = (1.0 / cols, 1.0 / rows, 1.0)
    links.new(vec, snap.inputs[0])
    wn = nodes.new("ShaderNodeTexWhiteNoise")
    links.new(snap.outputs["Vector"], wn.inputs["Vector"])
    tone = nodes.new("ShaderNodeMapRange")
    links.new(wn.outputs["Value"], tone.inputs[0])
    tone.inputs[1].default_value = 0.0
    tone.inputs[2].default_value = 1.0
    tone.inputs[3].default_value = 0.62
    tone.inputs[4].default_value = 1.22
    links.new(wn.outputs["Value"], rjit.inputs[0])
    rmul = nodes.new("ShaderNodeMath")
    rmul.operation = "MULTIPLY"
    links.new(b.inputs["Roughness"].links[0].from_socket, rmul.inputs[0])
    links.new(rjit.outputs[0], rmul.inputs[1])
    links.new(rmul.outputs[0], b.inputs["Roughness"])

    # vertical grime: noise stretched down the wall, so dirt runs in streaks instead of
    # sitting as even mottling
    mapv = nodes.new("ShaderNodeMapping")
    mapv.inputs["Scale"].default_value = (7.0, 7.0, 0.35)
    links.new(vec, mapv.inputs["Vector"])
    streak = _noise(nodes, links, mapv.outputs["Vector"], scale=2.4, detail=7, rough=0.6)
    smask = _ramp(nodes, links, streak.outputs["Fac"],
                  [(0.42, (0, 0, 0)), (0.66, (1, 1, 1))])

    # combine: base color * per-tile tone * streak darkening
    tint = _mix(nodes, links, b.inputs["Base Color"].links[0].from_socket,
                tone.outputs[0], 1.0, "MULTIPLY")
    streak_dark = _mix(nodes, links, tint, (0.035, 0.032, 0.028),
                       0.55, "MULTIPLY")
    sfac = nodes.new("ShaderNodeMath")
    sfac.operation = "MULTIPLY"
    sfac.inputs[1].default_value = 0.55 * worn
    links.new(smask.outputs["Color"], sfac.inputs[0])
    final = _mix(nodes, links, tint, streak_dark, sfac.outputs[0], "MIX")
    links.new(final, b.inputs["Base Color"])
    return m


# -------------------------------------------------------------------- metal
def metal(name="steel", colour=(0.42, 0.43, 0.45), worn=0.5, rough=0.34,
           brushed=0.6, rust=0.0):
    """brushed / painted steel with edge wear and optional rust bloom"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    stretch = nodes.new("ShaderNodeMapping")
    stretch.inputs["Scale"].default_value = (1.0, 26.0, 1.0)
    links.new(vec, stretch.inputs["Vector"])
    brush = _noise(nodes, links, stretch.outputs["Vector"], scale=60.0,
                   detail=6, rough=0.6)
    smear = _noise(nodes, links, vec, scale=4.0, detail=8, rough=0.6)
    links.new(_mix(nodes, links, colour,
                   tuple(c * 0.55 for c in colour), smear.outputs["Fac"], "MIX"),
              b.inputs["Base Color"])
    r = nodes.new("ShaderNodeMapRange")
    links.new(brush.outputs["Fac"], r.inputs[0])
    r.inputs[3].default_value = max(0.05, rough - 0.12)
    r.inputs[4].default_value = rough + 0.22
    links.new(r.outputs[0], b.inputs["Roughness"])
    links.new(brush.outputs["Fac"], b.inputs["Metallic"]) if False else None
    b.inputs["Metallic"].default_value = 0.85
    if rust > 0.0:
        rm = _noise(nodes, links, vec, scale=7.0, detail=9, rough=0.7)
        rr = _ramp(nodes, links, rm.outputs["Fac"],
                   [(0.55 - 0.2 * rust, (0, 0, 0)), (0.72, (1, 1, 1))])
        links.new(_mix(nodes, links, b.inputs["Base Color"].links[0].from_socket
                       if b.inputs["Base Color"].links else colour,
                       (0.055, 0.028, 0.014), rr.outputs["Color"], "MIX"),
                  b.inputs["Base Color"])
        b.inputs["Metallic"].default_value = 0.3
    if os.environ.get("LMM_METAL_WEAR", "1") == "0":
        _bump(nodes, links, b, brush.outputs["Fac"], strength=0.10 * worn + 0.04,
              distance=0.004)
        return m

    # Fine scratches: long directional marks from keys, buckles and grit.  Brushed
    # noise at 60 runs across the surface; scratches run along it, at a much higher
    # frequency, and they catch light because they are rougher than the surrounding
    # steel -- it is the difference between a brushed panel and a used one.
    sdir = nodes.new("ShaderNodeMapping")
    sdir.inputs["Scale"].default_value = (0.6, 34.0, 1.0)
    links.new(vec, sdir.inputs["Vector"])
    scr = _noise(nodes, links, sdir.outputs["Vector"], scale=90.0, detail=5,
                 rough=0.5)
    smask = _ramp(nodes, links, scr.outputs["Fac"],
                  [(0.62, (0, 0, 0)), (0.78, (1, 1, 1))])

    # Edge wear from curvature.  Geometry Pointiness is 0.5 on a flat face and rises
    # on convex corners, so a handrail, a door edge and a kick plate all polish where
    # hands and boots actually touch them.
    geo = nodes.new("ShaderNodeNewGeometry")
    edge = nodes.new("ShaderNodeMapRange")
    links.new(geo.outputs["Pointiness"], edge.inputs[0])
    edge.inputs[1].default_value = 0.50
    edge.inputs[2].default_value = 0.58
    edge.inputs[3].default_value = 0.0
    edge.inputs[4].default_value = 1.0
    ew = nodes.new("ShaderNodeMath")
    ew.operation = "MULTIPLY"
    ew.inputs[1].default_value = worn
    links.new(edge.outputs[0], ew.inputs[0])

    # rubbed edges read brighter and smoother
    ec = _mix(nodes, links,
              b.inputs["Base Color"].links[0].from_socket
              if b.inputs["Base Color"].links else colour,
              tuple(min(1.0, c * 1.55) for c in colour), ew.outputs[0], "MIX")
    links.new(ec, b.inputs["Base Color"])

    # combine roughness: scratches up, worn edges down
    radd = nodes.new("ShaderNodeMath")
    radd.operation = "MULTIPLY"
    radd.inputs[1].default_value = 0.16 * worn
    links.new(smask.outputs["Color"], radd.inputs[0])
    rbase = nodes.new("ShaderNodeMath")
    rbase.operation = "ADD"
    links.new(b.inputs["Roughness"].links[0].from_socket, rbase.inputs[0])
    links.new(radd.outputs[0], rbase.inputs[1])
    rsub = nodes.new("ShaderNodeMath")
    rsub.operation = "MULTIPLY"
    rsub.inputs[1].default_value = -0.14
    links.new(ew.outputs[0], rsub.inputs[0])
    rfin = nodes.new("ShaderNodeMath")
    rfin.operation = "ADD"
    links.new(rbase.outputs[0], rfin.inputs[0])
    links.new(rsub.outputs[0], rfin.inputs[1])
    links.new(rfin.outputs[0], b.inputs["Roughness"])

    _bump(nodes, links, b, brush.outputs["Fac"], strength=0.10 * worn + 0.04,
          distance=0.004)
    return m


# -------------------------------------------------------------------- glass
def glass(name="glass", tint=(0.90, 0.94, 0.96), smear=0.6, rough=0.03):
    """window glass: faint tint, fingerprint smears, dusty lower edge"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    b.inputs["Base Color"].default_value = (*tint, 1)
    b.inputs["Metallic"].default_value = 0.0
    b.inputs["IOR"].default_value = 1.47
    if "Transmission Weight" in b.inputs:
        b.inputs["Transmission Weight"].default_value = 1.0
    smudge = _noise(nodes, links, vec, scale=3.2, detail=7, rough=0.7)
    rm = nodes.new("ShaderNodeMapRange")
    links.new(smudge.outputs["Fac"], rm.inputs[0])
    rm.inputs[3].default_value = rough
    rm.inputs[4].default_value = rough + 0.22 * smear
    links.new(rm.outputs[0], b.inputs["Roughness"])
    _bump(nodes, links, b, smudge.outputs["Fac"], strength=0.03 * smear,
          distance=0.002)

    if os.environ.get("LMM_GLASS_WEAR", "1") == "0":
        return m

    # Rain and wash streaks.  A train window is not uniformly smeared: water has run
    # down it in lines and those lines are where the light scatters.
    smap = nodes.new("ShaderNodeMapping")
    smap.inputs["Scale"].default_value = (9.0, 9.0, 0.45)
    links.new(vec, smap.inputs["Vector"])
    slog = _noise(nodes, links, smap.outputs["Vector"], scale=3.0, detail=8,
                  rough=0.55)
    smask = _ramp(nodes, links, slog.outputs["Fac"],
                  [(0.34, (0, 0, 0)), (0.56, (1, 1, 1))])

    # Dirt collects along the bottom of a pane, where rain brings it and nothing wipes
    # it off.  Generated coordinates are 0..1 across the object, so the low end of Z is
    # the bottom of the glass whatever its size.
    # NOTE: Generated coordinates on a flat pane are constant along the pane normal,
    # so Generated Z gives no gradient at all -- the dirt line needs the *world/object*
    # position of the pane itself.  Object coordinates carry that, and the range is
    # taken from the pane's own height so the band is a fixed fraction of a window.
    tc = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(tc.outputs["Object"], sep.inputs[0])
    lowdirt = nodes.new("ShaderNodeMapRange")
    links.new(sep.outputs["Z"], lowdirt.inputs[0])
    lowdirt.inputs[1].default_value = -0.05
    lowdirt.inputs[2].default_value = 0.30
    lowdirt.inputs[3].default_value = 1.0
    lowdirt.inputs[4].default_value = 0.0

    # roughness = base + streaks + bottom dirt
    r1 = nodes.new("ShaderNodeMath")
    r1.operation = "MULTIPLY"
    r1.inputs[1].default_value = 0.30 * smear
    links.new(smask.outputs["Color"], r1.inputs[0])
    r2 = nodes.new("ShaderNodeMath")
    r2.operation = "MULTIPLY"
    r2.inputs[1].default_value = 0.22 * smear
    links.new(lowdirt.outputs[0], r2.inputs[0])
    racc = nodes.new("ShaderNodeMath")
    racc.operation = "ADD"
    links.new(b.inputs["Roughness"].links[0].from_socket, racc.inputs[0])
    links.new(r1.outputs[0], racc.inputs[1])
    racc2 = nodes.new("ShaderNodeMath")
    racc2.operation = "ADD"
    links.new(racc.outputs[0], racc2.inputs[0])
    links.new(r2.outputs[0], racc2.inputs[1])
    links.new(racc2.outputs[0], b.inputs["Roughness"])

    # the dirt line is also visibly dirtier: dust settles on the glass itself
    dcol = _mix(nodes, links, tint, (0.30, 0.28, 0.24), 1.0, "MULTIPLY")
    dmix = nodes.new("ShaderNodeMath")
    dmix.operation = "MULTIPLY"
    dmix.inputs[1].default_value = 0.55
    links.new(lowdirt.outputs[0], dmix.inputs[0])
    dval = _mix(nodes, links, b.inputs["Base Color"].links[0].from_socket
                if b.inputs["Base Color"].links else tint,
                dcol, dmix.outputs[0], "MIX")
    links.new(dval, b.inputs["Base Color"])
    return m


# ------------------------------------------------------------------- rubber
def rubber(name="rubber", colour=(0.014, 0.014, 0.015), rough=0.62):
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    n = _noise(nodes, links, vec, scale=120.0, detail=6, rough=0.6)
    links.new(_mix(nodes, links, colour,
                   tuple(c * 2.1 for c in colour), n.outputs["Fac"]),
              b.inputs["Base Color"])
    # ribbed matting scuffs: handled areas polish, the rest stays dead matte
    _rough_var(nodes, links, b, n.outputs["Fac"], rough - 0.16, rough + 0.14)
    b.inputs["Specular IOR Level"].default_value = 0.35
    _bump(nodes, links, b, n.outputs["Fac"], strength=0.22, distance=0.003)
    return m


# ------------------------------------------------------------------ plastic
def plastic(name="plastic", colour=(0.10, 0.11, 0.12), rough=0.30,
            scratches=0.5):
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    sc = _noise(nodes, links, vec, scale=140.0, detail=8, rough=0.75)
    links.new(_mix(nodes, links, colour, tuple(c * 0.7 for c in colour),
                   sc.outputs["Fac"]), b.inputs["Base Color"])
    _rough_var(nodes, links, b, sc.outputs["Fac"], max(0.04, rough - 0.16),
               rough + 0.22)
    _bump(nodes, links, b, sc.outputs["Fac"], strength=0.09 * scratches,
          distance=0.002)
    return m


# ------------------------------------------------------------------ fabric
def fabric(name="moquette", colour=(0.045, 0.075, 0.085), weave=220.0,
           rough=0.88, sheen=0.35):
    """seat moquette: woven pile, colour flecks, worn shiny patches"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    w = _noise(nodes, links, vec, scale=weave, detail=4, rough=0.5)
    fleck = _voronoi(nodes, links, vec, scale=weave * 1.6)
    fleck_n = nodes.new("ShaderNodeValToRGB")
    links.new(fleck.outputs["Distance"], fleck_n.inputs["Fac"])
    fleck_n.color_ramp.elements[0].position = 0.10
    fleck_n.color_ramp.elements[1].position = 0.30
    base = _mix(nodes, links, colour,
                tuple(min(1.0, c * 2.6) for c in colour), fleck_n.outputs["Color"])
    wear = _noise(nodes, links, vec, scale=2.2, detail=6, rough=0.6)
    wr = _ramp(nodes, links, wear.outputs["Fac"],
               [(0.50, (0, 0, 0)), (0.72, (1, 1, 1))])
    links.new(_mix(nodes, links, base,
                   tuple(min(1.0, c * 1.5) for c in colour), wr.outputs["Color"]),
              b.inputs["Base Color"])
    # worn moquette polishes where people sit and slide: those patches are smoother,
    # and mixing that into the weave is most of what makes a seat look sat in
    wmix = nodes.new("ShaderNodeMath")
    wmix.operation = "MULTIPLY"
    wmix.inputs[1].default_value = 0.6
    links.new(w.outputs["Fac"], wmix.inputs[0])
    wsum = nodes.new("ShaderNodeMath")
    wsum.operation = "ADD"
    links.new(wmix.outputs[0], wsum.inputs[0])
    links.new(wr.outputs["Color"], wsum.inputs[1])
    _rough_var(nodes, links, b, wsum.outputs[0], rough - 0.30, rough + 0.06)
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.5
    _bump(nodes, links, b, w.outputs["Fac"], strength=0.35, distance=0.004)
    return m


def leather(name="leather", colour=(0.035, 0.026, 0.022), rough=0.45,
            worn=0.5):
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    pores = _voronoi(nodes, links, vec, scale=180.0)
    crease = _noise(nodes, links, vec, scale=18.0, detail=8, rough=0.7)
    links.new(_mix(nodes, links, colour,
                   tuple(c * 0.6 for c in colour), crease.outputs["Fac"]),
              b.inputs["Base Color"])
    # creases and rubbed edges: leather polishes where it is handled
    _rough_var(nodes, links, b, crease.outputs["Fac"], max(0.05, rough - 0.18),
               rough + 0.16)
    h = nodes.new("ShaderNodeMath")
    h.operation = "MULTIPLY_ADD"
    h.inputs[1].default_value = 0.5
    links.new(pores.outputs["Distance"], h.inputs[0])
    links.new(crease.outputs["Fac"], h.inputs[2])
    _bump(nodes, links, b, h.outputs[0], strength=0.25, distance=0.003)
    return m


# -------------------------------------------------------------------- skin
def skin(name="skin", tone=(0.52, 0.36, 0.29), rough=0.52, stubble=0.0):
    """skin with subsurface, pore bump, blotchy variation and optional stubble"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    blotch = _noise(nodes, links, vec, scale=14.0, detail=6, rough=0.6)
    pore = _voronoi(nodes, links, vec, scale=320.0)
    tone2 = tuple(max(0.0, c * 0.80) for c in tone)
    links.new(_mix(nodes, links, tone, tone2, blotch.outputs["Fac"]),
              b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.18
        b.inputs["Subsurface Radius"].default_value = (0.06, 0.035, 0.025)
        b.inputs["Subsurface Scale"].default_value = 0.03
    if stubble > 0:
        sf = _noise(nodes, links, vec, scale=260.0, detail=8, rough=0.8)
        m2 = _ramp(nodes, links, sf.outputs["Fac"],
                   [(0.52, (0, 0, 0)), (0.62, (1, 1, 1))])
        mul = nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = stubble
        links.new(m2.outputs["Color"], mul.inputs[0])
        col_link = b.inputs["Base Color"].links[0].from_socket
        links.new(_mix(nodes, links, col_link, (0.055, 0.045, 0.040),
                       mul.outputs[0], "MIX"), b.inputs["Base Color"])
    _bump(nodes, links, b, pore.outputs["Distance"], strength=0.12,
          distance=0.0016)
    return m


def hair(name="hair", colour=(0.028, 0.020, 0.016), rough=0.36):
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    st = nodes.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = (18.0, 18.0, 1.5)
    links.new(vec, st.inputs["Vector"])
    strand = _noise(nodes, links, st.outputs["Vector"], scale=70.0, detail=6)
    links.new(_mix(nodes, links, colour,
                   tuple(c * 2.2 for c in colour), strand.outputs["Fac"]),
              b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    _bump(nodes, links, b, strand.outputs["Fac"], strength=0.45,
          distance=0.004)
    return m


# -------------------------------------------------------------- emissive kit
def sign(name, colour=(0.85, 0.88, 0.92), strength=1.6, dirty=0.4):
    """backlit sign / display face — grimy edges so it is not a flat slab"""
    m, nodes, links = _new(name)
    b = _base(nodes)
    vec = _texcoord(nodes)
    n = _noise(nodes, links, vec, scale=9.0, detail=7, rough=0.6)
    grime = _ramp(nodes, links, n.outputs["Fac"],
                  [(0.45, (0, 0, 0)), (0.80, (0.45, 0.45, 0.45))])
    amount = nodes.new("ShaderNodeMath")
    amount.operation = "MULTIPLY"
    amount.inputs[1].default_value = dirty
    links.new(grime.outputs["Color"], amount.inputs[0])
    strength_mix = nodes.new("ShaderNodeMath")
    strength_mix.operation = "SUBTRACT"
    strength_mix.inputs[0].default_value = strength
    links.new(amount.outputs[0], strength_mix.inputs[1])
    links.new(strength_mix.outputs[0], b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (*colour, 1)
    b.inputs["Base Color"].default_value = (0.02, 0.02, 0.022, 1)
    b.inputs["Roughness"].default_value = 0.22
    return m


# ------------------------------------------------------------------ palette
def build_palette(worn=0.6):
    """the standard set of surfaces used by the station and carriage builders"""
    P = {}
    P["concrete"] = concrete("p_concrete", (0.082, 0.079, 0.076), worn=worn)
    P["concrete_dark"] = concrete("p_concrete_dark", (0.045, 0.045, 0.046),
                                  worn=worn, bump_scale=14)
    P["floor"] = concrete("p_floor", (0.068, 0.066, 0.064), worn=worn, traffic=1.0)
    P["tile"] = tile("p_tile", (0.360, 0.376, 0.366), worn=worn)
    P["tile_warm"] = tile("p_tile_warm", (0.355, 0.320, 0.272), worn=worn)
    P["steel"] = metal("p_steel", (0.38, 0.40, 0.43), worn=worn)
    P["steel_dark"] = metal("p_steel_dark", (0.10, 0.105, 0.115), worn=worn,
                            rough=0.5)
    P["steel_paint"] = metal("p_steel_paint", (0.055, 0.070, 0.082), worn=worn,
                             rough=0.42)
    P["rust"] = metal("p_rust", (0.115, 0.070, 0.045), worn=1.0, rough=0.7,
                      rust=0.9)
    P["glass"] = glass("p_glass")
    P["rubber"] = rubber("p_rubber")
    P["plastic"] = plastic("p_plastic", (0.075, 0.080, 0.086))
    P["plastic_cream"] = plastic("p_plastic_cream", (0.34, 0.335, 0.315),
                                 rough=0.42)
    P["moquette"] = fabric("p_moquette", (0.042, 0.070, 0.082))
    P["moquette_red"] = fabric("p_moquette_red", (0.095, 0.035, 0.035))
    P["leather"] = leather("p_leather")
    return P
