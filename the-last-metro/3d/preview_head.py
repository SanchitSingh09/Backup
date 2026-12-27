import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import people
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.device='CPU'; sc.cycles.samples=42
sc.render.resolution_x=560; sc.render.resolution_y=560
sc.view_settings.view_transform='AgX'
def area(loc, rot, power, size, col=(1,1,1)):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L=bpy.context.object; L.data.energy=power; L.data.size=size; L.data.color=col
area((-0.7,-1.0,1.9),(0.9,0,-0.6),260,1.2,(1.0,0.95,0.9))
area((0.9,-0.6,1.7),(1.1,0,0.8),90,1.0,(0.7,0.82,1.0))
area((0.0,1.0,1.8),(1.4,0,3.14),140,1.0,(0.85,0.9,1.0))
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True
w.node_tree.nodes["Background"].inputs[0].default_value=(0.03,0.035,0.05,1)
for i,(pose,style) in enumerate([("stand","coat"),("look","suit")]):
    ch=people.character("h%d"%i, seed=5+i*13, pose=pose, style=style)
    ch["root"].location=(i*0.55-0.27,0,0)
    ch["root"].rotation_euler=(0,0,0.25-0.5*i)
bpy.ops.object.camera_add(location=(0.0,-1.15,1.60))
cam=bpy.context.object; sc.camera=cam; cam.data.lens=85
t=bpy.data.objects.new("t",None); bpy.context.collection.objects.link(t)
t.location=(0,0,1.53)
c=cam.constraints.new('TRACK_TO'); c.target=t
c.track_axis='TRACK_NEGATIVE_Z'; c.up_axis='UP_Y'
out=sys.argv[sys.argv.index("--")+1] if "--" in sys.argv else "/tmp/head.png"
sc.render.filepath=out
bpy.ops.render.render(write_still=True)
print("WROTE", out)
