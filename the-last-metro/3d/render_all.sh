#!/bin/bash
cd /home/user/the-last-metro/3d
for shot in s1 s2 s3 s4 s5 s6; do
  echo "=== START $shot $(date +%H:%M:%S) ==="
  python3 film.py -- $shot 2>&1 | grep -v -i deprecat | grep -E "FRAME|SHOT DONE|Traceback|Error:"
  echo "=== END $shot $(date +%H:%M:%S) ==="
done
echo "ALL RENDERS COMPLETE"
