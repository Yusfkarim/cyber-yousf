#!/usr/bin/env python3
"""3.39: empty thinking never renders/stores; bash always renders."""
import importlib.util, json, os, pathlib, tempfile

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
ck("version 3.39/60", 'versionName="3.39"' in x
   and 'versionCode="60"' in x)
ck("ui version 3.39", "v3.39</span>" in c)
ck("vpn kept 3.36", ".vpnalert" in c)
ck("dedupe kept 3.37", "segAppend" in c and "dedupeRepeated" in c)
ck("one think per command kept", "ONE thinking card per command" in c)
ck("empty think lazy card", "thinkVisible" in c
   and "empty card never survives" in c)
ck("no empty think emit backend",
   '{"t": "think", "text": ""}' not in c
   and '{"t": "think", "text": "",' not in c)
ck("bash dedupe only while running", "!toolBlocks[lastToolId].done" in c)
ck("restore drops empty think", "never resurrect empty thinking" in c)

tmp = tempfile.mkdtemp(prefix="cyber339-")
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

# --- screenshot shape: 6 steps, empty/signature-only thinking + Bash ---
ctx = {"text": "", "partial": False}
events = []
for i in range(6):
    lines = [
        {"type": "stream_event", "event": {
            "type": "content_block_start", "index": 0,
            "content_block": {"type": "thinking", "thinking": ""}}},
        {"type": "stream_event", "event": {
            "type": "content_block_delta", "index": 0,
            "delta": {"type": "signature_delta", "signature": "sig"}}},
        {"type": "stream_event", "event": {
            "type": "content_block_start", "index": 1,
            "content_block": {"type": "tool_use", "id": "bash%d" % i,
                              "name": "Bash"}}},
        {"type": "stream_event", "event": {
            "type": "content_block_delta", "index": 1,
            "delta": {"type": "input_json_delta",
                      "partial_json": '{"command":"echo step%d"}' % i}}},
        {"type": "assistant", "message": {"content": [
            {"type": "thinking", "thinking": "   "},
            {"type": "tool_use", "id": "bash%d" % i, "name": "Bash",
             "input": {"command": "echo step%d" % i}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "bash%d" % i,
             "content": "step%d" % i}]}},
    ]
    for ln in lines:
        events += mod.parse_stream_line(json.dumps(ln), ctx)
thinks = [e for e in events if e["t"] == "think"]
tools = [e for e in events if e["t"] == "tool"]
ck("six empty thinking blocks -> zero think events", thinks == [],
   str(thinks))
ck("six bash tool events render", len(tools) == 6
   and all(t["name"] == "Bash" for t in tools), str(tools))
ck("bash command input streamed",
   any(e["t"] == "tool_input" and "echo step5" in e["text"]
       for e in events))

# --- real reasoning still shows; next-step final-only not swallowed ---
ctx = {"text": "", "partial": False}
ev = []
ev += mod.parse_stream_line(json.dumps({"type": "stream_event", "event": {
    "type": "content_block_start", "index": 0,
    "content_block": {"type": "thinking", "thinking": ""}}}), ctx)
ev += mod.parse_stream_line(json.dumps({"type": "stream_event", "event": {
    "type": "content_block_delta", "index": 0,
    "delta": {"type": "thinking_delta", "thinking": "real reasoning"}}}),
    ctx)
ev += mod.parse_stream_line(json.dumps({"type": "assistant", "message": {
    "content": [{"type": "thinking", "thinking": "real reasoning"}]}}), ctx)
ev += mod.parse_stream_line(json.dumps({"type": "assistant", "message": {
    "content": [{"type": "thinking", "thinking": "second step"}]}}), ctx)
tt = [e["text"] for e in ev if e["t"] == "think"]
ck("real reasoning once + second step", tt == ["real reasoning",
                                               "second step"], str(tt))

# --- announced bash always re-sends command text ---
got = []
out = mod.run_bash_tool("echo hi339", got.append, tool_id="b1",
                        announced=True)
ck("announced bash command re-sent",
   any(e["t"] == "tool_input" and e.get("replace")
       and "echo hi339" in e["text"] for e in got), str(got))
ck("bash output + result", "hi339" in out
   and any(e["t"] == "tool_result" for e in got))

# --- history persistence: empty think dropped, both bash kept w/ IO ---
mod.provider_find = lambda pid: {"id": pid, "type": "openai"}
def fake_turn(text, prov, cmodel, state, emit):
    emit({"t": "think", "text": ""})
    emit({"t": "think", "text": "   "})
    emit({"t": "think", "text": "real reasoning"})
    for i in (1, 2):  # same command twice = two cards
        emit({"t": "tool", "id": "hb%d" % i, "name": "bash",
              "input": ""})
        emit({"t": "tool_input", "id": "hb%d" % i,
              "text": '{"command":"echo same"}', "replace": True})
        emit({"t": "tool_output", "id": "hb%d" % i, "text": "same\n"})
        emit({"t": "tool_result", "id": "hb%d" % i, "text": "",
              "is_error": False})
    emit({"t": "delta", "text": "answer339"})
    return "answer339"
mod._custom_turn_retry = fake_turn
st = mod.load_state()
st["model"] = "custom:fake/m1"
mod.save_state(st)
seen = []
mod._run_send_turn("run it", seen.append,
                   model_override="custom:fake/m1")
hist = mod.load_state()["history"]
asst = [m for m in hist if m.get("role") == "assistant"][-1]
ck("stored think is real text only",
   asst.get("think") == "real reasoning", repr(asst.get("think")))
ck("stored both bash cards with command+output",
   len(asst.get("tools") or []) == 2
   and all("echo same" in (t.get("input") or "")
           and "same" in (t.get("output") or "")
           for t in asst["tools"]), str(asst.get("tools")))
live = mod.load_state().get("live_events") or []
ck("live replay has no empty think",
   not any(e.get("t") == "think" and not (e.get("text") or "").strip()
           for e in live))

print("FAILS:", json.dumps(fails))
raise SystemExit(1 if fails else 0)
