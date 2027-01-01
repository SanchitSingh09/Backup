#!/bin/sh
# Run a probe without hurting the film.
#
# The 1080p pass owns this machine's two cores.  A probe that takes both stretched a
# 9-minute crowd frame to 45 minutes (measured, §154), so probes get one core, low
# priority, and a guard: if the pass's most recent frame interval is already worse than
# FINAL_SLOW seconds, the probe refuses to start.  If the pass slows while the probe is
# running, the probe stops itself -- the film is the deliverable, the probe is a tool.
#
#   sh 3d/probe.sh -- --set=shots --shots=s04,s05
#   sh 3d/probe.sh --check                    # just report the pass's frame interval
#
# env: PROBE_SLOW (default 900 s, "the pass is already struggling"), PROBE_BASELINE
#      (default 480 s, the interval a probe is allowed to worsen -- a clean crowd frame
#      measures 440-540 s, so 600 was already too generous), FINAL_TMP.
set -u

ROOT=/home/user/Backup/the-last-metro
TMP=${FINAL_TMP:-/tmp/frames_final}
SLOW=${PROBE_SLOW:-900}
BASE=${PROBE_BASELINE:-480}
PY=python3

frame_gap() {
    # seconds between the two most recent frames of the shot in flight
    ls -t "$TMP"/s*_*.png 2>/dev/null | head -2 | while read -r f; do stat -c %Y "$f"; done
}

report() {
    set -- $(frame_gap)
    if [ $# -lt 2 ]; then
        echo "  pass: fewer than two frames on disk, nothing to measure"
        return 0
    fi
    gap=$(( $1 - $2 ))
    echo "  pass: last frame interval ${gap}s (baseline ${BASE}s, limit ${SLOW}s)"
    return 0
}

case "${1:-}" in
    --check) echo "probe guard"; report; exit 0 ;;
esac

echo "probe guard"
report
set -- $(frame_gap)
if [ $# -ge 2 ]; then
    gap=$(( $1 - $2 ))
    if [ "$gap" -gt "$SLOW" ]; then
        echo "  the pass is at ${gap}s a frame -- refusing to add load"
        exit 1
    fi
fi

# one core, low priority; the pass keeps both cores' worth of scheduling weight
nice -n 15 taskset -c 0 "$PY" "$ROOT/3d/set_sweep.py" "$@" &
pid=$!
start_gap=$(frame_gap | tr '\n' ' ')
while kill -0 $pid 2>/dev/null; do
    sleep 60
    set -- $(frame_gap)
    if [ $# -ge 2 ]; then
        gap=$(( $1 - $2 ))
        if [ "$gap" -gt "$BASE" ] && [ "$gap" -gt 0 ]; then
            echo "  the pass slipped to ${gap}s a frame -- stopping the probe"
            kill $pid 2>/dev/null
            exit 2
        fi
    fi
done
wait $pid
echo "  probe finished; "; report
