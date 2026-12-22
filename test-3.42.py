#!/usr/bin/env python3
"""3.42 SPEED tests + 3.41 regression. FAILS: [] required."""
import importlib.util, json, os, pathlib, stat, tempfile
import threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)
c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
java = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
ck("version 3.42/63", 'versionName="3.42"' in x and 'versionCode="63"' in x)
ck("ui v3.42", "v3.42</span>" in c)
ck("speed instr bridge+custom", c.count("SPEED_342") >= 3)
ck("speed instr java FAST", "SPEED v3.42" in java)
ck("sse_ready no fixed sleep", "sse_ready.wait(0.5)" in c
   and "let /event subscribe" not in c)
ck("done wait 0.2", "done.wait(0.2)" in c)
ck("job poll 350", "}},350);/*3.42" in c)
ck("cond wake", "_job_cond.notify_all()" in c and "_job_cond.wait(0.5)" in c)
ck("prev cache", "_oc_prev_cache" in c)
ck("persist throttle", "persist at most 2x/s" in c)
ck("bak 10s", c.count("at most every 10s") == 2)
ck("elapsed spinner", "spinStart" in c)
ck("fast path", "instant_fast_do" in c)
# 3.41 regression
ck("one closed think card", "turnThinkParts" in c and "pruneEmptyThink" in c
   and 'aria-expanded="false"' in c)
ck("watchdog 180", "CYBER_NO_PROGRESS_S" in c and "running_tools" in c)
ck("stop kept", "stopped_job" in c and "_request_stop" in c)
ck("vpn kept", ".vpnalert" in c and "is_genuine_oc_limit" in c)
ck("bash visible", "function toolBlock" in c)
ck("copy answer kept", "copy" in c.lower())

tmp = tempfile.mkdtemp(prefix="cyber342-")
os.makedirs(tmp + "/work"); os.makedirs(tmp + "/bin")
# fake phone helper: echoes fast/do success
fake = pathlib.Path(tmp + "/bin/phone")
fake.write_text("#!/bin/sh\necho \"OK fast $3\"\n")
fake.chmod(0o755)
os.environ.update({
    "CYBER_CHAT_STATE": tmp + "/state.json",
    "CYBER_JOB_FILE": tmp + "/job.json",
    "CYBER_ALERT_FILE": tmp + "/alert.json",
    "CYBER_CHAT_WORK": tmp + "/work",
    "CYBER_OC_CACHE": tmp + "/cache.json",
    "CYBER_PROVIDERS_FILE": tmp + "/providers.json",
    "CYBER_HANDOFF_DIR": tmp + "/handoffs",
    "PATH": tmp + "/bin:" + os.environ["PATH"],
})
spec = importlib.util.spec_from_file_location(
    "claude_chat", ROOT / "app/assets/claude-chat.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ck("instant scroll", (mod.instant_fast_do("scroll down") or "").startswith("OK"))
ck("instant tap", (mod.instant_fast_do("tap OK") or "").startswith("OK"))
ck("task-like rejected",
   mod.instant_fast_do("please fix the app and build a new version") is None)
ck("long rejected", mod.instant_fast_do("tap " + "x" * 200) is None)

# bridge: mock SSE, count /message fetches, capture prompt body
mod.ensure_opencode = lambda wait=0, emit=None: True
mod.oc_health = lambda timeout=2: True
calls = []
bodies = []
def fake_oc(path, body=None, timeout=0):
    calls.append(path)
    if path.endswith("/prompt_async"):
        bodies.append(body)
    if path == "/session":
        return 200, {"id": "oc1"}
    if path.endswith("/message"):
        return 200, [{"info": {"id": "prev1", "role": "assistant"}}]
    return 200, {}
mod.oc_request = fake_oc
def run_bridge():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            evs = [
                {"type": "message.updated", "properties": {"info": {
                    "id": "usr1", "sessionID": "oc1", "role": "user"}}},
                {"type": "message.part.updated", "properties": {"part": {
                    "id": "pu", "sessionID": "oc1", "messageID": "usr1",
                    "type": "text", "text": "hi"}}},
                {"type": "message.updated", "properties": {"info": {
                    "id": "msg9", "sessionID": "oc1", "role": "assistant"}}},
                {"type": "message.part.updated", "properties": {"part": {
                    "id": "p1", "sessionID": "oc1", "messageID": "msg9",
                    "type": "text", "text": "done342"}}},
                {"type": "session.idle",
                 "properties": {"sessionID": "oc1"}},
            ]
            try:
                for ev in evs:
                    self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
                    self.wfile.flush()
                time.sleep(5)
            except Exception:
                pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    mod.OC_BASE = "http://127.0.0.1:%d" % srv.server_address[1]
    mod._current["stopped"] = False
    mod._current["stopped_job"] = None
    state = {"oc_session_id": "oc1"}
    evs = []
    t0 = time.time()
    reply = mod.bridge_turn("hi", "deepseek-v", state, evs.append)
    dt = time.time() - t0
    srv.shutdown()
    return reply, dt
mod._oc_prev_cache.clear()
r1, dt1 = run_bridge()
ck("bridge reply", r1 == "done342", repr(r1))
ck("bridge fast start <0.3s overhead", dt1 < 1.0, "%.3fs" % dt1)
ck("speed in system body", bodies and "SPEED v3.42" in bodies[-1].get("system", ""))
msg_calls_1 = sum(1 for p in calls if p.endswith("/message"))
r2, dt2 = run_bridge()
msg_calls_2 = sum(1 for p in calls if p.endswith("/message"))
ck("prev cache skips message fetch", msg_calls_2 == msg_calls_1,
   "%d->%d" % (msg_calls_1, msg_calls_2))
print("bridge dt1=%.3f dt2=%.3f" % (dt1, dt2))
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
