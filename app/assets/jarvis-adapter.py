#!/usr/bin/env python3
"""Cyber Yusf Jarvis adapter: OpenAI Chat Completions -> Jarvis Responses API.

OpenCode (via @ai-sdk/openai-compatible) speaks POST /v1/chat/completions.
jarvisai.to only supports POST /v1/responses with stream=true (Codex style).
This local proxy on 127.0.0.1:4098 converts both directions, including
streaming text and function/tool calls. Jarvis API keys are read from the
pool file /root/.config/cyber-yusf/jarvis.keys (one key per line, written
by the Access tab, mode 600; legacy single jarvis.key migrates into it)
or JARVIS_API_KEYS/JARVIS_API_KEY env; keys are never logged. v2.1 pool:
on 401/402/429 or a quota error body the adapter marks that key
invalid/exhausted in jarvis-status.json (keyed by SHA-256 hash, no key
values), persists the active index, and rotates to the next key. An
exhausted/invalid key is NEVER deleted automatically - it stays in the
pool, is skipped while another key works, and is retried only when every
other key has failed; only the user deletes a key (Access tab). Jarvis
API sends no rate-limit/quota headers (checked 2026-12-16 on /v1/models
and /v1/responses), so status comes from the last response code; any
quota headers that ever appear are captured into the status file.
"""
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
import threading
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("JARVIS_ADAPTER_PORT", "4098"))
UPSTREAM = os.environ.get("JARVIS_UPSTREAM", "https://jarvisai.to/v1").rstrip("/")
KEY_FILE = os.environ.get(
    "JARVIS_KEY_FILE", "/root/.config/cyber-yusf/jarvis.key")
KEYS_FILE = os.environ.get(
    "JARVIS_KEYS_FILE", os.path.join(os.path.dirname(KEY_FILE), "jarvis.keys"))
STATUS_FILE = os.environ.get(
    "JARVIS_STATUS_FILE",
    os.path.join(os.path.dirname(KEY_FILE), "jarvis-status.json"))
UA = ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36")
MODELS = ["gpt-6.1-sol", "gpt-6-astra"]
_models_cache = {"at": 0, "models": list(MODELS)}
_models_lock = threading.Lock()

def fetch_models(key=None, force=False):
    """All available/new Jarvis models from upstream /models (cached 5 min).
    Tries pool keys in order (rotating past exhausted/invalid), falls back
    to last known list on any error. Keys never logged."""
    now = time.time()
    with _models_lock:
        if not force and now - _models_cache["at"] < 300:
            return list(_models_cache["models"])
    models = None
    cands = candidates(key)
    attempts = cands if cands else [{"index": None, "key": ""}]
    for cand in attempts:
        try:
            headers = {"User-Agent": UA, "Accept": "application/json"}
            if cand["key"]:
                headers["Authorization"] = "Bearer " + cand["key"]
            req = urllib.request.Request(UPSTREAM + "/models", headers=headers)
            with _opener().open(req, timeout=15) as r:
                resp_headers = r.headers
                obj = json.loads(r.read().decode("utf-8", "replace"))
            data = obj.get("data") if isinstance(obj, dict) else obj
            ids = []
            for m in data or []:
                mid = m.get("id") if isinstance(m, dict) else str(m)
                if mid and mid not in ids:
                    ids.append(mid)
            if ids:
                models = ids
                if cand["key"]:
                    mark_key(cand, "active", 200, resp_headers)
                break
        except urllib.error.HTTPError as e:
            raw = ""
            try:
                raw = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            sys.stderr.write("jarvis-adapter models key idx %s HTTP %s\n"
                             % (cand["index"], e.code))
            if cand["key"]:
                st = classify(e.code, raw)
                if st:
                    mark_key(cand, st, e.code, e.headers)
                if not is_rotatable(e.code, raw):
                    break
        except Exception as e:
            sys.stderr.write("jarvis-adapter models fetch failed: %s\n" % e)
            if cand["key"]:
                mark_key(cand, "unknown", 0)
    with _models_lock:
        if models:
            _models_cache["models"] = models
            _models_cache["at"] = now
        return list(_models_cache["models"])


PLACEHOLDERS = {"", "YOUR_API_KEY", "JARVIS_KEY_IN_ACCESS", "jarvis-adapter"}
# 3.46: VPN-aware opener, decided PER REQUEST. v1.8 forced direct
# (free proxies reset long streams) but that leaked the real IP for
# every Jarvis model call while VPN was ON. Now: VPN routing on +
# local-proxy alive -> via VPN local-proxy (same fastest circuit); VPN
# off/dead -> direct, never hang on a dead proxy.
def _opener():
    try:
        with open("/root/.cyber-vpn-routing") as _f:
            routing = _f.read().strip() == "1"
    except Exception:
        routing = False
    if routing:
        try:
            import socket as _s
            with _s.create_connection(("127.0.0.1", 10809), timeout=0.5):
                pass
            px = "http://127.0.0.1:10809"
            return urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": px, "https": px}))
        except Exception:
            pass
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


_pool_lock = threading.Lock()
QUOTA_WORDS = ("quota", "insufficient", "rate limit", "rate_limit",
               "exhausted", "credit", "balance", "limit exceeded",
               "too many", "payment required", "billing")


def _key_id(k):
    return hashlib.sha256(k.encode()).hexdigest()


def _read_lines(path):
    out = []
    try:
        with open(path) as f:
            for line in f:
                k = line.strip()
                if k and not k.startswith("#") and k not in out:
                    out.append(k)
    except Exception:
        pass
    return out


def _write_private(path, text):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass


def load_status():
    try:
        with open(STATUS_FILE) as f:
            st = json.load(f)
        if isinstance(st, dict):
            st.setdefault("active", 0)
            if not isinstance(st.get("keys"), dict):
                st["keys"] = {}
            return st
    except Exception:
        pass
    return {"active": 0, "keys": {}}


def save_status(st):
    try:
        _write_private(STATUS_FILE, json.dumps(st) + "\n")
    except Exception as e:
        sys.stderr.write("jarvis-adapter status save failed: %s\n" % e)


def read_pool():
    """Pool keys from jarvis.keys; migrate legacy single jarvis.key in."""
    keys = _read_lines(KEYS_FILE)
    if not keys:
        legacy = _read_lines(KEY_FILE)
        if legacy:
            keys = legacy[:1]
            try:
                _write_private(KEYS_FILE, "\n".join(keys) + "\n")
                sys.stderr.write(
                    "jarvis-adapter migrated legacy jarvis.key into pool "
                    "(%d key)\n" % len(keys))
            except Exception:
                pass
    return keys


def classify(code, raw=""):
    if code in (401, 403):
        return "invalid"
    if code in (402, 429):
        return "exhausted"
    low = (raw or "").lower()
    if any(w in low for w in QUOTA_WORDS):
        return "exhausted"
    if code >= 500:
        return "unknown"
    return None


def is_rotatable(code, raw=""):
    return classify(code, raw) in ("invalid", "exhausted", "unknown")


def quota_headers(headers):
    out = {}
    if headers is None:
        return out
    try:
        items = headers.items()
    except Exception:
        return out
    for k, v in items:
        lk = k.lower()
        if ("ratelimit" in lk or "rate-limit" in lk or "quota" in lk
                or lk == "retry-after" or "remaining" in lk):
            out[lk] = str(v)
    return out


def mark_key(cand, status, code, headers=None):
    """Persist per-key status + active index. Never deletes a key."""
    k = cand.get("key") or ""
    if not k:
        return
    with _pool_lock:
        st = load_status()
        entry = {"status": status, "code": int(code or 0),
                 "at": int(time.time())}
        q = quota_headers(headers)
        if q:
            entry["quota"] = q
        st["keys"][_key_id(k)] = entry
        pool = read_pool()
        idx = cand.get("index")
        if status == "active":
            for kid, e in st["keys"].items():
                if kid != _key_id(k) and e.get("status") == "active":
                    e["status"] = "standby"
            if idx is not None:
                st["active"] = idx
        elif status in ("exhausted", "invalid"):
            # Move active pointer to the next usable key; the bad key
            # stays in the pool (manual delete only).
            if idx is not None and pool and st.get("active") == idx:
                nxt = idx
                for step in range(1, len(pool) + 1):
                    j = (idx + step) % len(pool)
                    e = st["keys"].get(_key_id(pool[j])) or {}
                    if e.get("status") not in ("exhausted", "invalid"):
                        nxt = j
                        break
                st["active"] = nxt
        if pool:
            st["active"] = max(0, min(int(st.get("active") or 0),
                                      len(pool) - 1))
        save_status(st)


def candidates(incoming=None):
    """Ordered [{index,key}] to try: active first, wrap; exhausted/invalid
    last (retried only if every other key fails - quota may have reset)."""
    if incoming and incoming not in PLACEHOLDERS:
        pool = read_pool()
        if incoming not in pool:
            return [{"index": None, "key": incoming}]
    env_keys = []
    for src in (os.environ.get("JARVIS_API_KEYS", ""),
                os.environ.get("JARVIS_API_KEY", "")):
        for k in re.split(r"[\s,]+", src.strip()):
            if k and k not in env_keys:
                env_keys.append(k)
    if env_keys:
        return [{"index": None, "key": k} for k in env_keys]
    pool = read_pool()
    if not pool:
        return []
    st = load_status()
    active = max(0, min(int(st.get("active") or 0), len(pool) - 1))
    order = [(active + i) % len(pool) for i in range(len(pool))]
    good, bad = [], []
    for i in order:
        e = st["keys"].get(_key_id(pool[i])) or {}
        cand = {"index": i, "key": pool[i]}
        (bad if e.get("status") in ("exhausted", "invalid") else good).append(cand)
    return good + bad


def read_key(incoming=None):
    cands = candidates(incoming)
    return cands[0]["key"] if cands else ""


def pool_status():
    """Status summary WITHOUT key values (safe for /health)."""
    pool = read_pool()
    st = load_status()
    active = max(0, min(int(st.get("active") or 0), len(pool) - 1)) if pool else 0
    out = []
    for i, k in enumerate(pool):
        e = st["keys"].get(_key_id(k)) or {}
        out.append({"index": i, "active": i == active,
                    "status": e.get("status", "unknown"),
                    "code": e.get("code", 0), "at": e.get("at", 0),
                    "quota": e.get("quota")})
    return {"count": len(pool), "active": active if pool else None,
            "keys": out, "quota_provided_by_api": False}


def content_parts(content, role):
    """Chat message content -> Responses input content parts."""
    if content is None:
        return []
    if isinstance(content, str):
        if not content:
            return []
        kind = "output_text" if role == "assistant" else "input_text"
        return [{"type": kind, "text": content}]
    parts = []
    if isinstance(content, list):
        for p in content:
            if not isinstance(p, dict):
                continue
            t = p.get("type")
            if t in ("text", "input_text", "output_text"):
                kind = "output_text" if role == "assistant" else "input_text"
                parts.append({"type": kind, "text": p.get("text", "")})
            elif t == "image_url":
                url = (p.get("image_url") or {}).get("url", "")
                if url:
                    parts.append({"type": "input_image", "image_url": url})
            elif t == "input_image":
                parts.append(p)
    return parts


def convert_messages(messages):
    items = []
    instructions = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role", "user")
        if role in ("system", "developer"):
            parts = content_parts(m.get("content"), "user")
            txt = "\n".join(p.get("text", "") for p in parts if p.get("text"))
            if txt:
                instructions.append(txt)
            continue
        if role == "tool":
            out = m.get("content")
            if not isinstance(out, str):
                out = json.dumps(out, ensure_ascii=False)
            items.append({
                "type": "function_call_output",
                "call_id": m.get("tool_call_id", ""),
                "output": out,
            })
            continue
        parts = content_parts(m.get("content"), role)
        if parts:
            items.append({"role": role, "content": parts})
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            items.append({
                "type": "function_call",
                "call_id": tc.get("id", ""),
                "name": fn.get("name", ""),
                "arguments": fn.get("arguments", "") or "",
            })
    return items, "\n\n".join(instructions)


def convert_tools(tools):
    out = []
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        if t.get("type") == "function" and isinstance(t.get("function"), dict):
            fn = t["function"]
            item = {
                "type": "function",
                "name": fn.get("name", ""),
                "description": fn.get("description", ""),
                "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
            }
            if "strict" in fn:
                item["strict"] = fn["strict"]
            out.append(item)
        elif t.get("type") == "function" and t.get("name"):
            out.append(t)
    return out


def build_responses_request(body):
    items, instructions = convert_messages(body.get("messages"))
    req = {
        "model": body.get("model") or MODELS[0],
        "input": items,
        "stream": True,
    }
    if instructions:
        req["instructions"] = instructions
    tools = convert_tools(body.get("tools"))
    if tools:
        req["tools"] = tools
    tc = body.get("tool_choice")
    if tc == "auto" or tc == "none" or tc == "required":
        req["tool_choice"] = tc
    elif isinstance(tc, dict):
        fn = tc.get("function") or {}
        name = fn.get("name") or tc.get("name")
        if name:
            req["tool_choice"] = {"type": "function", "name": name}
    if body.get("temperature") is not None:
        req["temperature"] = body["temperature"]
    if body.get("top_p") is not None:
        req["top_p"] = body["top_p"]
    max_out = body.get("max_completion_tokens") or body.get("max_tokens")
    if max_out:
        req["max_output_tokens"] = max_out
    if body.get("reasoning_effort"):
        req["reasoning"] = {"effort": body["reasoning_effort"]}
    return req


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("jarvis-adapter %s\n" % (fmt % args))

    def send_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def incoming_key(self):
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return self.headers.get("x-api-key", "").strip()

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        if path in ("/v1/models", "/models"):
            force = "refresh=1" in self.path
            models = fetch_models(self.incoming_key(), force=force)
            self.send_json(200, {
                "object": "list",
                "data": [{"id": m, "object": "model", "created": 0,
                          "owned_by": "jarvis"} for m in models],
            })
        elif path in ("/v1/keys/status", "/keys/status"):
            self.send_json(200, pool_status())
        elif path in ("/health", "/v1/health", ""):
            self.send_json(200, {"ok": True, "adapter": "jarvis-responses",
                                 "key_set": bool(read_key(self.incoming_key())),
                                 "pool": pool_status(),
                                 "models": fetch_models(self.incoming_key())})
        else:
            self.send_json(404, {"error": {"message": "not found",
                                           "type": "invalid_request_error"}})

    def do_POST(self):
        path = self.path.split("?")[0].rstrip("/")
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self.send_json(404, {"error": {"message": "not found",
                                           "type": "invalid_request_error"}})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception as e:
            self.send_json(400, {"error": {"message": "bad json: %s" % e,
                                           "type": "invalid_request_error"}})
            return
        key = self.incoming_key()
        if not candidates(key):
            self.send_json(401, {"error": {
                "message": "Jarvis API key not set. Open the Access tab in "
                           "Cyber Yusf and add your Jarvis key(s).",
                "type": "invalid_request_error", "code": "jarvis_key_missing"}})
            return
        req_body = build_responses_request(body)
        model = req_body["model"]
        want_stream = bool(body.get("stream"))
        if want_stream:
            # Headers + heartbeat go out immediately so OpenCode/proxychains
            # never see an idle socket while Jarvis thinks (ECONNRESET fix).
            self.stream_chat_retry(req_body, model, body, key)
            return
        try:
            resp = self.open_upstream(req_body, key)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(raw)
            except Exception:
                err = {"error": {"message": raw[:500],
                                 "type": "upstream_error"}}
            self.send_json(e.code, err)
            return
        except Exception as e:
            self.send_json(502, {"error": {"message": "jarvis upstream: %s" % e,
                                           "type": "upstream_error"}})
            return
        self.collect_chat(resp, model)


    def open_upstream(self, req_body, incoming=None):
        """POST /responses direct; rotate pool on exhausted/invalid key.
        Exhausted keys stay in the pool (manual delete only)."""
        cands = candidates(incoming)
        if not cands:
            raise RuntimeError("no jarvis keys")
        last = None
        for ci, cand in enumerate(cands):
            for attempt in range(3):
                req = urllib.request.Request(
                    UPSTREAM + "/responses",
                    data=json.dumps(req_body).encode(),
                    headers={
                        "Authorization": "Bearer " + cand["key"],
                        "Content-Type": "application/json",
                        "Accept": "text/event-stream",
                        "User-Agent": UA,
                        "Connection": "close",
                    }, method="POST")
                try:
                    resp = _opener().open(req, timeout=600)
                    try:
                        resp.fp.raw._sock.setsockopt(
                            socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    except Exception:
                        pass
                    mark_key(cand, "active", 200, resp.headers)
                    if ci > 0:
                        sys.stderr.write(
                            "jarvis-adapter rotated to key idx %s (ok)\n"
                            % cand["index"])
                    return resp
                except urllib.error.HTTPError as e:
                    raw = e.read().decode("utf-8", "replace")
                    st = classify(e.code, raw)
                    sys.stderr.write(
                        "jarvis-adapter key idx %s HTTP %s (%s)\n"
                        % (cand["index"], e.code, st or "no-rotate"))
                    if st:
                        mark_key(cand, st, e.code, e.headers)
                    if is_rotatable(e.code, raw) and ci + 1 < len(cands):
                        last = e
                        e.fp = io.BytesIO(raw.encode())
                        break  # next key
                    e.fp = io.BytesIO(raw.encode())
                    raise
                except Exception as e:
                    last = e
                    sys.stderr.write(
                        "jarvis-adapter key idx %s attempt %d failed: %s\n"
                        % (cand["index"], attempt + 1, e))
                    if attempt < 2:
                        time.sleep(2 * (attempt + 1))
            else:
                mark_key(cand, "unknown", 0)
                continue  # network-dead key: try next, keep this key
        if last is not None:
            raise last
        raise RuntimeError("no jarvis keys")

    def stream_chat_retry(self, req_body, model, body, key):
        cid = "chatcmpl-jarvis-%d" % int(time.time())
        created = int(time.time())
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        lock = threading.Lock()
        stop = threading.Event()

        def write_raw(data):
            with lock:
                self.wfile.write(data)
                self.wfile.flush()

        def chunk(delta, finish=None, usage=None):
            obj = {"id": cid, "object": "chat.completion.chunk",
                   "created": created, "model": model,
                   "choices": [{"index": 0, "delta": delta,
                                "finish_reason": finish}]}
            if usage is not None:
                obj["usage"] = usage
            write_raw(("data: " + json.dumps(obj, ensure_ascii=False)
                       + "\n\n").encode())

        def heartbeat():
            while not stop.wait(5):
                try:
                    write_raw(b": keepalive\n\n")
                except Exception:
                    return
        hb = threading.Thread(target=heartbeat, daemon=True)
        try:
            chunk({"role": "assistant", "content": ""})
            hb.start()
            try:
                resp = self.open_upstream(req_body, key)
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                try:
                    msg = json.loads(raw)["error"]["message"]
                except Exception:
                    msg = raw[:300]
                chunk({"content": "[Jarvis error %s: %s]" % (e.code, msg)})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\n\n")
                return
            except Exception as e:
                chunk({"content": "[Jarvis connection failed after retries: %s. "
                                  "Check internet and try again.]" % e})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\n\n")
                return
            self.stream_events(resp, model, body, chunk, write_raw)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            stop.set()

    def stream_events(self, resp, model, req_body, chunk, write_raw):
        tool_index = {}
        saw_tool = False
        usage = None
        try:
            for event, data in self.iter_events(resp):
                if not isinstance(data, dict):
                    continue
                etype = data.get("type") or event or ""
                if etype == "response.output_text.delta":
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"content": delta})
                elif etype == "response.output_item.added":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        idx = len(tool_index)
                        tool_index[item.get("id") or item.get("call_id")] = idx
                        chunk({"tool_calls": [{
                            "index": idx,
                            "id": item.get("call_id") or item.get("id", ""),
                            "type": "function",
                            "function": {"name": item.get("name", ""),
                                         "arguments": ""}}]})
                elif etype == "response.function_call_arguments.delta":
                    idx = tool_index.get(data.get("item_id"), 0)
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"tool_calls": [{
                            "index": idx,
                            "function": {"arguments": delta}}]})
                elif etype == "response.output_item.done":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        key_id = item.get("id") or item.get("call_id")
                        if key_id not in tool_index:
                            idx = len(tool_index)
                            tool_index[key_id] = idx
                            chunk({"tool_calls": [{
                                "index": idx,
                                "id": item.get("call_id") or item.get("id", ""),
                                "type": "function",
                                "function": {
                                    "name": item.get("name", ""),
                                    "arguments": item.get("arguments", "") or "",
                                }}]})
                elif etype in ("response.completed", "response.incomplete"):
                    u = (data.get("response") or {}).get("usage") or {}
                    if u:
                        usage = {"prompt_tokens": u.get("input_tokens", 0),
                                 "completion_tokens": u.get("output_tokens", 0),
                                 "total_tokens": u.get("total_tokens", 0)}
                elif etype in ("error", "response.failed"):
                    err = data.get("error") or (data.get("response") or {}).get("error") or {}
                    msg = err.get("message", "jarvis error") if isinstance(err, dict) else str(err)
                    chunk({"content": "\n[Jarvis error: %s]" % msg})
            finish = "tool_calls" if saw_tool else "stop"
            include_usage = bool((req_body.get("stream_options") or {})
                                 .get("include_usage"))
            chunk({}, finish=finish, usage=usage if include_usage else None)
            write_raw(b"data: [DONE]\n\n")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                chunk({"content": "\n[Jarvis stream interrupted: %s]" % e})
                chunk({}, finish="stop")
                write_raw(b"data: [DONE]\n\n")
            except Exception:
                pass
        finally:
            try:
                resp.close()
            except Exception:
                pass

    # ---- Responses SSE -> Chat Completions ----
    def iter_events(self, resp):
        event = None
        data_lines = []
        for raw in resp:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line == "":
                if data_lines:
                    data = "\n".join(data_lines)
                    data_lines = []
                    if data.strip() == "[DONE]":
                        yield ("done", None)
                        continue
                    try:
                        yield (event, json.loads(data))
                    except Exception:
                        pass
                event = None
                continue
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            try:
                yield (event, json.loads("\n".join(data_lines)))
            except Exception:
                pass

    def stream_chat(self, resp, model, req_body):
        cid = "chatcmpl-jarvis-%d" % int(time.time())
        created = int(time.time())
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        def chunk(delta, finish=None, usage=None):
            obj = {
                "id": cid, "object": "chat.completion.chunk",
                "created": created, "model": model,
                "choices": [{"index": 0, "delta": delta,
                             "finish_reason": finish}],
            }
            if usage is not None:
                obj["usage"] = usage
            self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False)
                              + "\n\n").encode())
            self.wfile.flush()

        tool_index = {}
        saw_tool = False
        usage = None
        try:
            chunk({"role": "assistant", "content": ""})
            for event, data in self.iter_events(resp):
                if not isinstance(data, dict):
                    continue
                etype = data.get("type") or event or ""
                if etype == "response.output_text.delta":
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"content": delta})
                elif etype == "response.output_item.added":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        idx = len(tool_index)
                        tool_index[item.get("id") or item.get("call_id")] = idx
                        chunk({"tool_calls": [{
                            "index": idx,
                            "id": item.get("call_id") or item.get("id", ""),
                            "type": "function",
                            "function": {"name": item.get("name", ""),
                                         "arguments": ""},
                        }]})
                elif etype == "response.function_call_arguments.delta":
                    idx = tool_index.get(data.get("item_id"), 0)
                    delta = data.get("delta", "")
                    if delta:
                        chunk({"tool_calls": [{
                            "index": idx,
                            "function": {"arguments": delta},
                        }]})
                elif etype == "response.output_item.done":
                    item = data.get("item") or {}
                    if item.get("type") == "function_call":
                        saw_tool = True
                        key_id = item.get("id") or item.get("call_id")
                        if key_id not in tool_index:
                            idx = len(tool_index)
                            tool_index[key_id] = idx
                            chunk({"tool_calls": [{
                                "index": idx,
                                "id": item.get("call_id") or item.get("id", ""),
                                "type": "function",
                                "function": {
                                    "name": item.get("name", ""),
                                    "arguments": item.get("arguments", "") or "",
                                },
                            }]})
                elif etype in ("response.completed", "response.incomplete"):
                    r = data.get("response") or {}
                    u = r.get("usage") or {}
                    if u:
                        usage = {
                            "prompt_tokens": u.get("input_tokens", 0),
                            "completion_tokens": u.get("output_tokens", 0),
                            "total_tokens": u.get("total_tokens", 0),
                        }
                elif etype in ("error", "response.failed"):
                    err = data.get("error") or (data.get("response") or {}).get("error") or {}
                    msg = err.get("message", "jarvis error") if isinstance(err, dict) else str(err)
                    chunk({"content": "\n[Jarvis error: %s]" % msg})
            finish = "tool_calls" if saw_tool else "stop"
            include_usage = bool((req_body.get("stream_options") or {})
                                 .get("include_usage"))
            chunk({}, finish=finish,
                  usage=usage if include_usage else None)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                resp.close()
            except Exception:
                pass

    def collect_chat(self, resp, model):
        text = []
        tool_calls = []
        usage = None
        for event, data in self.iter_events(resp):
            if not isinstance(data, dict):
                continue
            etype = data.get("type") or event or ""
            if etype == "response.output_text.delta":
                text.append(data.get("delta", ""))
            elif etype == "response.output_item.done":
                item = data.get("item") or {}
                if item.get("type") == "function_call":
                    tool_calls.append({
                        "id": item.get("call_id") or item.get("id", ""),
                        "type": "function",
                        "function": {"name": item.get("name", ""),
                                     "arguments": item.get("arguments", "") or ""},
                    })
            elif etype in ("response.completed", "response.incomplete"):
                u = (data.get("response") or {}).get("usage") or {}
                if u:
                    usage = {"prompt_tokens": u.get("input_tokens", 0),
                             "completion_tokens": u.get("output_tokens", 0),
                             "total_tokens": u.get("total_tokens", 0)}
        message = {"role": "assistant", "content": "".join(text) or None}
        if tool_calls:
            message["tool_calls"] = tool_calls
        obj = {
            "id": "chatcmpl-jarvis-%d" % int(time.time()),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": message,
                         "finish_reason": "tool_calls" if tool_calls else "stop"}],
        }
        if usage:
            obj["usage"] = usage
        self.send_json(200, obj)


if __name__ == "__main__":
    _pool = read_pool()
    sys.stderr.write("jarvis-adapter pool: %d key(s), active idx %s\n"
                     % (len(_pool), pool_status()["active"]))
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    sys.stderr.write("jarvis-adapter listening 127.0.0.1:%d -> %s/responses\n"
                     % (PORT, UPSTREAM))
    server.serve_forever()
