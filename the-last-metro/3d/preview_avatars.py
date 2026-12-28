import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avatars
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.device='CPU'
sc.cycles.samples=int(os.environ.get("LMM_SAMPLES","40"))
sc.render.resolution_x=int(os.environ.get("LMM_W","760")); sc.render.resolution_y=int(os.environ.get("LMM_H","500"))
sc.view_settings.view_transform='AgX'; sc.cycles.max_bounces=4
bpy.ops.mesh.primitive_plane_add(size=14, location=(0,0,0))
m=bpy.data.materials.new("fl"); m.use_nodes=True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(0.3,0.3,0.31,1)
bpy.context.object.data.materials.append(m)
def area(loc,rot,p,s,c=(1,1,1)):
    bpy.ops.object.light_add(type='AREA',location=loc,rotation=rot)
    L=bpy.context.object; L.data.energy=p; L.data.size=s; L.data.color=c
area((-2.4,-2.8,3.4),(0.85,0,-0.7),900,3.0,(1.0,0.96,0.92))
area((2.8,-1.6,2.5),(1.1,0,1.0),380,2.5,(0.75,0.85,1.0))
area((0.4,3.4,2.8),(1.3,0,3.14),700,2.0,(0.9,0.95,1.0))
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True
w.node_tree.nodes["Background"].inputs[0].default_value=(0.05,0.06,0.08,1)
trios=[("Male_Adult_01","wait",-0.85,0.4),("Business_Female_02","look",0.0,-0.2),
       ("Female_Adult_03","phone",0.9,-0.5)]
for nm,pose,x,yaw in trios:
    ch=avatars.spawn(nm, location=(x,0,0), yaw=yaw)
    avatars.pose(ch, pose)
    avatars.idle(ch, 1.7)
bpy.ops.object.camera_add(location=(0.0,-4.3,1.35))
cam=bpy.context.object; sc.camera=cam; cam.data.lens=52
t=bpy.data.objects.new("t",None); bpy.context.collection.objects.link(t)
t.location=(0,0,1.02)
c=cam.constraints.new('TRACK_TO'); c.target=t; c.track_axis='TRACK_NEGATIVE_Z'; c.up_axis='UP_Y'
out=sys.argv[sys.argv.index("--")+1] if "--" in sys.argv else "/tmp/avatars.png"
sc.render.filepath=out
bpy.ops.render.render(write_still=True)
if os.environ.get("LMM_DENOISE","0")=="1":
    from PIL import Image, ImageFilter
    im=Image.open(out).convert("RGB")
    Image.blend(im.filter(ImageFilter.MedianFilter(3)), im.filter(ImageFilter.GaussianBlur(1.0)), 0.5).save(out)
print("WROTE", out)
