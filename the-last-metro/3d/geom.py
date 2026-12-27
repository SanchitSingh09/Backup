"""
THE LAST METRO — 3D geometry library
Procedural mesh construction: swept tubes with parallel-transport frames,
used to build the creature's body, limbs, tentacles, cables and rails.
"""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix


# ---------------------------------------------------------------- primitives
def _frames(points):
    """parallel-transport frames along a polyline -> (tangent, normal, binormal)"""
    P = [Vector(p) for p in points]
    n = len(P)
    tangents = []
    for i in range(n):
        if i == 0:
            t = P[1] - P[0]
        elif i == n - 1:
            t = P[-1] - P[-2]
        else:
            t = P[i + 1] - P[i - 1]
        if t.length < 1e-9:
            t = Vector((0, 0, 1))
        tangents.append(t.normalized())

    # initial normal
    ref = Vector((0, 1, 0))
    if abs(tangents[0].dot(ref)) > 0.9:
        ref = Vector((1, 0, 0))
    n0 = (ref - tangents[0] * ref.dot(tangents[0])).normalized()
    normals = [n0]
    for i in range(1, n):
        prev_t, cur_t = tangents[i - 1], tangents[i]
        axis = prev_t.cross(cur_t)
        if axis.length < 1e-8:
            normals.append(normals[-1])
        else:
            ang = math.atan2(axis.length, prev_t.dot(cur_t))
            R = Matrix.Rotation(ang, 3, axis.normalized())
            nn = (R @ normals[-1])
            nn = (nn - cur_t * nn.dot(cur_t)).normalized()
            normals.append(nn)
    binorms = [tangents[i].cross(normals[i]).normalized() for i in range(n)]
    return tangents, normals, binorms


def tube(points, radii, sides=10, cap_start=True, cap_end=True, ellip=None, twist=0.0):
    """Swept tube. radii: per-point radius (float) or (rx,ry) pairs.
       ellip: optional per-point (ax, ay) ellipse scale multipliers."""
    T, N, B = _frames(points)
    verts, faces = [], []
    m = len(points)
    for i in range(m):
        r = radii[i]
        rx, ry = (r, r) if isinstance(r, (int, float)) else (r[0], r[1])
        if ellip is not None:
            rx *= ellip[i][0]; ry *= ellip[i][1]
        for s in range(sides):
            a = 2 * math.pi * s / sides + twist * i
            v = (Vector(points[i]) + N[i] * (math.cos(a) * rx)
                 + B[i] * (math.sin(a) * ry))
            verts.append(v[:])
    for i in range(m - 1):
        for s in range(sides):
            a = i * sides + s
            b = i * sides + (s + 1) % sides
            c = (i + 1) * sides + (s + 1) % sides
            d = (i + 1) * sides + s
            faces.append((a, b, c, d))
    if cap_start:
        ci = len(verts)
        verts.append(tuple(points[0]))
        for s in range(sides):
            faces.append((ci, (s + 1) % sides, s))
    if cap_end:
        ci = len(verts)
        verts.append(tuple(points[-1]))
        base = (m - 1) * sides
        for s in range(sides):
            faces.append((ci, base + s, base + (s + 1) % sides))
    return verts, faces


def merge(*parts):
    """concatenate (verts, faces) tuples with index offset"""
    V, F = [], []
    for v, f in parts:
        off = len(V)
        V.extend(v)
        F.extend([tuple(i + off for i in face) for face in f])
    return V, F


def smooth_curve(ctrl, n):
    """Catmull-Rom resample of control points -> n points"""
    C = [Vector(c) for c in ctrl]
    if len(C) < 2:
        return [c[:] for c in C] * n
    P = [C[0]] + C + [C[-1]]
    segs = len(C) - 1
    out = []
    for k in range(n):
        u = k / (n - 1) * segs
        i = min(int(u), segs - 1)
        f = u - i
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        out.append((0.5 * ((2*p1) + (-p0 + p2)*f
                           + (2*p0 - 5*p1 + 4*p2 - p3)*f*f
                           + (-p0 + 3*p1 - 3*p2 + p3)*f*f*f))[:])
    return out


def lerp_profile(vals, n):
    """resample a short radius profile to n samples"""
    return list(np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(vals)), vals))


# ---------------------------------------------------------------- objects
def mesh_object(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob


def update_mesh(ob, verts, faces):
    me = ob.data
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.validate()
    for p in me.polygons:
        p.use_smooth = True
    me.update()


# ---------------------------------------------------------------- materials
def mat_basic(name, color, rough=0.5, metal=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    return m


def mat_emit(name, color, strength=5.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    out = nt.nodes["Material Output"]
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def mat_creature(name):
    """pale pink-grey mottled flesh, slight subsurface"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.40, 0.31, 0.30, 1)
    bsdf.inputs["Roughness"].default_value = 0.52
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.22
        bsdf.inputs["Subsurface Radius"].default_value = (0.09, 0.05, 0.04)
    # mottling
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 9.0
    tex.inputs["Detail"].default_value = 8.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.38
    ramp.color_ramp.elements[0].color = (0.12, 0.09, 0.085, 1)
    ramp.color_ramp.elements[1].position = 0.68
    ramp.color_ramp.elements[1].color = (0.46, 0.35, 0.33, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    # subtle bump
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_concrete(name, base=(0.19, 0.19, 0.20), scale=6.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.78
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 9.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (base[0]*0.55, base[1]*0.55, base[2]*0.58, 1)
    ramp.color_ramp.elements[1].color = (base[0]*1.35, base[1]*1.35, base[2]*1.3, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m
