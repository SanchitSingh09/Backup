"""Render a set alone, from each shot's own camera pose, at HD -- and look at it.

The 1080p pass costs 6 minutes a frame and 14 minutes a build, so a defect discovered
inside a shot is expensive.  A set costs one build for every camera that points at it, and
probes at 960x540 cost less than one 1080p frame.  That is how §149 found the display
bezel that was a lid, and how §150 found the vending bank that was a lightbox: render the
set, look at it, fix it, and only then let the expensive pass arrive.

usage:
  python3 3d/set_sweep.py --set=station [--outdir=/tmp/set_sweep] [--samples=8] [--res=960x540]
  python3 3d/set_sweep.py --set=city | street | tunnel
  python3 3d/set_sweep.py --set=shots --shots=s19,s20,s22

While the 1080p pass is running, pin a probe to one core and lower its priority, or it will take
both and stretch a 9-minute frame into 45 (measured, §154):

  nice -n 15 taskset -c 0 python3 3d/set_sweep.py -- --set=shots --shots=s19

Two kinds of probe, because two kinds of set:

  --set=station|city|street|tunnel   builds the *set* and puts a camera at each shot's frame-0
      pose.  Cheap, and honest for a set that lights itself (the station).  Dishonest for the
      street and the city, which carry no lights of their own -- §151 measured a street probe
      at mean 6 because the shot had not dressed it yet.

  --set=shots --shots=...            imports `film4` and drives each shot's *own* generator one
      step, so the scene is that shot's frame 0: its lights, its emissive windows, its rim, its
      dressing, its camera.  Nothing is duplicated, so nothing can drift out of sync.  This is
      the honest probe for street, city and tunnel, and it costs the shot's build time.

Poses are the frame-0 camera of each shot, copied from `film4.py`; the grade is that
shot's entry in `film4.EXPOSURE`, so the probe is lit and graded like the frame it stands
in for.  Fog is not replicated (each shot sets its own), so a probe reads *clearer* than
the film -- a prop missing here is missing everywhere.  Characters are not built either:
this is a set sweep, and the sets are what the pass has to spend hours on.
"""
import math
import os
import re
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    for a in ARGS:
        if a.startswith("--" + name + "="):
            return a.split("=", 1)[1]
    return default


OUTDIR = arg("outdir", "/tmp/set_sweep")
SAMPLES = int(arg("samples", "8"))
RES = tuple(int(v) for v in arg("res", "960x540").split("x"))
WHICH = arg("set", "station")

# shot -> (camera location at frame 0, look-at target, lens)
POSES = {
    "station": {
        "s01": {"loc": (1.4, -0.6, 3.2), "tgt": (0.2, 24.0, 2.3), "lens": 32},
        "s02": {"loc": (2.6, 8.0, 0.75), "tgt": (1.6, 15.0, 1.15), "lens": 55},
        "s03": {"loc": (2.4, 8.0, 1.9), "tgt": (-1.4, 32.0, 2.0), "lens": 48},
        "s07": {"loc": (1.5, 16.0, 1.65), "tgt": (0.2, 22.0, 1.55), "lens": 52},
        "s23": {"loc": (2.6, 4.0, 1.85), "tgt": (-1.5, 22.0, 1.7), "lens": 36},
    },
    # s17's target is (0, ty + 14, 4.6) with ty = -14 at u = 0; s18 aims at a giant that is
    # not built here, so its target is the giant's frame-0 rig position plus the same offsets
    "city": {
        "s17": {"loc": (7.0, 14.0, 8.2), "tgt": (0.0, 0.0, 4.6), "lens": 32},
        "s18": {"loc": (3.0, 44.0, 2.10), "tgt": (-8.0, 69.0, 3.2), "lens": 45},
    },
    "street": {
        "s19": {"loc": (2.0, 24.0, 3.0), "tgt": (12.0, 40.0, 7.6), "lens": 52,
                "areas": [((3.5, 38.0, 9.0), (0.9, 0.0, -0.9), 1200, 6.0, (0.42, 0.58, 0.90))]},
        "s20": {"loc": (3.6, 37.0, 2.35), "tgt": (0.0, 57.0, 1.35), "lens": 44},
        "s21": {"loc": (2.1, 22.0, 2.35), "tgt": (5.6, 33.0, 2.7), "lens": 40},
        "s22": {"loc": (7.4, 26.0, 2.6), "tgt": (0.0, 46.6, 4.9), "lens": 34,
                "areas": [((7.0, 34.0, 5.0), (-1.2, -0.3, 0.3), 900, 4.0, (0.60, 0.74, 1.0))]},
    },
    "tunnel": {
        "s24": {"loc": (0.55, 0.6, 2.10), "tgt": (0.0, 9.2, 1.05), "lens": 42},
    },
    # the carriage interior, built without its passengers: the set is what has to read at HD,
    # and adding ten avatars is what made a carriage probe cost more than the pass could spare
    "carriage": {
        "s09": {"loc": (1.1, -2.0, 1.45), "tgt": (0.0, 8.0, 1.25), "lens": 30},
        "s13": {"loc": (0.2, 0.5, 1.55), "tgt": (0.0, 9.0, 1.2), "lens": 27},
        "s16": {"loc": (0.0, 3.0, 1.5), "tgt": (0.0, 8.0, 0.9), "lens": 34},
    },
}


def exposure_table():
    src = open(os.path.join(HERE, "film4.py")).read()
    block = re.search(r"EXPOSURE = \{(.*?)\n\}", src, re.S).group(1)
    return {m[0]: float(m[1]) for m in re.findall(r'"(s\d\d)":\s*([+-][\d.]+)', block)}


def build(which):
    import sets3
    import station
    if which == "station":
        station.build_station(length=70.0)
    elif which == "city":
        sets3.build_city(200.0)
    elif which == "street":
        sets3.build_city_street(120.0)
    elif which == "tunnel":
        sets3.build_tunnel(40.0)
    elif which == "carriage":
        sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.10, 0.14, 0.20)))
    else:
        raise SystemExit("unknown set %r; known: %s" % (which, ", ".join(POSES)))


def probe_shots(sids):
    """Drive each shot's own setup, then render its frame 0 small."""
    os.environ["LMM_RES"] = "%dx%d" % RES
    os.environ["LMM_SAMPLES"] = str(SAMPLES)
    os.environ.setdefault("LMM_EXPOSURE", "1")
    import film4

    os.makedirs(OUTDIR, exist_ok=True)
    for sid in sids:
        fn, _nominal = film4.BY_ID[sid]
        film4.SC = film4.scene_init()
        sc = film4.SC
        gen = fn(2)                        # the generator body *is* the shot's setup
        try:
            next(gen)
        finally:
            gen.close()
        sc = film4.SC
        sc.render.resolution_x, sc.render.resolution_y = RES
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = 'PNG'
        sc.cycles.samples = SAMPLES
        if os.environ.get("LMM_EXPOSURE", "1") == "1":
            sc.view_settings.exposure = film4.EXPOSURE.get(sid, 0.0)
        sc.render.filepath = os.path.join(OUTDIR, "shot_%s.png" % sid)
        bpy.ops.render.render(write_still=True)
        print("PROBE", sid, sc.render.filepath, flush=True)


def main():
    one = arg("probe-one", "")
    if one:                                  # one shot, one process: no cross-shot state
        probe_shots([one])
        return
    if WHICH == "shots":
        sids = [s for s in arg("shots", "").split(",") if s]
        if not sids:
            raise SystemExit("--set=shots needs --shots=s01,s02,...")
        # One process per shot.  Resetting the scene between shots inside one process leaves
        # stale RNA references in camera/material caches and dies with a ReferenceError
        # ("StructRNA of type Material has been removed") -- s22 proved it.
        import subprocess
        for sid in sids:
            cmd = [sys.executable, os.path.abspath(__file__), "--", "--probe-one=" + sid,
                   "--outdir=" + OUTDIR, "--samples=%d" % SAMPLES,
                   "--res=%dx%d" % RES]
            subprocess.run(cmd, check=False)
        return
    os.makedirs(OUTDIR, exist_ok=True)
    import lookdev

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = SAMPLES
    sc.cycles.max_bounces = 3
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    lookdev.grade_world((0.005, 0.007, 0.012), 1.0, -0.25)
    print("SET", WHICH, "building...", flush=True)
    build(WHICH)

    cd = bpy.data.cameras.new("probe")
    cam = bpy.data.objects.new("probe", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    expo = exposure_table()

    import sets3
    for sid, pose in POSES[WHICH].items():
        loc, tgt, lens = pose["loc"], pose["tgt"], pose["lens"]
        # The street set ships no lights of its own -- each shot brings its own key.  A probe
        # without them is a black frame (s19 measured mean 6), which says nothing about the set.
        made = []
        for area in pose.get("areas", ()):
            made.append(sets3.add_area(*area))
        cd.lens = lens
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        sc.view_settings.exposure = expo.get(sid, 0.0)
        sc.render.filepath = os.path.join(OUTDIR, "%s_%s.png" % (WHICH, sid))
        bpy.ops.render.render(write_still=True)
        print("PROBE", sid, sc.render.filepath, flush=True)
        for ob in made:
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
            except Exception:
                pass


main()
