"""How long will the 1080p pass take?  From what is on disk, not from an earlier promise.

usage:
  python3 3d/render_estimate.py [--json]

Three inputs, and nothing else:

  1. the shot list and frame counts in `film4.py`;
  2. what has finished -- `<shot>.mp4` parts in `3d/film_final/parts`;
  3. the pass's own frame intervals, taken from the mtimes of the frames in
     /tmp/frames_final.  The median of the recent intervals is the measured rate for
     whichever bucket that shot belongs to; the other buckets keep their last measured or
     bounded value and are labelled as such.

So the estimate tightens every time a shot of a new kind finishes.  The first fast exterior
shot (s05) and the first carriage shot (s09) are the two that will replace guesses with
measurements.

Rates, as of the last measurement (§156):
  crowd (station + 22 avatars)  430 s/frame   measured, s01, two cores, no probes
  carriage interior             400 s/frame   bounded: a carriage build + 1 frame did not
                                              finish in 25 min on one core (so > 300 s on two)
  exterior (city / tunnel)      200 s/frame   bounded between s24's measured 117 s and the
                                              crowd's 430 s; the city has towers, wrecks, fires
  station close-up              300 s/frame   bounded; one subject, no crowd, heavy set
  build                         5.5 h total   measured for the crowd, bounded for the rest
"""
import datetime
import glob
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.environ.get("FINAL_PARTS") or os.path.join(HERE, "film_final/parts")
TMP = os.environ.get("FINAL_TMP") or "/tmp/frames_final"
FPS = 24

BUCKETS = {
    # 430 s is measured over s01's frames (392-482 s); 380/520 bound the spread that the
    # crowd count and the camera distance actually produce.
    "crowd (station + crowd)": (["s01", "s02", "s03", "s04", "s06", "s07", "s08", "s23"],
                                430, 380, 520, "measured"),
    "carriage interior": (["s09", "s10", "s11", "s12", "s13", "s14", "s15", "s16"],
                          400, 300, 500, "bounded"),
    "exterior (city / tunnel)": (["s05", "s17", "s18", "s19", "s20", "s21", "s22", "s24"],
                                 200, 120, 350, "bounded"),
    "station close-up": (["s25"], 300, 250, 400, "bounded"),
}
BUILD_HOURS = {"mid": 5.5, "best": 3.4, "worst": 9.7}

# Since §158 the pass renders in bounded chunks of FINAL_CHUNK frames (§158), and every chunk
# rebuilds its shot's scene: measured on s01, a build is ~600 s (10 min) at any resolution,
# because it is geometry, not pixels.  With 24-frame chunks that is ~5 % of wall time, and it
# has to appear in the estimate or the number is optimistic by most of a day.
CHUNK = int(os.environ.get("FINAL_CHUNK", "24"))
BUILD_S = {"mid": 600, "best": 420, "worst": 900}


def shots():
    src = open(os.path.join(HERE, "film4.py")).read()
    return {m[0]: int(m[1]) for m in re.findall(r'\("(s\d\d)",\s*\w+,\s*(\d+)\)', src)}


def done_shots():
    """A shot counts as finished only when its part **and** its completeness sidecar agree.

    `render_final.sh` writes `parts/sNN.json` with the frame count it encoded; a bare .mp4 is
    either a partial safety copy or a part from the days when a shot could be encoded with 20
    of its 108 frames.  Counting those as done is how an estimate turns into a lie."""
    out = set()
    for p in glob.glob(os.path.join(PARTS, "s[0-9][0-9].mp4")):
        shot = os.path.basename(p)[:-4]
        side = os.path.join(PARTS, shot + ".json")
        if not os.path.getsize(p) or not os.path.exists(side):
            continue
        try:
            info = json.load(open(side))
        except Exception:
            continue
        if info.get("complete") and info.get("frames"):
            out.add(shot)
    return out


def intervals():
    """Seconds between consecutive frames of the shot in flight, oldest first."""
    files = sorted(glob.glob(os.path.join(TMP, "s*_*.png")), key=os.path.getmtime)
    times = [os.path.getmtime(f) for f in files]
    return [round(b - a, 1) for a, b in zip(times, times[1:])]


def main():
    sh, done = shots(), done_shots()
    gaps = intervals()
    # probes stretch some intervals; the median ignores them, the max shows the damage
    recent = [g for g in gaps[-8:] if g > 0]
    measured = statistics.median(recent) if recent else None
    in_flight = None
    for f in sorted(glob.glob(os.path.join(TMP, "s*_*.png"))):
        in_flight = os.path.basename(f).split("_")[0]
    total = sum(sh.values())
    # frames already written for the shot in flight count: progress is pixels on disk
    inflight_frames = len(glob.glob(os.path.join(TMP, (in_flight or "-") + "_*.png")))
    finished_frames = sum(sh[s] for s in done) + inflight_frames
    remaining = total - finished_frames

    rows, tot = [], {"best": 0.0, "mid": 0.0, "worst": 0.0}
    for name, (ids, mid, lo, hi, how) in BUCKETS.items():
        frames = sum(sh[s] for s in ids if s not in done)
        if in_flight in ids:
            frames -= inflight_frames
        rows.append((name, len(ids), frames, lo, mid, hi, how))
        tot["best"] += frames * lo / 3600
        tot["mid"] += frames * mid / 3600
        tot["worst"] += frames * hi / 3600
    chunks = int(-(-remaining // CHUNK)) if remaining > 0 else 0
    for k in tot:
        tot[k] += BUILD_HOURS[k] + chunks * BUILD_S[k] / 3600.0
    rows.append(("chunk rebuilds (%d-frame)" % CHUNK, "-", chunks,
                 BUILD_S["best"], BUILD_S["mid"], BUILD_S["worst"], "measured"))
    rebuild_hours = {k: chunks * BUILD_S[k] / 3600.0 for k in tot}

    out = {
        "now_utc": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
        "total_frames": total, "finished_frames": finished_frames,
        "frames_remaining": remaining, "in_flight_frames": inflight_frames,
        "shots_done": sorted(done), "chunks_remaining": chunks,
        "in_flight": in_flight, "recent_intervals_s": gaps[-8:],
        "measured_interval_s": measured,
        "eta_hours": {k: round(v, 1) for k, v in tot.items()},
        "eta_days": {k: round(v / 24, 1) for k, v in tot.items()},
        "completion_utc": {k: (datetime.datetime.utcnow()
                               + datetime.timedelta(hours=v)).strftime("%Y-%m-%d %H:%M")
                           for k, v in tot.items()},
    }
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return 0

    print("THE LAST METRO -- 1920x1080 / 16 spp, measured %s UTC" % out["now_utc"])
    print("  shots finished %d / 25   frames %d / %d   remaining %d"
          % (len(done), finished_frames, total, remaining))
    if in_flight:
        n = len(glob.glob(os.path.join(TMP, in_flight + "_*.png")))
        print("  in flight      %s  %d / %d frames" % (in_flight, n, sh.get(in_flight, 0)))
    if gaps:
        print("  intervals      %s  (median %.0f s%s)"
              % (", ".join("%.0f" % g for g in gaps[-8:]), measured,
                 "; inflated by probes" if measured and max(gaps[-8:]) > median_safe(gaps) * 1.5 else ""))
    print()
    print("  %-26s %5s %6s %8s %-8s %18s" % ("bucket", "shots", "frames", "s/frame", "rate", "hours lo/mid/hi"))
    for name, nshot, frames, lo, mid, hi, how in rows:
        nshot_s = "%5d" % nshot if isinstance(nshot, int) else "%5s" % nshot
        if name.startswith("chunk rebuilds"):
            print("  %-26s %s %6d %8s %-8s %6.1f %6.1f %6.1f"
                  % (name, nshot_s, frames, "-", how, rebuild_hours["best"],
                     rebuild_hours["mid"], rebuild_hours["worst"]))
            continue
        print("  %-26s %s %6d %8d %-8s %6.1f %6.1f %6.1f"
              % (name, nshot_s, frames, mid, how, frames * lo / 3600,
                 frames * mid / 3600, frames * hi / 3600))
    print("  %-26s %5d %6s %8s %-8s %6.1f %6.1f %6.1f"
          % ("scene builds (25 shots)", 25, "-", "-", "mixed",
             BUILD_HOURS["best"], BUILD_HOURS["mid"], BUILD_HOURS["worst"]))
    print("\n  total  %.0f h (%.1f days)  best / %.0f h (%.1f days)  expected / %.0f h (%.1f days)  worst"
          % (tot["best"], tot["best"] / 24, tot["mid"], tot["mid"] / 24, tot["worst"], tot["worst"] / 24))
    print("  completion  best %s UTC / expected %s UTC / worst %s UTC"
          % (out["completion_utc"]["best"], out["completion_utc"]["mid"], out["completion_utc"]["worst"]))
    return 0


def median_safe(gaps):
    g = [x for x in gaps if x > 0]
    return statistics.median(g) if g else 1.0


if __name__ == "__main__":
    raise SystemExit(main())
