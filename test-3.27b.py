#!/usr/bin/env python3
"""Mock OpenCode: limit error, dead OpenCode, silent idle, slow stream."""
import importlib.util, json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
tmp = tempfile.mkdtemp(prefix="cy327b-")
os.environ.update(CYBER_CHAT_STATE=tmp+"/state.json",
                  CYBER_HANDOFF_DIR=tmp+"/ho",
                  CYBER_AUTO_CONTINUE_FILE=tmp+"/ac",
                  CYBER_PROVIDERS_FILE=tmp+"/prov.json")
MODE = {"m": "limit"}
class OC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path == "/global/health": return self._j({"healthy": True})
        if self.path == "/event":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            ev = None
            if MODE["m"] == "limit":
                ev = {"type": "session.error", "properties": {
                    "sessionID": "oc1", "error": {"name": "APIError",
                    "data": {"message": "Rate limit exceeded: usage "
                             "limit reached for free model"}}}}
            elif MODE["m"] == "idle":
                ev = {"type": "session.idle",
                      "properties": {"sessionID": "oc1"}}
            elif MODE["m"] == "slow":
                time.sleep(2)
                ev = {"type": "session.idle",
                      "properties": {"sessionID": "oc1"}}
            if ev:
                self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
                self.wfile.flush()
            time.sleep(0.2); return
        if self.path.endswith("/message"): return self._j([])
        return self._j({})
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        if self.path == "/session": return self._j({"id": "oc1"})
        return self._j({})
srv = ThreadingHTTPServer(("127.0.0.1", 0), OC)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["OPENCODE_PORT"] = str(srv.server_port)
spec = importlib.util.spec_from_file_location(
    "cc", "/data/muse-workspace/projects/opencode-linux-app/"
          "app/assets/claude-chat.py")
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
FAILS = []
def check(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, x)
    if not c: FAILS.append(n)
cc.save_store({"version": 2, "active_id": "s1", "model": "opencode/free-x",
               "oc_pins": [], "sessions": [
                   {"id": "s1", "title": "t", "pinned": False, "created": 1,
                    "updated": 1, "session_id": None, "oc_session_id": "oc1",
                    "history": [{"id": "m1", "role": "user", "text": "hi"}],
                    "seed_claude": None, "seed_oc": None}]})
for mode in ("limit", "idle", "slow"):
    MODE["m"] = mode
    ev = []
    t0 = time.time()
    reply = cc.bridge_turn("hello", "free-x", cc.load_state(), ev.append)
    dt = time.time() - t0
    errs = [e for e in ev if e.get("t") == "error"]
    print(mode, "reply=%r" % reply, "events=", ev, "dt=%.1f" % dt)
    if mode == "limit":
        check("limit classified rollover, no raw error shown",
              cc.classify_limit("usage limit reached") == "rollover"
              and not errs)
    else:
        check(mode + " never silent (clean error shown)", bool(errs)
              and "OpenCode" in errs[-1]["text"])
# dead OpenCode
cc.OC_BASE = "http://127.0.0.1:9"
cc.ensure_opencode = lambda wait=180, emit=None: False
ev = []
reply = cc.bridge_turn("hello", "free-x", cc.load_state(), ev.append)
check("dead opencode named error",
      any(e.get("t") == "error" for e in ev) and reply == "")
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
