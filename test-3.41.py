#!/usr/bin/env python3
"""3.41: one closed thinking card/turn + no-progress watchdog.

Screenshot shape: bash done 24s, four empty open thinking cards,
stuck ~15min. Backend SSE scenarios + caller stuck/VPN + storage
filter here; UI card/tap/history/prune + 412px shots in
shot341.js (run at the end, must print FAILS: []).
"""
import importlib.util, json, os, pathlib, subprocess, tempfile
import threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
ck("version 3.41/62", 'versionName="3.41"' in x
   and 'versionCode="62"' in x)
ck("ui version 3.41", "v3.41</span>" in c)
ck("closed by default aria", 'aria-expanded="false"' in c
   and "open by default" not in c)
ck("thinkVisible letter/digit", r"/[\p{L}\p{N}]/u" in c)
ck("one card per turn vars", "turnThinkParts" in c
   and "pruneEmptyThink" in c)
ck("watchdog 180 default", "CYBER_NO_PROGRESS_S" in c
   and "last_progress" in c and "running_tools" in c)
ck("stop kept 3.40", "stopped_job" in c and "_request_stop" in c)
ck("vpn kept 3.36", ".vpnalert" in c and "is_genuine_oc_limit" in c)
ck("bash visible kept 3.39", "function toolBlock" in c)

tmp = tempfile.mkdtemp(prefix="cyber341-")
os.environ.update({
    "CYBER_CHAT_STATE": tmp + "/state.json",
    "CYBER_JOB_FILE": tmp + "/job.json",
    "CYBER_ALERT_FILE": tmp + "/alert.json",
    "CYBER_CHAT_WORK": tmp + "/work",
    "CYBER_OC_CACHE": tmp + "/cache.json",
    "CYBER_PROVIDERS_FILE": tmp + "/providers.json",
    "CYBER_HANDOFF_DIR": tmp + "/handoffs",
    "CYBER_NO_PROGRESS_S": "2",
})
os.makedirs(tmp + "/work", exist_ok=True)
spec = importlib.util.spec_from_file_location(
    "claude_chat", ROOT / "app/assets/claude-chat.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.ensure_opencode = lambda wait=0, emit=None: True
mod.oc_health = lambda timeout=2: True

aborts = []
def fake_oc(path, body=None, timeout=0):
    if path.endswith("/abort"):
        aborts.append(path)
        return 200, {}
    if path == "/session":
        return 200, {"id": "oc1"}
    if path.endswith("/message"):
        return 200, []
    return 200, {}
mod.oc_request = fake_oc

def ev_msg():
    return {"type": "message.updated", "properties": {"info": {
        "id": "msg1", "sessionID": "oc1", "role": "assistant"}}}
def ev_part(pid, ptype, text=None, tool=None, state=None):
    part = {"id": pid, "sessionID": "oc1", "messageID": "msg1",
            "type": ptype}
    if text is not None:
        part["text"] = text
    if tool:
        part["tool"] = tool
        part["state"] = state or {}
    return {"type": "message.part.updated",
            "properties": {"part": part}}
def ev_idle():
    return {"type": "session.idle",
            "properties": {"sessionID": "oc1"}}

def run_bridge(schedule, timeout=14):
    """schedule: [(delay_before, event), ...] served on /event."""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for delay, ev in schedule:
                    time.sleep(delay)
                    self.wfile.write(
                        ("data: " + json.dumps(ev) + "\n\n").encode())
                    self.wfile.flush()
                time.sleep(30)
            except Exception:
                pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    mod.OC_BASE = "http://127.0.0.1:%d" % srv.server_address[1]
    mod._current["stopped"] = False
    mod._current["stopped_job"] = None
    state = {"oc_session_id": "oc1"}
    evs, out = [], {}
    t0 = time.time()
    th = threading.Thread(
        target=lambda: out.update(
            reply=mod.bridge_turn("hi341", "deepseek-v", state,
                                  evs.append)), daemon=True)
    th.start()
    th.join(timeout)
    elapsed = time.time() - t0
    srv.shutdown()
    return out.get("reply"), state, evs, elapsed, th.is_alive()

# A: screenshot shape - bash done, empty/punct reasoning forever
sched = [(0.1, ev_msg()),
         (0.1, ev_part("b1", "tool", tool="bash", state={
             "status": "running", "input": {"command": "ls"}})),
         (0.2, ev_part("b1", "tool", tool="bash", state={
             "status": "completed", "input": {"command": "ls"},
             "output": "done24s"}))]
for i in range(20):
    sched.append((0.4, ev_part("e%d" % i, "reasoning",
                               text=["...", "\n\n", "—", "···"][i % 4])))
aborts.clear()
reply, state, evs, el, alive = run_bridge(sched)
ck("stuck: turn ends, no 15min spin", not alive and el < 7,
   "%.1fs" % el)
ck("stuck: kind + named error",
   state.get("_last_error_kind") == "stuck"
   and "no progress" in (state.get("_last_error") or ""),
   str(state.get("_last_error")))
ck("stuck: abort sent", any("oc1/abort" in a for a in aborts),
   str(aborts))
ck("stuck: not genuine limit",
   not mod.is_genuine_oc_limit(state.get("_last_error") or ""))

# B: long running bash exempt (> threshold), then completes
sched = [(0.1, ev_msg()),
         (0.1, ev_part("b1", "tool", tool="bash", state={
             "status": "running",
             "input": {"command": "sleep 999"}})),
         (3.5, ev_part("b1", "tool", tool="bash", state={
             "status": "completed",
             "input": {"command": "sleep 999"},
             "output": "long done"})),
         (0.1, ev_part("a1", "text", text="answer341")),
         (0.1, ev_idle())]
aborts.clear()
reply, state, evs, el, alive = run_bridge(sched)
ck("running tool exempt, completes",
   not alive and reply and "answer341" in reply and not aborts,
   "%.1fs reply=%r aborts=%s" % (el, reply, aborts))

# C: meaningful reasoning progress resets the clock
sched = [(0.1, ev_msg())]
for i in range(4):
    sched.append((1.0, ev_part("r%d" % i, "reasoning",
                               text="real thinking step %d " % i)))
sched += [(0.1, ev_part("a1", "text", text="progress answer")),
          (0.1, ev_idle())]
aborts.clear()
reply, state, evs, el, alive = run_bridge(sched)
ck("real think progress keeps turn alive",
   not alive and reply and "progress answer" in reply
   and not aborts, "%.1fs" % el)

# D: genuine limit retry -> error now, VPN-class, not stuck
sched = [(0.1, ev_msg()),
         (0.2, {"type": "session.status", "properties": {
             "sessionID": "oc1", "status": {
                 "type": "retry", "statusCode": 429,
                 "message": "Free usage exceeded, rate limit"}}})]
aborts.clear()
reply, state, evs, el, alive = run_bridge(sched)
ck("genuine limit ends fast", not alive and el < 5, "%.1fs" % el)
ck("genuine limit classified, not stuck",
   mod.is_genuine_oc_limit(state.get("_last_error") or "",
                           state.get("_last_error_status") or 0)
   and state.get("_last_error_kind") != "stuck",
   str(state.get("_last_error")))

# E: caller stuck -> Kurdish named cause + restore, NO vpn
orig_bridge = mod.bridge_turn
def stuck_bridge(text, model_id, state, emit):
    emit({"t": "think", "text": "...", "id": "e1", "off": 0})
    emit({"t": "think", "text": "real stored think",
          "id": "r1", "off": 0})
    state["_last_error"] = "OpenCode model stuck: no progress for 180s"
    state["_last_error_kind"] = "stuck"
    state["_last_error_name"] = ""
    state["_last_error_status"] = 0
    return "partial341"
mod.bridge_turn = stuck_bridge
evs = []
mod._run_send_turn("task341", evs.append, None,
                   "opencode/deepseek-v", job_id="job341a")
errs = [e for e in evs if e.get("t") == "error"]
ck("caller stuck: Kurdish cause, not limit",
   errs and "180" in errs[-1].get("text", "")
   and errs[-1].get("restore_input"), str(errs))
ck("caller stuck: no vpn alert",
   not any(e.get("t") == "vpn_alert" for e in evs))
ck("caller stuck: done emitted, spinner can stop",
   evs and evs[-1].get("t") == "done", str([e["t"] for e in evs]))
st = mod.load_state()
hist = (st.get("history") or [])
asst = [m for m in hist if m.get("role") == "assistant"]
ck("storage: punct think dropped, real kept",
   asst and "real stored think" in (asst[-1].get("think") or "")
   and "..." not in (asst[-1].get("think") or ""),
   str(asst[-1].get("think") if asst else None))

# F: caller genuine limit -> VPN card still
def limit_bridge(text, model_id, state, emit):
    state["_last_error"] = "rate limit exceeded, try again later"
    state["_last_error_kind"] = None
    state["_last_error_name"] = ""
    state["_last_error_status"] = 429
    return ""
mod.bridge_turn = limit_bridge
evs = []
mod._run_send_turn("task341b", evs.append, None,
                   "opencode/deepseek-v", job_id="job341b")
ck("caller genuine limit: vpn alert",
   any(e.get("t") == "vpn_alert" for e in evs),
   str([e["t"] for e in evs]))
mod.bridge_turn = orig_bridge

# G: UI in real headless Chrome at 412px + screenshots
r = subprocess.run(["node", "shot341.js"], cwd=str(ROOT),
                   capture_output=True, text=True, timeout=180)
print(r.stdout)
if r.stderr:
    print(r.stderr[-2000:])
ck("ui shot341 FAILS []", r.returncode == 0
   and "FAILS: []" in r.stdout)

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
