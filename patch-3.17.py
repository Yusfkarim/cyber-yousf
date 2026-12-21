#!/usr/bin/env python3
# Cyber Yousf 3.17 patch: embedded Vazirmatn + Noto Naskh Arabic fonts
# (SIL OFL 1.1, Google Fonts arabic subsets, base64 in claude-chat.py)
# + custom provider management inside Claude UI.
import base64, os, shutil, urllib.request
P = "/data/muse-workspace/projects/opencode-linux-app"
F = P + "/app/assets/claude-chat.py"
s = open(F, encoding="utf-8").read()
orig = s
def rep(old, new, n=1):
    global s
    assert s.count(old) >= n, "NOT FOUND: " + old[:140]
    s = s.replace(old, new, n)

FONTS = {
    "__VAZIR_B64__":
        "https://fonts.gstatic.com/s/vazirmatn/v16/Dxxo8j6PP2D_kU2muijlGMWWIGroe7ll.woff2",
    "__NASKH_B64__":
        "https://fonts.gstatic.com/s/notonaskharabic/v44/RrQKbpV-9Dd1b1OAGA6M9PkyDuVBeN2DHV2mLXgzTrc.woff2",
}
def font_b64(url):
    cache = "/tmp/fonts317/" + url.rsplit("/", 1)[1]
    if not os.path.exists(cache):
        os.makedirs("/tmp/fonts317", exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "CyberYousf/3.17"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        open(cache, "wb").write(data)
    data = open(cache, "rb").read()
    assert data[:4] == b"wOF2", cache
    return base64.b64encode(data).decode()

if "custom providers (3.17)" not in s:
    rep("# Cyber Yousf 3.16: Claude Code terminal-look chat UI (RTL/Kurdish-correct)",
        "# Cyber Yousf 3.17: Claude Code terminal-look chat UI (RTL/Kurdish-correct)\n"
        "# 3.17: embedded Vazirmatn + Noto Naskh Arabic (OFL 1.1) fonts and\n"
        "# custom provider management (OpenAI-compatible / Anthropic /\n"
        "# Responses): add/delete/fetch-models/test-all in parallel with\n"
        "# latency, models in picker, streaming chat + bash tool loop.\n"
        "# Provider keys live only in a mode-600 private file, always masked.")
    rep('headers={"User-Agent": "CyberYousf/3.16"})',
        'headers={"User-Agent": "CyberYousf/3.17"})')
    rep("v3.16 · Cyber Yousf", "v3.17 · Cyber Yousf")
    rep('print("claude-chat 3.16 on 127.0.0.1:%d (opencode bridge :%d)"',
        'print("claude-chat 3.17 on 127.0.0.1:%d (opencode bridge :%d)"')

    # ---- fonts CSS ----
    rep("""@font-face{font-family:CyberArabic;src:local("Noto Naskh Arabic"),local("Noto Sans Arabic"),local("Noto Sans Arabic UI"),local(KacstNaskh),local("Segoe UI"),local(Tahoma);
 unicode-range:U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF}""",
"""/* 3.17 embedded fonts (OFL 1.1): Vazirmatn for UI, Noto Naskh Arabic
   for chat body. Arabic-script subsets only, so Latin/code stays mono
   (terminal look) and letter-spacing stays 0 (connected letters). */
@font-face{font-family:CyberVazir;font-style:normal;font-weight:100 900;
 font-display:swap;src:url(data:font/woff2;base64,__VAZIR_B64__) format("woff2");
 unicode-range:U+0600-06FF,U+0750-077F,U+0870-0891,U+0897-08E1,U+08E3-08FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC}
@font-face{font-family:CyberNaskh;font-style:normal;font-weight:400 700;
 font-display:swap;src:url(data:font/woff2;base64,__NASKH_B64__) format("woff2");
 unicode-range:U+0600-06FF,U+0750-077F,U+0870-0891,U+0897-08E1,U+08E3-08FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC}
@font-face{font-family:CyberArabic;src:local("Noto Naskh Arabic"),local("Noto Sans Arabic"),local("Noto Sans Arabic UI"),local(KacstNaskh),local("Segoe UI"),local(Tahoma);
 unicode-range:U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF}""")
    rep("""body{display:flex;flex-direction:column;background:#0c0c0c;color:#e8e8e8;
 font-family:CyberArabic,CyberTerm,ui-monospace,Menlo,Consolas,"Noto Naskh Arabic","Noto Sans Arabic",KacstNaskh,monospace}""",
"""body{display:flex;flex-direction:column;background:#0c0c0c;color:#e8e8e8;
 font-family:CyberVazir,CyberNaskh,CyberArabic,CyberTerm,ui-monospace,Menlo,Consolas,"Noto Naskh Arabic","Noto Sans Arabic",KacstNaskh,monospace;
 text-rendering:optimizeLegibility;-webkit-font-smoothing:antialiased}""")
    rep("#term{flex:1;overflow-y:auto;padding:14px 14px 10px;font-size:20px;line-height:1.85}",
        "#term{flex:1;overflow-y:auto;padding:14px 14px 10px;font-size:20px;line-height:2}")
    rep(".body{flex:1;min-width:0;white-space:pre-wrap;word-break:break-word;text-align:start}",
        ".body{flex:1;min-width:0;white-space:pre-wrap;word-break:break-word;text-align:start;\n"
        " font-family:CyberNaskh,CyberVazir,CyberArabic,CyberTerm,ui-monospace,monospace;line-height:2.05}")
    rep("""#inp{flex:1;background:transparent;border:0;outline:none;color:#fff;resize:none;
 font-size:20px;line-height:1.7;font-family:inherit;max-height:34vh;padding:0}""",
"""#inp{flex:1;background:transparent;border:0;outline:none;color:#fff;resize:none;
 font-size:20px;line-height:1.95;font-family:CyberVazir,CyberNaskh,CyberArabic,CyberTerm,monospace;max-height:34vh;padding:0}""")

    # ---- custom models in picker ----
    rep("""    for mid in AYAI_MODELS:""",
"""    for p in providers_load():
        for mid in p.get("models") or []:
            cid = "custom:%s/%s" % (p["id"], mid)
            if cid in seen:
                continue
            seen.add(cid)
            out.append({"id": cid,
                        "label": mid + " (" + p.get("name", "custom") + ")",
                        "available": True,
                        "note": PROVIDER_TYPE_LABELS.get(p.get("type"), "")})
    for mid in AYAI_MODELS:""")

    # ---- provider backend (inserted before HTML) ----
    backend = r'''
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

def provider_public(p):
    key = p.get("api_key") or ""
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
    key = p.get("api_key") or ""
    if p.get("type") == "anthropic":
        if key:
            h["x-api-key"] = key
        h["anthropic-version"] = "2023-06-01"
    elif key:
        h["Authorization"] = "Bearer " + key
    return h

def prov_candidates(p, path):
    base = (p.get("base_url") or "").rstrip("/")
    if base.endswith("/v1"):
        return [base + path]
    if p.get("type") == "anthropic":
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
            last = ProvError(e.code, prov_clean_error(
                p, "HTTP %s: %s" % (e.code, body[:500])))
            if e.code == 404 and i + 1 < len(urls):
                continue
            raise last
        except Exception as e:
            raise ProvError(0, prov_clean_error(p, str(e)))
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

def provider_test_one(p, model):
    t0 = time.time()
    typ = p.get("type")
    try:
        if typ == "anthropic":
            prov_json(p, "/messages",
                      {"model": model, "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ping"}]},
                      timeout=25)
        elif typ == "responses":
            prov_json(p, "/responses",
                      {"model": model, "input": "ping",
                       "max_output_tokens": 16}, timeout=25)
        else:
            try:
                prov_json(p, "/chat/completions",
                          {"model": model, "max_tokens": 1,
                           "messages": [{"role": "user", "content": "ping"}]},
                          timeout=25)
            except ProvError as e:
                if e.status == 400 and "max_tokens" in e.msg:
                    prov_json(p, "/chat/completions",
                              {"model": model, "max_completion_tokens": 16,
                               "messages": [{"role": "user",
                                             "content": "ping"}]},
                              timeout=25)
                else:
                    raise
        return {"model": model, "ok": True,
                "latency_ms": int((time.time() - t0) * 1000), "error": ""}
    except ProvError as e:
        return {"model": model, "ok": False,
                "latency_ms": int((time.time() - t0) * 1000),
                "error": e.msg}
    except Exception as e:
        return {"model": model, "ok": False,
                "latency_ms": int((time.time() - t0) * 1000),
                "error": prov_clean_error(p, str(e))}

def provider_test_all(p):
    models = list(p.get("models") or [])
    results = [None] * len(models)
    with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(8, max(1, len(models)))) as ex:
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

BASH_TOOL_DESC = ("Run a bash command in /root/work inside Cyber Yousf "
                  "Linux and return stdout+stderr. Use for files, code, "
                  "and phone-bridge curl calls described in CLAUDE.md.")
def run_bash_tool(command, emit):
    emit({"t": "tool", "name": "bash",
          "input": redact(json.dumps({"command": command},
                                     ensure_ascii=False))[:2000]})
    try:
        os.makedirs(WORK, exist_ok=True)
        env = dict(os.environ)
        env.setdefault("HOME", "/root")
        env["LANG"] = "C.UTF-8"; env["LC_ALL"] = "C.UTF-8"
        proc = subprocess.Popen(["/bin/sh", "-c", command], cwd=WORK,
                                env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace",
                                start_new_session=True)
        _current["proc"] = proc
        deadline = time.time() + 180
        out = ""
        while True:
            if _current["stopped"]:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except Exception: pass
                out += "\n[stopped]"
                break
            if time.time() > deadline:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception: pass
                out += "\n[timeout 180s]"
                break
            try:
                chunk, _ = proc.communicate(timeout=1)
                out += chunk or ""
                break
            except subprocess.TimeoutExpired:
                continue
        _current["proc"] = None
    except Exception as e:
        out = "bash error: " + str(e)
    out = redact(out)[:8000] or "(no output)"
    emit({"t": "tool_result", "text": out[:3000], "is_error": False})
    return out

def custom_system():
    base = ("You are the coding assistant inside Cyber Yousf (Claude Code "
            "UI). Reply in the user language; Sorani Kurdish by default. "
            "You have a bash tool running in /root/work. Keep answers "
            "clear and concise.")
    extra = claude_system_prompt()
    return base + ("\n\n" + extra if extra else "")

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
    hist = [{"role": m["role"], "content": m["text"]}
            for m in (state.get("history") or [])[-24:]
            if m.get("role") in ("user", "assistant") and m.get("text")]
    messages = hist + [{"role": "user", "content": text}]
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
                    "tools": [{"name": "bash",
                               "description": BASH_TOOL_DESC,
                               "input_schema": {
                                   "type": "object",
                                   "properties": {"command":
                                                  {"type": "string"}},
                                   "required": ["command"]}}]}
            blocks = {}
            with prov_open(p, "/messages", body, timeout=300) as r:
                if "text/event-stream" not in (r.headers.get(
                        "Content-Type") or ""):
                    d = json.loads(r.read() or b"{}")
                    for b in d.get("content") or []:
                        if b.get("type") == "text":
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
                        elif et == "content_block_delta":
                            d = ev.get("delta") or {}
                            if d.get("type") == "text_delta" and d.get("text"):
                                round_text += d["text"]
                                emit({"t": "delta", "text": d["text"]})
                            elif d.get("type") == "input_json_delta":
                                blk = blocks.get(ev.get("index"))
                                if blk is not None:
                                    blk["json"] += d.get("partial_json") or ""
                        elif et == "error":
                            raise ProvError(0, prov_clean_error(
                                p, json.dumps(ev.get("error") or ev)[:500]))
                    for blk in blocks.values():
                        if blk["type"] == "tool_use":
                            tool_calls.append(
                                {"id": blk["id"] or "tool",
                                 "name": blk["name"] or "bash",
                                 "arguments": blk["json"] or "{}"})
        elif typ == "responses":
            body = {"model": model_id, "stream": True,
                    "instructions": system, "input": resp_input,
                    "tools": [{"type": "function", "name": "bash",
                               "description": BASH_TOOL_DESC,
                               "parameters": {
                                   "type": "object",
                                   "properties": {"command":
                                                  {"type": "string"}},
                                   "required": ["command"]}}]}
            calls = {}
            with prov_open(p, "/responses", body, timeout=300) as r:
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
                        if et == "response.output_text.delta" and ev.get("delta"):
                            round_text += ev["delta"]
                            emit({"t": "delta", "text": ev["delta"]})
                        elif et == "response.output_item.added":
                            item = ev.get("item") or {}
                            if item.get("type") == "function_call":
                                calls[ev.get("output_index")] = {
                                    "id": item.get("call_id") or item.get("id")
                                          or "tool",
                                    "name": item.get("name") or "bash",
                                    "arguments": item.get("arguments") or ""}
                        elif et == "response.function_call_arguments.delta":
                            c = calls.get(ev.get("output_index"))
                            if c is not None:
                                c["arguments"] += ev.get("delta") or ""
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
                               "function": {
                                   "name": "bash",
                                   "description": BASH_TOOL_DESC,
                                   "parameters": {
                                       "type": "object",
                                       "properties": {"command":
                                                      {"type": "string"}},
                                       "required": ["command"]}}}]}
            calls = {}
            with prov_open(p, "/chat/completions", body, timeout=300) as r:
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
                        if delta.get("content"):
                            round_text += delta["content"]
                            emit({"t": "delta", "text": delta["content"]})
                        for tc in delta.get("tool_calls") or []:
                            idx = tc.get("index", 0)
                            c = calls.setdefault(
                                idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                c["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                c["name"] = fn["name"]
                            if fn.get("arguments"):
                                c["arguments"] += fn["arguments"]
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
            cmd = str(args.get("command") or "")
            out = run_bash_tool(cmd, emit) if cmd else "(empty command)"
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

'''
    rep("\nHTML = r\"\"\"", backend + "\nHTML = r\"\"\"")

    # ---- provider UI: CSS ----
    rep("</style></head><body>",
r"""#provrow{display:flex;gap:8px;align-items:center;margin:6px 0 2px}
#provb{flex:1;background:#161616;color:#e8e8e8;border:1px solid #333;
 border-radius:8px;padding:8px 11px;font-size:16px;font-family:inherit;cursor:pointer}
#provb b{color:#d97757}
#provcount{font-size:14px;color:#8a8a8a;white-space:nowrap}
#provpanel{position:fixed;inset:0;z-index:30;background:rgba(0,0,0,.72);
 display:none;overflow-y:auto;padding:14px 12px calc(18px + env(safe-area-inset-bottom))}
#provpanel.open{display:block}
.provcard{background:#141414;border:1px solid #2c2c2c;border-radius:14px;
 padding:14px;margin:0 auto 12px;max-width:560px}
.provcard h2{margin:0 0 4px;font-size:20px;color:#fff}
.provcard h3{margin:0 0 8px;font-size:17px;color:#d97757}
.provsub{color:#8a8a8a;font-size:14.5px;line-height:1.7;margin-bottom:10px}
.pfield{margin:9px 0}
.pfield label{display:block;font-size:14.5px;color:#bdbdbd;margin-bottom:4px}
.pfield input,.pfield select{width:100%;background:#0f0f0f;color:#fff;
 border:1px solid #383838;border-radius:9px;padding:10px 11px;font-size:16px;
 font-family:inherit;outline:none}
.pfield input:focus,.pfield select:focus{border-color:#d97757}
.pfield input.ltr{direction:ltr;text-align:left;font-size:15px}
.pbtn{background:#d97757;color:#fff;border:0;border-radius:9px;padding:10px 14px;
 font-size:16px;font-family:inherit;cursor:pointer;width:100%}
.pbtn:disabled{opacity:.55}
.prowbtns{display:flex;gap:7px;margin-top:9px}
.prowbtns .pbtn2{flex:1;white-space:nowrap;padding:8px 4px;font-size:14.5px}
.pbtn2{background:#1d1d1d;color:#e8e8e8;border:1px solid #383838;border-radius:8px;
 padding:8px 11px;font-size:15px;font-family:inherit;cursor:pointer}
.pbtn2:disabled{opacity:.55}
.pbtn2.danger{color:#ff7b72;border-color:#5a2b28}
.phead{display:flex;justify-content:space-between;gap:8px;align-items:flex-start}
.pname{font-size:18px;color:#fff;font-weight:700;word-break:break-word}
.pbadge{flex:none;background:#2a1c16;color:#e8a184;border:1px solid #5a3524;
 border-radius:999px;padding:2px 9px;font-size:13px;direction:ltr}
.pmeta{color:#8a8a8a;font-size:14px;line-height:1.7;word-break:break-all}
.pmeta .ltr{direction:ltr;unicode-bidi:embed}
.pmodels{margin-top:9px;border-top:1px solid #262626}
.pmodel{display:flex;gap:8px;align-items:center;padding:8px 0;
 border-bottom:1px solid #202020;font-size:15px}
.pmodel .mid{flex:1;min-width:0;direction:ltr;text-align:left;
 word-break:break-all;color:#e8e8e8}
.pmodel .st{flex:none;font-size:14px;white-space:nowrap}
.pmodel .ok{color:#4ec9a2}.pmodel .bad{color:#ff7b72}.pmodel .wait{color:#8a8a8a}
.pmodel .use{flex:none;background:#17352c;color:#7ee2c4;border:1px solid #24584a;
 border-radius:8px;padding:6px 10px;font-size:14.5px;font-family:inherit;cursor:pointer}
.perr{color:#ff7b72;font-size:13.5px;line-height:1.6;word-break:break-word;
 padding:0 0 7px;direction:ltr;text-align:left}
#pstatus{color:#e8a184;font-size:15px;line-height:1.7;min-height:24px;
 max-width:560px;margin:0 auto 8px}
</style></head><body>""")

    # ---- provider UI: button row + panel HTML ----
    rep(""" <div id="chat"></div>""",
""" <div id="provrow"><button id="provb"><b>⚙</b> پڕۆڤایدەرەکان · Providers</button>
 <span id="provcount"></span></div>
 <div id="chat"></div>""")
    rep("""<div id="ctl">""",
"""<div id="provpanel">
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
 <div class="pfield"><label>جۆر · Type</label>
 <select id="ptype"><option value="openai">OpenAI-compatible</option>
 <option value="anthropic">Anthropic</option>
 <option value="responses">Responses</option></select></div>
 <button class="pbtn" id="padd">زیاد بکە و مۆدێلەکان بهێنە</button></div>
 <div id="pstatus"></div>
 <div id="provlist"></div>
</div>
<div id="ctl">""")

    # ---- provider UI: JS ----
    prov_js = r"""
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
 document.getElementById('provcount').textContent=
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
   pstat(j.models.length+' مۆدێل هات ✓ ('+j.latency_ms+'ms)')}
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
document.getElementById('provb').onclick=openProv;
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
   pstat(f.models.length+' مۆدێل هات ✓ ('+f.latency_ms+'ms) — ئێستا «تێستکردنی هەموو» دابگرە')}
  catch(e){pstat('زیادکرا، بەڵام هێنانی مۆدێل سەرکەوتوو نەبوو: '+e.message)}
  await loadProviders();models(false);
 }catch(e){pstat('هەڵە: '+e.message)}
 btn.disabled=false};
if(location.search.indexOf('providers')>=0)openProv();
else loadProviders();
"""
    rep("hist();health();models(false);",
        prov_js + "\nhist();health();models(false);")

    # ---- handler: GET /providers, DELETE /providers/<id> ----
    rep("""        elif self.path == "/history":""",
"""        elif self.path == "/providers":
            self._send(200, json.dumps(
                {"providers": [provider_public(p)
                               for p in providers_load()]},
                ensure_ascii=False))
        elif self.path == "/history":""")
    rep("""    def do_POST(self):""",
"""    def do_DELETE(self):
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
    def do_POST(self):""")

    # ---- handler: POST provider routes (before /model) ----
    rep("""        if self.path == "/model":""",
"""        _pm = re.match(r"^/providers/([A-Za-z0-9_-]+)/(fetch-models|fetch|test-all|test)$",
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
            base = (d.get("base_url") or "").strip().rstrip("/")
            key = (d.get("api_key") or "").strip()
            typ = (d.get("type") or "openai").strip()
            if not name or not base:
                self._send(400, json.dumps(
                    {"error": "name and base_url required"},
                    ensure_ascii=False)); return
            if typ not in PROVIDER_TYPES:
                self._send(400, json.dumps(
                    {"error": "type must be openai, anthropic or responses"},
                    ensure_ascii=False)); return
            if not re.match(r"^https?://[^\\s/]+", base):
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
        if self.path == "/model":""")

    # ---- send routing: custom provider before opencode bridge ----
    rep("""            if model.startswith("opencode/"):""",
"""            if model.startswith("custom:"):
                rest = model[len("custom:"):]
                pid, _, cmodel = rest.partition("/")
                prov = provider_find(pid)
                if not prov or not cmodel:
                    emit({"t": "error",
                          "text": "پڕۆڤایدەرەکە نەدۆزرایەوە — لە ⚙ پڕۆڤایدەرەکان بیپشکنە."})
                    emit({"t": "done", "model": model})
                    return
                reply = ""
                try:
                    reply = custom_turn(text, prov, cmodel, state, emit)
                except ProvError as e:
                    emit({"t": "error", "text": e.msg})
                except Exception as e:
                    emit({"t": "error",
                          "text": prov_clean_error(prov, str(e))})
                if _current["stopped"]:
                    emit({"t": "error", "text": "وەستێنرا ■"})
                state.setdefault("history", []).append(
                    {"role": "user", "text": text})
                if reply:
                    state["history"].append(
                        {"role": "assistant", "text": reply})
                save_state(state)
                emit({"t": "done", "session_id": None, "model": model})
                return
            if model.startswith("opencode/"):""")

    # ---- embed fonts ----
    for placeholder, url in FONTS.items():
        assert placeholder in s, placeholder
        s = s.replace(placeholder, font_b64(url))

assert s != orig or "custom providers (3.17)" in s
if s != orig:
    shutil.copy(F, F + ".bak-3.16")
    open(F, "w", encoding="utf-8").write(s)
print("claude-chat.py patched, bytes", len(s.encode()))

M = P + "/app/AndroidManifest.xml"; m = open(M).read()
if 'android:versionName="3.16"' in m:
    assert 'android:versionCode="37"' in m
    shutil.copy(M, M + ".bak-3.16")
    m = m.replace('android:versionCode="37"', 'android:versionCode="38"')
    m = m.replace('android:versionName="3.16"', 'android:versionName="3.17"')
    open(M, "w").write(m)
B = P + "/build.sh"; b = open(B).read()
if "cyber-yousf-3.16.apk" in b:
    assert b.count("cyber-yousf-3.16.apk") == 2
    shutil.copy(B, B + ".bak-3.16")
    b = b.replace("cyber-yousf-3.16.apk", "cyber-yousf-3.17.apk")
    b = b.replace("# v3.16: Claude/FCC bundle", "# v3.17: Claude/FCC bundle")
    open(B, "w").write(b)
print("manifest+build.sh bumped to 3.17/38")
