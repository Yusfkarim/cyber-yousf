#!/usr/bin/env python3
# Cyber Yousf 3.17 phone simulation: mock custom providers (all 3 types)
import json, os, stat, subprocess, sys, threading, time
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BASE = "/tmp/cyber317"
os.makedirs(BASE + "/work", exist_ok=True)
for f in ("state.json", "cache.json", "providers.json"):
    p = os.path.join(BASE, f)
    if os.path.exists(p):
        os.remove(p)
KU = "سڵاو یوسف! ئەمە وەڵامی مۆدێلی تایبەتە بە پیتی پەیوەستەکان؛ ڕیزبەندییەکەی دروستە."
fails = []
def chk(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + " " + str(x)[:300], flush=True)
    if not c:
        fails.append(n)

class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def _sse(self, events):
        body = "".join("data: " + json.dumps(e, ensure_ascii=False) + "\n\n"
                       for e in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path.endswith("/v1/models"):
            self._json(200, {"object": "list", "data": [
                {"id": "mock-good"}, {"id": "mock-bad"},
                {"id": "mock-tool"}]})
        else:
            self._json(200, {"object": "list",
                             "data": [{"id": "gpt-6.1-sol"}]})
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            d = {}
        time.sleep(0.45)  # latency + parallel test-all proof
        model = d.get("model") or ""
        if model == "mock-bad":
            self._json(500, {"error": {"message": "model exploded"}})
            return
        blob = json.dumps(d, ensure_ascii=False)
        tooltest = "TOOLTEST" in blob
        has_tool_result = ("tool_call_id" in blob or "tool_result" in blob
                           or "function_call_output" in blob)
        if self.path.endswith("/v1/chat/completions"):
            if not d.get("stream"):
                self._json(200, {"choices": [{"message": {
                    "role": "assistant", "content": "pong"}}]})
            elif has_tool_result:
                self._sse([{"choices": [{"delta": {"content":
                    "ئەنجامی ئامرازەکە گەیشت ✓ " + KU}}]},
                    ])
                # note: [DONE] omitted on purpose, parser must cope
            elif tooltest:
                self._sse([{"choices": [{"delta": {"tool_calls": [
                    {"index": 0, "id": "call1", "type": "function",
                     "function": {"name": "bash", "arguments":
                                  json.dumps({"command":
                                              "echo cyber317-tool-ok"})}}]},
                    "finish_reason": "tool_calls"}]}])
            else:
                self._sse([{"choices": [{"delta": {"content": KU[:20]}}]},
                           {"choices": [{"delta": {"content": KU[20:]}}]}])
        elif self.path.endswith("/v1/messages"):
            if not self.headers.get("x-api-key"):
                self._json(401, {"error": {"message": "no x-api-key"}})
                return
            if not d.get("stream"):
                self._json(200, {"content": [{"type": "text",
                                               "text": "pong"}]})
            elif has_tool_result:
                self._sse([
                    {"type": "content_block_start", "index": 0,
                     "content_block": {"type": "text", "text": ""}},
                    {"type": "content_block_delta", "index": 0,
                     "delta": {"type": "text_delta",
                               "text": "ئەنجامی ئامرازەکە گەیشت ✓ " + KU}},
                    {"type": "message_stop"}])
            elif tooltest:
                self._sse([
                    {"type": "content_block_start", "index": 0,
                     "content_block": {"type": "tool_use", "id": "toolu1",
                                       "name": "bash", "input": {}}},
                    {"type": "content_block_delta", "index": 0,
                     "delta": {"type": "input_json_delta",
                               "partial_json": json.dumps(
                                   {"command": "echo cyber317-tool-ok"})}},
                    {"type": "content_block_stop", "index": 0},
                    {"type": "message_stop"}])
            else:
                self._sse([
                    {"type": "content_block_start", "index": 0,
                     "content_block": {"type": "text", "text": ""}},
                    {"type": "content_block_delta", "index": 0,
                     "delta": {"type": "text_delta", "text": KU}},
                    {"type": "message_stop"}])
        elif self.path.endswith("/v1/responses"):
            if not d.get("stream"):
                self._json(200, {"output": [{"type": "message",
                    "content": [{"type": "output_text", "text": "pong"}]}]})
            elif has_tool_result:
                self._sse([{"type": "response.output_text.delta",
                            "delta": "ئەنجامی ئامرازەکە گەیشت ✓ " + KU},
                           {"type": "response.completed",
                            "response": {"id": "r2"}}])
            elif tooltest:
                self._sse([
                    {"type": "response.output_item.added", "output_index": 0,
                     "item": {"type": "function_call", "id": "fc1",
                              "call_id": "call1", "name": "bash",
                              "arguments": ""}},
                    {"type": "response.function_call_arguments.delta",
                     "output_index": 0,
                     "delta": json.dumps({"command":
                                          "echo cyber317-tool-ok"})},
                    {"type": "response.output_item.done", "output_index": 0,
                     "item": {"type": "function_call", "id": "fc1",
                              "call_id": "call1", "name": "bash",
                              "arguments": json.dumps(
                                  {"command": "echo cyber317-tool-ok"})}},
                    {"type": "response.completed",
                     "response": {"id": "r1"}}])
            else:
                self._sse([{"type": "response.output_text.delta",
                            "delta": KU},
                           {"type": "response.completed",
                            "response": {"id": "r1"}}])
        else:
            self._json(404, {"error": "unknown path"})

mock = ThreadingHTTPServer(("127.0.0.1", 18217), Mock)
threading.Thread(target=mock.serve_forever, daemon=True).start()
fcc = ThreadingHTTPServer(("127.0.0.1", 18218), Mock)
threading.Thread(target=fcc.serve_forever, daemon=True).start()

def start_chat():
    env = dict(os.environ, CYBER_CHAT_PORT="14117", FCC_PORT="18218",
               OPENCODE_PORT="14097", CYBER_OPENCODE_BIN="/bin/false",
               CYBER_CHAT_STATE=BASE + "/state.json",
               CYBER_OC_CACHE=BASE + "/cache.json",
               CYBER_PROVIDERS_FILE=BASE + "/providers.json",
               CYBER_CHAT_WORK=BASE + "/work")
    p = subprocess.Popen([sys.executable,
                          PROJ + "/app/assets/claude-chat.py"], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True)
    for _ in range(50):
        try:
            with urllib.request.urlopen("http://127.0.0.1:14117/health",
                                        timeout=2) as r:
                if r.status == 200:
                    return p
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("chat server did not start")

def http(path, data=None, method=None):
    req = urllib.request.Request(
        "http://127.0.0.1:14117" + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")

srv = start_chat()
try:
    code, html = http("/")
    chk("UI 200 + v3.17", code == 200 and "v3.17" in html)
    chk("UI embedded Vazirmatn+Naskh woff2",
        "CyberVazir" in html and "CyberNaskh" in html
        and html.count("data:font/woff2;base64,") == 2)
    chk("UI line-height bigger + letter-spacing 0",
        "line-height:2}" in html and "line-height:2.05" in html
        and "letter-spacing:0!important" in html)
    chk("UI provider button+panel+form",
        'id="provb"' in html and 'id="provpanel"' in html
        and 'id="pname"' in html and 'id="purl"' in html
        and 'id="pkey"' in html and 'id="ptype"' in html
        and "OpenAI-compatible" in html and "Anthropic" in html
        and "Responses" in html)
    chk("UI ctl small faint kept",
        "opacity:.5" in html and "width:34px;height:34px" in html)
    chk("UI terminal look kept",
        "auto mode on" in html and "Claude Code" in html
        and 'id="gt">&gt;' in html)

    provs = {}
    for typ, name in (("openai", "Mock OpenAI"),
                      ("anthropic", "Mock Anthropic"),
                      ("responses", "Mock Responses")):
        code, body = http("/providers", {
            "name": name, "base_url": "http://127.0.0.1:18217/v1",
            "api_key": "dummy-sim-key-" + typ + "-9876", "type": typ})
        j = json.loads(body)
        chk("add provider " + typ, code == 200 and j["ok"], body[:200])
        provs[typ] = j["provider"]["id"]
        chk("key masked " + typ,
            j["provider"]["key_masked"] == "••••9876"
            and "dummy-sim-key" not in body)
    mode = stat.S_IMODE(os.stat(BASE + "/providers.json").st_mode)
    chk("providers file mode 600", mode == 0o600, oct(mode))

    for typ in provs:
        code, body = http("/providers/fetch", {"id": provs[typ]})
        j = json.loads(body)
        chk("fetch models " + typ,
            code == 200 and j["models"] == ["mock-good", "mock-bad",
                                            "mock-tool"]
            and j["latency_ms"] >= 0, body[:200])
    for typ in provs:
        t0 = time.time()
        code, body = http("/providers/test-all", {"id": provs[typ]})
        elapsed = time.time() - t0
        j = json.loads(body)
        res = {r["model"]: r for r in j["results"]}
        chk("test-all " + typ + " ok/bad+latency",
            code == 200 and res["mock-good"]["ok"]
            and res["mock-tool"]["ok"] and not res["mock-bad"]["ok"]
            and "exploded" in res["mock-bad"]["error"]
            and all(r["latency_ms"] >= 400 for r in j["results"]),
            body[:300])
        chk("test-all parallel " + typ, elapsed < 1.25,
            "%.2fs for 3x0.45s" % elapsed)

    code, body = http("/models")
    j = json.loads(body)
    ids = [m["id"] for m in j["models"]]
    chk("picker has custom models",
        ("custom:%s/mock-good" % provs["openai"]) in ids
        and ("custom:%s/mock-good" % provs["anthropic"]) in ids
        and ("custom:%s/mock-good" % provs["responses"]) in ids,
        [i for i in ids if i.startswith("custom:")][:4])
    chk("picker jarvis+free kept",
        "gpt-6.1-sol" in ids
        and any(i.startswith("opencode/") for i in ids))

    def chat(typ, text):
        mid = "custom:%s/mock-good" % provs[typ]
        code, body = http("/model", {"model": mid})
        assert code == 200, body
        code, body = http("/send", {"text": text})
        events = [json.loads(l) for l in body.splitlines() if l.strip()]
        return events
    for typ in ("openai", "anthropic", "responses"):
        ev = chat(typ, "سڵاو")
        txt = "".join(e.get("text", "") for e in ev if e["t"] == "delta")
        chk("chat reply " + typ, KU in txt and ev[-1]["t"] == "done",
            txt[:80])
    for typ in ("openai", "anthropic", "responses"):
        ev = chat(typ, "TOOLTEST echo")
        txt = "".join(e.get("text", "") for e in ev if e["t"] == "delta")
        tres = "".join(e.get("text", "") for e in ev
                       if e["t"] == "tool_result")
        chk("chat bash tool " + typ,
            "cyber317-tool-ok" in tres and "ئەنجامی ئامرازەکە" in txt,
            tres[:80] + " | " + txt[:60])

    code, body = http("/providers", {"name": "Bad", "base_url": "notaurl",
                                     "api_key": "x", "type": "openai"})
    chk("reject bad base_url", code == 400, body[:120])
    code, body = http("/providers/" + provs["responses"] + "/fetch-models",
                      {})
    chk("REST fetch-models route", code == 200, body[:120])
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()

# persistence across restart + delete
srv = start_chat()
try:
    code, body = http("/providers")
    j = json.loads(body)
    names = [p["name"] for p in j["providers"]]
    chk("persistence after restart",
        names == ["Mock OpenAI", "Mock Anthropic", "Mock Responses"]
        and all(p["models"] for p in j["providers"])
        and "dummy-sim-key" not in body, names)
    tests = j["providers"][0]["tests"]
    chk("test results persisted",
        tests.get("mock-good", {}).get("ok") is True
        and tests.get("mock-bad", {}).get("ok") is False, tests)
    code, body = http("/providers/" + provs["responses"], method="DELETE")
    chk("delete provider", code == 200, body[:100])
    code, body = http("/providers")
    names = [p["name"] for p in json.loads(body)["providers"]]
    chk("deleted gone", "Mock Responses" not in names, names)
    code, body = http("/history")
    hist = json.loads(body)["history"]
    chk("history persisted", len(hist) >= 8, len(hist))
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()
print("RESULT", "ALL PASS" if not fails else "FAIL " + ",".join(fails))
sys.exit(1 if fails else 0)
