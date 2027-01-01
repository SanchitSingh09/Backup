#!/bin/sh
# THE LAST METRO -- the full-length 1920x1080 render, built to survive being interrupted,
# crashed, stalled or reset, and to say out loud which of those just happened.
#
#   sh 3d/render_final.sh                     # 1920x1080, 16 samples, every shot
#   FINAL_RES=1280x720 FINAL_SAMPLES=16 sh 3d/render_final.sh
#   FINAL_FRAMES=2 sh 3d/render_final.sh      # smoke test: two frames per shot
#   FINAL_SHOTS="s24 s25" FINAL_FRAMES=2 FINAL_RES=640x360 sh 3d/render_final.sh
#
# Why it is shaped this way (§158):
#
#  * Each shot renders its PNGs to /tmp (2,904 frames at 1080p is 7 GB -- never the workspace),
#    is encoded to a small H.264 part in 3d/film_final/parts/, and only then are the PNGs
#    deleted.  A part is 1-3 MB and *is* a workspace file, so progress survives a reset.
#  * A shot is only encoded when its **frame count is complete**.  Before this, the rule was
#    "at least two frames", so a shot that died at frame 20 of 108 was encoded as a 20-frame
#    part and its PNGs deleted -- silent, permanent loss of 88 frames.
#  * Completeness is recorded in a sidecar (`parts/<shot>.json`): frames, res, samples.  A part
#    without a matching sidecar is re-rendered rather than trusted.
#  * The renderer runs in **bounded chunks** (`FINAL_CHUNK` frames, default 24) instead of one
#    process per shot.  Frames are file checkpoints, so a chunk boundary costs nothing but the
#    scene rebuild (~10 min per 3 h of frames) and no process ever runs long enough to inherit
#    whatever wedged s01 frame 0020 after 4 h 23 m.
#  * `watchdog.py` watches Blender's own render-stage string.  A frame that stops changing stage
#    for `FINAL_STALL_MIN` minutes (default 40) is wedged, not slow, and is killed; the chunk
#    ends, the shell logs the stage it died in, and rendering resumes at the next frame.  Slow
#    frames are never killed: they keep changing stage, and the grace period is far longer than
#    any real frame has ever taken (7.5 min at 1080p/16 for a crowd frame, measured).
#  * Shots are attempted in up to three rounds.  A shot that stalls or crashes is left
#    incomplete and picked up in the next round; every other shot still renders, and the pass
#    ends with a named list of what did not finish instead of silence.
#  * Logs go to 3d/film_final/render.log *unbuffered and unfiltered*.  Filtering the renderer
#    through `grep` block-buffered it, so the old log held nothing but the start line and a
#    2 h 56 m stall was invisible.
set -u

ROOT=/home/user/Backup/the-last-metro
PY=python3
RES=${FINAL_RES:-1920x1080}
SAMPLES=${FINAL_SAMPLES:-16}
FRAMES=${FINAL_FRAMES:-0}
SHOTLIST=${FINAL_SHOTS:-s01 s02 s03 s04 s05 s06 s07 s08 s09 s10 s11 s12 s13 s14 s15 s16 s17 s18 s19 s20 s21 s22 s23 s24 s25}
PARTS=${FINAL_PARTS:-$ROOT/3d/film_final/parts}
TMP=${FINAL_TMP:-/tmp/frames_final}
LOG=${FINAL_LOG:-$ROOT/3d/film_final/render.log}
STALL=${FINAL_STALL_MIN:-40}
CHUNK=${FINAL_CHUNK:-24}
GRACE=${FINAL_GRACE_MIN:-45}          # a frame is never killed before it is this old
ROUNDS=${FINAL_ROUNDS:-3}
export LD_LIBRARY_PATH="$ROOT/3d/stublibs"
export PYTHONUNBUFFERED=1

mkdir -p "$PARTS" "$TMP" "$(dirname "$LOG")"

say() { echo "=== $(date -u +%FT%TZ) $*" | tee -a "$LOG"; }

FF=$($PY -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())" 2>/dev/null) || {
    say "no ffmpeg: $PY -m pip install --break-system-packages imageio-ffmpeg"; exit 1; }

# A frame directory from a different resolution or sample count must never be mixed into this
# pass: `LMM_RESUME=1` decides by file name, not by content, so 640x360 frames would silently
# become part of a 1080p shot.
SPEC="$RES/${SAMPLES}spp"
if [ -f "$TMP/.spec" ] && [ "$(cat "$TMP/.spec")" != "$SPEC" ]; then
    old="$TMP.old-$(date -u +%Y%m%dT%H%M%SZ)"
    say "frame dir was $(cat "$TMP/.spec"), this pass is $SPEC -- moving it to $old"
    mv "$TMP" "$old" || exit 1
fi
mkdir -p "$TMP"
echo "$SPEC" > "$TMP/.spec"

nominal() {   # frames this shot has at this configuration
    LMM_RES="$RES" LMM_SAMPLES="$SAMPLES" LMM_FRAMES_PER_SHOT="$FRAMES" \
        $PY "$ROOT/3d/film4.py" -- "$1" --nominal 2>/dev/null
}

count() { ls "$TMP"/${1}_*.png 2>/dev/null | wc -l; }

drop_broken() {   # a frame killed mid-write can leave a PNG without its trailing IEND chunk;
                  # `LMM_RESUME=1` would then skip that frame forever and the encode would fail
    for f in "$TMP"/${1}_*.png; do
        [ -e "$f" ] || continue
        [ -s "$f" ] || { rm -f "$f"; say "$1 dropped an empty frame: $f"; continue; }
        tail -c 8 "$f" | grep -q IEND || { rm -f "$f"; say "$1 dropped a truncated frame: $f"; }
    done
}

complete() {  # a shot is done only with a part *and* a matching completeness sidecar
    [ -s "$PARTS/$1.mp4" ] && [ -f "$PARTS/$1.json" ] || return 1
    grep -q '"complete": true' "$PARTS/$1.json" 2>/dev/null || return 1
    want=$(nominal "$1")
    have=$(sed -n 's/.*"frames": \([0-9]*\).*/\1/p' "$PARTS/$1.json" 2>/dev/null)
    [ -n "$want" ] && [ "$have" = "$want" ]
}

chunk() {     # one bounded renderer process plus its watchdog; sets RC (0 ok, 2 stalled, 3 failed)
    s=$1
    rm -f "$TMP/stall.json"
    LMM_OUTDIR="$TMP" LMM_RES="$RES" LMM_SAMPLES="$SAMPLES" \
    LMM_FRAMES_PER_SHOT="$FRAMES" LMM_RESUME=1 LMM_PAX_MH=1 \
    LMM_MAX_RENDERED="$CHUNK" LMM_PROGRESS="$TMP/progress.json" \
        $PY "$ROOT/3d/film4.py" -- "$s" >> "$LOG" 2>&1 &
    rpid=$!
    $PY "$ROOT/3d/watchdog.py" --progress "$TMP/progress.json" --pid "$rpid" \
        --stall-min "$STALL" --grace-min "$GRACE" --log "$LOG" >> "$LOG" 2>&1 &
    wpid=$!
    wait "$rpid"; RC=$?
    kill "$wpid" 2>/dev/null
    wait "$wpid" 2>/dev/null
}

render_shot() {   # $1 = shot id; returns 0 complete, 2 stalled, 3 failed
    s=$1
    want=$(nominal "$s")
    [ -n "$want" ] || { say "$s: could not determine frame count"; return 3; }
    fails=0
    while : ; do
        have=$(count "$s")
        [ "$have" -ge "$want" ] && break
        drop_broken "$s"
        say "$s chunk  $have/$want frames  ($SPEC)"
        chunk "$s"
        after=$(count "$s")
        if [ -f "$TMP/stall.json" ]; then
            say "$s STALLED (killed by watchdog) at $after/$want, stage: $(grep -o '\"stage\": \"[^\"]*\"' "$TMP/stall.json" | tail -1)"
            rm -f "$TMP/stall.json"
            return 2
        fi
        if [ "$after" -le "$have" ]; then
            fails=$((fails + 1))
            say "$s chunk produced no frames (rc=$RC, consecutive failures $fails/2)"
            [ "$fails" -ge 2 ] && return 3
        else
            fails=0
            say "$s chunk done  $after/$want frames"
        fi
    done
    if "$FF" -y -loglevel error -framerate 24 -pattern_type glob \
            -i "$TMP/${s}_*.png" -c:v libx264 -preset medium -crf 16 \
            -pix_fmt yuv420p -movflags +faststart "$PARTS/$s.mp4"; then
        printf '{"shot": "%s", "frames": %d, "res": "%s", "samples": %s, "complete": true, "when": "%s"}\n' \
            "$s" "$want" "$RES" "$SAMPLES" "$(date -u +%FT%TZ)" > "$PARTS/$s.json"
        say "$s part ok  $want frames  $SPEC"
        rm -f "$TMP"/${s}_*.png
        return 0
    fi
    say "$s encode FAILED -- PNGs kept"
    return 3
}

say "render $RES ${SAMPLES}spp frames=${FRAMES:-nominal} chunk=$CHUNK rounds=$ROUNDS stall>${STALL}min"

round=1
while [ "$round" -le "$ROUNDS" ]; do
    pending=""
    for s in $SHOTLIST; do
        complete "$s" || pending="$pending $s"
    done
    [ -z "${pending# }" ] && break
    say "round $round -- incomplete:$pending"
    for s in $pending; do
        complete "$s" && continue
        render_shot "$s"
    done
    round=$((round + 1))
done

done_list=""; bad_list=""
for s in $SHOTLIST; do
    if complete "$s"; then done_list="$done_list $s"; else bad_list="$bad_list $s"; fi
done
say "render pass finished"
say "complete:${done_list:- none}"
if [ -n "$bad_list" ]; then
    say "INCOMPLETE:${bad_list}"
    say "these shots keep their PNGs in $TMP and resume with 'sh 3d/render_final.sh'"
    exit 4
fi
say "all shots complete -- build the film with: python3 3d/assemble_final.py"
