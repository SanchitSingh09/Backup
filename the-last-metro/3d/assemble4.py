#!/usr/bin/env python3
"""
THE LAST METRO — TAKE 4 assembly.

Cuts whatever frames exist in 3d/frames4 against the nominal shot lengths in
3d/build4/shots.json: a shot rendered at a low frame count is retimed to its
full duration, so the cut is always the real length of the film even during a
blocking pass.  Then builds the score to that timeline and grades the master.

usage: python3 assemble4.py [--out NAME]
"""
import subprocess, os, glob, json, sys, wave
import numpy as np

ROOT = "/home/user/Backup/the-last-metro"
FR = os.path.join(ROOT, "3d/frames4")
WORK = os.path.join(ROOT, "3d/build4")
os.makedirs(WORK, exist_ok=True)
FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()

OUT = "THE_LAST_METRO_TAKE4_blocking.mp4"
if "--out" in sys.argv:
    OUT = sys.argv[sys.argv.index("--out") + 1]

FPS = 24
meta = json.load(open(os.path.join(WORK, "shots.json")))
shots = [m for m in meta if "id" in m]

timeline = []
t = 0.0
for m in shots:
    files = sorted(glob.glob(os.path.join(FR, f"{m['id']}_*.png")))
    if not files:
        continue
    dur = m["frames"] / FPS
    timeline.append(dict(id=m["id"], files=len(files), dur=dur, start=t,
                         nominal=m["frames"]))
    t += dur
T = t
print(f"cut {len(timeline)} shots  {T:.1f}s  ({T/60:.2f} min)")

# ------------------------------------------------------------------ video
parts = []
for s in timeline:
    out = os.path.join(WORK, f"{s['id']}.mp4")
    rate = s["files"] / s["dur"]                 # retime sparse frames to full length
    subprocess.run([FF, "-y", "-framerate", f"{rate:.6f}",
                    "-pattern_type", "glob", "-i", os.path.join(FR, f"{s['id']}_*.png"),
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2,fps=24",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", out], capture_output=True, check=True)
    parts.append(out)
    print("encoded", s["id"], s["files"], "frames ->", round(s["dur"], 2), "s")

lst = os.path.join(WORK, "concat4.txt")
open(lst, "w").write("\n".join(f"file '{p}'" for p in parts) + "\n")
raw = os.path.join(WORK, "raw4.mp4")
subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw],
               capture_output=True, check=True)

# ------------------------------------------------------------------ score
SR = 48000
N = int((T + 0.3) * SR)
tl = np.arange(N) / SR
rng = np.random.default_rng(11)


def kf(pts, vals):
    pts = [p for p in pts if p <= T + 0.3]
    vals = vals[:len(pts)]
    return np.interp(tl, pts, vals, left=vals[0], right=vals[-1]).astype(np.float32)


def ffilt(x, lo=20.0, hi=None, order=4):
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    m = np.ones_like(f)
    if hi is not None:
        m *= 1.0 / (1.0 + (f / hi) ** order)
    m *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-6)) ** order)
    return np.fft.irfft(X * m, n).astype(np.float32)


def brown(n, seed):
    r = np.random.default_rng(seed)
    b = np.cumsum(r.standard_normal(n, dtype=np.float32))
    b -= np.linspace(b[0], b[-1], n)
    return (b / (np.max(np.abs(b)) + 1e-9)).astype(np.float32)


L = np.zeros(N, dtype=np.float32)
R = np.zeros(N, dtype=np.float32)


def add(sig, env, pan=0.0):
    gL = np.sqrt(0.5 * (1 - pan))
    gR = np.sqrt(0.5 * (1 + pan))
    m = min(len(sig), N)
    L[:m] += sig[:m] * env[:m] * gL
    R[:m] += sig[:m] * env[:m] * gR


def impact(at, amp=1.0, f0=68, f1=30, decay=.5, noise=.5):
    n = int(SR * 2.0)
    tt = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-tt * 9)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / decay)
    click = np.random.default_rng(int(at * 997) % 9999).standard_normal(n) * np.exp(-tt / .03)
    sig = ffilt((0.8 * body + noise * .5 * click).astype(np.float32), 20, 900)
    i = int(at * SR)
    m = min(n, N - i)
    if i < N and m > 0:
        L[i:i + m] += sig[:m] * amp * .85
        R[i:i + m] += sig[:m] * amp * .85


S = {s["id"]: s["start"] for s in timeline}
D = {s["id"]: s["dur"] for s in timeline}
act1 = S.get("s01", 0)
act2 = S.get("s09", T * 0.35)
act3 = S.get("s17", T * 0.62)
act4 = S.get("s23", T * 0.88)

# bed
add(ffilt(brown(N, 2), 50, 470), kf([0, .5, act2, act3, act4, T],
                                    [0, .48, .34, .30, .12, 0]) * .62)
add((np.sign(np.sin(2 * np.pi * 100 * tl)) * .5
     + np.sin(2 * np.pi * 200 * tl) * .3).astype(np.float32),
    kf([0, .4, act2, T], [0, .09, .05, 0]) * .08)
add((np.sin(2 * np.pi * 31 * tl) * .55 + np.sin(2 * np.pi * 46.5 * tl + 1.1) * .30
     + np.sin(2 * np.pi * 61.8 * tl + 2.3) * .15).astype(np.float32),
    kf([0, .6, act1 + 6, act2, act3, act4, T], [.05, .12, .22, .40, .52, .20, 0]))
rum = ffilt(brown(N, 7), 22, 130) + .40 * np.sin(2 * np.pi * 37 * tl)
add(rum.astype(np.float32), kf([0, act1 + 8, act2, act3, T], [0, .28, .45, .30, 0]) * .85)

# train / doors / carriage clatter
for sid in ("s04", "s06", "s17", "s21", "s23"):
    if sid not in S:
        continue
    at = S[sid]
    n = int(SR * min(3.0, D[sid]))
    cl = ffilt(rng.standard_normal(n).astype(np.float32), 120, 1800, 2)
    env = np.exp(-np.arange(n) / (SR * 0.9)).astype(np.float32)
    i = int(at * SR)
    m = min(n, N - i)
    if i < N and m > 0:
        L[i:i + m] += cl[:m] * env[:m] * .28
        R[i:i + m] += cl[:m] * env[:m] * .24

# impacts on the strikes
for sid, count, step in (("s12", 3, 0.55), ("s16", 6, 0.42), ("s21", 4, 0.5),
                         ("s14", 5, 0.6), ("s08", 4, 0.7)):
    if sid not in S:
        continue
    for k in range(count):
        impact(S[sid] + 0.15 + k * step, .58 + .05 * k)

# creature breath / hiss on the close shots
for sid in ("s08", "s14", "s16", "s24"):
    if sid not in S:
        continue
    at = S[sid] + 0.15
    n = int(SR * min(4.0, D[sid]))
    tt = np.arange(n) / SR
    br = (ffilt(rng.standard_normal(n).astype(np.float32), 250, 1500, 2)
          * (0.55 + 0.45 * np.sin(2 * np.pi * 0.85 * tt)))
    i = int(at * SR)
    m = min(n, N - i)
    if i < N and m > 0:
        L[i:i + m] += br[:m] * .28
        R[i:i + m] += np.roll(br, 260)[:m] * .24

# city: fire, wind, detonations
if act3 < T:
    env_fire = kf([0, act3, act3 + .3, act4, T], [0, 0, .55, .18, 0])
    add(ffilt(brown(N, 13), 200, 2800, 2), env_fire * .5, .25)
    crack = np.zeros(N, dtype=np.float32)
    dec = np.exp(-np.arange(150) / 28).astype(np.float32)
    for i in rng.integers(0, max(1, N - 200), 520):
        crack[i:i + 150] += rng.standard_normal() * .5 * dec
    add(crack, env_fire * .7, -.25)
    for k in range(5):
        impact(act3 + 1.0 + k * 2.2, .34, f0=48, f1=22, decay=1.2, noise=.2)

# station emptiness in act 4
if act4 < T:
    add(ffilt(brown(N, 41), 80, 900, 3), kf([0, act4, act4 + 1, T], [0, 0, .22, 0]) * .5)

impact(max(0.0, T - 1.1), 1.15, f0=76, f1=26, decay=.45, noise=.7)

fade = np.clip(tl / .6, 0, 1)
L *= fade
R *= fade
cut = int(T * SR)
L[cut:] = 0
R[cut:] = 0
pk = max(np.max(np.abs(L)), np.max(np.abs(R))) + 1e-9
L = np.tanh(L / pk * 1.1) * .88
R = np.tanh(R / pk * 1.1) * .88
pcm = (np.clip(np.stack([L, R], 1), -1, 1) * 32767).astype(np.int16)
wav = os.path.join(WORK, "score_take4.wav")
with wave.open(wav, "w") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("score ok")

# ------------------------------------------------------------------ grade
BAR = 46
vf = ("scale=in_range=full:out_range=tv,"
      "eq=contrast=1.09:saturation=0.90,"
      "vignette=PI/4.6,"
      "noise=alls=5:allf=t+u,"
      f"drawbox=x=0:y=0:w=iw:h={BAR}:color=black:t=fill,"
      f"drawbox=x=0:y=ih-{BAR}:w=iw:h={BAR}:color=black:t=fill,"
      "format=yuv420p")
graded = os.path.join(WORK, "graded4.mp4")
subprocess.run([FF, "-y", "-i", raw, "-vf", vf, "-c:v", "libx264", "-preset", "slow",
                "-crf", "20", "-tune", "film", "-pix_fmt", "yuv420p",
                "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-an", graded],
               capture_output=True, check=True)

FINAL = os.path.join(ROOT, OUT)
subprocess.run([FF, "-y", "-i", graded, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                "-b:a", "256k", "-shortest", "-movflags", "+faststart", FINAL],
               capture_output=True, check=True)
print("FINAL", FINAL, round(os.path.getsize(FINAL) / 1e6, 2), "MB", round(T, 1), "s")
json.dump(timeline, open(os.path.join(WORK, "cut4.json"), "w"), indent=1)
