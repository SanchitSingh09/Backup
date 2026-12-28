#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# THE LAST METRO — render environment bootstrap
#
# This sandbox has no Blender binary and no X/GL system libraries, and apt is
# unreachable (only pypi/github are proxied). The pipeline therefore uses the
# pip `bpy` module plus *stub* X11/GL shared objects. Blender only touches those
# libraries for window-manager / GPU-viewport code paths, which headless Cycles
# CPU rendering never enters, so empty stubs are enough to satisfy the dynamic
# loader.
#
#   bash 3d/env/setup_env.sh      # idempotent, ~2 min first run
#   eval "$(bash 3d/env/env.sh)"  # prints the env vars to export
# ---------------------------------------------------------------------------
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STUB="${LMM_STUB_DIR:-/tmp/lmm-stublibs}"
PY="${PYTHON:-python3}"

# 1) python deps -----------------------------------------------------------
if ! "$PY" -c "import bpy" >/dev/null 2>&1 || ! "$PY" -c "import imageio_ffmpeg" >/dev/null 2>&1; then
  echo "[env] installing bpy / numpy / pillow / imageio-ffmpeg from pypi"
  "$PY" -m pip install --break-system-packages --no-cache-dir \
      bpy==5.0.1 numpy pillow imageio-ffmpeg >/dev/null
fi

# 2) stub libraries --------------------------------------------------------
mkdir -p "$STUB"
cp -f "$HERE"/stub_sources/*.c "$STUB"/ 2>/dev/null || true

# empty stand-ins for the SOVERSIONs Blender hard-links against
for so in libXrender.so.1 libXfixes.so.3 libXi.so.6 libxkbcommon.so.0 \
          libSM.so.6 libICE.so.6 libGL.so.1; do
  if [ ! -f "$STUB/$so" ]; then
    printf 'int __lmm_stub(void){return 0;}\n' > "$STUB/empty.c"
    gcc -shared -fPIC -Wl,-soname,"$so" -o "$STUB/$so" "$STUB/empty.c"
  fi
done

# catch-all library with every symbol libusd_ms / GHOST import lazily needs
gcc -shared -fPIC -Wl,-soname,stuball.so -o "$STUB/stuball.so" "$STUB/stuball.c"

# 3) sanity ---------------------------------------------------------------
LD_LIBRARY_PATH="$STUB" LD_PRELOAD="$STUB/stuball.so" "$PY" -c \
  "import bpy;print('[env] bpy', bpy.app.version_string, 'OK')"
