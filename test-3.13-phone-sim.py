import hashlib, json, os, shutil, signal, subprocess, sys, tarfile, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
ROOT = PROJ + "/work/claude313/phoneroot"
W = PROJ + "/work/claude313"
TOOLS = PROJ + "/work/claude39/tools"
OLD_BUNDLE = PROJ + "/work/claude312/claude-fcc-3.11.tar.gz"
NEW_BUNDLE = PROJ + "/app/assets/claude-fcc.tar.gz"
BUNDLE_VERSION = "3.13-1"
fails = []
def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""), flush=True)
    if not cond: fails.append(name)

def extract(tarpath, dest):
    # Mirrors Java extractTarGz: overwrites, never deletes removed files.
    n = 0
    with tarfile.open(tarpath, "r:gz") as tar:
        for m in tar:
            name = m.name
            while name.startswith("./"): name = name[2:]
            if not name or name == "." or ".." in name: continue
            out = os.path.join(dest, name); n += 1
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
                target = os.path.join(dest, m.linkname.lstrip("./"))
                shutil.copyfile(target, out); os.chmod(out, m.mode or 0o644)
            elif m.isfile():
                os.makedirs(os.path.dirname(out), exist_ok=True)
                if os.path.islink(out) or os.path.isfile(out): os.remove(out)
                src = tar.extractfile(m)
                with open(out, "wb") as fh: shutil.copyfileobj(src, fh, 65536)
                os.chmod(out, m.mode or 0o644)
    print("extracted", tarpath, n, flush=True)

LC = ROOT + "/opt/fcc/src/free_claude_code/config/logging_config.py"
PYC = ROOT + "/opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc"
MARKER = ROOT + "/etc/cyber-claude-version"
SENTINEL = ROOT + "/etc/cyber-bundle-" + BUNDLE_VERSION + ".ok"

def sentinel_ok():
    try:
        if not os.path.exists(LC) or os.path.exists(PYC) or not os.path.exists(SENTINEL):
            return False
        s = open(LC).read()
        return "except Exception:" in s and "enqueue=False" in s
    except Exception:
        return False

def ensure_claude_installed():
    # Exact replica of the v3.13 Java ensureClaudeInstalled logic.
    logs = []
    old = "(none)"
    try:
        if os.path.exists(MARKER):
            m = open(MARKER).read().strip()
            if m: old = m.split()[0]
    except Exception:
        old = "(unreadable)"
    sok = sentinel_ok()
    if old == BUNDLE_VERSION and os.path.exists(ROOT + "/opt/claude-code/claude") \
            and os.path.exists(ROOT + "/usr/local/bin/fcc-server") and sok:
        logs.append("Claude Code + FCC already installed (bundle %s)." % BUNDLE_VERSION)
        for l in logs: print("APPLOG " + l, flush=True)
        return logs, False
    logs.append("Claude bundle upgrade: %s -> %s (sentinel %s), re-extracting..."
                % (old, BUNDLE_VERSION, "ok" if sok else "missing/stale"))
    if os.path.exists(MARKER): os.remove(MARKER)
    if os.path.exists(PYC): os.remove(PYC)
    extract(NEW_BUNDLE, ROOT)
    if os.path.exists(PYC): os.remove(PYC)
    assert sentinel_ok(), "sentinel failed after extraction"
    os.makedirs(os.path.dirname(MARKER), exist_ok=True)
    with open(MARKER, "w") as fh:
        fh.write(BUNDLE_VERSION + " claude=2.1.353 python=3.14.11 ttyd=1.7.7\n")
    logs.append("Claude Code + FCC extraction done (bundle %s -> %s)." % (old, BUNDLE_VERSION))
    for l in logs: print("APPLOG " + l, flush=True)
    return logs, True

def tail_file(path, max_lines=25):
    try:
        if not os.path.exists(path) or os.path.getsize(path) == 0: return ""
        data = open(path, "rb").read()[-65536:].decode("utf-8", "replace")
        lines = [l.strip() for l in data.split("\n") if l.strip()]
        return "\n".join(lines[-max_lines:])
    except Exception:
        return ""

def death_log_lines(stdout_path, server_log_path):
    # Replica of v3.13 supervisor death block: always print both tails.
    out = []
    stdout_tail = tail_file(stdout_path)
    fcc_tail = tail_file(server_log_path)
    if not stdout_tail:
        out.append("FCC log: (stdout empty)")
    else:
        for l in stdout_tail.split("\n"): out.append("FCC log: [stdout] " + l)
    if not fcc_tail:
        out.append("FCC log: (server.log empty)")
    else:
        for l in fcc_tail.split("\n"): out.append("FCC log: " + l)
    return out

def guest_env():
    return {"HOME": "/root", "PATH": "/usr/bin:/bin",
            "LD_LIBRARY_PATH": TOOLS + "/proot-libs",
            "PROOT_TMP_DIR": W + "/proot-tmp"}

def guest_cmd(args, port=None, shm_mode="blocked", extra_env=None):
    cmd = [TOOLS + "/proot", "-q", TOOLS + "/qemu-aarch64-static",
           "-0", "-r", ROOT, "-b", "/dev", "-b", "/dev/pts",
           "-b", "/proc", "-b", "/sys"]
    if shm_mode == "blocked":
        open("/tmp/shmfile313", "a").close()
        cmd += ["-b", "/tmp/shmfile313:/dev/shm"]
    elif shm_mode == "appbind":
        os.makedirs(W + "/shm", exist_ok=True)
        cmd += ["-b", W + "/shm:/dev/shm"]
    envargs = ["HOME=/root", "USER=root", "LOGNAME=root", "SHELL=/bin/sh",
               "TERM=xterm-256color", "LANG=C.UTF-8", "TMPDIR=/tmp",
               "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    if port: envargs.append("PORT=%s" % port)
    if extra_env: envargs += extra_env
    return cmd + ["-w", "/root/work", "/usr/bin/env", "-i"] + envargs + args

def http(url, data=None, headers=None, timeout=10):
    try:
        req = urllib.request.Request(url, data=data, headers=headers or {})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)

mock_seen = {}
class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"object": "list", "data": [
            {"id": "gpt-6.1-sol", "object": "model"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        mock_seen["path"] = self.path
        mock_seen["auth_present"] = bool(self.headers.get("Authorization"))
        try: mock_seen["json"] = json.loads(raw)
        except Exception: mock_seen["json"] = {}
        events = [
            {"type": "response.created", "response": {"id": "resp_mock", "object": "response", "model": "gpt-6.1-sol", "status": "in_progress", "output": []}},
            {"type": "response.output_item.added", "output_index": 0, "item": {"id": "msg_mock", "type": "message", "role": "assistant", "status": "in_progress", "content": []}},
            {"type": "response.content_part.added", "item_id": "msg_mock", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": "", "annotations": []}},
            {"type": "response.output_text.delta", "item_id": "msg_mock", "output_index": 0, "content_index": 0, "delta": "MOCK-JARVIS-OK"},
            {"type": "response.output_text.done", "item_id": "msg_mock", "output_index": 0, "content_index": 0, "text": "MOCK-JARVIS-OK"},
            {"type": "response.content_part.done", "item_id": "msg_mock", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": "MOCK-JARVIS-OK", "annotations": []}},
            {"type": "response.output_item.done", "output_index": 0, "item": {"id": "msg_mock", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "MOCK-JARVIS-OK", "annotations": []}]}},
            {"type": "response.completed", "response": {"id": "resp_mock", "object": "response", "model": "gpt-6.1-sol", "status": "completed",
                "output": [{"id": "msg_mock", "type": "message", "role": "assistant", "status": "completed",
                            "content": [{"type": "output_text", "text": "MOCK-JARVIS-OK", "annotations": []}]}],
                "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}}},
        ]
        body = "".join("data: " + json.dumps(e) + "\n\n" for e in events).encode()
        self.send_response(200); self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

mock = HTTPServer(("127.0.0.1", 18099), Mock)
threading.Thread(target=mock.serve_forever, daemon=True).start()
print("mock upstream on 18099", flush=True)

# ---- phone state: rootfs + OLD 3.11 bundle (pre-fix) ----
if os.path.exists(ROOT): shutil.rmtree(ROOT)
os.makedirs(ROOT + "/root/work"); os.makedirs(ROOT + "/tmp")
os.makedirs(W + "/proot-tmp", exist_ok=True)
t0 = time.time()
extract(PROJ + "/app/assets/rootfs.tar.gz", ROOT)
extract(OLD_BUNDLE, ROOT)
print("old phone state extract seconds", round(time.time() - t0), flush=True)
old_marker = open(MARKER).read().strip()
chk("old marker 3.11-1", old_marker.startswith("3.11-1"), old_marker)
old_lc = open(LC, "rb").read()
chk("old logging_config unpatched", b"except PermissionError" in old_lc)
old_pyc = open(PYC, "rb").read() if os.path.exists(PYC) else b""
chk("old stale pyc present", len(old_pyc) > 0, len(old_pyc))
chk("old sentinel absent", not os.path.exists(SENTINEL))

# ---- upgrade A: old marker -> re-extract, log old->new ----
logs, did = ensure_claude_installed()
chk("upgrade A re-extracted", did)
chk("upgrade A log old->new", any("3.11-1 -> 3.13-1" in l for l in logs), logs)
chk("marker now 3.13-1", open(MARKER).read().startswith("3.13-1"))
chk("sentinel ok after A", sentinel_ok())
chk("stale pyc deleted after A", not os.path.exists(PYC))

# ---- trap B: marker claims 3.13-1 but old code+pyc, no sentinel ----
# (interrupted extraction / stale-pyc phone state that broke 3.12)
with open(LC, "wb") as fh: fh.write(old_lc)
os.makedirs(os.path.dirname(PYC), exist_ok=True)
with open(PYC, "wb") as fh: fh.write(old_pyc)
if os.path.exists(SENTINEL): os.remove(SENTINEL)
chk("trap B marker still 3.13-1", open(MARKER).read().startswith("3.13-1"))
chk("trap B sentinel fails", not sentinel_ok())
logs, did = ensure_claude_installed()
chk("trap B re-extracted despite marker", did)
chk("trap B log sentinel missing/stale",
    any("sentinel missing/stale" in l for l in logs), logs)
chk("sentinel ok after B", sentinel_ok())
chk("stale pyc deleted after B", not os.path.exists(PYC))

# ---- steady state: no re-extract ----
logs, did = ensure_claude_installed()
chk("steady state already installed", not did and
    any("already installed (bundle 3.13-1)" in l for l in logs), logs)

idx = open(ROOT + "/usr/local/share/cyber/ttyd-index.html", encoding="utf-8").read()
chk("index Kurdish font", "@font-face" in idx and "Noto Naskh Arabic" in idx)

# auto-config replica (Java format), dummy keys, mock URL
pid = "custom_" + hashlib.md5(b"cyber-yusf-jarvis-v1").hexdigest()
providers = [{"provider_id": pid, "display_name": "Jarvis",
              "base_url": "http://127.0.0.1:18099/v1",
              "api_keys": ["dummy-sim-key-one", "dummy-sim-key-two"],
              "api_format": "openai_responses",
              "reasoning_format": "provider_default",
              "model_ids": ["gpt-6.1-sol", "gpt-6-astra", "gpt-6.3-astra"]}]
def q(v): return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
os.makedirs(ROOT + "/root/.fcc", exist_ok=True)
with open(ROOT + "/root/.fcc/.env", "w") as fh:
    fh.write("ANTHROPIC_AUTH_TOKEN=freecc\n")
    fh.write("FCC_CONFIG_SCHEMA=" + q("2") + "\n")
    fh.write("FCC_CUSTOM_PROVIDERS=" + q(json.dumps(providers)) + "\n")
    fh.write("MODEL=" + q(pid + "/gpt-6.1-sol") + "\n")
os.chmod(ROOT + "/root/.fcc/.env", 0o600)
with open(ROOT + "/root/.claude.json", "w") as fh:
    json.dump({"hasCompletedOnboarding": True, "theme": "dark",
               "projects": {"/root/work": {"hasTrustDialogAccepted": True,
               "hasCompletedProjectOnboarding": True}}}, fh)

# ---- death logging: force FCC to die (bad PORT), capture stdout file ----
stdout_cap = W + "/fcc-stdout.log"
server_log = ROOT + "/root/.fcc/logs/server.log"
if os.path.exists(server_log): os.remove(server_log)
with open(stdout_cap, "w") as logf:
    p = subprocess.Popen(guest_cmd(["/bin/sh", "-c", "exec fcc-server"],
                                   port="abc", shm_mode="blocked"),
                         env=guest_env(), stdout=logf,
                         stderr=subprocess.STDOUT, start_new_session=True)
    try:
        rc = p.wait(timeout=180)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(p.pid), signal.SIGKILL); rc = p.wait()
print("forced-death FCC rc", rc, flush=True)
chk("forced FCC died nonzero", rc not in (0, None), rc)
lines = death_log_lines(stdout_cap, server_log)
for l in lines: print("APPLOG " + l, flush=True)
chk("death prints FCC log stdout lines",
    any(l.startswith("FCC log: [stdout]") for l in lines), lines[:3])
chk("death prints server.log tail or empty marker",
    any(l == "FCC log: (server.log empty)" or
        (l.startswith("FCC log: ") and "[stdout]" not in l) for l in lines))
open(stdout_cap, "w").close()
lines2 = death_log_lines(stdout_cap, W + "/no-such-server.log")
chk("empty tails print empty markers",
    lines2 == ["FCC log: (stdout empty)", "FCC log: (server.log empty)"], lines2)

def start_fcc(shm_mode, port, logname):
    logf = open(W + "/" + logname, "w")
    t0 = time.time()
    fcc = subprocess.Popen(guest_cmd(["/bin/sh", "-c", "exec fcc-server"],
                                     port=port, shm_mode=shm_mode),
                           env=guest_env(), stdout=logf,
                           stderr=subprocess.STDOUT, start_new_session=True)
    code = None
    while time.time() - t0 < 300:
        if fcc.poll() is not None: break
        code, _ = http("http://127.0.0.1:%d/v1/models" % port, timeout=3)
        if code and 200 <= code < 500: break
        time.sleep(2)
    secs = round(time.time() - t0)
    print("FCC", shm_mode, "port", port, "/v1/models", code,
          "after", secs, "s poll", fcc.poll(), flush=True)
    return fcc, code, secs, logf

def stop(proc):
    try: os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception: pass
    time.sleep(3)
    try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception: pass

# ---- main: blocked /dev/shm (phone), upgraded bundle ----
fcc, code, secs, logf = start_fcc("blocked", 18088, "fcc-blocked.log")
chk("FCC starts with /dev/shm blocked after upgrade", code == 200, code)
chk("FCC alive after ready", fcc.poll() is None, fcc.poll())
admin, _ = http("http://127.0.0.1:18088/admin")
chk("FCC /admin 200 (blocked shm)", admin == 200, admin)
code2, body2 = http("http://127.0.0.1:18088/v1/models")
chk("models include gpt-6.1-sol", code2 == 200 and "gpt-6.1-sol" in body2)

payload = json.dumps({"model": "claude-opus-4-5", "max_tokens": 100,
                      "messages": [{"role": "user", "content": "say hi"}]}).encode()
code3, body3 = http("http://127.0.0.1:18088/v1/messages", data=payload,
                    headers={"Content-Type": "application/json",
                             "x-api-key": "dummy", "anthropic-version": "2023-06-01"},
                    timeout=60)
print("FCC /v1/messages", code3, body3[:300], flush=True)
chk("FCC message reply from mock Jarvis", code3 == 200 and "MOCK-JARVIS-OK" in body3, code3)

p = subprocess.run(guest_cmd(["/bin/sh", "-c",
    "export ANTHROPIC_BASE_URL=http://127.0.0.1:18088 "
    "ANTHROPIC_AUTH_TOKEN=freecc "
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1; "
    "cd /root/work && timeout 120 /opt/claude-code/claude -p \"say hi\" --model opus"],
    shm_mode="blocked"),
    env=guest_env(), capture_output=True, text=True, timeout=200)
out = p.stdout + p.stderr
print("claude -p rc", p.returncode, out[-500:], flush=True)
chk("Claude reply via FCC, no ECONNREFUSED",
    "ECONNREFUSED" not in out and "MOCK-JARVIS-OK" in out, p.returncode)

print("waiting 65s for uptime check...", flush=True)
time.sleep(65)
chk("FCC still up after >65s", fcc.poll() is None, fcc.poll())
code4, _ = http("http://127.0.0.1:18088/v1/models")
admin4, _ = http("http://127.0.0.1:18088/admin")
chk("FCC /v1/models+/admin 200 after 65s", code4 == 200 and admin4 == 200,
    (code4, admin4))
stop(fcc); logf.close()
print("blocked-shm FCC log tail:", flush=True)
print(open(W + "/fcc-blocked.log").read()[-800:], flush=True)

print("RESULT", "ALL PASS" if not fails else "FAILURES %s" % fails, flush=True)
sys.exit(1 if fails else 0)
