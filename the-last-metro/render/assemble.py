#!/usr/bin/env python3
"""
THE LAST METRO — sound design + final assembly.
Synthesizes the full score/atmosphere in numpy, builds the edit timeline
(including dip-to-black act breaks), concatenates, and muxes.
"""
import subprocess, os, json, numpy as np, wave, math

FF = subprocess.check_output(
    ["python3", "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"]
).decode().strip()
ROOT = "/home/user/the-last-metro"
SHOTS = os.path.join(ROOT, "render", "shots")
WORK = os.path.join(ROOT, "render", "work")
os.makedirs(WORK, exist_ok=True)

SR = 48000

tab = json.load(open(os.path.join(ROOT, "render", "shots.json")))
DUR = {s["id"]: s["dur"] for s in tab}

# ---------------- EDIT TIMELINE ----------------
# (clip, kind)  kind: shot | black
EDIT = []
for sid in ["s01", "s02", "s03", "s04"]:
    EDIT.append((sid, "shot"))
EDIT.append((0.40, "black"))
for sid in ["s05", "s06", "s07"]:
    EDIT.append((sid, "shot"))
EDIT.append((0.30, "black"))
for sid in ["s08", "s09"]:
    EDIT.append((sid, "shot"))
EDIT.append((0.40, "black"))
for sid in ["s10", "s11", "s12", "s13", "s14", "s15"]:
    EDIT.append((sid, "shot"))
EDIT.append((0.40, "black"))
for sid in ["s16", "s17", "s18"]:
    EDIT.append((sid, "shot"))
EDIT.append((0.50, "black"))
EDIT.append(("s19", "shot"))
EDIT.append((2.60, "black"))

# resolve start times
starts, t0, total = {}, 0.0, 0.0
for name, kind in EDIT:
    d = DUR[name] if kind == "shot" else name
    if kind == "shot":
        starts[name] = t0
    t0 += d
    total = t0
T = total
print(f"TOTAL RUNTIME: {T:.2f}s  ({int(T//60)}:{T%60:05.2f})")

def S(sid, frac=0.0):
    return starts[sid] + DUR[sid] * frac

def SEQ_END(sid):
    return starts[sid] + DUR[sid]

# ---------------- AUDIO SYNTH ----------------
N = int(T * SR)
t = np.arange(N) / SR
mixL = np.zeros(N, dtype=np.float32)
mixR = np.zeros(N, dtype=np.float32)

rng = np.random.default_rng(7)

def keyframes(times, vals):
    return np.interp(t, times, vals, left=vals[0], right=vals[-1]).astype(np.float32)

def fft_filter(x, lo=20.0, hi=None, order=4):
    """zero-phase brickwall-ish filter via rFFT (fast, low memory)"""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    m = np.ones_like(f)
    if hi is not None:
        m *= 1.0 / (1.0 + (f / hi) ** order)
    m *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-6)) ** order)
    return np.fft.irfft(X * m, n).astype(np.float32)

def noise_brown(n, seed=1):
    r = np.random.default_rng(seed)
    b = np.cumsum(r.standard_normal(n, dtype=np.float32))
    b -= np.linspace(b[0], b[-1], n)
    return (b / (np.max(np.abs(b)) + 1e-9)).astype(np.float32)

def noise_white(n, seed=1):
    return np.random.default_rng(seed).standard_normal(n, dtype=np.float32).astype(np.float32)

def add(sig, env, pan=0.0):
    global mixL, mixR
    L = np.sqrt(0.5 * (1 - pan))
    R = np.sqrt(0.5 * (1 + pan))
    n = min(len(sig), N)
    mixL[:n] += sig[:n] * env[:n] * L
    mixR[:n] += sig[:n] * env[:n] * R

# --- 1. ROOM TONE / VENTILATION (act I, returns faintly later)
env_room = keyframes(
    [0, 3, S("s04"), S("s05"), S("s06"), SEQ_END("s07"), S("s10"), SEQ_END("s15"),
     S("s16"), S("s17"), S("s19"), SEQ_END("s19"), T],
    [0, .30, .30, .18, .12, .06, .02, .0, .10, .07, .03, .0, 0])
vent = fft_filter(noise_brown(N, 2), 40, 420)
add(vent * 0.9, env_room * 0.55, 0.0)

# --- 2. SUB DRONE (whole film, ducked at act breaks)
env_drone = keyframes(
    [0, 4, S("s04"), S("s05"), SEQ_END("s07"), S("s08"), SEQ_END("s09"),
     S("s10"), SEQ_END("s15"), S("s16"), S("s18"), S("s19"), S("s19") + 6, SEQ_END("s19"), T],
    [.05, .10, .16, .30, .34, .48, .55, .62, .40, .46, .55, .40, .22, .0, 0])
drone = (np.sin(2*np.pi*31.5*t) * 0.55 + np.sin(2*np.pi*47.2*t + 1.1) * 0.30
         + np.sin(2*np.pi*62.8*t + 2.3) * 0.15)
drone *= (1 + 0.12 * np.sin(2*np.pi*0.07*t))
add(drone, env_drone, 0.0)

# --- 3. DISSONANT CLUSTER (fear layer, from platform emergence on)
env_clus = keyframes(
    [0, S("s05"), SEQ_END("s07"), S("s08"), SEQ_END("s09"), S("s10"),
     SEQ_END("s15"), S("s16"), S("s17"), S("s18"), S("s19"), SEQ_END("s19"), T],
    [0, .06, .10, .14, .20, .06, .03, .10, .16, .22, .26, .0, 0])
cl = (np.sin(2*np.pi*174.6*t) * 0.34 + np.sin(2*np.pi*185.0*t + .7) * 0.30
      + np.sin(2*np.pi*247.9*t + 1.9) * 0.22 + np.sin(2*np.pi*329.6*t + .3) * 0.10)
cl *= (1 + 0.35 * np.sin(2*np.pi*0.31*t)) * (1 + 0.2*np.sin(2*np.pi*0.045*t))
add(cl, env_clus, -0.15)

# --- 4. APPROACHING RUMBLE (tunnel approach -> departure)
env_rum = keyframes(
    [0, S("s02"), S("s03"), SEQ_END("s03"), S("s04"), S("s05"), SEQ_END("s07"),
     S("s08"), SEQ_END("s09"), S("s10"), SEQ_END("s10"), T],
    [0, .04, .22, .38, .30, .42, .62, .52, .28, .10, .0, 0])
rum = fft_filter(noise_brown(N, 5), 20, 120)
rum += 0.45 * np.sin(2*np.pi*38.0*t) * (1 + 0.2*np.sin(2*np.pi*3.1*t))
add(rum, env_rum * 0.85, 0.0)

# --- 5. ELECTRICAL BUZZ (station, fluorescent)
env_buzz = keyframes([0, .5, SEQ_END("s04"), S("s05"), SEQ_END("s07"), S("s16"), S("s18"), SEQ_END("s19"), T],
                     [0, .05, .06, .08, .04, .05, .03, 0, 0])
buzz = np.sign(np.sin(2*np.pi*100*t)) * 0.5 + np.sin(2*np.pi*200*t) * 0.3
add(buzz, env_buzz * 0.10, 0.0)

def impact(at, amp=1.0, f0=68, f1=32, decay=0.55, noise=0.5):
    """heavy metallic impact"""
    n = int(SR * 2.2)
    tt = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-tt * 9)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-tt / decay)
    click = np.random.default_rng(int(at*1000) % 9999).normal(0, 1, n) * np.exp(-tt / 0.035)
    sig = 0.8 * body + noise * 0.5 * click
    sig = fft_filter(sig, 20, 900)
    i = int(at * SR)
    if i >= N: return
    m = min(n, N - i)
    mixL[i:i+m] += sig[:m] * amp * 0.85
    mixR[i:i+m] += sig[:m] * amp * 0.85
    # tail
    d = int(SR * 0.9)
    for k in range(1, 4):
        j = i + k * d
        if j >= N: break
        mm = min(n, N - j)
        mixL[j:j+mm] += sig[:mm] * amp * 0.22 / k
        mixR[j:j+mm] += sig[:mm] * amp * 0.22 / k

# impacts: something moving through tunnel behind the train
imp_times = []
base = SEQ_END("s07") - 1.0
for k in range(5):
    imp_times.append((base + k * 1.55, 0.55))
for k in range(6):
    imp_times.append((S("s08") + 0.6 + k * 1.35, 0.55 + 0.05 * k))
for k in range(3):
    imp_times.append((S("s09") + 0.4 + k * 1.7, 0.8))
for at, a in imp_times:
    impact(at, a)

# --- 6. FIRE / DISTANT WAR (city act)
env_fire = keyframes([0, S("s10"), S("s10")+1, SEQ_END("s15"), S("s16"), SEQ_END("s16"), T],
                     [0, 0, .55, .40, .10, 0, 0])
fire = fft_filter(noise_brown(N, 11), 180, 2600, order=2)
crackle = np.zeros(N, dtype=np.float32)
r = np.random.default_rng(21)
decay = np.exp(-np.arange(200)/38).astype(np.float32)
for _i in r.integers(0, N - 200, 700):
    crackle[_i:_i+200] += r.standard_normal() * 0.5 * decay
add(fire * 0.7, env_fire * 0.55, 0.25)
add(crackle * 0.8, env_fire * 0.7, -0.25)

# wind across the city
env_wind = keyframes([0, S("s10"), SEQ_END("s10"), SEQ_END("s15"), S("s16"), T],
                     [0, 0, .35, .22, 0, 0])
wind = fft_filter(noise_brown(N, 31), 60, 600)
wind *= (1 + 0.6*np.sin(2*np.pi*0.08*t) + 0.3*np.sin(2*np.pi*0.21*t))
add(wind, env_wind * 0.5, 0.0)

# distant explosions in the city
for k in range(7):
    at = S("s10") + 0.8 + k * 2.9 + r.uniform(-0.5, 0.5)
    impact(at, 0.30 + r.uniform(0, 0.18), f0=52, f1=24, decay=1.5, noise=0.25)
for k in range(4):
    at = S("s11") + k * 1.9 + r.uniform(-0.4, 0.4)
    impact(at, 0.22, f0=44, f1=20, decay=1.9, noise=0.2)

# --- 7. SECOND STATION: drop to near silence, creaks, interference
env_creak = keyframes([0, S("s16"), S("s16")+.4, SEQ_END("s18"), T], [0, 0, .30, .10, 0])
for k in range(5):
    at = S("s16") + 0.9 + k * 2.6
    n = int(SR * 1.4)
    tt = np.arange(n)/SR
    f = 180 + 90*np.sin(2*np.pi*0.6*tt) + 40*np.sin(2*np.pi*1.7*tt)
    ph = 2*np.pi*np.cumsum(f)/SR
    s = np.sin(ph) * np.exp(-tt/0.5) * 0.5
    s += fft_filter(noise_white(n, k+50), 400, 3000) * np.exp(-tt/0.25).astype(np.float32) * 0.3
    i = int(at*SR); m = min(n, N-i)
    if i < N:
        mixL[i:i+m] += s[:m]*0.35; mixR[i:i+m] += s[:m]*0.35

# --- 8. FINAL CLOSE-UP: strip everything to a pulse, then one last metal sound
env_final = keyframes([0, S("s19"), S("s19")+3, S("s19")+8, SEQ_END("s19")-3.2, SEQ_END("s19"), T],
                      [0, .0, .10, .06, .02, 0, 0])
heart = np.zeros(N)
for k in range(int(DUR["s19"] / 1.05)):
    at = S("s19") + 2.0 + k * 1.05
    n = int(SR*0.5); tt = np.arange(n)/SR
    s = np.sin(2*np.pi*44*tt) * np.exp(-tt/0.13)
    i = int(at*SR); m = min(n, N-i)
    if i < N and m > 0:
        heart[i:i+m] += s[:m]
add(heart, env_final * 1.6, 0.0)

# final metallic sound just before the cut
impact(SEQ_END("s19") - 0.85, 1.15, f0=74, f1=28, decay=0.45, noise=0.7)

# ---------------- MASTER ----------------
# global fade at the very start
fade_in = np.clip(t / 1.2, 0, 1).astype(np.float32)
mixL *= fade_in; mixR *= fade_in

# hard silence for the final black (abrupt cut after s19)
cut_at = int(SEQ_END("s19") * SR)
mixL[cut_at:] = 0.0
mixR[cut_at:] = 0.0

# gentle limiter
peak = max(np.max(np.abs(mixL)), np.max(np.abs(mixR)))
mixL = np.tanh(mixL / peak * 1.15) * 0.86
mixR = np.tanh(mixR / peak * 1.15) * 0.86

stereo = np.stack([mixL, mixR], axis=1)
pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
wav_path = os.path.join(WORK, "score.wav")
with wave.open(wav_path, "w") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("score written", wav_path, f"{T:.1f}s")

# ---------------- BLACK CLIPS ----------------
def make_black(dur, path):
    cmd = [FF, "-y", "-f", "lavfi", "-i",
           f"color=c=black:s=1920x1080:r=24:d={dur}",
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-an", path]
    subprocess.run(cmd, capture_output=True, check=True)

# ---------------- CONCAT ----------------
lines = []
bc = 0
for name, kind in EDIT:
    if kind == "shot":
        p = os.path.join(SHOTS, f"{name}.mp4")
    else:
        bc += 1
        p = os.path.join(WORK, f"black_{bc}.mp4")
        make_black(name, p)
    lines.append(f"file '{p}'")
list_path = os.path.join(WORK, "concat.txt")
open(list_path, "w").write("\n".join(lines) + "\n")

silent = os.path.join(WORK, "video_silent.mp4")
subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", list_path,
                "-c", "copy", silent], capture_output=True, check=True)
print("video assembled")

FINAL = os.path.join(ROOT, "THE_LAST_METRO.mp4")
subprocess.run([FF, "-y", "-i", silent, "-i", wav_path,
                "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                "-shortest", "-movflags", "+faststart", FINAL],
               capture_output=True, check=True)
print("FINAL:", FINAL, os.path.getsize(FINAL) / 1e6, "MB")
