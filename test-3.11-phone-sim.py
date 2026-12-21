import hashlib, json, os, shutil, signal, subprocess, sys, tarfile, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
ROOT = PROJ + "/work/claude311/phoneroot"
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

def guest_env(port=None):
    env = {"HOME": "/root", "PATH": "/usr/bin:/bin",
           "LD_LIBRARY_PATH": TOOLS + "/proot-libs",
           "PROOT_TMP_DIR": PROJ + "/work/claude311/proot-tmp"}
    return env

def guest_cmd(args, port=None):
    envargs = ["HOME=/root", "USER=root", "LOGNAME=root", "SHELL=/bin/sh",
               "TERM=xterm-256color", "LANG=C.UTF-8", "TMPDIR=/tmp",
               "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    if port: envargs.append("PORT=%d" % port)
    return [TOOLS + "/proot", "-q", TOOLS + "/qemu-aarch64-static",
            "-0", "-r", ROOT, "-b", "/dev", "-b", "/dev/pts",
            "-b", "/proc", "-b", "/sys", "-w", "/root/work",
            "/usr/bin/env", "-i"] + envargs + args

def http(url, data=None, headers=None, timeout=10):
    try:
        req = urllib.request.Request(url, data=data, headers=headers or {})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)

# ---- mock Jarvis Responses upstream on host 18099 ----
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
        # Responses API streaming SSE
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

# ---- extract like the app ----
if os.path.exists(ROOT): shutil.rmtree(ROOT)
os.makedirs(ROOT + "/root/work"); os.makedirs(ROOT + "/tmp")
os.makedirs(PROJ + "/work/claude311/proot-tmp", exist_ok=True)
t0 = time.time()
extract(PROJ + "/app/assets/rootfs.tar.gz", ROOT)
extract(PROJ + "/app/assets/claude-fcc.tar.gz", ROOT)
print("extract seconds", round(time.time() - t0), flush=True)
marker = open(ROOT + "/etc/cyber-claude-version").read()
chk("marker 3.11-1", marker.startswith("3.11-1"), marker.strip())
for rel in ["usr/local/share/cyber/ttyd-index.html",
            "usr/share/fonts/noto/NotoNaskhArabic.ttf",
            "usr/lib/libgcc_s-0bf60adc.so.1"]:
    fp = ROOT + "/" + rel
    chk("file " + rel, os.path.isfile(fp) and os.path.getsize(fp) > 0,
        os.path.getsize(fp) if os.path.exists(fp) else "missing")
idx = open(ROOT + "/usr/local/share/cyber/ttyd-index.html", encoding="utf-8").read()
chk("index has Noto Naskh @font-face", "@font-face" in idx and "Noto Naskh Arabic" in idx and "data:font/ttf;base64," in idx)
term = open(ROOT + "/usr/local/bin/cyber-claude-term").read()
chk("ttyd fontFamily + custom index", "fontFamily" in term and "Noto Naskh Arabic" in term and "-I /usr/local/share/cyber/ttyd-index.html" in term)
cf = open(ROOT + "/usr/local/bin/claude-fcc").read()
chk("claude-fcc waits for FCC", "Waiting for FCC" in cf and "/v1/models" in cf and "C.UTF-8" in cf)
fs = open(ROOT + "/usr/local/bin/fcc-server").read()
chk("fcc-server no pycache prefix, dontwritebytecode",
    "export PYTHONPYCACHEPREFIX" not in fs and "PYTHONDONTWRITEBYTECODE=1" in fs)
pyc = []
for root, dirs, files in os.walk(ROOT + "/opt/fcc"):
    pyc += [f for f in files if f.endswith(".pyc")]
chk("precompiled pyc in bundle", len(pyc) > 500, len(pyc))

# ---- auto-config replica: exactly the Java format, dummy key, mock URL ----
pid = "custom_" + hashlib.md5(b"cyber-yusf-jarvis-v1").hexdigest()
providers = [{"provider_id": pid, "display_name": "Jarvis",
              "base_url": "http://127.0.0.1:18099/v1",
              "api_keys": ["dummy-sim-key-not-real"],
              "api_format": "openai_responses",
              "reasoning_format": "provider_default",
              "model_ids": ["gpt-6.1-sol", "gpt-6-astra", "gpt-6.3-astra"]}]
def q(v): return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
os.makedirs(ROOT + "/root/.fcc", exist_ok=True)
with open(ROOT + "/root/.fcc/.env", "w") as fh:
    fh.write("FCC_CONFIG_SCHEMA=" + q("2") + "\n")
    fh.write("FCC_CUSTOM_PROVIDERS=" + q(json.dumps(providers)) + "\n")
    fh.write("MODEL=" + q(pid + "/gpt-6.1-sol") + "\n")
os.chmod(ROOT + "/root/.fcc/.env", 0o600)
# claude config like ensureClaudeConfig
with open(ROOT + "/root/.claude.json", "w") as fh:
    json.dump({"hasCompletedOnboarding": True, "theme": "dark",
               "projects": {"/root/work": {"hasTrustDialogAccepted": True,
               "hasCompletedProjectOnboarding": True}}}, fh)

# ---- FCC start (timed) ----
logf = open(PROJ + "/work/claude311/fcc-3.11-test.log", "w")
t0 = time.time()
fcc = subprocess.Popen(guest_cmd(["/bin/sh", "-c", "exec fcc-server"], port=18082),
                       env=guest_env(), stdout=logf, stderr=subprocess.STDOUT,
                       start_new_session=True)
code = None
while time.time() - t0 < 300:
    if fcc.poll() is not None: break
    code, _ = http("http://127.0.0.1:18082/v1/models", timeout=3)
    if code and 200 <= code < 500: break
    time.sleep(2)
fcc_secs = round(time.time() - t0)
print("FCC /v1/models", code, "after", fcc_secs, "s poll", fcc.poll(), flush=True)
chk("FCC /v1/models 200", code == 200, code)
code2, body2 = http("http://127.0.0.1:18082/v1/models")
print("models body head:", body2[:400], flush=True)
chk("FCC models include gpt-6.1-sol", "gpt-6.1-sol" in body2)
admin, _ = http("http://127.0.0.1:18082/admin")
chk("FCC /admin 200", admin == 200, admin)

# ---- Anthropic messages through FCC -> mock Responses ----
payload = json.dumps({"model": "claude-opus-4-5", "max_tokens": 100,
                      "messages": [{"role": "user", "content": "say hi"}]}).encode()
code3, body3 = http("http://127.0.0.1:18082/v1/messages", data=payload,
                    headers={"Content-Type": "application/json",
                             "x-api-key": "dummy", "anthropic-version": "2023-06-01"},
                    timeout=60)
print("FCC /v1/messages", code3, body3[:500], flush=True)
chk("FCC message reply from mock Jarvis", code3 == 200 and "MOCK-JARVIS-OK" in body3, code3)
print("mock saw path", mock_seen.get("path"), "auth", mock_seen.get("auth_present"),
      "model", (mock_seen.get("json") or {}).get("model"), flush=True)
chk("mock got Responses request", str(mock_seen.get("path", "")).endswith("/responses")
    or "responses" in str(mock_seen.get("path", "")))

# ---- Claude Code binary via claude-fcc (waits, connects, print mode) ----
# Point claude-fcc at sim FCC port by env override is not supported in
# script (8082 hardcoded as on phone); sim FCC is on 18082, so run a
# second FCC? Instead: claude with ANTHROPIC_BASE_URL=18082 directly,
# plus a wait-loop check of claude-fcc against dead 8082 with timeout.
envargs_cmd = guest_cmd(["/bin/sh", "-c",
    "export ANTHROPIC_BASE_URL=http://127.0.0.1:18082 "
    "ANTHROPIC_AUTH_TOKEN=cyber-yousf-local IS_SANDBOX=1 "
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1; "
    "cd /root/work && timeout 120 /opt/claude-code/claude -p \"say hi\" --model opus"])
p = subprocess.run(envargs_cmd, env=guest_env(), capture_output=True, text=True, timeout=200)
out = (p.stdout + p.stderr)
print("claude -p rc", p.returncode, out[-800:], flush=True)
chk("Claude connects to FCC, no ECONNREFUSED",
    "ECONNREFUSED" not in out and "MOCK-JARVIS-OK" in out, p.returncode)

# wait-loop: claude-fcc with FCC down on 8082 must show waiting, not launch
p = subprocess.run(guest_cmd(["/bin/sh", "-c", "export FCC_PORT=18083; timeout 7 claude-fcc --version; echo rc:$?"]),
                   env=guest_env(), capture_output=True, text=True, timeout=60)
out = p.stdout + p.stderr
print("claude-fcc wait rc", p.returncode, out[-400:], flush=True)
chk("claude-fcc waits when FCC down", "Waiting for FCC" in out)

# ---- ttyd with custom index/font ----
logf2 = open(PROJ + "/work/claude311/ttyd-3.11-test.log", "w")
# cyber-claude-term binds 4099 as on phone
ttyd = subprocess.Popen(guest_cmd(["/bin/sh", "-c", "export CYBER_TERM_PORT=14099 FCC_PORT=18082; exec cyber-claude-term"]),
                        env=guest_env(), stdout=logf2, stderr=subprocess.STDOUT,
                        start_new_session=True)
code = None; body = ""
t0 = time.time()
while time.time() - t0 < 120:
    if ttyd.poll() is not None: break
    code, body = http("http://127.0.0.1:14099/", timeout=3)
    if code and 200 <= code < 500: break
    time.sleep(2)
print("ttyd /", code, "bytes", len(body), "poll", ttyd.poll(), flush=True)
chk("ttyd serves custom index (4099 on phone, 14099 sim)", code == 200 and "Noto Naskh Arabic" in body, code)
for proc in (ttyd, fcc):
    try: os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception: pass
time.sleep(3)
for proc in (ttyd, fcc):
    try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception: pass
logf.close(); logf2.close()
print(open(PROJ + "/work/claude311/fcc-3.11-test.log").read()[-1200:], flush=True)
print("FCC_START_SECONDS", fcc_secs, flush=True)
print("RESULT", "ALL PASS" if not fails else "FAILURES %s" % fails, flush=True)
sys.exit(1 if fails else 0)
