#!/usr/bin/env python3
"""3.37 tests: ONLY duplication. Bridge simulation with fake
OpenCode SSE: updated+delta both orders, replay, duplicated
deltas (replace correction), text parts, legit repeats kept.
Claude stream parser id+offset. 3.36 behaviour markers kept."""
import importlib.util, json, os, pathlib, tempfile, time

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
ck("version 3.37/58", 'versionName="3.37"' in x and 'versionCode="58"' in x)
ck("ui version 3.37", "v3.37</span>" in c)
ck("vpn card kept", ".vpnalert" in c and "CyberVazir" in c)
ck("copy btn kept", "addCopyBtn" in c)
ck("question card kept", "questionCard" in c)
ck("watchdog kept 3.36", "3.36 watchdog" in c)
ck("seg dedupe ui", "segAppend" in c and "lastThinkText" in c)
ck("bridge merge", "_merged" in c and "delta_acc" in c)

tmp = tempfile.mkdtemp(prefix="cyber337-")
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
mod.ensure_opencode = lambda wait=60, emit=None: True
mod.oc_health = lambda timeout=2.5: True

class FakeResp:
    def __init__(self, lines): self.lines = lines
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __iter__(self):
        for l in self.lines:
            yield (l + "\n").encode()

def ev(typ, props):
    return "data: " + json.dumps({"type": typ, "properties": props})

def msg(mid="msg1"):
    return ev("message.updated", {"info": {
        "id": mid, "sessionID": "ses1", "role": "assistant"}})

def upd(pid, text, typ="reasoning", mid="msg1"):
    return ev("message.part.updated", {"part": {
        "id": pid, "sessionID": "ses1", "messageID": mid,
        "type": typ, "text": text}})

def delta(pid, d, mid="msg1"):
    return ev("message.part.delta", {
        "sessionID": "ses1", "messageID": mid, "partID": pid,
        "field": "text", "delta": d})

def idle():
    return ev("session.idle", {"sessionID": "ses1"})

def run(name, events):
    state = {"oc_session_id": "ses1", "history": [], "model": "x"}
    evs = []
    calls = {"prompt": 0}
    def fake_oc(path, data=None, timeout=30):
        if path.endswith("/prompt_async"):
            calls["prompt"] += 1
            return 204, None
        if path.endswith("/message"):
            if calls["prompt"] == 0:
                return 200, [{"info": {"id": "prev1", "role": "assistant"}}]
            return 200, []
        return 200, {}
    mod.oc_request = fake_oc
    mod.urllib.request.urlopen = lambda req, timeout=120: FakeResp(events)
    mod._current["stopped"] = False
    reply = mod.bridge_turn("do the task", "free-1", state, evs.append)
    mod._current["stopped"] = True
    # simulate UI segment dedupe exactly as segAppend does
    segs, order = {}, []
    for e in evs:
        if e.get("t") not in ("think", "delta"):
            continue
        pid, off, text = e.get("id"), e.get("off"), e.get("text") or ""
        key = (e["t"], pid)
        if key not in segs:
            segs[key] = ""
            order.append(key)
        if e.get("replace"):
            segs[key] = text
            continue
        cur = segs[key]
        if off is None or off >= len(cur):
            segs[key] = cur + text
        elif off + len(text) > len(cur):
            segs[key] = cur + text[len(cur) - off:]
    think = "".join(segs[k] for k in order if k[0] == "think")
    answer = "".join(segs[k] for k in order if k[0] == "delta")
    print("  [%s] think=%r answer=%r reply=%r" %
          (name, think, answer, reply))
    return think, answer, reply, evs

FRAGS = ["2", "/v1", " login", " sendCode"]
FULL = "".join(FRAGS)

# A updated-then-delta (screenshot order; 3.36 gave '22' + stuck)
events = [msg(), upd("p1", "")]
cum = ""
for f in FRAGS:
    cum += f
    events += [upd("p1", cum), delta("p1", f)]
events += [idle()]
t, a, r, evs = run("A updated-then-delta", events)
ck("A think once, complete", t == FULL)

# B delta-then-updated
events = [msg(), upd("p1", "")]
cum = ""
for f in FRAGS:
    cum += f
    events += [delta("p1", f), upd("p1", cum)]
events += [idle()]
t, a, r, evs = run("B delta-then-updated", events)
ck("B think once, complete", t == FULL)

# C whole sequence replayed
seq = []
cum = ""
for f in FRAGS:
    cum += f
    seq += [upd("p1", cum), delta("p1", f)]
t, a, r, evs = run("C replay", [msg(), upd("p1", "")] + seq + seq + [idle()])
ck("C replay think once", t == FULL)

# D duplicated deltas, final updated corrects via replace
events = [msg(), upd("p1", "")]
for f in FRAGS:
    events += [delta("p1", f), delta("p1", f)]
events += [upd("p1", FULL), idle()]
t, a, r, evs = run("D dup deltas", events)
ck("D replace correction final once", t == FULL and
   any(e.get("replace") for e in evs if e.get("t") == "think"))

# E updated only / delta only
events = [msg()]
cum = ""
for f in FRAGS:
    cum += f
    events += [upd("p1", cum)]
events += [idle()]
t, a, r, evs = run("E updated only", events)
ck("E updated only once", t == FULL)
events = [msg(), upd("p1", "")] + [delta("p1", f) for f in FRAGS] + [idle()]
t, a, r, evs = run("E delta only", events)
ck("E delta only once", t == FULL)

# F legit repeated tokens preserved (delta only, no updated confirm)
events = [msg(), upd("p1", ""), delta("p1", "ha"), delta("p1", " ha"),
          delta("p1", " ha"), idle()]
t, a, r, evs = run("F legit repeat", events)
ck("F legit repeat kept", t == "ha ha ha")

# G answer text part same dedupe, reply text once
events = [msg(), upd("p2", "", "text")]
cum = ""
for f in ["Hello", " world", " world"]:
    cum += f
    events += [upd("p2", cum, "text"), delta("p2", f)]
events += [idle()]
t, a, r, evs = run("G answer", events)
ck("G answer once", a == "Hello world world" and
   r == "Hello world world")

# H two reasoning parts, identical text: server emits both with
# distinct ids (UI collapses identical card; tested in shot337)
events = [msg(), upd("p1", FULL),
          ev("message.part.updated", {"part": {
              "id": "tool1", "sessionID": "ses1", "messageID": "msg1",
              "type": "tool", "tool": "bash",
              "state": {"status": "completed",
                        "input": {"command": "ssh x"},
                        "output": "ok"}}}),
          upd("p3", FULL), idle()]
t, a, r, evs = run("H two parts", events)
ids = [e.get("id") for e in evs if e.get("t") == "think"]
ck("H distinct part ids", ids == ["p1", "p3"])

# I delta before type known held, then reasoning (no leak as delta)
events = [msg(), delta("p1", "secret think"), upd("p1", "secret think"),
          idle()]
t, a, r, evs = run("I held delta", events)
ck("I reasoning not leaked/duplicated", t == "secret think" and a == "")

# J offsets are cumulative and monotonic per part
events = [msg(), upd("p1", "")]
cum = ""
for f in FRAGS:
    cum += f
    events += [upd("p1", cum), delta("p1", f)]
events += [idle()]
t, a, r, evs = run("J offsets", events)
offs = [(e["off"], e["text"]) for e in evs if e.get("t") == "think"]
ck("J offsets exact", offs == [(0, "2"), (1, "/v1"), (4, " login"),
                               (10, " sendCode")])

# ---- Claude stream parser ----
ctx = {"partial": False, "text": ""}
out = []
for line in [
        json.dumps({"type": "stream_event", "event": {
            "type": "content_block_start", "index": 0,
            "content_block": {"type": "thinking", "thinking": ""}}}),
        json.dumps({"type": "stream_event", "event": {
            "type": "content_block_delta", "index": 0,
            "delta": {"type": "thinking_delta", "thinking": "login"}}}),
        json.dumps({"type": "stream_event", "event": {
            "type": "content_block_delta", "index": 0,
            "delta": {"type": "thinking_delta", "thinking": " sendCode"}}}),
        json.dumps({"type": "assistant", "message": {"content": [
            {"type": "thinking", "thinking": "login sendCode"}]}})]:
    out += mod.parse_stream_line(line, ctx)
thinks = [e for e in out if e["t"] == "think"]
ck("claude think id+off, final suppressed",
   [(e.get("off"), e["text"]) for e in thinks] ==
   [(0, ""), (0, "login"), (5, " sendCode")] and
   len({e.get("id") for e in thinks}) == 1)

print("FAILS:", json.dumps(fails))
print("TEST 3.37 DONE")
raise SystemExit(1 if fails else 0)
