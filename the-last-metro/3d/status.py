"""One snapshot of the film render, from evidence on disk -- read-only, always safe to call.

The renderer is never touched: everything here is derived from files it already writes
(`/tmp/frames_final/progress.json`, the frame PNGs, `film_final/parts/*.json`), from
`/proc` for CPU/memory, and from `film_final/render.log` for the history of interruptions.

  python3 3d/status.py            # human-readable status block
  python3 3d/status.py --json     # the same snapshot as JSON
  python3 3d/status.py --watch    # print it every 10 s (Ctrl-C to stop)

The status word is decided by **render progress**, never by CPU:

  RUNNING    the stage string, the frame count or a part changed recently and the frame is
             inside its expected time
  SLOW       progress is still happening, but the current frame has outrun its expectation
  STALLED    nothing has changed for longer than the safety threshold -- this is the state the
             watchdog kills at 40 min; this monitor says it at 15 min so it is visible first
  STOPPED    no renderer process is alive and the film is not finished
  COMPLETED  all 25 parts are complete and the assembled film exists

`status.json` records `heartbeat` -- the time this monitor last looked -- which keeps
advancing every 10 s even while a single frame renders for seven minutes, so "the monitor is
alive" and "the renderer is moving" are separate questions and can be checked independently.
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = os.environ.get("FINAL_TMP") or "/tmp/frames_final"
PARTS = os.environ.get("FINAL_PARTS") or os.path.join(HERE, "film_final/parts")
LOGDIR = os.path.join(HERE, "film_final")
LOG = os.path.join(LOGDIR, "render.log")
STATUS_FILE = os.path.join(LOGDIR, "status.json")
HEARTBEAT_FILE = os.path.join(LOGDIR, "heartbeat.json")
HISTORY_FILE = os.path.join(LOGDIR, "status_history.jsonl")
FILM = os.environ.get("FINAL_OUT") or os.path.join(ROOT, "THE_LAST_METRO_1080p.mp4")

CLK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100

# Safety thresholds.  A 1080p/16 crowd frame measures 392-482 s and its stage string changes
# once per sample (~25 s), so a stage that has not moved in 15 min is not slow, it is wedged.
STAGE_STALL_S = 15 * 60
BUILD_STALL_S = 35 * 60          # a scene build measures ~600 s; 35 min is generous
SLOW_FACTOR = 1.6                # frame age vs its bucket expectation
SLOW_MIN_S = 15 * 60             # never call a frame slow before this


# ------------------------------------------------------------------ evidence
def shot_list():
    """shot -> frame count, straight from film4.SHOTS (no bpy import needed)."""
    try:
        src = open(os.path.join(HERE, "film4.py")).read()
        block = src[src.index("SHOTS = ["):]
        return dict(re.findall(r'\("(s\d\d)",\s*\w+,\s*(\d+)\)', block))
    except Exception:
        return {}


def bucket_seconds(shot):
    """Expected seconds per frame for this shot's bucket, from render_estimate.BUCKETS."""
    try:
        sys.path.insert(0, HERE)
        import render_estimate as est
        for _name, (ids, mid, _lo, _hi, _how) in est.BUCKETS.items():
            if shot in ids:
                return float(mid)
    except Exception:
        pass
    return 430.0


def read_json(path, default=None):
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json_atomic(path, payload):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(payload, fh)
        os.replace(tmp, path)
    except Exception:
        pass


def proc_info(pid):
    """cmdline, CPU ticks, RSS, threads, elapsed seconds for one pid, or None."""
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as fh:
            cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        with open("/proc/%d/stat" % pid) as fh:
            stat = fh.read()
        rp = stat.rindex(")") + 2
        f = stat[rp:].split()
        ticks = int(f[11]) + int(f[12])          # utime + stime
        start = int(f[19]) / float(CLK)
        with open("/proc/%d/status" % pid) as fh:
            txt = fh.read()
        rss = int(re.search(r"VmRSS:\s+(\d+)", txt).group(1)) / 1024.0
        thr = int(re.search(r"Threads:\s+(\d+)", txt).group(1))
        with open("/proc/uptime") as fh:
            up = float(fh.read().split()[0])
        return {"pid": pid, "cmd": cmd, "ticks": ticks, "rss_mb": round(rss, 1),
                "threads": thr, "elapsed_s": round(up - start, 1)}
    except Exception:
        return None


def renderers():
    out = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        info = proc_info(pid)
        if not info or "film4.py" not in info["cmd"]:
            continue
        m = re.search(r"film4\.py -- (s\d\d)", info["cmd"])
        info["shot"] = m.group(1) if m else ""
        out.append(info)
    return sorted(out, key=lambda d: d["pid"])


def pngs():
    files = glob.glob(os.path.join(TMP, "s*_*.png"))
    files = [f for f in files if re.match(r"s\d\d_\d{4}\.png$", os.path.basename(f))]
    return files


def parts():
    out = {}
    for p in glob.glob(os.path.join(PARTS, "s[0-9][0-9].mp4")):
        shot = os.path.basename(p)[:-4]
        side = read_json(os.path.join(PARTS, shot + ".json"), {}) or {}
        out[shot] = {"path": p, "mtime": os.path.getmtime(p),
                     "mb": round(os.path.getsize(p) / 1048576.0, 2),
                     "frames": side.get("frames"), "complete": bool(side.get("complete"))}
    return out


def log_events(limit=400):
    """Interruptions and recoveries the pass itself reported."""
    try:
        with open(LOG, "r", errors="replace") as fh:
            lines = fh.readlines()[-limit:]
    except Exception:
        return []
    ev = []
    for ln in lines:
        ln = ln.strip()
        m = re.match(r"=== (\S+)Z? ?(.*)$", ln)
        pts = []
        for pat, kind in (
                (r"STALLED", "interrupted"), (r"STALL:", "watched"), (r"INCOMPLETE", "incomplete"),
                (r"part ok", "part"), (r"chunk +(\d+/\d+)", "chunk"),
                (r"chunk done", "chunk"), (r"round (\d+)", "round"),
                (r"render pass finished", "finished"), (r"dropped a", "repair")):
            if re.search(pat, ln, re.I):
                pts.append(kind)
        if pts:
            m2 = re.match(r"=== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*)", ln)
            ts = m2.group(1) if m2 else ""
            ev.append({"kind": pts[0], "when": ts, "line": ln[:200]})
    return ev[-40:]


_ETA_CACHE = {"t": 0.0, "v": {}}


def eta():
    """The honest estimate, from render_estimate.py (measured rates + chunk rebuilds).

    Cached for 60 s: it spawns a python process, and this monitor must not cost the render
    anything worth measuring."""
    if time.time() - _ETA_CACHE["t"] < 60 and _ETA_CACHE["v"]:
        return _ETA_CACHE["v"]
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "render_estimate.py"), "--json"],
                           capture_output=True, text=True, timeout=25)
        if p.returncode == 0:
            d = json.loads(p.stdout)
            val = {"hours": d["eta_hours"], "completion": d["completion_utc"],
                   "frames_remaining": d["frames_remaining"]}
            _ETA_CACHE.update(t=time.time(), v=val)
            return val
    except Exception:
        pass
    return {}


# ------------------------------------------------------------------ snapshot
def snapshot(prev=None):
    shots = shot_list()
    total = sum(int(v) for v in shots.values()) or 2904
    png = pngs()
    part = parts()
    done_shots = sorted(s for s, d in part.items() if d["complete"])
    done_frames = sum(int(d["frames"] or 0) for d in part.values() if d["complete"]) + len(png)

    procs = renderers()
    ticks = sum(p["ticks"] for p in procs)
    now = time.time()
    cpu_pct = None
    if procs:
        if prev and prev.get("_ticks") is not None and prev.get("_ticks_ts"):
            dt = now - prev["_ticks_ts"]
            if dt > 0.5:
                cpu_pct = round((ticks - prev["_ticks"]) / float(CLK) / dt * 100.0, 0)
        if cpu_pct is None:
            busy = sum(p["elapsed_s"] for p in procs) or 1.0
            cpu_pct = round(ticks / float(CLK) / busy * 100.0, 0)

    prog = read_json(os.path.join(TMP, "progress.json"), {}) or {}
    pid_live = {p["pid"] for p in procs}
    prog_live = prog.get("pid") in pid_live
    stage = prog.get("stage") if prog_live else ("no renderer" if not procs else "starting")
    stage_ts = float(prog.get("ts") or 0.0) if prog_live else 0.0
    frame_i = prog.get("frame") if prog_live else None
    frame_of = prog.get("of") if prog_live else None
    frame_started = float(prog.get("started") or 0.0) if prog_live else 0.0

    shot = (procs[0]["shot"] if procs else
            (prog.get("shot") if prog_live else None))
    on_disk = len(png)
    newest_png = max(png, key=os.path.getmtime) if png else None
    png_mtime = os.path.getmtime(newest_png) if newest_png else 0.0
    newest_part = max(part.values(), key=lambda d: d["mtime"]) if part else None

    sample = None
    m = re.search(r"Sample (\d+)/(\d+)", str(stage))
    if m:
        sample = {"n": int(m.group(1)), "of": int(m.group(2))}

    # ---- progress vs expectation
    # Anchor on the newest *evidence of work*: a stage change, a frame on disk, a finished
    # part, or -- for a process that has only just started and has not reached its first
    # render stage -- the moment that process started.  Without the last term a fresh chunk
    # read as "no progress for 0 s / stalled" during its first minute.
    proc_start = (now - min(p["elapsed_s"] for p in procs)) if procs else 0.0
    last_progress = max(stage_ts, png_mtime,
                        newest_part["mtime"] if newest_part else 0.0, proc_start)
    since_progress = round(now - last_progress, 1) if last_progress else None
    expect = bucket_seconds(shot) if shot else 430.0
    frame_age = round(now - frame_started, 1) if frame_started else None

    building = str(stage).startswith("building")
    starting = str(stage).startswith("starting")
    stall_limit = BUILD_STALL_S if building else STAGE_STALL_S

    if len(done_shots) >= len(shots) and shots:
        if os.path.exists(FILM):
            status, reason = "COMPLETED", "all 25 parts complete and the film is assembled"
        elif procs:
            status, reason = "RUNNING", "all parts complete -- assembling the film"
        else:
            status, reason = "STOPPED", ("all 25 parts are complete; the film is not assembled "
                                         "yet (run: python3 3d/assemble_final.py)")
    elif not procs:
        status = "STOPPED"
        if last_progress:
            reason = ("no renderer process; last progress %s ago (%s)"
                      % (fmt_dur(now - last_progress), stage))
        else:
            reason = "no renderer process and no frames on disk"
    elif since_progress is not None and since_progress > stall_limit:
        status = "STALLED"
        reason = ("no stage change, new frame or new part for %s (limit %s); stage %r"
                  % (fmt_dur(since_progress or 0), fmt_dur(stall_limit), stage))
    elif frame_age and frame_age > max(SLOW_MIN_S, expect * SLOW_FACTOR):
        status = "SLOW"
        reason = ("frame %s has taken %s against an expected %s for this shot"
                  % (frame_i, fmt_dur(frame_age), fmt_dur(expect)))
    else:
        status = "RUNNING"
        if building:
            reason = "building the scene (%s so far)" % fmt_dur(now - stage_ts if stage_ts else 0)
        elif starting:
            reason = ("renderer alive (pid %s), waiting for its first render stage"
                      % ",".join(str(p["pid"]) for p in procs))
        else:
            reason = "stage advancing (%s since the last change)" % fmt_dur(since_progress or 0)

    e = eta()
    snap = {
        "generated": iso(now),
        "heartbeat": iso(now),
        "status": status,
        "reason": reason,
        "shot": shot,
        "frame": frame_i,
        "frame_of": frame_of,
        "stage": stage,
        "sample": sample,
        "frame_age_s": frame_age,
        "frame_expected_s": expect,
        "since_progress_s": since_progress,
        "frames_done": done_frames,
        "frames_total": total,
        "frames_this_shot": on_disk,
        "shots_done": len(done_shots),
        "shots_total": len(shots) or 25,
        "shots_complete": done_shots,
        "latest_frame": (os.path.basename(newest_png) if newest_png else None),
        "latest_frame_age_s": (round(now - png_mtime, 1) if newest_png else None),
        "latest_part": (os.path.basename(newest_part["path"]) if newest_part else None),
        "latest_part_age_s": (round(now - newest_part["mtime"], 1) if newest_part else None),
        "part_count": len(part),
        "cpu_pct": cpu_pct,
        "rss_mb": round(sum(p["rss_mb"] for p in procs), 1),
        "threads": sum(p["threads"] for p in procs),
        "pids": [p["pid"] for p in procs],
        "renderer_elapsed_s": (procs[0]["elapsed_s"] if procs else None),
        "eta": e,
        "events": log_events(),
        "_ticks": ticks, "_ticks_ts": now,
        "watchdog_limits": {"stage_stall_s": STAGE_STALL_S, "build_stall_s": BUILD_STALL_S,
                            "slow_factor": SLOW_FACTOR, "slow_min_s": SLOW_MIN_S},
    }
    return snap


# ------------------------------------------------------------------ helpers
def iso(t):
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(t))


def fmt_dur(s):
    if s is None:
        return "unknown"
    s = int(max(0, s))
    if s < 120:
        return "%ds" % s
    if s < 7200:
        return "%dm%02ds" % (s // 60, s % 60)
    return "%dh%02dm" % (s // 3600, (s % 3600) // 60)


def publish(snap):
    """Write status.json, the 30 s heartbeat and append status changes to the history."""
    write_json_atomic(STATUS_FILE, {k: v for k, v in snap.items() if not k.startswith("_")})
    hb = read_json(HEARTBEAT_FILE, {}) or {}
    if not hb or time.time() - hb.get("ts", 0) >= 30:
        write_json_atomic(HEARTBEAT_FILE, {"ts": time.time(), "heartbeat": snap["heartbeat"],
                                           "status": snap["status"]})
    prev = read_json(STATUS_FILE + ".prev", {}) or {}
    if prev.get("status") != snap["status"] or prev.get("shot") != snap["shot"]:
        rec = {"when": snap["generated"], "status": snap["status"], "reason": snap["reason"],
               "shot": snap["shot"], "frame": snap["frame"], "stage": snap["stage"],
               "frames_done": snap["frames_done"], "shots_done": snap["shots_done"]}
        try:
            with open(HISTORY_FILE, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
        except Exception:
            pass
    write_json_atomic(STATUS_FILE + ".prev", {"status": snap["status"], "shot": snap["shot"]})
    # The pass's own log records interruptions and repairs the status word cannot see
    # (a watchdog kill, a dropped half-written frame, a shot encoded).  Those lines become
    # history entries too, deduplicated by their text.
    try:
        seen = set()
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE) as fh:
                for ln in fh.readlines()[-400:]:
                    try:
                        seen.add(json.loads(ln).get("line", ""))
                    except Exception:
                        pass
        adds = [e for e in snap.get("events", []) if e.get("line") not in seen]
        if adds:
            with open(HISTORY_FILE, "a") as fh:
                for e in adds:
                    fh.write(json.dumps({"when": e.get("when") or snap["generated"],
                                         "status": e["kind"].upper(), "reason": e["line"],
                                         "line": e["line"], "shot": snap.get("shot"),
                                         "frame": snap.get("frame")}) + "\n")
    except Exception:
        pass


def render_block(s):
    col = {"RUNNING": "36", "SLOW": "33", "STALLED": "31", "STOPPED": "31",
           "COMPLETED": "32"}.get(s["status"], "0")
    L = []
    L.append("THE LAST METRO -- render status")
    L.append("  \033[%sm%s\033[0m  %s" % (col, s["status"], s["reason"]))
    L.append("")
    L.append("  shot/frame      %s  frame %s/%s   stage: %s"
             % (s["shot"] or "-", s["frame"], s["frame_of"], s["stage"]))
    if s["sample"]:
        L.append("  samples         %d/%d" % (s["sample"]["n"], s["sample"]["of"]))
    L.append("  frame time      %s (expected %s)   since last progress: %s"
             % (fmt_dur(s["frame_age_s"]), fmt_dur(s["frame_expected_s"]),
                fmt_dur(s["since_progress_s"])))
    L.append("  frames done     %d / %d   (%d on disk for %s)"
             % (s["frames_done"], s["frames_total"], s["frames_this_shot"], s["shot"]))
    L.append("  shots done      %d / %d" % (s["shots_done"], s["shots_total"]))
    L.append("  latest frame    %s (%s ago)" % (s["latest_frame"], fmt_dur(s["latest_frame_age_s"])))
    L.append("  latest part     %s (%s ago)" % (s["latest_part"], fmt_dur(s["latest_part_age_s"])))
    L.append("  renderer        cpu %s%%  rss %s MB  threads %s  pids %s"
             % (s["cpu_pct"], s["rss_mb"], s["threads"], s["pids"]))
    if s["eta"]:
        h = s["eta"]["hours"]
        c = s["eta"]["completion"]
        L.append("  estimate        %.0f h best / %.0f h expected / %.0f h worst"
                 % (h["best"], h["mid"], h["worst"]))
        L.append("  completion      %s / %s / %s (UTC)" % (c["best"], c["mid"], c["worst"]))
    L.append("  monitor time    %s" % s["heartbeat"])
    if s["events"]:
        L.append("")
        L.append("  recent events")
        for ev in s["events"][-6:]:
            L.append("    %s  %s" % (ev["kind"], (ev["when"] + "  " + ev["line"])[:110]))
    return "\n".join(L)


def main():
    args = sys.argv[1:]
    if "--watch" in args:
        prev = None
        while True:
            s = snapshot(prev)
            prev = s
            publish(s)
            os.system("clear" if os.environ.get("TERM") else "true")
            print(render_block(s), flush=True)
            time.sleep(10)
    s = snapshot()
    publish(s)
    if "--json" in args:
        print(json.dumps({k: v for k, v in s.items() if not k.startswith("_")}, indent=1))
    else:
        print(render_block(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
