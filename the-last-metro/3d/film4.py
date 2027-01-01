"""
THE LAST METRO — TAKE 4, full length (24 shots, ~2 minutes at 24 fps).

Builds on take 3: same station / train / tunnel / city, plus the carriage
interior and the burning street (`3d/sets3.py`).  The primary GLB creature is
in every creature shot, driven by `creature_perf.Creature`.

usage:
  python3 film4.py -- s07 [--test]              # render one shot
  LMM_FRAMES_PER_SHOT=12 python3 film4.py -- all # blocking pass (all shots)

env:
  LMM_RES=560x315  LMM_SAMPLES=6  LMM_SHOT_SCALE=1  LMM_FRAMES_PER_SHOT=0
"""
import bpy, sys, os, math, time, json, random
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from geom import mesh_object, mat_basic, mat_emit
# LMM_CREATURE=quad (default) drives the finished quadruped through
# creature_quad_perf, which speaks the same interface; LMM_CREATURE=v2 keeps the
# old tentacled rig that most of the camera work in this file was staged for.
if os.environ.get("LMM_CREATURE", "quad") == "v2":
    from creature_perf import Creature
else:
    from creature_quad_perf import Creature
import sets3
import lookdev
import polish

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SHOT = ARGS[0] if ARGS else "s01"
TEST = "--test" in ARGS

ROOT = "/home/user/Backup/the-last-metro"
OUTDIR = os.environ.get("LMM_OUTDIR") or os.path.join(ROOT, "3d/frames4")
os.makedirs(OUTDIR, exist_ok=True)
FPS = 24
RES = tuple(int(x) for x in os.environ.get("LMM_RES", "720x405").split("x"))
SAMPLES = int(os.environ.get("LMM_SAMPLES", "10"))
SCALE = float(os.environ.get("LMM_SHOT_SCALE", "1"))
FORCE = int(os.environ.get("LMM_FRAMES_PER_SHOT", "0"))


# ------------------------------------------------------------------- scene
def scene_init():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.08
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.volume_bounces = 1
    try:
        sc.cycles.volume_step_rate = 8.0
        sc.cycles.volume_max_steps = 64
    except Exception:
        pass
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    try:
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    bpy.context.view_layer.use_pass_mist = True
    return sc


SC = scene_init()


def setup_fog(fog_color, mist_start, mist_depth, fog_max=0.9, glare=True, stops=0.0):
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        SC.compositing_node_group = ng
        ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        out = ng.nodes.new("NodeGroupOutput")
        rl = ng.nodes.new("CompositorNodeRLayers")
        last = rl.outputs["Image"]

        if glare:
            try:
                gl = ng.nodes.new("CompositorNodeGlare")
                gl.inputs["Type"].default_value = 'Fog Glow'
                gl.inputs["Quality"].default_value = 'Medium'
                gl.inputs["Threshold"].default_value = 0.9
                gl.inputs["Size"].default_value = 7
                ng.links.new(last, gl.inputs["Image"])
                last = gl.outputs["Image"]
            except Exception:
                pass
        if fog_color is not None:
            depth = rl.outputs.get("Mist") or rl.outputs.get("Depth")
            mr = ng.nodes.new("ShaderNodeMapRange")
            mr.inputs[1].default_value = mist_start
            mr.inputs[2].default_value = mist_start + mist_depth
            mr.inputs[3].default_value = 0.0
            mr.inputs[4].default_value = fog_max
            mr.clamp = True
            ng.links.new(depth, mr.inputs[0])
            mix = ng.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.inputs[6].default_value = (0, 0, 0, 1)
            mix.inputs[7].default_value = (*fog_color, 1)
            ng.links.new(last, mix.inputs[6])
            ng.links.new(mr.outputs[0], mix.inputs[0])
            last = mix.outputs[2]
        # Camera stop, applied last in this shot's own compositor: multiplying after the
        # fog mix matches what a stop does on camera, and because the tree is rebuilt
        # per shot it cannot leak into the next shot of a full-film run.
        if stops:
            try:
                ex = ng.nodes.new("CompositorNodeExposure")
                ex.inputs["Exposure"].default_value = float(stops)
                ng.links.new(last, ex.inputs["Image"])
                last = ex.outputs["Image"]
            except Exception as exc:
                print("[fog] exposure node failed (%s)" % exc)

        ng.links.new(last, out.inputs[0])
        SC.render.use_compositing = True
    except Exception as e:
        print("[fog] failed:", e)


def camera(loc=(0, -10, 2), lens=35):
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.object
    SC.camera = c
    c.data.lens = lens
    c.data.sensor_width = 36
    return c


def _rim_z(cre):
    """aim at the creature's own back height, whatever species it is"""
    return getattr(cre, "rim_z", 1.9)


def creep_rim(cre, power=1200, offset=(0.3, 2.6, 2.3), color=(0.55, 0.74, 1.0)):
    return lookdev.creature_rim(
        lambda: (cre.arm.location.x, cre.arm.location.y, _rim_z(cre)),
        color=color, power=power, size=1.6, offset=offset)


def rim_follow(rim, cre, offset=(0.3, 2.6, 2.3), target_z=None):
    if target_z is None:
        target_z = _rim_z(cre)
    rim.location = (cre.arm.location.x + offset[0],
                    cre.arm.location.y + offset[1], target_z + 2.2)
    d = Vector((cre.arm.location.x, cre.arm.location.y, target_z)) - rim.location
    rim.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


# ===================================================================== ACT 1
def s01_platform_wide(n):
    """cold establishing push down the platform"""
    L, lights = sets3.build_station()
    pax = sets3.crowd(22, length=L - 8)
    polish.tame_emissives(limit=float(os.environ.get("LMM_EMIS_LIMIT", "1.05")),
                          fixture_scale=float(os.environ.get("LMM_FIXTURE_SCALE", "0.94")))
    polish.fill_character(pax, energy=60)
    setup_fog((0.030, 0.043, 0.058), 4.0, 42.0)
    cam = camera(lens=32)
    for f in range(n):
        u = f / (n - 1)
        # a trace of lateral drift against the pillars: straight-line pushes
        # down a corridor read as a zoom, not as movement through a space
        # The floor spans y in [-1, 69]; starting at y = -8 put the camera 7 m outside the set,
        # where the first frame rendered solid black (found by the 480p regression, frame 0 black
        # at mean 0.1 while frame 1 was fine).  Start just inside the end of the platform.
        cam.location = (1.4 - 0.9 * u + 0.18 * math.sin(u * 2.1),
                        -0.6 + 6.0 * u, 3.2 - 1.1 * u)
        sets3.look_at(cam, (0.2, 24.0, 2.3 - 0.4 * u))
        sets3.shake(cam, f, 0.15)
        yield f


def s02_platform_detail(n):
    """low angle along the bench and the dead lamp"""
    L, lights = sets3.build_station()
    pax = sets3.crowd(6, length=26, xr=(0.4, 2.6), yr=(10, 22))
    # the passengers were near-silhouettes here: no fill light was ever added to this
    # shot, unlike s01 (60 W) and s03 (26 W)
    polish.fill_character(pax, energy=float(os.environ.get("LMM_PAX_FILL", "45")))
    setup_fog((0.030, 0.043, 0.058), 3.0, 30.0)
    cam = camera(lens=55)
    for f in range(n):
        u = f / (n - 1)
        cam.location = (2.6 - 0.5 * u, 8.0 + 1.6 * u, 0.75 + 0.35 * u)
        sets3.look_at(cam, (1.6, 15.0, 1.15))
        if lights:
            for i, Lt in enumerate(lights):
                Lt.data.energy = 120 * (0.15 if (f + i * 5) % 29 < 2 else 1.0)
        sets3.shake(cam, f, 0.2)
        yield f


def s03_waiting(n):
    """commuters waiting; a headlight grows in the tunnel"""
    L, lights = sets3.build_station()
    pax = sets3.crowd(14, length=40, xr=(-1.2, 3.0), yr=(14, 34))
    polish.tame_emissives(limit=float(os.environ.get("LMM_EMIS_LIMIT", "1.05")),
                          fixture_scale=float(os.environ.get("LMM_FIXTURE_SCALE", "0.94")))
    polish.fill_character(pax, energy=26)
    setup_fog((0.030, 0.043, 0.058), 4.0, 42.0)
    head = sets3.add_point((-5.2, 60.0, 1.1), 60, (1.0, 0.94, 0.82), 0.5)
    cam = camera(lens=48)
    for f in range(n):
        u = f / (n - 1)
        head.data.energy = 60 + 2600 * u ** 2
        polish.react(pax, (-5.2, 60.0, 1.1), max(0.0, u * 1.25 - 0.35),
                     strength=0.8, seed=11)
        cam.location = (2.4 - 0.9 * u, 8.0 + 3.2 * u, 1.9 + 0.2 * u)
        sets3.look_at(cam, (-1.4, 32.0, 2.0))
        sets3.shake(cam, f, 0.12)
        yield f


def s04_arrival(n):
    """train slides in, wind and screech"""
    L, lights = sets3.build_station()
    sets3.crowd(10, length=40)
    train = sets3.build_train()
    base = {o.name: o.location.y for o in train}
    setup_fog((0.030, 0.043, 0.058), 4.0, 40.0)
    cam = camera((2.2, 2.0, 1.95), lens=38)
    for f in range(n):
        u = f / (n - 1)
        d = 46.0 - 44.0 * sets3.ease(u)
        for ob in train:
            ob.location.y = base[ob.name] + d
        cam.location = (2.2 - 0.3 * u, 2.0 + 1.0 * u, 1.95)
        sets3.look_at(cam, (-5.0, 26.0, 2.0))
        sets3.shake(cam, f, 0.5 * u)
        yield f


def s05_claws(n):
    """creature's claws drag along the tunnel wall"""
    L, pts = sets3.build_tunnel(60.0)
    setup_fog((0.012, 0.016, 0.022), 2.0, 26.0)
    # a quadruped needs to be closer to the lens than a 3.5 m tentacled animal to
    # read at all in a 60 m tunnel, so the shot is framed on its flank
    cre = Creature(location=(2.2, 26.0, 0.4), yaw=math.pi * 0.62, scale=1.0)
    rim = creep_rim(cre, power=900, offset=(-1.6, 1.4, 1.4))
    sets3.add_point((4.9, 23.0, 2.4), 600, (0.70, 0.84, 1.0), 0.6)   # rakes the wall
    cam = camera((0.9, 19.0, 1.45), lens=34)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location = (2.2 + 0.35 * u, 26.0 - 3.0 * u, 0.4)
        cre.perform(f / FPS * 0.5, "stalk", reach=0.35)
        rim_follow(rim, cre, offset=(-1.6, 1.4, 0.6))
        cam.location = (0.9 + 0.4 * u, 19.0 + 1.1 * u, 1.45 + 0.06 * u)
        # aim at the animal's back (about 1.0 m), not the 1.9 m chest the old
        # 3.5 m creature had -- that aim put the quadruped at the frame bottom
        sets3.look_at(cam, (2.9, 23.4, _rim_z(cre)))
        sets3.shake(cam, f, 0.5)
        yield f


def s06_boarding(n):
    """doors open, commuters step up into the lit carriage"""
    L, lights = sets3.build_station()
    pax = sets3.crowd(12, length=40, xr=(-1.0, 2.8), yr=(12, 30))
    polish.fill_character(pax, energy=30)     # fill audit: this shot had none
    train = sets3.build_train(x=-5.2)
    for ob in train:
        ob.location.y = 14.0
    # Section 81: the train arrives carrying 1920 W of its own light -- two 700 W
    # headlights and two 260 W red tail lights -- and this shot never touched them.
    # Measured, that is why s06 sits at 88.3 mean luma while s01, which builds no
    # train, sits at 36.4.  A train standing at a platform with its doors open runs
    # markers, not main beam: its lights are taken down to 15%.
    for ob in train:
        if ob.type == "LIGHT":
            ob.data.energy *= 0.15
    # Section 80: this shot measures 88.3 mean luma against 36.4 for s01.  Taming the
    # emissives, before or after build_train, moves it by 2 points, so the cause is
    # NOT emissive materials -- the train's own lighting is the remaining suspect and
    # was not tested (each test costs ~600 s).  The camera is back at its original
    # position for the same reason: four re-framings measured 64.0, 69.5 and 106.1
    # against the original 88.3, and none of them was an improvement worth keeping.
    # Section 82: fog depth (36 vs 42) moved nothing, and the train's 1920 W of lights
    # moved nothing when they were cut to 15%.  What is left is that this shot stands
    # *inside* the lit span -- fixtures overhead, walls a couple of metres away --
    # where s01 stands at the dark start of the platform looking down its length.  The
    # scene is genuinely three times brighter here, so the camera is stopped down by
    # one and a half stops, which is the on-set answer to a hot setup.
    setup_fog((0.030, 0.043, 0.058), 4.0, 42.0, stops=-2.5)
    cam = camera((1.2, 1.5, 2.60), lens=35)
    for f in range(n):
        u = f / (n - 1)
        for i, ob in enumerate(pax):
            t = max(0.0, min(1.0, u * 1.3 - (i % 5) * 0.07))
            ob.location.x += (-2.55 - ob.location.x) * 0.012 * t
            ob.location.y += (17.0 - ob.location.y) * 0.010 * t
        cam.location = (1.2 - 0.15 * u, 1.5 + 2.0 * u, 2.60 - 0.12 * u)
        sets3.look_at(cam, (0.2, 20.0, 2.00))
        sets3.shake(cam, f, 0.15)
        yield f


def s07_lookback(n):
    """one passenger stops and looks into the dark"""
    L, lights = sets3.build_station()
    pax = sets3.crowd(3, length=30, xr=(-0.6, 1.0), yr=(20, 26))
    polish.fill_character(pax, energy=22)     # fill audit: this shot had none
    setup_fog((0.030, 0.043, 0.058), 3.0, 30.0)
    cam = camera((1.5, 16.0, 1.65), lens=52)
    for f in range(n):
        u = f / (n - 1)
        ob = pax[0]
        ob.rotation_euler.z = math.pi * sets3.ease(min(1.0, u * 1.4))
        ob.location.y += 0.012 * (1 - u)
        cam.location = (1.5 - 0.25 * u, 16.0 + 1.3 * u, 1.65)
        sets3.look_at(cam, (0.2, 22.0, 1.55 + 0.25 * u))
        sets3.shake(cam, f, 0.1)
        yield f


def s08_emergence(n):
    """the creature comes out of the tunnel and onto the platform, in the station.

    Re-staged from a rim-lit showcase on open floor: it now starts inside the
    tunnel mouth at the head of the platform, is lit mostly by the station's own
    practicals with only a weak warm rim from the tunnel behind it, and is half
    occluded by a pillar for the first beat.  The crowd backs away from it.
    """
    L, lights = sets3.build_station()
    pax = sets3.crowd(9, length=36, xr=(0.9, 2.9), yr=(50, 60))
    polish.tame_emissives(limit=float(os.environ.get("LMM_EMIS_LIMIT", "1.05")),
                          fixture_scale=float(os.environ.get("LMM_FIXTURE_SCALE", "0.94")))
    polish.fill_character(pax, energy=22)
    setup_fog((0.030, 0.043, 0.058), 3.5, 34.0, fog_max=0.85)
    # it starts beyond the platform end, i.e. still inside the tunnel
    # Stage 2: this shot was staged for a 3.5 m tentacled animal.  The quadruped
    # at the film's 3.6x match scale is 3.6 m long and 2.2 m tall, which put the
    # rim light *inside* its body and blew the whole creature to a white mass.
    # 0.85 x 3.6 = 3.1x, about 2.7 m long, and the rim sits outside the body.
    cre = Creature(location=(-3.4, L + 3.0, 0.0), yaw=math.pi, scale=0.85)
    # a weak rim from inside the tunnel, not a showcase light
    rim = creep_rim(cre, power=1100, offset=(0.7, 4.6, 3.2), color=(1.0, 0.62, 0.34))
    cam = camera((2.9, 43.0, 1.62), lens=58)
    for f in range(n):
        u = f / (n - 1)
        # walks out of the dark and onto the platform, easing to a stop
        cre.arm.location.y = (L + 3.0) - (L + 3.0 - 57.0) * sets3.ease(u)
        cre.arm.location.x = -3.4 + 1.6 * sets3.ease(u)
        cre.perform(f / FPS * 0.62, "walk")
        rim_follow(rim, cre, offset=(0.7, 4.6, 1.4), target_z=1.7)
        polish.react(pax, (cre.arm.location.x, cre.arm.location.y, 1.0),
                     max(0.0, u * 1.3 - 0.25), strength=1.0, seed=5)
        # the camera was aimed at 1.95 m, the chest height of the old 3.5 m
        # creature; a quadruped's back is at about 0.8 m, so aim at the animal
        cam.location = (2.9 - 0.35 * u, 43.0 + 1.2 * u, 1.50 + 0.06 * u)
        sets3.look_at(cam, (-2.2, 58.5, 1.15))
        sets3.shake(cam, f, 0.55)
        yield f


# ===================================================================== ACT 2
def s09_carriage(n):
    """interior: passengers seated, tube flickering"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.10, 0.14, 0.20)))
    pax = sets3.crowd(10, length=16, xr=(-1.0, 1.0), yr=(2, 15))
    sitters = sets3.crowd_seated(7)
    for i, ob in enumerate(pax):
        ob.location.z = 0.0
        if i % 2:
            ob.rotation_euler = (0, 0, 0)
    polish.tame_emissives(limit=1.0, fixture_scale=0.92)
    # interior: the default station offset lights nothing inside a 2.6 m carriage
    polish.fill_character(pax, energy=float(os.environ.get("LMM_PAX_FILL_09", "400")),
                          location=(0.0, 1.0, 1.85), size=2.2)
    setup_fog((0.020, 0.026, 0.034), 2.0, 18.0)
    cam = camera((1.1, -2.0, 1.45), lens=30)
    for f in range(n):
        u = f / (n - 1)
        cam.location = (1.1 - 0.5 * u, -2.0 + 6.0 * u, 1.45)
        sets3.look_at(cam, (0.0, 8.0, 1.25))
        if (f % 23) in (0, 1):
            for L in [o for o in SC.objects if o.type == 'LIGHT']:
                L.data.energy *= 0.2
        sets3.shake(cam, f, 0.3)
        yield f


def s10_window_runner(n):
    """window: the creature runs alongside the train, framed by the glass"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=None, clear_glass=True)
    # the passengers used to stand between the lens and the glass, filling the
    # frame; they now stand behind the camera, watching it pass
    pax = sets3.crowd(3, length=12, xr=(1.05, 1.30), yr=(7, 12))
    sitters = sets3.crowd_seated(8)
    setup_fog((0.014, 0.018, 0.024), 1.5, 14.0)
    # Re-conceived (section 59): the window is a 1.07..1.60 m strip and this animal
    # is nearly as wide as it is long, so shooting it *through* the glass cannot
    # work at any scale that clears the sill.  The camera now stands on the track
    # bed beside the train and the animal runs between lens and the lit windows.
    cre = Creature(location=(-3.4, 4.5, -1.0), yaw=0.0, scale=1.0)
    for k in range(10):                        # tunnel lamps streaking past
        sets3.box(f'streak{k}', (-5.6, -6.0 + k * 2.0, 2.3), (0.18, 0.5, 0.1),
                  mat_emit(f'streakm{k}', (0.6, 0.78, 1.0), 2.4))
    rim = creep_rim(cre, power=260, offset=(-2.6, 0.0, 1.9))
    # outside the train is unlit, so a dark animal against dark glass did not read
    # at all; give it a hard side key that rakes across the ribs
    key = sets3.add_area((-1.9, 2.0, 2.6), (math.radians(64), 0.0, math.radians(-52)),
                         130, 2.2, (0.82, 0.88, 1.0))
    cam = camera((-5.4, 7.4, 0.55), lens=38)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 4.5 - 9.0 * u        # runs past the window
        cre.perform(f / FPS * 1.15, "run")
        rim_follow(rim, cre, offset=(-2.6, 0.0, 0.9))
        # key comes from the lens side now that the camera is outside the train
        key.location = (cre.arm.location.x - 1.4, cre.arm.location.y + 1.6, 2.2)
        cam.location = (-5.7, cre.arm.location.y + 4.6, 0.90)
        sets3.look_at(cam, (cre.arm.location.x + 0.8,
                            cre.arm.location.y + 0.2, 1.05))
        sets3.shake(cam, f, 0.3)
        yield f


def s11_blackout(n):
    """lights die, red emergency only"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.05, 0.05, 0.07)))
    pax = sets3.crowd(8, length=14, xr=(-0.9, 0.9), yr=(2, 13))
    sitters = sets3.crowd_seated(7)
    setup_fog((0.010, 0.012, 0.016), 1.2, 12.0)
    red = sets3.add_point((0, 6.0, 2.3), 60, (1.0, 0.12, 0.08), 0.5)
    cam = camera((1.0, -1.0, 1.4), lens=32)
    for f in range(n):
        u = f / (n - 1)
        cut = sets3.ease(min(1.0, u * 1.6))
        for L in [o for o in SC.objects if o.type == 'LIGHT' and o.name.startswith("Area")]:
            L.data.energy *= (1.0 - 0.92 * cut)
        red.data.energy = 40 + 160 * cut * (0.7 + 0.3 * math.sin(f * 0.7))
        cam.location = (1.0 - 0.3 * u, -1.0 + 3.2 * u, 1.4)
        sets3.look_at(cam, (0.0, 7.0, 1.2))
        sets3.shake(cam, f, 0.4)
        yield f


def s12_window_strike(n):
    """the creature slams the glass from outside"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=None, clear_glass=True)
    pax = sets3.crowd(4, length=12, xr=(0.3, 0.9), yr=(3, 10))
    sitters = sets3.crowd_seated(9)
    setup_fog((0.012, 0.016, 0.022), 1.5, 14.0)
    # measured window opening z 1.07..1.60 with the track bed ~1 m below the
    # carriage floor: at scale 1.0 the animal's back topped out at 0.9 m and was
    # entirely under the sill.  1.3 puts it at 1.5 m, inside the glass.
    cre = Creature(location=(-3.6, 5.0, -1.0), yaw=math.pi * 1.5, scale=1.3)
    rim = creep_rim(cre, power=1400, offset=(1.4, 0.4, 1.0))
    flash = sets3.add_point((-2.0, 5.0, 1.6), 0, (0.7, 0.85, 1.0), 0.6)
    cam = camera((0.95, 2.0, 1.4), lens=38)
    for f in range(n):
        u = f / (n - 1)
        hit = sets3.ease(max(0.0, min(1.0, (u - 0.35) / 0.2)))
        cre.perform(f / FPS * 1.0, "lunge", reach=hit)
        cre.arm.location.x = -3.4 + 0.5 * hit
        rim_follow(rim, cre, offset=(1.4, 0.4, 0.2))
        flash.data.energy = 900 * max(0.0, 1.0 - abs(u - 0.46) * 12)
        cam.location = (0.95 - 0.2 * u, 2.0 + 1.0 * u, 1.4)
        sets3.look_at(cam, (-1.6, cre.arm.location.y + 0.3, 1.30))
        sets3.shake(cam, f, 2.2 * max(0.0, 1.0 - abs(u - 0.46) * 8))
        yield f


def s13_panic(n):
    """handheld panic in the aisle"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.06, 0.08, 0.11)))
    pax = sets3.crowd(12, length=16, xr=(-1.0, 1.0), yr=(2, 15))
    sitters = sets3.crowd_seated(7)
    polish.tame_emissives(limit=1.0, fixture_scale=0.9)
    polish.fill_character(pax, energy=18)
    setup_fog((0.014, 0.018, 0.024), 1.5, 16.0)
    cam = camera((0.2, 0.5, 1.55), lens=27)
    for f in range(n):
        u = f / (n - 1)
        for i, ob in enumerate(pax):
            ob.location.y += 0.030 * (1.0 if i % 3 else -0.6)
            ob.rotation_euler.z += 0.02 * math.sin(f * 0.4 + i)
        polish.react(pax, (0.0, 15.5, 1.0), max(0.0, u * 1.4 - 0.1),
                     strength=1.0, seed=17)
        cam.location = (0.2 + 0.25 * math.sin(f * 0.31), 0.5 + 3.0 * u, 1.55 + 0.08 * math.sin(f * 0.47))
        sets3.look_at(cam, (0.0, 9.0, 1.2 + 0.2 * math.sin(f * 0.23)))
        # a few degrees of roll: panic reads as a tilted frame, not a level one
        cam.rotation_euler.rotate_axis("Z", math.radians(4.5 + 1.5 * math.sin(f * 0.21)))
        sets3.shake(cam, f, 1.1)
        yield f


def s14_door_tear(n):
    """the end door buckles and the creature comes through"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.05, 0.06, 0.08)))
    pax = sets3.crowd(6, length=14, xr=(-0.8, 0.8), yr=(3, 12))
    sitters = sets3.crowd_seated(7)
    setup_fog((0.012, 0.016, 0.022), 1.2, 12.0)
    # 3.6x puts a 3.2 x 1.9 m animal inside a 2.9 m wide cabin, where it read as a
    # ribbon draped over the seats.  0.6 x 3.6 = 2.2x, a 1.9 x 1.2 m animal that
    # actually fits the carriage.
    cre = Creature(location=(0.0, -3.6, 0.0), yaw=0.0, scale=0.6)
    rim = creep_rim(cre, power=900, offset=(0.0, 1.4, 2.4))
    cam = camera((0.85, 6.0, 1.5), lens=36)
    for f in range(n):
        u = f / (n - 1)
        enter = sets3.ease(max(0.0, min(1.0, (u - 0.25) / 0.6)))
        cre.arm.location.y = -3.6 + 5.0 * enter
        cre.perform(f / FPS * 0.9, "walk", reach=0.3 * enter)
        rim_follow(rim, cre, offset=(0.0, 1.6, 0.4), target_z=1.6)
        for i, ob in enumerate(pax):
            ob.location.y += 0.02
        cam.location = (0.85 - 0.2 * u, 6.0 + 0.6 * u, 1.5)
        sets3.look_at(cam, (cre.arm.location.x, cre.arm.location.y + 0.4, 0.85))
        sets3.shake(cam, f, 0.6 + 0.6 * enter)
        yield f


def s15_aisle_flight(n):
    """passengers sprint down the aisle, camera running with them"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.05, 0.07, 0.10)))
    pax = sets3.crowd(9, length=16, xr=(-0.9, 0.9), yr=(5, 14))
    sitters = sets3.crowd_seated(7)
    polish.tame_emissives(limit=1.0, fixture_scale=0.9)
    polish.fill_character(pax, energy=16)
    setup_fog((0.014, 0.018, 0.024), 1.2, 14.0)
    cam = camera((0.0, -1.5, 1.5), lens=25)
    for f in range(n):
        u = f / (n - 1)
        for i, ob in enumerate(pax):
            # everyone runs the same way, at slightly different speeds and with
            # a side-to-side lurch: identical velocities read as a conveyor.
            # The camera stays behind the runners: 7 m of forward travel put it
            # inside a passenger's back and the frame went black.
            ob.location.y -= 0.048 * (0.7 + 0.06 * (i % 5))
            ob.location.x += 0.010 * math.sin(f * 0.5 + i)
        cam.location = (0.15 * math.sin(f * 0.4), -1.5 + 2.2 * u, 1.5 + 0.05 * math.sin(f * 0.6))
        sets3.look_at(cam, (0.0, 9.0, 1.15))
        sets3.shake(cam, f, 1.3)
        yield f


def s16_aisle_lunge(n):
    """the creature lunges down the aisle toward the lens"""
    objs = sets3.build_carriage(origin=(0, 0, 0), city_outside=("tunnel", (0.05, 0.06, 0.09)))
    setup_fog((0.012, 0.016, 0.022), 1.2, 12.0)
    # it closes to 2.8 m of the lens, where a 3.2 m animal filled the whole frame;
    # 0.6 x 3.6 = 2.2x is a 1.9 m animal that reads as a body
    cre = Creature(location=(0.0, 12.5, 0.0), yaw=math.pi, scale=0.6)
    rim = creep_rim(cre, power=1300, offset=(0.0, 1.6, 2.2))
    cam = camera((0.0, 3.0, 1.5), lens=34)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 12.5 - 7.5 * sets3.ease(u)
        cre.perform(f / FPS * 1.2, "lunge", reach=0.5 + 0.4 * u)
        rim_follow(rim, cre, offset=(0.0, 1.5, 0.2))
        cam.location = (0.0, 3.0 - 0.8 * u, 1.5 + 0.1 * u)
        sets3.look_at(cam, (0.0, cre.arm.location.y + 0.8, 0.9))
        sets3.shake(cam, f, 1.6)
        yield f


# ===================================================================== ACT 3
def s17_breakout(n):
    """the train bursts out of the tunnel into the burning city"""
    L = sets3.build_city(200.0)
    deck = bpy.data.objects.get("deck")
    if deck:                                  # the deck plate hid the train
        bpy.data.objects.remove(deck, do_unlink=True)
    train = sets3.build_train(x=0.0, city=True)
    base = {o.name: o.location.y for o in train}
    setup_fog((0.013, 0.029, 0.059), 26.0, 150.0, fog_max=0.60)
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    # Restaged as a chase (§137).  The old camera sat 11 m off the train's flank looking along it,
    # so the first frame was a black wall of bodywork and the last was a distant glowing box: the
    # train receded six times faster than the camera followed.  Now the camera runs behind and
    # above the train at a fixed offset, which shows where it is going -- out into the burning
    # city -- instead of the side of it.
    # one dim practical inside the bore: enough for the mouth to read as a tunnel rather than
    # as a hole cut out of the world, not enough to light the train
    sets3.add_point((0.0, -9.0, 4.2), 90, (0.55, 0.62, 0.78), 0.9)
    # the portal needs an edge or the mouth is only a darker part of a dark frame: a warm
    # practical just outside the lintel lights its inner face and the top of the bore
    sets3.add_point((0.0, -1.6, 7.4), 420, (0.88, 0.70, 0.50), 1.2)
    cam = camera((7.0, 14.0, 8.2), lens=32)
    for f in range(n):
        u = f / (n - 1)
        # starts inside the bore and runs out of it (§142).  The first attempt put the camera
        # 13 m inside the bore behind the train, which is a place with no light in it at all: the
        # frame rendered solid black, the same way s01's did.  The camera stays at the mouth now.
        ty = -14.0 + 50.0 * u
        for ob in train:
            ob.location.y = base[ob.name] + ty
        # The camera has to be *outside* the portal plane (y > -3.3) or the mouth cannot frame
        # anything: from y = -3 the first frame was the train's roof and nothing else.
        # back, up and wider: from the track axis the train fills the opening and the mouth is
        # behind it, so the portal can only read if the lens sees past its jambs
        cam.location = (7.0 - 1.0 * u, 14.0 + 16.0 * u, 8.2 + 0.6 * u)
        sets3.look_at(cam, (0.0, ty + 14.0, 4.6))
        sets3.shake(cam, f, 0.5)
        yield f


def s18_giant(n):
    """city wide: the giant between the towers"""
    L = sets3.build_city()
    setup_fog((0.013, 0.029, 0.059), 28.0, 170.0, fog_max=0.58)
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    cam = camera(lens=45)
    # at 4.2 x 3.6 = 15x it was 8 m tall but 50 m off behind the city blocks, where
    # nothing in frame gave it scale.  It is now nearer the lens and the camera is
    # low, so its height reads against the towers.
    giant = Creature(location=(-9.0, 70.0, 0.0), yaw=math.pi * 0.75, scale=3.0)
    sets3.add_point((-26.0, 98.0, 34.0), 5200, (0.58, 0.74, 1.0), 3.0)
    # the giant stood in the fog unlit and read as a dark hill, so it gets a hard
    # back light that picks out its silhouette against the street haze
    gkey = sets3.add_point((-9.0, 78.0, 12.0), 7000, (0.62, 0.76, 1.0), 4.0)
    sets3.add_area((-4.0, 74.0, 12.0), (0.4, 0.9, -0.2), 1600, 10.0,
                   (0.45, 0.62, 0.95))
    for f in range(n):
        u = f / (n - 1)
        giant.arm.location = (-9.0 + 2.4 * u, 70.0 - 10.0 * u, 0.0)
        giant.perform(f / FPS * 0.45, "walk")
        cam.location = (3.0 - 1.0 * u, 44.0 + 2.0 * u, 2.10)
        sets3.look_at(cam, (giant.arm.location.x + 1.0,
                            giant.arm.location.y - 1.0, 3.2))
        gkey.location = (giant.arm.location.x - 6.0, giant.arm.location.y + 8.0, 10.0)
        sets3.shake(cam, f, 0.25)
        yield f


def s19_facade_watch(n):
    """the creature clings to a facade and watches the train pass"""
    L = sets3.build_city_street(120.0)
    setup_fog((0.012, 0.028, 0.058), 20.0, 105.0, fog_max=0.56)
    # dress the wall the clinger is on: lit shop windows + a cool street fill
    # Each shop window was one emissive card in a dark frame.  At 400 px that is a lit window;
    # at 1080p it is coloured paper, and the probe (§152) showed three tan rectangles on a black
    # wall with the creature crawling over one of them.  Four panes of different brightness and
    # a mullion cross in front of the glass cost a dozen boxes and read as separate rooms.
    _mull = mat_basic("wallmullm", (0.018, 0.018, 0.022), rough=0.85)
    for i, (yy, zz, w, hh, col, pw) in enumerate([
            (35.0, 6.6, 4.2, 2.2, (1.0, 0.62, 0.30), 0.9),
            (40.5, 7.4, 3.0, 2.6, (0.55, 0.72, 1.00), 0.7),
            (45.5, 5.9, 3.6, 1.9, (1.0, 0.55, 0.26), 0.8)]):
        sets3.box(f"wallframe{i}", (12.92, yy, zz), (0.05, w + 0.26, hh + 0.26),
                  mat_basic(f"wallframem{i}", (0.02, 0.02, 0.024), rough=0.8))
        for sx in (-1, 1):
            for sz in (-1, 1):
                sets3.box(f"wallwin{i}_{sx}_{sz}",
                          (12.86, yy + sx * w / 4.0, zz + sz * hh / 4.0),
                          (0.05, w / 2.0 - 0.10, hh / 2.0 - 0.10),
                          mat_emit(f"wallwinm{i}_{sx}_{sz}", col,
                                   pw * (0.55 if sx * sz > 0 else 1.0)))
        sets3.box(f"wallmull{i}_v", (12.80, yy, zz), (0.05, 0.07, hh + 0.10), _mull)
        sets3.box(f"wallmull{i}_h", (12.80, yy, zz), (0.05, w + 0.10, 0.07), _mull)
    sets3.add_area((3.5, 38.0, 9.0), (0.9, 0.0, -0.9), 1200, 6.0, (0.42, 0.58, 0.90))
    cre = Creature(location=(11.5, 40.0, 6.2), yaw=math.pi * 1.5, scale=1.1)
    rim = creep_rim(cre, power=2000, offset=(1.6, 2.0, 1.2), color=(0.60, 0.75, 1.0))
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    cam = camera((2.0, 24.0, 3.0), lens=52)
    for f in range(n):
        u = f / (n - 1)
        cre.perform(f / FPS * 0.4, "stalk", reach=0.15)
        rim_follow(rim, cre, offset=(1.6, 2.0, -5.0), target_z=8.4)
        cam.location = (2.0 - 1.2 * u, 24.0 + 9.0 * u, 3.0 + 2.5 * u)
        sets3.look_at(cam, (12.0, 40.0, 7.6))
        sets3.shake(cam, f, 0.3)
        yield f


def s20_crawler(n):
    """intersection crawler dragging itself through the wreckage"""
    L = sets3.build_city_street(120.0)
    setup_fog((0.012, 0.028, 0.058), 18.0, 95.0, fog_max=0.55)
    cre = Creature(location=(0.0, 62.0, 0.0), yaw=0.0, scale=1.35)
    rim = creep_rim(cre, power=1600, offset=(1.2, 2.6, 1.6), color=(0.60, 0.75, 1.0))
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    cam = camera((3.2, 44.0, 1.5), lens=44)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 62.0 - 8.0 * u
        cre.perform(f / FPS * 0.55, "stalk", reach=0.25)
        rim_follow(rim, cre, offset=(1.2, 2.6, -0.2))
        cam.location = (3.6 - 0.5 * u, 37.0 + 3.0 * u, 2.35)
        sets3.look_at(cam, (0.0, 57.0, 1.35))
        sets3.shake(cam, f, 0.7)
        yield f


def s21_clinger_swipe(n):
    """a clinger swipes at the passing train, camera inside looking out"""
    L = sets3.build_city_street(120.0)
    train = sets3.build_train(x=0.0, city=True)
    base = {o.name: o.location.y for o in train}
    setup_fog((0.012, 0.027, 0.057), 16.0, 88.0, fog_max=0.52)
    cre = Creature(location=(6.4, 34.0, 0.4), yaw=math.pi * 1.5, scale=1.0)
    rim = creep_rim(cre, power=1500, offset=(-1.6, 1.6, 1.0), color=(0.60, 0.75, 1.0))
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    cam = camera((2.1, 22.0, 2.35), lens=40)
    for f in range(n):
        u = f / (n - 1)
        for ob in train:
            ob.location.y = base[ob.name] + 12.0 + 22.0 * u
        swipe = sets3.ease(max(0.0, min(1.0, (u - 0.4) / 0.25)))
        cre.perform(f / FPS * 0.8, "lunge", reach=swipe)
        rim_follow(rim, cre, offset=(-1.4, 1.6, -0.6), target_z=2.8)
        cam.location = (2.1 - 0.2 * u, 22.0 + 2.0 * u, 2.35)
        sets3.look_at(cam, (5.6, 33.0, 2.7))
        sets3.shake(cam, f, 0.8)
        yield f


def s22_roof(n):
    """creature on the carriage roof: low angle from the burning street"""
    L = sets3.build_city_street(120.0)
    train = sets3.build_train(x=0.0, city=True, length=22.0)
    for ob in train:
        ob.location.y = 40.0
    dk = mat_basic("trainbody_dark", (0.085, 0.090, 0.098), rough=0.45, metal=0.55)
    for ob in train:
        if ob.name.startswith("train_body"):
            ob.data.materials.clear()
            ob.data.materials.append(dk)
    sets3.add_area((7.0, 34.0, 5.0), (-1.2, -0.3, 0.3), 900, 4.0, (0.60, 0.74, 1.0))
    setup_fog((0.011, 0.026, 0.056), 12.0, 68.0, fog_max=0.50)
    cre = Creature(location=(0.0, 46.0, 3.45), yaw=0.0, scale=1.0)
    rim = creep_rim(cre, power=1800, offset=(0.0, 2.4, 1.0), color=(0.60, 0.75, 1.0))
    polish.tame_emissives(limit=1.0, fixture_scale=0.85)
    cam = camera((6.2, 30.0, 1.6), lens=34)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 46.0 - 7.0 * u
        cre.perform(f / FPS * 0.65, "stalk", reach=0.2)
        rim_follow(rim, cre, offset=(0.0, 2.2, -1.6), target_z=4.2)
        # it closed to 3.5 m of a 3.2 m animal and cropped at the top edge
        cam.location = (7.4 - 1.2 * u, 26.0 + 5.0 * u, 2.6 + 2.6 * u)
        sets3.look_at(cam, (0.0, cre.arm.location.y + 0.6, 4.9))
        sets3.shake(cam, f, 0.45)
        yield f


# ===================================================================== ACT 4
def s23_second_station(n):
    """doors open onto an empty, dead platform"""
    L, lights = sets3.build_station(62.0)
    for i, L2 in enumerate(lights):
        if i % 3:
            L2.data.energy = 0.0
    setup_fog((0.020, 0.024, 0.030), 3.0, 30.0, fog_max=0.95)
    train = sets3.build_train(x=-5.2, city=False)
    for ob in train:
        ob.location.y = 18.0
    cam = camera((2.6, 4.0, 1.85), lens=36)
    for f in range(n):
        u = f / (n - 1)
        cam.location = (2.6 - 0.7 * u, 4.0 + 3.4 * u, 1.85)
        sets3.look_at(cam, (-1.5, 22.0, 1.7))
        sets3.shake(cam, f, 0.12)
        yield f


def s24_close(n):
    """final: the creature fills the frame, tentacles, then black"""
    L, pts = sets3.build_tunnel(40.0)
    hz = bpy.data.objects.get("haze")
    if hz:
        for m in hz.data.materials:
            if m.use_nodes:
                for nd in m.node_tree.nodes:
                    if nd.type == 'PRINCIPLED_VOLUME':
                        nd.inputs["Density"].default_value = 0.009
    setup_fog((0.010, 0.012, 0.016), 2.0, 14.0)
    cre = Creature(location=(0.0, 10.0, 0.0), yaw=math.pi * 1.12, scale=1.0)
    key = sets3.add_point((1.3, 8.3, 3.7), 520, (0.72, 0.84, 1.0), 0.30)
    cam = camera((0.55, 0.6, 2.10), lens=42)
    for f in range(n):
        u = f / (n - 1)
        cre.arm.location.y = 10.0 - 1.2 * sets3.ease(u)
        cre.perform(f / FPS * 0.55, "stalk", reach=0.30 * sets3.ease(max(0.0, u - 0.6) * 2.5))
        key.data.energy = 900 * (0.55 if (f % 17 in (0, 1)) else 1.0)
        # aimed at 2.9 m, above a back that tops out at 1.9 m, so the animal sat
        # half out of the bottom of the frame
        cam.location = (0.55, 0.6 + 1.35 * u, 2.10)
        sets3.look_at(cam, (0.0, 9.2, 1.05))
        sets3.shake(cam, f, 0.1)
        yield f


# ================================================================== registry

def s25_closeup(n):
    """A two-shot at 1.9 m: the MakeHuman figure and a Rocketbox passenger.

    Sections 108-116 built face detail that s02's framing cannot show -- the head there is
    60x52 px, so an eye is about 3 px.  At 1.9 m with an 85 mm lens the head is ~220 px and
    the eyes are ~12 px: this is the shot the face work was for.  Same location and light rig
    as s02, so the only thing that changes is the distance.
    """
    import avatars
    L, lights = sets3.build_station()
    ch_mh = avatars.spawn_makehuman(location=(0.86, 11.05, 0.0), yaw=0.30)
    ch_rb = avatars.spawn("Business_Male_01", location=(0.28, 11.42, 0.0), yaw=0.62)
    chars = [ch_mh, ch_rb]
    pax = avatars.roots(chars)
    polish.tame_emissives(limit=float(os.environ.get("LMM_EMIS_LIMIT", "1.05")),
                          fixture_scale=float(os.environ.get("LMM_FIXTURE_SCALE", "0.94")))
    polish.fill_character([ch_rb], energy=30,
                          location=(1.5, 10.0, 1.9), size=1.4)
    polish.fill_character([ch_mh], energy=10,
                          location=(1.6, 10.2, 2.05), size=0.9)
    setup_fog((0.030, 0.043, 0.058), 3.0, 30.0)
    cam = camera(lens=85)
    for f in range(n):
        u = f / (n - 1)
        # slow arc that keeps both heads in frame and lets the parallax separate them
        cam.location = (0.78 - 0.24 * u, 9.30 - 0.18 * u, 1.50 + 0.05 * u)
        sets3.look_at(cam, (0.62 - 0.10 * u, 11.2, 1.50))
        sets3.shake(cam, f, 0.06)
        yield f


SHOTS = [
    ("s01", s01_platform_wide, 108),
    ("s02", s02_platform_detail, 84),
    ("s03", s03_waiting, 120),
    ("s04", s04_arrival, 132),
    ("s05", s05_claws, 84),
    ("s06", s06_boarding, 108),
    ("s07", s07_lookback, 96),
    ("s08", s08_emergence, 132),
    ("s09", s09_carriage, 108),
    ("s10", s10_window_runner, 132),
    ("s11", s11_blackout, 96),
    ("s12", s12_window_strike, 120),
    ("s13", s13_panic, 108),
    ("s14", s14_door_tear, 132),
    ("s15", s15_aisle_flight, 96),
    ("s16", s16_aisle_lunge, 120),
    ("s17", s17_breakout, 132),
    ("s18", s18_giant, 144),
    ("s19", s19_facade_watch, 120),
    ("s20", s20_crawler, 96),
    ("s21", s21_clinger_swipe, 120),
    ("s22", s22_roof, 132),
    ("s23", s23_second_station, 120),
    ("s24", s24_close, 168),
    ("s25", s25_closeup, 96),
]
BY_ID = {sid: (fn, n) for sid, fn, n in SHOTS}
TOTAL = sum(n for _, _, n in SHOTS)

meta = os.path.join(ROOT, "3d/build4")
os.makedirs(meta, exist_ok=True)
json.dump([{"id": s, "frames": n, "seconds": round(n / FPS, 2)} for s, _, n in SHOTS]
          + [{"total_frames": TOTAL, "total_seconds": round(TOTAL / FPS, 2)}],
          open(os.path.join(meta, "shots.json"), "w"), indent=1)



# ---------------------------------------------------------------- the reel's exposure curve
# Measured, not authored.  Two corrections live here, both forced by measurement:
#
#  1. the STATISTIC.  The first pass graded against frame 1 of each pair; s09 shipped at "22.0"
#     when its own frame 0 was 63.1, so the EV it received pushed frame 0 to 118.  The statistic
#     is now the mean of both frames of a shot, and it is the same statistic the targets use.
#  2. the SLOPE.  `view_settings.exposure` is not linear in mean pixel value: AgX answers ~1.8x
#     mean counts per EV, not 2x, and near the toe it answers half that.  Each shot's EV is
#     therefore solved from each shot's own measured pair (0 EV -> previous EV), in
#     mean = base * 2**(k*E).  k is not one number either: the render measured 0.50-0.53 in
#     the shoulder (s04, s05, s13-s15, s19, s23 all sit there) and 0.87-0.90 in the toe
#     (s01, s02, s17).  Solving with a single k=0.85 left every bright shot 14-26 % high.
#
# Targets (3d/grade_targets.py) are a power law through the measured blocking means,
# t = 65 * (base / 123.8) ** 0.2365: the film keeps its own shape, top and bottom come in from
# 5.2x to 1.48x, and the worst cut in shot order is 1.33x.  Checked by 3d/grade_check.py.
# Set LMM_EXPOSURE=0 to see the reel without it.
EXPOSURE = {
    "s01": +0.41,
    "s02": +0.50,
    "s03": +0.12,
    "s04": -1.80,
    "s05": -1.77,
    "s06": +0.45,
    "s07": +0.43,
    "s08": +0.39,
    "s09": +0.54,
    "s10": +1.37,
    "s11": -0.30,
    "s12": -0.27,
    "s13": -0.90,
    "s14": -1.11,
    "s15": -1.33,
    "s16": -0.41,
    "s17": +0.90,
    "s18": +0.08,
    "s19": -1.30,
    "s20": -0.32,
    "s21": -0.66,
    "s22": -0.18,
    "s23": -1.19,
    "s24": +0.61,
    "s25": +0.45,
}

HERO = os.environ.get("LMM_HERO") == "1"
RESUME = os.environ.get("LMM_RESUME") == "1"

# --------------------------------------------------------------- progress
# A 1080p frame is minutes of work with no output at all: Cycles writes nothing until the
# PNG lands, so a frame that hangs and a frame that is merely slow are indistinguishable
# from outside the process -- which is exactly how s01 frame 0020 sat on both cores for
# 2 h 56 m before anyone could say which it was (§158).  Blender does hand out its stage
# string through `render_stats` ("Updating Objects", "Synchronizing object | X",
# "Sample 12/16"), so every change of stage is written to a small JSON file with a
# timestamp.  A watchdog reads that file; a human reads the last stage to see what the
# frame was doing when it stopped moving.
PROGRESS = os.environ.get("LMM_PROGRESS") or os.path.join(OUTDIR, "progress.json")
_STATE = {"shot": SHOT, "frame": -1, "of": -1, "stage": "starting",
          "ts": time.time(), "started": time.time(), "elapsed": 0.0,
          "pid": os.getpid(), "res": "%dx%d" % RES, "samples": SAMPLES}


def _write_progress(**kw):
    _STATE.update(kw)
    try:
        tmp = PROGRESS + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(_STATE, fh)
        os.replace(tmp, PROGRESS)      # atomic: the watchdog never reads half a file
    except Exception:
        pass


def _on_stats(*a):
    try:
        stage = str(a[0]).strip()
        if stage and stage != _STATE.get("stage"):
            _write_progress(stage=stage, ts=time.time())
    except Exception:
        pass


try:
    bpy.app.handlers.render_stats.append(_on_stats)
except Exception as exc:
    print("[progress] render_stats handler unavailable (%s)" % exc, flush=True)

# The scene build is minutes of silence *before* the first render stage exists.  Say so at
# import, or a watchdog reading the file left by the previous frame would see a timestamp
# hours old and kill a perfectly healthy build.
_write_progress(stage="building scene", ts=time.time(), started=time.time(), frame=-1)


MAXR = int(os.environ.get("LMM_MAX_RENDERED", "0"))


def run(sid):
    fn, nominal = BY_ID[sid]
    n = FORCE if FORCE else max(2, int(nominal * SCALE))
    if TEST:
        n = 2
    t0 = time.time()
    only = os.environ.get("LMM_ONLY_FRAME", "")
    _done = 0
    for i, f in enumerate(fn(n)):
        SC.frame_set(f)
        if os.environ.get("LMM_PAX_MOTION", "on") != "off":
            try:
                import avatars
                avatars.tick(f / FPS)
            except Exception as exc:          # motion must never kill a shot
                print("[pax] idle skipped (%s)" % exc)
        if os.environ.get("LMM_EXPOSURE", "1") == "1":
            SC.view_settings.exposure = EXPOSURE.get(sid, 0.0)
        SC.render.filepath = os.path.join(OUTDIR, f"{sid}_{f:04d}.png")
        if HERO and i == 0:
            continue                      # hero mode: one frame per shot
        if only and str(f) != only:
            continue
        if RESUME and os.path.exists(SC.render.filepath):
            print(f"FRAME {f+1}/{n} skipped (exists)", flush=True)
            continue
        _write_progress(shot=sid, frame=f, of=n, stage="frame start",
                        ts=time.time(), started=time.time(), elapsed=0.0,
                        file=SC.render.filepath)
        print(f"FRAME_START {sid} {f} {f+1}/{n} {time.strftime('%H:%M:%S', time.gmtime())}",
              flush=True)
        tf = time.time()
        bpy.ops.render.render(write_still=True)
        _write_progress(shot=sid, frame=f, of=n, stage="frame done",
                        ts=time.time(), elapsed=time.time() - tf)
        print(f"FRAME {f+1}/{n} {(time.time()-t0)/(i+1):.1f}s/f  frame={time.time()-tf:.1f}s",
              flush=True)
        _done += 1
        if MAXR and _done >= MAXR:
            print("CHUNK DONE %s %d frames -- exiting for a fresh process" % (sid, _done),
                  flush=True)
            _write_progress(stage="chunk done", ts=time.time(), elapsed=time.time() - t0)
            return
    _write_progress(shot=sid, frame=-1, of=n, stage="shot done", ts=time.time(),
                    elapsed=time.time() - t0)
    print("SHOT DONE", sid, round(time.time() - t0, 1), flush=True)


# Importing this module must not render anything: `3d/set_sweep.py --set=shots` imports it to drive
# a shot's own setup -- and therefore its own lights and dressing -- for an HD probe, and that only
# works if this dispatch is behind __main__.
if __name__ == "__main__":
    # `--nominal` prints how many frames this shot has, without building the scene, so the
    # shell can tell a complete shot from a half-rendered one before deciding to skip it.
    if "--nominal" in ARGS:
        fn, nominal = BY_ID[SHOT]
        n = FORCE if FORCE else max(2, int(nominal * SCALE))
        if TEST:
            n = 2
        print(n)
        raise SystemExit(0)
    if SHOT == "all":
        for sid, _, _ in SHOTS:
            print("=== starting", sid, flush=True)
            os.system(f'python3 "{os.path.abspath(__file__)}" -- {sid}')
            print("=== done", sid, flush=True)
    elif SHOT in BY_ID:
        run(SHOT)
    else:
        raise SystemExit(f"unknown shot {SHOT}; known: all, {', '.join(BY_ID)}")
