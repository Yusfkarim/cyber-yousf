#!/usr/bin/env python3
"""3.42 ServeError death-loop regression tests.
Static Java checks + functional tests of the claude-chat bridge
ensure_opencode() extracted verbatim from app/assets/claude-chat.py."""
import os, socket, subprocess, sys, tempfile, threading, time
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
fails = []
passes = 0

def check(name, cond, extra=""):
    global passes
    if cond:
        passes += 1
        print("PASS", name)
    else:
        fails.append(name)
        print("FAIL", name, extra)

java = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text(encoding="utf-8")
man = (ROOT / "app/AndroidManifest.xml").read_text(encoding="utf-8")
chat = (ROOT / "app/assets/claude-chat.py").read_text(encoding="utf-8")

# ---- static Java checks ----
check("manifest versionCode 70", 'android:versionCode="70"' in man)
check("manifest versionName 3.42", 'android:versionName="3.42"' in man)
check("single-instance guard field", "opencodeStarting" in java and "opencodeLock" in java)
check("alive process never respawned", "already alive on 127.0.0.1:" in java)
check("start-in-progress guard", "start already in progress" in java)
check("health probes 3s health+root",
      'httpOkOnce("http://127.0.0.1:" + PORT + "/global/health", 3000)' in java
      and 'httpOkOnce("http://127.0.0.1:" + PORT + "/", 3000)' in java)
check("no 700ms probe left", "setConnectTimeout(700)" not in java)
check("boot grace 120s", "ocAge < 120000" in java)
check("alive-but-slow grace 180s", "ocAge < 180000" in java)
check("supervisor no longer nulls without kill",
      "opencodeProcess = null;\n                            startOpenCode();" not in java)
check("restart kills old first",
      java.index("if (old != null) destroyProcess(old);")
      < java.index("startOpenCode();", java.index("private void restartOpenCodeOnce()")))
check("restart waits port free", "waitOpencodePortFree(10000)" in java)
check("stale kill pkill pattern", "[o]pencode.serve" in java)
check("port-busy never second spawn", "ServeError guard" in java)
check("restart backoff", "opencodeLastRestartMs" in java and "backoff" in java)
check("jarvis 503 degraded only", "Jarvis degraded only" in java)
jarvis_seg = java[java.index("Jarvis models fetch HTTP"):java.index("Jarvis models fetch HTTP") + 400]
check("jarvis segment no opencode restart",
      "startOpenCode" not in jarvis_seg and "restartOpenCodeOnce" not in jarvis_seg)
check("bridge port-busy guard", "oc_port_busy" in chat and "never spawn a second" in chat.lower())

# ---- functional bridge tests ----
_seg_start = chat.index("def oc_health")
seg = chat[_seg_start:chat.index("def oc_request(", _seg_start)]
tmp = tempfile.mkdtemp(prefix="oc-test-")
count_file = os.path.join(tmp, "spawns.txt")
fake = os.path.join(tmp, "fake-opencode")
Path(fake).write_text(
    "#!/usr/bin/env python3\n"
    "import os, sys\n"
    "open(os.environ['FAKE_COUNT'], 'a').write('spawn\\n')\n"
    "if os.environ.get('FAKE_MODE') == 'die':\n"
    "    sys.exit(1)\n"
    "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
    "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
    "class H(BaseHTTPRequestHandler):\n"
    "    def do_GET(self):\n"
    "        body = b'{\\\"healthy\\\":true}'\n"
    "        self.send_response(200)\n"
    "        self.send_header('Content-Length', str(len(body)))\n"
    "        self.end_headers()\n"
    "        self.wfile.write(body)\n"
    "    def log_message(self, *a): pass\n"
    "HTTPServer(('127.0.0.1', port), H).serve_forever()\n")
os.chmod(fake, 0o755)
os.environ["FAKE_COUNT"] = count_file

def spawns():
    try:
        return len(Path(count_file).read_text().strip().splitlines()) if Path(count_file).stat().st_size else 0
    except FileNotFoundError:
        return 0

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]; s.close(); return p

def make_ns(port):
    ns = {"urllib": urllib, "socket": socket, "subprocess": subprocess,
          "threading": threading, "time": time, "os": os,
          "OC_PORT": port, "OC_BASE": "http://127.0.0.1:%d" % port,
          "OC_BIN": fake, "WORK": tmp,
          "_oc_spawn_lock": threading.Lock(), "_oc_proc": {}}
    exec(compile(seg, "claude-chat-oc-segment", "exec"), ns)
    return ns

class SlowHandler(BaseHTTPRequestHandler):
    delay = 1.5
    def do_GET(self):
        time.sleep(self.delay)
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):
        pass

# 1) healthy-but-slow owner (1.5s health, old Java probe was 700ms):
#    ensure must reuse it and spawn nothing.
srv = ThreadingHTTPServer(("127.0.0.1", 0), SlowHandler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ns = make_ns(srv.server_address[1])
before = spawns()
t0 = time.time()
ok = ns["ensure_opencode"](wait=15)
check("slow-healthy owner reused", ok is True, "ok=%r" % ok)
check("slow-healthy: no second spawn", spawns() == before)
print("  slow-healthy elapsed %.1fs" % (time.time() - t0))
srv.shutdown()

# 2) stale owner: port busy, never answers HTTP. Never spawn second.
listener = socket.socket()
listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
listener.bind(("127.0.0.1", 0)); listener.listen(5)
held = []
def hold():
    while True:
        try:
            c, _ = listener.accept(); held.append(c)
        except Exception:
            return
threading.Thread(target=hold, daemon=True).start()
ns = make_ns(listener.getsockname()[1])
orig_health = ns["oc_health"]
ns["oc_health"] = lambda timeout=4: orig_health(timeout=1)  # speed test only
before = spawns()
ok = ns["ensure_opencode"](wait=4)
check("stale busy port: returns False", ok is False, "ok=%r" % ok)
check("stale busy port: no second spawn", spawns() == before)
listener.close()
for c in held:
    try: c.close()
    except Exception: pass

# 3) port free: spawns exactly once; second call reuses (double-start).
os.environ["FAKE_MODE"] = "serve"
port = free_port()
ns = make_ns(port)
before = spawns()
ok1 = ns["ensure_opencode"](wait=20)
ok2 = ns["ensure_opencode"](wait=20)
check("free port: spawn works", ok1 is True and ok2 is True)
check("double-start: exactly one spawn", spawns() == before + 1,
      "spawns %d -> %d" % (before, spawns()))
proc = ns["_oc_proc"].get("proc")
if proc:
    proc.terminate()
    try: proc.wait(timeout=5)
    except Exception: proc.kill()

# 4) true death: fake exits instantly; bounded retries, returns False.
os.environ["FAKE_MODE"] = "die"
port = free_port()
ns = make_ns(port)
before = spawns()
t0 = time.time()
ok = ns["ensure_opencode"](wait=8)
elapsed = time.time() - t0
check("true death: returns False", ok is False)
check("true death: bounded spawns (no tight loop)",
      1 <= spawns() - before <= 4, "spawns=%d" % (spawns() - before))
check("true death: bounded time", elapsed < 25, "%.1fs" % elapsed)
print("  true-death spawns=%d elapsed=%.1fs" % (spawns() - before, elapsed))

print("\n%d PASS, %d FAIL %s" % (passes, len(fails), fails))
sys.exit(1 if fails else 0)
