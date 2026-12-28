"""
Small helpers shared by the set builders (interior.py, station.py).
"""
import bpy
import math


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def link(ob):
    bpy.context.collection.objects.link(ob)
    return ob


def box(name, loc, size, mat, rot=(0, 0, 0), bevel=0.0, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.scale = size
    ob.data.materials.append(mat)
    if bevel:
        m = ob.modifiers.new("bv", "BEVEL")
        m.width = bevel
        m.segments = 2
        m.limit_method = "ANGLE"
    if parent:
        ob.parent = parent
    return ob


def cyl(name, loc, radius, depth, mat, rot=(0, 0, 0), verts=16, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius,
                                        depth=depth, location=loc, rotation=rot)
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(mat)
    if bevel:
        m = ob.modifiers.new("bv", "BEVEL")
        m.width = bevel
        m.segments = 2
    return ob


def area(name, loc, rot, power, size, color=(1.0, 1.0, 1.0), shape="RECTANGLE"):
    data = bpy.data.lights.new(name, type="AREA")
    data.energy = power
    data.color = color
    data.shape = shape
    data.size = size
    ob = bpy.data.objects.new(name, data)
    ob.location = loc
    ob.rotation_euler = rot
    bpy.context.collection.objects.link(ob)
    return ob


def point(name, loc, power, color=(1.0, 1.0, 1.0), radius=0.1):
    data = bpy.data.lights.new(name, type="POINT")
    data.energy = power
    data.color = color
    data.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, data)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    return ob
