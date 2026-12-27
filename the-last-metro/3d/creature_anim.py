"""
THE LAST METRO — creature animation library + turntable / movement renders.

Drives the rig built by rig_creature_v2.py.  All motion is skeletal (bone
rotations), so the sculpt's anatomy, UVs and PBR maps are untouched.

usage:
  python3 creature_anim.py -- turntable      # 360 deg turntable, 48 frames
  python3 creature_anim.py -- stalk          # slow predatory stalk
  python3 creature_anim.py -- walk           # heavy walk / tail drive
  python3 creature_anim.py -- lunge          # attack lunge
  python3 creature_anim.py -- contact        # 8 stills for the contact sheet
"""
import bpy, os, math, sys, time, json, re
import numpy as np
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = ARGS[0] if ARGS else "turntable"
START = int(ARGS[1]) if len(ARGS) > 1 else 0
COUNT = int(ARGS[2]) if len(ARGS) > 2 else None

ROOT = "/home/user/Backup/the-last-metro"
BLEND = os.path.join(ROOT, "creature_asset/creature_rigged_v2.blend")
FRAMES = os.path.join(ROOT, "3d/asset_out", MODE)
os.makedirs(FRAMES, exist_ok=True)

FPS = 24

# ------------------------------------------------------------------- scene
bpy.ops.wm.open_mainfile(filepath=BLEND)
sc = bpy.context.scene
arm = [o for o in sc.objects if o.type == 'ARMATURE'][0]
body = [o for o in sc.objects if o.type == 'MESH'][0]

# bone groups -------------------------------------------------------------
CHAINS = {}
for b in arm.data.bones:
    m = re.match(r"^(arm_[A-Z]\d|tent_[A-Z]\d+)_(\d+)$", b.name)
    if m:
        CHAINS.setdefault(m.group(1), []).append((int(m.group(2)), b.name))
for k in CHAINS:
    CHAINS[k].sort()
SPINE = [f"spine_{i}" for i in range(1, 7)]
TORSO = [f"torso_{i}" for i in range(1, 4)]
ARM_CHAINS = [k for k in CHAINS if k.startswith("arm")]
TENT_CHAINS = [k for k in CHAINS if k.startswith("tent")]
print("[anim] chains", len(CHAINS), "arms", len(ARM_CHAINS),
      "tents", len(TENT_CHAINS))

for pb in arm.pose.bones:
    pb.rotation_mode = 'XYZ'


def clear():
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)


def setrot(name, x=0.0, y=0.0, z=0.0):
    pb = arm.pose.bones.get(name)
    if pb is None:
        return
    pb.rotation_euler = (pb.rotation_euler.x + x,
                         pb.rotation_euler.y + y,
                         pb.rotation_euler.z + z)


# -------------------------------------------------------------- animation
def pose(t, mode="idle", phase_bias=0.0):
    """procedural skeletal performance.  t in seconds."""
    clear()
    ph = t * math.tau
    style = {
        "idle":      dict(tail=0.045, spine=0.018, arm=0.05, tent=0.09, head=0.06, bob=0.012),
        "turntable": dict(tail=0.030, spine=0.012, arm=0.03, tent=0.07, head=0.05, bob=0.008),
        "stalk":     dict(tail=0.090, spine=0.030, arm=0.10, tent=0.16, head=0.09, bob=0.020),
        "walk":      dict(tail=0.130, spine=0.045, arm=0.20, tent=0.22, head=0.12, bob=0.030),
        "lunge":     dict(tail=0.170, spine=0.070, arm=0.34, tent=0.30, head=0.16, bob=0.045),
    }[mode]

    # tail / trunk: travelling wave, strongest toward the fin
    for i, nm in enumerate(SPINE):
        u = i / (len(SPINE) - 1)              # 0 = fin end
        amp = style["tail"] * (1.0 - 0.45 * u)
        setrot(nm, x=amp * 0.55 * math.sin(ph * 0.9 - u * 2.4 + phase_bias),
               z=amp * math.sin(ph - u * 3.1 + phase_bias))
    # torso counter-sway
    for i, nm in enumerate(TORSO):
        setrot(nm, x=-style["spine"] * math.sin(ph * 0.5 + i * 0.3),
               z=style["spine"] * 0.8 * math.sin(ph * 0.7 - i * 0.4))
    # head: slow scanning + twitch
    twitch = 0.0
    if (int(t / 1.7) % 3) == 1 and (t % 1.7) < 0.14:
        twitch = 0.09
    setrot("head", x=style["head"] * 0.5 * math.sin(ph * 0.37),
           z=style["head"] * math.sin(ph * 0.23) + twitch)
    setrot("skull", x=style["head"] * 0.30 * math.sin(ph * 0.37 + 0.8),
           z=style["head"] * 0.45 * math.sin(ph * 0.23 + 0.5))

    # arms: alternating reach, articulated along the chain
    for ci, chain in enumerate(ARM_CHAINS):
        cph = ph * (0.9 if mode in ("walk", "lunge") else 0.55) + ci * 2.1
        for seg, nm in CHAINS[chain]:
            u = seg / 4.0
            setrot(nm,
                   x=style["arm"] * (0.55 + 0.45 * u) * math.sin(cph - u * 1.6),
                   z=style["arm"] * 0.45 * math.cos(cph - u * 1.2))
    # tentacles: whipping with per-strand offset
    for ci, chain in enumerate(TENT_CHAINS):
        cph = ph * (1.15 if mode != "turntable" else 0.7) + ci * 1.37
        for seg, nm in CHAINS[chain]:
            u = seg / 4.0
            setrot(nm,
                   z=style["tent"] * (0.6 + 0.6 * u) * math.sin(cph - u * 2.2),
                   x=style["tent"] * 0.5 * math.sin(cph * 0.8 - u * 1.7))
    # vertical body bob
    arm.location.z = style["bob"] * math.sin(ph * 1.1)


def ground_snap():
    """keep the sculpt's lowest point on the floor no matter how it bends"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    zmin = (co.reshape(n, 3) @ np.array(body.matrix_world.to_3x3()).T)[:, 2].min() + body.matrix_world.translation.z
    ev.to_mesh_clear()
    arm.location.z -= zmin
    bpy.context.view_layer.update()


# ------------------------------------------------------------------ studio
def studio(width=640, height=480, samples=16, fog=True):
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.06
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'AgX'
    try:
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass

    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.008, 0.011, 0.017, 1)
    bg.inputs[1].default_value = 1.0
    sc.world = w

    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.002))
    fl = bpy.context.object
    fm = bpy.data.materials.new("studio_floor")
    fm.use_nodes = True
    p = fm.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.028, 0.030, 0.036, 1)
    p.inputs["Roughness"].default_value = 0.28
    p.inputs["Metallic"].default_value = 0.15
    fl.data.materials.append(fm)

    def area(loc, rot, e, size, col):
        bpy.ops.object.light_add(type='AREA', location=loc, rotation=rot)
        L = bpy.context.object
        L.data.energy = e
        L.data.size = size
        L.data.color = col
        return L

    key = area((-3.0, -3.8, 5.2), (math.radians(34), 0, math.radians(-38)),
               2600, 3.2, (0.70, 0.83, 1.0))
    fill = area((3.8, -2.8, 1.9), (0, math.radians(66), math.radians(42)),
                600, 3.0, (0.40, 0.56, 0.95))
    rim = area((0.6, 4.6, 4.0), (math.radians(-52), 0, math.radians(186)),
               3400, 2.2, (0.62, 0.80, 1.0))
    bounce = area((0, -0.6, 0.15), (0, 0, 0), 120, 4.0, (0.45, 0.52, 0.62))
    return key, fill, rim


# ------------------------------------------------------------------ camera
def make_cam(loc, target, lens=55):
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.object
    sc.camera = c
    c.data.lens = lens
    c.data.sensor_width = 36
    d = Vector(target) - c.location
    c.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return c


# ------------------------------------------------------------------- modes
def run_turntable(n=48):
    studio(620, 620, 18)
    sc.view_settings.exposure = 0.45
    orbit = bpy.data.objects.new("orbit", None)
    bpy.context.collection.objects.link(orbit)
    cam = make_cam((0, -8.4, 1.95), (0, 0, 1.72), lens=62)
    cam.parent = orbit
    for L in sc.objects:
        if L.type == 'LIGHT' and L.name != 'rim':
            L.parent = orbit
    # creature faces its own -Y after the rig normalisation; keep it neutral
    arm.rotation_euler = (0, 0, 0)
    frames = range(n) if COUNT is None else range(START, START + COUNT)
    t0 = time.time()
    for k, f in enumerate(frames):
        orbit.rotation_euler.z = math.tau * f / n
        pose(f / FPS * 0.55, "turntable")
        bpy.context.view_layer.update()
        ground_snap()
        sc.render.filepath = os.path.join(FRAMES, f"f_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {f} {(time.time()-t0)/(k+1):.1f}s/f", flush=True)
    print("TURNTABLE DONE", n)


def run_move(mode, n=48):
    studio(720, 405, 16)
    # creature travels along -Y; camera tracks from the side, low and close
    if mode == "stalk":
        cam = make_cam((4.6, -8.6, 1.55), (0, 0, 1.90), lens=40)
        speed, dist = 0.40, 8.4
    elif mode == "walk":
        cam = make_cam((4.4, -9.0, 1.95), (0, 0, 1.88), lens=38)
        speed, dist = 0.75, 8.8
    else:  # lunge
        cam = make_cam((4.0, -10.4, 1.85), (0, -1.0, 1.80), lens=36)
        speed, dist = 1.6, 10.0
    cam.parent = None
    key, fill, rim = None, None, None
    bpy.context.view_layer.update()

    frames = range(n) if COUNT is None else range(START, START + COUNT)
    t0 = time.time()
    for k, f in enumerate(frames):
        u = f / n
        arm.location.y = -speed * (f / FPS)
        if mode == "lunge":
            # rear up, then strike forward and down
            bite = max(0.0, math.sin(min(1.0, u * 1.35) * math.pi))
            pose(f / FPS, "lunge")
            for nm in TORSO:
                setrot(nm, x=-0.20 * bite)
            for chain in ARM_CHAINS:
                for seg, nm in CHAINS[chain]:
                    setrot(nm, x=-0.45 * bite, z=0.10 * bite)
            for chain in TENT_CHAINS:
                for seg, nm in CHAINS[chain]:
                    setrot(nm, x=-0.30 * bite, z=0.25 * bite)
            setrot("head", x=-0.25 * bite)
            setrot("skull", x=-0.18 * bite)
        else:
            pose(f / FPS, mode)
        # camera follows with lag, slight handheld drift
        cam.location.y = -speed * (f / FPS) * 0.78 - dist
        cam.location.z += 0.0014 * math.sin(f * 0.21)
        tgt = Vector((0.0, -speed * (f / FPS) * 0.92, 1.88))
        d = tgt - cam.location
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        bpy.context.view_layer.update()
        ground_snap()
        sc.render.filepath = os.path.join(FRAMES, f"f_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {f} {(time.time()-t0)/(k+1):.1f}s/f", flush=True)
    print(f"{mode.upper()} DONE", n)


def run_contact():
    studio(560, 700, 26)
    frames = [0, 45, 90, 135, 180, 225, 270, 315]
    orbit = bpy.data.objects.new("orbit", None)
    bpy.context.collection.objects.link(orbit)
    cam = make_cam((0, -8.4, 2.0), (0, 0, 1.75), lens=60)
    cam.parent = orbit
    for i, deg in enumerate(frames):
        orbit.rotation_euler.z = math.radians(deg)
        pose(0.8, "turntable")
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(FRAMES, f"c_{deg:03d}.png")
        bpy.ops.render.render(write_still=True)
        print("CONTACT", deg, flush=True)
    print("CONTACT DONE")


if MODE == "turntable":
    run_turntable(48)
elif MODE in ("stalk", "walk", "lunge"):
    run_move(MODE, 48)
elif MODE == "contact":
    run_contact()
else:
    print("unknown mode", MODE)
