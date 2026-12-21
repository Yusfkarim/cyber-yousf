#!/usr/bin/env python3
"""3.27b: OpenCode free-model no-reply can never be silent.
Audit findings fixed:
- event stream dying / session.idle with no text / no events at all
  returned empty text with NO error shown (silent no-reply).
- message.updated error without session.idle waited up to 900s.
- prompt_async HTTP error body (limit shape) was discarded.
Now: activity watchdog, error finishes the turn, HTTP body classified,
empty reply always emits a clean named-cause message; limit shapes
trigger stop -> new seeded session -> ready. /oc-check self-check."""
import io, os
ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)
p = "app/assets/claude-chat.py"
s = io.open(p, encoding="utf-8").read()
def rep(old, new):
    global s
    assert old in s, "ANCHOR MISSING: %r" % old[:120]
    s = s.replace(old, new, 1)

# track activity + finish on message error
rep('''    done = threading.Event()
    result = {"text": "", "error": None, "oc_user_msg_id": None}''',
    '''    done = threading.Event()
    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False}''')
rep('''    def handle_event(ev):
        typ = ev.get("type") or ""''',
    '''    def handle_event(ev):
        result["last_activity"] = time.time()
        result["saw_event"] = True
        typ = ev.get("type") or ""''')
rep('''                if info.get("error"):
                    err = info["error"]
                    msg = (err.get("data") or {}).get("message") or err.get("name") or "error"
                    result["error"] = redact(str(msg))[:1000]''',
    '''                if info.get("error"):
                    err = info["error"]
                    msg = (err.get("data") or {}).get("message") or err.get("name") or "error"
                    result["error"] = redact(str(msg))[:1000]
                    done.set()  # 3.27: never wait 900s after an error''')

# prompt_async HTTP error: keep body for limit classification
rep('''        except urllib.error.HTTPError as e:
            if e.code == 404 and attempt == 1:''',
    '''        except urllib.error.HTTPError as e:
            try:
                _ebody = e.read().decode("utf-8", "replace")[:1000]
            except Exception:
                _ebody = ""
            if e.code == 404 and attempt == 1 and \\
                    classify_limit(_ebody, e.code) is None:''')
rep('''            state["_last_error"] = "HTTP %s" % e.code
            emit({"t": "error", "text": "OpenCode هەڵەی دا (HTTP %s)" % e.code})
            return result["text"]''',
    '''            state["_last_error"] = (_ebody or ("HTTP %s" % e.code))
            if classify_limit(state["_last_error"], e.code) != "rollover":
                emit({"t": "error",
                      "text": "OpenCode هەڵەی دا (HTTP %s) %s"
                              % (e.code, redact(_ebody)[:300])})
            return result["text"]''')

# watchdog + never-silent empty reply
rep('''    deadline = time.time() + 900
    while not done.wait(1):''',
    '''    deadline = time.time() + 900
    while not done.wait(1):
        if not result["text"] and \\
                time.time() - result["last_activity"] > 180:
            result["error"] = result["error"] or (
                "OpenCode timeout: no reply for 180s "
                "(model may be limited or stuck)")
            emit({"t": "error", "text": "OpenCode وەڵامی نەدا "
                  "(180 چرکە بێدەنگ بوو) — لەوانەیە مۆدێلەکە گەیشتبێتە "
                  "سنوور یان وەستابێت. مۆدێلێکی تر تاقی بکەرەوە."})
            try:
                oc_request("/session/%s/abort" % sid, {}, timeout=10)
            except Exception:
                pass
            break''')
rep('''    state["_last_error"] = result["error"]''',
    '''    if not result["text"] and not result["error"] and \\
            not _current["stopped"]:
        # 3.27: silent no-reply is impossible - always name the cause
        result["error"] = ("OpenCode returned no reply "
                           "(empty session end; free model may be "
                           "limited)")
        emit({"t": "error", "text": "OpenCode هیچ وەڵامێکی نەدا — "
              "لەوانەیە مۆدێلە خۆڕاییەکە گەیشتبێتە سنوور. "
              "مۆدێلێکی تر هەڵبژێرە یان کەمێک چاوەڕێ بکە."})
    state["_last_error"] = result["error"]''')

# ensure_opencode failure also recorded for classification/reporting
rep('''    if not ensure_opencode(wait=180, emit=emit):
        emit({"t": "error",''',
    '''    if not ensure_opencode(wait=180, emit=emit):
        state["_last_error"] = "OpenCode not running"
        emit({"t": "error",''')

# /oc-check self-check endpoint
rep('''        elif self.path == "/health":''',
    '''        elif self.path == "/oc-check":
            _ok = oc_health(2.5)
            _models = []
            _err = ""
            if _ok:
                try:
                    _models = fetch_oc_free_models()
                except Exception as e:
                    _err = redact(str(e))[:300]
            self._send(200, json.dumps(
                {"opencode_running": _ok,
                 "free_models": len(_models),
                 "auto_continue": ac_enabled(),
                 "error": _err,
                 "note": ("OpenCode ناوخۆیی کاردەکات، %d مۆدێلی خۆڕایی"
                          % len(_models)) if _ok else
                         "OpenCode ناوخۆیی کار ناکات — تابـی OpenCode "
                         "بکەرەوە یان Restart دابگرە"},
                ensure_ascii=False))
        elif self.path == "/health":''')
io.open(p, "w", encoding="utf-8").write(s)
print("PATCH 3.27b OK")
