#!/usr/bin/env python3
"""
THE LAST METRO — take 3 (real creature): score synthesis, grade, final cut.

Reads whatever shots exist in 3d/frames3, builds a score to the real timeline,
applies the film grade (2.35 bars, vignette, grain, contrast) and muxes to
THE_LAST_METRO_3D_TAKE3.mp4.
"""
import subprocess, os, glob, json, wave
import numpy as np

ROOT = "/home/user/Backup/the-last-metro"
FRAMES = os.path.join(ROOT, "3d/frames3")
WORK = os.path.join(ROOT, "3d/build3")
os.makedirs(WORK, exist_ok=True)
FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()

FPS = 24
SHOT_ORDER = [("s1", 96), ("s2", 96), ("s3", 96), ("s4", 96), ("s5", 96), ("s6", 88)]

shots = []
for name, nominal in SHOT_ORDER:
    files = sorted(glob.glob(os.path.join(FRAMES, f"{name}_*.png")))
    if not files:
        continue
    shots.append((name, len(files), nominal))
if not shots:
    raise SystemExit("no rendered shots in 3d/frames3")

starts, t = {}, 0.0
for name, n, _ in shots:
    starts[name] = t
    t += n / FPS
T = t
print("timeline", {k: round(v, 2) for k, v in starts.items()}, "total", round(T, 2), "s")

# ------------------------------------------------------------------ audio
SR = 48000
N = int((T + 0.2) * SR)
tline = np.arange(N) / SR
rng = np.random.default_rng(7)


def kf(times, vals):
    times = [x for x in times if x <= T + 0.2]
    vals = vals[:len(times)]
    return np.interp(tline, times, vals, left=vals[0], right=vals[-1]).astype(np.float32)


def fft_filter(x, lo=20.0, hi=None, order=4):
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
    r = np.random.default_rng(int(at * 997) % 9999)
    click = r.standard_normal(n) * np.exp(-tt / .03)
    sig = fft_filter((0.8 * body + noise * .5 * click).astype(np.float32), 20, 900)
    i = int(at * SR)
    m = min(n, N - i)
    if i < N and m > 0:
        L[i:i + m] += sig[:m] * amp * .85
        R[i:i + m] += sig[:m] * amp * .85


def at(name, frac=0.0):
    return starts.get(name, 0.0) + frac * (T / max(1, len(starts)))


s1 = starts.get("s1", 0.0)
s2 = starts.get("s2", T * 0.2)
s3 = starts.get("s3", T * 0.35)
s4 = starts.get("s4", T * 0.5)
s5 = starts.get("s5", T * 0.65)
s6 = starts.get("s6", T * 0.8)
e6 = T

# room tone, buzz, drone, rumble
env_room = kf([0, 0.4, s2, s3, s4, s5, T], [.0, .5, .42, .22, .10, .02, 0])
add(fft_filter(brown(N, 2), 50, 480), env_room * 0.6)
env_buzz = kf([0, .4, s2, s4, T], [0, .1, .08, .03, 0])
buzz = (np.sign(np.sin(2 * np.pi * 100 * tline)) * .5
        + np.sin(2 * np.pi * 200 * tline) * .3).astype(np.float32)
add(buzz, env_buzz * .08)
env_drone = kf([0, .6, s2, s3, s4, s5, s6, T], [.05, .12, .24, .34, .5, .40, .18, 0])
drone = (np.sin(2 * np.pi * 31 * tline) * .55
         + np.sin(2 * np.pi * 46.5 * tline + 1.1) * .30
         + np.sin(2 * np.pi * 61.8 * tline + 2.3) * .15).astype(np.float32)
add(drone, env_drone)
env_rum = kf([0, s2, s3, s4, s5, T], [0, .35, .45, .28, .12, 0])
rum = fft_filter(brown(N, 7), 22, 130) + .42 * np.sin(2 * np.pi * 37 * tline)
add(rum.astype(np.float32), env_rum * .85)

# creature presence: filtered breath / hiss during its shots
for name, dur in (("s2", 3.6), ("s3", 4.0), ("s6", 4.0)):
    if name not in starts:
        continue
    a = starts[name] + 0.2
    seg = int(SR * dur)
    i = int(a * SR)
    m = min(seg, N - i)
    if m <= 0:
        continue
    tt = np.arange(m) / SR
    breath = (fft_filter(rng.standard_normal(seg).astype(np.float32), 260, 1500, 2)[:m]
              * (0.55 + 0.45 * np.sin(2 * np.pi * 0.8 * tt)))
    L[i:i + m] += breath * .30
    R[i:i + m] += np.roll(breath, 240) * .26

# impacts
for k in range(5):
    impact(s3 + .25 + k * .5, .5 + .05 * k)
for k in range(6):
    impact(s4 + .05 + k * .4, .6 + .05 * k)
for k in range(4):
    impact(s5 + .5 + k * .85 + rng.uniform(-.15, .15), .34, f0=48, f1=22, decay=1.2, noise=.2)

# city fire
env_fire = kf([0, s5, s5 + .2, s6, T], [0, 0, .5, .06, 0])
add(fft_filter(brown(N, 11), 200, 2800, 2), env_fire * .5, .25)
crackle = np.zeros(N, dtype=np.float32)
dec = np.exp(-np.arange(160) / 30).astype(np.float32)
for i in rng.integers(0, max(1, N - 200), 420):
    crackle[i:i + 160] += rng.standard_normal() * .5 * dec
add(crackle, env_fire * .7, -.25)

# final sting
impact(min(e6 - .4, T - .3), 1.15, f0=76, f1=26, decay=.4, noise=.7)

# master
fade = np.clip(tline / .5, 0, 1)
L *= fade; R *= fade
cut = int(T * SR)
L[cut:] = 0; R[cut:] = 0
pk = max(np.max(np.abs(L)), np.max(np.abs(R))) + 1e-9
L = np.tanh(L / pk * 1.1) * .85
R = np.tanh(R / pk * 1.1) * .85
pcm = (np.clip(np.stack([L, R], 1), -1, 1) * 32767).astype(np.int16)
wav = os.path.join(WORK, "score_take3.wav")
with wave.open(wav, "w") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("score", wav)

# ------------------------------------------------------------------ video
parts = []
for name, n, _ in shots:
    out = os.path.join(WORK, f"{name}.mp4")
    subprocess.run([FF, "-y", "-framerate", str(FPS), "-start_number", "0",
                    "-i", os.path.join(FRAMES, f"{name}_%04d.png"),
                    "-frames:v", str(n), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                    "-pix_fmt", "yuv420p", out], capture_output=True, check=True)
    parts.append(out)
    print("encoded", name, n)

lst = os.path.join(WORK, "concat.txt")
open(lst, "w").write("\n".join(f"file '{p}'" for p in parts) + "\n")
raw = os.path.join(WORK, "raw.mp4")
subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw],
               capture_output=True, check=True)

BAR = 46
vf = ("scale=in_range=full:out_range=tv,"
      "eq=contrast=1.08:saturation=0.90,"
      "vignette=PI/4.6,"
      "noise=alls=5:allf=t+u,"
      f"drawbox=x=0:y=0:w=iw:h={BAR}:color=black:t=fill,"
      f"drawbox=x=0:y=ih-{BAR}:w=iw:h={BAR}:color=black:t=fill,"
      "format=yuv420p")
graded = os.path.join(WORK, "graded.mp4")
subprocess.run([FF, "-y", "-i", raw, "-vf", vf, "-c:v", "libx264", "-preset", "slow",
                "-crf", "20", "-tune", "film", "-pix_fmt", "yuv420p",
                "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-an", graded],
               capture_output=True, check=True)

FINAL = os.path.join(ROOT, "THE_LAST_METRO_3D_TAKE3.mp4")
subprocess.run([FF, "-y", "-i", graded, "-i", wav, "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-shortest",
                "-movflags", "+faststart", FINAL], capture_output=True, check=True)
print("FINAL", FINAL, round(os.path.getsize(FINAL) / 1e6, 2), "MB",
      round(T, 2), "s")
json.dump({"shots": [{"id": n, "frames": c} for n, c, _ in shots], "duration": T},
          open(os.path.join(WORK, "cut.json"), "w"), indent=1)
