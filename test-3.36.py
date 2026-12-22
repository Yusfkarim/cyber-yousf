#!/usr/bin/env python3
"""3.36 tests: genuine OpenCode limit during thinking/streaming
must stop + VPN card; every shape + negatives; bridge simulation
with fake OpenCode SSE/HTTP; caller VPN/pending; watchdog poll."""
import importlib.util, io, json, os, pathlib, sys, tempfile
import threading, time, urllib.error

ROOT = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))
fails = []
def ck(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

c = (ROOT / "app/assets/claude-chat.py").read_text()
x = (ROOT / "app/AndroidManifest.xml").read_text()
ck("version 3.36/57", 'versionName="3.36"' in x and 'versionCode="57"' in x)
ck("vpn stops spinner", "stopSpin();setBusy(false)" in c)
ck("done stops spinner", "ev.t==='done'){thinkDone();stopSpin()}" in c)
ck("watchdog poll", "/session/status" in c and "3.36 watchdog" in c)
ck("retry status handled", 'typ == "session.status"' in c)
ck("copy btn kept", "addCopyBtn" in c)
ck("question card kept", "questionCard" in c)
ck("vpn card kept", ".vpnalert" in c and "CyberVazir" in c)

tmp = tempfile.mkdtemp(prefix="cyber336-")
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
G = mod.is_genuine_oc_limit

# ---- genuine shapes (incl. previously missed) ----
genuine = [
    ("rate limit exceeded", "Rate limit exceeded, try again later", 429, ""),
    ("bare 429 status", "HTTP 429", 429, ""),
    ("429 empty body", "", 429, ""),
    ("too many requests", "Too Many Requests", 429, ""),
    ("quota exceeded", "insufficient_quota: quota exceeded", 429, ""),
    ("usage limit reached", "Usage limit reached for free models", 0, ""),
    ("exceeded your limit", "You have exceeded your limit", 0, ""),
    ("free tier limit", "Free tier limit reached", 403, ""),
    ("free usage exceeded", "free usage exceeded", 0, ""),
    ("daily limit", "daily limit reached, resets tomorrow", 0, ""),
    ("out of credits", "You are out of credits", 402, ""),
    ("402 billing", "payment required: billing limit", 402, ""),
    ("403 quota", "forbidden: quota limit", 403, ""),
    ("RateLimitError name", "provider error", 0, "RateLimitError"),
    ("QuotaExceeded name", "error", 0, "QuotaExceededError"),
    ("insufficient_quota name", "", 0, "insufficient_quota"),
    ("veto bug connection+quota",
     "connection reset: quota exceeded", 0, ""),
    ("veto bug empty+rate", "empty response, rate limit exceeded", 0, ""),
    ("veto bug 502+rate", "502 bad gateway: rate limit exceeded", 502, ""),
    ("veto bug abort+usage", "aborted: usage limit reached", 0, ""),
    ("throttled", "request throttled, slow down", 429, ""),
    ("tokens per minute", "tokens per minute exceeded", 429, ""),
    ("limit resets", "limit resets in 2 hours", 0, ""),
    ("allowance", "allowance exceeded for this plan", 0, ""),
    ("credit balance low", "Your credit balance is too low", 0, ""),
    ("hit your limit", "You hit your limit for today", 0, ""),
    ("spending limit", "spending limit reached", 0, ""),
]
for name, msg, st, nm in genuine:
    ck("genuine: " + name, G(msg, st, nm))

# ---- negatives: NO vpn, auto-recover ----
negative = [
    ("timeout", "request timeout after 120s", 0, ""),
    ("timed out", "connection timed out", 0, ""),
    ("kill", "OpenCode backend was killed in background", 0, ""),
    ("empty", "OpenCode returned no reply (empty session end)", 0, ""),
    ("silent", "OpenCode silent for 1800s", 0, ""),
    ("stream drop", "connection reset by peer", 0, ""),
    ("overloaded", "provider overloaded, try again", 529, ""),
    ("overloaded 429 wording", "overloaded: rate limit, retry", 429, ""),
    ("bare limit word", "limit", 0, ""),
    ("502 plain", "502 bad gateway", 502, ""),
    ("503 plain", "503 service unavailable", 503, ""),
    ("500 plain", "internal server error", 500, ""),
    ("not running", "OpenCode not running", 0, ""),
    ("context length", "context length exceeded", 0, ""),
    ("session expired", "session expired", 404, ""),
    ("unknown", "something went wrong", 500, ""),
    ("empty msg no status", "", 0, ""),
]
for name, msg, st, nm in negative:
    ck("no vpn: " + name, not G(msg, st, nm))

# ---- extract_oc_error shapes ----
shapes = [
    ({"name": "APIError", "data": {"message": "Rate limit exceeded",
     "statusCode": 429}}, 429),
    ({"message": "quota exceeded", "status": 429}, 429),
    ({"error": {"message": "too many requests", "code": 429}}, 429),
    ({"name": "ProviderError", "data": {
        "responseBody": json.dumps({"error": {
            "message": "free usage exceeded", "type": "rate_limit"}}),
        "statusCode": 429}}, 429),
    ({"data": {"message": "usage limit reached",
     "status_code": "429"}}, 429),
    ("Rate limit exceeded", 0),
    ({"cause": {"message": "daily limit reached"}}, 0),
]
for i, (err, st) in enumerate(shapes):
    m, n, s = mod.extract_oc_error(err)
    ck("extract shape %d genuine" % i, G(m, s, n) and s == st)

# ---- limit text in reply ----
ck("limit text short", mod.limit_text_in_reply(
    "Rate limit exceeded. Please try again later."))
ck("limit text tail", mod.limit_text_in_reply(
    "partial work done. " * 80 +
    "Usage limit reached, try again later."))
ck("normal answer not limit text", not mod.limit_text_in_reply(
    "Here is how rate limits work in APIs: " + "explanation. " * 100))
ck("empty reply not limit", not mod.limit_text_in_reply(""))

# ---- bridge simulation with fake OpenCode ----
mod.ensure_opencode = lambda wait=60, emit=None: True
mod.oc_health = lambda timeout=2.5: True
real_urlopen = mod.urllib.request.urlopen

class FakeResp:
    def __init__(self, lines, hang=0):
        self.lines = lines; self.hang = hang
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __iter__(self):
        for l in self.lines:
            yield (l + "\n").encode()
        if self.hang:
            time.sleep(self.hang)
            yield b"data: {\"type\":\"ping\"}\n"

def ev(typ, props):
    return "data: " + json.dumps({"type": typ, "properties": props})

def think_ev():
    return [ev("message.updated", {"info": {
                "id": "msg1", "sessionID": "ses1", "role": "assistant"}}),
            ev("message.part.updated", {"part": {
                "id": "p1", "sessionID": "ses1", "messageID": "msg1",
                "type": "reasoning", "text": "thinking hard"}})]

def run_bridge(name, events, msgs_after=None, prompt_exc=None,
               status_map=None, hang=0, health=True):
    state = {"oc_session_id": "ses1", "history": [], "model": "x"}
    evs = []
    calls = {"abort": 0, "prompt": 0}
    now_ms = int(time.time() * 1000)
    def fake_oc(path, data=None, timeout=30):
        if path.endswith("/abort"):
            calls["abort"] += 1; return 200, {}
        if path == "/session/status":
            return 200, status_map or {}
        if path.endswith("/prompt_async"):
            calls["prompt"] += 1
            if prompt_exc:
                raise prompt_exc
            return 204, None
        if path.endswith("/message"):
            if calls["prompt"] == 0:
                return 200, [{"info": {"id": "prev1",
                                       "role": "assistant"}}]
            out = []
            for m in msgs_after or []:
                mm = json.loads(json.dumps(m))
                mm["info"].setdefault("time", {"created": now_ms})
                out.append(mm)
            return 200, out
        return 200, {}
    mod.oc_request = fake_oc
    mod.oc_health = lambda timeout=2.5: health
    mod.urllib.request.urlopen = lambda req, timeout=120: FakeResp(
        events, hang)
    mod._current["stopped"] = False
    t0 = time.time()
    reply = mod.bridge_turn("do the task", "free-1", state, evs.append)
    dt = time.time() - t0
    mod._current["stopped"] = True
    err = state.get("_last_error")
    genuine = G(err, state.get("_last_error_status") or 0,
                state.get("_last_error_name") or "") or \
        mod.limit_text_in_reply(reply)
    print("  [%s] dt=%.1fs reply=%r err=%r genuine=%s abort=%d"
          % (name, dt, reply[:60], str(err)[:80], genuine,
             calls["abort"]))
    return reply, err, genuine, evs, dt, calls, state

# 1 limit during thinking: session.status retry
r = run_bridge("status-retry-limit", think_ev() + [
    ev("session.status", {"sessionID": "ses1", "status": {
        "type": "retry", "attempt": 1,
        "message": "Rate limit exceeded, try again in 1h",
        "next": 9999999999999}})])
ck("bridge status-retry genuine+fast+abort",
   r[2] and r[4] < 8 and r[5]["abort"] >= 1)
ck("bridge thinking was emitted", any(e.get("t") == "think" for e in r[3]))

# 2 session.error without sessionID, nested responseBody
r = run_bridge("session-error-nosid", think_ev() + [
    ev("session.error", {"error": {"name": "APIError", "data": {
        "responseBody": json.dumps({"error": {
            "message": "free usage exceeded"}}),
        "statusCode": 429}}})])
ck("bridge session.error nosid genuine", r[2] and r[4] < 8)

# 3 message.updated error RateLimitError
r = run_bridge("msg-error", think_ev() + [
    ev("message.updated", {"info": {
        "id": "msg1", "sessionID": "ses1", "role": "assistant",
        "error": {"name": "RateLimitError",
                  "data": {"message": "provider error",
                           "statusCode": 429}}}})])
ck("bridge message error genuine", r[2] and r[4] < 8)

# 4 retry part error during thinking
r = run_bridge("retry-part", think_ev() + [
    ev("message.part.updated", {"part": {
        "id": "p2", "sessionID": "ses1", "messageID": "msg1",
        "type": "retry", "attempt": 1,
        "error": {"name": "APIError", "data": {
            "message": "Usage limit reached", "statusCode": 429}}}})])
ck("bridge retry part genuine+abort", r[2] and r[5]["abort"] >= 1)

# 5 prompt_async HTTP 429
exc = urllib.error.HTTPError(
    "http://x", 429, "Too Many Requests", {},
    io.BytesIO(b'{"error":{"message":"Too Many Requests"}}'))
r = run_bridge("prompt-http-429", think_ev(), prompt_exc=exc)
ck("bridge prompt 429 genuine+status kept",
   r[2] and r[6].get("_last_error_status") == 429)
ck("bridge prompt 429 no raw error emit",
   not any(e.get("t") == "error" for e in r[3]))

# 6 empty stream, assistant message carries info.error
r = run_bridge("empty-with-msg-error", think_ev() + [
    ev("session.idle", {"sessionID": "ses1"})],
    msgs_after=[{"info": {"id": "msg1", "role": "assistant",
                          "error": {"name": "APIError", "data": {
                              "message": "quota exceeded",
                              "statusCode": 429}}}, "parts": []}])
ck("bridge empty+msg error genuine", r[2])

# 7 limit text as reply after partial
r = run_bridge("limit-text-reply", [
    ev("message.updated", {"info": {"id": "msg1",
        "sessionID": "ses1", "role": "assistant"}}),
    ev("message.part.updated", {"part": {
        "id": "p1", "sessionID": "ses1", "messageID": "msg1",
        "type": "text",
        "text": "Rate limit exceeded. Please try again later."}}),
    ev("session.idle", {"sessionID": "ses1"})])
ck("bridge limit text reply genuine", r[2])

# 8 partial reply then limit error
r = run_bridge("partial-then-limit", [
    ev("message.updated", {"info": {"id": "msg1",
        "sessionID": "ses1", "role": "assistant"}}),
    ev("message.part.updated", {"part": {
        "id": "p1", "sessionID": "ses1", "messageID": "msg1",
        "type": "text", "text": "partial answer here"}}),
    ev("session.error", {"sessionID": "ses1", "error": {
        "data": {"message": "daily limit reached",
                 "statusCode": 429}}})])
ck("bridge partial kept + genuine",
   "partial answer" in r[0] and r[2])

# 9 negative: overloaded retry then idle empty -> no genuine
r = run_bridge("overloaded-negative", think_ev() + [
    ev("session.status", {"sessionID": "ses1", "status": {
        "type": "retry", "attempt": 1,
        "message": "provider overloaded"}}),
    ev("session.idle", {"sessionID": "ses1"})])
ck("bridge overloaded no genuine", not r[2])

# 10 negative: timeout error
r = run_bridge("timeout-negative", think_ev() + [
    ev("session.error", {"sessionID": "ses1", "error": {
        "data": {"message": "request timeout after 120s"}}})])
ck("bridge timeout no genuine", not r[2] and r[4] < 8)

# 11 negative: empty idle, no evidence -> empty kind
r = run_bridge("empty-negative", think_ev() + [
    ev("session.idle", {"sessionID": "ses1"})])
ck("bridge empty no genuine, kind empty",
   not r[2] and r[6].get("_last_error_kind") == "empty")

# 12 negative: backend killed (health false, empty)
r = run_bridge("kill-negative", think_ev() + [
    ev("session.idle", {"sessionID": "ses1"})], health=False)
ck("bridge kill no genuine, kind kill",
   not r[2] and r[6].get("_last_error_kind") == "kill")

# 13 other session error ignored, ours idles with reply
r = run_bridge("other-session-ignored", [
    ev("session.error", {"sessionID": "OTHER", "error": {
        "data": {"message": "quota exceeded", "statusCode": 429}}}),
    ev("message.updated", {"info": {"id": "msg1",
        "sessionID": "ses1", "role": "assistant"}}),
    ev("message.part.updated", {"part": {
        "id": "p1", "sessionID": "ses1", "messageID": "msg1",
        "type": "text", "text": "real reply"}}),
    ev("session.idle", {"sessionID": "ses1"})])
ck("bridge other session error ignored",
   r[0] == "real reply" and not r[2])

# 14 watchdog: SSE hangs after thinking, status poll says retry-limit
r = run_bridge("watchdog-poll", think_ev(), hang=13,
               status_map={"ses1": {"type": "retry", "attempt": 2,
                           "message": "Rate limit exceeded"}})
ck("bridge watchdog ends hanging thinking genuine",
   r[2] and r[4] < 20)
mod.urllib.request.urlopen = real_urlopen

# ---- caller: VPN card event + pending, negatives ----
def make_session(title, model):
    st = {"session_id": None, "oc_session_id": None, "history": [],
          "model": model, "seed_claude": None, "seed_oc": None,
          "title": title}
    mod.save_state(st)
    return mod.load_state()["id"]

def run_turn(text, sid, model):
    evs = []
    mod._current["stopped"] = False
    mod._run_send_turn(text, evs.append, sid, model)
    return evs

sid_a = make_session("A", "opencode/free-1")
def bridge_partial_limit(text, model_id, state, emit):
    emit({"t": "think", "text": "thinking"})
    state["_last_error"] = "Rate limit exceeded"
    state["_last_error_status"] = 429
    state["_last_error_name"] = "APIError"
    return "partial work"
mod.bridge_turn = bridge_partial_limit
if os.path.exists(tmp + "/alert.json"):
    os.remove(tmp + "/alert.json")
evs = run_turn("task-A", sid_a, "opencode/free-1")
ck("caller partial+limit vpn_alert",
   any(e.get("t") == "vpn_alert" for e in evs))
ck("caller vpn then done",
   [e.get("t") for e in evs][-1] == "done")
ck("caller vpn alert file",
   json.load(open(tmp + "/alert.json"))["type"] == "vpn")
ck("caller restore continue",
   any(e.get("restore_input") == "بەردەوام بە" for e in evs))
ck("caller pending preserved",
   any(v.get("text") for v in mod._job["pending"].values()))

def bridge_timeout(text, model_id, state, emit):
    state["_last_error"] = "request timeout after 120s"
    state["_last_error_status"] = 0
    state["_last_error_name"] = ""
    return ""
mod.bridge_turn = bridge_timeout
os.remove(tmp + "/alert.json")
evs = run_turn("task-timeout", sid_a, "opencode/free-1")
ck("caller timeout no vpn", not any(e.get("t") == "vpn_alert" for e in evs)
   and not os.path.exists(tmp + "/alert.json"))
ck("caller timeout done", [e.get("t") for e in evs][-1] == "done")

print("FAILS:", fails)
sys.exit(1 if fails else 0)
