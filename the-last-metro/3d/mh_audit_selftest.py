"""Canary for `mh_materials.audit_shader_contracts` — the audit asserts itself.

The audit exists because a broken shader contract fails as an *absence*: nothing raises, nothing
warns, the figure renders, and the reddening just isn't there (§121).  It then earned itself again
in §128, catching a lip patch bound to `head.001`, which is not a bone.

A check that cannot fail is worse than no check, because it gets trusted.  So this builds meshes
that break the contract on purpose and asserts the audit **does** fail on them, and that it passes
on the same meshes once the contract is satisfied.  Run it standalone:

    python3 3d/mh_audit_selftest.py

or import `run_selftest()` from a build script.  Exit code is non-zero if any canary escapes.
"""
import sys

import bpy

import mh_materials as mm


def _mesh_with_material(name, attribute_name, has_attribute):
    """A one-quad mesh whose material reads `attribute_name`, optionally present on the mesh."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    me.update()
    if has_attribute:
        me.attributes.new(attribute_name, "FLOAT_COLOR", "POINT")

    mat = bpy.data.materials.new(name + "_mat")
    mat.use_nodes = True
    at = mat.node_tree.nodes.new("ShaderNodeAttribute")
    at.attribute_name = attribute_name
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _armature_with_bone(name, bone):
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm = bpy.context.object
    arm.data.edit_bones[0].name = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.name = name
    return arm


def _audit(obj, arm=None):
    """Run the audit strictly; return (raised, text) where text is what it printed/raised."""
    try:
        mm.audit_shader_contracts(obj, arm, strict=True, label=obj.name)
        return False, ""
    except RuntimeError as exc:
        return True, str(exc)


def run_selftest(verbose=True):
    made = []
    results = []

    def check(label, condition, detail=""):
        results.append((label, bool(condition), detail))
        if verbose:
            print("[canary] %-52s %s%s"
                  % (label, "pass" if condition else "ESCAPED", ("  " + detail) if detail else ""))

    try:
        # 1. a material reading an attribute the mesh does not have must FAIL (the §121 bug)
        ob = _mesh_with_material("canary_missing", "redness", has_attribute=False)
        made.append(ob)
        raised, text = _audit(ob)
        check("missing attribute is caught", raised and "redness" in text, text[:70])

        # 2. the same mesh, attribute present, must pass -- otherwise the check is just noise
        ob2 = _mesh_with_material("canary_present", "redness", has_attribute=True)
        made.append(ob2)
        raised, text = _audit(ob2)
        check("matching attribute passes", not raised, text[:70])

        # 3. a vertex group that is not a bone must FAIL (the §128 head.001 bug)
        arm = _armature_with_bone("canary_rig", "head")
        made.append(arm)
        ob3 = _mesh_with_material("canary_badgroup", "redness", has_attribute=True)
        made.append(ob3)
        ob3.vertex_groups.new(name="head.001")
        raised, text = _audit(ob3, arm)
        check("non-bone vertex group is caught", raised and "head.001" in text, text[:70])

        # 4. a group that IS a bone must pass, or the check would fire on every real figure
        ob4 = _mesh_with_material("canary_goodgroup", "redness", has_attribute=True)
        made.append(ob4)
        ob4.vertex_groups.new(name="head")
        raised, text = _audit(ob4, arm)
        check("bone-named vertex group passes", not raised, text[:70])

        # 5. an attribute written but read by nothing is a warning, not a failure
        ob5 = _mesh_with_material("canary_unread", "redness", has_attribute=True)
        made.append(ob5)
        ob5.data.attributes.new("orphan_zone", "FLOAT_COLOR", "POINT")
        raised, text = _audit(ob5)
        check("unread attribute warns without raising", not raised, "raised" if raised else "")
    finally:
        for o in made:
            try:
                data = o.data
                bpy.data.objects.remove(o, do_unlink=True)
                if data is not None and data.users == 0:
                    if isinstance(data, bpy.types.Armature):
                        bpy.data.armatures.remove(data)
                    elif isinstance(data, bpy.types.Mesh):
                        bpy.data.meshes.remove(data)
            except Exception:
                pass

    passed = sum(1 for _, ok, _ in results if ok)
    if verbose:
        print("[canary] %d/%d %s" % (passed, len(results),
                                     "passed" if passed == len(results) else "FAILED"))
    return passed, len(results)


def main():
    passed, total = run_selftest()
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
