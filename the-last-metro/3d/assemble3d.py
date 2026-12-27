#!/usr/bin/env python3
"""
THE LAST METRO (3D) — score synthesis + final assembly.
384 frames @ 24fps = 16.0s across six shots.
"""
import subprocess, os, numpy as np, wave

FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]).decode().strip()
ROOT = "/home/user/the-last-metro"
D3 = os.path.join(ROOT, "3d")
FRAMES = os.path.join(D3, "frames")
WORK = os.path.join(D3, "build")
os.makedirs(WORK, exist_ok=True)

SR = 48000
FPS = 24
SHOT_FRAMES = [("s1", 64), ("s2", 64), ("s3", 64), ("s4", 64), ("s5", 64), ("s6", 56)]
starts, t = {}, 0.0
for name, n in SHOT_FRAMES:
    starts[name] = t
    t += n / FPS
T = t
print("runtime", round(T, 3), "s")

N = int(T * SR)
tline = np.arange(N) / SR
rng = np.random.default_rng(5)

def kf(times, vals):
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
    gL = np.sqrt(0.5 * (1 - pan)); gR = np.sqrt(0.5 * (1 + pan))
    m = min(len(sig), N)
    L[:m] += sig[:m] * env[:m] * gL
    R[:m] += sig[:m] * env[:m] * gR

s1, s2, s3 = starts["s1"], starts["s2"], starts["s3"]
s4, s5, s6 = starts["s4"], starts["s5"], starts["s6"]
e1, e2, e3 = s1 + 64/FPS, s2 + 64/FPS, s3 + 64/FPS
e4, e5, e6 = s4 + 64/FPS, s5 + 64/FPS, s6 + 56/FPS

# --- station room tone + ventilation
env_room = kf([0, 0.3, e1, e2, e3, e4, s5, e5, s6, T], [0, .55, .48, .26, .10, .06, .0, .0, .02, 0])
add(fft_filter(brown(N, 2), 50, 480), env_room * 0.62)

# --- electrical buzz (fluorescent)
env_buzz = kf([0, .4, e1, e2, e3, s4, T], [0, .10, .09, .03, .04, 0, 0])
buzz = (np.sign(np.sin(2*np.pi*100*tline)) * .5 + np.sin(2*np.pi*200*tline) * .3).astype(np.float32)
add(buzz, env_buzz * 0.09)

# --- sub drone
env_drone = kf([0, .6, e1, s2, e2, s3, e3, s4, e4, s5, e5, s6, s6+.9, e6, T],
               [.05, .12, .16, .26, .34, .46, .54, .62, .50, .40, .34, .16, .10, 0, 0])
drone = (np.sin(2*np.pi*31.0*tline)*.55 + np.sin(2*np.pi*46.5*tline+1.1)*.30
         + np.sin(2*np.pi*61.8*tline+2.3)*.15).astype(np.float32)
add(drone, env_drone)

# --- approach rumble
env_rum = kf([0, s1+.6, e1, s2, e2, s3, e3, s4, e4, T],
             [0, .10, .22, .42, .46, .30, .34, .22, .10, 0])
rum = fft_filter(brown(N, 7), 22, 130) + 0.42*np.sin(2*np.pi*37*tline)*(1+.2*np.sin(2*np.pi*3.4*tline))
add(rum.astype(np.float32), env_rum * 0.9)

# --- dissonant fear cluster
env_cl = kf([0, s2, s3, e3, s4, e4, s5, e5, s6, e6, T], [0, .05, .14, .20, .16, .10, .07, .05, .16, 0, 0])
cl = (np.sin(2*np.pi*174.6*tline)*.34 + np.sin(2*np.pi*185.0*tline+.7)*.30
      + np.sin(2*np.pi*247.9*tline+1.9)*.22 + np.sin(2*np.pi*329.6*tline+.3)*.12).astype(np.float32)
cl *= (1 + .3*np.sin(2*np.pi*.4*tline)).astype(np.float32)
add(cl, env_cl, -0.15)

def impact(at, amp=1.0, f0=68, f1=30, decay=.5, noise=.5):
    n = int(SR*2.0); tt = np.arange(n)/SR
    f = f1 + (f0-f1)*np.exp(-tt*9)
    body = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-tt/decay)
    click = np.random.default_rng(int(at*997) % 9999).standard_normal(n) * np.exp(-tt/.03)
    sig = (0.8*body + noise*.5*click).astype(np.float32)
    sig = fft_filter(sig, 20, 900)
    i = int(at*SR); m = min(n, N-i)
    if i < N and m > 0:
        L[i:i+m] += sig[:m]*amp*.85; R[i:i+m] += sig[:m]*amp*.85
        for k in range(1, 3):
            j = i + k*int(SR*.75); mm = min(n, N-j)
            if j < N and mm > 0:
                L[j:j+mm] += sig[:mm]*amp*.2/k; R[j:j+mm] += sig[:mm]*amp*.2/k

# impacts: the thing behind the train
for k in range(4):
    impact(s3 + .3 + k*0.62, .55 + .06*k)
for k in range(6):
    impact(s4 + .1 + k*0.44, .62 + .05*k)

# --- platform scream swell (filtered, distant) then abrupt stop
env_scream = kf([0, s3+.35, e3-.15, e3, T], [0, 0, .30, 0, 0])
scream = fft_filter(rng.standard_normal(N).astype(np.float32), 900, 3400, order=2)
scream *= (1 + .5*np.sin(2*np.pi*5.5*tline)).astype(np.float32)
add(scream, env_scream * 0.85, 0.1)

# --- city: fire, wind, distant detonations
env_fire = kf([0, s5, s5+.2, e5, s6, T], [0, 0, .55, .40, .06, 0])
fire = fft_filter(brown(N, 11), 200, 2800, order=2)
add(fire, env_fire * 0.55, 0.25)

crackle = np.zeros(N, dtype=np.float32)
dec = np.exp(-np.arange(180)/34).astype(np.float32)
for i in rng.integers(0, N-200, 500):
    crackle[i:i+180] += rng.standard_normal()*0.5*dec
add(crackle, env_fire * 0.75, -0.25)

env_wind = kf([0, s5, e5, s6, T], [0, 0, .30, 0, 0])
wind = fft_filter(brown(N, 31), 60, 620)
wind *= (1 + .55*np.sin(2*np.pi*.09*tline)).astype(np.float32)
add(wind, env_wind * 0.5)

for k in range(4):
    impact(s5 + .5 + k*0.9 + rng.uniform(-.2, .2), .34, f0=48, f1=22, decay=1.2, noise=.2)

# --- final: strip to pulse, one last metallic strike, then silence
env_pulse = kf([0, s6, s6+.3, e6-1.1, e6, T], [0, 0, .13, .10, 0, 0])
pulse = np.zeros(N, dtype=np.float32)
for k in range(3):
    at = s6 + .45 + k*.62
    n = int(SR*.4); tt = np.arange(n)/SR
    pp = (np.sin(2*np.pi*43*tt)*np.exp(-tt/.12)).astype(np.float32)
    i = int(at*SR); m = min(n, N-i)
    if i < N and m > 0:
        pulse[i:i+m] += pp[:m]
add(pulse, env_pulse * 1.7)

impact(e6 - 0.55, 1.15, f0=76, f1=26, decay=.40, noise=.7)

# master
L *= np.clip(tline/0.5, 0, 1).astype(np.float32)
R *= np.clip(tline/0.5, 0, 1).astype(np.float32)
cut = int((e6) * SR)
L[cut:] = 0; R[cut:] = 0
pk = max(np.max(np.abs(L)), np.max(np.abs(R)))
L = np.tanh(L/pk*1.12)*0.85
R = np.tanh(R/pk*1.12)*0.85
pcm = (np.clip(np.stack([L, R], 1), -1, 1)*32767).astype(np.int16)
wav = os.path.join(WORK, "score3d.wav")
with wave.open(wav, "w") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("score ok", wav)

# ---------------- video assembly ----------------
shot_mp4s = []
for name, n in SHOT_FRAMES:
    files = sorted(f for f in os.listdir(FRAMES) if f.startswith(name + "_") and f.endswith(".png"))
    if len(files) < n:
        print(f"WARNING {name}: only {len(files)}/{n} frames")
        n = len(files)
    if n == 0:
        continue
    out = os.path.join(WORK, f"{name}.mp4")
    subprocess.run([FF, "-y", "-framerate", str(FPS), "-start_number", "0",
                    "-i", os.path.join(FRAMES, f"{name}_%04d.png"),
                    "-frames:v", str(n), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                    "-c:v", "libx264", "-preset", "medium",
                    "-crf", "17", "-pix_fmt", "yuv420p", out],
                   capture_output=True, check=True)
    shot_mp4s.append(out)
    print("encoded", name, n, "frames")

lst = os.path.join(WORK, "concat3d.txt")
open(lst, "w").write("\n".join(f"file '{p}'" for p in shot_mp4s) + "\n")
raw = os.path.join(WORK, "raw3d.mp4")
subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw],
               capture_output=True, check=True)

# grade: anamorphic bars, vignette, grain, slight contrast, range fix
BAR = 52
vf = (f"scale=in_range=full:out_range=tv,"
      f"eq=contrast=1.07:saturation=0.92,"
      f"vignette=PI/4.4,"
      f"noise=alls=6:allf=t+u,"
      f"drawbox=x=0:y=0:w=iw:h={BAR}:color=black:t=fill,"
      f"drawbox=x=0:y=ih-{BAR}:w=iw:h={BAR}:color=black:t=fill,"
      f"format=yuv420p")
graded = os.path.join(WORK, "graded3d.mp4")
subprocess.run([FF, "-y", "-i", raw, "-vf", vf, "-c:v", "libx264", "-preset", "slow",
                "-crf", "20", "-tune", "film", "-pix_fmt", "yuv420p",
                "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709",
                "-an", graded], capture_output=True, check=True)

FINAL = os.path.join(ROOT, "THE_LAST_METRO_3D.mp4")
subprocess.run([FF, "-y", "-i", graded, "-i", wav, "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-shortest",
                "-movflags", "+faststart", FINAL], capture_output=True, check=True)
print("FINAL", FINAL, round(os.path.getsize(FINAL)/1e6, 2), "MB")
