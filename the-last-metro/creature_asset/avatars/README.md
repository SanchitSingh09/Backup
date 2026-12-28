# Avatars

Passenger base meshes from [microsoft/Microsoft-Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) — MIT licensed,
3ds Max Biped rigs, single skinned mesh per character.

`fetch_avatars.py` downloads them and rescales the 2048² TGA maps to
1024² JPEG (`body.jpg`, `head.jpg`) and a 512² PNG hair mask
(`opacity.png`) so the repository stays small. Re-run it to restore
the folder after a clean checkout.
