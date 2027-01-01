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
    # median of the last three intervals, not the last one: a single stretched interval --
    # from a probe that has already stopped, or a GC pause -- kept the guard shut for as long
    # as the pass took to write a clean frame.  Three intervals is one bad sample out of three.
    times=$(ls -t "$TMP"/s*_*.png 2>/dev/null | head -4 | while read -r f; do stat -c %Y "$f"; done)
    set -- $times
    n=$#
    [ "$n" -lt 3 ] && return 0
    i1=$(( $1 - $2 )); i2=$(( $2 - $3 ))
    if [ "$n" -ge 4 ]; then
        i3=$(( $3 - $4 ))
        # median of three, shell arithmetic only
        a=$i1; b=$i2; c=$i3
        [ "$a" -gt "$b" ] && { t=$a; a=$b; b=$t; }
        [ "$b" -gt "$c" ] && { t=$b; b=$c; c=$t; }
        [ "$a" -gt "$b" ] && { t=$a; a=$b; b=$t; }
        echo "$a $b"
    else
        [ "$i1" -lt "$i2" ] && echo "$i1 $i2" || echo "$i2 $i1"
    fi
}

report() {
    set -- $(frame_gap)
    if [ $# -lt 2 ]; then
        echo "  pass: fewer than two frames on disk, nothing to measure"
        return 0
    fi
    gap=$2
    echo "  pass: median frame interval ${gap}s (baseline ${BASE}s, limit ${SLOW}s)"
    return 0
}

case "${1:-}" in
    --check) echo "probe guard"; report; exit 0 ;;
esac

echo "probe guard"
report
set -- $(frame_gap)
if [ $# -ge 2 ]; then
    gap=$2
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
        gap=$2
        if [ "$gap" -gt "$BASE" ] && [ "$gap" -gt 0 ]; then
            echo "  the pass slipped to ${gap}s a frame -- stopping the probe"
            kill $pid 2>/dev/null
            exit 2
        fi
    fi
done
wait $pid
echo "  probe finished; "; report
