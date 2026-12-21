#!/usr/bin/env python3
"""3.27 auto-continue (owner-corrected): on limit, STOP, name the limit,
create a new session seeded with full handoff (summary + recent verbatim
+ full transcript archive pointer) WITHOUT sending any message or
triggering a model reply; pending text returns to the input box; show
ready. OpenCode free models included exactly like Claude/custom."""
import io, os, shutil
ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)

def patch(path, pairs, bak):
    if not os.path.exists(path + bak):
        shutil.copy2(path, path + bak)
    s = io.open(path, encoding="utf-8").read()
    for old, new in pairs:
        assert old in s, "ANCHOR MISSING in %s: %r" % (path, old[:120])
        s = s.replace(old, new, 1)
    io.open(path, "w", encoding="utf-8").write(s)
    print("patched", path)

AC = '''
# ---------- v3.27 auto-continue on limit (owner-corrected) ----------
# On a limit: STOP, say which limit appeared, immediately create a NEW
# session seeded with the full handoff (structured summary + recent
# verbatim + pointer to the full verbatim transcript archive) as a
# context/system seed. NO message is sent to the new session, NO model
# reply is triggered, the pending user text returns to the input box,
# and the UI shows ready. Nothing is forgotten: the old session is kept
# and the complete transcript is archived on disk. OpenCode free-model
# sessions are included exactly like Claude/custom paths.
AC_TOGGLE = os.environ.get("CYBER_AUTO_CONTINUE_FILE",
                           "/root/.claude-auto-continue")
HANDOFF_DIR = os.environ.get("CYBER_HANDOFF_DIR", "/root/.claude-handoffs")
AC_NOTICE = {
    "opencode": "لیمیتی OpenCode دەرکەوت",
    "claude": "لیمیتی Claude دەرکەوت",
    "custom": "لیمیتی پرۆڤایدەرەکە دەرکەوت",
}
AC_READY = "ئامادەم"

def ac_enabled():
    try:
        with open(AC_TOGGLE, encoding="utf-8") as f:
            return f.read().strip() not in ("0", "off", "false")
    except Exception:
        return True  # default on

def classify_limit(msg, status=0):
    """'rollover' = session/context ended, move to a new session.
    'transient' = short rate limit, wait and retry the same session.
    None = not a limit error."""
    t = (msg or "").lower()
    rollover = (
        "context length", "context_length", "maximum context",
        "context window", "prompt is too long", "prompt too long",
        "too many tokens", "max_tokens", "maximum tokens",
        "input is too long", "request too large", "413",
        "session expired", "session not found", "no conversation found",
        "conversation too long", "compact", "insufficient_quota",
        "quota exceeded", "quota_exceeded", "billing", "credit balance",
        "usage limit", "limit reached", "reached your limit",
        "exceeded your current quota")
    if any(k in t for k in rollover):
        return "rollover"
    if status == 429 or "rate limit" in t or "rate_limit" in t or \\
            "too many requests" in t or "overloaded" in t:
        return "transient"
    return None

def _handoff_summary(history, pending, reason):
    hist = [m for m in (history or []) if isinstance(m, dict)]
    users = [m.get("text") or "" for m in hist if m.get("role") == "user"]
    assts = [m.get("text") or "" for m in hist
             if m.get("role") == "assistant"]
    alltext = "\\n".join((m.get("text") or "") for m in hist)
    files = sorted(set(re.findall(
        r"(?:/root|/sdcard|/data|~/|app/|workspace/)[\\w./\\-]{3,80}",
        alltext)))[:40]
    cmds = []
    for line in alltext.splitlines():
        ls = line.strip()
        if ls.startswith(("$ ", "curl ", "python3 ", "bash ", "adb ",
                          "pm ", "am ", "cmd ", "settings ", "dumpsys ")):
            cmds.append(ls[:200])
    errors = [l.strip()[:200] for l in alltext.splitlines()
              if re.search(r"(?i)\\b(error|failed|exception|traceback)\\b", l)
              ][:15]
    decisions = [l.strip()[:250] for l in alltext.splitlines()
                 if re.search(r"(?i)(decided|decision|بڕیار|هەڵبژێردرا)", l)
                 ][:15]
    prefs = [u[:250] for u in users
             if re.search(r"(?i)(always|never|هەمیشە|هەرگیز|نامەوێ|دەمەوێ)",
                          u)][:15]
    def block(title, items, empty="-"):
        body = "\\n".join("- " + str(i) for i in items) if items else empty
        return title + ":\\n" + body
    parts = [
        "[HANDOFF from previous session - it hit its limit (%s). "
        "Continue exactly from here; nothing was forgotten.]" % reason,
        block("Goal (first user request)", users[:1]),
        block("User instructions/preferences in this session", prefs),
        block("Decisions", decisions),
        block("Files/paths mentioned or changed", files),
        block("Commands run", cmds[-25:]),
        block("Errors seen", errors),
        block("Current state (last assistant message)",
              [assts[-1][:1500]] if assts else []),
        block("Pending user message (NOT sent yet, user will send it)",
              [pending] if pending else []),
        "Next step: wait for the user message; then continue the work "
        "above without asking to repeat anything.",
    ]
    return "\\n\\n".join(parts)

def _archive_transcript(old, pending, reason, summary):
    """Full verbatim transcript on disk; returns its path."""
    try:
        os.makedirs(HANDOFF_DIR, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(
            HANDOFF_DIR, "%s-%s.md" % (old.get("id") or "session", ts))
        lines = ["# Full verbatim transcript (auto-continue handoff)",
                 "old_session: %s" % old.get("id"),
                 "title: %s" % (old.get("title") or ""),
                 "reason: %s" % reason, "", "## Summary", summary, "",
                 "## Verbatim history"]
        for m in old.get("history") or []:
            lines.append("\\n### %s\\n%s" % (m.get("role") or "?",
                                            m.get("text") or ""))
        if pending:
            lines.append("\\n### pending user message (not sent)\\n%s"
                         % pending)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\\n".join(lines))
        return path
    except Exception:
        return ""

def make_rollover(state, pending, reason, backend):
    """Create+activate the new seeded session. Sends NOTHING to any
    model. Returns new state dict, or None if loop guard blocks it."""
    if not ac_enabled():
        return None
    with _store_lock:
        store = load_store()
        now = _now()
        log = [t for t in (store.get("rollover_log") or [])
               if now - t < 3600]
        if len(log) >= 6:
            return None  # loop guard: max 6 rollovers/hour
        old = None
        for x in store["sessions"]:
            if x.get("id") == state.get("id"):
                old = x
                break
        if old is None:
            old = _active(store)
        # pending user text is part of the record, kept verbatim
        hist = list(old.get("history") or [])
        summary = _handoff_summary(hist, pending, reason)
        archive = _archive_transcript(old, pending, reason, summary)
        recent = transcript(hist[-30:])[-24000:]
        seed = (summary + "\\n\\nFull verbatim transcript of the "
                "previous session is archived at: " + (archive or "-") +
                " - read/search that file whenever any detail is "
                "needed; it contains EVERYTHING verbatim.\\n\\n"
                "Recent messages verbatim:\\n" + recent)
        sess = _new_session_obj({
            "title": ((old.get("title") or "دانیشتن")[:60] + " ↪"),
            "pinned": bool(old.get("pinned")),
            "history": (hist + [{
                "id": new_msg_id(), "role": "assistant",
                "text": AC_NOTICE.get(backend, AC_NOTICE["claude"]) +
                        " — جلسەیەکی نوێ دروست کرا و هەموو شتێک "
                        "گوازرایەوە. " + AC_READY,
                "model": state.get("model")}])[-80:],
            "seed_claude": seed, "seed_oc": seed})
        sess["continued_from"] = old.get("id")
        sess["continued_from_title"] = old.get("title") or ""
        sess["handoff_path"] = archive
        sess["seed_custom"] = seed
        store["sessions"].append(sess)  # old session kept, never deleted
        store["active_id"] = sess["id"]
        log.append(now)
        store["rollover_log"] = log
        # OpenCode: create the new session INSIDE local OpenCode now so
        # it is visible in OpenCode itself, seeded as noReply context.
        if backend == "opencode":
            try:
                _, s = oc_request(
                    "/session",
                    {"title": sess["title"]}, timeout=30)
                sess["oc_session_id"] = s["id"]
                chain = store.setdefault("oc_chain", {})
                if old.get("oc_session_id"):
                    chain[s["id"]] = old["oc_session_id"]
                oc_request("/session/%s/prompt_async" % s["id"],
                           {"noReply": True, "parts": [
                               {"type": "text", "text": seed}]},
                           timeout=30)
                sess["seed_oc"] = None  # already seeded in OpenCode
            except Exception:
                pass  # seed_oc remains; bridge seeds on first use
        save_store(store)
        # link record old -> new beside the archive
        try:
            if archive:
                with open(archive + ".json", "w", encoding="utf-8") as f:
                    json.dump({"old_session": old.get("id"),
                               "new_session": sess["id"],
                               "old_oc_session": old.get("oc_session_id"),
                               "new_oc_session": sess.get("oc_session_id"),
                               "backend": backend, "reason": reason,
                               "archive": archive}, f, ensure_ascii=False)
        except Exception:
            pass
        out = dict(sess)
        out["model"] = store.get("model") or state.get("model")
        return out

def rollover_events(state, pending, reason, backend, emit):
    """Stop-notice + new seeded session + ready. No model message."""
    emit({"t": "notice", "text": AC_NOTICE.get(backend,
                                               AC_NOTICE["claude"])})
    new_state = make_rollover(state, pending, reason, backend)
    if new_state is None:
        emit({"t": "error", "text": "سنوورەکە دووبارە دەرکەوت — "
              "بۆ ڕێگریکردن لە لووپ وەستام. کەمێک چاوەڕێ بکە."})
        return None
    emit({"t": "notice",
          "text": "جلسەیەکی نوێ دروست کرا و هەموو شتێک گوازرایەوە. " +
                  AC_READY,
          "restore_input": pending,
          "session_id": new_state.get("oc_session_id") or
                        new_state.get("id")})
    return new_state

'''

pairs = [
    # insert auto-continue module after append_seed
    ('# ---------- v3.23 multi-session store ----------',
     AC + '# ---------- v3.23 multi-session store ----------'),
    # session obj keeps chain fields
    ('''            "seed_claude": src.get("seed_claude"),
            "seed_oc": src.get("seed_oc")}''',
     '''            "seed_claude": src.get("seed_claude"),
            "seed_oc": src.get("seed_oc"),
            "seed_custom": src.get("seed_custom"),
            "continued_from": src.get("continued_from"),
            "continued_from_title": src.get("continued_from_title"),
            "handoff_path": src.get("handoff_path")}'''),
    # save_state persists chain fields
    ('''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc"):''',
     '''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path"):'''),
    # sessions list chain marker
    ('''                     "active": x["id"] == store.get("active_id"),
                     "count": len(x.get("history") or [])})''',
     '''                     "active": x["id"] == store.get("active_id"),
                     "continued_from": x.get("continued_from"),
                     "continued_from_title":
                         x.get("continued_from_title") or "",
                     "count": len(x.get("history") or [])})'''),
    # oc sessions chain marker
    ('''        pins = list(store.get("oc_pins") or [])
        active_oc = _active(store).get("oc_session_id")''',
     '''        pins = list(store.get("oc_pins") or [])
        oc_chain = dict(store.get("oc_chain") or {})
        active_oc = _active(store).get("oc_session_id")'''),
    ('''                     "active": x["id"] == active_oc,
                     "count": 0})''',
     '''                     "active": x["id"] == active_oc,
                     "continued_from": oc_chain.get(x["id"]),
                     "continued_from_title": "OpenCode" if
                         oc_chain.get(x["id"]) else "",
                     "count": 0})'''),
    # bridge: record last error for limit classification
    ('''    if result["error"] and not _current["stopped"]:
        emit({"t": "error", "text": result["error"]})''',
     '''    state["_last_error"] = result["error"]
    if result["error"] and not _current["stopped"]:
        # 3.27: limit errors are handled by the caller (stop + new
        # seeded session + ready), not shown as a raw error here
        if classify_limit(result["error"]) != "rollover":
            emit({"t": "error", "text": result["error"]})'''),
    ('''            emit({"t": "error", "text": "OpenCode هەڵەی دا (HTTP %s)" % e.code})
            return result["text"]''',
     '''            state["_last_error"] = "HTTP %s" % e.code
            emit({"t": "error", "text": "OpenCode هەڵەی دا (HTTP %s)" % e.code})
            return result["text"]'''),
    # custom: seed injection
    ('''    messages = hist + [{"role": "user", "content": text}]''',
     '''    messages = hist + [{"role": "user", "content": text}]
    if state.get("seed_custom"):
        # 3.27 handoff seed: context only, sent with the user first
        # own message in the new session (nothing auto-sent)
        messages = [{"role": "user", "content": state["seed_custom"]},
                    {"role": "assistant", "content": AC_READY}] + messages
        state["seed_custom"] = None'''),
    # UI: notice event + restore input
    ("""    else if(ev.t==='error'){thinkDone();line('err','●',ev.text)}""",
     """    else if(ev.t==='error'){thinkDone();line('err','●',ev.text)}
    else if(ev.t==='notice'){thinkDone();line('sys','✻',ev.text);
     if(ev.restore_input){const inp=document.getElementById('inp');
      if(inp&&!inp.value)inp.value=ev.restore_input}}"""),
    # sessions UI chain marker
    ("""   (r.active?' · <span class="act">ئێستا کراوەیە</span>':'')+'</div>';""",
     """   (r.active?' · <span class="act">ئێستا کراوەیە</span>':'')+
   (r.continued_from?' · ↪ بەردەوامی جلسەی پێشوو':'')+'</div>';"""),
]
patch("app/assets/claude-chat.py", pairs, ".bak-3.26")

# ---- /send handler integration (separate, careful anchors) ----
s = io.open("app/assets/claude-chat.py", encoding="utf-8").read()

# custom path: capture error, rollover without resend
old = '''                reply = ""
                try:
                    reply = custom_turn(text, prov, cmodel, state, emit)
                except ProvError as e:
                    if not _current["stopped"]:
                        emit({"t": "error", "text": e.msg})
                except Exception as e:
                    if not _current["stopped"]:
                        emit({"t": "error",
                              "text": prov_clean_error(prov, str(e))})'''
new = '''                reply = ""
                prov_err = None
                try:
                    reply = custom_turn(text, prov, cmodel, state, emit)
                except ProvError as e:
                    prov_err = e
                    if classify_limit(e.msg, e.status) == "transient" \\
                            and not _current["stopped"]:
                        emit({"t": "wait", "text": "سنووری کاتییە، "
                              "کەمێک چاوەڕێ دەکەم و هەمان جلسە "
                              "دووبارە هەوڵ دەدەمەوە…"})
                        time.sleep(5)
                        try:
                            reply = custom_turn(text, prov, cmodel,
                                                state, emit)
                            prov_err = None
                        except ProvError as e2:
                            prov_err = e2
                except Exception as e:
                    if not _current["stopped"]:
                        emit({"t": "error",
                              "text": prov_clean_error(prov, str(e))})
                if prov_err is not None and not _current["stopped"]:
                    if classify_limit(prov_err.msg,
                                      prov_err.status) == "rollover":
                        # STOP, new seeded session, ready, NO resend
                        ns = rollover_events(state, text, prov_err.msg,
                                             "custom", emit)
                        if ns is not None:
                            emit({"t": "done", "session_id": None,
                                  "model": model})
                            return
                    emit({"t": "error", "text": prov_err.msg})'''
assert old in s; s = s.replace(old, new, 1)

# opencode bridge path
old = '''            if model.startswith("opencode/"):
                # bridge path: bypass FCC, straight to local OpenCode
                reply = bridge_turn(text, model.split("/", 1)[1], state, emit)'''
new = '''            if model.startswith("opencode/"):
                # bridge path: bypass FCC, straight to local OpenCode
                reply = bridge_turn(text, model.split("/", 1)[1], state, emit)
                oc_err = state.pop("_last_error", None)
                if oc_err and classify_limit(oc_err) == "transient" \\
                        and not reply and not _current["stopped"]:
                    emit({"t": "wait", "text": "سنووری کاتیی OpenCodeـە، "
                          "کەمێک چاوەڕێ دەکەم و هەمان جلسە دووبارە "
                          "هەوڵ دەدەمەوە…"})
                    time.sleep(5)
                    reply = bridge_turn(text, model.split("/", 1)[1],
                                        state, emit)
                    oc_err = state.pop("_last_error", None)
                if oc_err and classify_limit(oc_err) == "rollover" \\
                        and not _current["stopped"]:
                    # STOP, new seeded session inside OpenCode itself,
                    # ready, NO message sent, text back in input box.
                    ns = rollover_events(state, text, oc_err,
                                         "opencode", emit)
                    if ns is not None:
                        emit({"t": "done",
                              "session_id": ns.get("oc_session_id"),
                              "model": model})
                        return'''
assert old in s; s = s.replace(old, new, 1)

# claude path: held errors -> rollover without resend
old = '''            for ev in held:
                emit(ev)'''
new = '''            held_text = " ".join(e.get("text") or "" for e in held)
            if classify_limit(held_text + " " +
                              "\\n".join(err_tail)) == "rollover" \\
                    and not ctx["text"] and not _current["stopped"]:
                # STOP, new seeded session (terminal parity: it is the
                # active chat session; next Claude turn creates the new
                # CLI session), ready, NO message sent.
                ns = rollover_events(state, text, held_text[:500],
                                     "claude", emit)
                if ns is not None:
                    emit({"t": "done", "session_id": None,
                          "model": model})
                    return
            for ev in held:
                emit(ev)'''
assert old in s; s = s.replace(old, new, 1)

# proactive: very long history -> rollover before sending
old = '''            state = load_state()
            model = state.get("model") or "gpt-6.1-sol"'''
new = '''            state = load_state()
            model = state.get("model") or "gpt-6.1-sol"
            _hist_chars = sum(len(m.get("text") or "")
                              for m in (state.get("history") or []))
            if ac_enabled() and _hist_chars > 110000:
                _backend = ("opencode" if model.startswith("opencode/")
                            else "custom" if model.startswith("custom:")
                            else "claude")
                emit({"t": "user", "id": new_msg_id()})
                ns = rollover_events(state, text,
                                     "context nearly full (%d chars)"
                                     % _hist_chars, _backend, emit)
                if ns is not None:
                    emit({"t": "done", "session_id": None,
                          "model": model})
                    return'''
assert old in s; s = s.replace(old, new, 1)
io.open("app/assets/claude-chat.py", "w", encoding="utf-8").write(s)
print("patched handler")

# ---- version bump ----
patch("app/AndroidManifest.xml",
      [('android:versionCode="47"', 'android:versionCode="48"'),
       ('android:versionName="3.26"', 'android:versionName="3.27"')],
      ".bak-3.26")
patch("build.sh",
      [("cyber-yousf-3.26.apk", "cyber-yousf-3.27.apk"),
       ("out/cyber-yousf-3.26.apk", "out/cyber-yousf-3.27.apk"),
       ("# v3.26:", "# v3.27:")],
      ".bak-3.26")
print("PATCH 3.27 OK")
