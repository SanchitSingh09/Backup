#!/usr/bin/env bash
# THE LAST METRO — take 3 render driver (real creature in every creature shot).
#
#   bash render_film3.sh            # all six shots at the current settings
#   SHOTS="s3 s6" bash render_film3.sh
set -u
cd "$(dirname "$0")"
STUB="${LMM_STUB_DIR:-/tmp/lmm-stublibs}"
export LD_LIBRARY_PATH="$STUB:${LD_LIBRARY_PATH:-}"
export LD_PRELOAD="$STUB/stuball.so"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"

SHOTS="${SHOTS:-s1 s2 s3 s4 s5 s6}"
for s in $SHOTS; do
  echo "=== $s start $(date +%H:%M:%S)"
  python3 film3.py -- "$s" 2>&1 | grep -E "FRAME|SHOT DONE|Traceback|Error"
  echo "=== $s end $(date +%H:%M:%S)"
done
echo "ALL SHOTS DONE"
