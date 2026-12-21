import hashlib, json, os, shutil, signal, subprocess, sys, tarfile, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
ROOT = PROJ + "/work/claude312/phoneroot"
TOOLS = PROJ + "/work/claude39/tools"
fails = []
def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""), flush=True)
    if not cond: fails.append(name)

def extract(tarpath, dest):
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

def guest_env():
    return {"HOME": "/root", "PATH": "/usr/bin:/bin",
            "LD_LIBRARY_PATH": TOOLS + "/proot-libs",
            "PROOT_TMP_DIR": PROJ + "/work/claude312/proot-tmp"}

def guest_cmd(args, port=None, shm_mode="blocked"):
    # phone-like: Android /dev has no usable /dev/shm.
    # shm_mode blocked = regular file at /dev/shm (pre-3.12 phone)
    # shm_mode appbind = writable dir bound (3.12 app fix)
    cmd = [TOOLS + "/proot", "-q", TOOLS + "/qemu-aarch64-static",
           "-0", "-r", ROOT, "-b", "/dev", "-b", "/dev/pts",
           "-b", "/proc", "-b", "/sys"]
    if shm_mode == "blocked":
        open("/tmp/shmfile", "a").close()
        cmd += ["-b", "/tmp/shmfile:/dev/shm"]
    elif shm_mode == "appbind":
        os.makedirs(PROJ + "/work/claude312/shm", exist_ok=True)
        cmd += ["-b", PROJ + "/work/claude312/shm:/dev/shm"]
    envargs = ["HOME=/root", "USER=root", "LOGNAME=root", "SHELL=/bin/sh",
               "TERM=xterm-256color", "LANG=C.UTF-8", "TMPDIR=/tmp",
               "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    if port: envargs.append("PORT=%d" % port)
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

if os.path.exists(ROOT): shutil.rmtree(ROOT)
os.makedirs(ROOT + "/root/work"); os.makedirs(ROOT + "/tmp")
os.makedirs(PROJ + "/work/claude312/proot-tmp", exist_ok=True)
t0 = time.time()
extract(PROJ + "/app/assets/rootfs.tar.gz", ROOT)
extract(PROJ + "/app/assets/claude-fcc.tar.gz", ROOT)
print("extract seconds", round(time.time() - t0), flush=True)
marker = open(ROOT + "/etc/cyber-claude-version").read()
chk("marker 3.12-1", marker.startswith("3.12-1"), marker.strip())
lc = open(ROOT + "/opt/fcc/src/free_claude_code/config/logging_config.py").read()
chk("logging fallback patched", "except Exception:" in lc and "enqueue=False" in lc)
chk("no stale logging pyc", not os.path.exists(
    ROOT + "/opt/fcc/src/free_claude_code/config/__pycache__/logging_config.cpython-314.pyc"))
idx = open(ROOT + "/usr/local/share/cyber/ttyd-index.html", encoding="utf-8").read()
chk("index Kurdish font", "@font-face" in idx and "Noto Naskh Arabic" in idx)

# exact auto-config replica (Java format), 2 dummy keys, mock URL,
# plus preserved pre-existing lines like a phone that ran FCC before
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
    fh.write("ANTHROPIC_AUTH_TOKEN=" + q("freecc") + "\n")
    fh.write("FCC_CONFIG_SCHEMA=" + q("2") + "\n")
    fh.write("FCC_CUSTOM_PROVIDERS=" + q(json.dumps(providers)) + "\n")
    fh.write("MODEL=" + q(pid + "/gpt-6.1-sol") + "\n")
os.chmod(ROOT + "/root/.fcc/.env", 0o600)
with open(ROOT + "/root/.claude.json", "w") as fh:
    json.dump({"hasCompletedOnboarding": True, "theme": "dark",
               "projects": {"/root/work": {"hasTrustDialogAccepted": True,
               "hasCompletedProjectOnboarding": True}}}, fh)

def start_fcc(shm_mode, port, logname):
    logf = open(PROJ + "/work/claude312/" + logname, "w")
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

# 1) phone-like blocked /dev/shm: patched logging must still start FCC
fcc, code, secs, logf = start_fcc("blocked", 18086, "fcc-blocked.log")
chk("FCC starts with /dev/shm blocked (logging fallback)", code == 200, code)
chk("FCC alive after ready", fcc.poll() is None, fcc.poll())
admin, _ = http("http://127.0.0.1:18086/admin")
chk("FCC /admin 200 (blocked shm)", admin == 200, admin)
code2, body2 = http("http://127.0.0.1:18086/v1/models")
chk("models include gpt-6.1-sol", code2 == 200 and "gpt-6.1-sol" in body2)

payload = json.dumps({"model": "claude-opus-4-5", "max_tokens": 100,
                      "messages": [{"role": "user", "content": "say hi"}]}).encode()
code3, body3 = http("http://127.0.0.1:18086/v1/messages", data=payload,
                    headers={"Content-Type": "application/json",
                             "x-api-key": "dummy", "anthropic-version": "2023-06-01"},
                    timeout=60)
print("FCC /v1/messages", code3, body3[:300], flush=True)
chk("FCC message reply from mock Jarvis", code3 == 200 and "MOCK-JARVIS-OK" in body3, code3)

# Claude Code binary through FCC
p = subprocess.run(guest_cmd(["/bin/sh", "-c",
    "export ANTHROPIC_BASE_URL=http://127.0.0.1:18086 "
    "ANTHROPIC_AUTH_TOKEN=freecc IS_SANDBOX=1 "
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1; "
    "cd /root/work && timeout 120 /opt/claude-code/claude -p \"say hi\" --model opus"],
    shm_mode="blocked"),
    env=guest_env(), capture_output=True, text=True, timeout=200)
out = p.stdout + p.stderr
print("claude -p rc", p.returncode, out[-500:], flush=True)
chk("Claude reply via FCC, no ECONNREFUSED",
    "ECONNREFUSED" not in out and "MOCK-JARVIS-OK" in out, p.returncode)

# stays up >60s
print("waiting 65s for uptime check...", flush=True)
time.sleep(65)
chk("FCC still up after >60s", fcc.poll() is None, fcc.poll())
code4, _ = http("http://127.0.0.1:18086/v1/models")
admin4, _ = http("http://127.0.0.1:18086/admin")
chk("FCC /v1/models+/admin 200 after 65s", code4 == 200 and admin4 == 200,
    (code4, admin4))
stop(fcc); logf.close()
print("blocked-shm FCC log tail:", flush=True)
print(open(PROJ + "/work/claude312/fcc-blocked.log").read()[-800:], flush=True)

# 2) app-bind shm (3.12 Java fix) also starts
fcc2, code5, secs2, logf2 = start_fcc("appbind", 18087, "fcc-appbind.log")
chk("FCC starts with app-bound /dev/shm", code5 == 200, code5)
admin5, _ = http("http://127.0.0.1:18087/admin")
chk("FCC /admin 200 (appbind shm)", admin5 == 200, admin5)
stop(fcc2); logf2.close()

print("RESULT", "ALL PASS" if not fails else "FAILURES %s" % fails, flush=True)
sys.exit(1 if fails else 0)
