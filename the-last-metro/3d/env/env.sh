#!/usr/bin/env bash
# Print (or eval) the environment needed to run the Blender/`bpy` pipeline here.
#   eval "$(bash 3d/env/env.sh)"
STUB="${LMM_STUB_DIR:-/tmp/lmm-stublibs}"
echo "export LD_LIBRARY_PATH=\"$STUB:\${LD_LIBRARY_PATH:-}\""
echo "export LD_PRELOAD=\"$STUB/stuball.so\""
echo "export OMP_NUM_THREADS=\${OMP_NUM_THREADS:-2}"
