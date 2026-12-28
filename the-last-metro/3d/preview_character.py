#!/usr/bin/env python3
"""turntable-ish character sheet: three passengers under neutral light"""
import bpy, sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import people

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
sc.cycles.samples = int(os.environ.get("LMM_SAMPLES", "64"))
sc.render.resolution_x = int(os.environ.get("LMM_W", "720"))
sc.render.resolution_y = int(os.environ.get("LMM_H", "480"))
sc.view_settings.view_transform = 'AgX'
sc.cycles.max_bounces = 4

# neutral studio: white floor, two soft keys, one rim
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
floor = bpy.context.object
m = bpy.data.materials.new("floor"); m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.35, 0.36, 1)
floor.data.materials.append(m)

def area(loc, rot, power, size, colour=(1, 1, 1)):
    bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
    L = bpy.context.object
    L.data.energy = power; L.data.size = size; L.data.color = colour
    return L

area((-2.2, -2.6, 3.2), (0.85, 0, -0.7), 900, 3.0, (1.0, 0.96, 0.92))
area((2.6, -1.6, 2.4), (1.1, 0, 1.0), 380, 2.5, (0.75, 0.85, 1.0))
area((0.4, 3.2, 2.6), (1.3, 0, 3.1), 700, 2.0, (0.9, 0.95, 1.0))

world = bpy.data.worlds.new("w"); sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.06, 0.08, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

poses = os.environ.get("LMM_POSES", "wait,phone,sit").split(",")
styles = os.environ.get("LMM_STYLES", "coat,jacket,suit").split(",")
xs = (-0.95, 0.0, 0.95)
for i, pose in enumerate(poses[:3]):
    ch = people.character("sheet%d" % i, seed=31 + i * 7, pose=pose,
                          style=styles[i % len(styles)])
    ch["root"].location = (xs[i], 0, 0.0)
    ch["root"].rotation_euler = (0, 0, 0.35 if i == 1 else -0.15)

bpy.ops.object.camera_add(location=(0.0, -3.9, 1.28))
cam = bpy.context.object; sc.camera = cam
cam.data.lens = 55
tgt = bpy.data.objects.new("t", None); bpy.context.collection.objects.link(tgt)
tgt.location = (0, 0, 1.0)
c = cam.constraints.new('TRACK_TO'); c.target = tgt
c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/character_sheet.png"
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print("WROTE", out)
