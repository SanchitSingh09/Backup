import bpy, sys, os, math
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import sets3, interior, avatars
MODE=sys.argv[sys.argv.index("--")+1] if "--" in sys.argv else "new"
OUT=sys.argv[sys.argv.index("--")+2] if "--" in sys.argv and len(sys.argv)>sys.argv.index("--")+2 else ""
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene; sc.render.engine='CYCLES'; sc.cycles.device='CPU'
sc.cycles.samples=int(os.environ.get("LMM_SAMPLES","24")); sc.cycles.use_denoising=False
sc.render.resolution_x=int(os.environ.get("LMM_W","640")); sc.render.resolution_y=int(os.environ.get("LMM_H","360"))
sc.view_settings.view_transform='AgX'; sc.cycles.max_bounces=4; sc.cycles.volume_bounces=1
if MODE=="new":
    interior.build_carriage(clear_glass=False)
else:
    sets3.build_carriage(clear_glass=False)
try:
    pax = avatars.crowd_seated(7)
    stand = avatars.crowd(2, seed=9, length=14, xr=(0.1,0.5), yr=(4,9))
    avatars.update_crowd(pax+stand, 2.1)
except Exception as e:
    print("[pax]", e)
bpy.ops.object.camera_add(location=(0.55, -7.4, 1.62))
cam=bpy.context.object; sc.camera=cam; cam.data.lens=32
t=bpy.data.objects.new("t",None); bpy.context.collection.objects.link(t); t.location=(0.0, 4.0, 1.25)
c=cam.constraints.new('TRACK_TO'); c.target=t; c.track_axis='TRACK_NEGATIVE_Z'; c.up_axis='UP_Y'
if OUT:
    sc.render.filepath=OUT; bpy.ops.render.render(write_still=True)
    if os.environ.get("LMM_DENOISE","0")=="1":
        from PIL import Image, ImageFilter
        im=Image.open(OUT).convert("RGB")
        Image.blend(im.filter(ImageFilter.MedianFilter(3)), im.filter(ImageFilter.GaussianBlur(1.0)), 0.5).save(OUT)
    print("WROTE", OUT)
