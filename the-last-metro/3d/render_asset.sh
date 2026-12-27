#!/bin/bash
cd /home/user/the-last-metro/3d
echo "=== TURNTABLE ==="
for i in 0 16 32 48; do python3 build_asset.py -- turntable $i 16 2>&1 | grep -E "^TT|Traceback" ; done
echo "=== STALK ==="
for i in 0 16 32; do python3 build_asset.py -- stalk $i 16 2>&1 | grep -E "^stalk|Traceback"; done
echo "=== WALK ==="
for i in 0 16 32; do python3 build_asset.py -- walk $i 16 2>&1 | grep -E "^walk|Traceback"; done
echo "=== LUNGE ==="
for i in 0 16 32; do python3 build_asset.py -- lunge $i 16 2>&1 | grep -E "^lunge|Traceback"; done
echo "=== SAVE ASSET ==="
python3 build_asset.py -- still 0 1 2>&1 | grep -E "SAVED|^still"
echo "ASSET RENDERS COMPLETE"
