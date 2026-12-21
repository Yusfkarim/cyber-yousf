#!/usr/bin/env python3
"""3.24 patch4: terminal/chat Claude parity + prompt crash defence.
Original Claude bundle/FCC untouched; chat side bridges to same CLI
state: ~/.claude/settings.json model + ~/.claude/projects sessions."""
import sys

def sub(path, old, new, cnt=1):
    s = open(path, encoding="utf-8").read()
    assert old in s, "NOT FOUND in %s: %r" % (path, old[:90])
    open(path, "w", encoding="utf-8").write(s.replace(old, new, cnt))
    print("patched", path, old[:50].replace("\n", " "))

CC = sys.argv[1]   # claude-chat.py
MA = sys.argv[2]   # MainActivity.java

# ---- 1. terminal model aliases + clean labels ----
sub(CC, '''CLAUDE_MODELS = [("claude-opus-4-5", "Claude Opus 4.5"),
                 ("claude-sonnet-4-5", "Claude Sonnet 4.5"),
                 ("claude-haiku-4-5", "Claude Haiku 4.5")]''',
'''# 3.24 parity: same models the original Claude terminal /model menu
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
        return False''')

# live FCC labels cleaned + dedupe by pretty label
sub(CC, '''        out.append({"id": mid, "label": mid + " (Claude \\u00b7 FCC)",
                    "group": "claude", "available": True,
                    "note": "\\u0644\\u06d5 FCC\\u200c\\u06d5\\u0648\\u06d5 \\u0632\\u06cc\\u0646\\u062f\\u0648\\u0648\\u06d5 \\u2713"})''',
'''        out.append({"id": mid,
                    "label": pretty_model_label(mid) + " (Claude \\u00b7 FCC)",
                    "group": "claude", "available": True,
                    "note": "\\u0644\\u06d5 FCC\\u200c\\u06d5\\u0648\\u06d5 \\u0632\\u06cc\\u0646\\u062f\\u0648\\u0648\\u06d5 \\u2713"})''')
sub(CC, '''        out.append({"id": mid, "label": mid + " (FCC)",
                    "group": "fcc", "available": True, "note": ""})''',
'''        out.append({"id": mid,
                    "label": pretty_model_label(mid) + " (FCC)",
                    "group": "fcc", "available": True, "note": ""})''')

# terminal -> chat: adopt terminal model when chat current is Claude-side
sub(CC, '''    if (current or "").startswith("ayai/"):
        current = "gpt-6.1-sol"  # 3.22: ayai gone, fall back safely''',
'''    if (current or "").startswith("ayai/"):
        current = "gpt-6.1-sol"  # 3.22: ayai gone, fall back safely
    # 3.24 parity: if the terminal model changed (settings.json) and
    # chat is on a Claude/FCC model, chat follows the terminal.
    tm = terminal_model()
    claude_ids = [m[0] for m in CLAUDE_MODELS]
    if tm and tm in seen and (not current or current in claude_ids
                              or "claude" in str(current).lower()):
        current = tm''')

# chat -> terminal on /model
sub(CC, '''            st = load_state(); st["model"] = mid; save_state(st)''',
'''            st = load_state(); st["model"] = mid; save_state(st)
            sync_terminal_model(mid)  # 3.24: terminal shows same model''')

# ---- 2. shared sessions: CLI ~/.claude/projects ----
sub(CC, '''def sessions_public(store):''',
'''def cli_sessions(limit=30):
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
                        if isinstance(c, str) and c.strip() and \\
                                not c.startswith("<"):
                            title = c.strip()[:80]
                            break
        except Exception:
            pass
        out.append({"uuid": r["uuid"], "path": r["path"],
                    "updated": int(r["mtime"]),
                    "title": title or "Claude session"})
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
                    text = "\\n".join(
                        b.get("text", "") for b in c
                        if isinstance(b, dict) and b.get("type") == "text")
                text = text.strip()
                if text and not text.startswith("<system"):
                    hist.append({"id": new_msg_id(), "role": role,
                                 "text": text[:8000]})
    except Exception:
        pass
    return hist[-limit:]

def sessions_public(store):''')

sub(CC, '''    rows.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": rows, "active_id": store.get("active_id")}''',
'''    # 3.24 parity: terminal CLI sessions appear in the same list;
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
    rows.sort(key=lambda r: (not r["pinned"], -r["updated"]))
    return {"sessions": rows, "active_id": store.get("active_id")}''')

# session_action: cli: open/pin/rename/delete
sub(CC, '''        if action == "new":''',
'''        if sid.startswith("cli:") and action in ("open", "pin",
                                                  "rename", "delete"):
            uuid_ = sid[4:]
            meta = store.setdefault("cli_meta", {})
            if action == "pin":
                meta.setdefault(uuid_, {})["pinned"] = \\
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
            out["history"] = _active(store).get("history", [])
            return 200, out
        if action == "new":''')

# exact same CLI session: --resume <id> instead of --continue
sub(CC, '''                if cont:
                    cmd.append("--continue")''',
'''                if cont and state.get("session_id"):
                    # 3.24 parity: resume the exact shared CLI session
                    cmd += ["--resume", str(state["session_id"])]
                elif cont:
                    cmd.append("--continue")''')

# ---- 3. slash parity additions (original Claude commands) ----
sub(CC, """['/privacy-settings','Privacy settings'],['/install-github-app','GitHub app']];""",
"""['/privacy-settings','Privacy settings'],['/install-github-app','GitHub app'],
['/effort','Reasoning effort'],['/fast','Fast mode'],
['/plan','Plan mode'],['/tasks','Background tasks'],
['/diff','View diff'],['/copy','Copy last reply'],
['/export','Export conversation'],['/rename','Rename session',2],
['/fork','Fork session'],['/sandbox','Sandbox settings'],
['/statusline','Status line'],['/keybindings','Keybindings (terminal)'],
['/exit','Exit (terminal)'],['/quit','Quit (terminal)']];""")

# ---- 4. MainActivity prompt crash defence ----
sub(MA, 'bar.addView(barButton("پرۆمپت", "ic_chat", 1.0f, v -> show(promptScroll)));',
'''bar.addView(barButton("پرۆمپت", "ic_chat", 1.0f, v -> {
            // 3.24: Prompt must never crash the app
            try { show(promptScroll); }
            catch (Throwable t) {
                try { show(promptScroll); } catch (Throwable ignored) { }
            }
        }));''')

s = open(MA, encoding="utf-8").read()
s = s.replace("v.getParent().requestDisallowInterceptTouchEvent(",
              "if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(")
open(MA, "w", encoding="utf-8").write(s)
print("patched parent guard")

print("patch4 OK")
