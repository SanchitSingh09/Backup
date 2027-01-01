#!/bin/sh
# THE LAST METRO -- the full-length 1920x1080 render, built to be interrupted.
#
#   sh 3d/render_final.sh                # 1920x1080, 16 samples, every shot
#   FINAL_RES=1280x720 FINAL_SAMPLES=16 sh 3d/render_final.sh
#   FINAL_FRAMES=2 sh 3d/render_final.sh # smoke test: two frames per shot
#   FINAL_SHOTS="s24 s25" FINAL_FRAMES=2 FINAL_RES=640x360 sh 3d/render_final.sh   # pipeline test
#
# Why it is shaped this way: on this machine a 1080p frame at 16 samples costs
# ~117 s of CPU (measured, s24), so the whole film is ~94 hours of rendering.
# That does not fit in one session, and this sandbox is reset now and then.  So
# each shot is rendered to /tmp (never into the workspace -- 2,904 PNGs at 1080p
# is 7 GB), immediately encoded to a small H.264 part in 3d/film_final/parts/,
# and its PNGs deleted.  Parts are ~1-3 MB each and *are* workspace files, so
# progress survives a reset; a restarted pass skips every shot that already has
# a part and re-renders only the shot that was in flight.
#
# `3d/assemble_final.py` turns the parts into the film; it needs all 25.
set -u

ROOT=/home/user/Backup/the-last-metro
PY=python3
RES=${FINAL_RES:-1920x1080}
SAMPLES=${FINAL_SAMPLES:-16}
FRAMES=${FINAL_FRAMES:-0}
SHOTLIST=${FINAL_SHOTS:-s01 s02 s03 s04 s05 s06 s07 s08 s09 s10 s11 s12 s13 s14 s15 s16 s17 s18 s19 s20 s21 s22 s23 s24 s25}
PARTS=${FINAL_PARTS:-$ROOT/3d/film_final/parts}
TMP=${FINAL_TMP:-/tmp/frames_final}
export LD_LIBRARY_PATH="$ROOT/3d/stublibs"

mkdir -p "$PARTS" "$TMP"
FF=$($PY -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())" 2>/dev/null) || {
    echo "=== no ffmpeg: $PY -m pip install --break-system-packages imageio-ffmpeg"; exit 1; }

echo "=== render $RES ${SAMPLES}spp frames=${FRAMES:-nominal} start $(date -u +%FT%TZ)"
for s in $SHOTLIST; do
    if [ -s "$PARTS/$s.mp4" ]; then
        echo "=== $s cached"
        continue
    fi
    echo "=== $s start $(date -u +%FT%TZ)"
    LMM_OUTDIR="$TMP" LMM_RES="$RES" LMM_SAMPLES="$SAMPLES" \
    LMM_FRAMES_PER_SHOT="$FRAMES" LMM_RESUME=1 LMM_PAX_MH=1 \
        $PY "$ROOT/3d/film4.py" -- "$s" 2>&1 \
        | grep -E "SHOT DONE|FRAME [0-9]+/|Traceback|Error:"
    n=$(ls "$TMP"/${s}_*.png 2>/dev/null | wc -l)
    if [ "$n" -lt 2 ]; then
        echo "=== $s FAILED (no frames)"
        continue
    fi
    if "$FF" -y -loglevel error -framerate 24 -pattern_type glob \
            -i "$TMP/${s}_*.png" -c:v libx264 -preset medium -crf 16 \
            -pix_fmt yuv420p -movflags +faststart "$PARTS/$s.mp4"; then
        echo "=== $s part ok $n frames $(date -u +%FT%TZ)"
        rm -f "$TMP"/${s}_*.png
    else
        echo "=== $s encode failed"
    fi
done
echo "=== render pass finished $(date -u +%FT%TZ)"
