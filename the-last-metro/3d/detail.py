#!/usr/bin/env python3
"""
Environmental detail pass — geometry-level imperfection for the station, the
train and the carriage.

Everything here is additive dressing on **existing surfaces**: no layout change,
no new asset, no lighting change.  The intent is that concrete reads as concrete,
tile as tile, steel as steel: grout lines, cracks, chipped arrises, water
seepage, oil staining, worn walking lines, drainage, ducts, conduits, cable
trays, and the maintenance debris a real Underground platform carries.

Called from the shared builders, so all 24 shots inherit it:

    station.build_station   -> detail.station_deep(P, length)
    interior.build_carriage -> detail.carriage_deep(P, length, origin)
    sets3.build_train       -> detail.train_exterior(P, length, x)
"""
import math
import random

import bpy

from geom import mat_basic
from setkit import box, cyl


def _m(name, col, rough=0.9):
    m = bpy.data.materials.get(name)
    if m is None:
        m = mat_basic(name, col, rough=rough)
    return m


def _crack(name, P, x, y, z, length=1.4, angle=0.5, width=0.012, facing="x"):
    """A hairline crack: a thin dark strip lying on the surface, in two or three
    segments so it kinks like a real one instead of running dead straight."""
    rnd = random.Random(hash(name) & 0xFFFF)
    mat = _m("crack_m", (0.012, 0.011, 0.011), rough=0.95)
    n = 3
    cx, cz = x, z
    for i in range(n):
        seg = length / n
        a = angle + rnd.uniform(-0.45, 0.45)
        cx += math.cos(a) * seg * 0.5
        cz += math.sin(a) * seg * 0.5
        if facing == "x":
            box("%s_%d" % (name, i), (x, y, cz), (0.004, width, seg), mat,
                rot=(0, 0, 0))
        else:
            box("%s_%d" % (name, i), (cx, y, z), (seg, width, 0.004), mat)
        cz += math.sin(a) * seg * 0.5


def _seepage(name, x, y, z, w=0.05, h=1.6):
    """Water seepage under a ceiling: a tapered dark streak with a wet tip."""
    mat = _m("seep_m", (0.020, 0.021, 0.022), rough=0.55)
    tip = _m("seep_tip_m", (0.012, 0.014, 0.016), rough=0.25)
    box(name, (x, y, z - h * 0.5), (w, 0.006, h), mat)
    box(name + "_tip", (x, y, z - h - 0.12), (w * 0.6, 0.006, 0.24), tip)


def _grime(name, x, y, z, w, h, tone=0.018):
    box(name, (x, y, z), (0.006, w, h), _m("grime_m", (tone, tone, tone * 1.05), rough=0.95))


# ------------------------------------------------------------------- station
def station_deep(P, length, detailed=True):
    """Ceiling services, wall pathology, floor wear and track-level maintenance."""
    rnd = random.Random(21)
    cy = length * 0.5
    WX, PE, TX = -9.5, -1.85, -5.2

    # ---- ceiling services: pipes, conduits, junction boxes, vents, tray -------
    for k, (z, y_off, col, r) in enumerate([(4.72, 0.0, P["rust"], 0.10),
                                            (4.60, 0.55, P["steel_dark"], 0.07),
                                            (4.50, 1.05, P["steel"], 0.05)]):
        cyl("svc_pipe_%d" % k, (1.9 + y_off, cy, z), r, length - 4.0, col,
            rot=(math.pi / 2, 0, 0))
        for i in range(int(length / 3.4)):
            box("svc_br_%d_%d" % (k, i), (1.9 + y_off, i * 3.4 - 2, z + r + 0.09),
                (0.05, 0.05, 0.22), P["steel_dark"])
    box("svc_tray", (-2.6, cy, 4.66), (0.36, length - 6.0, 0.05), P["steel_dark"])
    for i in range(int(length / 2.2)):
        box("svc_trayh_%d" % i, (-2.6, i * 2.2 - 2, 4.78), (0.04, 0.05, 0.20),
            P["steel_dark"])
    for i in range(int(length / 7.0)):
        y = i * 7.0 - 2
        box("svc_jb_%d" % i, (2.05, y, 4.52), (0.24, 0.30, 0.28), P["steel_dark"])
        box("svc_jbl_%d" % i, (1.92, y, 4.52), (0.03, 0.10, 0.10),
            _m("jb_lamp_m", (0.30, 0.62, 0.32), rough=0.4))
    for i in range(int(length / 9.0)):
        y = i * 9.0 + 1.0
        box("svc_vent_%d" % i, (0.4, y, 4.92), (1.10, 0.62, 0.16), P["steel_dark"])
        for k in range(5):
            box("svc_ventl_%d_%d" % (i, k), (0.4, y, 4.86),
                (1.00, 0.10, 0.02), _m("vent_m", (0.02, 0.02, 0.022), rough=0.7))

    # ---- wall pathology: seepage, cracks, chipped arrises, grime bands --------
    for i in range(int(length / 5.5)):
        y = i * 5.5 + 1.0
        _seepage("seep_%d" % i, WX + 0.30, y, 4.55, w=rnd.uniform(0.04, 0.10),
                 h=rnd.uniform(1.1, 2.2))
    for i in range(int(length / 4.0)):
        _crack("crk_%d" % i, P, WX + 0.31, i * 4.0, rnd.uniform(1.6, 3.6),
               length=rnd.uniform(0.7, 1.9), angle=rnd.uniform(-1.2, 1.2),
               facing="x")
    for i in range(int(length / 6.0)):
        y = i * 6.0 - 1.5
        _grime("wallgrime_%d" % i, WX + 0.31, y, 0.55, WX * 0 + 3.4, 0.75)
        # chipped tile arris: a small dark notch at the corner of the tile field
        box("chip_%d" % i, (WX + 0.315, y + 0.4, 1.95), (0.02, 0.10, 0.06),
            _m("chip_m", (0.03, 0.03, 0.032), rough=0.9))

    # ---- floor: tile seams, worn walking line, drainage channel --------------
    for i in range(int(length / 1.2)):
        box("floor_seam_%d" % i, (0.6, i * 1.2 - 2, 0.002), (10.0, 0.012, 0.006),
            _m("seam_m", (0.028, 0.028, 0.030), rough=0.95))
    box("wear_lane", (0.9, cy, 0.0015), (1.1, length - 4.0, 0.004),
        _m("wear_m", (0.080, 0.080, 0.082), rough=0.55))
    box("drain_ch", (PE + 0.75, cy, -0.004), (0.22, length - 3.0, 0.05),
        _m("drainch_m", (0.016, 0.016, 0.018), rough=0.7))
    for i in range(int(length / 0.5)):
        box("drain_g_%d" % i, (PE + 0.75, i * 0.5 - 2, 0.020), (0.26, 0.02, 0.012),
            P["steel_dark"])

    # ---- track level maintenance infrastructure ------------------------------
    for i in range(int(length / 11.0)):
        y = i * 11.0 + 3.0
        box("mnt_crate_%d" % i, (TX - 1.9, y, 0.55), (0.70, 0.55, 0.55),
            P["steel_paint"])
        box("mnt_lid_%d" % i, (TX - 1.9, y, 0.84), (0.72, 0.57, 0.04), P["steel_dark"])
        for k in range(2):
            box("mnt_slp_%d_%d" % (i, k), (TX - 0.6, y + 1.2 + k * 0.4, 0.30),
                (2.0, 0.26, 0.13), P["concrete_dark"])
        box("mnt_lamp_%d" % i, (TX - 2.35, y, 1.15), (0.10, 0.10, 0.22), P["steel_dark"])
    for i in range(int(length / 8.0)):                 # oily puddles on the ballast
        y = i * 8.0 + 2.0
        box("puddle_%d" % i, (TX + rnd.uniform(-1.6, 1.6), y, 0.375),
            (rnd.uniform(0.5, 1.4), rnd.uniform(0.4, 1.0), 0.004),
            _m("puddle_m", (0.010, 0.011, 0.013), rough=0.06))

    # ---- platform-end railing ------------------------------------------------
    for end in (0, 1):
        y = -2.4 if end == 0 else length - 2.4
        for k in range(4):
            box("rail_post_%d_%d" % (end, k), (0.4 + k * 1.1, y, 0.55),
                (0.06, 0.06, 1.10), P["steel_dark"])
        box("rail_top_%d" % end, (2.05, y, 1.06), (3.4, 0.05, 0.05), P["steel_dark"])
        box("rail_mid_%d" % end, (2.05, y, 0.62), (3.4, 0.04, 0.04), P["steel_dark"])
    return length


# ------------------------------------------------------------------ carriage
def carriage_deep(P, length=18.0, origin=(0.0, 0.0, 0.0)):
    """Interior fittings and wear: handles, bell pushes, displays, gaskets, seat
    wear, floor lino wear, panel joints.  All keyed off the carriage's own frame
    of reference so it works at any origin."""
    ox, oy, oz = origin
    rnd = random.Random(9)

    # grab handles on the seat backs and the ceiling rail
    for i in range(int(length / 1.6)):
        y = oy + 1.0 + i * 1.6
        for sx in (-1, 1):
            cyl("grab_%d_%d" % (i, int(sx)), (ox + sx * 0.62, y, oz + 1.02), 0.022,
                0.36, P["plastic_cream"], rot=(math.pi / 2, 0, 0))
            box("grab_m_%d_%d" % (i, int(sx)), (ox + sx * 0.62, y - 0.20, oz + 1.02),
                (0.05, 0.04, 0.05), P["steel_dark"])
    # bell pushes and door mechanism covers beside each doorway
    for i in range(int(length / 3.0)):
        y = oy + 1.6 + i * 3.0
        for sx in (-1, 1):
            box("bell_%d_%d" % (i, int(sx)), (ox + sx * 1.02, y, oz + 1.28),
                (0.03, 0.09, 0.12), P["plastic_cream"])
            box("bell_led_%d_%d" % (i, int(sx)), (ox + sx * 1.04, y + 0.045, oz + 1.32),
                (0.012, 0.03, 0.03), _m("bell_led_m", (0.55, 0.10, 0.08), rough=0.35))
    # ceiling diffuser grilles and a route display strip
    for i in range(int(length / 2.4)):
        y = oy + 1.2 + i * 2.4
        box("dif_%d" % i, (ox, y, oz + 2.02), (1.05, 0.34, 0.03), P["plastic_cream"])
        for k in range(6):
            box("difl_%d_%d" % (i, k), (ox, y, oz + 2.005),
                (0.92, 0.03, 0.008), _m("difl_m", (0.05, 0.05, 0.055), rough=0.8))
    box("route_disp", (ox, oy + length * 0.5, oz + 1.86), (0.72, 2.4, 0.02),
        _m("disp_m", (0.02, 0.022, 0.026), rough=0.3))

    # window gaskets and panel joints, both sides
    for i in range(int(length / 1.8)):
        y = oy + 0.9 + i * 1.8
        for sx in (-1, 1):
            # a gasket is a frame, not a panel: four thin strips around the glass.
            # As a solid box it covered the window and killed the outside light
            # (measured: carriage luma 35 -> 16.6).
            for dz, dh in ((0.44, 0.05), (-0.44, 0.05)):
                box("gsk_tb_%d_%d_%d" % (i, int(sx), int(dz * 10)),
                    (ox + sx * 1.09, y, oz + 1.52 + dz), (0.03, 1.30, dh), P["rubber"])
            for dy in (0.65, -0.65):
                box("gsk_lr_%d_%d_%d" % (i, int(sx), int(dy * 10)),
                    (ox + sx * 1.09, y + dy, oz + 1.52), (0.03, 0.05, 0.86), P["rubber"])
            box("pjoint_%d_%d" % (i, int(sx)), (ox + sx * 1.10, y + 0.9, oz + 1.0),
                (0.012, 0.02, 1.9), _m("pjoint_m", (0.03, 0.03, 0.033), rough=0.7))

    # floor lino: wear lane down the aisle, scuffs at the doorways
    box("lino_wear", (ox, oy + length * 0.5, oz + 0.008), (0.85, length - 2.0, 0.004),
        _m("lino_wear_m", (0.040, 0.041, 0.045), rough=0.45))
    for i in range(int(length / 2.0)):
        box("lino_scuff_%d" % i, (ox + rnd.uniform(-0.5, 0.5), oy + 1.0 + i * 2.0,
                                  oz + 0.006),
            (rnd.uniform(0.16, 0.42), rnd.uniform(0.05, 0.12), 0.003),
            _m("lino_scuff_m", (0.035, 0.035, 0.038), rough=0.5))

    # moquette wear on the seat cushions: darker, polished patches
    for i in range(int(length / 2.2)):
        y = oy + 1.1 + i * 2.2
        for sx in (-1, 1):
            box("seatwear_%d_%d" % (i, int(sx)), (ox + sx * 0.62, y, oz + 0.455),
                (0.42, 0.5, 0.006), _m("seatwear_m", (0.018, 0.024, 0.026), rough=0.85))
    return length


# -------------------------------------------------------------- train exterior
def train_exterior(P, length=26.0, x=-5.2):
    """Panel joints, rivet lines, door gaskets and destination blinds on the
    outside of the train, so the body is not one continuous surface."""
    for i in range(int(length / 3.2)):
        y = i * 3.2
        box("tx_joint_%d" % i, (x - 0.72, y, 1.55), (0.02, 0.03, 2.5),
            _m("tx_joint_m", (0.035, 0.037, 0.040), rough=0.75))
        for k in range(int(2.4 / 0.18)):
            box("tx_riv_%d_%d" % (i, k), (x - 0.74, y + 0.09, 0.55 + k * 0.18),
                (0.012, 0.012, 0.012), P["steel_dark"])
    for i in range(int(length / 3.0)):
        y = i * 3.0 + 1.2
        for sx in (-1, 1):
            box("tx_dgasket_%d_%d" % (i, int(sx)), (x - 0.73, y, 1.0),
                (0.02, 1.0, 2.0), P["rubber"])
    box("tx_blind", (x - 0.74, length * 0.5, 2.55), (0.02, 2.0, 0.26),
        _m("tx_blind_m", (0.012, 0.014, 0.016), rough=0.4))
    for i in range(int(length / 2.4)):          # skirt grime and scrape marks
        box("tx_skirt_%d" % i, (x - 0.735, i * 2.4, 0.32), (0.015, 2.2, 0.30),
            _m("tx_skirt_m", (0.020, 0.019, 0.018), rough=0.85))
    return length
