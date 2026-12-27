#!/usr/bin/env bash
# take-4 motion pass: 20 frames per shot at 560x315 / 4 spp
set -u
cd "$(dirname "$0")"
export LD_LIBRARY_PATH=/tmp/stublibs LD_PRELOAD=/tmp/stublibs/stuball.so OMP_NUM_THREADS=2
export LMM_RES=560x315 LMM_SAMPLES=4 LMM_SHOT_SCALE=0.5 LMM_FRAMES_PER_SHOT=20
for s in s01 s02 s03 s04 s05 s06 s07 s08 s09 s10 s11 s12 \
         s13 s14 s15 s16 s17 s18 s19 s20 s21 s22 s23 s24; do
  echo "=== $s $(date +%H:%M:%S)"
  python3 film4.py -- "$s" 2>&1 | grep -E "SHOT DONE|Traceback|Error:" | tail -2
done
echo "MOTION PASS DONE $(date +%H:%M:%S)"
