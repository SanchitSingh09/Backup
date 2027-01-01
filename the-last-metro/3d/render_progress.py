"""Where is the 1080p pass?  One screen, from disk -- no state kept anywhere else.

usage:
  python3 3d/render_progress.py

Reads `3d/film_final/parts/` and the in-flight frames in /tmp, and prints the film's
progress against the measured cost of a 1080p frame (117 s, s24 at 16 samples).  The
ETA is arithmetic on that measurement, not a promise.
"""
import glob
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.environ.get("FINAL_PARTS") or os.path.join(HERE, "film_final/parts")
TMP = os.environ.get("FINAL_TMP") or "/tmp/frames_final"
# Two measured rates, not one: the cheapest shot in the film (s24, empty tunnel) costs
# 117 s a frame at 1080p/16 spp, and a shot with the Rocketbox crowd in it (s01) costs 360 s
# -- 6 minutes -- plus 14 minutes of scene build.  Grading every shot at the tunnel's rate
# is how a 7-day render gets promised as a 4-day one.
CROWD = {"s01", "s02", "s03", "s04", "s05", "s06", "s07", "s08", "s23"}
SEC_PER_FRAME = {"crowd": float(os.environ.get("FINAL_SEC_CROWD", "360")),
                 "plain": float(os.environ.get("FINAL_SEC_PLAIN", "130"))}
BUILD = {"crowd": float(os.environ.get("FINAL_BUILD_CROWD", "840")),
         "plain": float(os.environ.get("FINAL_BUILD_PLAIN", "120"))}
FPS = 24

SHOTS = [(sid, int(n)) for sid, n in re.findall(
    r'\("(s\d\d)",\s*\w+,\s*(\d+)\)', open(os.path.join(HERE, "film4.py")).read())]
TOTAL = sum(n for _, n in SHOTS)


def main():
    done, frames, in_flight = [], 0, None
    for sid, n in SHOTS:
        part = os.path.join(PARTS, sid + ".mp4")
        if os.path.exists(part) and os.path.getsize(part) > 0:
            done.append(sid)
            frames += n
            continue
        live = glob.glob(os.path.join(TMP, "%s_*.png" % sid))
        if live and in_flight is None:
            in_flight = (sid, len(live), n, min(os.path.getmtime(p) for p in live))
    left = 0.0
    for sid, n in SHOTS:
        if sid in done:
            continue
        kind = "crowd" if sid in CROWD else "plain"
        seen = len(glob.glob(os.path.join(TMP, "%s_*.png" % sid)))
        left += (n - seen) * SEC_PER_FRAME[kind] + BUILD[kind]
    eta = left

    print("THE LAST METRO -- 1920x1080 / 16 spp")
    print("  shots finished : %d / %d   %s" % (len(done), len(SHOTS), " ".join(done) or "-"))
    print("  frames finished: %d / %d   (%.1f s of picture)" % (frames, TOTAL, frames / FPS))
    if in_flight:
        sid, have, n, first = in_flight
        caveat = "  (stale: no frame in 10 min)" if time.time() - first > 600 and \
            time.time() - max(os.path.getmtime(p) for p in glob.glob(os.path.join(TMP, sid + "_*.png"))) > 600 else ""
        print("  in flight      : %s  %d / %d frames%s" % (sid, have, n, caveat))
    print("  measured cost  : crowd %.0f s/frame + %.0f s build, other %.0f s/frame"
          % (SEC_PER_FRAME["crowd"], BUILD["crowd"], SEC_PER_FRAME["plain"]))
    print("  remaining      : ~%.1f h  (~%.1f days) of rendering" % (eta / 3600, eta / 86400))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
