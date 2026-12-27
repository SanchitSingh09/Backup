import bpy, sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
bpy.ops.wm.read_factory_settings(use_empty=True)
from geom import mesh_object, mat_creature, mat_concrete
from creature import build_creature

sc = bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.device='CPU'
sc.cycles.samples=16; sc.cycles.use_denoising=True
sc.render.resolution_x=960; sc.render.resolution_y=540
sc.cycles.max_bounces=4

# floor
bpy.ops.mesh.primitive_plane_add(size=30, location=(0,0,0))
floor = bpy.context.object
floor.data.materials.append(mat_concrete("floor", (0.16,0.16,0.17)))

# creature
v,f = build_creature(0.0, 1.0, "walk")
cre = mesh_object("Creature", v, f, mat_creature("flesh"))

# key light (cold fluorescent, from above)
bpy.ops.object.light_add(type='AREA', location=(0.5, -3.0, 5.0))
L=bpy.context.object; L.data.energy=700; L.data.size=4; L.data.color=(0.75,0.85,1.0)
L.rotation_euler=(0.55,0,0.15)
# rim
bpy.ops.object.light_add(type='AREA', location=(-3.0, 2.0, 3.0))
R=bpy.context.object; R.data.energy=420; R.data.size=3; R.data.color=(0.55,0.72,1.0)

bpy.ops.object.camera_add(location=(5.2, 5.0, 2.15), rotation=(math.radians(86),0,math.radians(133)))
cam=bpy.context.object; sc.camera=cam
cam.data.lens=35

sc.world = bpy.data.worlds.new("W")
sc.world.use_nodes=True
bg = sc.world.node_tree.nodes["Background"]
bg.inputs[0].default_value=(0.012,0.016,0.025,1)
bg.inputs[1].default_value=1.0

sc.render.filepath='/tmp/lookdev.png'
t0=time.time(); bpy.ops.render.render(write_still=True)
print("LOOKDEV_SEC", round(time.time()-t0,2))
