import bpy, math, os, sys, time
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.device='CPU'
sc.cycles.samples=12; sc.cycles.use_denoising=True
sc.cycles.use_adaptive_sampling=True; sc.cycles.adaptive_threshold=0.06
sc.cycles.max_bounces=2
sc.render.use_persistent_data=False
sc.render.resolution_x, sc.render.resolution_y = 640, 640
sc.view_settings.view_transform='AgX'
try: sc.view_settings.look='AgX - Medium High Contrast'
except Exception: pass

bpy.ops.import_scene.gltf(filepath="/tmp/creature_lite.glb")
ob = [o for o in sc.objects if o.type=='MESH'][0]
# scale to ~3.5 m tall and stand on the floor
h = ob.dimensions.z
s = 3.5 / h
ob.scale = (s, s, s)
bpy.context.view_layer.update()
mn = min((ob.matrix_world @ Vector(c)).z for c in ob.bound_box)
ob.location.z -= mn
bpy.context.view_layer.update()
print("scaled to", tuple(round(x,2) for x in ob.dimensions))

w = bpy.data.worlds.new("W"); w.use_nodes=True
w.node_tree.nodes["Background"].inputs[0].default_value=(0.020,0.026,0.038,1)
sc.world = w

bpy.ops.mesh.primitive_plane_add(size=40, location=(0,0,-0.01))
fl=bpy.context.object
fm=bpy.data.materials.new("fl"); fm.use_nodes=True
fb=fm.node_tree.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value=(0.05,0.05,0.055,1)
fb.inputs["Roughness"].default_value=0.3
fl.data.materials.append(fm)

bpy.ops.object.empty_add(location=(0,0,0))
orbit = bpy.context.object
bpy.ops.object.camera_add(location=(0,-8.6,1.95))
cam = bpy.context.object; sc.camera = cam; cam.data.lens = 50
cam.parent = orbit
def look(t):
    d = Vector(t) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z','Y').to_euler()

def L(loc, rot, e, size, col):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    o = bpy.context.object; o.data.energy = e; o.data.size = size; o.data.color = col
    o.parent = orbit
    return o

# lights ride the orbit so every angle is lit identically
L((-2.4,-3.6,4.8), (math.radians(38),0,math.radians(-34)), 3000, 3.6, (0.78,0.87,1.0))
L(( 3.2,-2.2,2.0), (0,math.radians(60),math.radians(34)),  700, 3.4, (0.46,0.60,0.90))
L(( 0.8, 4.2,3.6), (math.radians(-56),0,math.radians(190)), 3600, 2.2, (0.64,0.80,1.0))
L(( 0.0, 0.4,5.4), (0,0,0), 220, 0.5, (0.82,0.90,1.0))

t0=time.time()
for name, ang in (("tripo_front", 180), ("tripo_three_quarter", 145), ("tripo_side", 90)):
    orbit.rotation_euler.z = math.radians(ang)
    bpy.context.view_layer.update()
    look((0,0,1.8))
    sc.render.filepath=f"/tmp/{name}.png"
    bpy.ops.render.render(write_still=True)
    print("rendered", name, round(time.time()-t0,1), flush=True)
print("TRIPO RENDER OK")
