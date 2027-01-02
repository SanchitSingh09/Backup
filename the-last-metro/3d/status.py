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
import statistics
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
# ------------------------------------------------- shot catalogue and timeline
FRAME_LOG = os.path.join(LOGDIR, "frames_log.jsonl")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
FPS = 24.0


def shot_meta():
    """id, number, slug and the film's own one-line brief for every shot, from film4.py."""
    try:
        src = open(os.path.join(HERE, "film4.py")).read()
        order = re.findall(r'\("(s\d\d)",\s*(\w+),\s*(\d+)\)', src[src.index("SHOTS = ["):])
    except Exception:
        return []
    brief = {}
    for m in re.finditer(r'def (s\d\d)_(\w+)\(n\):\s*\n\s*"""(.*?)"""', src, re.S):
        brief[m.group(1)] = " ".join(m.group(3).split()).split(". ")[0]
    out = []
    for i, (sid, fn, n) in enumerate(order, start=1):
        slug = fn.split("_", 1)[1] if "_" in fn else fn
        out.append({"id": sid, "num": i, "slug": slug.replace("_", " "),
                    "brief": brief.get(sid, ""), "frames": int(n)})
    return out


def scan_procs():
    """Every film4 renderer and every watchdog currently alive, in one pass over /proc."""
    rend, watch = [], []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        info = proc_info(int(name))
        if not info:
            continue
        if "film4.py" in info["cmd"]:
            m = re.search(r"film4\.py -- (s\d\d)", info["cmd"])
            info["shot"] = m.group(1) if m else ""
            rend.append(info)
        elif "watchdog.py" in info["cmd"]:
            watch.append(info["pid"])
    return sorted(rend, key=lambda d: d["pid"]), sorted(watch)


def update_frame_log(png_files):
    """Durable record of every frame ever completed.

    PNGs are deleted the moment their shot is encoded, so counting files on disk undercounts
    the film for ever once the first shot finishes.  This log is appended as frames appear and
    is never truncated: it is the evidence behind the percentages, the timeline and the timing
    statistics.  On first run it backfills from the frames already on disk."""
    seen = {}
    try:
        with open(FRAME_LOG) as fh:
            for ln in fh:
                try:
                    r = json.loads(ln)
                    seen[r["f"]] = r
                except Exception:
                    pass
    except FileNotFoundError:
        pass
    added = 0
    for f in png_files:
        b = os.path.basename(f)
        m = re.match(r"(s\d\d)_(\d{4})\.png$", b)
        if not m or b in seen:
            continue
        rec = {"f": b, "shot": m.group(1), "i": int(m.group(2)), "t": os.path.getmtime(f)}
        seen[b] = rec
        added += 1
        try:
            with open(FRAME_LOG, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
        except Exception:
            pass
    return sorted(seen.values(), key=lambda r: r["t"]), added


def timeline_stats(recs):
    """Render time versus stall/recovery time, from the gaps between completed frames.

    A gap longer than twice the median frame time is not a frame being rendered, it is
    something else happening: the old wedge, a chunk rebuild, a recovery.  Only the excess
    above that line counts as stalled, so a legitimately slow frame is not called a stall."""
    times = [r["t"] for r in recs]
    if len(times) < 2:
        return {"frames": len(times), "first": times[0] if times else None, "last": None,
                "median_s": None, "active_s": 0.0, "stalled_s": 0.0, "gaps": [],
                "pauses": [], "paused_s": 0.0}
    gaps = [b - a for a, b in zip(times, times[1:])]
    clean = [g for g in gaps if g < 3600]
    med = statistics.median(clean) if clean else None
    lim = (med * 2.0) if med else 900.0
    # Every gap well beyond a frame's own cost is an interruption, and each one is kept with
    # its length, the frame that was in flight and how much of it was pure waiting.  The point
    # of the ledger is that an interruption is *visible*: the renderer resumes the same frame
    # mid-sample instead of restarting it, so the cost is calendar time and never work (§163).
    stalls, pairs = [], list(zip(times, times[1:], recs[1:]))
    for a, b, r in pairs:
        g = b - a
        if g <= 900:
            continue
        stalls.append({"from": iso(a), "to": iso(b), "minutes": round(g / 60.0, 1),
                       "frame": "%s_%04d" % (r["shot"], r["i"]),
                       "waiting_s": round(max(0.0, g - (med or 430.0)), 1),
                       "kind": "suspension" if g > 7200 else "stall",
                       "lost": False})
    return {"frames": len(times), "first": times[0], "last": times[-1],
            "median_s": med, "gaps": gaps,
            "active_s": sum(min(g, lim) for g in gaps),
            "stalled_s": sum(max(0.0, g - lim) for g in gaps),
            "limit_s": lim, "pauses": stalls, "stalls": stalls,
            "stall_count": len(stalls),
            "stall_total_s": sum(x["minutes"] * 60 for x in stalls),
            "longest_stall_s": max([x["minutes"] * 60 for x in stalls] or [0]),
            "frames_lost": sum(1 for x in stalls if x["lost"]),
            "paused_s": sum(x["minutes"] * 60 for x in stalls)}


def shot_durations(recs, limit=None):
    """Measured rendering seconds per shot, from its own consecutive frame gaps.

    Gaps are clipped at `limit` (twice the global median frame time).  Without the clip a
    shot's total absorbs every probe that stole a core and every pause that interrupted a
    frame -- s01 read as 11m22s per frame when its frames actually took 7m, which is not a
    measurement of rendering, it is a measurement of my own interference (§162)."""
    out, counted, last = {}, {}, {}
    for r in recs:
        s, t = r["shot"], r["t"]
        if s in last and 0 < t - last[s] < 3600:
            g = t - last[s]
            if not limit or g <= limit:          # a gap beyond the limit is interference,
                out[s] = out.get(s, 0.0) + g     # not rendering; it is excluded, not clipped
                counted[s] = counted.get(s, 0) + 1
        last[s] = t
    return out, counted


def ist(t):
    return datetime.datetime.fromtimestamp(t, IST).strftime("%a %d %b %Y %H:%M IST") if t else None


# ------------------------------------------------------------------ snapshot
def snapshot(prev=None):
    meta = shot_meta()
    shots = {m["id"]: m for m in meta}
    total = sum(m["frames"] for m in meta) or 2904
    png = pngs()
    part = parts()
    now = time.time()

    recs, new_recs = update_frame_log(png)
    tl = timeline_stats(recs)
    per_shot_time, per_shot_count = shot_durations(
        recs, limit=(tl.get("median_s") or 450.0) * 1.5)

    procs, watchdogs = scan_procs()
    ticks = sum(p["ticks"] for p in procs)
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
    # The authoritative renderer is the process the progress file *belongs to*; if the file
    # names a dead pid (a chunk that was just replaced) the newest live process is the truth.
    # Taking procs[0] -- the oldest pid -- could report the shot that just died instead of the
    # one building, which is exactly the kind of mismatch this dashboard must never show.
    live_pids = {p["pid"] for p in procs}
    renderer = None
    if prog.get("pid") in live_pids:
        renderer = next(p for p in procs if p["pid"] == prog.get("pid"))
    elif procs:
        renderer = max(procs, key=lambda p: p["pid"])
    prog_live = bool(renderer and prog.get("pid") == renderer["pid"])
    stage = prog.get("stage") if prog_live else ("no renderer" if not procs else "starting")
    stage_ts = float(prog.get("ts") or 0.0) if prog_live else 0.0
    frame_i = prog.get("frame") if prog_live else None
    frame_of = prog.get("of") if prog_live else None
    frame_started = float(prog.get("started") or 0.0) if prog_live else 0.0

    shot_proc = renderer["shot"] if renderer else None
    shot_prog = prog.get("shot") if prog_live else None
    shot = shot_proc or shot_prog
    shot_agrees = (not shot_proc or not shot_prog or shot_proc == shot_prog)
    newest_png = max(png, key=os.path.getmtime) if png else None
    png_mtime = os.path.getmtime(newest_png) if newest_png else 0.0
    newest_part = max(part.values(), key=lambda d: d["mtime"]) if part else None

    sample = None
    m = re.search(r"Sample (\d+)/(\d+)", str(stage))
    if m:
        sample = {"n": int(m.group(1)), "of": int(m.group(2))}

    # CPU actually consumed since the previous sample.  A frozen stage with a hot CPU is a
    # wedged renderer; a frozen stage with a cold CPU is the machine not running us at all
    # (the sandbox is paused while the session is idle).  They need different words, and the
    # watchdog needs different actions.
    cpu_delta_s = None
    if prev and prev.get("_ticks") is not None and prev.get("_ticks_ts") and procs:
        cpu_delta_s = round((ticks - prev["_ticks"]) / float(CLK), 1)
    proc_start = (now - min(p["elapsed_s"] for p in procs)) if procs else 0.0
    last_progress = max(stage_ts, png_mtime,
                        newest_part["mtime"] if newest_part else 0.0, proc_start)
    since_progress = round(now - last_progress, 1) if last_progress else None
    expect = bucket_seconds(shot) if shot else 430.0
    frame_age = round(now - frame_started, 1) if frame_started else None

    building = str(stage).startswith("building")
    starting = str(stage).startswith("starting")
    stall_limit = BUILD_STALL_S if building else STAGE_STALL_S

    done_shots = sorted(s for s, d in part.items() if d["complete"])
    frames_in_parts = sum(int(d["frames"] or 0) for d in part.values() if d["complete"])
    frames_on_disk = len(png)
    frames_done = frames_in_parts + frames_on_disk

    if meta and len(done_shots) >= len(meta):
        if os.path.exists(FILM):
            status, reason = "COMPLETED", "all 25 parts complete and the film is assembled"
        elif procs:
            status, reason = "RUNNING", "all parts complete -- assembling the film"
        else:
            status, reason = "STOPPED", ("all 25 parts are complete; the film is not assembled "
                                        "yet (run: python3 3d/assemble_final.py)")
    elif not procs:
        status = "STOPPED"
        reason = ("no renderer process; last progress %s ago (%s)"
                  % (fmt_dur(now - last_progress), stage) if last_progress
                  else "no renderer process and no frames on disk")
    elif since_progress is not None and since_progress > stall_limit:
        status = "STALLED"
        cold = (cpu_delta_s is not None and cpu_delta_s < 5.0)
        if cold:
            reason = ("nothing has moved for %s and the renderer has used %s of CPU in that "
                      "time -- the machine looks paused or throttled rather than stuck "
                      "(stage %r)" % (fmt_dur(since_progress), fmt_dur(cpu_delta_s), stage))
        else:
            reason = ("no stage change, new frame or new part for %s (limit %s) while the "
                      "renderer burned %s of CPU -- wedged; stage %r"
                      % (fmt_dur(since_progress), fmt_dur(stall_limit),
                         fmt_dur(cpu_delta_s) if cpu_delta_s is not None else "unknown", stage))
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
        if not shot_agrees:
            reason += "  [process says %s, progress file says %s]" % (shot_proc, shot_prog)

    e = eta()
    hours = (e.get("hours") or {})

    # ---- per-shot rows: what the film looks like shot by shot
    rows = []
    for m in meta:
        sid = m["id"]
        n = m["frames"]
        d = part.get(sid)
        done_now = int(d["frames"]) if (d and d["complete"]) else len(
            [f for f in png if os.path.basename(f).startswith(sid + "_")])
        if d and d["complete"]:
            st_word = "COMPLETED"
        elif sid == shot and procs:
            st_word = status if status in ("SLOW", "STALLED") else "RENDERING"
        elif done_now > 0:
            st_word = "PARTIAL"
        else:
            st_word = "QUEUED"
        rate = bucket_seconds(sid)
        dur = per_shot_time.get(sid)
        rows.append({
            "id": sid, "num": m["num"], "slug": m["slug"], "brief": m["brief"],
            "frames": n, "done": done_now,
            "pct": round(100.0 * done_now / n, 1) if n else 0.0,
            "status": st_word,
            "duration_s": round(dur, 1) if dur else None,
            "duration_frames": per_shot_count.get(sid),
            "remaining_s": round(max(0, n - done_now) * rate, 0) if done_now < n else 0,
        })

    # ---- time
    elapsed_s = (now - tl["first"]) if tl["first"] else None
    active_s = tl.get("active_s")
    stalled_s = tl.get("stalled_s")
    med = tl.get("median_s")
    done_for_avg = [r for r in recs]
    avg_frame_s = med if med else (elapsed_s / len(done_for_avg) if elapsed_s and done_for_avg
                                   else expect)
    remaining_frames = max(0, total - frames_done)
    chunks_left = int(-(-remaining_frames // 24)) if remaining_frames else 0
    measured_eta_h = (remaining_frames * avg_frame_s + chunks_left * 600) / 3600.0 if avg_frame_s else None
    complete_shots_with_time = [s for s in done_shots if per_shot_time.get(s)]
    avg_shot_s = ((sum(per_shot_time[s] for s in complete_shots_with_time)
                   / len(complete_shots_with_time)) if complete_shots_with_time else None)

    snap = {
        "generated": iso(now),
        "heartbeat": iso(now),
        "now_ist": ist(now),
        "status": status,
        "reason": reason,
        # ---- overall
        "overall": {
            "pct": round(100.0 * frames_done / total, 2) if total else 0.0,
            "frames_done": frames_done,
            "frames_total": total,
            "frames_remaining": remaining_frames,
            "frames_in_parts": frames_in_parts,
            "frames_on_disk": frames_on_disk,
            "frames_in_flight": (1 if (procs and prog_live and frame_i is not None
                                       and frame_i >= 0) else 0),
            "shots_done": len(done_shots),
            "shots_total": len(meta) or 25,
            "shots_remaining": max(0, (len(meta) or 25) - len(done_shots)),
            "seconds_done": round(frames_done / FPS, 1),
            "seconds_total": round(total / FPS, 1),
            "seconds_remaining": round(remaining_frames / FPS, 1),
        },
        # ---- current shot / frame
        "current": {
            "shot": shot,
            "num": shots.get(shot, {}).get("num"),
            "slug": shots.get(shot, {}).get("slug"),
            "brief": shots.get(shot, {}).get("brief"),
            "frame": frame_i,
            "frame_of": frame_of or (shots.get(shot, {}).get("frames")),
            "shot_frames_done": (len([f for f in png if os.path.basename(f).startswith(str(shot) + "_")])
                                 if shot else 0),
            "shot_frames_total": shots.get(shot, {}).get("frames"),
            "sample": sample,
            "stage": stage,
            "frame_age_s": frame_age,
            "frame_expected_s": expect,
            "since_progress_s": since_progress,
            "renderer_pid": (renderer["pid"] if renderer else None),
            "shot_from_process": shot_proc,
            "shot_from_progress": shot_prog,
            "shot_agrees": shot_agrees,
            "stage_source": ("blender render_stats" if prog_live else
                             ("process (no stage yet)" if renderer else "none")),
        },
        # ---- time
        "time": {
            "elapsed_s": round(elapsed_s, 0) if elapsed_s else None,
            "elapsed_ist": ist(tl["first"]) if tl["first"] else None,
            "active_s": round(active_s, 0) if active_s is not None else None,
            "stalled_s": round(stalled_s, 0) if stalled_s is not None else None,
            "avg_frame_s": round(avg_frame_s, 0) if avg_frame_s else None,
            "avg_shot_s": round(avg_shot_s, 0) if avg_shot_s else None,
            "measured_eta_h": round(measured_eta_h, 1) if measured_eta_h else None,
            "eta_hours": hours,
            "completion_utc": e.get("completion") or {},
            "completion_ist": ({k: ist(time.mktime(time.strptime(v + " UTC", "%Y-%m-%d %H:%M UTC"))
                                       - time.timezone) for k, v in (e.get("completion") or {}).items()}),
            "chunks_left": chunks_left,
            "pauses": tl.get("pauses", []),
            "pause_count": tl.get("stall_count", len(tl.get("pauses", []))),
            "paused_s": round(tl.get("paused_s", 0.0)),
            "stall_total_s": round(tl.get("stall_total_s", 0.0)),
            "longest_stall_s": round(tl.get("longest_stall_s", 0.0)),
            "frames_lost": tl.get("frames_lost", 0),
        },
        # ---- shot by shot
        "shots": rows,
        # ---- live activity / health
        "live": {
            "data_age_s": 0,
            "latest_frame": os.path.basename(newest_png) if newest_png else None,
            "latest_frame_age_s": round(now - png_mtime, 1) if newest_png else None,
            "latest_part": os.path.basename(newest_part["path"]) if newest_part else None,
            "latest_part_age_s": round(now - newest_part["mtime"], 1) if newest_part else None,
            "part_count": len(part),
            "last_progress": iso(last_progress) if last_progress else None,
            "since_progress_s": since_progress,
            "renderer_pids": [p["pid"] for p in procs],
            "watchdog_pids": watchdogs,
            "renderer_ok": bool(procs),
            "cpu_delta_s": cpu_delta_s,
            "machine_idle": bool(cpu_delta_s is not None and cpu_delta_s < 5.0),
            "watchdog_ok": bool(watchdogs),
            "cpu_pct": cpu_pct,
            "rss_mb": round(sum(p["rss_mb"] for p in procs), 1),
            "threads": sum(p["threads"] for p in procs),
            "renderer_elapsed_s": (procs[0]["elapsed_s"] if procs else None),
            "new_frames_this_sample": new_recs,
        },
        # ---- compatibility keys used by the CLI and older readers
        "reason": reason, "shot": shot, "frame": frame_i, "frame_of": frame_of,
        "stage": stage, "sample": sample, "frame_age_s": frame_age,
        "frame_expected_s": expect, "since_progress_s": since_progress,
        "frames_done": frames_done, "frames_total": total,
        "frames_this_shot": (len([f for f in png
                                  if os.path.basename(f).startswith(str(shot) + "_")])
                             if shot else 0),
        "shots_done": len(done_shots), "shots_total": len(meta) or 25,
        "shots_complete": done_shots,
        "latest_frame": os.path.basename(newest_png) if newest_png else None,
        "latest_frame_age_s": round(now - png_mtime, 1) if newest_png else None,
        "latest_part": os.path.basename(newest_part["path"]) if newest_part else None,
        "latest_part_age_s": round(now - newest_part["mtime"], 1) if newest_part else None,
        "part_count": len(part), "cpu_pct": cpu_pct,
        "rss_mb": round(sum(p["rss_mb"] for p in procs), 1),
        "threads": sum(p["threads"] for p in procs), "pids": [p["pid"] for p in procs],
        "renderer_elapsed_s": (procs[0]["elapsed_s"] if procs else None),
        "eta": e, "events": log_events(),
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
        # Two clocks, on purpose.  REALTIME is the wall clock; MONOTONIC stops while the
        # machine itself is suspended.  Comparing their deltas across an idle window says
        # whether a hole was a platform suspension (monotonic frozen) or vCPU starvation
        # (monotonic ran, the renderer got no time) -- the distinction decides whether a
        # stalled-looking frame is a lost cause or is still making progress (§163).
        write_json_atomic(HEARTBEAT_FILE, {"ts": time.time(), "heartbeat": snap["heartbeat"],
                                           "status": snap["status"],
                                           "mono": time.monotonic(),
                                           "renderer_cpu_s": (snap.get("live") or {}).get("cpu_s")})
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
