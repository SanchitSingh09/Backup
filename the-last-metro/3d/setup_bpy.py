#!/usr/bin/env python3
"""
Rebuild the headless Blender environment for THE LAST METRO.

This sandbox only persists the workspace, not site-packages or /tmp, so `bpy`
and its stub shared libraries disappear between sessions.  This script rebuilds
both from scratch in a couple of minutes:

  1. `pip install bpy==5.0.1 pillow` if bpy is missing;
  2. create `3d/stublibs/` and iteratively satisfy the dynamic loader:
       - "cannot open shared object file: libX.so.N"  -> add an empty stub with
         that soname (unless the real library exists in /usr/lib);
       - "undefined symbol: sym"                      -> add a no-op `sym` to
         every stub so lazy binding resolves;
     until `import bpy` succeeds.

Run it, then export the two variables it prints:

    python3 3d/setup_bpy.py
    export LD_LIBRARY_PATH=/home/user/Backup/the-last-metro/3d/stublibs

Note: OpenImageDenoise is stubbed, so `use_denoising` does nothing — either
raise samples or clean previews in post (see preview_*.py).
"""
import os, re, subprocess, sys, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
STUB = os.path.join(HERE, "stublibs")
BPY = "5.0.1"
REAL_DIRS = ("/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu",
             "/usr/local/lib")


def have_bpy(env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run([sys.executable, "-c", "import bpy;print(bpy.app.version_string)"],
                       capture_output=True, text=True, env=e)
    return (p.stdout + p.stderr).strip().splitlines()[-1]


def install_bpy():
    print("[setup] installing bpy %s (about 1.2 GB, a couple of minutes)" % BPY)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                    "--break-system-packages", "bpy==" + BPY, "pillow"], check=False)


def real_lib(name):
    return any(os.path.exists(os.path.join(d, name)) for d in REAL_DIRS)


def build_stub(name, symbols):
    os.makedirs(STUB, exist_ok=True)
    src = os.path.join(STUB, "_src_" + name.replace(".", "_") + ".c")
    with open(src, "w") as f:
        f.write("#include <stdint.h>\n")
        for s in sorted(symbols):
            f.write("int64_t %s(void){return 0;}\n" % s)
    out = os.path.join(STUB, name)
    subprocess.run(["gcc", "-shared", "-fPIC", "-Wl,-soname," + name,
                    "-o", out, src], check=True)
    return out


def defined_symbols(path):
    p = subprocess.run(["nm", "-D", "--defined-only", path],
                       capture_output=True, text=True)
    return set(re.findall(r"^\S+ \S (\w+)$", p.stdout, re.M))


def main():
    last = have_bpy()
    if last.startswith("ImportError") or "No module named" in last:
        install_bpy()
    os.makedirs(STUB, exist_ok=True)
    syms = {}
    for f in os.listdir(STUB):
        p = os.path.join(STUB, f)
        if os.path.isfile(p) and ".so" in f:
            syms[f] = defined_symbols(p) or {"__lmm_stub"}
    env = {"LD_LIBRARY_PATH": STUB}
    for i in range(120):
        last = have_bpy(env)
        if not last.startswith(("ImportError", "ModuleNotFoundError", "Traceback")):
            print("[setup] OK bpy", last)
            break
        m = re.search(r"([\w.\-+]+\.so[\w.\-]*): cannot open shared object file", last)
        if m:
            lib = m.group(1)
            if real_lib(lib):
                print("[setup] %s exists in the system but was not found — "
                      "add its directory to LD_LIBRARY_PATH" % lib)
                break
            print("[setup] stub", lib)
            syms[lib] = syms.get(lib, set()) | {"__lmm_stub"}
            build_stub(lib, syms[lib])
            continue
        m = re.search(r"undefined symbol: (\w+)", last)
        if m:
            sym = m.group(1)
            print("[setup] symbol", sym)
            for lib in list(syms):
                syms[lib].add(sym)
            for lib in syms:
                build_stub(lib, syms[lib])
            continue
        print("[setup] stopped:", last[:200])
        break
    print("[setup] export LD_LIBRARY_PATH=%s" % STUB)


if __name__ == "__main__":
    main()
