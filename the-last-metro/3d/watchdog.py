"""Kill a frame that has stopped making progress -- not a frame that is merely slow.

`render_final.sh` can tell whether a *shot* finished, but not whether the frame in flight is
working or wedged: Cycles writes nothing until the PNG lands, and `ps` shows 100 % CPU either
way.  s01 frame 0020 spun on both cores for two hours fifty-six minutes that way (§158).

`film4.py` writes every change of Blender's own render stage ("Updating Objects",
"Synchronizing object | plinth", "Sample 12/16") to a small JSON file through a
`render_stats` handler.  A working frame changes stage constantly -- many times a second in
path tracing.  A wedged one stops changing stage entirely.  So the test here is not "how long
has this frame taken" (slow frames are allowed, and at 1080p/16 spp a crowd frame legitimately
takes 7-9 minutes) but "how long since anything at all changed".

  python3 3d/watchdog.py --progress /tmp/frames_final/progress.json --pid 4951
  python3 3d/watchdog.py --progress ... --pid ... --stall-min 30 --grace-min 45

Exit codes: 0 = the watched process finished on its own, 3 = killed for stalling,
4 = the progress file never appeared.
"""
import json
import os
import signal
import sys
import time

# Flags may come either bare (`--progress=x`, how render_final.sh calls it) or after a
# literal `--` (how the other 3d tools are invoked).  Accepting only the latter meant the
# watchdog silently watched pid 0 with default thresholds -- i.e. guarded nothing.
ARGS = sys.argv[1:]
if "--" in ARGS:
    ARGS = ARGS[ARGS.index("--") + 1:]


def arg(name, default=None):
    """Accept both `--name=value` and `--name value` (render_final.sh uses the latter)."""
    flag = "--" + name
    for i, a in enumerate(ARGS):
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
        if a == flag and i + 1 < len(ARGS):
            return ARGS[i + 1]
    return default


PROGRESS = arg("progress", "/tmp/frames_final/progress.json")
PID = int(arg("pid", "0"))
STALL_MIN = float(arg("stall-min", "30"))     # no stage change for this long = wedged
MIN_WINDOW = float(arg("min-window", "300"))   # ...but only judge CPU over at least this long
GRACE_MIN = float(arg("grace-min", "45"))     # never fire before the frame is this old
POLL = float(arg("poll", "15"))
LOG = arg("log", "")


def say(msg):
    line = "WATCHDOG %s %s" % (time.strftime("%H:%M:%S", time.gmtime()), msg)
    print(line, flush=True)
    if LOG:
        try:
            with open(LOG, "a") as fh:
                fh.write(line + "\n")
        except Exception:
            pass


def proc_cpu(pid):
    """CPU seconds this pid has burned so far, or None."""
    try:
        with open("/proc/%d/stat" % pid) as fh:
            stat = fh.read()
        f = stat[stat.rindex(")") + 2:].split()
        return (int(f[11]) + int(f[12])) / float(os.sysconf("SC_CLK_TCK"))
    except Exception:
        return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def main():
    if PID <= 0:
        say("no valid --pid: refusing to watch pid %d (this guard would protect nothing)" % PID)
        return 5
    if not alive(PID):
        say("pid %d already gone" % PID)
        return 0
    say("watching pid %d, progress %s, stall>%gmin after %gmin"
        % (PID, PROGRESS, STALL_MIN, GRACE_MIN))
    seen_missing = 0
    last_stage, last_ts = None, None
    stage_cpu = None          # CPU seconds burned when the stage last changed
    stage_seen = None         # when *this watchdog* first saw that stage
    defer_until = 0.0         # after a "paused, not wedged" verdict, wait a whole window
    while alive(PID):
        time.sleep(POLL)
        try:
            with open(PROGRESS) as fh:
                st = json.load(fh)
        except FileNotFoundError:
            seen_missing += 1
            if seen_missing * POLL > 900:
                say("no progress file after 15 min -- the scene is still building or the "
                    "render never started; not touching it")
                seen_missing = 0
            continue
        except Exception:
            continue
        stage = str(st.get("stage"))
        ts = float(st.get("ts") or 0.0)
        cpu_now = proc_cpu(PID)
        if stage != last_stage or ts != last_ts:
            if stage != last_stage:
                say("shot %s frame %s/%s: %s"
                    % (st.get("shot"), st.get("frame"), st.get("of"), stage))
                stage_cpu = cpu_now
                stage_seen = time.time()
            last_stage, last_ts = stage, ts
        frozen = time.time() - ts
        started = float(st.get("started") or ts or 0.0)
        age = time.time() - started
        window = time.time() - (stage_seen or time.time())
        if frozen > STALL_MIN * 60 and age > GRACE_MIN * 60 and time.time() > defer_until \
                and window >= MIN_WINDOW and stage != "frame done":
            burned = None
            if cpu_now is not None and stage_cpu is not None:
                burned = cpu_now - stage_cpu
            # "cold" means the process averaged less than 2 % of one core across the whole
            # window we have been watching it.  A paused host scores 0; a wedged renderer
            # scores over 100.  The window floor matters: measuring over two seconds would
            # call any renderer cold.
            cold = (burned is not None and (burned / max(window, 1.0)) < 0.02)
            if cold:
                # Measured on this sandbox: a frame froze at 18:49 and the machine was paused
                # until the session resumed at 23:56 -- 307 min with zero CPU.  Killing that
                # frame threw away five hours of rendering to punish a paused host.  A wedged
                # renderer burns both cores; a paused machine burns none.
                say("FROZEN BUT COLD: shot %s frame %s/%s, stage %r unchanged for %.1f min, "
                    "but only %.1fs of CPU burned in that window -- the machine is paused, "
                    "not the renderer wedged. Not killing; re-checking in %g min."
                    % (st.get("shot"), st.get("frame"), st.get("of"), stage,
                       frozen / 60.0, burned or 0.0, STALL_MIN))
                try:
                    with open(PROGRESS.replace("progress.json", "paused.json"), "w") as fh:
                        json.dump({"paused": True, "when": time.time(), "frozen_s": frozen,
                                   "cpu_burned_s": burned, "state": st}, fh)
                except Exception:
                    pass
                defer_until = time.time() + max(STALL_MIN * 60, 600.0)
                stage_cpu = cpu_now
                continue
            say("STALL: shot %s frame %s/%s stuck in %r for %.1f min (frame age %.1f min, "
                "%.0fs CPU burned in that window) -- killing the renderer"
                % (st.get("shot"), st.get("frame"), st.get("of"), stage,
                   frozen / 60.0, age / 60.0, burned or -1.0))
            try:
                os.kill(PID, signal.SIGKILL)
            except Exception as exc:
                say("kill failed: %s" % exc)
            try:
                with open(PROGRESS.replace("progress.json", "stall.json"), "w") as fh:
                    json.dump({"stalled": True, "when": time.time(), "state": st}, fh)
            except Exception:
                pass
            return 3
    say("watched process exited")
    return 0


if __name__ == "__main__":
    sys.exit(main())
