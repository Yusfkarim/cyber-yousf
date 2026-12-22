#!/usr/bin/env python3
"""3.38 backend tests: never lost, manual delete only, kill recovery."""
import importlib.util, json, os, pathlib, tempfile, time

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
j = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
ck("version 3.38/59", 'versionName="3.38"' in x and 'versionCode="59"' in x)
ck("ui version 3.38", "v3.38</span>" in c)
ck("vpn card kept 3.36", ".vpnalert" in c)
ck("dedupe kept 3.37", "segAppend" in c and "dedupeRepeated" in c)
ck("one think card per command", "ONE thinking card per command" in c)
ck("no auto prune", "prune other" not in c and
   "NEVER auto-delete" in c)
ck("renderer gone rehydrate", "onRenderProcessGone" in j)
ck("draft persist ui", "saveUiState" in c and "/ui-state" in c)
ck("reattach replay", "replayEvents" in c and "jobAttached" in c)

tmp = tempfile.mkdtemp(prefix="cyber338-")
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

# --- sessions: automatic paths never delete, manual does ---
st = mod.load_state()
st["history"] = [{"id": "m1", "role": "user", "text": "keep me"}]
st["model"] = "custom:fake/m1"
mod.save_state(st)
sid1 = mod.load_state()["id"]
code, out = mod.session_action("new", {})
ck("manual new ok", code == 200)
store = mod.load_store()
ck("old session kept after New",
   any(s["id"] == sid1 for s in store["sessions"]))
code, out = mod.session_action("new", {})
store = mod.load_store()
ck("empty sessions never pruned", len(store["sessions"]) >= 3,
   str(len(store["sessions"])))
code, out = mod.session_action("open", {"id": sid1})
ck("reopen exact history", out["history"][0]["text"] == "keep me")
# draft/scroll persist + survive reload from disk
st = mod.load_state()
st["draft"] = "draft-338"; st["scroll"] = 777
st["_ui_state_write"] = True
mod.save_state(st)
st2 = mod.load_state()
ck("draft+scroll restored", st2["draft"] == "draft-338"
   and st2["scroll"] == 777)
ck("state backup exists", os.path.exists(tmp + "/state.json.bak"))
code, out = mod.session_action("delete", {"id": sid1})
store = mod.load_store()
ck("manual delete removes only that",
   not any(s["id"] == sid1 for s in store["sessions"])
   and len(store["sessions"]) >= 2)

# --- turn: user+live persisted mid-turn, final once ---
code, out = mod.session_action("new", {})
sid = mod.load_state()["id"]
st = mod.load_state(); st["model"] = "custom:fake/m1"
mod.save_state(st)
mid = {}
def fake_custom(text, prov, cmodel, state, emit):
    emit({"t": "think", "text": "first.", "id": "p1", "off": 0})
    emit({"t": "tool", "id": "t1", "name": "bash",
          "input": "{\"command\":\"ssh host true\"}"})
    emit({"t": "delta", "text": "partial answer"})
    time.sleep(0.35)  # delta persist throttle is 0.25s
    emit({"t": "delta", "text": " more"})
    # simulate tab switch / restart / kill: read from DISK now
    disk = json.load(open(tmp + "/state.json"))
    sess = [s for s in disk["sessions"] if s["id"] == sid][0]
    mid["history"] = list(sess["history"])
    mid["live"] = list(sess.get("live_events") or [])
    return "partial answer done"
mod.custom_turn = fake_custom
mod.provider_find = lambda pid: {"id": pid, "name": "fake",
                                 "base_url": "http://127.0.0.1:9/v1",
                                 "api_key": "", "type": "openai",
                                 "models": ["m1"], "tests": {}}
events = []
mod._run_send_turn("do the work", events.append, sid,
                   "custom:fake/m1", job_id="job338")
ck("user persisted mid-turn",
   any(m["text"] == "do the work" for m in mid["history"]))
ck("live cards persisted mid-turn",
   [e["t"] for e in mid["live"]] ==
   ["user", "think", "tool", "delta", "delta"],
   str([e["t"] for e in mid["live"]]))
fin = mod.load_state_for(sid)
users = [m for m in fin["history"] if m["role"] == "user"]
asst = [m for m in fin["history"] if m["role"] == "assistant"]
ck("final user once", len(users) == 1, str(len(users)))
ck("final assistant once", len(asst) == 1
   and asst[0]["text"] == "partial answer done")
ck("live cleared after done", not fin.get("live_events"))

# --- kill-mid-turn recovery: same job re-runs, no duplicate user ---
# job file says running with events; _job_load requeues same text
json.dump({"status": "running", "queue": [], "pending": {},
           "current": {"id": "job338", "text": "do the work",
                       "session_id": sid, "model": "custom:fake/m1"},
           "last_done_id": None,
           "events": [{"t": "think", "text": "first."}]},
          open(tmp + "/job.json", "w"))
mod._job["queue"] = []
mod._job_load()
ck("kill recovery requeues same job",
   mod._job["queue"] and mod._job["queue"][0]["id"] == "job338"
   and mod._job["queue"][0].get("recovered"))
ck("kill recovery events restored",
   mod._job["events"][0]["text"] == "first.")
events2 = []
mod._run_send_turn("do the work", events2.append, sid,
                   "custom:fake/m1", job_id="job338")
fin = mod.load_state_for(sid)
users = [m for m in fin["history"] if m["role"] == "user"]
ck("recovery no duplicate user", len(users) == 1, str(len(users)))

# corrupt main state -> backup recovery, nothing lost
open(tmp + "/state.json", "w").write("{corrupt")
store = mod.load_store()
ck("corrupt state recovers from backup",
   any(s["id"] == sid for s in store["sessions"]))

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
