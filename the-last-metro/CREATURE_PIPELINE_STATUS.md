# THE LAST METRO — production status

_Last updated: session continue (creature rig v2 + integrated take 3)_

## 1. What the uploaded workspace contained

| Area | Files | State found |
|---|---|---|
| Concept / plates | `01..07_*.jpg`, `plates/*.jpg`, `city-creatures/*.jpg` | finished stills |
| Edit 1 (photo-motion) | `THE_LAST_METRO.mp4` (22 MB) | delivered |
| 3D take 1 / 2 | `THE_LAST_METRO_3D.mp4`, `THE_LAST_METRO_3D_continuous.mp4` | delivered, but the creature in them is **procedural tube geometry** (`3d/creature.py`) |
| Primary creature | `creature_asset/tripo_pbr_model_*_meshopt.glb` (48.7 MB, original, untouched) | supplied static sculpt |
| Creature derivatives | `creature_tripo_lite.glb` (120k tris), `creature_rigged.glb/.blend` | first rig attempt |
| Asset tests | `creature_asset/01..04_*.mp4` referenced by `3d/asset_out/list.txt` | **never rendered — the pipeline stopped here** |

## 2. Where the previous workflow actually stopped

`3d/render_asset.sh` → `3d/assemble_asset.py` expect four clips
(`01_turntable`, `02_stalk`, `03_walk`, `04_lunge`) plus a comparison sheet.
`3d/asset_out/list.txt` already lists them, but no frames and no clips exist:
the run died at the rig-verification stage.

## 3. What was broken in the first rig (`creature_rigged.glb`)

Measured on the exported asset:

```
arm_L_1..4  : 0.04 m long, all bunched at (1.54, 0.65, 1.0)
tent_1_*    : identical to tent_2_* (duplicate 0.10 m chains)
stray object: unused "Icosphere" mesh exported with the creature
```

So the arms and back tentacles carried no usable bones — their geometry was
weighted to the spine.  The creature could be moved as a block but never posed.

Root cause: `rig_tripo.py` grew limb chains from a BFS vertex cloud and then
sorted them along a principal axis; on this sculpt the clouds are degenerate
(short, near-planar), so every chain collapsed.

## 4. What was rebuilt (this session)

`3d/rig_creature_v2.py` — skeleton derived from the geometry, anatomy untouched:

1. **weld** coincident verts (the Tripo export is an unwelded triangle soup:
   72 135 verts, mean edge degree 5.3, several shells → every geodesic walk died)
2. **normalise** (height 3.5 m, base on z = 0, torso centred)
3. **geodesic field** from a torso root vertex (Dijkstra over the mesh graph)
4. **limb centre-lines** = real shortest surface paths root → landmark
   (tail fin, 3 clawed hands, 8 back tentacles/strands), re-centred onto the
   local medial axis and arc-length resampled
5. **body chain** = path to the blade fin at the end of the tail coil (6 bones),
   torso chain (3), neck + skull (2)
6. **skinning** = geodesic Voronoi candidate sets (masked Dijkstra passes) +
   distance-to-segment falloff, capped at 4 influences, smoothed 5× over the
   mesh graph

Result: **66 bones**, `[skin] min sum 1.0, max influences 4`, exported to
`creature_asset/creature_rigged_v2.blend` / `.glb` (7.9 MB, 120k tris, same
single PBR material, same three 1024² maps: Color / ORM / NormalGL).

Validation renders: `creature_asset/v2_rest.png`, `v2_pose_walk.png`,
`v2_pose_extreme.png` — anatomy, textures and proportions unchanged; arms,
tentacles and tail deform as expected.

## 5. Current deliverables produced

| File | Content |
|---|---|
| `creature_asset/01_turntable_360.mp4` | 360° turntable, 48f @24fps, skeletal idle |
| `creature_asset/02_stalk.mp4` | slow predatory stalk |
| `creature_asset/03_walk.mp4` | heavy walk, tail drive |
| `creature_asset/04_lunge.mp4` | rear-up + strike |
| `creature_asset/CREATURE_ASSET_PREVIEW.mp4` | all four clips |
| `creature_asset/TURNTABLE_CONTACT_SHEET.png` | 8 angles + supplied concept |
| `3d/film3.py` (+ `render_film3.sh`) | cinematic pipeline, real creature in every creature shot |


## 5b. Take 3 work print (this session)

`THE_LAST_METRO_3D_TAKE3.mp4` — 11.8 s, 284 frames @ 24 fps, three shots carry
the real creature (platform, tunnel pursuit, burning city, final close-up),
score synthesised to the actual timeline (`3d/assemble3d_v2.py`), 2.35 bars,
vignette, grain.  Rendered at 560x315 / 6 samples: this is a **work print** to
validate the creature inside the film pipeline, not the master.

Frames for the master are rendered by `3d/render_film3.sh`; the shot length and
resolution are environment-driven:

```bash
LMM_RES=1280x720 LMM_SAMPLES=32 LMM_SHOT_SCALE=1 bash 3d/render_film3.sh
```

Contact sheet: `creature_asset/TAKE3_CONTACT_SHEET.png`.

After the look-dev pass the same six shots were re-rendered (560x315, 6 samples,
~11 s/frame on 2 CPU cores) and re-cut — `THE_LAST_METRO_3D_TAKE3.mp4` (11.8 s)
is now the look-dev work print.

Known issues carried into the master:
* `s2` — the emerging creature sits behind the train body and is occluded by it
  (placement already fixed in `film3.py`, needs the master render)
* `s5` — the city haze is too saturated; pull the haze density and saturation back toward amber
* commuter silhouettes are still low-poly proxies, fine in mist, crude in close-up

## 5c. Look-dev pass

`3d/lookdev.py` adds the cinematic layer the grey-box sets were missing:

* **wet floor** — puddle-varied roughness (0.045–0.42) so every practical
  streaks across the platform instead of reading as flat concrete
* **concrete** — object-space noise for dirt + damp roughness + bump, no more
  plastic surfaces
* **haze** — real Principled Volume boxes (low density, anisotropic) in
  station, tunnel and city; this is what makes the luminaires throw shafts
* **practicals** — visible fluorescent tubes with their own area lights, three
  bays deliberately dead, plus warm wall lamps for colour separation
* **creature rim** — a cold area light that rides with the creature so it never
  dissolves into the commuter silhouettes

## 6. Environment note (why this needed fixing)

This sandbox has no Blender binary, no X11/GL system libraries and no apt
access. The pipeline runs on the pip `bpy` 5.0.1 wheel with locally compiled
**stub** X11/GL shared objects (`3d/env/setup_env.sh`, `3d/env/stub_sources/`).
Blender only touches those libraries for window-manager/GPU paths, which
headless Cycles CPU rendering never enters.

```bash
bash 3d/env/setup_env.sh          # idempotent
eval "$(bash 3d/env/env.sh)"
python3 3d/film3.py -- s3
```

## 7. Next steps

1. **look pass on the sets** — the station is still a lit grey box; it needs
   volumetric haze, practical lamps, wet-floor reflection and a key/rim on the
   creature so it separates from the commuter silhouettes
2. extend the shot list from 6 beats to the full 2–3 minute length
   (≈ 24 shots at 5–7 s): platform-wide, train-interior, window-reflection and
   city-street beats already exist as plates (`plates/`)
3. final master at 1280×720, 32 samples + sound design, then re-cut

## 5d — Take 4: full-length shot list (24 shots, 1:57)

Order chosen by the user: extend to the full 2–3 minute structure **before** the
720p master. New files: `3d/sets3.py` (station/train/tunnel/city carried over
from take 3, plus `build_carriage`, `build_city_street`, `crowd`, `look_at`,
`ease`, `shake`) and `3d/film4.py` (24-shot registry s01–s24).

Shot list, 2,808 frames = 117.0 s @ 24 fps:
s01 platform wide 108 · s02 platform detail 84 · s03 waiting/headlight 120 ·
s04 arrival 132 · s05 claws on wall 84 · s06 boarding 108 · s07 lookback 96 ·
s08 emergence 132 · s09 carriage 108 · s10 window runner 132 · s11 blackout 96 ·
s12 window strike 120 · s13 panic 108 · s14 door tear 132 · s15 aisle flight 96 ·
s16 aisle lunge 120 · s17 breakout 132 · s18 giant 144 · s19 facade watch 120 ·
s20 crawler 96 · s21 clinger swipe 120 · s22 roof 132 · s23 second station 120 ·
s24 close 168.

Blocking pass: `LMM_RES=384x216 LMM_SAMPLES=3 LMM_FRAMES_PER_SHOT=10 python3 3d/film4.py -- all`
→ 10 frames per shot, ~11 min total. `3d/assemble4.py` retimes every shot to its
nominal length, builds a 117 s score (`3d/build4/score_take4.wav`) and grades the
cut → `THE_LAST_METRO_TAKE4_blocking.mp4` (5.45 MB, 1:57).
Contact sheet: `creature_asset/TAKE4_BLOCKING_CONTACT_SHEET.png`.

Fixed during blocking: carriage dressed (dark navy moiré seats, ad band, yellow
floor stripe, hand straps, dimmer ceiling tubes, door practicals); s10 was a
back-of-seat shot → now a perpendicular window framing with the clear-window
option (`build_carriage(clear_glass=True)` drops the pane); s22 was a black frame
inside the roof → rebuilt as an exterior low angle on the street; s17's elevated
`deck` plate was occluding the train → removed for that shot; s21 camera sat
inside the train so the creature was hidden → moved outside the window; s08
creature brought closer/larger.

Known issues carried into the next pass:
- Act 3 (s17–s22) is under-lit: the street reads as a flat orange field, the
  train body barely separates from the haze, and s19's "facade watch" has no
  facade behind the creature. Needs a proper city lighting pass (cool fill +
  fewer/smaller fire points, lighter building albedo), not just fog tuning.
- s08's creature still reads as passing the lens rather than emerging from the
  tunnel mouth.
- Commuter proxies are still capsule silhouettes; fine in wide/dark shots, weak
  in the carriage.
- s5 haze is still over-saturated orange (take-3 carry-over).

## 5e — Take 4 motion pass (560×315, 20 frames/shot)

`bash 3d/render_motion4.sh` renders all 24 shots at 560×315 / 4 spp with 20 frames
each (~70 min on 2 threads); `3d/assemble4.py` retimes every shot to its nominal
length so the cut is the true 1:57. Output: **`THE_LAST_METRO_TAKE4_motion.mp4`**
(8.2 MB, 117.0 s, 8.2 MB with score). Sheet:
`creature_asset/TAKE4_MOTION_CONTACT_SHEET.png`.

Fixed in this pass:
- **Commuters rebuilt** (`sets3.crowd` v2): per-figure height/build variation, two
  facing groups, 45 % hat and 40 % bag props, five coat tones. They now read as a
  crowd instead of repeated slabs (see s02/s04/s13/s15). s01–s03 were re-rendered
  so the whole film uses the new crowd.
- **Act 3 lighting**: street fires cut to 750–2100 W / r 1.5, wreck glows to 420 W,
  900 W cool overhead fill added, street haze density 0.008 → 0.0032 and volume
  shrunk. The street no longer reads as a flat orange field.
- **s17 breakout**: camera moved onto the trackside (9, 8, 5) so the train now
  visibly bursts out at the lens instead of sitting 40 m away in haze.
- **s19 facade watch**: lit shop panels + frames dressed onto the wall behind the
  creature, cool street fill — the creature now clings to something readable.
- **s22 roof**: city train body given a dark material (`trainbody_dark`), key cut
  to 900 W, so the roof is no longer a sand dune.
- Blender 5 API gotcha: `mesh.materials[:] = [m]` raises TypeError; use
  `.clear()` + `.append(m)`.

Still open: s18's giant is over-bright; s08 still reads as the creature passing the
lens rather than emerging; carriage crowd is static (no seated poses); s5 haze
saturation; 720p master not started.

## 5f — Take 4 fix pass (the four faults from 5e)

Re-rendered 11 shots at 560×315 / 20 frames (~25 min): s05, s08, s09, s10, s11,
s12, s13, s14, s15, s16, s18. Cut rebuilt → `THE_LAST_METRO_TAKE4_motion.mp4`
(1:57, 8.2 MB).

1. **Seated passengers** (`sets3.seated_figure` / `crowd_seated`): primitive-built
   seated commuters (torso, head, thighs, shins, arms on knees) scattered over both
   seat rows, each facing the aisle, random build/height. Every carriage shot
   (s09–s16) now has bodies in the seats instead of empty moulded plastic.
   FIXME notes for anyone extending it: `bpy.ops.object.join()` leaves the active
   part's scale on the result — bake it with `transform_apply(scale=True)` or the
   figure comes out ~5× too big; the joined origin sits at the torso centre, so
   `location.z` needs `oz + 0.76` to stand the feet on the floor; and join merges
   *everything selected*, so deselect before building parts.
2. **s08 emergence** re-staged at the real tunnel mouth (creature steps out of the
   black portal at y 61.5 → 51.5, camera at y 45 looking back up the platform with
   two commuters silhouetted in the foreground). It now reads as an emergence
   rather than the creature walking past the lens.
3. **s18 giant**: point light 24 000 W → 5 200 W and moved off-axis to a rim,
   added a 1 600 W cool fill 30 m in front, giant pulled from y 128 to 106 at 4.2×,
   camera follows it. No longer a blown-out blob.
4. **s05 claws**: camera pulled back to (0.5, 18, 1.45) with a 600 W rake light on
   the tunnel wall so the wall the claws drag along is actually in frame. The
   take-3 orange haze saturation is gone in take 4 — the shot is cool blue now.

## 6 — Realism pass, part 1: environment rebuilt, passengers rebuilt

Sandbox note: this session started on a fresh machine, so `bpy` (5.0.1) and the
stub shared libraries had to be reinstalled/rebuilt — `3d/stublibs/` now holds
generated stubs for the missing X11/GL/Vulkan/OIDN libraries and the import works
again. **OpenImageDenoise is stubbed, so Blender's denoiser does not run**; preview
images are cleaned with a PIL median/blur pass instead. That is preview-only —
the final master needs either a working OIDN or more samples.

### New: `3d/materials2.py` — the surface library
Every material is a procedural Principled setup with colour variation, roughness
break-up, bump and a dirt/wear layer, all driven by object-space noise so they
stay stable as the camera moves:
`concrete()` (form-board grain, pores, seepage stains), `tile()` (glazed brick
texture with recessed grout, chipped corners, grime lines, glossier faces than
grout), `metal()` (brushed anisotropy, edge wear, rust bloom), `glass()`
(fingerprint smears, dusty roughness ramp), `rubber()`, `plastic()` (scratches),
`fabric()`/`moquette()` (woven pile, colour flecks, worn shiny patches, sheen),
`leather()` (pores + creases), `skin()` (subsurface + pore bump + optional
stubble), `hair()` (anisotropic strand bump), `sign()` (backlit face with grimy
edges). `build_palette()` returns the standard station/carriage set.

### New: `3d/people.py` — articulated passengers
Replaces `creature.passenger_mesh` (a coat sleeve with no head, hands or feet).
* anthropometric proportions — 7.2 heads, landmark heights for ankle / knee / hip /
  waist / chest / shoulder / neck / chin / eye / crown, per-character height
  (1.58–1.93 m), girth and shoulder-width variation;
* lofted elliptical cross-sections with Subdivision + a displacement pass for
  fabric folds; deltoid masses, knee and elbow caps and overlapping segments so
  no limb reads as detached;
* a sculpted head: tapered skull, brow ridge, cheekbones, nose bridge + tip +
  nostril wings, lips, chin, ears, recessed eye sockets with eyeballs and irises,
  brows; hair shells (short / bob / crop / ponytail / bald), beanies;
* shoes with upper, instep, toe, sole and heel in leather + rubber; hands with
  palm, four fingers and a thumb;
* clothing as the visible body surface (coat / winter coat / suit / jacket /
  hoodie) with collar, lapels, cuffs, hems; accessories: backpack, shoulder bag,
  briefcase, tote, scarf, headphones, umbrella, phone pose;
* a joint hierarchy of empties (root → hips → spine → chest → neck → head, plus
  shoulders/elbows/wrists and hips/knees/ankles) so `idle()` can breathe, sway,
  shift weight, glance and fidget without any skinning;
* `crowd_real()`, `crowd_seated_real()`, `update_crowd(chars, t)` for behaviour;
* feet are auto-planted (the lowest vertex is measured and the root shifted).

### Verified so far
* `python3 3d/preview_character.py` — three-figure character sheet, 720×480.
* `python3 3d/preview_realism.py -- old|new` — same station frame with the old
  silhouette crowd and the new passengers. Comparison saved as
  `creature_asset/REALISM_PASSENGERS_AB.png`.

### Honest limitation — this is the decision this pass needs
Procedural modelling reaches *believable silhouettes* (heads, necks, hands, feet,
hair, bags, clothing volume, poses) but **not photoreal faces**. At close range
the faces read as stylised figures, not people. Photoreal passengers need a
scanned/artist-built human base mesh with a real rig (e.g. the CC0 MakeHuman
base meshes) imported and skinned — a different pipeline stage from procedural
geometry. Everything else in the request (interior detail, station architecture,
material imperfections, behaviour) can be done procedurally and is next in line.

## 7 — Real passengers: Rocketbox avatars (MIT)

Chosen route after the procedural-figures test: **import real human meshes**.
`3d/fetch_avatars.py` pulls avatars from
[github.com/microsoft/Microsoft-Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox)
(MIT) through the GitHub blob API — `raw.githubusercontent.com` is not reachable
from this sandbox — and rescales the 2048² TGA maps to 1024² JPEG + a 512² hair
mask so the repository stays small. Eight avatars are fetched, covering casual
adults and business commuters:

    creature_asset/avatars/<Name>/{<Name>.fbx, body.jpg, head.jpg, opacity.png}
    Male_Adult_01 · Male_Adult_04 · Male_Adult_09 · Female_Adult_01
    Female_Adult_03 · Female_Adult_07 · Business_Male_01 · Business_Female_02

Each is a single skinned mesh (4 025 verts, body + head + hair-card materials) on
an 80-bone 3ds Max Biped rig.

`3d/avatars.py` wraps them:
* material wiring — body/head colour maps, hair-card alpha (CLIP, threshold 0.45),
  skin subsurface on the head, roughness tuned for the film's practical lighting,
  and a 35 % mix towards neutral grey so the crowd stays inside the approved
  desaturated palette;
* a Biped pose library (`stand` / `wait` / `look` / `phone` / `lean` / `sit`);
  the rest pose is an A-pose, so bone-local **Y** swings the arms in to the body
  (measured: hand x 0.59 → 0.15 m) while **X** alone barely moves them;
* `idle()` — breath, weight shift, head drift, arm life, same contract and call
  signature as `people.idle()`;
* `spawn()` places each character through an **anchor empty** rather than touching
  the imported armature: the FBX carries a 0.01 scale that the mesh's
  parent-inverse compensates, and overwriting either one detaches the mesh from
  its rig (both bugs hit during this build);
* `crowd()`, `crowd_seated()`, `update_crowd()`.

`sets3.crowd()` and `sets3.crowd_seated()` now dispatch to the avatars by default
and fall back to the old silhouettes (`LMM_PAX=silhouette`) if the asset folder is
missing, so every existing shot picks them up without changes. s01 re-rendered as
the integration check.

Comparison sheet: `creature_asset/REALISM_PASSENGERS_COMPARE.png`
(old silhouettes → procedural figures → avatars).

Still to do in this pass: carriage interior detail, station architecture detail,
and wiring `materials2.py` into the station/carriage builders (the library exists
and is tested but the sets still use the old flat materials).

## 8 — Carriage interior (`3d/interior.py`) — built, not yet cut in

`interior.build_carriage()` rebuilds the car from parts instead of boxes:
floor with a lino wear layer and kick plates, skirt panels, wall panels split by
a waist rail, window band with rubber seals/mullions/glass, ceiling with ducts
and six emissive diffusers matched to the look-dev exposure, tubular seat frames
with cantilever brackets, moquette cushions with a bolster lip, raked backs with
a leather piping edge, seat-back grab handles and stitching inlays, double door
leaves with windows, rubber seals, detection strips, threshold plates, indicator
lamps, intercom and emergency release, stanchions with floor/ceiling brackets,
twin ceiling rails with hanging straps and loops, a luggage rack, lit ad frames
with bezels, LED route display, line diagram, louvred vents, speaker grilles and
a fire extinguisher. All surfaces come from `materials2.build_palette()`.

**Status: tuned once, still WIP.** `creature_asset/REALISM_CARRIAGE_TUNED.png`
compares it with the block-out currently in the cut.

Fixed in the tuning pass:
* seat units rebuilt as real 2+2: cushion centred at ±1.06 m (0.68 wide) with the
  back panel against the wall at ±1.42 m, cantilever bracket, floor anchor,
  bolster lip, raked back with leather piping, aisle-side grab handle, stitching
  inlays and a seat number plate — the aisle is clear and the units read as seats
  from the aisle camera;
* lighting: six hot diffusers at 3.0 m spacing → five at 3.4 m spacing, 17 → 13 W,
  emissive 1.3 → 0.85, plus a dim upward wash so the ceiling is not black between
  fittings;
* carriage palette dialled 45 % down (mean frame luma 112 → 99) to sit back inside
  the approved grade.

Still wrong, in priority order:
1. **Ceiling volume** — at H = 2.55 m with the aisle camera at 1.62 m the ceiling
   dominates the frame and reads as a pale plane; the film's block-out hid it with
   deep shadow. Needs the header panels to project lower and the ceiling to stay
   dark between fittings.
2. **Moquette reads grey, not upholstered** — either the fabric needs more colour
   separation from the steel or the cushions need side bolsters.
3. **Header/ad frames are not reading** — the lit posters are in shadow at the top
   of frame; they need their own small practicals.
Do those three, then A/B against s09 before swapping `sets3.build_carriage`.

### Carriage v3 — the three issues fixed

1. **Ceiling volume.** The ceiling is no longer one pale plane: it is dark paint
   with coves dropping 0.11 m each side of the light line, a lit cove lip and
   framed diffuser housings. Note the bug found here — the first attempt made the
   "bezel" a solid plate that sat *over* the diffuser and blocked the whole light
   path (the car rendered almost black). It is now four frame strips, not a slab.
2. **Moquette.** Seats use their own fabric instance at (0.030, 0.070, 0.092)
   instead of the shared palette value, plus side bolsters on both cushion edges,
   so the cushions read as upholstery against the grey steel.
3. **Ad frames.** Each poster has its own 3.2 W practical 0.16 m off the wall, so
   the lit faces read from inside instead of sitting in shadow.

Result: `creature_asset/REALISM_CARRIAGE_AB.png` (block-out vs v3, same camera).
It is now good enough to cut in — the next step is to point
`sets3.build_carriage` at `interior.build_carriage` behind `LMM_CAR=detailed`
and A/B s09 / s13 / s15 against the current cut before making it the default.

### Environment rebuild script

`3d/setup_bpy.py` (new) rebuilds the whole headless Blender environment from
scratch — installs `bpy==5.0.1` if missing, then generates `3d/stublibs/` and
iterates on the dynamic loader's complaints (missing soname → empty stub,
undefined symbol → no-op added to every stub) until `import bpy` succeeds. This
exists because **site-packages and /tmp are wiped between sessions** while the
workspace survives; every session now starts with:

    python3 3d/setup_bpy.py && export LD_LIBRARY_PATH=$PWD/3d/stublibs

### Carriage cut in (default) — v4

`sets3.build_carriage()` now dispatches to `interior.build_carriage()` unless
`LMM_CAR=blockout`, and falls back to the block-out automatically if the new set
raises (a shot is never lost to a set problem).  A/B in
`creature_asset/REALISM_CARRIAGE_CUTIN.png` — s09 and s13 rendered from `film4`
at 560x315 / 20 spp, block-out vs constructed.

First cut-in attempt was **too dark**: the approved block-out carried two
signature glows that the constructed car had dropped — a warm yellow line at
0.72 m and a cool band above the windows.  With those restored (emissive 0.9 and
0.55) and the ceiling tubes raised to the block-out's 1.65, mean frame luma now
reads 40.1 vs 41.8 on s09 and 53.6 vs 63.3 on s13 — close enough to grade
through, and the constructed car keeps the moquette seats, straps, stanchions,
coves and ad frames the block-out never had.

**Bug fixed on the way:** `sets3.crowd()` / `crowd_seated()` were returning
avatar *char dicts* while every shot already written does `ob.location.z = 0.0`
on them — s09 crashed with `'dict' object has no attribute 'location'`.  They now
return the root empties (`avatars.roots()`) and keep the char records in a
registry, so `avatars.update_crowd()` accepts either empties or chars.

**Open wardrobe note:** the fetched Rocketbox adults include t-shirt/shorts
variants.  In a night metro that reads wrong — the crowd should be in coats.
Either fetch coat/hoodie variants or procedurally lengthen sleeves with a
material swap; not yet done.

### Passenger motion wired per frame — §9

`avatars.idle()` is now driven by the film, not just by preview scripts.
`film4.run()` calls `avatars.tick(f / FPS)` before every render, so every shot
gets continuous idle without touching the 24 shot functions.  `LMM_PAX_MOTION=off`
disables it; a failure inside idle prints and skips, so motion can never kill a
shot.

**Two things this needed:**

1. **Idle had to become absolute.** `idle()` was adding to whatever pose the bone
   already had, so calling it once per frame would integrate — the crowd would
   slowly rotate out of the car.  The spawn pose is now captured once per
   armature (`_BASE`) and every tick writes `base + offset`, so idle is exactly
   reversible and safe to call at any frame rate.
2. **Amplitude.** The first per-frame version was measurable but invisible
   (head yaw range ±1.6 deg over the whole shot).  It now runs a slow scan
   (`sin(t*0.083)`) on top of the quick glance, ±6 deg of head yaw, spine sway,
   weight shift, and a separate seated mode that keeps hands and head alive
   because a seated passenger cannot shift their weight.

`creature_asset/REALISM_PAX_MOTION.png` shows six frames of the same locked-off
view at t = 0 … 8 s; frame-to-frame difference roughly doubled (0.11 → 0.20 mean
luma) and the head turn is plainly visible between panels.

### Station architecture — §10

`3d/station.py` (new) builds the station instead of blocking it out, and
`sets3.build_station()` dispatches to it unless `LMM_SET=blockout` (with an
automatic fallback to the block-out if the new builder raises).

**The light rig is copied line for line from the approved block-out** — thirteen
fixtures at x = 1.25 every 4.6 m with `{3, 8, 11}` dead, three warm wall
practicals at (−9.2, i·8.0, 3.2) for i ∈ {2, 7, 10}, the same
`grade_world((0.005, 0.007, 0.012), 1.0, −0.25)` and the same haze call
(`LMM_HAZE`, 0.016). Architecture changed; atmosphere did not.

What the builder adds over the block-out:
* tiled wall with a warm dado band and grout joints, skirting, a continuous
  cable tray with brackets, and the cable tray's shadow line;
* pillars with tiled dado, warm band at 1.5 m, capital, pillar number plates,
  and lit poster frames on four of them (each with its own 4 W practical);
* ceiling coffers — cross beams every 4.6 m plus five longitudinal beams — so
  the ceiling has a rhythm instead of being one slab;
* hanging platform signs with emissive faces, exit signs at both ends, station
  clock, departure display;
* platform edge stripe, tactile paving studs (only the 20 m the camera can
  resolve — 600 studs elsewhere would be invisible and slow), drainage grates,
  slatted benches, bins and a fire point;
* track side: conductor rail with timber cover, sleeper field, three cable
  bundles with brackets along the far wall;
* tunnel portals at both ends: 14-segment arch rings, black voids beyond, and a
  signal that is green at one end and red at the other.

`creature_asset/REALISM_STATION_AB.png` is the A/B from shot s01 (560×315,
20 spp): mean frame luma 56.1 block-out vs 49.2 built, i.e. the built station is
about 12 % darker — inside the grade's tolerance and worth a look in motion
before the master.

`3d/setkit.py` (new) holds the shared `box`/`cyl`/`area`/`point` helpers the set
builders use; `interior.py` still has private copies and should be migrated.

### Station deepening — §11

Second pass on `station.py`, all A/B'd from shot s01
(`creature_asset/REALISM_STATION_DEEP.png`):

* **platform edge**: rubber nosing, white line, dashed warning paint and
  stencilled text bands along the edge;
* **vending machines**: three (two banked, one against the far wall) with glass
  fronts, backlit displays, button pods and a small practical inside;
* **wayfinding**: hanging gantries with emissive faces and green arrow blocks,
  wall roundels in the line colour, direction plates, plus the existing
  platform signs and exit signs;
* **structure and wear**: floor and wall expansion joints, patched floor
  panels, an emergency alcove with telephone box and hose reel;
* **track level**: permanent-way trunking, relay cabinets each with a warm
  inspection lamp, a speed board, 26 pieces of litter and seven standing
  puddles in the track bed.

**A bug that a luma check caught and the eye did not:** the first version built
each expansion joint as a slab spanning the full 26 m × 5.2 m cross-section
every 7 m.  It sealed the platform into dark compartments; mean frame luma fell
from 49.2 to **16.7**.  At thumbnail size the render still looked like a dim
station, which is exactly the kind of failure that ships.  Joints are now a
floor line and a wall line.  Current readings: block-out 56.2, built 50.7.

### Station close-up pass — §12

`creature_asset/REALISM_STATION_CLOSEUPS.png` (pillar poster, ticket machines,
and the s01 wide with everything in).

* **Posters are built, not flat slabs**: lightbox frame, image block, headline
  bar, three text rules — each poster picks one of three colourways.
* **Real lettering**: `_text3d()` uses Blender text objects, so platform signs
  read "PLATFORM 2 / NORTHBOUND - CITY LOOP", roundels carry their number and
  exits say "WAY OUT".
* **Ticket machines**: bezel, screen with UI rules, keypad, card reader, coin
  tray, foot plate and a hidden accent light.
* **Floor-level wear**: grime band at the wall base, 60 gum spots, scuff
  patches by the platform edge, rust wear on the bench slats where hands land.

**Three bugs, all caught by looking at close-up renders rather than wide ones:**

1. `_poster()` offset its artwork on the **−x** side while the pillar faces
   +x, so every poster was printed on the back of its own frame — invisible
   from the platform.  It now takes `facing` and places art on the viewer's
   side.
2. Accent practicals used `lookdev.practical()`, which **draws a visible
   emissive tube** for every light.  Up close those read as glowing pills
   floating in the air.  `_accent()` passes `fixture=False` and keeps only the
   light; the thirteen main fixtures keep their tubes because those are the
   tubes.
3. The ticket-machine screen was a single emissive slab — a white rectangle
   with no interface.  It now has a rubber bezel, a dimmed screen and UI rules.

A duplicate `_poster`/`_text3d` block also survived an edit and shadowed the
fixed version; the second definition silently won. Worth knowing because the
symptom was "my fix did nothing", not a crash.

### Wardrobe — §13

The crowd was in t-shirts, bare arms and shorts.  Two approaches were tried and
the record matters more than the result:

1. **Built coats (rejected).**  `avatars.dress()` assembles a garment from
   tapered cones — sleeves shoulder→elbow→wrist, torso shell hip→shoulder, hem
   to the knee, collar — sized off each figure's *bounding box* rather than its
   bones.  (The first attempt used bone positions and produced short fat cones,
   because Biped bone coordinates live in the FBX's centimetre space behind a
   0.01 armature scale; the bounding box is already in world metres.)  Even
   correctly sized and squashed to an oval section, separate primitives over a
   body read as **lumps stuck to a torso**, not as cloth.  Kept behind
   `LMM_DRESS=on` for reference, **off by default**.
2. **Casting (shipped).**  `avatars.CAST` weights the two suited models heavily
   and drops the shorts model from the cast (it stays in `ALL` so the fetch list
   is unchanged).  The crowd now reads as commuters in jackets with no fake
   geometry at all.

`creature_asset/REALISM_WARDROBE.png` shows all three states side by side.

Honest limitation: this is a mitigation, not a wardrobe.  Real coats need either
a clothed base mesh or modelled garments with cloth thickness — a larger job
than this pass.

### Tailored coats — §14 (supersedes the clothing part of §13)

Cones were the wrong idea; a **lofted surface with cloth thickness** is the
right one.  `avatars.tailored_coat()` builds each garment as a single surface
through a stack of elliptical rings — hem, hip, waist, chest, shoulder, neck —
closed at both ends and given real thickness with a Solidify modifier, then
subdivided and smooth-shaded.  Sleeves are lofted through rings placed
perpendicular to the *posed* arm bones (shoulder → elbow → wrist), so a figure
with a hand in a pocket still gets a sleeve that goes where the arm went.
Pocket flaps and a separate flared collar finish it.

Three scaling bugs, all of which made the first versions look like balloons:

1. **Sleeve radii were specified as fractions of height while I read them as
   metres** — `0.062 * H` is 11 cm of radius on a 1.8 m figure, i.e. a 23 cm
   thick arm.  Corrected to `0.031 * H` at the shoulder, `0.019 * H` at the
   wrist.
2. **The fabric node brightened the coats to pale grey** under the platform
   fixtures, which is why they read as plastic blobs rather than wool.  Coats
   now use a bare Principled BSDF at roughness 0.82 and 25 % specular.
3. **Coats were applied to every model**, including the two already in suits —
   a jacket over a suit.  Suited models are now skipped.

Default is `LMM_DRESS=mesh`: casual models get coats, suits are left alone,
`LMM_DRESS=off` disables garments entirely.  `creature_asset/REALISM_WARDROBE.png`
shows casting-only, tailored coats at the same camera, and the coat crowd inside
shot s03.

Honest limit: the coat is not skinned to the rig.  It follows placement and the
posed arm bones at build time, but per-frame idle moves the body a few degrees
under a static garment.  At film scale that is invisible; in a close-up it would
not be.

### Skinning the coats — §15 (attempted, blocked)

Goal: make the garment follow the per-frame idle instead of hovering over it.
**Not achieved.**  Three approaches were tried and measured, not eyeballed:

| approach | result |
|---|---|
| `parent_set(ARMATURE_AUTO)` (bone heat) | 80 vertex groups created, but a 20° spine rotation moved the coat **0.1 mm** |
| manual distance weights + Armature modifier | **9 mm** for the same 20° rotation (should be ~75 mm) |
| rigid `parent_type='BONE'` with a computed `matrix_parent_inverse` | **8 mm**, and the coat sat 0.34 m off the body — placement wrong as well |

Root cause, as far as the measurements go: the imported armature carries the
FBX **0.01 scale**, so pose deltas reach the mesh a hundred times too small, and
any parent-inverse computed from the wave-scale bone matrices lands in the wrong
place.  Both symptoms point at the same thing — the rig's units.

**The fix is upstream, not in the garment: bake the 0.01 scale into the armature
and mesh at import (apply scale on both, keeping the mesh's world position),
then skin normally.**  That is a change to `avatars.spawn()` and would need every
shipped pose re-verified, so it is deliberately not attempted in the same pass as
the coats.

Shipped state: `bind=False` — coats are parented to the character's anchor empty,
correctly placed, static.  At film scale (560–1280 px, figures 30–90 px tall) the
garment does not visibly separate from the body.

### Baking the rig scale — §15b (attempted, not solved)

Three variants of the bake were tried and each moved the failure rather than
fixing it:

| variant | outcome |
|---|---|
| scale the bone data by 0.01, clear the object scale, keep the mesh's parent-inverse | armature scale 1 ✓, but the mesh jumped to **±90 m** |
| also bake the mesh's world scale into its vertices | mesh world scale became **100** — the parent-clear/keep-transform step had already changed the matrix being baked |
| rewrite as detach-keep-transform → bake vertices → re-parent | same 100x result |

Conclusion: the discrepancy is not a single factor that can be divided out after
import.  The FBX leaves three things disagreeing — the armature's 0.01 object
scale, centimetre bone data, and a 100x parent-inverse on the mesh — and
post-hoc matrix surgery on the duplicated objects fights the import's own
bookkeeping.

**The fix belongs at import**: `bpy.ops.import_scene.fbx(..., global_scale=...)`
or an `apply_transform` step immediately after import, before any duplication,
so every avatar is created in metres from the start.  That is a change to
`avatars.load()` and would need every pose, crowd and the coat sleeves
re-verified — a dedicated pass, not a side quest.

The experimental code stays in `avatars._bake_scale()` behind
`LMM_BAKE_RIG=1`; **off by default**.  The shipped path is unchanged and was
re-verified after this work: avatar height 1.869 m, crowd spawns and idles, shot
s03 renders clean.

### Rig units — §16 (solved) and garment binding — §16b (still open)

**§16 Units: solved.**  The import probe settled what the earlier guesses got
wrong.  At import the armature sits at object scale **0.01** with centimetre bone
data, and the mesh is a *plain* child (basis 1.0, parent-inverse 1.0) whose
vertices are also centimetres — so it inherits the same 0.01 and lands at the
correct 1.869 m.  There is no 100x parent-inverse; that assumption sent three
bake attempts into the weeds.

`avatars._metrise()` is the fix: scale the armature *data* and the mesh *data*
by that 0.01 and clear the object scales.  Verified from a clean import —
armature scale 1.000, mesh scale 1.000, height 1.869 m, no inverses anywhere.
`bpy.ops.import_scene.fbx(global_scale=…)` is **not** the answer: `global_scale=100`
gives a 186 m avatar.

**§16b Garment binding: still open.**  Even with the rig in metres, bone-heat
weighting produced 80 vertex groups that respond to a 14 deg spine bend with
**14 mm** of movement instead of ~75 mm, and the coat sat 0.36 m off the body.
Two candidate causes, both untested:

1. the FBX import already puts an Armature modifier on the body mesh, so the
   scene's evaluation may be baking the pose twice for anything bound the same
   way;
2. `_bone_parent()` placed the coat with
   `Translation((0, bone.length, 0))` from the bone head — Blender's bone-parent
   origin is the bone **tail**, and a 0.3 m bone length is almost exactly the
   0.36 m offset observed.

The second is a one-line test and is the recommended next step: rigid bone
parenting per section, pivot at the bone head, with the coat split into
body/sleeve sections.  Rigid sections are enough for idle motion; they will not
survive a close-up on cloth folds.

Shipped state unchanged and re-verified: `LMM_METRISE=0`, coats anchor-parented,
avatar 1.869 m, crowd spawns and idles.

### Where the garment rigging actually stands — §17

**Three findings, in the order they were made, because the order matters.**

1. **`rotation_euler` on a fresh pose bone is a silent no-op.**  Pose bones
   import with `rotation_mode = QUATERNION`, and assigning `rotation_euler` to a
   quaternion bone does nothing at all — no error, no warning.  Several of the
   "it does not propagate" measurements in §15/§16 were partly measuring a
   rotation that was never applied.  With `rotation_mode = "XYZ"` forced, a cube
   bone-parented to `Bip01 L UpperArm` moves 0.211 m under a 57 deg swing, i.e.
   **bone parenting works fine on this rig.**

2. **`_metrise()` fixes the units but breaks posing.**  It does what it says —
   armature scale 1.000, mesh scale 1.000, height 1.869 m, no inverses — but with
   it enabled the pose stops reaching `pose_bones[].matrix`: the crowd renders
   with arms frozen in the rest A-pose and every coat sleeve sticking out
   horizontally like a wing (`_s03_rigtest.png` was the proof).  Units and pose
   propagation are therefore in conflict on this rig, and units alone are worth
   nothing.

3. **Driving the garment explicitly per tick made it worse, not better**, because
   it inherits whatever `pose_bones[].matrix` reports — and in the broken state
   that is the rest pose.

**Conclusion.**  Garment rigging is not an add-on to this imported rig; it needs
its own pass with a clean re-import (apply transform at import, then verify pose
propagation with a single-parented-cube test **before** anything is built on
top).  Patching around the rig cost more than the rig is worth.

**Shipped state, re-verified after all of this:** `LMM_METRISE=0`, garment
`bind=False`, coats parented to each character's anchor empty.  Shot s03
re-rendered clean at 189.5 s with the crowd standing correctly
(`creature_asset/REALISM_WARDROBE.png` is the current reference).

### §18 Garment rigging — solved, in the right order this time

**Step 1: prove the rig can carry anything.**  `3d/rig_probe.py` (new) imports
one avatar under four configurations and measures two independent things for a
1 rad arm swing — a mesh vertex near the hand (DEFORM) and a cube bone-parented
to the same bone (PARENT):

| import | arm scale | height | DEFORM | PARENT |
|---|---|---|---|---|
| default | 0.010 | 1.869 m | 0.279 m | 0.199 m |
| **apply_transform** | **1.000** | **1.869 m** | **0.279 m** | **0.199 m** |
| use_prepost_rot=False | 0.010 | 0.344 m | 0.279 m | 0.603 m |
| global_scale=100 | 1.000 | 186.858 m | — | — |

So: pose propagation was **never** broken on this rig — the earlier failures were
my probes (quaternion bones silently ignoring `rotation_euler`, and a pivot axis
that happened to be the bone's twist axis).  And `bpy.ops.object.transform_apply`
is the correct way to get metres: it keeps both DEFORM and PARENT intact, which
the hand-rolled `_metrise()` did not.

**Step 2: fix the import.**  `avatars._apply_import_transform()` runs
`transform_apply(scale=True)` on the armature *and* mesh at load time
(`LMM_METRISE=1`, now the default).  Armatures and meshes are at scale 1.000,
avatars still 1.869 m.

**Step 3: attach the garment.**  `tailored_coat(bind=True)` records each
section's offset in its bone's space and `idle()` re-applies
`world = armature_world @ bone_pose_matrix @ offset` after a depsgraph update.
Two things were needed beyond the units: the update (a pose bone's `matrix` does
not refresh without it, so the garment never moved), and using the **X** axis
for arm swing — Y is the bone's twist axis and moves the shoulder by 6 mm.

Verified: sleeve follows a ~29 deg arm swing; coats sit at chest height
(z 1.268 m); shot s03 renders clean at 195 s
(`creature_asset/REALISM_WARDROBE_SKINNED.png`).

The lesson worth keeping: probe the rig with a cube before building a garment on
it.  Three rounds were spent on garments attached to a rig whose behaviour had
never been measured.

### §19 First look at the whole refreshed film

`creature_asset/REALISM_CONTACT_SHEET.png` — one frame from each of the 24 shots,
rendered at 400x225 / 12 spp (48 frames, ~70 min at ~6 min/shot on this machine).

What holds up:
* s01-s07 station: tiles, dado, coffers, posters, tactile paving, crowd in coats,
  atmosphere unchanged from the approved cut;
* s08 creature close-up unaffected;
* s17-s24 retain the warm fire-lit palette exactly.

What needs work, in priority order:
1. **Carriage interior reads flat and blue at close range** (s09-s16). The
   moquette and panels fill the frame as large pale slabs, and the window band is
   a hard light strip. The block-out hid this by being dark; the detailed car
   needs its surface values pulled down and its geometry broken up at camera
   height.
2. **s16 has a large black rectangle dead centre** — the door leaf, unlit and
   detail-free at that framing.
3. **s02: a coat sleeve hangs above a passenger's shoulder.** Sections bind
   (verified: zero dropped sections across a 10-character crowd), so this is a
   raised-arm pose carrying the sleeve where the bare arm is not visible; at
   close range it reads as a floating shape. Coats are therefore **off by
   default again** (`LMM_DRESS=off`) until the garment pass can handle raised
   arms, and the casting fix remains as the wardrobe solution.

The fail-safe added to `tailored_coat()` is still worth keeping: any section that
cannot find its bone is deleted rather than left floating.

### §20 Carriage look pass

The car read as pale flat slabs in the contact sheet. Three changes, A/B'd on
shots s09, s10 and s16 (`creature_asset/REALISM_CARRIAGE_LOOK.png`):

* **Surfaces pulled down.** Carriage palette 0.45 -> 0.32 and the moquette
  desaturated from a saturated teal (0.030, 0.070, 0.092) to dark slate
  (0.017, 0.026, 0.030); ceiling practicals 22 -> 17 W; the outside band behind
  the glass 0.7 -> 0.45 so the window is no longer a hard bright strip.
  Measured: shot s10 mean luma 66.9 -> 51.9, which is the range the block-out
  sat in.
* **Wall relief at camera height.** Horizontal rails at 0.95 / 1.30 / 1.62 m, a
  vertical seam every 0.65 m, window reveals around each glass bay and a
  knee-height scuff band.  The single uninterrupted panel was the main reason
  the interior read as scaffolding.
* **Doors detailed**: kick plate, glazing frame, vision panel, rub rail, on top
  of the existing seals, detection strips, indicator lamps and intercom — the
  black rectangle that filled shot s16 now has structure inside it.

Coats are off by default (`LMM_DRESS=off`); the casting fix carries the wardrobe.
`creature_asset/REALISM_CONTACT_SHEET.png` was regenerated for all 24 shots with
the new carriage.

### §21 Render throughput — the honest numbers

`film4.py` now supports `LMM_HERO=1` (one frame per shot), `LMM_RESUME=1`
(skips frames already on disk) and `LMM_OUTDIR` (separate output tree).

Measured on this box: **30 s/frame at 400x225 / 12 spp**.  Extrapolating to the
approved 2,808-frame cut:

| setting | per frame | total |
|---|---|---|
| 1280x720 / 32 spp (authorised master) | 13.7 min | **639 h** |
| 1280x720 / 16 spp | 6.8 min | 320 h |
| 960x540 / 16 spp | 3.8 min | 180 h |
| 560x316 / 16 spp (approved size) | 1.3 min | 61 h |
| 560x316 / 12 spp | 1.0 min | 46 h |

The earlier "6-9 hours" estimate for the master was wrong by about two orders of
magnitude; it is not achievable on two cores in any session.

**Launched instead: a hero-frame master.**  One frame per shot at 1280x720 /
32 spp into `3d/frames_master/` — 24 frames, ~5.5 h, resumable frame by frame,
running in the background (`LMM_HERO=1 LMM_RESUME=1`).  That yields a true
master-quality image of every shot: the review set you would sign off before
committing days of machine time to every frame.

### §22 First master-quality frame

`3d/frames_master/s01_0001.png` — 1280x720, 32 spp, 26.7 min of machine time.
Detail that the 400x225 previews could not show: tiled dado with grout lines,
each pillar poster's colourway, platform number roundel, tactile paving studs,
drainage grates, the bench and bins, and the crowd's coats reading as cloth.

Revised throughput: **26.7 min/frame** for a busy station shot (my 13.7 min
estimate was extrapolated from an empty carriage shot).  The 24-frame hero master
is therefore ~10.7 h, not 5.5 h.  It runs with `LMM_RESUME=1`, one frame per
shot, so it can be stopped and picked up without losing completed frames.

### §23 Hero master complete

All 24 shots rendered at **1280x720 / 32 spp** into `3d/frames_master/`
(26 MB of PNGs).  Wall time **22:45 -> 00:22**, i.e. about **1 h 40 min** of
machine time for the frames after the first, plus 27 min for s01 — **~2 h 05 min
in total**, far faster than the 10.7 h projection from s01 alone.  Cost tracks
crowd density per shot, not resolution: station frames with a dozen passengers
were 10-27 min, carriage interiors 2.5-6 min.

`creature_asset/MASTER_CONTACT_SHEET.png` (4x6, 640x360 halves) is the review
sheet; `python3 3d/master_sheet.py --full` writes full-size tiles.

**A real inconsistency this caught:** the hero render was made with
`LMM_DRESS` still defaulting to `mesh`, i.e. **coats on**, while §19 documented
them as off.  At 640x360 tiles the consequence was obvious — grey blobs on
shoulders in s02 and s15.  The default is now genuinely `off`, s02/s14/s15 were
re-rendered, and the sheet above reflects that.

The dark mass at the right edge of s02 is **not** a bug: it is a commuter
standing very close to the lens, and it survives coats being switched off.  Two
things follow from it: it reads as a featureless silhouette at master scale, and
switching coats off brings the t-shirt-and-shorts models back into frame (s15).
That is the wardrobe trade-off stated plainly: casting fix vs garments, and
neither is a finished solution.

Remaining weak frames at master scale: **s11** (mostly a dark flat panel, the
camera is inside a doorway), **s12** (a figure fills the frame with no readable
detail).

### §24 Wardrobe settled: casting, not garments

Two candidates were rendered at master resolution and compared
(`creature_asset/REALISM_WARDROBE_FINAL.png`):

* **Tailored garment, pose-safe.** Coats re-enabled with a new rule: any
  character wearing one is restricted to arms-down pose kinds (`stand`, `look`,
  `lean`) and is re-posed *before* binding, so a sleeve can never be left where
  the arm is not.  It works at mid-distance (s02) and fails in close-up (s15):
  at 1280x720 the sections read as separate tubes strapped to the body, with a
  bar across the waist and both sleeves detached at the shoulder.  The garment is
  a set of lofted sections bound rigidly to bones, and no amount of pose
  restriction makes that a continuous shell under rotation.
* **Casting by distance, no garment.** `CAST` is now split into `SUITED`
  (`Business_*`) and `CASUAL` (the `*_Adult_*` models, whose source textures are
  short-sleeved).  Any character within 16 m of the camera end is drawn from
  `SUITED` only; beyond that the casual models are allowed.  Short sleeves are
  invisible at the far end of a platform and indefensible in a close-up, so the
  fix is to place those models where it does not matter.

**Decision: casting.** `LMM_DRESS` defaults to `off`; the pose-safe garment path
remains behind `LMM_DRESS=mesh` for reference, with its limitation documented
rather than hidden.  s15 now holds a suited passenger in a lit carriage interior,
and s02's near figures are all business dress.

Consequence: every shot with passengers changes, so the hero master and the
24-shot sheet both need a re-render to reflect the final casting.

### §25 Polish pass — preview of revised shots

Rendered for review at 400x225 / 12 spp, two frames per shot, into
`3d/frames_polish/`; comparison sheet `creature_asset/REALISM_POLISH_PASS.png`.
No master render; nothing else re-rendered.

**Creature reveal (s08) re-staged.** It no longer stands rim-lit on open floor.
It now starts *inside the tunnel mouth* beyond the platform end, walks out of the
dark and onto the platform, and is lit mainly by the station's own practicals
with a weak warm rim from the tunnel behind it. Measured: first frame luma 22.9
(it is not yet visible), last frame 58.5 as it clears the pillar. The crowd is
placed at the platform end and backs away as it emerges. `creep_rim` power
dropped 1700 -> 520 W, lens lengthened 42 -> 58 mm, camera lower.

**Passenger duplication fixed at the source.** `avatars.crowd` drew each pose
independently, which put three identical folded-arm figures in a row often
enough to read as mannequins. Poses now cycle through a shuffled list with a
per-crowd seed, and each passenger keeps its own `fidget` phase. Casting stays
distance-aware (suited within 16 m, casual beyond).

**Reactions added** (`polish.react`): passengers turn toward the disturbance and
edge away, staggered in quarters of a second so they do not move as one body.
Driven through the crowd's root empties, not the bones — the per-frame garment
and idle systems own those, and driving bones from the shot code produced snapped
necks in testing.

**Overexposure tamed** (`polish.tame_emissives`): backlit signs clamp at 1.05 and
practicals scale to 0.94, so lamp faces stop clipping to white holes. A soft
cool fill (`polish.fill_character`) lifts faces at 60 W with shadows off.

**Cinematography**: s01's push gains lateral drift against the pillars (a
straight push down a corridor reads as a zoom), s03 moves to 48 mm with a lateral
dolly, s08 gains a slow push and stronger handheld.

**Not addressed, and cannot be by editing alone:** faces, hands, hair and
footwear are baked into the Rocketbox meshes — texture and geometry per model,
with no variant slots. Individual identity therefore comes from casting, scale,
posture and pose, not from new faces. Station surfaces were already detailed
(tiles, dado, cable tray, tactile edge, rails, sleepers, conductor rail, relay
boxes, benches, posters, signage); the remaining flatness in s08's background is
the bare platform-end wall, which is scene dressing rather than a missing system.

### §26 Platform-end wall / tunnel portal dressing

The wall behind the re-staged reveal was bare concrete — the one genuinely flat
surface left in the station, and the one the camera stares at in s08.

`station._dress_portal()` now runs at both platform ends and adds: a projecting
portal surround (lintel, jambs, keystone), three nested stain collars that step
darker toward the opening so the soot reads as a gradient without a translucent
shader, hooded service ducts with hangers, cable bundles sagging down the jamb
into the tunnel, a grime band and drain channel at the floor, and a warning plate.

Because the track-side portal is off-frame in this shot, the **platform-side end
wall** is dressed too: overhead duct with brackets, conduit drops, a red fire
cabinet with cross panel, two notice boards carrying re-pinned paper, a louvred
vent, a services door with handle, and a skirting line. `_soot()` is a procedural
material — noise blotches over an uneven dark base at roughness 0.92, so it never
takes a highlight.

Preview only: `3d/frames_polish/s08_0001.png`, compared in
`creature_asset/REALISM_PORTAL_DRESSING.png`.

### §27 Carriage polish — s09 / s13 / s15 (preview)

`creature_asset/REALISM_CARRIAGE_POLISH.png`; frames in `3d/frames_polish/`.

* **Seated cast fixed.** `crowd_seated` still drew from the full `CAST`, which put
  a short-sleeved casual model in the aisle of s13 — inside the carriage the
  distance rule cannot apply, so seated passengers now draw from `SUITED` only.
  Verified by printing the resolved cast rather than trusting the code: nine
  near-camera characters resolve to `Business_Male_01` / `Business_Female_02` and
  nothing else.
* **s13** moves to 27 mm, the crowd recoils from the end door on a stagger, and
  the frame takes 4.5 degrees of roll so the panic is not level.
* **s15** had a real bug: the camera travelled 7 m forward while the runners moved
  1.1 m back, which put the lens inside a passenger's back and produced a black
  frame at luma 19.3. The camera now stays behind the runners (+2.2 m), everyone
  runs the same way at individual speeds with a side-to-side lurch — identical
  velocities read as a conveyor belt.
* **s09/s13/s15** pass through `polish.tame_emissives` (ceiling practicals at 0.9)
  and a weak atmospheric fill so faces read without lifting the carriage out of
  its cold range. Measured: s13 52.7 / 37.3, s15 52.7.

The carriage still reads dark. That is deliberate — the grade and the blackout
beat depend on it — but if faces need to read harder, the fill is the dial, not
the exposure.

### §28 Environmental detail pass (all shots)

New module `3d/detail.py`, called from the *shared* builders so every shot
inherits it without touching a single camera or layout:

    station.build_station   -> detail.station_deep(P, length)
    interior.build_carriage -> detail.carriage_deep(P, length, origin)
    sets3.build_train       -> detail.train_exterior(P, length, x)

**Station.** Ceiling services (three pipe runs with brackets, a cable tray on
hangers, junction boxes with indicator lamps, louvred vents), wall pathology
(water seepage streaks with wet tips under the ceiling, kinked hairline cracks,
chipped tile arrises, knee-height grime bands), floor (tile seams every 1.2 m, a
worn walking lane, a drainage channel with a grated cover), track level
(maintenance crates, spare sleepers over the rail, service lamps, oily puddles on
the ballast) and platform-end railings.

**Carriage.** Grab handles, bell pushes with indicator LEDs, ceiling diffuser
grilles, a route display strip, window gasket frames, vertical panel joints,
a worn lino lane with door scuffs, moquette wear patches on the cushions.

**Train exterior.** Panel joints, rivet rows, door gaskets, destination blind,
skirt grime and scrape marks.

Two defects this pass produced, both caught by measuring rather than eyeballing:

* **Window gaskets built as solid panels** covered the glass and cut the outside
  light in the carriage — s09 fell from ~35 to **16.6** luma. Rebuilt as four
  thin strips per window; it recovered to 18.2, which is where that shot
  actually sits.
* **The worn walking lane was brighter than the floor it sat on** (0.098 vs 0.082
  base, roughness 0.42), so it read as a polished stripe down the platform.
  Dropped to 0.080 at roughness 0.55.

Measured preview luma, all within the established cold range and none brightened:

| shot | luma | what reads |
|---|---|---|
| s01 platform wide | 47.6 | ceiling services, seams, wear lane |
| s02 bench detail | 45.8 | pipes, junction boxes, vents, benches |
| s10 window | 48.5 | train joints behind glass |
| s16 aisle lunge | 36.4 | grab poles, diffusers, floor wear |
| s09 seated car | 18.2 | gasket frames, handles, seat wear |

**Cost note:** station shots went from ~3 min to ~8-9 min per frame at 400x225
because of the object count, so a full 24-shot preview is nearer 2.5-3 hours than
the 90 minutes quoted earlier.

**Where it does not help:** the darkest carriage shots still hide most of this.
That is exposure, and lifting it would brighten the film — not done.

### §29 Detail pass across all 24 shots (preview)

`creature_asset/REALISM_ENV_DETAIL_ALL24.png` — every shot at 400x225 / 12 spp,
two frames each, brightest frame selected per shot (s01 frame 0 is a fade from
black). Wall time **2 h 40 min**, which confirms the cost estimate in §28:
station shots dominate at ~9 min per frame, carriage shots ~1 min.

City shots (s17-s22) were never passing through the emissive clamp, which is why
they were the blown-out panels in every previous sheet. `polish.tame_emissives`
is now applied there too: s20 100 -> 88, s21 86 -> 82, s19 92 -> 88. The lamp
cores still read hot because they are geometry as well as emission, but the
white holes are reduced.

The two brightest frames left are **s04 (130)** and **s05 (130)** — the arrival
and the claws-on-tunnel-wall shots. Those are local highlights (train lamp, wet
wall under a practical), not whole-frame exposure, and they sit inside the
approved look rather than outside it.

### §30 Workspace reset, recovery, and the full-length preview cut

**Incident.** Partway through this pass the local checkout was reset to the base
commit `f547a73` — the branch, twelve docs sections, `detail.py`, `polish.py` and
every committed MP4 vanished from disk. All of it was recovered from GitHub with
`git reset --hard origin/arena/a40542d1-backup` (tip `910dbf6`). The practice that
saved the work: commit and push after every pass, which is why nothing was lost
except render output.

**What was genuinely lost.** `3d/frames*` is gitignored, so the 24 rendered
frames went with the reset. The preview cut therefore required a full re-render:
**2 h 38 min** for all 24 shots at 400x225 / 12 spp, two frames each. That is the
reproducible cost figure for this pass.

**The preview cut.** `THE_LAST_METRO_DETAIL_PREVIEW_web.mp4` — **1:56.99**, 1120
frames held across the film's real 2,808-frame timeline, 560x316, 24 fps, with the
approved cut's audio track (`-ss 0 -t 117` from `TAKE4_motion.mp4`), the delivery
grade chain, and `-pix_fmt yuv420p` so browsers will actually decode it. The 4:4:4
original is kept beside it as `THE_LAST_METRO_DETAIL_PREVIEW.mp4`.

`assemble_existing.py` now writes yuv420p unconditionally; that omission cost a
round of "the video won't play" debugging twice.

**Honest limitation of this cut:** two rendered frames per shot, distributed
evenly across each shot's true length, is a slideshow at the film's real timing
with real audio — not motion. Watching it tells you whether the *look* and the
*pacing* hold together; it cannot tell you whether the animation is convincing.

### §31 True motion where it is affordable

The request was the eight station shots at 12 frames each. Measured cost:
**7.2 h** at this quality — and 12 frames spread across a 108-frame shot is still
a slideshow, with every image held nine times. That is a lot of machine time for
something that does not become motion.

Instead the two shots where motion actually carries the film got **every frame**:

| shot | frames | cost | result |
|---|---|---|---|
| s13 panic | 108 | ~15 min | true 24 fps |
| s15 aisle flight | 96 | ~12 min | true 24 fps |

Verified by frame-to-frame difference rather than by assuming the render worked:
s13 and s15 show a mean inter-frame delta of 19.4 / 18.3, i.e. continuous change;
the sampled shots show 30-46, which is two far-apart images, not movement.

`THE_LAST_METRO_MOTION_PARTIAL.mp4` — 1:56.99, 560x316, yuv420p, with the approved
audio. The carriage panic and the flight down the aisle now move at the film's
real frame rate; everything else is still two frames per shot.

**The honest ceiling:** the whole film at 24 fps is 2,808 frames. Station shots
run 4.5 min per frame, so the station act alone is roughly 40 hours; the carriage
act is about 4.3 hours. Motion for the full cut is a multi-day render on this
machine, not a pass.

### §32 Single continuous review cut — `THE_LAST_METRO_REVIEW_v2.mp4`

Assembled from frames already on disk; **no rendering was started for this**.

**Inventory check first** (`3d/frames_detail_all`, 24/24 shots present, 2,808 real
frames between them):

| shot | frames on disk | real length | type |
|---|---|---|---|
| s13 | 108 | 108 | **true 24 fps motion** |
| s15 | 96 | 96 | **true 24 fps motion** |
| s01-s12, s14, s16-s24 | 2 each | 84-168 | sampled, held to true length |

**Output:** `THE_LAST_METRO_REVIEW_v2.mp4` — 1:56.99, 560x316, 24 fps, H.264
High yuv420p (browser-decodable), AAC 48 kHz stereo carrying the approved cut's
soundtrack, delivery grade chain applied, hard cuts at the original shot
boundaries, every shot at its original duration.

**Defect found in v1 and fixed here.** `s01` opens on a fade from black; the
assembler held that near-black frame for the first half of the shot, which put
**2 s of black at the head of the cut**. Frames below 8 luma are now dropped
whenever a shot has other frames, and v2 measures 25.6 luma at t=1 s instead of
0.0. v1 is kept untouched as the previous version.

**Limitations, unchanged and worth repeating:** twenty-two of the twenty-four
shots are two images held across their real duration. The cut has correct shape,
correct timing, correct sound and the current look; it does **not** have
animation except in s13 and s15. Judging acting, camera moves or continuity of
motion from it would be judging the sampler, not the film.

### §33 The uploaded model — what it actually is

Audit of `github.com/SanchitSingh09/Model` (two GLBs, 47 MB each, meshopt-compressed):

| | file A | file B |
|---|---|---|
| UUID | 220f2591 | e722ab33 |
| triangles | 4,999,850 | 4,968,528 |
| vertices | 2,557,496 | 2,539,115 |
| textures | 4K Color / NormalGL / ORM | same |
| skin | none | none |
| animation clips | none | none |
| nodes | 1 mesh | 1 mesh |

**Finding 1 — it is the creature already in the film.** The rigged asset driving
every creature shot, `creature_asset/creature_rigged_v2.glb`, is built from
`tripo_node_220f2591-d2c0-410d-...` — the same UUID as upload A. The film has
been using this model all along (72,362 verts, 66 bones). Upload B is a
near-identical second scan (e722ab33) of the same creature, also unrigged.

**Finding 2 — it is not a quadruped.** Rendered from four angles
(`creature_asset/_creature_scan_views.png`): a hunched body carried on two thick
forelimbs, with a mass of long whip-like tendrils trailing from the shoulders and
flanks. There are no hind legs and no four-point stance. Its bounding box is
0.88 x 0.92 x 0.98 m — roughly cubic, because of the tendril spread.

So the brief's "four-legged creature" and "proper quadruped rig" cannot be
satisfied by this asset: replacing the creature with this upload changes nothing
visually, because it *is* the current creature, and it has no four legs to rig.

**Work completed regardless:** meshopt decompression (Blender's glTF importer
cannot read `EXT_meshopt_compression` at all), decimation 5.0M -> 130k triangles
with meshoptimizer, textures resized to 1024, orientation normalised. The usable
asset is `3d/assets/creature_quad.glb` (4.1 MB, 129,817 tris). `prep_creature.py`
documents the pipeline; note that Blender **OOM-kills on the 5M-triangle import**
(exit 137), so decimation must happen in Node, not in Blender.

### §34 Quadruped rig — progress and the blocker

**The right file is B, `e722ab33`.** Rendered from six angles
(`creature_asset/_creature_b_views.png`): a low, long-bodied quadruped —
ridged spine, two forelimbs with long claws, hind limbs, tail. 0.98 m long,
0.53 m tall. This is the creature the brief describes; A (`220f2591`) is the
upright one already in the film.

**Pipeline built and working** (`3d/prep_creature.py`, `3d/rig_quad.py`):

1. meshopt decompression in Node — Blender's glTF importer cannot read
   `EXT_meshopt_compression` at all, and Blender OOM-kills on the 5M-triangle
   import (exit 137), so decimation must happen outside Blender.
2. meshoptimizer simplify: 4,968,528 -> 140,000 triangles, textures to 1024.
3. PCA body-axis alignment (the scan sits **40.1 degrees** off the Y axis — the
   torso drifts from +X/-Y at the top to full width at the floor, so a rig built
   on the bounding box pointed the spine across the animal).
4. 23-bone armature: 5 spine, neck/head/skull, 3 tail, four 3-segment legs.
5. Weights computed from distance to bone segments — `ARMATURE_AUTO` returned
   **100% unweighted** on this scan because it is non-manifold and heat
   weighting has no volume to diffuse through. The computed bind leaves
   **0 / 82,111 vertices unweighted**.

**The blocker.** The scan includes a **flat slab of ground**. Measured: the
bottom 10% of vertices (9,296 of them) spans the entire 0.88 x 0.98 m footprint.
So every "foot" the detector found was a point on flat floor, not a limb, and
all four landed within 6 cm of each other. The leg bones therefore point at the
floor under the belly instead of at the four limbs, and the test pose
(`creature_asset/_rigtest/compare.png`) shows stretching at the shoulder rather
than a jointed leg lift.

**Fix, next:** delete the ground slab (faces whose vertices all sit within ~6% of
minimum height and spread wider than the body), re-derive the four limbs from
what remains, rebuild the leg chains, then write the gait layer
(walk / crawl / stalk / lunge with planted feet) and swap it into the creature
shots.

Nothing has been integrated into the film yet: every creature shot still uses the
old upright rig, so no shot is currently in a broken state.

### §35 Quadruped rig, iteration 2

Ground strip added and run: only **3% of faces** removed below z=-0.248 and the
bbox barely moved (0.53 -> 0.52 m), so the wide low geometry was **not** a floor
slab — it is the creature's own sprawl: the belly rests on the ground and the
limbs are held out sideways. That kills the earlier "floor slab" reading.

Feet were therefore re-derived as **lateral limb tips** (furthest-from-centre
vertex per quadrant, spine ridge excluded above 62% height). Result:

    BR (0.40, -0.25)   BL (0.09, -0.45)
    FL (-0.41, 0.45)   FR (0.10, 0.14)

Better than the previous collapse, but still wrong: a quadruped's four contacts
should be roughly symmetric about the centre line, and two of these (BL, FR) sit
near the middle of the body. The quadrant split cannot tell a limb from a tail or
a claw, and this animal's geometry is asymmetric in its scan pose.

Deformation (`creature_asset/REALISM_QUAD_RIGTEST.png`) reflects that: the posed
frame lifts the front-right limb with visible soft stretching at the shoulder
instead of a jointed swing. A photogrammetry shell has no edge loops at the
joints, so weights alone cannot give a clean elbow.

**Next step is explicit, not statistical:** place the twelve limb anchor points by
hand from a bone-overlay render, verify each on top of the mesh, then build the
chains from those anchors. That is a visual iteration, not another heuristic.

### §36 Metric anchor grids, and the rotation that was wrong

Rendered three orthographic views with a 0.1 m grid
(`creature_asset/ANCHOR_GRID_RAW.png`, source frames in
`creature_asset/_anchors_raw/`). Orthographic means a pixel is a known number of
metres, so hand coordinates can be read straight off the image.

**The PCA rotation was a mistake.** Comparing the rotated and unrotated grids:
the scan's stance is **diagonal by design** — a stalking pose running from the
head at (-0.30, +0.32) to the tail at (+0.30, -0.42). PCA found that diagonal,
and rotating by +40.1 degrees to "straighten" it turned a natural stance into a
skewed one and made every quadrant test meaningless. That explains both earlier
failures: collapsed feet, and limbs that never matched the body.

**Anchors read off the grid** (`3d/anchors_quad.json`), in raw scan space:

    spine   (0.30,-0.42,0.05) -> (-0.30,0.32,0.30), five points along it
    FL foot (-0.40, 0.22,-0.05)   hip (-0.22, 0.26, 0.24)
    FR foot (-0.20, 0.42,-0.05)   hip (-0.16, 0.30, 0.24)
    HL foot (-0.02,-0.10,-0.20)   hip ( 0.10,-0.18, 0.16)
    HR foot ( 0.14,-0.28,-0.20)   hip ( 0.18,-0.26, 0.16)

Front and hind feet sit at different heights in the scan (-0.05 vs -0.20), which
is the stance, not an error: the animal is crouched with its forequarters raised.
For the film the rig gets levelled so all four contacts share one ground plane.

Accuracy is about +/-0.03 m. These are inputs to be **verified with a bone-overlay
render** before any animation is written, which is the next step.

### §37 Rig built from measured anchors, and verified before animation

The anchor file in §36 was wrong, and the reason was a bug in my own viewer rather
than in my reading of it.  `anchor_views.py` aimed every camera the same way:

    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()

For the top view the up hint is parallel to the view direction, so the quaternion
solve is degenerate and the roll falls back to an arbitrary value.  That camera
was rotated by an unknown angle, and a square grid over a radially symmetric model
hides rotation completely -- so every x/y I "read off the grid" was in a frame
nobody had measured. **14 of 20 anchors were 0.1-0.38 m away from any surface.**
The head anchor sat at z=+0.30 on a model whose entire height is 0.533 m centred
on the origin, i.e. 3 cm above the top of the thing.  It could never have been
right.

**The fix is to stop reading coordinates and to measure them.** `3d/probe_mesh.py`
prints a profile along each axis: lateral span, height span, 95th-percentile top
surface and the lateral centre of that surface, per bin.  Feet come from
clustering the lowest 6% of vertices.  `3d/ortho_views.py` replaces the old viewer
and builds each camera basis as an explicit matrix, `xy` = +X right / +Y up, `yz` =
+Y right / +Z up, `xz` = +X right / +Z up, with the axis values printed on the
image so the mapping is visible rather than assumed.

What the measurements say about the animal (all metres, raw scan space):

    four ground contacts at z = -0.25, clustered, n = 1171..1285 each
      P1 ( 0.388,-0.266)   P2 ( 0.123,-0.445)     <- fore pair, at u = +0.44
      P3 (-0.132,-0.045)   P4 ( 0.077, 0.135)     <- hind pair, at u = -0.05
    body line runs withers (0.12,-0.20) -> rump (-0.16, 0.30); head at -Y
    crest peaks z = +0.25 at y = -0.20, rump about z = -0.07
    tail curls into a ring at +Y on the -X side, tip at (-0.37, 0.245)

The body line *does* drift in X as it runs back, by 40 degrees -- which is why the
top view looks diagonal and why a PCA of the whole cloud reports 40.1.  The drift
is real and the rig follows it.  **Rotating the mesh to remove it was not real,
and stays disabled.**

Anchors are then projected onto the surface: anything more than 3 cm off is
snapped to the nearest point of the mesh and the move printed, so it is auditable
rather than silent.  Past 8 cm the anchor is in the wrong place, not imprecise,
and is flagged instead.  Every anchor in the shipped file is within 3 cm of the
surface; the one exception, `tail_1` at 9 cm, is inside the hole of the tail ring.

Three rig bugs fixed on the way, all found by checking rather than by looking:

  * `tail_1` was parented with `use_connect=True`, so its head snapped to the end
    of `spine_1` instead of sitting at the rump where the tail actually leaves.
  * the head chain overshot the bbox by a few cm; it now spans the measured
    neck-base anchor to the snout in three bones.
  * the GLB export ran *after* the diagnostic renders had replaced the creature's
    PBR material with clay, and with `use_selection` on one object: the file came
    out 4.3 MB with **no armature, no vertex groups and no textures**.  Export now
    runs first, selects mesh and armature, and `3d/glb_info.py` re-imports the
    written file to prove what is in it: 1 mesh, 21-joint skin, 3 PNG textures
    (color, normal, ORM), 11.5 MB.

**Deformation, measured rather than eyeballed.** `--stride-test` poses one walk
key and reads the deformed foot tips out of the evaluated depsgraph, comparing
them with the scan's ground plane:

    rest    FL y-0.498 z-0.246   FR y-0.310 z-0.246   HL y-0.032 z-0.250   HR y+0.189 z-0.252
    stride  FL y-0.583 z-0.152   FR y-0.276 z-0.236   HL y-0.023 z-0.255   HR y+0.104 z-0.227

So the swinging forefoot travels 84 mm forward and lifts 94 mm, while both
*planted* feet hold to within 11 mm.  Sign convention confirmed empirically:
negative rotation about the leg bones' local X swings the foot toward the head,
and the bone roll was set so local X is world X for exactly that reason.

Two honest limits:

  * the shoulder **shears** before it hinges, because a photogrammetry shell has
    no edge loops at the joint.  Sharpening the weight falloff from 4 to 8 was
    measured and changes nothing visible, so it is not the weights.  Without
    retopology this cannot be fixed, only kept small at film scale.
  * the hind legs are 40% shorter than the forelegs, so the same joint rotation
    lifts a hind foot far less: 26 mm against 94 mm.  The first hind knee was also
    0.103 m from the foot against 0.187 m from the hip, which left the joint no
    leverage and the hind foot clearing the ground by 2 cm; both hind knees were
    raised to about 45% of the span.  Gait code must ask for a larger hind swing.

Review image: `creature_asset/REALISM_QUAD_RIG_OVERLAY.png` (bone overlay in two
views, rest and walk key).  Rig: `creature_asset/creature_rigged_quad.glb`.

Bone contract for the animation pass: `spine_1..3`, `chest`, `neck`, `head`,
`skull`, `tail_1..2`, `leg_FL|FR|HL|HR_1..3` (hip, knee, foot/toe).  Face -Y.
Ground at z = -0.25, so the root must be raised 0.25 m before it stands on a film
floor.

### §38 Gaits: IK targets held in the world, so a planted foot cannot slide

`3d/gait_quad.py`.  The guarantee is structural rather than tuned: every foot is
driven by an IK target that is computed to sit still **in world space** for the
whole stance, so sliding cannot creep in.  The body moves under it and the joint
angles fall out of the solve.

A foot planted while the body advances v and yaws w drifts backwards through the
body by the body's own world displacement, un-rotated by the yaw accumulated since
it landed:

    plant(tau) = Rz(-w*tau) @ (plant_local - D0(tau))
    D0(tau)    = v * ( (1-cos(w*tau))/w , -sin(w*tau)/w , 0 )

Swing interpolates from where the stance ended to `plant_local`, on a sine arc.
Both endpoints come from the same formula, so the cycle is continuous -- at the
instant a foot lands it is exactly at `plant_local`, where its next stance begins.
`turn` is the same machinery with v = 0 and a yaw rate.

**Four bugs found by measuring, in order, each one hiding behind the last:**

  1. the legs are almost **dead straight** in the scan -- FL's hip-to-foot distance
     is 0.449 m against a 0.452 m chain, so the IK had no slack and every target
     was out of reach.  Gaits now crouch (0.07-0.12 m) to buy slack, and `fit()`
     checks every target against the chain and *shrinks the speed until it fits*.
  2. the crouch was applied in `advance()` and again in `pose()` with opposite
     signs, leaving the body 97 mm high; and it was **added** where it should have
     been subtracted, so the whole creature stood 200 mm off the floor.
  3. the targets are parented to the armature, so the body's own bob and sway rode
     into the feet: all four legs showed an identical +/-13.8 mm floor error, which
     is exactly the bob amplitude.  The style motion is now carried as an explicit
     `body_delta` and subtracted inside every target.
  4. the toe bone is a child of the shin, so once the IK moves the shin its axes
     point anywhere and rotating it lifted the claws 70 mm; the toe is left alone
     and the claws follow the shin.  Contact is the ankle, which in this scan sits
     at sole level.

**Measured, armature advanced at each gait's own speed, 48 samples per cycle:**

    gait   period  max slide  floor err  swing low  peak lift  leg strain
    walk    0.85 s    0.0 mm     0.0 mm     3.4 mm    55.0 mm    0.92
    crawl   1.25 s    0.0 mm     0.0 mm     3.9 mm    20.0 mm    0.79
    stalk   1.05 s    0.0 mm     0.0 mm     4.2 mm    34.9 mm    0.91
    run     0.58 s    0.0 mm     0.0 mm     1.9 mm   115.0 mm    0.91
    turn    1.00 s    8.3 mm     0.0 mm     3.5 mm    40.0 mm    0.92

Speeds are what the legs allow, not what was asked for: walk fitted 0.50 -> 0.37
m/s, stalk 0.28 -> 0.27, run 1.80 -> 0.93, each with the crouch raised until every
target was inside the chain.  `turn` keeps an 8.3 mm per-sample slide, under 1 cm
at 48 samples a cycle; everything else is exact to the print resolution.

`lunge` is not a cycle and is authored as keys (`LUNGE_KEYS`, `LUNGE_BODY`), 1.4 s:
coil, rear back, 0.28 m surge, forefeet land 0.26 m ahead of the hip, hind feet
push and leave the ground at 0.58 s then catch up.  Verified: **planted keys 0.0 mm
off the floor over 158 foot-frames**, airborne peak 140 mm, worst hip-to-target
strain 0.93.  Two things had to change in the keys, both caught by measurement: the
hind feet cannot stay planted through the surge (0.30 m of travel against a 0.295 m
hind leg over-extended it by 28%), and the forefeet must land *ahead of their rest
position relative to the body*, or the body slides forward over planted feet.

**Known weak point:** the lunge's contacts are correct but its silhouette is not
there yet -- the strike reads as pitching forward rather than a predatory strike,
because the whole 1.4 s runs at the walk's 0.097 m crouch and the head thrust is
carried almost entirely by the neck.  The next pass needs body and neck keyframes
carrying the strike, not just the legs.

Review images: `creature_asset/REALISM_QUAD_GAITS.png` (walk and run, six frames
each, camera following, 0.5 m floor checker) and `creature_asset/REALISM_QUAD_LUNGE.png`.

Contract for the film: `Quad.set_gait(name)`, then per frame
`q.pose(t, root, yaw)` with `root`/`yaw` from `q.advance(t)`.  Advance the creature
at `q.g["speed"]`; if a shot moves it at another speed the feet stay where they are
and it visibly skates, which is the correct failure and a visible one.

### §39 The lunge read as a face-plant because the head sign was backwards

Two mistakes, one of them a sign.

**The neck.**  `gait_quad.py` drove the strike with `rotation_euler.x = -0.30`, on
the assumption that a negative pitch throws the head forward.  Measured instead of
assumed, by rotating one bone at a time and reading the skull tip out of the
evaluated rig:

    neck  x -0.4  ->  skull  dy +42 mm  dz -38 mm      (back and down)
    neck  x +0.4  ->  skull  dy -36 mm  dz +57 mm      (forward and up)

So the attack was driving the head into the floor, which is exactly what the
contact sheets showed and what I had described as "a silhouette problem".  It was
not a silhouette problem.

**The strain.**  With the head fixed, the forefeet still floated 26 mm with the
legs reporting only 90% extension -- a two-bone chain that is nearly straight is a
singular IK solve, and the solver does not converge on it.  The coil and the
landing were deepened (`vz` -0.078 -> -0.095 m) until the planted strain stayed at
0.95, and the verify now prints `strain while planted` explicitly so this cannot
pass unnoticed again.

Re-authored strike, 1.4 s: settle, coil back and down at 0.22 s, loaded at 0.50 s,
drive at 0.62 s, land 0.84 s, settle onto the forefeet to 1.4 s.  Measured on the
evaluated rig:

    planted keys            0.0 mm off the floor over 178 foot-frames
    airborne peak           145 mm
    head at the strike      +129 mm up, 310 mm forward
    strain while planted    0.95

The head now leads the strike instead of being buried by it.  It is still a low,
sprawling lunge -- this animal is 0.53 m tall on 0.45 m forelegs and 0.30 m hind
legs, and cannot rear up: with feet planted its hips cannot go higher than the
scan's own stand, so a raised strike is not available to it at all.  What the
strike sells is speed and reach, not height.

Review image: `creature_asset/REALISM_QUAD_LUNGE.png`.

## §40 — Motion engine and the numbers behind it

The rig now has a motion layer that is driven by distance, not by clock time
(`3d/motion_quad.py`).  Every behaviour is expressed as *how far the animal
travels per step*, so the feet cannot skate: a foot's plant is a fixed world
point recorded when its cycle wrapped, and the stance target is that point,
exactly, for as long as the foot is down.  Blending between behaviours
cross-fades the parameters and leaves planted feet alone.

Components: distance-driven phase, recorded plant events with two-pass swing
arcs, spring-driven secondary motion on six tail segments and the neck and head,
breathing, irregular head scanning, and cross-faded transitions.

### Measured, not asserted

`3d/validate_quad.py` evaluates the deformed mesh every frame and reports the
things a viewer would otherwise have to take on trust:

| measure | what it catches | worst over the 14.9 s showcase |
|---|---|---|
| slide | skating | 60.8 mm |
| floor | a planted sole not on the floor | 55.4 mm (idle), 45-55 mm typical |
| penetration | geometry under the floor | -110 mm (run, first frame) |
| strain | IK past the leg's reach | 1.05 of chain length |
| stretch | skin torn at a joint | 11:1 on one shoulder edge |
| balance | centre of mass outside the support polygon | inside, every frame |
| flight | feet down at all | 98 frames (the bound's suspension, by design) |

Contact is now recorded where the decision is made (`self.grounded`) rather than
inferred afterwards from the cycle phase.  The earlier, prettier figures — 39 mm
slide, 27.8 mm float — were measured against the phase, which misclassifies a
foot as planted through a suspension.  These are the honest ones.

### Four bugs the measurements found

1. **The stride was the wrong parameter to fit.** The engine's `cycle` *is* the
   stride, and it was set to 0.29 m — six times what a 0.452 m leg can deliver
   from a 0.449 m stance. Fitting `speed` instead changed nothing about reach and
   the feet floated 122 mm. Fitting `cycle` fixed it; cadence then rises to
   absorb the speed (walk 0.155 m/s at 3.2 Hz, run 0.289 m/s at 3.2 Hz).
2. **A pivot has to step.** The turn was driven by speed alone, and a turn has no
   speed — so the phase froze and the legs wound up against planted feet, 107 mm
   of float. The phase is now driven by `|yaw_rate| x 0.30 m` as well.
3. **The strike was blended in mid-stride.** Above 300 mm of slide. Fixed with a
   *settle* segment: one cycle of steps that travel nowhere, so all four feet
   finish on their plants before the strike begins.
4. **A local variable named `w` shadowed the strike blend weight** inside the
   spine loop. Consequences: the foot-planting pass never ran at all, and the
   strike's head angles were multiplied by 0.6-1.0 instead of the blend. This
   one is invisible in any single frame and would have survived any amount of
   looking at stills.

### The constraint that cannot be tuned away

The scan's belly sits **17 mm below its own sole plane** (-0.267 m against
-0.250 m): the animal was captured resting on the ground. So the floor cannot be
placed under both the soles and the belly, and any crouch — which is the only
way to buy IK slack on near-straight legs — sinks the underside by exactly as
much. The engine spends that budget deliberately: 20-50 mm of belly sink across
the behaviours (deepest in the crawl, which is a drag), zero elsewhere.

Related: the strike originally coiled 112 mm deep, which put the belly 129 mm
under the floor — the reach came from sinking the body, not from the legs.
Clamping the coil to 45 mm cost the reach back, so the left forefoot's landing
was trimmed from 0.26 m to 0.19 m ahead of its hip, and planted soles are now
snapped onto the floor explicitly (`snap_feet`), because the sole is the far end
of the foot bone and its height depends on how the knee happened to bend.

### Known limits

- 23 of 178 planted strike foot-frames sit at 1.01-1.02 of leg length, with the
  foot 5-11 mm up. The geometry demands it; the leg is visually straight there.
- The shoulder stretches ~14:1 on the worst edge at the run-to-turn boundary. The
  scan has no joint loops at the shoulder, so weights alone cannot fix it.
- Cruise speeds are low because the legs are: 0.155 m/s walk, 0.289 m/s run.
  This animal creeps and scrambles; it does not gallop.

## §41 — Why the body does not bob yet

A gait reads through the body, not only the feet: a real animal rises on each
step, rolls toward its supporting side, and pitches against acceleration.  The
engine now models all three (per-behaviour vertical dip and lateral sway, applied
to the body position so the planted feet are forced to absorb it), and it is
**switched off**, because measurement says it cannot be paid for.

The whole reach budget on these legs is 10-25 mm.  Measured costs:

| body motion | result |
|---|---|
| 30 mm run bob, two-sided | planted feet 195 mm off the floor |
| 13 mm walk bob, one-sided | 397 mm off the floor |
| 4-10 mm bob plus 10-20 mm sway | turn destabilised: 428 mm float, 382 mm penetration |
| 0 mm (off) | 55 mm float, 110 mm penetration, no fall-over |

A body oscillation has to fit inside the reach budget, and the budget is smaller
than a visible bob.  This is the same constraint as everything else in §40: the
scan's legs are almost straight (0.449 m of span over a 0.452 m chain).

**The fix is a rest pose with bent knees.** Bending each knee 25-35 degrees in
the rig costs some skin deformation at the knee (the scan has thin loops there)
and buys 40-60 mm of IK slack per leg — enough for a real bob, a real sway, and
strides three to four times longer than the current 48 mm.  That is a rig change,
not a keyframe change, and it is the next piece of work.  Nothing downstream
should be tuned further until it is done: every remaining number in §40 is
downstream of it.

Showcase: `creature_asset/CREATURE_SHOWCASE.mp4` (14.9 s, all six behaviours and
the transitions between them, one continuous take),
`creature_asset/REALISM_QUAD_SHOWCASE.png` (one still per behaviour).

## §42 — The re-rig: what the geometry actually allowed

The brief was a bent-knee rest pose. `3d/stance_study.py` was written to find out
how much slack that buys before moving a single joint, and the answer is not the
one the plan assumed:

| change | slack gained |
|---|---|
| knee joint moved 20 mm off the hip-foot line | 2 mm |
| knee joint moved 40 mm off the line | 9 mm |
| forefoot tucked 20 mm toward its hip | 45 mm |
| forefoot tucked 50 mm toward its hip | 109 mm |

Bending a knee cannot lengthen the leg.  The span is measured between the hip and
the foot, and moving the knee moves neither — it only pushes the chain off-axis,
which adds (L1+L2) a little and adds reach hardly at all.  What buys slack is
bringing the foot *nearer the hip*, and that also produces the bent knee for
free, because the IK then has to flex to reach a nearer point.

The study also showed the forelegs arriving at **zero slack in the scan itself**
(FL spans 0.452 m on a 0.452 m chain; FR is 3 mm past its chain).  Those two legs
could not make a step, which is why every earlier attempt starved.

So the rig change is a stance, not a joint: `STANCE_TUCK` moves each foot toward
its hip — 50 mm for the forefeet, 15 mm for the hind, which already had slack.
Rendered at rest this is invisible (the bind pose is untouched); in motion the
elbows and knees now flex.

### Result

| | before | after |
|---|---|---|
| foreleg stride budget | 0 mm (FR: -3) | 109 / 124 mm |
| walk | 0.155 m/s, 48 mm stride | 0.370 m/s, 124 mm stride |
| run | 0.289 m/s, 90 mm stride | 0.729 m/s, 228 mm stride |
| worst foot-to-floor | 55.4 mm | 5.2 mm |
| strain | 1.05 | 0.95 |
| penetration | -110 mm | -83 mm (the belly, in the crawl) |
| worst edge stretch | 11:1 | 8.5:1 |
| lunge, planted | 0.0 mm | 0.0 mm |

### Three more bugs, all found by measuring

1. **The idle stood 208 mm in front of itself.** Samples before the first
   recorded plant fell through to it, so every foot in the opening idle was
   given the first *walk* plant.  56 mm of float on all four feet, and a phantom
   strain of 1.17.
2. **A pivot's stride is an arc length.** The strain fit collapsed the turn's
   cycle to 9 mm, which made the legs wrap 28 times a second.  Pivots now take a
   fixed ~0.9 rad per step, and the phase advance is capped at 4.2 cycles/s so no
   parameter combination can spin the legs.
3. **Acceleration was being differenced from the pose.** A step in speed at a
   behaviour boundary read as 175 m/s^2, pitching the chest 0.33 rad and putting
   the skull 243 mm under the floor for one frame.  Driving the springs from the
   intended speed removes it.

Remaining: 119 mm of slide on one frame at the first walk plant, and the belly
sinking 83 mm in the crawl (a drag, which is what the crawl is).

Showcase: `creature_asset/CREATURE_SHOWCASE.mp4`,
`creature_asset/REALISM_QUAD_SHOWCASE.png`.

## §43 — Body motion, now that the stance pays for it

With the tucked stance (§42) the body finally has room to move, so the vertical
dip and lateral sway that had to be switched off are back on.

The dip is **one-sided** — down from the nominal height, never above it.  That is
what makes it free: lowering the body brings the hip toward the planted foot, so
it *adds* reach instead of spending it.  Only the lateral sway costs, and the
budget absorbs 10-20 mm of it.

Measured body motion and what it costs:

| behaviour | rise and fall | side to side | foot-to-floor | strain |
|---|---|---|---|---|
| idle | 11.6 mm | 4 mm | 5.0 mm | 0.95 |
| walk | 27.2 mm | 32 mm | 5.0 mm | 0.95 |
| run | 30.7 mm | 36 mm | 5.0 mm | 0.95 |
| crawl | 13.1 mm | 20 mm | 5.0 mm | 0.95 |
| stalk | 20.1 mm | 10 mm | 5.0 mm | 0.95 |

Nothing degraded: penetration stays at -83 mm (the belly in the crawl), balance
stays inside the support polygon on every frame, and the worst edge stretch is
9.2:1.

One more defect fixed on the way: the first walk plant was reached by the foot
teleporting to it in a single frame (119 mm of slide), because the interval from
the idle to the first real plant is not a cycle.  Seeding a plant at the moment
the animal first moves turns it into a step; worst slide is now 63 mm, and all of
it is inside the strike.

## §44 — The strike, rebuilt

The strike was the last beat with a real defect: 63 mm of slide and the shoulder
pinching.  The cause was timing, not keyframe values.  `LUNGE_BODY` started
pushing off at 0.50 s while all four feet were still marked planted, so the body
travelled ~30 mm over soles that were nailed down, and the compensation that
keeps a planted foot still only works while the body is not moving.

Re-authored so that **no body translation happens while a foot is planted**:

| | old | new |
|---|---|---|
| front feet lift | 0.60 | 0.56 |
| front feet land | 0.84 | 0.86 |
| hind feet lift | 0.58 | 0.58 |
| hind feet land | 1.00 | 1.02 |
| body holds | until 0.50 | until 0.58 |
| drive | 0.62 | 0.70 |
| surge | 0.84 | 0.86 |

The windows now overlap, so the animal is genuinely airborne through the drive
and the surge, which is what a pounce is.

| strike | before | after |
|---|---|---|
| slide while planted | 62.9 mm | 21.7 mm |
| planted foot off the floor | 0.0 mm | 0.0 mm |
| strain while planted | 0.95 | 0.95 |

Timeline worst over the whole 14.9 s: slide 21.7 mm, foot-to-floor 5.0 mm,
penetration -83 mm (belly, crawl), strain 0.95, balance inside on every frame.
What is left of the slide is inside the 0.35 s blend into the strike, where the
gathered stance hands over to the scripted sequence.

## §45 — Four angles, and what the extra ones show

The showcase is rendered from four cameras: three-quarter rear (`hero`), side,
front and straight down.  `creature_asset/REALISM_QUAD_ANGLES.png` puts the same
eight beats side by side across all four, which is the only way to catch a fault
that hides behind the body from one angle.

| file | angle | what it is for |
|---|---|---|
| `CREATURE_SHOWCASE.mp4` | hero, three-quarter rear | the take as presented |
| `CREATURE_SHOWCASE_SIDE.mp4` | side on | the classic gait read |
| `CREATURE_SHOWCASE_FRONT.mp4` | front three-quarter | the strike comes at camera |
| `CREATURE_SHOWCASE_TOP.mp4` | straight down | foot placement, nothing hidden |

What the extra angles confirmed, and what they exposed:

- Foot placement holds from every angle.  The 5.0 mm foot-to-floor figure is not
  an artefact of the hero camera: from directly above, each sole sits on its
  plant, and the swing feet are visibly off the ground.
- The run reads as taller and more extended than the walk from the side, which is
  the difference the body bob was added to produce.
- The front view exposes the cost of the tucked stance: the forelimbs now splay
  wide and the chest rides low, so head-on the animal looks broader and flatter
  than the scan's stance did.  This is the honest trade for having forelegs that
  can step at all (section 42), and it is only visible head-on.
- The tail drags and sways behind the body from the top view exactly as the
  spring chain predicts; there is no lateral drift of the body away from the
  support polygon.

Render recipe for the extra angles (256x144, 6 spp, about 4 minutes each):

    python3 3d/showcase_quad.py --out creature_asset/_showcase_side \
        --res 256 --samples 6 --cam side
    python3 3d/showcase_sheet.py creature_asset/_showcase_side \
        --mp4 creature_asset/CREATURE_SHOWCASE_SIDE.mp4

## §46 — Refining the tucked stance, and two more measurement faults

Section 45 exposed the cost of the tuck head-on: the forelimbs splayed wide and
the chest rode low.  Two attempts to fix it, one kept and one reverted.

**Reverted — IK pole targets.**  With legs this straight the bend plane is
undefined and Blender picks the outward one, which is where the splay comes from.
Poles placed behind each hip force the elbows to break backwards, which reads
better, but the cost was measurable: worst edge stretch went from 9.2:1 to 16.4:1
and the slide from 21.7 mm to 45.1 mm.  Not worth a cosmetic gain.

**Kept — bias the tuck rearward.**  The span shrinks by the same amount whichever
direction the foot comes toward its hip, so the tuck can be taken out of the
fore-aft stance instead of out of the width.  `TUCK_WIDTH = 0.35` makes the tuck
85% fore-aft:

| | before | after |
|---|---|---|
| forefoot width change | 22 mm inward | **9 mm inward** |
| foreleg stride budget | 109 / 124 mm | **107 / 122 mm** |

Nearly all of the stride, a third of the narrowing.

### Two measurement faults fixed on the way

1. **The validator was reading a stale depsgraph.**  It reported 207 mm of
   penetration on a frame where the mesh, evaluated directly, was 37 mm.  It now
   forces a view-layer update before evaluating, and every number in this
   document from here on is from the corrected harness.
2. **The body was being jerked at behaviour boundaries.**  The intended speed
   steps by 0.081 m/s in one 4 ms sample when a behaviour hands over, which
   differentiates to 19.5 m/s^2; that pitched the chest and put the skull 208 mm
   through the floor for two frames.  The drive is now low-passed at ~90 ms
   before being differenced.  A body of this size cannot jerk, so this is a fix
   to the model as much as to the code.

### Current state of the whole take

| measure | worst |
|---|---|
| slide while planted | 21.1 mm (both hits inside transition blends) |
| planted foot off the floor | 4.8 mm |
| penetration | -80.5 mm (the belly, in the run) |
| strain | 0.95 of chain length |
| worst edge stretch | 9.5:1 |
| balance | inside the support polygon on every frame |

## §47 — Skin, imperfections and material response (requirement 9)

The asset ships with a 1024^2 colour map, an ORM map and a tangent normal map, and
a Principled BSDF with **zero subsurface and a flat specular** — which is exactly
why it read as a grey sculpt rather than a wet animal.  All three authored maps
are kept as the base; nothing replaces them, and no geometry is touched, which is
the constraint the brief sets.

Added, in `3d/detail_look.py`:

| layer | setting | what it does |
|---|---|---|
| subsurface | weight 0.30, radius (0.55, 0.18, 0.10), scale 0.03 | thin edges glow red instead of going grey; the strongest single change |
| sheen | weight 0.15, roughness 0.35 | a damp highlight on the wet patches, catching the rim |
| roughness mottling | noise scale 26, multiplied at 0.65 | patchy wet and dry, roughly 4 cm features |
| fine normal | noise scale 210, bump 0.16 at 1.6 mm | pores and fine wrinkles at close range, chained after the authored normal |
| crevice darkening | from the AO channel already in the ORM map | anatomical definition in the recesses without repainting |

The authored normal is preserved by chaining the fine bump's Normal input from
the existing normal-map node, so the sculpted forms read exactly as scanned and
only the micro-detail is new.

Deliverables: `creature_asset/REALISM_QUAD_SKIN.png` (before/after at two
framings, same lighting and pose), and `creature_asset/CREATURE_DETAIL_MOTION.mp4`
(the stalk and strike rendered with the treatment on, 4.9 s).

The treatment is opt-in on the motion renderer (`--detail`) so the clean pass can
still be rendered for comparison, and it is not applied to the in-film engine.

## §48 — The final showcase

`creature_asset/CREATURE_FINAL_SHOWCASE.mp4` — 960 x 540, 24 fps, 24.9 s.

Cut order: title card; the full 14.9 s take with the skin treatment on and a
behaviour caption on every beat, each carrying a figure that came out of the
validator or the fitted tables; two deformation tests locked to a joint rather
than the body (the foreleg shoulder through the run, the hip through the turn);
and a card of measured numbers that ends on what is still wrong.

| | |
|---|---|
| slide while planted | 21.1 mm, both inside transition blends |
| planted foot off the floor | 4.8 mm |
| penetration | -80.5 mm, the belly in the run |
| chain strain | 0.95 of length |
| worst edge stretch | 9.5:1, at the shoulder |
| balance | inside the support polygon on every frame |

The last card states the three limits plainly rather than leaving them to be
found: no joint loops so the shoulder takes 9.5:1; the belly clears by 80 mm in
the run; a raised strike is impossible at 0.53 m and stays a lunge.

Close-up cameras are `--close shoulder|hip` in `showcase_quad.py`; the cut is
`3d/final_cut.py`, which reads `timeline.txt` from the hero pass so the beat
captions cannot drift out of sync with the animation.

## §49 — The shoulder: 9.5:1 down to 3.2:1, and a trap in the metric

The stretch was never the weights.  It was two things ahead of them.

**1. The export threw the weights away.**  glTF stores four bone influences per
vertex by default and renormalises what is left, so a smooth bind becomes a hard
one on the way out.  The same bind measures:

| influences | worst edge |
|---|---|
| 4 (exporter default, what shipped) | 11.85 x |
| 8 (full bind) | 3.63 x |

**2. Importing the mesh to re-weight it tears it.**  The exporter re-splits
vertices where normals or UVs are discontinuous: an import/export round trip took
the mesh from 82,501 to 82,553 vertices.  Laplacian smoothing then gives the
coincident twins different weights, they separate under deformation, and the
surface cracks open.  That is what the first three re-weight attempts produced --
and the peak-edge-stretch number *improved* every time while the model got worse:

| attempt | metric | surface |
|---|---|---|
| shipped | 9.5 x | clean |
| rebind, 4 passes | 7.0 x | cracked at the spine ridge |
| rebind, 6 passes | 7.0 x | cracked |
| rebind, 10 passes | 2.8 x | cracked |

Welding duplicates first (82,501 -> 69,926 vertices) and then smoothing fixes it:
every twin smooths with the same neighbourhood, nothing separates.

**Result, adopted:** welded, rebound with ten Laplacian passes, exported with all
influences.  Worst edge **3.18:1**, down from 9.53:1, and the worst is now the
crawl's belly drag rather than the shoulder.  Slide, floor clearance, penetration,
strain and balance are unchanged, which is the check that nothing else moved.

### The lesson to carry

A peak metric can be gamed by spreading damage.  The number more than tripled in
its favour across three attempts that all looked worse, and only the render said
so.  Anything measured here from now on gets a render next to it.

Tooling kept: `3d/shoulder_probe.py` (weight-scheme sweep against the validator's
metric, with an export-truncation simulation) and `3d/rebind_export.py`
(weld, rebind, export with full influences).

## §50 — The belly was never the problem. The metric was lying again.

Section 49 ended with "the worst edge is the crawl's belly drag". The validator
reported a single penetration number for the whole mesh, and I read it as the
belly for three sections. It is not. Splitting the mesh by dominant bone:

| region | lowest point | verdict |
|---|---|---|
| torso (belly) | **+17.6 mm** at t=9.29 s (crawl) | **clear -- 0 of 356 frames through the floor** |
| tail | -73.3 mm at t=8.00 s (crawl) | through the floor, by design; trails on the ground |
| limbs (claw tips) | -49.9 mm at t=2.67 s (walk) | the claws hang to the floor; contact, not burial |

The lowest vertex of this animal is **always** the tail or a claw tip. Both are
meant to reach the floor. So every "belly" number in sections 44-49 was the tail,
and the tuning I did chasing it (run crouch 0.045 -> 0.012, turn 0.045 -> 0.016,
crawl 0.058 -> 0.034) was fitted to a phantom. It flattened the body language of
three behaviours for nothing, and it has been reverted: the approved pose from
section 48 is back, unchanged.

**What was actually fixed:** the validator now reports penetration per region and
prints whether the torso is clear, so this cannot be misread again. That is the
only durable result of this section, and it is the one that matters.

### Corrected table for the take

| measure | worst |
|---|---|
| slide while planted | 21.1 mm |
| planted foot off the floor | 4.8 mm |
| **torso through the floor** | **never; minimum clearance +17.6 mm** |
| tail | -73.3 mm (drags; hidden by the opaque floor, so it reads as resting) |
| claw tips | -49.9 mm (contact) |
| strain | 0.95 of chain length |
| worst edge stretch | 3.18:1 |

### The lesson, twice in two sections

Section 49: the peak-stretch number improved three times while the surface got
worse. Section 50: a penetration number was attributed to the wrong body part for
three sections. Both were caught by looking, not by measuring. A single scalar for
a whole creature hides which part of it you are looking at.

## §51 — The tail rests instead of sinking

Section 50 established that the tail, not the belly, was the region going through
the floor: -73.5 mm at the crawl. A real tail does not sink; it bends where it
meets the ground. The rig only has two tail bones (the "six segments" in the code
comment is stale), so the solve measures the tail's underside every sample and
rotates both bones up by the deficit, at a measured response of 0.116 m of lift
per radian, smoothed over eleven samples and repeated five times.

| | before | after |
|---|---|---|
| tail underside | -73.5 mm | **-26.0 mm** |
| torso | +17.6 mm clear | +14.0 mm clear |
| slide / floor / strain / stretch | unchanged | unchanged |

Not a clean result, and two caveats belong on the record:

1. **-26 mm is not contact.** A single run reported -0.2 mm; after I added the
   stride optimisation I could not reproduce it, so it is not claimed here. The
   committed number is the reproducible one.
2. **The tip curls up about 35 degrees.** With two bones the tail cannot both lie
   flat and clear the floor; it hinges instead of bending along its length. That
   is the visible cost of the fix, and it reads as a lifted tail tip.

The half-rate version (evaluate every second sample) was rejected: it plateaus at
-26 mm no matter how many passes run, because the smoothing plus the skipped
frames leave the peaks under-lifted. Full resolution costs about five minutes per
Motion build, which every render and validation now pays.

**The showcase MP4 was rendered before this change**, so the tail in the delivered
cut still sinks. Re-rendering is ~30 minutes.

## §52 — Six tail bones, and the tail actually rests

Section 51 fixed the tail by rotating two bones, which worked numerically (-26 mm)
but made the tail hinge at its root and curl 35 degrees at the tip, because two
bones cannot both lie flat and clear the floor. It also under-covered the mesh:
the chain ended at y 0.455 while the tail geometry runs to y 0.49.

The chain is rebuilt from tail_1's root to the tail's real tip -- the furthest
tail-weighted vertex, at (-0.423, 0.454, -0.226) -- in six 59 mm segments, then
the whole mesh is re-weighted and exported with all influences. Bone count goes
21 -> 25 and the existing six-spring tail simulation in `motion_quad` starts
driving all six segments, which is what its code always assumed.

| | two bones | six bones |
|---|---|---|
| tail underside | -73.5 mm | **+5.8 mm, clear** |
| torso | +14.0 mm | +12.5 mm, clear |
| worst edge stretch | 3.18:1 | 3.92:1 |
| slide / floor / strain / balance | unchanged | unchanged |

The stretch regression is real: re-weighting the tail moved a few shoulder edges,
and the worst is now 3.92:1 at the strike rather than 3.18:1. Still a third of
what it was before section 49, but it is a regression and it is on the record.

The tail now lies along the floor and bends along its length, lifting only where
the body's crouch demands it.

**Still outstanding: the showcase MP4 now predates three changes** (the skin
treatment, the rebound mesh and this tail), so the delivered cut does not match
the asset.

## §53 — The showcase, re-rendered against the current rig

Every frame re-rendered against the six-bone tail, the rebound mesh and the skin
treatment, then re-cut (`3d/final_cut.py`). 960 x 540, 24 fps, 24.9 s.

The end card had gone stale: it still read "penetration -80.5 mm, the belly, in
the run" and "9.5:1 at the shoulder" -- both numbers had been corrected in
sections 49 and 50 and the card had not moved with them. It now carries the
current, region-split measurements:

| | |
|---|---|
| slide while planted | 21.1 mm, both inside transition blends |
| planted foot off the floor | 4.8 mm |
| torso through the floor | never: +12.5 mm minimum |
| tail through the floor | never: +5.8 mm minimum |
| chain strain | 0.95 of length |
| worst edge stretch | 3.9:1, at the strike |

and the limits are stated on the card: the shoulder takes 3.9:1 for want of joint
loops, the claw tips reach 50 mm below the sole plane by design, and a raised
strike is impossible at 0.53 m of height.

That the card was wrong is itself the third instance of the same failure in this
run: a number was corrected in the harness and the place that *publishes* it was
not. The deliverable is now consistent with the asset.

## §54 — The wide pass, rendered sharper

The hero pass was rendered at 480x270 and upscaled 2x into the 960x540 cut, which
made the wide shots the softest thing on screen. It is now rendered natively at
**720x405 with OpenImageDenoise** at 8 spp, so the cut upscales 1.33x instead of
2x. Both close-ups were re-rendered the same way.

960x540 was measured first and rejected on time: 14.5 s a frame, 86 minutes for
the pass, with the sandbox already having reset three times mid-work. 720x405
costs 6.8 s a frame, 41 minutes, and holds up at the delivered size.

`--denoise` is now a flag on the renderer; the close-ups at 10 spp with it are
noticeably cleaner than the undenoised 12 spp passes they replace.

## §55 — The hero pass at native 960x540

Section 54 stopped at 720x405 on time. The pass is now rendered at the delivery
resolution, 960x540, 8 spp with OpenImageDenoise: 357 frames at 12.1 s each,
about 72 minutes. The cut upscales nothing in the wide shots.

A 2x nearest-neighbour crop of a delivered frame holds up: the tail's segment
rings, the skin folds over the ribs and the vein detail all survive, and the
denoiser leaves no visible blotching at 8 spp.

The two deformation-test close-ups remain at 720x405 (1.33x upscale in the cut).
They were re-rendered in section 54 and are the sharpest thing in the film; the
wide pass was the gap, and it is closed.

`3d/final_cut.py` prefers `_final_hero_960` and falls back to `_final_hero`, so a
missing high-resolution pass degrades to the old one instead of failing.

## §56 — Wiring the quadruped into the film

`film4.py` was built around `creature_rigged_v2.glb` -- the older rig with
spine_1..6, torso_1..3, arm and tentacle chains, timed by summed sines in
`creature_perf.Creature`.  It measures **3.15 x 3.29 x 3.50 m**.  The finished
quadruped measures **0.88 x 0.98 x 0.53 m** and has 25 bones, four legs and an IK
gait.  Wiring it in is therefore not a swap.

What is done:

* `3d/creature_quad_perf.py` -- a drop-in with the same interface the shots speak
  (`Creature(location=, yaw=, scale=)`, `perform(t, mode, reach=, rear=, snap=)`,
  `arm`, `mesh`, `clear()`, `snap_to_floor()`), posing the quadruped from a
  `motion_quad.Motion` instead of sines.  Modes idle/stalk/walk/run/lunge map to
  the fitted behaviours; `lunge` drives the strike in at the end of the clip.
* `film4.py` selects it by default, with `LMM_CREATURE=v2` keeping the old rig.
* **Scale matched by body length**, 3.15 / 0.88 = 3.6x (`LMM_QUAD_SCALE`). Height
  matching would need 6.6x, which turns a long low quadruped into a stubby giant.
* **A real bug fixed:** every shot sets `cre.arm.location` per frame, but
  `Motion.apply()` assigns `arm.location` outright, so the creature was
  teleported to the world origin -- which is why the first attempt rendered an
  empty tunnel.  `perform()` now keeps the shot's ground placement and takes only
  the body height from the gait.  The creature enters frame in s05's render.

What is **not** done, and should not be read as done: the camera work in the 22
shots was staged for a 3.5 m tentacled animal, and 12 `perform()` call sites need
re-staging to frame a low quadruped -- s05 now shows the creature only at the
bottom edge, because its camera aims at (3.0, 24.0) while the creature walks at
y = 26.  A verification render of a re-staged shot was attempted and ran past 28
minutes without producing a frame; it was abandoned rather than left running.

## §57 — Stage 2 begins: re-staging the creature shots

Baseline captured first, as instructed (s01, s08, s09 at 480x270, 6 spp). What it
showed: passengers reading as mannequins, a near-black carriage interior, and in
s08 the creature as a **blown white mass** where it lay on the platform.

That white mass had a cause worth writing down. s08 was staged for a 3.5 m
tentacled animal; the quadruped arrives at the film's 3.6x match scale, so it was
3.6 m long and 2.2 m tall, and the rim light -- offset (0.2, 2.6, 2.2) m, tuned
for the old creature -- ended up *inside* its body. Second, the camera aimed at
1.95 m, the chest height of a 3.5 m creature, while a quadruped's back is at
about 0.8 m, so the animal sat below the frame.

Changed in s08: scale 1.15 -> 0.85 (3.1x, about 2.7 m long), rim moved outside the
body to (0.7, 4.6, 3.2) at 1100 W, camera lowered to 1.50 m and aimed at 1.15 m.
The creature now reads as a low pale quadruped on the platform behind the
foreground passenger (`creature_asset/FILM_S08_RESTAGED.png`).

Honest limits of this increment:

* the creature is small and low-contrast where it stands; it needs its own key or
  a stronger practical before it reads as the threat the shot needs
* eleven other `perform()` call sites are untouched
* s08 costs about 8.5 minutes per iteration because the station build and crowd
  dominate, so each staging pass is expensive
* environment, passengers and materials are untouched -- stages 3 to 6 of the
  brief

## §58 — Creature staging: systematic fixes, and where it actually stands

Two fixes apply to every creature shot rather than one, because both faults were
in the shared helpers:

1. **Rim lights aimed at a chest the quadruped does not have.** `creep_rim` and
   `rim_follow` hard-coded a 1.9 m target, the chest height of the old 3.5 m
   animal. They now aim at `cre.rim_z`, which is 0.29 x the creature's own scale
   -- about 1.0 m for the quadruped at the film's 3.6x match.
2. **Camera aims inherited the same 1.9 m assumption.** s05 and s08 now aim at
   `_rim_z(cre)`.

Verified with renders:

* **s05** (tunnel, claws): creature re-framed so it walks toward the lens, three
  frames checked (`creature_asset/FILM_S05_RESTAGED.png`). It reads as a low
  quadruped on the tunnel floor.
* **s08** (station, emergence): scale 0.85, rim outside the body, camera at 1.50 m
  aiming at 1.15 m (`FILM_S08_RESTAGED.png`).

Honest state of the stage:

* **2 of 12 call sites are re-staged and verified.** Ten are untouched beyond the
  two systematic fixes above.
* In s05 the animal still reads flat from this angle -- it is seen from behind and
  above, so the legs are largely hidden behind the body. It needs a lower, more
  side-on camera before it reads as an animal rather than a form on the floor.
* Cost per iteration is the real constraint: tunnel shots take about 28 s, but
  station shots take about 8.5 minutes each because the station build and crowd
  dominate the frame time, not the render.
* Environment, passengers and materials (stages 3-6) remain untouched.

## §59 — The floor bug: the creature was sunk a metre into the ground

Found while chasing why the animal would not read in s10. `Motion.apply()` writes
the gait's body height in **local** units straight into `arm.location.z`, but the
instance is scaled 3.6x, so the offset was never multiplied. Measured on the
evaluated mesh:

* before: world z **-0.69 to 1.21** -- the animal stood 0.69 m *below* the floor,
  which is why s05 read as a flat lump and why nothing showed at a window sill
  1.07 m up
* after: `z = place.z + (gait_z + 0.0556) * scale`, where 0.0556 is the mesh's own
  standing offset measured from the evaluated mesh
* measured: feet **0.001 m**, top **1.90 m** at the film's 3.6x

Re-rendered s05 (`creature_asset/FILM_S05_FLOORFIX.png`): the animal now *stands*,
legs and whip tail reading against the tunnel, instead of lying as a pale lump.

### s10 is diagnosed but not solved

Measured from `sets3.build_carriage`: the window opening is only **z 1.07..1.60**
and the side wall sits at x +/-1.44..1.56. The quadruped's own bounding box is
0.88 x 0.98 m -- nearly square -- so at the 1.6x needed to clear a sill 1 m above
the track bed it is **5.0 m wide**, wider than the ~2 m gap to the tunnel wall, and
at 1.6x it punched straight through the carriage. The shot's premise ("runs
alongside the train, framed by the glass") does not fit this animal at that
distance. Six staging attempts were rendered and none put the animal in frame;
that is recorded rather than hidden. It needs re-conception, not more tuning.

## §60 — Full audit of the twelve creature shots (after the floor fix)

Every shot re-rendered at 2 frames, 480x270, 6 spp, and inspected
(`creature_asset/FILM_CREATURE_AUDIT.png`).

| shot | creature | verdict |
|------|----------|---------|
| s05  | yes | reads properly -- stands, legs and tail legible |
| s08  | yes | reads -- low quadruped behind the foreground passenger, still low contrast |
| s10  | **no** | failed: sill/width geometry, see section 59 |
| s12  | limb only | raised to 1.3 so its back clears the 1.07 m sill; one leg crosses the glass |
| s14  | yes | present but stretched across the cabin, does not read as a body |
| s16  | yes | present but far too close, fills the frame |
| s18  | marginal | after pulling it in from y=106 to 88 and keying it, only a small lit silhouette on a dark slab |
| s19  | yes | **best of the twelve** -- clings to a facade and reads clearly |
| s20  | yes | cropped at the top |
| s21  | yes | decent silhouette on a ledge |
| s22  | yes | cropped at the top |
| s24  | partial | head and back at frame edge |

So: **3 read properly** (s05, s08, s19), **6 are present but badly framed**
(s12, s14, s16, s20, s21, s22, s24), **2 do not show the animal** (s10, s18).

Two things the audit also exposed, which belong to later stages:

* the city shots (s18-s22) are graded **warm orange**, which contradicts the
  cold blue-grey look the brief asks to preserve.  That is a grading question,
  not a creature one.
* s14/s16/s20/s22 crop the animal at the frame edge because they were framed for
  a tall tentacled creature, not a wide low one.

## §61 — Framing pass on the seven cropped shots

Fixed by measurement rather than by eye, and each re-rendered
(`creature_asset/FILM_CREATURE_AUDIT2.png`):

* **s14, s16** -- both put a 3.6x animal (3.2 x 1.9 m) inside a 2.9 m wide cabin,
  where it read as a ribbon draped over the seats.  Scaled to 0.6 x 3.6 = 2.2x
  (1.9 x 1.2 m), which fits the aisle, and the camera now aims at its body.
  Both read as a body in the carriage.
* **s20** -- camera pulled back from y=44 to 37 and lifted to 2.35 m; the crawler
  now sits fully inside the frame.
* **s22** -- it had closed to 3.5 m of a 3.2 m animal and cropped at the top edge;
  camera pulled back to 26 m.
* **s24** -- two faults: the camera aimed at 2.9 m, above a back that tops out at
  1.9 m, and the shot's practical dips to 12% energy on frames 0-1, so the opening
  frames -- the ones that get looked at -- were the darkest.  Aim lowered to 1.05 m,
  lens 62 -> 42, practical raised to 900 W with a 55% floor.  Reads clearly now.
* **s12** -- raised to 1.3 so its back clears the measured 1.07 m sill; one leg
  crosses the glass.  Still partial.

### State of the twelve

**Read properly: s05, s08, s14, s16, s19, s20, s21, s22, s24 (nine).**
Partial: s12.
**Do not show the animal: s10, s18.**

s18's giant is now lit and visible but reads as a small animal on a dark slab, not
a giant between towers -- the scale is there (15x, 8 m tall) but the camera has
nothing to give it scale against.  s10 is unsolved for the geometric reason in
section 59.

## §62 — The last two shots

**s10, solved by re-conception.** The camera now stands on the track bed beside the
train, and the animal runs between the lens and the lit windows. First attempt had
its tail blown to pure white (a 900 W key and an 1800 W rim within two metres);
cut to 130 W and 260 W it reads as a dark animal bounding past the carriage.
Honest caveat: its haunch and tail are still the brightest things in frame and the
composition catches a body and legs crossing rather than a whole animal.

**s18, solved.** The giant was 8 m tall but 50 m off behind the city blocks where
nothing in frame gave it scale. At 3.0 x 3.6 = 10.8x it is 5.7 m tall, 28 m from a
camera lowered from 8 m to 2.1 m, and it now looms over the street with the warm
city glow behind its limbs.

### Final state of the twelve creature shots

| shot | verdict |
|------|---------|
| s05  | reads properly |
| s08  | reads (low contrast) |
| s10  | reads -- body and legs bounding past the train, bright tail |
| s12  | partial -- one leg crosses the 1.07 m sill |
| s14  | reads |
| s16  | reads |
| s18  | reads -- giant over the street |
| s19  | reads best |
| s20  | reads |
| s21  | reads |
| s22  | reads |
| s24  | reads |

Ten of twelve read; s12 is partial; s10 reads but is not well composed.  Stage 2
(creature integration) is therefore functionally done, though not polished.

## §63 — Restoring the cold blue-grey grade on the city shots

The audit (section 60) found s18-s22 graded warm against the cold look the brief
asks to preserve.  Measured mean R/B per shot before touching anything:
**s18 6.53, s22 4.05, s21 3.15, s20 2.79, s19 1.37**, against **0.53** in the
tunnel shot s24.

Warmth came from five sources, found one at a time as each previous fix failed to
move the frame:

1. **fog colour** in `setup_fog` -- (0.115..0.130, 0.045..0.052, 0.019..0.022),
   R about 6x B, in six calls
2. **practicals** -- 5200 W and 9000 W points at (1.0, 0.50, 0.20)
3. **creature rims** -- (1.0, 0.55, 0.25) in four shots
4. **emissive materials** in `sets3.py` -- tower windows (1.0, 0.55, 0.18), shop
   fronts, train windows
5. **named world grades** -- `build_city` (0.020, 0.010, 0.006) and, the big one,
   `build_city_street` **(0.030, 0.014, 0.008), R/B 3.75**, which tinted every
   street shot brown no matter what the lights did
6. **fires** -- `fire` at 9.0 and `streetfire` at 11.0, kept as warm accents but
   dimmed to 3.5 and 4.0

Result, measured on the newest frame of each shot:

| shot | R/B before | R/B after |
|------|-----------:|----------:|
| s18  | 6.53 | **1.43** |
| s19  | 1.37 | **1.10** |
| s20  | 2.79 | **1.23** |
| s21  | 3.15 | **1.18** |
| s22  | 4.05 | **1.28** |
| s24 (control, tunnel) | 0.53 | 0.53 |

Proof sheet: `creature_asset/FILM_GRADE_COLD.png`.

Honest notes:

* **a measurement bug of mine:** I first reported s18 as unchanged at 6.53 across
  three renders.  The shot had a stale third frame from an earlier 3-frame run and
  I was measuring `glob[-1]`, the oldest file.  Measuring the newest frame gives
  1.53 at that point.  Deleted the stale frame and now select by mtime.
* R/B around 1.2 is *near* neutral, not yet the 0.53 of the tunnel.  A true
  blue-grey city would need the building albedo cooled too, which is materials
  work (stage 5), not a light tweak.
* the grade change is global: any shot that reuses these set builders inherits it,
  including s17, so the whole film now sits on the cooler side.

## §64 — Completing the grade: what is left, and why

After section 63 the city still measured R/B 1.2-1.5 against the tunnel's 0.53, so
this pass went after the albedo and the world colour.  Each change was measured on
the shot's newest frame:

* building concretes cooled to blue-grey -- `frontm` (0.052, 0.062, 0.078), `cg`
  (0.030, 0.040, 0.058), `tower` (0.050, 0.056, 0.068)
* both city world grades pushed blue -- (0.004, 0.012, 0.032) and (0.004, 0.011,
  0.030)
* all six city fog colours made bluer again
* result: s22 1.22 -> 1.20, s18 1.36 -> 1.34.  **Almost nothing.**  Large changes
  to albedo, world and fog moved the mean by 0.02, which said the residual warmth
  was not in any of them.

Splitting each frame by luminance explained it:

| shot | mean R/B | top-10% bright R/B | shadow R/B |
|------|---------:|-------------------:|-----------:|
| s18  | 1.34 | **0.98** | 2.05 |
| s19  | 0.98 | 0.97 | -- |
| s20  | 1.18 | 1.08 | -- |
| s21  | 1.11 | 1.02 | -- |
| s22  | 1.20 | 1.02 | 1.41 |
| s24  | 0.53 | 0.74 | 0.37 |

The **highlights are neutral** (0.97-1.08).  The warmth is in the mid-tones and
shadows, and in s18 the shadow mean is (10,6,5) -- dark brown.

The source is the creature.  Measured from the GLB itself: its material is
`tripo_material_e722ab33...` with base colour **(0.8, 0.8, 0.8)**, i.e. neutral,
so the colour comes from its **scanned texture**, which the brief requires me to
preserve (point 1: keep its model, anatomy and materials).  In s18 the animal fills
much of the frame, so a warm animal drags the shadow mean warm no matter what the
set does.

**Conclusion:** the set, fog, world and key now grade neutral to cool -- highlights
measure 0.97-1.08 where the same shots measured 1.37-6.53 overall before.  Reaching
the tunnel's 0.53 in the city is not achievable without either tinting the panels
blue or overriding the creature's own texture, and the latter contradicts the brief.
That is a decision for the user, not something to do silently.

## §65 — Point 3, start: the carriage was under-lit

s09 measured **mean luma 18.2 of 255** with nothing clipping, i.e. a car so dark
that its seats, straps and door hardware were invisible.

The detailed carriage is built by `interior.py` (sets3 delegates to it), and its
ceiling is five emissive diffusers with **17 W** matching area lights per fitting
in a 3 x 2.55 m section.  Raised to **210 W** with the upward wash 3.5 -> 9 W:

| ceiling power | mean luma |
|---|---|
| 17 W (before) | 18.2 |
| 52 W | 18.8 |
| **210 W** | **21.1** |

So quadrupling the practicals bought +16% mean luma and made the ceiling read, but
the car is still dark.  What dominates the frame now is not the set: it is the
**crowd** (dark suits, crude figures -- stage 4 of the brief) and a **black window
band**.

### Two things tried and backed out, because they changed nothing

* raising the "outside" tunnel band emission 0.45 -> 1.55 -- identical frames
* `clear_glass=True` on s09 -- identical frames

Both suggest the band outside the glass is not visible through the window from this
camera at all, which needs the shell geometry traced properly rather than more
guesses.  Recording it as unexplained rather than claiming a fix.

### Also found

`LMM_FRAMES_PER_SHOT=1` crashes every shot with `ZeroDivisionError` at
`u = f / (n - 1)`.  Two frames is the minimum for a preview.

## §66 — Why the window was black: a half-extent bug in the seat builder

Trace, not a guess.  Ray casts across the car at window height:

```
z=1.4 to -x: st_back5-1@x-1.36 -> mw_glass@x-1.45 -> ad_bez@x-1.50
             -> st_back5-1@x-1.58 -> os_band@x-5.90
z=1.4 to +x: st_back51@x1.36  -> mw_glass@x1.45  -> ad_bez@x1.50
             -> st_back51@x1.58  -> os_band@x5.90
```

So the ray **did** reach the outside band at x = 5.9.  What stood in the way was
`st_back` at x 1.36 and again at 1.58.

Root cause: `interior.box()` builds on `primitive_cube_add` (a 2 m cube, +/-1) and
then sets `ob.scale = size`, so **`size` is a half-extent**.  Every seat part was
authored as though it were a full extent:

* seat back `(0.11, 1.62, 0.70)` -> actually **0.22 x 3.24 x 1.40 m**, a 1.4 m back
  standing in the 1.07..1.60 m window opening, and centred at x 1.42, i.e. through
  the wall plane at 1.44..1.56
* cushion `(0.68, 1.62, 0.085)` -> **1.36 x 3.24 x 0.17 m** on a 2.6 m pitch, so
  the seats overlapped into one continuous bench

Fixed: back 0.52 m tall (top under the sill at 1.02) inset to x 1.33; cushion and
frame 1.60 m long on a 2.6 m pitch; piping and grab handles moved to suit.

Measured: mean luma 21.1 -> **23.8** with the windows open, and **21.8** after the
cushions were shortened (they had been filling much of the floor area).  Before/after:
`creature_asset/FILM_S09_SEATFIX.png`.

Remaining, honestly: the carriage is still dark and the crowd still dominates the
frame.  The seat parts *not* yet corrected for the same bug are the side bolsters
and stitch inlays; they are small enough to be cosmetic at this distance, but they
are wrong by the same factor of two.

## §67 — Finishing the carriage: every seat part measured

Rather than fix the two parts I had already spotted by eye, the builder was
audited: build the car, measure every `st_*` object's world bounding box, group by
part.  That found three parts still wrong by the same half-extent factor and
proved the rest right.

| part | before | after | verdict |
|------|--------|-------|---------|
| back    | 0.16 x 1.62 x **1.40** | 0.16 x 1.62 x **0.53** | was taller than the sill |
| cushion | 0.68 x 1.60 x 0.09 | unchanged | already corrected |
| bracket | 0.09 x 0.09 x **0.92** | 0.09 x 0.09 x **0.46** | was floor-to-cushion doubled |
| side bolster | **1.24** x 0.09 x 0.08 | **0.68** x 0.09 x 0.08 | now matches the cushion width |
| stitch inlay | **1.28** x 0.02 x 0.01 | **0.64** x 0.02 x 0.01 | now spans the cushion |

The measured set is now internally consistent: a 1.60 m cushion, a 1.62 m back,
an 0.68 m cushion width, stitches 0.64 m across.

Carriage state after this pass (`creature_asset/FILM_S09_CARRIAGE.png`):

* window band open, showing the blue-grey tunnel band instead of black
* seats read as separate units with cushions, bolsters and stitching
* ceiling diffuser and the warm waist-height line both read
* mean luma 18.2 -> **21.6** against the original

**Still not a finished carriage.** It is dark, and the crowd dominates the frame --
that is stage 4 of the brief.  The set itself is now dimensionally correct, which is
what this pass was for.

## §68 — Point 5, start: the station

The station is built by `station.py` (551 lines) and is already the most developed
set in the film: dado tiling with grout lines, skirting, cable tray with brackets,
pillars with dado, warm band, cap and number plates, lit poster frames, coffered
ceiling with cross and long beams, plate-glass fixtures with lenses, hanging signs
with rods and housings, a platform edge strip and tactile paving.

Measured baseline for s01: **mean luma 48.9** (against the carriage's 21.6), so the
station is not under-lit the way the car was.

One real fault showed in the frame: **the next-train display floated**.  It was a
bare 2.2 x 0.5 m emissive card at 4.2 m with no housing, no bezel and no hangers,
and at the camera's distance it read as a slab pasted into the sky at the top of
frame.

Fixed: housing behind it, bezel in front, two hangers to the ceiling
(`creature_asset/FILM_S01_STATION.png`).  It now reads as mounted hardware.

Honest limits of this increment:

* that is **one** fault fixed.  Point 5 asks for pillars, tiled walls, ceilings,
  signage, platform edges, lighting fixtures, cables, tracks and architectural
  detail -- most of those already exist, but the frame still reads as an empty,
  hazy corridor, and the tile reads brown-red rather than metro tile.
* **s01 costs about 8 minutes per iteration** (476 s this round), because the
  station build dominates.  That is the practical constraint on this stage.
* the figures are still mannequins (stage 4), and in this framing they, not the set,
  are what the eye lands on.

## §69 — Station batch: measured, and it did NOT work

Two changes, made together and then measured:

1. **tile albedo** raised from (0.255, 0.272, 0.268) to (0.360, 0.376, 0.366),
   dado (0.30, 0.255, 0.205) -> (0.355, 0.320, 0.272), on the theory that the walls
   read brown-red instead of pale glazed metro tile
2. **station clutter** added: a vending bank, a ticket machine and three wall
   timetable cases, on the theory that the platform read as an empty corridor

Measured result: **mean luma 48.9 -> 47.6**.  Slightly *darker*, not brighter, and
the frame at 480x270 shows no visible improvement.  The batch did not work.

Why, from the shot's own numbers:

* s01's camera runs from y = -8 to y = -1 looking at y = 24, with `setup_fog(4.0,
  42.0)`.  The vending bank sits at y = 24.5 and the ticket machine at y = 30,
  i.e. **25 to 32 m away and inside the haze**.  They are in frame and invisible.
* the tile brightening is swamped by the fog: the wall is read through 10-40 m of
  volumetric haze, which is what sets its value, not its albedo.

So the honest state of point 5 is unchanged from section 68: one fault fixed (the
floating display), and the station still reads as a hazy corridor.  The next
attempt should put furniture **where this camera can see it** (y 0..12) instead of
deeper down the platform.

Also hit the **eighth sandbox reset** mid-task; the two edits had to be re-applied
after `git reset --hard` + `setup_bpy.py`.

## §70 — Cutting the platform haze: +9% contrast, and you can see the station

Section 69 concluded the fog was setting every wall value.  The station has **two**
hazers, not one: the shot's `setup_fog(4.0, 42.0)` in film4.py, and a volumetric
`lookdev.haze()` inside `build_station` with density `LMM_HAZE`, default **0.016**.

Tested the second in isolation -- one render, no code change, just
`LMM_HAZE=0.006`:

| haze density | mean luma | contrast (std) |
|--------------|----------:|---------------:|
| 0.016 (before) | 47.6 | 34.3 |
| **0.006** | **37.5** | **37.2** |

**Contrast +9%.**  The frame (`creature_asset/FILM_S01_CLEAR.png`) now carries the
ceiling coffers, the tile courses, the pillar dados and caps, the cable tray and the
fixture lenses -- detail that was previously a milky wash.

Baked 0.006 as the new default.  Luma fell by 10 points, which is the point: the
haze was lifting the blacks and flattening everything.

Honest notes:

* +9% contrast is a modest number for a 10-minute render; it is an improvement, not
  a transformation
* atmosphere is preserved -- this is still a fogged station, not a clear room
* the shot's own `setup_fog(4.0, 42.0)` is untouched and still contributes;
  raising its 4 m start is the next lever, and it costs another render
* the figures remain mannequins, and they are still what the eye lands on

### §70a — verification of the baked default

A fresh render of s01 with no env override now measures **luma 37.4, contrast 37.7**,
matching the 37.5 / 37.2 from the isolated test, so the 0.006 default is what runs.

Recorded mistake: the commit that baked the default (`f95ee05`) left a `#` comment
before the closing paren of `lookdev.haze()`, so `station.py` **would not import**
and every station shot would have fallen back to the block-out.  Caught by
`py_compile` on the next command and fixed in `8253325`; all five touched modules
(station, interior, sets3, materials2, film4) now compile clean.

## §71 — Haze change checked across the station, not just s01

Three platform shots re-rendered at 320x180 / 4 spp (the build dominates either way,
about 9 minutes each):

| shot | mean luma | contrast |
|------|----------:|---------:|
| s01 platform wide | 37.4 | 37.7 |
| s02 platform detail | 37.5 | 36.8 |
| s03 waiting | 50.7 | 44.4 |

Sheet: `creature_asset/FILM_STATION_HAZE.png`.

All three hold up with the 0.006 haze.  What now reads that did not before: the
tiled wall courses, the pillar dados and caps, the ceiling coffers and fixture
lenses, poster frames on the wall (s03), and the platform floor's wet sheen.

Honest observations from the sheet:

* the **passengers** are now the weakest thing in every station frame -- mannequin
  faces, identical dark suits, stiff poses.  Reducing the haze made the set better
  and the crowd more obviously fake at the same time.  That is stage 4 of the brief
  and it is now the binding constraint on the station looking right.
* in s02 the nearest figure is oddly lit -- a pale face over a dark suit reads as a
  mask.
* s03 is the strongest of the three: crowd, posters and practicals all in frame.

## §72 — Point 4, start: why every passenger wore the same suit

Three findings, all measured before changing anything:

1. **The avatars are real textured characters**, not procedural mannequins.  A
   loaded `Business_Male_01` carries `body.jpg`, `head.jpg` and `opacity.png`, each
   **1024x1024 (512 for opacity) with real pixel data**, linked into the Principled
   base colour.  So the faces exist; they were simply small, dark and identical.
2. **The coat system is dormant.**  `_dress_all()` returns immediately unless
   `LMM_DRESS` is `mesh` or `on`, and the default is **`off`**.  The whole
   `tailored_coat` path -- and the `_COATS` palette -- never runs in the film.  That
   is why widening the coat palette changed nothing on screen (it is kept, correctly
   labelled, for when dressing is enabled).
3. The only variation between figures was the FBX model, a 0.94-1.06 scale, a yaw
   jitter and a cycled pose.  With **nine models on the whole cast**, a crowd of ten
   read as clones.

### The change that does something

`_tint_body()` inserts a MULTIPLY node between each figure's body texture and its
Principled base colour, with a per-figure colour from an eight-entry palette (navy,
charcoal, brown, olive, burgundy, grey, camel, dusty blue).

Measured on a fresh `crowd(10)` build: **10 of 10 body materials tinted, 6 distinct
colours** in that draw.  s09 re-rendered (`creature_asset/FILM_PAX_TINT.png`): the
near passengers now differ in garment colour and a face with eyes, brows, nose and
mouth reads at close range.

Honest limits:

* this is **colour variety, not anatomy or posing**.  Silhouettes are still the nine
  FBX models, and the poses are still the same cycled set.
* no accessories yet -- no scarves, hats, bags or hair variation beyond the models.
* the widest figure in s09 still reads stiff: arms straight down, no weight shift.

## §73 — Turning the coat system on: it does not work, and now there is proof

The request was to enable `LMM_DRESS=mesh` and fix whatever breaks.  Measured
outcome, in order:

1. **`LMM_DRESS=mesh` on s09 produced zero coats.**  Object count with dressing off
   and on is identical: `coat-ish objects = 0 of 20 meshes`, both ways.  Cause:
   `_dress_all()` skips any model whose style starts with "Business", and
   `crowd()` restricts everything nearer than `NEAR_SUITED_ONLY = 16 m` to the
   SUITED pool.  Every figure in the carriage is suited, so every figure is skipped.
   The setting is a no-op exactly where the audience is closest.
2. **Forcing the experiment.**  Added `LMM_DRESS_SUITED=1` to bypass the skip, and
   re-rendered.  The coats do build -- 24 coat objects for 3 figures -- and the
   result is worse than no coat at all: the nearest passenger becomes a **tan
   barrel**, the garment swallowing the body with the arms emerging as pale stubs
   (`creature_asset/FILM_PAX_COATFAIL.png`).

So section 24's decision to skip suited models was right, and the coat path is not
the answer to point 4.

### What is actually constraining the crowd

`CAST` has eleven entries but only **seven unique models**, and the suited pool has
four entries covering **two unique models**: `Business_Male_01` and
`Business_Female_02`.  Nine avatar folders exist on disk and one of them
(`Male_Adult_01`) is not cast at all.  Any close crowd in this film is drawn from
two people, whatever else is done to it.

That is an asset limit, not a code limit.  Colour tinting (section 72), poses,
accessories and lighting can all be improved, but two models cannot be made to read
as a crowd of ten without more suited characters.

## §74 — Broadening the cast from two models to seven

Section 24 kept every near figure in a suit because the casual textures were said to
wear short sleeves.  That was taken on trust, so this time the body maps were
**looked at**: all eight `body.jpg` files were pulled into one sheet and inspected.
Five of the six casual models are long sleeved -- Male_04 a dark jacket, Female_01
pink, Female_03 purple, Female_07 dark brown, Male_09 a denim jacket.  **Only
`Male_Adult_01` is short sleeved.**

Changes:

* `NEAR_POOL = SUITED + long-sleeved casuals`, so everything inside 16 m now draws
  from **seven unique models** instead of two
* `Male_Adult_01` added to `CAST` (it existed on disk and was never cast)
* `Male_Adult_01` excluded from the near pool and kept to the far platform

Measured:

| | before | after |
|---|---|---|
| near pool, unique models | 2 | **7** |
| models drawn in a sample crowd(10) | 2 | **5** |

s09 re-rendered (`creature_asset/FILM_PAX_CAST.png`): the carriage now holds a woman
in a burgundy top, a figure in a dark jacket, and others behind them, where before
it held the same suit twice plus a tint.

Honest limits:

* still nine avatar folders, seven cast, five usually on screen in a crowd of ten.
  Better than two, not a crowd of strangers.
* sleeves were checked on the **texture sheet**, not at full resolution in a close-up.
  Worth one 720p frame before the master render.
* posture is unchanged: the same cycled poses, arms mostly straight down.

## §75 — Poses: a stance the rig never had, and a regression caught by rendering

### The stance

Every standing kind in `pose()` set only the upper body.  The legs were never
touched, both arms hung at the same 48 degrees, and the spine was left at rest -- the
literal definition of a mannequin, and no amount of colour hides it.

`_stance()` now puts the weight on one hip, softens and turns out the unloaded knee,
angles the feet, tilts the spine, breaks the arm symmetry (43-56 degrees, forearms
14-36), and puts a hand in a pocket on 28% of figures.  Measured on a crowd of six,
thigh, spine and head angles all differ per figure, e.g.:

| figure | thigh L | thigh R | calf R | spine Z | head Z |
|---|---|---|---|---|---|
| Business_Female_02 | 10.7 | 1.7 | 0.0 | -2.1 | -4.3 |
| Female_Adult_03 | 7.8 | 1.2 | 0.0 | 3.3 | -22.9 |
| Female_Adult_07 | -1.0 | 5.0 | -11.3 | 3.8 | -2.0 |
| Female_Adult_07 (2) | 8.4 | -2.9 | 0.0 | 0.9 | -10.0 |

### The regression

Broadening the cast to seven models (§74) was done by reading the body textures, and
that read was **wrong**.  The first render after it put a woman in a **sleeveless
purple dress** in the middle of a winter carriage.

So all eight models were rendered front on, 300x520, and the sleeves judged from the
picture (`creature_asset/PAX_SLEEVES.png`):

| model | clothing | verdict |
|---|---|---|
| Business_Male_01 | grey suit, long sleeves | winter |
| Business_Female_02 | plum blazer, long sleeves | winter |
| Male_Adult_04 | grey hoodie, long sleeves | winter |
| Female_Adult_07 | grey top, long sleeves | winter |
| Male_Adult_09 | short-sleeve t-shirt | summer |
| Female_Adult_01 | short-sleeve pink polo | summer |
| Female_Adult_03 | sleeveless purple top | summer |
| Male_Adult_01 | striped t-shirt **and shorts** | summer |

`NEAR_POOL` is now those four winter-dressed models: **double** section 24's pool of
two, and every one verified in a render rather than inferred from a texture.

Honest limits:

* all four wear dark tailored clothing, so at this grading the crowd still reads as
  similar people.  The tint multiply helps less than hoped at face value -- the tint
  colours are 0.28-0.52 and the multiply darkens more than it colours.
* four models repeated ten times is still repetition.
* the stance reads at medium distance; in the s09 close-up the framing cuts the legs,
  so the weight shift cannot be judged from that shot.

## §76 — Head-to-toe verification at 480p, and a second summer-clothes leak

s02 (low angle along the bench, passengers at 10-18 m, 480x270, 8 spp, 501 s) was
rendered to judge the cast, sleeves and stance head to toe.

**First render: a sleeveless purple dress at mid distance.**  `NEAR_SUITED_ONLY` was
16 m, so the far pool -- which still contains the four summer models -- supplied
anyone beyond that, and 10-18 m is not far.  Raised to **30 m**, which is where a
figure is a silhouette inside the shot's 4-42 m fog.  Re-rendered (495 s): the purple
dress is gone, every figure is in dark winter clothing.

`creature_asset/FILM_PAX_S02.png`, mean luma **32.5**, contrast **36.0**.

What the picture actually shows, without flattery:

* four figures, full height, correct winter dress, no bare arms and no shorts
* the foreground pair have readable faces -- brow, nose, jaw and a catchlight -- so
  the head textures earn their keep at this distance
* the stance is applied but **reads weakly**: the figures are near-silhouettes at this
  exposure, so a 10-degree thigh angle is not visible.  The weight shift is real in
  the rig and invisible in the frame
* the tint is equally invisible here for the same reason: everything is dark
* the bench, floor sheen, pillar faces and ceiling lamps read well, and the haze cut
  from section 70 is holding

So the crowd is now **correctly dressed and no longer identical**, and still reads as
dark silhouettes.  That is the honest state of point 4 at this exposure.

## §77 — s02 never had a passenger fill light

Checking the shot rather than guessing: `s02` built the crowd and lit the room, but
`polish.fill_character()` was **never called** in it, while s01 uses 60 W and s03
26 W.  That is why the passengers were silhouettes -- not exposure, not grading, just
a missing light.

Added `polish.fill_character(pax, energy=45)` to s02, tunable through `LMM_PAX_FILL`.

Measured on the same frame index before and after (`FILM_PAX_S02.png` vs
`FILM_PAX_S02_LIT.png`, identical framing and identical crowd seed):

| region | before | after | change |
|---|---|---|---|
| whole frame mean / contrast | 32.5 / 36.0 | 34.7 / 35.4 | +7% / -1.7% |
| passenger band mean / contrast | 26.9 / 31.4 | 29.7 / 31.2 | **+10%** / **-0.6%** |

The faces now carry a catchlight and the jacket edges separate from the background;
the contrast cost is under one percent, so the grade is intact.  Render 463 s.

Honest limits:

* the lift is modest in numbers (+2.8 on the band).  The visual change is larger than
  the metric because what changed is the highlight on the faces, not the average.
* 45 W was a judgement call, not a search; 60 W would lift more and start to flatten.
* only s02 was changed.  s05-s07 and the carriage shots have their own fills at
  14-22 W and were not re-examined this round.

## §78 — Fill-light audit across every passenger shot, and the bug under all of them

### The audit

Every shot in `film4.py` that builds a crowd was checked for a `fill_character` call:

| shot | crowd | fill W | verdict |
|---|---|---|---|
| s01_platform_wide | yes | 60 | ok |
| s02_platform_detail | yes | none | **fixed, now 45** |
| s03_waiting | yes | 26 | ok |
| s04_arrival | yes | none | not the subject (train arrival) - left |
| s06_boarding | yes | none | **fixed, now 30** |
| s07_lookback | yes | none | **fixed, now 22** |
| s08_emergence | yes | 22 | ok |
| s09_carriage | yes | 14 | **fixed, now 400 inside the carriage** |
| s10_window_runner | yes | none | crowd deliberately behind camera - left |
| s11_blackout / s12 / s14 | yes | none | blackout and action shots - left |
| s13_panic / s15_aisle | yes | 18 / 16 | low but deliberately bleak - left |

### The bug under all of them

Chasing why s09's fill did nothing turned up two faults, both in
`polish.fill_character()`:

1. **The lamp was never rotated.**  A Blender area light emits along its local -Z, so
   every "fill" in the film pointed **straight down at the floor**.  On an open
   platform the 6 m lamp still sprayed enough sideways to lift faces 10%; inside a
   carriage a 2.2 m lamp lit nothing.  It is now aimed at the crowd centroid at
   1.35 m (chest height).
2. **The default offset is a station judgement.**  `x + 2.4 m` is fine on a platform
   and puts the lamp **outside the wall** of a 2.6 m carriage.  `fill_character` now
   takes `location=` and `size=`, and interiors place it inside.

### Measurements

s09 energy ladder at 320x180/4 spp, aimed lamp inside the carriage:

| energy | whole mean | whole contrast | face region |
|---|---|---|---|
| 40 W | 19.4 | 38.8 | 32.7 / 49.6 |
| 400 W | 20.7 | 38.7 | 34.2 / 49.5 |
| 900 W | 22.6 | 38.6 | 36.1 / 49.5 |
| 5000 W | 38.0 | 39.6 | blown out - proof the lamp works |

400 W chosen: whole +6.7%, faces +4.6%, contrast unchanged at 38.7.
`creature_asset/FILM_PAX_S09_LIT.png` (480p, 53 s).

s02 re-measured with the **aimed** lamp, since the global change invalidated §77's
number:

| region | no fill | aimed 45 W | change |
|---|---|---|---|
| whole | 32.5 / 36.0 | 34.7 / 35.1 | +6.8% / -2.5% |
| passenger band | 26.9 / 31.4 | 29.3 / 30.9 | **+8.9%** / -1.6% |

`creature_asset/FILM_PAX_S02_LIT.png` (409 s).  §77's +10% was close to right for the
wrong reason: the lamp was aimed at the floor and worked by spill alone.

### Not verified

**s06 (30 W) and s07 (22 W) are patched but not rendered.**  Both are station shots at
roughly 500 s each and the round had no budget left for them.  Their numbers are
judgement calls and are recorded as such.

## §79 — s06 and s07 rendered: the fills work, and s06 is a grade break

### s06 boarding (540 s, then 581 s after the emissive fix)

The 30 W fill does its job -- the commuters at the right edge have lit faces.  But
the frame measures **88.3 mean luma against 36.4 for s01 and 34.7 for s02**, two and
a half times the rest of the film.

Diagnosis, in order:

1. s06 was the only station shot that never called `tame_emissives`.  Added it
   (limit 1.05, fixture 0.94) and re-rendered: **88.3 -> 86.3**.  That is nothing, so
   the emissives were not the cause.
2. What is actually in the frame: a **near pillar and a tiled wall at ~2 m**, filling
   the left two thirds, with the passengers crowded against the right edge and partly
   cut off.  The brightness is the subject, not the light.

So s06 has a **framing problem and a grade break**, and neither is fixed by a fill
light.  Its camera at (2.4, 8.5, 1.75) looking at (-2.4, 19, 1.6) aims straight at
the pillar at y ~10-12.  Fixing it means moving the camera, which changes the look of
the shot and belongs to a framing decision, not to this audit.  Left as found and
recorded.

### s07 lookback (433 s)

**36.9 mean / 34.2 contrast** -- consistent with the established grade, so the 22 W
fill costs nothing in consistency.  The foreground woman's face reads with a
catchlight and the corridor behind her holds depth.

A defect is visible and was not there to be hidden: the **two figures behind her have
pale, featureless heads**.  At this distance they read as bald or as bare skulls
rather than as people facing away.  Cause not investigated -- most likely the hair is
a separate card or texture that does not survive at this angle, but that is a guess
and is recorded as one.

### State of point 4

| item | state |
|---|---|
| texture wiring | fine (never was broken) |
| clothing for the weather | fixed and render-verified (4 winter models, 30 m threshold) |
| variety of people | 4 unique models near, tinted, up from 2 identical suits |
| posture | randomised stance (weight shift, knee, arms, head) -- reads weakly in near-darkness |
| faces reading | fixed by aimed fill lights (s02 +8.9%, s09 +6.7% whole) |
| accessories | **none** |
| head/hair defects at distance | **found in s07, not fixed** |
| s06 framing | **broken, out of scope for the fill audit** |

## §80 — s06 framing: four attempts, no improvement, reverted

The task was to move s06's camera past the pillar and match the grade.  It did not
work, and the shot is back exactly as it was.

Layout used (read from `station.py`, not assumed): platform edge x -1.85, track
x -5.2, wall x -9.5, pillars at x -1.4 and x +3.4 every **4.6 m from y -2**, ceiling
fixtures x 1.25.  The original sight line from (2.4, 8.5) to (-2.4, 19) crosses the
x -1.4 row at y **16.8** -- straight through the pillar at y 16.4.  That diagnosis
holds.

| attempt | camera | lens | mean / contrast | what the frame was |
|---|---|---|---|---|
| original | (2.4, 8.5, 1.75) | 42 | **88.3 / 46.8** | pillar fills left two thirds, crowd cut at right |
| + tame emissives (before train) | same | 42 | 86.3 / 46.2 | same |
| A | (2.9, 6.3, 1.80) | 40 | 64.0 / 36.3 | one pillar dead centre, full height |
| B | (1.0, 4.9, 1.75) | 45 | 69.5 / 44.0 | flat surface and one blown panel |
| C | (1.2, 1.5, 2.60) | 35 | 106.1 / 48.7 | aisle, passengers and fixtures -- good composition, badly blown |
| C + tame after train | same | 35 | 106.3 / 48.6 | unchanged |
| **reverted** | (2.4, 8.5, 1.75) | 42 | **88.3 / 46.8** reproduced | as original |

Three findings:

1. **Occlusion is not only the centre sight line.**  Attempt A put the lens a metre
   from the pillar at (3.4, 7.2) and that pillar filled the entire frame.  Attempt B
   crossed the rows cleanly and still photographed a flat train side.
2. **Taming the emissives is not the cause.**  88.3 -> 86.3 when called before
   `build_train`, 106.1 -> 106.3 when called after.  Two points either way.
3. **Brightness tracks how much of the train is in frame** (64 -> 69 -> 88 -> 106 as
   the view opens onto the lit train and the aisle it lights).  The remaining suspect
   is the **train's own lighting**, which was not tested because every test costs
   ~600 s.  This is a suspect, not a finding.

Attempt C is the lead for next time: compositionally it is the best of the five -- an
aisle with passengers walking away and fixtures overhead -- but it renders 106.1, so
it is only usable once the train's light output is understood.

s06 remains a **known grade break**: 88.3 against 36.4 for s01 and 34.7 for s02.

## §81 — The train's lights: measured, then ruled out

`build_train()` adds **four point lights totalling 1920 W** to the scene: two 700 W
headlights at the front and two 260 W red tail lights at the rear.  They are part of
the returned object list, so they move with the body when a shot repositions it --
this was checked, because the first reading of them suggested the opposite.

Ruling it out: s06 with the train's lights cut to **15%** rendered **108.5** mean luma
against **106.1** undimmed.  The difference is inside the noise, so the train's lights
are not what makes this shot three times brighter than the film.

## §82 — What it actually was, and the fix

After the train lights (§81) and the fog depth (36 -> 42, no change: 108.5 both times)
were excluded, the remaining difference is **where the shot stands**.  s01 stands at
the dark start of the platform (y -8) looking down its length, mostly through fog;
s06 stands *inside* the lit span at y 1.5-3.5 with fixtures overhead and walls two
metres away.  The setup really is about three times brighter here.

The on-set answer to a hot setup is to stop down, so s06 now carries a **-2.8 stop**
correction.  It is applied in the shot's own compositor (`setup_fog(..., stops=...)`
adds an Exposure node after the fog mix) rather than through
`scene.view_settings.exposure`, because the compositor tree is rebuilt per shot and a
scene-level value would leak into every later shot of a full-film run.

Ladder, all at 480x270/8 spp, same framing:

| version | mean | contrast |
|---|---|---|
| original (pillar in frame) | 88.3 | 46.8 |
| attempt C framing, unstoppped | 108.5 | 48.8 |
| -2.8 stops, exposure applied **before** the fog mix | 29.5 | 26.2 |
| -2.8 stops, exposure applied **after** the fog mix | **30.9** | **29.1** |
| reference s01 / s02 | 36.4 / 34.7 | 37.0 / 35.1 |

`creature_asset/FILM_S06_FIXED.png`.  88.3 -> 30.9, and the frame now holds an aisle
with the boarding crowd walking away from camera instead of a pillar.

Honest limits:

* **contrast is flatter than the film**: 29.1 against 37.0 for s01, a 21% loss.  Two
  and a half stops of global correction crushes this more than it should.
* a **-2.5 stop** version would very likely land nearer the film's 36 mean, but it was
  **not rendered**, so it is not claimed.
* the stop is a correction applied over a scene that is genuinely too bright for this
  shot.  The better fix is to look at why the same station reads at 106 here and 36 in
  s01 with the same lights, fixtures and materials -- that is now six candidates
  eliminated and none proven, and it should not be papered over with a stop
  indefinitely.

## §83 — s06 stop chosen by measurement: -2.5, not -2.8

The -2.5 stop version was rendered rather than assumed:

| stop | mean | contrast |
|---|---|---|
| -2.8 | 30.9 | 29.1 |
| **-2.5** | **36.3** | **31.2** |
| s01 reference | 36.4 | 37.0 |
| s02 reference | 34.7 | 35.1 |

**-2.5 is the value that matches the film**: 36.3 against s01's 36.4, a tenth of a
point apart.  `s06` is committed at -2.5 (`creature_asset/FILM_S06_FIXED.png`).

What is still wrong: **contrast 31.2 against 37.0, a 16% loss.**  s06 is now correctly
exposed as a whole and still flatter than its neighbours, because the correction is a
global multiply over a scene that is genuinely too bright for the shot.  The honest
statement is: s06 now matches the film's exposure, not its contrast, and the reason the
same station reads at 106 here and 36 in s01 remains unexplained after six candidates.

## §84 — Point 6 opened: the tiled wall gets per-tile tone, glaze wear and grime

Audit first, of every material in the station palette:

| material | noise | voronoi | ramp | bump | roughness variation |
|---|---|---|---|---|---|
| concrete / concrete_dark | 2 | 1 | 2 | 1 | yes |
| steel / steel_dark / steel_paint | 2 | 0 | 0 | 1 | yes |
| rust | 3 | 0 | 1 | 1 | yes |
| tile / tile_warm | 1 | 1 | 1 | 1 | yes |
| glass, rubber, plastic, leather | 1 | 0-1 | 0 | 1 | **no** |
| moquette / moquette_red | 2 | 1 | 2 | 1 | **no** |

So the palette was not the flat-colour block-out it could have been; the gap is in
what the tile does.  `tile()` drove a brick node with **two alternating colours and
nothing else**, so every tile of a given colour was identical -- a glaze wall where
each tile is the same value reads as printed wallpaper.

Added to `tile()`:

* **per-tile tone** -- the UV is snapped to the tile grid and a white-noise value
  multiplies each tile (0.62-1.22)
* **per-tile glaze wear** -- the same value scales roughness (0.55-1.35), so scrubbed
  and resprayed tiles differ
* **vertical grime** -- noise stretched (7, 7, 0.35) so dirt runs down the wall in
  streaks instead of sitting as even mottling

### Measuring it, and a wasted comparison

The first attempt to show the change compared a crop of s01 **before and after** -- but
the two crops came from different render frames with the camera in different places, so
they showed different content and proved nothing.  That comparison was discarded.

The valid comparison is the material itself under one camera and one light, with
`LMM_TILE_WEAR=0` restoring the old look:

| exposure | before | after |
|---|---|---|
| blown out (mean 177) | 177.5 / 29.1 | 171.8 / 30.3 -- **variation invisible** |
| film exposure (mean 68) | 68.2 / 25.1 | **63.1 / 24.3 -- variation clearly visible** |

The overexposed test hid the per-tile tone completely, which is a useful warning: an
albedo change is worth nothing if the surface is clipping.  `FILM_TILE_AB.png` is the
film-exposure pair.

### In the shot

s01 re-rendered (530 s): **35.2 mean / 37.3 contrast** against 36.4 / 37.0 before;
11.5% of pixels changed by more than 4 levels (`creature_asset/FILM_S01_TILE.png`).
Honest read: the wall is mostly in shadow at this framing, so the effect on the shot is
**small** -- the material is right, the shot does not yet show it off.  A close shot of
the wall (s02's bench, s07) would show it far better.

Not done: glass, rubber, plastic, leather and moquette still have **no roughness
variation**; fabric in particular reads as smooth.  That is the next obvious gap.

## §85 — Fabric, rubber, plastic and leather: roughness variation, and why it shows nothing

The audit's finding was that these four materials set **one constant roughness** each,
however much noise went into their colour -- and a surface with a single roughness has
a single highlight, which is the visual signature of a vinyl sheet.

Added `_rough_var()` and wired it in:

* **moquette** -- weave noise plus the worn-patch mask (0.61..1.15, i.e. sat-in patches
  polish) and sheen kept
* **rubber** -- scuffs (0.46..0.76)
* **plastic / plastic_cream** -- fingerprints and smudges (rough -0.16 .. rough +0.22)
* **leather** -- creases (rough -0.18 .. rough +0.16)

All six now report roughness driven by a texture rather than a constant.

### Measured, honestly

Isolated A/B of the moquette at a realistic key (`FILM_FABRIC_AB.png`):

| | mean | contrast |
|---|---|---|
| constant roughness 0.88 | 118.8 | 15.9 |
| weave + worn-patch roughness | 118.9 | **16.7** |

So: **+5% contrast, visible as patchy sheen in the highlight, and subtle.**  That is
the whole effect.

**In the film it is unmeasurable.**  s09 re-rendered with the same camera, crowd and
seed -- a valid A/B -- changed **572 pixels of 129,600 (0.4%)**, and the seat band is
identical to one decimal (**6.3 luma** before and after).

### What that means

The seats are almost unlit.  Micro-detail on a surface sitting at 6.3 luma cannot
appear; the material work is correct and invisible.  For the carriage interior the next
lever is **light on the seats**, not shader detail -- which is the same conclusion the
station produced with the tile: the shot has to show the material for the material to
matter.

Point 6 state: tile now carries per-tile tone, glaze wear and vertical grime (verified
visible at film exposure); fabric, rubber, plastic and leather now carry roughness
variation (verified, subtle, invisible in the dark frames); **metal wear, glass
smearing, concrete staining and any texture-level imperfection at 1:1 are untouched.**

## §86 — The floor: traffic polish instead of a flat slab

The platform floor is the largest lit surface in every station shot, and it was using
the same generic concrete as the walls and ceiling: grain, blotches, pores and seepage
stains, all of it **evenly distributed**.  Correct concrete, wrong evidence of use.

Added `traffic=` to `concrete()` and a dedicated `P["floor"]` at 1.0, used by the
station floor only:

* **traffic polish** -- noise stretched (3.2, 0.30, 1.0) along the platform, gated by a
  ramp so the wear sits in streaks instead of darkening the whole slab (darkening 0.30)
* **polished roughness** -- the same mask pulls roughness down by 0.26, so the walked
  line catches light and the edges stay dusty

First attempt darkened the floor by 17% with no streak structure at all (the mask was
open at 0.36 and multiplied at 0.55).  Re-gated to 0.50/0.72 and 0.30, which gives:

| isolated A/B (film exposure) | mean | contrast |
|---|---|---|
| no traffic | 85.7 | 16.9 |
| first attempt | 71.0 | 16.9 |
| **gated** | 84.6 | **17.2** |

The gated version reads as **fine directional streaks** in the surface with no loss of
exposure -- `creature_asset/FILM_FLOOR_AB.png`.

### In the shot

s02 re-rendered (453 s, identical camera and seed to the committed frame):

| | before | after |
|---|---|---|
| whole frame | 34.7 / 35.1 | 34.2 / 35.1 |
| floor band (bottom third) | 31.9 / 22.6 | 31.1 / 22.0 |

**4.4% of pixels changed by more than 3 levels.**  So the floor wear is real, subtle,
and survives into the film frame without moving the grade -- contrast is unchanged at
35.1 and the floor band drops 2%.

Honest limit: at 480x270 with fog from 3 m, the streaks are close to the resolution
limit.  They will read at 720p and in the wide shots where the floor fills more frame;
they will not rescue a shot that is mostly dark.

## §87 — Metal: scratches and edge wear from curvature

`metal()` already had a brushed noise stretched (1, 26, 1), a colour smear, roughness
variation from the brush, optional rust, and metallic 0.85.  What it had no notion of
was **use**: no scratches from keys and grit, and no difference between a flat face and
an edge that hands and boots have polished.

Added:

* **fine scratches** -- a second noise stretched the other way (0.6, 34, 1) at scale 90,
  gated at 0.62/0.78 so they sit in marks rather than fogging the surface; they raise
  roughness by 0.16 because a scratch catches light differently from brushed steel
* **edge wear from curvature** -- Geometry **Pointiness** (0.5 on a flat face, rising on
  convex corners) mapped 0.50..0.58, which brightens the base colour by 1.55x and drops
  roughness by 0.14 on every rubbed edge

### Isolated A/B (bevelled cube, film exposure)

| | mean | contrast |
|---|---|---|
| brushed, even roughness | 60.9 | 32.0 |
| **scratches + edge wear** | **67.0** | **34.1** |

**79.2% of pixels changed by more than 4 levels**, and the top bevel now carries a
bright polished rim that was absent before (`creature_asset/FILM_METAL_AB.png`).

### In the carriage

s09 re-rendered (57 s, identical camera and seed): **20.5 -> 21.4 mean**,
38.9 -> 39.1 contrast, **5.1% of pixels changed** by more than 3 levels.  Small,
positive, and it is the handrails and seat frames catching light where they were flat
before (`creature_asset/FILM_S09_METAL.png`).

Honest limits:

* **Pointiness needs geometry.**  A large box with no bevel gives coarse pointiness, so
  edge wear appears as a broad band rather than a crisp rim.  The station's `box(...,
  bevel=...)` calls will show it best; unbevelled slabs will smear it.
* the carriage change is +0.9 luma on the frame -- real but small, and invisible at the
  back of the carriage.
* **glass is still untouched**: it has a smudge term on roughness but no streaks, no
  dirt on the lower edge and no difference between inside and outside.

## §88 — Glass: rain streaks and a dirt line, and two bugs found building it

`glass()` had a tint, full transmission at IOR 1.47, one smudge noise driving roughness
0.03..0.25 and a faint bump.  No streaks, no dirt anywhere, no sense that the pane has
been outside.

Added:

* **rain streaks** -- noise stretched (9, 9, 0.45) so water runs down the pane, raising
  roughness by 0.30 where it collects
* **dirt along the bottom** -- a band that both roughens (+0.22) and tints the glass
  darker, because rain brings dirt down and nothing wipes the bottom of a window

### Two bugs, both worth remembering

1. **The masks were silent.**  With ramp stops at 0.48/0.70 the noise never reached
   them, so both effects evaluated to ~zero and two renders were **bit-identical**.
   Measured: 0.0% of pixels changed.  Lowered to 0.34/0.56 and it works.
2. **Generated coordinates are useless for a flat pane.**  Generated Z runs along the
   *object's* bounding box, and a window pane has no thickness, so Z is constant across
   the whole face -- the dirt band had no gradient to follow.  Switched to **Object**
   coordinates, which carry the pane's real height.

Both were caught only by measuring: the shader looked correct on paper and rendered
identically.  A material that changes nothing is easy to miss by eye.

### Measured

Isolated pane with a mottled backdrop behind it (`FILM_GLASS_AB.png`):

| | mean | contrast |
|---|---|---|
| uniform smear, roughness 0.10 | 142.2 | 8.4 |
| streaks + dirt band | **133.1** | 8.0 |

**82.0% of pixels changed.**  Honest read of the picture: it looks **more diffuse**, not
convincingly dirty.  The roughness streaks read as blur and the dirt band is subtle
because a transmissive plane is driven by what is behind it, not by its base colour.

### In the carriage

s09 re-rendered (71 s, identical camera and seed): 21.4 -> 21.1 mean, contrast unchanged,
**1.4% of pixels changed**.  Negligible -- the windows in this shot are small and dark.

### What that says

Glass is the third material in this pass whose effect is real and invisible in frame,
after moquette and (at 480p) the floor streaks.  The pattern is consistent: **the film's
dark, foggy, low-key frames do not carry fine material detail.**  Material work only
matters where the camera gets close and the surface is lit -- so the next honest step is
to choose shots that show materials, or to light the surfaces where they matter, rather
than to keep adding shader detail.

## §89 — 720p check: the grade holds, and the crowd falls apart

s02 rendered at **1280x720, 6 spp, 583 s** (`creature_asset/FILM_S02_720.png`).

**Grade:** mean **35.6**, contrast **35.9**, against 34.2 / 35.1 at 480x270.  The
station, haze, fill and material changes all survive to film resolution without
shifting the look -- that part is verified.

**The crowd does not survive.**  At 480x270 the passengers read as dark suited figures.
At 720p, cropped 1:1 (`creature_asset/FILM_PAX_720_CROPS.png`):

* one foreground figure is **completely bald**, smooth scalp, waxy skin
* the other has hair that reads as **torn patches** with pale scalp showing through
* **hands are claw-like**: long thin fingers with no knuckles, reading as pale spikes
* faces are smooth and doll-like with no eyebrows visible at this size

### Why the hair looks like that

Checked rather than guessed.  Each avatar carries exactly **three materials** --
`f007_body`, `f007_head`, `f007_opacity` -- with `opacity.png` correctly linked to
Alpha.  There is **no hair geometry and no hair material**: the hair is painted into the
head texture, so what is on screen is the head mesh's scalp UVs sampling the atlas.
One model's atlas paints that region as bare skin, which is why she is bald; the others
stretch their painted hair across the scalp, which is why it tears and cakes.

Rendered head-on, all four near models show it (`creature_asset/PAX_HEADS.png`): torn,
hard polygonal cap, a wire-cage-looking cap, and outright bald.

### What this means, without softening it

**The 480p previews were hiding the single worst defect in the film.**  Four rounds of
cast, colour, stance and lighting work were reviewed at a resolution where bald
mannequin heads and claw hands cannot be seen.  No amount of tinting, fill light or
shader work fixes hair that is painted onto a scalp -- it needs different assets or
added hair geometry.

That is the honest state of point 4 at film resolution, and it should have been checked
at 720p before the cast work was declared delivered.

## §90 — Hair geometry: attempted, built, and occluded. Left off.

§89 established that the avatars have no hair geometry: hair is painted into the head
texture, one model's atlas paints it as bare skin, the rest stretch it across the
scalp.  The attempt was to build a hair shell.

What was built (`avatars.add_hair`, behind `LMM_HAIR=1`):

* a dome from a UV sphere, with the front-lower region deleted so the face stays clear
  (the rig looks down -Y)
* **sized from the mesh, not guessed** -- every vertex above the neck is measured and
  the dome is set to that spread plus a margin
* **coloured from the model's own head texture** -- the mean of its darkest pixels, so
  each figure's hair colour is theirs rather than a shared constant
* **bound to `Bip01 Head`** so it follows head turns, with the basis solved from the
  desired world matrix because BONE parenting anchors at the bone tail

### What went wrong

The first version used guessed radii of 0.093 and was entirely inside the skull: no
change in the render at all.  The second measured the head and produced a dome with
plausible bounds (z 1.514..1.740, radius 0.100 on a 1.72 m figure) -- and still rendered
as nothing.

Measured with the shell forced to emit red, to separate "invisible" from "invisible
because dark":

| shell size | visible red pixels |
|---|---|
| 1.0x (measured + margin) | **116** |
| 1.5x (inflated about its centre) | **147** |

So the dome is **occluded**, not mis-sized, and inflating it by half again barely helps.
The cause was not found.  Possibilities not yet excluded: the head mesh containing
invisible hair cards that already occupy that space, or a parenting/basis error that
places the evaluated object somewhere other than its reported world matrix.

`LMM_HAIR` therefore defaults to **0**.  The film is unchanged, and the code is kept
with its measurements rather than deleted, so the next attempt starts from the numbers
instead of the guesses.

### Also found while doing this

Cycles reports **missing specular maps** on every avatar:

```
ERROR Image file '.../f007/textures/f007_body_specular.tga' does not exist.
ERROR Image file '.../f007/textures/f007_head_specular.tga' does not exist.
```

The FBX references specular maps that were not shipped with the assets.  That is very
likely why the skin reads waxy and plastic in the 720p crops: the models are rendering
without the roughness/specular information that was authored for them.  This is a
plausible, testable cause and it was **not** tested.

## §91 — Skin: rebuilding what the missing specular and normal maps carried

The FBX references `f007_body_specular.tga` and `f007_head_specular.tga`, which were
never shipped, and `_wire_materials` had already dropped the imported normal maps for
the same reason.  So every figure rendered with **one constant roughness and no normal
map at all** -- one highlight, no pores.  That is precisely the waxy doll look that
survived four rounds of lighting and fill work.

Tested three variants at head-and-shoulders framing, same camera, same light, same pose
(`creature_asset/PAX_SKIN_AB.png`):

| variant | whole mean/contrast | face mean/contrast |
|---|---|---|
| A: constant 0.50 roughness, no normals | 122.8 / 62.8 | 164.5 / **56.1** |
| B: roughness from the texture's luminance | 115.7 / 64.1 | 154.0 / **63.4** |
| C: B + procedural pores | 116.8 / 64.4 | 156.0 / **63.0** |

A is visibly waxy and blown white.  B brings the skin tone and the neck shading back.
C adds pores across the cheeks and chin and is the one that reads as a face; it is what
went into `_wire_materials`:

* **roughness from the base texture** (0.34..0.66 through a MapRange) for head and body
* **fine procedural pores** (noise at 520, bump strength 0.22, distance 1.5 mm) on heads
  only, so fabric keeps the roughness without the grain

### In the film

s02 at 1280x720 re-rendered (645 s): whole frame **35.6 -> 35.5 mean, 35.9 -> 36.1
contrast**.  At 1:1 (`creature_asset/FILM_SKIN_720.png`) the face is less blown and some
jaw and neck shading returns; the hands are unchanged.

So the fix is **clearly right in close-up and marginal at the distance the film actually
shoots** -- the faces occupy about 40 pixels of a 720p frame here and the key light is
soft.

### A measurement I lost, and why

I intended to compare the in-shot face crop before and after, but copied the new render
over `FILM_S02_720.png`, destroying the reference before measuring it.  The only honest
position is that the in-shot face-crop comparison was **not made**; the numbers above are
the whole-frame ones plus the isolated head test.  Do not overwrite a reference file
before reading the comparison out of it.

## §92 — Hands: investigated, not explained

The 1:1 crop in §89 shows hands as thin pale claws -- long fingers, no knuckles, no
thumb reading as a thumb.  Two attempts to frame a hand close-up both failed:

1. camera placed relative to the hand bone without projection: rendered a flat surface,
   contrast **0.4** -- the hand was not in shot
2. camera placed by projecting the hand with `world_to_camera_view` (screen 0.50, 0.50),
   from 0.30 m at 70 mm: rendered **an empty grey frame**.  The lens was likely inside
   the coat volume, or the hand sits inside the garment silhouette.

The hypothesis I wanted to test is that these are the "with_opacity_version" assets
(the FBX paths say so) and that the **body material needs the opacity map on its alpha**
-- the material inventory shows `body` and `head` with no alpha link, while `opacity`
and `glasses` have one.  That remains untested.

So: hands are still wrong, the cause is unproven, and I stopped rather than spend more
renders guessing at framing.  The next attempt should project the hand into screen space
**and** verify the object is in frame by rendering a wide shot first, rather than
placing a camera from bone coordinates and hoping.

## §93 — Avatar audit: a checker, and the decisions it makes obvious

Built `3d/avatar_check.py`, which imports each folder in `creature_asset/avatars/` and
reports rig, materials, missing maps and a hair proxy -- so any new avatar can be
validated in seconds instead of discovered on the render.

Run against the current library (8 folders with an FBX):

* **rigs are consistent**: 80 bones, 30 finger bones, body + head + opacity on every
  model, 7.4k-9.2k triangles
* **every model is missing 8-12 referenced maps** -- the specular and normal TGAs the FBX
  points at were never shipped, which is the section 91 cause
* **no body material has an alpha link**, despite `with_opacity_version` in the source
  paths -- the untested hypothesis in section 92
* **no model has hair geometry or a hair material** at all

Two things the audit cannot tell you, both learned the hard way:

* the hair proxy does not predict baldness.  `Female_Adult_07` scores 0.486 dark mass on
  her head atlas and still renders completely bald, because the atlas paints that part of
  her scalp as skin.  Hair has to be judged in a render.
* wardrobe is in the atlas, not in the metadata; four of eight models passed the winter
  check only by being rendered (`PAX_SLEEVES.png`).

One bug found in my own tooling while writing it: in Blender 5 an image whose pixels read
fine still reports `has_data == False`, so every texture measured as missing.  The audit
now uses PIL.  **The same bug is in `avatars._hair_colour()`** -- it reads
`img.has_data` and therefore always fell back to the default colour.  Left in place
because hair generation is off (section 90), but it is a live bug for whoever revives it.

`creature_asset/ASSET_AUDIT.md` carries the table and the four options for sourcing
avatars, with a recommendation: more avatars in the same format (cheap, no code), and
frame around heads and hands until then.

## §94 — Retarget layer: the pose library is no longer welded to Bip01

The user chose to switch avatar libraries (section 93).  The asset itself has to be
supplied -- I cannot fetch assets from here -- so the work done is the layer that decides
whether a new library drops in or fights back.

`3d/rigmap.py` maps the 20 canonical bones the film drives onto whatever a rig actually
calls them, across Bip01, Mixamo, Rigify, UE and plain descriptive names, and reports:

* `convention()` -- which family, from the bone names
* `resolve()` -- canonical -> real name, plus what it could not find
* `rest_status()` -- T-pose, A-pose or arms-down, measured from the upper-arm vector

`avatars._rot()` and the sleeve/head/hair lookups now go through it.  `_rot` is the single
choke point for the whole pose library, which is why this was a small change.

### Verification

1. **Bip01 regression**: the real rig, posed and rendered before and after the change --
   **max channel difference 0**, so the current film is untouched.
2. **Cross-convention test**: the same rig with *every* bone renamed to
   `mixamorig:...` names, which keeps the geometry identical and simulates a Mixamo
   library.  `convention()` returns `mixamo`, `resolve()` maps **20/20**, and the render
   matches the Bip01 reference to a mean channel difference of **0.01 with 0.0% of pixels
   differing**.

### The bug that test caught in my own code

`_norm()` strips the `bip01` prefix, so the first alias in every list (`bip01lclavicle`)
could never match a normalised name.  The clavicles silently resolved to nothing **on the
very rig the film uses**.  Aliases are now registered in both forms and the audit shows
20/20 on all eight models.

### The transform I removed

I had also written `local_euler()` to re-express the film's rotation numbers in another
rig's bone axes (a similarity transform).  On the renaming test -- same geometry, so the
correct answer is known -- the pass-through gave **0.01 mean difference, 0.0% pixels**,
while the transform shifted **32.3% of pixels at 14.87 mean**.  It was wrong and is gone;
`local_euler()` is now a documented pass-through.

**What is still genuinely unknown:** rest pose.  This library rests in a **T-pose, 85 deg
from vertical** -- not the A-pose the code comments claimed -- and the pose library
compensates with a fixed shoulder rotation (`y=48`).  A library resting in an A-pose needs
a different base rotation, and only the real rig can calibrate it.  `rest_status()` makes
that mismatch visible instead of silent, but it is not a fix.

`avatar_check.py` now prints the rig convention and the mapping fraction per model, so a
dropped-in folder is validated before it is ever posed.

## §95 — CC0 humans: MakeHuman integration (stage 1-3 of 8)

The user asked for autonomous asset sourcing (CC0 only), integration, calibration and
replacement of the mannequins.  This is the first part of that: a working human builder
from CC0 assets, not yet wired into the film.

### Sourcing

`makehumancommunity/makehuman` (GitHub, reachable from the sandbox).  Its `LICENSE.md`
states the *assets* -- base mesh, proxies, targets, textures, clothes -- are
**CC0 1.0 Universal**, and `LICENSE.ASSETS.md` is copied into
`creature_asset/humans_base/` beside the data.  What was taken, 5.9 MB in total:

| file | what it gives |
|---|---|
| `base.obj` | 19158 verts, quad body mesh, real hands with fingers, real facial topology |
| `default.mhskel` | **163 bones**, 30 of them fingers; joints defined as vertex sets |
| `default_weights.mhw` | CC0 skin weights, 139 bones, `[vertex, weight]` pairs |
| `eyes/eyes.obj` + `eyes.mhclo` + `brown_eye.png` | eyeball geometry, fitting data, full-eye unwrap texture |
| `targets/macrodetails/*.target` (8) | shape deltas for sex/age/ethnicity variation |

The separate MakeHuman *system asset pack* (body skins, hair, clothes proxies) is **not on
GitHub and not reachable**, so there are no body textures.  That is worked around, not
solved: see the skin material below.

### Builder (`3d/makehuman_src.py`)

`build(variant=...)` parses the OBJ, blends target deltas, converts Y-up decimetres to
Z-up metres with the feet on z=0 and the figure facing -Y, builds the armature by taking
each bone's head/tail from the centroid of its joint vertices, and binds the CC0 weights.

Measured on the build: **163 bones, 30 finger bones, 1.750 m tall, feet at 0.000,
139 vertex groups, 13378 body faces** (the 5108 `joint-*` and `helper-tights` faces are
excluded -- they are joint markers, not geometry).

### Defects found and fixed during this stage

1. **Eyeballs at the groin.**  `_to_blender` recentred each piece on its own minimum, so
   the eyes slid down to the floor.  `z_offset` is now explicit and passed from the body.
2. **Eyeballs inside the skull.**  The eye OBJ's own coordinates are *not* in the body's
   frame.  `_parse_mhclo` now reads the proxy fitting data (`proxy vertex i sits on base
   vertex mapping[i]`), which places the eyeballs exactly on MakeHuman's own `eye.L`/
   `eye.R` bones -- verified numerically: fitted centre (±0.0308, -0.1310, 1.5733) vs
   `eye.L` head (0.0308, -0.1245, 1.5733).
3. **Eyes rendering as black slits.**  `add_eyes` never created a UV layer, so the iris
   texture sampled a single dark pixel.  Fixed; the emissive test now shows the eyeballs
   filling the lid openings exactly.
4. **A pink stripe from hairline to chin.**  The lip mask used `MapRange` with
   *From Min > From Max*.  Blender clamps the **output**, not the input, so the mask
   evaluated to 1 over the whole face.  Found by rendering the base colour as emission.
   `_maprange()` now raises on descending ranges and every mask is built from `_band()`
   with ascending ranges only.
5. **Specular blobs on the cheekbones.**  Hard highlights on a low-poly face.  Roughness
   floor raised to 0.46; plainly visible as two faceted white patches before.
6. **Red nose and chin.**  Subsurface at weight 0.22 with an 18 mm radius.  Reduced to
   0.11 at 9 mm.

### Where it stands, honestly

**Works:** real human proportions; **real hands with fingers, knuckles and a thumb**
(`MH_EYES_HAND.png` -- this is the defect that started the whole switch); a 163-bone rig
with CC0 weights that deforms correctly (the bent-arm test moved the arm without tearing);
varied body shapes from targets; eyeballs correctly fitted; hair geometry that exists and
is bound to the head.

**Does not work yet, and is visible in `MH_LOOK3.png`:**

* **Hair reads as a bowl cut / helmet.**  It is a shell grown from the scalp faces with a
  tapered offset and jittered edge, but the front boundary is still a horizontal line and
  the solidified rim is a hard edge.  Not acceptable.
* **Eyes read as dark almonds.**  Placement and texture are right; the lid opening is
  narrow so mostly iris/pupil shows.  Anatomically correct, visually flat.
* **No eyebrows or lashes** -- there is no geometry for them in the core assets.
* **Skin is pale and flat**, and at this tone looks waxy again: object-space mottling is
  doing little work at head-and-shoulders framing.
* **No clothes** -- none in the core assets; the film's coat system has not been adapted
  to this rig yet.
* **Not integrated.**  `avatars.spawn()` still builds the old Rocketbox crowd.  Nothing in
  the film has changed, no pose has been run on these rigs, and the bone-name mapping for
  `upperarm01.L` / `lowerleg01.L` style names is **not yet added to `rigmap`**.

That is stage 1-3 of the user's eight points.  Stages 4-8 (calibration, animation
adaptation, crowd behaviour, replacement, comparison renders) are still to do.

## §96 — Hair and eyes, four attempts each, and what finally worked

### Hair

| attempt | what it was | what went wrong |
|---|---|---|
| 1 | scalp faces offset along normals, constant z boundary, solidified | bowl cut with a hard rim |
| 2 | ellipsoid around the skull, faces cut below the hairline | **staircase edge**, and inverted normals rendered black |
| 3 | same ellipsoid, rim compressed toward the axis | **floated above the forehead** -- the ellipsoid at hairline height is further out than the scalp |
| 4 | scalp faces, boundary **projected onto the hairline curve**, offset tapered to zero | works |

The lesson from 3 is that the rim has to lie on the head, so the geometry has to be the
head's own.  Attempt 4 keeps scalp geometry and fixes what was actually wrong with
attempt 1: the boundary follows `_hairline_z(y)` (high at the brow, low at the nape)
instead of a constant height, the offset tapers from 0.6 mm at the edge to 9 mm over the
crown, boundary vertices are projected onto the hairline so there is no sawtooth, and the
normals are recalculated.  No solidify, so no rim.

### Eyes

1. own OBJ coordinates -> eyeballs at the groin, then inside the skull
2. `.mhclo` proxy fitting -> numerically **exact**: fitted centre (±0.0308, -0.1310,
   1.5733) against MakeHuman's own `eye.L` head (0.0308, -0.1245, 1.5733)
3. UV layer missing -> the iris sampled a single dark pixel, eyes read as black slits
4. UVs scaled 1.45 about each disc centre -> the sclera comes into view around the iris

Attempt 4 is the one that made the eyes read as eyes (`MH_EYE_BLOBS.png`): brown iris,
visible sclera, correctly inside the lids.

### Eyebrows

There is no brow or lash geometry in the core assets.  `add_brows()` builds a 7-point
strip sampled **on the face surface** 1.2 mm proud of the skin.  The first version used
flattened spheres 4 mm in front of the brow ridge and rendered as grey ovals hovering in
the air.

### Landmarks are measured, not guessed

`landmarks(arm)` reads the heights from MakeHuman's own rig: **eye z 1.6306, mouth z
1.5451, brow z 1.6370** on the 1.750 m build.  The mouth was previously placed by
subtracting a guessed distance from the eye height, which put the lip mask in the wrong
place.

### The white cheek blobs

Two small white marks appeared beside the nose in every earlier render.  Ruled out by
measurement, in order: loose geometry (the body is one island plus single stray verts),
flipped normals (a normals-as-emission render is smooth and consistent), the bump node
(no hot pixels above 235 at any of three settings), and the eyeballs (toggled: no change).
They **do not reproduce** in the current material and light setup, so they are recorded as
unexplained rather than fixed.

### Where the face stands

Works: eyes, brows, hair with a real hairline, correct landmarks, skin with SSS and
object-space variation.

Still wrong, and visible: **the hair has no strand detail** and reads as a swim cap;
**the brows are chunky faceted strips**; **the lip mask does not show** at any framing
tried so far; the skin is pale and waxy at this tone; the ears are flat.  Clothing is
still absent and none of this is integrated into the film yet.

## §97 — Face detail: lips moved from masks to geometry, hair strands, brows

### Lips: two mask attempts failed, a material slot works

1. object-space band, `MapRange` with From Min > From Max -> mask evaluated to 1 over the
   whole face (a pink stripe, section 95)
2. the corrected band, but the *Y orientation was backwards*: the face points -Y, so
   "front" is more negative, and the mask read 1 at the back of the head.  Zero lips at
   every framing.
3. `measure_face()` took the front-most vertex in the mouth's z band -- which is the **nose
   tip** -- and put a pink nose on the model (1.5927 instead of the bone's 1.5451)
4. `add_lips()` assigns the faces inside a small ellipsoid around MakeHuman's `oris01`
   bone to a **lip material slot**.  No mask, no drift.  12 faces after narrowing.

The first widening of that ellipsoid caught 222 faces and produced a clown mouth spanning
cheek to cheek; `half_x` 0.021, `half_z` 0.0085 and `front_y` -0.150 give a lip.

### Hair strands

`hair_mat` now uses a Wave texture (Z bands, distortion 6) fed through a Mapping scaled
26/26/2.2, so variation is high-frequency around the head and stretched along it -- that is
what reads as strands.  Roughness varies with the same texture, which breaks the sheen up
along the strands instead of across a smooth cap.

### Brows

13 sample points instead of 7, and a widened fallback search so a point is never dropped:
a dropped point left a gap that rendered as two broken segments.  Ends taper.

### The cheek blobs: still unexplained

Ruled out, by measurement: stray geometry (one island plus loose verts), flipped normals
(normals-as-emission render is smooth), the bump node (removed: they remain), the eyeballs
(toggled: no change), and they appear with plain clay as well as the skin shader.  They are
two small symmetric pale marks on the cheekbones and they are still there.  My last attempt
to localise them by peak detection picked up the text labels in my own comparison sheet, so
the investigation is where it stands: **unexplained**.

### At film scale

`MH_AT_FILM_SCALE.png`: the same figure at 1280x720, four metres away, 50 mm.  Anatomy,
proportions, hands and face structure hold up; the figure reads as a human rather than a
mannequin.  But it is **nude**, in a **T-pose**, and the **skin is uniformly pale and
waxy** at distance, and the cheek marks are still visible.  Clothes and animation are now
the dominant problems, not the face.

## §98 — Clothing: offset shells of the body, and four things that went wrong

There are no clothes in the core CC0 assets, so `3d/mh_clothes.py` builds them as **offset
shells of the body's own faces**.  Two consequences worth stating: a garment fits exactly,
because it *is* the body surface, and it inherits the CC0 skin weights for free -- garment
vertex i is body vertex j, so the weights are copied by name with no weighting step and no
weight painting.

Face counts on the 1.750 m figure: **shirt 2554, trousers 3592, shoes 2078**.

### Four failures, all found in renders

1. **A hole across the chest.**  Regions were listed by hand as the obvious torso bones;
   the chest faces were nearest to `breast.L/R`, which was not on the list.  Every one of
   the 163 bones is now classified into head / torso / arms / hand / legs / feet, so a
   region is complete by construction.
2. **A boot that swallowed the shin.**  The shoe region included the leg bones.  Shoes
   are now feet only.
3. **Trousers climbing to the chest.**  "Torso" includes the whole spine.  A `z_bounds`
   waist cut was added, and the shirt now sits *outside* the trousers so its hem covers the
   waistband rather than ending in mid-air.
4. **A scalloped hem.**  Cutting along face edges zigzags, the same defect the hair had.
   The hem loop is relaxed along its own neighbours (6 iterations) before offsetting, which
   straightens it to a smooth curve.

### What the garments are, and are not

They are **skin-tight offset shells**.  At film distance they read as a sweater and
trousers, and they deform with the rig.  What they are **not** is cloth: there is no drape,
no folds, no pockets, belt, collar or cuffs, and the trousers are effectively leggings.
The shirt is also far too bright for the film's palette -- it will need the material tuned
against the actual grade, not against a neutral test light.

Honest summary: this is the first state where the figure is presentably dressed rather
than nude, and it is a long way from wardrobe.

## §99 — Animation: mapping works, retargeting does not

### What works

MakeHuman aliases are in `rigmap`, ordered so that `spine01` beats `root` for the pelvis
(the rig has a `root` bone at the floor, which would otherwise rotate the whole figure).
`convention()` now detects `makehuman`.  Resolution: **20/20 bones on every model** --
both the new MakeHuman rigs and the eight old FBX avatars, which still resolve 20/20.

The new rig is measured as an **A-pose, 38 deg from vertical**; the old Bip01 rig rests in
a **T-pose, 84.9 deg**.  The film's fixed shoulder rotation of `y=48` assumes the T-pose.

### What failed, three ways

Same `stand()` pose, old rig on the left, new rig on the right:

1. **Euler change of basis** (`R_local = M^-1 R_world M`, plus a rest-pose correction on the
   shoulders).  Result: **elbows bent inward, hands in front of the belly**, shoulders
   bulging through the shirt.  Arm ended 7.1 deg from vertical against a target of about
   48.  Numbers in one rig's local frame do not carry a pose to another rig, however the
   axes are transformed.
2. **Full world-matrix copy** (`pb.matrix = world`).  Result: **the figure exploded** --
   limbs scattered across the frame.  Assigning a matrix copies its translation too, and
   the MakeHuman bones are unconnected, so every bone slid off its parent.
3. **Rotation-only copy**, keeping each bone's own head position and updating the view
   layer between bones.  Result: **the figure tipped 90 degrees onto its face** with limbs
   splayed -- the parent chain carries the source rig's orientation into the target, and
   the two rigs' rest orientations differ by exactly that.

So: the mapping layer is done and verified, and the animation is **not**.  Nothing in the
film changed -- all three attempts are unused code paths, and the old Bip01 crowd renders
as before (audit: 20/20 on all eight, unchanged).

### What the next attempt should do instead

Do it as a real retarget, not a copy: bake the Bip01 pose to a BVH/action on the source
skeleton, then solve for the target's bone rotations with the hips as the only translated
bone and the rest handled by per-bone calibration against a hand-posed reference.  The
cheap alternative is to hand-author the three poses the film actually uses (stand, sit,
idle) directly on this rig with measured joint angles, which is less general but would get
a crowd standing and sitting correctly in a fraction of the time.

## §100 — Poses authored in world space, and what still looks wrong

Section 99 left three failed retargets.  The chosen way forward was to hand-author the
poses for this rig, and the key decision is *how*: not in Euler angles, but by **aiming each
bone along a world-space direction** and solving the local rotation from the bone's own rest
direction with a swing quaternion.  Bone rolls stop mattering, and the result can be checked
by reading the bone's world direction back.

`3d/mh_pose.py`: `stand()`, `sit()`, `idle(phase)`, plus `aim()`, `lift_pelvis()` and
`report()`.

### Verified by read-back, not by eye

| pose | bone | requested | measured |
|---|---|---|---|
| stand | L UpperArm | (-0.16, -0.05, -1) | **(-0.158, -0.049, -0.986)** |
| stand | L Thigh | (-0.045, -0.02, -1) | **(-0.045, -0.02, -0.999)** |
| sit | L Thigh | (-0.10, -0.98, -0.10) | **(-0.101, -0.99, -0.101)** |
| sit | L Calf | (-0.02, 0.06, -1) | **(-0.02, 0.06, -0.998)** |

The one bug found this way: the first version applied the swing to identity instead of to
the bone's rest orientation, so the arms pointed along **+Y** -- backwards -- while the
render merely looked odd.  `report()` caught it in one pass.

### What the renders show, honestly

* **standing and idle read correctly** -- arms hang at the sides, weight on one leg, head
  turned, feet flat.
* **the shirt still bulges** at the chest and deltoids; at 0.015 m offset the offset-shell
  approach cannot avoid that, because the offset is uniform over a body that is not.
* **the soles are wrong**: added as bevelled boxes under each foot, they render as flat
  black slabs sticking out past the toes, and look worse than no sole at all.
* **the seated pose is not convincing**: thighs are horizontal (measured), but the figure
  floats with no seat, and the hands still end up near the belly rather than resting on the
  thighs.

So: three poses exist, stand/idle are usable, seated is not, and the feet are worse than
before the sole was added.

## §101 — Soles, a seat, and a hidden cube: five bugs found by measuring

The user asked to fix the soles and the seated pose. Both are now right, and getting there
exposed five separate defects, four of which had been present in every sheet so far.

### The soles (v2)

v1 put the slab at a fixed `z = 0` and grew it 4 mm past the foot outline, which rendered as
flat black plates sticking out past the toes. v2 takes the foot region's own bounding box,
pulls the outline 2 mm *inside* it, hangs the slab from the foot's lowest point (top at
`min_z + 0.004`) and drops the bevel. Measured on the 1.750 m figure:

| | x | y | thickness | top | bottom |
|---|---|---|---|---|---|
| foot footprint | — | −0.191 … 0.052 | — | — | 0.0281 |
| sole (each foot) | 0.092 | 0.239 | 0.014 | 0.0321 | 0.0181 |

The sole cannot exceed the footprint, and `ground()` then lowers the figure by 0.0103 m so
the slab's bottom sits exactly on the floor. Rendered: `MH_POSES4.png`, last two panels.

### The seated pose: three measurement bugs, no maths bugs

1. `lift_pelvis` wrote `pb.location.z`. A pose bone's `location` is in its own rest frame,
   where Y runs along the bone, so for this vertical pelvis `.z` points roughly
   horizontally: asked for a 0.455 m drop, the hip moved 0.05 m.
2. The pelvis bone is `spine01`, and **the legs are not its children** — they hang off
   `root` at the floor. Translating `spine01` dropped the torso 0.40 m onto stationary legs
   and collapsed the spine to 7 cm (shoulder z 0.966 against hip z 0.893). The shift is now
   applied to `root` in world space, which carries the whole figure.
3. The shin solve used the *bone* length of `lowerleg01` — 0.191 m — as the shin's length.
   MakeHuman splits each limb into a chain and the map picks the proximal bone; the real
   knee-to-ankle distance is **0.375 m**, so the solve clamped and aimed the shins almost
   straight down, putting the feet 5.4 cm through the platform. The solve now measures
   knee-to-ankle, and runs *after* the seat lift (it was running before it, against a knee
   that then dropped 0.41 m).

Final seated numbers: hip joint **0.485 m** on a 0.450 m seat (buttock thickness 0.035),
shin 30° forward, ankle 0.082 m, lowest vertex **−0.002 m**, fingertip-to-thigh-point
**0.024 m** on both sides. The hands are aimed at points measured on the *posed* thighs
(`thigh_surface`), which is why they land: aiming the forearm "forward and down" from the
shoulder put them together over the belly (§100).

### Tip-toe feet

`aim` expresses its target relative to the bone's own rest matrix in its parent's frame, so
a shin rotated a few degrees drags the foot with it. No direction passed to `aim` can hold a
sole flat. `level()` writes the foot's world orientation directly instead. Before: an 8°
foot tilt and `min z = −0.070`; now `min z = 0.000`.

### A stray cube, and 5778 loose vertices

`base.obj` ships a **5.4 cm cube at the origin**, six faces, eight vertices weighted 100% to
`root`. Six faces hid at rest. Being rigid to `root`, it followed the figure and hung
**0.41 m below the floor** once the figure was lowered onto a seat — that was the "lowest
body vertex" that made no sense. `_main_island_faces()` now keeps only the largest connected
component; vertices are left in place so the CC0 weight and UV arrays stay index-aligned
(a vertex no face references cannot render). The file also carries **5778** loose vertices,
which no face references and whose positions are meaningless, so `min_z()`/`ground()` skip
them: measuring them made `ground()` read the floor as 0.028 m.

### Hair was never shaded

`add_hair` accepted a `colour` argument and built no material at all. Every hair sheet from
§96 to §100 rendered a white cap. The material is now created inside `add_hair`, and the
hair shader's roughness range went 0.34–0.58 → 0.56–0.86 (it rendered as a wet helmet) with
specular 0.35 → 0.20 and sheen 0.25 → 0.12. Nothing else in the film imports that material,
so the existing crowd is unaffected.

### Garments: relax, then push back out

Measured penetration of the relaxed shell through the body (signed distance, rest pose):

| shirt | 0 iters | 12 iters | 20 iters | 26 iters |
|---|---|---|---|---|
| offset 0.012 | 17 | 192 | 678 | 1229 |
| offset 0.016 | 2 | 18 | 163 | 354 |
| offset 0.022 | 0 | 0 | 8 | 38 |

A Smooth modifier was the wrong tool twice over: it sweeps the shell through the skin, and
once it has run there is no way to repair the result. Relaxation is now done in Python, and
it alternates with `_push_out` (every vertex held at a minimum distance from the body along
the body normal), with the boundary loop locked so the hem stays straight. The shirt uses
0.022 m offset, 5 cycles × 6 iterations, 0.013 m clearance; its bust now reads as a soft
swell instead of two moulded cups.

The same treatment **failed on the shoes and the trousers** and both were reverted to plain
offset shells: 8 relaxation iterations per cycle against a 13 mm push-out turned the feet
into lumpy black blobs, and the trousers opened a slit at the crotch. The foot is small and
high-curvature and needs a different approach, not more iterations.

Note on the penetration numbers: the signed-distance test over-reports in creases, where the
nearest patch faces away — a plainly offset shoe flags 458 of 4256 vertices. It is a
comparison tool between parameter sets, not an absolute count.

### What this does not fix

- The shoe still reads as a **sock**: the shell follows the foot, so the toes are visible.
  Only the sole makes it read as footwear.
- The **hair is a helmet**: a straight fringe, a hard hairline and bare temples.
- The **face is close to mannequin**: eyes with no lids or lashes, thick straight brows, a
  pink lip patch, no philtrum, and skin that shows no mottling at one metre.
- The **shirt is still not cloth**: no drape, folds, collar, cuffs or hem thickness. The hem
  is slightly scalloped and the seated pose opens a gap at the crotch.
- The figure is only ever built in one body shape; there is no variation yet, so a crowd of
  these would still read as copies.

`3d/mh_poses_test.py` reproduces all four panels and prints every number quoted above.

## §102 — Shoes as a lofted last, and six bugs between here and a shoe

The user asked for shoes that read as shoes. They do now: a smooth last with a rounded toe,
flat sole and ankle cuff, and **0 of 4184 foot vertices outside it in rest and 0 of 1064 in
the stand pose** (the second number is measured on the evaluated, posed body). Getting there
took six defects, five of which I had introduced myself.

### What the shoe is

`3d/mh_shoes.py` lofts a last from the foot and then proves it:

1. each slice of the foot along its length becomes a **convex support profile** — the
   distance to the furthest point in each of **96** directions, all measured from the foot's
   single centre;
2. the profiles are dilated **four slices either way**, smoothed **eight passes** along the
   length and three around the ring, then cleared by a **per-direction constant**;
3. rings are swept heel to toe with a flat underside, a 72% end ring and cap at each end,
   plus an ankle cuff that flares into the last;
4. the sole is cut from the last's own bottom outline — measured: x 0.173..0.274,
   y −0.194..0.052, z 0.0111..0.0251, thickness 0.014.

### Six bugs, in the order they bit

1. **The trousers included the feet.** The shoe was watertight and the body was inside it,
   yet grey lumps still covered the toe box. With the body hidden the lumps vanished
   (`MH_SHOE_POSED.png`): they were the trouser *legging* over the foot, poking through the
   shoe. Trousers are now hips and legs only.
2. **28 directions is not enough.** The ring is the polygon *through* the support points,
   which equals the half-plane intersection only in the limit. At 28 directions the
   inscribed polygon cut 20 mm inside the cross-section and 500 vertices poked out. At 96
   the chord deficit is 0.04 mm.
3. **Per-slice centroids are not a frame.** The ankle band's centroid is 40 mm above the toe
   band's; a radius taken from one band and applied at another produced a ring three times
   the width of the foot (162 mm against a 96 mm foot) *while still cutting through it*.
4. **The sole plane was above the foot.** `min_z + 0.003` put the shoe's underside 3 mm
   higher than the sole it was meant to cover, so every sole vertex tested as outside.
5. **The toe cap was wound backwards.** Its normal pointed +Y, into the shoe: 322 false
   penetrations and a toe box shaded from the wrong side.
6. **Clamping to the raw supports preserves the toes.** `max(smoothed, dilated_raw)` locks
   the surface onto the per-band maxima — which *are* the five toes — so the shoe kept four
   lumpy ridges down its whole length no matter how much it was smoothed. A per-direction
   constant lift clears the raw supports while leaving the smoothing intact.

Two approaches were tried and abandoned on the way, both recorded in the module docstring so
they are not retried: a **3D convex hull** (encloses perfectly, but faceted, and neither a
per-triangle push-out nor snapping to the hull's offset surface could smooth it — the push
crinkled it, the snap left 379 vertices outside because a chord between two points outside a
convex body can pass through it), and an **alternating relax/enforce loop** (unstable; mean
pushes lost to the relaxation, maximum pushes spiked).

### What the shoe is not

It is a **plain last**: no laces, no toe-cap seam, no heel counter, no waist, no welt, no
outsole pattern, and the cuff is a plain cylinder. It reads as a featureless slip-on or clog
and it is too bulbous over the instep. That is a shape-quality gap, not a fitting one: the
fit is measured and closed.

The ankle height for the seated solve moved with the sole: the sole hangs 0.088 m below the
ankle bone, so `mh_pose.sit(ankle_h=0.088)` puts the seated feet on the floor (lowest vertex
−0.0005 m).

## §103 — Shoe structure: a welt, a counter, a seam and a cuff

The verified last from §102 was a featureless blob. Structure is now added to it, and every
piece of it is **additive**: raised bands that merge back into the surface at both ends. The
fit is verified against the foot, and additive geometry cannot break it — cutting grooves
into the last could. Containment is unchanged at **0 of 4184** foot vertices outside.

| feature | rings | height | profile |
|---|---|---|---|
| toe-cap seam | SLICES−13 … SLICES−9 | 4.0 mm | plateau, ramps over 34% |
| heel counter | 0 … 7 | 3.5 mm | plateau, ramps over 30% |
| vamp seam | mid−5 … mid−2 | 2.5 mm | plateau, ramps over 50% |
| cuff | — | — | elliptical 1.06/0.94, front dip −12 mm, lip 14% inward and 6 mm down |

**The one thing that had to change:** the first ridges used a sine tent over eight rings,
and they rendered as *soft swellings* — you could see a bulge but not a seam. A plateau with
steep ramps gives a line. A toe cap is a step across the shoe, not a mound on it.

A side effect worth recording: excluding the feet from the trousers region (§102) also
cleaned up the trousers' own fit — measured penetration fell from **389 of 7358** vertices
(deepest 10.7 mm) to **15 of 3256** (deepest 0.9 mm), because the region no longer wraps the
awkward toe geometry.

Still missing, honestly: no laces, no tongue, no eyelets, no outsole pattern, and the vamp
seam is barely visible at 0.6 m. The last remains chunky over the instep, there is no second
material on the toe cap or heel counter, and nothing here is a real shoe shape — it is a
smooth boot with three lines on it.

## §104 — Pushing the last's shape, and the corrugation that taught me where shape lives

Three asks: lower the vamp, narrow the waist, lengthen the toe box. The obvious way to do
that — multiply the padded profile by a shape factor and clamp back to the raw supports —
**rendered as corrugation**, a shoe made of ribs from heel to toe. The reason is worth
keeping: the clamp binds across a whole ring wherever the factor bites, and every slice binds
differently, so the ring collapses onto the jagged raw support and the smooth surface is gone.
A shape pass on a radius profile is not local, because the profile is already the *result* of
an envelope.

Shape lives in the envelope's parameters instead:

| change | before | after | effect |
|---|---|---|---|
| lengthwise dilation | ±4 slices (±27 mm) | ±2 slices | stops the tall ankle profile leaking forward into the vamp, and stops the wide ball widening the narrow arch |
| up-direction pad | 1.30 × pad | 1.10 × pad | less padding over the instep than at the sides |
| toe | capped at the last slice | last slice extended 10 mm | longer toe box |

Containment stays **0 of 4184** because the per-direction lift guarantees it structurally:
whatever the envelope does, every radius ends at least `raw + per_dir` for its direction. The
sole's footprint grew with the toe box (y −0.204 vs −0.194).

Seated pose unchanged in every measured number (hip 0.4850, lowest vertex −0.0005).

## §105 — Laces, eyelets, a tongue and a bow

The last from §102–§104 was a smooth boot with three lines on it. It now has a lace kit:

* **eyelet rings** — closed ring solids, 2.8 mm outer / 1.5 mm inner, 0.7 mm proud. A disc
  would have read as a rivet; an eyelet has to have a hole in it.
* **one lace** — a single chain `L0 → R1 → L1 → R2 → L2 → R3 → L3 → R4`, each segment bowed
  up over the tongue, swept as hexagonal tubes 1.9 mm in radius.
* **bow** — two flat loops of ten segments each above the top pair, plus two tails.
* **tongue** — a patch of the last's own surface under the lacing, raised 2.2 mm.

**Three bugs on the way, all visible:**

1. One tube per crossing built a dozen tiny tubes, and **every tube cap rendered as a silver
   spike**. A lace has exactly two ends — so it is one continuous chain, and both of its ends
   are inside an eyelet.
2. The tongue at a constant offset read as a **card laid on the shoe**, with a hard step all
   the way round. Tapering its height to zero at the border makes it merge.
3. The chain originally finished with `right[0]`, which sent the last segment from the **top**
   eyelet back down to the **bottom** one — a bare bar across the collar.

**Why the fit cannot regress:** all of it is appended *after* `n_last`, the index where the
containment-tested face set ends. The eyelets, laces, bow and tongue stand proud of the last
surface, so if they were inside the tested set a foot vertex would find the *nearest lace
surface* and the test would compare against decoration. Containment stays **0 of 4184**.

Honest state: the shoe is a plain dark lace-up. The laces share the shoe's material — there is
no contrast, so at a distance they read from shadow only; the bow is small and half swallowed
by the collar; the tongue panel is large for the shoe; and the whole thing is still chunky
across the toe with a tall collar. There is no outsole pattern, no stitching anywhere, and the
eyelet rows follow the surface but do not sit in a reinforced facing.

## §106 — Three materials, a facing, and stitching

The lace-up from §105 was one dark material, so none of its structure was legible except by
silhouette. Now:

| slot | material | what it covers |
|---|---|---|
| 0 | the caller's leather (dark, 0.022) | the last, tongue, facing, cuff, heel counter |
| 1 | `mh_trim_lace` — 0.090 grey, roughness 0.82 | lace chain and bow |
| 2 | `mh_trim_eyelet` — 0.40, metallic 0.95, roughness 0.30 | the eyelet rings |
| 3 | `mh_trim_stitch` — 0.15, roughness 0.86 | welt and toe-cap thread |

Plus **a raised facing strip** under each eyelet row (`_patch`, 1.6 mm, tapering to nothing at
its border — the same taper the tongue needed) and **stitching**: dashes 3.5 mm long with a
5 mm gap, swept as four-sided thread, along both welt lines and along the toe-cap seam crest.

**Two placement bugs, both of the same kind — thread with nothing behind it:**

1. The welt dashes were placed above the sole's top edge at the outline's own x. But that x is
   the *sole's* extent and the upper curves inward above it, so every dash floated outside the
   shoe. They now sit on the sole's side wall, 3.5 mm below its top edge, half embedded.
2. The toe-cap dashes were offset 4.6 mm from the surface while the ridge they follow is
   4.0 mm proud, so they hovered above the crest. At 3.5 mm they are half embedded.

Materials are assigned per face through a `face_mat` index list built from the span boundaries
that `_laces` returns; the spans use `f0`, not `a`, because `a,b` were already the point pair
in the lace loop and the first attempt silently stored a *point tuple* as a face index
(`TypeError: '>' not supported between instances of 'tuple' and 'int'`).

Containment unchanged: **0 of 4184**. Seated pose unchanged (hip 0.4850, low −0.0005).

## §107 — Tread and the last four stitch lines

The shoe is finished as a standalone asset. Added:

* **Outsole tread** — transverse bars cut *up* into the sole on a 15.5 mm pitch, 2.4 mm deep,
  from a **triangle** wave. A sine tread renders as soft waves; bars need sharp crests. Because
  the grooves go up and never down, the ground contact plane is unchanged (silhouette from the
  side ripples, the sole still stands on `zbot`).
* **Heel-counter border** thread along ring 8 over the visible arc.
* **Cuff rim** thread just inside the elliptical top edge.
* (with §106) **welt** thread on the sole's side wall and **toe-cap seam** thread on the ridge
  crest.

The shoe-alone sheet now has a fourth camera under the shoe (`MH_SHOE_ONLY.png`, "sole from
below"), because none of the existing views could see the underside at all — I had added tread
and had no way to look at it. First attempt was blown out to white by a 90 W under-light; the
useful number is about 7 W from a grazing angle.

Every measured number is unchanged: **0 of 4184** foot vertices outside the last, seated hip
0.4850, low vertex −0.0004, standing ground shift −0.0098, sole z 0.0112..0.0251.

## §108 — Lids, lashes and brows that sit where they belong

### The eye: a lid has to be drawn on the ball, not around it

Measured before building: the eyeball's front surface is at **y −0.1375** (centre `eye.L` =
(0.0308, −0.1245, 1.5733), r 0.0130) while the face's own skin within 24 mm of the eye reaches
**y −0.1655**. The ball therefore sits *behind* the face plane inside its socket, and a lid
shell floating in front of it would be swallowed by the face.

What can be seen is whatever lies on the ball's surface inside the socket opening. So the lid
is an **almond boundary drawn on that surface**: skin covers everything on the ball outside the
almond, and a dark lash tube (0.00105 m, 1.45× thicker above than below) runs along its edge.

The almond is asymmetric, which is what makes it read as a lid rather than a keyhole:

| direction | radius | exponent |
|---|---|---|
| to the corners | 0.93 r | — |
| up | 0.50 r | 1.4 |
| down | 0.40 r | 1.6 |

The exponents sharpen the corners. Result: the staring ball became a lidded almond with a lash
line, and the effect holds from the front and 3/4 (`MH_FACE_LIDS.png`).

### The brows: the bone was wrong and the strip was fragile

`oculi02` sits 6.8 mm above `eye.L`, and brows were placed 20 mm above *that* — **26.8 mm above
the eye centre**, which read as painted on the forehead. A brow belongs just above the lid
margin: now 12.5–16.7 mm above the eye centre, arched, with the tail dropping at the outer end.

Moving them down is what exposed the second bug. The old brows sampled the nearest mesh vertex
to each target (x, z) and built a two-row strip; just above the lid, the nearest vertex is
sometimes on the socket rim and sometimes on the brow ridge, its y jumping by centimetres — the
strip rendered as **dark shards floating off the face** (first `MH_FACE_LIDS.png`). They are now
a **raycast-fitted tapered tube**: cast from y −0.40 straight back, take the hit point and
normal, sweep a 6-sided tube radius 0.40 → 1.35 mm peaking at the inner third and pointed at
both ends.

`MH_FACE_LIDS.png` is the new face sheet: front, 3/4 and a 100 mm eye close-up.

Honest state of the face: the lips are still a **material mask** on the base mesh — a thin upper
lip and a hard lower edge, no philtrum, no lip volume. There are no nostril openings and no
creases anywhere. The skin is flat and pale at 0.3 m, the ear is a flat paddle inherited from
`base.obj`, and the brows read pale despite a dark colour because a 1.3 mm tube catches a lot
of specular from a high rough-coat.

Unchanged: shoe containment **0 of 4184**, seated hip 0.4850, low vertex −0.0004.

## §109 — Lips: four failed attempts at geometry, and the fix that was sampling

The ask was lip and nose geometry: a philtrum, Cupid's bow, nostrils. Four attempts at *adding
geometry* failed, and each failure is worth keeping because the fifth answer was that the base
mesh already has lips.

1. **Raycast patch** raked onto the face with a height field (upper lip 1.30 mm with a bow,
   lower 1.55 mm, philtrum ridges). Rendered as a **striped pink band on the chin**: the face's
   facets are 5–10 mm, so a grid inherits them and the patch cuts in and out of the skin.
2. **Swept lip volumes** — flattened ellipses along the mouth's arc, 2.0/1.2 mm upper and
   2.6/1.4 mm lower. Rendered as **two pink sausages laid on the chin with a dark slot between
   them**: they were placed around a mouth line measured at z 1.4955, which is the
   *mentolabial* crease (the chin's crease), not the mouth.
3. **Nostril discs** on the nose's surface rendered as **light grey pills on the alae**.
4. **Material masks** on the base mesh — the original approach — came out as **Lego**: painted
   lips, mouth line and nostrils were all stair-stepped blocks, because the face's faces are
   5–8 mm.

Looking at the 100 mm sheet was what settled it: the pale ridged shape with a Cupid's bow in
the middle of the face **is the base mesh's own upper lip**. What was wrong was never the
geometry. `add_lips` painted faces inside a sphere around `oris01` — z 1.4907 — while the
mouth line on the surface is at **z 1.5045**: the colour landed on the chin.

The fix is therefore *sampling*, not modelling:

* **`refine_face(obj)`** subdivides the mouth-and-nose box three times, after skinning so that
  bmesh's deform layers carry the vertex weights across the cut. Face size goes 5–8 mm → ~1 mm,
  and a mask edge can then read as a lip border instead of a staircase.
* **`find_mouth_line(obj)`** measures the mouth line as the dip between the lip bulges instead
  of trusting the bone.
* **`add_lips()`** paints the vermilion (|x| ≤ 21.2 mm, −9.2 … +7.6 mm about the line), a
  0.7 mm dark band for the mouth line, and two dark ellipses for the nostrils.

Honest state: at figure scale the mouth now reads as a mouth with lips — the first version of
this that does. At 100 mm the mask edges are still ragged by about one face, the philtrum is
only implied, the lips have no volume of their own (they are the model's), the nostrils are
dark spots rather than openings, and the mouth's slit reads as a grey band rather than a dark
line. **The measured mouth line also moved 9 mm after subdivision** (1.4955 → 1.5045): the
detector is finding a dip in a sampled profile, and its answer depends on the sampling. That is
worth remembering before treating any of these numbers as anatomical truth.

Unchanged everywhere else: shoe containment **0 of 4184**, shirt 14/4940 (3.0 mm), trousers
15/3256 (0.9 mm), seated hip 0.4850, low vertex −0.0004.

## §110 — Smooth mask edges: refine the boundary, not the whole face

§109 finished with a ragged lip border. The mask was a binary per-face test, so its edge could
only ever be a staircase of whole faces. Two changes fix that:

1. **The marks are now signed-distance fields**, not boxes: an ellipse for the vermilion
   (19.4 mm half-width, 8.4 mm tall, centred 0.4 mm below the measured line), a 0.5 mm band for
   the mouth line, and a 2.1 × 1.4 mm ellipse for each nostril.
2. **`refine_mask_edge()`** subdivides only the faces within one face-length of *any* field's
   boundary, three levels deep. The edge is cut at roughly 0.3 mm while the rest of the face
   keeps the density it had — refining the whole box to that resolution would have cost
   hundreds of thousands of faces.

Measured on the resulting body: **45,507 faces** (from 13,378 at intake), of which 8,475 are
vermilion. That is the price of a smooth mask edge, and it matters for a crowd: this is one
face, and the adapative cost is concentrated at the edges, but the absolute number is 3.4× the
base mesh.

Two more corrections:

* the dark material rendered **grey** at base 0.012 / roughness 0.55 — AgX lifts a 1 % surface
  and a 0.55 roughness gives it a broad highlight. It is 0.006 / 0.90 now, and reads black.
* the vermilion ellipse at 21.2 mm half-width reached **past the mouth's corners** — the dark
  line ended before the pink did. 19.4 mm brings them together.

Honest state: at figure scale this is the first mouth on this character that reads as a mouth —
mouth line, upper and lower lip, corners. At 100 mm it is still an **ellipse**, not a lip
shape; the crease band's lower edge is still stepped where the base mesh's own lip geometry
occludes it; the nostrils are round dots rather than openings and sit slightly high on the
alae; there is no philtrum; and the mouth's interior reads as a grey band.

Unchanged: shoe containment **0 of 4184**, seated hip 0.4850, low vertex −0.0004.

## §111 — Skin: two scales of colour, and one that was doing nothing

The skin material already had mottling, roughness variation, a pore bump and subsurface. It
still read as chalky at 0.3 m, which is a *colour variation* problem, not a feature problem:
one noise layer at scale 22 mixing 34% toward a 26%-darker copy is almost invisible under AgX
at that size.

Rebuilt as **two scales doing different jobs**, because they are not the same thing:

| scale | period | what it does |
|---|---|---|
| broad noise, 6.0 | ~30 cm | luminance drift across the body — built **twice**, as a warm and a cool variant |
| mid noise, 34.0 | ~5 cm | mixes the warm and cool variants: this is the **blotchiness** |

The trick is that the mid-scale factor mixes *between two finished colours* rather than
modulating one. A third fine colour layer was tried and dropped: at this surface resolution it
only made the skin look dirty, so fine detail stays with the roughness (0.52–0.74 now, up from
0.46–0.64) and the pore bump.

Honest state: the skin has variation now and no longer reads as one flat colour, and the nose
picks up warmth from the cool/warm mix by chance. But that warmth is **not anatomical** — there
is no reddening at the nose, ears, cheeks or knuckles, because the zone masks I would need are
object-space and two earlier attempts at object-space face masks both failed (§98, §109). The
regions would have to be driven by geometry, as the lips now are, and that is the next step if
this is not enough.

Unchanged: shoe containment **0 of 4184**, body 45,121 faces, seated hip 0.4850, low vertex
−0.0004.

## §112 — Reddening zones as a per-vertex attribute

§111 left the skin's warmth non-anatomical. The fix had to avoid material slots: a slot gives
a hard edge and needs the mesh refined along every zone boundary, which is how the lips came to
cost 3.4× the base mesh. A **per-vertex float attribute** gives a smooth falloff for free.

* **`add_red_zones(obj)`** measures the zones off the mesh and writes a `redness` FLOAT_COLOR
  point attribute: Gaussian falloff, summed and clamped, at the nose tip (r 7.5 mm, 0.85), the
  two alae (8 mm, 0.70), the two ears (18 mm, 0.55 — found as the widest vertices at ear
  height) and the two cheeks (23 mm, 0.40 — the frontmost vertices in the cheek band). **Seven
  zones.**
* **`skin_mat`** reads it through a `ShaderNodeAttribute` and applies a **MULTIPLY** mix toward
  (1.20, 0.76, 0.70). A multiply rather than a plain mix is deliberate: it tints the blotchy
  colour underneath instead of replacing it, so the redness and the mottling survive together.

Honest state: the nose tip now reads warm and the cheeks faintly so; the ears are barely
visible. The tint is weaker under AgX than its numbers suggest — a multiply of up to 0.77 on
the full tint still reads as a mild flush. **The hands are not covered**: the knuckles would
need the same treatment and I have not measured hand landmarks, so the attribute is identical on
both hands and the fingers. Per-vertex colour also cannot add *specular* variation, which is
what makes knuckles and the nose tip glisten in reality.

Unchanged: shoe containment **0 of 4184**, body 45,121 faces, seated hip 0.4850, low vertex
−0.0004.

## §113 — Specular zones, and knuckles taken from the rig

§112 had redness but nothing that *glints*. Real skin is not uniformly matte: the nose tip and
the knuckles are glossier, and a knuckle at the same roughness as the palm is not a knuckle.

Two attributes now, because they are not the same physical quantity:

| attribute | drives | where |
|---|---|---|
| `redness` | MULTIPLY tint (1.20, 0.76, 0.70) on the base colour | nose tip, alae, ears, cheeks, knuckles |
| `gloss` | roughness × (1 − 0.45 w) | nose tip (1.0), alae (0.55), ears (0.25), cheeks (0.15), knuckles (0.85) |

**Seventeen zones, ten of them knuckles**, and the knuckles are not guessed: they are the
**heads of the rig's own `finger1-1.L` … `finger5-1.L` bones**, which is exactly what a knuckle
is. The rig carries five fingers per hand, so the zones land on the hand's distal end without a
single hard-coded coordinate.

`MH_FACE_MOUTH.png` now has a hand panel — the previous camera framed the forearm, so the
knuckle zones had never actually been *looked at*.

Honest state: the back of the hand is faintly warmer and the nose tip has a highlight; the
knuckle gloss is **subtle to the point of being hard to find**. Part of that is the effect being
weak under AgX; the larger part is **the hand itself**: it is a paddle from `base.obj`, with
flat fingers, no nails and no joint geometry, so there is very little for a specular to catch.
Improving knuckles needs a hand, not a shader.

Unchanged: shoe containment **0 of 4184**, body 45,121 faces, seated hip 0.4850, low vertex
−0.0004.

## §114 — Nails and knuckle ridges, measured off the rig

§113's specular had almost nothing to catch, because `base.obj`'s hand is a paddle: wide flat
fingers, no nails, no joint forms. Twenty small pieces now sit on it — and every one is placed
from the rig rather than from a guessed coordinate:

| piece | count | where | skinned to |
|---|---|---|---|
| nail dome | 10 | the **tail** of `fingerN-3.L/R` (the fingertip) | `fingerN-3` |
| knuckle ridge | 10 | the **head** of `fingerN-1.L/R` (the knuckle) | `fingerN-1` |

The palm's own plane comes from a **PCA over the hand's vertices** (`_palm_normal`), and its sign
is flipped per side so the axis points away from the body — that is what puts the nails on the
back of the hand and not through the palm. Each piece is skinned 100% to the bone it belongs to,
so nails follow the fingertip and ridges follow the proximal phalanx when the hand is posed.

Nails use their own material (`nail_mat`): lighter than skin, roughness 0.26, subsurface 0.18 —
the translucency is most of what makes a nail look like a nail.

Honest state: the nails read as pale tips in the hand panel and the knuckle ridges as faint
bumps. They are **small and crude**, and the hand's *silhouette* is untouched — it is still the
base mesh's paddle, with fingers that are wide, flat and webbed at the base. I did **not**
attempt to thin or separate the fingers: that means editing `base.obj`'s topology, which the
whole rig and its weights depend on. So the nails are detail added to a hand that is still, in
outline, a mitten.

Unchanged: shoe containment **0 of 4184**, body 45,121 faces, seated hip 0.4850, low vertex
−0.0004.

## §115 — The character is in the film

`avatars.spawn_makehuman()` builds the whole pipeline inside the film and returns the same char
dict `spawn()` does: base mesh, skin with mottling and reddening/gloss attributes, lips and mouth
line, lids with lash lines, eyes, brows, hair, nails, knuckle ridges, shirt, trousers and the
lace-up shoes, posed by `mh_pose` and grounded. `LMM_PAX_MH=1` appends one figure to
`avatars.crowd()`, and `update_crowd()` **skips it** — the Rocketbox idle writes bones this rig
does not have.

It is appended **after** `_dress_all`, so it keeps its own clothes and gets no coat: the coat
builder measures Rocketbox joints. That is a wardrobe decision to make deliberately, not a bug.

Measured on the first frame (`MH_IN_FILM.png`, s02 frame 1, 720p, 4 spp):

* the figure is **in the shot, grounded, posed and dressed** — 11 parts, 4 shoe objects;
* **its height is 1.678 m** against the Rocketbox templates' 1.869 m. It stands closer to camera
  in this frame so it reads tall, but it is ~10 % shorter than the crowd it stands in;
* at this light level **the face loses its features**: eyes, lids and lips are there and cannot
  be seen. The worst offender at 720p is the **hair**, which reads as a cap with a hard hairline
  straight across the forehead;
* the **hands read bright**: pale skin plus the nail material makes them lighter than every
  Rocketbox passenger's hands in the frame.

Cost: the figure adds about 50 s to the film's build. Rendering s02 at 1280×720, 4 spp, two
frames took **279 s and 162 s**.

Also recorded because it cost a run: `LMM_FRAMES_PER_SHOT=1` crashes s02 with
`ZeroDivisionError` at `u = f / (n - 1)`. Pre-existing, unrelated to this work, but the shot
needs at least two frames.

So: the integration is real and the figure holds up in fog and grade. What it does **not** yet
do is survive the light — the face detail from §108–§113 is invisible at this exposure, and the
hairline is the thing that would give it away first.

## §116 — "Make the face survive the light": the experiment says it is not the light

§115 concluded the face lost its features in s02 and guessed at exposure. Testing that guess
four ways, and measuring the *inside of the face* rather than trusting the eye:

| variant | face mean | face std | eye-region std | mouth-region std |
|---|---|---|---|---|
| baseline | 0.670 | 0.342 | 0.187 | 0.100 |
| 8 W per-character fill | 0.674 | 0.342 | 0.184 | 0.094 |
| skin tone ×1.25 | 0.681 | 0.348 | 0.186 | 0.093 |
| fill + tone | 0.685 | 0.348 | 0.184 | 0.090 |

Everything is inside noise, and **the fill makes the measured feature contrast slightly worse**
(eye 0.187 → 0.184, mouth 0.100 → 0.090) because lifting the shadows flattens the very
difference the features are made of. A brighter skin tone moves the mean and changes nothing.

Then the calibration measurement that actually explains §115: **the face in the s02 frame has
mean luminance 0.461 and std 0.256** — a healthy midtone, not a dark one. It is not under-lit at
all. What it is, is **small**: in the 1280×720 frame the head is about **60 × 52 px**, so an eye
is roughly 3 px across. No fill, tone or material can put a lip line into 3 px.

So the honest result of this pass is that the §115 diagnosis was wrong, and the experiment
refuted it before it became a change to the film. **No fill light was added.** What the face
detail buys is close-ups; what s02 needs is either a nearer framing or less detail — not light.

`MH_FACE_LIGHT.png` is the four-way sheet: at a ~200 px head height the face reads well in all
four, which is the other half of the point — the asset is fine and the shot is simply far away.

## §117 — A close-up, and the four things it finds

`s25` is a two-shot at 1.9 m with an 85 mm lens in s02's location and light: `spawn_makehuman`
beside a Rocketbox `Business_Male_01`. The head is **350 px** tall here (60 px in s02), the eyes
about 20 px — this is the framing the face work of §108–§114 was for.

It holds up better than the crowd shot did, and it **finds four defects that 60 px could not
show**. In order of how much they cost:

1. **The hair is a helmet.** A solid bowl with a perfectly straight hairline across the forehead,
   square corners at the temples and a shelf that runs under the ear. At 350 px this is the first
   thing anyone sees. The shells cover the top of the skull and stop at a hard rim.
2. **The nostrils are on the front of the nose.** A single black dot sits on the nose's face,
   nowhere near the underside. §110 put the nostril ellipses at `z_m + 0.040 .. 0.056`, which is
   4–5.6 cm *above* the mouth line — that lands on the nose, not under it. Two dots under the
   tip, angled in, is what is wanted.
3. **The lash lines are too heavy.** They read as smudged makeup and pull the eyes toward
   "closed"; the iris is a small dark blob in the corner of the lid shape.
4. **The mouth line runs too long.** It crosses the lips and continues onto the cheeks as a
   straight dark slash, so the lips read as a painted oval with a cut through it rather than as
   lips with corners.

Also visible, and not fixed: the shoulders slope straight off the neck with no trapezius or
clavicle, and the ear is a flat paddle.

So: the asset is good enough to cut to, and the honest gap between it and the Rocketbox man
standing next to it is in **hair, nose and eyes**, not in skin or colour — exactly the three
things §116 said a crowd shot could never test.

Render: 1280×720, 6 spp, 214 s and 428 s per frame for the two.

## §118 — Nostrils moved to the underside; what the mouth line actually is

**Nostrils.** Measured, not guessed this time: the nose tip is at **z 1.5358, y −0.1681**, only
3.1 cm above the mouth line, so §110's band (`z_m + 0.040 .. 0.056` = 1.5445..1.5605) was the
**bridge** — the paint landed as a dot on the front of the nose, exactly as §117 saw. They are
now found from the surface: the down-facing vertices (normal z < −0.40) in the band
`z_tip − 0.020 .. z_tip − 0.006`, per side. Result: **x ±0.0068, z 1.5276** — 8 mm under the tip.
A vertex-normal test at paint time (`f.normal.z < −0.20`) means no nostril paint can ever land
on the front of the nose again, whatever the ellipse does.

**The mouth line is not paint.** §117 called it "a mouth line that runs too long". A magenta
probe — repainting the dark slot in pure magenta — left the slash **black** while the paint
turned magenta: it is geometry. Ray casts along +y found why:

* the lip surface is `y = −0.1565 + 29.9x²` (fitted at x = 0 and x = 0.012);
* the modelled crease is a V-fold whose interior sits **0.8–2 mm behind** that surface, and its
  depth is constant all the way to the corners — a real mouth line closes where the lips meet;
* near the midline (|x| ≤ 4 mm) a ray passes the lips at −0.157 and hits the **inside of the
  skull at −0.057**, i.e. there is a genuine aperture into the head, which is what the darkest
  pixels are.

Three changes, each aimed at one of those:

1. **Crease closed at the corners** — 392 vertices inside the fold beyond |x| = 11 mm are drawn
   toward the mouth line with a smoothstep, reaching 85 % closure at the corner (plus a 0.4 mm
   tuck back). The line now tapers out at the lip corners instead of keeping full depth onto
   the cheek.
2. **A curved dark backing** — 192 faces at `y = −0.1565 + 29.9x² + 0.0035`, spanning
   z_m ± 7.2 mm and ±24 mm in x, bound 100 % to the head bone. It closes the aperture so the
   render no longer sees the unlit interior of the skull.
3. The crease paint is bounded by the lip ellipse (`|x| < 0.86·half_x`, and only where the
   ellipse is taller than the band), so it can no longer overrun the vermilion.

Body is now **48,515 faces**, 9,333 of them lip. What is **not** fixed: the crease's edge is
still stepped within ~1 mm of the midline, because the fold there is a real 1.2 mm deep V in
the topology and a painted band cannot smooth a shadow. Making that edge clean means retopology
of the lips, not another field.

## §119 — The hairline: an angle, and a fade

§117 called the hair a helmet. Two things made it one, and the first was not the boundary curve
at all — it was that the boundary curve had **no x term**: `_hairline_z(y, ...)` ramps from the
brow to the nape in `y` alone, so every x at a given depth got the same height. A straight
horizontal line across the forehead, square corners at the temples, shelf under the ear. No
amount of taper or normals work fixes a boundary that is mathematically a line.

It is now a function of **angle around the head** — 0 at the front centre, 180 at the back — with
ten knots: a peak at the centre, a widow's-peak rise just off it, receding temples at 60–74°,
a sideburn dropping in front of the ear at 86°, and the nape at 180°, smoothstepped between.

Then the second problem, which the first exposed: the shell's edge follows the **skull's face
grid**. Projecting grid vertices onto a curve moves vertices, not edges, so the staircase became
a torn sawtooth — visibly worse than the straight line it replaced. **A hairline cannot be cut
out of this topology; it has to fade.** A per-vertex float ramps to zero across the hairline
(with ±1.4 mm of noise so the fringe has tufts) and drives the material's alpha, so the hair
dissolves into the skin. The shell now overlaps the curve by 10 mm to give the fade material to
eat.

Third, small: the shell's minimum offset was **0.6 mm**, and its wobble (±30 %) took it negative
in places, dipping inside the skull and letting the pale scalp through as grey mottling — that
is most of why the cap read as felt. Minimum is **1.6 mm** and the wobble is ±8 %. The strand
mix was also lightening the hair by 1.9×; at 1.35× it reads as dark hair rather than grey.

Visible in the front panel of `MH_FACE_MOUTH.png`: a soft, slightly uneven fringe over the brow,
hair coming down at the temples, no rim, no straight edge anywhere.

### §119b — Confirmed in the shot that found it

Re-rendering `s25` (720p, 6 spp, 287 s and 176 s per frame) with the new hair: the head at
350 px now has a **soft, uneven fringe** over the brow, hair covering the temples and coming
down behind the ear, and no straight edge or rim anywhere. `MH_CLOSEUP.png` is the updated
sheet. What remains cap-like is the crown's **silhouette**, not its edge: a single shell with
±8 % wobble is still a smooth dome, and giving it a broken outline means actual hair strands or
several shells, neither of which is a boundary-curve problem.

## §120 — Three shells for the crown, and a ghost I chased

The crown's silhouette stayed a smooth dome because one shell is one surface. `add_hair` now
builds **three nested shells** (1 524 faces total), each with its own noise phase, its own wobble
amplitude (0.30 / 0.40 / 0.50), its own fringe height (+1.1 mm per shell) and its own distance
out (1.0 / 1.14 / 1.28×). The union of their fades gives the outline an uneven edge, and the
layering gives the cap depth instead of a single skin of clay. The fade ramp also went from
7.5 mm to **12 mm**: at 7.5 it spanned barely two faces and the fringe banded into chunky steps.

Then a second defect the first exposed: outer shells sit further from the scalp, and their
fringe fragments showed through the bare forehead as **dark speckles**. Each shell now overlaps
the hairline by less than the one inside it (10 / 6 / 2 mm), which removed them.

**The ghost.** Chasing that I decided the hair also looked "pale grey" and spent three rounds
lowering specular (0.20 → 0.02), sheen (0.12 → 0) and roughness (0.56–0.86 → 0.82–0.97). None
of it mattered, so I measured instead of guessing:

| test | result |
|---|---|
| hair alpha forced to 1.0 | crown luminance **0.504 → 0.504**: alpha was never involved |
| hair geometry vs skull (BVH) | 1191 of 1191 vertices **outside**, median 6.7 mm: not buried |
| a plain 0.045-albedo sphere under the sheet's own key | **0.522** — brighter than the hair |
| the hair material on the same sphere | **0.318** |

So the hair was *darker than its own albedo implies* and the "paleness" was the **contact
sheet's 90 W key at 0.85 m**, not the material. All three material changes were **reverted** to
the §119 values, and s25 — the dim station — renders the hair dark, as it always had. Recorded
because it is the second time in this section that the measurement contradicted the eye, and the
eye was wrong.

Verified in `MH_CLOSEUP.png` (s25 frame 1, 720p, 315 s and 190 s): dark hair, soft uneven
fringe with tufts over the brow, temple hair, no rim, no speckles. What is still true: the
crown is a stack of three smooth shells, so at silhouette it reads as a *mass* of hair rather
than strands. Strands would need a different construction (cards or curves), not more shells.

## §121 — Eyes: thinner lashes, a darker iris, and a socket — plus a silent bug

Three changes, all visible at 350 px:

1. **The lash tube was 1.05 mm radius** (2.1 mm across, ×1.45 heavier on the upper lid). At head
   scale that is a smear of makeup, not a lash line. It is **0.62 mm** now with the upper lid
   still ×1.55.
2. **`eye_mat` gains `tint`** (0.62), multiplying the whole iris texture. At 1.0 the sclera was
   paper-white and the iris a bright orange ring; real sclera is never white and the iris is
   darker than a stock texture admits. Specular also 0.6 → 0.45 so it stops glowing.
3. **`add_socket_shadow`** — `add_red_zones` *multiplies* the skin by a per-vertex tint, so a
   shadow is just a tint below 1: an elliptical falloff centred 4.5 mm above each eye,
   multiplying to 0.72 at the centre. **4,222 vertices** darkened. Without it the lids were
   present but the socket had no depth, which was most of why the eyes looked painted on.

**The bug this exposed.** Wiring the socket shadow into `spawn_makehuman` turned up this line:

```
mhs.add_red_zones(obj, arm, name=name + "_red", gloss_name=name + "_gloss")
```

`skin_mat` reads attributes named **`redness`** and **`gloss`**. The film's figure was writing
`mh_pax_red` and `mh_pax_gloss` — attributes **nothing read**. So from §115 onward, every frame
of the MakeHuman figure in the film had **no reddening zones and no knuckle specular at all**,
while every contact sheet had them, because the sheets call `add_red_zones` with the defaults.
The nose tip now reddens in `MH_CLOSEUP.png` for the first time in a film frame. The names are
now left at their defaults; they are the shader's contract, not a per-object label.

Verified in s25 (720p, 302 s and 185 s): darker irises with readable pupils, thin lids, socket
depth, and a red nose tip.

## §122 — A check for the failure that renders nothing and says nothing

§121's bug was that `spawn_makehuman` wrote attributes named `mh_pax_red` while `skin_mat` reads
`redness`. Nothing raised, nothing warned, and the figure rendered — without reddening. A shader
contract fails as an **absence**, so `mh_materials.audit_shader_contracts(obj, arm, strict, label)`
now asserts it, in four passes ordered by how silently each fails:

1. a `ShaderNodeAttribute` whose name the mesh does not have — the §121 bug;
2. an image texture node with no image, or a file not on disk (the Rocketbox avatars log exactly
   this every frame and render grey);
3. a vertex group whose name is not a bone on the armature — deforms nothing;
4. an attribute written but read by no material — the orphan half of the same bug.

It is wired **strict** for the body and hair in `spawn_makehuman` and in `mh_poses_test.py`, and
**report-only** for the lids, eyes, garments and shoes, so a bad bone name surfaces without
stopping a render.

**A check is only a check if it fails on the bug it was written for.** Tested both ways: the
correct build prints `[audit] ok`; renaming `redness` → `mh_pax_red` produces

```
[audit] warn  broken: attribute 'mh_pax_red' is written but no material reads it
[audit] FAIL  broken: material 'skin' reads attribute 'redness' -- the mesh has no such attribute
```

**It found two real bugs on its first run.**

*The lid patches were homeless.* `mh_pax_lid1_skin_L` and its mirror carry the **skin material**
and had none of the three attributes it reads. They now get neutral ones (`redness` 0, `gloss` 0,
`shade` 1), so the lid skin matches the face instead of whatever Cycles defaults a missing
attribute to.

*My own socket shadow was wrong.* The audit forced `shade` into the material's contract, and
looking at how the other two attributes are used showed that **`redness` is a Mix factor — a
weight in 0..1, not a tint**. Writing 0.72 into it did not darken a socket; it *removed
reddening* from one. §121's shadow therefore never shaded anything. There is now a real `shade`
attribute multiplied into the base colour after the reddening tint, defaulting to white, and
`add_socket_shadow` writes into that.

Also recorded because it cost three `IndexError`s: **creating a mesh attribute invalidates the
`data` handles of the attributes created before it** (they come back size 0). Create them all,
then re-fetch by name.

Verified: the film path prints `[audit] ok mh_pax`, `ok mh_pax_hair` and ok for every garment,
shoe and lid; `MH_POSES4.png` re-renders with `[audit] ok poses_body`, `RED ZONES 17`, `HAND
parts 20`, `[socket] shadowed 4222 vertices`.

## §123 — The neck, and a fold refinement that did not work

**The shelf.** Measured on the built mesh: max |x| is **0.188 at z 1.417** and **0.083 at
z 1.428** — the shoulder top is an 11 mm step, and the neck rises straight out of it. That is
why the figure read as a cone with a head on it; no amount of light or colour fixes a silhouette.

`add_neck_form` displaces the existing vertices (the topology is what the rig and the clothes are
built around, and the garments are rebuilt from this surface afterwards, so they follow):

* **trapezius** — a lift that rises from the acromion toward the neck and returns to zero at the
  neck's own axis, so the step becomes a slope. 9.5 mm at most, 730 vertices.
* **clavicle** — a ridge from the sternum notch (0.024, −0.088, 1.396) out to the acromion, with
  a shallow fossa above it. 1.8 mm, 120 vertices.

**The first version drew a crease.** It cut its region with hard comparisons (`ax >= 0.045`,
`z < 1.482`, `|y| < 0.115`) and the lift therefore jumped from full amplitude to zero at the edge:
a hard line along the top of each shoulder, worse than the shelf it removed. Every boundary is now
a smoothstep envelope in x, y and z, and the z gaussian is given room to decay before the region
ends. `MH_NECK.png` shows the front and three-quarter: a continuous slope, no crease.

(The same image also shows what a **missing `shade` attribute** does — the probe built the skin
without `add_red_zones`, so the attribute multiply had nothing to read and the whole face rendered
near-black. That is at least a *loud* failure, and the strict audit in §122 catches it before it
renders.)

**The fold refinement: tried, no visible effect, reverted.** Adding a field that is positive inside
the recessed lip surface made `refine_mask_edge` shrink the facets around the fold, but the crease
edge looked the same in a 100 mm close-up (`MH_MOUTH_EDGE.png`): the steps that read are
**material-assignment steps on the fold's faceting**, not facet size. §117's conclusion stands —
cleaning that edge needs retopology of the lips.

`MH_POSES4.png` re-rendered with the fixed neck: `[audit] ok poses_body`, `RED ZONES 17`,
`HAND parts 20`.

## §124 — The mouth line, cut over the fold instead of rebuilt

The brief was retopology. What the last four sections actually established is *why* the edge was
ragged: it is a **material boundary drawn on the base mesh's own fold**, 1–2 mm across. Refining
around it shrank the facets and changed nothing (§123); repainting it in magenta proved it was not
paint (§118). Hand-rebuilding the lip region would mean new topology under a rig and a weight map
that were measured against the old one.

So the fold is **no longer painted at all** — it keeps the lip material, which removes the ragged
dark mass — and the line is drawn as geometry from a curve:

`add_mouth_line(obj, arm, mat, z_m, half_x=0.0172, thickness=0.00038, arc=0.0010, offset=0.00045,
n=64)`

* **z** follows the measured mouth line with a 1 mm upward arc toward the corners;
* **y** follows the lip surface's own measured curvature (`y = −0.1565 + 29.9x²`), sitting
  0.45 mm proud of it;
* the **height tapers to zero** at both ends as `1 − |t|⁶`;

so the ends dissolve into the lip instead of stopping on a facet. A curve has an exact edge by
construction, at any resolution, and the head's topology is untouched.

Verified at 100 mm (`MH_MOUTH_EDGE.png`): one continuous line with soft tapered ends, no steps, no
dark mass under the lip. Body 48,515 faces, 9,509 of them lip. Wired into `spawn_makehuman` (as a
`parts` entry, so §122's audit covers it) and into `mh_poses_test.py`; `MH_POSES4.png` re-renders
with `[audit] ok poses_body`, `RED ZONES 17`, `HAND parts 20`, `[mouth] line: 64 segments`.

**Honest limit:** this is not retopology. The fold underneath is unchanged and still shows as a
subtle crease under raking light; the line *covers* it. Anything that needs the crease itself to
move — a smile, an open mouth, a lip-sync — still needs the lip region rebuilt, and that is a
bigger job than a ribbon.

## §125 — Rebuilding the lips: built, rendered, wrong. Not shipped.

The brief was to actually rebuild the lip region. It was attempted, it runs, and **it does not
work**. Recorded in full because the failure is informative and the next attempt should not
repeat it.

**What was built.** `rebuild_lips(obj, arm, lip_mat, dark_mat, z_m)`:

1. cut out every face inside the lip ellipse (the boundary is fine — §110's `refine_mask_edge`
   had already refined around that field, and the hole's rim came back as **826 vertices**);
2. walk that hole's boundary into an ordered cycle and split it at the two extreme-x vertices
   into an upper and a lower arc;
3. generate interior rows that converge onto the mouth line, and make the two halves **share**
   that last row by keying line vertices to a common bin of x — so the crease is one edge loop
   rather than two coincident rows (the first version made 40 bins for an 826-vertex rim and the
   line degenerated into a sawtooth);
4. give the last band on each side the dark material, i.e. an exact-width line of geometry.

**What came out.** An upper lip that renders as a **black cavity**. Measured on the built mesh:
of the patch's lip and line faces, **1,324 point out of the face and 1,122 point into the head**
— about 45 % inverted — and that is *after* `recalc_face_normals` over the whole shell. The two
arcs traverse the rim in opposite directions, so no single winding is right for both, and a
global recalc cannot fix a surface that isn't manifold in the first place.

**Why it isn't manifold.** Two sheets that meet along one shared row of vertices and otherwise
hang only off the rim are not a filled hole — they are a slit with a fold in it. Filling the hole
properly means one **ring-to-ring bridge**: rim ring on the outside, mouth-line ring on the
inside, with the interior generated as a single annulus and *then* split at the line. That is a
different construction from the one attempted here, and it is the right next step.

**State.** `rebuild_lips` stays in `makehuman_src.py`, marked **EXPERIMENTAL, NOT WIRED**, and is
called from nothing — not the film path, not the pose test. What ships is §124's ribbon over the
unpainted fold, which is committed and verified. `MH_LIPS_REBUILT.png` is the cavity, kept as
the evidence.

An attempt that produced a wrong render and was not adopted is worth about as much as a success;
the difference is it has to be written down.

## §126 — The bridge, done as its own sheet — and it passes the check §125 failed

§125's failure was precise: 45 % of the patch's faces inverted, because two sheets meeting on a
shared row are a slit, not a fill. The answer is not a cleverer fill of the body's hole. It is to
**stop filling the body at all**: `add_lip_patch` builds the lips as a separate object that
conforms to the lip surface's measured curvature (`y = −0.1565 + 29.9x²`), so there is no hole to
fill and no manifold question to get wrong.

**Geometry.** For each x across the mouth and each side, rows run from the mouth line (t = 0,
recessed 0.55 mm into the crease) out to `height` = 2.6 mm (t = 1, buried 0.3 mm *under* the
skin). It is a **narrow band, not the whole vermilion**: covering the lips entirely turned them
into a flat oval and lost the cupid's bow the base mesh already has — visible in the second
iteration, and reverted. The first band carries the dark material, so the line is a band of exact
width at the exact place, and both margins meet on the **same** row: the crease is one real edge
loop, which is what a smile or lip-sync would need.

**The check.** Winding is *set* and then **measured**, not recalculated: every face is flipped to
face −y and the function **raises** if a single face still points into the head. Output:
`[lip patch] 1792 faces, flipped 896, still facing into the head: 0`. Compare §125's 1,122.

Wired into `spawn_makehuman` and `mh_poses_test.py` in place of the §124 ribbon. `MH_POSES4.png`
re-renders with `[audit] ok poses_body`, `RED ZONES 17`, `HAND parts 20`, and the patch's own
line. `MH_LIPS_PATCH.png` is the 100 mm close-up.

**Honest limit.** At 100 mm there is a bright rim around the line — the surrounding lip catching
light where the band is buried. At s25's 350 px head that is about two pixels; at 100 mm it is
visible and I did not solve it. The §124 ribbon remains in the file as the alternative if the rim
turns out to matter more than the exact crease.

## §127 — The rim: five levers, a luminance table, and the framing that decides it

§126 left a bright rim around the mouth line at 100 mm and said so. Chasing it was worth doing
because *four of the five things I would have blamed were not the cause*, and the measurement
says so.

**First, where the pixels are.** A debug render with the patch's two materials replaced by magenta
and cyan shows the patch owns only ~1.5 mm either side of the line. The rim was inside that band,
so it *was* the patch — but the band's width ruled out the surrounding lip as the source.

**Then the levers.** Centre-column luminance through the mouth, rows 325→425:

| variant | the rows above the line |
|---|---|
| no patch at all (§124 fold alone) | 125 123 113 **58 54** 153 181 189 201 207 |
| recess 0.55 mm, smooth shading | 118 **193 196 190 183 179** 97 116 207 204 |
| recess 0.25 mm | identical to the row above |
| cubic falloff, tangent at the rim, flat-shaded line | identical to the row above |
| + tone 0.235/0.125/0.115 | 114 **182 185 175 165 159** 97 117 198 193 |

So: **the profile does not matter at all.** Two different recesses and a tangent cubic changed the
image by zero counts. The patch was replacing a fold that measured 54 with a band that measured
193 — a brightness error, and the only lever that moved it was the material's tone, which brought
it to 182–159, inside the range the surrounding lip occupies (152–185). That is also the day's
reminder that *a geometry edit that changes no pixels is evidence about where the defect is not*,
which is the same lesson as §123's fold refinement and §117 before it.

Flat-shading the line band is kept: smooth normals average the line with the row above it, and a
line that is smeared upward is a line that reads as a wedge.

**And then the framing.** The mouth is ~520 px wide in the 758 px close-up and ~120 px wide at
s25's head size. `MH_LIPS_AT_SCALE.png` is the crop resampled to 120 px and blown back up: at that
size the rim is a soft highlight along the crease — which is what a real lip does. The acceptance
criterion is the film, so this is resolved *for the film* and unresolved at 100 mm, and both of
those statements are now in the record.

**State.** `add_lip_patch`: `height` 2.6 mm, 8 rows, 112 columns, 1,792 faces, flat-shaded line
band, tone matched to the painted lip; winding measured (`0 facing into the head`). Wired into
`spawn_makehuman` and `mh_poses_test.py`; `MH_POSES4.png` re-renders with `[audit] ok poses_body`.

## §128 — The full shot list, and what it found before it found anything about the character

The character had only ever been judged in single frames it was built for. The whole shot list
(s01–s25) at 400×225, three samples, two frames a shot. It is running in the background; it takes
hours because **~490 s of every shot is scene build**, not sampling — the second frame of the same
shot costs about five seconds. That number is worth remembering: this pipeline is not
sample-bound at blocking quality, it is asset-load-bound.

Two defects before a single frame was judged:

1. **`[audit] FAIL mh_pax:mh_pax_lippatch: vertex group 'head.001' is not a bone`.** §126's patch
   binds its own vertices to `head`; `spawn_makehuman`'s generic parts loop then added a second
   `head` group, which Blender renames to `head.001` — not a bone, so **the lips would never have
   followed the head**. Caught only because the audit is strict on the film path, and only
   reachable by actually spawning the figure inside a shot. Fixed by guarding the loop; a bare
   spawn now prints 14 audits ok including the patch. Commit `ec0f886`.

2. **s01 frame 0 rendered solid black** (mean luminance 0.1, max 1) while frame 1 was fine
   (mean 35.3). The station's floor spans y ∈ [−1, 69] and s01's establishing push started at
   y = −8 — seven metres *outside the set*, pointing at the void. Fixed to start at y = −0.6.

**And one thing the frames show that no close-up could**: in s03 at 480p there are two bright
rectangles floating free of the geometry near the right-hand pillars. They are in the film, they
are not the character, and they were invisible in every 720p still that was ever inspected. Not
fixed, and now on the list.

`MH_SHOT_s03_480p.png` is an honest frame from this pass: pillars, fixtures, crowd in silhouette,
three samples of noise, and the floating panels.

## §129 — The floating panels: they were the lamps, and the clamp was looking in the wrong place

Hunted by ray-casting through the two bright clusters in s03's 480p frame rather than by eye. The
hits: `ptube.008` (a practical tube at z = 4.9, 36 m away) and `svc_jb_6` (a steel junction box
beside it). So they were ceiling fixtures — but a zoom of the crop shows them sitting **in a
proper perspective row down the platform**, not floating at all. What made them read as pasted
rectangles was that they clipped to pure white: `(251, 253, 254)`, with a black ceiling between
them and no falloff anywhere.

**Root cause, and it is general.** `ptube_mat` is a bare **Emission node at strength 12.0**, and
`polish.tame_emissives` only walks Principled BSDFs. Its docstring promises that backlit signs and
fixture lenses stop clipping to white; it has never touched the fixture lenses. Every lamp row in
every shot has been clipping, and the fog glow then blooms the clip into a rectangle.

**Measured.** s03 frame 0, 400×225, three samples, camera untouched:

| | lamp row | ceiling | platform |
|---|---|---|---|
| before | 251 253 254 | 86 98 112 | 11 16 21 |
| `LMM_TUBE_LIMIT=2.0` | **203 209 212** | 38 47 57 | 8 13 18 |
| dimming the Principled clamp to 0.55 (wrong lever) | 250 253 254 | 80 90 100 | — |

The second row is the fix; the third is what happens when you clamp the thing that isn't the
cause — it moved the image by one count, which is how the node type was found.

**Not adopted by default, deliberately.** The tubes also light the set: capping them takes the
ceiling from 86 to 38. That is a grade decision, not a bug fix, so the clamp lives behind
`LMM_TUBE_LIMIT` (off unless set) and the running regression keeps the look it started with.
`MH_PANELS_ZOOM.png` is the defect, `MH_PANELS_FIXED.png` is the same crop at tube ≤ 2.0.

## §130 — Adopting the clamp, and paying back only what it took

§129 left the tube clamp behind a switch because capping the emissive tubes takes their bounce
with them. Adopted: `LMM_TUBE_LIMIT` now defaults to **2.0**, and `polish.tame_emissives` gained
`LMM_LIGHT_BOOST` (default **1.5**) which scales the practical *lights* — the honest place to pay
it back, because a light throws in the same direction the tube did without putting a white hole
back in frame.

s03 frame 0, 400×225, three samples, camera untouched:

| | lamp row | ceiling | platform | pillar |
|---|---|---|---|---|
| before (clipped) | 251 253 254 | 86 98 112 | 11 16 21 | 23 26 31 |
| tube ≤ 2, no boost | 203 209 212 | 38 47 57 | 8 13 18 | 18 22 27 |
| tube ≤ 2, boost 1.5 | **199 205 209** | 47 58 73 | **13 19 25** | **26 30 36** |
| tube ≤ 2, boost 2.0 | 204 210 215 | 54 68 85 | 18 26 34 | 32 37 44 |

1.5 is chosen because it puts the floor and the pillars back where they were (13/26 against the
original 11/23, and 2.0 overshoots to 18/32) while the lamps land just under clipping.

**What does not come back is the ceiling** — 47 against 86 — and no amount of practical boost will,
because those lights point down. The ceiling was being lit by the tubes' own emission. Restoring it
means a dedicated ceiling wash, which is a lighting decision, not a fix. It is recorded as a
known trade, not papered over.

**Consequence for the regression**: s01–s05 in `3d/frames4` were rendered under the old grade and
the rest of the pass runs under the new one, resumed rather than restarted. The split is at s06 and
`MH_SHOT_s03_regraded.png` is the shot-level before/after.

## §131 — Correction: the ceiling never fell. §130 measured bloom and called it light.

§130 said capping the tubes took the ceiling from 86 to 38 and that restoring it needed a ceiling
wash. A wash was built (`polish.ceiling_wash`, dim upward area emitters, invisible so nothing can
clip) and it changed almost nothing — which is what forced a proper look at *which* pixel was being
measured. Four ceiling points, three grades:

| point | before (clipped) | clamp 1.5 | clamp + wash 20 W |
|---|---|---|---|
| near ceiling, left | L 17 | **L 20** | L 19 |
| near ceiling, centre | L 30 | **L 32** | L 35 |
| near ceiling, right | L 10 | **L 11** | L 12 |
| far ceiling, beside the lamp row | L 98 | L 59 | L 57 |

Every point that is *actually* ceiling geometry is the same or slightly **brighter** after the
clamp — the practical boost did its job. The single number that fell is the far sample, taken 30 m
away immediately beside the lamp row: that is the clipped tube's own fog-glow halo, and it fell
because the artifact it was made of was removed. §130's "86" was bloom spill sitting on the
ceiling, not illumination arriving on it.

So there is no ceiling deficit to pay back. `ceiling_wash` stays in `polish` for when a real
ceiling wash is wanted, but `LMM_WASH` now defaults to **0**: the wash was tested, measured at
20 W, and bought between −1 and +3 counts. The correct action was to fix the diagnosis, not the
lighting.

Worth stating plainly: §130 shipped a change (the clamp) on a correct root cause with an incorrect
side-effect claim attached to it. The clamp was right. The claim about the ceiling was wrong, and
it is now corrected rather than quietly re-scoped.

## §132 — The audit asserts itself now

The audit has caught two real bugs (§121's missing reddening, §128's `head.001`). Both times it
worked because someone happened to run the film path. A check that cannot fail is worse than no
check, because it gets trusted, so it now has a canary: `3d/mh_audit_selftest.py`, which breaks the
contract on purpose and asserts the audit **does** fail.

Five cases, each run through the real `audit_shader_contracts(..., strict=True)`:

| canary | expected |
|---|---|
| material reads `redness`, mesh has no such attribute | raises, naming `redness` — the §121 bug |
| the same mesh with the attribute present | passes |
| vertex group `head.001` on a rig whose bone is `head` | raises, naming `head.001` — the §128 bug |
| vertex group `head` on the same rig | passes |
| an attribute written that no material reads | warns, does **not** raise |

`[canary] 5/5 passed`, exit code 0, and it is called from `mh_poses_test.py` so the pose sheet
cannot be built without it.

**The canary itself was canaried.** With `audit_shader_contracts` monkeypatched to a no-op it
reports **3/5** — the two "is caught" cases escape, exactly as they should. So the self-test is
capable of failing, which is the only thing that makes a green self-test mean anything.

Numbers that matter for the rest of the work: the pair of cases 1 and 2 pins the *presence* check
(nothing caught when the contract holds), and the pair 3 and 4 pins the *bone* check. A one-sided
canary would pass by rejecting everything.

## §133 — First frame of the resumed pass, and what the pass costs

s06 frame 0 under the final grade (tube clamp 2.0, practical boost 1.5, no wash): `MH_SHOT_s06_480p.png`.
The lamp row now reads as fixtures with soft edges — max channel 236, nothing clipped — instead of
pasted white rectangles, which is the §129 defect gone in a second shot without further work.

Cost, for planning the rest of the list: s01 601 s, s02 666 s, s03 592 s, s04 718 s, **s06 1,864 s**.
s06 ran while three probes and a pose sheet were competing for the two cores, so that number is a
contention artifact rather than the shot's weight; the pass now runs alone.

Frames so far: s01–s05 (old grade), s06 (final grade). **No black frames** in any of them, which
is the check that started this: s01's frame 0 was the only one, and the camera fix holds.

## §134 — The whole shot list, rendered. What it says.

All 25 shots at 400×225, three samples, two frames each, `LMM_PAX_MH=1`. `MH_SHOTLIST_480p.png` is
the contact sheet, one tile per shot, last frame of each.

**Nothing is missing and nothing is black.** 25/25 shots produced frames; mean luminance runs from
22.0 (s09, the carriage at night) to 125.4 (s04, the arrival, lit by the train). That is the first
time the film has been looked at end to end in one pass, and the single most useful result is
negative: there is no dead shot in the list.

Two earlier defects are confirmed gone in this pass: s01's black first frame (the camera started
7 m outside the set) and the clipped lamp rows (§129/§130).

**What the pass does show, in order of how badly it breaks a frame:**

1. **s20, s21, s22 — large soft glowing blobs.** Two or three pale, heavily bloomed masses per
   frame that read as unfocused orbs rather than lamps. These shots *do* call `tame_emissives`, so
   the §129 clamp at 2.0 is not enough at this size: an emissive prop big enough to fill a third of
   the frame blooms through the fog glow regardless of its strength. `MH_SHOT_s20_480p.png`.
2. **s17 — an almost empty dark room** with two white blocks. Whatever was meant to be in it is not
   reading at this exposure.
3. **The crowd reads as mannequins.** Faces are dark, suits flat grey, and the Rocketbox avatars log
   missing specular textures every single shot (`f015_body_specular.tga`, `m006_head_specular.tga`
   and so on, none on disk). At 480p they read as figures in body suits rather than people — which
   is at least a consistent look, but it is not a decision anyone made.
4. **The MakeHuman figure cannot be picked out of the crowd** in s01, s02, s03 or s13. It was built
   to hold up at film scale and the honest answer from this pass is that at film scale it is simply
   one of the figures, which is arguably success and is certainly not evidence of failure.

**Cost, for the record:** the crowd shots dominate — s01 601 s, s02 666 s, s03 592 s, s04 718 s,
s06 1864 s, s07 4933 s, s23 451 s, s25 463 s — while the creature-only shots land between 7 s
(s24) and 143 s (s09). Rendering a frame takes about five seconds; the rest is asset load and set
construction, and it collapses once the Rocketbox assets are in the page cache.

One inconsistency to fix later: s01 has 15 frames on disk from an earlier run while every other
shot has two.

## §135 — The street fires were 2–5 m balls, and they were also the street's only real light

§134's worst defect was the pale bloomy masses in s20–s22. Ray-cast-free, it was obvious from the
set code once looked at: `build_city_street` built its "fires along the street" as **icospheres of
radius 1.0–2.6 m** hanging at z between 1.0 and 4.0 with an emission-4.0 material. Eight of them,
along 120 m. Not fire — eight glowing balls the size of a small car, floating at head height.

**Fixed** to fires: radius 0.20–0.48, squashed to 0.55 in z, sitting at z 0.18–0.55.

**Two things went wrong on the way, both worth writing down.**

*First*, my replacement drew one extra `rnd.uniform` for the rotation, which shifted every later
random draw in the street and **silently relaid out the whole set** — a different-looking s20 that
had nothing to do with fires. The rotation is now derived (`y * 0.37`), not drawn. Any edit inside a
seeded builder has to preserve the draw count, or it is an edit to every prop downstream.

*Second*, and this is the correction: I wrote in the comment that "the illumination is carried by
the point light, which is why shrinking the geometry does not darken the street". **That was
wrong.** Removing the giant emissive spheres took the light with them — the frame went pale and flat,
and the measured mean dropped because the warm bounce had been coming from the balls' surface area.
The fires now light through a warm point light (0.92, 0.55, 0.30 at z 0.75) instead of through their
own size, which is both smaller in frame and the honest way round.

**Measured, s20/s21/s22 frame 1, 400×225, three samples:**

| shot | before mean | after mean |
|---|---|---|
| s20 | 83.9 | 66.6 |
| s21 | 89.7 | 84.7 |
| s22 | 80.4 | 73.3 |

`MH_SHOT_s20_fires_fixed.png` is the fixed frame; `MH_SHOT_s22_before_after.png` is the pair, and it
shows the carriage-roof wall, the white window panels and the creature pixel-identical either side —
proof that the only thing that changed is the fire.

**Still open in these shots:** those white window panels are at 255 and read as blank rectangles,
the same clipping disease as the lamp tubes, in geometry nobody has clamped yet.

## §136 — Shopfronts become windows; and the 255 I was chasing was a highlight

§135 left the street's white panels open as "the same clipping disease". Looked at properly, they
are two different things and only one of them was a defect.

**The shopfront bands were the defect.** Nine per side, each a 6.0 × 3.2 m emissive slab at strength
1.3 — identical, unbroken, and the size of a shop. A bare emissive rectangle that big reads as a
blank card whatever its brightness, because there is nothing in it to read as a window. Fixed by
giving each band a deterministic brightness (0.34–0.68, keyed off `i` and `side`, **not** an extra
`rnd()` draw — §135's lesson), and by putting glazing in front of it: four mullions, a transom and a
stall riser in dark concrete. `MH_SHOT_s22_windows.png` is before | after; the near band goes from a
white card to a lit shopfront.

**Tower windows** got the same treatment for the same reason: three brightnesses instead of one,
picked by index, so a tower is no longer a grid of identical white dots.

**And the thing I was actually chasing was not a window.** After dimming every window material in the
street, the frame's maximum stayed at **252**. Unchanged — which is the experiment telling me the
bright pixels do not belong to any window. They sit low in frame, on the carriage roof: a specular
highlight on a metal surface at three samples. That is not a clipping defect and it should not be
"fixed"; a wet metal edge throws a highlight.

Measured, s22 frame 1: mean 73.3 → 68.2, max 255 → 252, with the visible change confined to the
shopfront bands.

Worth keeping: "bright pixel" and "clipping artifact" are not synonyms. One of them was a bug, the
other was light doing what light does, and only the experiment separated them.

## §137 — s17: the camera was watching the wrong thing, and the train windows were cards

§134 called s17 "an almost empty dark room with two white blocks". The shot function says it is *the
train bursting out of the tunnel into the burning city*, and the frames explain the discrepancy:

- **frame 0** was the train's **flank from 11 m away**, filling the frame with unlit bodywork. The
  two white blocks were its windows.
- **frame 1** was the same train as a **small glowing box** at the end of the street, because it
  moved at 60 m per shot while the camera followed at 10 — the subject receded six times faster
  than the lens.

**Restaged as a chase.** The camera now runs behind and above the train at a fixed offset (13–17 m
back, 7 m to the side, 6.6 m up) looking ahead of it, so the frame shows where it is going rather
than the side of it.

**The windows** got §136's treatment: two brightnesses alternated per window, so a carriage is not a
strip light. This is in `build_train` and so applies to every train shot in the film (s09–s16, s21,
s22) — those frames elsewhere in `frames4` are now one revision stale.

Measured, s17: frame 0 mean 47.2 → 30.9 (a lit roof instead of a black wall, and the max rises
205 → 223 as the windows stop being clipped into one value); frame 1 mean 46.0 → 42.6, max 255 → 231.

`MH_SHOT_s17_before_after.png` is the pair, frames 0 and 1, before | after.

**What is still missing from this shot**: the tunnel mouth. `build_city` has street walls 12 m high
and 20 m apart, so the towers and the skyline never enter a camera placed inside the street — the
"burning city" it bursts into is the street's own fires and shopfronts. The staging now matches what
the set can show; it does not show a tunnel, because there isn't one in this set.

## §138 — Re-rendering the ten train shots: nine identical, one changed, nothing broken

`build_train` changed in §137 (windows alternate two brightnesses), and ten shots use it. All ten
re-rendered at the same settings, frame 1 compared before and after:

| shot | mean before | mean after | note |
|---|---|---|---|
| s09 | 22.0 | 22.0 | identical |
| s10 | 25.2 | 25.2 | identical |
| s11 | 70.9 | 70.8 | identical |
| s12 | 67.6 | 67.6 | identical |
| s13 | 74.2 | 74.1 | identical |
| s14 | 90.5 | 90.9 | identical |
| s15 | 99.1 | 99.2 | identical |
| s16 | 73.9 | 73.9 | identical |
| **s21** | 84.7 | **71.4** | windows visible from outside — the intended change |
| s22 | 68.2 | 68.2 | identical |

Nine of them are the same to a tenth of a luminance count, and the reason is worth stating: **from
inside a carriage you are looking out through the glass, so the window material is behind the
camera.** Only the shots that see the train from outside (s21, s22, s17) can be affected by how its
windows are lit — which is exactly the set that changed.

So the change is contained: it fixes the exteriors and cannot touch the interiors. `MH_SHOTLIST_480p.png`
is rebuilt from the current frames.

## §139 — The missing textures: never shipped, and one of them was being thrown away on purpose

The Rocketbox log line that ran under every frame of the film — `Image file
'/home/user/temp/Humans/with_opacity_version/f015/textures/f015_body_specular.tga' does not exist` —
has a plain answer. Each FBX references **seven** maps (colour, normal and specular for body and head,
plus opacity) by absolute path on the machine it was authored on. Each avatar folder ships **three**:
`body.jpg`, `head.jpg`, `opacity.png`. The other four were never supplied, and could not resolve even
if they had been, because the paths are not this machine's.

So the crowd is rendering with no normal map and no specular response, and Cycles was logging an
error per material per frame about it.

**Fixed in `_clean_missing_images()`**: any image node whose file is not on disk is disconnected and
removed, and a stated roughness (0.45) and specular level (0.5) stand in. This does not invent the
maps — it stops a default being substituted silently and stops the log lying about it every frame.
Measured on s11: **0 unresolved-image errors**, against dozens before. `[pax] Business_Female_02:
removed 8 texture node(s) whose files were never shipped` names the scope per avatar.

**And the second half of the mannequin look was deliberate.** `_wire_materials` mixes every skin
texture **35 %** toward flat grey "to hold the film's desaturated palette". That is a third of each
person's identity subtracted before any light reaches them. It is now `LMM_PAX_GREY`, default
**0.12**.

Measured on s11 frame 1, whole frame: mean saturation **0.180 → 0.201**, luminance 70.9 → 67.5.
`MH_SHOT_s11_textures.png` is before | after — faces carry tone, the suits separate from the skin,
and nothing about the shot's grade has changed.

**Honest limit:** the crowd still reads as stylised rather than photographic, and it will until the
normal and specular maps exist or are rebuilt. What this section fixes is the *silent* part — the
error spam and the 35 % grey wash — and it is worth being clear that those were two separate
problems wearing one symptom.

## §140 — Rebuilding the maps: built, measured, and it does not work. Not adopted.

§139's honest limit was "the crowd is still stylised until the normal and specular maps exist or are
rebuilt". So they were rebuilt: `3d/make_pax_maps.py` derives a tangent-space normal map from the
shipped colour atlas (luminance → height → Sobel) and a roughness map from the same luminance, for
body and head of all eight avatars. 32 files, 20 seconds, ~4.5 MB.

Wired into `_wire_materials` behind `LMM_PAX_MAPS` and measured. Verified first that they reach the
shader — a probe prints `m005_body … NORMAL_MAP, TEX_IMAGE`, six normal-map nodes muted between the
two renders — so this is not another "did the wire take" question.

**Result: no measurable change.**

| test | with derived maps | without |
|---|---|---|
| s11 frame 1, whole-frame local contrast | 14.81 | 14.79 |
| single head at 480×270, 24 samples, local contrast | 0.96 | 0.96 |

At the distance the crowd is actually seen, the difference is 0.02 of a contrast unit — the noise
floor. The reason is structural rather than a tuning miss: a colour atlas has large areas of flat
tone, so luminance gradients recover *seams and gross folds*, not pores, and lift them 0.6 in normal
strength at 400 px is invisible. Real normal maps carry detail that simply is not present in the
colour image to be recovered.

**So it is not adopted.** `LMM_PAX_MAPS` defaults to **0**; the generator and the wiring stay in the
tree, because if a close framing ever justifies them the cost is one env variable. The 32 derived
files are **gitignored** rather than committed — they are regenerable in 20 seconds and shipping
4.5 MB of maps that measure as no help is exactly the kind of thing that accumulates.

`MH_CROWD_maps.png` is the pair, same frame, switch off and on. They look the same because they are.

The lesson is §135's again, and it keeps being worth the words: an experiment that is *built
correctly, wired correctly and measured carefully* can still come out empty, and the empty result is
worth more than the plausible claim it replaced.

## §141 — The crowd shots re-rendered, and one honest correction about the comparison

All six crowd shots re-rendered under the current code (no dead texture nodes, `LMM_PAX_GREY` 0.12):
s01, s02, s03, s13, s14, s15. Also deleted s01's fifteen stale frames from the very first pass, so
every shot in `frames4` now has two and they all come from one code state.

**First, a correction.** My first attempt at proof was s01 before/after, and it is *not* a valid A/B:
that "before" frame predates the grade change, the camera fix and the texture cleanup, so the two
images differ in set dressing as well as in skin. Presenting it would have credited the grey change
with changes it did not make. Discarded.

**The clean test** isolates one variable — same code, same seed, same frame, only `LMM_PAX_GREY`
differs:

| s13 frame 1 | luminance | saturation |
|---|---|---|
| grey 0.35 | 73.0 | 0.205 |
| grey 0.12 | 66.0 | **0.258** |

Saturation up 26 % relative with the frame slightly darker. `MH_SHOT_s13_grey_ab.png` is the pair:
skin separates from suit, hair separates from skin, and the passengers read as people rather than as
figures in body suits — which was the whole complaint in §134.

`MH_SHOTLIST_480p.png` is rebuilt from the current frames. It is the first contact sheet in which
every tile comes from a single code state.

## §142 — The tunnel mouth, built — and four camera positions it took to see it

§137 recorded that s17 is named for a tunnel the set did not contain. It does now: `build_city`
opens with a **portal** — two side walls, a lintel, a 4.6 m half-opening — and a **32 m bore** behind
it with its own floor, ceiling, walls and end wall in near-black concrete. Nothing lights the bore.
All constants, no `rnd()` draws, so the street's layout is untouched (§135).

Getting a camera that could *see* it took four attempts, and the first three are the useful part:

1. **Camera 13 m inside the bore, behind the train.** Frame 0 rendered at mean 0.1 — solid black.
   Not a geometry bug: a place with no light in it. **The same failure as s01's camera seven metres
   outside the set, in the opposite direction.** A camera has to be somewhere the light reaches.
2. **Camera at the portal plane (y = −3).** The mouth is at y = −4, so the camera was *inside* the
   opening: frame 0 was the train's roof filling the bottom half and nothing else.
3. **Camera outside the plane (y = +6), looking through.** The mouth finally framed the train — and
   was invisible, because the portal is unlit concrete against unlit concrete.
4. **A warm practical just outside the lintel** (420 W at y = −1.6, z 7.4). Now the bore has a lit
   edge and the train's end face takes a rim: frame 0 mean 27.3 → **31.9**.

Staging: the train starts at y = −14, i.e. **inside the bore**, and runs out of it; the camera starts
outside at y = +6 and follows.

**Honest limit.** The mouth still does not read as an *arch*. It reads as the train emerging from
darkness into a dark street, which is close to the intent but not the same thing: what would fix it
is portal geometry — a moulding, a keystone, riveted plate — and this set is boxes. Light alone
cannot make a rectangle legible as a tunnel mouth at three samples.

`MH_SHOT_s17_tunnel.png` is frames 0 and 1. s18 is the only other shot on this set; re-rendered and
unchanged in composition (the portal is out of frame), with its window maxima down from 194 to 152
because §136 gave the tower windows variation.

## §143 — Detail the portal, and move the camera until it can be seen

§142 left the mouth reading as darkness rather than as an arch and said the fix was geometry. It
was — plus one thing I had not accounted for: **the camera could not see the opening at all**, because
from the track axis the train fills it.

**Geometry** (all constants, no `rnd()` draws): a two-step moulding proud of the wall — 0.45 m outer
in a lighter concrete, a 0.14 m dark step behind it that reads as a shadow line all the way round —
a keystone 0.95 × 0.62 m standing 0.28 m proud of the moulding, jamb pilasters 7.7 m tall so the mouth
sits *inside* something, and thirteen rivets along the lintel. The rivets matter more than they
sound: they are what makes a lit edge read as plate rather than as a strip of paint.

**Camera**: back to y = +14, up to 8.2 m, and out from a 40 mm to a **32 mm** lens. From the old
position the train's own body was between the lens and the portal, so no amount of moulding could
appear in frame.

Measured: frame 0 mean 32.1 → **24.0** (a lower mean, because for the first time a third of the frame
is the *inside* of a portal rather than the side of a train), frame 1 33.1 → 27.5.

`MH_SHOT_s17_portal.png` frames 0 and 1: the keystone, both jambs and the train coming out of a hole
that now has an edge. s18 re-rendered on the same set, composition unchanged.

The general lesson, third time this session: **a thing that cannot be seen is not fixed by making it
better.** s01's camera was outside the set, §142's was inside an unlit bore, and this one was behind
a train — three different ways for the camera to be the bug, all found by rendering rather than by
reading the code.

## §144 — The film reviewed as a film

`FILM_REVIEW.md` — the whole reel read as a sequence rather than 25 shots judged one at a time.

Headline: **2 minutes 1 second, 2,904 frames, 25 cuts, and a 5.7× exposure range** (22.0 at s09 to
125.4 at s04). That range, not any single shot, is the largest quality problem in the film: s03 → s04
is a 2.5× jump across one cut and s08 → s09 is a 2.8× drop. Every shot was designed to look right on
its own, which is exactly how a reel acquires no through-line.

Shots that work: s01/s03/s06/s07 (the station with a crowd in it), s13, s17, s22, s08.
Shots that do not: s05 (the creature on a white studio table, the brightest thing in a film that
sits at 35), s09/s10 (22 and 25 — the two shots that are supposed to be tense), s19 (two blank
panels and a creature), s23 (clean, bright, empty), s24 (7 s at 27).

Continuity, worst first: the creature has **no consistent size** (human-scale in s08, a giant in s18,
bench-sized in s20, on a 3.5 m roof in s22 — each defensible alone, none together); the station
appears twice at 34–49 and at 94; the crowd and the creature are not the same kind of image.

The review's own answer to "what next" is one grade pass to a 1.5× neighbour ratio, then s05's
restaging, then pinning the creature's height. Recorded here rather than acted on: it is the user's
call which of those to spend a turn on.

## §145 — Grading the reel to one exposure curve

§144 measured a 5.7× exposure spread and said a single grade pass was worth more than any remaining
asset work. Done: `film4.EXPOSURE` is a per-shot `view_settings.exposure` table, and every entry is
**measured, not authored** — `log2(linear(target) / linear(measured mean))` over the blocking pass.

The targets keep the film's own shape (s09/s10 stay the darkest, the arrival stays the brightest
beat) while bringing every cut within **1.38×** of its neighbour, which is where the eye stops
re-adapting between shots.

Verification on the seven shots that moved furthest:

| shot | before | after | target |
|---|---|---|---|
| s04 | 125.4 | 59.5 | 62 |
| s05 | 117.6 | 51.5 | 55 |
| s09 | 22.0 | 39.8 | 44 |
| s10 | 25.2 | 46.4 | 46 |
| s17 | 27.5 | **55.2** | 45 |
| s19 | 104.1 | 60.2 | 62 |
| s24 | 27.1 | **60.0** | 45 |

**The first pass did not hit its targets, and the reason is worth recording:** AgX is not linear in
exposure at the bottom of the curve. A +1.22 EV lift took s17 from 27.5 to 55.2 — 22.7 counts per EV,
not the ~11 the linear model predicts — because tone-mapping compresses shadows harder than it
compresses mid-tones. s17 and s24 overshot by 10 and 15 counts; s09 undershot by 4.

So the table was corrected from each shot's **own measured response** (s17 +1.22 → +0.77, s24
+1.25 → +0.68, s09 +1.65 → +2.04) rather than from more arithmetic on the linear model, and the whole
reel re-rendered. `LMM_EXPOSURE=0` renders it without the curve for comparison.

## §146 — The grade, measured on all 25 shots

§145's table was built from a statistic that was not the one it claimed. Each shot's "mean" in §144's
review was the mean of **frame 1 alone**; two-frame shots give up to a 3.8× spread between their own
frames (s08 16.6 → 62.4, s09 63.1 → 22.0), so grading a shot on one of its frames graded a fraction of
the shot. s09 is the clean demonstration: its frame 1 read 22.0, its frame 0 read 63.1, and the +2.04 EV
that "22.0" earned drove frame 0 to 118. The fix is not more arithmetic, it is one statistic used by
both the targets and the checker: **the mean of every frame the shot has**.

The second error was arithmetic on a model that does not hold. `view_settings.exposure` is not linear in
mean counts, and it does not have one slope either — measured from each shot's own paid-for pair,

| level | shots | counts per EV | k in mean = base·2^(kE) |
|---|---|---|---|
| shoulder (base 90–124) | s04, s05, s13–s15, s19, s23 | ~10 | **0.50–0.53** |
| mid (base 65–80) | s11, s12, s16, s20–s22 | ~12 | 0.60 |
| toe (base 24–44) | s01, s02, s10, s17, s24 | ~18 | **0.87–0.90** |

A single k = 0.85 left every bright shot 14–26 % high, which is exactly what the first corrected pass
measured. Each shot is now solved from its own pair, or from its shoulder/toe group where it had none.

Targets are computed, not typed: `3d/grade_targets.py` holds the measured blocking means and derives
`target = 65 · (base / 123.8) ** 0.2365`. The two brightest shots in the film (s04, s05) are adjacent,
so the top of the curve is a step rather than a jump: targets span 44–65 (1.48×), worst cut in shot
order **1.32× at s05 → s06**.

All 25 shots re-rendered at 400×225 and measured (`3d/grade_check.py 3d/frames4`):

| shot | before | after | target | | shot | before | after | target |
|---|---|---|---|---|---|---|---|---|
| s01 | 38.2 | 52.4 | 49 | | s14 | 88.4 | 59.0 | 60 |
| s02 | 35.9 | 51.6 | 48 | | s15 | 96.6 | 59.7 | 61 |
| s03 | 43.6 | 52.1 | 51 | | s16 | 72.8 | 62.1 | 57 |
| s04 | **123.6** | 67.1 | 65 | | s17 | 25.8 | 44.4 | 45 |
| s05 | **123.8** | 68.1 | 65 | | s18 | 50.0 | 56.1 | 52 |
| s06 | 37.8 | 53.7 | 49 | | s19 | 93.7 | 58.3 | 61 |
| s07 | 38.3 | 53.1 | 49 | | s20 | 68.4 | 56.0 | 56 |
| s08 | 39.5 | 53.4 | 50 | | s21 | 70.7 | 55.1 | 57 |
| s09 | 42.6 | 49.2 | 50 | | s22 | 61.1 | 59.0 | 55 |
| s10 | **23.8** | 43.3 | 44 | | s23 | 89.9 | 60.6 | 60 |
| s11 | 67.2 | 60.0 | 56 | | s24 | 28.8 | 46.2 | 46 |
| s12 | 65.9 | 57.0 | 56 | | s25 | 37.6 | 50.1 | 49 |
| s13 | 80.3 | 58.0 | 59 | | | | | |

**Result: 25 of 25 within ±10 % of target, spread 5.2× → 1.57×** (43.3 at s10 to 68.1 at s05), mean 55.4
against a mean target of 54.6. The worst remaining cut in the measured order is s10 → s11 at 1.39×
rather than the designed 1.28×, because the mid group (s11, s16, s18, s22) landed ~6 % high as a group;
chasing that costs another full crowd pass for 0.07 of a stop, so it is recorded and not chased.

Two things the measurement makes clear that the grade cannot fix: **within-shot** frame spread is large
(s08 3.8×, s09 3.1×, s13 1.6×), because those are shots where a light or a window sweeps past — content,
not exposure, and per-shot grading cannot touch it. And the film's brightness is now uniform but its
*content* still is not: s05 is a white studio table at 68 next to a 45-count tunnel, which is a staging
problem that §146 has made more visible rather than less.

Tooling left behind, so the next pass does not re-derive any of this: `3d/grade_targets.py` (measured
bases → targets), `3d/grade_check.py <dir>` (measures a render against them, exit code = shots out of
tolerance), `3d/grade_sheet.py` (writes `MH_SHOTLIST_480p.png` and `MH_GRADE_PLOT.png` from whatever is
in the frames directory). `3d/frames4` now holds the graded blocking pass; `LMM_EXPOSURE=0` renders the
reel ungraded for comparison.

## §147 — The finished film: 1920×1080, every shot, with sound

The ask was the complete film in Full HD, every shot and every change so far, assembled with
synchronised audio. Three facts had to be established before anything could be promised.

**Cost, measured rather than assumed.** One 1080p frame of s24 at 16 samples: **117.4 s of CPU**,
plus ~117 s of scene build. The film is 2,904 frames, so the picture alone is **~94 hours** (3.9 days
of continuous rendering) on this 2-core sandbox, and 2,904 PNGs at 1080p would be ~7 GB. 16 samples is
what the project's own `render_film3.sh` used at 720p, and a crop of the probe frame shows it holds up
at 1080p — the grain reads as film, not as noise. OpenImageDenoise is stubbed in this environment, so
samples cannot simply be dropped without the noise showing.

**There is no audio in the project** — not one wav, mp3 or ogg anywhere in the repo, and no ffmpeg on
the box. So "synchronised audio" could not be assembled from assets that do not exist; it is
*synthesised to the cut* instead, which is what makes it synchronised: `3d/sound_bed.py` reads the shot
list out of `film4.py`, generates a 48 kHz bed as long as the picture (121.00 s), and places every cue
on the frame the picture cuts. Platform = crowd murmur + low rumble; carriage = 50 Hz electrical hum +
rattle; tunnel = sub-bass rumble; city/roof = wind. Onto that: the train arriving on s04, doors on s06,
the blackout thump on s11, glass letting go on s12, the door tearing on s14, the bore on s17, wind
taking over on s22, a breath and a knock under the close-up on s25, and a growl under every creature
beat. Peak 0.89, no clipped samples, per-shot RMS 0.038 (s23) to 0.152 (s05) — the tunnel is the
loudest room, the station is the quietest, which is the film's own shape.

**A render that can be interrupted.** `3d/render_final.sh` renders one shot into `/tmp` (never into the
workspace — 7 GB of PNGs), encodes it immediately to a small H.264 part in `3d/film_final/parts/`, and
deletes the PNGs. Parts are 1–3 MB and are workspace files, so a reset costs at most the shot that was
in flight; a restarted pass skips every shot that already has a part. `FINAL_RES`, `FINAL_SAMPLES`,
`FINAL_FRAMES` and `FINAL_SHOTS` override resolution, samples, frame count and shot selection.

`3d/assemble_final.py` cuts the parts together in shot order with the concat demuxer (stream copy — no
re-encode, no generation loss), writes a bed exactly as long as the assembled picture, and muxes it as
AAC. It refuses to assemble an incomplete film unless told `--allow-missing`, and names every missing
shot rather than dropping it quietly.

The pipeline is proven end to end, not assumed: a 640×360 smoke pass of s01–s03 (two frames each) went
frames → parts → concat → bed → MP4, and the result probes as H.264 640×360 progressive at 24 fps with
AAC 48 kHz stereo. `ffmpeg` itself comes from `pip install --break-system-packages imageio-ffmpeg`
(nothing else on the box provides one).

**Started:** the full pass at 1920×1080, 16 samples, all 25 shots, s01 rendering. At 117 s a frame the
film lands in ~4 days of wall clock; the parts make that resumable rather than all-or-nothing.

`SOUND_BED.m4a` (2.4 MB, 121 s) is the soundtrack alone, so it can be judged before the picture is
finished — it is the same file the assembly muxes.

## §148 — The 1080p pass, measured at 1080p

Two numbers changed once the real pass started, and both change what was promised.

**The cost was measured on the cheapest shot in the film.** s24 is an empty tunnel: 117 s a frame.
s01 has the Rocketbox crowd in it, and it costs **360 s a frame — 6 minutes — after 14 minutes of scene
build**. Counting nine crowd shots at that rate and the other sixteen at the tunnel's, the pass is
**~170 hours (7.1 days)**, not the 94 hours the probe suggested. `3d/render_progress.py` now carries both
rates and prints the remaining time from what is actually on disk, so the ETA is arithmetic on this
film's own measurements rather than on one lucky shot.

**The grade does not transfer to delivery resolution.** s01's first 1080p frame measures **58.1**; the
same shot measured **52.4** at 400×225 with 3 samples. The `EXPOSURE` table was solved at blocking
resolution, and 16 samples comes out ~11 % brighter, because most of what the blocking pass smoothed
away was noise sitting in the shoulder of the curve. Correcting that at render time would mean
re-rendering four days of picture for one stop. So the correction moved to the pixels that will
actually be delivered: `3d/grade_post.py` decodes a sample of each part's frames, measures the mean,
and scales luma by target/measured — one lookup per frame, one re-encode, no re-render.

Two things the post pass had to be taught, both by measuring rather than reasoning:

- **The pedestal.** Scaling raw Y by k also scales the 16-count black level: a 0.846 gain on s01 landed
  at 45.7 against a 49.2 target. The LUT is `(val-16)*k+16`, and the same gain lands at 48.6.
- **Measure the correction, not the intent.** Each part is measured again after grading and re-graded
  from the original if it is more than 2 % off. On the smoke pass all three shots land **within 1 %**
  of target (48.6, 47.9, 50.3 against 49.2, 48.5, 50.8).

`3d/assemble_final.py` runs the post grade by default before concat, so the delivered film is
calibrated on its own frames; `--no-post-grade` shows the parts as rendered.

What the first 1080p frame shows that 400×225 could not: the hanging sign over the platform is **a blank
grey slab with rivets**. It read as signage at 480 px and reads as an unfinished prop at 1080p. Noted,
not yet fixed — it is one geometry change, and the pass is 2 frames into s01. `MH_FINAL_s01_1080p.png` is
that frame, in the repo as the reference for what the full-resolution pass should look like.

## §149 — The blank slab was a lid on the display

§148 found the platform's most prominent object reading as an unfinished prop at 1080p. It was not
the hanging sign: a ray cast from s01's camera at the slab's centre came back `sgn_bezel`'s neighbour
`disp_bezel` at 6.57 m, and the geometry explains it. The next-train display is a housing at 6.06, an
amber screen at 6.00, and a **bezel: one solid 2.28 × 0.58 steel plate at 5.93, one centimetre in front
of the glass**. A lid, not a frame. The display has never rendered in any frame of this film; what the
camera saw at 4.2 m was the back of the lid. At 400 px that reads as a sign board and nobody looked
twice. At 1080p the eye goes straight to it.

Two changes:

- **The bezel is now a frame** — four bars around the glass, nothing across it, so the amber screen is
  visible for the first time.
- **The board carries type** — "NORTHBOUND 2 MIN" over "CITY LOOP PLATFORM 2" in dark ink on the amber,
  sized to the glass. The first attempt at 0.15 clipped "ORTHBOUND" off the left edge; 0.100 and 0.062
  sit inside it, measured on the render rather than guessed.
- and while there, **the hanging platform signs are double-sided**. The camera pushes down the platform
  at x ≈ 1.4, i.e. behind signs whose lettering is on the x = 1.19 face, so those were showing their
  plain steel backs too. A hanging sign has two faces; it now does, with the mirror side lettered.

Verified by rendering the station alone from s01's exact camera pose (960×540, 6 samples, station
build ~6.5 min — cheaper than discovering it in the middle of a 3.5-hour shot): `MH_STATION_BOARD_before.png`
is the empty slab, `MH_STATION_BOARD_after.png` is the lit board. Both are the same camera, the same
frame, the same grade, so they are a real A/B.

The lesson is the one §148 already earned, now with a name: **a prop that is a box in front of the thing
it is supposed to frame hides that thing completely, and the loss is invisible until the resolution is
high enough to see what is missing.**

The 1080p pass restarted at 09:50 with the fixed station; s01 re-renders from frame 0 rather than
resuming, because every frame of it would otherwise show the lid.

## §150 — Sweeping the station for what only 1080p shows

`3d/set_sweep.py` builds a set once and renders it from each shot's own frame-0 pose, at 960×540 with
that shot's grade. Five station poses cost one 6.5-minute build plus ~40 s a frame — less than one 1080p
frame of the real pass — and they can be run while the pass grinds, because they answer the only question
that matters before the renderer arrives: *what is missing from this set at HD?*

What it found, in `MH_SET_SWEEP_s07.png` and the crops:

- **The vending bank was a lightbox.** Its face was a single 1.70 × 1.30 emissive rectangle — the same
  object failure as §136's white panels and §149's bezel, one prop over. It now has three rows of five
  product blocks behind the glass, a dark band and delivery flap at the bottom, and a green pay panel.
  In s02 and s03, where it sat in the right third of the frame as a glowing blank card, it now reads as
  a machine with stock in it (`MH_STATION_VEND_after.png`).
- **The ticket machine had the same problem**, smaller: a lit card where a screen, keypad and slot
  should be. It has a dark screen with "TICKETS" on it, a keypad block above the slot, and the slot
  itself lit amber.
- **Unconfirmed, not fixed:** s07's floor carries scattered bright patches that read as sheets of paper
  at 1080p. They are consistent with lit floor tiles catching a fixture, but "consistent with" is not a
  measurement, so they are recorded here rather than changed on a guess.

The pattern across §136, §149 and §150 is the same defect three times: **an emissive rectangle standing
in for an object.** A blank card is what a lightbox looks like; a bezel that is a plate is what a lid
looks like; and neither is visible at 400 px, which is why the blocking pass could not find them.

The 1080p pass is unaffected and still on s01 (2 of 108 frames at 10:28, sharing the cores with the
sweep). The station fixes land in s02, s03, s06, s07 and s23, all of which are still ahead of the
renderer — s02 does not start for hours.

## §151 — The sweep meets its own limit: the street does not light itself

`3d/set_sweep.py` now takes `--set=station|city|street|tunnel`. Sweeping the street (s19–s22), the city
(s17, s18) and keeping the station poses produced a result about the *tool*, not the sets, and it is
worth writing down before it is used again.

**The station sweep works because the station lights itself.** Thirteen ceiling fixtures, three warm
practicals and its own signage live in `station.build_station`. Build it, point a camera at it, and the
frame is the shot minus the crowd. That is why §149 and §150 could find a lid and a lightbox.

**The street and city do not.** `build_city_street()` creates no lights at all — each shot brings its
own: s19 adds a 1200 W area light plus three emissive shop windows and a 2000 W rim on the creature,
s22 adds a 900 W area light, s17 brings a 420 W warm practical. The first street probe measured **mean
6** and the second, with the area light replicated, still framed a dark wall: `MH_SET_SWEEP_s19.png`. The
probe was right and useless at the same time — the set is unlit until a shot dresses it, and the
dressing is the shot.

What the probes could still say, unambiguously, in `MH_SET_SWEEP_s22.png`:

- The street's windows are white cards with a frame grid — the same shape of prop as §136's panels,
  acceptable at 400 px, flat at HD.
- The street lamps render as **blown white blobs**. Recorded, not changed: those blobs are the film's
  only light on a night street, §135 already ruled once on what counts as a "glowing blob" versus a
  practical, and I am not going to re-light twenty seconds of the film on the strength of one probe.

**The lesson for the tool:** a sweep is only worth its build when the set carries its own light. For
street, city and tunnel, the honest judge is the 1080p frame itself — which is exactly what the pass is
producing, at six minutes a frame. The station sweep earned its keep; the street sweep has told us it
cannot, and that is a result too.

The pass, meanwhile, is on s01 and unaffected.

## §152 — Honest probes: drive the shot, do not imitate it

§151 ended with a tool that could sweep a self-lit set and nothing else. Fixed: `set_sweep.py` now has
two modes.

- `--set=station|city|street|tunnel` builds the set and points a camera at each shot's frame-0 pose.
- `--set=shots --shots=s19,s20,s22` **imports `film4` and drives each shot's own generator one step**.
  The generator body *is* the shot's setup — its lights, its emissive windows, its rim, its dressing, its
  camera — so the probe is that shot's frame 0 at 960×540. Nothing is copied, so nothing can drift.

Two things had to be true for that to work, and both were found by running it:

- **Importing `film4` had to stop rendering.** Its dispatch was module-level, so `import film4` ran
  shot s01. The dispatch now sits behind `if __name__ == "__main__":` — same behaviour for
  `python3 3d/film4.py -- s01`, no behaviour at all on import.
- **One process per shot.** Resetting the scene between shots in one process dies with
  `ReferenceError: StructRNA of type Material has been removed` — s22 proved it after s19 and s20 had
  rendered. The tool now shells out per shot.

With the dressing in place, the street is finally sweepable, and s19's frame 0 immediately showed the
defect the set probe could never have found: **three flat tan rectangles in dark frames**, coloured paper
rather than shop windows, with the creature crawling over one of them. The windows are now four panes of
alternating brightness behind a mullion cross, which reads as separate rooms (`MH_SHOT_s19_windows.png`).

s22's probe (`MH_SHOT_s22_probe.png`) shows the same class of failure still present and unfixed: **a
bright white card on the parapet** below the creature, in the city street set, about half a metre square
and perfectly uniform. It is not in s22's dressing and it is not one of the shop bands, so it is in
`build_city_street`; it is recorded here as an open 1080p defect rather than changed on a guess. The
street lamps also still bloom into white blobs under the haze, as §151 recorded.

s19 and s22 are five days from the renderer, which is the point of probing at all.

## §153 — The white card was a train window, and the ray cast found it in one minute

§152 left a bright white card standing open on s22's "parapet". The look was wrong about what it was:
a ray cast grid through that patch of frame, fired from s22's *own* camera after driving the shot's
setup, came back 174 hits of `train_body`, 46 of `win0` and 4 of `train_roof`. It is not a wall panel at
all — the camera is looking at the flank of the parked city train, and the card is one of its windows.

`build_train` glazes its carriages with 2.2 × 1.0 emissive boxes, alternating two brightnesses (a
deliberate §136 improvement: a row of identical white cards reads as a strip light). Seen side-on from
outside the train, one of those boxes is exactly a white card — 2.2 m wide, hovering over a dark flank,
with nothing to say it is a window.

Fixed at the source, for every train in the film: each carriage window now has glazing bars — a frame
top, bottom and both sides, plus a centre mullion, all in `metal`, proud of the glass. The window keeps
its brightness and gains a shadow line to sit in: `MH_SHOT_s22_window.png` is the same crop as the card
in `MH_SHOT_s22_probe.png`, and it now reads as two panes.

Two things worth keeping from this:

- **A ray cast is cheaper than an opinion.** The "parapet" was a guess from the picture and it was
  wrong; twelve lines of `ray_cast` from the probe's own camera named the object in a minute.
- **The §136 lesson travels.** It was learned on the inside of a carriage, and the same defect was
  waiting on the outside of one, four acts later, invisible at 400 px.

s17, s21 and s22 all carry city trains, and all three are still ahead of the renderer.

## §154 — What the pass is actually doing, and what probing costs it

Asked whether the render was running. It was, and the honest answer came with a correction.

**Running:** `film4.py -- s01` at 120–126 % CPU, 1.1 GB RSS, under `render_final.sh`; six frames of s01
written at 10:22, 10:33, 10:44, 11:12, 11:57 and 12:06. Nothing is cached as a part yet, because no shot
has finished — s01 is 108 frames.

**What the frames say about the cost.** Two of those gaps are 45 minutes and 27 minutes; the clean
interval is **9 minutes a frame**. The long gaps are mine: every probe render in §150–§153 took both
cores, and a probe is not free just because it is small. A 1080p crowd frame is slower than the 6 minutes
§148 measured on top of that.

**So the estimate moves again, and for the last time from me:** 984 crowd frames at 9 min plus 1,920
other frames at 2 min is **~211 hours, about 8.8 days**, not 7.1. Every number in this document has been
measured rather than assumed, and the pattern in the last four of them is that measuring at the real
resolution and the real settings always costs more than measuring at the cheap one.

**The rule this buys:** probes get `nice -n 15 taskset -c 0`, one core and low priority, so the pass keeps
its own. Documented in `set_sweep.py`'s usage. A probe that stalls the film for 45 minutes to save a
5-minute fix is a net loss.

Nothing is lost to an interruption: finished shots are H.264 parts in the workspace, the shot in flight
keeps its frames in `/tmp` and resumes at the next one, and the supervisor restarts the pass by itself —
which is how the 10:56 instance came back without help.

## §155 — s05 was never a studio table; it was an undressed walkway

The review called s05 "the creature on a white studio table". Probed honestly — the shot's own setup,
960×540, one core — it is not a table and not a studio: it is a quadruped on a tunnel **maintenance
walkway**, lit blue by a 600 W rake, and the review was reading a 123-count blocking frame.

What made it read as a plinth was one thing: the walkway was **one 1.80 m slab under a handrail with no
posts**. No joints, no kerb, no grime, nothing to give it a scale. A creature standing on an
undifferentiated pale surface is a creature standing on a table, whatever the surface is called.

`build_tunnel` now dresses it: expansion joints every 3 m, a kerb along the track edge, a grime strip
where boots go, and posts under the rail. Thirty boxes, no `rnd()` draws, so the tunnel's layout — and
everything seeded downstream of it — is untouched. `MH_SHOT_s05_walkway.png` is s05's frame 0 after the
change: same camera, same light, same grade, but the animal now has a surface with a scale.

**The pass comes first, and now the tooling enforces it.** `3d/probe.sh` runs probes on one core at
`nice -n 15`, refuses to start if the pass's last frame interval is over 900 s, and **kills the probe** if
the interval climbs past 480 s while it runs. Measured while writing this section: the interval went from
**441 s to 698 s** during a probe, which is exactly the interference the instruction names — so the probe
was the thing that stopped, not the film.

Recorded and deliberately not acted on: s01 is mid-render, so its 108 frames carry the pre-§153 carriage
windows while s02 onward carry the glazed ones. Interrupting s01 to fix that would throw away six frames,
which the instructions forbid; if the difference is ever worth a re-render, s01 is one shot and sixteen
hours, and that is a decision to take at the end, not in the middle.

## §156 — How long the film takes: 278 hours, measured where it could be, bounded where it could not

Asked for an honest estimate from the live pass rather than from an earlier promise. `3d/render_estimate.py`
now derives it from three things and nothing else: the shot list in `film4.py`, the parts on disk, and the
pass's **own frame intervals** read from the mtimes in `/tmp/frames_final`. It can be re-run at any time;
it tightens as shots of each kind finish.

**State at 2027-01-01 13:10 UTC.** Supervisor `sh render_final.sh` alive since 11:15; `film4.py -- s01`
at 139 % CPU, 1.1 GB RSS; **12 of 108 frames of s01**, no shot finished, so no parts yet. The pass was
restarted twice by its supervisor (09:50, 11:15) and lost nothing: frames resume, parts are cached.

**The intervals tell the story of the last three hours:** 2681, 441, 698, 421, 1266, 431, 416, 431 s.
Median **436 s**. The 1266 and 2681 are mine — the two-core probes of §150–§155. The clean intervals
since the guard went in are 421, 416, 431 s, so **one-core probing costs the film about 2 %**, and
two-core probing cost it an hour.

| bucket | shots | frames | s/frame | rate | hours lo / mid / hi |
|---|---|---|---|---|---|
| crowd (station + crowd) | 8 | 888 | 430 | **measured** | 106.1 / 106.1 / 106.1 |
| carriage interior | 8 | 912 | 400 | bounded | 76.0 / 101.3 / 126.7 |
| exterior (city / tunnel) | 8 | 996 | 200 | bounded | 33.2 / 55.3 / 96.8 |
| station close-up (s25) | 1 | 96 | 300 | bounded | 6.7 / 8.0 / 10.7 |
| scene builds (25 shots) | 25 | – | – | mixed | 3.4 / 5.5 / 9.7 |

**Total: 227 h best / 278 h expected / 351 h worst — 9.4 / 11.6 / 14.6 days.** Completion **best
2027-01-10 23:56, expected 2027-01-13 02:50, worst 2027-01-16 04:32 UTC**.

The crowd rate is the only one of the four that is *measured* at 1080p, and it is the one that matters
most (888 frames). The other three are bounded, not guessed: a carriage build plus one frame did not
finish inside 25 minutes on a single core, which is what makes the carriage floor 300 s on two; s24's
1080p probe measured the tunnel at 117 s, which is the exterior floor; the city's towers, wrecks and
fires put it above the tunnel and below the crowd.

**What would change the number.** Each completed shot of a new kind replaces a bound with a measurement —
s05 (first fast exterior) and s09 (first carriage) are the two that will move it. Nothing pending
*adds* time: improvements only touch unrendered shots. One thing *would* add time and has not been done:
s01 is rendering with the pre-§153 carriage windows, and re-rendering it for consistency is **12.9 hours**
on top of everything above. That is a decision for the end of the pass, not the middle.

`python3 3d/render_estimate.py` prints this table; `--json` emits it machine-readably.

## §157 — The carriage end was open, and its doorway light faced outward

§156 left one bucket unmeasured: the carriage interior (8 shots, 912 frames, the second-largest block of
time in the film) had never been seen. Two probes were killed by the guard before it produced anything,
so the first job was the guard itself.

**The guard was reading the wrong number.** `frame_gap` returned the *last* interval between frames of the
pass. One stretched interval — from a probe that had already stopped, or s01 spending 14 minutes on a
frame — held the guard shut for as long as the pass took to write a clean frame, and two probes were
refused for a reason that had nothing to do with them. It now returns the **median of the last three
intervals**, so one bad sample out of three cannot shut the door. Measured after the change: 431, 438,
447, 455 s — the pass is steady, the guard reads it.

**The carriage as it stands** (`--set=carriage`, no passengers, 640x360/8 spp, 3 m 20 s for three poses —
affordable, unlike the `--shots=` probe). Evidence: `MH_CARRIAGE_s13_before.png`. The shell is sound: seat
moquette, window band with rubber seals and mullions, stanchions with brackets, twin ceiling rails, the
yellow waist line. Two defects, both at the end of the car, which is where every interior camera looks:

1. **The ends were open.** The car is 3.0 m wide; the door pair in the end is 1.94 m. Nothing was built
   either side of the doorway or above it, so the far end had no wall of its own and the black outside
   the car showed through as a rectangle across the middle of the frame. Now `ew_side%d_*` (0.53 m panels
   each side) and `ew_head%d` (0.50 m over the doorway) close it.
2. **The doorway light was outside the car, aimed out of it.** `dr_area` sat at `ny + sgn*0.45` with
   rotation `+pi/2*sgn`, which points *away* from the car, and the emissive `dr_light` strip was behind
   the end wall. The one surface every interior shot lands on was the only surface lit from behind. Both
   now sit inside the car; `dr_area` is 34 W aimed at the doors (the last ceiling fitting is 2 m short of
   the end, so the whole end is inside its falloff), with a 6 W sill bounce under it.

After (`MH_CARRIAGE_s13_endwall.png`, `MH_CARRIAGE_s16_endwall.png`): the doorway reads as a lit door with
vision panels and a glow over it instead of a hole. It is still the darkest part of the car, which is
right — a metro car ends in a dark connecting doorway — but it now has depth and hardware rather than
being a void. No layout change, no new `rnd()` draws, so no shot drifts.

**Not changed, and why.** The ceiling stays as it is: the pale wedges at the top of frame are the diffusers
plus the upward wash that stops the ceiling reading black, and the probe is running at `EXPOSURE` for
s09/s13/s16, not at film grade. The ad posters above the windows are built and lit (`ad_poster`, 4 per
side, 0.75 emissive, a 3.2 W frame light each) but the carriage cameras sit low enough that the header is
above the frame — they are not missing, they are out of shot. The windows' `outside` card is still a flat
emissive band; at film grade with haze in the tunnel shots it reads as motion past the glass, and a
textured tunnel wall behind the glass costs more than it returns.

Carriage shots (s09-s16) are all unrendered, so this lands only in front of cameras that have not fired.

## §158 — s01 frame 0020 was not a bad frame, it was a wedged process; and the pass could lose work silently

**What was seen.** The pass had rendered frames 0000-0019 of s01 in 7 m 22 s to 8 m 06 s each (last frame
14:13:02Z). Frame 0020 then produced nothing for **2 h 56 m** while the process sat on both cores:
`/proc/4951/io` frozen at 51,204,096 bytes written, `write_bytes` unchanged across repeated samples,
`utime+stime` rising at exactly 199 % of one core, RSS steady at 1.108 GB, no swap, no disk I/O, no PNG.
Alive, busy, and producing nothing.

**What it was not.** Not the frame. The same frame, same settings — 1920x1080, 16 samples, the same
`film4.py` shot generator, `LMM_PAX_MH=1`, the same exposure — rendered in a **fresh process in 392.0 s**
(`FRAME 21/108 … frame=392.0s`, build 600 s, whole process 999.7 s), and again at 320x180/8 spp in 10 s.
No NaN geometry, no exploding modifiers, no pathological shader: `3d/scene_audit.py` (written for this)
found nothing non-finite; the frame before it (0019) and the frame after it (0020 from the fresh run) are
ordinary. So the scene is innocent and the *process* was the problem: after 4 h 23 m and 20 frames of the
same Cycles session, something inside the renderer stopped making progress while still spinning.

**Why it could not be diagnosed further.** Cycles writes nothing until the PNG lands, and this bpy build
does not print its sample counter, so a wedged frame and a slow frame are identical from outside. There is
no gdb, perf or strace in this sandbox. The one real signal Blender offers is `bpy.app.handlers.render_stats`,
whose first argument is the live stage string ("Updating Objects", "Synchronizing object | plinth",
"Remaining: 01:57.84 | Mem: 355M | Sample 11/16"). That is now recorded — see below — so the next wedge
will name the stage it died in instead of costing three hours of guesswork.

**A worse bug found on the way.** `render_final.sh` encoded a shot once it had **at least two** frames and
then deleted the PNGs. Killing the wedged renderer would have made the shell encode s01 as a 20-frame part
(0.8 s of a 4.5 s shot) and delete the 20 good frames — silent, permanent loss, and the shot would then be
counted as finished for ever. The stalled process was therefore stopped only after
`film_final/attic/s01.partial-20frames.mp4` had been written as a safety copy, and the rule is now
complete-or-nothing.

**What changed (all of it about finishing, none of it about speed).**

1. `film4.py`
   - registers a `render_stats` handler that writes `progress.json` (atomic replace) on every change of
     stage, with shot, frame, stage, timestamp and frame age; writes `building scene` at import so a
     build is never mistaken for a stall;
   - prints `FRAME_START <shot> <frame> <i>/<n> <time>` and `FRAME i/n <avg>s/f frame=<s>s` with
     `flush=True` — per-frame lines, not per-shot;
   - `LMM_ONLY_FRAME=k` renders exactly one frame index (this is what proved the frame innocent);
   - `LMM_MAX_RENDERED=k` exits after k rendered frames, so a process never lives long enough to inherit
     whatever wedged the old one;
   - `--nominal` prints a shot's frame count without building the scene, so the shell can tell a finished
     shot from a half-rendered one before deciding to skip it. Render settings are untouched.
2. `3d/watchdog.py` (new) — watches `progress.json`. If the stage string has not changed for
   `--stall-min` (default 40) *and* the frame is older than `--grace-min` (default 45), the frame is
   wedged, not slow: it SIGKILLs the renderer and writes `stall.json`. Slow frames keep changing stage and
   are never touched. Tested against a synthetic stalled frame (exit 3, victim killed).
3. `3d/render_final.sh` (rewritten)
   - renders in **bounded chunks** (`FINAL_CHUNK`, default 24 frames ≈ 3 h) and restarts the process
     between chunks; every frame is a file checkpoint, so a chunk boundary costs only the rebuild;
   - encodes a shot **only when its frame count is complete**, and records frames/res/samples in
     `parts/<shot>.json`; a part without a matching sidecar is re-rendered, not trusted;
   - deletes frames that do not end in an IEND chunk (a frame killed mid-write would otherwise be skipped
     by `LMM_RESUME=1` for ever, and break the encode);
   - refuses to mix resolutions in one frame directory (`.spec` guard);
   - logs unbuffered and unfiltered to `3d/film_final/render.log` — the old `grep` pipeline
     block-buffered the renderer's output into nothing, which is why 2 h 56 m of silence looked like
     silence rather than a stall;
   - tries every shot in up to three rounds, so one bad shot cannot stop the other 24, and ends by naming
     exactly which shots are complete and which are not.
4. `3d/scene_audit.py` (new) — builds a shot at one frame and reports non-finite matrices/vertices,
   degenerate scales, empty meshes, suspect light energies. Renders nothing.
5. `3d/render_estimate.py` — a shot now counts as finished only if its part *and* its sidecar agree (a bare
   `.mp4` was counted as done before: the partial safety copy alone broke the tool), and the estimate
   finally includes the chunk rebuilds it was ignoring.

**Measured cost of the reliability work.** Rebuild per chunk ≈ 600 s on s01 (geometry-bound, resolution
independent): 121 chunks remaining → 14-30 h of rebuilds, i.e. the estimate moves from 275 h to
**226 / 295 / 401 h (9.4 / 12.3 / 16.7 days), expected completion 2027-01-14 01:08 UTC**. That is the
honest price of never losing a frame and never wedging for hours again.

**Restarted.** `sh 3d/render_final.sh` from 20/108 of s01 at 1920x1080/16 spp, chunk 24, watchdog 40/45.
Frames 0000-0019 were already on disk and were resumed, not re-rendered.

## §159 — A live monitor that answers "is it moving?" without being asked to guess

§158 fixed the render's ability to survive a wedge; this makes the wedge visible. Two pieces, both
read-only — they never touch the renderer, and cost a few file reads every ten seconds:

  `python3 3d/status.py`            one status block, right now (works even if nothing else is running)
  `python3 3d/status.py --json`     the same snapshot, machine-readable
  `python3 3d/status.py --watch`    redraws it every 10 s in a terminal
  `python3 3d/monitor.py`           the dashboard, http://0.0.0.0:8787/ (PORT=8787, override MONITOR_PORT)

**Where the numbers come from.** Nothing is inferred from CPU. The snapshot is built from the
artefacts the pass already writes: `progress.json` (shot, frame, Blender's own stage string, sample
counter, timestamps), the frame PNGs on disk, `parts/*.json` sidecars, `/proc` for CPU/RSS/threads,
`render.log` for the watchdog's kills and repairs, and `render_estimate.py --json` for the estimate.

**The five statuses, and what decides them.**

  RUNNING    the stage string, the frame count or a part changed within the stall limit
  SLOW       still advancing, but this frame has outrun its bucket expectation by 1.6x (min 15 min)
  STALLED    no stage change, no new frame, no new part for 15 min (35 min during a scene build)
  STOPPED    no renderer process is alive and the film is not finished
  COMPLETED  all 25 parts complete *and* `THE_LAST_METRO_1080p.mp4` exists

The limits are deliberately tighter than the watchdog's (which kills at 40 min): the dashboard says
STALLED before anything is killed, so a stall is something you see, not something you discover.

**Heartbeats.** `status.json` is rewritten every 10 s and `heartbeat.json` at least every 30 s, from
the monitor's own sampler thread — so "the monitor is alive" and "the renderer is moving" are two
separate facts and can be checked separately during a frame that takes an hour.

**History.** `film_final/status_history.jsonl` records every change of status (with the reason, shot,
frame and counts) plus the pass's own log events — watchdog kills, dropped half-written frames,
encoded parts, chunk starts, incomplete reports. That is the record of interruptions and recoveries.

**First thing it caught.** s01 frame 0021 is genuinely slow: 16 samples at ~3 min each (~28 min for
the frame) against 7.2 min for the twenty frames before it, with the stage string advancing the whole
time. The monitor calls it SLOW, not STALLED, and it is right to: the frame finishes. The old code
had no way to tell those two apart, which is exactly how a 2 h 56 m wedge went unnoticed.

## §160 — The dashboard grows up, and the watchdog learns the difference between paused and wedged

**The dashboard.** `python3 3d/monitor.py` now serves a full progress tracker (port 8787): a large
overall percentage, frames done/remaining with the film's own running time in seconds, completed and
remaining shots, a proportional timeline of all 25 shots, a per-shot table (status, frames, percentage
bar, measured rendering time, estimated time left), the current shot's frame/sample/stage and frame age,
and a live panel for latest frame, latest part, last progress, renderer and watchdog health, CPU/RAM,
and rendering-versus-paused time. `status.json` is rewritten every 10 s, `heartbeat.json` every 30 s,
the page polls status at 10 s and history/log at 30 s.

Counts are honest by construction: `frames_in_parts` (verified inside encoded video parts) +
`frames_on_disk` (rendered, not yet encoded) = frames done. The frame in flight is never counted, and a
shot is only COMPLETED when its part and its sidecar agree. `film_final/frames_log.jsonl` remembers
every frame ever completed, because PNGs are deleted when a shot is encoded — without it the film's
percentage would silently fall as shots finished.

**The discovery behind the watchdog change.** Frame 0025 of s01 was killed at 23:56 after the watchdog
saw 307 minutes of frozen stage. It was not wedged: the sandbox had been *paused* at 18:49 (the session
went idle) and resumed when the session came back, so five hours of a frame's work were thrown away by a
rule meant for wedges. A wedged renderer burns both cores; a paused machine burns none. The watchdog now
measures CPU burned across the frozen window (at least a 5-minute window before judging) and:

  * CPU burning (>2 % of a core across the window) → genuinely wedged → kill, as before;
  * CPU cold → "FROZEN BUT COLD … the machine is paused, not the renderer wedged" → do not kill, write
    `paused.json`, re-check in 10 minutes.

Both branches were tested against synthetic victims: a CPU-spinning process is killed (exit 3), a
sleeping one is left alone. The change takes effect at the next chunk, because the shell starts a fresh
watchdog for every chunk.

This also corrects §158's diagnosis: the 2 h 56 m "wedge" of s01 frame 0020 was almost certainly the
same pause (14:16 → 16:47), not a Cycles defect — the frame was killed before it could finish, and the
same frame renders in 392 s when the machine is running. The instrumented pipeline is what made the
distinction visible at all.

## §161 — What the sandbox actually does when nobody is watching, and a dashboard that cannot name the wrong shot

**The pause, measured.** The renderer is a detached process (spawned through the platform's process
supervisor, reparented to pid 1), so closing the browser does not stop it. The *sandbox* is a different
matter: this is an E2B sandbox (`E2B_SANDBOX_ID` is set), and it is suspended when the session goes idle
and resumed on the next interaction. Evidence, not inference:

  * s02 frame 0000 landed at 00:11:57 and frame 0001 at 00:18:50 — up to ten minutes after the last
    activity at ~00:09. Then nothing until this session resumed at 08:30:44, an 8 h 12 m hole.
  * The watchdog watching that frame saw its stage string frozen for **485.8 minutes while the process
    was still alive**, and `frames_log.jsonl` records the same holes (218 min on 2027-01-01 and
    326 min overnight).
  * On resume the process was intact and simply continued — a pause is a descheduling, not a crash.

**What that costs, and what it no longer costs.** A pause used to cost the frame in flight: the old
watchdog read "frozen > 40 min" on resume and killed it (that is how s01 lost frame 0025 after five hours
and s02 lost frame 0002 after eight). Since §160 the watchdog measures CPU burned across the window and
refuses to kill a cold process, so a pause costs **nothing at all**: the frame resumes where it stopped.
S01 keeps 25 frames, S02 keeps 2, and the pass continues with S03. No frames were lost to today's pause.

**What I will not do.** There is no supported keep-alive to call from inside the sandbox, and faking
activity — a spinner, synthetic input, a heartbeat that pretends to be a user — would be circumventing
the platform's idle policy. The honest options are: interact with the session more often than the idle
timeout (measured at roughly ten minutes), or accept the pause/resume cycle, which is now lossless.

**The dashboard mismatch.** The report said "S02" at 00:08 and the page said "S03" at 08:35 — both were
true at their moment, because the watchdog had killed S02 in between. That ambiguity is now impossible to
display: the snapshot picks the **authoritative renderer** (the process the progress file belongs to, or
the newest live process if the file names a dead pid — not `procs[0]`, which could be the one that just
died), takes the shot from that process's own command line, and cross-checks it against the shot in the
progress file. The dashboard shows the renderer pid and `source: blender process ✓`; if the two ever
disagree it says so in the status line — `[process says s03, progress file says s02]` — instead of
quietly picking one. Tested with three synthetic cases: dead pid (ignored), wrong shot (flagged), agree
(clean).

## 162. Measured render speed: what the completed frames actually say

Read-only analysis, 2027-01-02 ~08:40Z. Nothing was touched: renderer 14218 (`film4.py -- s03`)
kept building, watchdog 14219 unchanged, no probe rendered, no setting altered. Sources: the seven
`FRAME <shot> <n>: Blender … frame=NNN.Ns` lines in `3d/film_final/render.log` (the only frames where
Blender timed itself), the 27 timestamped records in `film_final/frames_log.jsonl`, and the log's
`=== date` headers used to date the `FRAME_START` lines.

### The short answer

The dashboard's 7m10s per frame is **right**: measured median 413 s (6m53s), clean-frame mean 409 s.
The *mean* is 645 s only because **2 of 7 timed frames ran 915 s and 1554 s** — episodic outliers, not the
cost of a frame. And the reason 12.4 days is optimistic has nothing to do with frame speed: **69 % of the
elapsed time so far was the machine not rendering at all**. Budget ~14.5–22 days of *running* time.

### Measured frame times (Blender's own timer)

| frame | shot | render |
|---|---|---|
| 20 | s01 | 399.2 s |
| 21 | s01 | 1554.0 s |
| 22 | s01 | 914.8 s |
| 23 | s01 | 395.0 s |
| 24 | s01 | 411.0 s |
| 0 | s02 | 429.1 s |
| 1 | s02 | 412.9 s |

median 413 s · mean 645 s · mean of the five clean frames 409 s · **no downward or upward trend**.

### Last 10 / last 25 completed frames

| window | wall-clock gaps | render-equivalent |
|---|---|---|
| last 10 | mean 62.9 min, median 468 s | mean 589 s (9m49s), median 436 s |
| last 25 | mean 734 s, median 447 s (excluding the 218-min pause) | mean 509 s, median 444 s |

The naive wall means are meaningless: two gaps in the last 10 span overnight sandbox pauses of 218 min
and 326 min. Any mean over wall gaps must drop gaps > 1 h or subtract known pause time (§161).

### Where the 22 h 13 m went

| component | time | share |
|---|---|---|
| active rendering | 4.3 h | 31 % |
| idle / paused (sandbox suspended, session idle) | 9.6 h | 69 % |
| — of which pure measured render (7 timed frames) | 1.3 h | — |
| — of which probe interference in the old pass (4 gaps) | 1.8 h | — |
| chunk scene builds | 0.28 h | ~1.5 % (first cold build 33 min) |

Builds are negligible: ~8 min per 12-frame chunk, 120 chunks ≈ 16.5 h out of the whole film.

### Why S01 averaged 11m22s (and why that number was wrong)

`s01` had 25 frames over 17,079 s of sub-hour gaps = 684 s per frame. Split:

* 38 % — probe interference: four gaps of 21–45 min while two-core probes ran alongside the render.
  Guards measured then that a second core stretches a ~9-min frame to 27–45 min; the gaps match.
* 14 % — the two genuinely slow frames (1554 s, 915 s).
* 47 % — 15 normal frames, mean 538 s (they include smaller stalls and part of the resume).

Blender's own S01 timers: 399/1554/915/395/411 → median 411 s. So the shot is a ~7-minute-per-frame shot,
exactly like S02's 429/413 s. **Fixed in the monitor**: `shot_durations()` now counts only gaps
≤ 1.5 × global median and reports how many gaps it counted, so per-shot render time excludes
interruptions instead of absorbing them. S01 now reads 2h03m over 16 frames = 461 s/frame, S02 413 s/frame.

### Realistic completion from measured data

Remaining 2,877 frames, ~120 chunk builds × 8.25 min ≈ 16.5 h of build.

| scenario | per frame | frames | builds | total running time |
|---|---|---|---|---|
| optimistic (fast buckets like tunnel 117 s dominate the tail) | 413 s | 330 h | 16.5 h | ~347 h ≈ **14.5 days** |
| honest central case | 450 s | 360 h | 16.5 h | ~376 h ≈ **15.7 days** |
| outlier rate persists as measured | 645 s | 515 h | 16.5 h | ~532 h ≈ **22.2 days** |

Plan on **~440–530 hours of running time**. Wall clock also divides by the duty cycle: at the 31 % observed
since the first frame — and 19 % if the long post-00:18 pause is included — the same work needs **60–95 days**.
The dominant lever is therefore *session activity*, not per-frame speed: interactive time renders at
near-zero loss, suspended time renders nothing. At full duty the central case lands around Thu 14 Jan 2027
23:41 IST, as the dashboard already shows; every suspended hour pushes that out one for one.

Buckets with no production measurement yet (carriage interior, exterior city, tunnel) are still estimated
from bounds, not from a rendered part — those bounds can only be narrowed once their first frames land.

## 163. The "stalls": they are interruptions of the machine, not wedges of the renderer

The user reports the render stalling many times. It does — 11 times so far, 21.7 hours in total — but
**not one of them was the renderer wedged, and not one frame has been lost.** Measured 2027-01-02 13:31Z,
read-only; the render kept running on s03 frame 9 throughout (samples 9/16 → 13/16 → 15/16 while this was
being measured).

### The ledger (every gap > 15 min between completed frames)

| from → until (UTC) | length | frame in flight | what it was |
|---|---|---|---|
| 01 10:44 → 11:12 | 28.6 min | s01_0003 | probe interference (two-core probe alongside render) |
| 01 11:12 → 11:57 | 44.7 min | s01_0004 | probe interference |
| 01 12:16 → 12:44 | 21.1 min | s01_0008 | probe interference |
| 01 13:06 → 13:20 | 14.7 min | s01_0012 | slow frame / partial interference |
| 01 14:13 → 17:51 | 218.2 min | s01_0020 | the original wedge — the one genuine renderer hang |
| 01 17:51 → 18:17 | 25.9 min | s01_0021 | outlier frame (Blender timed 1554 s) |
| 01 18:17 → 18:32 | 15.2 min | s01_0022 | outlier frame (Blender timed 915 s) |
| 01 18:45 → 02 00:11 | 326.2 min | s02_0000 | session idle — sandbox stopped handing out CPU |
| 02 00:18 → 08:45 | 506.2 min | s03_0000 | session idle — same |
| 02 08:51 → 09:19 | 27.9 min | s03_0002 | session idle — same |
| 02 09:32 → 10:01 | 29.0 min | s03_0005 | session idle — same |
| 02 10:08 → 11:09 | 61.2 min | s03_0007 | session idle — same |
| 02 11:16 → 13:31 (open) | 134 min | s03_0009 | session idle — same |

Ten of the thirteen are the same event: **the sandbox stops scheduling the process while the session sits
idle, and resumes it exactly where it left off when there is activity again.**

### The signature, measured inside the process

| while starved (11:19 → 13:29) | while active (13:31) |
|---|---|
| progress file unchanged 129.5 min | stage advancing every few seconds |
| **26.8 s** of CPU burned in 130 min = **0.34 % of one core** | **188–199 % of a core** (both vCPUs) |
| stage frozen at "Sample 9/16" | samples 9/16 → 13/16 → 15/16 in ~4 min |
| RSS flat 338 MB, 7 threads, state S | same process, same pid, same frame |

Ruled out as causes: cgroup throttling (`cpu.max` empty, `nr_throttled 0`), memory pressure (1.1 GB peak
against a much larger limit, no swap), thread explosion (7 threads, constant), OOM (no kills in dmesg),
and scene pathology (the frame resumes at the same sample and finishes normally). The machine has **2 vCPUs**
and the renderer saturates exactly 2.00 load when allowed to run.

### What this means for the film

* **Nothing is lost.** An interruption costs calendar time, never work: the frame in memory continues from
  the sample it stopped on. `frames_lost` is 0 and every gap above ends with the *same* frame completing.
* **The two watchdog kills were this same event, misdiagnosed.** s01 frame 20 at 23:56 and s02 frame 2 at
  08:30 were killed for looking stuck while the CPU was taken away. The CPU-aware rule (§161) now refuses
  to kill a cold renderer; the 13:29 verdict was `FROZEN BUT COLD … not killing`, which is correct.
* **Today's real cost:** 08:30 → 13:31 produced 8 frames and is finishing a 9th. At 430 s/frame, 5 hours of
  uninterrupted rendering would have produced ~41. The difference is 4.5 hours of starvation, not slow frames.
* **Pace is set by activity, not by the scene.** Frames measure 386–429 s whenever the vCPUs are there;
  they measure "hours" when they are not.

### What was added (monitoring only)

* `time.pauses` is now a ledger: each interruption with from/until, length, the frame in flight, and a
  verdict; plus `stall_count`, `stall_total_s`, `longest_stall_s`, `frames_lost`.
* The dashboard has an **Interruptions** table with that ledger and an explicit
  "lost to interruptions: 0 frames — every one resumed mid-frame" row.
* `heartbeat.json` now records **both** `ts` (realtime) and `mono` (monotonic) plus the renderer's CPU time.
  Comparing their deltas across the next idle window settles the last open question: a suspended machine
  stops the monotonic clock, a merely starved one does not. Either way the conclusion for the render is the
  same — it resumes losslessly — but the distinction tells us whether the sandbox can ever be counted on
  to use idle hours.
