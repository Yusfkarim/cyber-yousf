#!/usr/bin/env python3
"""3.36: genuine OpenCode limit during thinking/streaming must STOP
the spinner and show the VPN card. 3.35 missed real shapes:
- session.status retry (OpenCode internal retry on limit) ignored
  -> thinking spun forever, no terminal state ever emitted
- retry part error payload ignored (only 'retrying...' step)
- session.error with missing sessionID ignored (exact-match only)
- error shapes: data.responseBody JSON, err.message, nested
  error.message, status/status_code/code, RateLimitError names
- uncertain-word veto: 'connection/empty/abort/502' in the same
  payload vetoed a real rate-limit/quota message
- bare HTTP 429 status from OpenCode, 402/403 quota bodies,
  'exceeded your limit', 'free tier limit', 'out of credits' etc.
- prompt_async HTTP error lost status/name; raw error emitted
  before the VPN card
- limit text inside the (partial) reply never classified
- empty stream whose assistant message carries info.error
- no watchdog poll: a missed SSE terminal event = infinite wait
Fix: widen detection (limit evidence always wins), extract every
error shape, handle retry/status/error events immediately + abort
OpenCode internal retry, 10s watchdog poll of session status +
messages (terminal evidence ends the turn; busy keeps waiting),
frontend stops spinner on vpn_alert/done immediately.
Negatives kept: timeout/kill/empty-without-evidence/overloaded/
stream-drop still auto-recover with NO VPN alert.
"""
import pathlib, re, shutil

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
C = ROOT / "app/assets/claude-chat.py"
s = C.read_text(encoding="utf-8")
orig = s

def rep(old, new, n=1):
    global s
    assert s.count(old) >= n, "anchor missing: %r" % old[:120]
    s = s.replace(old, new, n)

# ---- 1. widen genuine-limit detection + extractors ----
new_funcs = '''def is_genuine_oc_limit(msg, status=0, name=""):
    """3.36 widened: ANY real limit evidence counts. Quota/usage/
    free/daily/credits evidence always wins, even if the same
    payload also says connection/empty/abort/502 (3.35 veto bug).
    Rate-limit wording / HTTP 429 from OpenCode is a verified
    rate limit unless it is really overloaded/timeout/kill.
    Timeout/kill/empty-without-evidence/overloaded/stream-drop
    stay uncertain -> auto-recover, NO VPN alert."""
    raw = ((msg or "") + " " + (name or "")).lower()
    t = raw.replace("_", " ").replace("-", " ")
    compact = re.sub(r"[^a-z0-9]", "", raw)
    try:
        status = int(status or 0)
    except Exception:
        status = 0
    quota = (
        "quota exceeded", "quota exhausted", "quota reached",
        "quota limit", "insufficient quota", "exceeded your quota",
        "exceeded your current quota", "usage limit", "usage exceeded",
        "free usage exceeded", "free usage limit", "free tier limit",
        "free plan limit", "daily limit", "monthly limit",
        "hourly limit", "weekly limit", "limit reached",
        "limit exceeded", "reached your limit", "reached the limit",
        "exceeded your limit", "exceeded the limit",
        "hit your limit", "hit the limit", "you have reached",
        "allowance exceeded", "credits exhausted", "credits depleted",
        "out of credits", "no credits", "insufficient credits",
        "insufficient balance", "credit balance is too low",
        "balance is too low", "billing limit", "spending limit",
        "plan limit", "request limit exceeded", "token limit reached",
        "tokens per minute", "tokens per day", "requests per minute",
        "requests per day", "limit resets", "limit will reset",
        "exhausted your", "quotaexceeded", "insufficientquota",
        "usagelimit", "limitexceeded", "creditexhausted")
    if any(k in t or k in compact for k in quota):
        # 'you have reached' alone is too weak; needs limit/quota
        if "you have reached" in t and not (
                "limit" in t or "quota" in t or "maximum" in t):
            pass
        else:
            return True
    if status == 402 and any(k in t for k in (
            "quota", "credit", "billing", "limit", "balance",
            "payment", "plan")):
        return True
    if status == 403 and any(k in t for k in (
            "quota", "limit", "rate", "credit", "usage")):
        return True
    uncertain = ("timeout", "timed out", "killed", "overloaded",
                 "overload", "background kill", "was killed")
    rate = ("rate limit", "ratelimit", "too many requests",
            "rate exceeded", "request rate", "throttl")
    if any(k in t or k in compact for k in rate):
        return not any(k in t for k in uncertain)
    if status == 429:
        return not any(k in t for k in uncertain)
    if "limit" in t and any(k in t for k in (
            "try again", "reset", "upgrade", "exceeded", "reached",
            "exhausted", "free", "daily", "monthly")):
        return not any(k in t for k in uncertain)
    return False

def extract_oc_error(err):
    """3.36: every OpenCode/provider error shape -> (msg,name,status).
    Handles err.data.message, err.message, nested error.message,
    data.responseBody/body JSON strings, statusCode/status/
    status_code/code, cause chains, plain strings."""
    msgs, names, status = [], [], [0]
    def walk(x, depth=0):
        if depth > 6 or x is None:
            return
        if isinstance(x, str):
            xs = x.strip()
            if xs.startswith("{") or xs.startswith("["):
                try:
                    walk(json.loads(xs), depth + 1)
                    return
                except Exception:
                    pass
            if xs and xs not in msgs:
                msgs.append(xs)
            return
        if isinstance(x, list):
            for i in x[:8]:
                walk(i, depth + 1)
            return
        if not isinstance(x, dict):
            return
        for k in ("statusCode", "status_code", "status", "code",
                  "httpStatus", "http_status"):
            v = x.get(k)
            if isinstance(v, int) and 100 <= v <= 599 and not status[0]:
                status[0] = v
            elif isinstance(v, str) and v.isdigit() and not status[0]:
                if 100 <= int(v) <= 599:
                    status[0] = int(v)
        nm = x.get("name") or x.get("type") or x.get("errorType")
        if isinstance(nm, str) and nm and nm not in names:
            names.append(nm)
        for k in ("message", "detail", "description", "reason",
                  "error_description", "title"):
            v = x.get(k)
            if isinstance(v, str) and v.strip() and v.strip() not in msgs:
                msgs.append(v.strip())
        for k in ("data", "error", "cause", "responseBody", "body",
                  "response", "payload", "info"):
            if k in x:
                walk(x.get(k), depth + 1)
    walk(err)
    msg = " | ".join(m for m in msgs if m)[:1500]
    name = " ".join(names)[:200]
    if not msg:
        msg = name or "OpenCode error"
    return msg, name, status[0]

def limit_text_in_reply(text):
    """Limit wording delivered as the (partial) reply text itself.
    Short provider-style message, or a limit tail after partial
    work. A normal long answer discussing limits is not this."""
    t = (text or "").strip()
    if not t:
        return False
    pats = ("rate limit exceeded", "rate limit reached",
            "usage limit reached", "usage limit exceeded",
            "quota exceeded", "free usage exceeded",
            "too many requests", "limit reached",
            "reached your limit", "credits exhausted",
            "insufficient quota", "daily limit", "free tier limit")
    low = t.lower()
    if len(t) <= 800 and any(p in low for p in pats):
        return True
    tail = low[-400:]
    return (any(p in tail for p in pats) and any(k in tail for k in (
        "try again", "reset", "upgrade", "later", "vpn")))

'''
s2 = re.sub(r'def is_genuine_oc_limit\(msg, status=0, name=""\):.*?\n\ndef _handoff_summary',
            new_funcs + 'def _handoff_summary', s, count=1, flags=re.S)
assert s2 != s, "is_genuine replace failed"
s = s2

# ---- 2. bridge: turn_start + abort helper ----
rep('''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0}''',
    '''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0,
              "turn_start": time.time()}
    def abort_oc():
        def _a():
            try:
                oc_request("/session/%s/abort" % sid, {}, timeout=10)
            except Exception:
                pass
        threading.Thread(target=_a, daemon=True).start()
    def set_error(err):
        _m, _n, _st = extract_oc_error(err)
        result["error"] = redact(_m)[:1500]
        result["error_name"] = _n
        result["error_status"] = _st
        done.set()''')

# ---- 3. message.updated error: every shape ----
rep('''                if info.get("error") and info.get("sessionID") == sid:
                    err = info["error"]
                    msg = (err.get("data") or {}).get("message") or err.get("name") or "error"
                    result["error"] = redact(str(msg))[:1000]
                    result["error_name"] = str(err.get("name") or "")
                    result["error_status"] = int(
                        (err.get("data") or {}).get("statusCode") or 0)
                    done.set()  # 3.27: never wait 900s after an error''',
    '''                if info.get("error"):
                    set_error(info["error"])  # 3.36: any shape, stop now''')

# ---- 4. retry part error payload ----
rep('''            elif ptype in ("patch", "subtask", "agent", "retry",
                           "compaction", "snapshot"):
                if pid in step_seen:
                    return''',
    '''            elif ptype in ("patch", "subtask", "agent", "retry",
                           "compaction", "snapshot"):
                if ptype == "retry" and part.get("error"):
                    # 3.36: OpenCode retries internally on a limit;
                    # a genuine limit must stop NOW, not spin.
                    _m, _n, _st = extract_oc_error(part["error"])
                    if is_genuine_oc_limit(_m, _st, _n):
                        set_error(part["error"])
                        abort_oc()
                        return
                if pid in step_seen and ptype != "retry":
                    return
                if ptype == "retry":
                    step_seen.discard(pid)''')

# ---- 5. session.error (missing sid ok) + session.status ----
rep('''        elif typ == "session.error":
            if props.get("sessionID") == sid:
                err = props.get("error") or {}
                msg = (err.get("data") or {}).get("message") or err.get("name") or "OpenCode error"
                result["error"] = redact(str(msg))[:1000]
                result["error_name"] = str(err.get("name") or "")
                result["error_status"] = int(
                    (err.get("data") or {}).get("statusCode") or 0)
                done.set()''',
    '''        elif typ == "session.error":
            # 3.36: sessionID may be missing; only another
            # session's error is ignored, never ours.
            if props.get("sessionID") in (None, sid):
                set_error(props.get("error") or props)
        elif typ == "session.status":
            if props.get("sessionID") in (None, sid):
                _stt = props.get("status") or {}
                if isinstance(_stt, str):
                    _stt = {"type": _stt}
                _ty = _stt.get("type") or ""
                if _ty == "retry":
                    _m = str(_stt.get("message") or "")
                    _code = _stt.get("statusCode") or _stt.get("status") or 0
                    if is_genuine_oc_limit(_m, _code, str(_stt.get("name") or "")):
                        # genuine limit: stop spinner/thinking NOW
                        set_error({"message": _m or "rate limit",
                                   "statusCode": _code})
                        abort_oc()
                    elif _m:
                        emit({"t": "wait", "text": redact(_m)[:300]})
                elif _ty == "idle":
                    for pid in list(part_full):
                        emit_part_text(pid, force=True)
                    done.set()''')

# idle with missing sid too
rep('''        elif typ == "session.idle":
            if props.get("sessionID") == sid:''',
    '''        elif typ == "session.idle":
            if props.get("sessionID") in (None, sid):''')

# ---- 6. prompt_async HTTP error keeps status/name, no raw emit ----
rep('''            state["_last_error"] = (_ebody or ("HTTP %s" % e.code))
            if classify_limit(state["_last_error"], e.code) != "rollover":
                emit({"t": "error",
                      "text": "OpenCode \u0647\u06d5\u06b5\u06d5\u06cc \u062f\u0627 (HTTP %s) %s"
                              % (e.code, redact(_ebody)[:300])})
            return result["text"]''',
    '''            _m, _n, _st = extract_oc_error(_ebody)
            state["_last_error"] = (_m if _ebody else
                                    ("HTTP %s" % e.code))
            state["_last_error_name"] = _n
            state["_last_error_status"] = e.code or _st
            state["_last_error_kind"] = None
            if classify_limit(state["_last_error"], e.code) != "rollover" \\
                    and not is_genuine_oc_limit(
                        state["_last_error"], e.code, _n):
                emit({"t": "error",
                      "text": "OpenCode \u0647\u06d5\u06b5\u06d5\u06cc \u062f\u0627 (HTTP %s) %s"
                              % (e.code, redact(_ebody)[:300])})
            return result["text"]''')
rep('''        except Exception as e:
            emit({"t": "error", "text": "\u067e\u0631\u062f\u06cc OpenCode \u0647\u06d5\u06b5\u06d5\u06cc \u062f\u0627: " + redact(str(e))[:500]})
            return result["text"]''',
    '''        except Exception as e:
            state["_last_error"] = redact(str(e))[:1000]
            state["_last_error_name"] = ""
            state["_last_error_status"] = 0
            state["_last_error_kind"] = "empty"
            emit({"t": "error", "text": "\u067e\u0631\u062f\u06cc OpenCode \u0647\u06d5\u06b5\u06d5\u06cc \u062f\u0627: " + redact(str(e))[:500]})
            return result["text"]''')

# ---- 7. watchdog poll in wait loop ----
rep('''    _hb = time.time()
    while not done.wait(1):''',
    '''    _hb = time.time()
    _poll_at = time.time()
    while not done.wait(1):''')
rep('''        idle = time.time() - result["last_activity"]''',
    '''        idle = time.time() - result["last_activity"]
        # 3.36 watchdog: spinner tied to real activity. Every 10s
        # of silence ask OpenCode directly: retry-with-limit,
        # message error, completed or idle all END the turn (a
        # missed SSE terminal event can never spin forever);
        # busy = real work, keep waiting however long it takes.
        if idle > 8 and time.time() - _poll_at > 10:
            _poll_at = time.time()
            try:
                _, _sts = oc_request("/session/status", timeout=5)
                _sv = (_sts or {}).get(sid) if isinstance(_sts, dict) else None
                if isinstance(_sv, dict) and _sv.get("type") == "retry":
                    _m = str(_sv.get("message") or "")
                    _code = _sv.get("statusCode") or _sv.get("status") or 0
                    if is_genuine_oc_limit(_m, _code):
                        result["error"] = redact(_m or "rate limit")[:1500]
                        result["error_status"] = int(_code or 0)
                        abort_oc()
                        break
                _, _msgs = oc_request("/session/%s/message" % sid,
                                      timeout=5)
                _terminal = False
                for _mm in _msgs or []:
                    _info = _mm.get("info") or {}
                    if _info.get("role") != "assistant":
                        continue
                    _created = ((_info.get("time") or {}).get("created")
                                or 0) / 1000.0
                    if _created and _created < result["turn_start"] - 5:
                        continue
                    if _info.get("id") == prev_assistant_id:
                        continue
                    if _info.get("error"):
                        _m, _n, _st = extract_oc_error(_info["error"])
                        result["error"] = redact(_m)[:1500]
                        result["error_name"] = _n
                        result["error_status"] = _st
                        _terminal = True
                        break
                    if ((_info.get("time") or {}).get("completed")
                            or _info.get("finish")):
                        _terminal = True
                        break
                if _terminal:
                    break
                if isinstance(_sv, dict) and _sv.get("type") == "idle":
                    break
            except Exception:
                pass''')

# ---- 8. no raw error emit before VPN card ----
rep('''        if classify_limit(result["error"]) != "rollover" and \\
                not result["error"].startswith("OpenCode returned"):
            emit({"t": "error", "text": result["error"]})''',
    '''        if classify_limit(result["error"]) != "rollover" and \\
                not is_genuine_oc_limit(result["error"],
                                        result.get("error_status") or 0,
                                        result.get("error_name") or "") and \\
                not result["error"].startswith("OpenCode returned"):
            emit({"t": "error", "text": result["error"]})''')

# ---- 9. reconcile: message error + limit text in reply ----
rep('''    state["_oc_user_msg_id"] = result["oc_user_msg_id"]''',
    '''    # 3.36: empty/partial stream whose assistant message carries
    # info.error, or limit wording as the reply text itself.
    if (not result["error"] or str(result["error"]).startswith(
            "OpenCode returned")) and not _current["stopped"]:
        try:
            _, _msgs2 = oc_request("/session/%s/message" % sid,
                                   timeout=10)
            for _mm in _msgs2 or []:
                _info = _mm.get("info") or {}
                if _info.get("role") != "assistant":
                    continue
                _created = ((_info.get("time") or {}).get("created")
                            or 0) / 1000.0
                if _created and _created < result["turn_start"] - 5:
                    continue
                if _info.get("id") == prev_assistant_id:
                    continue
                if _info.get("error"):
                    _m, _n, _st = extract_oc_error(_info["error"])
                    result["error"] = redact(_m)[:1500]
                    result["error_name"] = _n
                    result["error_status"] = _st
                    state["_last_error"] = result["error"]
                    state["_last_error_name"] = _n
                    state["_last_error_status"] = _st
                    state["_last_error_kind"] = None
                    break
        except Exception:
            pass
    if not result["error"] and limit_text_in_reply(result["text"]):
        result["error"] = result["text"].strip()[:1500]
        state["_last_error"] = result["error"]
        state["_last_error_name"] = ""
        state["_last_error_status"] = 0
    state["_oc_user_msg_id"] = result["oc_user_msg_id"]''')

# ---- 10. caller: limit text in reply is genuine too ----
rep('''                genuine = is_genuine_oc_limit(oc_err, oc_status,
                                              oc_name)''',
    '''                genuine = is_genuine_oc_limit(oc_err, oc_status,
                                              oc_name) or \\
                    limit_text_in_reply(reply)''')

# ---- 11. frontend: stop spinner immediately on vpn/done ----
rep("""     else if(ev.t==='vpn_alert'){thinkDone();finishSeg();cur=null;acc='';""",
    """     else if(ev.t==='vpn_alert'){thinkDone();finishSeg();cur=null;acc='';stopSpin();setBusy(false);""")
rep("""    else if(ev.t==='wait'){status.textContent=ev.text}""",
    """    else if(ev.t==='wait'){status.textContent=ev.text}
    else if(ev.t==='done'){thinkDone();stopSpin()}""")

rep('<span class="dim">v3.35</span>', '<span class="dim">v3.36</span>')
rep('print("claude-chat 3.35 on', 'print("claude-chat 3.36 on')

# ---- 12. top-level exception still ends the turn ----
rep('''    except Exception as e:
        try:
            emit({"t": "error", "text": redact(str(e))[:500]})
        except Exception:
            pass''',
    '''    except Exception as e:
        try:
            emit({"t": "error", "text": redact(str(e))[:500]})
            emit({"t": "done", "model": None})
        except Exception:
            pass''')

assert s != orig
_bak = ROOT / "backup-336"
_bak.mkdir(exist_ok=True)
shutil.copy2(C, _bak / "claude-chat.py.bak-3.35")
C.write_text(s, encoding="utf-8")

# version bumps
for rel, pairs in (
        ("app/AndroidManifest.xml",
         [('versionCode="56"', 'versionCode="57"'),
          ('versionName="3.35"', 'versionName="3.36"')]),
        ("build.sh", [("cyber-yousf-3.35.apk", "cyber-yousf-3.36.apk")]),
):
    p = ROOT / rel
    t = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert a in t, (rel, a)
        t = t.replace(a, b)
    p.write_text(t, encoding="utf-8")

# README section
rp = ROOT / "README.md"
rt = rp.read_text(encoding="utf-8")
sec = """## v3.36 (2026-12-22) - genuine limit during thinking shows VPN
- Root cause: OpenCode limit shapes were missed (session.status
  retry / retry-part error ignored, session.error without
  sessionID ignored, nested/responseBody error shapes, uncertain
  words vetoing real quota text, bare 429, limit text in reply),
  so thinking spun forever and the VPN card never showed.
- Fix: widened genuine-limit detection (limit evidence wins),
  every error shape extracted, retry/status/error events stop the
  turn immediately + abort OpenCode internal retry, 10s watchdog
  poll of session status/messages (busy keeps waiting, terminal
  evidence ends it), spinner stops on vpn_alert/done at once.
- Negatives kept: timeout/kill/empty-without-evidence/overloaded/
  stream-drop auto-recover silently, NO VPN alert. VPN card,
  notification, pending work and resume word unchanged.

"""
assert "## v3.35" in rt and "## v3.36" not in rt
rp.write_text(rt.replace("## v3.35", sec + "## v3.35", 1),
              encoding="utf-8")
print("PATCH 3.36 OK")
