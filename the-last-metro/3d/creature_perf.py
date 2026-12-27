"""
THE LAST METRO — creature performance engine (shared by tests and the film).

Loads the rigged primary creature (creature_rigged_v2.glb) and gives every
shot the same procedural skeletal performance vocabulary:

    idle / stalk / walk / lunge / rear / strike

Only bone rotations are touched, so anatomy, UVs and PBR textures stay exactly
as supplied.
"""
import bpy, os, re, math
import numpy as np
from mathutils import Vector

ROOT = "/home/user/Backup/the-last-metro"
GLB = os.path.join(ROOT, "creature_asset/creature_rigged_v2.glb")
FPS = 24


class Creature:
    """rigged creature instance living in the current Blender scene"""

    def __init__(self, location=(0, 0, 0), yaw=0.0, scale=1.0, name="Creature"):
        bpy.ops.import_scene.gltf(filepath=GLB)
        new = [o for o in bpy.context.selected_objects]
        arm = [o for o in new if o.type == 'ARMATURE'][0]
        mesh = [o for o in new if o.type == 'MESH'][0]
        arm.name = name + "_rig"
        mesh.name = name
        arm.location = location
        arm.rotation_euler = (0, 0, yaw)
        arm.scale = (scale, scale, scale)
        self.arm = arm
        self.mesh = mesh
        self.scale = scale
        for pb in arm.pose.bones:
            pb.rotation_mode = 'XYZ'

        self.chains = {}
        for b in arm.data.bones:
            m = re.match(r"^(arm_[A-Z]\d|tent_[A-Z]\d+)_(\d+)$", b.name)
            if m:
                self.chains.setdefault(m.group(1), []).append((int(m.group(2)), b.name))
        for k in self.chains:
            self.chains[k].sort()
        self.spine = [f"spine_{i}" for i in range(1, 7)]
        self.torso = [f"torso_{i}" for i in range(1, 4)]
        self.arms = [k for k in self.chains if k.startswith("arm")]
        self.tents = [k for k in self.chains if k.startswith("tent")]
        self.base_z = location[2]

    # ------------------------------------------------------------- helpers
    def clear(self):
        for pb in self.arm.pose.bones:
            pb.rotation_euler = (0, 0, 0)
            pb.location = (0, 0, 0)

    def rot(self, name, x=0.0, y=0.0, z=0.0):
        pb = self.arm.pose.bones.get(name)
        if pb is not None:
            pb.rotation_euler = (pb.rotation_euler.x + x,
                                 pb.rotation_euler.y + y,
                                 pb.rotation_euler.z + z)

    def snap_to_floor(self, floor_z=None):
        """keep the lowest deformed vertex on the given floor height"""
        if floor_z is None:
            floor_z = self.base_z
        dg = bpy.context.evaluated_depsgraph_get()
        ev = self.mesh.evaluated_get(dg)
        me = ev.to_mesh()
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        mw = self.mesh.matrix_world
        zs = np.array([(mw @ Vector((co[i * 3], co[i * 3 + 1], co[i * 3 + 2]))).z
                       for i in range(0, n, max(1, n // 1500))])
        ev.to_mesh_clear()
        self.arm.location.z += floor_z - zs.min()

    # ----------------------------------------------------------- animation
    STYLES = {
        "idle":  dict(tail=0.045, spine=0.018, arm=0.05, tent=0.09, head=0.06),
        "stalk": dict(tail=0.090, spine=0.030, arm=0.10, tent=0.16, head=0.09),
        "walk":  dict(tail=0.130, spine=0.045, arm=0.20, tent=0.22, head=0.12),
        "run":   dict(tail=0.160, spine=0.060, arm=0.28, tent=0.28, head=0.14),
        "lunge": dict(tail=0.170, spine=0.070, arm=0.34, tent=0.30, head=0.16),
    }

    def perform(self, t, mode="idle", reach=0.0, rear=0.0, snap=True):
        """t seconds; reach/rear add scripted accents (lunge, rear up)"""
        self.clear()
        st = self.STYLES[mode]
        ph = t * math.tau
        for i, nm in enumerate(self.spine):
            u = i / (len(self.spine) - 1)
            amp = st["tail"] * (1.0 - 0.45 * u)
            self.rot(nm, x=amp * 0.55 * math.sin(ph * 0.9 - u * 2.4),
                     z=amp * math.sin(ph - u * 3.1))
        for i, nm in enumerate(self.torso):
            self.rot(nm, x=-st["spine"] * math.sin(ph * 0.5 + i * 0.3) - 0.16 * rear,
                     z=st["spine"] * 0.8 * math.sin(ph * 0.7 - i * 0.4))
        twitch = 0.09 if (int(t / 1.7) % 3 == 1 and (t % 1.7) < 0.14) else 0.0
        self.rot("head", x=st["head"] * 0.5 * math.sin(ph * 0.37) - 0.20 * rear,
                 z=st["head"] * math.sin(ph * 0.23) + twitch)
        self.rot("skull", x=st["head"] * 0.30 * math.sin(ph * 0.37 + 0.8) - 0.12 * rear,
                 z=st["head"] * 0.45 * math.sin(ph * 0.23 + 0.5))

        for ci, chain in enumerate(self.arms):
            cph = ph * 0.75 + ci * 2.1
            for seg, nm in self.chains[chain]:
                u = seg / 4.0
                self.rot(nm,
                         x=st["arm"] * (0.55 + 0.45 * u) * math.sin(cph - u * 1.6)
                           - 0.42 * reach,
                         z=st["arm"] * 0.45 * math.cos(cph - u * 1.2) + 0.10 * reach)
        for ci, chain in enumerate(self.tents):
            cph = ph * 1.05 + ci * 1.37
            for seg, nm in self.chains[chain]:
                u = seg / 4.0
                self.rot(nm,
                         z=st["tent"] * (0.6 + 0.6 * u) * math.sin(cph - u * 2.2),
                         x=st["tent"] * 0.5 * math.sin(cph * 0.8 - u * 1.7)
                           - 0.26 * reach)
        bpy.context.view_layer.update()
        if snap:
            self.snap_to_floor()
