#!/usr/bin/env python3
"""3.42 SPEED. Measured causes (bench-3.42.py, before):
- model round-trip per step dominates (free model, SIM): one
  command per step = one full model call between commands.
- persistence: every non-delta event saved job file AND whole
  state file, each with fsync + full .bak copy (1.5MB state:
  100 saves = 1.116s on Fly fs; worse on phone flash).
- fixed sleeps/polls: 0.3s before prompt, done.wait(1),
  /send poll 0.25s, jobRecover poll 1200ms, SSE reconnect 2s.
- prev-assistant fetch: full /session/message list every turn
  (grows with session) + watchdog refetch every 10s of silence.
Fixes: SPEED_342 batch/parallel/compact-output instruction on
bridge+custom+FAST block; throttled persistence (terminal events
immediate, bak copy at most 10s); event-driven SSE-ready +
condition wake for /send; short polls; prev-id cache; watchdog
message fetch only on idle/retry or 30s; instant fast/do path
for exact simple commands (no model); honest elapsed in spinner.
All 3.41 fixes untouched."""
import pathlib
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p = ROOT / "app/assets/claude-chat.py"
c = p.read_text(encoding="utf-8")
def rep(old, new, n=1):
    global c
    assert c.count(old) == n, (old[:90], c.count(old))
    c = c.replace(old, new)

SPEED = '''
# 3.42 SPEED: batching instruction for free models. Each model
# step is a full round-trip over SIM data, so independent work
# must ride in ONE step, and tool output must stay compact.
SPEED_342 = (
    "SPEED v3.42 (every model step costs a full round-trip): "
    "BATCH independent commands into ONE step - one bash call "
    "joining them with && or ; (parallel with & then wait when "
    "safe), or parallel tool calls in the same step. Never one "
    "small command per step, never re-check/verify after each "
    "command - verify ONCE at the end. Keep tool output compact: "
    "pipe through head -c 3000 / tail / grep / wc; save full "
    "output to a file and print only the needed lines + path. "
    "Phone screen/shell: ONE /phone/fast/batch or "
    "/phone/fast/shellbatch call per sequence, snapshot "
    "filter=concise or diff=1, no screenshot-per-step. Simple "
    "screen actions: /phone/fast/do. No sleep/poll loops: wait "
    "on a condition (fast/wait, fast/stable) with a timeout. "
    "Think briefly, act in batches, answer short.")
_oc_prev_cache = {}  # 3.42: sid -> last assistant message id

def instant_fast_do(text):
    """3.42 fast path: exact simple screen commands run via
    /phone/fast/do with NO model call. Returns result text or
    None (not instant / failed -> normal model turn)."""
    t = (text or "").strip()
    if not t or len(t) > 120 or "\\n" in t:
        return None
    if os.environ.get("CYBER_FAST_DO") == "0":
        return None
    low = t.lower()
    simple = ("scroll down", "scroll up", "back", "home",
              "recents", "notifications", "snapshot", "again",
              "\\u062e\\u0648\\u0627\\u0631\\u06d5\\u0648\\u06d5",
              "\\u0633\\u06d5\\u0631\\u06d5\\u0648\\u06d5",
              "\\u06af\\u06d5\\u0695\\u06ce\\u0648\\u06d5",
              "\\u0645\\u0627\\u06b5\\u06d5\\u0648\\u06d5",
              "\\u062f\\u06cc\\u0633\\u0627\\u0646")
    arg = ("tap ", "type ", "wait ", "open ",
           "\\u06a9\\u0644\\u06cc\\u06a9 ",
           "\\u0628\\u0646\\u0648\\u0648\\u0633\\u06d5 ",
           "\\u0686\\u0627\\u0648\\u06d5\\u0695\\u06ce \\u0628\\u06a9\\u06d5 ",
           "\\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5 ")
    if low not in simple and not any(
            low.startswith(a) and len(t) > len(a) for a in arg):
        return None
    try:
        r = subprocess.run(
            ["phone", "post", "/phone/fast/do", t],
            capture_output=True, text=True, timeout=20)
        out = (r.stdout or "").strip()
    except Exception:
        return None
    if r.returncode != 0 or not out or "FAIL" in out[:80] \\
            or "not instant" in out.lower()[:120]:
        return None
    return redact(out)[:2000]
'''
rep("def bridge_turn(text, model_id, state, emit):",
    SPEED + "\ndef bridge_turn(text, model_id, state, emit):")

# system prompt: dedupe repeated FAST block + collapse blanks,
# then append SPEED_342 on bridge and custom paths
rep('''            if t:
                return t[:12000]''',
    '''            if t:
                # 3.42: drop a duplicated fast block + blank runs
                # before sending to a free model every step
                marker = "<!-- cyber-v332 -->"
                first = t.find(marker)
                if first >= 0:
                    second = t.find(marker, first + len(marker))
                    if second >= 0:
                        t = t[:second].rstrip()
                t = re.sub(r"\\n{3,}", "\\n\\n", t)
                return t[:12000]''')
rep('''    sys_prompt = claude_system_prompt()
    if sys_prompt:
        body["system"] = sys_prompt''',
    '''    sys_prompt = claude_system_prompt()
    body["system"] = ((sys_prompt + "\\n\\n") if sys_prompt
                      else "") + SPEED_342  # 3.42''')
rep('''    extra = claude_system_prompt()
    return base + ("\\n\\n" + extra if extra else "")''',
    '''    extra = claude_system_prompt()
    return base + ("\\n\\n" + extra if extra else "") \\
        + "\\n\\n" + SPEED_342  # 3.42''')

# SSE-ready event instead of fixed 0.3s sleep; fast reconnect
rep('''    done = threading.Event()''',
    '''    done = threading.Event()
    sse_ready = threading.Event()  # 3.42: event-driven start''')
rep('''                with urllib.request.urlopen(req, timeout=120) as r:
                    for raw in r:''',
    '''                with urllib.request.urlopen(req, timeout=120) as r:
                    sse_ready.set()  # 3.42: subscribed, go now
                    for raw in r:''')
rep('''            time.sleep(2)
    prev_assistant_id = None''',
    '''            time.sleep(0.4)  # 3.42: was 2s reconnect delay
    prev_assistant_id = _oc_prev_cache.get(sid)  # 3.42 cache''')
rep('''    try:
        _, prev_msgs = oc_request("/session/%s/message" % sid, timeout=20)
        for m in prev_msgs or []:
            if (m.get("info") or {}).get("role") == "assistant":
                prev_assistant_id = (m.get("info") or {}).get("id")
                break
    except Exception:
        pass''',
    '''    if not prev_assistant_id:
        # 3.42: full message list only when cache is cold (first
        # turn after restart); it grows with the whole session
        try:
            _, prev_msgs = oc_request(
                "/session/%s/message" % sid, timeout=20)
            for m in prev_msgs or []:
                if (m.get("info") or {}).get("role") == "assistant":
                    prev_assistant_id = (m.get("info")
                                         or {}).get("id")
                    break
        except Exception:
            pass''')
rep('''        th = threading.Thread(target=event_loop, daemon=True)
        th.start()
        time.sleep(0.3)  # let /event subscribe before prompting''',
    '''        sse_ready.clear()
        th = threading.Thread(target=event_loop, daemon=True)
        th.start()
        sse_ready.wait(0.5)  # 3.42: was fixed 0.3s sleep''')
# remember assistant id for next turn cache
rep('''            if info.get("sessionID") == sid and info.get("id"):
                roles[info["id"]] = info.get("role")''',
    '''            if info.get("sessionID") == sid and info.get("id"):
                roles[info["id"]] = info.get("role")
                if info.get("role") == "assistant":
                    _oc_prev_cache[sid] = info["id"]  # 3.42''')
rep("    while not done.wait(1):",
    "    while not done.wait(0.2):  # 3.42: stop/watchdog latency")
# watchdog: message-list fetch only idle/retry or every 30s
rep('''        if idle > 8 and time.time() - _poll_at > 10:
            _poll_at = time.time()''',
    '''        if idle > 8 and time.time() - _poll_at > 10:
            _poll_at = time.time()
            _msg_due = time.time() - _msg_at[0] > 30  # 3.42''')
rep('''    _hb = time.time()
    _poll_at = time.time()''',
    '''    _hb = time.time()
    _poll_at = time.time()
    _msg_at = [0.0]  # 3.42: last full message-list fetch''')
rep('''                _, _msgs = oc_request("/session/%s/message" % sid,
                                      timeout=5)''',
    '''                _busy = isinstance(_sv, dict) and \\
                    _sv.get("type") == "busy"
                if _busy and not _msg_due:
                    _msgs = []  # 3.42: busy = real work, no refetch
                else:
                    _msg_at[0] = time.time()
                    _, _msgs = oc_request(
                        "/session/%s/message" % sid, timeout=5)''')

# persistence: bak copy at most every 10s (both files)
for fname in ("STATE", "JOB_FILE"):
    rep('''        try:
            if os.path.exists(%s):
                with open(%s, "rb") as a, \\
                        open(%s + ".bak", "wb") as b:
                    b.write(a.read())
        except Exception:
            pass''' % (fname, fname, fname),
        '''        try:
            # 3.42: .bak refresh at most every 10s (was a full
            # copy on every event save)
            _bak = %s + ".bak"
            if os.path.exists(%s) and (not os.path.exists(_bak)
                    or time.time() - os.path.getmtime(_bak) > 10):
                with open(%s, "rb") as a, open(_bak, "wb") as b:
                    b.write(a.read())
        except Exception:
            pass''' % (fname, fname, fname))

# job emit: throttle saves, terminal events immediate + wake /send
rep('''_job_lock = threading.Lock()''',
    '''_job_lock = threading.Lock()
_job_cond = threading.Condition(_job_lock)  # 3.42 wake /send''')
rep('''        def emit(ev):
            with _job_lock:
                _job["events"].append(ev)
                if len(_job["events"]) > 3000:
                    del _job["events"][:1000]
                # 3.38: persist continuously - every card event
                # immediately, text deltas at most 0.5s apart
                if ev.get("t") not in ("delta", "think", "ping") \\
                        or time.time() - last_save[0] > 0.5:
                    last_save[0] = time.time()
                    _job_save_locked()''',
    '''        def emit(ev):
            with _job_lock:
                _job["events"].append(ev)
                if len(_job["events"]) > 3000:
                    del _job["events"][:1000]
                _job_cond.notify_all()  # 3.42: event-driven /send
                # 3.42: persist at most 2x/s; terminal/awaiting
                # events immediately. Job current+queue were
                # saved at start, so recovery loses nothing.
                if ev.get("t") in ("done", "error", "stopped",
                                   "vpn_alert", "question",
                                   "permission", "notice") \\
                        or time.time() - last_save[0] > 0.5:
                    last_save[0] = time.time()
                    _job_save_locked()''')
# live save_state: same throttle
rep('''                if ev.get("t") not in ("delta", "think") \\
                        or time.time() - _live_last[0] > 0.25:''',
    '''                if ev.get("t") in ("done", "error", "stopped",
                                   "vpn_alert", "question",
                                   "permission", "notice") \\
                        or time.time() - _live_last[0] > 0.5:
                    # 3.42: was whole-store save per tool event''')
# /send stream: condition wait instead of 0.25s poll
rep('''                time.sleep(0.25)
        except (BrokenPipeError, ConnectionResetError):''',
    '''                with _job_cond:  # 3.42: wake on event, not poll
                    _job_cond.wait(0.5)
        except (BrokenPipeError, ConnectionResetError):''')

# fast path inside turn, after user entry persisted
rep('''        emit({"t": "user", "id": user_entry["id"]})
        if model.startswith("custom:"):''',
    '''        emit({"t": "user", "id": user_entry["id"]})
        _fast = instant_fast_do(text)  # 3.42: no model call
        if _fast is not None:
            emit({"t": "delta", "text": _fast})
            state["history"].append(
                {"id": new_msg_id(), "role": "assistant",
                 "text": _fast, "model": model})
            save_state(state)
            emit({"t": "done", "session_id": None,
                  "model": model})
            return
        if model.startswith("custom:"):''')

# UI: job poll 1200->350, honest elapsed in spinner
rep("}},1200);", "}},350);/*3.42 was 1200ms poll*/")
# spinner elapsed via regex (unicode-safe)
import re as _re
_c2,_n=_re.subn(r'function startSpin\(\)\{','let spinStart=0;\nfunction startSpin(){spinStart=Date.now();',c,count=1)
assert _n==1
c=_c2
_old_tick=[l for l in c.splitlines() if 'spin.textContent=frames' in l]
assert len(_old_tick)==1,_old_tick
_nt=_old_tick[0].replace("};","+Math.max(0,Math.round((Date.now()-spinStart)/1000))+'s'};")
assert _nt!=_old_tick[0]
c=c.replace(_old_tick[0],_nt)

# end-of-turn: was TWO full message-list fetches every turn.
# Skip when SSE already gave text + user id + no error; else
# fetch once and reuse for the error check below.
rep("""    # capture the OpenCode user message id (for a true OC revert)
    try:
        # 3.40: after stop, done must emit now, not after a fetch
        _, msgs = (None, []) if (_current["stopped"]
                                 or result.get("stuck")) else \\
            oc_request("/session/%s/message" % sid, timeout=30)""",
    """    # capture the OpenCode user message id (for a true OC revert)
    _msgs_cache = [None]  # 3.42: one fetch max, reused below
    try:
        # 3.40: after stop, done must emit now, not after a fetch
        # 3.42: SSE-complete turn needs no reconcile fetch at all
        _sse_complete = bool(result["text"]
                             and result.get("oc_user_msg_id")
                             and not result["error"])
        if _current["stopped"] or result.get("stuck") \
                or _sse_complete:
            msgs = []
        else:
            _, msgs = oc_request("/session/%s/message" % sid,
                                 timeout=30)
            _msgs_cache[0] = msgs""")
rep("""        try:
            _, _msgs2 = oc_request("/session/%s/message" % sid,
                                   timeout=10)""",
    """        try:
            # 3.42: reuse the reconcile fetch; only fetch when
            # the turn had an error/empty text (cache empty)
            if _msgs_cache[0] is not None:
                _msgs2 = _msgs_cache[0]
            elif result["text"] and result.get("oc_user_msg_id"):
                _msgs2 = []  # SSE-complete, no error to find
            else:
                _, _msgs2 = oc_request(
                    "/session/%s/message" % sid, timeout=10)""")

rep("v3.41</span>", "v3.42</span>")
rep("claude-chat 3.41 on", "claude-chat 3.42 on")
p.write_text(c, encoding="utf-8")

# MainActivity: append SPEED batch rule to shared FAST block
j = ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java"
s = j.read_text(encoding="utf-8")
old = "never coordinate-first when a node exists. \";"
assert s.count(old) == 1
s = s.replace(old, "never coordinate-first when a node exists. "
    "SPEED v3.42: batch independent commands in ONE step "
    "(one bash with && or ;, parallel & + wait when safe, or "
    "parallel tool calls); verify once at the end, never after "
    "each command; compact output (head -c 3000/tail/grep, full "
    "output to a file + path); no sleep/poll loops, wait on "
    "conditions; think briefly, act in batches, answer short. \";")
j.write_text(s, encoding="utf-8")

m = ROOT / "app/AndroidManifest.xml"
x = m.read_text()
assert 'versionName="3.41"' in x and 'versionCode="62"' in x
m.write_text(x.replace('versionName="3.41"', 'versionName="3.42"')
              .replace('versionCode="62"', 'versionCode="63"'))
b = ROOT / "build.sh"
y = b.read_text()
assert "cyber-yousf-3.41.apk" in y
b.write_text(y.replace("cyber-yousf-3.41.apk", "cyber-yousf-3.42.apk"))
print("patch 3.42 applied")
