import bpy, numpy as np
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/tmp/creature_lite.glb")
for img in bpy.data.images:
    if img.size[0] == 0: continue
    px = np.array(img.pixels[:]).reshape(-1, 4)
    print(f"{img.name[:40]:42} colorspace={img.colorspace_settings.name:10} meanRGB={[round(float(x),3) for x in px[:,:3].mean(axis=0)]} max={round(float(px[:,:3].max()),3)}")
