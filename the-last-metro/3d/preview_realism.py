#!/usr/bin/env python3
"""Comparison previews for the realism pass: old crowd vs real passengers.

usage: python3 preview_realism.py [old|new] [out.png]
"""
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sets3, lookdev, people

MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "new"
OUT = sys.argv[sys.argv.index("--") + 2] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 2 else ""

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = int(os.environ.get("LMM_SAMPLES", "16"))
sc.cycles.use_denoising = os.environ.get("LMM_DENOISE", "0") == "1"
sc.render.resolution_x = int(os.environ.get("LMM_W", "640"))
sc.render.resolution_y = int(os.environ.get("LMM_H", "360"))
sc.view_settings.view_transform = 'AgX'
sc.cycles.max_bounces = 4
sc.cycles.volume_bounces = 1

sets3.build_station()
if MODE == "old":
    sets3.crowd(9, length=26, xr=(-0.8, 2.4), yr=(7, 22))
elif MODE == "proc":
    people.crowd_real(9, seed=4, length=26, xr=(-0.8, 2.4), yr=(7, 22))
else:
    import avatars
    pax = avatars.crowd(9, seed=4, length=26, xr=(-0.8, 2.4), yr=(7, 22))
    avatars.update_crowd(pax, 1.4)

bpy.ops.object.camera_add(location=(1.6, 2.2, 1.62))
cam = bpy.context.object
sc.camera = cam
cam.data.lens = 46
tgt = bpy.data.objects.new("tgt", None)
bpy.context.collection.objects.link(tgt)
tgt.location = (-0.3, 20.0, 1.35)
c = cam.constraints.new('TRACK_TO')
c.target = tgt
c.track_axis = 'TRACK_NEGATIVE_Z'
c.up_axis = 'UP_Y'

if OUT:
    sc.render.filepath = OUT
    bpy.ops.render.render(write_still=True)
    if os.environ.get("LMM_DENOISE", "0") == "1":
        # OpenImageDenoise is unavailable in this sandbox (stubbed libs), so
        # previews get a cheap edge-preserving cleanup instead
        try:
            from PIL import Image, ImageFilter
            im = Image.open(OUT).convert("RGB")
            med = im.filter(ImageFilter.MedianFilter(3))
            soft = im.filter(ImageFilter.GaussianBlur(1.1))
            Image.blend(med, soft, 0.45).save(OUT)
        except Exception as e:
            print("[denoise]", e)
    print("WROTE", OUT)
