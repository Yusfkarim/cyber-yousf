#!/usr/bin/env python3
# Cyber Yousf 3.18: Claude Code terminal-look chat UI (RTL/Kurdish-correct)
# 3.18: LIVE streaming of every step (thinking, tool input forming,
# bash/file tool output as it happens) for Jarvis/FCC, the OpenCode
# free-model bridge and custom providers; per-user-message revert
# button (like OpenCode: confirm dialog, history truncated/forked,
# message text returns to the input box); visible Stop button while
# a turn runs (aborts proc / upstream request / OpenCode session).
# 3.17: embedded Vazirmatn + Noto Naskh Arabic (OFL 1.1) fonts and
# custom provider management (OpenAI-compatible / Anthropic /
# Responses): add/delete/fetch-models/test-all in parallel with
# latency, models in picker, streaming chat + bash tool loop.
# Provider keys live only in a mode-600 private file, always masked.
# + OpenCode free-model bridge.
# ttyd/xterm cannot shape Arabic script (disconnected, reversed letters),
# so this tiny stdlib server serves a WebView page that LOOKS like the
# original Claude Code terminal (dark bg, logo header, > prompt, model
# line, auto-mode line) while the browser does proper bidi shaping with
# a big font. Jarvis models run real Claude Code headless (-p stream-json)
# via FCC; OpenCode free models (opencode/<id>) are bridged to the local
# OpenCode server API (127.0.0.1:4096): model list is refreshed from
# GET /config/providers every time the picker opens, and replies stream
# from GET /event. If OpenCode is not running (Claude-only mode) the
# bridge starts it headless itself. No keys in this file.
import json, os, re, select, signal, socket, subprocess, threading, time, uuid
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("CYBER_CHAT_PORT", "4100"))
FCC_PORT = int(os.environ.get("FCC_PORT", "8082"))
OC_PORT = int(os.environ.get("OPENCODE_PORT", "4096"))
OC_BIN = os.environ.get("CYBER_OPENCODE_BIN", "opencode")
STATE = os.environ.get("CYBER_CHAT_STATE", "/root/.claude-chat-state.json")
CACHE = os.environ.get("CYBER_OC_CACHE", "/root/.claude-chat-oc-models.json")
WORK = os.environ.get("CYBER_CHAT_WORK", "/root/work")
CLAUDE_BIN = os.environ.get("CYBER_CHAT_CLAUDE", "/opt/claude-code/claude")
WRAPPER = "/usr/local/bin/claude-fcc"
OC_BASE = "http://127.0.0.1:%d" % OC_PORT

_lock = threading.Lock()
_current = {"proc": None, "stopped": False, "oc_session": None,
            "resp": None, "stopped_job": None}  # 3.40
_oc_proc = {"proc": None}
_oc_spawn_lock = threading.Lock()
_last_models = {"ts": 0, "oc": None, "source": "", "stale": True}

# load_state/save_state: see v3.23 session store below

def new_msg_id():
    return "m" + uuid.uuid4().hex[:12]

def ensure_ids(s):
    for m in s.get("history") or []:
        if isinstance(m, dict) and not m.get("id"):
            m["id"] = new_msg_id()
    return s

def transcript(history):
    lines = ["[Earlier conversation, kept as context after a revert. "
             "Continue from here; do not repeat it.]"]
    for m in history or []:
        role = "User" if m.get("role") == "user" else "Assistant"
        lines.append("%s: %s" % (role, (m.get("text") or "")[:4000]))
    lines.append("[End of earlier context]")
    return "\n".join(lines)[-14000:]

def append_seed(state, done_backend, user_text, reply):
    # a pending revert-seed for the OTHER backend must also learn the
    # turns that happen meanwhile, or it would go stale
    for key, backend in (("seed_claude", "claude"), ("seed_oc", "oc")):
        if state.get(key) and done_backend != backend:
            extra = "\nUser: %s" % (user_text or "")[:4000]
            if reply:
                extra += "\nAssistant: %s" % reply[:4000]
            state[key] = (state[key].replace(
                "[End of earlier context]", "") + extra +
                "\n[End of earlier context]")[-14000:]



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
    if status == 429 or "rate limit" in t or "rate_limit" in t or \
            "too many requests" in t or "overloaded" in t:
        return "transient"
    return None

# 3.35: VPN alert ONLY for a VERIFIED genuine OpenCode limit while
# using an OpenCode model inside Claude chat. Strict: explicit
# quota/rate-limit payload required. Timeout, background kill, empty
# reply, stream drop, overloaded, 5xx, bare "limit", bare 429 with
# no limit wording = uncertain -> NO alert, auto-recover silently.
VPN_ALERT = {
    "ku": "\u0628\u0695\u06c6 VPN \u062f\u0627\u06af\u06cc\u0631\u0633\u06ce\u0646\u06d5 \u0648 \u0628\u06b5\u06ce \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5",
    "ar": "\u0634\u063a\u0651\u0644 VPN \u0648\u0642\u0644 \u0627\u0633\u062a\u0645\u0631",
    "en": "Turn on VPN and say continue",
}
RESUME_WORDS = ("\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5",
                "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645",
                "\u0627\u0633\u062a\u0645\u0631", "continue", "resume")

def is_resume_word(text):
    t = (text or "").strip().strip(".!\u060c").lower()
    return t in RESUME_WORDS

def is_genuine_oc_limit(msg, status=0, name=""):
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

def _handoff_summary(history, pending, reason):
    hist = [m for m in (history or []) if isinstance(m, dict)]
    users = [m.get("text") or "" for m in hist if m.get("role") == "user"]
    assts = [m.get("text") or "" for m in hist
             if m.get("role") == "assistant"]
    alltext = "\n".join((m.get("text") or "") for m in hist)
    files = sorted(set(re.findall(
        r"(?:/root|/sdcard|/data|~/|app/|workspace/)[\w./\-]{3,80}",
        alltext)))[:40]
    cmds = []
    for line in alltext.splitlines():
        ls = line.strip()
        if ls.startswith(("$ ", "curl ", "python3 ", "bash ", "adb ",
                          "pm ", "am ", "cmd ", "settings ", "dumpsys ")):
            cmds.append(ls[:200])
    errors = [l.strip()[:200] for l in alltext.splitlines()
              if re.search(r"(?i)\b(error|failed|exception|traceback)\b", l)
              ][:15]
    decisions = [l.strip()[:250] for l in alltext.splitlines()
                 if re.search(r"(?i)(decided|decision|بڕیار|هەڵبژێردرا)", l)
                 ][:15]
    prefs = [u[:250] for u in users
             if re.search(r"(?i)(always|never|هەمیشە|هەرگیز|نامەوێ|دەمەوێ)",
                          u)][:15]
    def block(title, items, empty="-"):
        body = "\n".join("- " + str(i) for i in items) if items else empty
        return title + ":\n" + body
    parts = [
        "[HANDOFF from previous session - it hit its limit (%s). "
        "Continue exactly from here; nothing was forgotten.]" % reason,
        block("Goal (first user request)", users[:1]),
        block("User instructions/preferences in this session", prefs),
        block("Decisions", decisions),
        block("Files/paths mentioned or changed", files),
        block("Commands run", cmds[-25:]),
        block("FAILED approaches / errors seen (do not repeat)", errors),
        block("Blockers / active", [reason] if reason else []),
        "Validation: handoff generated locally (0 model tokens); "
        "full verbatim transcript archived; old session kept; "
        "chain old->new recorded.",
        block("Current state (last assistant message)",
              [assts[-1][:1500]] if assts else []),
        block("Pending user message (NOT sent yet, user will send it)",
              [pending] if pending else []),
        "Next step: wait for the user message; then continue the work "
        "above without asking to repeat anything.",
    ]
    return "\n\n".join(parts)

HANDOFF_SECTIONS = ("Goal", "User instructions", "Decisions",
                    "Files/paths", "Commands run",
                    "FAILED approaches", "Blockers", "Current state",
                    "Pending user message", "Next step", "Validation")
def validate_handoff(summary):
    """All structured sections present; returns list of missing."""
    return [sec for sec in HANDOFF_SECTIONS if sec not in (summary or "")]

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
            lines.append("\n### %s\n%s" % (m.get("role") or "?",
                                            m.get("text") or ""))
        if pending:
            lines.append("\n### pending user message (not sent)\n%s"
                         % pending)
        missing = validate_handoff(summary)
        if missing:
            lines.append("\n[validation: missing sections %s]" % missing)
        tmp = path + ".tmp"  # crash-safe atomic write + backup
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(redact("\n".join(lines)))  # secrets masked
            f.flush(); os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                with open(path, "rb") as a, open(path + ".bak", "wb") as b:
                    b.write(a.read())
            except Exception:
                pass
        os.replace(tmp, path)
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
        recent = transcript(hist[-16:])[-8000:]  # token-efficient cap
        recent = re.sub(r"```[\s\S]{2000,}?```",
                        "[long output pruned; full text in archive]",
                        recent)
        summary = summary[:6000]  # compact: facts only, generated once
        seed = (summary + "\n\nFull verbatim transcript of the "
                "previous session is archived at: " + (archive or "-") +
                " - read/search that file whenever any detail is "
                "needed; it contains EVERYTHING verbatim.\n\n"
                "Recent messages verbatim:\n" + recent)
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
        sess["handoff_summary"] = summary  # cached, generated once
        sess["handoff_tokens_est"] = len(seed) // 4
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
                # ZERO tokens at rollover: seed stays LOCAL only
                # (sess["seed_oc"]); bridge adds it as context only
                # when Yusf himself sends his next message.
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

# ---------- v3.23 multi-session store ----------
# STATE file v2: {version, active_id, model, oc_pins, sessions:[...]}.
# Old single-session state (3.22) migrates into the first session, so
# upgrading keeps the existing conversation. load_state()/save_state()
# keep their old contract: they read/write the ACTIVE session (plus
# the global model). save_state() with a dict that has no id creates
# and activates a new session (that is what POST /new already did).
_store_lock = threading.Lock()

def _now():
    return int(time.time())

def _auto_title(history):
    for m in history or []:
        if isinstance(m, dict) and m.get("role") == "user":
            t = (m.get("text") or "").strip().split("\n")[0].strip()
            if t:
                return t[:60]
    return "دانیشتنی نوێ"

def _new_session_obj(src=None):
    src = src or {}
    hist = src.get("history") or []
    return {"id": "s" + uuid.uuid4().hex[:12],
            "title": (src.get("title") or "").strip() or _auto_title(hist),
            "pinned": bool(src.get("pinned")),
            "created": src.get("created") or _now(),
            "updated": src.get("updated") or _now(),
            "session_id": src.get("session_id"),
            "oc_session_id": src.get("oc_session_id"),
            "history": hist[-1000:],
            "draft": src.get("draft") or "",
            "scroll": src.get("scroll") or 0,
            "live_events": src.get("live_events") or [],
            "live_job_id": src.get("live_job_id"),
            "seed_claude": src.get("seed_claude"),
            "seed_oc": src.get("seed_oc"),
            "seed_custom": src.get("seed_custom"),
            "model": src.get("model"),
            "continued_from": src.get("continued_from"),
            "continued_from_title": src.get("continued_from_title"),
            "handoff_path": src.get("handoff_path")}

def load_store():
    # crash-safe: if STATE is corrupt/missing, recover from .bak
    for cand in (STATE, STATE + ".bak"):
        try:
            with open(cand, encoding="utf-8") as f:
                s = json.load(f)
        except Exception:
            continue
        got = _store_from(s)
        if got is not None:
            if cand != STATE:
                save_store(got)  # restore main file from backup
            return got
    sess = _new_session_obj()
    store = {"version": 2, "active_id": sess["id"], "model": None,
             "oc_pins": [], "sessions": [sess]}
    save_store(store)
    return store

def _store_from(s):
    try:
        if isinstance(s, dict) and isinstance(s.get("sessions"), list) \
                and s["sessions"]:
            s.setdefault("oc_pins", [])
            if not any(x.get("id") == s.get("active_id")
                       for x in s["sessions"]):
                s["active_id"] = s["sessions"][0]["id"]
            for x in s["sessions"]:
                ensure_ids(x)
            return s
        if isinstance(s, dict) and ("history" in s or "session_id" in s):
            sess = _new_session_obj(s)  # migrate 3.22 single session
            store = {"version": 2, "active_id": sess["id"],
                     "model": s.get("model"), "oc_pins": [],
                     "sessions": [sess]}
            save_store(store)  # persist now: ids must be stable
            return store
    except Exception:
        pass
    return None

def save_store(store):
    # atomic write + previous good copy kept as .bak for recovery
    try:
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        try:
            # 3.42: .bak refresh at most every 10s (was a full
            # copy on every event save)
            _bak = STATE + ".bak"
            if os.path.exists(STATE) and (not os.path.exists(_bak)
                    or time.time() - os.path.getmtime(_bak) > 10):
                with open(STATE, "rb") as a, open(_bak, "wb") as b:
                    b.write(a.read())
        except Exception:
            pass
        os.replace(tmp, STATE)
        try:
            dfd = os.open(os.path.dirname(STATE) or ".", os.O_RDONLY)
            os.fsync(dfd); os.close(dfd)
        except Exception:
            pass
    except Exception:
        pass

def _active(store):
    for x in store["sessions"]:
        if x.get("id") == store.get("active_id"):
            return x
    return store["sessions"][0]

def _append_once(state, entry):
    """3.38: user entry is persisted at turn start; final save
    must not append it a second time (also after kill/recovery)."""
    hist = state.setdefault("history", [])
    if not any(m.get("id") == entry.get("id") for m in hist):
        hist.append(entry)

def load_state():
    with _store_lock:
        store = load_store()
        out = dict(_active(store))
        out["model"] = out.get("model") or store.get("model")
        return out

def load_state_for(sid):
    """3.35 isolation: load ONE named session, never the active one
    by accident. Returns None if it no longer exists."""
    with _store_lock:
        store = load_store()
        for x in store["sessions"]:
            if x.get("id") == sid:
                out = dict(x)
                out["model"] = out.get("model") or store.get("model")
                return out
        return None

def save_state(s):
    with _store_lock:
        store = load_store()
        if s.get("model"):
            store["model"] = s["model"]
        sid = s.get("id")
        sess = None
        for x in store["sessions"]:
            if x.get("id") == sid:
                sess = x
                break
        if sess is None:
            # 3.38: NEVER auto-delete. A session is removed only
            # when yusf deletes it manually in the sessions list.
            sess = _new_session_obj(s)
            store["sessions"].append(sess)
            store["active_id"] = sess["id"]
        else:
            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path", "model"):
                if k in s:
                    sess[k] = s[k]
            # draft/scroll only from an explicit UI-state write, so
            # a running turn can never clobber a newer draft
            if s.get("_ui_state_write"):
                if "draft" in s:
                    sess["draft"] = s.get("draft") or ""
                if "scroll" in s:
                    sess["scroll"] = s.get("scroll") or 0
            if s.get("_live_write"):
                sess["live_events"] = (s.get("live_events") or [])[-3000:]
                sess["live_job_id"] = s.get("live_job_id")
            if "history" in s:
                sess["history"] = (s.get("history") or [])[-1000:]
            if (s.get("title") or "").strip():
                sess["title"] = s["title"].strip()[:80]
            elif sess.get("title") in ("", "دانیشتنی نوێ"):
                sess["title"] = _auto_title(sess.get("history"))
            sess["updated"] = _now()
        save_store(store)

_cli_cache = {"ts": 0, "rows": []}
def cli_sessions(limit=30):
    if time.time() - _cli_cache["ts"] < 5 and _cli_cache["rows"]:
        return _cli_cache["rows"][:limit]
    """Original Claude CLI sessions (terminal + chat share these).
    Reads ~/.claude/projects/*/<uuid>.jsonl headers only."""
    base = os.path.join(os.environ.get("HOME", "/root"),
                        ".claude", "projects")
    rows = []
    try:
        for proj in os.listdir(base):
            d = os.path.join(base, proj)
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                if not fn.endswith(".jsonl"):
                    continue
                p = os.path.join(d, fn)
                try:
                    mt = os.path.getmtime(p)
                except Exception:
                    continue
                rows.append({"uuid": fn[:-6], "path": p, "mtime": mt})
    except Exception:
        return []
    rows.sort(key=lambda r: -r["mtime"])
    out = []
    for r in rows[:limit]:
        title = ""
        try:
            with open(r["path"], encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f):
                    if i > 60:
                        break
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    if ev.get("type") == "summary" and ev.get("summary"):
                        title = str(ev["summary"])[:80]
                        break
                    msg = ev.get("message") or {}
                    if ev.get("type") == "user" and msg.get("role") == "user":
                        c = msg.get("content")
                        if isinstance(c, str) and c.strip() and \
                                not c.startswith("<"):
                            title = c.strip()[:80]
                            break
        except Exception:
            pass
        out.append({"uuid": r["uuid"], "path": r["path"],
                    "updated": int(r["mtime"]),
                    "title": title or "Claude session"})
    _cli_cache.update(ts=time.time(), rows=out)
    return out

def cli_history(path, limit=80):
    hist = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                msg = ev.get("message") or {}
                role = msg.get("role")
                if role not in ("user", "assistant"):
                    continue
                c = msg.get("content")
                text = ""
                if isinstance(c, str):
                    text = c
                elif isinstance(c, list):
                    text = "\n".join(
                        b.get("text", "") for b in c
                        if isinstance(b, dict) and b.get("type") == "text")
                text = text.strip()
                if text and not text.startswith("<system"):
                    hist.append({"id": new_msg_id(), "role": role,
                                 "text": text[:8000]})
    except Exception:
        pass
    return hist[-limit:]

def sessions_public(store):
    rows = []
    for x in store["sessions"]:
        rows.append({"id": x["id"], "title": x.get("title") or "دانیشتنی نوێ",
                     "pinned": bool(x.get("pinned")),
                     "created": x.get("created") or 0,
                     "updated": x.get("updated") or 0,
                     "active": x["id"] == store.get("active_id"),
                     "continued_from": x.get("continued_from"),
                     "continued_from_title":
                         x.get("continued_from_title") or "",
                     "handoff_tokens_est": x.get("handoff_tokens_est") or 0,
                     "badge": ("limit-continued" if x.get("continued_from")
                               else "claude"),
                     "model": store.get("model") or "",
                     "count": len(x.get("history") or [])})
    # 3.24 parity: terminal CLI sessions appear in the same list;
    # chat sessions already linked to a CLI uuid are not duplicated.
    linked = {x.get("session_id") for x in store["sessions"]}
    meta = store.get("cli_meta") or {}
    for cs in cli_sessions():
        if cs["uuid"] in linked:
            continue
        m = meta.get(cs["uuid"]) or {}
        rows.append({"id": "cli:" + cs["uuid"],
                     "title": m.get("title") or cs["title"],
                     "pinned": bool(m.get("pinned")),
                     "created": cs["updated"], "updated": cs["updated"],
                     "active": False, "count": 0, "source": "terminal"})
    seen = set(); deduped = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"]); deduped.append(r)
    deduped.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": deduped, "active_id": store.get("active_id")}

def session_action(action, payload):
    """Returns (http_code, obj). Pin/rename/delete/open/new."""
    with _store_lock:
        store = load_store()
        sid = (payload.get("id") or "").strip()
        sess = None
        for x in store["sessions"]:
            if x.get("id") == sid:
                sess = x
                break
        if sid.startswith("cli:") and action in ("open", "pin",
                                                  "rename", "delete"):
            uuid_ = sid[4:]
            meta = store.setdefault("cli_meta", {})
            if action == "pin":
                meta.setdefault(uuid_, {})["pinned"] = \
                    bool(payload.get("pinned"))
            elif action == "rename":
                title = (payload.get("title") or "").strip()
                if not title:
                    return 400, {"error": "ناوەکە بەتاڵە — ناوێک بنووسە"}
                meta.setdefault(uuid_, {})["title"] = title[:80]
            elif action == "delete":
                meta.pop(uuid_, None)
                for cs in cli_sessions(200):
                    if cs["uuid"] == uuid_:
                        try:
                            os.remove(cs["path"])
                        except Exception:
                            pass
            elif action == "open":
                path = next((cs["path"] for cs in cli_sessions(200)
                             if cs["uuid"] == uuid_), None)
                if not path:
                    return 404, {"error": "session not found"}
                m = meta.get(uuid_) or {}
                sess = _new_session_obj({
                    "title": m.get("title") or "",
                    "pinned": bool(m.get("pinned")),
                    "session_id": uuid_,
                    "history": cli_history(path)})
                store["sessions"].append(sess)
                store["active_id"] = sess["id"]
            save_store(store)
            out = sessions_public(store)
            out["ok"] = True
            _a = _active(store)
            out["history"] = _a.get("history", [])
            out["draft"] = _a.get("draft") or ""
            out["scroll"] = _a.get("scroll") or 0
            out["active_id"] = _a.get("id")
            out["live_events"] = _a.get("live_events") or []
            return 200, out
        if action == "new":
            # 3.38: manual New keeps every old session (no prune)
            sess = _new_session_obj()
            store["sessions"].append(sess)
            store["active_id"] = sess["id"]
        elif sess is None:
            return 404, {"error": "session not found"}
        elif action == "open":
            store["active_id"] = sess["id"]
        elif action == "pin":
            sess["pinned"] = bool(payload.get("pinned"))
        elif action == "rename":
            title = (payload.get("title") or "").strip()
            if not title:
                return 400, {"error": "ناوەکە بەتاڵە — ناوێک بنووسە"}
            sess["title"] = title[:80]
        elif action == "delete":
            was_active = store.get("active_id") == sess["id"]
            store["sessions"] = [x for x in store["sessions"]
                                 if x["id"] != sess["id"]]
            if not store["sessions"]:
                store["sessions"] = [_new_session_obj()]
            if was_active:
                rest = sorted(store["sessions"],
                              key=lambda x: (not x.get("pinned"),
                                             -(x.get("updated") or 0)))
                store["active_id"] = rest[0]["id"]
            sess = _active(store)
        else:
            return 404, {"error": "unknown action"}
        save_store(store)
        out = sessions_public(store)
        out["ok"] = True
        _a = _active(store)
        out["history"] = _a.get("history", [])
        out["draft"] = _a.get("draft") or ""
        out["scroll"] = _a.get("scroll") or 0
        out["active_id"] = _a.get("id")
        out["live_events"] = _a.get("live_events") or []
        return 200, out

def oc_request_method(method, path, data=None, timeout=15):
    req = urllib.request.Request(
        OC_BASE + path, method=method,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)

def oc_sessions_public():
    """OpenCode sessions via its own server API. Pin state is local
    (OpenCode has no pin); rename/delete go to the OC server."""
    with _store_lock:
        store = load_store()
        pins = list(store.get("oc_pins") or [])
        oc_chain = dict(store.get("oc_chain") or {})
        active_oc = _active(store).get("oc_session_id")
    try:
        _, data = oc_request("/session", timeout=6)
    except Exception as e:
        return {"sessions": [], "error":
                "OpenCode وەڵام نادات — سەرەتا تابی OpenCode بکەرەوە. (%s)" % e}
    rows = []
    for x in data or []:
        if not isinstance(x, dict) or not x.get("id"):
            continue
        t = x.get("time") or {}
        rows.append({"id": x["id"],
                     "title": (x.get("title") or "OpenCode session")[:80],
                     "pinned": x["id"] in pins,
                     "created": int((t.get("created") or 0) / 1000),
                     "updated": int((t.get("updated") or 0) / 1000),
                     "active": x["id"] == active_oc,
                     "continued_from": oc_chain.get(x["id"]),
                     "continued_from_title": "OpenCode" if
                         oc_chain.get(x["id"]) else "",
                     "count": 0})
    rows.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": rows, "active_id": active_oc}

def oc_session_action(action, payload):
    sid = (payload.get("id") or "").strip()
    if not re.match(r"^[A-Za-z0-9_-]+$", sid or ""):
        return 400, {"error": "bad session id"}
    try:
        if action == "pin":
            with _store_lock:
                store = load_store()
                pins = [p for p in (store.get("oc_pins") or [])
                        if p != sid]
                if payload.get("pinned"):
                    pins.append(sid)
                store["oc_pins"] = pins
                save_store(store)
        elif action == "rename":
            title = (payload.get("title") or "").strip()
            if not title:
                return 400, {"error": "ناوەکە بەتاڵە — ناوێک بنووسە"}
            oc_request_method("PATCH", "/session/" + sid,
                              {"title": title[:80]})
        elif action == "delete":
            oc_request_method("DELETE", "/session/" + sid)
            with _store_lock:
                store = load_store()
                store["oc_pins"] = [p for p in (store.get("oc_pins") or [])
                                    if p != sid]
                for x in store["sessions"]:
                    if x.get("oc_session_id") == sid:
                        x["oc_session_id"] = None
                save_store(store)
        elif action == "open":
            # select it as the bridge session for OpenCode free models
            with _store_lock:
                store = load_store()
                _active(store)["oc_session_id"] = sid
                save_store(store)
        else:
            return 404, {"error": "unknown action"}
    except Exception as e:
        return 502, {"error": "OpenCode: %s" % e}
    out = oc_sessions_public()
    out["ok"] = True
    return 200, out


def wrapper_env():
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK",
              "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
              "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
              "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST"):
        env.pop(k, None)
    try:
        with open(WRAPPER, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.match(r"\s*export\s+([A-Z_][A-Z0-9_]*)=(.*)$", line)
                if m:
                    v = m.group(2).strip().strip('"').strip("'")
                    v = v.replace("$FCC_PORT", str(FCC_PORT))
                    v = v.replace("${FCC_PORT:-8082}", str(FCC_PORT))
                    env[m.group(1)] = v
    except Exception:
        pass
    env.setdefault("ANTHROPIC_BASE_URL", "http://127.0.0.1:%d" % FCC_PORT)
    env["LANG"] = "C.UTF-8"; env["LC_ALL"] = "C.UTF-8"
    env.setdefault("HOME", "/root")
    return env

def redact(s):
    s = re.sub(r"(?i)(api[_-]?keys?|authorization|bearer)(\s*[:=]\s*|\s+)[^\s\",}]+",
               r"\1\2[key]", s or "")
    s = re.sub(r"\b[A-Za-z0-9_\-]{40,}\b", "[key]", s)
    return s

# ---------- OpenCode bridge: server lifecycle + model refresh ----------
def oc_health(timeout=4):
    # 3.42-fix: /global/health can exceed the old 2.5s probe on a busy
    # phone while / already answers 200. Trust either, 4s each.
    for path in ("/global/health", "/"):
        try:
            with urllib.request.urlopen(OC_BASE + path,
                                        timeout=timeout) as r:
                if r.status < 500:
                    return True
        except urllib.error.HTTPError as e:
            if e.code < 500:
                return True
        except Exception:
            pass
    return False

def oc_port_busy():
    try:
        with socket.create_connection(("127.0.0.1", OC_PORT), timeout=1.5):
            return True
    except Exception:
        return False

def ensure_opencode(wait=60, emit=None):
    """True when local OpenCode answers; starts it headless if needed
    (Claude-only mode: no OpenCode UI stack, bridge owns this process).
    3.42-fix: NEVER spawn a second serve while port 4096 is owned by
    the app-started server / an orphan, however slow its health probe
    is -- that second serve is what died with ServeError. Wait for the
    owner instead; spawn only when the port is actually free."""
    if oc_health():
        return True
    deadline = time.time() + wait
    deaths = 0
    while True:
        with _oc_spawn_lock:
            if oc_health():
                return True
            p = _oc_proc.get("proc")
            own_alive = p is not None and p.poll() is None
            if not own_alive and not oc_port_busy():
                if emit:
                    emit({"t": "wait", "text": "OpenCode دەست پێ دەکات بۆ مۆدێلە خۆڕاییەکان… چاوەڕێ بکە"})
                env = dict(os.environ)
                for k in ("CYBER_PROXY", "all_proxy", "ALL_PROXY", "http_proxy",
                          "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
                    env.pop(k, None)
                env.setdefault("HOME", "/root")
                env["LANG"] = "C.UTF-8"; env["LC_ALL"] = "C.UTF-8"
                try:
                    logf = open("/root/.claude-chat-opencode.log", "ab")
                except Exception:
                    logf = subprocess.DEVNULL
                try:
                    os.makedirs(WORK, exist_ok=True)
                    _oc_proc["proc"] = subprocess.Popen(
                        [OC_BIN, "serve", "--port", str(OC_PORT),
                         "--hostname", "127.0.0.1"],
                        cwd=WORK, env=env, stdin=subprocess.DEVNULL,
                        stdout=logf, stderr=subprocess.STDOUT,
                        start_new_session=True)
                except Exception:
                    return False
            # else: own proc booting, or another owner holds the port
            # with slow health -- wait below, never spawn a second.
        while time.time() < deadline:
            if oc_health():
                return True
            p = _oc_proc.get("proc")
            own_dead = p is None or p.poll() is not None
            if own_dead and not oc_port_busy():
                break  # true death / owner gone, port free: spawn above
            time.sleep(1)
        else:
            return oc_health()
        deaths += 1
        if deaths > 3 or time.time() >= deadline:
            return oc_health()
        time.sleep(1)  # bounded backoff, no tight respawn loop

def oc_request(path, data=None, timeout=30):
    req = urllib.request.Request(
        OC_BASE + path,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None)

def fetch_oc_free_models():
    """Latest free models from the LOCAL OpenCode server (source of truth)."""
    _, d = oc_request("/config/providers", timeout=20)
    out = []
    for prov in (d or {}).get("providers", []):
        if prov.get("id") != "opencode":
            continue
        for mid, m in (prov.get("models") or {}).items():
            cost = m.get("cost") or {}
            free = (mid == "big-pickle" or mid.endswith("-free")
                    or (cost.get("input") == 0 and cost.get("output") == 0))
            if free:
                out.append({"id": mid, "name": m.get("name") or mid})
    out.sort(key=lambda x: (x["id"] != "big-pickle", x["id"]))
    return out

def cache_save(models):
    try:
        tmp = CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"ts": int(time.time()), "models": models}, f,
                      ensure_ascii=False)
        os.replace(tmp, CACHE)
    except Exception:
        pass

def cache_load():
    try:
        with open(CACHE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d.get("models"), list) and d["models"]:
            return d["models"]
    except Exception:
        pass
    return None

OPENCODE_FREE_FALLBACK = ["big-pickle", "mimo-v2.6-flash-free",
 "deepseek-v4.1-flash-free", "iceman-free", "nemotron-3.5-super-vl-free",
 "jev-1.13-free", "nemotron-3.5-lightning-free", "hy4-flash-free",
 "subq-savant-1.4-free", "muse-ember-1.1-free", "flint-v1.1-free"]
def zen_free_models():
    try:
        req = urllib.request.Request("https://opencode.ai/zen/v1/models",
            headers={"User-Agent": "CyberYousf/3.25"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.load(r)
        out = []
        for m in d.get("data", []):
            mid = m.get("id") or ""
            cost = ((m.get("cost") or {}).get("text") or {}).get("input") or {}
            if mid == "big-pickle" or mid.endswith("-free") or cost.get("price") == 0:
                out.append({"id": mid, "name": mid})
        return out or None
    except Exception:
        return None

def oc_models(refresh):
    """(models, source, stale). refresh=True hits the local server now
    (auto-starting it); stale lists stay selectable, bridge waits on send."""
    if not refresh and _last_models["oc"] and time.time() - _last_models["ts"] < 180:
        return _last_models["oc"], _last_models["source"], _last_models["stale"]
    models = None; source = ""; stale = True
    if refresh:
        # short wait for picker; UI re-fetches while stale until fresh
        if ensure_opencode(wait=10):
            try:
                models = fetch_oc_free_models()
                if models:
                    source = "local-opencode"; stale = False
                    cache_save(models)
            except Exception:
                models = None
    if not models:
        models = cache_load()
        if models:
            source = "cache"
    if not models:
        models = zen_free_models()
        if models:
            source = "zen"
    if not models:
        models = [{"id": m, "name": m} for m in OPENCODE_FREE_FALLBACK]
        source = "fallback"
    _last_models.update(ts=time.time(), oc=models, source=source, stale=stale)
    return models, source, stale

JARVIS_MODELS = ["gpt-6.1-sol", "gpt-6-astra", "gpt-6.3-astra"]
# 3.22: AYAI models removed from the picker completely (owner order).
def fcc_models():
    try:
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/v1/models" % FCC_PORT, timeout=3) as r:
            d = json.load(r)
        return [m.get("id") for m in d.get("data", []) if m.get("id")]
    except Exception:
        return []

# 3.24 parity: same models the original Claude terminal /model menu
# shows (aliases default/opus/sonnet/haiku/fable) + pinned 4.5 ids.
# Aliases route through the same FCC/CLI --model path; without a
# provider/key in FCC Admin they error honestly, never faked.
CLAUDE_MODELS = [("default", "Default (Opus)"),
                 ("opus", "Opus"),
                 ("sonnet", "Sonnet"),
                 ("haiku", "Haiku"),
                 ("fable", "Fable"),
                 ("claude-opus-4-5", "Claude Opus 4.5"),
                 ("claude-sonnet-4-5", "Claude Sonnet 4.5"),
                 ("claude-haiku-4-5", "Claude Haiku 4.5")]

def pretty_model_label(mid):
    """Hide raw routing ids (custom_..., *-freecc-no-thinking)
    behind a clean display name; exact id still sent upstream."""
    s = str(mid or "")
    s = re.sub(r"^custom[_:-]", "", s)
    s = re.sub(r"[-_]freecc.*$", "", s)
    s = re.sub(r"[-_]no[-_]thinking$", "", s)
    return s or str(mid)

def claude_settings_path():
    return os.path.join(os.environ.get("HOME", "/root"),
                        ".claude", "settings.json")

def terminal_model():
    """Model the original terminal Claude will use (settings.json)."""
    try:
        with open(claude_settings_path(), encoding="utf-8") as f:
            return (json.load(f).get("model") or "").strip() or None
    except Exception:
        return None

def sync_terminal_model(mid):
    """Chat -> terminal: same selected Claude model both sides."""
    if not mid or mid.startswith(("custom:", "opencode/", "ayai/")):
        return False
    if mid in JARVIS_MODELS:
        return False
    try:
        p = claude_settings_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = {}
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f) or {}
        except Exception:
            data = {}
        data["model"] = mid
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)
        return True
    except Exception:
        return False

def model_list(current, refresh=True):
    out = []; seen = set()
    live_fcc = fcc_models()
    # 3.21: Claude models back as their own picker section, routed
    # through FCC (Claude CLI --model <id>). Live FCC claude ids join
    # the same section. Needs a Claude/Anthropic provider + key set
    # up in FCC Admin; without it FCC returns its own error honestly.
    for mid, label in CLAUDE_MODELS:
        seen.add(mid)
        out.append({"id": mid, "label": label + " (Claude \u00b7 FCC)",
                    "group": "claude", "available": True,
                    "note": ("\u0644\u06d5 \u0695\u06ce\u06af\u06d5\u06cc FCC"
                             if mid in live_fcc else
                             "\u0644\u06d5 \u0695\u06ce\u06af\u06d5\u06cc FCC \u2014 provider/key \u0644\u06d5 FCC Admin \u067e\u06ce\u0648\u06cc\u0633\u062a\u06d5")})
    for mid in live_fcc:
        if mid in seen or "claude" not in mid.lower():
            continue
        seen.add(mid)
        out.append({"id": mid,
                    "label": pretty_model_label(mid) + " (Claude \u00b7 FCC)",
                    "group": "claude", "available": True,
                    "note": "\u0644\u06d5 FCC\u200c\u06d5\u0648\u06d5 \u0632\u06cc\u0646\u062f\u0648\u0648\u06d5 \u2713"})
    for mid in JARVIS_MODELS:
        if mid in seen:
            continue
        seen.add(mid)
        out.append({"id": mid, "label": mid + " (Jarvis)",
                    "group": "jarvis", "available": True, "note": ""})
    for mid in live_fcc:
        if mid in seen or "/" in mid:
            continue
        seen.add(mid)
        out.append({"id": mid,
                    "label": pretty_model_label(mid) + " (FCC)",
                    "group": "fcc", "available": True, "note": ""})
    oc, source, stale = oc_models(refresh)
    for m in oc:
        mid = "opencode/" + m["id"]
        if mid in seen:
            continue
        seen.add(mid)
        note = ("\u0644\u06cc\u0633\u062a\u06d5\u06a9\u06d5 \u06a9\u06c6\u0646\u06d5 \u2014 OpenCode \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a \u0648 \u0646\u0648\u06ce \u062f\u06d5\u0628\u06ce\u062a\u06d5\u0648\u06d5"
                if stale else "\u0644\u06d5 OpenCode\u06cc \u0646\u0627\u0648\u062e\u06c6\u06cc\u06cc\u06d5\u0648\u06d5 \u0646\u0648\u06ce \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5 \u2713")
        out.append({"id": mid,
                    "label": m["id"] + " (OpenCode \u062e\u06c6\u0695\u0627\u06cc\u06cc)",
                    "group": "opencode", "available": True, "note": note})
    for p in providers_load():
        for mid in p.get("models") or []:
            cid = "custom:%s/%s" % (p["id"], mid)
            if cid in seen:
                continue
            seen.add(cid)
            _t = (p.get("tests") or {}).get(mid) or {}
            out.append({"id": cid,
                        "label": mid + " (" + p.get("name", "custom") + ")",
                        "group": "custom", "available": True,
                        "test_ok": _t.get("ok"),
                        "test_ms": _t.get("latency_ms"),
                        "note": PROVIDER_TYPE_LABELS.get(p.get("type"), "")})
    if (current or "").startswith("ayai/"):
        current = "gpt-6.1-sol"  # 3.22: ayai gone, fall back safely
    # 3.24 parity: if the terminal model changed (settings.json) and
    # chat is on a Claude/FCC model, chat follows the terminal.
    tm = terminal_model()
    claude_ids = [m[0] for m in CLAUDE_MODELS]
    if tm and tm in seen and (not current or current in claude_ids
                              or "claude" in str(current).lower()):
        current = tm
    return {"current": current or "gpt-6.1-sol", "models": out,
            "source": source, "stale": stale, "opencode": oc_health(1.5)}

def fcc_ok():
    try:
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/v1/models" % FCC_PORT, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False

# ---------- Claude (FCC/Jarvis) stream parsing ----------
def parse_stream_line(line, ctx):
    """Claude Code -p stream-json (+ --include-partial-messages) ->
    UI events. 3.18: thinking deltas, tool_use start and the tool
    input JSON stream live too, not only the final text/tool call.
    Note: the Claude CLI itself only reports a tool_result when the
    tool finishes, so bash stdout inside Claude cannot stream line
    by line on this path (the command streams in, result lands)."""
    out = []
    line = (line or "").strip()
    if not line:
        return out
    try:
        obj = json.loads(line)
    except Exception:
        out.append({"t": "error", "text": redact(line)[:500]})
        return out
    typ = obj.get("type")
    if obj.get("session_id"):
        ctx["session_id"] = obj["session_id"]
    ctx.setdefault("tools", {})        # content-block index -> {id,name}
    ctx.setdefault("seen_tools", set())
    if typ == "system" and obj.get("subtype") == "init":
        out.append({"t": "system", "model": obj.get("model") or "",
                    "session_id": obj.get("session_id")})
    elif typ == "system" and obj.get("subtype") not in (None, "init"):
        desc = obj.get("description") or obj.get("text") or ""
        if desc:
            out.append({"t": "step", "text": redact(str(desc))[:300]})
    elif typ == "stream_event":
        ev = obj.get("event") or {}
        et = ev.get("type")
        idx = ev.get("index")
        if et == "content_block_start":
            b = ev.get("content_block") or {}
            if b.get("type") == "thinking":
                ctx["think_partial"] = True
                # 3.37: id+offset so the UI can dedupe this block
                ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                ctx["think_id"] = "claude-think-%d" % ctx["think_seq"]
                ctx["think_off"] = 0
                # 3.39: NO empty think event here. An empty /
                # signature-only thinking block must never create
                # a card; the first real delta creates it.
            elif b.get("type") == "tool_use":
                tid = b.get("id") or ("tool-%s" % idx)
                ctx["tools"][idx] = {"id": tid, "name": b.get("name")}
                ctx["seen_tools"].add(tid)
                out.append({"t": "tool", "id": tid,
                            "name": b.get("name") or "tool", "input": ""})
        elif et == "content_block_delta":
            d = ev.get("delta") or {}
            if d.get("type") == "text_delta" and d.get("text"):
                ctx["partial"] = True
                ctx["text"] += d["text"]
                out.append({"t": "delta", "text": d["text"]})
            elif d.get("type") == "thinking_delta" and d.get("thinking"):
                ctx["think_partial"] = True
                if not ctx.get("think_id"):
                    ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                    ctx["think_id"] = "claude-think-%d" % ctx["think_seq"]
                    ctx["think_off"] = 0
                out.append({"t": "think", "text": d["thinking"],
                            "id": ctx["think_id"],
                            "off": ctx.get("think_off", 0)})
                ctx["think_off"] = ctx.get("think_off", 0) + \
                    len(d["thinking"])
            elif d.get("type") == "input_json_delta":
                tool = ctx["tools"].get(idx) or {}
                if d.get("partial_json"):
                    out.append({"t": "tool_input",
                                "id": tool.get("id") or ("tool-%s" % idx),
                                "text": redact(d["partial_json"])})
        elif et == "content_block_stop":
            tool = ctx["tools"].pop(idx, None)
            if tool:
                out.append({"t": "tool_input_done", "id": tool["id"]})
    elif typ == "assistant":
        msg = obj.get("message") or {}
        for b in msg.get("content") or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "thinking" and b.get("thinking") \
                    and b["thinking"].strip() \
                    and not ctx.get("think_partial"):
                ctx["think_seq"] = ctx.get("think_seq", 0) + 1
                out.append({"t": "think", "text": b["thinking"],
                            "id": "claude-think-%d" % ctx["think_seq"],
                            "off": 0})
            elif b.get("type") == "tool_use":
                tid = b.get("id") or "tool"
                inp = redact(json.dumps(b.get("input") or {},
                                        ensure_ascii=False))[:6000]
                if tid in ctx["seen_tools"]:
                    # input already streamed; send the final form so
                    # the UI can pretty-print the complete input
                    out.append({"t": "tool_input", "id": tid,
                                "text": inp, "replace": True})
                    out.append({"t": "tool_input_done", "id": tid})
                else:
                    ctx["seen_tools"].add(tid)
                    out.append({"t": "tool", "id": tid,
                                "name": b.get("name") or "tool",
                                "input": inp})
                    out.append({"t": "tool_input_done", "id": tid})
            elif b.get("type") == "text" and b.get("text") and not ctx["partial"]:
                ctx["text"] += b["text"]
                out.append({"t": "delta", "text": b["text"]})
        # 3.39: next step starts fresh; a final-only thinking
        # block after a streamed one is not swallowed.
        ctx["think_partial"] = False
        ctx["think_id"] = None
    elif typ == "user":
        msg = obj.get("message") or {}
        content = msg.get("content")
        if isinstance(content, list):
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    c = b.get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text", "") for x in c
                                      if isinstance(x, dict))
                    out.append({"t": "tool_result",
                                "id": b.get("tool_use_id") or "",
                                "text": redact(str(c or ""))[:6000],
                                "is_error": bool(b.get("is_error"))})
    elif typ in ("tool_progress", "tool_use_summary"):
        txt = obj.get("summary") or obj.get("text") or ""
        if txt:
            out.append({"t": "step", "text": redact(str(txt))[:300]})
    elif typ == "result":
        ctx["result"] = obj
        if obj.get("is_error") or obj.get("subtype") not in (None, "success"):
            txt = obj.get("result") or obj.get("error") or "; ".join(
                str(x) for x in (obj.get("errors") or [])) or obj.get("subtype") or "error"
            out.append({"t": "error", "text": redact(str(txt))[:1000]})
        elif obj.get("result") and not ctx["text"]:
            ctx["text"] += str(obj["result"])
            out.append({"t": "delta", "text": str(obj["result"])})
    return out

# ---------- OpenCode bridge turn (streaming via /event) ----------
def claude_system_prompt():
    for p in (os.path.join(WORK, "CLAUDE.md"), "/root/.claude/CLAUDE.md"):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                t = f.read().strip()
            if t:
                # 3.42: drop a duplicated fast block + blank runs
                # before sending to a free model every step
                marker = "<!-- cyber-v332 -->"
                first = t.find(marker)
                if first >= 0:
                    second = t.find(marker, first + len(marker))
                    if second >= 0:
                        t = t[:second].rstrip()
                t = re.sub(r"\n{3,}", "\n\n", t)
                return t[:12000]
        except Exception:
            pass
    return ""

def claude_user_prompt():
    """Owner Claude prompt from the CLAUDE.md marked block (v3.23).

    Applied for real as Claude Code system prompt via
    --append-system-prompt on the FCC/CLI path, in addition to the
    built-in Cyber Yousf instructions (never replacing them). The
    custom-provider and OpenCode-bridge paths already include the
    whole CLAUDE.md (with this block) in their system prompt.
    """
    for p in (os.path.join(WORK, "CLAUDE.md"), "/root/.claude/CLAUDE.md"):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                t = f.read()
            a = t.find("<!-- cyber-claude-user-prompt-start -->")
            b = t.find("<!-- cyber-claude-user-prompt-end -->")
            if a >= 0 and b > a:
                body = t[a + len("<!-- cyber-claude-user-prompt-start -->"):b]
                body = body.strip()
                if body:
                    return body[:60000]
        except Exception:
            pass
    return ""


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

def pilot_instant_do(text):
    """3.50 Ultron instant commands typed in Claude chat run locally
    via the bridge (flashlight, battery, alarm 7:30, volume, music,
    call, wifi settings, open app...). Strict single-line only; the
    Java side re-parses and refuses anything not truly instant, so
    normal chat is never hijacked. Returns Kurdish line or None."""
    t = (text or "").strip()
    if not t or "\n" in t or len(t) > 80 or t.startswith("/"):
        return None
    low = t.lower()
    hints = ("flashlight", "torch", "battery", "alarm", "timer",
             "volume", "music", "song", "wifi", "settings", "call ",
             "\u0626\u06d5\u0644\u0627\u0631\u0645",
             "\u062a\u0627\u06cc\u0645\u06d5\u0631",
             "\u067e\u0627\u062a\u0631\u06cc",
             "\u062f\u06d5\u0646\u06af",
             "\u06af\u06c6\u0631\u0627\u0646\u06cc",
             "\u067e\u06d5\u06cc\u0648\u06d5\u0646\u062f\u06cc",
             "\u0695\u06ce\u06a9خستن",
             "\u0645صباح",
             "\u0628طاریة",
             "\u0645نبه",
             "\u0645ؤقت",
             "\u0635وت",
             "\u0627لإعدادات")
    if not any(h in low or h in t for h in hints):
        return None
    try:
        from urllib.parse import quote
        r = subprocess.run(
            ["phone", "post",
             "/phone/pilot/instant?cmd=" + quote(t)],
            capture_output=True, text=True, timeout=10)
        out = (r.stdout or "").strip()
    except Exception:
        return None
    if out.startswith("OK "):
        return "\u26a1 " + out[3:]
    if out.startswith("CONFIRM_REQUIRED") or out.startswith("REFUSED"):
        return out
    return None


def instant_fast_do(text):
    """3.42 fast path: exact simple screen commands run via
    /phone/fast/do with NO model call. Returns result text or
    None (not instant / failed -> normal model turn)."""
    t = (text or "").strip()
    if not t or len(t) > 120 or "\n" in t:
        return None
    if os.environ.get("CYBER_FAST_DO") == "0":
        return None
    low = t.lower()
    simple = ("scroll down", "scroll up", "back", "home",
              "recents", "notifications", "snapshot", "again",
              "\u062e\u0648\u0627\u0631\u06d5\u0648\u06d5",
              "\u0633\u06d5\u0631\u06d5\u0648\u06d5",
              "\u06af\u06d5\u0695\u06ce\u0648\u06d5",
              "\u0645\u0627\u06b5\u06d5\u0648\u06d5",
              "\u062f\u06cc\u0633\u0627\u0646")
    arg = ("tap ", "type ", "wait ", "open ",
           "\u06a9\u0644\u06cc\u06a9 ",
           "\u0628\u0646\u0648\u0648\u0633\u06d5 ",
           "\u0686\u0627\u0648\u06d5\u0695\u06ce \u0628\u06a9\u06d5 ",
           "\u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 ")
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
    if r.returncode != 0 or not out or "FAIL" in out[:80] \
            or "not instant" in out.lower()[:120]:
        return None
    return redact(out)[:2000]

def bridge_turn(text, model_id, state, emit):
    """Route one turn to local OpenCode. Returns assistant text.
    Tools run inside the OpenCode session (same /root/work + phone
    bridge rules via system prompt). 3.18: reasoning parts, tool
    input and tool output (state.metadata.output) stream live, and
    message.part.delta is handled. Sets state["_oc_user_msg_id"]."""
    emit({"t": "system", "model": "opencode/" + model_id,
          "session_id": state.get("oc_session_id")})
    if not ensure_opencode(wait=180, emit=emit):
        state["_last_error"] = "OpenCode not running"
        emit({"t": "error", "text": "OpenCode وەڵام نادات — لە مۆدی Claude تەنها، پردەکە نەیتوانی دەستی پێ بکات. لۆگ ببینە و Restart دابگرە."})
        return ""
    sid = state.get("oc_session_id")
    def new_session():
        _, s = oc_request("/session",
                          {"title": "Claude chat (OpenCode bridge)"}, timeout=30)
        return s["id"]
    if not sid:
        sid = new_session()
        state["oc_session_id"] = sid
    _current["oc_session"] = sid
    if state.get("seed_oc"):
        # revert fork: seed the fresh session with the kept context
        # as a noReply message, exactly like adding context in OC
        try:
            oc_request("/session/%s/prompt_async" % sid,
                       {"noReply": True, "parts": [
                           {"type": "text", "text": state["seed_oc"]}]},
                       timeout=30)
            state["seed_oc"] = None
            time.sleep(0.4)
        except Exception:
            pass
    done = threading.Event()
    sse_ready = threading.Event()  # 3.42: event-driven start
    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0,
              "turn_start": time.time(),
              # 3.41: progress = meaningful work only; empty
              # reasoning/status events must not keep it alive
              "last_progress": time.time(), "stuck": False,
              "awaiting": False}
    try:
        NO_PROGRESS = float(os.environ.get(
            "CYBER_NO_PROGRESS_S") or 180)
    except Exception:
        NO_PROGRESS = 180.0
    if NO_PROGRESS <= 0:
        NO_PROGRESS = 180.0
    running_tools = set()  # 3.41: tool ids currently running
    def _progress():
        result["last_progress"] = time.time()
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
        done.set()
    roles = {}          # messageID -> role (filter out the user echo part)
    # 3.37 dedupe: partID -> {mid, kind, known, upd, delta_acc,
    # seen, replay, replay_seen}. upd = cumulative text from
    # message.part.updated, delta_acc = concatenated
    # message.part.delta increments. They describe the SAME text,
    # so they must never be added together (3.36 did exactly
    # that: fragment emitted twice, then divergence swallowed
    # the rest). full text = prefix-merge of the two.
    part_full = {}
    tool_out_seen = {}  # partID -> output already streamed
    tool_in_seen = {}   # partID -> input JSON already shown
    tool_done = set()
    step_seen = set()
    _part_lock = threading.Lock()
    def _part(pid, mid=None):
        p = part_full.get(pid)
        if p is None:
            p = {"mid": mid, "kind": "text", "known": False,
                 "upd": "", "delta_acc": "", "seen": "",
                 "replay": False, "replay_seen": 0}
            part_full[pid] = p
        elif mid:
            p["mid"] = mid
        return p
    def _merged(p):
        upd, acc = p["upd"], p["delta_acc"]
        if upd.startswith(acc):
            return upd
        if acc.startswith(upd):
            return acc
        return upd  # diverged: updated text is authoritative
    def emit_part_text(pid, force=False):
        p = part_full.get(pid)
        if p is None:
            return
        if not p["known"] and not force:
            return  # 3.29: delta arrived before part type known;
            # hold it so reasoning never leaks as a chat message
        if roles.get(p["mid"]) != "assistant":
            return
        full = _merged(p)
        prev = p["seen"]
        if full.startswith(prev) and len(full) > len(prev):
            chunk = full[len(prev):]
            p["seen"] = full
            if any(ch.isalnum() for ch in chunk):
                _progress()  # 3.41
            if p["kind"] == "reasoning":
                emit({"t": "think", "text": chunk, "id": pid,
                      "off": len(prev)})
            else:
                result["text"] += chunk
                emit({"t": "delta", "text": chunk, "id": pid,
                      "off": len(prev)})
        elif prev and not prev.startswith(full) and \
                not full.startswith(prev):
            # diverged from what was already shown (duplicated
            # deltas): correct this part to the authoritative
            # full text; the UI swaps only this part segment
            p["seen"] = full
            p["delta_acc"] = full
            if any(ch.isalnum() for ch in full):
                _progress()  # 3.41
            if p["kind"] == "reasoning":
                emit({"t": "think", "text": full, "id": pid,
                      "off": 0, "replace": True})
            else:
                emit({"t": "delta", "text": full, "id": pid,
                      "off": 0, "replace": True})
    def handle_tool(part):
        if (part.get("tool") or "") in ("question", "AskUserQuestion"):
            return  # 3.29: rendered as tappable question card
        pid = part.get("id")
        st = part.get("state") or {}
        status = st.get("status") or ""
        name = part.get("tool") or "tool"
        # 3.41: a running tool exempts the no-progress watchdog;
        # a long bash must never be killed by it
        if status in ("running", "pending"):
            if pid not in running_tools:
                running_tools.add(pid)
                _progress()
        elif status in ("completed", "error"):
            running_tools.discard(pid)
            _progress()
        inp = redact(json.dumps(st.get("input") or {},
                                ensure_ascii=False))[:6000]
        if pid not in tool_in_seen:
            emit({"t": "tool", "id": pid, "name": name, "input": inp})
            tool_in_seen[pid] = inp
        elif tool_in_seen[pid] != inp and inp not in ("{}", ""):
            emit({"t": "tool_input", "id": pid, "text": inp,
                  "replace": True})
            _progress()  # 3.41
            tool_in_seen[pid] = inp
        meta = st.get("metadata") or {}
        live_out = meta.get("output") or st.get("output") or ""
        if status == "running" and live_out:
            prev = tool_out_seen.get(pid, "")
            if live_out.startswith(prev) and len(live_out) > len(prev):
                emit({"t": "tool_output", "id": pid,
                      "text": redact(live_out[len(prev):])[:6000]})
                _progress()  # 3.41
                tool_out_seen[pid] = live_out
        if status in ("completed", "error") and pid not in tool_done:
            tool_done.add(pid)
            final = str(st.get("output") or st.get("error") or
                        meta.get("output") or "")
            prev = tool_out_seen.get(pid, "")
            rest = final[len(prev):] if final.startswith(prev) else final
            emit({"t": "tool_result", "id": pid,
                  "text": redact(rest)[:6000],
                  "is_error": status == "error"})
            tool_out_seen[pid] = final
    def handle_event(ev):
        result["last_activity"] = time.time()
        result["saw_event"] = True
        typ = ev.get("type") or ""
        props = ev.get("properties") or ev.get("data") or {}
        if typ == "message.updated":
            info = props.get("info") or {}
            if info.get("sessionID") not in (None, sid):
                return  # 3.35: another session, never mix
            if info.get("sessionID") == sid and info.get("id"):
                roles[info["id"]] = info.get("role")
                if info.get("role") == "assistant":
                    _oc_prev_cache[sid] = info["id"]  # 3.42
                with _part_lock:
                    for pid in list(part_full):
                        if part_full[pid]["mid"] == info["id"]:
                            emit_part_text(pid)
                if info.get("error"):
                    set_error(info["error"])  # 3.36: any shape, stop now
        elif typ == "message.part.delta":
            if props.get("sessionID") != sid:
                return
            pid = props.get("partID")
            mid = props.get("messageID")
            if props.get("field") != "text" or not props.get("delta"):
                return
            with _part_lock:
                p = _part(pid, mid)
                if p["replay"]:
                    # 3.37: replayed stream; the authoritative
                    # updated text will deliver anything new
                    return
                p["delta_acc"] += props["delta"]
                emit_part_text(pid)
        elif typ == "message.part.updated":
            part = props.get("part") or {}
            if part.get("sessionID") != sid:
                return
            pid = part.get("id")
            ptype = part.get("type")
            if ptype in ("text", "reasoning"):
                if roles.get(part.get("messageID")) == "user":
                    if (part.get("text") or "") == text:
                        result["oc_user_msg_id"] = part.get("messageID")
                    return
                kind = "reasoning" if ptype == "reasoning" else "text"
                full = part.get("text") or ""
                with _part_lock:
                    p = _part(pid, part.get("messageID"))
                    p["kind"] = kind
                    p["known"] = True
                    seen = p["seen"]
                    if seen and len(full) < len(seen) and \
                            seen.startswith(full):
                        # 3.37: stale/replayed snapshot of text
                        # already shown; hold deltas until the
                        # updated text catches up past it
                        p["replay"] = True
                        p["replay_seen"] = len(seen)
                        return
                    if p["replay"] and len(full) <= p["replay_seen"] \
                            and seen.startswith(full):
                        return
                    p["replay"] = False
                    p["upd"] = full
                    if not full.startswith(p["delta_acc"]) and \
                            not p["delta_acc"].startswith(full):
                        p["delta_acc"] = full  # resync to authority
                    emit_part_text(pid)
            elif ptype == "tool":
                if roles.get(part.get("messageID")) == "user":
                    return
                handle_tool(part)
            elif ptype in ("patch", "subtask", "agent", "retry",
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
                    step_seen.discard(pid)
                step_seen.add(pid)
                _progress()  # 3.41: step with text
                if ptype == "patch":
                    files = ", ".join(part.get("files") or [])
                    emit({"t": "step", "text": "✎ گۆڕانکاری فایل: " + files[:300]})
                elif ptype == "retry":
                    emit({"t": "step", "text": "دووبارە هەوڵ دەدرێتەوە… (%s)"
                          % part.get("attempt")})
                elif ptype == "compaction":
                    emit({"t": "step", "text": "کۆنتێکست کورت دەکرێتەوە…"})
                elif ptype == "subtask":
                    emit({"t": "step", "text": "ژێر-ئەرک: " +
                          str(part.get("description") or "")[:200]})
                elif ptype == "agent":
                    emit({"t": "step", "text": "agent: " +
                          str(part.get("name") or "")})
            elif ptype == "step-start":
                emit({"t": "step", "text": ""})
        elif typ == "session.error":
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
                    with _part_lock:
                        for pid in list(part_full):
                            emit_part_text(pid, force=True)
                    done.set()
        elif typ in ("question.asked", "question.v2.asked"):
            if props.get("sessionID") in (None, sid):
                result["awaiting"] = True  # 3.41
                _progress()
                emit({"t": "question",
                      "id": props.get("id") or props.get("requestID"),
                      "questions": props.get("questions") or []})
        elif typ in ("question.replied", "question.rejected",
                     "question.v2.replied", "question.v2.rejected"):
            result["awaiting"] = False  # 3.41
            _progress()
            emit({"t": "question_done",
                  "id": props.get("id") or props.get("requestID")})
        elif typ in ("permission.asked", "permission.v2.asked"):
            if props.get("sessionID") in (None, sid):
                result["awaiting"] = True  # 3.41
                _progress()
                emit({"t": "permission",
                      "id": props.get("id") or props.get("requestID"),
                      "permission": props.get("permission") or "",
                      "patterns": props.get("patterns") or [],
                      "metadata": props.get("metadata") or {}})
        elif typ in ("permission.replied", "permission.v2.replied",
                     "permission.rejected"):
            result["awaiting"] = False  # 3.41
            _progress()
        elif typ == "session.idle":
            if props.get("sessionID") in (None, sid):
                with _part_lock:
                    for pid in list(part_full):
                        emit_part_text(pid, force=True)
                done.set()
    def event_loop():
        # 3.34: a dropped SSE stream (background freeze, backend
        # restart) must NOT end the turn silently. Reconnect until the
        # session is idle/stopped; restart a dead backend.
        while not done.is_set() and not _current["stopped"]:
            try:
                req = urllib.request.Request(
                    OC_BASE + "/event",
                    headers={"Accept": "text/event-stream"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    sse_ready.set()  # 3.42: subscribed, go now
                    for raw in r:
                        if done.is_set() or _current["stopped"]:
                            break
                        line = raw.decode("utf-8", "replace").strip()
                        if not line.startswith("data:"):
                            continue
                        try:
                            handle_event(json.loads(line[5:].strip()))
                        except Exception:
                            pass
            except Exception:
                pass
            if done.is_set() or _current["stopped"]:
                break
            if not oc_health(2):
                emit({"t": "wait", "text":
                      "OpenCode \u0648\u06d5\u0633\u062a\u0627\u0648\u06d5\u060c "
                      "\u062f\u0648\u0648\u0628\u0627\u0631\u06d5 "
                      "\u062f\u06d5\u0633\u062a\u06cc "
                      "\u067e\u06ce \u062f\u06d5\u06a9\u0631\u06ce\u062a\u06d5\u0648\u06d5\u2026"})
                ensure_opencode(wait=120, emit=emit)
            time.sleep(0.4)  # 3.42: was 2s reconnect delay
    prev_assistant_id = _oc_prev_cache.get(sid)  # 3.42 cache
    if not prev_assistant_id:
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
            pass
    body = {"model": {"providerID": "opencode", "modelID": model_id},
            "parts": [{"type": "text", "text": text}]}
    sys_prompt = claude_system_prompt()
    body["system"] = ((sys_prompt + "\n\n") if sys_prompt
                      else "") + SPEED_342  # 3.42
    for attempt in (1, 2):
        done.clear()
        sse_ready.clear()
        th = threading.Thread(target=event_loop, daemon=True)
        th.start()
        sse_ready.wait(0.5)  # 3.42: was fixed 0.3s sleep
        try:
            oc_request("/session/%s/prompt_async" % sid, body, timeout=30)
            break
        except urllib.error.HTTPError as e:
            try:
                _ebody = e.read().decode("utf-8", "replace")[:1000]
            except Exception:
                _ebody = ""
            if e.code == 404 and attempt == 1 and \
                    classify_limit(_ebody, e.code) is None:
                sid = new_session()
                state["oc_session_id"] = sid
                _current["oc_session"] = sid
                continue
            _m, _n, _st = extract_oc_error(_ebody)
            state["_last_error"] = (_m if _ebody else
                                    ("HTTP %s" % e.code))
            state["_last_error_name"] = _n
            state["_last_error_status"] = e.code or _st
            state["_last_error_kind"] = None
            if classify_limit(state["_last_error"], e.code) != "rollover" \
                    and not is_genuine_oc_limit(
                        state["_last_error"], e.code, _n):
                emit({"t": "error",
                      "text": "OpenCode هەڵەی دا (HTTP %s) %s"
                              % (e.code, redact(_ebody)[:300])})
            return result["text"]
        except Exception as e:
            state["_last_error"] = redact(str(e))[:1000]
            state["_last_error_name"] = ""
            state["_last_error_status"] = 0
            state["_last_error_kind"] = "empty"
            emit({"t": "error", "text": "پردی OpenCode هەڵەی دا: " + redact(str(e))[:500]})
            return result["text"]
    # 3.34: no hard total cap and no 180s abort while work runs.
    # Long tool/ssh steps emit no events; only a dead backend or a
    # very long total silence (30 min, backend checked) ends the turn,
    # with a named cause. Heartbeat keeps the UI informed.
    _hb = time.time()
    _poll_at = time.time()
    _msg_at = [0.0]  # 3.42: last full message-list fetch
    while not done.wait(0.2):  # 3.42: stop/watchdog latency
        if _current["stopped"]:
            abort_oc()  # 3.40: never block the turn on abort
            break
        # 3.41 no-progress watchdog: >180s without meaningful
        # progress, no tool running, not awaiting the user ->
        # end the turn with a named cause. A genuine retry-limit
        # keeps the VPN path; a completed message ends normally.
        if (time.time() - result["last_progress"] > NO_PROGRESS
                and not running_tools and not result["awaiting"]):
            _limit = None
            _terminal = False
            try:
                _, _sts2 = oc_request("/session/status", timeout=5)
                _sv2 = ((_sts2 or {}).get(sid)
                        if isinstance(_sts2, dict) else None)
                if (isinstance(_sv2, dict)
                        and _sv2.get("type") == "retry"):
                    _m2 = str(_sv2.get("message") or "")
                    _c2 = (_sv2.get("statusCode")
                           or _sv2.get("status") or 0)
                    if is_genuine_oc_limit(
                            _m2, _c2,
                            str(_sv2.get("name") or "")):
                        _limit = (_m2 or "rate limit",
                                  int(_c2 or 0))
                if _limit is None:
                    _, _msgs3 = oc_request(
                        "/session/%s/message" % sid, timeout=5)
                    for _mm3 in _msgs3 or []:
                        _info3 = _mm3.get("info") or {}
                        if _info3.get("role") != "assistant":
                            continue
                        _cr3 = (((_info3.get("time") or {})
                                 .get("created") or 0) / 1000.0)
                        if _cr3 and _cr3 < result["turn_start"] - 5:
                            continue
                        if _info3.get("id") == prev_assistant_id:
                            continue
                        if _info3.get("error"):
                            _m3, _n3, _s3 = extract_oc_error(
                                _info3["error"])
                            result["error"] = redact(_m3)[:1500]
                            result["error_name"] = _n3
                            result["error_status"] = _s3
                            _terminal = True
                            break
                        if ((_info3.get("time") or {})
                                .get("completed")
                                or _info3.get("finish")):
                            _terminal = True
                            break
            except Exception:
                pass
            if not _terminal:
                abort_oc()
                if _limit:
                    result["error"] = redact(_limit[0])[:1500]
                    result["error_status"] = _limit[1]
                else:
                    result["stuck"] = True
                    state["_last_error_kind"] = "stuck"
                    result["error"] = (
                        "OpenCode model stuck: no progress "
                        "for %ds" % int(NO_PROGRESS))
            break
        idle = time.time() - result["last_activity"]
        # 3.36 watchdog: spinner tied to real activity. Every 10s
        # of silence ask OpenCode directly: retry-with-limit,
        # message error, completed or idle all END the turn (a
        # missed SSE terminal event can never spin forever);
        # busy = real work, keep waiting however long it takes.
        if idle > 8 and time.time() - _poll_at > 10:
            _poll_at = time.time()
            _msg_due = time.time() - _msg_at[0] > 30  # 3.42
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
                _busy = isinstance(_sv, dict) and \
                    _sv.get("type") == "busy"
                if _busy and not _msg_due:
                    _msgs = []  # 3.42: busy = real work, no refetch
                else:
                    _msg_at[0] = time.time()
                    _, _msgs = oc_request(
                        "/session/%s/message" % sid, timeout=5)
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
                pass
        if idle > 120 and time.time() - _hb > 120:
            _hb = time.time()
            emit({"t": "wait", "text":
                  "OpenCode \u0647\u06ce\u0634\u062a\u0627 "
                  "\u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a\u2026 ("
                  + str(int(idle)) + "s)"})
            if not oc_health(2):
                emit({"t": "wait", "text":
                      "OpenCode \u0648\u06d5\u0633\u062a\u0627\u0648\u06d5\u060c "
                      "\u062f\u0648\u0648\u0628\u0627\u0631\u06d5 "
                      "\u062f\u06d5\u0633\u062a\u06cc "
                      "\u067e\u06ce \u062f\u06d5\u06a9\u0631\u06ce\u062a\u06d5\u0648\u06d5\u2026"})
                ensure_opencode(wait=120, emit=emit)
        # 3.35: long silence alone NEVER aborts (long tool steps).
        # Heartbeat above + dead-backend restart; only user Stop or
        # a real session error/idle ends the turn.
    if not result["text"] and not result["error"] and \
            not _current["stopped"]:
        # 3.34: distinguish the real cause, never blame the free-model
        # limit for a background kill or a bridge timeout. Only an
        # actual limit error from OpenCode is a limit (caller then runs
        # the 3.27 handoff); a dead backend is a kill (caller restarts
        # it and retries once); anything else is an empty reply
        # (caller retries once, then names it plainly).
        if not oc_health(2):
            result["error"] = "OpenCode backend was killed in background"
            state["_last_error_kind"] = "kill"
        elif result.get("saw_event"):
            result["error"] = "OpenCode returned no reply (empty session end)"
            state["_last_error_kind"] = "empty"
        else:
            result["error"] = "OpenCode returned no reply (no events received)"
            state["_last_error_kind"] = "empty"
    state["_last_error"] = result["error"]
    state["_last_error_name"] = result.get("error_name") or ""
    state["_last_error_status"] = result.get("error_status") or 0
    if result["error"] and not _current["stopped"]:
        # 3.27: limit errors are handled by the caller (stop + new
        # seeded session + ready), not shown as a raw error here
        if classify_limit(result["error"]) != "rollover" and \
                not is_genuine_oc_limit(result["error"],
                                        result.get("error_status") or 0,
                                        result.get("error_name") or "") and \
                not result.get("stuck") and \
                not result["error"].startswith("OpenCode returned"):
            emit({"t": "error", "text": result["error"]})
    # capture the OpenCode user message id (for a true OC revert)
    _msgs_cache = [None]  # 3.42: one fetch max, reused below
    try:
        # 3.40: after stop, done must emit now, not after a fetch
        # 3.42: SSE-complete turn needs no reconcile fetch at all
        _sse_complete = bool(result["text"]
                             and result.get("oc_user_msg_id")
                             and not result["error"])
        if _current["stopped"] or result.get("stuck")                 or _sse_complete:
            msgs = []
        else:
            _, msgs = oc_request("/session/%s/message" % sid,
                                 timeout=30)
            _msgs_cache[0] = msgs
        for m in msgs or []:
            info = m.get("info") or {}
            if info.get("role") == "user":
                txt = "".join(p.get("text") or "" for p in m.get("parts") or []
                              if p.get("type") == "text")
                if txt == text:
                    result["oc_user_msg_id"] = info.get("id")
                    break
        if not result["error"] and not _current["stopped"]:
            # SSE may have missed parts; reconcile final assistant text
            for m in msgs or []:
                info = m.get("info") or {}
                if info.get("role") == "assistant" and \
                        info.get("id") != prev_assistant_id:
                    txt = "".join(p.get("text") or ""
                                  for p in m.get("parts") or []
                                  if p.get("type") == "text")
                    if txt and txt.startswith(result["text"]) and \
                            len(txt) > len(result["text"]):
                        emit({"t": "delta",
                              "text": txt[len(result["text"]):]})
                        result["text"] = txt
                    elif txt and not result["text"]:
                        result["text"] = txt
                        emit({"t": "delta", "text": txt})
                    break
    except Exception:
        pass
    # 3.36: empty/partial stream whose assistant message carries
    # info.error, or limit wording as the reply text itself.
    if (not result["error"] or str(result["error"]).startswith(
            "OpenCode returned")) and not _current["stopped"] \
            and not result.get("stuck"):  # 3.41
        try:
            # 3.42: reuse the reconcile fetch; only fetch when
            # the turn had an error/empty text (cache empty)
            if _msgs_cache[0] is not None:
                _msgs2 = _msgs_cache[0]
            elif result["text"] and result.get("oc_user_msg_id"):
                _msgs2 = []  # SSE-complete, no error to find
            else:
                _, _msgs2 = oc_request(
                    "/session/%s/message" % sid, timeout=10)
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
    state["_oc_user_msg_id"] = result["oc_user_msg_id"]
    state["_oc_session_used"] = sid
    _current["oc_session"] = None
    return result["text"]

# ---------- custom providers (3.17) ----------
# Keys are stored ONLY in PROVIDERS_FILE (mode 600), never logged and
# only ever returned masked. Types: openai (chat completions),
# anthropic (messages), responses (OpenAI Responses API).
import concurrent.futures, hashlib
PROVIDERS_FILE = os.environ.get("CYBER_PROVIDERS_FILE",
                                "/root/.claude-chat-providers.json")
PROVIDER_TYPES = ("openai", "anthropic", "responses")
PROVIDER_TYPE_LABELS = {"openai": "OpenAI-compatible",
                        "anthropic": "Anthropic",
                        "responses": "Responses"}
_prov_lock = threading.Lock()

def providers_load():
    try:
        with open(PROVIDERS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, list):
            return [p for p in d if isinstance(p, dict) and p.get("id")]
    except Exception:
        pass
    return []

def providers_save(lst):
    d = os.path.dirname(PROVIDERS_FILE)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = PROVIDERS_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(lst, f, ensure_ascii=False)
    except Exception:
        try: os.unlink(tmp)
        except Exception: pass
        raise
    os.replace(tmp, PROVIDERS_FILE)
    try: os.chmod(PROVIDERS_FILE, 0o600)
    except Exception: pass

def prov_clean_key(k):
    """3.24: keys pasted with quotes / "Bearer " prefix / newlines /
    surrounding text caused upstream 401 JWS/JWE errors. Normalise."""
    k = str(k or "").strip()
    k = k.strip("\"'`")
    if k.lower().startswith("bearer "):
        k = k[7:].strip().strip("\"'`")
    # first whitespace-free token only (drops pasted labels/newlines)
    parts = k.split()
    k = parts[0] if parts else ""
    return k.strip("\"'`,;")

def prov_clean_base(u):
    u = str(u or "").strip().strip("\"'`").rstrip("/")
    for suf in ("/chat/completions", "/messages", "/responses", "/models"):
        if u.lower().endswith(suf):
            u = u[: -len(suf)].rstrip("/")
            break
    return u

def prov_friendly(p, status, body):
    """Clean Kurdish error, no raw JSON dump (3.24)."""
    detail = ""
    try:
        d = json.loads(body or "{}")
        if isinstance(d, dict):
            e = d.get("error")
            detail = str((e.get("message") if isinstance(e, dict) else e)
                         or d.get("detail") or d.get("message")
                         or d.get("title") or "")
    except Exception:
        detail = str(body or "")[:160]
    detail = prov_clean_error(p, detail)[:180]
    if status in (401, 403):
        msg = ("کلیلەکە هەڵەیە یان کار ناکات (HTTP %d) — کلیلی ڕاست لە "
               "پڕۆڤایدەرەکان دابنێ. هێنانی لیستی مۆدێلەکان بەڵگەی "
               "کارکردنی کلیل نییە." % status)
    elif status == 404:
        msg = "نەدۆزرایەوە (HTTP 404) — Base URL یان ناوی مۆدێلەکە بپشکنە."
    elif status == 410:
        msg = "ئەم مۆدێلە کۆتایی هاتووە (HTTP 410) — مۆدێلێکی تر هەڵبژێرە."
    elif status == 429:
        msg = "سنووری داواکاری تێپەڕی (HTTP 429) — کەمێک چاوەڕێ بکە."
    elif status >= 500:
        msg = "هەڵەی سێرڤەری پڕۆڤایدەر (HTTP %d) — دواتر هەوڵ بدەرەوە." % status
    elif status:
        msg = "پڕۆڤایدەر هەڵەی دا (HTTP %d)." % status
    else:
        msg = "پەیوەندی بە پڕۆڤایدەر نەکرا — ئینتەرنێت/Base URL بپشکنە."
    if detail and "[key]" not in detail and detail.lower() not in msg.lower():
        msg += " (" + detail + ")"
    return msg

def provider_public(p):
    key = prov_clean_key(p.get("api_key"))
    masked = ("••••" + key[-4:]) if len(key) >= 8 else ("••••" if key else "")
    return {"id": p["id"], "name": p.get("name", ""),
            "base_url": p.get("base_url", ""), "type": p.get("type", "openai"),
            "models": list(p.get("models") or []),
            "tests": p.get("tests") or {},
            "has_key": bool(key), "key_masked": masked}

def provider_find(pid):
    for p in providers_load():
        if p["id"] == pid:
            return p
    return None

def prov_clean_error(p, text):
    t = str(text or "")
    key = (p or {}).get("api_key") or ""
    if key:
        t = t.replace(key, "[key]")
    return redact(t)[:600]

class ProvError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status
        self.msg = msg

def prov_headers(p):
    h = {"Content-Type": "application/json",
         "Accept": "application/json, text/event-stream",
         "User-Agent": "CyberYousf/3.17"}
    key = prov_clean_key(p.get("api_key"))
    if p.get("type") == "anthropic":
        if key:
            h["x-api-key"] = key
        h["anthropic-version"] = "2023-06-01"
    elif key:
        h["Authorization"] = "Bearer " + key
    return h

def prov_candidates(p, path):
    base = prov_clean_base(p.get("base_url"))
    if base.endswith("/v1"):
        return [base + path]
    # root base (no path): standard APIs live under /v1 -> try it FIRST
    # (3.24; before, base+path first could 401 and never reach /v1)
    m = re.match(r"^https?://[^/]+$", base)
    if m or p.get("type") == "anthropic":
        return [base + "/v1" + path, base + path]
    return [base + path, base + "/v1" + path]

def prov_open(p, path, data=None, timeout=60):
    """Open provider request; tries /v1 variant on 404. Caller reads."""
    urls = prov_candidates(p, path)
    last = None
    for i, url in enumerate(urls):
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8") if data is not None else None,
            headers=prov_headers(p),
            method="POST" if data is not None else "GET")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", "replace")
            except Exception:
                body = ""
            last = ProvError(e.code, prov_friendly(p, e.code, body[:800]))
            if e.code in (404, 405) and i + 1 < len(urls):
                continue
            raise last
        except Exception as e:
            raise ProvError(0, prov_friendly(p, 0, str(e)))
    raise last or ProvError(0, "provider error")

def prov_json(p, path, data=None, timeout=60):
    with prov_open(p, path, data, timeout) as r:
        body = r.read()
    try:
        return json.loads(body) if body else {}
    except Exception:
        raise ProvError(0, prov_clean_error(
            p, "bad JSON: " + body[:300].decode("utf-8", "replace")))

def provider_fetch_models(p):
    t0 = time.time()
    d = prov_json(p, "/models", timeout=30)
    ids = []
    items = []
    if isinstance(d, dict):
        items = d.get("data") or d.get("models") or []
        if isinstance(items, dict):
            items = [{"id": k} for k in items]
    elif isinstance(d, list):
        items = d
    for m in items:
        mid = m.get("id") if isinstance(m, dict) else str(m)
        if mid and mid not in ids:
            ids.append(str(mid))
    return ids, int((time.time() - t0) * 1000)

def _prov_reply_text(typ, d):
    """Extract real reply text; empty string = no real reply (3.24)."""
    try:
        if typ == "anthropic":
            return "".join(b.get("text") or "" for b in (d.get("content") or [])
                           if isinstance(b, dict))
        if typ == "responses":
            if d.get("output_text"):
                return str(d["output_text"])
            out = []
            for item in d.get("output") or []:
                for c in (item.get("content") or []) if isinstance(item, dict) else []:
                    if isinstance(c, dict) and c.get("text"):
                        out.append(c["text"])
            return "".join(out)
        ch = (d.get("choices") or [{}])[0]
        m = ch.get("message") or {}
        return str(m.get("content") or m.get("reasoning_content")
                   or m.get("reasoning") or "")
    except Exception:
        return ""

def provider_test_one(p, model):
    """REAL test (3.24): minimal chat call; tick ONLY on real reply text."""
    t0 = time.time()
    typ = p.get("type")
    if not prov_clean_key(p.get("api_key")):
        return {"model": model, "ok": False, "latency_ms": 0,
                "error": "کلیل نییە — سەرەتا کلیل دابنێ."}
    try:
        if typ == "anthropic":
            d = prov_json(p, "/messages",
                          {"model": model, "max_tokens": 16,
                           "messages": [{"role": "user", "content": "ping"}]},
                          timeout=30)
        elif typ == "responses":
            d = prov_json(p, "/responses",
                          {"model": model, "input": "ping",
                           "max_output_tokens": 32}, timeout=30)
        else:
            body = {"model": model, "max_tokens": 16,
                    "messages": [{"role": "user", "content": "ping"}]}
            try:
                d = prov_json(p, "/chat/completions", body, timeout=30)
            except ProvError as e:
                if e.status == 400 and ("max_tokens" in e.msg
                                        or "max_completion" in e.msg):
                    body.pop("max_tokens")
                    body["max_completion_tokens"] = 32
                    d = prov_json(p, "/chat/completions", body, timeout=30)
                else:
                    raise
        text = _prov_reply_text(typ, d if isinstance(d, dict) else {})
        if not text.strip():
            return {"model": model, "ok": False,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "error": "وەڵامی بەتاڵ هات — مۆدێلەکە بەڕاستی کار ناکات."}
        return {"model": model, "ok": True,
                "latency_ms": int((time.time() - t0) * 1000), "error": ""}
    except ProvError as e:
        return {"model": model, "ok": False,
                "latency_ms": int((time.time() - t0) * 1000),
                "error": e.msg}
    except Exception as e:
        return {"model": model, "ok": False,
                "latency_ms": int((time.time() - t0) * 1000),
                "error": prov_friendly(p, 0, str(e))}

def provider_test_all(p):
    models = list(p.get("models") or [])
    results = [None] * len(models)
    with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(4, max(1, len(models)))) as ex:
        futs = {ex.submit(provider_test_one, p, m): i
                for i, m in enumerate(models)}
        for fut in concurrent.futures.as_completed(futs):
            results[futs[fut]] = fut.result()
    with _prov_lock:
        lst = providers_load()
        for q in lst:
            if q["id"] == p["id"]:
                q["tests"] = {r["model"]: {"ok": r["ok"],
                                           "latency_ms": r["latency_ms"],
                                           "error": r["error"],
                                           "ts": int(time.time())}
                              for r in results}
        providers_save(lst)
    return results

BASH_TOOL_DESC = ("Run a command for the REAL PHONE first: use the `phone` "
                  "helper / phone bridge (127.0.0.1:4097, see CLAUDE.md + "
                  "PHONE.md) and Shizuku host shell for anything about the "
                  "phone. /root/work Linux is only the workbench for code/"
                  "files, or when the user explicitly says own Linux system.")
def run_bash_tool(command, emit, tool_id=None, announced=False):
    """Bash with LIVE output: stdout+stderr stream to the UI as the
    command produces them (3.18), not only at the end."""
    if not announced:
        emit({"t": "tool", "id": tool_id or "bash", "name": "bash",
              "input": redact(json.dumps({"command": command},
                                         ensure_ascii=False))[:2000]})
    else:
        # 3.39: bash card must always show its command, even if
        # the streamed input_json never arrived / was empty.
        emit({"t": "tool_input", "id": tool_id or "bash",
              "text": redact(json.dumps({"command": command},
                                        ensure_ascii=False))[:2000],
              "replace": True})
    rc = 0
    try:
        os.makedirs(WORK, exist_ok=True)
        env = dict(os.environ)
        env.setdefault("HOME", "/root")
        env["LANG"] = "C.UTF-8"; env["LC_ALL"] = "C.UTF-8"
        proc = subprocess.Popen(["/bin/sh", "-c", command], cwd=WORK,
                                env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT,
                                start_new_session=True)
        _current["proc"] = proc
        last_out = time.time()
        last_hb = time.time()
        out = ""
        fd = proc.stdout.fileno()
        os.set_blocking(fd, False)
        buf = b""
        while True:
            if _current["stopped"]:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except Exception: pass
                out += "\n[stopped]"
                emit({"t": "tool_output", "id": tool_id or "bash",
                      "text": "\n[stopped]"})
                break
            if time.time() - last_out > 300 and \
                    time.time() - last_hb > 300:
                # 3.35: silent long command keeps running; heartbeat
                last_hb = time.time()
                emit({"t": "wait", "text":
                      "\u0641\u06d5\u0631\u0645\u0627\u0646\u06d5\u06a9\u06d5 \u0647\u06ce\u0634\u062a\u0627 \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a\u2026 (" +
                      str(int(time.time() - last_out)) + "s)"})
            r, _, _ = select.select([fd], [], [], 0.25)
            if r:
                try:
                    chunk = os.read(fd, 4096)
                except BlockingIOError:
                    chunk = b""
                if chunk:
                    last_out = time.time()
                    buf += chunk
                    # emit complete lines live; keep partial tail
                    while b"\n" in buf:
                        line_b, buf = buf.split(b"\n", 1)
                        text = line_b.decode("utf-8", "replace") + "\n"
                        out += text
                        if len(out) <= 14000:
                            emit({"t": "tool_output",
                                  "id": tool_id or "bash",
                                  "text": redact(text)})
                    continue
                # EOF
                if buf:
                    text = buf.decode("utf-8", "replace")
                    out += text
                    emit({"t": "tool_output", "id": tool_id or "bash",
                          "text": redact(text)})
                    buf = b""
                break
            if proc.poll() is not None:
                # drain whatever is left, then finish
                try:
                    rest = os.read(fd, 65536)
                except Exception:
                    rest = b""
                if rest:
                    buf += rest
                    continue
                if buf:
                    text = buf.decode("utf-8", "replace")
                    out += text
                    emit({"t": "tool_output", "id": tool_id or "bash",
                          "text": redact(text)})
                    buf = b""
                break
        try:
            rc = proc.wait(timeout=5)
        except Exception:
            rc = proc.poll() or 0
        _current["proc"] = None
    except Exception as e:
        out = "bash error: " + str(e)
        rc = 1
        emit({"t": "tool_output", "id": tool_id or "bash",
              "text": redact(out)})
    out = redact(out)[:8000] or "(no output)"
    emit({"t": "tool_result", "id": tool_id or "bash", "text": "",
          "is_error": bool(rc)})
    return out

def _work_path(path):
    # file tools stay inside the workspace (bash can go anywhere,
    # these are the pretty file-writing steps)
    p = os.path.normpath(os.path.join(WORK, path or ""))
    if p != WORK and not p.startswith(os.path.normpath(WORK) + os.sep):
        raise ValueError("path outside /root/work: " + str(path))
    return p

def run_file_tool(name, args, emit, tool_id=None, announced=False):
    if not announced:
        emit({"t": "tool", "id": tool_id or name, "name": name,
              "input": redact(json.dumps(args, ensure_ascii=False))[:4000]})
    else:
        emit({"t": "tool_input", "id": tool_id or name,
              "text": redact(json.dumps(args, ensure_ascii=False))[:4000],
              "replace": True})
    try:
        path = _work_path(str(args.get("path") or ""))
        if name == "write_file":
            content = str(args.get("content") or "")
            os.makedirs(os.path.dirname(path) or WORK, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            out = "wrote %d bytes to %s" % (
                len(content.encode("utf-8")),
                os.path.relpath(path, WORK))
        else:  # edit_file
            old = str(args.get("old_text") or "")
            new = str(args.get("new_text") or "")
            with open(path, encoding="utf-8", errors="replace") as f:
                cur = f.read()
            if not old or old not in cur:
                raise ValueError("old_text not found in " +
                                 os.path.relpath(path, WORK))
            cur = cur.replace(old, new, 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(cur)
            out = "edited %s (-%d +%d chars)" % (
                os.path.relpath(path, WORK), len(old), len(new))
        emit({"t": "tool_output", "id": tool_id or name,
              "text": out + "\n"})
        emit({"t": "tool_result", "id": tool_id or name, "text": "",
              "is_error": False})
        return out
    except Exception as e:
        out = "error: " + str(e)
        emit({"t": "tool_output", "id": tool_id or name,
              "text": redact(out) + "\n"})
        emit({"t": "tool_result", "id": tool_id or name, "text": "",
              "is_error": True})
        return out

CUSTOM_TOOLS = [
    {"name": "bash", "description": BASH_TOOL_DESC,
     "params": {"type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"]}},
    {"name": "write_file",
     "description": "Write a whole file inside /root/work (path is "
                    "relative to /root/work). Creates folders.",
     "params": {"type": "object",
                "properties": {"path": {"type": "string"},
                               "content": {"type": "string"}},
                "required": ["path", "content"]}},
    {"name": "edit_file",
     "description": "Replace the first occurrence of old_text with "
                    "new_text in a file inside /root/work.",
     "params": {"type": "object",
                "properties": {"path": {"type": "string"},
                               "old_text": {"type": "string"},
                               "new_text": {"type": "string"}},
                "required": ["path", "old_text", "new_text"]}},
]

def custom_system():
    base = ("You are Cyber Yousf inside the Cyber Yousf Android app ON the "
            "user real phone (Claude Code UI). Reply in the user language; "
            "Sorani Kurdish by default. You have bash, write_file and "
            "edit_file tools. PHONE-FIRST (owner, v3.22, both OpenCode and Claude): PRIORITY ORDER (owner): 1) the real phone first, 2) server and local Linux system. Your MAIN work is inside/on the user real Android phone. Every command/request is for the real phone (phone bridge 127.0.0.1:4097 via `phone` helper, Shizuku/root host shell, Android permissions, /sdcard) UNLESS the user explicitly says do it in your own Linux system/sandbox. Linux /root/work is only your workbench for code/files the user asks for there. Never answer phone questions from sandbox tools alone; act on the phone first, verify on the phone, report what the phone returned. "
            "Keep answers clear and concise.")
    extra = claude_system_prompt()
    return base + ("\n\n" + extra if extra else "") \
        + "\n\n" + SPEED_342  # 3.42

def _sse_events(resp):
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("data:"):
            data = line[5:].strip()
            if data and data != "[DONE]":
                try:
                    yield json.loads(data)
                except Exception:
                    pass

def custom_turn(text, p, model_id, state, emit):
    """Streaming chat via custom provider + bash tool loop (max 6 rounds).
    Returns assistant text. Raises ProvError on provider failure."""
    emit({"t": "system",
          "model": "custom:%s/%s" % (p["id"], model_id),
          "session_id": None})
    typ = p.get("type")
    hist = [{"role": m["role"], "content": (m["text"] or "")[-2000:]}
            for m in (state.get("history") or [])[-12:]
            if m.get("role") in ("user", "assistant") and m.get("text")]
    messages = hist + [{"role": "user", "content": text}]
    if state.get("seed_custom"):
        # 3.27 handoff seed: context only, sent with the user first
        # own message in the new session (nothing auto-sent)
        messages = [{"role": "user", "content": state["seed_custom"]},
                    {"role": "assistant", "content": AC_READY}] + messages
        state["seed_custom"] = None
    system = custom_system()
    full_text = ""
    resp_input = list(messages)  # Responses API stateless input items
    for _round in range(7):
        if _current["stopped"]:
            break
        tool_calls = []  # [{id, name, arguments(str)}]
        round_text = ""
        if typ == "anthropic":
            body = {"model": model_id, "max_tokens": 8192, "stream": True,
                    "system": system, "messages": messages,
                    "tools": [{"name": t["name"],
                               "description": t["description"],
                               "input_schema": t["params"]}
                              for t in CUSTOM_TOOLS]}
            blocks = {}
            with prov_open(p, "/messages", body, timeout=3600) as r:
                _current["resp"] = r
                if "text/event-stream" not in (r.headers.get(
                        "Content-Type") or ""):
                    d = json.loads(r.read() or b"{}")
                    for b in d.get("content") or []:
                        if b.get("type") == "thinking" and b.get("thinking"):
                            emit({"t": "think", "text": b["thinking"]})
                        elif b.get("type") == "text":
                            round_text += b.get("text") or ""
                            emit({"t": "delta", "text": b.get("text") or ""})
                        elif b.get("type") == "tool_use":
                            tool_calls.append(
                                {"id": b.get("id") or "tool",
                                 "name": b.get("name") or "bash",
                                 "arguments": json.dumps(b.get("input") or {})})
                else:
                    for ev in _sse_events(r):
                        et = ev.get("type")
                        if et == "content_block_start":
                            b = ev.get("content_block") or {}
                            blocks[ev.get("index")] = {
                                "type": b.get("type"), "id": b.get("id"),
                                "name": b.get("name"), "json": ""}
                            if b.get("type") == "thinking":
                                pass  # 3.39: empty thinking, no card
                            elif b.get("type") == "tool_use":
                                emit({"t": "tool",
                                      "id": b.get("id") or "tool",
                                      "name": b.get("name") or "bash",
                                      "input": ""})
                        elif et == "content_block_delta":
                            d = ev.get("delta") or {}
                            if d.get("type") == "text_delta" and d.get("text"):
                                round_text += d["text"]
                                emit({"t": "delta", "text": d["text"]})
                            elif d.get("type") == "thinking_delta" \
                                    and d.get("thinking"):
                                emit({"t": "think",
                                      "text": d["thinking"]})
                            elif d.get("type") == "input_json_delta":
                                blk = blocks.get(ev.get("index"))
                                if blk is not None:
                                    blk["json"] += d.get("partial_json") or ""
                                    if d.get("partial_json"):
                                        emit({"t": "tool_input",
                                              "id": blk["id"] or "tool",
                                              "text": redact(
                                                  d["partial_json"])})
                        elif et == "error":
                            raise ProvError(0, prov_clean_error(
                                p, json.dumps(ev.get("error") or ev)[:500]))
                    for blk in blocks.values():
                        if blk["type"] == "tool_use":
                            tool_calls.append(
                                {"id": blk["id"] or "tool",
                                 "name": blk["name"] or "bash",
                                 "arguments": blk["json"] or "{}",
                                 "announced": True})
        elif typ == "responses":
            body = {"model": model_id, "stream": True,
                    "instructions": system, "input": resp_input,
                    "tools": [{"type": "function", "name": t["name"],
                               "description": t["description"],
                               "parameters": t["params"]}
                              for t in CUSTOM_TOOLS]}
            calls = {}
            with prov_open(p, "/responses", body, timeout=3600) as r:
                _current["resp"] = r
                if "text/event-stream" not in (r.headers.get(
                        "Content-Type") or ""):
                    d = json.loads(r.read() or b"{}")
                    for item in d.get("output") or []:
                        if item.get("type") == "message":
                            for c in item.get("content") or []:
                                if c.get("text"):
                                    round_text += c["text"]
                                    emit({"t": "delta", "text": c["text"]})
                        elif item.get("type") == "function_call":
                            tool_calls.append(
                                {"id": item.get("call_id") or item.get("id")
                                       or "tool",
                                 "name": item.get("name") or "bash",
                                 "arguments": item.get("arguments") or "{}"})
                else:
                    for ev in _sse_events(r):
                        et = ev.get("type") or ""
                        if et in ("response.reasoning_summary_text.delta",
                                  "response.reasoning_text.delta") \
                                and ev.get("delta"):
                            emit({"t": "think", "text": ev["delta"]})
                        elif et == "response.output_text.delta" and ev.get("delta"):
                            round_text += ev["delta"]
                            emit({"t": "delta", "text": ev["delta"]})
                        elif et == "response.output_item.added":
                            item = ev.get("item") or {}
                            if item.get("type") == "function_call":
                                calls[ev.get("output_index")] = {
                                    "id": item.get("call_id") or item.get("id")
                                          or "tool",
                                    "name": item.get("name") or "bash",
                                    "arguments": item.get("arguments") or "",
                                    "announced": True}
                                emit({"t": "tool",
                                      "id": calls[ev.get("output_index")]["id"],
                                      "name": item.get("name") or "bash",
                                      "input": ""})
                        elif et == "response.function_call_arguments.delta":
                            c = calls.get(ev.get("output_index"))
                            if c is not None:
                                c["arguments"] += ev.get("delta") or ""
                                if ev.get("delta"):
                                    emit({"t": "tool_input", "id": c["id"],
                                          "text": redact(ev["delta"])})
                        elif et == "response.output_item.done":
                            item = ev.get("item") or {}
                            if item.get("type") == "function_call":
                                c = calls.get(ev.get("output_index"))
                                if c is None:
                                    calls[ev.get("output_index")] = {
                                        "id": item.get("call_id")
                                              or item.get("id") or "tool",
                                        "name": item.get("name") or "bash",
                                        "arguments": item.get("arguments")
                                                     or "{}"}
                                elif item.get("arguments"):
                                    c["arguments"] = item["arguments"]
                        elif et in ("error", "response.failed"):
                            raise ProvError(0, prov_clean_error(
                                p, json.dumps(ev)[:500]))
                    tool_calls = [calls[k] for k in sorted(
                        calls, key=lambda x: (x is None, x))]
        else:  # openai chat completions
            body = {"model": model_id, "stream": True,
                    "messages": [{"role": "system", "content": system}]
                                + messages,
                    "tools": [{"type": "function",
                               "function": {"name": t["name"],
                                            "description": t["description"],
                                            "parameters": t["params"]}}
                              for t in CUSTOM_TOOLS]}
            calls = {}
            with prov_open(p, "/chat/completions", body, timeout=3600) as r:
                _current["resp"] = r
                if "text/event-stream" not in (r.headers.get(
                        "Content-Type") or ""):
                    d = json.loads(r.read() or b"{}")
                    msg = ((d.get("choices") or [{}])[0].get("message") or {})
                    if msg.get("content"):
                        round_text += msg["content"]
                        emit({"t": "delta", "text": msg["content"]})
                    for tc in msg.get("tool_calls") or []:
                        fn = tc.get("function") or {}
                        tool_calls.append(
                            {"id": tc.get("id") or "tool",
                             "name": fn.get("name") or "bash",
                             "arguments": fn.get("arguments") or "{}"})
                else:
                    for ev in _sse_events(r):
                        if ev.get("error"):
                            raise ProvError(0, prov_clean_error(
                                p, json.dumps(ev["error"])[:500]))
                        ch = (ev.get("choices") or [{}])[0]
                        delta = ch.get("delta") or {}
                        _think = delta.get("reasoning_content") or \
                            delta.get("reasoning")
                        if _think:
                            emit({"t": "think", "text": _think})
                        if delta.get("content"):
                            round_text += delta["content"]
                            emit({"t": "delta", "text": delta["content"]})
                        for tc in delta.get("tool_calls") or []:
                            idx = tc.get("index", 0)
                            c = calls.setdefault(
                                idx, {"id": "", "name": "", "arguments": "",
                                      "ui_id": "custom-%d-%s" % (_round, idx),
                                      "announced": False})
                            if tc.get("id"):
                                c["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                c["name"] = fn["name"]
                            if c["name"] and not c["announced"]:
                                c["announced"] = True
                                emit({"t": "tool", "id": c["ui_id"],
                                      "name": c["name"], "input": ""})
                            if fn.get("arguments"):
                                c["arguments"] += fn["arguments"]
                                if c["announced"]:
                                    emit({"t": "tool_input",
                                          "id": c["ui_id"],
                                          "text": redact(fn["arguments"])})
                    tool_calls = [calls[k] for k in sorted(calls)]
                    for c in tool_calls:
                        c["id"] = c["id"] or "tool"
                        c["name"] = c["name"] or "bash"
        full_text += round_text
        if not tool_calls or _current["stopped"]:
            break
        # execute bash tool calls, feed results back, loop
        results = []
        for tc in tool_calls:
            try:
                args = json.loads(tc["arguments"] or "{}")
            except Exception:
                args = {}
            ui_id = tc.get("ui_id") or tc["id"]
            announced = bool(tc.get("announced"))
            if tc["name"] in ("write_file", "edit_file"):
                out = run_file_tool(tc["name"], args, emit,
                                    tool_id=ui_id, announced=announced)
            else:
                cmd = str(args.get("command") or "")
                out = run_bash_tool(cmd, emit, tool_id=ui_id,
                                    announced=announced) \
                    if cmd else "(empty command)"
            if _current["stopped"]:
                results.append((tc, out))
                break
            results.append((tc, out))
        if typ == "anthropic":
            content = []
            if round_text:
                content.append({"type": "text", "text": round_text})
            for tc, _out in results:
                try:
                    inp = json.loads(tc["arguments"] or "{}")
                except Exception:
                    inp = {}
                content.append({"type": "tool_use", "id": tc["id"],
                                "name": tc["name"], "input": inp})
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": tc["id"],
                 "content": out} for tc, out in results]})
        elif typ == "responses":
            for tc, out in results:
                resp_input.append({"type": "function_call",
                                   "call_id": tc["id"], "name": tc["name"],
                                   "arguments": tc["arguments"]})
                resp_input.append({"type": "function_call_output",
                                   "call_id": tc["id"], "output": out})
        else:
            messages.append({"role": "assistant",
                             "content": round_text or None,
                             "tool_calls": [
                                 {"id": tc["id"], "type": "function",
                                  "function": {"name": tc["name"],
                                               "arguments": tc["arguments"]}}
                                 for tc, _out in results]})
            for tc, out in results:
                messages.append({"role": "tool", "tool_call_id": tc["id"],
                                 "content": out})
    return full_text


HTML = r"""<!DOCTYPE html>
<html lang="ckb" dir="ltr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Claude Code</title><style>
*{box-sizing:border-box;letter-spacing:0!important;word-spacing:0!important}
html,body{height:100%;margin:0}
/* 3.17 embedded fonts (OFL 1.1): Vazirmatn for UI, Noto Naskh Arabic
   for chat body. Arabic-script subsets only, so Latin/code stays mono
   (terminal look) and letter-spacing stays 0 (connected letters). */
@font-face{font-family:CyberVazir;font-style:normal;font-weight:100 900;
 font-display:swap;src:url(data:font/woff2;base64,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) format("woff2");
 unicode-range:U+0600-06FF,U+0750-077F,U+0870-0891,U+0897-08E1,U+08E3-08FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC}
@font-face{font-family:CyberNaskh;font-style:normal;font-weight:400 700;
 font-display:swap;src:url(data:font/woff2;base64,d09GMgABAAAAAW8IABIAAAADpngAAW6bAAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGoRkG9lcHKdiP0hWQVKLdgZgP1NUQVRYAMImL0wRCAqG0lyFsEULlQoAMITjQgE2AiQDqhAEIAWGRAf2flucSbMK/lVie3/XccwRdUIMopjo2lW0U6KSOxigtu3t5x/6DjXG8B4YosIqXWN0jAFTTSv7hwfwpotWbhtAkM5Gn+9A2f/////////////fRfLjsc1m5ifvz7+SkHCEI1COBRTxALVWsdrd7rZdgmStldR5FYKqjZTIOmepKK062Cr1XC9YR45q3zjB95sBHzI/Eoq2P/ZUB6MJn864cxwEFBwmXVQatPMF2JfJXN1y1a6rpreJtfK/yA1oi52nJLYlgyVLESXbWxbFq2Yj9dlOJVwbwdyaTFdXYmIHDppIN05UslltDPrH3o63t4MyTccVVXQngDYxxgPzFCQQJBAkmN93+xgr9pC7gqrA7QkgCxrfUeOoGjmW/JwKx4e+ceeHUFE/BNcgPcZt8FY9LEGFAz9QN6gmNfn8Xa9vwcakU/EA8eBZJZxteDKraG68FOvnYTk8UySf2SCDZI5jjO2Mfc3fi1ifm5RSqinlb9FIixlfsPokIkc9g4qPSfNXSEtABEEERBA4IqwEgANfvqmCXVGQNb8bOAjWWQGve6Xxmx8GOwlnmoZQ2OGwDS6gbpnVUgT64OjRwSrAvHZxWNe9YA6IEVm+BoON0TiHHV9zSHOCvDSFyZN4AR7B3+Xyu2gZwPEBvAshZgYCRXZr1QnfrOg6r3bxTh3N/FwCRStZw5vPH3+TsljRP8JqK65vhEAvVrAEg6vZVSmc+Nr0514EhO1CdXF3RdOHEEIQVEVAhPlhLwJCea26GbFL472/CKoikNnpXxEQylJv0x3z3vvBs6BJBIz/+ykCIsBnxePRFSMKIYQQ9oEnJwLGvzJqThMdFIWg+XkxrUMvth8Njzl4ki/ZaFEULs0lK0bkLISgIUg2u9/Zphhj1dxJMZvvB/JfXyH0wD+PtNBOP72+lfWJuka4gIZyn52OVhrPjgdKJR+AlINAraOTW5ZLg/vAri+WwpA9gyU50YSVlmJ3/sXabhdG1JLSGCvqkYXSbiWUBdk1wdKLNGCJa3c7UV5Rkn9sJ9Iv6Y35jGESqz4FakdQevKW9TxT1rEiCVUJ0ldlK74cEmjJwPqThbRBzdY4OAer5OnPQGnH9XxhynB05AhsK3Rk+3xYUzI6iUf59+5N0Pv/hZecLXqZ7rL7EMd/5m98QF6eUZ21zaCx4lY8Y5STt8BgXPYwQ5hSWXIf4QqtZ3V6yhdCpKknfeK4DOsQkIbn39uf+9ndbLPNzMxsa81iIbQksSfWmk8LjfyS/JPkrZI8SX4tSUJIkkqSJEny5HnSTyVJJQl5Qp+H5EnlRfz8Uv/tlHrLjGSnF1ZRghwcBj9AkcZOsruooSVwGS6lPhdp5l4bvvv/hgkkPfeJ+HZF3P7ExGgpQeQf/31193m+WBAh6GhjMlxnUCTEGzMEQ8gfPG8aqrL5X2XPLEgPVk/aHWlFtKtnffOIrWPzXDSJLUDDJLDOsC7OMQAdA1lf6/9v+t6ujM3MgCZ8eARSpbfR/1Ro3+M7NOe/90nI+cgBUMKvDRUhxA3dBegjOjU7NbsJP2F4gObWrW93y1s2GxUjcpHAGDGiWikLxQCjQbECFSPijfy3X32zXsXKZbn+u3+1k+1Wh0KCJkBDyxOfV6e9/W6T7wOF7bBkCJQcuXYBwLIKlI/DCjx3mdr5ADApgSyt/Tdkp5nqyCX+Qz1xCIRl67p0Hjk0F5oCoWq3abTkZ8xmDEFBuJEeC1WmR074cgShh+QvU+vtHgMQ5PKc+d/LOEeVMpUyKYsUAry9KmXKMiWBfHTmO7dLApiZNq+f70ubZrMUIMmg0Nms9cbZ8YVtlgMPREX706f6ousIdLr4oJdfPr85k+S+/dTisKgqDBKhMbp1hRRYLNKVvkFwWwjpaNWs+Yclsd2iNQ24fxswKsJRGWYWi641DkGXraAbnCvfuRk9Yabn/Cb1E7ScUpqGC3gp8G08n03r/6UB25Kaqguxm8WWcXZ0EcNwj6MXBz+mIP7ZZZiMCROf/zkx4afmxN6MnDCAkP4AtxxgbDvgOxBoW7kSQrANi0eEJvoq/6dLm8mxxuk+DBjfkzS71gFgd9U9QXgNQajiLTqnNQCsQ0D1/bjW/3uSwYQnGViYRbiIp0BWztx9+1tboVCYuuqqqgpVVcXqE9x3n636zEiMyOSq6uaZWZr9fz/yCogtWfJkuNfdt74cX0+OJxPZu+PlgYai/3+tPh9coAdV1fDnb4gUsMopmfgYE2NngZSIUHE2Omcd4EB3WbXf/1vdM7sHPlEIQBHJOET1bCoyUbHAkl2MiLFRn3Dvgd1pHujXFvpZ/BC1EOKbJcRy5odu///pMSAylomQYFfsy5qyJm2lRddv/fSntf8fatf3rs7smJ01f9+wCrl66NAqpWDm8v2V7Ls0lgnjD2PbyW+A0eoi7WIEm36YB51CyRqh6oQxDLmzIN/gav6T03rFLStg5g1DUEBkIRiQGEAJhbRBu7qQQtN9p1w0Lkq3duuyc9P5KE724appwD+5LHtf47JmR/LI6k3dG3udQ2YhhksEGy07E3QAHkvF7anW1Rz5whSErHyk0C0ecJIyqU6hZz9ZCMmgA8NQDCITNH3u4D1lJtkCAMJcYrD0SyaE3rjKMrS8EuHJ1woih24VUX7p7ak60ZvfjV1RNXTDAjQaeIy+HjBeGskxMDyc618Q7+POy1qAsOizl9aCuLawWg0FWq6XXwOMVjgLfF830BtPIjtNdgIv4LTAbiZOpCP5wH05kGgfFLKxkCKk+Bf+IoPKsIkVZoOMojiYsKj1vDCIgvL7g953RPtpuqtOibMIhRAOjXX7PKjjbDqT/vz/xH+78kBiiSPdwHs3fQjP/3+dap+TKQqgTCFUkYatWR25BFuHMZPfel9H6X/3B0jVNyQsx0EqoYc+Nz+863LXF6zpoBiTdy1eaZXyur7kevdn+dXfmdmd2SJLZrbSXWAXMBKDCZa+C/OvczUrrBHMP+I+cc10Mq2scGM9vBRJo3D1pKap4un/bz/43h1nWU8yKrtPbXlwiyTxmPN83epzown8o2MfSTvX4cCSKroXwq4RduWmgcnJ9WN8S2fgqfxZ0WhvS0fTJQaex3ZVVatik0yxk9D+u2AjnnVqkDDv7Ooo2GYIWYxiNhqWBn9hcfEIKhtGS7TtG5PbQtSvUwL1SxDdUP0/U832/x3pcYdQ2CEvzBxVcA5nm190IBzbVFRXdNeUy4EgzGCIxFUCllTaS9AqAatE8XJFyaGWiy6HTuKlRDkGVg65aVIoqtJFe6VL83z9PdN3IFi1FHc+tW0XEg4osKD/1Vm1/4/0s5JXHqLOWwEXXajIAh9XVSKfnwJW0DmCzB4QhD2eBa4OmmLrIyjacguBCfw+VdMlIWBOoLQX4RBSU+BCrNy6tZsG/LODobBYUkcB0j1TcJDkHCuCdCAl5+ru3LpyVYRUdSb+1yRtPsPKQpeVpyorhAtpDnJ9BF+WVRWysvC1Fm+23kKgClqZDxFCbYiYpswcUfL8vpUmVadV1ux5skVKXgjxuA2IJMOgC3ClWpMv71g7uQ90nIC5ukr71OrJyexFG5hnQEA42Pifaq1d8S1C1jEeE5IGNI/UNO6OziVkj2gan3zLZ9CKlHyhhCxC0SCTdjvKCxXdharB6pd+0jfaaf11CAm6jhD16DuiC8wIKa1bys4B2dTMaFf6dumtvlNid8whEW580IwZkCMc+/8vVfu274GiDEgdSMsBsn8Af4Taff6Bu//Zyz/EsJvzd7N7dR+K9eo9kCw8kDJQRdnFAm2DBckqFCgJLMpqUslUaEnu499f7u7psd0hpWKR9odA28MguWWqo9zuaasnB/uHGFaTYt7NLLa9nVUIcbHc/7MfCnVQ0rhool9EKhUA8DqYmtzEWq2K7aOW3EJxyUyn4vdqitvNHia+f9ihu/ji+6gkV2ua8JBJRIs0bcQOjSE0SiVSPSRSAFU2C1p+Kc9He9/p8OdQ/zgilK87CeU+t9BlEA5XJf7XsmZfs7+rhpojhcEp+p1rNyPbIREubv0mRgcKNA63O6T+5CbvkeYU2BNKAP+bSO59WWVwhXOlFDkyCZlkHdW/ykz/To/df+Zpc9EJQhZxkUMt4iJ/RBGaTre94T9kP3vvDENEbXvYit8GSEOW9/l/v8z3gsR2p9syq/UYAlclDjFEEQkhdn5fH9FP43ezW4hgZ3FFiPAI4ZdCtNXH+6r7mv8ePCyyNNKIiIiIkclElklyuGfbq/URSBSvnSjpjg0YI2Du65VSj2Gzipp9Xvbuum/d1rXapppq1DwESCABhoHk/mM/rU+RuNu/7u6VliLMQLcBwqh5P2Puq3/V3/tWwyw3PJaggAhyx8PPjW4I++WCcMFwDoOIDDGMo8uF/pyW6VJzdgC75zMgf9NkV/mjRECwAQgGGAbINWFAkIGA6ITAwkAAcVqEAchxC4BonSB5IBgyCOEgIkSBiKYCcdWDpNh7MOMRQjJMBYho4XtHm/ne0XdIQTorBbmlXNCABJBSLijJofjlhhP2WaKeMp8MYFBKgEs8aCCq2EtKEBs2JAMQePFhCwEEEUIo6U0kIb7nDZEXjrqFRKc3yzkYiJFa5IQcR3EJXmsWhTe+4sdmjskgaqiRFwiSaKNLONvI4jjZ5JDLCfIEA0kb3wUQMNmMP/kUcJLLgsGJkOUCkhlLUcQJJ9EinyppxX0eaykISHwFQQs8RITIEBXSggsPPosxxBgTTFl2d1D/FB0zvMtaL5gw9vAH8RzKlZdwnlIqpKeAIW/CF9VvSgAjREvH0wt4IcSEyjSv6qbtlNgAIkwo40KmXCo0JBY177EIqbT5WrD3q8KmShbFSZrlBcIloYwLqbSxzgeo6qbt+nGal/2QksYJmuGkbUW70i/DPH9BUIBDd4ti+DnATieKCrCzZeID7GJieAC7pmQleQj4UAD8jyAAAvzr+CjgXXHnWwQUAAY6bQw6mHQBgr9y7e1gr8kQ0IAICTKaUKBCo4W1tx+ZGQw5Ia/blhuftWeVsOoW1wVlPjmo0960Jg1MaXFGzI4yCNQQMQwaCCJEIH+B4kC+oSLDE7wD/EmCLM8KHsUWkbnU7E3xCF9H6kNU7AtIDpBvbtL1yw6ES5wXwqZKcZ39eiCsrbZBZs956PpBytvu6zrV+fP0KAcMXt6rABAHwgNIswxDjWWBiGo1Om1zuXqNBkRXF8DmYUiIifAwUIBYVoFCWFPR5xgAOHjWi4U8zgEkuAiSNPqIRx2omCbaERsn/SuwJqrW0JkGzayccxvjjCOQpGcGggz9DRnkwf611/OoaHu/jQyOAW9U4f5KqXUZ+y1EIcALD10U6R+/+cZqKywxzwyTjNVHJy3UU0VpBX0ot4wK9Zm/4kmF8mnuJSyCJcQ7CdvR3MjPvmSVy78u+ka5EFHw06QP+vOFXnikWZ06lRAqV6w+58hBU2v/Tn0yaXC93c0YE+yWzDaUpQfZ9OwugnJpVXUJJFhb1J34dbdMT9M+u9Ar9Nz0ihVIdrWb2tXK71q2q7jkdHd9rOeWNlOHSq8qU+XIhrq4o3CgaFWH6vCjBnR1nWDdi/7lV7ellKOO3qUA0Niqq/sDxzahNlNLpjBPfIqfYKOq7f38g5KqrZlRrbVWL0etsbOzFOY9WlZeWLNEcxF9vZq4CDSkLlUjOYVGTHij/4x6i1trnUDM72h9P5Osp2nMFCKQ4o7i9pqo23OksuMnVdlsbrl/3ZC9+B46W4ujmjP3rTKyqGi7b6u608JqXXoC0Gs1UEXlcnqiHtaZADS07gkkv5CGVds20UQ57xQxwrAYVE+rnlBRKb2vcg9+VD5x68A0QT0nPO++1EiXTS5bqRKcYzdxtirj4nmakFktifVFlzpZZaapCq/XV6X4KkDIaoiJvrGpST3R/mrncZvc2HsyqH4CIgCfAcpNpsXrtBSR+06mm5R6FpfX15FQ0E2rKxaqkEl31hOB4O/TI+XqH79UlUb2dodUle6j7dpUeUyN5g4Twv0wAwaZYN6Q+50utdAPN6aGgcUDVb+tSzabfrhVxDxqW7+2Am5UceekaTQ2MtWevrFqT3S6fdqznhROUo9p2bb2ZNNd03aBxNvRgElv8yE0FqWVV/40wiC4X+78VuVqAEPsocaQ/O6JvKVMLW54mARg61GX6FnLyGd/+DKqT/mH5+//JiKLBLRVSti223sJ3BHuDoYL4FhEEkjKcV+Nw5QhDvoAJJw6alTZwwCSnqjufg98n2ogaFXcSPVr/aaR6tfgun7dJGen9slNIBWOXQZUJvnoIZwn+uR63HBHjgQxotf/DgyIEADfjBvSo8N9jWqUK1YgU4o40UL5cScngRDU0VS3yIBg2YFUtvABgndzSOr8gSBp8vQBPxgIm1viR10CEOybS7mRABC8Wgsg4fNAiBm3KEtXAiGm3ShNnwPE6vYDQngb0SQWK4TUxkZ9534ChNgW35JoHAg7ek3oYY+AkDC61uHHJyB4tJCaaSAtpwPEf5fwuAk1Oruj69rC1dE5GjV+/FJc4UJTxuaXJ3nuNGMUvySjKFrQfEr3rUWn8WqZ5pvQ+fngEnoK1qa+gvzckVwsoTS6bVTuRIM7n8qxLbzyyAYMMnixLDfKp1RUcACkU0l/mfy5j9dNQaCgmBFiI4LwOQ1mWx9Qv+nm6AqXurQWZM1x2PY0jASZdfERndPvBh+oFhN9S2ITlCZ9cK4S1rqvgbPn+u0Vi5mYc9SxKV41OrvQkcqyxVmGrkUXrIR8Y4BSJXC00mBuiY7e0DAFwRdqaU0NSroT2kruNG88aq29q3AlbabLcxkuqfXJxbooF+yUoZ2cnbPUxo7vmNNkpGnJ38MnKsRdl51EOH7BVz/PKkstNN1EQ/TSQTN1hCopv/fllF7+HAGD5lKvVJ5KUjFTfGIg5dCVEqA2Wr5oPVWUUvhcWaQlFcSjIhx/Z/f0spLAM65HlTgx9iwxluMfPxMmZAgGMysH4+64Pb4bN8TVcZkmjOiFCIBqzXiYHVMhl214nE7qzGUnG06rvbXIBGJf/g54PG6BDtuxrbL8TqdCPht9te7lcen4h6hONplaYxzSexfRZdx232QSSzz2/YqYrkTiuUDMRbTdX9sWdjN0zOcdewrKuS1xfjYy8DFqGmGs7GfJIv3lbigieTo3ElQIU3XbTy8mDkPQ9gXgnY99kXISvCu4sITPLoViOTblWYd8Vv0yx6KheWaWBAB+4yNhKCWleRuttbzc/eZP02xNf7dpgJCeQDyFWMiFHVc5jjKJedgGpy9tY6Of3eGj5IqskfptpJDgeYaxmfaZJ5XMCv6OrlGEC5/ZHvHTXutVoftJnSt7i5k7eD/vstIK+iJlVgMevFajScDAWR/aPkGlObyPobmnK18hZ8kf1xg6cFn21IYwR/HQ0Ykpez6Uo3Lqbl1DfdMZy8JwnYH2bKJN6ugz7eqFtrH9kbq1ifxp+M5asrDqM4ejYNZrKjv0S86l5lyFGLNTIPrxyIuIUvzbQB3G+1cF9yL1LBwiOJrMsCLKD4NE/698NkgcBeUrZB86s4xNaXciBaJPlPjmCh73HI3Nm6MskZnH5Y2ewPpGDqbpOLc42g7dMWQi4dcN+ZCM+IsPyJZLQassMM0Yg/TQThO1VFBMNmkkEnls8c8Xrzxxy4XbAdusscgck4xgl8ag8Ye7RD1KZ5rOCdQ5X08Ld58Jn6wi+XBcpdg0Mhumsn1wRC9rR9m7deeKMkkLpAmC57A+WyZEvfcVv+dfI68BIj2Nn+7MT2Wt8aKq7J8WrolUmm8Gylqeu+TdsocCYwxSt5YCRhk9nE/HDYZCA/K/ychaV15TeK27WBhNyofTcOZCHbNtnLEN0l3ZfGbF7SwG5tSke01IOU7QWhJGMpvbzsoIKUvTN8c+rMd6pZqUsA6IUQJBr0CYGk9pNRYZOT4Z2tQ8H/3nxH9pBgy2hEDt9XTgiB58DMQehBhvzSKblp4OXz7uGtzwlOfTfLyP9H7e3cu9xIu9yPM8IzSKTLsR3es6XatucrWuFApvkJakeWlGmuayZiqz1/cxRc52NIfBsw9Zj3XYfWu0SiuybFNbFVaqLNz8TWlOQe3M0oyN32AaetXIH+yhg2aGjEmdMetyJeemq6Z6b7sad920H2PTBI4qdz9Y0Qp5W90fa2my0a2mQBV9n5fGTlpGE0xuk70E0mLNW2cuXjTMJOB1QoREYOO277g5vDnaxo+TJLqVejL8LUDdeDvmIya28FEDazr4Go9HuedqRFjK27p6NDPvfHTrDois/eTzgQ2UxjMbqcA4pnf7U8lQrRbse0Fl60OZLRB+kVGlBZqL/PPklJblyKBiBe3h04+v0vOxqBo1bqz4uXdSIeD7hkIOZJoZ8j4TIHTQmAzM/KCM6RfEstNHxRTVJmjE1/lEAZyiNMb49nnKgbxgctEVEozsTi8EB4NhPAt5g2UDpu/yn9uwb3aOmPoSxKnsdCF3D8TsM0Yj6SQFgVd1iUsgqCAADDi0ILtjbfJUMxtGOWxnzD4fy4v1XJeBbTz8b/RypvarlvLdy3J3qNQqQkvRqQzpUNQPChUnP2mI3nM00KC23fDh1QIg/JlBpSGL34PtqRj4hek1ccoia3G/TFRm2yfofAm7clVpH7OvSIKYJJ+GLXVInixHNit60jyDvSy151EnzLyQLsCrhiaZBamyP6gGQn3eKbpiXjkJZhc1hOXHyS5DWcOjQ7m+bHrX/HFGaUpWISZmLxD2aORly7f4g1sYdWiBe4mRiMmsZp6f1oMyn9UuP4ysvJq1Kp6NtiK3tu4x5S6BkJ/N5r8EsOKRo2efkrrwTreZKjisyvLDgq6nTE0CnxBaGn8qogONtcifp1Hxorjy83AoHmHrSuF3c2A0hkkA/Fn5ya2FW77iZYE+bK3rI5a4bDuLHN7BCtAnl6puOeWAbdZYZIZx+umilQaqKaOQHNJJIlrgMSV/fPLCPVeccsA2aywywzhD9NJBM3VUUuI+nyxSSSCcL+uCcn603nVSM8uQHO+PNM1UnZ+7P+ktLqkKz7bEBadolZHoIexl4G4u+bJvqOsiEWTGzbYKJRB6NOipUCStaXp+Ddlc5Q53RJIUwm4VuroOdBaTDJp1QBU1EqMb8kvo53azrXIyWNIt9UR4xI1dULv/SQwcDY9EdClEvw+VALYJ1WsRLZCnevWi3m1ceEoDFyU5XIxMd0vVfSFXSQ/Z5RDG+AA9WXxgrUX/nAg2Wk2DaXk89AtV/jkEsgp7gW+NIEngpCrqOAwXVRBpzdDUvB+KWBJEqHBOWBYP5b2g1kJV65pWUjB2pXv+eya3GREnyPYcKo8BoPtyuPBjoW5T9YEA3knupWS08Yi7FuWd+BCSFWm8bQzIPxbnAIrTnwOdNoNeaSZ4zaXf5YoadqHVx9GwCAo56/JRlbKeqqJ77VMLYNATAw8WHQgPwoSTCNbQur2UeGhcJD8zhnnzpo3q1alVkyqlCuVKlyhaAFd2LJVNm13fpBd29GLYdFogy295v6k/GxaS90Z175wfhM4SM13fGA28ukxueSUwd1EdOYUAG/+udzjndUchCeeFkLfFHq/0jj60XXkVGEnnPrBmtCX+lGhltT2OOkssymhNbMk7wYCopFeFZJHUKyVZqIANgJ+5e7ErC6m+nve0Zf5m6+BbTMBAgEAhQoUJz3c2KwRAOoA4AH8QEupMrqBn5IfrdK/e36qTxV0UJRWQc5S1i+ZpIcFDw2kYMtix//Vm7IKg5DMw6zgubnKX7M6ciJjvtZAwSIQPO3R6QQQBOgLI/4+weiMaWA5OWb1hB1Yx/qT1hs0LVVmZEg/mbJ7iJf4bW6EjGd7dS8RqR9kRFLMlQnEgVB0GJWM+zE4mvM5Mu04EiehhCNA4mz0zZikt65UPU2yNHLYrHP05QbBlRoT39yB6FayQxgQqS7J7rmUdCpFOdjVXDjOnDCxOdS0qhALROxk8PDjATSYrAUmFrCBTCoaUBCB0GS5MhrFmIUlvFqLZf1JBUyPQ9XYjaE74dwWYdKQoJMdm2r4SKlJkuLCel5JoCZhZSkP8dALSWK/sZCQqBIF+fldVu0Z3cgJ/Li75fvngmQeuOeOQHdZZYpYJhk2fSyctuLQZDGmMx7Q+B3C3kl2GN9gF/B5sQ1lbou0hclzrii5jlb2Gy4PXuQSwT6GpRPWBn+OapiG5CYkJoOTUgEjwmR9hR4KPCEJoQpxyEFkiy2B3ifa2b0wxAJUlrQCyEnUIt7MeDEArqkBylXuPkT6S6BMXxnMxdGt3V4NqZYoCs9MkqiXtspKTsTUsTaPQpztsnOq7U6kCfsWOEUacWSVgYX2KG1xgWo0xp/YVup7hVndbBMZSwuUOzo8iMeC+AI3Mr6Hnc280qDVKe0d3/GNHuxis+94xpB3M141njZghhrIaehp3eeqUh96Ln07H35WJ0l8uPe0VhBdZ1hEKVLv6ftj0cXDZsCXxG1duAmwVKAgM+FCYC+Ff64QgnQhIoaI0pRnvKLLJ7uGKG+5SefhwCX42vZAiRgALApjxyRNdq2BfKWlRLcFuEf0CZdU3o/FaO/fBtZshyFvlHdToIAsvH1BosuzyHF9oD/mttPhhZqrohYajoo5Y1dKaYGtLKboBrdEEbQ9S77P24L+4OgG1U6hBvlDuJYvSjBBbWoe24+PMaS/bmBl7h37xFuYxyq2d+pmn7QcsEL7yRUlTryX89wpIC7DtyzIEaLy7t/E9slIUJ2mYgBcFycubdiOgj3Kt/xSRNl9IOByc1VxJLY7LNEv2NJ86E+MVHI7aunoCLZGSujX9HpUaFvc1P1vRsQpSJl3FfyVTy2wVhLxQqi+TXD8aXWYZYObbZrUrG6biC5n4LCSzX1DwHPYCnjUGlgG+g777YevaEkL6nJHat4mE3mnImlDhfZ4wvJ2vcZ+EmoZ2Uzs+SQLHxGfZdgKWlayZBeZ9DUlI6ZyzAK41bbuVSHXNvRfMijs+qjdWb6C2mT32vXAdlEixxgxhaDY0rAHjYK451cp79rzGXAhPeJq5Y+DlCG0juytod9kXGekh5Yg9c2f3VVo7YoUYHqYPxi12Ij3it2hz+NTv7CcxIV0y5ogMxaMPRKmAL1dRWtK8y2jc7RLJUoScs0d8R4KJ0TnEFUKe/1nAWHu3KpPCs9EobYOBhKVOiBgZ10SDIcOy1LRbOQ+iSI0vakxmzlCQoELTm2+a3i4GmtJxPYIBGe5q7kqgbilSnQLAKkhXhadzUC/DWgWhg0ozVSYXRUQAKVxfpCzFnTNp04LXktHXPWbCtqV9jgz7tvHbSVAzA8D9QVpj9KHDpT2VdElsJopbJYZmVVgS4blFCigdCicAAPE1fflkt3vLu9P6/LkH+2ZsH3Udd2b3Yng0KUxrQkBD4ovOJsLCRYbPBJ2ZlXis/caQlIwpOTlzTtxYjMNFaztEsZm3mWT5N1qDiqA7v5cuStlilQUzDWMM0kM7TaAuqwVQAaD6Rec+1CJqoDwHHVGSYkml/SXikzm6EWQzIgChCuB5R1Vgq3Yz9Ld+Hw0ugW7tf6PLVeI+wUvLaFJPR4C/Twv6Z9Qnmda2nXmKBapOPwxmPJgH9pR1r81cuqWx3Z4mNv2qGVXKvwrIaR6J2ekQVRzicVPWfdgxHAIRrl5TGeG7asDKixqCGgLBCoTbGkP3bPD/FYAn+t2cpYeAjnI366lUU49/5Jt9na9c1t6u8oFPsLvRcIO4FrAGy7EAMzEF4x4e7UJdgHN1snO4Ac0B+AP4YbrbWh2NW5OvvQTTy7I0fPyqtnr6Vt9dWn89hhFhAH1jnKFlrR0vGc3G2Ht1lF1PVUQGScQSRfBZmzezI3PzmAk1hpaTWaOFoGbmTdvGy4QVz4w+HM9iRTS9gAoPlVy30IQujXvjUVucSdRdPbsFJWCuLYd0cWMwfxo9Coqq2KV4q1EAiYRmRDyovEJcGySZxoXYqs2MLCewt/IDL4/iYwlJpDrrjwYHopICKtDqOwOpteriKTf2W9IONWocnybwmgclrMlw1lhNYmsx+vcwk8h10dEujsKtCm4rVWUptCrXaoX030asMPppZ2sfABNaE8VwjcfmJq6L1ZSR8EpFbAsEz2Pey7wEZ5VrNgUYSl9m0gTfZLRmJWGPiqJNBA8yAY0z43JxRIEZ8HFIt6Oa07TvcFFh7njEiuGoCBTisFIAqWYxZbDot+5ysVLihSsGHwWJEiH42MBKnR/WMGA5lebxvZUJ8iYMozDLp9hYKyYGeUJRHvNmRCekKeIJ9bQ4+gVJQwaUReCyzD1U9mas60VTxu7j1VIxxt9lApLA+MvFng+zXGw2kO8sllnAhpwzE5QO9cVxMXwaRLePkhVox/gsvu1WDVgh6OTG7zuyOi9nSe5wqMUAYiH5UBkeariThsVMxygXM674crFrlypOM+cYF8vMO8ZhMatkHJRIKM+NdljPuGajz2r4chTG7UlcCD0mTs2lnRjvaT5GLUGRwIhsorz/HelK8bLRfX4JRtbg50WiDj8L+de8vEsRj+FmtbssobaLslN0fj+pdOCWU3bZYJk5Jv074sRSngTpTHP+X3T2nn81d/tj2+KyDvYBhOp+ifErjhjkKgHrAmG1amKOeByrYbnGxKzwmDoouoLK7iMWFIGLwnnQQ5u7d80ljmWCNQojNEp1IQwadLurMFO3c5ZwUTs4JEBcGPjMKegr2lXrLCXcVQHKe6FECfIo0pUHx2upTBlHBROSINg0vNFv1n9rdHdlMX7/OfSqi2DVb1BhLtvoXpRK5BJ3xAd2bksulbKMJGCc3Ew3EqcKFPoYYFDNh2piGTDOLDfFClaYa8sMYvAaNkgmpXMKewR2hw+e8zNrIpfN9sdbSpYdcxYd4sJHxNr61H5+OTWBCuEzQq6KzQqsa/4aJyXsPg3kd3ETgEY2WJf3/REAdcDAc0kloBBHMGhZlCAHiTZ4LkisxmIBqVZi/MFLrPTrWHiRy7p2RbJfWY4FlNGVG/HAk02CTnqLyJjXmkvX0CB8/Bq6/Rr6gmbwBW+XOfDpGP0cA59O+iE6Tc/FN3fy4nT9UpztFKoXoLfkQZArzTFQuqLYtVMMqE+ZbfWiT1l8pM/ZHCvtzxEpK/rjqNl2Uqke7zQT4DEijYJv28lIwiXdCH0SCiBBgqQitfHdwQUM/RsXFkH/383xAqDr8kpLAR2X12s+ePTG7rImVu9r/gUFK0HF1WEegNJr/52ALGBxi8HXh7x/HmEEpLr0VjKruRZZzIAw8L5Y78/ezEoYQaoD9jzVedqdaTMtRvdLcFsZyFx2Qbx0/rMWbVjNslnwNEWrmRInxWRMI1Kns9asMlMmZYk6USXyRJTQ4/mYHYk9dj38h3aNTuXkztombdAarNJSTGVmmtMqjxLUZpsHY4xul932iLFXrH3i/CHefgkOSHRQkhy5jSCSZX/EZHloyTzwpu83WYpUaQ5ROyzdERmOynRMluOy8R7d+0QQUWqZ/1Q6jE445GThq00/pBtBcY9rhpslg2kf3FWpWBxXImwIMMmq5XZB4EA+Razl5kwAzzGFwT1Ha9Rp8NdE2AW1Cd5yYUZRM8U4BLeMwn8L55+VRX/q6WSvBgWX/bhs2YWwK1bLEgkE2BDLVwidBQ06rMDhVZIAHELXl6ZCIEAPoaOlXhDQIDcHjfIW9+BE9QKRTcUEnXFbPjVlIcd2BhDkMBpoxtbKlfFwIVg82CTs4BAhu0lPaSTap2QjnmPSTwyCD7qzBBMESDOUDTVVINyQi1L3PYL2Vmnm9qGIe60lRtBotwlMkDBGeHcWxmoId7BHX21pawEvxIDHjs1qa1kyY6zZ7x+vZ6zULthFe2xP7aMgQkC4gnENMoCxLgYtr7QoHujb/e4HakzksWIhZj5d3e+I8Fp/Rr9Md0uCDwcWDGiQIQKEQgD8MWPapHGfjBjUr0eXTu06PXJfiyYN0UGtKuXzXqkSM7bjCda8eUxsHDx8QiKmLFiyImFHyokzV+48+fBdSn94iDAR+t32Tog9r2DNw9xw9QBmZZBdh4MIdZ0xRmxGRapDwEOlQMOhlGWlxZH7xrUvd25cCfOzs8KuPZXp2gpJcESo3mrQq1MTrv/UFcr0m1NTlzkfqCWJHx2091EUGJhiPPHt6r4imFsOQwvxG4PQdFIcCIO8MGQNJa/w50VJQcaeDTEzxgwJsGjJT6CVOOqN9VSqlFzqqHRcdys7gGkzbabNVrAVuOJZiKiw5g7kzSMbTIbD2DIrjDkTRgzoHWJc24i81WJ3+T65zUHw0nwFKEGWOR3CgQ7WRrjjeGd4f06pCQLvFN+sxFmfW89hAmxIAQqbE1C6Wu13kwT7/xbSruETwkNc66iQPvWmrDA7tX3L5EZR/dhYna4s7twXjYxtTwXqCo6A8doVkaXsGQx6l/n6cSkyP397v+uDItWdyaPgaypQl2Hfen+sEk8TtgwGvctCW90v5RH1fQ+a5tH5KyTcHT5bctbJUBBgeNUpRCwKzhoF8ckbGZ/pbGtOxCF8q+VJpdTVNyQhW7pchyajEBivXRE5mrBlMOhdrCpyxbW5PkqF3N5mymO3oyEqXhleeeah264676Sjr3+98AfrrbHSMkssNNfM64or4w3RTw+dXJupp9qwpMJCfOgjnDJLTV0N9wgH8ULA3i/2PFmWWUau5V7lhNd8xGnbHOamHa7S4JDbPMldC/WnOsHgCIGAIyA4gp/V29q6CH1HvMzIRhifV8ZkSC8oLkbkmtANzTXTw/9pqYdwyBBEb7AM4JQU2oxfAvjAIwCSnr9yyxpb1V7kKZQRX+z0JLkym09Jw1WP2JsNZAkC289+eYee+OASp3tzKphS4ZtXnuOAUNaQGHJYnsmR7c7DfyOGGHl7+oYEP0LzX2Ig48gmfMJSLC/JawJAeEnTYQF2JXcYHQ8gmnBCCcPUmS2MdqmBTEGoAZQwRTiISaCEDyEuR5bDCzishMHXE0Dwuy5HCc9neAA/ifAnR/TmHGLAXurRQZcaSGqSwTEWe8ISljDZOPSJzJChlx7QUYDdEk58gifCEgbTvi9k1sC+tlh+pEgOm9DKhc0t4U8qu2wdsLaEGYT/tUBJiLU3KVapO+l7kzOAFl+Gf0UyfmNlElyCwCiSP5J7N2CNFNHv+E3xnmSIzBdYCEgVDxwIIuvrhExnXIqmaI57qUEN+oZqPCkHUmvZc+ZkPQXHkg+y8MIF5nQwmaFH17v4C8NDBip+FPEYALdz5+LbZuGrH2Hr4rEifjtp3XxcMQ//1gEv/K8QqDAEC13Yw3Ad3mZHafSbbsFCPwnwcT88wl5p0uX5As9Vb5X9vqTTskkoy5sL024cJgv91clgNJktVpvdYVvG/eCqqP21P0Bl3G9EkFKZXKFUqTUe+6B1ofzaTk/x3Y0AHl8gFIFiSOKxDzCKeUpwXzSKgUsyYYbHx9+0HxzWQohtNIn+3vvH2OYxX+YzQOFgtnrig/5QJZ9fyxeUGu/jJE68Ceqzx6J9ag6SCFmCISKW+pN+ebEEA0X4n8jFLJMgsc54z1eTlbyBCBFHJk9x1wnA7+XKuPve3lgvse08X5eEDPsKAj8z/3hkhZ1msyi3/aIu3xqe6CEmCCm6xI4N7Xzau/WYqS9V25CbkFBLrVBhxPV6055jumT8z5vex+FFNglI4KmlPieEE61LLGNKnnXJZtkwGO120XJWxf3d4sEGVimx2KLpZvfgcPeHAfVOP3SsgBT/8q463j0wnKy9p+NPXfL/Y08hn7TLlyrErHt12K0r4rhkeJ98fS0YjhXaBI65Pl7R1+cwbB5tO2UniolrxW10be6d06lrHXnju89kE3WzJ7O9kpSK1ZBTdsnpfYAEUFJVkopH7nm4zFHp88+SPXH2maSpRx95ou8EASSMPZBJttsvjXsNpWjmfXQv+WGazwezQVB3+GGk0/nxFJtN1vuip55fFFuU4+MoWXFMkzifTUKtF4yTqglpkUprwNWurJPEGBvWV5SmKNJC07t/vA/MOjUaFvu+aZKfvaqywRVzsGuadj7BCXlViwGT8Rm0T4iP8Q0vNztyRAy7vcBHuzvNS3ZUlgeD9H1l+JT+dvSR4q+4+67vNqx/CvwVdfKPT7HxAr+mPFkWdx46noEpgznGETVlL1NVRuScraqyIad3LX6al8+ayhiNO3dkVHq7szM5tY7aGp7Eth4A8PTJn4bwOFPxFtd1i3eNIH0Pwpq6eIzJODCxrJf5I6APmtP9t5rVluetloQ9FoB6VCekk146bHqqWa4zQncAAZgATgNOA+HHvxcG/75WksPynFauVfDmbwFc+4hJDQ1Z1Lv+Os0Hqse6VquUSH4rOiSV/oXsWJDk2XK92x9Pqh5Gef98NS/ucrhkCwfQUeYjQOlvn1nqSawfnzUAv1LELTdd/AyJBS3A/6jnuKgGcPe1eAEql9TgSAK4cIQZURB9SCy4+/12dk3EKRYhC4dmNizZArrHfD5ioOlft1vYx3uXewSdcgDRFxOXJHmomEQgCjIgORY87BVNr4ByRazfC5USoEMLwBknA3ZnBBsyin0ZBzsyLmzJuHH8GuPiGQDC0gEEGkUEeQIGG0NCUoKMrBwFRSsqqnG0Qy9oJgTDdExMs7GwbMPGdgwHx2ZcPGX4+PpfAt4UYj6xYp0UTzxLxYmzRHzxLa9oE2B9OCbhxYVEShwNIAlJuEJSkhJEMpLxqMkxdkyKq6mQkpScJxWpSU0a0lCkaRkxwjPpaNFMekRnMtCamYyIzWSizTOZkSCThfbIZEWSTDY6KJMdKTI56PBMTqTJ5PrqGJN78szqyTv55/EWAK0zBemUTCE6L1OYLs0UeaS2KCiRKUaPZoqjQqYE6mVKonGmFH12DZ5xJx5UGOYA9V0swXXjrFyJEvVKkiRdsmSlUqTgcHFBpErlI02atdKly5chQ6NMmWplycaVI8cquXIVyJOnTr58vgpO5ROU2yrpaFOtRn51aS0GlYPVGVAGqzewHKzhQhPQqObASIdxAQ7D1RYY5Hd6MoC0DGQ4xRjBBGoxkZm0YBZz6Mlc5jG481nN6QKsY8csNBliFp1lE1NZrhWr0pVi8oxZZfKNWW1dG7PmrFssYz1bWMdWdrCbneykwX71HYuVeO3zceJ3P6mxyeTPpu7kLyZi8teFvtfS+V7G+aGf4RTYL0NmDRu1Y8yYZQjj9ie5SIUdyhOILk/CReUp2Pjm6TPzoElLewOyNXOTbM/cIusyt8nazB2yITrlpQfdZeCG8gqJKa+S6PIaiS2vk4zyBun+yZu/qhmJbGk72JMddsjuLpZXk/cWeeyzTxMHOozEccQRHT3GdJ58YgZOPjUOm4wy9p18Zhw+GW3sn4w5l+UIrsBySK9ZenvDclfAgSOPW275pXcYP03GmxMpBseMxFzMUyyk52KZYiWXv2KNGTTFxoxNsZX9B/MBxUGOH6wCFKfjsrzqBVduvnPnCc6Ll8+8+Qjmy1ccP/4MBAgQL1CgUEGCGAkWguWyJ5xDESKtiBINI0YMY7HiJKBpvJodoYHtcAYhgsEaElp0KFe/YRjD+MRwjQimI7l6DqMYRQ1GM4ZRjGUsuzoO03zsBHN47MTLAczQ7BWrc8QyZOzclTbOPGd+GcQCLYzm6SKsVcYuto4cu2S1FHiX0rXQMsscsNxyh6yw0vvpsatAXHY1vZ5dg2zZtWibXUebZdfTYdkNdHt2IxplN9Fu2c10UnYLXZXdSpdcu+1zjZ58Y//Y033sB/oxu5vOze6hi7J7v3q2s+8jp+DYj9Cq2UN0R/YwnZw9Qhdfe/Qc+0erCdjjT/P3BE9b2pPgDf2rNjLqCZnV/tTZp3C4OkiqZ1yszqeneX5eXOX7Eiqri6Z6xfWiUvd7TesGPekYPekKPekvSv1vH30r1jwNrDG6fBtmha7PVq0ptmFDjU1bPGzbVmXHLi979lTbdyDSoUPBjhxrcOJEnVMozs6cKYeGlgkDI8C5c/4uXKhw6cpZsr///O8SrnWgEHafObbjL9kXMPnpvMB5TX6DZ5v8CS5vzo9wae6O3SdjbsiIcyMU+HHj32kox+SYXhNfM1A4N2dUuQX9kVvSndwKRXNrRpPb0J+5Ld3L7ZA/t2cUuQOF5450O3dCkdyZUecudCh3pbu5G/Ll7ow896B/c0+6lXthee7N/sl96FzuS7G5H1bm/uzfPIDO54H0Og9CzTyYMeQhdDwPpag8DDXycEafR1BEHklP8yjUzqMZYx5DkXksPcvjUCePZ0x5Ap3IEyk6T0L7PJmx5SmPsyS2qXSxSpN2yaZLh6QMGaxkysQiSxZ/2bJxypHDQ65cHPKInfyLxbcAupgXUlxe9A97AV7MHuQldDkvpXd5GQ7m5exRXkFX80oG8irsz6vZw7yGruS1VbiKR51gwZqt5xt/A7zB9mS88Wc1afpqoplmELTQwjNa1Ras33aMjcY7jA3jnaerbNJurGvjPYv9fMdz+hY7tF+/EQ3wgWtiGNS34NdOQAHb8kl2P5+iS/k0vc1ncC6fZfz53OPnzsP48oVHdhEmkC8hNl9+ZFdgQvnqY+1dg0Hz9ceyuwETzDdxP99iovk2/ZXv0CNE8d2zd0aKfd2EuF+Wvt5ibD9+Z/0+jrcepgGycqJNYy1bm0waOzlfuSwu5ONJAQXIU6jZpNLOcU0B80IlLXEmTORW525lNoUjG8nZFNPKS8G4dlpF47O0A6o/huUF/YyM/mFiMsDMbJCFRRcrq9dsbHrZ2b0RK1a3OHGGxYv3ioNDjwQJPnByGpJIUTOCRjKbU4zsP1zQh3caCrqt7zHoHAZo0dYX02IuXse5sNGXvebiDdxww5fguOVb7rjjm+L5wFdABLzXvQDxYuw6EXJJVMKIh7gJLGgio0S6IokRFMlIX6QwwiIVJ4s0BinSkaHIYERFJq4XWUy4yP7qiMmZnDmY3JN3UW0++LQoYCRFIf1WFD0tvcXgWFHyLG9LwWdFGSMtyunvooJuFJUIKaoYWVFN/xQ1dLOoRZWfqHPQRQsGZlS9escaYE/jxchtAsYUzTC6aEHVopXRFW1P+/vfzm/nZDpO58XY7QIti+6vMQPp0Wu8Pn3c9evHboBGZ/Bi8j4HphUvYGrxEiOKV4yreE0nizdfxZi3593F9H0P1MUHmKnYgl4wpXhlnOLtq6/M+7zPt/k42sXMqwOzFQbMWph4uLAYt7C/2m2cceb7uAdczL4eMFfhw5xFgJlFyHhFRF8XkP4oYswrEFtUJLSnwF+dAYMgSlCUAMP0LaeZJQgXSZIB2U3B7FisWPxiUbN0li+W3RVgxWIVli/WYOViHVYrNmCNYhNWL7bwZ7HNHhc7dLjYpfvFHmxc7MM6xQGsVxzCusURbFkcF3GxNU50GmxXFMvaPcMmMoFeXY9iWC37rs/BLd4Vrx8QILRtt1CU5Tfoc+WvT9tiDw5MBcAAMJllZ+vxPBEn4Rw+2efUWcAfeMRfSVfWlXOdvt5deP5z/7yAST4OP16/69BX3s193GxNa7KbnmbcyObPdrF0tq192Dbbav6TOOOPJrqFBeXffJAdjteJPIkn/eScoof7w/wKuJKv7KvwKr6G34Ifx1u9+0tHvm4wZ93sD86ZbtKo5q928Uxs7+fRRewdR1zxbWGC/7bD+wXgfwYA/sIfeMeHZAK0NfRfW1ke4B7be4cHd181XHlcHvL/vCd4xP7vFDehOkEJ4QmCI+EBwLyJRx0ZAHDGCbiPAgMI+ki1AAlXFncOfZJaQL9AfKMNap53AgFfwL/Qv0nkIS4+tCuBtxNwFVF1txrNFuTTP9ThmVFPtBszMIgqxiOWQOSS+lxqucu1SCa/+J/SWY9dVOZSvhOqVJhmXaZlQyKosT0zEzM1mZi5Tuz0FSe3iZ9xEmaKRHlYpplpV6zKhm3E3mtH5lmJXZSUUz6QuwAh+cHaShTYXXXm4y10LbH+y6iCrexiJyz0KCOQaMzVJl+BShQs49AlrwsuruH8Q4T9q0rtLgBD5+c3ewccnkorsmj/cLg8iVQmVyiNJrOjn7n6jcPNl+D3PP0BIShOkFKZXG8wKkzmwvzTmQzpnT2tWolYNvGE3nnrPUzk8zyYRGomYvrgI5+VXBW3v90lFAPH+hdre/Ea9zG95bOJLyQ6Q6L10tKKQFSpNb4xAB7fm6cyHdlELzf1lrv/rTalyk/Vvxh85lfRdv9LYWz+fPUEaai8e7Tk+0AGNBYu2fzqMYnuTLM74vkvq2qZHmgrAr2xvB5/2eEF8hd84BfX/31GIC38YsN0xcqvHpLzIwRKB/WJTeZwBSa5UoUWGvUGR7OTjS3JLbcJ7rhLtNCLPS1QYvX8i/4A98hDnGeeU2leeOmVe560cy3jEHOuobQFR0LhodIne0fRodGnek/+odDne1uRodYXele+Idfnesvy4fdcY62cxT3f12oOQ483So2hb0Sfqj2MjewzdYapJxqt/bBpN6w6jKRWw6L/cOoxHEQS1YuNs3eW9HLfOThGvTqA/WPYK40Ha+Lm73myu6Ug5hkuNuGNF7749Rr+eHb/uwY9YraNsJf61rnhd3b4nB8BsS6NkNMDdWEE3R/R/tVHIzXS7hDa3/twZEZ25HKZq2BznZvgRnGUqOAy7/R76x8DBnV5rdcb3Ya90uODoWmwb9A5veDF9LLr+89u6Fu8NOKTf330PgEJSOwqEZRwkAkHDyHfHIgMQ8TPR7hH+gAC6BHOOiT6eK87Nk99NqT6TG8IGTJ9tjdVGVp9uY9hwoEHV9Wh01f6BDYCLYcZISLdhx0pMhTIjRiunmwMQlSocTNpOD3V54hwxxMP04fb032BKd744mPO8HqmLy2ZRT3bV9aNoBf6xpYxIIJwDKxFjgwn1rMBhT/ncQ/3Pj5sxAMlpqDj9ojkpKIEbEnrBQwHC/qsLlCBZmWhUL8QL68VEsk6Rg+SSaXvHxYK6dtIClVSxi8wyEIQq3SgLyOuhK12+Qkc9CEAq7wCgEm/QPewiwQXBP/3SHIQAnEk2YPwyog4xpcL19tc8lyU8JCHBauGoBU/S5ngOCZZLwrCF/YGPPZRKzLGFn5SjpQ4xI7crhmwn/qDDKqs8smoR6RoeOAtQguJVhZZfPl1fzAIjEDghyNfH3Hh5LdDYIBwSD7b/i+LfzYcJsVDTdA/6qUfC8ZPYwUEqVNX5nfbE/WWdDPzSNykF1PSOlsloV3Cg7cFNPdWk1YJ4wQFIgWB47RdQqyShPEu69RLGAsZoE2STv1f94EeGAhKfFaB/vQvLKAHeqDfZkkHrKVV4Zkjvx/+4+vdZ12wqNAzx6r+b8fxf8TjiQT/ngBBJtal3w+vYc+sjsWKCPDA9bz67nEcRSGvYIfe/nh9vyZHuocKxnCEhVZou71R0vEUZipTE1xolbbHMFMxsGozOzy4vHe64ov44AZVh+KQorUyQj6J8wSXBHmU2NxVe+BT/GQGrSm0BtpUy+hYc+hhWQ1dOECktUDWHCWpk4nXUfXWYF23qe/5FpmHbZ7WiW2LIsWUGAYxviwCGEk0H3AbfNTBQLUzl5QBzhKK5FWObWhtWtgff7VXAfapvJg5UN83dVHXKQMyVpaL+8rPBrhtF+bQBfHHb6w/22kOVPxPSGI3F//MACEYY6Ah/CP4YICBui9WFqfuCq+sLsYQ0AkWxfuHK8wQ0HucAinAD9Z5Hc/k3VZL81WZoeucvTvZR3XvZoTFLu5i9znCwPsowvRCHsDvsAHS27mlvDdmcqdcu/04l3L+kAxtzzMZIMK/lXxVrtDNwkMFg//iGiDr4v/qGDQXDMgJuCNpCqKAcjRDyFXS7riRnysvL6edLRKvP9g+jkURZg0vNS3B+KhCnFgQKYBCwBhIHimhozuT+wrGCPuePukg3bE7Xj2YjjyklhHku3bdHwEYoi6SsTTDOFOzDG4c7W3d2RAvwYc70B/Dh2hMFeQB6HqIbVe48rFQWxRB03RVb2uKhmwZsQQht/cg8iiVPagwedDi7QsKQjly0ZMS23KVEYRNFXmKm0fUfrxGTgshTO0Q1TjHyB0FUPSet++rZDaa6RlHawXXRw7zEOGM9NV/iPhu7S2+RrJUVNWuUYZW9NDkSaR2SnuQZocYYXvoca4oH3wisOAaZz3saC12mHZUN2IW2RVuK2XJdPtxC5wg7sKOH97uCWxmGfU39BUtr+iL978mv/wgCrz29RJFMOY9QoRsScFbSDAUJwUR6HiCwEgPUNexFcEmHvPGi90OhngaM3SDAnVvK/95MTmytexxqKbCkPnVqL6y5L8qgYz7EOZFhllRYVMTFRgxw4oRbtuxlVHPk5H7wK6kZ8CzE8O6ODfg0/CuIA70ABiwwoZ7urtzBVbsPXPyEUNhF1Yuhyqsn8DoDGS2q5fh/Q7XTQrzo0Lhdeb9gJo6ymWl5rFKC4bPMCUXIVN31LkTnnZq8t0DURVoJKqkdKKFO0LtYy9gHeYUh1HDcYKgmJBL4B8AocmGnmMmAwuTLo8J1a/uXSjW9GazYwHQiup/3pa9iKqCgXLwJsY1jJCwzY4GJdhhcxQMj+AjizSshq6HWoPS9pWuewRCZIiuZHqAitdCiahp0HTb1u4V4D8dbTRbeO/yHTYAQt+/MlR5Og27GSqpJOBmgsBgzjGThKHCaLR1yAHsVfQ6Y9w5hDp7yPgnAzYujlJejIKV9U2xUsl2eVpEWQjVMXSrp9WrmtQ1pHfiziHIUOdJaDfWJIV6lvCwInxgp+UAooql3vnQG/J/hvFYKBl53+mKlAoxbB34Glr9s5VGld/rcf2EwePr2BHt3YWJyPnH5jDstnwb7KoZkJt7ELnBmqPFFS7a44H2QGXFKGHxCQVTXy/lSsOSI8N4bd1gjDDGasBDdSGTNcxg7YPvZEo/0jkgbTvSOEpkBkxAXXA6lzUecg3ZhwCREPvtu6kYUDjuyps2Gd6gQMWADKWqc0vTieFJkxch1jTcuRF/yFsQzjL01w79sHu8aWVILCTS7rKfmuzJBsjMOI2Fua1tlqZjsdZ8UNbiYwiHcWyL8nHtvsVPNIEH1A3AU0TgrxuQbc3hO9IWN7J+Xsm5QNjKxtQxQSo2aUxzGuCaq8BFXxEjxYFgCIYeoK4wnCQaC3Afu3fb4A2B/xaXqtl/HtXiv0FMisH5QLcBnwpBGnYMDDaaB/FGETgZht7wwhy6ce5t1wmy5Ioop3JslF2AIR+sQWxP2i+M6Ap8DgbrKzaEHbUxNtZeFh9dK3mJwO6x7C6zr1v02XYcAgCidca1xOVZsnFRNhhWaohTv9hsYwYd1M1xDov/otm3a76KfngAbyy2LVWdzmZqT0MKKqOTl6cVsWLE3GZv95FZUa6m9TJPoDwE18oM++4x1QRmqu/CZKhs2rD0rdJBbYtaS+pKWEcL/s03unFKml9BdpZrbCKh+whVTg9iNfnsnwLwKqMmBbU39FAlpJaQxg+Dqjm0TPtv5hJrWF1sWelO6a0AZYcPyRYadRfcIvDCvp5S1vRrvj3G14KjrFQEfL0IkV3JIJKzswcpKRN/m4W68yWCMJN3l8LaPXy3PqwUFJYmKBWgUIAMYbkcTaL8Ls5lSN6waD1nK3fI6FZecBR7WoZQNleXkL7nAnptb43v9L+ltUcYYjewS8up8eQIO9j4J4WjKzBR7dSFomJYjpINkvEq/EjJDNhDuYQal6dbz0h8QZInxJ/MFJuds0Oz3aeqRPx09ObNQaun3EsarTZtE7kes3ZUbE/kiGUf/lWXreP6X9pPtkGTirWmgQOCwQicOxLS3rPmQFvm7naesetIkU963QZKBeuK69kql5A6UvNstRhxwlkY7Br3vQ2u4VYcqlqySs18S3ZUoVmtiK2w/R/WoNu5dAvvmlGDlVQcc8g+DLb6EN4oU495jaPnnjSupt9B9TcxP7QPwqLspfkYCdUEWmXzDxeUsjwcDS8WNtrebsBOzj934NJgKEgIZfOarlnf4PFDWItpKpgHsp8Zsbh6BuZI/YZCyKibSnrAPhvpFjPMA95z0k2rJONhVlucNUIQRZfWyJ5pn7qdJ+WcyNxHQlCXoLJhmY01bNd/IJk+qd2OARSohGl0vVhx5IIJPgkneCzwOwpWOIX0ulnr2f3laCq/WJ6659qnp8flQQaXA180BPa3tC6dTWr/pSZdp7hHicB4D2UT1DtjkluOTqQ4KC2VN5novRCU7vhZGhwVzIhkZUIq1MjO3wsYyt4tWp3GOdGPADMZQtZ97B0U1bg0xdpxlwBeRLcQhjwNyCG7QfPOaWWPg31+8oQvXECoOHHvcuDl2Vd2XHYmP6sjS74y3e6WqDhe90Z263KMOjY0CQfilnaOStc0AfUzVULFUaBrGilXk3RDdWKBm94AtL0QuH1mVcf5x2NaUBhrzIyI79RWOnp1woa9ssWRli9OWbHA19FiTff9Y7a0GmcT29lxXtJCQowvhInDwN5F1epYph5iDEl5KHwteGVyVAhKpWCZYO5a0OuM9rl7TcVKSmbi4wUveaOflC+MNJzxodAQabRQBd7q0+IimzLPW1hOO2qGrfWI0u62I+F1r9IrcqCrbwD7YQYmSIL2juuLL9C1uhvlF0NsNf8ccFOonIc5mmCM5Zn5rVBHMtlZ2HKCc+kSd8cKexDWG5Q6ior5ojgyRb1Q+d4VjJPbFvjlC10DbKx5A788dQIjpEHfXYVQN2wwzVql+F6tsnRVmg02emr/TcAEyZfGQUm2p6SVGb83xLY/zA47VMFtM+izijabXlPDkt5ZarijYywsO2NvVnDmOQzJozB2yOjJVWzWzPxwcPN6gpYEBR7TW1hrUHp0o94e45oDbKfYhADwctaYXHKqcKCFwW6UdVsdJQJW/8/dZVSdmt5LmdB7lHO8f6q/XYJCUFIOIKKBCNYJIVghlbgc8dNiQ7Gk3Wev2Tn2nZT6r/TCpMdHZBNyDbg+h2VvXKsYEXbPPV6QaLeXcuFbsTAhNqkdxJdNerBUpiyxpBZCc1G4Ulx2xEXJtRrQQcC1aDGj7STZ2fOfu0HJmuwKJgd+2JDK7EcfeVyi3pCwPl2bVcJzJVwvfijMnYlm06Ngb5HLZc4tht1BpX+WGoVOOmGFbsXtxp5ITe4k7N4JiagJ81iq1kcurJkB1QsF8h8pV2RBQtW0TyGuMiB9ZkOk0JMWtUdYhNpjT4IXAPawGQzrTrAXjvubNIO3rtNgFU9UQvtupQ6Pr47MbbGccTpe2cSds3HRMsSI62YzcWIpsQTmeYG+xppXG612J0CiJqxJrJ5y+Pxdo5Ii1YKdpgzHe20GXihktnTCN6rZz5L6864pF28lK1SdKsjHspm1OgHVxSJsuOdx121F7eoBbCW7nqvjLMNhpNNo1ays2dnHYpINDxAKUD7SS/PwwG7uf8dm3BNhY39JXF3Xd06fUbm/ol8VY8SvNyC0ZtFP+nkL+szktdYrkI4FeKH9XdtxS3IvdN2QeqUD1V1L6JRkHR1plYCuVDi/wTroUN8/u/SDidfpgS1Pov/etklVVw+/w8sRwZuwO7WdJeOVZQrzvH83G5HHx7yxaPgGNvG8fHSgPQ0thAy1kZAOEZtAh/sNUbZJQn9GcyMKDbN9RGDFp+l4ucng24NoEuKb7bcPe5Jd+SyL1maof/LQAsUI8nz9BtnNlwE/R3OTPjkX2VSX82RZSlZSO58zVZyEKEShQ50smcKiYHB9TExQDiRMsxGM0JZ7Oqu4pIvVw5AtwAvFwOd9foIMSUwncpr6AXAwyWJ1ja8X0ujtUVkSlQeyOyYNiN7iA930dHBI0SaFwkS7TQ699vYqjwectPvMg5GzPgtePg9WOHzNOyf+kKKG8Azo5WT7f2pbmXZ0ANoKMEftHByTC8/Siq1vrRSO1tztDr3ie5UFnirmM30hHEP92MVYkPjiYz5aESaSju538dRv2X+XSeWkZVfVPwGbhitOamFD9mP59obAiySZDReRo4hAZtloJcqVeil65Ys+zRJ13QarrcPSlXW3Qgbz2DNgdjiwP2H2dVE8xjWPzAItOAixZ3HhMztGgroZBFy7LSkuOzIpGRyHsKzkyxTp82PVQlS2w+zjMXdUM3/X8R1R2eVz8z/5522FEaWSLRxpU0eJwi6AWjlAQ3qD4DUm7EeWwH7/QV+LBuNnu8eS4QYcOhZ/DNjHTC7kd74x2h67vdcAi35oozXtgnTsM2QNDrmg1t2CFB0qejl7m77A1xWnDwTYTE8kkzxVLle3j11Lnr9m1/foHpuj8efpk+KBjl/ym+L0hdALzphiNSKEUjl0D1WvBlIBK5n9O2LShJYE4kshDcgErJDyI6u2AXVbt3av/USJPSnTrNV/tiReRQpk7lkb6uGOwYro0B/hGtWqPV8qbOm9fqPTJmTgW87Ve5Fu2VDccoxH0NK0XG5Kh5uD5vkblmpaBstaB5fsotvKows9Ik+jjy6+06i4+M6klbOXM6ml9HAqu9YNo8RmZcXwZk8dv3w2fqOonGw22ApppylOIQGXl8TaBCF43L3iX32pKAv1dDlOGmoK2gnzJQ5rUpH9+GpRHBXMmRlh55/7vNiocbEz/mxJ6GahzsV1iEVt8RCv3a++09Rx+pagFSX6llwYRXxgXwtCIy3Zbts+AKt0OttjvuteZzf5xDmj9yVJEonsuNgaG1DxVKnyGS3sYN9YlVyezs/iDgtZJYdJo71etMFjkdx6hn/QmqCl+kKQAaKeNr21WZomZBIueuvuqLPrsF8GvS0PWzmtmFUsLddv7aU+k1KOkv/v9nYAWduiUW16PM4LkptzuoonqAuAAh/E5H5HWg05ZuFPRLGy0IfUqUa1Ei/c+F4xq+IwixXMqFgsVRP/vtlToAnYsGJq0CetL2e2C9KRulQy8G4quqkWrDXAhJQHaZVDqbdWO0hyi1RAOTEFPywTemIcCXTjQX/9bgeeJtKOMJV80FoT7k00yKR+pyr+wB5o0d729q8ZZ9gCciOt1aaZI0UkWwcqf2ApYqN8+vSV7vvBatDDK0qnCSSKP9kP36C/LevCDslZ+R1duJbd3CnSohWDpxnUg7oVkly5NXJRdBgxX1hlRZL8tzSr+CI8QSd37jnuBR0ACCxnajyp0wmMbqHqWP5fAscS7MKRsgzB/yz4Bwasa0OnSK+EhAW+hbjNHGfmdzEll9jAGtGD8z/HHG11KmLtJXhzO6MJcDO12gw7YSZjFT9bqmmmnDztQjWpnj2Lkqm7DmV5OUeszktUCpmkkLbY8AT1P1AIOXRM3WQgTC8Cc+Fu7irZEn5VuTX+T/DxiI+c8jD/93+JaOwW5IsNC4xtP8hbDCeUjvdIKIcj/yCd+wRpfJwltbYYxPxKQ7hYEKmH9S7QdQ4F2WrFYOcbAe5O+oznmlB+YMOSvMdCiXRiyapk3katVZHFIvuVai5FDWffmFnJLwJLVp9Z05VH6Wylr5sDUOnCHNc8rBc2DEol1jwMc5maj+JaqLhm0SsyEoZK9ai7qNGnrSb14KmCgiUMxPXRAXjsI1zLwS5FMSUZGorFupst+hGrLwi6c9TPy5WeAUAMePYKC/nTyHBkWOcVLLlKuzlZzdIHOS2KkRxZrJceq1IqbjXVFtarmci4mz4yK5prF6a+B7fDsNu/2p+/9SFHdNCeoK3G6eccpBu/vQUeIKiRA3DoSKPLS6IJvfQxC3InA7EV11PWzYjvnfx/xLvdZR9mVI8N0/DACBshkm+rtvF2MSG5mhb2FiK2RIrITbLf3a+K+JxtHHxkyP6/Wnf9J971yU5vvfvCG0+jIfDKbUY/6HVIGnQTwfG8Cq6DcROL7gOzMSWI4TIHvfeHXP8qVfdB4SseouuqtMyvGH423OxYoeu/gAl3iqaT9O0I6Ux5ZVL3dA8/MGT6TkgmHsU2mD8UT0ZpdJXRWlxeQcFgQcTG82d29p6ux+hYIyydoVnRGByGcbiv2G/Q8UjcRKZlOAHbEWgBLcV2qdi3OaQTVdz6GZNqwWgGexHgD/CcTdsipC9jQsBgXjOYF+KNLAYpMhwQeuxkC844KFHczgBU6FSR2IcOkwvI3t3oV/vZJMCQuXYZEqpYmxR/Mq9yTv7EhBLktEzMQzgk0v8azxtQpdmIAPMFzx7GvGVb4mPOzAbXJnK6dZlKYvII0RvwF3E6AVORgTuOORAwUCOmSNOoTVvUbK0UZK40UM2AD7SiSFpkTXUEmyxi2l3jMveiZ9l9AiNlIM5FLJpses49q70KKGGo0skXKmCBuQAsCVlu03LM2q8LngSnrSYxiqxqbkECtox2LBEI0RyL8nc6bmDgKckUBh1A3g4c/Q6bJCombLJqeFxGyIv23pRszj62ggUVJon/q2S29wYNiv8gwQQqTpUC4X4ur/3zpx4xskjH7veeGWvmiUfR1/L3V4ZtIKYteJHX9GWPyB/EtFyeGCCh1n0bOcxDudD8Z7MSAKIKgLlBj0+5jFXFFs2oqvXGCDqCVERJH9fhqnU9DZsRZPvM/AqasJNhXHkz8Si6vnnjz7lC3vjTZxsH1JBDPbiEbP1N0Xx8PbUdm3JdwH4uqolH0b/i3mF6iMlAPYf2v8bCgPn2RnK4JFe+3fofLApwHTJsw7V+5F7Ape9XAtaodWpKzI/NYcqdSslRphNWEA065HgjYtkLy/UogcT5Tb8SLm9BSe+sPozOw/bXTExiuWA0AJJ+wrRxl9seHASmggZcxMLuFA7IvNbevjxK16o+Ko71T+1g5j3VoWGhRr5Jb5gie6ZRwD63axrt72AA/SnNPmMA4qRiQc3x5QZFGIKPGaXUlSTnLEBF7GV/5av4tDEVchP2ih86k8gdM+QJDbSN4TQ+TR6HOCgrnPRnFWRIt67q1MPQonJ3oaBadGhQelwp15t5lEi4uoBfenRGVCjDPloOAbcubrxA7WVp20nj9IGYwtuKx48aCDXTsGhNVJsnQ9K5GwF5uvSADsSij9g0KVwN5bAdg60yZOxfo8ZDTLRx7pyK23aA8YWt3X5NwLLw4xuDB6Gh+dkoBtBqoT+iNg/cdfq4a6jeHJ9y4FeF3l1D8s0jUrCA9W5IX9oce4ziH6q+4p9SUqhvTBD6HUArYgHoS5ttLv44C/iegmQR7ka1sKi3r3q2wpWJYZYWinlpdI4FTypktByK+D2YLE8ZPhoiuuUKLwHdtNXYPlIA/c+uEJSoFXjiP2H/TfwliudTMmh3zzH+S2r97COl/s1Pm4k96NurJSzpyXr/l4e8I1LhtUNU2ml2CsNVb3yVhw00SrXyewCQo8OO9er9U4yT/GXhMIZvneJLS8xyVXoXqqy9UDFKRCk02jbIOLS42L7yxhYSnT5gPAxKa7NEpVItHT45rJWfULNO8S3PqX+DfNaa1z8rDZ+r1Zi6ZABtGM/bRKTTUBPxvZAO/ulInDQs7Wk/Dau/a0LjTULvNO0ByO5sLW4cIcNxSVEGM6CQO6zr4NpjnJkKFq5mTSVGWgMQe0cNQ3+RcTiyJQ0IS3JrUpK4SrIwFGi2kqKS9x7CMBDB/5vw6pbCgZZUCVvzK6A9uME83ybJfsWI6fZIz2X2RA1S107JSkB8nxTLvTWL0mfzjpIEnOG5aHpgMiP+JTEbyPNmEUmurbX+h5jcTYM1eEWl4NARnarcszxsBnRhANgKc+1IO2YsOOW8zfLOiTcQwK3QahmSwd7gSgj9M/4ltG9xdV/1yuqBGOkguVJ/VdTQIbzS6TucHY295+hYr9h3tboLVqy/6ls5i+2si3hWzxgGZAO79Am8WqjIlGGoZSncE+GW3atj7VNoXBRUsCe+OmY2nte0wDBjPk/ihMB/5tMkf8k/quUj+l+1dHd0/GdCqDuiL1fb9S9rZWWnP+tBq9crqq029eg/B8ZIGECEBI4VIfYMbMeq9rPSDkzAhnZhuxWeP0vWyGaKLxdEnEQ7I7XnrtIIgcd3S1rbkxF9x3sVr/40h9Zuh3LZbjtgSFt3khPIbWr8iuVHkKmLyBv4yUrd213IQ1qTEfedzPJnbrW3rztQR/ItDP9TX3Hp/aC/gY0IeXvgFdnLRnNbBhpQAYzcrQ4h16nhaw4F4wb40ngaCRQ3P81AcGOGWzRcxg0QdiIPNNVtNFz2kr2e4FhAjJGgVLAF1H6E/9EL3RNCmfoK7yAOAL3GWMd7d3metqFCEFgoeHuJr3hyaNiWLVNbl2NUca2vy0uuLq59emIm1j4idRJ2F0c5FrI/HhJpZ8drGezU9YLHiuHg+AxypR3lQYQQ5meXIx5kFjZaqEN/agcUljvf+DYMbqqLG1usGX2hJJLwhpInrdCcZsAcOlhRrKVD3donQXSgJC0vEbAUMKEXjMWds9fXuLJnYs3wMgAatlbgWXvUyQ92mIK5teJoTx1oNiCug01qjQlLMYIYBmZwmMHhAidSSLukPqQf3MHaOd/PrMS9AIj7sTMsk6Jch0rULM5KC3ddSoSnU8kPWBSNF8/XiLcTdEjMwBgt+Pe5+EjGD8P+3D6+2DaJ+HD4mNW3KswO3+/sWYdrjS/2kfR3RZrXRcZc9j9PEEJ+1xguDDM2xFPkHflvzEEdPAf6Xn3v/fCBNdKl8hhE0Lh8SPnEpM7El8tMJcZzsoNnJfZDXRMSpJoGg3Ael106UrBTG+2RHYJng6LEJOcp6Dp6VY8GIBNwaT58+6r9MKdLvqKtqPm4GKz9nEMSxR6Bo/G763uUDumA6hGvLw0OoFWGsPtipj0OYpw5IArhycETjhU6RzqygJAhLYq5D2kRRYc7TSN8eelQE76A1xKPoh9lrfsIqaowR0hfxPX1DeFoLlukHWxv6vrnFjg6QOu++0o41MmGOAKBLufwVYHwl/Hs7Jx9+OHov6SNN3ovCEYacl7gdHIQdnpzvyIXfPM/lWrdp1y2QtWD8dbo8EMQrF+3bOZHGgpToSFCh3PdVAF8vXN/kvFOVFxrVWV6pfbZ97ZOTRJLQYsJgUxEq/5fyUz4dI0kGDsHo2n2aRifPUH/LqJxlau1zHxxZA4HITj7p79NWT2mrOTRSAPyb4RZ8dQX1aY23JeM2ujsS1XZn6Fl067JbFehw9RkuExWOcqDwORuOYMvm6VF4XgrmqCvSFw1syz4oBvSNrWak6NS/3P9ysoMYW+eGop2l0WcU6pgZyQuX17+M7xPKfK8q5S1o+c3RwcyC/Fi/68kXC/j+S2y1TDhY2V+lJj5ja/rQWuCvD6zVdzCVD5ojlnBLIKfp+758P9Dz52ltDWxSJrmb7rDvT1PVnhzVI6iNq+ejq8biH1SFRM4MCBX4HkvkKCr+iSG/+9RAGmxF7KmKe1viBQvII68xrA342Olt9kEGZ0J/KuaX1ZghXeC/cJFafsYSwfFabHUKFbxP3DKCQaXQ4P7BmWLiBXlWqUlLjfrGpp+gR8LnnIy/wi6Jgjztq9BbmEKpS8NE9iisbi2HeStRe26ftcZy8THklPpcwejvmw5oD45dC/fLxLHXHwXf8Pmaiw+hYPc0mUvhOKW6Bg+dWtTsZY9CC5XVXISyNsaPWBAJ9QnWDAx0Iyqa2LhFLezrTHCgxmt3FRL5z/dbEu13/yR0urfC2pMJQuN0DwNKJkcLPvD5HVQ0ztMbVoGz0hbZ89dkAI0W9BQKpGO1SZ7v4aZIB5zUV1lgWJ8wg38lFLIa2GT/a1DEPFWpYFxtIrtH9u7v5r88k831cQUrCgXc82JASWMgv9a2AjVN1U2Xpx1jOqgJ2JNfHu4OvRb3b/Cp74FfurV93Q0MTJrVufSI7TqyTYvcXLYrlGh64uK5TcFwoQ76naxSiH45fUSmmzmR8QaHdn3GhzJYckkJEHpNppIqI3ucKQT8FUFXbbHtuhgRn5qjJVUUiEbRbMwSdHO5reVeA/y+FGSA7QYOFE9NPaStg263iKqw1Q6puIKT2koW6eSEi5oXivrupUOdWYZXFoAEN9qbfNTn84bPlp49x2LCOZxpZGLq/6bOenz8g6aUA2WHNu0VrRohuygKGab23N5FAgH8DDj9NB5+2ju4BPeyMsNW58sAlL747v8QxptdgK8ggaDgyI1c4aL48A7X8hrSS4MkZ9bxRyUb8tSIU+xz3mvvX20XEvdcNUqgQ68kPTKuCSgQUYsIl2SwqqYdsM29tGLp2jzj+zvd0wpJ2hII80bbOC6OQb4X7YYXdbtrGW7OvqRCTrcRtb4WGk/YlYyI+dsTnToRbzAHqIeMEuBp1WurQPnRag7GBVUlakKqCk6YVVPchcjmiYZF4xoNDthIoLQghdSc9RP8sNZyfB74ypkC+gM5CNrMY9q042aL8wnNs/WqW0j6q3L7Fejy2tsUeAbxKysZqrxJCtsCNgfacOPjxMj9a2HNkEebGpGEKMQnbhR8dmRyBI5jypINcc97BG8ulatya7qLgvGqFnTOw+WmhGlmkv+0JD1KhTAWdojtXOs2zPfap17HBG3B4qBUwFG2DT1+0FwPZXQS+A2Pa0cyzDJjOfjqXb7kot87KUQryrUjth/UfELvPlXvvzFVS5FFl6NycAeBbwypcd3wfu/6zg395t4xhs0IDBLN1sx+Ctj4ROPbrSuNr0kAfuFkHISoWD86RVYb1glqEUMpC7kX2UFvR589JmPx6c4/dspOXpe3IY6R1PfunBbnSBwjcOK2Y2yRwWquJttX9GXb6eCLK03idU5GN0Gcy9Dw/C/Ed8evhVLKzi/MShcwxgBqHjA96V77Mu8V1cp7y14BgrUXfQuMMaL84kwUL6hM4jRVOdoIO3MHia4hmmubnMSo1mhly/GtcyPeV8DzwFQ8Ji6ONMwa6lVOki0PRhzCFVjhsTyCQSb9U1eopcV5znxhG03aH8HjSUhbpgWoJaKZU4vjR/grShmGAxjIJDQJfk/YNKjzxnSJ8IltozlWKC/MxcL/qDVNh4qQzajvQYBrCnQQoNAJ41PUL1oT2X5khHF/c0JvSBVlajjCcfki/BimIYg8GPv24owv6ZDJ93dHnOzqRnAH2gtBL9Gm5tXMn0BfEgu/jzVg/GhV2VU8LCwtpxFglCRSCcSCu2fBiDwygUvwh+3WYpRN/ebnTSQt5jSM2y0EUEKNUwWayFNtS0mR00YriWJKjupJk4swAKJmNEgCczQORJxK84B84YiXup7kpLEWMgjl9SM+u96TVjk+S0rOS5ZlaOsl3qqe0UutPyFKX0iA8hPvycCiPWtwhL0OQjKpOJ7C2Usxoa5gF9opIv6PCFzErKqpwaIBj5Lh5SBuiB+IFlfruJ60mHQbAnBgSiHjmjFoDVOJ5CaRtcLDhsX6swBVSypscySVTHqjoEcyHgSy1OsGYNpSYezedKpbqPPeAHeD7BjCGEcUeFiAvPfugWdPJhEkc06SnUfYku2hLAsyQZOVJyb6pGYstGv+HdVwTodfnbW6U6h2bFGbKuur0+TmE19o8I3G3sUzFEATRxrSmdhGoTtqOYHsjXRmV6w7+1bQrvV9c2tQ1q9WMkz8ibq0lAn4JBkV2sWrHxEjDxzNIr0YNwU1KvSsAUoPZ3VPH9omKfDBWZDUtQKbYBUeMjjW6gYppr38QCFfhel+vkYZbtpPJzcR1VA/ziVMv+0Mz5atIkpZw1G3domrTpAhhBoiaGYPqFyRkbpAzo70UYJlNgaMGqPyhYiirdKKUpIuyB8TorqTSyKzPb3+vCx921xDi4swcLdXUNTVzz/xY8fsOjea4mMch7mLHSa0RcQfb3unbyKuyzQUdD31DiIh8CPqqWpaZ4H3IpeYwhcvTe5vlLu5Yk1jibM4mgvg2I+CVuRhId1a7iyOg2CfZ+Fby7mvbbgYyYRl5VoOQcDxfet69X2Q8wHS9QrDy6JORTH6oimINlTss4uNM6uCogejakT1OjYXRIWyV0zJ5CcIxiXHrFbcK6U7KAEU7gpiX6GAGeCYff0ufcQ0Fgxn5JYbtg0UZOqUGNsspMfiBbz9vVZ7bTGpqr6vix0gPubAZ1dXe7DkvDYkF9+F5gEPw5jviHj0Ez119Z0cqxjgDBLMCFT/krehcGT2MTQBDvR090Fn6lYGwppQV49zpgq1l4gzFD5ZFADudkV8ypqSwBFiJGtDLy2p44HwLUAsStkx6yw0fISAN+8Kn+8p+1XH/1LXLjh42mU014onBpSlUKNEEROEbZtIf7kyYRAtNe30Dgca3RPShoaYJVDk0SBQgHdQNo0BSnoV0EWW4EoVu6qPyjoqA90oETXH4ntHQfuG3Lg3UChbEKuJlj6nba4fV3+uLPvQiakjk01ClMK3zJjVN9IrA2bIZgwiRyOQ3ncSDk5v+GehqvHjaA85+tQBDdl5LRLOZW64tNsd4c61ElRZHfFp3UlEIRAL1Tw8XU5kUj/sdx0U1AC3z2LOLQD/HoPqPdPGpVmmxQpy8VTqlPl3WY4424+IBhbchwaWDTt5hQxhuFaVo/NEkJmCfaCIX7YGV6arEizsQ2IaLgRkT6FEWycGpx5TL48Yr/iddevRLNPhO5jvQVSe6j83TKXf4ORP+pvF0e7jcUGGMRZ8DgbSUU+WhoiEH+VtEJ+A/n8Cl/QYs9YTKN6QqJs/LQJ2yDIlQH67gnSGEPt1xQXppgJqW3JOeb0TjHzyJuovT6i9j2gAP3oEyBSomAT38sZceAmp+KjMUukXXbcKHmJ+DJRnWJtQkGItAzDdbqueLgpZUycd7RmlJ0glZOkUDzNhqpcktFJlC4kM9fmP7YU5ZRMXsFhHN41JVHWHdlgj7RGzz07OWakLv1kJVIa/mLPDMsS+OYTGc8KzlxFcyfOVMxGtfHpImZJ1HXH4CwQSxkc1PRE/wVEFx1UDi2RRVTgfxHQwcatsmVp9ye+b+Mf0J8lFWubeQQ2q/tCaSJ1coI1hhxSXTthuRzyF3ti5hhXHCrHFOQSHGNl17fH1dal0U8x3pmibguDJ0RfZfRCs1cy+0RG0EKb9swnLpTOz2KkTyOKwiQDTyCg/vRcozN9anHMqpj0kLU66rMSpKEEsnloU871NiV7PdtDvJApsLHRijbpLV8g28MhbpOoBoJrwo7QsZVBZ0qDGoMojrR/bJYAwKPz74MSB91NuGjL8ao1FxKLGoTowng+jonMCntCatmhc6xhGZXjgZP5xpcmpbAVxofi0bJi7Gu13DdfHw26LcwbnDVxaFx0mkAe1phiC0EOTHLNvTF42aS+WjHaJxbIkvNrIlH5VKMqHRfuJnSrnEK9bZO3FHAw7ARK1YqQE5MX5pMXSmZIVbAogwCmEkQlhAy5PBVW8yjkhWHVtxdqfcYtck0rwB2Bm6ZZ+Ody9ZnVmprA4PC2aZT5/0jlxHrQ8fQpVqAH+clFycR4e6//reGkfmAzMGWZLzTX/v8PSvs00uiwV14WifZNlNGviMCYfPXGrAwNIXbcdIcT9kgk+/G2necLQ8Fxhxg97Bb/Avx0x7lrfyoI6il/SnLyaFiNU54+vWOH4f8/INBZ/J930hIS1dYxXwjgXP/v1QH+nlra/O3vpzjwPLFzgZY334PJmOld/nfU0ZjQWhYmTx/N6h/G8En4RJFQ/Tc8t5Ix2F9H5v9EBY7n3L3+jyOGbQhqRjwQzPL/mwbLF6NQAuLM+MciAFD+C5L/29WXSAFwvo+uPwpYYE1ZmgKsFd48vu6HVUqf/AKVLlx/+dwqF0mxQwVX2GbvaNZ64lN7iaJHcU0dxNWkK0lXClo0KVtlBa2FRPZuWaCDsIo+aSEQAbzRpdgs/Fhf/srHcwMQ3bYBjB29EN6O1gGY+mqahxfeSEgF64jTsaw7wki0AzgJr0XK0IaaeCEIRoLAEQEIOdrQIj3K3z+WoNXqXN3tubEv9bRXbPqFrLzqFzdu9mfdq1Lpe2G8q2+p34PremwBUbdFAawISfbN3OX8UrikzMJjVT798M/OnT7JnxVaVQIQxsA14+uwedFEyRN2rseGAYI/lUsnozI9AVy4w8daD1fF0o/v8XaJUAXoccADSvxK0jKIYCQI2MSOcqXqLigxNFL4oXf7nmtyt6pMUhP7aH8nyBIOnaMmLuHSEdT+Xepu5obwPHKIqbT3j0ikH45PYVrLEccI1nZVISHAgFSF/MgWFQC+kbS/mnR4hfUrkXRq3fCbyk75b6zn6sK1HaZFsZwNOLwy0zTiPeWcoLzYWvP2iwpL9NPft0F0KiQcuHjS+hwmncpL4AQyZ+5uLOxj+AMXvGhtnzxmTBl7c38nyPa+J9ozpaEIobpRs4Jvl6t/HuigVXFSJjnyUnDkLN5K0CmAFqUcSubkklT3tpqRfbln5jhiR907Q40dLqajUZs9uYVkYBtv5MRRrdGRHXkDK1/tkI5iizcFu8aT3AzewZ7JrEWLUlk+epQwvlMmJY7bws1Q20sjsgOC/G0lqvjodsqBGihDlkQF7LnGIm1wgS40oOzmqwTve7OVuHUsydLg8iaSm8ErWGRkrgvJ5WhQoC9euk8e+/x96oPelO3upqHMzJYev0o3ZDHHxQ3d+49jqY0rSRuluLgvVZmEAODcAnk9zIpfWgxNmXdNMF+y1FJeNJHpEUt13I0BNqVVUaJyszfIArcsnxDEsGFDPN4agBPB4Pvfqj2sgECe4bmJnI4Dms7YJtIiKVvHbHav8Bmjbj3wN5ttbkSUbrahFF3OpPKTQutEcXwMvaen64O50cQc7ji5edYoGm/mvAmlzU1vgznQmM914kzGA3WQmiD7VE0ux4EcLK9hu7y7JZF9Qo02apqzFVmBQPQTGor3o2XHE2ZcVabAVf9mhlBi4/HvHoj5xSs+RjcKE8LHK4M+1QN3DetnEVTk9IKvCkNyHYnhZU9f8VVDpqiy7BAg58u5ntsX1t7+267wluslq+XS6G6Rd4LK+4NqyvAVS0bPEbLpN2Zznb8WFanoa4UesRv/5HpnyDvrZ7qE/C3R776BWV/2nydXUHoZOoVRGhEhEUkO/C+Szlk24Jz3aMbUwtofa0UmMxnElTZI2MYePH3lE5IQfnMdqPu8LMPwbtif5z/j7VNgBpeaX5jFlHU02Dby7LYkfUCJ1Bn6nm+R5HP5p7Ui3eyOR1epwp0fduj2MO3NP2mUvui8iywnzSeFfal/NoHtdT+EYrRkdXGgDSDXPpeeMaM6nbGCT6R1MqIcDUY53UyXgLUwY6DoMprJKf2w/+u2b8erWdSWOvf/Vu1cTeHd1D5afLxkrn4WjtL3kaPb8TUqUmRJ26jjRfNuWc8FM7w15SOuIqSxEEuW0SGOnR55pyFOcUuL/9SEfKzPYErf+3hrMyjllH6IxHFyun5QEzi/c60M/VMXjX/GfGVxm2B6yGfSq6aFLZfIRwKDjGl3y7FU5wl8uBULFMAQ14ZEwOajoeX5cebjdixY2/WKBjv/jU9imjxaEfoaZHs+iECcVKcIPgByPFRyamvm5CDPd15/R3nJuKUdBlawOeSSICo+J0EYL8gIyIf3a2BgW9kOtcxaEzxMHo9dYe7SZM/spK9qRzyqh68ZC82kKDRrkgxJgoNrvMTu1EDPFHnb4CipXoJBWbLX85T71Qw606KUnMm7F9hueh/kxouFeCMiDq4NXsaidBc+DN3Z/lfhmKQYZ5SRwTSlf9SPzKuNkoR09eyZLFu/1cafVPxRM04/wcPocdUV5u43Njs+s8xKwARyR7pI1pmqM8qRmyCIFzhgNqVESRgdFo1pnRG1whZLLX3410XJZul1tfyToRV7ZkAS69THSUEmHj01v7iNof/kYntmShxa//yQRjR2h6HvxCqyq6OYnEpM9CSQcfKT1vRPjwaIGcQCYkIUdUoeoo4kmH0zPLjl138snu+iyNA5we2ulejB/vT/V2omZyq1CrSyZE/UhgdDvcA3Wg/qYyCLY2SyjzDZG6M9xZn9doV0kneGqtooHhIIHXQXzkrcEPEpkHBwsbhd7D2l9hC1ZACpQ9qs7e29kAWvS8OMMLHfE9E2vmgCz0AaJKuwnrl7uAnNQTGF+obEtOdTYEguireM8/JQLN5OvfEckQxBEUkOG2xJc/PdTCXvHL25vT9WkhZTtP0029roqOddSiqywRnLTapON2A911KuXVIeqA79krztb6vniZ4OYO//Qi5XYV8zReNplJYrPb1tgediwRiIGE6EwhKIpz/1iY2eYTkh5dIP1Z8fkK3yxTnLdOcqH7OEXXLJpkMtvgsGj6oBiEgMJxKDXLCA7aXdT34X800bCdpjzUhvT4PUM0Lp6xc3xmYEfVjrmvJ41dWlvLVd7EKOcI5MsuRv0ftXlgNeO5mVXro/RisRxVvHxWsUD+ZKRqvZkiHYU2MeXpI899z4paXJMLJqwH/BhDLedi5gnzjKlSotLVcKuKSo87Q+Pege0Ag1IIU8iiLNAFkEbp4h+sAAaVr/38qARCvHuByOdYel10zX82WtrHHE55+48fu9/lGLJ8qlU5EQS/+at6Pdj5rVEiyhrOXzMS9eetpnH78mMbO1RznVcA69nvioxcpv0nQzWTDjz4v54KuhQCqcNeTkTc8aFkwVrZPyh0a/ecWsGFKq4rH1RiZKaFmUkWXjT2nWYxgQ4/fwb6tCBH7NXN4rRlnAc7tI5RViCAiUZ667/YsW5IzVvfE2Dax8SqnPk41nVT4OaPO692JdMg3QwOWVF2UmoJ1NvDMhPqhOcqCWvo1qsf6SitzCjJbwQE0RhSz3TXNxTRxDQox/9fOXCZoUdnM632PKOXdLw1g2c8z1nSxlH1BHZcwxdSgUTpyFlPnnsihQU0wmyz2dcUvvUvXy2uJbUijRnjc8Vh4nP5TCyrbkqJkzTu5ksryzOnCY7WAWZSjl7W7J8yDZu22UX42LWfk3b9B0Um8vo2bFLT39NI/Swb431tgsZ8+fZlmLW2/OXccjMYF7474JXqOATZrL6qbnHUqkbJQNXdn0/yTvQ0FJ4vW336nS7kycfglIqe72iJW7Ofcy9ZMU8k6eBC35P2d2nFhA2iSkkr7zlxPCvr5bxEu/eAZ5lV8spYBCP4TowEeBIXsrzoYD6bMye61EB1aprSZmLmC0DOaT4omx2VTZtRAD0zytl7ETuSwShn/Y1gIClv7F4oYGf7ImI15BQGD/3AKSLmEs5a0eLAKbiLOxgruwFzofswLugVswNVGlwLjPS5uDP5MbBZiPyORl7lo6+D2tNWnVXD5jQX932ZtM9XC/WPEbDicsY2KDb4PPRBsyPqm414eddDihD6z7pclVZcLeZB+A4d9cTukI6oydwpg3z+R9YhuZrxTCedOGSw3yQt8EhVU85hWfE1ZhFDT757knxSGTXePn+Canuc/uYAKW3lWysQ5PWJkapuQyYU5hZWUCFBJeSMzg9W29EFG0UnqMJGBCNc4oz/eNk1tFy4ePhrnOdEaWT9qBTEnrGu+dOJACrFBWSqJ9vhzxGLZ6xGPNJD176Nrp76kWIpi8rnWrfcO2siTp99hhkAqqaGHkVrLmLCGFOzsRMs1VADzPbMyE79BsXiNnTu4ezHr8HOLEMaMqTFKKNmMmE+zGfQEJDmNRbVgdG8aHXNpnVF4Tr6ZCe3G7GKICtAljxhShJQHJ0vrRnvI8PXEpdSNpEw74HuHEuuZTAIAYG9TV2OG4WqymCXje1U+92m5lmDpcOUbdSCGOiD6wtlZfTL6PDGn0CZHUHUAtsgqbrMHBhNuCq8G6GwcDtOYCi4fSItawSTjke/srmY886KvhGKf1uDKyFB9qvdC/7IlTZaL5x4/DmquIu7CDyHFh4D1rIBy+vZItc35J11xN3I0dQCqb7uNXKq2JOtzAW9aEDKM3U8pBB1P+mF3KME4tloUkgalYizgqvorBw0Tn5Bs5hHVhjBFuKdDYpRzwYJuZod9UzDrOucl5VzkbQThfgNBVnNkhVKKcRS7qQUI3H2ugvYW8RJhRmGUgSIAyoc5GeAFT+xzTEmBaPiqT6+uTEd8gye9fR+yE9Iovs1weDySQqIALRYCasGrllccMNFSyB31RiWCqBtJ6IKwR0wf0S1OubDSApXlYADq87CM9VDi7Asyl74TS78JeKsJUXDrWhhmNpYe+6NwKyBwM2K0bDMeOyeM9qelE49IkSOD9ZPTjYwM4X74Yp5Xl7t5t0QFeFm7YXIu/A2b4nknb+69ymyLhUQqHu3zeH54xzubB2TT2p8scVak2HWsH3+xx9MfPJLuCbqKBuWWBbP2zrlcModDubS72z0PJg81stlYYrdw0q7nCdz877WNADM94yitXWoIcvgjo+X6+i5IZhtqOALjoUnay2MogMPsYTm5T0/su1B5O3Lr3A8KEoRAYDpgiOAjQD25cyJeVZ07uOLoaKpIBwRah4LAaJy5Jhvfhah7uYe4aMeXbLamABYlnLE06trVxaT0HCGP/BfvMw0TWILlUWb/YO4zaQoq3wI60F+jA2mR5pflg1ea5umDA1iKVMnroiTTsFZD+6esqH9CwlDRaWA0XpVOS+A/qRxDT1ZdbkJIWS7/UGSkShVk5bK0kSUnmZXw+R1b93F92W57JJfmVCt/VmV9cwVotaUkg/Wy/BVuVdu0aiad7tUtivTOCFKbA8fOesAe+k4nHsZmjgEK3gGXh+xpn7EIl4pYD99GwFsXCfWmk5IoWdYBuzTMlyh+YP+cozCa78hfSnEEITL5j7B1YHMbqKCnMo3j5G9+nytAaP7wE3E+2g0zijc/m85eoZnruhpGAA0eJDXj4xxiTeTHQIt7dtAQysYIdXo1AnpaOUCc+2ZLODAXBKAKo6E27ppOwdcOmsHUuzvgCp0pnZAvtbyrmdMlFOjbN/jl+0FGheeflJSu49fghOd09lid2MICAgqF+wYrTs4jlb6JsSi8dEMVkKt6H8Cxc4Hbv6DC7LCVyJwjrjUwxNXeML4lxdL3Yz72g3bEmyNns79dUHI++z3kpaskTm34sueK/kBEZ4Vj2YwlZljb2HTi0yqCP9PXJ9ft6mER7tfKfVPuxo+7Uc47iAQeZ7hT8nM+xdl3We8aJFP8CNGdVrts9k4mDNp898Yr+ky15ES9Q6j5M+cGhc8bLLk4yNEN1kWSHuPJdnnFheShSQBBVtDbxnwWzfkbfHGYWjStO2O4d8AmJZ63GGlWx+KtjZf1CiudhEYYLMiKB9WbdqR0TenEESSDTIq/GquNYQD6NSuCNVczhiqxg+E/13CJBbstBtu5tdciwYV4pXpx4Ev1kSjOdRAyHSN6/yyo7KNJUjuSrj3D4tLkBYsEjHq93g9n9mou2kaHmGsJjQw+8nCUy79KNOP6kzbdkUePP4urhzx81JoUgt2UjLEA7RYfAemCS6sjsfdQwSTqHGpopDNg4LaVRKvhAXids0IZd7SnhtgMrbntYd+im7PgUAbS0sY5tFF9cd1oeV5UhcBHOmYWKcEMV2Z5qi6n+8CaJrzA3IIGnpQt5k7wPeVpnJrBYo/89xXD70OvjrEeLfv+zdo/cw6I8f949didhor3MK9xgDdNw47yiFHzOREb7p6ibYVE+AoqMansfKNuc7///heBo0YupDQMYjBlhd05lqnqNsDU6P1KqQ9kILY65QRQUwt1qZ+mWEXWKyHHWEMvzmLy9aydxmtUpSSLWWOaTDEXQqeIVhpBS3Ozt639zdNX2F7dC3bmxWljtY2ySZVb5ihGADbF10NN19JJNsyjMwjNweYtY7BlTmYphdvQ2cHXQAEHXUanKXYA6dLYi1fGSE5NftjFlCi1J/Gj0n/qjXRfjcHZuhKe3RGgPtP0gquWi7rDK4yQ6CNlfFN1uGh4kfAEf4YgDjK4os0MKsNHyepiROicpMbuRcSyjVTJhS8/pQgKhdNdhnFsrUQfDIRDMKc5wPTty79nzUUweK8N3eQYPKDCvxheRQn+Q4MI5601vF04pOhTv8Tt38NXIb3p3CbaghuEzGRWBDVAd8/+7CBnHDbPS0uEcHGDyRNeBTJ8O4zNGDJf590Qc5k+At2vjZHw7fdP39m3ejZQY/VhYBz+gM2PnzjHgEtBAgHcZ3D6dMXleW+2jSWJ9+7EHu0lE2IEPo1FVcGr8u9zAOTO3bu+WIPGEyNrnSV30UyqReeXBaBi9+lA2F6tumFXIhPDJusKS1XunFn5IubElYG4SmI8f15VUMpUt5VzZs9IaosLZ4f1ZDpTrr9el4wWRqRaWEV/WIvRJ93WXJsxfI5BMRPrHccMCaqZPIz9i4vblaxw/tOhfS0upojfAjtNkK325cqik5UYKNOVllr+8FooHbKhWythRK1mhGIT1UDJK5+bJtDkAdz3o9LTUuVeHk/3i6cADmvAVT5EkkC70FM/ehBpGf/KAT8BBXKBI/0kQE4sLSKTvD5Xd/Ouc284lZS3HTwgyytQiA7hGRoBOrmr9APIWybRyWB5w2Q8SHuKyRAJ+jm4m7tieqnaEPlXiSyVd9L2iBaGrhzZ79X+oy3dlE+l9t28DPT7AFmr3j3ZZUtUYMvPU1Bddi8rDvfx0OF1rODM5E/2Bp17fdcjFljBzAWPIlRIQEG2vEhaiSfSD0VuOFI5PDqWSpxUroOVbJmnjJFX7tGesLDKhViZSVy/fS9/7kwYEAeFm+WIXYiwOMMx280yjtrNd7XEUiZcTazq8oEDgoHXKascBPiCRU0hJF9XKw+PjI1UeSV9/CMIiiuu0tDJ52eqN3kTDVmDrMzWdkUcXGlRA/VGhOpg76mVNzfOpmyv2FYMwMOQDyLASatqbOdI420ga88R0yG8if6zWH593vS7O+Apa+q9wn8TTB7gnp13PXOPO8PLT4XWt5eYyM4I/QkpROoiT1UWPz6Om3itXdP+PL+qdS26t3dAoDY2D8YKb7Tmcpod4LwuRgulaxIND/Ewq7qg5YVwCsvJvkkvlj8sDdCGnKyBA5JZ/R5xwj0LfGLV5S2Fvs4bE+tyry7hVct6VvrZtEFkHrRiAyIRcGf+4ctYUcLDxDVBlaww3x3qy8tSZM5PkqvVf93dIwugWPNfoKUoRQt+YQYJkYBHjzZ+3gmRACo4tqqVWhrKzxnED5BJNHKWD7Xq9UCizYYcdHtvBT/Do2DkWaGeYZZXSVFm8JnFpFsxYm18UWO8/Tt05e72s032kZ5XJ3apJjpztPYPp/FkKVhhbpDq/OrdKae1vb0QvK5emyRPck5fFQYx5BU6/Eu+WiFOM2LyNsjGads9KwAok8srJ+agTqyk2my6KTSP7PReF91djFukJW+xb56l5Oiojalnw36P4kJqPFHgIDdmjqR65MrF5+65TQ40S/u7ETp67t67sE4/c5i6d06wd455E4Y03IBpVNjtX54PLB0owbXhmkhevYGXO9hRDDYfZu9QQmZLtG3c9wujPd3VPkrIMl44ibBd3pTLAc4uEHy5WaLJsRSJcUKY4w00xHPB9pj0+CGXVGk2evsqMb0SN/N5X5D9iEtWAjvuxxk/Ycn1hUC2ReLzP64IlZFN4MtDF1mHTtpk92GH+ta7mQJ17lG3suh6KpCbUkFZ5InbDVZomHdZyP9jjit3OlgxPwAEfoTS+I/hfdVJ3TzdFxXftGTxHF0Vb0x9Qb3LZdCjmjmFx+qOjSxT2s1yanAxaokuGv6vnWB/HB4UwgVq9uZ9LN3mw1dzEjp78EebEC2P+6Z9HkYyypGXU4oXhTEIyyTvRAbudKwEBwo247foXClPfomfDkwceipY6FmJDFUaaQ2za4bMauGN/i+5LGJnYzQJsmLxdEiTGVdF9AJQzymKdYgE4XcqrAEeq07emJJ35W5OZ6XdcUmcDwDmw2hDdWllRWd767KfjsoAEh4b257HbwuzbMpawqTgYYKFotRlBLYD9UGozGguE2Qq5PB7f7GM/OPAu5R1CvjQvMhXYfu0KpYku+bnupCgTfghnQMZ7UWAgLIaXGjnvIgV5MHaovNnHxjfzeFyg71QGL7ZS5/mfROgQcdIv5FNFt6nA9hi+KWrSRQr9UjezJh6f4zN0mkQZIDO22cO225+3AxO/e4iF7nF7BPf5qJfrps7h8ePVbg6Ah9w/O1kMs1JvtiTh7RZAtorpwLd5T1l6NdA1mmUjpGIPVNGYkyLVM2T8LW8AWcFfz8hSbV502Ci54FzccGAiKD3Qg8D8ve1KTbzG4huUt/6An33jPbro5n9XFD6OCFROe43i7QOmZ8irsezwrBWWDukRlyZR8DDwokHmGE68usq+CwiC66LjXm3UbWm71R6fRCpJwv95kdN44u/r8357Gd8eSHszsfJ+8Y7l/wQwhgap0sNYa5d+46u4JmAnOUL0cMsZXuYoe27/2jbgnnzdb5m48eW/tlW+BRyfb+2+VZmdDJU0Yg0hDSchWfQw8Pqc2JOFmDqf+O9XLXOPkNrflhVODnz3B+Hv/byMuoy6nrWTtuo3vszRYJx4kaf3nvb7VMmWj+KlF+WK2o/ebyYOXbXvt3fgH+BrI/MZ1+Rg9GBUE3BuEyZjkGEJPuNktanAk6bRnXt2jekc07lrzyw1tnN32wK750vaWlvYr1Jd6x88GExxNS+zYm27fVK1KS3PV664UKz0j81TmlRuRmW93FSmXD7C4yF87qvZyKb1qamhD5Jd524iiWttAxQB1Z8Cql68evkqv+rT1mpaZ5z7kMxitFxSZc83h45hvaEshdaalQP+W7W9Ic4o8+IlOP33RidTUqWPx6cXnj135lxaIR7YS8H7f1hPHhnspk0q+uZNgiZNcoyzZ8M2dZxHj0zfBRGkSTRdS21iekeQHnyk0oBJ1onCOkd1vHE4TUeTEojbDfTS7vgEaY/CsIaInyvWN1+aP0vGnr6qlFwZhcZCd+dUZ3mzBkkkJpn277Qcr1PBvP85nN8szgUu58IGN322z4iXNKhiIQnevyTdc/KcNzCy2C8NXilnQ0vuWVczfINiifKUXCB47QqLee5DXLdKv+A9VZBwbgGVT0X//D26BysfbzabVxQXmAfM0UTEEJ85Rb4C5A//qXmCs91EXmCY4TGiko1Fe1eQ/bN9Rj5lkmSWeN7/PM5rHuc8h3chw0ma/AeM/Lso2yuAMl8Lvjp7YapHyCAQ9V6l1oXzRah3gULOTxrpQVsLeVO0gDb45weQQiQEEHt8tuH9qhZwJnO3uk38lwFEMqhRic41gZtPErAYHOavb/n8Jn47d+28StC/drc4WZY8Fk04WFRTCqtKt+KN3ZCHf+bpoh4MEOk+uuhQmA4aQ/nreB3WfyabBeRYx6MUmM/QbF56MpSF9Y+fNhFIA2pwTOGYSxhPFa68IJILYu8tuUFCyMRJm6d48gJZyiU7l7EWZtDJa9oYhqVNicyQmMULu2MnLoMF+3P0SALFLiL9Qx2tOTF+wgw7xsq0VWn53ulMzJE1DMb7NYh6f1b9KialC3zYcil2e+Zc29znscxQsqRpEo59Ul56JjVZqnJ3/NIkTsth4f8yNV2oAs29PzyLh9NEF06dEqrdZs06zBNq5tWHix/yotdy2PPPXcajEcCxJg8riOUhfe/6368//yAu9dGQmGgmvAIHYvAlS2f5NTe7iQj0dbunD64ZB5HnM0Q6glo0eU3107eES52j/RE4M+X1wgc5Ng9TjdICb4Q1paCCUui/eC2VYRxPT0ePQS0ASrARlCMLcOPwj1kzJ5rM5fiZyBo4NX9jB8AU2ZC33vK4Ewr1ZHfGlxKgf6PCJ889Nfzrea+YdM2yi7qoEAnTnlFO0KoMaHwJAPBaNwOCPTLxqFSdeMQvwd0ZZQv7G1i/p2IaDu1m0BJKAIBDVAYtoTyDaZeE6KIubknTpMfMAl3hee64VNTftjBnVIK735YCtfQo4HV60+F4T297cF2iMMKUZoUNDmYKqptUxc5fEHZo7hzn4J9KdmwvVG6NCSEoto062UeRnvDzp7nvOpsKA1AX94dk2jGeS3xR+Rj1VFGh7snV/hf6jPBEWq4ARK7vXQFv28JDoVGj7LNjZ3z/8xeFqP7hNNU8JWL4ZcIP7PGXmlNZ1f9WL3Hr14Ok1796Qkfurs76u+J8A0jhC2Stfrxliqnrui3qWEt39MjguvNoFj7ZVWKk0JlFJx9/JHjMelY9PfgcQsp0qx17vClY7uSBR6zxxIkrk//yQV+fl2wtj5Jw9Ovolm4SPc9v/hYulkijjE7ZVdyzRIGdnwDhoXaaEB83Y2mJ8QrQLrF7V6RIAibMe8we+K5JaL/XMLcUie+xzy/a9pxYsS86OJNgIjUQ0+uQO7AD6huNENdOVeDsQfgMxk4o9y3fC98ILkfr0LEIRyY3zDoSoBzrP23pzi1TKsiJ6U3pwXWFBSzA5bomwZ3nzcV5sXPzJprYN6EdFPBxXSM15eKyVZ8t8Ine/E9TAjld+slo7gMYfy/8KH2/qufbvyAqHmVB9b30IUwv+qEmC5kSil8xOpNAKI2dHXuPjGuk553NXTOTBn4lejkxhpCL87rzWVBK04jFS2iMwAsHjXSZ/x9LqtKrQEaif7ncOkhnv7eR01FNjwoXJoKEt2F1ZftY/V4Dbhw8S0Ef6EPI6uFuaekGbP9cPkMoFGBJuy/SZNOwOlI33rjgxyGsHT+DBl0zJzM8U1UyE9T98rBh6AYOo5uO2yoANODAXTE4Ix3BGmSDP9RMwBlF4/EszwIcw4sGFM2q9dAW1DjNSvs3Er7kg/J4ob/OZVSx0EcXwRLHucwpPHar8EaH119oIIg5sJpOl1z8IOPUUvQcBrFrWf8MtolM44Hyv68o/NRGdyxx6d0PIBvZcUJBB9d53aKzXP8pghAbZz45nwgzYHjXBw3HFDxvxUrvWuYxEFcoOzp9ziyYgsxihDGjajNHkTGJsrqVTvs6kf/jTQRK6ilxXlRUBAm6le0GTYGY9OABOjnjpHx8cqoZsuH5bq7bPAKdlj1YJnh9lgUGZAzUz5MTLbA1sJ+88tlxNm/u0/4IydorJ6RfyK424gf3SMfAPGprm6Ks59e24PvJg2RX27evwc93bp0kaSu5d8GcYnZ7d+8FvOfB3G8eDetUnik3MOfoXIlSItDTmKKKhnS2XGhKCOxqI72hkGtn4tgYaCKOxsCR0Dck48gQGxseikKh8IPuVWocmUDF7rDcFbDiAW34iRo9i7GDwnpI3WCKKRBR7WqYqXgnXhj9H4AAGjgBsHbREZWbmfvhVz+TZ/GrMxVNvqb2L1UDDzhaBxFGEx3E8uv/9eE21fUjBiapBEohsRybi2Jsx4g5BlMZuXvfZxRgMnA6/DcPDDYRa5Xj6VhFzMz81xgNk0yhH/Tjay+nbn9ihnDFc5XW7jvnKsTzo3qxW/VSoHpsVEAZNh0/sDxozPSgVkmfHV8YQdyUyEiDewiJwMYUQgJvhKomGHp96bWXfKb0o6+ME2rA4NDwstR8MUMwvAluFd5eKThVOflzLZT4orcB4P6mrIHNkMM/DVscdP60ysNblDqUAhuA0IxBORiljZ1SUpGIvLijdHjVlcIYpG0naUOgNyidHAssfIjqWfZaHKkaGgnqUHGoqWAHbgXCZ8YwG6EeM3EtKhE1i1BMXE4+iwc6Vo9LxqViHIIFP9Tm6ApUNrCJg4VscU3MjCPDqnUsIkN3hIvkVAgdZhgZYvpYgM2NIzDYfGw2Wg/I6OFMcSgj/kwYzePrFWGBl61rDiJkgOnYqM8Nl4POVdsyZvZclGpGwjAs0BTwaOg8ZVzgJRwmkuxig6ZvoH0LB9sqpH54m7/GGBXz/jwrGmsKDsGafBf8UAMmlIrOQ7lYqOYreFpwZ1uV4SpKy4M9IJ0KwGJlOCxCo5+OonPHxTjZDHnxrPQgmB7GDzgVe8mYLQp0xyO76KWXpxWSj2yIgeSCF1iBjaUz6d3iPhBtBrxxDBYyXYrDybA4TXHEl4FNhiX5k74U6BejC08oDlnXSxd81cbiZFhsYMyUQO5Tv+I9tHQZ+m3gn/7sCuEZWloZfb2Cet76/oGGimnEFYex8Cn82UWvvSegszdi0kIt+5uhYRiJxflt4j4RJt6PgzaJiZsSbUQatae89Qbjqp9Qg/omTV9mI4HGYXsU+lV0cnKjdtqS4NgWIiEl9N+VXdtA6id6c2LkfGsIGTSGnlzssYaRZ2xZy24z3BTBp6h8Ufrq08gzcmh+7lFmvhNnwSzgTMRy8HgGJgACjSuTmlDQ1gf2gqehHglsnEgCS/JGRK660mi6ElATvH/W4y1L/meeX0UhHUyFkMePNw5Tb1isTtvJUngLZHhoXfSj68xC7hbSfyTePM6TSRxywWXuPy+t6uNfLb5O36w6xXC+uXF8BUTAE2+I/zUptGmWwJ6brHO0vKMvGMGMTBLBlNvELD5eqDUf26qi3mAwqDL77pP0zH/k4lx+82J6yly70s6x/PzC4Vv9Z6155V5su+fFSYwy/pyz4+PxxNFJk57/+MGEt2kOr5tC8Z004BbQTmNMCLm6V5IuR70NeNe/tEIEBEAO7PSH1m3bgaS9Ljyrdl/2BvN7K0NqkQrLaBIGq/TYVoVGFrvjOHERJSWkctKNNSS4oKYGdj9aLErJy9PoEjD9U2atUWOFqAzYwDQY0CGaHGCrh7g0ltR6VU2wnrWd2j8BaresVhPS1bqCmnWtlesAj0lAH3UfXbKXliZHv5FT72wuP0zo1DJkYeC7PtvQQPwsRE6HIpLj69NC23wn2IcikRIVsQqfTdgH1pbjie2L0DnYW/cF/J0VxfX0x6z0Rs2GGhP/AvbNsgzSGZZfyfw8kS3EC4NnoTlYGiWxB8/4N2ARBLqhYzVMXL9DlhlLxRwhtY73d+WWPMVSrxOwEOACxuudlTcl+Zx1fj7M7yaGZTZqsJRJ8UgeZbPN3L0fEmlEqCw7TQvrFMU07mpeYRIbjxfj8WzMNRaMaxkvL++eQLSWtSJi3HuahdnUJYyzp8Ivp2+x7so57GAp3vtMxd0/JX4Or0G6l4XocQZ8dlSrZMB3DNrFXCwpF7gzujHsTqtz4Czw44YH2V+c1rHpv2wi0ZUMLpZDam5iEx8XqAvci95MngwT8GI8QVC+eKvG13azKSrfC3gheQLgR7tAiZZLNeytbFsEI+07GVQYevgdvwDGtx5emK4pT3o5ebrwTpfV/drPUyn0z9GYmWsD6IPwKzE72jNaO5iMcJXaqUtCFp+ztrWfaxd6vLiOJ6mJvgunUKFboxXud5gK68Bh8Fg6HyOz05cUuGfoyxLW9lUvDhyaJaV9LikR0fcdAC9OzcCzQPPOMSVotmgU/FKwoxkNxfStT9mFQ83cC6OUitU8DfJFzHLL1IllTe/eKlLb6POOISPRnSa34ZFGVcyGyOAHWXcwX3vZtUMV8xgy/87+NoCEZiqLhVS9sjZYx/pLApOQTd9iqNhMC9BZAOqHpkeVaGo5qcHSgwc5DHoDeP/hfiaWkEPAt6IprW6hfx8RAUf7BvKVs4WfGC5JfmiDTUqgUN59jHqeXzyX6imxb/9r5L559/cXPPGk7BQPDJvYSOb/VyEdTdMBSbH0enW2/iJU0hk1n28DVqvgAtaP6IKLDV1TN2/mIthDixEGoNVx4jvDGufz8wtHEBu8Y9JOVdHlHlUDEZo5VbLJT173bvXoOsRHOrJ7C1p9HW6k1c1mcxO9ufEBYO7JlUcrTlS8yKcmNu/MyF/xn+Aw2QUYWXewQnHZteOxGcY6Cm11cBmb3ZqwG3ditFx8JxmMTyGXSXbj7i2Ryg4hGqaTWJzS5tOHTcCWeOFoiHJ2qKY47ktEvLZGq2OvSIqf/oYvoFSPZYNUMpWOPiXuJIFumEYs+VGsCU9mknArLcO+E+KksAeNSGxtDOLyAKdO9N2Qu37MbjEv9M2Ru7l/UVVrvPRWhnHPBnhNNjeht2prFswRVokx+LLvMqFjQfjd2wPKJHig9X8rcfrzIhG8B7OpFj3uW/3OfBi3xjpjX3HR2Ywt5OS445c25W5/EhjIylMF89igrkqZpRzOX3tmm4dX1drO6KD7/+HF7b1n9gzdn3/Nzf60yKqgDIr7CKWg8dA4NpNM+WxLcGVrWBKoVeQpTb7RYORSy/lEI+veGnSxCRMiwI4vVFNfr1soP4fHhx9b5ZhXsJFKr4hsIzPDxLLDx4cbZ19iWjsLSAwPw8a/e4sZaoZULwk5RZ/PdLlLKbv1rD0yO1+rlQDlXn1PQlMXkcat5uS+pujuvTicFIeLSCL78oN4UR7cx0Kh3x0KItxz/IQnpP/Pu4CnGCW8wzJ60WoReeqSvUwpMR1DxN/4RgWy4KwHXzHZJIinCU7/zY312FxNJfgKwKZcEF7msIW+BeUVNQ1pUJvGBmvSFinDJxFBY8i2jv17eZ6LGxOSsaRQUDjMyyeeRDw3WhF2wRZsVIhwM3EQAyEMfLxrz5AOwzxFgLBSPPuZEbseP9VX/LZxkCyUWqeZuMXDXYr34Jap4vG9ug3GifWDUi9SwEBuvBWseL5pZsm4Of8k4YkHSWV3fveLBgXfcWgRmYGm/HudKRupxSdHtfFUK1K8WQj1Z0yusTUOajENincLscnYDJyTGGLQFpgmazUMG5TC1UOmDCpnMkZ33P+VIMFlB8kp8diBbrqfkdp/qYLEnuKBZBE57TKQ0YR/dGsYtvFk5o3vfyL73Ev/BLzgGp8R+e3a88g5KVsaGHB14iwcu0/DW+j/5dW6cxZauCiFrshQUYJWUmhxizwSQnMDtqyb7uIH1keeSVAN7y99JUsT5fi5Qr/TJhONkC4Ep2NkvjsoGGRmed88stN2tfBC+aFKARaCTnRkvFzWOCk2MGjWBWHIyT+xa13968rb+pVrLCGKDD+Uj1CIECjnjoUCJFruXjQ0SHA5B1ahSbRDNLA/XoCFmInL8GQz/fzkAANCQMOjQfw8FPrlIpJfvfPzU9/WqlernZyg+8d3+Ya9376mtH9vW/kG2vxy3NFlJICGCwieicfhoUl4cBEeRcd+Y+tMJhgKwe5BwTOJ1XYCJYJGHrwcl+SjlQx9QGPRCOFA1+p5Mc/M/JcoHJoGHrw37DA0qJGiG1iFkGgHaVDPdiGWyCxYhqe46OenBBjk2aEgCCArt/LgHFiNIgdA7IkTYSFGIrmJNeNkawodGSiGRXgywsQpJy62ceitIrWdPu/otC6LJ1h1JJ47fr0lTffvKMzd9O6tvTqqRskf68wfS86AzdQCT5knBs/AMDxXJp6Fa8itJC6bsNoOUgxDUBuVxtOltSVPsbTrXzDwsdoPLsDk1f14sRqvxUm5ehzsDhLqrf4RELgxWRT1roGfLkPuBbwbX1Yh3CtNa0FJRQUVgj7/Qc1xo29ovE9mKaBJW6uyOiz4k+vF0hGT/9QrirqwxGylS4cTh511wvr8kJ4kGMEG8nY5X0ElUDONuibjeXYVGb7f3ztROXMPnbyRRonpQrAEf7DrbomBABrv5f+LFNAPNFWHIPkDV0clfOK2aNMnmbk7YHwPhZFZlsblGpZsYvLXJVYG/XVR5RaVf29Ujs0zjkQrRuhff5w8jZWnt8RVz4A/DITpc1ZFnFY7iVW4diAeqsenQy3lEFXzxRWqIYxEjwSiUSeIO34VA2Z2B7x76t8ajJXYCDqcAW+tR1olGn9TZhFzid7S5IJzxSOz0m+qsTZd+WGB4P2sDesbFAv9H6NYFTcv/zwF3xEg3mO2dwXOfsC0FdDH2v9bMbux5LMQzl3wc++j3McXn238u9ezftL0M6pEZVtkfDDdTqpyuTJU14I3tyNPOTPH1ftRrz7kHfWY78GybvzxabR/RPDpSfM8/FB6BX06TVjXtyVg1yJqXw5styUZJvb5aeFk9FwLKPsmVOi8uvn8uAzffL6zbFeo/W/AeZsx5qInJ2jfXffYsZ1M1piTJ1iqCUCndZMvlLqG7YXjXEzbOlLh9uSJOAbRct0VWw73Mxa8A5TNKCAVnRjuZcqj6qL9G/srflN+cmM6rRPpLhu6yPsFR/xAFpOdkIDHJimom6k08EZJFn6sOMqm1dncL5jTx6QYLPYkR0h0VmZlRExe4N+s+b+tA3LEWZVy1rHH/LYR4+4mS4G8Tzp58mCxBKx0f06iyq1AcHYs4DiWl29RtmO6swvm31Ga97kWLwZ6/o/1c0qEQO5Pz7bUsveVt615gT83lQ+mbVjnAAqm58LKV/ZQkWxf7mw00n6GVqwr39C/OATAHmVL6kabGwOPovtuYQnzZCe63BOUw3nDdq4mkrdaEUXajLqfnhUp1LgWLLHmAW3MNX2HXpYtqLOOYP3rNo5N/uM7Uwcgf1Vm7p+FuGnLzm1o/ducNuiaugmwHfP5b/2+v9HmfalTl4zAkM9emHRXdWf97cVLMvSnTt97s37DokHJvbUAYQ7jZ2hbSfnQqdvWIt8fYeWDZRv6+aiEvt72YczDNzcEAHlff60tKwtqXeTWRDtt6g8wIy1T3ZTW1cjCfQHt5W8NAPKXn++t9fsuYHpuyaZtGokh37rQetfcOhg4dVNaIa7j9voLo268mwQ0Uvw++PqT9dDnJCu74YnXmfva1ptL/3RYKxqWkP2t61NTfxc7sTIOHa2tb3+fxJ8vD0ecUO0vXz/oGqyyAeAEemNAzZ5fxfTyQEaaMbgeDDlTEKyAV2gLnr0dmw2AG9xajS/vwX2uNpC1dCIWvx7P9hnW4UHGGJkZTbjFAJxgJf4pDjW/ntckg0z/hkIsOFstZXZHRtHUGlDiFoTBdmPk62MOOCmQ6zgXrePS8NeaOXgkGADDQs87CP568xQu45qQOs/0GZNd9XcGkGTKZXD28sgLlS0A8uJfQxDoj/9KYUz9ciTsDjNIzwE2jWnUzlUfHZZh6ZfOjtwbH6SMq+i8SyW8Xh3THgHojDXcoeBQTQt72y453KzuhQoCzbos5E2v7JcRgH/lF0zAoQ8mHDRLevQm6Q+6eObnD+L1wX1mQDtkm6FR/u9BTFqTd5QfJmLro3Bf30/CfaPfbn+WkJQjnGVMZnpsuV7JM7DgUWb1/4DLmJKQlZ4jvRVMYG8atS//X8QLpwsMQhTYsQ7lVQgrZm0KzE9Nk7/9QNam6nOJa+hCFf5xBdsvCctWYPEYPR4mkBoQ+OTIbyRil1clU+gLfzRFcXKFb4aMcfr8fzTKwwMTN23HEHGkitb591YWVBRR6HQ6hs8OO9Aw5+ci4I8xY33G2OJLjFmXIUqS1CORNRytIz+lUB5mQqzlxxZyuG6/9sEUfz2gHstGOWgOatldOzBpBW8Me64DlXHUeCMW/vaoZsb6H1ldH7EU1rEfhqjJL278E/BbVN5wh0xU6G/PbQV0HjXLvyjtb0r7ZLJemXS1VD6ApyIUmoRC8aVR0AA4YegSNKtfwcKFkko3GxNg3iEvJMyC4GGDqvt+YlpzGMIf8VlGAPNVfELQ6QlkcmoOYH9fqBeJdCJholCcdJTylkz5RSb/opDfAugDPzYeh/7PLraLz71kei/7NOvC13GA7RYP/QDzsEs5dGLLta9zIqnwSXUIdytgZ8H3AyKWv/W/V+D/xv+rJBb8+vuxNAnvbdl8fzpN6FVufniaNwIwH9fNB+HgGgTnBYq4W1CigCVJXBphD4JtrtcQ0bNLJ4HET4HsN58BIDXHPZGL4kIHY/bFcv8npi9M4k0nEmuP743lng/fvY/vg2A+bNdbX3kS6PyrBXaAYaxckOg3I95jzH4u98TDSIqQCw9pouvCf+vidyPYYXVcCDW7bDjE+6QLWiuK/qJOdkD7JSC03y/TPL0BqIua53MXJPETf+37JHGLe9cCa9kWXpHbfiJ/8ZsM5UqAP/5AeCq4PrQKoPOvUu9PaZuOoUVKEUcB5WByYg0Th6XsboFe43iHAMKj+bLOXZaC94X8rtxfnZu4CsPuhO9gf9U+Nq4be5CSmItII2mY6XFT7lOv+qGASOt6y27h+HrWIR7uNnxkNwXLAiCGcHGR23w+eeFCprILHg2ELMEJpB3STJkO2DiGvrEPHUm04rGsLxn6XLE7QaQ2SW4OSOjOx1TqlohwJiukkwai8gru/z/CL6ucQcBS12jm9F+RR4A194RhUmUDjz9TJR6cTptJhF/R4XwqLQkYd47d0UPkV1bW4ADOGPkn2SZCCTlaBilERM/TUQWMD/dVdgYTh6EtIRL24tgAtODgUprgoNtc/YsxfNIXu28TNMm4qo8vL1JmnqeZqFBqCKAzjnpxC81XwvQ5uVeICJ4S6dNbdIYzmYE4r1DJFzOymFhqaMEyEg7l4GALcMP1bunFbsTZM5A6B7gmtQmf4Ju4mqdaDdEfJfkmezITiXn0IbMZOEpo4pbOFr0qAeLi8O2fqrILAA+uuAbrxJF3JR9LwsViWAAw0O9P8A9d410c6gMyFo3JirBI2piPLzXrb09/6Jo2H7lyeCBgcOQjF7D5M+Nhgz/IayYn9eZg2FiPozwa0rtSfh4LE+S797B2kHAsemgR14jVc5PdSzkkWiUdhQfcvwT35laRyWjIESUKQbIR0OBnBgiMOJXZ3wDKspEQ0V+PISmZPPAqEzDoZZ4Uwslq0lcmnf9t3RStuSPwRtW/i87M3/Tq1N3rtsd82pHb27EEtlF9Fjg8lj9+Ep0VGZYyKCoqhnCTjMq9sp92/fz5ZhaApCx4dUrpnNNh9rh+1drg16TTZ4Jzz94eyp63aTECrBwjrylSLKg4MP/s1CmK0S9qKz9Hp2dER2Wkn6dDEilMR2CpBAJWTrKjFfJovoAmlSAbKP4MZgxFoVQBJhOkXlSC/ml6WrQnlklZXd9ROoXDODTlPG8nYD+m0+vumLcOmu5JkwCnMfGgxJKL6ygZBHaNSaIfSaQPo2kl8nkolTzyASBMtEdeaej6ldFZnVeqP4uXN3u2z3WHMFHe4SXBdgaEcPDlYEE7UOHf/a9Oa6rOymU6aET3nUShZ4hbI9vQDdA/+4JpA1KQU8SeXA7xhRevAMSu2MOHMwu7lOYR2VO2/i3j1k2s5PB97JjbxKkvIjqY62fQ2CWn52k8UYcNSJsYkHT8S15HLV2iumkc+fPKqfNBaftLpwLwFQ5DQiYQCVdahjcWzK8+FDgRR7Uf71CQq7t+zgpUNyv8Y8hBr4CDYxFlRMNS95vBIsoRnp+Ut5pp+qCko3jenQkk6nIGJ4J9fcvRqw0o5Zg/YBZCTF5b/8iIF+knN5yy2RIJyP6VbTNAn9+A9lFKk/k55qYl7LH7JfkwUYj7Ui9IP1aVlblHVxSVMFPu8f0+nPmyZrcCsSgVaeP2QwFrE95L8aGesWdGzqbAd05wDaEkpvcfQBvjc8lKR94qc/66EP8kH+YQXTPWCw6YJc+dFVYY7T1L5gEV0SVORFzoBD18bsXaO0GVHwlocweV72TDWdKpVjrTg6FRrcDuO6EiMBjXBoSMy9EA8ZWYoVuoDFzdy8Cpo214dWjWNZASDHEe7ROnACiGzFRjKCSY+C9I2+8hN+PWDLNtnzfC3vLTpQzm/0yqmUaYKAMkY2RXwMo0uikDXUqkPP+5OApma1Zwtp2KZJOra5U+BGEeANXoChQr8PIxCz478AycHYnBfCOwP/zWU/wOgNPcF5k4+2Bx/+BhNbDyGD1lahcBo1U+GJWpH5JijUqxZFAyLxhAwyVV948X2EeWb4x3wE59W5EHCcaddkGUsTq0r9NfZ+idGxJn4hqLEja6iZd6eX+XHPpFTSQtTL8QmHreNRJAlFzim764FEo4y8DK1p7cT4T25buvD4+qhMRJ3tHQ45/rj9xWpp1LHQmgLm4Eo10vUUfX/u1ExmhCkG0FCUIlKdjRxYx4CBfAmqTXXEPUJXHukRjikZ1gJocfQMRP8+MGh2oZD48xMQQ/AvfM4sV7g4fT+o5L+ptHen+1CfLbcVamBrEE7Maz3cJOnu/MHgWi3DJUCvDDuIQ3wAA8k+uVo/K8P+96JpmGvnWLRs4iV5eRudN8126p1uKhPo/PJ56AI5fSQtOY95f/G+kA0B0sZWl+XrNERDAXQsP/CyExuRMF7AVsxqe/2sgIteeIyD9GglaOY2pWefWB4CubjSCKaSG30w4skK2f32FlTNwXZDpQngosqQLIc93YtutdByHaqLOvLx6JLU5lwIUX9RHWRuiUKe8aqr/Cb9EyB3qWjyVxWXhdEYAGcY0p7PEfWL5gmJ+oQX6WA8pMQoNA7AkLLkydyl0inYJaIjvUPxVAdyyfRbqxccN5OjErgwCd3eqZ7FiLIsEY5l+blqylAwg+AA3N1Lx47GjdjD9vTfgXS7eAhNhmaBjZ/5/0xD84JMJO6+wiF7gBuKtxk3QBfBi9cVMizm/HtU904cjuz3Wt4X4DIMfn6ZbLFAbzH0DC4MHoBIzJi3roBbsifq17rk8PGovhYLDsMLIXSYE3+ZvOlmCVdL6ERTlVcx7eFbpfiMFwMBj4istVWa0i4gJyGxCZnER8kKRaFRIH4eWqyRVzIWglfZJ7vnYdLlQsOaki70CCerYfrUQrtDD9jPZK/i0GyhDb5GNFz0tXIPCnnlQitVOHczXy4OUrwle6QsLIK4lbWVmxS6F6rWmxbXZcr+Zlc7mZtPDIhcC0c6kjqFofLrlMLOOeeq6CGNoZmKNXmNt2PwVjL6ubozKkaLCUOYq2FVRwUp3hOxfuSB3u8ZpLlrjNIbfRDyyg70drABP2m1z7K9KoucwylF8bnL0FICXcJ18+G0nBYg1h4+2jOL+iUExAgoL2eLbD609dCEzbXzrldrdgIRgoPyj6W0fSI5ajlWgtiJeHxSOGcXrds2c8+MH5gzDn/oQgUrXYfboDj7zm+c7c/omGoI+eiBQW6Lk6CgfiEFRmMYK8/8IAwxWznjAgRn4iTZi8vDBJ2/jddVtj9xr8ueR+Og4+0/lev4EkRMAT5RWNcrNe7ofQgK2r0OQnzhB6HhnFbff0wBf85ps9pgXlQdSqSaXrTAHrK8yDRtVCXu/+1H5z5X83wY3927UaK4yBsypIXFLq3hIiOimUTCQR2SgqnL9ep84/wJa3v/vnH5zT15cib43nYbEsLFa56L9eorWE1E4/MIjs6662MVrOBZoOtJppQRsAA3R06TOa62Cj6jWr1GGghWJ5uOW1cNieuJP0PBpCTqfd2+b4gKu6wy2ODI3EgJdWY7V+GWT8sGwlzQGDFUg9P4KP9A6xTGewhc1yM1K5SaEolaeUE8lbp4epvO8MqV3tjcGyMRiZjbSQyw5SI11rcrYINUteZaSD0C9NUupceWlg0PpKQDuUj8GwsRj3nnaCD348l25nMI6uW0di/tfTI8ar55820LlpDPsbMekxmRNeK6qkHVhA39fPw9ztN5rO5+a/Xp+CEiCYTjJ+oJ92RbkqNJuIKFr1mp1MzoYeLPGfXZKjNMJiZ56bDY0oryI7YeHLu0Joa55Xd53wi0huDYzTaaPNROrnuZ+au8yufEBAdqEIORUHIf1tGjbUDhVFZ5uogqzpuqumZOeCTPvbLBLVgaMdOLL1d/HLC6S8+fHBAmHnTEypkD2ZzXhybh+Zuu5wK1dQHO2Nq4YeXtPBvXtB2g4bQXRL3BSCf53aXQ/8DrtHhxz0rI90CMnPp3PRiTpKyRH4vjrBeppOIQ54lWOhm53v9Zv5CoO4B+3FtnJ9J4p/zGXNMRotWEFgPFvLIuRj40r3pSDBKFT1HCXE8LStsBBwgevUlvxA0vsIiI/ae0ouqf5aZcQQ3SlROIb+ffRUGnfagocG93g+rQyk7kTIDGTrpRUA/iqXtTLQGIzFlSHD9AIdzI7mEmO4rrMlmOtzgiC3vZnxKVKaDRHvY0gUOi9c8qiZe91E/5+sGLd7xu4PH6Rxa9PwiHzo3cQVDHtKO4X0iMLGVU7cH9RWxtjw0LWvrLu0GiCWcOWzu5onYTHlimFm0U0ETEtJ25uCK/ZQEtpsZrp5CT+rgR+PteIDUwnEndLS9y3Lx1KcCrQFX8AZdnseysRCuwATzwIOELzd6VvRToGC53CRFNDS2Q71+XZn0acLUvp6Ei0J30wkkylYd8TPX4ZiYOizsfCojtpd44/RdJhxKxp0BRjEDUNcG3jk8qxZc4Eek8IR7jaaTA3ALTd7ggZZMDCxBAgcxN0ltAuJc6Laitvm+dsWK2+pSkj7Jo1gMbQq0k8qfpONLWHhpjICTnYA436bwPHkdc74N5xLFJEsyumx/wac4QHy2LtswP80UxGmikgotF/ZibBHbAsk0gU7e87RaJpG4XXBbPYVgZbvrxOdBpaXy7c8NMeL93ll5L9a0dTB5sBZJakMUpMCyPHRYilHKuccSpYeMU13N3mr++sIN/UPu+ZMJ+DmrWSWzb+C45fcLKYIJbtBb+Q6ff8JWdt+pOAItkuVcCBb7zDIhN83zxZBzmO1qFJeRD993/wRPOCxETb9tVbBsjTLIUpxXosh/JE0fgueYHl1heKwwXT3XUPZ1AZZXVG3nTgE4ga1TewsWo+fmoXZWkN2bi2W+4eBUfw9/pzWiZncLtUvGyyBs0DTgayqdku7AGjcn73MnjYGMshJChKWfPAutyJ2EiEWTAZPUFOZylJ2krg3F08DWkxYKCGPnpKxQHlXRaM5C9iaAA7Pf6Tq6T98GHiS25W8cdSLmtwXCzZV7EuCyEA/1Y7GWCbPPPp7pHskwTPPzey+xCoW5AE11Aotumqgi6+fPJZGq95uOOk3cbUBEhUFl8tqB/dtVeA7pYXhHBXKARRQK/GYgoXplKQXdj1IrV6ZvEs3f/gQkZ6hINCgW8ktDP1MLOW2AE/BzCVzYB+VTgqaBmbMRXBb7RtjORqMDegjBps1GurPs3enpf/3BhEq4uB12WgNBsLzt5X1CgbuzXs6+HvnPhj6f4DOMl0de4u4JqYMuGAfrLd4cXLVyTk4FlVR9ag9TRRA0r+ePZVfwOlcSDGHZHuQN/5+lWMAyEKBWdCmo4ZnhF/25yr6M9munhssybirS02l8hTRyFNAMXUMy8TWrZ2Qvceu8gE5ypsmt4yvo5KCVHQVJ+/XgCzp11KrR2rkcl7u2pXAImPrzhxnP1dS+LNtzs2lbEv98MdeWWatAM9l/1jmUXCzm6WjWtBZ3Pw7/8uSgVn6InE9YZsADFoQLnwJ8tQNlHgPgWtEHU8vnfgRbvCLeCWiRZNoq9qBszQbTCzY0Fs9JVwHkmt2GkhTM2e/DyLzmeFRbAYUVsbGwyB6nN7td1fWfXVhgqQXmsw2NmnO89E2pgZrB0qRqJBb0z0KZCKHXshiHQUvODYRaKDw9J3brLMTGzIlW8dwYZgQEBH3du4ffokfsB+WlVPk0YENH1A+HnNj+ktTbHEJJ95XzjDmiJALm2qUqcywUEQ2jE0v5ojkhlCDCO9b4MuLA2TUd3e9jA97JioUfHO0QhDn9A3SMniVkOKEGQV1bTePgBhXHX9dMbvOAedhoQn/JAZP81SmJ9UZ4gc5i3oGKIzbi1QR9RcPnWSv+SWQntzJ29r2fh0eKN0bvT67amVW7I627EfzySAM1JD/BTV17WvGZqk9cPK1T2VjwriICThG/myMSp1R7QqoJZNV+f6zPu9uRoPcGxFPBLoJvR5CXIMsNhoRi4A48jMB2lE0opJq8cGT2Pn+swhNrqMgBSPEkwlt0XVUWQMWHmDiYAyGyABVj3iED4cOxFCxnRZZ0YjMHbhG8GyQIgc+2zxct5/CPt83MWHxF4SIZWU8GPZi2AbM+IBzj4tAcLIORZleu/rqhBQVkLJie5iCESs2sFfwhYf2umK5kVOf4pkOwXkkxMsup+wV8YKAbmY5Kz8IqYjftoUpvM5FjCEWGu9S80i/LIGRU1QDHCBXEBRd63aPDSMzNuwmiaz3tnEdDjRk5sWv5utP8eQm37HM2IlOIEHvzMDhi1zHkTUxu3cK0/oPKqwUBQ/HOLT3y2LHsmbsZX+UgRG3aodADzzWdHIzSePeETzu+rKnFzAln/9ezI5NXfa0+i90olQ1jkP+ocG8BBzU/JeKj++aJglURxEgtyT/k7qyxmO6syzq+z/p1Lmo/NpVIv5SIbOVv8J6MlRCgLZ/ZH/RggzLK7xo0gggGc4doZXFCzhDmjfp9OCL865w8UI8Z9ng4L3VRT9l1xa7M4hEvI8mbO+Y2axENRAMCd4eFQRoMvsxPCx12Y7kKi+hj0rwaZhNrZrCFhlpHw0O8UUIRcLg7Lg2b5PKoWLigSh1hnYR/j+RIH2CkN178/n741TWs1OiX0mv37kFpoHUeLg+/h0tBkiGOCU7IhGyXGjRZ+S0PewoHwdzRlUu3bZx4WzmxHABD+di9ZQfGgZwjckoMhnQJNPIZDrwEKUEer46suMJsxFP7UCg3mLI72zwEHlnwH84SIwshPbcbTeTvN0v68Ewzy/G3Asb2H4+jNEtDPwCPPNncIYb6XIQTeO3fWrqRcRQSc+p/YiVJP708g1Rs3fWs4fZLzUBgirg0Jq/0WRsOCGNWETOpVrpUtZzTgL5R5gyJongSHz6LqJeEY9n6IOT9FNPH0ecnxf92vTdtJdv5qVQvrIDWJmMWkoNKZPoj/+MroHkXSGYNEIxnE+Np7uxWmFGKphNSxWYvfzCAK4Mk5ZGu2eecBjdTOjSdPI6mQtoy+DpmAIBjgQ32TSpknmuxSkZv8S3nAdrk03vA6NflEttRbIb+InIH83d6M3xTUnsmB8N19krx6Ss1O/03SVeRY8eKgn6RSGjA6oLUFIhIhsUcViGIeDKTA5NNldKGlE55Fhe3pp7oU2r57OXfDiDbkUxMzv5c9XAEXZ78gxrYNC9gECK6wOaAqgk51lx3lMJCZQ7+8PjmaWsfEosQv3629T3f2X7mcVllIL4imaABxTAM2/5+CYHZbXePQZ+YZgCDF/gYD5M6SSf7qQc4KR95Kh3d9LFj8SdPZxjPzpZ2HGe7kM89SBOfP7nHvItiScyVAzA+ok9wHfkR+NXIXtN9jrWwP5izektu+4tJPP0rz3C053xJ4wQnIYAe+758aJRLmxYqfXB5BEQX2kk4xKr9nlbvHPjuaSI3je9bVMjf3zJHJsrwtB3Wzjl8FzUzqG9Ag8z9m5bNOQ9h1BKs47H/sk+ceCE0fyzB49M7n/2UnR839c+9FZwVdDkrpxUX+zr7ZA9d5+ANGgXNy/JV//heSfCJt3bkjCbzx7BawPom8yWr77z3FhHV8Gbh46g+Rcp1cK1zlL+c16+wVJNsZlxmgO97vb/AOhllIUhqs3Ai6Bg40wDpD/3fMMx7r3w29z5h4R2ymb7wy6y135z32I3RzwT+96m1yLeNmbc8zVvQjPeb+xLnZ8eXz6L2VrJZ2wfwE/QENbA7RuQFIhjjwVJPgwmmrqPCJMJc+zfnk2PJ9Dx/3s+vRkjFjCgsRPXehHUmDtupucwPws4p3iLsqF0AFjRtdCbqaDe4DNN9v9QmZ0SU/4PN7n1HsVzwrOA8tzwaPj/6AKTN3gCjhFwPvEyGuB9sm4CI20cVSPegWNBPo0RAWMi5mTY0slaDRJ8wh+xDnJRJ+90Gzk+wUbtUI4V0BRSA13EWizCu9Ruk/jWPTB5XBA+Dv2fhUHGLMUsNdlxPB7fAzAnkscj5v7NOQpjWN6KOljezkRyMGartl+XogezCfoIwsGl9F9ODTxgHGETIIO3bUGsK8NoL7z52x2aYD0BZOKWyVBtXGt86p0KJt1DiPZbY49W+aHJ8Ps6axyjqod0MYza46U4Iy17j9pndBMydD3FpYKXQFl7BnjunfokxMbBnUe+vXMdkW6wd5ODe4569Bsl/DwByUuYN3JDHPNIEdPo/w+cWn7C4Jv8fwC/JzXa+nV7Yu7X7Y3Fs319Rm/jIbDvQa7jKBdqmJgOSmf+T+7CseIQm2we79n5Q2zquSc69oii2jx3HYf7QCHV4HqjGWzet57mORz4kifSd45ZuuwvcScmVIDJ6SYFKx8n/Y8ej0QNoD8g00AHLgZ4kxg0Jj3dQIn1XxXCN2HMHlSiWXkecNrBvpbLjE07v/TtecTQBgHGLN1/fb4dyPbvdQhkDLOi6FqYKjrXvtKdqA3Rkxz6+zXnxMD986i4AY2uJb04fjtlzXFCCXAXpXeXYjjvFg9eFIrH40vWPOYQJoD0geW8xmoyE3LNmP1MDJJDqHmkj2HGHyQ1bDSnf9W9BwfSB+fG4cEu6UErOtRf0CcKpHmzHJY+XKuezygDqbbUnSaM9fnK/8+GukCTuEOS9R/SawIfcNITqrUE9Rhg3q3Qn43MFI/9GOpW07ZayX/OMWTNnXBDamrODdLYEYDZsbQHkfs97zc/K5h2UnXjLIRDYog3W42HnaXMdH7IrVY4zfXSsbVG8XHB0o7dcSioqS6w57Z01twWFb56hiw0q6twClUTLEPzAE5z51x4urmNwPTcWRODMVeF2uaaXHb8fi48s3O1sQy49TdoKM4HY+k1HWoGY8kcF+oeWfpqb5R7xhMf98CGmrmeEkeH9pxWQRchnps8P4LI5R+UmhjADnLvOyOOjruse92vLC4DYcmdx9cx7m8jsInHiOrpjIVZdFexkygYHGbrdFQH/MaUhFGkUqooFXMeuTxK/tlBxs0pzE6OmYWmiet1Zdk1T0eLLbla9WxAVMAJFMZxCnvxIQcONceRGU+SaeDPaV935csKFa0u1cP23mSSvvdmZ6WQ1v3YfNjSTzIvh3+6sd0cZVr3zxltNmfFmMHVhgjOvBnOaJgT1SYM5vpqpS4ybXiQEjKfRxesedByM94cru6H2uXc+fdZ7pqkjyNNoe36kyN4vR73q1Y3O2lNgUyzSzHzes1pTTCeMPVHte3SJzRtbthv8WBBIECdtY4SWbJ8cu5YIbFMN0mygvzWygy1meRrWn6hltSYCbz+WR6CibMVYswvSGANcyHGm3pLNKrLcSHCNygoWo2schTSjur8olduj2qXS59H6/HEfgT/1GwUarZzJkDWTlc+w6hhb3KEGnsgZwT2Ng5zrRN3Z0+R7+oa16t0uAiDrQzmxCdlpid0myFrTvcZ9rqmd5bdasnsZnd6/f/ZOErT+3hdY7QzeTi7GNfW8FrTYmCXOu4Sd4/eH89Yb/Pf1xwZXK9jbXoTQbqU3sJrTj9FIP9YYK+W9fhg/z6ALsMp9ZMNnp2U1sUFav0/8wgJ5O33l6yH68Jpe2nDncMOmue13VNwP6+3pJ0thliwl/qoPDe3giqMC+rCuTvtMyJYzOi1ZFp51O+iTF24o5bMU7tJHuV//z6/MnjnewCu+8WIOeyPuVmcjdDnGRWDl/tchsJOimCJ5kTVkwRRzwX098LmqxgQ36gYmbi7CwX7zYAFblOnPAy2T2WcYGz2M2Y58C1LxZzqHlc4Xh8KAqfPSvSrvCViYNtZM2jn/9ZQ1+N2+wy7cLkn9DDJ7A7MS0Q5TrwvjZBZx070S4EuBoQ2Vf/fpifjbBQsJvIhGAj2yWEuyF+7A+QM2ah4JY4oPhxeyK9v6bFmfJxPOT6N3B0PATdDOt9ZdN9wgtYQmtTlmcMFWmNCy4VW036Z0POwvDpQHSy3Ceit4LX2P1a/CzX4zBv6duMQMBcTcaEqyZ9+mC3qJYv5jouQsA33uczZVNT2l/bvf4cgwtyNCY8NonklSWtD75t3z91jpc8AwYPJKyMBLP4b5PnbiOa90FaD+waEYeOV8fAJTUgAqSqNOg1JVF8RsI3ZZPjiiqYl/RqTZLgRqkH9iyHkZlswRPMmJFck24APaZQ6Pd4ukQml0pvw5AACETik0xPIYzO5uLeIjVZO6dNVJ53wuh91GaL5jV75XL8+d/NPd8LcLe+dr/YspBuebELNFxMVfB7+0T1Fc0GncZ0NdLtzvwOnQqJrrcAIOL2GdI/x8IPbHNG8LUo3+N6A01zN/OPuKuThQj3SslvGu1HDPGLkr+1yuoWyVq1rWHOtU9ewhq1uYavbyKDWa352n3YkgDSsLDdWo53UgNOU2wjy1l+9hRs9Xx4P38pNJoDmBwzRvDmJrg06gDRS8HkyzDtXo1e7mhbHeLLiBG75w3CRaJBze9a/8fmtZDs8pNraGkPQRHKJjU8gONIPGnUXdFgrRANITUN+jIcek0nSkB/j4XVM5OdcYhLy88NgBEi1MUmG+oCV6WTYm+mbzSQZ/g40umugXywn75dqY4yH/3VDkiZPV3aeLt56qqdwyou7XsIlr7U3aq5c3gf/8qQYxpWeFca1LGFlEp1fH1iZbMsNWFnKDxrLg7Vy+L5AqkT7IiGapT8/Cd3/DXjqv3zojP/HBRt0wN92Q1G9Mgihw1yAhkFj+HtAfj/o4JsjjM7cBagANIaLbYDvDhmqUL4BhjR8AsENCGTLDayh0GEq+AD8xVgSx34N0TuDugDusAQE57ysnlaU1P0oje7aAYngG2AI0nemYqC8DyDfVR79qq/Bm4VC+jUCpPsb3S0NRjngh2A5l4+AYu4T5zehzu5G5u+oIwdT1oJ1DesWLcG7g50pm9YtbDumHbuylHYgB7BeO8sBGstmoNw6yFtz8lRNIxNA9wP3jFRQE3DPSAUVg85d4Xe+hnjk2pcGfAupoB+CRgevAfkxHnpBRn7O1SaZToZGmM37PAekPaTN7qfgNAppjEEofHla5nraKJHseNZUeM56wXPWy9w2bww9n8+g8Jzv6f3ufGGctHfOByPt9zEKIj3NI6uQAqg0tKctlESUhPoxhLS1RRpW/+Rx9SBNLm2EZSR3JqNLijYSKnLJ+mMZEl5S9cczlnPwDzzGvZc89ft3VUR7S2y5gl9B8mkE4Snf0vvYMJBOsmLS0KjjIQ2j45LJ1MnU6bLZ3LnD6DCMi8uTuUXtmtK3PlIi4hjxGDF1K8+j3ZejseezK6ADI+AQT2fvj3LC2D/yiVU3jXObc+Pop6FXwfNQCxLrM8GnfiwR93HbmfR1WxfgaBmNLoOebT0umCV0xG+sWQBuvXTItyIYQzhluTjbsER4xg9zCl6htqiMANoon0k2bPo8dxXjbDOiFjyT7LfFwF7oSv7buroq4c0vlo2sZc5sccqSCnjKTPkpulLf53A5gxEBywhDHjJDDJ5dxCzsZrwNND3q+ZOCUBv5Yl2t0DxVpiYyXCwZE48hLEMXTPxiV76LG3P6+VonqjyKQ+gtVJ70EJ7Lc237T/q+sXVlmU4cy1uty3uO+uaQzPOnURtqJMDHCL3R+ekIrC4h9MFMye/cLw2tXHeX2ZzcZbvgMXKxrl5CPspFJkSUATS7WhQiiZMk1T7S7V0uCGn2YGQSxKtJiHLRXVj7myFmlgPU/ass/c1EQaZ3QqTZl2D9rXA9d9pA+jcLLrcm6YIOT49zXpCh+zgQTg+d1MUjp/Q30QWpLWslh0D2LOhIyEYKd15vTxMC0PmmmT6c22fPsokMfS1S8HCTffSOIxA5U6Io5zEiPQXxuLPDge5iKyo02SaojgCsKHI2CLet3PSu71M3Qsu1AzZ0Zhv//ty6sqvbELKLrmmR9kpmpftYa8JDKA2sj0A2a23aFKQha//KqbvSD6Z2Q29T5QIHetcymONQwuj1nq2c/ZkjmCXOBuH2Om/TsHh7y/RXMy+nIaR/GVw6x2zWEZ6+FKk10vAbSX1M1kag2q8NQjvcg+XpUM7dpf8uY1nwepuvpUF7kbwTv+RGAX4f3YG5/hlx5/dD0ozcAPXgA/qk7t6rEavBdoHhU/W+QP5uVytZauOG8PGW9phSbKOzUrA8AEEqUFicFkyXsvI+/aCN83kPJ6cBges9v15F3WXn2EdiLVOCdHff2thgDkh45ReqcPasf1h8iwxNv6vJHZ071TBsyRwX2b0jRifkJ6nEipZF4+YhYDECRLYxio6oM0sQbfpGE1Q9pFiS8QTgSOAWojT+hnCgXWcMVI7zBik346GLAZY3Ew6nCTMdgdFZrWPALTtSaM9HFKTW0uqqS3qq/dVA5vuYHP4hEIo9cuH5TU1EiVI6i8lJm7AdzDT7Qsf2NMTO9PSIDFlvhJf6j6yjy7VvM84swOBBQ7RO+FVOIosrkXlVjyNKuXjAkYQDAo4jqEdZrLubf8Y51+ImPN3aTBrizN5KN8nV6XQMvu1x5crcMrfMLXPL8rKb9KCT0oeOyYDFFO4BPApuIMqnrkHZcINssvBdaGfhu+Cz8N3woi85chFkzjBEgPiOP37JiDv27ZdEVTmuGXHH2ulAPRi/5yxL6uJ7XJeqnh8oQ7PaUneaNdYXx3/OImhoFtRjECu3lVbPRp3IVL/CM1ga5xKcXCsGgfZJ1tHrySIBxCn+QamdgbplI89WchtfK5khYbDnpAiQOSkDRk6qIIiT7hBC8u7E9cKR+b82s0f7Erx+zjd1MSnM6r4WLidOU9jH7eICZlntQGy71BaigGVkLaOCNYRM7EhXMGgrtfS5vcSQKJ9EYNlM70aZVTyCVgwJQ4fKBeWCljBYaKIEApTw9T4QxbxhyuZqwc0NjHdiY6NAW6KwICDvQ3gGtpHPaxls7EDKbdbUHfOCMKOqRrNQvKRu3HlZohZ+fZEpqsAyIurT3BSTYPdATRssVD85Mzn81tmu78PgfHSK3N4cBZ8DnvGfzwJY6n3Sv/4B2oelSNKR4G6/jADIUp0EkO7PRtgD7fx6pCvzz8PULpijdSFm31RkTudZvFhnrq7QcmLJdJ0sQHZQYc8YlKy4pCiZJQkb4wOkzouKwBf50yKpWIMMZJTckFZANC824nOwtvaStMc8hL3TGcmVF+eqHBafRCawAx2vWW+tn/OVlxvAYwr0rBRmNkficBz5D7048cOXXSr7KDD5sgeYck1Dd3+kY1nabPsjcGR7MpIVvts3dPurOSv3jtj1w//dH4uWV0azIN21FoogQLm+6Ez8RLPzrC6Tmdn9+NSe5W62pHFZmocXVgzkQujwXOPc6Ngn7sYh+xzZi/8j+8VVKPBEcaLrxNVW6fzS1zuYvE2EWHzZVeKdQIHNi1e7X5wxxVhDXWjyjQsTe/tJAkB3p3G+9dzrkwCraePCmnt7w5rarbNmYPvPt6Yf74/VRWYPALqNpNsXEA8DXNwpomPt445ajR1YYyRiaQewhhmoQ58zhj9MS4+DTunHRadvO+pq1daAribSI2diNKz5Mzo2WO+iI7k6jcTE6LIAsLvOCYSXLuFxAnQ1tVFiJOb0rzEghD+S2wetE6Md/GtHHX2n/pGJHKm/qiqe9ja71Q5749NbFJljdbpGPIWu3x6b4NuxCKvPjX/I1trNfrdOm0HN4pB/ax6flUqXVgMLyvBkPO6inlij0apS6cW+x8T9fq6Cq539iHd5ui1bG4p5SNif98BmhZN8ZmbhWdiOfFo6e0d7/dVMsMevmmmz//GmMzVyxapZqs6HlPqojsYPMOIS55gCVs5alzdkOhzQIVysbQ+qeqLvkOfXHFJ02bJPr4raFVC/Mi5Ocb6q0vPq6Om7MF197RXijA7/ls5avwqeUNE3vTodd8WNxvFe3bNJsPXH7oKhP20Rrn7f3wCn82b/XD4TgA9qYr+TLGk8+GKhUE63/tsNvecgvpkZpJqeYp7ZF8b6D7zrKB6+D901Rn/fxD4QujW0N1S2L4pa2/vIwy+wXfdp6RC5bE/6J0BYO4w2AuDePshqSTxZZ3s+AJ98gnNnv99qUPzI/ISvl29fFUFc7p/T361x1k/J8uZfN89N8C5GGPo0X/V6J0thl5jCPc3FUVs/aCvjeDRqFgB3925iZVeWn5lH5xZFabqGxsdOl9Sl0oe+X67YlymsDOCPXWGigFHER0+BV0T+v952/1Ny4aa72lhPBbGU0ALhQK4tTqbr4jXpopjWkLxKIdBwPVa5jtyWvylaLH9/9E7sD1dVMkqoSBndFqzDci9DWg2Z8cZb/Bqt9CcFABKiaYB8sQMyealIbQUp1OJmP7bJYqOgGHDr3kOlSDbD/caSfT/6sgcyAnlxSxlT+m7756I9zxtI47VqSgrsiQ2SFX296QG127dUw+7gS+mbADfIBBPLpCwWemCdII2ZjUvKrFZQcb25EXIvxgAcFYa7AYxyqPOdDLUhaSymMvrFMSqI3ylhTIDEYzOxcpU1jW8hkgt8cIi7Xb8ML0dqPnGbJlIHYkPVWLVOEJNS7kULQM6Eyc2WAgsA2Uv8Yie5lDAPQ5ZTUQTR2nL9PSwr4OGD0tkdQClV97ulmVvLa/15looMzHhBuBLL075bmFWHzJ97WLknXFcz+ONObFMLbAm2FTT2xJ8YG9KWrtZwHcXDTlKu1rdcNUVGytdY/kn+PzYgWG0aNIS5jJwwnkHKroFHqBK4GhOFHBf19o+brx+eRnqbGjMPILjBsLYp5W5Naon7v+Ozx7ZqpS2s16UlAmGSr7rvzIaHTgbM8Hm0jBBnO0GufbIf8B0o7po4C6GH4QrPjRT02MkUjTiKhCxjBRbGMnNAN5xEIu94877c8/AgZ0hBFIHQShkuZUqQQY+XU0EgX9zMzOb3N9SMqxvL3NwBIMm1maLl2iDK6wSnNhOGaPTIJAwASf1Su6skicSbkD6SMkmLKsdFQnpHeiMVE3d+hXrFJN4SImyJFFhPS23Llfrn1OZRYns5rvHPqxU4ZeUOvRE2HyiwTkQmbJROgBqVesD1qXgGSLlEEvQfEqCTKZ0yXMbq+Kyav/TIPB07LWoSqTZBZb0YZxJhKkmwIyFpkJ4hVSTudoSrqaNGdyZQWY19oSqrRVCSOmmpxDkDbk4SNIKUKUa1JVLbq6webfSCu3fPv5lhQ3ZPX3VndXGKHQCB4Om8W8UU9ZJJFGwYyaDkXtHII4gmmbntvpGgj5cknOpfmqErurJxoqwUC0P8jn/24VxjfTZjOqRsKMSzzpJeQpDru3KaT/Ec1angBCc4wT28l1NtQJ5RsAVhp/N1vloylwSsMO6OtdSuEDOFFSHZjY0zG2krlbS7alqI2cX47Ph4u6o3nBsTE+nWpXIBwAjpASU2NSFCidM984irWGuk3tJd5yWtqWLUG1cHiNMdvLgyOO7HAMCSAQBMDVuJFjq5ONmL3QdTQ82kmv2nBQBMDTHFeXSetTUv0ruqjKAjLjMlqIpAUFA473ZPMlFuhe0OT2FFyLrjOGc8kEsl1pABbjCsiffAJBBz6o7Ems/FhbDQ1dLVhqp6j1v2A8YIVgQ1x3v3kSMKm1CT4K6tNccKShZtq10Z/S5J2Ebzrh6hQ1cH0jZGezUKHSoiXiU8RYoopmM4+ypnT2LjCmWMWoDvuEWA3nkbgp0doMXu8F47xRXObTCx3kiM7MiO7MguMQ8xBJA5mZMVmB2LkBXBCU7wCN41aFuE6M1myyJQX6fP7rYRXEJgV2OvFtOmPxHsaj3Q3VcBsIxAJYA8AvR/YfCUqqfOTu7J7Tg+UAgsDSIt0ZxkPe5l4ehMvkSAbD2KYSsuKJallT1ALktBMao6m/ZQVnpMpb9eEYZT5Z8wKkaCXDvTuKBsSeOjStNSRmBnXlUup1NcfkKrQjK7Kn8cSZUrQmzV3MsaEkqUlqdUbDacKjlWbtNuLLt6xm4QOGcsr5S3bD+hdm1IfrxS8P01Qv0CeNT9EdxSR1o8TKwILjEnF/PoOiOsc4gZqNUDbFwJ8SBAhBJchfEQcapkP4nKfNceC1uBZ5o1liUGIot7WGPbtv12M0sWDnKCMBwbITZl7KeIrlBVmtC4RHmrymUXe4kA0BEekxlJzQWTcNh+0vWJVfnRi8xomD5inqX0MH5snoxZhMb5newRs+lnnnSWmJnzHMUxFYwGztGaJGXvMP+7dMm6WluZvLcBpLX3sGiDBg0h7jKchrcPXTqqLCf/c67I5ba1PQCWl1ypIOjv/w0I0v59CGCwncviO4oc5Q08mHr/n0LoOQ5DwLoCgDuu4sHduBHRkFA0zwnt3Df3N08ACC0XOkHFvXfRbX2gzX1LWfK8C58ltNDvvdJqFFl4tKUyru6Qw7tkaOwZ2wtIRtUqHXdiV1ZU4qZAi+krvQszHsg1a2XSs0E0GRc0ukEMifMXve9GjMc5TWQ+h+jqsMQdnngp6ilQo9G4EQtcOzOjtVWMDMK9v4wuXbp0Vde9vm+nE5c0fd9LXK22CTyZPSxamK1TQ/NwxsT4NqdNs6CU6WNQrGHGS3ZN47QnYlnKYe8Ckg2iv4clJFp+wraeHy/Fy0/WiLEzFbu+5WJ2qXypgNVsDjSF8u1TrT94cqWWLKR08m+UMQXBms3tW8YAiX1nR+S9sj8GSFChSgGFp+6wWGa8ThTVJ68FJDr+GicZ3UNYGusES6fnyQCZ0hTn+7Tkt56iaIu2aCvLF9WR3vBLWK+ATMyWlf8NdlSLxIywk1CspoygSMZaRwHjkMqURr/+f2rqoLl0WbviG1X5JDQusPnfKvr3sl7+IkhCxks3yb66kSk6qh7+Px9Wxg0fgtjPGbpNEzBGOHbJS23aciId59bQXPvrQVlVUlXW8ybRlbu8p8d23hwsr3nazveH+CPygbi4L7ur4ZoZu6sRTqwnbtf4QQyCKqENxPckJ7yFdJfEICWTJpP/JkvIpeStmt8pFkoH5QDlIVVDjac2U9dRH9BktCraMtpF2g8tb3oQvZq+i/5J6yddgDiQEcga5BkjmrGAsZzxlRHAHMHcx0KxAlltrF2sV2whO4Y9nX2R/Yr9URfQZXJ0nGrOGs5mzm7OY85rrorrzU3mZnGLuNO5fdzF3NXcDdzt3P3cq9y3PB4vk9fLO8J7yof4fvwcfjG/ir+a/0DAFAgECkGyYIbggOCuEODghVQhRygTegj1wjRhg3CecKvwjPAdVyhyE7lEFaJVYry4TDxCvEi8id0LElBClbAlIskpyT+SfyX3pCnSbOlu6Y/FGJlZNk7WI9udxZ6sI5fI/eXh/+xqlh9SSBSeikBFraJVcUlx361A0++5zGexX1/AK216yJmw2xGVUcExgXqNkWZKMJ+zethFsd7x+ARxgiYhMWG/k+QsddY5W52dzknO6c5e52LnKucG53bnfucx51nnXecT5//Oj24/3NGJxERBok+iNjEy0ZgYm1ie2Jm4OPFpEi7JLykuqT5pftL+pP+T6cna5Mzkmcm7DydzLvlVCiElLCUppSVlU8q1wwD2pVbZ/dONIaxiB44zHEYW8lGMC7iJV4hAYdBSZMRMizGmCVlmBz0OHM5ZxnHhMU86r5l5b5zgFdaymY9py4FcKS9SLtUypbww13V91Is6mGWWlg3bpn2fUed50Vt8yY/8w6/7Y1/FKnpiJDZD4jRu4nTUxsvwQkaf3e9ZpZE9+XO+5oOsZy+ne2f3cnvLlM9ZkXMu50+uKNeU257bmdufuyx3Xe7+3GO5Z3Iv5v6bezf3Se7r3D95+MPxyHnMPK+82LykvIy8gryKw/07Ne9U3set9vzu/C35TwqCCyoKGgoOFDwp/BR8ufh8yeRSWunLsmPl7PLG8vUVPZUlVaRqbXVk9csanxptTeQBG3FsZ1JNxvn5NWX/rWhUzfyaE7VQrbG2rnZW7b7aZ3WMurS6yXVH697UC+oD6h31HfUH6z+qBA1RDUUN0xp2N3y/eWR6pvlyyTe19LNIFJo0SRx17QkhpYgzmCw2h2hilaA1OHp5o2cuwuVCER3iSpTWbgzbVZ7GHON8i9Yd8RGF3sEVBmNQQoZM2XOPiQsLg5UNFg6dgJKJH4QIGmZ+cmg6s4ljt9548OzNp8Ovf2n3qnqWTv4wlFmpLHEy37braDU8/RqO4RKeoA1T2MCHcATOwjW4Dy/h069uPzmcnQGFEoTRWr1FPJqhPdKRj3LUovuIaBzNo43D/wtziK7Qs5qumRBTEByJS06SMstc5F5OuWbJyJotbA7R4qfImO8JQlNmyJlbuUOlfoeddt9Tj5376Lv2173L8jUaturUHw3LWnXstbuT02qqk1EplVulVVPdR9lRuDK9rzxUbfFTO9dbf0l1/2GH1V396DLXGO1+D2eHP7+jIgi76a145aRGq9OT/jbJ+dWd+lc/O1wmFHbnQ1qZYtqO6/XBrchcpdkPdUMuKLGK4sSdD2lMN+4W3anzurRru/tYBypXbvRNgMj1TnPbp1ffJlOVftafeqeP+7K/m3loDJePf8eL058KAZaQ2xDJhA2fddSEKXIvU9a8c+bOPzBZVK7ZOB3IJY8QZKggIrPHJKHhEQsbOycXDxCJYuMelaNhkVHCYsRriFjiDBsJatxHYwrL2MUp7vGGN+hhiggMhWmdkWVGDWyydybZznQLDdltSxu1GVu2XTu1e3uzmn0ZDCzEuNWwd7A4f/EemMAM7uAFBCvYAQt4oIMQFGAA39b3Tg//rdNPmz9h2auu2rt+NFuqSmc91Wrcug+79NW9R6/+Gjdt37PHYica8lHCjLS8c4/aZjY+cHbz49fbx1Cp8jDuJfy498iRa+/9xXlf+MEtD73wwQd8wpd8z0/9zr+8754Tz2PCRxYymtjjh5jGIeyIo4r7oRiPhdiMo7iN9+iGEzTyTA4Zk6TNLtf8Iae5SzW9hHk3lTO5kcd5l+/ZynGGKfNTH3hCIIhHEMiCRWDhoPDReA+JWSxiC+dIkKHFCdpveaViVddWP9eizuUVrLs1VHO1WSf1WD/VL694Lds2HZs29NJvW+pd25310OyZXu69Pu3H/u9Bu806IzQSUzI69jz4Iydc80SLISE7PqA4wQVu8IAXfOAnWxzTI6bh/zpyisLSarTqjXgtdJZ3+Bdrqlp3VRrVrFa1q1Pd6kWv1dVMoZh+wVkUw49khpKlteKjgcXZNSuyJhuyJTuy3950pz5JuEVgcSgqIPsMOGdkpnBSeXhJqGnomLnwp8OUAErqAVd3420ztjLY2rv7yN5mb+w5N5Kb58pb8UdzG/KJMJBNBAZYK2ywrfUxOmWECqO6QnZ+ElYfJAfodyasmYlNjNaREhkqif0pmklk9Z0BRt28Ku9SstYHpzhOfUqRdFIXYuiSFAKGSx248AUJ0yk5m5WuOVzlSsT6CRaMq7aQNh9uYNCmkUkXn1YdQzthj3ear+WogP15Ow7b/b5rQogLHxnN0cfx3oVIfVB8wrLqOHzB/UUhtFR8VA3pzfP58vDweGqayMIXCl2i9dMPzC//hxn/3ETy6d7n8/FM76o+rijkaeiUQt7H4qpKzGvLt72CMCgqM4xTH40xgkBUAZB5S2rXrPqopoEvv+elvCaqtZeZEErRuyNke/NODHS9iccAXNULDnx3pJpCzhSA2gq7EgSCPBRQ47eK9+kqSZU0uJoQjAmTkODVrh4OeKdXLVg4o7Xu5lFejqssTVmSxEnauOPSq7T8KC7XlzJT3u5WfTur3MbSSpw5uW6VEqRIktzJZ9PZvF4tR8FAT8j/je6zwermmtWHoRlcJSbTDQZ+Lu4G+pPQiaPMwKd3k7dXlS5KbdHO2yZK657CPe10MZGJRD/i6YSa2HS4DBUOcdXdNEUXOTcMkS7yU3an+oeG5DkXHVff+1pZw6oPT0K/qHW+azdT1tjHkJyg2wdfZ385pO0ZrwZNNKJxzHRHfWCHV1qi746DVupJXHKHqOxu0gbVPftDmz0YuTY1Xbffwua6tKj1jng7SMe1BA7kNDbsNv0QrCfXkHpDHyeX3d0OTy9zWlTlepke+/qSeI1QjSHnFcUb/SSKrSarDN+mUN1uD2EDx+juwK5q1EYBDxHSWEiCYcv5SvoWDFVVeAOp2tvHPv00bTVBXPWT+GD+diO6IxYLCyul0RxOgNQoRYW2tbgtzR7rIn7cfdM/vJ73p8vD9RtX6uGMv0TNKv2SlNXXDuQCwhtoDnJ3kI9lZR3W5LbvBlxvZ2UreZcPitv2czkZNKi2E+X5fsqZPAP51eetUZz5oUFIsAzGg1MHCbXrsdMQexPtzL6TjmR3aaqTUWF+vL/W2hByAZpDox2boiCrUSaeew/9Ta2UUuT1s3nxFgR5yVFvL6TPqKpv0nEgFG48zOPQh/n5xYzn09s7hF1jOdI9oLokupGvLcJhK3YzlUrCG379OiYdx7CwKaQXKkPw/925TxR1mvfHXjwpJXiopVUMU3NzbvAGWhlOuHs+R//jFw/fDPpTQLQGuEFYLLg6rk/lIrrpd5rV/nw6zkf+96aTwpl9xKQDaHmgstWwP6LuQyKjGKOCoJNP1O4L1cMd9/PcphAYI7CW4/Zwr9JdoeZdf+CIwZXkQg1wUYjmAY4JfzjrTyJiMlSc5JmXsw9saDsTN8ihVA5hs971T2+ag9YS5uJuNPP5st9O09p5i5uQlDQnbK0BuR2hJ8OakWRkX9d9m1GCMQoFAOMNY2mHqf6k8J11OgyonNT8dH/onaYZEvsR4Nui2uoOYt+Z69I3yWOvwbsX7guEX4MDb5eSrKHpb/b0LQnfV1mCzfPovus4plpQuK7rlaqfUjBmy5tvw9E07I8jIjcN09DrbrEVotkHYx+MjYR1lSFa08d5B6oEWRjCouJH39FSoa3B1R7PjsP+uNuuo3k/FTsnLXybuu1JXVLQLDQe6T4vUtu1rtJGBUuWUInY9H00Sihe11VVqf+ADSI0ndrxMA+9E1y66GMcu4XcI6GSgrOflTTehSJDplG8JOxlFzBhPY6NRG2LKmWMaYLr0hMM+AkCPHd6XDTDNPZdjBqBw/EzQFFWee37ZJSOvR1EzIcH3wSq/Jx5ezjt+qGX3NzejWimUUDSHNhP7molyFBxleYcd9ukeLWS169VNO4hu5yfOoQJe5B5HapygkunkOGtIYQPJ+RaB0sGCH19ruKZV2OPXnxMr1+bv0CphfO1sIxi3nhlNUrvtofd4XSo3c0z3OelGTrAyMCU+zwM84PWFsn8PPad9Vu1MBlJBWWYt43rhtNVw7z76QPf9YNYO38HNX1jPV5pv5DD5D0Vlhd6VHaNtgUh4nM0ClsUAzr4f6hXzG/vpS1lT0tMCOcUk3WMYixw9jkVFfGaauh5bl9JzQhEhlC/a4KLUlWrnm4OQMI0N+DDZ8fsmvHhyT/N+8YJNYCajA5x26TUdE3o1JPNbvffer5Vew/98I2IScN4on3HbTJYa/CG+z2SZr5Rw0usJIeEUOt9P/a+A/+Vcw4Z+n3GVCMEVuxLRM1h7Chiw4xNgdgYvGUM0vDc3lwrbd6DNNOPzThERXbJe3k4P7589W2rxvzwiJP+3QHW21Z1pw/c5Y+YWL3262D35+nY927YbbA3NDkFfYDReMRsxG2IXwcRxGx1l3BBDe/CijTJirZo4yKpu939efzGDW03bTwhecs8tM+9kgP392z1Mr33OI/4reK06bpod3tPuBynP/5kW12obWxRMAyunknmcdnXtjY0xIxgvY4TaRuuYwSsCatBj3/z1aImK3Jo523gC4XV/u8Qpu563noXZm8NB6XjfFeMg9mj7r3AQWWN3t+f+/B28LXmav32ChQ3KABNTWfPjxg2W7wYzapKrfvIhMpc1faDuPh0XnPj+KzXNNCjWfD2an95mTXCZ8/xKKbcVao6GSJRTLBcczAKNbhFY/jp5aN1tQ1tGzKVYjXIbfIVfGFMcPHlW2h6i/VhcG/rwlG+C0MHWTTJmEmLPZt11L0rD1tAj4GHh0Eo54aBtFOgsEyPPl1UrE9L/JEDwyZuVO51b85pTRqtmL1HlEyCC+pqdVMMMiyIGLu/wLvy3RR6Ijxsnget4tK7c210mc8gYL9wrY76orqTJ1gAv0xupZBL660RmwEHzmU/+ApRSmGJOqHr1KYLRTPG8XbPpaRKRuu8BHle3tpbK36c5ffd5TcetvnE2GmakiQKtAl21vUEGltlBxrWj7hY6I9n4v6+uxMnyOu8wjAAEXe03YZSWgmCoUD1oyIj7fnlm6woffSwq2abay9RrRqXyBBDVL/p/dA4qbyssuDJw60QYj/XI87yg0dIpFHumUC5Pn/qMbu+YXDHGdKPQQs8I/SIMpaMfU/PiBC+O2OBy5wTotKkcVVx5dd+J8U7Tj7eZggOofvn/9zv/uWvDXxw1FmrsyVzuHkAC54tO7/E97f+9uq07BDD3Xkku5fpwJZto+3l6X78rODqk9Ous5yBvHycgD532Y+4Q35yh2jN9gRLAJH44MIhaYUnKNkGibOQec7VfM3lq2bIwjA/trzFstUTuTkvvZOv5hOcFfPpW65vrXxgUJaF+VzVAESnFK2LGZNZN/p0+KXTat/AW7Q+xqgMe6rb9gOHCdu+st22wl2qhFHQ+l6dc+36ClNKhQRli0K8ALPJwnUWUUxkQsGxAFBDSDh494q0rbJVgaMCbLRPaYYcRgNBGYdq+1xzt07aD3yBSmek5DMsz96SVHoIDuUTWFIkKSVm4rWimBL4hq+2heeDbJxhBN9i8s5TUVK55A8XtXCD5q02+AxwhSnyN4PAQo2w/VrQxblgpIixRpgraRJSPCLkeA9SchOcV9xCZstDyCCQyob3n7bnOWS4spEPM6c8Igve0OwaQheVvdZyTK2qqtxK5qoyobWW2zkhmqlHBOZZnY6UYQQvhLmUInvw5iV4kuvvte2c+0qOAJvAOyxfd7pJY7v0/h+IA1nvPRzy2S72jLQ5g5DjYc9WrpFKKwXuRu0nR9JOaPLWhRgoqf7DCMUBj7FfnlG01iPZeTjUAjKtPkoJDCdUV7iUBMnHnaFT15q6bVGha7BmjZxzu2ufFpPz0zQO43acFGV20VkBa8bTCFfdOJw0rzYjtrRhAQn35kbCW2MWprV6eNKBEUPl6rOWnVi81HQJQ1DGdj104I4acWRcrzt7rHxTs5vvvZIcGXXTviCZJrjqb0wNedizE++Zvjns7l37EMEZrkVaYh+D5fWsd4IrPcezm6vYmam0DgjYgAmprsNlFPxkBQUfh/uy1tKkmLmhCC54rnqg9nSwd1LhwIQ9U5VpuuuvBizSBKyc0Ooz+4F86e/pdlwBcMC5yD0k1ZgrUDhr0PFvApqXm1buJ1u08ILQ3/iTuq7lH/rYLtPgCkVTzX/mA56kOQOPpHX71GEYFZam/IDD8N6v4HTiYT/hkvAZq61DpRmSQawepVQVzhZWibArQcKwso+8ozDaaQxqU1qbXQPcNB2HRqCNgN0EKE6pkKs5WmFTG+1acVQv+6ZRQdvYqNc9XQjOeRr/kw7FUfYWfSedBJPvJEBrSvKK9hv+wGn9JgMflFJwpB08teD4iqGFRCtn5RhwKnzqnLm+ZsmnJkRvP1I7jczKo8fjeb8/nXHgLV4sPFu0/BWYM3wUCm1IZ/HOPNtSGadx4trG4j/9//MO2zKwDlz4smGUZZlriv+l8v7fd6b1vpc758hHP7BbE1PDUd+8r6q/ITZsPRQhYSC6X1lRORaeysWhbz1o6qxvjHA2wfugQJ3Carvni99u7/731kFv/d3UOiv2S1zYUuE9En/Ii18SXR0HK19zNnuWRz1yOFE/cLySJH//EtvFulVBjighUkqpimu7dP6w3l9zuDfuntJCWgfgVxrRtuGlKh++G9zQ4+TKat0IYCFUSt+20/4Q7rZ3Wirj03ejLdaki8p8fXncLyJReJTNwN+Zpnn6jv5FkD3u+rrJ26vTqMQyEf5uAxBsiQqQc9huuGBEOLF9vqGBMF9AKO+XKEcphDyaFDmwEkzhZtpxoVJO53kaQqDgG/wsjGtdhbn4cJzv3x/fPsTq2PDIG3Pz/pqkoImsXboGDKfv72HfNISscPXVtw6ZYJg1gqxuy1d1tZJ9wM2DxXjnBCfAxorO5ilELrr+9DALUvhjk0PZhBg8TdvdbnaWtLTguPwEjqc91ylabLO+uVKC1TStIBNnqp6A9tuoIrvfui4UE7rcZegQvBaY0Jz9UlOGueYiBEWQiDqHY6GF422iJ+doxACddhy3ju7p2xNyy+MxYFZygCGYDDEAK54OfbC5Rj+xM1w/PhhRBufcTai1j4MPDd1/c1lfP1+33jXTNA2BF1oMgqIR15AJkqGJDpwjK9FDoWfcH02PkW+RC7DOOxWiI3Gqes+hk+jrkdtw2RczjMvB3VrvE0B9eXEGVkdXqyqAL0Mqa/UpHI4t7v09svvGsn76fJ2ca/GMagyv19Qn31AcmkZh6vtGUFi4l4VsWe6GqejwuHk3oSaXaMePBcR0VlLwzbptdFjETGuRDeF9uW10DhhWc3RPIhT8MQUSOwwmXiXr4QwP7cU8dp9evmUt5phmJykwx6fn15R/+aT86+uH7ziolSXQnGTAgeV645dWAjbl6nctUhnciH5wwcj26zj9JBoDTxELMp+Ih8eYXvv68vJKefX1qwc7GS4yH0iIRLHu5pe9BRgJAsDoai0L7ZJKSpN+srM+RPlWKN5zMFYapSRZehIL3l/cBb3ylfn9zR4fzgMW5/NPo41ZW41Z4em1cyhcc5obZ7lSyiDZSf7EY70i9+AHT2/gX0nG+/Lf30nQ+FHHf5Y1HJyXHxrLYh5vcTVcvx8txshmp+DLL/+N0gF0+suwvw1yypPUVH4tKeWbAKcDpGoReiqbX/odZYyjsK5QXjSMbpoX3zadqGUwo/8fzOjKNnpr1U8KgIcyY1cJ7jjAnYwZXSerxUIzyw8s7py7Vn7KW3IFZ1jap8Xni06W3YyfnolQuT1/+juTiYbt/uISWNivTx77R/nY+BYefVvW58Bz7TncXgrDfrsKvgxucd89zmb8zvy5/XfsYmekKk8XpL8XNoBJZ3jcNBhpPZpATWTkTQ5zguClawCqMmaIMF42Kr23NgTvnUeKDapzWwe1YSwvIoR8HDtJuPi6XksZaXr3o9f3DtFWu7w/H+N5lJyUH1hmuLo2amC77PI2GS3bhKNLgyTXWwGvhKnp1ca7Glg61EppYD+C2px1ujstrf7384qanoGqWroSFZonNo1pRiEo6KvFIPDGmfVeKnHeOCTnIJnQMCyFeRTZ9OXKN2+S4N6se+/yMMGJpwCGi7znzzlt6+K/1Er6eWBm+SrDyAWXrY9cSKJQrafgw3iwPviMV4cQNtkPxXamRiA2NaJCqfo/jx3tSghBozqzR0JAsQ5adPlJDi77g+NF/Z8/COw4ARb2zkJWRAixvk4/dgOkc7vO577RvdRGooUDpzDRnI47V4VWRscYZUIzkJG7lUmAkKhvfm57KPdfE19ErFvt2oDO8OP3+n1Zd6iMIOUCkSaC3IQeSKXqP942ayLn+tqSY3tr3tjJKuGZ9991IaI7PJwT96sDCemz/NaU9/bizDWT4eGeqPCWPYynJy61Xb1joR1V3I/b3hDMDOM0JXhdwTOZzURNGJOS5V3QDULS0DUTWA4l8ZvTFYWChRSMCTXwdvrY+rvd2DZY3hy56YxRGhkSjQczjNVq/K181/X13Ba4KKoJX36xUPay6KsGfnYEGE3CMV157i6on3L4Pl1K83Hk65X8BXoXYHtuDqOTQQ8TG94H8ecmMSnOgaGfjIT3moyxvzU/hAKn+aU44X5KMKw+Mrp2PbqOu6HEGltvXcIoyCh2v8S/iGnUR1Iw7dvR4wh/XnYsYnNthrAqF90/PcQspooRFr5fFTbvyRb44a3ADRKBg9gs+3Qom+0qYEfNh6NRH4rXkjja38AlRZGim6SaBa6F8d0EuEhltYcpZAxzH1IkGoD9/ohIklvBKPO/N413L0YzFZsITZgL13VRj+fnT9dPD2ept3NJPsiwNk3bBoXwtCYRGQDCJ4/CmMVdJwB//+n+NYEkrQqH/HJSvsM2XCcOQHktGw4KMhxCs6AtmA1bQ7av0IkNx7xitWtxddieDQLGQfrNT/eC4hy8vG03C9O2C+QDHerOH8wNQxRybKIvT19+Z5SRAWVrxUeUdPJqHXYZRt8Q0e1usgaFnc3+phEM3NyT4BLJH6653/VypZqavHdqBVghreuC5MG+g62ToTjb7uD7oaZAlW62b9AX7QUHvXOkYCQ3lpqnlLx6EgP77TS6XRfdxTh02/Pjdndo4FZGSkaMYnDWfGKhoe9Tn4yvAueFyWA8Xq0v5kMs/qpwMcU4Qm+BfkS1aGx//k5ItttJUZ/yFUI49OKLaHjXQ4BTbnCcpS28l5XDxOOIXcywYpsao+ptsxg9IYkhNXzrc0SMVnfwjIrEkX1vJeft0gs4ARHPdtIhgpso+1ESGImQNdk2dlHHM+fkcG3tHImWJUiqCSqipxD1iALG661ufbO1u9BwvLhlKQ+bQAl7b7gsKngJP7QfHPoVgnTo4Hwcbsq0im3XtlE1KF82Qv59NAu1uz2MyJ01/W67nNbv1dstx0YUlF8UpKIHcVBfihymZoGGLQyp7fZ0zbWhiOD3TjjFlFbz39/FAJ304d/fnXjSo8moVKQNl6FyKaPd+1VqSLa0BAQVwA3TQcRp6rbz2acHFMjqUPkwpcUkPNWfEtZ+PxTgQpRtyAdT8sWQ2SxBaEQa25TMkguNcGrkXzaZw1bJZKScuOjIo7bLpZefGc3akHwziXKe6OpBIYRJypq2SQjBgnTHPPRejzqdpqGRge7+YutAX5IULQ8XfkSP5m7YJTdOp4eHE81i5JxLF6puFIImpezqk33nSwrps/rh4XFEG7heq8w5hGE+PAyi9oxXNxzN4dyrzRMVW7mGh0o4PUpdPI6LuWknPjCsPV5yZO3UFwIMbZSKXyU/eWVpg4FO494GKxSn8HaYnn+inNH5XZrayTmQ7mM8PvYgMzTFx6huVj2AjjVcnc9zRQFXh1+n3JQBCHNj65xkSs5mOu9TzaVUzSWtc0dJYSxFIFcEDfVCRCH6ajE0nbbIFeptGKyjymxKKUTs0vTDHj6GOO5pijXqgvWtxxlaV2OtRRTWDL4lFf/gLexIEA8J3lmjKK5hSzKEXJ8RjFUI7++JhRt7wEBUI8ZYhhII9W5PoSZs/IwmpAaltxZxhDIFjmgNv6Y4ydjPy5ZuPsY4s8J99xrwY6S0tGIkgOWkulzXVCAerfhGcmhtRluT7b8wWUrGNNPC1nZlUckSiqNJFSqkb6zAj2faqIoIadofzp0A2H+8LlI1qGtUoFzeHIRQzilhytqYNG/aNk6yemPEOMUCVWQrwVmxw25gVF24Li0ZJl2kDUps24/z/nA8vowQnTD+8ZQcfLnFpd3+lOOs52I3W0vb/IOIpj9pm7a3eA9a2zPW1Wh/bGq8vvpZFKoOXEXBe8Z0AG6w1OXveEupQSSrMIJrizHGAqpqgXiZfuCwgN4pjlBdRF/VVMVpv1+piPdSojemhWptmuZtozEpbaSgcEhw01UQ7K6UCOfuuz6kGb1wXSv2SDIYlURQCS7PZ4eyTl2EkoJhNrdEWVA3DV1rIv2VRvHSyB+VIb8cJgeq9SOneuzRAhcvJiVH8fDC2eWJ7Vq6XJWF0I+v7M7NWBkuWqeIiTjjqJrfhpzsI1Nod8CFNqqQZzseuPPjaU7dMA2DwIxz6afUpq09LQWhNJkJvzO3DXggjOfSeMrvvtR0pnLesPJaEkgOPYZHZ6OhmYRF3Ypy+fzw2ITYqYFLaUsMERauN9Ak0IL3cw5avBhzaizKWZ0G8sa3bYpNm/QCNOs131HH8fh6/erp8clB3MRm3zUAI/6nldijJAInuXmXb5FRJ6gVGCpNQN/L3VVvPge0abcQmNwEP5S7iuiEKLXXN/5yXyBRJTSgH6wuRq2ttVTcDOeH+/vLdmg1Y9yTjyKYUK90O0yHhrLDRfEHNqzuZF4GGzBCrjnEyQoLE7T+Xxp5BG1AZ2FV5BlM2qupSZl+LivDg3LhRjarjscqr8ow11W078aJFGBUxGkpZtaGdE5KjDKUAVC57HK+jLpHJdMgHxePOftEE85v+XCSjnq9E0zGvx+rDKsUD9tp6F3Yuer9IPwMFLj+Fiigj+8g4vSh4CD5higl6OOePoQUQSBaf5sba1NMfFYz0sYkUt3WsN8fDufTbp4HgSgg3+kMCpx/GebAxS/Ez+y3yhOydWhFwygyKKX4wIGrWZEKFIyhFYVQCEMQFFFJUYtD8RwOsxOF7UhordCdukhCVTLjA6pQ1Hih2J8QNm/jaJxb1QCilCl/GdCSzXw7ADKSH0GSNP789BrUL0AqIqT4CtgBMgRJwOFUELITZU2XSJDrZtCliwZNpdWSHo7mTKqEgOkkumhSabqbcyeTFa+116amBBRnSY8ZzxTcXK/iV0O4oJf/F0qw2LZnX0S+s8EPz5v7zGCRc3E6LGYT5SW0L6CZwVXiC+LFXKQha1spXcv3HW+vXrmvtKu4zY9S1lO4wr781KYkD93GyuP34O0uACINkuRFdTPBt0RGa23g8OYlYm47VP8ObzgH8A37IjVVfS+auD9Nvv7wjEM95yw2HALIlPB938/bdn4+VssdtBvr7GHBZUNF0zDekhj3dS1RBa0zlLRr24I1jChDX6tz7xr6mFDyKm7yv9Lu/miErgDt5nocJ8hFFLIZWrW0dLPG6BTZxLnESa7RuAKYEWcd6pkeL54dKY0UMdSiLq+LVau7QQxRpScqBbVmsjerlXx4T/eo2nqANU3dENwphtFIKdfczpzcwov9kWHpRD4zKQlcyY5ibx9tlnwTLBjJLXOmmfQTZwuBxsF1rs9BxNdTMUbjtRpnU8RxOtuxHIEplVxtq7iU1mLGre2cYK5xanJ0iguNZgLfadeeNzpzvpqKNrpMDUJay3++9tGhCGpIRVysNXPyDoTNZVU2nqSldl6sUUFjYq2sIshIh4BQWjuoKFEFsLsKInoh0tzB0+GLu4eNkRRlWSqx9sxNnEuy0mgDPs6sJsvr+FoF+BCi683JZmap4NOmnrTWne7NdttV3ExUDAdj1qZO1CosjNA6XwYm4K5wbsDaamRi1wDpjP9XIRl2Kjk/HxZb4ontlsj7hsDcNJxwLVxPX6grjAEIwsSdrhcGbSggnFqUnrlTMimPDDLWy63gGvqeszyaZqky3FtBS7tA9F/X8+7brtYDcFUwGTih2FAepaSeYLTUQhg5BoKG1pmb0Vljc2YWEgMYsAlv1yRdfVjDh2qIfAjTpf2DCcf8Rh5XiGtRfdzmacVgTZQgoEwfzV20li381fD6i1cvRiyN8dzE7XmfgtVK3yryZBWeZosFxlConJOMh/logUC4dVqQNSVFu/C3xfO5YqCcmuH6893op3T1JQ7bWale2t0jgJ1LSI8WRrMo5bYnDaIO6dkh5B9IojaaRLhpw0wzu33tOX7IC1Ue3IQOzJK1vEv2EfXEodX+TvZG+5u8Vl5GswT2J3BVt1ko523AuDXlXPWdN96ZpumCd/NLjyzTOinuGVsoXY3hx0k4LZgV41LzDVeIueY+thRgZpbBFKsaotz0x6tnijfj3k0ygnizpSPxcR9LcTtznezLfDCsNqTDpN4EbQoovVekoeHS18Wc8fwUDtiBdO8H3Ft0j/b7BNfs81oA5R0sP3xN6YTo7KqGRbeIzd+oa0Vw7ruYWvbnSNuKpyn5XExogWUz+HvlRX0rF40TglDK0AZanRnbzi4QrEtK0dopl5a20gOLf6cE3wjW7OYhJJuxn/U5iJe63u9DW7bez2GXsY46G7jgntHGSWOJHBa0/dGrmP4wKPGuDTY6Lw8y7sgvQfNnPyY46jv9833rbg5Nv36Kpj0cjju22x/24t0Y48abqkIWbL6dPyzX29tRAzAt1w9D/2onhGcKTSgXTNNM4HmEIqV4zYRRDK1vCqV/ekAx+bpSeGMbo/gMRqrYWnQrwhTGPgqs+gZv25qg13jRaI5zuxurax4rpmeiZQfOovFsZjLNSrmPvncdxI29zbdK9UnDf/+U8DrpksfCOMPenHfd9XLxfkl/7Qfja5genuwWMbN29VlGdgCMqPBMcUCfcoUB4qLeuMiEutdcIPATm42u5GQ0H0/JN9lKq7+MGvMGF6VYCkUK4au7odKhUy2RvdHbrRfQbcxHXXQj7oZalnUVHDJO3KT9Bgdi5WW42+7XtT4zXJvakCEjbSu5qI5SbUAkeKVbaI5UKnbBriKbuXsIV8gdOZlFk05ZZB3bfnd62EcjpaPQA00buArvZ2OELYhMxq/4Dde0yk+uzHDx1E+fny8PVvP08rhddOwuyc2tQAGsS0vBO5zhG3s8E6VcZma/vMyfmp0fzt3l3GsXmnaYv6mfjAcM99Zy2EU9Cci7eRoGXd+QU+FiO+2jZNIr28eXpwelX54/dzCvuYGTsCL9v7wCYYDyTfu5YX6cVhk2vC5JZqslVQEyccl4DipmTp3rcTJ5w1uLttKdH84HSz9eXmJJqWP5k28Gd1TbBKf7M7y57vkXIAhguoafKeoBU94e6sUNERUp+T5DtpavL6bqScGBx7lAovZ3/mXZKd+MevPZ58J0Ttkun5fj0itJOiHPOtuYnGk+qvvt0wq8OotEsw38gKAJLl4XdRqY39Ncwg6JQ0yE8BoyPxqcFIpgYYxUst8NQ//6A+7T6HoRYTF6xDAf+r9DjKvoOVcixZiFMylV7FM32tKKkWCxlPqCsrv5c4QEzlrv5J6Dt5SBiH/H4YDrKtfhKm3OUhgFlC7ufeh4amMc+/uol/zjEI0x7M81RlRspdkOAxm74mIKUnHORh1u148sso3w46YGgFoqP/Tik8koThTcfQKj4TVlxiKGv36xQhOZra+pi8vKssrZ+vFoMui1G512rYahCbVRrwpak9F8f9jNPf9312p5SWR/M3Isn232N5LpfyQqqNlodQaTP1w7Hk1Xv/RbBrCunyEEgaGRWbl60ujXMDaVw14Q6PJ6VTeMq90wdNu6er59bNSGk1EDqhSfbZ93uyq1Ohyt91YTtXBVWi3qQou8JwUJkhxxxOE6+EwR4cd/3tsDph6HKDQp431MpWz0YdcZ71zoj/fPPVz8SpkDlbvxbclpiUlSywh1D4DNfJKzgWc90jnvdn8yRqOWafkpJK8qQP1mvF4st1ch98jLOsA17v/CarnZ7C8+jruoOGuYMZzQ1hXhlr9NL4FiQFzvN0GuKpcXD5H2kpHp5lIB5V1dIEsjf7OiIUCa6tWV+Ezq3n0RW/ymLsz/3vXWFAD5QQtpp6xSR5ct1NMTspk6eixiJcSdM2Yrj6ZIjoLILEj4kcySxsTlP+0NcQEHfCbenllGa/Od6znXhSGUUTcb/YEYqvdGOfqjAk0jGknwu5iXvRDpF+A69qZ/e1O4X51UhU3rjHE/heFkSihCxUdhiEQgkAi3UBD8gsYpptR6VkVenrqubVOwRg/1TTw1aV2joYwVBRF/S2OSkSFTPIyZKglpXfBAPgnitEd0uU4Oa7f7nt5I4K/EL/8XC9zLX/MN3/MP/zJYNaR8BKEorBoKBFOJ48h4pTU1QcsniaIMJfTHo0GadJkf3q6HYv8TLMhQoFCZm87Lp15QPaDbju1eyqyoeh4cclQG9V1kg5suSeJNIw9iieBIvY0XnKb37JSTzimWK0vyqsRnqrKqSzgBSfLkt3XlK3Cy5yzoJW9RDMXTtzQdx0gNK6sSQK2lJB552xa6ntbvqOxa9TDOBQMrdWr9y+rCq8b4Mx0ih+5p8P7Zm2GUQpKiUexWhpyvw2/nxUGNBIAs5tIaJXuKCg80eswIInzL994mb3EA7O1NXMr883OtlCea/e1PN9WpdV2LRrcXdNrwwtynZDfaI6HpblxWpdIVpcpVqnPr35FJvnFT6Y6HVrqgoDZTo1aPPdel+wPJSjfdWtQ+0eaB+31nh2d6W9nq87weacP9xSe39Cny1t45HPTzrwpg3aTZkfj4anwwzREeV0eHcyenIl9fjxTp63fp0kyBPoNKmPz+tzSz5K9zFxHZp4QX9f/hnjXkprZ5ZSuuftDpD0b3At/UNeUcOWE7l9vabbaTxUaz3SAKvOAC3Sk9cfKCAgN3uf/heF7dLqoyS/O2K0pibj9hUJNO/Iqe/uNkPiBvQl9SobfguOZH+uR/K0sOT+7aBIepZcmR55JqJS64zMh9/FnX1StVAGPVjsl3RknSC1oXmCvIuaAmXQPybl2+/ImGt4wRm1aLllvbOr1T+KdGi7UorNlZN86GF60DtwjUb7/98osuV+bhw/oGYlrKy2effla1EkjiBEVkcJz8D+QePMoZSskiBabJ7i8pkMwRMtK3DSmPA9+Z61OYAHuSfvT68gXNFX/89muB9y6N/ucrKf/33w475Q44ntT/9qdMVpCXOEgm5c24hj075w5USWL4z6shVTkoXIwlVu+yIlzAuioywpTxppQQTLgSm54ZAWory0obGmyH6VmTEJjYu/a/xMlRzYJz9itwYCg3P6z+0uEHMbQi41rH4o8om7yL+eXT23KiFAQQ4a41Q/tJ26/wiSF0xz69zNWby7WjmljD/sDPhNXDrMsWKHiWisjRDR4E+93hb5/3QBGGWSmASYKcjDNoiyUIoK3FomzfOwnYxKrty56YZelOs18XkA+xqv6dSaPRZcPZ9ytJ+4WQnBZp7WHQ3hY7ID62FwrJL60RQnz7R5rT4GWmv/PpW1l94L13eHuco2hbzdqhcRTFpLG/ML91Q28SHsPRlejfGtbQsOCWKGD9P/aKjqw3v72Fd8KSp9wBdRg8qhFEaDNtRjGNPMrb3V2u1Hh4+vgHRujjCGdgvv4/vyAcSKRzZBiA3O57mC6Mjg+XCvhcBPuJpPGX8dzc3Tx9tGGRBpMxOlLr7w2y+SKl2ss/KNDXUykTZThzhzW6dEQg5iHSvlBiT7Vw/rkOe5zRZIuNdyan5hRWY6qrgYPJMTBd2PV7COW/NzvQm/0RCT2QoIyhQkX00X4LoRapAw4Rhzc2Vdc0NA1raR9pAlLBEXDiwzM4SQeUo0XIritn+x5bP+oDeLP/fXVdCqK3n68BoToZN84Eb5ZqlcrPvKGT1ppE6NLWH9s68/Fjho2SMPSpiPHC1HZi3K5MXNnf5ryUoug6p5zS+uQtvOW6LmcjSTIDlDQbyFeawjBD1bfzTmYJE5sNj7VwcRdf2Upom6JLQDrDW5wJtdZw4vtlJFkkuEnrwshONi48vsoNamnPM7SNggKo3n+5ozury3R2wC7uprJi1A0enOzsGcE4RjItdTeFzIfgCAlbJOAHagO1XnpTkNLN3987KLK2YF8Nj37t/B8AI9pHdWT6SP04/DCfec0aPkue4fRWxjw7vPjAicSUleqXZy3s2zTtpDVmNcqXkLcabE1NzPYe4eEAm9us8NYVHO+i0sgsbRxuSVKkTNLRLyup7LMR/qXZVOGPLpo+JHCCzjqWBrxzFlrbsP/qpOJbqgwSHvJRLUj9mQyCU6ePw4YJNqjhJLULjBQ1E6gsqg/n8Mq9ilCTcd/qpZlnIlWTsXtIdCPPeZjeOi7gACKbcT6MMsuVGlIJjcKqqC0ZiODmhiMQwu5Gjy11Gz4QmNqOYB6iNC/4wQdCMSKjEQGi7uD3SLFY8/LxxIoBIiIIyZGI8qQfaMCiIYaooT9/lwCguIdNtB45674UoHoprngTFZFgFt3pBiuTa70IutwQAcRmAJyG8BD/1MrWVGlQQbSgN1SVGElktHeP8hTy38fLRgODXtzspjw6v91asLZyUidTAAgGi1GYABGoX2MNk2tHXIh/ODQRlwR9BnnCd6PqZDyXcAfwA9sHNDIZ5EjQGPabKID3XxXBRg8bmoQN2vT0YcnMFmCFh/e/5RGjoe2WqKdML7WEy56z5Ce68FsUBbLynAMx555J5hdsaq7S5nUJaxFKssNJJtcHRotmlz563UqiRCNGuEkXnIXgEbFWZijUL1wh53J3XeJ3bgqmLnORA8xi1iPob+MhIhvrkUU000fsu0rMOGrCLm63mobZlj+ULFRlZFg67aHgzLPeo6i8DlerFrRF90Xd9EN/3DuE7vSCVlMHvYOAdwWbBtdOBe7iA710Ti6E5uHzYPuFTd81N8m/YrVv2aJ5ayrMCKlZuCv/iJB/DX40lvK9v1i3XreN6a2thmsqtLhdDV9cPLfSpMv6xAGErdu8y4LEMm/K4zMRaxmm7a81S/B5iQeHwsZ4Yx1we2gHLq0VzTqAY5cSOTFiPKLzWOy8Y6KfW7SWAcSncxNMj1k5DHtj6EgWqACrR+b+pOIZDnCE9rO0ujxr2ctCNjTwq2KtIvlod8GitCSKMFSWj+yRx8MPfracRKP1twPiN3TYzp+1Y2ukPFe6yvcpvzLGhPz7F60m4Hhp+s2M5b4XhB7uhx3PIa9vehNb3BmFHRuvZho6fcyHmInPcpVUnRxLKS7K18Rq/TGHXZfArCEjCNCbFd0qmaHi5koziRR1ervSpn7aWmZUbiuL0zm7XK2uweIMyUX9xJ3dpapvoGZNVPu3lrUppYSK6OYFk/kkhHpMzMHksgVrpOM4hZRaqg0JV3EC845Zk94VFYaglstX78EHa5PjoxafHN/xJCl6s729znSanbdglzeu+AU0TnNmW4a6adZWjdWV6bbLr22yEudolLoLv8LcTi/WKASre3U2tape1YTs1mOBdSza98qNyrK1NHP3//vB1NcWiSiY6e0URJw8oZecCia+byuFMIc+vgc38eA501icVP9qWTrPjnNZ5YJ8Ztf1QdG9G+PQnn+sxoEhzCyEUfDYnVhmnOt60HEmDaEz4Qqc67DcKIwXLNQNr8A2u9g0oEq+Rr4xezRFCIGrPkyuD9KHZE/IXjHAQ/lF8mcg5LUy5ebK2Hwow3JKqfcQzFGMkIT/z+e359XDRrUY/6VDbSwW/eiTWD9dTj5TIxv1Ozoej2gVyJUft5zzfaGSPLiqPnxHnI8rZWaCahsOSb8JOpGtXtEa92fakJpklXFGycgLU2WuVmnnhuOh1ca0z9dLnyt6ozPB1co2rAk9ea+SwP8SWYfWgMDS5hayacgSFxXkFBQ31UGobhLzDqZDNaYYwxCmzr19jc7lMgVLQGbeHkYVAJxZpTaQOKMVkxKaLmMgi4+GAcaksan3qsh2Vq50s66wXp/H9M7UOe+TbosdGFYWlNKkktrWeLlkqMjuCUbSFUiJvFY6GEa1tIYrHM0NrVPT0ztfzUZZa7SJDVLk3BB+dLAgyGDh3iMckBcwYX2KND32LcIsQbvoJDlVp7hx2jgtptGlO+dmkDalnIeI++UGw+tqT1s4Z0O6OpecssZqZM6OCRx2ZLI86Nudp1ivZ3224q2VlbhBCDOJh5M13jBJDUGEIGr0NbeYmQtqKWJqI9V73BwDy3IKnbpzF1OTvLPW+WqmOG9D8HwVogFknstDmoKFi8ycrHh5Ji89Zei9sFNsSs2Mddf1lZH0cb9fKQzBEjVx3jtwQvPOMcKSzZ2VStfOCW7qVLBOCybrYNBezQQcmLjVTyICnQEgPEYACyTxpGP5e1Mib5yI5b3MIGNJa+cVyYxr0oVXTbvB0Lbew9S4ZW+xIJDEmNSDneW5FNPFPBQaJ2AfIoa7sKZggtAyfbo3OadcXaE+wgDh6Ua3Wemf6ta8Pe1SW8cPgV8Ot+Qfjlbz5SQGq9b4UKEniRoTF/7zBZl7dpOCXQ/9Y9Q4OB4t0mpl1i6GxVzUTFt5DCLfpJkwIoGOzOFaTxhGDaU/FIW88vUapZH3VI0EJkd7wwGoHO/eITBi2I5ECGKPgQhq2PW1sf/o47ahkQH52kVHcN0MgGhoBnw8hj/avAH6oCOiRm/hSodZlLbU/kSEWVyb3FB9T3IPDZtHnuwGhzv9EO81Kj1D2gc5lRis7Jfefeo7Peyz/YAfVltXofero9YCIMAVKcDuQUuknOYhJClzY0xs+V9/1P9zka/FHxtOCwXLcBCmhDL6FtL8bARBoeEpoogVQEwUrqr19hMCcpYTrFIvxZim6Fq6RUIbO6XQTQHpfEI3z7fXi8QuKSjMVn4py0kFa9S6zrPebxSK5EwUVw4moW9ehyEH7bMduooLnuGu0GsJZJ1R/vwqmWWKanU1t4fQuxUvXStusys3q9VDE2Fs6poGMAOz6JoqC9liX8gva55hOq38IOv7PYcu+iIZZUmajgo+mU7KcbgkwSpKEBEoaQCpmo+VRFqrpBDStv0877bdN50vcTtOQ8DgKnSnpcUIgdIL7tJbZ8qmlWxAruRCzeKMCmaJYyCajRVEJUcx4bEDa4BAWXlre+KUSamLyLsppe8h8Hs99FzALZzY3aP3ifbqqI/p3coWliyxpuDc+09fv3379OH9e6THfyiFuXhRtqforTLPCFLCwYbWOCOpoJ3B6AiXmnHsU/SOw5Zs18PFj9evvsHB1MA7J2uj8eYIlcb63AdBEaSQ1JwsOpsCU1wolYkLLsShT38l3BjFTBs4ZXEFI0iglbj3PZAzFW1d8Q1VW5XXri1TUJyWyZJhIx11EXhBMRuAYL3J8CwX9fTui6cLLaTCGp0HbJmmio+1dbGyAoWFeEP0Tl2AZ59rNP3HP1DbugYoSm3qrd4BXhtQx4UV6y6Kk4q/UXj5s+3hFNTm8xsZwmYJ/qkXc8PvtF4sQM5ghfvMrmtFgZXSZZLHkQgCrkLSuMaMJ5VrICo2s+s1RJhxkiPvuYfh0BNcXJ6X6z1Na5GrZXsd2uj+pcs0SoszUgTQ14BiUshDGVeAUCW4HT31Diz/wWSvW8ZvfLQ4+CoBQjRmT2HbKRi9mYkjmalrG5YculqxvpCWmht4r63NoGnzXFsqeyoZ0pxRKsg6tXY4BWN5muGDyFJ8iNNkUijvQ6jqWpA841TZTnzLymt4c8X3psnijeOUaoGyTzpKlbnSWkl2FFnR/PuZcFXT1LjKrL6fdftpQC1PU2lN04x1IWgAISRctW0bjea8TFpbqCHB1TXD7oMEUmgOEcGN5JQ0xhTxxeNsw5dxK5RJI26a0WulDecl/Vldb4PsB+htiOjs+mHYtp26tvJ++6GawCbT+bZWgk9TE0Lwlodhks55D1XFyyxlRJqj5d9ILlV43Yl4G0Pb8jKJ4kX6cdZLnEmlpKB5mpeUlpRbqGs4OWu/7docPOdGRg5waaCpvGeLjK0YbZsWQDNsXdVKIWUALaSibzjlTJxDBTPmH7ZKPvCfvGl7YyEAjMpAVlpNi2AS6bl0BWkQS6OC2bcHwiUVHEU4fj4ezyLPS6EsaHC6muZtHft+oIGuL5JNPc9SrLQPwWOBkrg1FzP9VSvyhWCassPv0XP6YTc0fYqIpbbLv69CERDdqHurp1g3C3WwrfM8jqpc8XwrIYrRrxwMNX7zonHklM22PpjUWdxuvp0cdL2xCImt99bkkoUrjbvUzFIorsxwl1vvOYZwS8IAGwDvQWEx7L/LaTwc1uypJ9RxkqN5xKGD09aGuvLeEN2pIrulyTMpMkJ9w4zSFCWIir8BalxVtbV9SxXYIeBFaAW52jCHcoBRiuoyKqVfSbok1g1/sNZKW2CCQnIDg4psrOa2i4Lxa+wQjKijUT6EHkPIrmCc0lbhO5oOiroQqo8aU8yldcCks4dILeG6gghBwkB998X6nx/3yGoyqEReodj1ATha2fKMjozWonvuPDjZ9QXxLDcP45s+HKM4vHGrjHYsZOMt0kdi8N4k3PzQE3cGHzqb1GS0KSwmIOG6TkqRaIPsc7xygRRdPqjWNqykjon82mHsmTez4ypfHLTNARXZYbiMBB8uB1nvSRmPWxRn7369+Zd5n5N8YSQjz01YG7PUh4orszCtDtaPW4ocDFg8z6z+DPPO3vC3j4AujP8g7H3wzgcAM1PXNsBz67Vvbyzt1btVNNT6FGZ+cHOt8wrdWUgzHGOL63hfY6n4PoMIxmEV8GgEm1K+xFwKqGk0mw0CP1+bq+PnVu5Nk0X7aLbNwTJ++GXtZbLOWdQyjyj9ZPBBzLWWf8VlVu4R4f9pGoZlW/FWpeGkgaSLfOWnOceoVJ3LzNxvN1kG8Q4o07nN4b43LfZ1BSDNvs5PXqd5Wy09oTnOlePoPw218JidKD9QbQysYJkPVCQXjHd4Q4ccx590KM6qtJzqhGEvpGfEywy4tplrzi/bq9evt97aSKeHEJwLelT1SkiswAxEoUKVbqyinIZC10Bdd+NwrFs5egmMJCUuMCNKO+n5QXPMtUbjJzdv1QzDNNZHSuc/dn3rUMpkLbkOvNH6KhhGsK6h8syKs9115de/Go171+GDLzrtsjHRNtvBGZv4lRRaiKthu9ITd76QWnFa4VbC0NjHjdcFE1wBu3lAXygzzyuHqaoyrFCuy3naIJdB5YQ02zmNU8RyirufPgzXVvoYNZPfar+nM0YHkqdtzxTm0Hyy/CFg5UDpgpX3MbCwpWxrH3wq2W232OiLjWmgFPc25EzhYEIRbs3gYW7xFrVxVtMZYG11Cal8W7o8qpyCf/YQYnJO6WHROgLvYUfBaAmMb0N415c6xY0tGcaFLAnMKSvRmnvJIqi4cPmTdzycxQhwGKVTYoVlm6R8EIKMqXsTd4e+65L2AGb6qET/VPlp1Pyj1PKMWFyA6qstjgQQjRyJK9HIkbgSILTeOzJXNqoujsyVqIShYOv2CCDMMxTRaB6Hup+WYWX3EFgljjxVNfg2k4+izuR3G2/zdurT7OMfd4K58/ffjiwSd1EipqugltonC3GltIlIYqff2Dw2Pzs9DY1MJdAa2tWivgYGmOqgLZX9YqjuWfbteN3LjYdfFZaCiVvzAF0/DD1YYQGcNebgHaZtO/bxSF8tal/WueGl8aO3QAk5UJ64XLCn5XMmZtqRulAqExe8Q0hhcsLFvRrTBE5ZMl2JEUHoQNz7njgXprbBqz0ZKdwa4DvfbaBGUihJqJSdrXEumM4SY5WClkHKdTNLA8GLPRLW2aWkPkVIiGXevl0ec8EexZBdj/f04MLR+7NNd2ubV6wVoSRg5SBHWe81pVkcJNu6trruW9kurNc99xVkr1fNjQdBuQ3eReyUIzzqx+QDkydOJOodDF3g/Z/319EUDvMWSks4s/UX432NTecdm4KX0vJJqI62oEmgidSsTkXCwqNVpf42UmukTJ1278QFZUQSxdhHLcXdtrHXMl5C5qzx18zLP4/DME77Ikd9Pbj73Xaruwx8vKEfWOyywI41RbFT9ncFF7eZ10fB4toWk45v+SSrywl67dmpfuwMIcI8SSOt9HagwTjsslbrOyf7VvqK/QOkCdLN8A3OeS+EeEp55DjT9Z7b/cPlfDzsYIZp6qVqjCSMhoauCSl143Dd7cvu1lOc29G9WRRL5UOMQTHIlOKMUqZiMwzzmJjUPRu7vrV1MctJMJX23o19MCYEQARbxHrgDxZh0TihIOy1BbhVVUCngh6IybawI/uw5twjkSSs8hfMVKJzxK9xtpsHN+FSEXEDFt22vph+qdpnl2q2KU0zRx4VLlHV9jj2yxQR2m6U8QeDYZCARnkjUOjuGWoVJxgXBWvXec4rSYx8iGPloO/Ceq+WtrLMZFtP87Tu27idb5n2YVk9DUdBbZwzsmmbWpwqDt3xqOcUl5xhmkYYC1xj8/7T/sova52WormUSnNe4CjFWBELclddiQ9pHySLrjeJjQl/Dj5LtL66eSLL6pSE+cmbwZM3VAY2E1Y8xKIKIStdLMKmoUbk+bfyzTsPBIMcH0XE4tXADAzWuLOy7Pf6vkR59mgbQfQyIgagVTbM/q4gPMzYPqJ/u/cM76ky619ic3dxjAQkkVu6CuhMbxf122GZJPjrpxGxduPxEse1l9rWh6wscl+wuXujAjlKloiKnQaDZs5DWdemj8myE9mSzIUZQpgQ/4wIfe6tfUexgjRKYf/U1oJzn16t1kdjoslYQrDrRV6WjnXNM0tbe0qFDJ4zsWZqrnI5F1CXFqbLF8oid8dkPkfUrDA+gkjJi28D2+urVpQdQsRO9boZX9zSjNCXT6keSjBIafIyWHQ8XtoJuO9MFrpwLX+AX3DwpomyGGweZhGCmDXCJUQZgYHRba/SyzPr73pbNB8Kx3Uae4hAoNlLRNaD9JJe+EUbiiV2CEEQ0hEe0bW3hMbm8ljJIYwlCYNHCn1K/mtIAVzYl8wwPhKr72kAHdWxxBUR8mMKcGEeSl63ku2U+ktrgvrRrG1sv5NwlojEJl3t7UFO87vBxikIVu37uEZSf7MOxa6YhIBA94hSK9QGPQdd4LD0lmP2SWsqp0XbTBthhh/Arby3gZlwvI+AXSHHQy4qgfrWl9qa9jhoJaFU5JqDLV3jePcN8IMBHt620ftBI/abnxIz+c1IQPjmqNu5vV6RPL64Ji8KXNihKnpdd2UvyqOXfBBfpmKireKodVrJ885lgSaquukhikhy3x8m3C0ukVVEzO2tG+scx8Whv+WpNfG+tmeXiKF5jgmVNdnOh6ZrpzGlGBqN2c1z94BvW2ZE4+fRoZoSDC5UCAuxJJsKSyS4Os+DjrjAIbpe1nuk86xUI5ZJTm3OrUppn8GFYBVy5sZgMa7q0AQokMiUDM7kmM2zabie1pcPRhYGqPyWqlbBeURJZp5zLUq5WPBG/mMqrEfWoypx8+97TCh2sJuQGQyB5YLyVp7Q0q/4o/XB3Xmq09GLp6St3vjne60kTIRJ63TqUl+ZCXej1QLf+S/FaN8v2eQMFQBK6qcfFRFhdV0SMOdPCfIHIFwpEq4hEgBXgvweFCShrhpCOADUlyB2UupMGYAQN61CxxJmadW0TV0LKTAMIsi7X74FsV8XRS4J/pQgiDERxaz2y+1SttjvVoQrUkpRSlWcRRZOo+DbqRcfmNcIauD/DMXxuHtNdhrtVqnX79qRVvPn9EOVSQi+Y7C1rixHofLgzBhDX7WJpkOaNOlRbOTBuHoXa6CKwvL4N2JiI2YY0nBQcAi/HigNzUeAw6hRrEdy9FdZGsUpDfsa38TeButSjugPuy6pOJfaYFf9olvOTzAGSDBebPFW6xWepSxokfk63Nns8wJXUGPe8+H74yRB/vXhrrq9QmUlYocz1UsP0zbF5ISIlgBVb/SV3+gLkmUrReyvAqL5ujfOVtC/ZhhC0tV1K5puhl/qGniwBetftihhPmaXhqqiBK76lkFSZ87CtUYs2N09QsKFIM4adraOGaz1+XjgUsimRkwe3lSB6klSPiIprbVkalGEqqqv1WaeGOWip3eAUrZZvOPsvYpKOwTXTAFubKg/PAUgJFySYbBeTKp4ZfzLLSdJRw2leodohyYaPccEEU6Y/Pvt0LXtsxLVM708vfiYRSW/61pvzNX4Db1OinEa0y5pqNJyMX7sjbY155SKel1NbbAqT5+WUWhhqzXKbschSo2cRpVQ/QK/ay971cp6LRnXitE0oVSrfTGEa6oeLk+zJ2uTtwZ6374n0Jqwso7MidhZrTizsfH9RyY7XKd7K9lHFll3ta1nnQ5DdqvUOyNZptjEuwlvl2Z6AagZO56mMbvc1i7bx7jgr1IVd9/lxg09hhQRbwe+zLCf6s3DXLFWSFW9VbfM1HAwASCovbW30NL6hwkopWAWeAZk4P837rH+/q+e/P6psGIplY+/oCPrj6f53OrzVXsJVL2hfYWFEsivd/cJaGwqFaDMdZDi5kzLsLKwPftlhX3tzXr4FmIeeKB7LXar6KZcvv3N84fxDviDzVFQB0tjXzSpZAutMjp4KQVXmI0GQCIOhMAl+BAl1iErYYzMkpmgdeFNrqJNBKBqTdqgr4k/qdNw0Tg3iOxKAkxJA1gSn5gjBM0aeXhD1hyvwDEdEa/TuohK+gwz94KMfMZTRhhnGAuagjdMkgQXtnMmTgGqtKve/aiLldglCSyxqiJ4JZSjvFaJDtDT3CGTx5mTljaDRYqIgRGRJQWhOiv1yFwH9XphtHNA3VEABh9PQ0pE8hKIYb7RUlCifb3qVQQkbumUMZj3vrqwKdP1Zk+8267hBxNPhSxgXX0ao9dSiO3xHs9+N+8wzWoZvgYpcB8RFGK3jMPJ5DO4ry8lKZqqAbwJSggdv9+UiUc6HyhntliPR2OgN/pIy8zrld03uF1o17155d8RwaQSiy+V57EYJh/BepsP+yNUxtw6IyNloZ3K2bOqQmz71/wnwvIw2eDK2/2Eqq7l5SJKCmoEI6eUoaq61VGYKCHLphgTjAbvd/vdfnw+N912O+743pgHJ/9VHF4x/U43n6UKc8oJoRKurFWpz+d7hEvlqr2EuXpjwlf8UZmy/Dj2zya77bHtu3lqmhRbQ7LfbvcgrAbnOTbbyWOoD6OdBB+mqHTM9rRF9LAoxsRCokm+QJ6OMEXRuj0+X3b7y2Xe7Q4Pn06Xx8f73TkSB3l4z0+zJTUaEZFCOBkszcLGK+y1Z1gjDDHBdU1pqnrfV0wQamst3RRAXOh8BNn2InZJWGUqzzRwhYiAdWamM+DCHVTSD+EKVaAsDKAgQqrFKKQ6LmGma7jEdDgPnVprleBgCRHKGIDr6EliEzqwOuTG8a08kDJpicbx3u0oJ1XmlDWRCg49mV5pJqXSRifvqLQ8Z9T2OQXv759er6+vD5fzRZngrRqCV0bTptHK0iLQtI31hteyyhLqh8iZyBuua5wr1Vu0BizAyFcGMyyGQDf2TYr5OoF23+B0oV330pV/57jYLe0fQUxz6UdOMJhZNCgvc8/RaDq5/0+r6A4/MLcIvy8ROFcn6TT322+9I99WsX0lP6Rrsk/IIWkyicT+1mQSO2V08FIKrhBJE2OD0lwxBC6jpynvtbcQ6fqdqWaYD2drD3oBrjeNZb9FrTXnjL4QVVoqgqGsMzsT5baWxjlNldqbPEzlS2/Sp82SYmEx/XVOMs6l7tevB1MxVw8XaTRFT5lvEtFabATBNBuTbr/5nlbUE13yQuXldprx+8WCUy5dBFHvkFduhhvXjhjZWAU48FZvSnUvYasTXGJ5fHmsOCjoOWNLQNtZk6cu/Sl6C9nz8/XR0aoWriEXeKp9qB4PsYaQpWg7e14CCQAphfknLUfV129/IM/728sbctawC05R0YkIgFLu4O+MhXXOLEQIa0muz1tTFfpexqnkubbfxqnvPjXtm9qPSubFBNp9g7eFdt3bVv4dcbquZBMFhPIK3vlObrfLx2GZJgHrzpgvTP82XB+su6lYtmLGtadisu/JIdiqnKDPmhVtL+9Mbq1BxZUkd9mSrlT0T7eTXkmMVWULuIXZOoNBq7Ze3GHCWp7XQho2z7ToX76RmEUIDxWhKWzc7t9S7NzOjMc59bMrzN7pgFaO5dnooflX45eOH9S9OtAM22oRVzQVZjr0RW8WCvMBnNbYCsj+X4RIy9nEEAQgzpz37rJSi2urejhfaL9hJFO/wDvtXa+vPNTHEqGpE2XVqQ/M4pSu6UMWCbNTD4wkQEH2cmsyZqI+1t3oLQUm+1BDuczonBx7S50gns8SVaPhteRUhXi6MJcQplSfbvygjjU+LSSlRDXr8tXqZ91xy/CPf8+CX5qRAVDzd+iz+k+XtQWlr1ftJVD1xoSvsUN33OMEfb4YWcd2Nu2NmVDexXGMGkv4MB1ZGjjHXVEGdEYqds5adJtOkcem6s+C8PLCNebpxYBm+d0DN4z6Dhdv+xyEOMZoMSbxwQ22ZjGnDyENLR7yntTfKbEbzdPE7NQPPN+/bY/ZDa9uN7Vrqz7cgW6RqMsipkAH21LRXROctYepiYfQtHHOilq0V0NQuDAli+QYHVCBtopmTastwNN+jqgosgxF30XMSkZ7CzwKEcQ4dayBoHBOqwTedS/xMtGu6QwW/7DwzFfTZfxReLLPh9l20TN4WPeEaHKh/1v59Nsr/N8Clqno8n7pOjJkSMyjCgHD8NmL7+NhDyBQljkvOWhHZbvf1nv4w+B6cTIs2NI2ANLo0RyBenpPCsBJ7mitrMr1ybuGUguxWQ2FSzujB9+7n2N2XFh6lE6610oSCQWS+gKB5dYpJ7nI9b546WzNcr6TELLrANDzlD7PwO4uu5TChceLHhAA6SAJKFNz7xycfZOEG2MXvBt9L+DFxqQ/RHkCmj6WnHrnVVi6KvoKce8yoqFU79cr6Wox364GNuVgjhR83oS3tbIg+1zr7RduFh0ZOnGWrsl+MgXuoJvQPWK/KL0d5s7e1un+YWa7T7jkxO9XpVnUjX0ZTfQQ3ZVrMBYBXGZBR4bIiUPQI3pamcOQO1B/79Q6aeByBfAvjcenxF8ae+d1KWMn1JmZ1vbo/JpKndpeHmfWOC83T3ebU9J7c3Xtbb/EdvIPuRb1H7dS3V2rRBt/q3NNWlpty/09mKdWqqM7Ean3LTCwTtLdtupVXefk62TV8eH/yVY8tmzykVkigV+a4hggk4JTrGtpbknnKyt7yEW90k2XwvGElfAJmjZkIcrw9oA6M8GJSh6FcG6roCHbTGGBFkByaBwtPyUiHfQZ7/ScKQzy6GfKBODgjyNmqX19yISzJDQdDiQZMjMNibeWOLe6OUbH/7K+8wYi3RiKOTuoh/NPj2Uwo14DOoaHPDfhhan4EeIjABigPiOCJEVSszamLLAVJ2Wox2EwJGJFrpoGyT/Ti7wrFqgiIKYVfNsseOQR3RShMiE9ZoGOI1lQY2KCigdxPnElBk9INykDawVBNorKMfeAlhOvde18n2Qm6t0Q8Z1UXCsHSiCJkFRd00yQLjos2wyOu8gv5QywxzEvmRsDyVMh6YHGn3fgJFCELC7WAuCMF80I4TpR1tf7Eod2YZ29EcRj3lVEjdHaBU5isZ7jEvvdI9igZz1c1Ki2ESbMP/zlPy/UcWBfthoD63JhV+ulNlHg2NrzKj/tt4QqCTMDtj/cW6vAEan+UA77VS5Qsj5lQUJIZkIVBiUi6Lo7XDaSy5ffH/34imwjcLLylO1g+YW70vsEqf1iQfIs6IfV1opKvNiwFCPR3q9GVdpMfMHS+xYFKAiJqqZAFGKMiWz3/kZ5j973WJ5AQVodHGtCNqrm6JXG7NDamRWTDOtaKjYmTLVWAKPKT9MaFqZS7SVvCJ+hgFUughUfxRCptLBFyawX2+yndSUwUR75Q6yFhSgCoGro7MziiIWmc5fqXF4Pvzrc670i1GkuA9jcyGiAbSQR/d5nOwX4uuve3g93PbHtACDC7PuRDcYYr1ah5cs5qagQMW0Z16qpAEUJCjOjVAhRGQeIA0VUb4U9Hls2ssL+xCN7ZaDA4X2IIqL3xhXbImKJanm6VbZuptY9FrhO3C88882ah9KJ7k0dh4nrGqoUfcjearlRLLIJZ6aM17UUrec98QI+HGjlMEmocmoSv/xKdvZ2FZZYeEgZ8aFN9WBwrVX/R0j5I0G2CmmIJopYw8jQctFu6+vz7sFyEc3UBScdia9Nu3fW6a5tbzQokL+bYKXJ7aefuZ37bkLe9EgihFj0I9m+mbkyUZgn+OkdFk0IQCDOxVTQ3miBYteKZd1oBluCmCikH+pjCA5Z24jUiUFFQgYusBDFlOJn9v6FubqDGHJ8bowxv+EJ1so4DKSSrcS+zTkHbSL+VVyPIdPJhM3uebfeUUIEI3Yl6ZkLyqOYKL5IgUIGhkjpHMOcUaz6aiaMd95qPF0ubNVJ6p7LI7ox8afpYNzHea3bqR8U7nhr0823ASe2rthdM1Z/vNPQt/24sZbzg2dII1iWF+kooV3wHkHCpoyRibGKZFgFbngYN0Gw7kwB1gaePtiRoCBCYDawsWTsmAPbbx/EKLRB1kGlyKTJuO1F2m0PENPR6rZwXXoLotUH17zntkW00sOsuDSUnN/dJVWJzVm+jwD5oHGVuxW8Z5Uy/33/7RksHH7tQafvl8W8nGNM+ujwoLYC+uwBcZOfcmZEqjyvmiQwAgFY4+T2ZBck5FsREo9p4cPuQBCTS8wB97YIy6x74HSOUaPen7DLz80O+NqG959MywknkoOEPFAEXGEGN0jAa49zqd8ePTU6Z2SacrHthrTkjdUOTQO9HsQzXZyMd/X7yvTWRqJ2EdUGW4a5Wm+8hLnb3ks+5SlHqbSUTLyQ+fu3slLRMtuA1mdK2NlxFMfY1VJhnAWNdb6rENdC2eIQcylF5iff9q8/StPwpB59fdkovu2SFbAF9WJRgipoNVXvvJTT5/ZxuLvaQ0zDnkheX+jDT+l3SNxoHzHYrM9ucd2NEdVmlfxKVmaMRuE0eM5RguY6AjkXNHOHjEAmfZyEKNi34ycmlqrL09NqzcuWrxZgT4IshvdJYhXge+yjcex4m9M5H9oQbfilRf99sS40pmiE/aD5KdNB06+ltVK+n2yE9cMHpKfQ3ObOUSuxm5OZdjSz2Nbnp1c6l3kK+d9MzMd/JGB0BFYRkpV672aA+8i0aHwlJ1tbD1w6q2ahXFdICBcIm8FKlBKWCeuMljo8iggWp5nSCHatQF2m96oL3ltkbMoYmTjD0AG3PO4nTDQcrEv4gUpmeYuF4o6ZKbfd9lOIXbVtGjM1mAmn1YjP+6IBtclNjl+3CmXbMh9GX9R5Zmr+PDGW45GE9rA+jZbZE6NddIujazn930pU6bj1hWfTWknbeolZOQtDp2YKN26vyF9ObxdizW0RJ1f7vVrQ+xW8wlk7Gp94FtSDwMbAnyZb3hOaSN8I20pbuBiWUmu0mBjrKmEDqKvI+mBCG2WfN/dIS4t4giu4+6pxQomFS7ZybsNb+oP65MphSrxd/DQMo9fK+K63CBPlFSYkpZhGOEamvI9otN3rqpBCuL85XJvo0CGMMiK9C02Pv43WNkO3RicQ4IKT6LW1vJFK+RE4gUTI9HT6bg0AxIRd1Xm7GUQrKmNuzP+nkHHWMLjWKcMThF4YmRYXJPdBk2rs/Vl/GKQnTW5FFgDhAFnf/x8jDOMwcO3dFKexazFxluDPKl5+DQ/Fbez4i8vocz5NIjsw7ezLL+eX8/j7wr+/Txvd/ne0s9MGhFGv7XBa/2MmfgX+H24cb3jeodfHvZVFp/M7nyT1W59p4fb54I8bt3qGQRSBwME0csmc9mdQYJWUO1kknrmLiFJCuDbeM5rWJopN+rl15pdse6J0agpXxtalbuAXFHhOhKVaVOaPdnT4759G/Tv6RlpkKasfOzEBfFWGIZedxhntT+bYfFnMss3KAyRcryOfAl1OS1FrSqWHwnZJ5y9rG6x825p0T1Cm3NzwxTZ37Jcx1/B3DWYvJS1s8aTeWDyZ8ge3YyP5sWrTFFJL4/22XPEFz/ziWAGpaNideZ00yczleKZKbXWE5b3M4d8jE3tm1aGUR8o+GGCa67CeGXI1xnoC8H0rDiJpCgoAPeW0q2g3T+ZUqtEXW/w5f2c6325WneI4jzWP2ZrXXVc9TgUdYJi6fJukRHBxp5TyobyGhmooY3t4+sFLI80Ks2hkmV/7/jY2Mord/pu89OOr3/6DMf1La35A8K+tW09xKsif3/to8J789wF8+/hhqZt4/jGM2xr+If1wfFDmT9OnkF353O96g0iM6CqSxtJpt/SxfddhZGT2kw/oXfdru+TyuY7QQgKrJTZeerJNaYfSxnbZvxFsAjs6Z3WlTZRccfYdCrX6ztIvjk8wbnPueZePdpeWuK/z1zktG08V8vNWEpiyubyUmwZtlBsAblAB1QlKK3mOb75CmOl5Z0a8BkDA5s6m/BuB7NIrEpvSdsMLU/b78Ox1Wx/yLDIBsLYWWzqz+k1V5QsPANJgfBgT/FVLbHWuvQeBmRlRIonlDpNqpu8wpZIqa4ZBoBmV7rtGqbecloRoUuTj8ZEUqi1S4xznfhwxAcyjzy04TQ1m0VVaHv00YD80VwQ3E74Gz1TNDL4vQJAuHoia2NLYe8ciuvUlimzV+VygIa5LvrHGtl0rbygEv3h6M1SEVEo/WW6Ku0SVPbYU2aX7MP2J66AxKyg+hdHRZ27s/QpfGu4oU7AbM/GOMQvn8dtGhLVjDkL0URdoozrqmez32SowwgoEUOf8iYNAckod82UJYQSQ97SsxiSWEVud0pkt3gltEtMnavncLPNSD+wYP+ufkBHk+oxOTxWo2HyYd3EjK9lqYHHdJia6MJXvxVa3V6g0VbpDamUFMY4r5h6Lc48kU4dWLWJ9WBRTrvbs0VouBPu9q7apimpNjD7C9SzeLVJaSnrIKQdaqL4BQo6xjCX6iIft2hU+z4y3TKhMEibgORZdUChvtUYzEV8HhNLHT8qmV8EnULmq++1ecRtbrb0azuL2PNjRHkWWWiuqCfNwv+26jms9W8vzAGnEFj7U0fDHQlynpfeTdpo1/dmHTRkmpC+65pTOvqWf4nBv1oeMWfkw1Dtj/19rs/SLTOvCUSElL+NX5YpYLPA7oW/TjY/OydPEUrj7YEsVZUJh7suqAlBtS0mz0iHPZ/dKs4szXkBRyrOScoViaLWQCJOO5wrLt9nUEolrptFo8cLoWYw7qEMi4CtTo7xqpm+jJpIOVVsQIGGPKnXL7oa0A4iU0B7iZYAw2jdwIecPAG0CQPQTJNpkG03ijAhcHCT6Dr9HUDSPzyK2dUvFcer4lLAn8PTrbKzpVUzULtCdywEyereqDS+wv3BKmSxVopnqG6YgcYwctLW5mVdSNK3KmZimBGGMYj8JJiP4X2/sawDhLGuqril5Sp6kKxOE/oRg4Ee+5ziAXJj8dY/TxzOBm21bIpLWR7gg6DdOCR121lpxyBZvJ9+W2pDHxvQW24SBAZytD67rHBEzqjIfCgQ2K3PthrdQkK+IapwVHnFbxNUTLwzGSFNOU8hpSS3AhnIptsuQCsh1CZkmphAsEQmvFg1EH8oGQ9MJbeF3F2YEcBFpeqI6m9khnMzBIjvvsAEftRrLekGXMihiFMAqF94V9l5McJ3WfKq4NMKybelMOextR26yuq4kMcJTU1aAR4B8xRsbCcYp8SZpXpYE+V6AYsTSFQPb2skDQYTL9n8lwNPniPS+B7IQVDz1wsZ2w6OZsi6kpYYLAFlUHLbBc5wFIGoqn3Ho0BsyA1Q1hniN4oET+UC+SaO/oQ58SnZR8YfVGz8regpRLiaArNMPBjyRztzOXxmaTT7gRA+aGW8W2M0A5CGyP6HPR/kDaLLEPxlnUBnf6wj6YdD3Yql5DDm/sOhn4dsf7fFGYiKxfemaXdmsFaU77Uo5A9mRLtzSzbHEmcU7kNOuf+YJTogqyHgFvrC+gtHv35mhOj9P3OxyJFRqEgDx2MUoBZ2k3VcuMRZkYrMUUhW3NO81SnZOe2fG0S+7s/AM6WeN3D3pQea7lk573Ubc88hXsSHZRXr5ZXZ844/8ofmrHx7ZuXEZ3cBN/e286cHrErpqk1mQKSp59nffwpBqqnziruNYljznlgW3I9xELy2NAzEmZluPb3CasP3gD6Y1HktCfY3ng72wxRhMSSUiFu+7euCUIe76+UA6LzJQP01A4PRrsvCwlV2ga34CQlg/ar8uSUwq0XrZ9P+zeQDoSg8Z7Zy7WELzJ4rXjFxKrc1kAhluPBtYnsNA787cHrGtCmBDVhZEcQymPYlkrswcHQzJHeSx3k0+wV8u9EV/ZyZKbaU3s6/1WS2Ra+PRZVbrNWU5nThSumPEvEoXQ0RFiuNuL/XQVQUBtxa2ra3PT1cenAn8mWPCPeWCFy3Lvjhc92ZG0sAnEP7x8Sm4S7S/7Aolf8XRyOSuiIb4h1nrAX5TKAc/Jna+0CcrnvEXboXfWyi/wt9GrEvENwait1LPWrPuvKw3rfYwhTkwbb5khUsHvWjcjzsft9kRi/Av2IOACThFhBSZD74NzasyPuSkaNJz+w1Ie2bw0tMQKvCQJhBfaJY5arCVRRT660vNDKpA2VAHDm3LgjPM6WgZJAGxX6RwW8VuCJoXWYGbE4oVzbqlrIXNeVym8xpoZEaLISFyrNyi4iTwvC3nBiVPh4yj+GSyNLGGg9u3QZmOWuiWtZWUrsuICmkR86sG9yxH1DYu1aHvbURLZgKcdhuAOOoJS1WR/efUr26piZ6YvAdU0sW3Ok79cNHVfmf0wvyNfhrpS3tu+t5cuAF2GB9Kq1YPfH/sZrizewC+UIAWmK8FJhTvWsmtI4yr6VweasC6+OCjZVpBcx08Aw2H37/zJbCQDMmo5gx0kJ9WlxFDiAm2meA5m0l8r0t2P7khG0JSnbYk+xCZ47EaizMNZxAvMhYnHn1sSYvctbA2sIqqEMvGSwDRjk2ruYDuuKKcwPNRnpLoFfxwP08J0mHwsEyxQtUzhy8+/yUgHVeobAReFaqWqKaEnq7AWIAs7YlVZCZz0nqRqWkiarBv45OqVpXyGImlginVtHChJyuKNc966/nHW0Fqgi+SVGspWWsrpPpYuSUEttAWJs/jmI4VJbzGsMyZvD31nTMelygj0vBhCkYHm6t6RMyukipvAdXbyWWYFzthI2vQj+FSRTQmUhbp3cjBsUP1p6RFbWBpFV06sSzFM4u53LfAUYNBBuWXOIULlUNmHb6Xk60kFl5qq//ZgePwQZnJNDBQdMj9TLs3zDy4FXnubGaNJ7fVqNWYPf2k6rK2HKmtrT2F7+xzgI9/Pd02ls/brVhdQrez4gzqeFQWk0zP4ZUNqi5YVB1kYb64SZcpExCT2pxLAu11iU7ZgiZqxxzQ7HH9ragGOTaxV8ROQePH5Khi50Vo+NNm16G34jPifUxVZ0z0k1nPzlkSooyZA9jxM/Q7VS4i+/oAdzbMeYI5XTBL1MWrhu80iaijkjlczDiBbATFt0aaFgpbuiFv/DkKohdmmS6EzMWx5wtUGUYCTkL2dXce8Q3cNlw6WmsaWaQwb51xhlpNudWqTifpBehF46utRGjV8buwRKReCgjfLSFf4q37FctDlR+2nSuDjC9Av6kITjv/RVaVDcp9mILQAPZGboAfiFOVm4u8tgAmYjVzc3BC3brFkyg3FKlVyRNssEgcKwoaEJfjdNuGRcpdTKfzl6S2diIS2vo9BSJ+igBeF6z70leiqV0CvWTD+Ucon/BhuU749EiOv9QKFzqraRzjmRmxK8t69gm0+UyQHtEM2MH1qM0TByV4nayMdxslFVJTZdXI/2/YVMu2sXxaFQWZWCCigqERVA1eCK3UmQA5MEAO0kQPLRFoSbrwnFFKCzWVS0IJd2OWrQt+b3DvV//vrZIqCUkZX4+iKoX4IHHoljcjW1JsMuRDXYN2LjFWIAohpAvtMvWVuG+6QqMMuVzeDlfY+cXg/4c6pWQLlHkKoX5hFO76ExXeuxiJMPcnaaPrjw9E9EJ21N8Pxtrrll+A83pCW+3WpoqrNwzIc5rcPEtHfjM7JlbivFJQ1ZfdCD9d4Ut3AfSGZPs52QRJ5atwepIpqGWh4hFYan9M55a2C7giaS6CO82EYIJUJOZNwW3RKkxpmrUTnRCYveCWFWhEEYok2MO5Nvs1jNJgwdE8Nxnq4CC3DuQEOWnDYqTcQ+WlBLD0HyFIknID+WOTybYYMKtkqRXZygxFB0+FglJKWnjZkN45wvlZId7g8MvLbtpL39aEST4SFxMOc+IBo3tQAksM4CuniJpA7gQhU9ed5lRDTTjoSYevZfIDgmfY+YzfXXZT18GRVcWuK1N3U22pahZlaRb2ZkYJ4+UPM8+emmaTcgIHMjqD2KcClxIHKc38xCxcoI5FIh2S+4SJBDnHGea6PqnON7k29JkZqDiRsixjqg2XNH3+LqvOBlXpT+1kuMU2XMQ/bueM68VeEC6+NrWGGfBHw/sgh116kQ32kEd+y8/NxxSPBDEdnBn8rEumRgHO2mTGahmKha2zhV2gFt+mBVBvWhNcVA7uFEazEUlz0D/Ya5UZvV4HhPl5ZaoONXof07XKYdpyB7HdfDstjSAAQq9lLjIkx5u8lVNeXqoLfC90h6M11eSqkzGjHJ0ZVKTmxgrkdG4X5ZMw4hA/Uesw4KdyFYuIZlHVx/5gPF+tCj1albfYDbNt3MYpZkKyr7M5sMKVkEKfSh8uZsjk8ZsG+9HOnjgbKyeR8X7WNIJcGPpF8iqfdUh3mu8cTvOAAkx8rvjoQ8Exx5MKNXj75tLQhtJWMmGK80FXgG5aKryhFpjS/mmQl6+K5yKpynQF4v07NKM3KTwlnvMULnr+5WqQ+nrdZIn6IjNhX9tHSTZ1BOVekfOrU/uWV3+th+GOeSAv7eaT/914Jesn+IVGfNMP5WmGWR8bdImUlYNYivSJV06iK8blUvU/VtN7a6xqr9E1N7BpU2W4Ia2b37y0vj4ExKZDQ83fgbYxyPYTk9jQPhk0YnPvs+BDRRIwgp6I88CWxZLyWdVkyjSlQkRDXCLzfK4zCu7RFKvp/16UhI7MprMI3ieUJOWwYyuLr0ItgKXOLKiFyC94HPv6PvzItqWUXhUeODRoTMTmTsxZAlwcAM5iFw+RRNe4KOitdOxSno7bthjPjlMQsTrPdJUVAmFGbHwYLHGvtahpRaHnt8nwrEAvkD4FTSg3MpXuyvIRJNSYZFF3AdDfcpegpfMJgRqr90tY9Sr3lhsWQJWREKIX5kmU6+nEj+yNQpLVsQnOTxRbOkNpqpGnNlSCflh+31NEKa89k9nD79nK5PpXscgpnCgbemdzcW+2F8z9qzggka29bPfZiedqhUyzuOpQwvJkpKfvK12BFRikmSCPPJYT+WGPpYa2UC2K+A2emFD4ldhPM9KIDA9mi3tYqozIPIXM/qjwnMQrjhgq1ISlofc+LBmp+NzAKKp1oYxzJlNt+oUNgvIA/nYTuenpLM/coaTM4TaKdthiroeOGgcKI0RR9s/BzBcak1wUIHb5y+2ITjqxaIQywOgre55AT0b9ldFBdPJpc9mucDW+IGenWj0OZ+vwEYswiSd2aqbreHpnDGCSErVgNgMB1h44Gg5EmaTRgEcizbGdKtlwDPZxJkFnNsvqI1m5XDGRuKd3OeZom5ijhyJcviFrEyaEKaY7SuSUdsy1ZUNBDSsCiCBpd6l39ajMm8/hFusp07XWdHcuhzdYG4ngXtSFG+Vgu97it9UGRxlqIz6s8MIVaks5pwTUm8UoacOBeQfB0dDkhVHZianxiNDZ8UpjHfCiJA4VM6hNbOhjUgcFAGmRZoIJDPjRlhjkAG3cB1aEi8VIcJXD7Ah13e3x6fn5YVu36T6KFXXL5LiABZXS+MB0ttkjU9HAUXKlYFeL3TkYwqNCYbLoYzSrbFYcTO3T0kd3V0rDAP1QU84hbJS0rN9melhvrOxOgijyOARoICH/D6Zampx35cg8iqFj3RAl4o4ww5yEsl32iLPAKKltlx15u2zdyEF0PORapPS9UYAHOSO0oTpaF6c6woTYrbHco+gGlnGvysY98KVhZ8a3vrSZP3U1mN71knGwtwcIRd2/4pUjsTOueZBPQd4Mm9sHTmNcgFiaDdYh1jErkQXf0k3buuYmK6aCbx0BfYzEnapdBLEhyJJP5ILhNYm6HaMalEq+Kp8Nd5mB6CRh2eBsbdvDD7Wd7JOABNcpv8/jG1qnKcuI/E28S3yoaz2aWtVD5niaLmCRQCH/7OCmiW7jYLsKKN5553nISaOplkMWuq7dJbbGWVfR2ip6oU6krCt0OneVXRNqgmvsLzAFHe/WXjPOoph2Spb6uFYZlD5HwRefYM4QG6U1W9uaMU6AbO5sWZ1oZ8WEZOSLoJYRpmetvK5onHK+eGnGfghtw3zHP7zHQiac4Wo9u9GG83AvQkoFsMU7AT40DR36EydpSAtJqfsv3a88HnKfzEBqhWX+dCd3iJWcovsJDZ98BTFVS0d3RvXSpRqASG17aKK7VrYe23eDkaHqUtTIGrWbTy5WXAPCeyopl1Lrq6UMFlvBixBEwPJO3i4Yw+TLtpmetbcpzyTwX020IZDzs2lu2Wc2Oy4z0xEEYa08ZRasshAynfHQXubuLpGBhMi/sGKOjCodhwcjkRkx5Y5bEL3gBZduCMTJh1ozhbU4PJfYyQDCqkFkooFdfBjksUgP16LfWeGGF25QSdgLOboi8rdTd6UPIC0/ahmERRjuKoMa/YYJdTfFUcZRKmZVMVNXlfNZ9uBbsgqG1U/sDuMbRVFLVx0Di+6rLcz5TIapqw81rUvLSG/1W+Mw5pJP5+ZGkTz+3iym/Iw4fGAPmazU5wrbLlQbpxwM98KJhENW5h463/iz4IskEP1uiVw5WEv1RVBC4fMQrLW3QZ5ygVJ9flfpTFVgk+BKV7PSo4ZXoFTV8eU44Yy4n+Jg6tQljsMGICv5qQdfhV3YpQzhTL6eLj6at7UPBrAWOjXQM1RVU3UblrJ49mDFCwnf0JqOmY1HIFZljR/n70zYf6AKxB8QLBuQRSx92uJAdaiUfESBPq3b74feWoEZvlW21O193kOvgjZZc8mVjZV4+nM9WBtsHflSLG2XiXPcb06DhGyS6q33jfNjgDTCtfnxUbnLG5FdOgknidJX2dPzHZcCBipZ5M3+Nhuh/rHEuRxvqhwC2IBh7rQbubrOPAchTOPpJcb8l/8tO9uDRYFYPjHV2GB//VCE1uIz5le2flQIsfwMm5m8FumvqIRoVGiUufahHa6/rXn2cBH7a+JlTLpWpBE+ekSbAAzpbtVDKTklFgv3JieHmSUXLuIwhwsgvGy17iJR8HhjAvZmtWjZ3qwVvcpeFoRQ5sHmnNu3ZibAXnr2ZCLxuc/oOdCQi8Q0wQSuZecxmOrhNvnWrZDGDSKkUwwkHI04KLyUR37b/6SsMXbQ0ImGieMYiVH+nhGpMPgeTqnjiNn/0ZiASSYRTt3KYYJZfx+GbsHIS0zWZa5DyqDn0WoIIvbQ710d4o7EEXWBBM50CzcQsY3HFtOfJpTg/3BESoapLVYDM0ksAoAI5RKqVzgRCqAEYZBEW29ES+XwVdykUrhzQGFhtMOxGDXz9rFQjAwNcXLJeV4uKd/QtXfRieI4g3i9aR/OitJbrStkFsojAUw3rscappq3Zyfr87LEzlYMkOwuprUepKTkVOs4R5RS8uzWzlWTSrnRfrGtXWk52yW3mpk5JdFFAG8NgVj2nVezHe95na4r5cQ3VrYyWgjaFqgdoO5v+hTMpMJ9u0MHZi2xqyXDrSw6eUee/eXLbX/95s2+w7SFhvpWqyi+IoS78vSYUmvf7Mmdh5gwpVLylAvVK+HPAb+IEPuAmipX1ZCupSyEd044heXXGfUwTnVT8WQOUWGL9dEVQtOl2paqOELSaCs233ihSRTrb1JLWy/C83jvtLmfaPV4LXRFmrpVtA31RrV2ijGEIvOYtLsGuUs/1/tXFuvtCvqp6D4NIP6tnJSvtzpPkLyFtOw2PPpsJUydKdcbd45QJbpzhlCuy1btJQlqFaDHy7bukio9FVMxDlR4NPFIVaplMAEgyi+NLOF8JR32H6wKSbcWB3+EQs45CwO0w1tN08m7YeXs3WB57FOUe1UifY76ukZuNQEAid0FiRyRQ3WmbYUae5nrtD1qSs64tHXAB4o0hon/TBpXzju4nJ2rt9uXOdCDhGLHY2rRTIX6aMVAx9wuSKSCvC4ePeQPxEM0HknfY5m7QvJx+33vTxWoZepsopkbH0o15JFqIKH2CmcjiYiILaAan1HKrY7k9JWLfFun7NPAmb3slvGXKBE29vAlxcBasy1ra70VYUIkzdMCvafihpZiyeWT5IojwmgmF8ZVU5eSvhhgynjoEZ7kv3S/4gTPIVsZJgJhpg0+/EcdBCSl2pqzmIcybMbYBUxmK+uFcvEA7YYfclrXRDUprLMZxWzdXup7QWchc6FWtyNr022OqRG4Epu7a31xXWRjSeTMvDZsBqEiM2jgPJxybZqtQai3sZ4JADGECJ83/DdmQHHb4tTNtT+d7++P+90eYkmqeiaZgnVGaGO8d9YzYCm9JOcx5YwJrA0jlFLjr72HFx5RZkkEYAUgRoSa5YBYI/OkeEBE4SYYDA9hBIbvsC0pcxjnBXh5Lexo22p4V1HpvC592hMM61GIsVbsb1IOyTTTPypELtumu7Dcdbnk9Yta+SpXhSNOza2RvK8Fs6sfL8WkM3AiFYEzOH7ok4ob/yQA9TztHpsTswn/Z4/vzr3mBDjQTXksKaKEbzQEvqm1wOxYsav/JQnSBcNRMZRo7FS+wk2RxU4yT3PwNpbbupawfTt9hYryRu7zf3f/xCReAmYQMzq6JhDAbna4mZr3TcB8LH4X+wefxYx2y/Pb+zdRZwrP0RscpXbOIU0Qx5v6fJHE2J9La1PNcnE1IZKljPV1rLoxlW+HMBmd5R0Hz6Vb609gg83KR4rK+xkdeNVJdCTEqOW7tUhNsOZnJu+t7cpVAUEWvgfejv0FqIETvgWtTasV7/fmOcCgNu7+uGgC9YH3xKr1GMzSO0g1XKsdfFxCVObtxnTNGc0722NMCR0eeTOMBPSrI3perqJ/ihEtr21Ut2q3zuv9piwYmZexlttIa2NeB7ahbNavQIntJCKMtc/dyzhOPvmjguvSmk+3iQtsmYZJGIQmavpzHOjxSmlkLkkGHWsET5oDsfcTwMvhFpuZvnG5tDm+gIpEZRM2Oikm6/vmsLC3XosL64VOU/cbVEwpTDK4wrBiSaMv3XYHVRSQoJibmoRS0iSt6pxnAN+5sxYUTatn2nu0UCgoNlMdim/ke6cdE9bMWtBNbqI/wqT8lu6PWN7aZHWRQTddYo2mJ6eGK/oCZG2Ap47W3Y+CaSY9YWhdI6BxZzZDtcZeqlw6KHoN1u2wfFttotF608H3h7gAaOCpAfOsewcl8SzImSIyz3qD+j1gIhOQKUuyh/ZL4O51CF/+581X+FMS39UEyr/5oT7CS4i1JIotcAL/VYCDnZlk/NLqN9652O+C0UoI0dJhmuNwfgrb3qZUdIIzLToDDfvstJ4D+KS/KBylncNkOTg7z+XQkhK9SpbPRV7Oba8X2tzJaS8PPjgf/b3N7D6+GEvVqZg1cV7gFX3C8FpJlc1HorEgc88A/ZXoJo4mMFV02x1J6w0rLBRbaB1tKiyvDXVuW+5qpzI/auUUhIFRONf9tXeSD/ztZNdkwtT1+bxGygn1Z2qIQAuCiOsmJqJ5Lq3Xa+mqZPBRvYVnbvyyVPM55t3UTuolZ1Npt+dGEe3aCmHO34O+Dr4NTdQSC0Q7N2LClP/f/ZkptXczM6/etRaEslRr23Hnb+bfpyGiKepAvMWF8/gE85rTd95LGKOORgLAmZoq7Em++QxujdPXS8VYj/MpIpj7B+DEwGJWlcZoX9YWGeexG4Y+uRCbeRq3h9dvoRbiryyteVtoDL1bSXAzUSYYjikDLZviUEah/iIS7ZzxttbmAgCjhpISwDPIuNQhOi2MBxqnZjZMM4RLDb5wPt6csR/H/w9f8nhEE1nk8PaSQWENsm8aXOa+m7pg9Lv61pfbIaqQtuOTtmkaWnZjBcCzzvqFQ+0nRcFfasy+yPsJ6aV1hQuY8eVVoHYuNaHmdD9YKxChUvObXD5O5Gx00LI/XsQ4USID0aZFXPxBs4vK2K7PEJuyXrIIDG0nwnXTNI1DkqiMEXbIe3jYKYoIZVnP0g0gszMh6ztPK1yHbiAO/uw2OZcBisrbBAFR9N0/vWxTyp/65mSe6sscR1r9YG1tCiTrs4DTM1bncZUHTUx869N4SPa4YUukUL9m5KvSaq0x6y7BB4O1WxNCCkaflPnhmXIxcCHwRknt39s3VmD9JLgebr477o3suRMCObukDvYWhNmplN73+14Jio+zWJCK34qz79JUxL7xScVmHAdXpJLFDCBi1oX0trDn50/Hvo9cGgcq27efH05D0huUsilTzvwJ6almOMGZB2zGBwY+bgAxwXAdIykEH9duVdRcIcI0Frt5x0+uF1iKKLufBAlBFSLcSbOdPPsAt2g6mr9kC2/3AFrmB93f6EpbH5yrscNDmrrYp2Zo+n4q2FabSABQUxRi05isT42/PVnbR8kw1xDN1NigcVlqJKRpRqWCwqi2q3wmFiC+FcQNAtu2gqB30RcQnOfb50ZsG0sODn4XakibgPoBf0Ut2XQKqEIFcKssn6op/IbtMMWl8uPz02fmfj19uxrCXLfdDUnBXEXvI7eBsTTeKb3hu8AllXSucG6REmAzB0amWDG/sorQrEgaZXRVKYyhk0PRVw6/ejvrrTHebTPpM+rdcfDyln1ppuTO999GEfnGINHNscCbq5e6I5zkX3ZhTgxsW/zOUeu2lbSsqFVhG278WdMHBtaqbFKF32xao0Jbl9JESrnyDLV1Q9cJVsMs/rtt5wD6mG4sCapXVb0bEQzdk062nkKD0zffg2AwYQ0ntuv7ue0v3jqlEFcpLApey208Ar34oBrylKtrPvCnwjX+nh9JSvNSa0y2SZ1DZ1FINGnGrBF9o/7fx0wQ22B4xymtV53192KtckoUZqScE2WEqBSpfX4QLt1LnaqqDV2ddj8PSivrEdHVynrntBBax+hTu7+cp9DnzMhWxg3MAAV3mTDFkKg0igqWHcER82qZUaWKRy0xXedJS6E4354LN6FSCYqZy0MgNVwKykTHQSKBMmIa786d2TTdsNeJRff2HKJDjUeNGBpho5VMlcspQw4pAnFfhKZcR2/gxz3trI1eCPaeYQFhtc9yVJR2S6HBZcZ4gcmMIZ991g+eMVyBGjPG1gyD6BA66duZc4XAL0NXU95e26M5q9CVhfEU8koRGAoL5rbjyVW4gP3cXDbxkC2v8kXUNG2NFSI3qdAw7YhzHQZwkHzAqAwt4+I/3d4ajV6/9Kv8zfk4R+EV6GXJay40ghsCQapChXXK7xmYeuuZce/Vy/FsGGwLYNOvlNwpHWZGQzozk6CVdcEoZmrNpZIIo1wKZS9bzXGlH7D9sP+JO40CQMxEXh79PiWxh16Ou8EEHzlH6+GC6hAtuQpbKzRVrXNHbHzA/jNzBUekQXy5OD9OzilEmLibOHucO6fpygiRM+etzfeejOBYZ5rReZLJ2b9IRxlBYccloqvADS419MQ07KadXkGM6BLFbosidXLNie4lzz6rm1A3ForqbOhKPZQyTZyNDqTEJQEfkzpaNfodkgouhM1mysfkFduEwnXQmqG3J8Q+Coa5xagqhhBel4WUMR4fUEGQfnwZrB85Tlu+hY9tWNltGO3GUTHAOZt24UhFtPWnTakyUkaYwWoptV0TOvCQE5wNoqn51mwdPy3htxPyWEJ/+XzZJZsar0nppI3JOAhC3FxB6B0DxcXpSU3rtbX6Fj2wcbGW+BmsQF6pjlthSiZCG/SElBack/lxUXaafbMOJl32XuCVTmDN1EeaguQBKVx9bBveT4R8Y5/eRumQ4ROnWDNmLKmzVHEqk/pIM20lLFBG8rGolZ9VmUTyvhBCbu3VAsYupaIuoS+lLIhBLg8aN/Wtac7Zb6neaW3ETLpeP530VE5CIODWuWjt6FBzRE617B8v43z/fBYYo77DQ7+7P0/uIp2PPz/PjqFsHoC/QZ5ljw2WCL3bm7VY9xUuFHT3lkh7wuHH4Edt+k7+OSffy9kKQDvAxcHBw+YvoaG6SZfv9UWLlT/DgZ964XfWD0kbfAk1TiMb/Ajl9U2F/d/Df17Ap6lI+jjqog7/4iu1EzwgSmzNIU4N8D6+E0ohua/bFVT/3JhEtVtSXhfyFlbkAEUWqEiFSBR+RH4bPyS/iRMhZGIxJS1foyGImV2REo83SIeK3GJiZwqpz5P++2AP52rhMyG2fgvIlLQyk0qTZUmOsiQkyzkoI/u+iCAyJk6/tDxmLOQSB3IPV2SFI3kTQyEZdtiGe2uXv37aJFwZHOxXfLC3xaHY52pP+MHxl166uUpvN84fYRt8N7i9if5s4TI+tkeZPVJqgIwOPPf2aiU8iA8e5/llb/x9QGL463LluebE9cuXmP1wdfQP5sLKYPR0sxxbiU1UvQwHtOQeDPkSR3IXNSkg0uBgr0hJhbEInDvThjpWBSA5R0ceIRG0XS77iiFMcZm9VbgWzueyw5zm5PUcJwdjFZiJ2gRvuCUpISfLx7kr4fsNpOKFztzECwffa2n3fgUR7yu2WnAF81hC2wCQz8DJN/aJArx4XOoF+SdHXAIJM1kSjpY/9Fv8vIFX5BGG4qMm3l8WXzSKpzOpDq/LuhX2nK0WkzKh9/HjfAv5wH4Rv7xnfB5XD+WisaWSZiXrNwTs7eO718fOLvbpdzCQdyb4wfJnkrromF/s+I/ZdALeoml/5o4GJC7tHyn4YPnzJwr5JTTyk56w5dnhGwdNk0J+eZLuLy+qORSYYuLvL+dblyJTxC7+UTf3u4X5oXby80LuYSCXkOSIvuTj1fc4RvG/QzMC+ngAaojx0EcS0IYYRgZ96XPWK9UxWoOf9n+Hx2ffnhfRxwzLlse/6/8In33/3EK//zF82X9jgX+l5FderH7LDyWaBAWPrckp+WmNoy++qmQXnlrzh4/Bf4+sU+MJesBTUiZ3Py3PSbu7ahHZnA9jAdJKTd69muKE+3+oZvr18tN98ONjquuhtxaM/MFSvjgPw7kP3v7ZwBf3XN0Ha8Zov5gVtd4f5K/uw0iqNXFFTy4hg0/4c7xfDNV1tb+7UM7yTkdkont7mfK+hE0D1yTgiiwTi275HWTyNPHiiKATr+7hIa7JuxjJscIrC+r4KVSxOcinTmhlZP/EGBY5egbidTj88bdT9wY3jHmUpll8daYmrmLzRCzLD3Io6//q0yckpt3y40Sjlz87aX9tuVTR0Bge5hdL6yzvwNnyjXxTwvsNEHkbmryDCXkTilzamGAfSLGXR+houzU8ldESw3BN4uWPfY+bHduO/eE3WGMsTVRMxkijfQFwlSpQ3Rr1txW6QTlG/XPAcR+uah/+n5s8WwYLQx2O4kC1/Kno8Z06VpObf2eB4lW1djSGzs0X1cQeJHy1nGUo4aSBF2SF52SBM3l/Ud1t/Q0NSBsM+8FsvJl3qlW/ws2EYkbF5raQz3GyPu3IAjvCIzgFj78Bq4+Bf8fB98OzxSf6o4X7cRzO38XENeXrsnUKinDfCxDL+d73LnijdESdP3wExfymi63H+anz103G/d0uTD7iTjtn1P7fbrlnR+/MvbeN8lJe+jHnPXJcFTt1IwGY4MsrgNTGbYsftiuI/Un+1nOOwu/CtrBYjHqCbQAeHeyGMxiZh+BCLDUrXqThF7rAkhFJHSF3iCfyM/JW0bWi0sq89a62UgwbJ8ipQmAgJnlQR9brwgpHTvm9Q9YHshgii1OEfiLEKUJPCT0RIkWIRZum9C5pH0ljdC3+aW4XJkWX2i36+O4rG6pmYPtFC0iCrtXJLvqAXWRA750Iok8p8amKxy7Jz4T3qWJ5jaMdbRp56WjTwhOurysVo1bPGb1Ef4JP2qF+udF5Ut7kaks7D/xSljXJn72ss0nAy3xpk4D3daXmqEhPaW1zxG1tNuLLb3myNCyu6J5A2h9RGo+QruRIAyNJ1v5EJ0/Kk+hJ+tBhEh0lZl76Q2QGFy6Ut88oHCmuPE9GKWT9sM/N8Gafm9FOKNFIC6u1vQQ0mI0t7gkQ1hG5TeScCBykMi6gMFE1nO9xhS+WG98K7Cy/emBiN26qxQYo32z6jTrl4eADZ5loqr4sbPvX1Qb1fVj+QX4kUuE2cWe8E+OIKO7qyOrxMFvyO5EFRdY9ssiRdUUWKrIuhJAIPSBEFaEbQpgI/Zk0niPtlDR4pH1PGvtAl5zbZjbYbG7raOCXdILL9hMjdJShofJpN4vw0UaYjEQaqDbTJb+fiXCOyDUiiIj8QITDEe1hO6rddR8CH/W6e74RG7aguzC6ywZU4psDXrZ8LjVpg0A4tIDG0K20MpxwZZVyRNYTWaTQntNiHTdhNUKEPhJiDPEcj7c7rkAn/ZmmTpulMjnH/62A0701PeOhCt9JmdSZBRZrElkKUKNJbfTIy1J1KpSreOEyyIXWQqKf/ueiG832sS038JWnfu57JEzIScb1hkshCtcG7H9JBBcNpl5U9Otvvl1eW1KqJy5YsWTs39W/sI+Esrds1sZVkd6yGXj1gNvK/5KFtFGif71IC5EetqkSDog6hSIU2JS3ha5PGIZhaGmhU7TmHn1YyEKWr1YkQWWcJAczmWwDB7etAc8Zg1MnMUUkFmCFL8rGtwL3itEKUziAqZ/9rnoJZRCsnGBBU4aOlVr8HI6jG2zPkXjbW4znXKNdNK2y2yp1ha92+Mkv+aYnYj4ZMHmN/C039aDzSi6OQ29067CGB7X4k4LlnlRYm6M25ZJ3GnUXyQhciCps93nX2rGxd2MTrniWLNeyz2Tnt96yS+F8IMAAqLlwAV5UydsCeebNw2vM7PaJzXgC2XzShXBw2+f7vTNYu/ZalI87e5M6z+4eoiLDe/itejys47KxxLN66Nsl/E9OJZU8lOu+nME8vasZ/KtwYuDTvNAv8qL8YnjFV+GVBlA8viv56BXWPNrnNsYAK8PsVqFwcADZI35LBoqu7DLstpb7Zx8VKqgm92OovopUxcJvq5B7f2xQluaUjdd6N6Gy/LHjrrsxReftQtVS8Ln1fSiLr7B1nPaej7rb9sJzNaYQ/DOf9sFR/a4FbNcR3JijrnUgJ5ttbanAC41/qZkbc1ESHMzXns2K0Hw/mFwFJPV27rK63gSta9IGr6rxIrWgPNoBysKUcroDUxf/W+qe5b3JP5Pawr9aOt5OGN7Yqeb7F0y2aqViZTdWvX662Uxav9GGXRW4KZfdcVtXilBtrExotsHzsn4xVVapcCNbShKmMhvWmCft3Nmdjbw9gVebJ4p6VyT4K+/L9xZoKQqJck0N+K2aUFc586rnCauCBWkI9apssMzX8fOMHWQIyScxzC43v2mW30kNMajaqvOWzcCrZrBP9pBOXtS++jjp4Kxv5GuKPOz2IFtKxwzQB78kpa1CI6ZxzaY1Ip2i5Ex5WwNMWrQMbj8MqHHi7oGwPRHVLHUknZ5KXUizicPoxgrfweolmrIIUGcN1hTkFogMmm2OqKYdsGoS8rm/hrDFAqa5dHEu1/5qqqGGBRj59tDzXsYJgVTYOZgIyQ6WBC1IP+YOfrI/Dc0WyDbWOna82TbsCt/m/H0rNqS4dR0o/BFj6DKDcromRBjgBNu5slMkr3JpzXaVAaOzISfjSsw2lS3l4SeU7Wo3W8Mo2BntJ3q8IlV/5kZFCkLW1SsWAXmNcJ3bIgu5kp/B3MReTQlxAlpJtbpk/qScdJh7OfRdSTfuv/43G1ypTanrCFIpAFiVf+45Lb97z9UsiTDgUb2tD3Zmjvt100elTHd+2L6M9GFBu+pp22JINztrhaET1lCCdufh467iKOPAulYcRC0OqgsDYb3FNktb4n3JU2rN6Ub9zs1+qKTR3wvr/d96cOynn3vLaxnGVY+/sl/Q4azfTE4GzQM/I3+zgaXfAGL+86dm9eeg7go/GSFKzjdfWyCOL91b/y1bfhKFkZ/Sw8Bk+SDF18uDn4yv3dxkZAmthlg+RvZ/CVyRpfBXoxl21Ty+Vlaq8G4fZj6XMam6NBtfzev1Gl1J6wEteYQjWWEgF7giZ9iTcx35FHQFrKArXwVd3Cro0lUBU8KRiJKHetGOrf8N6+UnC8CXxRcX3/74Ei6EF4A1ILn/oFUNvzEs+8jesk/9H4Hb/1fZC13Nja0mVaMEVuAZtuz6y6YJ2qIvsuh1i/4wiz/L+C/Rn4v++LOou5eY8OXjXJXwswYc+VLuKTBMSITP8wdYX1/sdmD79V4DkvsP+hLQQFwe8srIAo4MkAa+nLpMW30koeqjmbz/K6z6GKbp/w7S/mBa4eWqL0E05MDLcm63B7xB1jgjF1iRM7umqJ7uqpxfi7wPs0xEkpPepoU6jYOPatcfFNVBSH+09uofNK9qEHuXOL4Jn+TbRfhuAy/IB4lwG3+h0h7gFkdaCCStblJ59PcCm3r0nn09tcL9dYzUecx/842czOMi/KiBQX4du74G4F94/HpwiLDXAcYyBPjP1Mxq2zZeC6VJ8Sci5+WTD/rfem3bVSA+PYTM2INq+3Zsbd/qpmtAHiTIFZrl1/lmEX7eAJFPoclPQZEv00bAT5Eansw24xp+lwd4+TRMfbq/g8+ggjMZe/yD6qllpaqrQ8ogojd5fQNvksRlXJ5ffg9CXi4oED3VVTp5M1azsVI4l2kFMRUzQCQxIez9uXBRNWsbUW9IqFDAeqYCTcvWJyaCf1drjRYAEegEdCvCo+BKZxgBIOkq52JTLC4c9vePcBgO/dfOB3ozsLa1SOmnDdEGxrXATfdQhPs28fYbURzsLG0b1ej0kYt4CJ0tZoCf534AcvWvHiq1lMXyiivq0AEZa0a43H937165fMd9XGjNyHqn8usHVWqiF4Ddx2p92nXqOf4i+eDyfa/+gL1bFEZQ3TOWgx2gRSIWkzm7P8uP7PlgtPntkVI6vb6+PF2eaeL1q3fzz361tJf5yta7TAJdC6+fY+OsLukoUcLkidG9YfSCxw5OKSy3H5GEd2n1pGUu+qvSrc2MrdxIh1pX+1Tlxec28arEKD/q7CMBKI5xLlq1nklxUJBSdVWZ52W9XKcM1Ab2OaiMEVgJBp95q421likGVuP+qO15t6W4Upt7yrW98Eq7TPJFLvQvR1Jickf91sq5tvsa/9EXYNo7vh+9unmk3PiadOuVB3HD+XwHWpK795tf3P5Hpbn/KrpYf+r5MRG6Vjf5iysf2BdnPAtU/j+9mQ+Z2rCGcZaftF+8HjYbTTtbsg/A+D/fVYPByMPQGzVrP+1G9qOFdaxZevfPhRxkPWNtOEEI7a7fiHsWjufLGLo5fDy/Z11D/eiHLX5/azpu9d9Jw8tHC8HzaP7buVnK8enC4Pj6I7DyZZtag2D1J/fdX/1j3aB2j4IFACTZ+oPWa17+Kvs7SJS+hbs+/Mz8Gpb21b1J0Si5ba7sOQBABgTAA7L/V1iNuX6txEMBs0m0aCqa3AjJffT6InmJ1UP5HfXGen4BRSDIr5S0uuMNXtcixool5OLc36/YAzOtMH8EY5BZBW9indQhyHxX0pKUpNrBEdxfQ/QXssLe4HJUZLRG0lobWVHmizEpAsxaZHlDT6gkTRucsxRPXSJY3eBOF9pxMmqOm14wSadbrSQx8kN3tXgIwxByAUWO5eoSIvEsEImu37zCJ2RsqJ88326mF18ib3ZKb3+ZvYyY7bjuGaHHlNqT/ucWayHNGsPRyo/iWISLpyIexECyR9FTkWb7v3GjwJOQoDSJwFRGKMXpdTfSh6xIpASR8D6fAvBilivOizg/m1AOiwtIBDPB55W1+UqRe9KsZciDF30aIdgpClYyX0nqe1HiI4sjtbVMfKQZWeJ0fUQvL4gqgeA2jD2Qxkj9V9d8QGI9hkWp0jjKz6bX5257DMDAc+D30fEAHQN0v0zXwYwPgMFVol9hSud3YL1w0/ASFxfM0o9RILing1XBQBBmnAK0qxKd3D3v04c4fq7jA/9zPWEk4KKWhhuf0Ys6CEF8nC7qcVZ8vidof81YZshqFwLBsoj+HI0UIvAJPHEB535O61Zk9eZRHnMI+ivLi8lsyMMnPHOl43uwM2j+QQouJnX+13mfrim3lis+tXDShPL178jeqa2oNX+1X8jAcB39HX3uDhN1O8jCXES0JPOK4YwVgJ+/S35rdVlsEqziarC8Rpo/wVoNhdHp94DZDlKH+2xFHqefYle0O/QapxUUqCsuaz656gI2Gpswchmbv5ISK85Aztamv+mPMxRi2r8aOu9ar+vDkJthrFK/PnYYkZZd7jUDnO94y5nJejY84wq9VLYFzG2uLB5sa/ss6LVYZi+R8jKHqRYxLTM+rWltsxmZuVImJovpxpkz4+1M33162BhYy7lDupsGPdLKWxSL+CwjDnXFQBxmq3976ue2vyVDWC27hLUAuT2EpbK+3a4vULvkEyO0SjDTuTaBR58a973ok+W+Qp89E0efSVNFn1Zjc5LWeMwiwKz69BoZfYqNzamafnF+6A8fElmexgXZOwNqbaQCM5LVzE48c8oZyVPgbHWMg5j0QooyhJHBZWJrJEtyyIy/Kjm3RZEEos/EL4c2sb4yEVDt8hUFHj3x/uttIBPj7SDwapTwgfqGrCbyYvTOvFECe7Ti//RNxxO0+hHDepPOCebdgLyKxUbsrv2nvhgB/m43g8VxCo3JI+qFauOBuo81KFoqQNYx9KnWKyg/4aaq5IJ2EjWrOnyk3ltdBql5V2GhwF016aZvluxTopjKl02MaCEOcRgBA+1mYygBWYQ/4B8UzXnGhTAKWSSsuXiCqrtcPbWL909srtJ+KJjIpw5iWE/WHDGIiBZQ0x11H/1xhR8IiS4urLKYvF5fSsSkEJbIkk3zkwaCYUE73bpc2y/OWIaVMZRIMTiJX2MNQRZJ2pZo0dlmLgW/oMcORf7eKCPTE3T7iUYpn2cZX4fs3VY/3Nfw1s25j+kErXuiUctHM9vbNCHZbUvP9jWvGzTrIqIDoXxGNaMYreapafuov/sksHG88vyFbS3Nx6/4VFZ3GBXnr8/rKshmuB+45DFdaoHXnYdSyvj6PRXjwAvx0JSn2xvafEYrX3kayEYbRKLZf+ugkYevsjDhOxQEWPfIv8rk5HmCsCrVKB4PrYNbIb59g9ESFLHivYLvazOKDBvwApaoCz9vcgZQ88IfTfgzaEr/z4hu7Waj5Ic9MWO6nN9PSNVrdNhmoUv4nzaiR7CIHhuv0mzyRM+1jmCszpjR93UJJP3X+0Z1xx8viUumdTg/Q2949QVJu0uCt+WFCQFeYmpK0PdsZWgwvQZ/3o4xQFFUjNdEK1jZmhkM5a6ggXs+G5GE++nbsQooF0UpDJWpy5acY2idX/i3EghBkbkRfu5J7yuBZ72Z4HmvzU0lSxpSWH2TDLNm6clOpWtStMpPcwKe1wAAX+qM2rEP6bOZsY9n1CkBQtTXt5zT+RMbRo5+8ZrXC+z/0P4PIAP9Ef3gD+lPKTItJkeXsPyvIC8gQC4NAJgVPd9DGAhB1BsYilQYBFmEGhRxiA0OdrAMhpnR0xSs1F0IAeBLhTG03l8QbutDCFvLYoMHplSGAGgCjQawYGGIgMAhud459KtlK0aiLHreOiX1bDxRVEf7ACLy9ddeDZWZEXy0pJX7Yi8WsH7TPBjwquRYJrIPOda9pN/ykR7ZiBGahx5OhV8HFnp66h9OWLK1d4fiqW4dul9LydL0pCOcerUYn/IhH999n9SYisX+WHwY2MR9td/BStJ9OL87y+Rib48XZENYWbSGwfkhj3wKxtywMaFGSU4e3Z0k57RtYzxvsosacH2Mtxs+tpzVrPO6+iGarwWTMqymv2EttXnlTLvvcB2MzzbrT9lUirz7f3qay2K12R1Oudwenl7ePr5Ozi6ubu4eIk+xRKo5zwzaTYkILzsRXgdNz44XgEqt0er0BqPJbLHa7A4vcAQShcZgccjOeeMjJ2i9D5uYsn7bllbnOBtbO3tHVOvkzIkKeKbCYEgFTVPIYb5AKHIRW0HKaEoRTSmsabXWaNlPfygMPoMsADAECoMjkCh0nzioXeEwF4cf8DeRRKaAmwK/adVksXlOl+bxBUKRWCKVyRVMp/W1RquL0mhy/ejAifrNrdEZTBabwxVutjCSD84lnK1Wlw/eizlbSc77gaDpO5Bxl8E7wWS2WG12h9Pl9nh9fJ2QU6ku6i9ZD5GnWCKVyRUQrERQDCdIimZYjheASq3R6vQGo8lssdpEUVVM1KVSaAwW58rIGE8gknRSR6Zm5nY6SytrG1s7ewdHJ2cKlcaYunSTxeZweXyBUOQilhimbp2DkMJQtb7R6vR8qQKiVB0PQ6Aw+HszhcZopz7z2sbWVRXUU2eSyBQqjS6azSxXeVUtXyC1ul9srKpqqG7f6vQGatX6k7MPmozqoMkCV1V5VOsDoQg0V7USWF11fxaiIFIdrDW+q/2UvypklUx1/O6wSbKaah8orv7/mIQyrp9mYrBYbbI7nC63x+vzOzm7uLq5e4g8xRKpTK6AYCWCYjhBUjTDcrwAVGqNVqc3GE1mi9Vmd3iBI5AoNAaLc2VkjCcQSWQTUzNzC0sraxtbO3sHRydnCpVGZzBZbA6XxxcIRS5iiVQmByGFUqXWaHV6g8/HUaAFgBEUwwmSohl2uVpvtrv9geMFUZIVVdMN07Id1/ODMIqTNMuLsqqbtuuHcZqPp/OHphumZTsu8PwgjGCMEkwo40KmWV6UVd203UX1wzjNy7rtx5ZyqdCQWNR8PwYdIyhARRpJZzBZbA6X5+Ts4urm7iHyFEukMrkCgpUIiuEESdEMy/ECUKk1Wp3eYDSZLVab3eEFjkCi0BgszpWRMZ5AJJFNTM3MLSytrG1s7ewdHJ2cKVQancFksTlcHl8gFLmIJVKZHIQUSpVao9XpDT6DLAAwBAqDI5AoNAZraWVtY2tn74DDE4gkMoVKozOYLDaHy+MLhCKxRCqTK5Qq4NX/CDQYTWZHJ2cfNDqDyWJzuACPLxCKQDEkgREUwwlSKpMrlCq1RqtzofQGo8lssdrsDpskKyrQIMKEMq4/bxMsWBEQkZBRUNHQMbBhx4HzdL5cb/dH9IyTNMsLhEtCGRdSaWOdD1DVTdv1wzjNEK3/k3k/XnCCpGiG5a5GY14QJXkync0Xy9V6s93tD8fTWVE13TAt23E9PwijS5ykWQ5RUVZ103b98BlaABhBMZwgKZphl6v1ZrvbHzheECVZUTXdMC3bcT0/CKM4SbO8KKu6abt+GKf5eDp/aLphWrbjAs8P/kPCCMYowYQyLmSa5UVZ1U3bXVQ/jNO8rNt+bCmXCg2JRc27sjIsYlWbaXc4XW6P13c6X663+yN6xkma5QXCJaGMC6m0sc4HqOqm7fphnOZl3fbjBV+0o8dIRjitdjk/wntibcB/SgiKj1uIvnDMivM+oe//vGhO+jn4UWUuPhW8xdaN7dmJk87gi75wJHf2llJ7gf7TpFs8dM2FAyLUtQqG5Ic2XJUQpQLexS1deOFFw/jTZcLkeFQxWp6IQ1YJCSkmELPaS8vtRaSkcHJyciQlZW/SJS60UEBSAJOI7eylVSI04Xzw1usjv/6TeeOa17+HMhm+ERa0MkMZZnghVU6mAsEVEzAiqyI5tM0puCPndtrCVGERXUiDdQR/wPWFQ2nFsKho5TCtcZe9TCIWt2gFP8nTHg9aqAKJoZhwW6/GSy98C4fgguR2WlGqsJBsmvjx7fj44/t/1UUIC48STItYhdSNSVLbkyRess9JTb2BHQ/wE3kMH0wC/oNf4uuo3U/dewudJ7cBQIQJZVxU9gEilDGm9h9yNx/f//2QwhSlOCUpTVnKU0EJZhOQopSkNGWBR7dOKi6P0Bcegr1W9DBwX8SJurH5CZQEP6G/kl4uAPOk9U8RIqOBcUh2W3mCvE3+DI3cT6A/0WsLyWFc2qV7Oahv88dTYn5TzMtm92rbOmn3TFfjN4ewbMuc86/l26aIZVkW4oBl0xwEAQhomKhDVutlMupG6uZ5I1gGJcllXwG9qwCCH3GiMpAOTOxYIbzzv/+//8hcnkv+UBDlW/1Bhw+2n/T9++uX7c+vfz/UzTZKRnErK847uiEimAJX/TQm5A3Yo6QE6LrLe7f/Sqwd3vl4DLMiVE0nBjUtZoNX9E4yy71ZHkUaejQzaOSq56h8MPdFB77O3Zk40guaaekdh6q1Xw0pV/5LAPqzWCyX9WzywLjj3Li60CbYNiKmZ5T6nLzeWZThwZGjZni273ayZOWcIpHXA7QCHuDrNQ37OdYa+9D4BXVI5G1/z0S9FjLrSaCKhW0fTW8vl9H5n8sm/qAVykAWQrCS31Ful/UAz+Z8+s2iF6b6GYapF35d3mP9xfKb9vpVRV4V19Uu0g8EYg2K9AqXoc6K8yAo+FSrM8pW7mRkxbvDqGv7QdPlpjUZoMUxQUtuGIT3xXvpiMOMDiKmZxJp88+2+3JQv87DzEjbbUP0BxrZ1bpkrcL0iyY6aDpUhojoYirx/zKVH0Due7wezRw7yWg5ml1mp3ZzX98ms5yslFPY6m9eL3puXDS/8p+B8pXrhmohc0Mh2OfSK3ymANXZtETpNU7j9xVnaLqVVte+FkDYk1lumcxXPSj1QdL2Nm8Y9fcR2VRmkIUnGeriaZ4yjYI2nNag7cQGAlOjq+orRaJ4jPngRXj7gnNvQSApYiGIvITmtP6b60ek2qsce8IW23E33gOXPO9RikLnlYfavEtlCqxbqOGOxB/7qC6QfqrD77Z/TQSd+LFChtyERp6Rq9VDnqIOp4kDPHoiMhgGs34CAyhP5HpJ8qwoEUQu16xSTy+NyXpTIX0WglxceJ9auZnWpoedL7hbz82AV5zNsUX72FJxWa0eO7IZIQ4ojABm9IHZWBTLUWwo7oW6vhzsjGL10DouGBZntck9tlbSWj2et3srTsYbJRrHGE+ilEi2ZKrvSQXi2ZwwvmruDJHql/6cg3copJbPU5crnAONWSuJkIiYhJSMnKI3rzmho7E/zNQbWY+v73MyYV1LJQcYUMCBBBpY4EFwXncSPCvV4xw2PQdGXtytbPysNIxMzCysbOwclNee8JNSOsqbMP5suu11u+CAP8buT/qhrgUgKu4o6jzpBICIMC6k0sZ6P92nE+A/i5sIXNqO6MTP/CSX4QARJpRxIZU21qvrADi9iBTVqwZjjDHGPrgCESZ09boLKOw2Lry6PdB6hno3egvChLLy3ae8Ytujrp0yFF3MLbQsMcozw9WfJVJpY726c8J+T6Ra3mYKCsKEMi7mr9IZTfVhUnP47FCyBaJ0zb4qaWrbYeLpidl6+7p3J3LWPBQvT8dUpUbaN3ZGvEroYx6ag7khCQdCY70FWKPqkupDSvCEh87fiSaHYpPV1fpTj/ScDuPVa3S7QSDCkR5C4GnpPdBDSxNy0/KtMj47N6scy43HazfbdEmLJYM2We+ISLZamyAUegAV7zsPGaItpuOYcCGVnitGTCsBKWteb9FSZnnMXpBg6Shsjfh+5WRVgmPvulSYnZo7coTxxD+oPoPHMF8wG7yiI8mKqunEoKZ1ssudACJMKONCKm2sV9cZIMKEMi6k0sZ6dV0AIkwo40IqbaxX1xUgwoQyLqTSxnp13QAiTCjjQiptrFfXHSDChDIuZFWLUMaFVNpYr64HQIQJZVxIpY316loBIkwo40IqbaxX1xMRJpRxIZU21qvrlWRF1XRiUNNiNnhFW5IVVdOJQU2L2eAVvZOsqJpODGpazAavaJKsqJpODGoxG7yiPcmKqunEoKbFbPCKjiTrxKCmxWzwU4S7GAAAAAAAAAAAAAAAAAAAAAAAAAAAALjglu4AESaUcSGVNtarawGIMKGMC6m0sV7dujMBAAAAAAAAAAAAAEC4KwEAAAAAAAAAAAAAAAAAAAAAAADgglvpSLKqE4OeZtzDOX/mFqvdE5MNa2M9iKZ2wTtlEwhDUArkgQIzT2Yd27CQRFMpaGAMM1Rkx3Zo8SyzB1g1zhM2XSJkqDhW76EglmdLUnj0mGZ7pTXzrTwj2CuF6VlGyfYOoyLR6TFNLKSQUJtsNRTIzHyV2hNgqnz3UxxP4Zm9RzhOy6zIrEJSaHg0SfGMTJe0+eJi36JUt1wkZKFhXb5dVkeOxNWjqftSUandXhPe2cmUVPXDVq5Ej47uhtsw36RpTO0xT+k5Fcz6z/uvRn9cq/37Hyr/5fOJ) format("woff2");
 unicode-range:U+0600-06FF,U+0750-077F,U+0870-0891,U+0897-08E1,U+08E3-08FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC}
@font-face{font-family:CyberArabic;src:local("Noto Naskh Arabic"),local("Noto Sans Arabic"),local("Noto Sans Arabic UI"),local(KacstNaskh),local("Segoe UI"),local(Tahoma);
 unicode-range:U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF}
@font-face{font-family:CyberTerm;src:local("JetBrains Mono"),local(Menlo),local(Consolas),local("DejaVu Sans Mono"),local(monospace)}
body{display:flex;flex-direction:column;background:#0c0c0c;color:#f3ede4;
 font-family:CyberVazir,CyberNaskh,CyberArabic,CyberTerm,ui-monospace,Menlo,Consolas,"Noto Naskh Arabic","Noto Sans Arabic",KacstNaskh,monospace;
 text-rendering:optimizeLegibility;-webkit-font-smoothing:antialiased}
#term{flex:1;overflow-y:auto;padding:14px 14px 10px;font-size:18.5px;line-height:1.9}
.logo{color:#d97757;font-size:15px;line-height:1.25;white-space:pre}
.hdr{display:flex;gap:14px;align-items:flex-start;margin-bottom:4px}
.hdr .meta{font-size:15px;line-height:1.5;color:#f3ede4;padding-top:2px}
.hdr .meta .dim{color:#a89c8d}
.hdr .meta b{color:#fff}
#modelrow{display:flex;align-items:center;gap:8px;margin:8px 0 2px;font-size:15px;color:#a89c8d}
#modelsel{flex:1;min-width:0;direction:ltr;text-align:left;background:#201c19;color:#f3ede4;
 border:1px solid #333;border-radius:6px;padding:7px 9px;font-size:15px;font-family:inherit}
.mbtn{background:#201c19;color:#d8cfc2;border:1px solid #333;border-radius:6px;
 padding:7px 11px;font-size:15px;font-family:inherit;cursor:pointer}
.line{display:flex;gap:9px;margin:10px 0;align-items:flex-start;animation:cyin .25s ease-out}
.mark{flex:none;width:22px;text-align:center;color:#d97757}
.body{flex:1;min-width:0;white-space:pre-wrap;word-break:break-word;text-align:start;
 font-family:CyberNaskh,CyberVazir,CyberArabic,CyberTerm,ui-monospace,monospace;line-height:1.95}
.userline{background:#1c1c1c;border-radius:6px;padding:6px 10px;margin-inline:-10px}
.userline .mark{color:#a89c8d;font-weight:700}
.asst .mark{color:#f3ede4}
.err .body{color:#e07a5f}
.sys .body{color:#a89c8d;font-size:15px}
.tool .body{font-size:16px}
.tool .tname{color:#f3ede4}
.tool pre,.body pre{direction:ltr;text-align:left;background:#111;border:1px solid #2a2a2a;
 border-radius:9px;padding:9px 11px;overflow-x:auto;font-size:14.5px;line-height:1.55;
 white-space:pre-wrap;word-break:break-word;color:#d8cfc2;margin:6px 0}
.tres{color:#b9c4be;font-size:15px}
.body code{direction:ltr;unicode-bidi:embed;background:#222;border-radius:4px;padding:1px 6px;font-size:15.5px}
#spin{color:#e8a184;font-size:16.5px;margin:10px 0;display:none;background:#171310;border:1px solid #33241b;border-radius:999px;padding:6px 14px;width:fit-content}
#promptwrap{padding:6px 14px 4px}
#promptbox{display:flex;gap:10px;align-items:flex-end;border:1px solid #444;border-radius:10px;
 padding:10px 12px;background:#101010}
#promptbox:focus-within{border-color:#777}
#gt{color:#a89c8d;font-size:19px;font-weight:700;line-height:1.7}
#inp{flex:1;background:transparent;border:0;outline:none;color:#fff;resize:none;
 font-size:18.5px;line-height:1.85;font-family:CyberVazir,CyberNaskh,CyberArabic,CyberTerm,monospace;max-height:34vh;padding:0}
#inp::placeholder{color:#666}
#send{flex:none;width:40px;height:40px;border-radius:50%;border:1px solid #444;
 background:#1c1c1c;color:#f3ede4;font-size:20px;cursor:pointer}
/* 3.28 scroll buttons: small, right side, translucent, auto-hide */
#scrollbtns{position:fixed;right:10px;z-index:32;display:flex;
 flex-direction:column;gap:8px;
 bottom:calc(108px + env(safe-area-inset-bottom))}
#scrollbtns button{width:38px;height:38px;border-radius:50%;padding:9px;
 background:rgba(38,34,31,.62);color:#e8a184;cursor:pointer;
 border:1px solid rgba(217,119,87,.55);
 box-shadow:0 4px 14px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.08);
 -webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);
 transition:opacity .25s,transform .25s}
#scrollbtns button svg{width:100%;height:100%;display:block}
#scrollbtns button:active{transform:scale(.92)}
#scrollbtns button.hide{opacity:0;pointer-events:none;transform:scale(.8)}
#statusline{display:flex;justify-content:space-between;gap:10px;padding:5px 16px
 calc(8px + env(safe-area-inset-bottom));font-size:14.5px;color:#a89c8d}
#automode{color:#7fb069;white-space:nowrap}
#status{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#provrow{display:flex;gap:8px;align-items:center;margin:6px 0 2px}
#provb{flex:1;background:#201c19;color:#f3ede4;border:1px solid #333;
 border-radius:8px;padding:8px 11px;font-size:16px;font-family:inherit;cursor:pointer}
#provb b{color:#d97757}
#provcount{font-size:14px;color:#a89c8d;white-space:nowrap}
#provpanel{position:fixed;inset:0;z-index:30;background:rgba(0,0,0,.72);
 display:none;overflow-y:auto;padding:14px 12px calc(18px + env(safe-area-inset-bottom))}
#provpanel.open{display:block}
.provcard{background:#1c1917;border:1px solid #332e2a;border-radius:14px;
 padding:14px;margin:0 auto 12px;max-width:560px}
.provcard h2{margin:0 0 4px;font-size:20px;color:#fff}
.provcard h3{margin:0 0 8px;font-size:17px;color:#d97757}
.provsub{color:#a89c8d;font-size:14.5px;line-height:1.7;margin-bottom:10px}
.pfield{margin:9px 0}
.pfield label{display:block;font-size:14.5px;color:#c4b8a8;margin-bottom:4px}
.pfield input,.pfield select{width:100%;background:#171412;color:#fff;
 border:1px solid #453e38;border-radius:9px;padding:10px 11px;font-size:16px;
 font-family:inherit;outline:none}
.pfield input:focus,.pfield select:focus{border-color:#d97757}
.pfield input.ltr{direction:ltr;text-align:left;font-size:15px}
.pbtn{background:#d97757;color:#fff;border:0;border-radius:9px;padding:10px 14px;
 font-size:16px;font-family:inherit;cursor:pointer;width:100%}
.pbtn:disabled{opacity:.55}
.prowbtns{display:flex;gap:7px;margin-top:9px}
.prowbtns .pbtn2{flex:1;white-space:nowrap;padding:8px 4px;font-size:14.5px}
.pbtn2{background:#26221f;color:#f3ede4;border:1px solid #453e38;border-radius:8px;
 padding:8px 11px;font-size:15px;font-family:inherit;cursor:pointer}
.pbtn2:disabled{opacity:.55}
.pbtn2.danger{color:#e07a5f;border-color:#5a2b28}
.phead{display:flex;justify-content:space-between;gap:8px;align-items:flex-start}
.pname{font-size:18px;color:#fff;font-weight:700;word-break:break-word}
.pbadge{flex:none;background:#2a1c16;color:#e8a184;border:1px solid #5a3524;
 border-radius:999px;padding:2px 9px;font-size:13px;direction:ltr}
.pmeta{color:#a89c8d;font-size:14px;line-height:1.7;word-break:break-all}
.pmeta .ltr{direction:ltr;unicode-bidi:embed}
.pmodels{margin-top:9px;border-top:1px solid #262626}
.pmodel{display:flex;gap:8px;align-items:center;padding:8px 0;
 border-bottom:1px solid #202020;font-size:15px}
.pmodel .mid{flex:1;min-width:0;direction:ltr;text-align:left;
 word-break:break-all;color:#f3ede4}
.pmodel .st{flex:none;font-size:14px;white-space:nowrap}
.pmodel .ok{color:#7fb069}.pmodel .bad{color:#e07a5f}.pmodel .wait{color:#a89c8d}
.pmodel .use{flex:none;background:#17352c;color:#a3c585;border:1px solid #3d4a35;
 border-radius:8px;padding:6px 10px;font-size:14.5px;font-family:inherit;cursor:pointer}
.perr{color:#e07a5f;font-size:13.5px;line-height:1.6;word-break:break-word;
 padding:0 0 7px;direction:ltr;text-align:left}
/* 3.19 live steps: thinking, tool input/output, revert, side stop */
.think .mark{color:#d97757;opacity:.75}
.think .body{color:#c9bda9;font-size:16px;line-height:1.8}
.think .tlabel{color:#d97757;font-size:13.5px;opacity:.85}
.think .ttext{display:none;white-space:pre-wrap;word-break:break-word;
 font-size:14px;line-height:1.75;color:#b8a98f;margin-top:6px;
 max-height:38vh;overflow-y:auto}
.think.open .ttext{display:block}
.think .thead{cursor:pointer;display:flex;align-items:center;gap:6px}
.think .tchev{margin-inline-start:auto;opacity:.7;transition:transform .2s}
.think.open .tchev{transform:rotate(180deg)}
.qcard .body{background:linear-gradient(180deg,#1d1813,#1a1714);
 border:1px solid #5a3524;border-inline-start:3px solid #d97757;
 border-radius:14px;padding:12px;box-shadow:0 3px 14px rgba(0,0,0,.35)}
.qhead{color:#e8a184;font-size:13px;font-weight:700;margin-bottom:6px}
.qtext{color:#f3ede4;font-size:16.5px;line-height:1.8;margin-bottom:10px}
.qopts{display:flex;flex-direction:column;gap:8px}
.qopt{text-align:start;background:#26221f;color:#f3ede4;
 border:1px solid #453e38;border-radius:10px;padding:11px 13px;
 font-size:15.5px;font-family:inherit;cursor:pointer;line-height:1.6}
.qopt small{display:block;color:#a89c8d;font-size:13px}
.qopt.sel{background:#2a1c16;border-color:#d97757;color:#fff}
.qopt:active{border-color:#d97757}
.qcustom{width:100%;box-sizing:border-box;margin-top:8px;background:#141210;
 color:#f3ede4;border:1px solid #453e38;border-radius:10px;
 padding:10px 12px;font-size:15.5px;font-family:inherit}
.qsend{margin-top:10px;width:100%;background:#d97757;color:#fff;border:0;
 border-radius:10px;padding:12px;font-size:16px;font-weight:700;
 font-family:inherit;cursor:pointer}
.qsend:disabled{opacity:.45}
.qdone{color:#7fb069;font-size:14.5px;margin-top:8px}
.dwarn{background:#2b1712;border:1px solid #8c2f28;color:#f0b8a8;
 border-radius:10px;padding:9px 11px;font-size:14.5px;line-height:1.7;
 margin-bottom:8px}
.tool .thead{color:#f3ede4;display:block;direction:ltr;text-align:left}
.tool .thead .targ{color:#9a9a9a;direction:ltr;unicode-bidi:embed;
 font-size:14.5px;word-break:break-all}
.tool .tstate{color:#a89c8d;font-size:14px}
.tool .tstate.ok{color:#7fb069}.tool .tstate.bad{color:#e07a5f}
.tool pre{max-height:46vh}
.step .body{color:#9a9a9a;font-size:14.5px}
.revrow{display:flex;justify-content:flex-end;margin:-6px 2px 2px}
.revbtn{font-family:sans-serif;background:transparent;border:1px solid #333;border-radius:999px;
 color:#c4b8a8;font-size:16px;line-height:1;padding:5px 13px;cursor:pointer;
 font-family:inherit;opacity:.75}
.revbtn:active{opacity:1;background:#2a1c16;color:#e8a184;border-color:#5a3524}
.revbtn:disabled{opacity:.3}
/* 3.21: floating stop button removed; send button is the stop */
/* 3.19: beautiful live step cards (thinking / bash / write / tools) */
@keyframes cyin{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes cypulse{0%,100%{opacity:1}50%{opacity:.3}}
.think .body,.tool .body{background:linear-gradient(180deg,#181512,#1a1714);
 border:1px solid #2c2620;border-inline-start:3px solid #d97757;border-radius:12px;
 padding:9px 12px;box-shadow:0 3px 14px rgba(0,0,0,.35)}
.tool-bash .body{border-inline-start-color:#7fb069}
.tool-write .body{border-inline-start-color:#e8a184}
.tool-read .body{border-inline-start-color:#9db4c0}
.tool-search .body{border-inline-start-color:#c9a0b4}
.think .tlabel{display:inline-flex;align-items:center;gap:6px;background:#2a1c16;
 color:#e8a184;border:1px solid #5a3524;border-radius:999px;padding:2px 11px;
 font-size:13px;margin-bottom:5px}
.think .tlabel .dot{width:7px;height:7px;border-radius:50%;background:#d97757;
 animation:cypulse 1s infinite}
.think.done .tlabel .dot{animation:none;background:#7fb069}
.tool .thead{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.tool .ticon{flex:none;width:26px;height:26px;border-radius:8px;background:#222;
 border:1px solid #333;display:inline-flex;align-items:center;justify-content:center;
 font-size:13px;color:#e8a184}
.tool-bash .ticon{color:#7fb069}.tool-read .ticon{color:#9db4c0}
.tool-search .ticon{color:#c9a0b4}
.tool .tname{font-weight:700;color:#fff;direction:ltr}
.tool .tstate{margin-inline-start:auto;flex:none;background:#26221f;border:1px solid #333;
 border-radius:999px;padding:2px 10px;font-size:13px;color:#c4b8a8;direction:ltr}
.tool .tstate.run{color:#e8a184;border-color:#5a3524;animation:cypulse 1.2s infinite}
.tool .tstate.ok{color:#7fb069;border-color:#3d4a35;animation:none}
.tool .tstate.bad{color:#e07a5f;border-color:#5a2b28;animation:none}
.tool pre{background:#0a0f0d;border-color:#22302a}
.tool pre.tin{color:#b7e4c7}
.tool pre:empty{display:none}
.treswrap{margin-top:7px}
.treslabel{color:#7d8a82;font-size:12.5px;direction:ltr;text-align:left;margin-bottom:3px}
.treswrap.err .treslabel{color:#e07a5f}
.step .body{background:#1c1917;border:1px solid #262626;border-radius:999px;
 padding:4px 13px;width:fit-content;flex:none}
@media (prefers-reduced-motion:reduce){.line{animation:none}
 .think .tlabel .dot,.tool .tstate.run{animation:none}}
#revmodal{position:fixed;inset:0;z-index:40;background:rgba(0,0,0,.74);
 display:none;align-items:center;justify-content:center;padding:18px}
#revmodal.open{display:flex}
.revcard{background:#201c19;border:1px solid #3a3a3a;border-radius:14px;
 padding:18px;max-width:480px;width:100%}
.revcard h2{margin:0 0 8px;font-size:19px;color:#fff}
.revcard p{color:#d8cfc2;font-size:16px;line-height:1.9;margin:0 0 10px}
.revprev{background:#171412;border:1px solid #332e2a;border-radius:8px;
 padding:9px 11px;color:#e8a184;font-size:15.5px;line-height:1.8;
 max-height:22vh;overflow-y:auto;white-space:pre-wrap;word-break:break-word;
 margin-bottom:14px}
.revbtns{display:flex;gap:9px}
.revbtns button{flex:1;border-radius:9px;padding:11px;font-size:16px;
 font-family:inherit;cursor:pointer}
#revcancel{background:#26221f;color:#f3ede4;border:1px solid #453e38}
#revok{background:#d97757;color:#fff;border:0;font-weight:700}
#pstatus{color:#e8a184;font-size:15px;line-height:1.7;min-height:24px;
 max-width:560px;margin:0 auto 8px}

/* ===== 3.20: slash menu (typing /) + professional live steps ===== */
@keyframes slashin{from{opacity:0;transform:translateY(14px) scale(.985)}
 to{opacity:1;transform:none}}
@keyframes cyprog{from{background-position:0 0}to{background-position:220px 0}}
@keyframes cyspin{to{transform:rotate(360deg)}}
@keyframes cyblink{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes cydot{0%,80%,100%{transform:translateY(0);opacity:.45}
 40%{transform:translateY(-4px);opacity:1}}
#slashmenu{position:fixed;left:12px;right:12px;bottom:116px;z-index:25;
 display:none;max-height:52vh;overflow-y:auto;overscroll-behavior:contain;
 -webkit-overflow-scrolling:touch;touch-action:pan-y;
 background:linear-gradient(180deg,rgba(26,24,23,.97),rgba(17,17,17,.97));
 border:1px solid #3a332e;border-radius:18px;padding:6px;
 box-shadow:0 18px 48px rgba(0,0,0,.68),inset 0 1px 0 rgba(255,255,255,.05);
 backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
 scrollbar-width:thin;scrollbar-color:#4a3a30 transparent}
#slashmenu.open{display:block;animation:slashin .22s cubic-bezier(.2,.9,.25,1.15)}
#slashmenu::-webkit-scrollbar{width:5px}
#slashmenu::-webkit-scrollbar-thumb{background:#4a3a30;border-radius:99px}
.slashhead{position:sticky;top:-6px;z-index:2;display:flex;align-items:center;
 justify-content:space-between;gap:10px;padding:9px 12px 8px;margin:-6px -6px 4px;
 background:linear-gradient(180deg,#211b17,#1a1614);
 border-bottom:1px solid #33291f;border-radius:18px 18px 0 0}
.slashhead-t{color:#f0c9b4;font-size:15px;font-weight:700}
.slashcount{flex:none;direction:ltr;color:#9a8a7d;font-size:12.5px;
 background:#141210;border:1px solid #33291f;border-radius:999px;padding:1px 9px}
.slashitem{display:flex;align-items:center;gap:10px;width:100%;text-align:left;
 background:transparent;border:1px solid transparent;border-radius:12px;
 padding:9px 10px;cursor:pointer;font-family:inherit;min-height:48px;
 transition:background .15s ease,border-color .15s ease,transform .15s ease}
.slashitem:active{background:#2e1f17;transform:scale(.99)}
.slashitem.sel{background:linear-gradient(90deg,rgba(217,119,87,.20),rgba(217,119,87,.06));
 border-color:rgba(217,119,87,.45)}
.slashic{flex:none;width:30px;height:30px;border-radius:9px;display:inline-flex;
 align-items:center;justify-content:center;color:#e8a184;background:#241a14;
 border:1px solid #3d2b20}
.slashic svg{width:16px;height:16px}
.slashitem .cmd{flex:none;direction:ltr;color:#f2b894;font-size:15.5px;
 font-weight:700;font-family:CyberTerm,ui-monospace,monospace}
.slashitem .desc{flex:1;min-width:0;color:#a79c92;font-size:13.5px;line-height:1.45}
.slashitem .kbd{flex:none;direction:ltr;color:#cbb9a8;font-size:12px;
 background:#1d1a18;border:1px solid #3a332e;border-bottom-width:2px;
 border-radius:6px;padding:1px 7px}
.slashempty{padding:16px 12px;color:#9a8a7d;font-size:15px;text-align:center}
#promptbox{transition:border-color .2s ease,box-shadow .2s ease}
#promptbox:focus-within{border-color:#d97757;
 box-shadow:0 0 0 3px rgba(217,119,87,.16),0 6px 22px rgba(0,0,0,.35)}
/* step cards: full width, terminal look, SVG icons, smooth motion */
.line{animation:cyin .35s cubic-bezier(.2,.8,.3,1)}
.think .mark,.tool .mark{display:none}
.think .body,.tool .body{position:relative;overflow:hidden;border-radius:16px;
 padding:12px 14px 13px;
 background:linear-gradient(180deg,#1a1714 0%,#1a1714 55%,#171412 100%);
 border:1px solid #2e2822;border-inline-start:3px solid #d97757;
 box-shadow:0 8px 26px rgba(0,0,0,.42),inset 0 1px 0 rgba(255,255,255,.045)}
.tool-bash .body{border-inline-start-color:#7fb069}
.tool-write .body{border-inline-start-color:#e8a184}
.tool-read .body{border-inline-start-color:#9db4c0}
.tool-search .body{border-inline-start-color:#c9a0b4}
.tprog{position:absolute;top:0;left:0;right:0;height:3px;
 background:linear-gradient(90deg,transparent,#d97757,#f2b894,#d97757,transparent);
 background-size:220px 100%;animation:cyprog 1.1s linear infinite}
.tool-bash .tprog{background:linear-gradient(90deg,transparent,#6a994e,#a3c585,#6a994e,transparent);background-size:220px 100%}
.tool-read .tprog{background:linear-gradient(90deg,transparent,#4a86c9,#a8d2ff,#4a86c9,transparent);background-size:220px 100%}
.tool-search .tprog{background:linear-gradient(90deg,transparent,#8b5cc9,#dcb8ff,#8b5cc9,transparent);background-size:220px 100%}
.tool.done .tprog{animation:none;background:#6a994e;opacity:.75}
.tool.errd .tprog{animation:none;background:#c94a3f;opacity:.9}
.tool .thead{display:flex;align-items:center;gap:10px;flex-wrap:nowrap}
.tool .ticon{flex:none;width:36px;height:36px;border-radius:11px;
 display:inline-flex;align-items:center;justify-content:center;
 background:linear-gradient(145deg,#2b2019,#1b1512);border:1px solid #453227;
 color:#f2b894;box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
.tool .ticon svg{width:20px;height:20px}
.tool-bash .ticon{color:#a3c585;background:linear-gradient(145deg,#17352c,#101d19);border-color:#3d4a35}
.tool-read .ticon{color:#a8d2ff;background:linear-gradient(145deg,#1a2c42,#111a26);border-color:#2c4a6e}
.tool-search .ticon{color:#dcb8ff;background:linear-gradient(145deg,#2c1e42,#1a1226);border-color:#4a3570}
.tool .tmeta{flex:1;min-width:0;display:flex;flex-direction:column;line-height:1.35}
.tool .tname{font-weight:700;color:#fff;direction:ltr;text-align:left;
 font-size:16.5px;font-family:CyberTerm,ui-monospace,monospace;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tool .tkind{color:#9a8a7d;font-size:12.5px}
.tool .tstate{margin-inline-start:auto;flex:none;display:inline-flex;
 align-items:center;gap:6px;background:#171512;border:1px solid #38302a;
 border-radius:999px;padding:3px 11px;font-size:13px;color:#cbb9a8;direction:ltr}
.tool .tstate svg{width:14px;height:14px}
.tool .tstate.run{color:#f2b894;border-color:#5a3524;animation:none}
.tool .tstate.run svg{animation:cyspin .9s linear infinite}
.tool .tstate.ok{color:#a3c585;border-color:#3d4a35}
.tool .tstate.bad{color:#ff9d8a;border-color:#5a2b28}
.tool .targ{display:block;direction:ltr;text-align:left;margin-top:9px;
 color:#b9c4be;font-size:13.5px;line-height:1.55;word-break:break-all;
 background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.06);
 border-radius:9px;padding:5px 10px;font-family:CyberTerm,ui-monospace,monospace}
.tool .targ:empty{display:none}
.tprewrap{margin-top:9px;border:1px solid #22302a;border-radius:11px;
 overflow:hidden;background:#070b09}
.tool-write .tprewrap{border-color:#3a2c20;background:#0d0a08}
.tool-read .tprewrap{border-color:#22344a;background:#080b10}
.tool-search .tprewrap{border-color:#32244a;background:#0b0810}
.tprehead{display:flex;align-items:center;gap:8px;padding:6px 11px;
 background:rgba(255,255,255,.035);border-bottom:1px solid rgba(255,255,255,.05)}
.tdots{display:inline-flex;gap:5px}
.tdots i{width:8px;height:8px;border-radius:50%;background:#c94a3f;display:block}
.tdots i:nth-child(2){background:#e0a83e}.tdots i:nth-child(3){background:#6a994e}
.tprelabel{direction:ltr;color:#7d8a82;font-size:12px;
 font-family:CyberTerm,ui-monospace,monospace;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis}
.tool pre{margin:0;border:0;border-radius:0;background:transparent;
 padding:10px 12px;font-size:14px;line-height:1.6;max-height:42vh;
 scrollbar-width:thin;scrollbar-color:#33413a transparent}
.tool pre.tin{color:#b7e4c7}
.tool-write pre.tin{color:#f0d3b8}.tool-read pre.tin{color:#c3dcff}
.tool-search pre.tin{color:#e4ccff}
.treswrap{margin-top:9px;border:1px solid #26302a;border-radius:11px;
 overflow:hidden;background:#090d0b}
.treslabel{display:flex;align-items:center;gap:7px;margin:0;padding:6px 11px;
 color:#8fa398;font-size:12.5px;direction:ltr;text-align:left;
 background:rgba(255,255,255,.03);border-bottom:1px solid rgba(255,255,255,.05);
 font-family:CyberTerm,ui-monospace,monospace}
.treslabel svg{width:14px;height:14px;color:#7fb069}
.treswrap.err{border-color:#4a2622}
.treswrap.err .treslabel{color:#ff9d8a}
.treswrap.err .treslabel svg{color:#e07a5f}
.tool pre.tres{color:#cfe0d6}
.think .thead{display:flex;align-items:center;gap:10px;margin-bottom:7px}
.think .ticon{flex:none;width:36px;height:36px;border-radius:11px;
 display:inline-flex;align-items:center;justify-content:center;color:#f2b894;
 background:linear-gradient(145deg,#332016,#1e130d);border:1px solid #5a3524;
 box-shadow:inset 0 1px 0 rgba(255,255,255,.07)}
.think .ticon svg{width:20px;height:20px}
.think .tlabel{display:inline-flex;align-items:center;gap:8px;background:none;
 border:0;padding:0;margin:0;color:#f0c9b4;font-size:15px;font-weight:700}
.think .tdots2{display:inline-flex;gap:4px;align-items:center}
.think .tdots2 i{width:6px;height:6px;border-radius:50%;background:#d97757;
 display:block;animation:cydot 1.2s ease-in-out infinite}
.think .tdots2 i:nth-child(2){animation-delay:.15s}
.think .tdots2 i:nth-child(3){animation-delay:.3s}
.think.done .tdots2 i{animation:none;background:#7fb069;opacity:.8}
.think .ttext{color:#d8c9b4;font-size:16px;line-height:1.85}
.step .body{display:inline-flex;align-items:center;gap:8px;flex:none;
 width:fit-content;max-width:100%;background:linear-gradient(180deg,#191919,#1a1714);
 border:1px solid #332e2a;border-radius:999px;padding:6px 14px;
 color:#bdb4a8;font-size:14.5px;box-shadow:0 4px 16px rgba(0,0,0,.35)}
.stepic{display:inline-flex;color:#e8a184;flex:none}
.stepic svg{width:16px;height:16px}
.asst.streaming .body::after{content:"";display:inline-block;width:9px;
 height:19px;margin-inline-start:4px;vertical-align:-3px;border-radius:2px;
 background:#d97757;animation:cyblink 1s steps(1) infinite}
#spin{box-shadow:0 6px 20px rgba(0,0,0,.4)}
@media (prefers-reduced-motion:reduce){.line,#slashmenu.open{animation:none}
 .tprog,.tool .tstate.run svg,.think .tdots2 i,
 .asst.streaming .body::after{animation:none}}

/* ===== 3.21: send becomes stop, revert after finish, polish ===== */
@keyframes cyrev{from{opacity:0;transform:translateY(-4px) scale(.96)}
 to{opacity:1;transform:none}}
@keyframes cystopring{0%{box-shadow:0 0 0 0 rgba(255,90,70,.45),
 0 6px 18px rgba(200,60,40,.35)}
 70%{box-shadow:0 0 0 12px rgba(255,90,70,0),0 6px 18px rgba(200,60,40,.35)}
 100%{box-shadow:0 0 0 0 rgba(255,90,70,0),0 6px 18px rgba(200,60,40,.35)}}
body{background:radial-gradient(130% 55% at 50% -8%,#20150e 0%,#0c0c0c 58%)}
#term{scrollbar-width:thin;scrollbar-color:#3a2c22 transparent}
#term::-webkit-scrollbar{width:5px}
#term::-webkit-scrollbar-thumb{background:#3a2c22;border-radius:99px}
.hdr{padding-bottom:8px;border-bottom:1px solid #241c16}
#modelsel,.mbtn{border-radius:11px;border-color:#38302a;
 background:linear-gradient(180deg,#1a1714,#121110);
 transition:border-color .18s ease,box-shadow .18s ease}
#modelsel:focus,.mbtn:active{border-color:#d97757;
 box-shadow:0 0 0 3px rgba(217,119,87,.15);outline:none}
#provb{border-radius:12px;border-color:#38302a;
 background:linear-gradient(180deg,#1a1714,#121110);
 transition:border-color .18s ease,transform .15s ease}
#provb:active{border-color:#d97757;transform:scale(.99)}
.userline{background:linear-gradient(180deg,#221a14,#181310);
 border:1px solid #35281d;border-inline-start:3px solid #d97757;
 border-radius:13px;padding:8px 12px;margin-inline:-4px;
 box-shadow:0 6px 20px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.04)}
.userline .mark{color:#e8a184}
.revrow{display:none;justify-content:flex-end;margin:1px 2px 7px}
.revrow.show{display:flex;animation:cyrev .32s cubic-bezier(.2,.9,.3,1.2)}
.revbtn{display:inline-flex;align-items:center;gap:7px;opacity:1;
 background:linear-gradient(180deg,#261b12,#171210);
 border:1px solid #4a3423;color:#f0c9b4;border-radius:999px;
 padding:6px 15px;font-size:14.5px;line-height:1.5;cursor:pointer;
 box-shadow:0 4px 14px rgba(0,0,0,.4),inset 0 1px 0 rgba(255,255,255,.05);
 transition:transform .15s ease,background .18s ease,border-color .18s ease}
.revbtn svg{width:15px;height:15px;flex:none}
.revbtn:active{transform:scale(.95);background:#38220f;border-color:#d97757}
.revbtn:disabled{opacity:.35}
.copyrow{display:flex;justify-content:flex-start;margin:2px 2px 8px;
 padding-inline-start:31px;animation:cyrev .32s cubic-bezier(.2,.9,.3,1.2)}
.copybtn{display:inline-flex;align-items:center;gap:6px;
 background:linear-gradient(180deg,#261b12,#171210);
 border:1px solid #4a3423;color:#f0c9b4;border-radius:999px;
 padding:5px 13px;font-size:13.5px;line-height:1.5;cursor:pointer;
 font-family:inherit;box-shadow:0 4px 14px rgba(0,0,0,.4),
 inset 0 1px 0 rgba(255,255,255,.05);
 transition:transform .15s ease,background .18s ease,border-color .18s ease}
.copybtn svg{width:14px;height:14px;flex:none;color:#d97757}
.copybtn:active{transform:scale(.95);background:#38220f;border-color:#d97757}
.copybtn.done{border-color:#7a9a5b;color:#cfe3b8}
.copybtn.done svg{color:#a3c585}
@media (prefers-reduced-motion:reduce){.copyrow{animation:none}}
#promptwrap{padding:8px 12px 4px}
#promptbox{border-radius:18px;padding:9px 10px 9px 15px;gap:11px;
 background:linear-gradient(180deg,#171412,#0f0e0d);border:1px solid #3a332e;
 box-shadow:0 12px 32px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.05)}
#promptbox:focus-within{border-color:#d97757;
 box-shadow:0 0 0 3px rgba(217,119,87,.16),0 12px 32px rgba(0,0,0,.5)}
#gt{color:#d97757}
#send{width:44px;height:44px;flex:none;border-radius:50%;
 border:1px solid #8a4a30;color:#fff;cursor:pointer;
 background:linear-gradient(145deg,#e08a63,#c85f3a);
 display:inline-flex;align-items:center;justify-content:center;
 box-shadow:0 6px 18px rgba(200,95,58,.35),inset 0 1px 0 rgba(255,255,255,.25);
 transition:transform .15s ease,background .2s ease,border-color .2s ease}
#send svg{width:20px;height:20px;flex:none}
#send:active{transform:scale(.9)}
#send.stopmode{background:linear-gradient(145deg,#e05244,#b23227);
 border-color:#8a2b20;animation:cystopring 1.6s ease-out infinite}
#send.stopmode svg{width:16px;height:16px}
#send.stopping{opacity:.8;animation:none}
#send.stopping svg{animation:cyspin .8s linear infinite}
#automode{background:#12291f;border:1px solid #3d4a35;color:#a3c585;
 border-radius:999px;padding:1px 11px}
#spin{border-radius:999px}
@media (prefers-reduced-motion:reduce){.revrow.show{animation:none}
 #send.stopmode,#send.stopping svg{animation:none}}

/* ===== 3.22: collapsed tool cards + nicer overall design ===== */
body{background:
 radial-gradient(120% 46% at 50% -6%,rgba(217,119,87,.16) 0%,transparent 60%),
 radial-gradient(90% 40% at 90% 110%,rgba(78,201,162,.07) 0%,transparent 55%),
 linear-gradient(180deg,#100d0b 0%,#0a0a0a 40%,#080808 100%)}
#term{padding:16px 14px 12px}
.hdr{background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.015));
 border:1px solid #2b2119;border-radius:18px;padding:13px 15px;
 box-shadow:0 10px 30px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.05)}
.hdr .meta b{font-size:17px;letter-spacing:.2px}
#modelrow{margin-top:12px}
#modelsel,#refreshb,#newb{min-height:42px}
#provb{min-height:44px;border-radius:13px}
.asst .body{background:linear-gradient(180deg,rgba(255,255,255,.03),rgba(255,255,255,.008));
 border:1px solid rgba(255,255,255,.055);border-radius:16px;
 padding:10px 14px;box-shadow:0 6px 20px rgba(0,0,0,.32)}
.sys .body{background:rgba(255,255,255,.025);border:1px dashed #33302c;
 border-radius:13px;padding:7px 12px}
.line{margin:11px 0}
/* collapsed tool card: compact one-line header */
.tool .body{padding:9px 11px;border-radius:15px}
.tool .thead{cursor:pointer;-webkit-tap-highlight-color:transparent;
 user-select:none;-webkit-user-select:none;padding:1px 0}
.tool .thead:active{opacity:.82}
.tool .ticon{width:32px;height:32px;border-radius:10px}
.tool .ticon svg{width:18px;height:18px}
.tool .tmeta{gap:0}
.tool .tname{font-size:15.5px;line-height:1.3}
.tool .tsum{display:block;direction:ltr;text-align:left;color:#9db3a8;
 font-size:13px;line-height:1.4;white-space:nowrap;overflow:hidden;
 text-overflow:ellipsis;font-family:CyberTerm,ui-monospace,monospace}
.tool .tsum:empty{display:none}
.tool .tkind{display:none}
.tool .tchev{flex:none;width:26px;height:26px;display:inline-flex;
 align-items:center;justify-content:center;color:#a79c92;
 transition:transform .28s cubic-bezier(.2,.8,.3,1)}
.tool .tchev svg{width:18px;height:18px}
.tool.open .tchev{transform:rotate(180deg);color:#f2b894}
.tool .tlive{display:none;direction:ltr;text-align:left;margin-top:7px;
 color:#8fa398;font-size:13px;line-height:1.5;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis;
 font-family:CyberTerm,ui-monospace,monospace;
 background:rgba(78,201,162,.06);border:1px solid rgba(78,201,162,.14);
 border-radius:9px;padding:4px 10px}
.tool:not(.open):not(.done):not(.errd) .tlive:not(:empty){display:block}
.tool .tdetail{display:grid;grid-template-rows:0fr;opacity:0;
 transition:grid-template-rows .32s cubic-bezier(.2,.8,.3,1),opacity .25s ease}
.tool .tdetail-in{overflow:hidden;min-height:0}
.tool.open .tdetail{grid-template-rows:1fr;opacity:1}
.tool.open .body{padding-bottom:12px}
.tool .tprewrap{margin-top:10px}
.tool pre{font-size:13.5px}
.think .body{padding:10px 13px;border-radius:15px}
#promptbox{border-radius:20px}
#statusline{padding-top:6px}
@media (prefers-reduced-motion:reduce){.tool .tdetail,.tool .tchev{transition:none}}

/* 3.22 owner: writing a bit smaller overall */
#term{font-size:17px;line-height:1.82}
.body{line-height:1.85}
#inp{font-size:17px;line-height:1.7}
.hdr .meta{font-size:14.5px}
#modelrow{font-size:14.5px}
#modelsel{font-size:14.5px}
.mbtn{font-size:14.5px}
#provb{font-size:15.5px}
.sys .body{font-size:14.5px}
.think .ttext{font-size:15px;line-height:1.75}
.tool .body{font-size:15px}
#statusline{font-size:14px}
#spin{font-size:15.5px}

/* ===== 3.24 declutter top: compact card, one neat action row ===== */
.hdr{align-items:center;gap:11px;padding:10px 13px;border-radius:16px}
.hdr .logo{flex:none;width:46px;height:46px;line-height:0;filter:drop-shadow(0 4px 10px rgba(0,0,0,.45))}.hdr .logo svg{display:block}
.hdr .meta{flex:1;min-width:0;padding-top:0}
.htitle{display:flex;align-items:center;gap:7px;font-size:15.5px;white-space:nowrap}
#hdot{width:8px;height:8px;border-radius:50%;background:#7fb069;flex:none;
 box-shadow:0 0 0 3px rgba(127,176,105,.18)}
#hdr-model{direction:ltr;text-align:left;font-size:13px;color:#a89c8d;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
#hdr-model.open{white-space:normal;word-break:break-all}
#modelrow{gap:6px;margin-top:9px}
#modelsel{min-height:42px;border-radius:12px;padding:7px 9px}
.mbtn{min-height:42px;border-radius:12px;display:inline-flex;align-items:center;
 justify-content:center;gap:6px;white-space:nowrap;flex:none;padding:7px 10px;
 background:linear-gradient(180deg,#211b16,#141110);
 box-shadow:0 5px 16px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.05)}
.mbtn svg{width:17px;height:17px;flex:none}
.mbtn.iconbtn{padding:7px 9px}
#provrow{margin-top:7px}
#provb{min-height:42px;display:flex;align-items:center;justify-content:center;gap:8px;
 background:linear-gradient(180deg,#211b16,#141110);
 box-shadow:0 5px 16px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.05)}
#provb svg{width:18px;height:18px;color:#d97757;flex:none}
@media (max-width:380px){.mbtn span{display:none}.mbtn{padding:7px 9px}
 #provb span{display:inline}}

/* ===== 3.24c neat Claude toolbar + model picker sheet ===== */
#modelrow{align-items:stretch}
#modelbtn{flex:1;min-width:0;min-height:42px;display:flex;align-items:center;gap:6px;
 direction:ltr;text-align:left;background:linear-gradient(180deg,#211b16,#141110);
 color:#f3ede4;border:1px solid #38302a;border-radius:12px;padding:7px 11px;
 font-size:14.5px;font-family:inherit;cursor:pointer;
 box-shadow:0 4px 14px rgba(0,0,0,.32),inset 0 1px 0 rgba(255,255,255,.05)}
#modelbtn-label{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#modelbtn svg{width:16px;height:16px;flex:none;color:#e8a184}
#modelpanel{position:fixed;inset:0;z-index:32;background:rgba(0,0,0,.72);
 display:none;overflow-y:auto;padding:14px 12px calc(18px + env(safe-area-inset-bottom))}
#modelpanel.open{display:block}
#modelsearch{width:100%;box-sizing:border-box;background:#171412;color:#fff;
 border:1px solid #453e38;border-radius:11px;padding:10px 12px;font-size:16px;
 font-family:inherit;outline:none;margin:4px 0 10px}
#modelsearch:focus{border-color:#d97757}
.mgroup{color:#e8a184;font-size:14px;font-weight:700;margin:12px 2px 6px}
.mrow{display:flex;align-items:center;gap:8px;width:100%;text-align:start;
 background:linear-gradient(180deg,#1e1a17,#161312);border:1px solid #332e2a;
 border-radius:12px;padding:9px 11px;margin-bottom:6px;color:#f3ede4;
 font-family:inherit;cursor:pointer;min-height:46px}
.mrow.sel{border-color:#d97757;background:#241811}
.mrow:disabled{opacity:.45}
.mmain{flex:1;min-width:0}
.mlabel{display:block;direction:ltr;text-align:left;font-size:14.5px;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mnote{display:block;font-size:12.5px;color:#a89c8d;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis}
.msel{color:#a3c585;font-weight:700;flex:none}
#modelrefresh{margin-top:10px}

.vpnalert{display:flex;gap:12px;align-items:center;margin:14px 4px;
 padding:16px 18px;border-radius:18px;direction:rtl;
 background:linear-gradient(145deg,#2e2a26,#241f1c);
 border:1px solid #d97757;box-shadow:0 8px 28px rgba(0,0,0,.45),
 inset 0 1px 0 rgba(243,237,228,.08)}
.vpnalert svg{flex:0 0 auto}
.vpnalert .vt{font-family:CyberVazir,CyberNaskh,CyberArabic,sans-serif;
 font-size:21px;font-weight:700;line-height:1.9;color:#f3ede4;
 letter-spacing:0}
.vpnalert .vs{font-family:CyberVazir,CyberNaskh,sans-serif;
 font-size:14.5px;line-height:1.8;color:#c4b8a8}
</style></head><body>
<div id="term">
 <div class="hdr"><div class="logo" aria-hidden="true"><svg viewBox="0 0 100 100" width="46" height="46"><defs><linearGradient id="cytile" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2e241d"/><stop offset="1" stop-color="#171210"/></linearGradient><linearGradient id="cyspark" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e8956d"/><stop offset="1" stop-color="#c96442"/></linearGradient></defs><rect x="1.5" y="1.5" width="97" height="97" rx="24" fill="url(#cytile)" stroke="#4a382c" stroke-width="2"/><g transform="translate(50 50) scale(0.78) translate(-50 -50)"><path fill="url(#cyspark)" d="M50.0,5.0 C53.5,20.0 55.0,33.0 54.2,44.0 C54.2,47.0 52.0,50.0 50.0,50.0 C48.0,50.0 45.8,47.0 45.8,44.0 C45.0,33.0 46.5,20.0 50.0,5.0 Z M68.4,18.0 C64.8,30.1 60.5,40.0 55.4,47.5 C55.4,50.5 52.0,50.0 50.0,50.0 C48.0,50.0 49.5,47.0 49.5,44.0 C53.4,35.9 59.8,27.3 68.4,18.0 Z M87.0,28.6 C76.3,38.6 66.4,46.0 56.9,50.6 C56.9,53.6 52.0,50.0 50.0,50.0 C48.0,50.0 52.9,46.7 52.9,43.7 C61.6,37.8 73.0,32.9 87.0,28.6 Z M85.1,50.0 C73.4,52.7 63.3,53.9 54.7,53.3 C54.7,56.3 52.0,50.0 50.0,50.0 C48.0,50.0 54.7,49.7 54.7,46.7 C63.3,46.1 73.4,47.3 85.1,50.0 Z M89.0,72.5 C74.2,68.0 62.2,62.8 53.1,56.6 C53.1,59.6 52.0,50.0 50.0,50.0 C48.0,50.0 57.3,52.4 57.3,49.4 C67.2,54.2 77.7,62.0 89.0,72.5 Z M69.1,83.1 C60.2,73.6 53.5,64.6 49.5,56.2 C49.5,59.2 52.0,50.0 50.0,50.0 C48.0,50.0 55.6,55.6 55.6,52.6 C60.9,60.4 65.3,70.6 69.1,83.1 Z M50.0,91.8 C46.7,77.9 45.4,65.8 46.1,55.6 C46.1,58.6 52.0,50.0 50.0,50.0 C48.0,50.0 53.9,58.6 53.9,55.6 C54.6,65.8 53.3,77.9 50.0,91.8 Z M32.0,81.2 C35.6,69.4 39.7,59.8 44.7,52.5 C44.7,55.5 52.0,50.0 50.0,50.0 C48.0,50.0 50.5,58.8 50.5,55.8 C46.7,63.8 40.4,72.2 32.0,81.2 Z M11.0,72.5 C22.3,62.0 32.8,54.2 42.7,49.4 C42.7,52.4 52.0,50.0 50.0,50.0 C48.0,50.0 46.9,59.6 46.9,56.6 C37.8,62.8 25.8,68.0 11.0,72.5 Z M12.2,50.0 C24.8,47.1 35.7,45.8 45.0,46.5 C45.0,49.5 52.0,50.0 50.0,50.0 C48.0,50.0 45.0,56.5 45.0,53.5 C35.7,54.2 24.8,52.9 12.2,50.0 Z M12.6,28.4 C26.7,32.7 38.3,37.7 47.0,43.6 C47.0,46.6 52.0,50.0 50.0,50.0 C48.0,50.0 43.0,53.6 43.0,50.6 C33.5,46.0 23.4,38.5 12.6,28.4 Z M32.2,19.2 C40.5,28.1 46.7,36.4 50.5,44.2 C50.5,47.2 52.0,50.0 50.0,50.0 C48.0,50.0 44.8,50.6 44.8,47.6 C39.9,40.3 35.8,30.9 32.2,19.2 Z"/></g></svg></div>
 <div class="meta"><div class="htitle"><b>Claude Code</b> <span class="dim">v3.42</span><span id="hdot" title="دۆخ"></span></div>
 <div id="hdr-model" class="dim" title="">…</div></div></div>
 <div id="modelrow"><button id="modelbtn" aria-label="مۆدێل"><span id="modelbtn-label">…</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 9l6 6 6-6"/></svg></button>
 <button class="mbtn iconbtn" id="refreshb" title="نوێکردنەوەی مۆدێلەکان" aria-label="نوێکردنەوە"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5"/></svg></button>
 <button class="mbtn iconbtn" id="newb" title="دانیشتنی نوێ" aria-label="دانیشتنی نوێ"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg><span>نوێ</span></button><button class="mbtn" id="sessb" title="دانیشتنەکان" aria-label="دانیشتنەکان"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1" fill="currentColor"/><circle cx="4" cy="12" r="1" fill="currentColor"/><circle cx="4" cy="18" r="1" fill="currentColor"/></svg><span>دانیشتنەکان</span></button></div>
 <div id="chat"></div>
 <div id="spin"></div>
</div>
<div id="scrollbtns"><button id="scrollup" class="hide" aria-label="بۆ سەرەوە"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 15l7-7 7 7"/></svg></button><button id="scrolldown" class="hide" aria-label="بۆ خوارەوە"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 9l7 7 7-7"/></svg></button></div>
<div id="modelpanel">
 <div class="provcard"><div class="phead"><h2><svg viewBox="0 0 100 100" width="20" height="20" style="vertical-align:-4px;margin-inline-end:6px" aria-hidden="true"><path fill="#d97757" d="M50.0,5.0 C53.5,20.0 55.0,33.0 54.2,44.0 C54.2,47.0 52.0,50.0 50.0,50.0 C48.0,50.0 45.8,47.0 45.8,44.0 C45.0,33.0 46.5,20.0 50.0,5.0 Z M68.4,18.0 C64.8,30.1 60.5,40.0 55.4,47.5 C55.4,50.5 52.0,50.0 50.0,50.0 C48.0,50.0 49.5,47.0 49.5,44.0 C53.4,35.9 59.8,27.3 68.4,18.0 Z M87.0,28.6 C76.3,38.6 66.4,46.0 56.9,50.6 C56.9,53.6 52.0,50.0 50.0,50.0 C48.0,50.0 52.9,46.7 52.9,43.7 C61.6,37.8 73.0,32.9 87.0,28.6 Z M85.1,50.0 C73.4,52.7 63.3,53.9 54.7,53.3 C54.7,56.3 52.0,50.0 50.0,50.0 C48.0,50.0 54.7,49.7 54.7,46.7 C63.3,46.1 73.4,47.3 85.1,50.0 Z M89.0,72.5 C74.2,68.0 62.2,62.8 53.1,56.6 C53.1,59.6 52.0,50.0 50.0,50.0 C48.0,50.0 57.3,52.4 57.3,49.4 C67.2,54.2 77.7,62.0 89.0,72.5 Z M69.1,83.1 C60.2,73.6 53.5,64.6 49.5,56.2 C49.5,59.2 52.0,50.0 50.0,50.0 C48.0,50.0 55.6,55.6 55.6,52.6 C60.9,60.4 65.3,70.6 69.1,83.1 Z M50.0,91.8 C46.7,77.9 45.4,65.8 46.1,55.6 C46.1,58.6 52.0,50.0 50.0,50.0 C48.0,50.0 53.9,58.6 53.9,55.6 C54.6,65.8 53.3,77.9 50.0,91.8 Z M32.0,81.2 C35.6,69.4 39.7,59.8 44.7,52.5 C44.7,55.5 52.0,50.0 50.0,50.0 C48.0,50.0 50.5,58.8 50.5,55.8 C46.7,63.8 40.4,72.2 32.0,81.2 Z M11.0,72.5 C22.3,62.0 32.8,54.2 42.7,49.4 C42.7,52.4 52.0,50.0 50.0,50.0 C48.0,50.0 46.9,59.6 46.9,56.6 C37.8,62.8 25.8,68.0 11.0,72.5 Z M12.2,50.0 C24.8,47.1 35.7,45.8 45.0,46.5 C45.0,49.5 52.0,50.0 50.0,50.0 C48.0,50.0 45.0,56.5 45.0,53.5 C35.7,54.2 24.8,52.9 12.2,50.0 Z M12.6,28.4 C26.7,32.7 38.3,37.7 47.0,43.6 C47.0,46.6 52.0,50.0 50.0,50.0 C48.0,50.0 43.0,53.6 43.0,50.6 C33.5,46.0 23.4,38.5 12.6,28.4 Z M32.2,19.2 C40.5,28.1 46.7,36.4 50.5,44.2 C50.5,47.2 52.0,50.0 50.0,50.0 C48.0,50.0 44.8,50.6 44.8,47.6 C39.9,40.3 35.8,30.9 32.2,19.2 Z"/></svg>مۆدێلەکان</h2>
 <button class="pbtn2" id="modelclose">داخستن ✕</button></div>
 <input id="modelsearch" dir="auto" placeholder="گەڕان بە ناوی مۆدێل…">
 <div id="modellist"></div>
 <button class="pbtn" id="modelrefresh">نوێکردنەوەی لیستەکە</button>
 </div>
</div>
<div id="provpanel">
 <div class="provcard"><div class="phead"><h2>⚙ پڕۆڤایدەرەکان</h2>
 <button class="pbtn2" id="provclose">داخستن ✕</button></div>
 <div class="provsub">پڕۆڤایدەری خۆت زیاد بکە (OpenAI-compatible یان Anthropic یان Responses)،
 مۆدێلەکانی بهێنە، هەموویان پێکەوە تێست بکە، پاشان لە لیستی مۆدێلەکاندا هەڵیبژێرە.
 کلیلی API تەنیا لەناو مۆبایلەکەتدا بە شێوەیەکی تایبەت دەپارێزرێت و هەرگیز پیشان نادرێت.</div>
 <h3>+ زیادکردنی پڕۆڤایدەر</h3>
 <div class="pfield"><label>ناو</label>
 <input id="pname" dir="auto" placeholder="بۆ نموونە: My Provider"></div>
 <div class="pfield"><label>Base URL</label>
 <input id="purl" class="ltr" inputmode="url" autocomplete="off"
 placeholder="https://api.example.com/v1"></div>
 <div class="pfield"><label>API key</label>
 <input id="pkey" class="ltr" type="password" autocomplete="off"
 placeholder="sk-…"></div>
 <div class="pfield"><label>جۆر</label>
 <select id="ptype"><option value="openai">OpenAI-compatible</option>
 <option value="anthropic">Anthropic</option>
 <option value="responses">Responses</option></select></div>
 <button class="pbtn" id="padd">زیاد بکە و مۆدێلەکان بهێنە</button></div>
 <div id="pstatus"></div>
 <div id="provlist"></div>
</div>
<div id="slashmenu"></div>
<div id="revmodal"><div class="revcard">
<h2 id="revtitle">➥ گەڕانەوە بۆ ئەم پەیامە؟</h2>
<p id="revtext"></p><div class="revprev" id="revprev"></div>
<div class="revbtns"><button id="revcancel">هەڵوەشاندنەوە</button>
<button id="revok">بەڵێ، بگەڕێوە ➥</button></div></div></div>
<div id="promptwrap"><div id="promptbox"><span id="gt">&gt;</span>
<textarea id="inp" rows="1" dir="auto" placeholder="لێرە بنووسە…"></textarea>
<button id="send" title="بنێرە">↑</button></div></div>
<div id="statusline"><span id="automode">▶▶ دۆخی خۆکار چالاکە</span>
<span id="status">…</span></div>
<script>
const term=document.getElementById('term'),chat=document.getElementById('chat'),
 inp=document.getElementById('inp'),send=document.getElementById('send'),
 status=document.getElementById('status'),spin=document.getElementById('spin');
let busy=false,spinTimer=null,curModel='';
const LANG=(new URLSearchParams(location.search).get('lang')||'ku');
const L={
 ku:{stop:'■ وەستاندن',stopping:'دەوەستێت…',stopped:'وەستێنرا ■',
  think:'بیرکردنەوە',revert:'گەڕانەوە بۆ پێش ئەم پەیامە',
  revTitle:'➥ گەڕانەوە بۆ ئەم پەیامە؟',
  revText:'ئەم پەیامە و هەموو ئەوەی دوای دێت لە دانیشتنەکە دەسڕدرێتەوە و دەگەڕێیتەوە بۆ پێش ئەم پەیامە، وەک OpenCode. دەقی پەیامەکە دەگەڕێتەوە ناو بۆکسی نووسین بۆ دەستکاری و ناردنەوە.',
  cancel:'هەڵوەشاندنەوە',revOk:'بەڵێ، بگەڕێوە ➥',
  revDone:'گەڕایتەوە بۆ پێش پەیامەکە ➥ دەقەکە لە بۆکسی نووسینە',
  running:'کاردەکات…',copy:'کۆپیکردنی وەڵام',copied:'کۆپی کرا ✓'},
 ar:{stop:'■ إيقاف',stopping:'جارٍ الإيقاف…',stopped:'تم الإيقاف ■',
  think:'التفكير',revert:'الرجوع إلى ما قبل هذه الرسالة',
  revTitle:'➥ الرجوع إلى هذه الرسالة؟',
  revText:'ستُحذف هذه الرسالة وكل ما بعدها من الجلسة وستعود إلى ما قبلها، مثل OpenCode. سيعود نص الرسالة إلى مربع الكتابة للتعديل وإعادة الإرسال.',
  cancel:'إلغاء',revOk:'نعم، ارجع ➥',
  revDone:'رجعت إلى ما قبل الرسالة ➥ النص في مربع الكتابة',
  running:'يعمل…',copy:'نسخ الرد',copied:'تم النسخ ✓'},
 en:{stop:'■ Stop',stopping:'Stopping…',stopped:'Stopped ■',
  think:'Thinking',revert:'Revert to before this message',
  revTitle:'➥ Revert to this message?',
  revText:'This message and everything after it will be removed from the session and you will go back to before it, like OpenCode. The message text returns to the writing box for editing and resending.',
  cancel:'Cancel',revOk:'Yes, revert ➥',
  revDone:'Reverted to before the message ➥ text is in the writing box',
  running:'Running…',copy:'Copy answer',copied:'Copied ✓'}}[LANG]||{};

/* 3.24 i18n: each language fully itself (proper names kept) */
const I18N={
 ar:{'دانیشتنەکان':'الجلسات','مۆدێلەکان':'النماذج','نوێ':'جديد',
 'داخستن':'إغلاق','هەڵوەشاندنەوە':'إلغاء','ناو':'الاسم','جۆر':'النوع',
 'پڕۆڤایدەرەکان':'المزودون','+ زیادکردنی پڕۆڤایدەر':'+ إضافة مزود',
 'زیاد بکە و مۆدێلەکان بهێنە':'أضف واجلب النماذج',
 'نوێکردنەوەی لیستەکە':'تحديث القائمة','لێرە بنووسە…':'اكتب هنا…',
 'گەڕان بە ناوی مۆدێل…':'ابحث باسم النموذج…',
 'بۆ نموونە: My Provider':'مثال: My Provider',
 'دۆخی خۆکار چالاکە':'الوضع التلقائي مفعّل',
 'گەڕانەوە':'رجوع','سڕینەوە':'حذف','ناوگۆڕین':'إعادة تسمية',
 'پینکردن':'تثبيت','تاقیکردنەوەی هەموو':'اختبار الكل',
 'هێنانی مۆدێلەکان':'جلب النماذج','پاشەکەوتکردن':'حفظ',
 'دانیشتنی نوێ':'جلسة جديدة','گەڕان':'بحث',
 'OpenCode خۆڕایی':'OpenCode مجاني','پڕۆڤایدەرەکانی خۆم':'مزودوني',
 'کار ناکات':'لا يعمل','چاوەڕێ بکە':'انتظر'},
 en:{'دانیشتنەکان':'Sessions','مۆدێلەکان':'Models','نوێ':'New',
 'داخستن':'Close','هەڵوەشاندنەوە':'Cancel','ناو':'Name','جۆر':'Type',
 'پڕۆڤایدەرەکان':'Providers','+ زیادکردنی پڕۆڤایدەر':'+ Add provider',
 'زیاد بکە و مۆدێلەکان بهێنە':'Add and fetch models',
 'نوێکردنەوەی لیستەکە':'Refresh list','لێرە بنووسە…':'Write here…',
 'گەڕان بە ناوی مۆدێل…':'Search by model name…',
 'بۆ نموونە: My Provider':'e.g. My Provider',
 'دۆخی خۆکار چالاکە':'Auto mode on',
 'گەڕانەوە':'Revert','سڕینەوە':'Delete','ناوگۆڕین':'Rename',
 'پینکردن':'Pin','تاقیکردنەوەی هەموو':'Test all',
 'هێنانی مۆدێلەکان':'Fetch models','پاشەکەوتکردن':'Save',
 'دانیشتنی نوێ':'New session','گەڕان':'Search',
 'OpenCode خۆڕایی':'OpenCode free','پڕۆڤایدەرەکانی خۆم':'My providers',
 'کار ناکات':'not working','چاوەڕێ بکە':'please wait'}};
function applyI18n(root){
 const d=I18N[LANG]; if(!d)return;
 const keys=Object.keys(d).sort((a,b)=>b.length-a.length);
 const tr=t=>{let o=t;keys.forEach(k=>{if(o.indexOf(k)>=0)o=o.split(k).join(d[k])});return o};
 const w=document.createTreeWalker(root||document.body,NodeFilter.SHOW_TEXT);
 const nodes=[];while(w.nextNode())nodes.push(w.currentNode);
 nodes.forEach(n=>{const v=tr(n.nodeValue);if(v!==n.nodeValue)n.nodeValue=v});
 document.querySelectorAll('[placeholder]').forEach(e=>{
  e.placeholder=tr(e.placeholder)});
 document.documentElement.lang=LANG==='ar'?'ar':LANG==='en'?'en':'ckb';
 document.documentElement.dir=LANG==='en'?'ltr':'rtl';}
document.addEventListener('DOMContentLoaded',()=>applyI18n());
new MutationObserver(m=>{if(I18N[LANG])m.forEach(x=>x.addedNodes.forEach(
 n=>{if(n.nodeType===1)applyI18n(n)}))}).observe(document.body,
 {childList:true,subtree:true});

function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}
function fmt(s){let h=esc(s);
 h=h.replace(/```[a-zA-Z0-9_-]*\n?([\s\S]*?)```/g,(m,c)=>'<pre>'+c+'</pre>');
 h=h.replace(/`([^`\n]+)`/g,'<code>$1</code>');
 h=h.replace(/\*\*([^\n*]+)\*\*/g,'<b>$1</b>');return h}
function scrollEnd(){term.scrollTop=term.scrollHeight}
/* 3.28 scroll buttons: up = top in 1s, down = bottom in 0.25s */
(function(){
 const wrap=document.getElementById('scrollbtns'),
  up=document.getElementById('scrollup'),
  down=document.getElementById('scrolldown');
 const labels={ku:['بۆ سەرەوە','بۆ خوارەوە'],
  ar:['إلى الأعلى','إلى الأسفل'],
  en:['Scroll to top','Scroll to bottom']};
 const lb=labels[LANG]||labels.ku;
 up.title=lb[0];up.setAttribute('aria-label',lb[0]);
 down.title=lb[1];down.setAttribute('aria-label',lb[1]);
 function target(){
  const sp=document.getElementById('sesspanel');
  return (sp&&sp.classList.contains('open'))?sp:term;
 }
 let lastScroll=0;
 function update(){
  const el=target(),max=el.scrollHeight-el.clientHeight;
  const idle=performance.now()-lastScroll>1400;
  wrap.style.bottom=(el===term)?'':'calc(18px + env(safe-area-inset-bottom))';
  up.classList.toggle('hide',idle||el.scrollTop<80);
  down.classList.toggle('hide',idle||max-el.scrollTop<80);
 }
 let raf=0;
 function animate(el,to,dur){
  cancelAnimationFrame(raf);
  const from=el.scrollTop,dist=to-from,t0=performance.now();
  if(!dist)return;
  const step=now=>{
   const p=Math.min(1,(now-t0)/dur),e=1-Math.pow(1-p,3);
   el.scrollTop=from+dist*e;
   if(p<1)raf=requestAnimationFrame(step);else update();
  };
  raf=requestAnimationFrame(step);
 }
 up.onclick=()=>animate(target(),0,1000);
 down.onclick=()=>{const el=target();animate(el,el.scrollHeight,250)};
 ['touchstart','wheel'].forEach(ev=>
  document.addEventListener(ev,()=>cancelAnimationFrame(raf),
   {passive:true,capture:true}));
 document.addEventListener('scroll',()=>{lastScroll=performance.now();update()},{passive:true,capture:true});
 window.addEventListener('resize',update);
 new MutationObserver(update).observe(document.body,
  {attributes:true,subtree:true,attributeFilter:['class']});
 update();setInterval(update,400);
})();

/* 3.22 keyboard rule: the soft keyboard opens ONLY when yusf himself
   taps the input box. No programmatic focus anywhere; blur on send;
   at turn end blur only if he did not tap the box during the turn;
   tapping elsewhere in the chat closes it. */
let kbUserTap=false;
inp.addEventListener('pointerdown',()=>{kbUserTap=true});
inp.addEventListener('touchstart',()=>{kbUserTap=true},{passive:true});
inp.addEventListener('blur',()=>{kbUserTap=false});
function kbBlur(){kbUserTap=false;if(document.activeElement===inp)inp.blur()}
function kbEndTurn(){if(!kbUserTap&&document.activeElement===inp)inp.blur()}
document.addEventListener('pointerdown',e=>{
 const t=e.target;
 if(t===inp||t.closest('#promptbox'))return;
 if(t.closest('input,select,textarea'))return;
 if(document.activeElement===inp)inp.blur()});
function line(cls,mark,text,html){
 const d=document.createElement('div');d.className='line '+cls;
 const mk=document.createElement('span');mk.className='mark';mk.textContent=mark;
 const b=document.createElement('div');b.className='body';b.setAttribute('dir','auto');
 if(html)b.innerHTML=html;else b.textContent=text;
 d.appendChild(mk);d.appendChild(b);chat.appendChild(d);
 b._wrap=d;scrollEnd();return b}
/* 3.33: copy button under each completed AI answer. Copies ONLY
   the exact raw answer text of that message segment (line breaks
   and markdown preserved) - never thinking, tool cards or labels. */
function addCopyBtn(wrap,text){
 if(!wrap||!text||!String(text).trim()||wrap._copyDone)return;
 wrap._copyDone=true;
 const row=document.createElement('div');row.className='copyrow';
 const btn=document.createElement('button');btn.className='copybtn';
 btn.type='button';
 btn.innerHTML=ICON.copy+'<span></span>';
 const lab=btn.querySelector('span');
 lab.textContent=L.copy||'Copy answer';
 btn.title=L.copy||'Copy answer';
 btn.setAttribute('aria-label',btn.title);
 let timer=0;
 btn.onclick=async()=>{
  const t=String(text);let ok=false;
  try{if(window.CyberCopy&&CyberCopy.copy){CyberCopy.copy(t);ok=true}}
  catch(e){}
  if(!ok){try{await navigator.clipboard.writeText(t);ok=true}catch(e){}}
  if(!ok){try{const ta=document.createElement('textarea');
   ta.value=t;ta.style.position='fixed';ta.style.opacity='0';
   document.body.appendChild(ta);ta.focus();ta.select();
   ok=document.execCommand('copy');ta.remove()}catch(e){}}
  if(ok){btn.classList.add('done');
   btn.innerHTML=ICON.check+'<span></span>';
   btn.querySelector('span').textContent=L.copied||'Copied \u2713';
   clearTimeout(timer);
   timer=setTimeout(()=>{btn.classList.remove('done');
    btn.innerHTML=ICON.copy+'<span></span>';
    btn.querySelector('span').textContent=L.copy||'Copy answer'},1600)}};
 row.appendChild(btn);
 if(wrap.after)wrap.after(row);else chat.appendChild(row);
 return btn}
function userLine(m){
 const b=line('userline','>',m.text);
 const row=document.createElement('div');
 row.className='revrow'+(m.id?' show':'');
 const btn=document.createElement('button');btn.className='revbtn';
 btn.innerHTML=ICON.revert+'<span>\u27a5 \u06af\u06d5\u0695\u0627\u0646\u06d5\u0648\u06d5</span>';
 btn.title=L.revert||'Revert';
 if(m.id)btn.dataset.id=m.id;else btn.disabled=true;
 btn.onclick=()=>askRevert(btn.dataset.id,m.text);
 row.appendChild(btn);chat.appendChild(row);scrollEnd();
 return btn}
let revPending=null;
function askRevert(id,text){
 if(busy||!id)return;revPending={id:id,text:text};
 document.getElementById('revtitle').textContent=L.revTitle;
 document.getElementById('revtext').textContent=L.revText;
 document.getElementById('revprev').textContent=text;
 document.getElementById('revcancel').textContent=L.cancel;
 document.getElementById('revok').textContent=L.revOk;
 document.getElementById('revmodal').classList.add('open')}
function closeRev(){revPending=null;
 document.getElementById('revmodal').classList.remove('open')}
document.getElementById('revcancel').onclick=closeRev;
document.getElementById('revmodal').onclick=e=>{
 if(e.target.id==='revmodal')closeRev()};
document.getElementById('revok').onclick=async()=>{
 if(!revPending)return;const id=revPending.id;closeRev();
 try{const j=await pj('/revert',{id:id});
  renderHist(j.history||[]);
  inp.value=j.text||'';inp.dispatchEvent(new Event('input'));
  status.textContent=(j.note||L.revDone);scrollEnd();/*3.22: no auto keyboard; yusf taps the box himself*/
 }catch(e){line('err','●','هەڵە: '+e.message)}};
function toolSummary(name,input){
 const c=cleanToolInput(name,input);
 return c?c.split('\n')[0].slice(0,140):''}
function cleanToolInput(name,input){
 /* 3.22: expanded view shows the clean command/content only,
    never the raw JSON envelope. Partial (still streaming) JSON is
    unwrapped best-effort; if nothing clean yet, show nothing. */
 const raw=unescU(String(input||'')).trim();
 if(!raw)return '';
 try{const o=JSON.parse(raw);
  if(o&&typeof o==='object'){
   if(o.command)return String(o.command);
   const head=o.file_path||o.path||o.url||o.pattern||o.query||'';
   const parts=[];
   if(head)parts.push(String(head));
   if(o.description&&o.description!==head)parts.push(String(o.description));
   if(o.content)parts.push(String(o.content));
   if(o.old_string)parts.push('- '+String(o.old_string));
   if(o.new_string)parts.push('+ '+String(o.new_string));
   if(o.prompt&&!parts.length)parts.push(String(o.prompt));
   if(parts.length)return parts.join('\n');
   const vals=Object.keys(o).filter(k=>typeof o[k]==='string')
    .map(k=>o[k]);
   return vals.join('\n')}}
 catch(e){}
 if(raw[0]==='{'){
  const m=raw.match(/"(?:command|file_path|path|pattern|url|query|description)"\s*:\s*"((?:[^"\\]|\\.)*)/);
  if(m){try{return JSON.parse('"'+m[1]+'"')}catch(e){return m[1]}}
  return ''}
 return raw}

const _svg=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '+
 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '+
 'aria-hidden="true">'+p+'</svg>';
const ICON={
 bash:_svg('<path d="M4 17l6-5-6-5"/><path d="M12 19h8"/>'),
 write:_svg('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>'),
 read:_svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4H6.5A2.5 2.5 0 0 0 4 6.5Z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
 search:_svg('<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>'),
 tool:_svg('<path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7Z"/>'),
 think:_svg('<path d="M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/>'),
 check:_svg('<path d="M20 6L9 17l-5-5"/>'),
 x:_svg('<path d="M18 6L6 18M6 6l12 12"/>'),
 spin:_svg('<path d="M21 12a9 9 0 1 1-6.2-8.6"/>'),
 out:_svg('<path d="M9 10l-5 5 5 5"/><path d="M20 4v7a4 4 0 0 1-4 4H4"/>'),
 info:_svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>'),
 slash:_svg('<path d="M16 4L8 20"/>'),
 send:_svg('<path d="M12 19V5"/><path d="M5 12l7-7 7 7"/>'),
 stop:'<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'+'<rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>',
 chev:_svg('<path d="M6 9l6 6 6-6"/>'),
 copy:_svg('<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'),
 revert:_svg('<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>')};
const toolBlocks={};
function toolKind(name){const n=String(name||'').toLowerCase();
 if(/bash|shell|exec|command|terminal/.test(n))
  return['bash','تێرمیناڵ','$ command'];
 if(/write|edit|create|patch|apply/.test(n))
  return['write','نووسینی فایل','writing'];
 if(/read|view|open|cat/.test(n))
  return['read','خوێندنەوە','reading'];
 if(/search|grep|find|glob/.test(n))
  return['search','گەڕان','search'];
 return['tool','ئامراز','تێخستن']}
let lastToolSig='',lastToolId=null;
function toolBlock(id,name,input){
 id=id||('t'+Math.random());
 if(toolBlocks[id]){const ex=toolBlocks[id];
  /* 3.39: a placeholder card (input/output arrived first) gets
     its real name + command when the tool event lands */
  if(name&&name!=='tool'&&ex.name==='tool'){ex.name=name;
   const tn=ex.body.querySelector('.tname');
   if(tn)tn.textContent=name}
  if(input)toolInput(id,input,true);
  return ex}
 /* 3.38/3.39: same step re-delivered under a new id reuses the
    one card ONLY while it is still running. The same bash
    command run again after finishing is a new, visible card. */
 const sig=name+'|'+String(input||'');
 if(input&&sig===lastToolSig&&lastToolId&&toolBlocks[lastToolId]
    &&!toolBlocks[lastToolId].done){
  toolBlocks[id]=toolBlocks[lastToolId];
  return toolBlocks[id]}
 if(input){lastToolSig=sig;lastToolId=id}
 const k=toolKind(name);
 const b=line('tool tool-'+k[0],'','');
 /* 3.22: COLLAPSED by default like OpenCode: one short header line
    (icon, name, brief summary, status/time, chevron). Tap header to
    expand/collapse. Detail (clean command + output) starts hidden. */
 b.innerHTML='<span class="tprog"></span>'+
  '<span class="thead" role="button" tabindex="-1" aria-expanded="false">'+
  '<span class="ticon">'+ICON[k[0]]+'</span>'+
  '<span class="tmeta"><span class="tname">'+esc(name)+'</span>'+
  '<span class="tsum"></span></span>'+
  '<span class="tstate run"></span>'+
  '<span class="tchev">'+ICON.chev+'</span></span>'+
  '<div class="tlive"></div>'+
  '<div class="tdetail"><div class="tdetail-in">'+
  '<div class="tprewrap"><div class="tprehead">'+
  '<span class="tdots"><i></i><i></i><i></i></span>'+
  '<span class="tprelabel">'+esc(k[2])+'</span></div>'+
  '<pre class="tin"></pre></div>'+
  '</div></div>';
 const tb={body:b,name:name,raw:'',start:Date.now(),timer:null,open:false,
  sum:b.querySelector('.tsum'),state:b.querySelector('.tstate'),
  head:b.querySelector('.thead'),live:b.querySelector('.tlive'),
  detail:b.querySelector('.tdetail-in'),
  pre:b.querySelector('.tin'),out:null,outText:''};
 tb.head.onclick=()=>{tb.open=!tb.open;
  b._wrap.classList.toggle('open',tb.open);
  tb.head.setAttribute('aria-expanded',tb.open?'true':'false');
  if(tb.open&&tb.out)tb.out.scrollTop=tb.out.scrollHeight};
 const tick=()=>{tb.state.innerHTML=ICON.spin+'<span>'+
  Math.max(0,Math.round((Date.now()-tb.start)/1000))+'s</span>'};
 tick();tb.timer=setInterval(tick,1000);
 toolBlocks[id]=tb;
 if(input)toolInput(id,input,true);
 scrollEnd();return tb}
function unescU(t){return String(t).replace(/\\u([0-9a-fA-F]{4})/g,
 (m,h)=>String.fromCharCode(parseInt(h,16)))}
function toolInput(id,text,replace){
 const tb=toolBlocks[id]||toolBlock(id,'tool','');
 if(/question/i.test(tb.name)){
  try{const o=JSON.parse(replace?text:tb.raw+text);
   if(o&&o.questions&&!tb._qcard){tb._qcard=1;
    if(tb.body._wrap)tb.body._wrap.style.display='none';
    questionCard(null,o.questions,'claude')}}catch(e){}
  return}
 if(replace)tb.raw=text;else tb.raw+=text;
 const clean=cleanToolInput(tb.name,tb.raw);
 tb.pre.textContent=clean;
 const sum=clean?clean.split('\n')[0].slice(0,140):'';
 if(sum)tb.sum.textContent=sum;
 if(!tb.outText)tb.live.textContent=sum||'';
 tb.pre.scrollTop=tb.pre.scrollHeight}
function toolOutput(id,text,err){
 const tb=toolBlocks[id]||toolBlock(id,'tool','');
 if(!tb.out){const w=document.createElement('div');
  w.className='treswrap'+(err?' err':'');
  w.innerHTML='<div class="treslabel">'+ICON.out+
   '<span>دەرچوون</span></div><pre class="tres"></pre>';
  tb.detail.appendChild(w);tb.out=w.querySelector('pre');tb.outWrap=w}
 if(err&&tb.outWrap)tb.outWrap.classList.add('err');
 if(text){tb.outText+=text;tb.out.textContent=tb.outText;
  tb.out.scrollTop=tb.out.scrollHeight;
  const lines=tb.outText.split('\n').filter(x=>x.trim());
  if(lines.length)tb.live.textContent=lines[lines.length-1].slice(0,140)}
 if(err)tb.out.style.color='#e07a5f'}
function toolDone(id,err){
 const tb=toolBlocks[id];if(!tb)return;tb.done=true;
 if(tb.timer)clearInterval(tb.timer);
 const secs=Math.max(0,Math.round((Date.now()-tb.start)/1000));
 tb.state.innerHTML=(err?ICON.x:ICON.check)+'<span>'+secs+'s</span>';
 tb.state.className='tstate '+(err?'bad':'ok');
 tb.live.textContent='';
 if(tb.body._wrap)tb.body._wrap.classList.add(err?'errd':'done')}
let thinkBody=null,thinkText='',thinkSegs={},thinkOrder=[],
 lastThinkText='',lastThinkBody=null;
/* 3.41: ONE thinking card per TURN. Steps append into it with a
   separator; it is closed by default, tap toggles. Reset only
   on a new turn / fresh history render. */
let turnThinkBody=null,turnThinkParts=[];
function pruneEmptyThink(){
 document.querySelectorAll('.think').forEach(w=>{
  const t=w.querySelector('.ttext');
  if(!t||!thinkVisible(t.textContent))w.remove()})}
/* 3.37 dedupe: chunks carry part id+offset; a chunk already
   received for that id is dropped, overlap trimmed, replace
   swaps that part segment. Id-less chunks append as before. */
function dedupeRepeated(t){
 /* 3.38: "first. first." / "first.first." -> "first." ;
    cumulative+delta double-delivery collapses to one text */
 let x=String(t||'');
 for(let guard=0;guard<8;guard++){
  const tr=x.trim();let done=true;
  for(let i=1;i<tr.length;i++){
   const a=tr.slice(0,i).trim(),rest=tr.slice(i).trim();
   if(a&&a===rest){x=a;done=false;break}}
  if(done)break}
 return x}
function segAppend(segs,order,id,off,text,replace){
 text=text||'';
 if(!id){if(!segs.__anon){segs.__anon='';order.push('__anon')}
  /* cumulative anon snapshot replaces, never doubles */
  if(text&&segs.__anon&&text.indexOf(segs.__anon)===0)
   segs.__anon=text;
  else if(!(text&&segs.__anon&&
      segs.__anon.indexOf(text)===0&&text.length<segs.__anon.length))
   segs.__anon+=text;
  return}
 if(!(id in segs)){
  /* 3.38: a NEW part id carrying the cumulative text of an
     existing part (or its prefix) is the SAME step: merge
     into that part, never a second segment/card */
  if(text&&!replace&&(off==null||off===0)){
   for(const k of order){const v=segs[k];
    if(v&&text.indexOf(v)===0){segs[k]=text;return}
    if(v&&v.indexOf(text)===0)return}}
  segs[id]='';order.push(id)}
 if(replace){segs[id]=text;return}
 const cur=segs[id];
 if(off==null||off>=cur.length){
  /* delta that repeats the tail already shown: drop overlap */
  if(off==null&&cur&&text&&cur.slice(-text.length)===text&&
     dedupeRepeated(cur+text)===dedupeRepeated(cur))return;
  segs[id]=cur+text;return}
 if(off+text.length<=cur.length)return;
 segs[id]=cur+text.slice(cur.length-off)}
function segText(segs,order){return order.map(k=>segs[k]).join('')}
function thinkVisible(t){
 /* 3.41: a card needs a real letter/digit; punctuation or
    newline-only reasoning renders nothing */
 const s=String(t||'').replace(/[\u200b-\u200f\ufeff]/g,'').trim();
 return /[\p{L}\p{N}]/u.test(s)?s:''}
function thinkCard(){
 if(thinkBody)return thinkBody;
 if(turnThinkBody&&turnThinkBody._wrap&&
    turnThinkBody._wrap.isConnected){
  thinkBody=turnThinkBody;/* 3.41: reuse the one turn card */
  thinkBody._wrap.classList.remove('done');
  return thinkBody}
 thinkBody=line('think','','');
 turnThinkBody=thinkBody;
 /* 3.41: CLOSED by default always (live/history/restored);
    tap the header to open, tap again to close */
 thinkBody.innerHTML='<span class="tprog"></span>'+
  '<span class="thead" role="button" aria-expanded="false">'+
  '<span class="ticon">'+ICON.think+'</span>'+
  '<span class="tlabel">'+esc(L.think||'\u0628\u06cc\u0631\u06a9\u0631\u062f\u0646\u06d5\u0648\u06d5')+
  '<span class="tdots2"><i></i><i></i><i></i></span></span>'+
  '<span class="tchev">'+ICON.chev+'</span></span>'+
  '<div class="ttext" dir="auto"></div>';
 const tb=thinkBody;
 tb.querySelector('.thead').onclick=()=>{
  const open=tb._wrap.classList.toggle('open');
  tb.querySelector('.thead').setAttribute('aria-expanded',open)};
 return thinkBody}
function thinkRender(extra){
 const parts=turnThinkParts.slice();
 if(extra&&thinkVisible(extra)&&
    !parts.some(x=>x===extra||x.indexOf(extra)>=0))
  parts.push(extra);
 if(turnThinkBody)
  turnThinkBody.querySelector('.ttext').textContent=
   parts.join('\n\n\u2014\n\n')}
function thinkDelta(text,id,off,replace){
 /* 3.41: buffer first; card ONLY for letter/digit reasoning.
    Empty/punct parts render NOTHING and never remove a turn
    card that already holds real reasoning. */
 segAppend(thinkSegs,thinkOrder,id,off,text||'',replace);
 thinkText=dedupeRepeated(segText(thinkSegs,thinkOrder));
 if(!thinkVisible(thinkText)){
  if(!turnThinkParts.length&&thinkBody&&thinkBody._wrap){
   thinkBody._wrap.remove();
   if(turnThinkBody===thinkBody)turnThinkBody=null;
   thinkBody=null}
  return}
 thinkCard();
 thinkRender(thinkVisible(thinkText));
 scrollEnd()}
function thinkDone(){
 /* 3.41: finalize this step INTO the one turn card (closed);
    the card survives for the next command in the same turn.
    Empty/punct steps leave no card behind. */
 const norm=thinkVisible(dedupeRepeated(thinkText));
 if(norm){
  thinkCard();
  let merged=false;
  for(let i=0;i<turnThinkParts.length;i++){
   const x=turnThinkParts[i];
   if(x===norm||x.indexOf(norm)>=0){merged=true;break}
   if(norm.indexOf(x)===0){turnThinkParts[i]=norm;
    merged=true;break}}
  if(!merged)turnThinkParts.push(norm);
  thinkRender(null);
  lastThinkText=norm;lastThinkBody=turnThinkBody;
  if(turnThinkBody._wrap)
   turnThinkBody._wrap.classList.add('done')}
 else if(!turnThinkParts.length&&thinkBody&&thinkBody._wrap){
  thinkBody._wrap.remove();/* empty card never survives */
  if(turnThinkBody===thinkBody)turnThinkBody=null}
 pruneEmptyThink();
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[]}

const QL={ku:{q:'پرسیار',send:'وەڵام بنێرە',custom:'وەڵامی خۆت بنووسە…',
  sent:'وەڵامەکە نێردرا ✓',cancel:'هەڵوەشاندنەوە',
  perm:'ڕێگەدان پێویستە',allow:'ڕێگە بدە',deny:'ڕێگە مەدە',
  dwarn:'ئاگاداری: ئەمە کردارێکی سڕینەوەیە — داتا لەدەست دەچێت. بەبێ پشتڕاستکردنەوەی تۆ جێبەجێ ناکرێت.'},
 ar:{q:'سؤال',send:'إرسال الجواب',custom:'اكتب جوابك…',
  sent:'تم إرسال الجواب ✓',cancel:'إلغاء',perm:'يلزم إذن',
  allow:'سماح',deny:'رفض',
  dwarn:'تحذير: هذا إجراء حذف — ستفقد البيانات. لن ينفذ دون تأكيدك.'},
 en:{q:'Question',send:'Send answer',custom:'Write your answer…',
  sent:'Answer sent ✓',cancel:'Cancel',perm:'Permission needed',
  allow:'Allow',deny:'Deny',
  dwarn:'Warning: destructive action — data will be lost. It will not run without your confirmation.'}}[LANG]||
 {q:'پرسیار',send:'وەڵام بنێرە',custom:'وەڵامی خۆت بنووسە…',sent:'وەڵامەکە نێردرا ✓',
  cancel:'هەڵوەشاندنەوە',perm:'ڕێگەدان پێویستە',allow:'ڕێگە بدە',deny:'ڕێگە مەدە',
  dwarn:'ئاگاداری: ئەمە کردارێکی سڕینەوەیە.'};
let pendingAnswer=null;
function questionCard(id,questions,source){
 questions=(questions||[]).filter(q=>q&&(q.question||q.header));
 const b=line('qcard','','');
 if(!questions.length){
  b.innerHTML='<div class="qhead">'+esc(QL.q)+'</div>'+
   '<div class="qtext" dir="auto"></div>';
  b.querySelector('.qtext').textContent=
   LANG==='en'?'The model asked a question — write your answer below.':
   LANG==='ar'?'سأل النموذج سؤالاً — اكتب جوابك في الأسفل.':
   'مۆدێلەکە پرسیارێکی کرد — وەڵامەکەت لە خوارەوە بنووسە.';
  scrollEnd();return b}
 const chosen=questions.map(()=>new Set());
 let html='<div class="qhead">'+esc(QL.q)+'</div>';
 questions.forEach((q,qi)=>{
  html+='<div class="qtext" dir="auto">'+esc(q.question||q.header||'')+
   '</div><div class="qopts" data-qi="'+qi+'">'+
   (q.options||[]).map(o=>'<button class="qopt" dir="auto">'+
    esc(o.label||o)+
    (o.description?'<small>'+esc(o.description)+'</small>':'')+
    '</button>').join('')+'</div>'+
   '<input class="qcustom" data-qi="'+qi+'" dir="auto" placeholder="'+
   esc(QL.custom)+'">'});
 html+='<button class="qsend">'+esc(QL.send)+'</button>'+
  '<div class="qdone" style="display:none"></div>';
 b.innerHTML=html;
 b.querySelectorAll('.qopts').forEach(box=>{
  const qi=+box.dataset.qi;
  box.querySelectorAll('.qopt').forEach((btn,oi)=>{
   btn.onclick=()=>{
    const label=(questions[qi].options[oi]||{}).label||
     questions[qi].options[oi];
    if(questions[qi].multiple){
     chosen[qi].has(label)?chosen[qi].delete(label):chosen[qi].add(label);
     btn.classList.toggle('sel',chosen[qi].has(label))}
    else{chosen[qi]=new Set([label]);
     box.querySelectorAll('.qopt').forEach(x=>x.classList.remove('sel'));
     btn.classList.add('sel')}}})});
 const sendBtn=b.querySelector('.qsend');
 sendBtn.onclick=async()=>{
  const answers=questions.map((q,qi)=>{
   const custom=b.querySelector('.qcustom[data-qi="'+qi+'"]').value.trim();
   const arr=[...chosen[qi]];if(custom)arr.push(custom);return arr});
  if(answers.some(a=>!a.length))return;
  sendBtn.disabled=true;
  const done=b.querySelector('.qdone');
  try{
   if(source==='oc'&&id){
    const r=await fetch('/question-answer',{method:'POST',
     headers:{'Content-Type':'application/json'},
     body:JSON.stringify({id:id,answers:answers})});
    if(!r.ok)throw new Error(await r.text())}
   else{
    const txt=answers.map(a=>a.join('، ')).join('\n');
    if(busy){pendingAnswer=txt}
    else{inp.value=txt;go()}}
   done.textContent=QL.sent;done.style.display='block';
   sendBtn.style.display='none'}
  catch(e){sendBtn.disabled=false;
   done.textContent='هەڵە: '+e.message;done.style.display='block'}};
 scrollEnd();return b}
function permissionCard(ev){
 const b=line('qcard','','');
 const what=[ev.permission].concat(ev.patterns||[]).filter(Boolean).join(' ');
 b.innerHTML='<div class="qhead">'+esc(QL.perm)+'</div>'+
  '<div class="dwarn" dir="auto"></div>'+
  '<div class="qopts"><button class="qopt" data-r="once">'+
  esc(QL.allow)+'</button><button class="qopt" data-r="reject">'+
  esc(QL.deny)+'</button></div><div class="qdone" style="display:none"></div>';
 b.querySelector('.dwarn').textContent=QL.dwarn+' '+what;
 b.querySelectorAll('.qopt').forEach(btn=>{btn.onclick=async()=>{
  b.querySelectorAll('.qopt').forEach(x=>x.disabled=true);
  try{await fetch('/permission-answer',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({id:ev.id,reply:btn.dataset.r})});
   const d=b.querySelector('.qdone');d.textContent=QL.sent;
   d.style.display='block'}catch(e){}}});
 scrollEnd();return b}
let spinStart=0;
function startSpin(){spinStart=Date.now();const frames=['✻','✽','✶','✳','✢'];let i=0;
 spin.style.display='block';
 const tick=()=>{spin.textContent=frames[i++%frames.length]+' بیر دەکاتەوە…'+Math.max(0,Math.round((Date.now()-spinStart)/1000))+'s'};
 tick();spinTimer=setInterval(tick,350)}
function stopSpin(){spin.style.display='none';if(spinTimer)clearInterval(spinTimer)}
async function health(){try{const r=await fetch('/health');const j=await r.json();
 status.textContent=j.fcc?'ئامادەیە ✓':'FCC دەست پێ دەکات… چاوەڕێ بکە';
 if(!j.fcc)setTimeout(health,3000)}catch(e){status.textContent='…';setTimeout(health,3000)}}
function renderHist(hist){
 /* 3.38: fresh render of a stored session only; callers guard
    against blanking a live turn. Draft is never touched here. */
 for(const k in toolBlocks)delete toolBlocks[k];
 thinkBody=null;thinkText='';thinkSegs={};thinkOrder=[];
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;
 turnThinkBody=null;turnThinkParts=[];/*3.41*/
 replaySeen={};turnCtx=null;
 chat.innerHTML='';
 (hist||[]).forEach(m=>{
  if(m.role==='user')userLine(m);
  else{
   /* 3.41: one closed card per stored message; empty/punct
      thinking never resurrects */
   turnThinkBody=null;turnThinkParts=[];
   if(m.think&&thinkVisible(m.think)){
    lastThinkText='';lastThinkBody=null;
    thinkDelta(m.think,'hist-think-'+Math.random(),0);thinkDone()}
   (m.tools||[]).forEach(t=>{
    if(!t||(!t.name&&!t.input&&!t.output))return;
    const tid=t.id||('hist-'+Math.random());
    toolBlock(tid,t.name||'bash',t.input||'');
    if(t.output)toolOutput(tid,t.output,!!t.is_error);
    toolDone(tid,!!t.is_error)});
   const b=line('asst','●','',fmt(m.text));
   addCopyBtn(b._wrap,m.text)}});
 pruneEmptyThink();/*3.41*/
 turnThinkBody=null;turnThinkParts=[];
 if(!(hist||[]).length)line('sys','✻','سڵاو! لە Claude بپرسە — بە کوردی بنووسە. مۆدێل لە سەرەوە هەڵبژێرە؛ مۆدێلە خۆڕاییەکانی OpenCode کراونەتەوە ✓');
 scrollEnd()}
async function hist(){try{const r=await fetch('/history');
 const j=await r.json();
 if(j.active_id)activeSessionId=j.active_id;
 /* never blank: empty/short history while work is live or the
    DOM already shows a session means keep what is on screen */
 if(busy||streamingActive||jobAttached)return j;
 if(!(j.history||[]).length&&chat.children.length&&
    !(j.live_events||[]).length)return j;
 renderHist(j.history||[]);
 if(j.model&&typeof setCurModel==='function')setCurModel(j.model);
 if(j.draft&&!inp.value){inp.value=j.draft;
  inp.dispatchEvent(new Event('input'))}
 uiRestored=true;
 if(j.live_events&&j.live_events.length){
  resetTurnCtx(null);setBusy(true);
  replayEvents(j.live_events,'live:'+(j.live_job_id||'x'));
  status.textContent='Claude هێشتا کار دەکات…';startSpin()}
 else if(j.scroll){term.scrollTop=j.scroll}
 return j}catch(e){uiRestored=true;return null}}
document.getElementById('newb').onclick=async()=>{if(busy)return;
 await fetch('/new',{method:'POST'});chat.innerHTML='';
 line('sys','✻','دانیشتنی نوێ دەستی پێکرد ✓')};
document.getElementById('refreshb').onclick=()=>models(true);
inp.addEventListener('input',()=>{inp.style.height='auto';
 inp.style.height=Math.min(inp.scrollHeight,innerHeight*0.34)+'px'});
inp.addEventListener('keydown',e=>{
 if(slashOpen()){
  if(e.key==='ArrowDown'){e.preventDefault();moveSlash(1);return}
  if(e.key==='ArrowUp'){e.preventDefault();moveSlash(-1);return}
  if(e.key==='Escape'){e.preventDefault();closeSlash();return}
  if((e.key==='Enter'&&!e.shiftKey)||e.key==='Tab'){
   if(slashItems.length){e.preventDefault();
    pickSlash(slashItems[slashSel]);return}}}
 if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();go()}});
let stopping=false,turnStopped=false;/*3.40*/
function setBusy(v){busy=v;stopping=false;
 send.classList.toggle('stopmode',v);
 send.classList.remove('stopping');send.disabled=false;
 send.innerHTML=v?ICON.stop:ICON.send;
 send.title=v?(L.stop||'Stop'):'\u0628\u0646\u06ce\u0631\u06d5';
 send.setAttribute('aria-label',send.title)}
function stopReq(){if(!busy||stopping)return;stopping=true;
 turnStopped=true;thinkDone();ctxFinish();stopSpin();
 send.classList.add('stopping');send.innerHTML=ICON.spin;
 send.title=L.stopping||'\u2026';
 status.textContent=L.stopping||'\u2026';
 fetch('/stop',{method:'POST'}).then(()=>{
  setBusy(false);stopSpin();
  status.textContent=L.stopped||'\u0648\u06d5\u0633\u062a\u06ce\u0646\u0631\u0627';
  inp.focus()}).catch(()=>{setBusy(false);stopSpin()})}
send.onclick=()=>{if(busy){stopReq();return}go()};
send.innerHTML=ICON.send;
/* 3.38: session never lost. Draft/scroll saved continuously,
   restored on reload/restart; running job reattaches by event
   index; tab/section switching never clears anything. */
let activeSessionId=null,streamingActive=false,jobAttached=false;
let uiRestored=false;
let replaySeen={},turnCtx=null;
function saveUiState(){
 if(!uiRestored)return;/* never overwrite stored draft pre-restore */
 try{const body=JSON.stringify({session_id:activeSessionId,
  draft:inp.value,scroll:term.scrollTop});
  if(navigator.sendBeacon)navigator.sendBeacon('/ui-state',
   new Blob([body],{type:'application/json'}));
  else fetch('/ui-state',{method:'POST',keepalive:true,
   headers:{'Content-Type':'application/json'},body})}
 catch(e){}}
let uiSaveTimer=null;
function saveUiSoon(){if(uiSaveTimer)clearTimeout(uiSaveTimer);
 uiSaveTimer=setTimeout(saveUiState,350)}
inp.addEventListener('input',saveUiSoon);
term.addEventListener('scroll',saveUiSoon,{passive:true});
document.addEventListener('visibilitychange',()=>{
 if(document.visibilityState==='hidden')saveUiState();
 else jobRecover()});
window.addEventListener('pagehide',saveUiState);
window.addEventListener('pageshow',()=>jobRecover());
window.addEventListener('focus',()=>jobRecover());
function resetTurnCtx(revBtn){
 turnCtx={cur:null,acc:'',segs:{},order:[],revBtn:revBtn||null};
 lastThinkText='';lastThinkBody=null;lastToolSig='';lastToolId=null;
 turnThinkBody=null;turnThinkParts=[]/*3.41: new turn, new card*/}
function ctxEnsure(){if(!turnCtx)resetTurnCtx(null);
 if(!turnCtx.cur)turnCtx.cur=line('asst streaming','\u25cf','');
 return turnCtx.cur}
function ctxFinish(){if(turnCtx&&turnCtx.cur){
 turnCtx.cur.innerHTML=fmt(turnCtx.acc);
 if(turnCtx.cur._wrap){turnCtx.cur._wrap.classList
  .remove('streaming');addCopyBtn(turnCtx.cur._wrap,turnCtx.acc)}}}
function ctxClearSeg(){if(turnCtx){turnCtx.cur=null;turnCtx.acc='';
 turnCtx.segs={};turnCtx.order=[]}}
function handleEv(ev){
 if(turnStopped&&['think','delta','tool','tool_input',
  'tool_output','tool_result','wait'].includes(ev.t))return;
 if(!turnCtx)resetTurnCtx(null);
 const revBtn=turnCtx.revBtn;
 if(ev.t==='user'&&ev.id&&revBtn){revBtn.dataset.id=ev.id;
  revBtn.disabled=false}
 else if(ev.t==='think'){thinkDelta(ev.text||'',ev.id,ev.off,
  ev.replace)}
 else if(ev.t==='delta'){thinkDone();
  segAppend(turnCtx.segs,turnCtx.order,ev.id,ev.off,
   ev.text||'',ev.replace);
  turnCtx.acc=dedupeRepeated(segText(turnCtx.segs,turnCtx.order));
  ctxEnsure().innerHTML=fmt(turnCtx.acc);scrollEnd()}
 else if(ev.t==='tool'){thinkDone();ctxFinish();
  toolBlock(ev.id,ev.name,ev.input);ctxClearSeg()}
 else if(ev.t==='tool_input'){toolInput(ev.id,ev.text||'',ev.replace)}
 else if(ev.t==='tool_input_done'){}
 else if(ev.t==='tool_output'){toolOutput(ev.id,ev.text||'',false)}
 else if(ev.t==='tool_result'){thinkDone();
  if(ev.text)toolOutput(ev.id,ev.text,ev.is_error);
  else if(ev.is_error)toolOutput(ev.id,'',true);
  toolDone(ev.id,ev.is_error);ctxFinish();ctxClearSeg()}
 else if(ev.t==='question'){thinkDone();ctxFinish();
  questionCard(ev.id,ev.questions,'oc');ctxClearSeg()}
 else if(ev.t==='permission'){thinkDone();permissionCard(ev)}
 else if(ev.t==='question_done'){}
 else if(ev.t==='step'){if(ev.text)line('step','','',
  '<span class="stepic">'+ICON.info+'</span><span dir="auto">'+
  esc(ev.text)+'</span>')}
 else if(ev.t==='error'){thinkDone();ctxFinish();ctxClearSeg();
  line('err','\u25cf',ev.text);
  if(ev.restore_input&&!inp.value)inp.value=ev.restore_input}
 else if(ev.t==='vpn_alert'){thinkDone();ctxFinish();ctxClearSeg();
  stopSpin();setBusy(false);vpnCard(ev);
  if(ev.restore_input){inp.value=ev.restore_input;
   inp.style.height='auto'}}
 else if(ev.t==='queued'){status.textContent=
  '\u0644\u06d5 \u0695\u06cc\u0632\u062f\u0627\u06cc\u06d5 ('+ev.pos+')'}
 else if(ev.t==='notice'){thinkDone();line('sys','\u273b',ev.text);
  if(ev.restore_input&&!inp.value)inp.value=ev.restore_input}
 else if(ev.t==='system'&&ev.model){status.textContent=ev.model;
  var hm=document.getElementById('hdr-model');
  hm.textContent=ev.model;hm.title=ev.model}
 else if(ev.t==='wait'){status.textContent=ev.text}
 else if(ev.t==='stopped'){turnStopped=true;thinkDone();
  ctxFinish();stopSpin();setBusy(false);
  status.textContent=L.stopped||'\u0648\u06d5\u0633\u062a\u06ce\u0646\u0631\u0627'}
 else if(ev.t==='done'){thinkDone();stopSpin();
  if(turnStopped)setBusy(false)}
}
function replayEvents(events,source){
 const from=replaySeen[source]||0;
 (events||[]).forEach((ev,i)=>{if(i>=from)handleEv(ev)});
 replaySeen[source]=(events||[]).length;
 pruneEmptyThink()/*3.41: replay never leaves empty cards*/}
async function go(){const text=inp.value.trim();if(!text)return;
 if(busy){try{await fetch('/queue',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({text})});
  inp.value='';inp.style.height='auto';
  line('sys','✻','\u0644\u06d5 \u0695\u06cc\u0632\u062f\u0627\u06cc\u06d5 \u2014 \u0628\u06d5\u062e\u06c6\u06a9\u0627\u0631 \u062f\u06d5\u0646\u06ce\u0631\u062f\u0631\u06ce\u062a: '+text)}
  catch(e){}return}
 closeSlash();kbBlur();/*3.22: sending closes keyboard, never reopens*/
 if(text==='/help'){inp.value='';inp.style.height='auto';
  line('sys','\u273b',SLASH.map(c=>c[0]+' \u2014 '+c[1]).join('\n'));
  return}
 if(text==='/clear'){inp.value='';inp.style.height='auto';
  document.getElementById('newb').click();return}
 if(text==='/model'){inp.value='';inp.style.height='auto';kbBlur();
  term.scrollTo({top:0,behavior:'smooth'});
  status.textContent='مۆدێل لە سەرەوە هەڵبژێرە ↑';return}
 turnStopped=false;setBusy(true);streamingActive=true;
 inp.value='';inp.style.height='auto';saveUiState();
 const revBtn=userLine({text:text});
 status.textContent=curModel||'…';startSpin();
 resetTurnCtx(revBtn);
 try{const r=await fetch('/send',{method:'POST',
   headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
  const rd=r.body.getReader(),dec=new TextDecoder();let buf='';
  while(true){const{done,value}=await rd.read();if(done)break;
   buf+=dec.decode(value,{stream:true});let i;
   while((i=buf.indexOf('\n'))>=0){const l=buf.slice(0,i);buf=buf.slice(i+1);
    if(!l.trim())continue;let ev;try{ev=JSON.parse(l)}catch(e){continue}
    handleEv(ev)
   }}
  thinkDone();ctxFinish()}
 catch(e){/* 3.38: fetch abort (tab switch/reload) never
   stops work and never clears the session: reattach */
   streamingActive=false;await jobRecover();
   if(jobAttached){scrollEnd();return}}
 streamingActive=false;
 if(!jobAttached)setBusy(false);
 stopSpin();
 if(pendingAnswer){const t=pendingAnswer;pendingAnswer=null;
  inp.value=t;go()}
 if(revBtn.parentElement)revBtn.parentElement.classList.add('show');
 scrollEnd();
 status.textContent=turnStopped?(L.stopped||'وەستێنرا'):'ئامادەیە ✓';kbEndTurn()}
const SLASH=[['/help','Show commands',1],['/clear','New conversation',1],
['/model','Choose model',1],['/compact','Compact conversation'],
['/cost','Token cost and usage'],['/status','Session status'],
['/context','Context usage'],['/usage','Plan usage limits'],
['/init','Create CLAUDE.md'],['/memory','Edit memory files'],
['/config','Settings'],['/permissions','Tool permissions'],
['/agents','Subagents'],['/mcp','MCP servers'],['/hooks','Hooks'],
['/todos','Todo list'],['/review','Review code changes'],
['/doctor','Check installation'],['/resume','Resume a conversation'],
['/rewind','Rewind conversation'],['/export','Export conversation'],
['/add-dir','Add a working directory',2],['/ide','IDE integration'],
['/vim','Vim mode'],['/output-style','Output style'],
['/statusline','Status line'],['/terminal-setup','Terminal keys'],
['/bug','Report a bug'],['/release-notes','Release notes'],
['/login','Sign in'],['/logout','Sign out'],['/upgrade','Upgrade plan'],
['/privacy-settings','Privacy settings'],['/install-github-app','GitHub app'],
['/effort','Reasoning effort'],['/fast','Fast mode'],
['/plan','Plan mode'],['/tasks','Background tasks'],
['/diff','View diff'],['/copy','Copy last reply'],
['/export','Export conversation'],['/rename','Rename session',2],
['/fork','Fork session'],['/sandbox','Sandbox settings'],
['/statusline','Status line'],['/keybindings','Keybindings (terminal)'],
['/exit','Exit (terminal)'],['/quit','Quit (terminal)']];
const slashmenu=document.getElementById('slashmenu');
let slashItems=[],slashSel=0,slashLastQ=null;
function slashOpen(){return slashmenu.classList.contains('open')}
function closeSlash(){slashmenu.classList.remove('open');
 slashItems=[];slashLastQ=null}
function pickSlash(c){closeSlash();
 if(c[2]===2){inp.value=c[0]+' ';
  inp.dispatchEvent(new Event('input'));return}/*3.22: keyboard already open from his own typing; never force it*/
 inp.value=c[0];go()}
function renderSlash(){
 const v=inp.value;
 if(!/^\/[\w-]*$/.test(v)){closeSlash();return}
 const q=v.slice(1).toLowerCase();
 if(q!==slashLastQ){slashSel=0;slashLastQ=q}
 slashItems=SLASH.filter(c=>!q||
  c[0].slice(1).toLowerCase().startsWith(q)||
  c[0].toLowerCase().includes(q)||c[1].toLowerCase().includes(q));
 slashSel=Math.min(slashSel,Math.max(0,slashItems.length-1));
 slashmenu.innerHTML='<div class="slashhead">'+
  '<span class="slashhead-t">فەرمانەکانی Claude</span>'+
  '<span class="slashcount">'+slashItems.length+' / '+SLASH.length+
  '</span></div>';
 if(!slashItems.length){
  const d=document.createElement('div');d.className='slashempty';
  d.textContent='هیچ فەرمانێک نەدۆزرایەوە';
  slashmenu.appendChild(d)}
 slashItems.forEach((c,i)=>{
  const b=document.createElement('button');b.type='button';
  b.className='slashitem'+(i===slashSel?' sel':'');
  b.innerHTML='<span class="slashic">'+ICON.slash+'</span>'+
   '<span class="cmd">'+esc(c[0])+'</span>'+
   '<span class="desc">'+esc(c[1])+'</span>'+
   (i===slashSel?'<span class="kbd">↵</span>':'');
  b.onmousedown=e=>e.preventDefault();
  b.onclick=()=>pickSlash(c);
  slashmenu.appendChild(b)});
 slashmenu.classList.add('open');
 const sel=slashmenu.querySelector('.slashitem.sel');
 if(sel)sel.scrollIntoView({block:'nearest'})}
function moveSlash(d){if(!slashItems.length)return;
 slashSel=(slashSel+d+slashItems.length)%slashItems.length;
 renderSlash()}
inp.addEventListener('input',renderSlash);
document.addEventListener('click',e=>{
 if(e.target!==inp&&!slashmenu.contains(e.target))closeSlash()});

let modelTries=0,allModels=[];
const MGROUPS=[['claude','Claude · Opus / Sonnet / Haiku (FCC)'],
 ['jarvis','Jarvis'],['fcc','FCC'],
 ['opencode','OpenCode خۆڕایی'],
 ['custom','پڕۆڤایدەرەکانی خۆم']];
function shortModel(id){if(!id)return'…';
 let m=id.replace(/^custom:[^/]+\//,'').replace(/^opencode\//,'');
 return m}
function setCurModel(id){curModel=id;
 document.getElementById('modelbtn-label').textContent=shortModel(id);
 document.getElementById('modelbtn').title=id;
 var hm=document.getElementById('hdr-model');
 hm.textContent=shortModel(id);hm.title=id}
function renderModelList(){
 const q=(document.getElementById('modelsearch').value||'').toLowerCase();
 const box=document.getElementById('modellist');box.innerHTML='';
 MGROUPS.forEach(pair=>{
  const list=allModels.filter(m=>(m.group||'fcc')===pair[0]&&
   (!q||(m.label+' '+m.id).toLowerCase().indexOf(q)>=0));
  if(!list.length)return;
  const h=document.createElement('div');h.className='mgroup';
  h.textContent=pair[1];box.appendChild(h);
  list.forEach(m=>{
   const b=document.createElement('button');b.type='button';
   b.className='mrow'+(m.id===curModel?' sel':'');
   b.disabled=!m.available;
   let st='';
   if(m.test_ok===true)st='<span class="st ok">✓ '+(m.test_ms||'')+'ms</span>';
   else if(m.test_ok===false)st='<span class="st bad">✗ کار ناکات</span>';
   b.innerHTML='<span class="mmain"><span class="mlabel">'+esc(m.label)+
    '</span>'+(m.note?'<span class="mnote">'+esc(m.note)+'</span>':'')+
    '</span>'+st+(m.id===curModel?'<span class="msel">✓</span>':'');
   b.onclick=async()=>{
    const r2=await fetch('/model',{method:'POST',
     headers:{'Content-Type':'application/json'},
     body:JSON.stringify({model:m.id})});
    const j2=await r2.json().catch(()=>({}));
    if(r2.ok){setCurModel(m.id);closeModels();
     status.textContent='مۆدێل: '+shortModel(m.id)+' ✓'}
    else status.textContent='هەڵە: '+((j2&&j2.error)||r2.status)};
   box.appendChild(b)})});
 if(!box.children.length)box.innerHTML='<div class="provsub">هیچ مۆدێلێک نەدۆزرایەوە.</div>'}
function openModels(){document.getElementById('modelpanel').classList.add('open');
 renderModelList();models(false)}
function closeModels(){document.getElementById('modelpanel').classList.remove('open')}
document.getElementById('modelbtn').onclick=openModels;
document.getElementById('modelclose').onclick=closeModels;
document.getElementById('modelsearch').oninput=renderModelList;
document.getElementById('modelrefresh').onclick=()=>models(true);
async function models(manual){try{
 if(manual){modelTries=0;status.textContent='مۆدێلەکان نوێ دەکرێنەوە…'}
 const r=await fetch('/models');const j=await r.json();
 allModels=(j.models||[]).filter(m=>m.group!=='ayai'&&!/^ayai\//.test(m.id||''));
 setCurModel(curModel&&allModels.some(m=>m.id===curModel)?curModel:j.current);
 if(document.getElementById('modelpanel').classList.contains('open'))
  renderModelList();
 if(j.stale&&modelTries<15){modelTries++;
  status.textContent='OpenCode دەست پێ دەکات؛ لیستی مۆدێل نوێ دەبێتەوە…';
  setTimeout(()=>models(false),4000)}
 else if(!j.stale){modelTries=0;
  if(!busy)status.textContent='مۆدێلەکان نوێن ✓ ('+(j.source||'')+')'}
 }catch(e){}}

let provList=[];
async function pj(url,body){const r=await fetch(url,{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
 const j=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j}
function pstat(t){document.getElementById('pstatus').textContent=t||''}
function typeLabel(t){return t==='anthropic'?'Anthropic':
 t==='responses'?'Responses':'OpenAI-compatible'}
function renderProviders(){
 const box=document.getElementById('provlist');box.innerHTML='';
 var pc=document.getElementById('provcount');if(pc)pc.textContent=
  provList.length?provList.length+' پڕۆڤایدەر':'';
 if(!provList.length){const d=document.createElement('div');
  d.className='provcard';d.innerHTML='<div class="provsub">هێشتا هیچ پڕۆڤایدەرێک نییە — لە سەرەوە یەکێک زیاد بکە.</div>';
  box.appendChild(d);return}
 provList.forEach(p=>{
  const card=document.createElement('div');card.className='provcard';
  let h='<div class="phead"><div class="pname">'+esc(p.name)+'</div>'
   +'<span class="pbadge">'+esc(typeLabel(p.type))+'</span></div>'
   +'<div class="pmeta"><span class="ltr">'+esc(p.base_url)+'</span><br>'
   +(p.has_key?'کلیل: <span class="ltr">'+esc(p.key_masked)+'</span> · ':'')
   +(p.models.length?p.models.length+' مۆدێل':'مۆدێل نییە — «هێنانی مۆدێلەکان» دابگرە')
   +'</div>'
   +'<div class="prowbtns">'
   +'<button class="pbtn2" data-act="fetch" title="هێنانی مۆدێلەکان">⟳ مۆدێلەکان</button>'
   +'<button class="pbtn2" data-act="test" title="تێستکردنی هەموو">▶ تێستی هەموو</button>'
   +'<button class="pbtn2 danger" data-act="del">سڕینەوە</button></div>';
  if(p.models.length){h+='<div class="pmodels">';
   p.models.forEach(m=>{const t=(p.tests||{})[m];
    const st=t?(t.ok?'<span class="st ok">✓ '+t.latency_ms+'ms</span>'
                     :'<span class="st bad">✗ '+t.latency_ms+'ms</span>')
              :'<span class="st wait">—</span>';
    h+='<div class="pmodel"><span class="mid">'+esc(m)+'</span>'+st
     +'<button class="use" data-model="'+esc(m)+'">بەکارهێنان</button></div>';
    if(t&&!t.ok&&t.error)h+='<div class="perr">'+esc(t.error)+'</div>'});
   h+='</div>'}
  card.innerHTML=h;
  card.querySelectorAll('button[data-act]').forEach(b=>{
   b.onclick=()=>provAction(p,b.dataset.act,b)});
  card.querySelectorAll('button.use').forEach(b=>{
   b.onclick=async()=>{try{
     await pj('/model',{model:'custom:'+p.id+'/'+b.dataset.model});
     closeProv();await models(false);
     status.textContent='مۆدێل: '+b.dataset.model+' ('+p.name+') ✓';
    }catch(e){pstat('هەڵە: '+e.message)}}});
  box.appendChild(card)})}
async function loadProviders(){try{const r=await fetch('/providers');
 const j=await r.json();provList=j.providers||[];renderProviders()}
 catch(e){pstat('هەڵە: '+e.message)}}
async function provAction(p,act,btn){
 if(act==='del'){if(!confirm('پڕۆڤایدەرەکە بسڕدرێتەوە؟ '+p.name))return;
  try{await pj('/providers/delete',{id:p.id});pstat('سڕدرایەوە ✓');
   await loadProviders();models(false)}catch(e){pstat('هەڵە: '+e.message)}
  return}
 btn.disabled=true;
 try{
  if(act==='fetch'){pstat('مۆدێلەکانی '+p.name+' دەهێنرێن…');
   const j=await pj('/providers/fetch',{id:p.id});
   pstat(j.models.length+' مۆدێل هات ('+j.latency_ms+'ms) — هێنانی لیست بەڵگەی کارکردنی کلیل نییە؛ «تێستی هەموو» دابگرە')}
  else{pstat('هەموو مۆدێلەکانی '+p.name+' پێکەوە تێست دەکرێن…');
   const j=await pj('/providers/test-all',{id:p.id});
   const ok=j.results.filter(x=>x.ok).length;
   pstat('تێست تەواو: '+ok+'/'+j.results.length+' کاردەکەن ✓')}
  await loadProviders();models(false);
 }catch(e){pstat('هەڵە: '+e.message);await loadProviders()}
 btn.disabled=false}
function openProv(){document.getElementById('provpanel').classList.add('open');
 pstat('');loadProviders()}
function closeProv(){document.getElementById('provpanel').classList.remove('open')}
/* 3.24: Providers entry moved to Access (owner order) */
document.getElementById('provclose').onclick=closeProv;
document.getElementById('padd').onclick=async()=>{
 const name=document.getElementById('pname').value.trim(),
  url=document.getElementById('purl').value.trim(),
  key=document.getElementById('pkey').value.trim(),
  typ=document.getElementById('ptype').value,
  btn=document.getElementById('padd');
 if(!name||!url){pstat('ناو و Base URL پێویستن.');return}
 btn.disabled=true;pstat('زیاد دەکرێت…');
 try{const j=await pj('/providers',{name:name,base_url:url,
   api_key:key,type:typ});
  document.getElementById('pkey').value='';
  document.getElementById('pname').value='';
  document.getElementById('purl').value='';
  pstat('زیادکرا ✓ مۆدێلەکان دەهێنرێن…');
  try{const f=await pj('/providers/fetch',{id:j.provider.id});
   pstat(f.models.length+' مۆدێل هات ('+f.latency_ms+'ms) — ئێستا «تێستی هەموو» دابگرە بۆ تێستی ڕاستەقینە')}
  catch(e){pstat('زیادکرا، بەڵام هێنانی مۆدێل سەرکەوتوو نەبوو: '+e.message)}
  await loadProviders();models(false);
 }catch(e){pstat('هەڵە: '+e.message)}
 btn.disabled=false};
if(location.search.indexOf('providers')>=0)openProv();
else loadProviders();

document.getElementById('hdr-model').onclick=function(){this.classList.toggle('open')};
function vpnCard(ev){
 const t=LANG==='ar'?(ev.ar||ev.text):LANG==='en'?(ev.en||ev.text):ev.text;
 const sub=LANG==='ar'?'\u0627\u0644\u0639\u0645\u0644 \u0645\u062d\u0641\u0648\u0638 \u2014 \u0633\u064a\u0643\u0645\u0644 \u0645\u0646 \u062d\u064a\u062b \u062a\u0648\u0642\u0641'
  :LANG==='en'?'Your work is saved \u2014 it resumes where it stopped'
  :'\u06a9\u0627\u0631\u06d5\u06a9\u06d5\u062a \u067e\u0627\u0631\u06ce\u0632\u0631\u0627\u0648\u06d5 \u2014 \u0644\u06d5\u0648 \u0634\u0648\u06ce\u0646\u06d5\u0648\u06d5 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u06ce\u062a';
 const d=document.createElement('div');d.className='vpnalert';
 d.setAttribute('dir',LANG==='en'?'ltr':'rtl');
 d.innerHTML='<svg width="34" height="34" viewBox="0 0 24 24" fill="none">'
  +'<circle cx="12" cy="12" r="10" stroke="#d97757" stroke-width="1.6"/>'
  +'<path d="M12 7v6" stroke="#e8a184" stroke-width="2.2" stroke-linecap="round"/>'
  +'<circle cx="12" cy="16.6" r="1.4" fill="#e8a184"/></svg>'
  +'<div><div class="vt"></div><div class="vs"></div></div>';
 d.querySelector('.vt').textContent=t;
 d.querySelector('.vs').textContent=sub;
 chat.appendChild(d);scrollEnd()}
async function jobRecover(){
 if(streamingActive||jobAttached)return;
 try{const r=await fetch('/job');const j=await r.json();
  if(j.pending_sessions&&j.pending_sessions.length&&!inp.value){
   inp.value='\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5'}
  if(j.status!=='running')return;
  /* 3.38: reattach to the SAME running turn: replay every
     event not yet shown, then poll for new ones. Repeated
     tab/section switching lands here and changes nothing. */
  jobAttached=true;turnStopped=false;setBusy(true);startSpin();
  status.textContent='Claude \u0647\u06ce\u0634\u062a\u0627 \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a\u2026';
  if(!turnCtx)resetTurnCtx(null);
  const src='job:'+(j.current_id||'x');
  replayEvents(j.events||[],src);
  let seen=(j.events||[]).length;
  const iv=setInterval(async()=>{
   try{const r2=await fetch('/job?since='+seen);
    const j2=await r2.json();
    if(j2.events&&j2.events.length){
     j2.events.forEach(ev=>handleEv(ev));
     seen+=j2.events.length}
    if(j2.status!=='running'){clearInterval(iv);
     jobAttached=false;thinkDone();ctxFinish();
     setBusy(false);stopSpin();
     const keepDraft=inp.value;
     await hist();
     if(keepDraft&&!inp.value)inp.value=keepDraft;
     status.textContent='\u0626\u0627\u0645\u0627\u062f\u06d5\u06cc\u06d5 \u2713';scrollEnd()}}
   catch(e){/* keep polling: work continues in background */}},350);/*3.42 was 1200ms poll*/
 }catch(e){}}
hist();health();models(false);jobRecover();
</script>

<style>
/* 3.23 sessions list */
#sessb svg{width:16px;height:16px;vertical-align:-3px}
#sesspanel{position:fixed;inset:0;z-index:31;background:rgba(0,0,0,.72);
 display:none;overflow-y:auto;padding:14px 12px calc(18px + env(safe-area-inset-bottom))}
#sesspanel.open{display:block}
.sesscard{background:#1c1917;border:1px solid #332e2a;border-radius:14px;
 padding:14px;margin:0 auto 12px;max-width:560px}
.sesscard h2{margin:0;font-size:20px;color:#fff}
.sesstabs{display:flex;gap:7px;margin:12px 0 10px}
.sesstab{flex:1;background:#26221f;color:#d8cfc2;border:1px solid #453e38;
 border-radius:9px;padding:9px 6px;font-size:15.5px;font-family:inherit;cursor:pointer}
.sesstab.on{background:#2a1c16;color:#e8a184;border-color:#d97757}
#sesssearch{width:100%;box-sizing:border-box;background:#171412;color:#fff;
 border:1px solid #453e38;border-radius:9px;padding:10px 11px;font-size:16px;
 font-family:inherit;outline:none;margin-bottom:10px}
#sesssearch:focus{border-color:#d97757}
.sessrow{display:flex;gap:8px;align-items:center;background:#181818;
 border:1px solid #2a2a2a;border-radius:12px;padding:10px 11px;margin-bottom:8px}
.sessrow.active{border-color:#d97757;background:#1f1712}
.sessmain{flex:1;min-width:0;cursor:pointer}
.sesstitle{font-size:16.5px;color:#fff;line-height:1.6;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis}
.sessmeta{font-size:13px;color:#a89c8d;line-height:1.6}
.sessmeta .act{color:#e8a184}
.sessacts{display:flex;gap:5px;flex:none}
.sessbtn{width:38px;height:38px;border-radius:9px;background:#26221f;
 border:1px solid #453e38;color:#d8cfc2;cursor:pointer;padding:7px}
.sessbtn svg{width:100%;height:100%;display:block}
.sessbtn.pinned{color:#e8a184;border-color:#d97757;background:#2a1c16}
.sessbtn.danger{color:#e07a5f}
.sessbtn.confirm{width:auto;color:#fff;background:#8c2f28;border-color:#8c2f28;
 font-size:14px;font-family:inherit;padding:7px 10px}
.sessedit{display:flex;gap:6px;flex:1;min-width:0}
.sessedit input{flex:1;min-width:0;background:#171412;color:#fff;
 border:1px solid #d97757;border-radius:9px;padding:9px 10px;font-size:16px;
 font-family:inherit;outline:none}
.sessempty{color:#a89c8d;font-size:15px;line-height:1.8;padding:8px 2px}
.sessnote{color:#a89c8d;font-size:13.5px;line-height:1.7;margin-top:4px}
</style>
<div id="sesspanel">
 <div class="sesscard">
  <div class="phead"><h2>دانیشتنەکان</h2>
  <button class="pbtn2" id="sessclose">داخستن ✕</button></div>
  <div class="sesstabs">
   <button class="sesstab on" id="sesstab-claude">Claude</button>
   <button class="sesstab" id="sesstab-oc">OpenCode</button>
  </div>
  <input id="sesssearch" dir="auto" placeholder="گەڕان بە ناو…">
  <button class="pbtn" id="sessnew">+ دانیشتنی نوێ</button>
  <div style="height:10px"></div>
  <div id="sesslist"></div>
  <div class="sessnote" id="sessnote"></div>
 </div>
</div>
<script>
(function(){
const ICONS={
 pin:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 3h6l1 7 3 3H5l3-3z"/></svg>',
 edit:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.8 2.8 0 1 1 4 4L8 20l-5 1 1-5z"/></svg>',
 trash:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/></svg>'};
let tab='claude',rows=[],confirmId=null,editId=null;
const panel=document.getElementById('sesspanel'),
 list=document.getElementById('sesslist'),
 note=document.getElementById('sessnote'),
 search=document.getElementById('sesssearch');
function esc2(s){return String(s||'').replace(/[&<>"']/g,
 c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function fmtDate(ts){if(!ts)return'';
 const d=new Date(ts*1000);
 return d.toLocaleDateString('en-GB')+' '+
  d.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}
async function api(path,body){
 const r=await fetch(path,{method:body?'POST':'GET',
  headers:{'Content-Type':'application/json'},
  body:body?JSON.stringify(body):undefined});
 const j=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(j.error||('HTTP '+r.status));
 return j}
function render(){
 const q=search.value.trim().toLowerCase();
 const shown=rows.filter(r=>!q||(r.title||'').toLowerCase().includes(q));
 note.textContent=tab==='oc'
  ?'دانیشتنەکانی OpenCode لە سێرڤەرەکەی خۆیەوە دەخوێنرێنەوە؛ پینکردن لێرە دەپارێزرێت، ناوگۆڕین و سڕینەوە لە OpenCode خۆیدا دەکرێن. دەستلێدان واتە هەڵبژاردنی بۆ مۆدێلە خۆڕاییەکان.'
  :'پینکراوەکان لە سەرەوەن. سڕینەوە تەنها ئەو دانیشتنە دەسڕێتەوە.';
 if(!shown.length){list.innerHTML='<div class="sessempty">'+
  (q?'هیچ دانیشتنێک بەو ناوە نییە.':'هێشتا هیچ دانیشتنێک نییە.')+'</div>';return}
 list.innerHTML='';
 shown.forEach(r=>{
  const row=document.createElement('div');
  row.className='sessrow'+(r.active?' active':'');
  if(editId===r.id){
   row.innerHTML='<div class="sessedit"><input dir="auto" value="'+
    esc2(r.title)+'"><button class="pbtn2" data-a="save">پاشەکەوت</button>'+
    '<button class="pbtn2" data-a="cancel">هەڵوەشاندنەوە</button></div>';
   const inp=row.querySelector('input');
   row.querySelector('[data-a=save]').onclick=async()=>{
    const t=inp.value.trim();
    if(!t){inp.focus();return}
    await act('rename',{id:r.id,title:t})};
   row.querySelector('[data-a=cancel]').onclick=()=>{editId=null;render()};
   list.appendChild(row);setTimeout(()=>inp.focus(),30);return}
  const main=document.createElement('div');main.className='sessmain';
  main.innerHTML='<div class="sesstitle" dir="auto">'+esc2(r.title)+'</div>'+
   '<div class="sessmeta">'+fmtDate(r.updated||r.created)+
   (r.count?' · '+r.count+' نامە':'')+
   (r.active?' · <span class="act">ئێستا کراوەیە</span>':'')+
   (r.continued_from?' · ↪ بەردەوامی جلسەی پێشوو':'')+
   (r.badge?' · '+esc2(r.badge):'')+
   (r.model?' · '+esc2(r.model):'')+
   (r.handoff_tokens_est?' · ~'+r.handoff_tokens_est+' tokens':'')+'</div>';
  main.onclick=async()=>{
   if(tab==='claude'){
    const j=await act('open',{id:r.id},true);
    if(j){renderHist(j.history||[]);
     if(j.active_id)activeSessionId=j.active_id;
     inp.value=j.draft||'';
     if(j.live_events&&j.live_events.length){
      resetTurnCtx(null);replayEvents(j.live_events,'live:open')}
     closeSess()}}
   else{await act('open',{id:r.id})}};
  const acts=document.createElement('div');acts.className='sessacts';
  const pin=document.createElement('button');
  pin.className='sessbtn'+(r.pinned?' pinned':'');
  pin.innerHTML=ICONS.pin;pin.title=r.pinned?'لابردنی پین':'پینکردن';
  pin.onclick=()=>act('pin',{id:r.id,pinned:!r.pinned});
  const ed=document.createElement('button');
  ed.className='sessbtn';ed.innerHTML=ICONS.edit;ed.title='ناوگۆڕین';
  ed.onclick=()=>{editId=r.id;confirmId=null;render()};
  const del=document.createElement('button');
  if(confirmId===r.id){
   del.className='sessbtn confirm';del.textContent='دڵنیایت؟ سڕینەوە';
   del.onclick=async()=>{
    const wasActive=r.active;
    const j=await act('delete',{id:r.id},true);
    if(j&&tab==='claude'&&wasActive){renderHist(j.history||[]);
     inp.value=j.draft||''}};
  }else{
   del.className='sessbtn danger';del.innerHTML=ICONS.trash;
   del.title='سڕینەوە';
   del.onclick=()=>{confirmId=r.id;editId=null;render()}}
  acts.append(pin,ed,del);row.append(main,acts);list.appendChild(row)})}
async function load(){
 list.innerHTML='<div class="sessempty">بار دەبێت…</div>';
 try{
  const j=await api(tab==='claude'?'/sessions':'/oc-sessions');
  rows=j.sessions||[];
  if(j.error)note.textContent=j.error;
 }catch(e){rows=[];note.textContent=String(e.message||e)}
 render()}
async function act(action,body,returnJson){
 if(busy){note.textContent='سەرەتا کارەکەی ئێستا بوەستێنە، پاشان هەوڵ بدەرەوە.';return null}
 confirmId=null;editId=null;
 try{
  const base=tab==='claude'?'/sessions/':'/oc-sessions/';
  const j=await api(base+action,body);
  if(j.sessions)rows=j.sessions;else await load();
  render();return returnJson?j:null;
 }catch(e){note.textContent=String(e.message||e);render();return null}}
function setTab(t){tab=t;confirmId=null;editId=null;
 document.getElementById('sesstab-claude').classList.toggle('on',t==='claude');
 document.getElementById('sesstab-oc').classList.toggle('on',t==='oc');
 document.getElementById('sessnew').style.display=t==='claude'?'':'none';
 load()}
function openSess(){panel.classList.add('open');load()}
function closeSess(){panel.classList.remove('open');confirmId=null;editId=null}
document.getElementById('sessb').onclick=openSess;
document.getElementById('sessclose').onclick=closeSess;
panel.addEventListener('click',e=>{if(e.target===panel)closeSess()});
document.getElementById('sesstab-claude').onclick=()=>setTab('claude');
document.getElementById('sesstab-oc').onclick=()=>setTab('oc');
search.addEventListener('input',render);
document.getElementById('sessnew').onclick=async()=>{
 if(busy)return;
 const j=await act('new',{},true);
 if(j){renderHist(j.history||[]);closeSess();
  line('sys','✻','دانیشتنی نوێ دەستی پێکرد ✓')}};
})();
</script>

<script>
(function(){
 try{
  var hdr=document.querySelector('.hdr'); if(!hdr) return;
  var orb=document.createElement('span');
  orb.id='pilot-orb'; orb.title='Ultron Pilot';
  orb.textContent='\u25cf';
  orb.style.cssText='color:#786e69;font-size:15px;margin-inline-start:8px;transition:all .3s;display:inline-block;vertical-align:middle';
  hdr.appendChild(orb);
  var lbl=document.createElement('span');
  lbl.textContent=' Pilot'; lbl.style.cssText='font-size:11px;opacity:.75;vertical-align:middle';
  hdr.appendChild(lbl);
  function poll(){
    fetch('/pilot/status').then(function(r){return r.json()}).then(function(s){
      var c='#786e69',sc='1';
      if(s.pilot==='on'){
        if(s.state==='tool'){c='#ff4632';sc='1.45';}
        else if(s.state==='thinking'){c='#ff8c3c';sc='1.3';}
        else if(s.state==='done'){c='#a3c585';}
        else c='#dc3c2d';
      }
      orb.style.color=c; orb.style.transform='scale('+sc+')';
      orb.title='Ultron Pilot: '+s.pilot+' / '+s.state;
    }).catch(function(){});
  }
  poll(); setInterval(poll,1500);
  // voice in / TTS out where the WebView supports it (no wake-word)
  var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  var sendBtn=document.getElementById('send');
  if(SR&&sendBtn){
    var mic=document.createElement('button');
    mic.type='button'; mic.title='Voice';
    mic.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 19v3"/></svg>';
    mic.style.cssText='background:none;border:none;color:inherit;cursor:pointer;padding:6px;opacity:.8';
    sendBtn.parentNode.insertBefore(mic,sendBtn);
    mic.onclick=function(){
      var rec=new SR();
      rec.lang=(document.documentElement.lang==='ar')?'ar-IQ':'ckb';
      rec.onresult=function(e){
        var t=e.results[0][0].transcript;
        var inp=document.getElementById('inp');
        if(inp){inp.value=(inp.value?inp.value+' ':'')+t;
          inp.dispatchEvent(new Event('input',{bubbles:true}));}
      };
      rec.onerror=function(){ rec.lang='ar-IQ'; try{rec.start();}catch(e){} };
      try{rec.start();}catch(e){}
    };
  }
  if(window.speechSynthesis&&sendBtn){
    var spk=document.createElement('button');
    spk.type='button'; spk.title='Read last answer aloud';
    spk.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7"/></svg>';
    spk.style.cssText='background:none;border:none;color:inherit;cursor:pointer;padding:6px;opacity:.8';
    sendBtn.parentNode.insertBefore(spk,sendBtn);
    spk.onclick=function(){
      var msgs=document.querySelectorAll('.msg.assistant,.assistant .bubble,.msg .bubble');
      var t='';
      if(msgs.length) t=msgs[msgs.length-1].innerText||'';
      if(!t) return;
      var u=new SpeechSynthesisUtterance(t.slice(0,1200));
      u.lang='ckb';
      speechSynthesis.cancel(); speechSynthesis.speak(u);
    };
  }
 }catch(e){}
})();
</script>
</body></html>"""


# ---------- 3.35 never-stop job manager ----------
# A turn runs in a background worker, NOT inside the HTTP request.
# WebView/background disconnect can no longer kill Claude/OpenCode.
# Queue + pending-limit work are persisted per chat session (isolation:
# session A pending/queue never resumes inside session B).
JOB_FILE = os.environ.get("CYBER_JOB_FILE", "/root/.claude-chat-job.json")
ALERT_FILE = os.environ.get("CYBER_ALERT_FILE", "/root/.claude-alert.json")
_job_lock = threading.Lock()
_job_cond = threading.Condition(_job_lock)  # 3.42 wake /send
_job = {"status": "idle", "queue": [], "pending": {}, "events": [],
        "current": None, "last_done_id": None, "attached": 0,
        "worker": False}

def _job_save_locked():
    try:
        data = {"status": _job["status"], "queue": _job["queue"],
                "pending": _job["pending"], "current": _job["current"],
                "last_done_id": _job["last_done_id"],
                "events": _job["events"][-300:]}
        tmp = JOB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        try:
            # 3.42: .bak refresh at most every 10s (was a full
            # copy on every event save)
            _bak = JOB_FILE + ".bak"
            if os.path.exists(JOB_FILE) and (not os.path.exists(_bak)
                    or time.time() - os.path.getmtime(_bak) > 10):
                with open(JOB_FILE, "rb") as a, open(_bak, "wb") as b:
                    b.write(a.read())
        except Exception:
            pass
        os.replace(tmp, JOB_FILE)
        try:
            dfd = os.open(os.path.dirname(JOB_FILE) or ".",
                          os.O_RDONLY)
            os.fsync(dfd); os.close(dfd)
        except Exception:
            pass
    except Exception:
        pass

def _job_load():
    d = None
    for cand in (JOB_FILE, JOB_FILE + ".bak"):
        try:
            with open(cand, encoding="utf-8") as f:
                d = json.load(f)
            break
        except Exception:
            continue
    try:
        if d is None:
            return
        _job["events"] = d.get("events") or []
        _job["last_events"] = d.get("events") or []
        _job["queue"] = d.get("queue") or []
        _job["pending"] = d.get("pending") or {}
        _job["last_done_id"] = d.get("last_done_id")
        cur = d.get("current")
        if d.get("status") == "running" and cur and cur.get("text"):
            # crash/background-kill recovery: same session, same text,
            # front of queue. Nothing is forgotten or mixed.
            cur = dict(cur); cur["recovered"] = True
            _job["queue"] = [cur] + _job["queue"]
        _job["status"] = "idle"; _job["current"] = None
    except Exception:
        pass

def _write_alert(kind):
    texts = {
        "vpn": VPN_ALERT,
        "done": {"ku": "Claude \u062a\u06d5\u0648\u0627\u0648 \u0628\u0648\u0648 \u2713",
                 "ar": "\u0627\u0646\u062a\u0647\u0649 Claude \u2713",
                 "en": "Claude finished \u2713"},
    }
    t = texts.get(kind) or texts["done"]
    try:
        tmp = ALERT_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"id": uuid.uuid4().hex, "type": kind,
                       "ts": int(time.time()), "ku": t["ku"],
                       "ar": t["ar"], "en": t["en"]}, f,
                      ensure_ascii=False)
        os.replace(tmp, ALERT_FILE)
    except Exception:
        pass

def _set_pending(session_id, text, model):
    with _job_lock:
        _job["pending"][session_id] = {
            "text": text, "model": model, "ts": int(time.time())}
        _job_save_locked()

def _pop_pending(session_id):
    with _job_lock:
        p = _job["pending"].pop(session_id, None)
        if p:
            _job_save_locked()
        return p

def _enqueue(text, session_id, model):
    item = {"id": uuid.uuid4().hex[:12], "text": text,
            "session_id": session_id, "model": model,
            "ts": int(time.time())}
    with _job_lock:
        _job["queue"].append(item)
        pos = len(_job["queue"]) - (1 if _job["status"] == "running"
                                    else 0)
        _job_save_locked()
        start = not _job["worker"]
        if start:
            _job["worker"] = True
    if start:
        threading.Thread(target=_job_worker, daemon=True,
                         name="claude-job").start()
    return item["id"], max(pos, 0)

def _job_worker():
    while True:
        with _job_lock:
            if not _job["queue"]:
                _job["status"] = "idle"; _job["current"] = None
                _job["worker"] = False
                _job_save_locked()
                return
            item = _job["queue"].pop(0)
            _job["status"] = "running"; _job["current"] = item
            _job["events"] = []
            _job_save_locked()
        started = time.time()
        last_save = [0.0]
        def emit(ev):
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
                                   "permission", "notice") \
                        or time.time() - last_save[0] > 0.5:
                    last_save[0] = time.time()
                    _job_save_locked()
        with _lock:
            try:
                _run_send_turn(item["text"], emit,
                               item.get("session_id"),
                               item.get("model"),
                               job_id=item.get("id"))
            except Exception as e:
                emit({"t": "error", "text": redact(str(e))[:500]})
                emit({"t": "done", "model": item.get("model")})
        dur = time.time() - started
        with _job_lock:
            _job["last_done_id"] = item["id"]
            _job["last_events"] = list(_job["events"])
            _job["status"] = "idle"; _job["current"] = None
            attached = _job["attached"]
            _job_save_locked()
        if dur > 45 and not _current["stopped"]:
            _write_alert("done")

def _job_public(since=0):
    with _job_lock:
        return {"status": _job["status"],
                "current_id": (_job["current"] or {}).get("id"),
                "current_session": (_job["current"] or {}).get(
                    "session_id"),
                "last_done_id": _job["last_done_id"],
                "queue": [{"id": q["id"],
                           "session_id": q.get("session_id")}
                          for q in _job["queue"]],
                "pending_sessions": list(_job["pending"].keys()),
                "events": _job["events"][since:],
                "event_count": len(_job["events"])}

def _pilot_bridge(path):
    try:
        r = subprocess.run(["phone", "post", path], capture_output=True,
                           text=True, timeout=6)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def _request_stop():
    """3.40: stop the running turn AND clear this session queue.

    Records the stopped job id so its own start/recovery code can
    never reset the flag; a later new message is a different job
    and runs normally. Partial answer/session are untouched."""
    threading.Thread(target=_pilot_bridge,
                     args=("/phone/pilot/stop",), daemon=True).start()
    with _job_lock:
        cur = _job["current"] or {}
        sid = cur.get("session_id")
        before = len(_job["queue"])
        if sid:
            _job["queue"] = [q for q in _job["queue"]
                             if q.get("session_id") != sid]
        else:
            _job["queue"] = []
        cleared = before - len(_job["queue"])
        _current["stopped"] = True
        _current["stopped_job"] = cur.get("id")
        if _job["status"] == "running":
            _job["events"].append({"t": "stopped"})
        _job_save_locked()
    resp = _current.get("resp")
    if resp is not None:
        try:
            resp.fp.raw._sock.shutdown(2)
        except Exception:
            pass
        try:
            resp.close()
        except Exception:
            pass
    proc = _current.get("proc")
    if proc is not None:
        def _kill():
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            time.sleep(2)
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        threading.Thread(target=_kill, daemon=True).start()
    oc_sid = _current.get("oc_session")
    if oc_sid:
        threading.Thread(target=lambda: _oc_abort(oc_sid),
                         daemon=True).start()
    return cleared

def _custom_turn_retry(text, prov, cmodel, state, emit):
    # stream drop / 5xx: silent retry with backoff; limit: no retry
    for attempt in range(4):
        if _current["stopped"]:  # 3.40
            return ""
        try:
            return custom_turn(text, prov, cmodel, state, emit)
        except ProvError as e:
            if classify_limit(e.msg, e.status) or attempt == 3 or \
                    e.status not in (0, 502, 503, 504):
                raise
            if _current["stopped"]:  # 3.40
                return ""
            emit({"t": "wait", "text":
                  "\u067e\u06d5\u06cc\u0648\u06d5\u0646\u062f\u06cc\u06cc\u06d5\u06a9\u06d5 \u067e\u0686\u0695\u0627\u060c \u0628\u06d5\u062e\u06c6\u06a9\u0627\u0631 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u0645\u2026"})
            time.sleep(3 * (attempt + 1))
        except Exception as e:
            t = str(e).lower()
            if attempt == 3 or not any(k in t for k in (
                    "connection", "econn", "socket", "timed out",
                    "timeout", "reset", "broken pipe")):
                raise
            emit({"t": "wait", "text":
                  "\u067e\u06d5\u06cc\u0648\u06d5\u0646\u062f\u06cc\u06cc\u06d5\u06a9\u06d5 \u067e\u0686\u0695\u0627\u060c \u0628\u06d5\u062e\u06c6\u06a9\u0627\u0631 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u0645\u2026"})
            time.sleep(3 * (attempt + 1))

def _bridge_supervisor():
    # OpenCode<->Claude bridge: if OpenCode dies while a job runs or
    # the selected model is an OpenCode model, restart it. Heartbeat
    # supervision, backoff inside ensure_opencode spawn lock.
    while True:
        time.sleep(15)
        try:
            with _job_lock:
                running = _job["status"] == "running"
                cur_model = ((_job["current"] or {}).get("model")
                             or "")
            want = running and cur_model.startswith("opencode/")
            if want and not oc_health(2):
                ensure_opencode(wait=120)
        except Exception:
            pass

_job_load()
threading.Thread(target=_bridge_supervisor, daemon=True,
                 name="bridge-supervisor").start()
if _job["queue"]:
    with _job_lock:
        _job["worker"] = True
    threading.Thread(target=_job_worker, daemon=True,
                     name="claude-job-recovery").start()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a):
        pass
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self._send(200, HTML, "text/html; charset=utf-8")
        elif self.path == "/oc-check":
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
        elif self.path.startswith("/job"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            since = int((q.get("since") or ["0"])[0] or 0)
            self._send(200, json.dumps(_job_public(since),
                                       ensure_ascii=False))
        elif self.path == "/pilot/status":
            out = ""
            try:
                r = subprocess.run(["phone", "get", "/phone/pilot/status"],
                                   capture_output=True, text=True,
                                   timeout=4)
                out = (r.stdout or "").strip()
            except Exception:
                out = ""
            st = {"pilot": "on" if "pilot=on" in out else "off",
                  "state": "idle", "accessibility": "unknown"}
            for tok in out.split():
                if tok.startswith("state="):
                    st["state"] = tok[6:]
                if tok.startswith("accessibility="):
                    st["accessibility"] = tok[14:]
            self._send(200, json.dumps(st))
        elif self.path == "/health":
            self._send(200, json.dumps({"ok": True, "fcc": fcc_ok(),
                                        "opencode": oc_health(1.5)}))
        elif self.path.startswith("/models"):
            # every picker open hits this: refresh from local OpenCode
            self._send(200, json.dumps(
                model_list(load_state().get("model"), refresh=True),
                ensure_ascii=False))
        elif self.path == "/providers":
            self._send(200, json.dumps(
                {"providers": [provider_public(p)
                               for p in providers_load()]},
                ensure_ascii=False))
        elif self.path == "/sessions":
            with _store_lock:
                self._send(200, json.dumps(sessions_public(load_store()),
                                           ensure_ascii=False))
        elif self.path.startswith("/sessions/export"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            with _store_lock:
                store = load_store()
                sid = (q.get("id") or [store.get("active_id")])[0]
                sess = next((x for x in store["sessions"]
                             if x.get("id") == sid), None)
                if sess is None:
                    self._send(404, json.dumps(
                        {"error": "session not found"}, ensure_ascii=False))
                else:
                    self._send(200, json.dumps(
                        {"exported": _now(), "session": sess},
                        ensure_ascii=False))
        elif self.path.startswith("/sessions/search"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            needle = ((q.get("q") or [""])[0]).strip().lower()
            hits = []
            if needle:
                with _store_lock:
                    for x in load_store()["sessions"]:
                        for m in x.get("history") or []:
                            txt = m.get("text") or ""
                            i = txt.lower().find(needle)
                            if i >= 0 or needle in (x.get("title") or "").lower():
                                hits.append({
                                    "session_id": x.get("id"),
                                    "title": x.get("title"),
                                    "role": m.get("role"),
                                    "snippet": txt[max(0, i - 60):i + 120]
                                    if i >= 0 else txt[:120]})
                                break
            self._send(200, json.dumps({"q": needle, "hits": hits[:50]},
                                       ensure_ascii=False))
        elif self.path == "/oc-sessions":
            self._send(200, json.dumps(oc_sessions_public(),
                                       ensure_ascii=False))
        elif self.path == "/history":
            s = load_state()
            self._send(200, json.dumps(
                {"history": s.get("history", []),
                 "session_id": s.get("session_id"),
                 "oc_session_id": s.get("oc_session_id"),
                 "active_id": s.get("id"),
                 "draft": s.get("draft") or "",
                 "scroll": s.get("scroll") or 0,
                 "live_events": s.get("live_events") or [],
                 "live_job_id": s.get("live_job_id"),
                 "model": s.get("model")}, ensure_ascii=False))
        else:
            self._send(404, "{}")
    def do_DELETE(self):
        m = re.match(r"^/providers/([A-Za-z0-9_-]+)$", self.path)
        if not m:
            self._send(404, "{}"); return
        self._provider_delete(m.group(1))
    def _provider_delete(self, pid):
        with _prov_lock:
            lst = providers_load()
            keep = [p for p in lst if p["id"] != pid]
            if len(keep) == len(lst):
                self._send(404, json.dumps({"error": "provider not found"},
                                           ensure_ascii=False)); return
            providers_save(keep)
        st = load_state()
        if (st.get("model") or "").startswith("custom:" + pid + "/"):
            st["model"] = "gpt-6.1-sol"; save_state(st)
        self._send(200, '{"ok":true}')
    def _provider_action(self, pid, action, payload):
        p = provider_find(pid)
        if not p:
            self._send(404, json.dumps({"error": "provider not found"},
                                       ensure_ascii=False)); return
        try:
            if action == "fetch":
                models, ms = provider_fetch_models(p)
                with _prov_lock:
                    lst = providers_load()
                    for q in lst:
                        if q["id"] == pid:
                            q["models"] = models
                            q["tests"] = {k: v for k, v in
                                          (q.get("tests") or {}).items()
                                          if k in models}
                            p = q
                    providers_save(lst)
                self._send(200, json.dumps(
                    {"ok": True, "models": models, "latency_ms": ms,
                     "provider": provider_public(p)}, ensure_ascii=False))
            elif action == "test-all":
                if not p.get("models"):
                    self._send(400, json.dumps(
                        {"error": "no models yet - fetch models first"},
                        ensure_ascii=False)); return
                results = provider_test_all(p)
                self._send(200, json.dumps(
                    {"ok": True, "results": results}, ensure_ascii=False))
            elif action == "test":
                model = (payload.get("model") or "").strip()
                if not model:
                    self._send(400, '{"error":"model required"}'); return
                self._send(200, json.dumps(
                    {"ok": True, "result": provider_test_one(p, model)},
                    ensure_ascii=False))
            else:
                self._send(404, "{}")
        except ProvError as e:
            self._send(502, json.dumps({"error": e.msg},
                                       ensure_ascii=False))
        except Exception as e:
            self._send(500, json.dumps(
                {"error": prov_clean_error(p, str(e))}, ensure_ascii=False))
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        _pm = re.match(r"^/providers/([A-Za-z0-9_-]+)/(fetch-models|fetch|test-all|test)$",
                       self.path)
        if _pm:
            try:
                _payload = json.loads(raw or b"{}")
            except Exception:
                _payload = {}
            _act = _pm.group(2)
            self._provider_action(_pm.group(1),
                                  "fetch" if _act.startswith("fetch")
                                  else _act, _payload)
            return
        if self.path in ("/providers/fetch", "/providers/test-all",
                         "/providers/test"):
            try:
                _payload = json.loads(raw or b"{}")
            except Exception:
                _payload = {}
            self._provider_action((_payload.get("id") or "").strip(),
                                  self.path.rsplit("/", 1)[1], _payload)
            return
        if self.path == "/providers/delete":
            try:
                _pid = (json.loads(raw or b"{}").get("id") or "").strip()
            except Exception:
                _pid = ""
            self._provider_delete(_pid)
            return
        if self.path == "/providers":
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            name = (d.get("name") or "").strip()[:80]
            base = prov_clean_base(d.get("base_url"))
            key = prov_clean_key(d.get("api_key"))
            typ = (d.get("type") or "openai").strip()
            if not name or not base:
                self._send(400, json.dumps(
                    {"error": "name and base_url required"},
                    ensure_ascii=False)); return
            if typ not in PROVIDER_TYPES:
                self._send(400, json.dumps(
                    {"error": "type must be openai, anthropic or responses"},
                    ensure_ascii=False)); return
            if not re.match(r"^https?://[^\s/]+", base):
                self._send(400, json.dumps(
                    {"error": "base_url must start with http:// or https://"},
                    ensure_ascii=False)); return
            pid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "provider"
            pid = pid[:24] + "-" + hashlib.sha256(
                (name + base + str(time.time())).encode()).hexdigest()[:8]
            p = {"id": pid, "name": name, "base_url": base,
                 "api_key": key, "type": typ, "models": [], "tests": {},
                 "created": int(time.time())}
            with _prov_lock:
                lst = providers_load(); lst.append(p); providers_save(lst)
            self._send(200, json.dumps(
                {"ok": True, "provider": provider_public(p)},
                ensure_ascii=False))
            return
        if self.path == "/model":
            try:
                mid = (json.loads(raw or b"{}").get("model") or "").strip()
            except Exception:
                mid = ""
            ok = [m["id"] for m in model_list(None, refresh=False)["models"]
                  if m["available"]]
            if mid not in ok:
                self._send(400, json.dumps({"error": "model not available"},
                                            ensure_ascii=False))
                return
            st = load_state(); st["model"] = mid; save_state(st)
            sync_terminal_model(mid)  # 3.24: terminal shows same model
            self._send(200, json.dumps({"ok": True, "model": mid},
                                        ensure_ascii=False))
            return
        _sm = re.match(r"^/(oc-)?sessions/(new|open|pin|rename|delete)$",
                       self.path)
        if _sm:
            try:
                _payload = json.loads(raw or b"{}")
            except Exception:
                _payload = {}
            if _sm.group(1):
                _code, _obj = oc_session_action(_sm.group(2), _payload)
            else:
                _code, _obj = session_action(_sm.group(2), _payload)
            self._send(_code, json.dumps(_obj, ensure_ascii=False))
            return
        if self.path in ("/question-answer", "/permission-answer"):
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            rid = str(d.get("id") or "").strip()
            if not rid:
                self._send(400, '{"error":"id required"}'); return
            try:
                if self.path == "/question-answer":
                    if d.get("reject"):
                        oc_request("/question/%s/reject" % rid, {},
                                   timeout=20)
                    else:
                        oc_request("/question/%s/reply" % rid,
                                   {"answers": d.get("answers") or []},
                                   timeout=20)
                else:
                    oc_request("/permission/%s/reply" % rid,
                               {"reply": d.get("reply") or "reject"},
                               timeout=20)
                self._send(200, '{"ok":true}')
            except Exception as e:
                self._send(502, json.dumps(
                    {"error": redact(str(e))[:300]},
                    ensure_ascii=False))
            return
        if self.path == "/ui-state":
            # 3.38: draft/scroll persist continuously, atomic via
            # save_state; never touches history or sessions
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            st = load_state_for(d.get("session_id")) or load_state()
            if "draft" in d:
                st["draft"] = str(d.get("draft") or "")[:20000]
            if "scroll" in d:
                try:
                    st["scroll"] = max(0, int(d.get("scroll") or 0))
                except Exception:
                    pass
            st["_ui_state_write"] = True
            save_state(st)
            self._send(200, '{"ok":true}')
            return
        if self.path == "/new":
            st = load_state()
            save_state({"session_id": None, "oc_session_id": None,
                        "history": [], "model": st.get("model"),
                        "seed_claude": None, "seed_oc": None})
            self._send(200, '{"ok":true}')
            return
        if self.path == "/revert":
            # 3.18 revert (like OpenCode): truncate history to before
            # the chosen user message; return its text for the input
            # box. OpenCode bridge: true server revert when the OC
            # message id is known. Jarvis/FCC + unknown refs: local
            # fork - new session seeded with the kept context.
            # Custom providers are stateless: truncation is exact.
            try:
                rid = (json.loads(raw or b"{}").get("id") or "").strip()
            except Exception:
                rid = ""
            if not _lock.acquire(blocking=False):
                self._send(409, json.dumps(
                    {"error": "busy - stop the running turn first"},
                    ensure_ascii=False))
                return
            try:
                st = load_state()
                hist = st.get("history") or []
                idx = None
                for i, m in enumerate(hist):
                    if m.get("id") == rid and m.get("role") == "user":
                        idx = i
                        break
                if idx is None:
                    self._send(404, json.dumps(
                        {"error": "message not found"},
                        ensure_ascii=False))
                    return
                entry = hist[idx]
                kept = hist[:idx]
                removed = hist[idx:]
                method = "local-fork-seed"
                oc_true = False
                if entry.get("oc_message_id") and \
                        entry.get("oc_session_id") and \
                        st.get("oc_session_id") == entry["oc_session_id"] \
                        and oc_health(2):
                    try:
                        oc_request("/session/%s/revert"
                                   % entry["oc_session_id"],
                                   {"messageID": entry["oc_message_id"]},
                                   timeout=20)
                        oc_true = True
                        method = "opencode-revert"
                    except Exception:
                        oc_true = False
                if oc_true:
                    st["seed_oc"] = None
                elif st.get("oc_session_id"):
                    # OC session may contain removed turns: fork it
                    st["oc_session_id"] = None
                    st["seed_oc"] = transcript(kept) if kept else None
                if st.get("session_id") or kept:
                    # Claude session contains removed turns; a fresh
                    # session is seeded with the kept context instead
                    st["session_id"] = None
                    st["seed_claude"] = transcript(kept) if kept else None
                if (entry.get("model") or "").startswith("custom:") \
                        and not any((m.get("model") or "").startswith(
                            ("opencode/", "gpt-", "aff-"))
                            for m in removed):
                    method = "custom-truncate"
                st["history"] = kept
                save_state(st)
                note = ("گەڕایتەوە ➥ لە OpenCode خۆیدا revert کرا؛ "
                        "دەقەکە لە بۆکسی نووسینە" if oc_true else
                        "گەڕایتەوە ➥ دانیشتنەکە لەو خاڵەوە دەست پێ "
                        "دەکاتەوە؛ دەقەکە لە بۆکسی نووسینە")
                self._send(200, json.dumps(
                    {"ok": True, "text": entry.get("text") or "",
                     "history": kept, "method": method, "note": note},
                    ensure_ascii=False))
            finally:
                _lock.release()
            return
        if self.path == "/stop":
            cleared = _request_stop()  # 3.40
            self._send(200, json.dumps(
                {"ok": True, "cleared_queue": cleared}))
            return
        if self.path == "/queue":
            try:
                qtext = (json.loads(raw or b"{}").get("text")
                         or "").strip()
            except Exception:
                qtext = ""
            if not qtext:
                self._send(400, '{"error":"empty"}'); return
            _st = load_state()
            _jid, _pos = _enqueue(qtext, _st.get("id"),
                                  _st.get("model"))
            self._send(200, json.dumps(
                {"ok": True, "queued": _pos, "job_id": _jid},
                ensure_ascii=False))
            return
        if self.path == "/pilot/plan":
            try:
                _pd = json.loads(raw or b"{}")
            except Exception:
                _pd = {}
            self._send(200, json.dumps(
                pilot_plan(_pd.get("model"), _pd.get("prompt")),
                ensure_ascii=False))
            return
        if self.path != "/send":
            self._send(404, "{}")
            return
        try:
            text = (json.loads(raw or b"{}").get("text") or "").strip()
        except Exception:
            text = ""
        if not text:
            self._send(400, '{"error":"empty"}')
            return
        _st = load_state()
        _jid, _pos = _enqueue(text, _st.get("id"), _st.get("model"))
        # stream this job events; disconnect only detaches the
        # viewer, the background job keeps running (3.35 root fix)
        try:
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            with _job_lock:
                _job["attached"] += 1
            _since = 0; _hb_at = time.time()
            if _pos > 0:
                self.wfile.write((json.dumps(
                    {"t": "queued", "pos": _pos},
                    ensure_ascii=False) + "\n").encode("utf-8"))
                self.wfile.flush()
            while True:
                with _job_lock:
                    _cur = (_job["current"] or {}).get("id")
                    _done_id = _job["last_done_id"]
                    if _cur == _jid:
                        _src = _job["events"]
                    elif _done_id == _jid:
                        _src = _job.get("last_events") or []
                    else:
                        _src = []
                    _evs = list(_src[_since:])
                    _since = len(_src)
                for _ev in _evs:
                    self.wfile.write((json.dumps(
                        _ev, ensure_ascii=False) + "\n").encode("utf-8"))
                if _evs:
                    self.wfile.flush(); _hb_at = time.time()
                if _done_id == _jid and not _evs:
                    break
                if time.time() - _hb_at > 25:
                    self.wfile.write(b'{"t":"ping"}\n')
                    self.wfile.flush(); _hb_at = time.time()
                with _job_cond:  # 3.42: wake on event, not poll
                    _job_cond.wait(0.5)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with _job_lock:
                _job["attached"] = max(0, _job["attached"] - 1)
        return

# ---------- 3.49 Ultron Pilot: one-step planning call ----------
# The Pilot panel (native Android) reads the screen through the
# accessibility service and asks the chosen model for ONE JSON step.
# Routing reuses the app's existing models, no new keys:
#   opencode/<id>  -> local OpenCode free model, throwaway session
#   custom:<pid>/<model> -> saved provider (own key, masked as usual)
#   anything else  -> Claude/FCC model via FCC chat completions
# Inspired by OpenUltron Pilot (Apache-2.0); native implementation.
PILOT_SYSTEM = ("You are Ultron Pilot. Reply with ONLY one JSON object "
                "for the next phone step. No tools, no prose.")

def _pilot_limit_kind(msg, status=0, name=""):
    try:
        if is_genuine_oc_limit(msg or "", status or 0, name or ""):
            return "limit"
        if classify_limit(msg or "", status or 0) == "rollover":
            return "limit"
    except Exception:
        pass
    return "error"

def _pilot_oc_plan(model_id, prompt):
    if not ensure_opencode(wait=120):
        return {"ok": False, "kind": "error",
                "error": "OpenCode وەڵام نادات — چاوەڕێ بکە دەست پێ بکات یان ڕیستارت دابگرە."}
    _, s = oc_request("/session", {"title": "Ultron Pilot"}, timeout=30)
    sid = s["id"]
    t0 = time.time()
    try:
        body = {"model": {"providerID": "opencode", "modelID": model_id},
                "system": PILOT_SYSTEM,
                "tools": {"*": False},
                "parts": [{"type": "text", "text": prompt}]}
        try:
            oc_request("/session/%s/prompt_async" % sid, body, timeout=30)
        except urllib.error.HTTPError:
            body.pop("tools", None)  # older server: retry without tools map
            oc_request("/session/%s/prompt_async" % sid, body, timeout=30)
        deadline = time.time() + 150
        _poll_n = 0
        while time.time() < deadline:
            time.sleep(1.0)
            _poll_n += 1
            if _poll_n % 5 == 0:
                # free-limit retry state: end at once as limit, do
                # not spin the full 150s (seen live 2026-12-25)
                try:
                    _, _sts = oc_request("/session/status", timeout=5)
                    _sv = (_sts or {}).get(sid) if isinstance(_sts, dict) else None
                    if isinstance(_sv, dict) and _sv.get("type") == "retry":
                        _m = str(_sv.get("message") or "")
                        if is_genuine_oc_limit(_m, 429):
                            try:
                                oc_request("/session/%s/abort" % sid, {},
                                           timeout=10)
                            except Exception:
                                pass
                            return {"ok": False, "kind": "limit",
                                    "error": redact(_m)[:800],
                                    "ms": int((time.time() - t0) * 1000)}
                except Exception:
                    pass
            try:
                _, msgs = oc_request("/session/%s/message" % sid, timeout=10)
            except Exception:
                continue
            for m in reversed(msgs or []):
                info = m.get("info") or {}
                if info.get("role") != "assistant":
                    continue
                if info.get("error"):
                    msg, name, status = extract_oc_error(info["error"])
                    return {"ok": False,
                            "kind": _pilot_limit_kind(msg, status, name),
                            "error": redact(msg)[:800],
                            "ms": int((time.time() - t0) * 1000)}
                text = "".join(p.get("text") or ""
                               for p in (m.get("parts") or [])
                               if p.get("type") == "text")
                done = bool((info.get("time") or {}).get("completed")
                            or info.get("finish"))
                if done and text.strip():
                    return {"ok": True, "text": text,
                            "ms": int((time.time() - t0) * 1000)}
                if done and not text.strip():
                    return {"ok": False, "kind": "empty",
                            "error": "مۆدێلەکە وەڵامی بەتاڵی دایەوە.",
                            "ms": int((time.time() - t0) * 1000)}
                break  # newest assistant msg still streaming
        try:
            oc_request("/session/%s/abort" % sid, {}, timeout=10)
        except Exception:
            pass
        return {"ok": False, "kind": "timeout",
                "error": "مۆدێلەکە لە 150 چرکەدا وەڵامی نەدایەوە.",
                "ms": int((time.time() - t0) * 1000)}
    finally:
        try:
            oc_request_method("DELETE", "/session/" + sid, timeout=10)
        except Exception:
            pass

def _pilot_chat_plan(url, model, prompt, headers=None):
    t0 = time.time()
    body = {"model": model, "temperature": 0.1, "max_tokens": 800,
            "messages": [{"role": "system", "content": PILOT_SYSTEM},
                         {"role": "user", "content": prompt}]}
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers=dict({"Content-Type": "application/json"},
                     **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            d = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            eb = e.read().decode("utf-8", "replace")[:800]
        except Exception:
            eb = ""
        return {"ok": False, "kind": _pilot_limit_kind(eb, e.code),
                "error": redact("HTTP %s %s" % (e.code, eb))[:800],
                "ms": int((time.time() - t0) * 1000)}
    text = _prov_reply_text("openai", d)
    if not text.strip():
        return {"ok": False, "kind": "empty",
                "error": "مۆدێلەکە وەڵامی بەتاڵی دایەوە.",
                "ms": int((time.time() - t0) * 1000)}
    return {"ok": True, "text": text,
            "ms": int((time.time() - t0) * 1000)}

def pilot_plan(model, prompt):
    model = (model or "").strip()
    prompt = (prompt or "")[:30000]
    if not model or not prompt:
        return {"ok": False, "kind": "error", "error": "model/prompt empty"}
    try:
        if model.startswith("opencode/"):
            return _pilot_oc_plan(model[len("opencode/"):], prompt)
        if model.startswith("custom:"):
            rest = model[len("custom:"):]
            pid, _, cmodel = rest.partition("/")
            p = provider_find(pid)
            if not p or not cmodel:
                return {"ok": False, "kind": "error",
                        "error": "provider نەدۆزرایەوە"}
            t0 = time.time()
            typ = p.get("type") or "openai"
            if typ == "anthropic":
                d = prov_json(p, "/messages", {
                    "model": cmodel, "max_tokens": 800,
                    "system": PILOT_SYSTEM,
                    "messages": [{"role": "user", "content": prompt}]},
                    timeout=150)
            elif typ == "responses":
                d = prov_json(p, "/responses", {
                    "model": cmodel, "instructions": PILOT_SYSTEM,
                    "input": prompt}, timeout=150)
            else:
                d = prov_json(p, "/chat/completions", {
                    "model": cmodel, "temperature": 0.1, "max_tokens": 800,
                    "messages": [
                        {"role": "system", "content": PILOT_SYSTEM},
                        {"role": "user", "content": prompt}]}, timeout=150)
            text = _prov_reply_text(typ, d)
            if not text.strip():
                return {"ok": False, "kind": "empty",
                        "error": "مۆدێلەکە وەڵامی بەتاڵی دایەوە."}
            return {"ok": True, "text": text,
                    "ms": int((time.time() - t0) * 1000)}
        # Claude / FCC model id
        if not fcc_ok():
            return {"ok": False, "kind": "error",
                    "error": "FCC وەڵام نادات — سەرەتا Claude چالاک بکە لە بەشی دەستگەیشتن، یان مۆدێلێکی OpenCode هەڵبژێرە."}
        return _pilot_chat_plan(
            "http://127.0.0.1:%d/v1/chat/completions" % FCC_PORT,
            model, prompt)
    except ProvError as e:
        return {"ok": False,
                "kind": _pilot_limit_kind(e.msg, e.status),
                "error": redact(e.msg)[:800]}
    except Exception as e:
        return {"ok": False, "kind": _pilot_limit_kind(str(e)),
                "error": redact(str(e))[:800]}


def _run_send_turn(text, emit, session_id=None, model_override=None,
                   job_id=None):
    try:
        state = load_state_for(session_id) or load_state()
        session_id = state.get("id")
        # 3.38: record every event into the session continuously
        # so tab switch / reload / restart / kill restores the
        # exact cards. Cleared only on done, after the final
        # assistant entry is already saved in history.
        _orig_emit = emit
        _live = list(state.get("live_events") or []) \
            if job_id and state.get("live_job_id") == job_id else []
        _live_last = [0.0]
        _cards = {"think": "", "tools": []}
        def _dedupe_rep(t):
            x = (t or "").strip()
            for _ in range(8):
                done = True
                for i in range(1, len(x)):
                    a, rest = x[:i].strip(), x[i:].strip()
                    if a and a == rest:
                        x = a; done = False; break
                if done:
                    break
            return x
        def emit(ev):
            _orig_emit(ev)
            try:
                if ev.get("t") == "ping":
                    return
                if ev.get("t") == "think" and ev.get("text") \
                        and any(ch.isalnum()
                                for ch in ev["text"]):  # 3.41
                    # 3.39: empty/whitespace reasoning never stored
                    t = ev["text"]
                    cur = _cards["think"]
                    if cur and t.startswith(cur):
                        _cards["think"] = t
                    elif not (cur and cur.startswith(t)):
                        # 3.41: new step appends with a separator
                        # into the ONE stored thinking text
                        if (cur and ev.get("id")
                                and _cards.get("think_id")
                                and ev["id"] != _cards["think_id"]
                                and not cur.endswith("\n")):
                            cur += "\n\n\u2014\n\n"
                        _cards["think"] = cur + t
                    if ev.get("id"):
                        _cards["think_id"] = ev["id"]
                    _cards["think"] = _dedupe_rep(_cards["think"])
                if ev.get("t") == "tool":
                    # 3.39: dedupe by id ONLY. The same bash
                    # command run again is its own card; name+input
                    # dedupe swallowed real bash steps.
                    if not (ev.get("id") and any(
                            x.get("id") == ev.get("id")
                            for x in _cards["tools"])):
                        _cards["tools"].append(
                            {"id": ev.get("id"),
                             "name": ev.get("name") or "tool",
                             "input": ev.get("input") or "",
                             "output": ""})
                if ev.get("t") in ("tool_input", "tool_output",
                                   "tool_result"):
                    # 3.39: command text streams in AFTER the tool
                    # announce; keep updating the stored card so a
                    # restored bash card shows command + output.
                    _hit = None
                    for x in _cards["tools"]:
                        if ev.get("id") and x.get("id") == ev.get("id"):
                            _hit = x
                            break
                    if _hit is None and ev.get("id"):
                        _hit = {"id": ev.get("id"), "name": "tool",
                                "input": "", "output": ""}
                        _cards["tools"].append(_hit)
                    if _hit is not None:
                        if ev["t"] == "tool_input":
                            if ev.get("replace"):
                                _hit["input"] = ev.get("text") or ""
                            else:
                                _hit["input"] = (_hit.get("input")
                                                 or "") + \
                                    (ev.get("text") or "")
                        elif ev.get("text"):
                            _hit["output"] = (_hit.get("output")
                                              or "") + ev["text"]
                        if ev["t"] == "tool_result":
                            _hit["is_error"] = bool(
                                ev.get("is_error"))
                if ev.get("t") == "done":
                    # thinking/tool cards become part of history:
                    # they survive restart exactly like messages
                    for m in reversed(state.get("history") or []):
                        if m.get("role") == "assistant":
                            if any(ch.isalnum() for ch in
                                   _cards["think"]):  # 3.41
                                m["think"] = _cards["think"]
                            _tools = [x for x in _cards["tools"]
                                      if x.get("name")
                                      or x.get("input")
                                      or x.get("output")]
                            if _tools:
                                m["tools"] = _tools
                            break
                    state["live_events"] = []
                    state["live_job_id"] = None
                    state["_live_write"] = True
                    save_state(state)
                    return
                if not (ev.get("t") == "think" and not any(
                        ch.isalnum()
                        for ch in (ev.get("text") or ""))):
                    _live.append(ev)  # 3.41: no empty-think replay
                if ev.get("t") in ("done", "error", "stopped",
                                   "vpn_alert", "question",
                                   "permission", "notice") \
                        or time.time() - _live_last[0] > 0.5:
                    # 3.42: was whole-store save per tool event
                    _live_last[0] = time.time()
                    state["live_events"] = list(_live)
                    state["live_job_id"] = job_id
                    state["_live_write"] = True
                    save_state(state)
            except Exception:
                pass
        if job_id and _current.get("stopped_job") == job_id:
            # 3.40: stop was pressed for THIS job before it ran
            emit({"t": "error", "text": "\u0648\u06d5\u0633\u062a\u06ce\u0646\u0631\u0627 \u25a0"})
            emit({"t": "done", "model": model_override})
            return
        model = model_override or state.get("model") or "gpt-6.1-sol"
        state["model"] = model
        # 3.35 resume: «بەردەوام بە» in the SAME session resumes the
        # preserved pending work (genuine-limit pause). Another
        # session saying it is a normal turn, never consumes it.
        if is_resume_word(text):
            _pend = _pop_pending(session_id)
            if _pend and _pend.get("text"):
                emit({"t": "notice", "text":
                      "\u0644\u06d5\u0648 \u0634\u0648\u06ce\u0646\u06d5\u0648\u06d5 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u0645 \u06a9\u06d5 \u0648\u06d5\u0633\u062a\u0627\u0628\u0648\u0648\u2026"})
                text = (_pend["text"] +
                        "\n\n[\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5 \u2014 continue exactly from where "
                        "you stopped, full context above.]")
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
                return
        if _current.get("stopped_job") != job_id:
            _current["stopped"] = False  # 3.40: new job only
            _current["stopped_job"] = None
        _current["resp"] = None
        # kill/recovery: same job re-runs - reuse its user entry
        user_entry = None
        if job_id:
            for m in reversed(state.get("history") or []):
                if m.get("job_id") == job_id and \
                        m.get("role") == "user":
                    user_entry = m
                    break
        if user_entry is None:
            user_entry = {"id": new_msg_id(), "role": "user",
                          "text": text, "model": model,
                          "job_id": job_id,
                          "ts": int(time.time())}
        # 3.38: persist the user message BEFORE the backend runs;
        # a switch/restart/kill mid-turn can never erase it
        _append_once(state, user_entry)
        state["live_events"] = list(_live)
        state["live_job_id"] = job_id
        state["_live_write"] = True
        save_state(state)
        emit({"t": "user", "id": user_entry["id"]})
        # 3.50 /pilot + /ultron: Pilot inside this chat, current
        # selected model is the planner via cyber-phone pilot_* tools.
        _low = text.strip().lower()
        if _low == "/pilot" or _low == "/ultron" \
                or _low.startswith("/pilot ") \
                or _low.startswith("/ultron "):
            _task = text.strip().split(None, 1)
            _task = _task[1].strip() if len(_task) > 1 else ""
            _pilot_bridge("/phone/pilot/mode?on=1")
            if not _task:
                msg = ("\U0001f534 Pilot \u062f\u0627\u06af\u06cc\u0631\u0633\u0627 \u2713 "
                       "\u0644\u06d5\u0646\u0627\u0648 \u0626\u06d5\u0645 \u0686\u0627\u062a\u06d5\u062f\u0627. "
                       "\u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u0628\u0646\u0648\u0648\u0633\u06d5\u060c \u0628\u06c6 \u0646\u0645\u0648\u0648\u0646\u06d5: "
                       "\u00ab\u062d\u0627\u0633\u06cc\u0628\u06d5 \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 \u0648 5+4 \u0628\u06a9\u06d5\u00bb\n"
                       "\u06cc\u06d5\u06a9\u06d5\u0645 \u062c\u0627\u0631 Accessibility "
                       "\u0686\u0627\u0644\u0627\u06a9 \u0628\u06a9\u06d5 (\u062f\u0648\u06af\u0645\u06d5\u06cc Pilot \u0644\u06d5\u0633\u06d5\u0631\u06d5\u0648\u06d5).")
                emit({"t": "delta", "text": msg})
                state["history"].append(
                    {"id": new_msg_id(), "role": "assistant",
                     "text": msg, "model": model})
                save_state(state)
                emit({"t": "done", "session_id": None,
                      "model": model})
                return
            text = ("[Ultron Pilot ON inside this chat. Use cyber-phone "
                    "pilot_* tools only: pilot_snapshot first, ONE "
                    "action, re-snapshot and VERIFY after every step, "
                    "ask Yes/No in chat before send/post/buy/delete, "
                    "never passwords/banking, pilot_done only after "
                    "screen proof. Task: " + _task + "]")
        _fast = pilot_instant_do(text) or instant_fast_do(text)
        if _fast is not None:
            emit({"t": "delta", "text": _fast})
            state["history"].append(
                {"id": new_msg_id(), "role": "assistant",
                 "text": _fast, "model": model})
            save_state(state)
            emit({"t": "done", "session_id": None,
                  "model": model})
            return
        if model.startswith("custom:"):
            rest = model[len("custom:"):]
            pid, _, cmodel = rest.partition("/")
            prov = provider_find(pid)
            if not prov or not cmodel:
                emit({"t": "error",
                      "text": "پڕۆڤایدەرەکە نەدۆزرایەوە — لە ⚙ پڕۆڤایدەرەکان بیپشکنە."})
                emit({"t": "done", "model": model})
                return
            reply = ""
            prov_err = None
            try:
                reply = _custom_turn_retry(text, prov, cmodel, state, emit)
            except ProvError as e:
                prov_err = e
                if classify_limit(e.msg, e.status) == "transient" \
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
                emit({"t": "error", "text": prov_err.msg})
            _current["resp"] = None
            if _current["stopped"]:
                emit({"t": "error", "text": "وەستێنرا ■"})
            _append_once(state, user_entry)
            if reply:
                state["history"].append(
                    {"id": new_msg_id(), "role": "assistant",
                     "text": reply, "model": model})
            append_seed(state, "custom", text, reply)
            save_state(state)
            emit({"t": "done", "session_id": None, "model": model})
            return
        if model.startswith("opencode/"):
            # bridge path: bypass FCC, straight to local OpenCode.
            # 3.35: kill/empty/transient/stream-drop auto-recover
            # silently (retry + backend restart, backoff). ONLY a
            # verified genuine OpenCode limit shows the VPN alert.
            reply = ""; oc_err = None; oc_kind = None
            genuine = False
            for attempt in range(4):
                reply = bridge_turn(text, model.split("/", 1)[1],
                                    state, emit)
                oc_err = state.pop("_last_error", None)
                oc_kind = state.pop("_last_error_kind", None)
                oc_name = state.pop("_last_error_name", "")
                oc_status = state.pop("_last_error_status", 0)
                genuine = is_genuine_oc_limit(oc_err, oc_status,
                                              oc_name) or \
                    limit_text_in_reply(reply)
                if reply or _current["stopped"] or genuine:
                    break
                if attempt == 3:
                    break
                if oc_kind in ("kill", "empty"):
                    emit({"t": "wait", "text":
                          "OpenCode \u062f\u0648\u0648\u0628\u0627\u0631\u06d5 \u062f\u06d5\u0633\u062a\u06cc \u067e\u06ce \u062f\u06d5\u06a9\u0631\u06ce\u062a\u06d5\u0648\u06d5 \u0648 \u0647\u06d5\u0645\u0627\u0646 \u06a9\u0627\u0631 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u06ce\u062a\u2026"})
                    ensure_opencode(wait=120, emit=emit)
                    time.sleep(3 * (attempt + 1))
                    continue
                if oc_err and classify_limit(oc_err) == "transient":
                    emit({"t": "wait", "text":
                          "\u0633\u0646\u0648\u0648\u0631\u06cc \u06a9\u0627\u062a\u06cc\u06cc\u06d5\u060c \u06a9\u06d5\u0645\u06ce\u06a9 \u0686\u0627\u0648\u06d5\u0695\u06ce \u062f\u06d5\u06a9\u06d5\u0645 \u0648 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u0645\u2026"})
                    time.sleep(5 * (attempt + 1))
                    continue
                break
            if genuine and not _current["stopped"]:
                # TRULY the OpenCode limit, OpenCode model in Claude:
                # preserve pending work per session, beautiful VPN
                # alert + system notification, input ready with
                # «بەردەوام بە». Rollover (3.27) still applies first
                # when it is a rollover-class limit.
                target_sid = session_id
                if reply:
                    _append_once(state, user_entry)
                    state["history"].append(
                        {"id": new_msg_id(), "role": "assistant",
                         "text": reply, "model": model})
                    append_seed(state, "oc", text, reply)
                    save_state(state)
                    _set_pending(target_sid,
                                 "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5 \u0644\u06d5\u0648 \u0634\u0648\u06ce\u0646\u06d5\u0648\u06d5 \u06a9\u06d5 \u0648\u06d5\u0633\u062a\u0627\u06cc\u062a",
                                 model)
                else:
                    if classify_limit(oc_err) == "rollover":
                        ns = rollover_events(state, text, oc_err,
                                             "opencode", emit)
                        if ns is not None:
                            target_sid = ns.get("id") or target_sid
                    _set_pending(target_sid, text, model)
                _write_alert("vpn")
                emit({"t": "vpn_alert", "text": VPN_ALERT["ku"],
                      "ar": VPN_ALERT["ar"], "en": VPN_ALERT["en"],
                      "restore_input": "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5",
                      "backend": "opencode", "model": model})
                emit({"t": "done", "session_id": target_sid,
                      "model": model})
                return
            if oc_err and classify_limit(oc_err) == "rollover" \
                    and not _current["stopped"]:
                # context/session rollover, NOT a genuine quota
                # limit: 3.27 handoff, no VPN alert.
                ns = rollover_events(state, text, oc_err,
                                     "opencode", emit)
                if ns is not None:
                    emit({"t": "done",
                          "session_id": ns.get("oc_session_id"),
                          "model": model})
                    return
            if _current["stopped"]:
                emit({"t": "error", "text": "\u0648\u06d5\u0633\u062a\u06ce\u0646\u0631\u0627 \u25a0"})
            elif oc_kind == "stuck":
                # 3.41: model stuck, NOT a limit: no VPN card,
                # work preserved, input restored to resend
                _set_pending(session_id, text, model)
                emit({"t": "error", "text":
                      "\u0645\u06c6\u062f\u06ce\u0644\u06d5\u06a9\u06d5 \u0648\u06d5\u0633\u062a\u0627 \u2014 "
                      "180 \u0686\u0631\u06a9\u06d5 \u0647\u06cc\u0686 \u067e\u06ce\u0634\u06a9\u06d5\u0648\u062a\u0646\u06ce\u06a9 \u0646\u06d5\u0628\u0648\u0648 "
                      "(\u0626\u06d5\u0645\u06d5 \u0633\u0646\u0648\u0648\u0631\u06cc \u0628\u06d5\u06a9\u0627\u0631\u0647\u06ce\u0646\u0627\u0646 \u0646\u06cc\u06cc\u06d5). "
                      "\u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u067e\u0627\u0631\u06ce\u0632\u0631\u0627\u0648\u06d5\u060c "
                      "\u0628\u06b5\u06ce \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5 \u06cc\u0627\u0646 \u062f\u0648\u0648\u0628\u0627\u0631\u06d5 \u0628\u0646\u06ce\u0631\u06d5.",
                      "restore_input":
                      "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5"})
            elif not reply and oc_kind in ("kill", "empty"):
                # recovery exhausted: honest named cause, NO VPN
                # alert, pending preserved for «بەردەوام بە»
                _set_pending(session_id, text, model)
                emit({"t": "error", "text":
                      "OpenCode \u0648\u06d5\u06b5\u0627\u0645\u06cc \u0646\u06d5\u062f\u0627\u06cc\u06d5\u0648\u06d5 \u0648 \u0686\u06d5\u0646\u062f \u062c\u0627\u0631 \u062f\u0648\u0648\u0628\u0627\u0631\u06d5 \u0647\u06d5\u0648\u06b5\u0645 \u062f\u0627\u06cc\u06d5\u0648\u06d5 \u2014 \u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u067e\u0627\u0631\u06ce\u0632\u0631\u0627\u0648\u06d5\u060c \u0628\u06b5\u06ce \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5.",
                      "restore_input": "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5"})
            oc_mid = state.pop("_oc_user_msg_id", None)
            oc_sid_used = state.pop("_oc_session_used", None)
            if oc_mid:
                user_entry["oc_message_id"] = oc_mid
                user_entry["oc_session_id"] = oc_sid_used
            if reply or not oc_kind:
                _append_once(state, user_entry)
            if reply:
                state["history"].append(
                    {"id": new_msg_id(), "role": "assistant",
                     "text": reply, "model": model})
            append_seed(state, "oc", text, reply)
            save_state(state)
            emit({"t": "done", "session_id": state.get("oc_session_id"),
                  "model": model})
            return
        waited = 0
        while not fcc_ok() and waited < 1800 \
                and not _current["stopped"]:
            if waited % 30 == 0:
                emit({"t": "wait", "text":
                      "FCC \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a\u2026 \u0686\u0627\u0648\u06d5\u0695\u06ce \u0628\u06a9\u06d5 (" +
                      str(waited) + "s)"})
            time.sleep(2); waited += 2
        if not fcc_ok():
            _set_pending(session_id, text, model)
            emit({"t": "error", "text":
                  "FCC \u0648\u06d5\u06b5\u0627\u0645 \u0646\u0627\u062f\u0627\u062a \u2014 \u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u067e\u0627\u0631\u06ce\u0632\u0631\u0627\u0648\u06d5\u060c \u0628\u06b5\u06ce \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5.",
                  "restore_input": "\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5"})
            emit({"t": "done", "model": model})
            return
        os.makedirs(WORK, exist_ok=True)
        prompt_text = text
        if state.get("seed_claude"):
            # revert fork: fresh Claude session seeded with the
            # kept context (Claude CLI has no server-side rewind)
            prompt_text = state["seed_claude"] + "\n\n" + text
            state["seed_claude"] = None
        def run_turn(cont):
            cmd = [CLAUDE_BIN, "-p", "--output-format", "stream-json",
                   "--verbose", "--include-partial-messages",
                   "--permission-mode", "bypassPermissions"]
            user_sys = claude_user_prompt()
            if user_sys:
                cmd += ["--append-system-prompt", user_sys]
            if model:
                cmd += ["--model", model]
            if cont and state.get("session_id"):
                # 3.24 parity: resume the exact shared CLI session
                cmd += ["--resume", str(state["session_id"])]
            elif cont:
                cmd.append("--continue")
            cmd.append(prompt_text)
            # 3.40: never erase a stop between recovery attempts
            proc = subprocess.Popen(
                cmd, cwd=WORK, env=wrapper_env(), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                start_new_session=True)
            _current["proc"] = proc
            err_tail = []
            def drain_err():
                try:
                    for l in proc.stderr:
                        err_tail.append(l.rstrip())
                        del err_tail[:-20]
                except Exception:
                    pass
            threading.Thread(target=drain_err, daemon=True).start()
            ctx = {"partial": False, "text": "",
                   "session_id": state.get("session_id"), "result": None}
            held = []
            _last_line = [time.time()]
            def _hb():
                while proc.poll() is None:
                    time.sleep(20)
                    if time.time() - _last_line[0] > 60:
                        emit({"t": "wait", "text":
                              "Claude \u0647\u06ce\u0634\u062a\u0627 \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a\u2026 (" +
                              str(int(time.time() - _last_line[0])) +
                              "s)"})
                        _last_line[0] = time.time()
            threading.Thread(target=_hb, daemon=True).start()
            for line in proc.stdout:
                _last_line[0] = time.time()
                for ev in parse_stream_line(line, ctx):
                    if ev.get("t") == "error":
                        held.append(ev)
                    else:
                        emit(ev)
            proc.wait()
            _current["proc"] = None
            return ctx, held, proc.returncode, err_tail
        _orig_prompt = prompt_text
        ctx, held, rc, err_tail = run_turn(bool(state.get("session_id")))
        no_conv = any("No conversation found" in (e.get("text") or "")
                      for e in held)
        if no_conv and not ctx["text"] and not _current["stopped"]:
            state["session_id"] = None
            prompt_text = _orig_prompt
            ctx, held, rc, err_tail = run_turn(False)
        # 3.35: Claude/FCC death mid-turn -> silent auto-recovery:
        # wait for FCC (supervisor restarts it), resume the SAME
        # Claude session, continue. Never a VPN alert here.
        for _attempt in range(5):
            _held_txt = " ".join(e.get("text") or "" for e in held)
            _err_txt = (_held_txt + " " + "\n".join(err_tail)).lower()
            _death = (rc not in (0, None) or
                      any(k in _err_txt for k in (
                          "econnrefused", "econnreset", "connection",
                          "socket", "fetch failed", "network")))
            if (not _death or _current["stopped"] or
                    classify_limit(_held_txt) == "rollover"):
                break
            emit({"t": "wait", "text":
                  "Claude \u067e\u0686\u0695\u0627\u060c \u0628\u06d5\u062e\u06c6\u06a9\u0627\u0631 \u062f\u0648\u0648\u0628\u0627\u0631\u06d5 \u062f\u06d5\u0633\u062a\u06cc \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a\u06d5\u0648\u06d5 \u0648 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u062f\u06d5\u0628\u06ce\u062a\u2026"})
            _w = 0
            while not fcc_ok() and _w < 600 \
                    and not _current["stopped"]:
                time.sleep(2); _w += 2
            time.sleep(3 * (_attempt + 1))
            _prev_text = ctx.get("text") or ""
            if ctx.get("session_id"):
                state["session_id"] = ctx["session_id"]
            prompt_text = ("\u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06d5 \u0644\u06d5\u0648 \u0634\u0648\u06ce\u0646\u06d5\u0648\u06d5 \u06a9\u06d5 \u0648\u06d5\u0633\u062a\u0627\u06cc\u062a"
                           if _prev_text else _orig_prompt)
            ctx, held, rc, err_tail = run_turn(
                bool(state.get("session_id")))
            if _prev_text and ctx.get("text"):
                ctx["text"] = _prev_text + ctx["text"]
            elif _prev_text:
                ctx["text"] = _prev_text
        held_text = " ".join(e.get("text") or "" for e in held)
        if classify_limit(held_text + " " +
                          "\n".join(err_tail)) == "rollover" \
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
            emit(ev)
        if _current["stopped"]:
            emit({"t": "error", "text": "وەستێنرا ■"})
        elif rc not in (0, None) and ctx["result"] is None and not held:
            _set_pending(session_id, text, model)
            tail = redact("\n".join(err_tail[-6:]))[:800]
            emit({"t": "error", "text": "Claude هەڵەی دا (exit %s) %s"
                  % (rc, tail)})
        state["session_id"] = ctx.get("session_id") or state.get("session_id")
        _append_once(state, user_entry)
        if ctx["text"]:
            state["history"].append(
                {"id": new_msg_id(), "role": "assistant",
                 "text": ctx["text"], "model": model})
        append_seed(state, "claude", text, ctx["text"])
        save_state(state)
        emit({"t": "done", "session_id": state.get("session_id"),
              "model": model})
    except (BrokenPipeError, ConnectionResetError):
        # 3.35: client disconnected - work continues in background.
        pass
    except Exception as e:
        try:
            emit({"t": "error", "text": redact(str(e))[:500]})
            emit({"t": "done", "model": None})
        except Exception:
            pass
    finally:
        _current["proc"] = None
        _current["oc_session"] = None

def _oc_abort(sid):
    try:
        oc_request("/session/%s/abort" % sid, {}, timeout=10)
    except Exception:
        pass

if __name__ == "__main__":
    print("claude-chat 3.49 on 127.0.0.1:%d (opencode bridge :%d)"
          % (PORT, OC_PORT), flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
