"""Render a set alone, from each shot's own camera pose, at HD -- and look at it.

The 1080p pass costs 6 minutes a frame and 14 minutes a build, so a defect discovered
inside a shot is expensive.  The station costs one build for every camera that looks at
it, and six probes at 960x540 cost less than one 1080p frame.  That is how §149 found
the display bezel that was a lid: render the set, look at it, fix it, and only then let
the expensive pass arrive.

usage:
  python3 3d/set_sweep.py [--outdir /tmp/set_sweep] [--samples 8] [--res 960x540]

Poses are the frame-0 camera of each shot, copied from `film4.py`; the grade is that
shot's entry in `film4.EXPOSURE`, so the probe is lit and graded like the frame it stands
in for.  Fog is not replicated (each shot sets its own), so the probe reads *clearer* than
the film -- a prop missing here is missing everywhere.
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

# shot -> (camera location at frame 0, look-at target, lens, exposure)
STATION_POSES = {
    "s01": ((1.4, -0.6, 3.2), (0.2, 24.0, 2.3), 32),
    "s02": ((2.6, 8.0, 0.75), (1.6, 15.0, 1.15), 55),
    "s03": ((2.4, 8.0, 1.9), (-1.4, 32.0, 2.0), 48),
    "s07": ((1.5, 16.0, 1.65), (0.2, 22.0, 1.55), 52),
    "s23": ((2.6, 4.0, 1.85), (-1.5, 22.0, 1.7), 36),
}


def exposure_table():
    src = open(os.path.join(HERE, "film4.py")).read()
    block = re.search(r"EXPOSURE = \{(.*?)\n\}", src, re.S).group(1)
    return {m[0]: float(m[1]) for m in re.findall(r'"(s\d\d)":\s*([+-][\d.]+)', block)}


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    import station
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
    station.build_station(length=70.0)

    cd = bpy.data.cameras.new("probe")
    cam = bpy.data.objects.new("probe", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    expo = exposure_table()

    for sid, (loc, tgt, lens) in STATION_POSES.items():
        cd.lens = lens
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        sc.view_settings.exposure = expo.get(sid, 0.0)
        sc.render.filepath = os.path.join(OUTDIR, sid + ".png")
        bpy.ops.render.render(write_still=True)
        print("PROBE", sid, sc.render.filepath, flush=True)


main()
