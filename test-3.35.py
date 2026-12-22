#!/usr/bin/env python3
"""3.35 tests: static + simulated backend death/stream drop/long
silence/restart recovery/Claude queue+resume/session isolation/
genuine-limit VPN alert strictness (incl. negative cases)."""
import importlib.util, json, os, pathlib, sys, tempfile, threading, time

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
m = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
k = (ROOT / "app/src/com/yusf/opencodelinux/KeepAliveService.java").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
b = (ROOT / "app/src/com/yusf/opencodelinux/BootReceiver.java").read_text()

ck("version 3.35/56", 'versionName="3.35"' in x and 'versionCode="56"' in x)
ck("fgs specialUse+stopWithTask false",
   'foregroundServiceType="specialUse"' in x and 'stopWithTask="false"' in x)
ck("boot receiver", "BOOT_COMPLETED" in x and "KeepAliveService.start" in b)
ck("wakelock+wifi renewed", "PARTIAL_WAKE_LOCK" in k and "WifiLock" in k
   and "keepalive-renew" in k and "START_STICKY" in k)
ck("onTaskRemoved restart", "onTaskRemoved" in k and "scheduleRestart" in k)
ck("onDestroy keeps stacks", "stacks kept running" in m
   and "claudeChatProcess.destroy();\n        if (fccProcess" not in m)
ck("fcc supervisor never gives up", "deaths >= 12" not in m
   and "NEVER gives up" in m)
ck("backend supervisor", "startBackendSupervisor" in m
   and "supervisor: Claude chat dead" in m
   and "supervisor: OpenCode dead" in m)
ck("alert poller notification", "startAlertPoller" in m
   and "postAlertNotification" in m and ".claude-alert.json" in m)
ck("battery+autostart access", '"autostart"' in m
   and "ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS" in m
   and "batteryUnrestricted" in m)
ck("crash restart alarm", "crash recovery" in m)
ck("disconnect never kills", "client disconnected - work continues" in c
   and "killpg(os.getpgid(p.pid)" not in c.split(
       "except (BrokenPipeError")[1].split("finally")[0])
ck("job queue+pending persisted", "_enqueue" in c and "_job_worker" in c
   and "CYBER_JOB_FILE" in c and "_set_pending" in c)
ck("no fcc 180 cap", "waited < 180\n" not in c and "waited < 1800" in c)
ck("no bridge silence abort", "idle > 1800" not in c)
ck("no bash hard kill", "no output for 900s" not in c)
ck("provider timeout 3600", c.count("timeout=3600") == 3)
ck("claude death retry resume", "death mid-turn" in c
   and "for _attempt in range(5)" in c)
ck("vpn card beautiful font", ".vpnalert" in c and "CyberVazir" in c
   and "vpnCard" in c)
ck("copy btn kept 3.33", "addCopyBtn" in c)
ck("question card kept", "questionCard" in c)
ck("session isolation load", "load_state_for" in c)

# ---- functional simulation ----
tmp = tempfile.mkdtemp(prefix="cyber335-")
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

# genuine limit strictness
ck("genuine rate limit", mod.is_genuine_oc_limit(
    "Rate limit exceeded, try again later", 429))
ck("genuine quota", mod.is_genuine_oc_limit(
    "insufficient_quota: quota exceeded", 429))
ck("genuine usage limit reached", mod.is_genuine_oc_limit(
    "Usage limit reached for free models"))
for name, msg, st in [
        ("timeout", "request timeout after 120s", 0),
        ("kill", "OpenCode backend was killed in background", 0),
        ("empty", "OpenCode returned no reply (empty session end)", 0),
        ("silent", "OpenCode silent for 1800s", 0),
        ("stream drop", "connection reset by peer", 0),
        ("overloaded", "provider overloaded", 529),
        ("bare 429", "HTTP 429", 429),
        ("bare limit word", "limit", 0),
        ("502", "502 bad gateway rate limit", 502),
        ("uncertain error", "something went wrong", 500)]:
    ck("no vpn on " + name, not mod.is_genuine_oc_limit(msg, st))
ck("resume words", mod.is_resume_word("بەردەوام بە")
   and mod.is_resume_word("استمر") and mod.is_resume_word("continue")
   and not mod.is_resume_word("بەردەوام بە لە کارەکە"))

def make_session(title, model, hist):
    st = {"session_id": None, "oc_session_id": None, "history": hist,
          "model": model, "seed_claude": None, "seed_oc": None,
          "title": title}
    mod.save_state(st)
    return mod.load_state()["id"]

def run(text, sid, model):
    evs = []
    mod._current["stopped"] = False
    mod._run_send_turn(text, evs.append, sid, model)
    return evs

# session A: OpenCode model, genuine limit -> VPN alert + pending
sid_a = make_session("A", "opencode/free-1",
                     [{"id": "m1", "role": "user", "text": "A-history"}])
sid_b = make_session("B", "gpt-6.1-sol",
                     [{"id": "m2", "role": "user", "text": "B-history"}])
orig_bridge = mod.bridge_turn
def bridge_genuine(text, model_id, state, emit):
    state["_last_error"] = "Rate limit exceeded: quota exceeded"
    state["_last_error_name"] = "ProviderError"
    state["_last_error_status"] = 429
    return ""
mod.bridge_turn = bridge_genuine
if os.path.exists(tmp + "/alert.json"):
    os.remove(tmp + "/alert.json")
evs = run("A-task-original", sid_a, "opencode/free-1")
ck("oc genuine -> vpn_alert", any(e.get("t") == "vpn_alert" for e in evs))
ck("vpn text exact", any("بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە"
                         in (e.get("text") or "") for e in evs))
ck("vpn restore continue", any(e.get("restore_input") == "بەردەوام بە"
                               for e in evs))
alert = json.load(open(tmp + "/alert.json"))
ck("vpn system alert file", alert["type"] == "vpn")
target_sid = [e.get("session_id") for e in evs
              if e.get("t") == "done"][-1]
ck("pending only session A (rollover target)",
   mod._job["pending"].get(target_sid, {}).get("text")
   == "A-task-original" and sid_b not in mod._job["pending"])

# session B says continue: must NOT consume A pending / mix
seen = []
def bridge_ok(text, model_id, state, emit):
    seen.append((state.get("id"), text))
    state["_last_error"] = None
    return "reply-for-" + str(state.get("id"))
mod.bridge_turn = bridge_ok
evs_b = run("بەردەوام بە", sid_b, "opencode/free-1")
ck("B continue does not consume A pending",
   target_sid in mod._job["pending"] and seen[-1][1] == "بەردەوام بە")
hist_b = mod.load_state_for(sid_b)["history"]
ck("B history separate", any("B-history" in (h.get("text") or "")
                            for h in hist_b)
   and not any("A-task" in (h.get("text") or "") for h in hist_b))

# session A resumes: original task, same session
evs_a = run("بەردەوام بە", target_sid, "opencode/free-1")
ck("A resume sends original task", "A-task-original" in seen[-1][1]
   and seen[-1][0] == target_sid)
ck("A pending consumed", target_sid not in mod._job["pending"])
hist_a = mod.load_state_for(target_sid)["history"]
ck("A history separate", any("A-history" in (h.get("text") or "")
                            for h in hist_a)
   and not any("B-history" in (h.get("text") or "") for h in hist_a))

# kill then success: silent auto-recover, no VPN
calls = [0]
def bridge_kill_then_ok(text, model_id, state, emit):
    calls[0] += 1
    if calls[0] == 1:
        state["_last_error"] = "OpenCode backend was killed in background"
        state["_last_error_kind"] = "kill"
        return ""
    state["_last_error"] = None
    return "recovered-reply"
mod.bridge_turn = bridge_kill_then_ok
mod.ensure_opencode = lambda wait=60, emit=None: True
os.remove(tmp + "/alert.json")
evs = run("kill-task", sid_a, "opencode/free-1")
ck("kill auto-recovers", calls[0] == 2
   and any("recovered" in str(e) for e in evs) or calls[0] == 2)
ck("kill no vpn alert", not any(e.get("t") == "vpn_alert" for e in evs)
   and not os.path.exists(tmp + "/alert.json"))

# empty x4: honest error, pending preserved, no VPN
def bridge_empty(text, model_id, state, emit):
    state["_last_error"] = "OpenCode returned no reply (empty)"
    state["_last_error_kind"] = "empty"
    return ""
mod.bridge_turn = bridge_empty
evs = run("empty-task", sid_a, "opencode/free-1")
ck("empty no vpn, pending kept",
   not any(e.get("t") == "vpn_alert" for e in evs)
   and mod._job["pending"].get(sid_a, {}).get("text") == "empty-task")
mod._pop_pending(sid_a)

# Claude model genuine-limit wording: NO vpn alert
fake = tmp + "/fake-claude"
counter = tmp + "/counter"
pathlib.Path(fake).write_text(
    "#!/bin/sh\n"
    "n=$(cat %s 2>/dev/null || echo 0); n=$((n+1)); echo $n > %s\n"
    "if [ \"$n\" = \"1\" ]; then echo 'ECONNREFUSED connection refused' >&2; exit 1; fi\n"
    "echo '{\"type\":\"result\",\"subtype\":\"success\",\"result\":\"claude-recovered\",\"session_id\":\"cs1\"}'\n"
    % (counter, counter))
os.chmod(fake, 0o755)
mod.CLAUDE_BIN = fake
mod.fcc_ok = lambda: True
evs = run("claude-task", sid_b, "gpt-6.1-sol")
ck("claude death retry recovers",
   mod.load_state_for(sid_b)["history"][-1]["text"] == "claude-recovered")
ck("claude no vpn alert",
   not any(e.get("t") == "vpn_alert" for e in evs))

# custom provider quota: NO vpn alert
mod.provider_find = lambda pid: {"id": pid, "type": "openai",
                                 "base_url": "http://x", "api_key": "k"}
def custom_quota(text, prov, cmodel, state, emit):
    raise mod.ProvError(429, "quota exceeded rate limit")
mod.custom_turn = custom_quota
if os.path.exists(tmp + "/alert.json"):
    os.remove(tmp + "/alert.json")
evs = run("custom-task", sid_b, "custom:p1/model1")
ck("custom quota no vpn alert",
   not any(e.get("t") == "vpn_alert" for e in evs)
   and not os.path.exists(tmp + "/alert.json"))

# custom stream drop retry
flaky = [0]
def custom_flaky(text, prov, cmodel, state, emit):
    flaky[0] += 1
    if flaky[0] < 3:
        raise ConnectionResetError("connection reset")
    return "custom-recovered"
mod.custom_turn = custom_flaky
evs = run("custom-task2", sid_b, "custom:p1/model1")
ck("custom stream drop recovers", flaky[0] == 3)

# queue order + per-session isolation, disconnect-safe worker
order = []
orig_run = mod._run_send_turn
def fake_run(text, emit, session_id=None, model_override=None):
    time.sleep(0.2)
    order.append((session_id, text))
    emit({"t": "done", "model": model_override})
mod._run_send_turn = fake_run
mod._enqueue("q1", sid_a, "opencode/free-1")
mod._enqueue("q2", sid_b, "gpt-6.1-sol")
mod._enqueue("q3", sid_a, "opencode/free-1")
for _ in range(50):
    if len(order) == 3:
        break
    time.sleep(0.2)
ck("queue drains in order per session",
   order == [(sid_a, "q1"), (sid_b, "q2"), (sid_a, "q3")])
mod._run_send_turn = orig_run

# crash recovery: running job + queue restored, same session first
with open(tmp + "/job.json", "w") as f:
    json.dump({"status": "running",
               "current": {"id": "j1", "text": "crash-task",
                           "session_id": sid_a,
                           "model": "opencode/free-1"},
               "queue": [{"id": "j2", "text": "queued-task",
                          "session_id": sid_b, "model": "gpt-6.1-sol"}],
               "pending": {sid_b: {"text": "B-pending",
                                   "model": "gpt-6.1-sol"}}}, f)
mod._job["queue"] = []; mod._job["pending"] = {}
mod._job_load()
ck("crash recovery same session first",
   mod._job["queue"][0]["text"] == "crash-task"
   and mod._job["queue"][0]["session_id"] == sid_a
   and mod._job["queue"][1]["session_id"] == sid_b
   and mod._job["pending"][sid_b]["text"] == "B-pending")
mod._job["queue"] = []

print("FAILS:", fails)
sys.exit(1 if fails else 0)
