#!/usr/bin/env python3
"""
THE LAST METRO — pass 2 assembly.
288 frames @ 24fps = 12.0s, one continuous take, 800x450 -> 2.39:1 bars.
"""
import subprocess, os, numpy as np, wave

FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()
ROOT = "/home/user/the-last-metro"
D3 = os.path.join(ROOT, "3d")
FRAMES = os.path.join(D3, "frames2")
WORK = os.path.join(D3, "build2")
os.makedirs(WORK, exist_ok=True)

SR = 48000
FPS = 24
NFRAMES = 288
T = NFRAMES / FPS
N = int(T * SR)
tl = np.arange(N) / SR
rng = np.random.default_rng(9)
print("runtime", T, "s")

def kf(times, vals):
    return np.interp(tl, times, vals, left=vals[0], right=vals[-1]).astype(np.float32)

def hp(x, lo=20.0, hi=None, order=4):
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
    gL = np.sqrt(0.5 * (1 - pan)); gR = np.sqrt(0.5 * (1 + pan))
    m = min(len(sig), N)
    L[:m] += sig[:m] * env[:m] * gL
    R[:m] += sig[:m] * env[:m] * gR

def impact(at, amp=1.0, f0=70, f1=28, decay=.5, noise=.5, pan=0.0):
    n = int(SR * 1.8); tt = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-tt * 9)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / decay)
    click = np.random.default_rng(int(at * 991) % 9999).standard_normal(n) * np.exp(-tt / .03)
    sig = hp((0.8 * body + noise * .5 * click).astype(np.float32), 20, 900)
    i = int(at * SR); m = min(n, N - i)
    if i < N and m > 0:
        gL = np.sqrt(0.5 * (1 - pan)); gR = np.sqrt(0.5 * (1 + pan))
        L[i:i+m] += sig[:m] * amp * gL; R[i:i+m] += sig[:m] * amp * gR
        for k in (1, 2):
            j = i + k * int(SR * .8); mm = min(n, N - j)
            if j < N and mm > 0:
                L[j:j+mm] += sig[:mm] * amp * .2 / k
                R[j:j+mm] += sig[:mm] * amp * .2 / k

# --- platform ambience: ventilation, distant crowd, electrical
env_room = kf([0, .4, 4.0, 7.0, 10.0, 11.6, T], [0, .55, .42, .30, .16, .05, 0])
add(hp(brown(N, 2), 45, 500), env_room * 0.60)

env_murmur = kf([0, .6, 4.5, 7.5, T], [0, .30, .22, .10, 0])
murmur = hp(brown(N, 4), 220, 1600, order=2)
murmur *= (1 + .35 * np.sin(2 * np.pi * .7 * tl)).astype(np.float32)
add(murmur, env_murmur * 0.30, 0.05)

env_buzz = kf([0, .3, 4.0, 8.0, T], [0, .09, .07, .03, 0])
buzz = (np.sign(np.sin(2*np.pi*100*tl)) * .5 + np.sin(2*np.pi*200*tl) * .3).astype(np.float32)
add(buzz, env_buzz * 0.08)

# --- train arriving: rumble swell
env_rum = kf([0, 1.5, 3.8, 6.2, 8.4, 10.2, T], [0, .06, .22, .48, .40, .22, 0])
rum = hp(brown(N, 7), 22, 135) + 0.40 * np.sin(2*np.pi*36*tl) * (1 + .2*np.sin(2*np.pi*3.2*tl))
add(rum.astype(np.float32), env_rum * 0.85)

# --- sub drone, building all the way
env_drone = kf([0, 1.0, 4.0, 7.0, 9.5, 11.2, 11.9, T], [.04, .10, .20, .34, .48, .58, .30, 0])
drone = (np.sin(2*np.pi*30.5*tl)*.55 + np.sin(2*np.pi*45.8*tl+1.1)*.30
         + np.sin(2*np.pi*61.2*tl+2.3)*.15).astype(np.float32)
add(drone, env_drone)

# --- dissonant cluster as the creature emerges
env_cl = kf([0, 5.0, 7.5, 9.5, T], [0, .04, .13, .22, 0])
cl = (np.sin(2*np.pi*174.6*tl)*.34 + np.sin(2*np.pi*185.0*tl+.7)*.30
      + np.sin(2*np.pi*247.9*tl+1.9)*.22 + np.sin(2*np.pi*329.6*tl+.3)*.12).astype(np.float32)
cl *= (1 + .3*np.sin(2*np.pi*.45*tl)).astype(np.float32)
add(cl, env_cl, -0.12)

# --- heavy approaching footfalls, arriving left of centre with the creature
for k in range(7):
    impact(6.9 + k * 0.62, .34 + .05 * k, f0=62, f1=26, decay=.55, noise=.45, pan=-0.30)

# --- final metallic strike, then hard silence
impact(11.42, 1.20, f0=78, f1=25, decay=.38, noise=.70, pan=-0.1)

# master
fade = np.clip(tl / 0.6, 0, 1).astype(np.float32)
L *= fade; R *= fade
cut = int(11.62 * SR)
L[cut:] = 0; R[cut:] = 0
pk = max(np.max(np.abs(L)), np.max(np.abs(R)))
L = np.tanh(L / pk * 1.12) * 0.85
R = np.tanh(R / pk * 1.12) * 0.85
pcm = (np.clip(np.stack([L, R], 1), -1, 1) * 32767).astype(np.int16)
wav = os.path.join(WORK, "score_take2.wav")
with wave.open(wav, "w") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("score ok")

# ---------------- video ----------------
files = sorted(f for f in os.listdir(FRAMES) if f.endswith(".png"))
print("frames:", len(files))
n = min(len(files), NFRAMES)
raw = os.path.join(WORK, "raw2.mp4")
subprocess.run([FF, "-y", "-framerate", str(FPS), "-start_number", "0",
                "-i", os.path.join(FRAMES, "f_%04d.png"), "-frames:v", str(n),
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                "-pix_fmt", "yuv420p", raw], capture_output=True, check=True)

BAR = 57
vf = ("scale=in_range=full:out_range=tv,"
      "eq=contrast=1.09:brightness=-0.012:saturation=0.90,"
      "vignette=PI/4.3,"
      "noise=alls=5:allf=t+u,"
      f"drawbox=x=0:y=0:w=iw:h={BAR}:color=black:t=fill,"
      f"drawbox=x=0:y=ih-{BAR}:w=iw:h={BAR}:color=black:t=fill,"
      "format=yuv420p")
graded = os.path.join(WORK, "graded2.mp4")
subprocess.run([FF, "-y", "-i", raw, "-vf", vf, "-c:v", "libx264", "-preset", "slow",
                "-crf", "20", "-tune", "film", "-pix_fmt", "yuv420p",
                "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709",
                "-an", graded], capture_output=True, check=True)

FINAL = os.path.join(ROOT, "THE_LAST_METRO_3D_continuous.mp4")
subprocess.run([FF, "-y", "-i", graded, "-i", wav, "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-shortest",
                "-movflags", "+faststart", FINAL], capture_output=True, check=True)
print("FINAL", FINAL, round(os.path.getsize(FINAL) / 1e6, 2), "MB")
