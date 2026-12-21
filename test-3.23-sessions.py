#!/usr/bin/env python3
"""3.23 sessions test: migration, pin order, rename, delete active,
empty rename rejected, OpenCode list/pin/rename/delete via mock OC."""
import json, os, subprocess, sys, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

P = "/data/muse-workspace/projects/opencode-linux-app"
STATE = "/tmp/cyber323-state.json"
for f in (STATE, STATE + ".tmp"):
    try: os.remove(f)
    except OSError: pass
# old 3.22 single-session state -> must migrate, keeping history
json.dump({"session_id": "claude-old", "oc_session_id": None,
           "model": "gpt-6.1-sol",
           "history": [{"id": "m1", "role": "user", "text": "سڵاو کۆن"},
                       {"id": "m2", "role": "assistant", "text": "وەڵام"}]},
          open(STATE, "w", encoding="utf-8"), ensure_ascii=False)

# mock OpenCode server
oc_sessions = [
    {"id": "ses_aaa", "title": "OC one",
     "time": {"created": 1700000000000, "updated": 1700000100000}},
    {"id": "ses_bbb", "title": "OC two",
     "time": {"created": 1700000200000, "updated": 1700000300000}}]
class OC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self._j(oc_sessions if self.path == "/session" else {})
    def do_PATCH(self):
        n = int(self.headers.get("Content-Length") or 0)
        d = json.loads(self.rfile.read(n) or b"{}")
        sid = self.path.rsplit("/", 1)[1]
        for s in oc_sessions:
            if s["id"] == sid: s["title"] = d.get("title", s["title"])
        self._j({"ok": True})
    def do_DELETE(self):
        sid = self.path.rsplit("/", 1)[1]
        oc_sessions[:] = [s for s in oc_sessions if s["id"] != sid]
        self._j({"ok": True})
oc = ThreadingHTTPServer(("127.0.0.1", 44101), OC)
threading.Thread(target=oc.serve_forever, daemon=True).start()

env = dict(os.environ, CYBER_CHAT_PORT="44100", CYBER_CHAT_STATE=STATE,
           OPENCODE_PORT="44101", CYBER_CHAT_WORK="/tmp")
proc = subprocess.Popen([sys.executable, P + "/app/assets/claude-chat.py"],
                        env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
BASE = "http://127.0.0.1:44100"
def req(path, body=None):
    r = urllib.request.Request(
        BASE + path, method="POST" if body is not None else "GET",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")

fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: fails.append(name)

try:
    for _ in range(50):
        try:
            c, _ = req("/health"); break
        except Exception: time.sleep(0.2)
    c, j = req("/sessions")
    check("migration one session", c == 200 and len(j["sessions"]) == 1, str(j)[:200])
    first = j["sessions"][0]
    check("migration title from history", first["title"] == "سڵاو کۆن")
    check("migration active+count", first["active"] and first["count"] == 2)
    c, j = req("/history")
    check("history kept", len(j["history"]) == 2 and j["model"] == "gpt-6.1-sol")

    c, j = req("/sessions/new", {})
    check("new session active empty", len(j["sessions"]) == 2
          and j["history"] == [] and j["active_id"] != first["id"])
    second_id = j["active_id"]
    c, j = req("/sessions/rename", {"id": second_id, "title": "  "})
    check("empty rename rejected", c == 400)
    c, j = req("/sessions/rename", {"id": second_id, "title": "ناوی نوێ"})
    check("rename ok", c == 200 and any(
        s["title"] == "ناوی نوێ" for s in j["sessions"]))
    # pin the older first session -> must sort first despite newer second
    c, j = req("/sessions/pin", {"id": first["id"], "pinned": True})
    print("PINRESP",c,j)
    check("pin order first", j["sessions"][0]["id"] == first["id"]
          and j["sessions"][0]["pinned"])
    # persistence across restart of the store read
    saved = json.load(open(STATE, encoding="utf-8"))
    check("persisted pin+rename", saved["sessions"][0].get("pinned") in (True, False)
          and any(s.get("pinned") for s in saved["sessions"])
          and any(s.get("title") == "ناوی نوێ" for s in saved["sessions"]))
    # open first, then delete it while active -> switch safely
    c, j = req("/sessions/open", {"id": first["id"]})
    check("open returns history", len(j["history"]) == 2)
    c, j = req("/sessions/delete", {"id": first["id"]})
    check("delete active switches", c == 200 and len(j["sessions"]) == 1
          and j["active_id"] == second_id and j["history"] == [])
    c, j = req("/sessions/delete", {"id": second_id})
    check("delete last creates fresh", c == 200 and len(j["sessions"]) == 1
          and j["sessions"][0]["active"])

    # OpenCode side via mock
    c, j = req("/oc-sessions")
    check("oc list", c == 200 and len(j["sessions"]) == 2, str(j)[:200])
    c, j = req("/oc-sessions/pin", {"id": "ses_aaa", "pinned": True})
    check("oc pin first", j["sessions"][0]["id"] == "ses_aaa"
          and j["sessions"][0]["pinned"])
    c, j = req("/oc-sessions/rename", {"id": "ses_aaa", "title": ""})
    check("oc empty rename rejected", c == 400)
    c, j = req("/oc-sessions/rename", {"id": "ses_aaa", "title": "OC renamed"})
    check("oc rename via API", any(s["title"] == "OC renamed"
                                   for s in j["sessions"]))
    c, j = req("/oc-sessions/open", {"id": "ses_bbb"})
    check("oc open selects bridge", j.get("active_id") == "ses_bbb")
    c, j = req("/oc-sessions/delete", {"id": "ses_bbb"})
    check("oc delete via API", len(j["sessions"]) == 1)
    # HTML has the panel + button
    with urllib.request.urlopen(BASE + "/", timeout=10) as r:
        html = r.read().decode("utf-8", "replace")
    check("html sesspanel+button", "sesspanel" in html and "sessb" in html
          and "دانیشتنەکان" in html and "v3.23" in html)
finally:
    proc.terminate()
    try: print(proc.stdout.read()[:500])
    except Exception: pass
print("FAILS:", fails)
sys.exit(1 if fails else 0)
