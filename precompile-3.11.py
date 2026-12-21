import os, shutil, subprocess, sys, tarfile, time
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
ROOT = PROJ + "/work/claude311/phoneroot"
STAGE = PROJ + "/work/claude39/stage"
TOOLS = PROJ + "/work/claude39/tools"
sys.path.insert(0, PROJ)
# reuse extract from sim test by importing would run it; duplicate minimal
def extract(tarpath, dest):
    with tarfile.open(tarpath, "r:gz") as tar:
        for m in tar:
            name = m.name
            while name.startswith("./"): name = name[2:]
            if not name or name == "." or ".." in name: continue
            out = os.path.join(dest, name)
            if m.isdir():
                if os.path.islink(out) or os.path.isfile(out): os.remove(out)
                os.makedirs(out, exist_ok=True)
            elif m.issym():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out): os.remove(out)
                elif os.path.isdir(out): shutil.rmtree(out)
                os.symlink(m.linkname, out)
            elif m.islnk():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out): os.remove(out)
                elif os.path.isdir(out): shutil.rmtree(out)
                shutil.copyfile(os.path.join(dest, m.linkname.lstrip("./")), out)
                os.chmod(out, m.mode or 0o644)
            elif m.isfile():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out): os.remove(out)
                src = tar.extractfile(m)
                with open(out, "wb") as fh: shutil.copyfileobj(src, fh, 65536)
                os.chmod(out, m.mode or 0o644)
    print("extracted", tarpath, flush=True)

if os.path.exists(ROOT): shutil.rmtree(ROOT)
os.makedirs(ROOT + "/root/work"); os.makedirs(ROOT + "/tmp")
os.makedirs(PROJ + "/work/claude311/proot-tmp", exist_ok=True)
extract(PROJ + "/app/assets/rootfs.tar.gz", ROOT)
extract(PROJ + "/app/assets/claude-fcc.tar.gz", ROOT)

env = {"HOME": "/root", "PATH": "/usr/bin:/bin",
       "LD_LIBRARY_PATH": TOOLS + "/proot-libs",
       "PROOT_TMP_DIR": PROJ + "/work/claude311/proot-tmp"}
cmd = [TOOLS + "/proot", "-q", TOOLS + "/qemu-aarch64-static", "-0",
       "-r", ROOT, "-b", "/dev", "-b", "/dev/pts", "-b", "/proc",
       "-b", "/sys", "-w", "/root", "/usr/bin/env", "-i",
       "HOME=/root", "PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8",
       "LD_LIBRARY_PATH=/usr/lib:/opt/fcc/site-packages/pydantic_core.libs:/opt/fcc/site-packages/cryptography.libs:/opt/fcc/site-packages/tiktoken.libs:/opt/fcc/site-packages/jiter.libs:/opt/fcc/site-packages/rpds_py.libs:/opt/fcc/site-packages/watchfiles.libs:/opt/fcc/site-packages/fastar.libs:/opt/fcc/site-packages/rignore.libs",
       "/opt/python3.14/bin/python3.14", "-m", "compileall", "-q",
       "--invalidation-mode", "unchecked-hash", "-j", "4",
       "/opt/fcc/src", "/opt/fcc/site-packages", "/opt/python3.14/lib"]
t0 = time.time()
p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=1800)
print("compileall rc", p.returncode, "seconds", round(time.time() - t0), flush=True)
print((p.stdout + p.stderr)[-2000:], flush=True)

# copy __pycache__ trees back into stage (only bundle-owned paths)
copied = 0; total = 0
for base in ["opt/fcc", "opt/python3.14/lib"]:
    for root, dirs, files in os.walk(os.path.join(ROOT, base)):
        if os.path.basename(root) != "__pycache__":
            continue
        rel = os.path.relpath(root, ROOT)
        dst = os.path.join(STAGE, rel)
        os.makedirs(dst, exist_ok=True)
        for f in files:
            if f.endswith(".pyc"):
                shutil.copy2(os.path.join(root, f), os.path.join(dst, f))
                copied += 1
                total += os.path.getsize(os.path.join(root, f))
print("pyc copied to stage", copied, "bytes", total, flush=True)
assert copied > 500, copied
print("PRECOMPILE-OK", flush=True)
