#!/bin/bash
cd /home/user/the-last-metro/3d
python3 film2.py 2>&1 | grep -v -i deprecat | grep -E "FRAME|TAKE DONE|Traceback|Error"
echo "TAKE2 COMPLETE"
