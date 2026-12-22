#!/usr/bin/env python3
"""3.40: stop really stops - queue, bridge, provider, proc, next msg."""
import importlib.util, os, pathlib, subprocess, tempfile, threading, time

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
ck("version 3.40/61", 'versionName="3.40"' in x
   and 'versionCode="61"' in x)
ck("ui version 3.40", "v3.40</span>" in c)
ck("stop clears queue fn", "_request_stop" in c
   and "cleared_queue" in c)
ck("stopped job recorded", "stopped_job" in c)
ck("ui stopped ends busy", "turnStopped" in c
   and "ev.t==='stopped'" in c)
ck("vpn kept", ".vpnalert" in c)
ck("empty think kept 3.39", "empty card never survives" in c)

tmp = tempfile.mkdtemp(prefix="cyber340-")
os.environ.update({
    "CYBER_CHAT_STATE": tmp + "/state.json",
    "CYBER_JOB_FILE": tmp + "/job.json",
    "CYBER_ALERT_FILE": tmp + "/alert.json",
    "CYBER_CHAT_WORK": tmp + "/work",
    "CYBER_OC_CACHE": tmp + "/cache.json",
    "CYBER_PROVIDERS_FILE": tmp + "/providers.json",
    "CYBER_HANDOFF_DIR": tmp + "/handoffs",
})
os.makedirs(tmp + "/work", exist_ok=True)
spec = importlib.util.spec_from_file_location(
    "claude_chat", ROOT / "app/assets/claude-chat.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# --- queue: stop clears same-session queue, keeps other session ---
mod._job["status"] = "running"
mod._job["current"] = {"id": "jobA", "session_id": "s1", "text": "x"}
mod._job["queue"] = [
    {"id": "q1", "session_id": "s1", "text": "queued same"},
    {"id": "q2", "session_id": "s2", "text": "queued other"}]
mod._job["events"] = []
cleared = mod._request_stop()
ck("queue same session cleared", cleared == 1
   and [q["id"] for q in mod._job["queue"]] == ["q2"])
ck("stopped flag + job", mod._current["stopped"] is True
   and mod._current["stopped_job"] == "jobA")
ck("stopped event emitted",
   {"t": "stopped"} in mod._job["events"])

# --- stopped job never starts (stop while queued) ---
evs = []
mod._run_send_turn("never run", evs.append, "s1",
                   "custom:nope/x", job_id="jobA")
ck("stopped job emits stopped+done only",
   [e["t"] for e in evs] == ["error", "done"], str(evs))

# --- next message works normally after stop ---
evs = []
mod._run_send_turn("next", evs.append, "s1",
                   "custom:nope/x", job_id="jobB")
ck("next job runs, flag reset",
   mod._current["stopped"] is False
   and evs[-1]["t"] == "done", str(evs))

# --- custom provider retry: stop wins, upstream never called ---
mod._current["stopped"] = True
called = []
orig = mod.custom_turn
mod.custom_turn = lambda *a: called.append(1) or "x"
out = mod._custom_turn_retry("t", {}, "m", {}, lambda e: None)
mod.custom_turn = orig
ck("provider retry stopped, no upstream", out == "" and not called)
mod._current["stopped"] = False

# --- Claude proc: stop kills process group mid-tool ---
proc = subprocess.Popen(["sleep", "60"], start_new_session=True)
mod._current["proc"] = proc
mod._job["current"] = {"id": "jobC", "session_id": "s1"}
mod._request_stop()
t0 = time.time()
while proc.poll() is None and time.time() - t0 < 5:
    time.sleep(0.1)
ck("proc killed by stop", proc.poll() is not None,
   "%.1fs" % (time.time() - t0))
mod._current["proc"] = None
mod._current["stopped"] = False
mod._current["stopped_job"] = None

# --- OpenCode bridge: stop mid-thinking ends turn fast + abort ---
aborts = []
mod.ensure_opencode = lambda wait=0, emit=None: True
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
state = {"oc_session_id": None}
evs = []
th = threading.Thread(
    target=lambda: mod.bridge_turn("hi", "free-model", state,
                                   evs.append), daemon=True)
t0 = time.time()
th.start()
time.sleep(1.0)
mod._current["stopped"] = True
th.join(6)
ck("bridge stop ends turn fast", not th.is_alive()
   and time.time() - t0 < 6, "%.1fs" % (time.time() - t0))
time.sleep(0.5)
ck("bridge abort sent", any("oc1/abort" in a for a in aborts),
   str(aborts))

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
