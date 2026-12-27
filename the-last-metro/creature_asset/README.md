# PRIMARY CREATURE — installed asset

## Source
`tripo_pbr_model_220f2591-d2c0-410d-b341-0493c9ed800a_meshopt.glb`
- Downloaded from https://github.com/SanchitSingh09/Model (public repo, branch `main`)
- Size 48.7 MB
- **meshopt-compressed** (EXT_meshopt_compression)

## Codec note
The `bpy` Blender module in this environment ships *without*
`libbf_intern_meshopt_bridge.so`, so this file cannot be imported directly.
It was decoded with `gltf-transform` (Node 20), giving a 149 MB uncompressed
GLB. That file exceeds this sandbox's 1 GB RAM during import, so three working
derivatives were produced.

## Files
| File | Tris | Use |
|---|---|---|
| `tripo_pbr_model_..._meshopt.glb` | 4,999,850 | **Original, untouched, as supplied** |
| `creature_tripo_lite.glb` | ~120,000 | Working asset used for rendering here |

## Material / textures
Single PBR material, 1024x1024 each:
- `Color` (sRGB)
- `ORM` — R=occlusion, G=roughness, B=metallic
- `NormalGL`

## Important: no rig, no animation
The supplied GLB contains **0 skins, 0 armatures, 0 animations** — it is a
static sculpt (one mesh, one material, POSITION/NORMAL/TANGENT/TEXCOORD_0).
It can be moved/rotated as a whole object but its limbs, tail and tentacles
cannot be posed or animated without first building a skeleton.

## Verified renders
`tripo_front.png`, `tripo_three_quarter.png`, `tripo_side.png`
Rendered in Cycles, scaled to 3.5 m tall, camera-parented 4-point lighting.
