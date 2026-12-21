import os, shutil, signal, subprocess, sys, tarfile, time, urllib.request
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
ROOT = PROJ + "/work/claude310/phoneroot"
TOOLS = PROJ + "/work/claude39/tools"
fails = []
def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""), flush=True)
    if not cond:
        fails.append(name)

def extract(tarpath, dest, hardlink_mode):
    # Replica of MainActivity.extractTarGz. hardlink_mode="old": Os.link
    # fails on Android -> fallback Os.symlink(link) with the raw tar link
    # name (relative-wrong = broken). "new": copy target contents.
    n = 0
    with tarfile.open(tarpath, "r:gz") as tar:
        for m in tar:
            name = m.name
            while name.startswith("./"):
                name = name[2:]
            if not name or name == "." or ".." in name:
                continue
            out = os.path.join(dest, name)
            n += 1
            if m.isdir():
                if os.path.islink(out) or os.path.isfile(out):
                    os.remove(out)
                os.makedirs(out, exist_ok=True)
            elif m.issym():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out):
                    os.remove(out)
                elif os.path.isdir(out):
                    shutil.rmtree(out)
                os.symlink(m.linkname, out)
            elif m.islnk():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out):
                    os.remove(out)
                elif os.path.isdir(out):
                    shutil.rmtree(out)
                if hardlink_mode == "old":
                    os.symlink(m.linkname, out)  # Java 3.9 fallback
                else:
                    target = os.path.join(dest, m.linkname.lstrip("./"))
                    shutil.copyfile(target, out)
                    os.chmod(out, m.mode or 0o644)
            elif m.isfile():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out):
                    os.remove(out)
                src = tar.extractfile(m)
                with open(out, "wb") as fh:
                    shutil.copyfileobj(src, fh, 65536)
                os.chmod(out, m.mode or 0o644)
    print("extracted", tarpath, n, "entries mode", hardlink_mode, flush=True)

def guest_env(port=None):
    env = {"HOME": "/root", "USER": "root", "LOGNAME": "root",
           "SHELL": "/bin/sh", "TERM": "xterm-256color", "LANG": "C.UTF-8",
           "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "TMPDIR": "/tmp",
           # host proot needs libtalloc; guest /usr/bin/env -u removes it
           "LD_LIBRARY_PATH": TOOLS + "/proot-libs",
           "PROOT_TMP_DIR": PROJ + "/work/claude310/proot-tmp"}
    if port:
        env["PORT"] = str(port)
    return env

def guest_cmd(args, port=None):
    # host proot is older than phone proot: no --kill-on-exit /
    # --link2symlink here (phone proot keeps both). Same shape as the
    # proven 3.9 testroot invocation.
    envargs = ["HOME=/root", "USER=root", "LOGNAME=root", "SHELL=/bin/sh",
               "TERM=xterm-256color", "LANG=C.UTF-8", "TMPDIR=/tmp",
               "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    if port:
        envargs.append("PORT=%d" % port)
    return [TOOLS + "/proot", "-q", TOOLS + "/qemu-aarch64-static",
            "-0", "-r", ROOT,
            "-b", "/dev", "-b", "/dev/pts", "-b", "/proc", "-b", "/sys",
            "-w", "/root/work", "/usr/bin/env", "-i"] + envargs + args

def http_code(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None

LIB = ROOT + "/opt/fcc/site-packages/pydantic_core.libs/libgcc_s-0bf60adc.so.1"

# Phase A: reproduce 3.9 phone state (old extractor logic)
if os.path.exists(ROOT):
    shutil.rmtree(ROOT)
os.makedirs(ROOT + "/root/work")
os.makedirs(PROJ + "/work/claude310/proot-tmp", exist_ok=True)
t0 = time.time()
extract(PROJ + "/app/assets/rootfs.tar.gz", ROOT, "old")
extract(PROJ + "/work/claude310/claude-fcc-3.9.tar.gz", ROOT, "old")
print("phase A extract seconds", round(time.time() - t0), flush=True)
chk("REPRO 3.9 libgcc is broken symlink",
    os.path.islink(LIB) and not os.path.exists(LIB),
    os.readlink(LIB) if os.path.islink(LIB) else "not symlink")
os.makedirs(ROOT + "/root/work", exist_ok=True)
os.makedirs(ROOT + "/tmp", exist_ok=True)
p = subprocess.run(guest_cmd(["/bin/sh", "-c",
    "PYTHONPATH=/opt/fcc/site-packages /opt/python3.14/bin/python3.14 -c \"import pydantic_core; print(pydantic_core.__version__)\""]),
    env=guest_env(), capture_output=True, text=True, timeout=180)
print("old import rc", p.returncode, (p.stdout + p.stderr)[-500:], flush=True)
chk("REPRO 3.9 import pydantic_core fails libgcc",
    p.returncode != 0 and "libgcc_s-0bf60adc" in (p.stdout + p.stderr))

# Phase B: 3.10 update re-extracts new bundle over the same rootfs
t0 = time.time()
extract(PROJ + "/app/assets/claude-fcc.tar.gz", ROOT, "new")
print("phase B extract seconds", round(time.time() - t0), flush=True)
chk("3.10 libgcc regular file", os.path.isfile(LIB) and not os.path.islink(LIB)
    and os.path.getsize(LIB) == 529921, os.path.getsize(LIB) if os.path.exists(LIB) else "missing")
for rel in ["usr/lib/libgcc_s-0bf60adc.so.1", "usr/lib/libgcc_s-2d945d6c.so.1",
            "opt/fcc/site-packages/jiter.libs/libgcc_s-0bf60adc.so.1",
            "opt/fcc/site-packages/rpds_py.libs/libgcc_s-0bf60adc.so.1",
            "opt/fcc/site-packages/watchfiles.libs/libgcc_s-0bf60adc.so.1"]:
    fp = ROOT + "/" + rel
    chk("3.10 regular " + rel, os.path.isfile(fp) and not os.path.islink(fp)
        and os.path.getsize(fp) > 0)
marker = open(ROOT + "/etc/cyber-claude-version").read()
chk("3.10 marker", marker.startswith("3.10-1"), marker.strip())
p = subprocess.run(guest_cmd(["/bin/sh", "-c",
    "PYTHONPATH=/opt/fcc/site-packages /opt/python3.14/bin/python3.14 -c \"import pydantic_core; print(pydantic_core.__version__)\""]),
    env=guest_env(), capture_output=True, text=True, timeout=180)
print("new import rc", p.returncode, (p.stdout + p.stderr)[-300:], flush=True)
chk("3.10 import pydantic_core ok", p.returncode == 0)

# Phase C: FCC actually starts and serves (qemu aarch64, phone rootfs)
logf = open(PROJ + "/work/claude310/fcc-3.10-test.log", "w")
fcc = subprocess.Popen(guest_cmd(["/bin/sh", "-c", "exec fcc-server"], port=18082),
                       env=guest_env(18082), stdout=logf, stderr=subprocess.STDOUT,
                       start_new_session=True)
code = None
deadline = time.time() + 240
while time.time() < deadline:
    if fcc.poll() is not None:
        break
    code = http_code("http://127.0.0.1:18082/v1/models")
    if code and 200 <= code < 500:
        break
    time.sleep(2)
print("FCC /v1/models code", code, "poll", fcc.poll(), flush=True)
chk("FCC starts and serves /v1/models", code is not None and 200 <= code < 500, code)
admin = http_code("http://127.0.0.1:18082/admin")
print("FCC /admin code", admin, flush=True)
chk("FCC /admin serves", admin is not None and 200 <= admin < 500, admin)
try:
    os.killpg(os.getpgid(fcc.pid), signal.SIGTERM)
except Exception:
    pass
try:
    fcc.wait(timeout=15)
except Exception:
    try:
        os.killpg(os.getpgid(fcc.pid), signal.SIGKILL)
    except Exception:
        pass
logf.close()
print(open(PROJ + "/work/claude310/fcc-3.10-test.log").read()[-1500:], flush=True)

# Phase D: ttyd terminal (4099 on phone; 14099 here) starts and serves
logf = open(PROJ + "/work/claude310/ttyd-3.10-test.log", "w")
ttyd = subprocess.Popen(guest_cmd(["/usr/local/bin/ttyd", "-i", "127.0.0.1",
                                   "-p", "14099", "-W", "/usr/local/bin/claude-fcc"]),
                        env=guest_env(), stdout=logf, stderr=subprocess.STDOUT,
                        start_new_session=True)
code = None
deadline = time.time() + 120
while time.time() < deadline:
    if ttyd.poll() is not None:
        break
    code = http_code("http://127.0.0.1:14099/")
    if code and 200 <= code < 500:
        break
    time.sleep(2)
print("ttyd / code", code, "poll", ttyd.poll(), flush=True)
chk("ttyd terminal starts and serves", code is not None and 200 <= code < 500, code)
try:
    os.killpg(os.getpgid(ttyd.pid), signal.SIGTERM)
except Exception:
    pass
try:
    ttyd.wait(timeout=15)
except Exception:
    try:
        os.killpg(os.getpgid(ttyd.pid), signal.SIGKILL)
    except Exception:
        pass
logf.close()
print(open(PROJ + "/work/claude310/ttyd-3.10-test.log").read()[-1000:], flush=True)

print("RESULT", "ALL PASS" if not fails else "FAILURES %s" % fails, flush=True)
sys.exit(1 if fails else 0)
