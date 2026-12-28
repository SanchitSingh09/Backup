# PRIMARY CREATURE — installed asset

## Source
`tripo_pbr_model_220f2591-d2c0-410d-b341-0493c9ed800a_meshopt.glb`
- Downloaded from https://github.com/SanchitSingh09/Model (public repo, branch `main`)
- Size 48.7 MB, **meshopt-compressed** (`EXT_meshopt_compression`)
- 4,999,850 tris, one mesh, one PBR material
- **Kept untouched** — this is the reference copy of the original asset

## Codec note
The `bpy` Blender module ships *without* `libbf_intern_meshopt_bridge.so`, so the
original file cannot be imported directly. It was decoded with `gltf-transform`
(Node 20) to a 149 MB uncompressed GLB, which exceeds this sandbox's RAM during
import — hence the working derivatives below.

## Working derivatives

| File | Tris | State |
|---|---|---|
| `tripo_pbr_model_..._meshopt.glb` | 5.0 M | **original, untouched** |
| `creature_tripo_lite.glb` | 120 k | decimated mesh, no rig |
| `creature_rigged.glb` / `.blend` | 120 k | **first rig attempt — defective, superseded** |
| `creature_rigged_v2.glb` / `.blend` | 120 k | **current production asset, 66 bones** |

## Why v2 exists
The first rig (`3d/rig_tripo.py`) produced degenerate limb chains:

```
arm_L_1..4 : 0.04 m long, bunched at (1.54, 0.65, 1.0)
tent_1_*   : duplicate of tent_2_*
```

so the arms and back tentacles carried no usable bones and the sculpt could be
translated but never posed.

`3d/rig_creature_v2.py` rebuilds the skeleton **from the geometry**, leaving the
mesh, UVs, materials and textures completely untouched:

1. weld coincident verts (the export is an unwelded triangle soup:
   72 135 verts / mean edge degree 5.3 / several shells)
2. normalise — 3.5 m tall, base on z = 0, torso centred on the origin
3. geodesic field (Dijkstra over the mesh graph) from a torso root vertex
4. each limb centre-line = the real shortest surface path root → landmark
   (tail fin, three clawed hands, eight back tentacles/strands), re-centred on
   the local medial axis and arc-length resampled
5. body = 6-bone tail chain up to the torso, 3 torso bones, neck + skull
6. skinning = geodesic Voronoi candidate sets + distance-to-segment falloff,
   capped at 4 influences, smoothed 5× across the mesh graph

Result: **66 bones**, weights normalised (`min sum 1.0`, max 4 influences),
`creature_rigged_v2.glb` 6.8 MB with the original three 1024² maps
(`Color`, `ORM`, `NormalGL`) packed inside.

## Animation
`3d/creature_perf.py` drives the rig procedurally (idle / stalk / walk / run /
lunge / rear / strike). Only bone rotations change — the anatomy is never
re-sculpted.

## Asset verification renders (this directory)
| File | Content |
|---|---|
| `v2_rest.png`, `v2_pose_walk.png`, `v2_pose_extreme.png` | rig validation, Cycles |
| `01_turntable_360.mp4` | full 360° turntable, 48 f @ 24 fps |
| `02_stalk.mp4`, `03_walk.mp4`, `04_lunge.mp4` | movement tests |
| `CREATURE_ASSET_PREVIEW.mp4` | all four clips in sequence |
| `TURNTABLE_CONTACT_SHEET.png` | 8-angle sheet vs. the supplied concept |
| `rig_v2_bones.json` | the generated skeleton, head/tail per bone |

## Regenerate
```bash
bash 3d/env/setup_env.sh                 # bpy + stub X11/GL libs
eval "$(bash 3d/env/env.sh)"
python3 3d/rig_creature_v2.py -- rig      # skeleton + weights + export
python3 3d/rig_validate.py                # rest / walk / extreme pose stills
python3 3d/creature_anim.py -- turntable  # ... stalk | walk | lunge | contact
python3 3d/assemble_asset_v2.py           # clips + contact sheet
```
