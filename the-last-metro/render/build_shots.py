#!/usr/bin/env python3
"""
THE LAST METRO — cinematic render engine
Builds motion shots from still plates (camera pushes/pans), grades each act,
adds fluorescent flicker, film grain, anamorphic bars. Outputs shot clips.
"""
import subprocess, os, json, math

FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]
).decode().strip()

ROOT = "/home/user/the-last-metro"
OUT = os.path.join(ROOT, "render", "shots")
os.makedirs(OUT, exist_ok=True)

W, H = 1920, 1080
FPS = 24
BAR = 138  # 1920x804 active = 2.39:1

# ---------------- shot table ----------------
# key, file, crop(x,y,w,h)|None, dur, z0, z1, pan_x, pan_y, grade, flicker, shake
SHOTS = [
    # ACT I - ORDINARY NIGHT UNDERGROUND
    dict(id="s01", f="01_establishing_station.jpg", crop=None, dur=9.0,
         z0=1.00, z1=1.16, px=0.0, py=0.0, grade="cold", flicker="soft", shake=0.0),
    dict(id="s02", f="01_establishing_station.jpg", crop=(120, 250, 820, 690),
         dur=7.0, z0=1.04, z1=1.30, px=0.3, py=0.0, grade="cold", flicker="soft", shake=0.15),
    dict(id="s03", f="02_tunnel_silhouette.jpg", crop=(0, 150, 921, 700),
         dur=9.0, z0=1.00, z1=1.17, px=0.0, py=0.0, grade="tunnel", flicker="none", shake=0.0),
    dict(id="s04", f="plates/08_train_interior.jpg", crop=None,
         dur=7.0, z0=1.06, z1=1.24, px=0.0, py=0.0, grade="cold", flicker="soft", shake=0.25),
    # ACT II - PLATFORM EMERGENCE
    dict(id="s05", f="03_platform_emergence.jpg", crop=None,
         dur=8.0, z0=1.04, z1=1.26, px=0.0, py=0.0, grade="tunnel", flicker="hard", shake=0.4),
    dict(id="s06", f="03_platform_emergence.jpg", crop=(700, 60, 676, 700),
         dur=6.0, z0=1.12, z1=1.50, px=0.0, py=0.0, grade="tunnel", flicker="hard", shake=0.6),
    dict(id="s07", f="plates/08_train_interior.jpg", crop=(0, 0, 1000, 768),
         dur=6.5, z0=1.20, z1=1.02, px=-0.25, py=0.0, grade="cold", flicker="soft", shake=0.35),
    # ACT III - THE TUNNEL PURSUIT
    dict(id="s08", f="04_tunnel_pursuit.jpg", crop=None,
         dur=9.0, z0=1.00, z1=1.20, px=0.0, py=0.0, grade="tunnel", flicker="none", shake=0.7),
    dict(id="s09", f="04_tunnel_pursuit.jpg", crop=(620, 40, 756, 720),
         dur=6.0, z0=1.10, z1=1.46, px=0.0, py=0.0, grade="tunnel", flicker="soft", shake=0.9),
    # ACT IV - THE CITY HAS FALLEN
    dict(id="s10", f="05_burning_city.jpg", crop=None,
         dur=9.0, z0=1.00, z1=1.18, px=0.0, py=0.0, grade="fire", flicker="none", shake=0.2),
    dict(id="s11", f="plates/10_city_train_exterior.jpg", crop=None,
         dur=7.0, z0=1.16, z1=1.16, px=-0.35, py=0.0, grade="fire", flicker="none", shake=0.5),
    dict(id="s12", f="plates/11_city_window_reflection.jpg", crop=None,
         dur=7.0, z0=1.02, z1=1.22, px=0.0, py=0.0, grade="fire", flicker="soft", shake=0.3),
    dict(id="s13", f="city-creatures/C5_giant_between_skyscrapers.jpg", crop=None,
         dur=4.5, z0=1.10, z1=1.10, px=0.30, py=0.0, grade="fire", flicker="none", shake=0.15),
    dict(id="s14", f="city-creatures/C6_intersection_crawler.jpg", crop=(0, 0, 950, 580),
         dur=3.5, z0=1.06, z1=1.28, px=0.0, py=0.0, grade="fire", flicker="none", shake=0.5),
    dict(id="s15", f="city-creatures/C7_facade_clinger.jpg", crop=(0, 120, 1250, 700),
         dur=4.5, z0=1.08, z1=1.08, px=-0.28, py=0.0, grade="fire", flicker="soft", shake=0.2),
    # ACT V - SOMETHING ELSE IS WAITING
    dict(id="s16", f="plates/09_second_station_empty.jpg", crop=None,
         dur=7.0, z0=1.00, z1=1.20, px=0.0, py=0.0, grade="dead", flicker="hard", shake=0.2),
    dict(id="s17", f="06_second_station.jpg", crop=None,
         dur=9.0, z0=1.14, z1=1.14, px=0.30, py=0.0, grade="dead", flicker="soft", shake=0.3),
    dict(id="s18", f="06_second_station.jpg", crop=(560, 40, 816, 700),
         dur=5.0, z0=1.06, z1=1.34, px=0.0, py=0.0, grade="dead", flicker="hard", shake=0.4),
    # ACT VI - THE FACE OF PURE TERROR
    dict(id="s19", f="07_final_closeup.jpg", crop=None,
         dur=12.0, z0=1.00, z1=1.38, px=0.12, py=0.0, grade="final", flicker="soft", shake=0.1),
]

GRADES = {
    "cold":   "colorchannelmixer=rr=0.93:gg=0.99:bb=1.06,eq=contrast=1.07:brightness=-0.015:saturation=0.80",
    "tunnel": "colorchannelmixer=rr=0.90:gg=0.98:bb=1.09,eq=contrast=1.16:brightness=-0.045:saturation=0.66",
    "fire":   "colorchannelmixer=rr=1.09:gg=0.99:bb=0.88,eq=contrast=1.11:brightness=-0.02:saturation=0.98",
    "dead":   "colorchannelmixer=rr=0.92:gg=0.99:bb=1.10,eq=contrast=1.13:brightness=-0.035:saturation=0.55",
    "final":  "colorchannelmixer=rr=0.96:gg=1.00:bb=1.05,eq=contrast=1.09:brightness=-0.03:saturation=0.74",
}

def flicker_chain(kind, dur):
    """fluorescent failure: frames dip to near-black then recover"""
    if kind == "none":
        return ""
    if kind == "soft":
        hits = [(0.18, 0.05), (0.62, 0.04)]
        f = ""
        for frac, ln in hits:
            t = round(dur * frac, 3)
            f += (f",eq=brightness=-0.30:enable='between(t,{t},{round(t+ln,3)})'"
                  f",eq=brightness=0.10:enable='between(t,{round(t+ln,3)},{round(t+ln+0.06,3)})'")
        return f
    # hard: stutter cluster + one long blackout
    f = ""
    t = round(dur * 0.22, 3)
    for i in range(6):
        st = round(t + i * 0.11, 3)
        f += f",eq=brightness=-0.38:enable='between(t,{st},{round(st+0.055,3)})'"
    bt = round(dur * 0.55, 3)
    f += (f",eq=brightness=-0.62:enable='between(t,{bt},{round(bt+0.34,3)})'"
          f",eq=brightness=0.12:enable='between(t,{round(bt+0.34,3)},{round(bt+0.42,3)})'")
    return f

def build(shot):
    src = os.path.join(ROOT, shot["f"])
    dst = os.path.join(OUT, f'{shot["id"]}.mp4')
    n = int(shot["dur"] * FPS)

    # --- geometry: source crop -> cover-fit 4K canvas -> zoompan -> 1080p
    chain = []
    if shot["crop"]:
        x, y, w, h = shot["crop"]
        chain.append(f"crop={w}:{h}:{x}:{y}")
    chain.append("scale=3840:2160:force_original_aspect_ratio=increase")
    chain.append("crop=3840:2160")

    # --- camera move
    z0, z1 = shot["z0"], shot["z1"]
    dz = (z1 - z0) / max(n - 1, 1)
    zexpr = f"{z0}+({dz})*on"
    sh = shot["shake"]
    jx = f"{sh}*sin(on*0.7)*0"  # placeholder kept 0 to avoid zoompan jitter
    # pan via normalized offset
    px, py = shot["px"], shot["py"]
    if px: xexpr = f"(iw-iw/zoom)/2+({px})*(iw/zoom)*0.18*on/{n}"
    else:  xexpr = "(iw-iw/zoom)/2"
    if py: yexpr = f"(ih-ih/zoom)/2+({py})*(ih/zoom)*0.18*on/{n}"
    else:  yexpr = "(ih-ih/zoom)/2"

    chain.append(
        f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d={n}:s={W}x{H}:fps={FPS}"
    )

    # --- handheld micro-drift (cheap, convincing) via crop jitter
    if sh > 0:
        amp = 2.0 * sh
        chain.append(
            f"crop=iw-{int(6*sh*2)}:ih-{int(6*sh*2)}:"
            f"'{int(3*sh*2)}+{amp}*sin(n*1.9)':'{int(3*sh*2)}+{amp}*cos(n*1.3)',"
            f"scale={W}:{H}"
        )

    # --- grade
    chain.append(GRADES[shot["grade"]])
    fl = flicker_chain(shot["flicker"], shot["dur"])
    chain.append(
        "vignette=PI/4.6,"
        "noise=alls=7:allf=t+u"
        + fl
    )
    # --- anamorphic bars
    chain.append(f"drawbox=x=0:y=0:w={W}:h={BAR}:color=black:t=fill")
    chain.append(f"drawbox=x=0:y={H-BAR}:w={W}:h={BAR}:color=black:t=fill")
    chain.append("format=yuv420p")

    vf = ",".join(chain)
    cmd = [FF, "-y", "-loop", "1", "-i", src, "-t", str(shot["dur"]),
           "-vf", vf, "-r", str(FPS), "-c:v", "libx264", "-preset", "medium",
           "-crf", "17", "-pix_fmt", "yuv420p", "-an", dst]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("FAIL", shot["id"], r.stderr[-1200:])
        return False
    print("ok", shot["id"], f'{shot["dur"]}s', shot["f"])
    return True

if __name__ == "__main__":
    ok = 0
    for s in SHOTS:
        if build(s):
            ok += 1
    print(f"\nRENDERED {ok}/{len(SHOTS)}")
    with open(os.path.join(ROOT, "render", "shots.json"), "w") as f:
        json.dump(SHOTS, f, indent=1)
