"""The film's soundtrack, synthesised to the shot list.

There is no audio anywhere in this project -- no recording, no library, no score.
So the sound is built from the cut: every cue is generated at 48 kHz from noise and
oscillators and placed on the timeline that `film4.SHOTS` defines, which is what makes
it synchronised -- the bed is exactly as long as the picture and every cut lands on a
level change.

Per shot the bed carries a room (platform / carriage / tunnel / city), a floor (hum or
rumble), and whatever the shot is doing: a train arriving on s04, glass letting go on
s12, a door tearing on s14, wind over the roof on s22, a low growl under every creature
beat.  Cuts are hard, as the picture's are, with 25 ms of taper either side of each one
so nothing clicks.

usage:
  python3 3d/sound_bed.py [out.wav] [--seconds S]
"""
import os
import re
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
FPS = 24

# The shot list is read out of film4.py rather than imported: importing it pulls in bpy.
SHOTS = [(sid, int(n)) for sid, n in re.findall(
    r'\("(s\d\d)",\s*\w+,\s*(\d+)\)', open(os.path.join(HERE, "film4.py")).read())]


def _norm(x, peak=1.0):
    m = np.abs(x).max()
    return x * (peak / m) if m > 0 else x


def _fftband(x, lo=None, hi=None, slope=4.0):
    """Cheap brickwall-ish band filter in the frequency domain (soft edges)."""
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    mask = np.ones_like(f)
    if lo:
        mask *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-3)) ** slope)
    if hi:
        mask *= 1.0 / (1.0 + (f / hi) ** slope)
    return np.fft.irfft(spec * mask, n)


def _am(dur, rate, depth):
    t = np.arange(int(dur * SR)) / SR
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * rate * t + 1.7)
    return 1.0 - depth + depth * lfo


class Bed:
    def __init__(self, seconds, seed=7):
        self.n = int(seconds * SR)
        self.l = np.zeros(self.n)
        self.r = np.zeros(self.n)
        self.rng = np.random.default_rng(seed)

    # -- textures ----------------------------------------------------------
    def noise(self, dur):
        n = int(dur * SR)
        return self.rng.standard_normal(n), self.rng.standard_normal(n)

    def rumble(self, dur, level, cutoff=90.0):
        a, b = self.noise(dur)
        for x in (a, b):
            np.cumsum(x, out=x)
        a = _norm(_fftband(a, 18.0, cutoff))
        b = _norm(_fftband(b, 18.0, cutoff))
        return level * a, level * b

    def hum(self, dur, level, f0=50.0):
        t = np.arange(int(dur * SR)) / SR
        sig = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in (1, 2, 3, 5))
        sig *= _am(dur, 0.7, 0.15)
        return level * sig, level * np.roll(sig, 37)          # 37 samples of stereo skew

    def murmur(self, dur, level, size=1.0):
        a, b = self.noise(dur)
        a = _norm(_fftband(a, 170.0, 1700.0)) * _am(dur, 0.9 * size, 0.55)
        b = _norm(_fftband(b, 170.0, 1700.0)) * _am(dur, 1.13 * size, 0.55)
        return level * a, level * b

    def wind(self, dur, level):
        a, b = self.noise(dur)
        a = _norm(_fftband(a, 90.0, 900.0)) * _am(dur, 0.21, 0.7)
        b = _norm(_fftband(b, 90.0, 900.0)) * _am(dur, 0.17, 0.7)
        return level * a, level * b

    def tone(self, dur, level, f0, f1=None, kind="sine"):
        t = np.arange(int(dur * SR)) / SR
        f = f0 if f1 is None else np.linspace(f0, f1, len(t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        sig = np.sin(ph) if kind == "sine" else 2 * (ph / (2 * np.pi) % 1.0) - 1
        env = np.exp(-2.2 * t / max(t[-1], 1e-6))
        return level * sig * env, level * np.roll(sig * env, 23)

    def growl(self, dur, level):
        t = np.arange(int(dur * SR)) / SR
        f = 52.0 * (1.0 + 0.06 * np.sin(2 * np.pi * 0.7 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        saw = 2 * (ph / (2 * np.pi) % 1.0) - 1
        a, b = self.noise(dur)
        breath = _norm(_fftband(a, 120.0, 900.0)) * 0.25
        env = np.minimum(1.0, t / 0.25) * np.exp(-0.5 * t / dur)
        sig = (saw + breath) * env
        return level * sig, level * np.roll(sig, 61)

    def burst(self, dur, level, lo, hi, decay=6.0):
        a, b = self.noise(dur)
        a = _norm(_fftband(a, lo, hi)) * np.exp(-decay * np.arange(len(a)) / len(a))
        b = _norm(_fftband(b, lo, hi)) * np.exp(-decay * np.arange(len(b)) / len(b))
        return level * a, level * b

    # -- placement ---------------------------------------------------------
    def put(self, at, pair):
        i = int(at * SR)
        a, b = pair
        m = min(len(a), self.n - i)
        if m <= 0:
            return
        self.l[i:i + m] += a[:m]
        self.r[i:i + m] += b[:m]

    def shot(self, start, dur, levels):
        """One shot's room + floor, tapered so the cut does not click."""
        for maker, args in levels:
            pair = getattr(self, maker)(dur, **args)
            i = int(start * SR)
            a, b = (x.copy() for x in pair)
            k = int(0.025 * SR)
            ramp = np.linspace(0.0, 1.0, k)
            a[:k] *= ramp
            a[-k:] *= ramp[::-1]
            b[:k] *= ramp
            b[-k:] *= ramp[::-1]
            self.put(start, (a, b))


# ---------------------------------------------------------------- the recipe
# room tone and floor per location, creature beats get a growl under them
PLATFORM = [("murmur", dict(level=0.22, size=1.0)), ("rumble", dict(level=0.26, cutoff=120.0))]
CARRIAGE = [("hum", dict(level=0.05, f0=50.0)), ("rumble", dict(level=0.20, cutoff=150.0)),
            ("murmur", dict(level=0.05, size=1.6))]
TUNNEL = [("rumble", dict(level=0.30, cutoff=70.0)), ("wind", dict(level=0.05))]
CITY = [("wind", dict(level=0.20)), ("rumble", dict(level=0.22, cutoff=90.0))]

ROOM = {"s01": PLATFORM, "s02": PLATFORM, "s03": PLATFORM, "s04": PLATFORM, "s05": TUNNEL,
        "s06": PLATFORM, "s07": PLATFORM, "s08": PLATFORM, "s09": CARRIAGE, "s10": CARRIAGE,
        "s11": CARRIAGE, "s12": CARRIAGE, "s13": CARRIAGE, "s14": CARRIAGE, "s15": CARRIAGE,
        "s16": CARRIAGE, "s17": TUNNEL, "s18": CITY, "s19": CITY, "s20": TUNNEL,
        "s21": TUNNEL, "s22": CITY, "s23": PLATFORM, "s24": TUNNEL, "s25": TUNNEL}

CREATURE = {"s05", "s08", "s09", "s10", "s12", "s14", "s16", "s17", "s18",
            "s19", "s20", "s21", "s22", "s24", "s25"}


def build(seconds=None):
    shots = [(sid, n / FPS) for sid, n in SHOTS]
    total = sum(d for _, d in shots)
    if seconds:
        total = min(total, seconds)
    bed = Bed(total + 1.5)
    t = 0.0
    for sid, dur in shots:
        if t >= total:
            break
        dur = min(dur, total - t)
        bed.shot(t, dur, ROOM.get(sid, PLATFORM))
        if sid in CREATURE:
            bed.put(t + dur * 0.30, bed.growl(min(dur * 0.7, 2.4), 0.30))
        if sid == "s04":                                  # the train arrives
            bed.put(t, bed.rumble(dur, 0.55, cutoff=110.0))
            bed.put(t + dur * 0.55, bed.tone(1.6, 0.10, 2400, 900))
            bed.put(t + dur * 0.75, bed.burst(0.5, 0.18, 300.0, 4000.0, decay=7.0))
        elif sid == "s06":                                # doors, boarding
            for k in range(3):
                bed.put(t + 0.9 + k * 1.3, bed.burst(0.35, 0.16, 500.0, 3500.0, decay=9.0))
        elif sid == "s11":                                # the blackout
            bed.put(t + dur * 0.25, bed.burst(0.7, 0.30, 40.0, 400.0, decay=4.0))
        elif sid == "s12":                                # glass giving way
            bed.put(t + dur * 0.45, bed.burst(0.45, 0.42, 1800.0, 9000.0, decay=11.0))
        elif sid == "s14":                                # the door tears
            bed.put(t + dur * 0.35, bed.burst(1.1, 0.46, 220.0, 2600.0, decay=3.5))
            bed.put(t + dur * 0.40, bed.tone(0.9, 0.14, 180, 60, kind="saw"))
        elif sid == "s17":                                # out of the train and into the bore
            bed.put(t + dur * 0.55, bed.rumble(1.4, 0.5, cutoff=60.0))
        elif sid == "s22":                                # roof: wind takes over
            bed.put(t, bed.wind(dur, 0.34))
        elif sid == "s25":                                # close-up: a breath and a knock
            bed.put(t + 0.4, bed.burst(1.2, 0.10, 200.0, 900.0, decay=1.2))
            bed.put(t + dur * 0.6, bed.burst(0.25, 0.22, 90.0, 700.0, decay=12.0))
        t += dur
    return bed, total


def write(path, seconds=None):
    bed, total = build(seconds)
    l, r = bed.l[:bed.n - int(1.5 * SR)], bed.r[:bed.n - int(1.5 * SR)]
    peak = max(np.abs(l).max(), np.abs(r).max()) or 1.0
    g = 0.89 / peak
    st = np.stack([l * g, r * g], axis=1)
    fade = max(1, min(int(0.6 * SR), len(st) // 4))
    st[:fade] *= np.linspace(0, 1, fade)[:, None]
    st[-fade:] *= np.linspace(1, 0, fade)[:, None]
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
    print("wrote %s  %.2f s  peak gain %.2f" % (path, len(st) / SR, g))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    secs = None
    for a in sys.argv[1:]:
        if a.startswith("--seconds="):
            secs = float(a.split("=", 1)[1])
    write(args[0] if args else os.path.join(os.path.dirname(HERE), "sound_bed.wav"), secs)
