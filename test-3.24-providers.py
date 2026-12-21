#!/usr/bin/env python3
"""3.24 provider tests: mock OpenAI/Anthropic/Responses + NVIDIA public models."""
import importlib.util, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ["CYBER_PROVIDERS_FILE"] = "/tmp/cyber324-providers.json"
spec = importlib.util.spec_from_file_location(
    "cc", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "t/app/assets/claude-chat.py")
    if os.path.exists("t/app/assets/claude-chat.py")
    else "app/assets/claude-chat.py")
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)

SEEN = []
class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        SEEN.append(("GET", self.path, self.headers.get("Authorization"),
                     self.headers.get("x-api-key")))
        if self.path.endswith("/v1/models"):
            self._j(200, {"data": [{"id": "good-model"}, {"id": "bad-model"},
                                   {"id": "empty-model"}]})
        else:
            self._j(404, {"detail": "not found"})
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        SEEN.append(("POST", self.path, self.headers.get("Authorization"),
                     self.headers.get("x-api-key"), body.get("model")))
        auth = self.headers.get("Authorization") or ""
        if "badkey" in auth or "badkey" in (self.headers.get("x-api-key") or ""):
            return self._j(401, {"status": 401, "title": "Unauthorized",
                "detail": "Invalid unsecured/JWS/JWE header: Invalid JSON object"})
        m = body.get("model")
        if m == "bad-model":
            return self._j(404, {"detail": "model not found"})
        if self.path.endswith("/messages"):
            return self._j(200, {"content": [{"type": "text", "text": "pong"}]})
        if self.path.endswith("/responses"):
            return self._j(200, {"output_text": "pong"})
        if m == "empty-model":
            return self._j(200, {"choices": [{"message": {"content": ""},
                                              "finish_reason": "stop"}]})
        return self._j(200, {"choices": [{"message": {"content": "pong"},
                                          "finish_reason": "stop"}]})

srv = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % srv.server_address[1]
fails = []
def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: fails.append(name)

# key cleaning
chk("clean quotes", cc.prov_clean_key('"nvapi-abc"') == "nvapi-abc")
chk("clean Bearer", cc.prov_clean_key("Bearer nvapi-abc") == "nvapi-abc")
chk("clean newline+label", cc.prov_clean_key("nvapi-abc\nxyz") == "nvapi-abc")
chk("clean base endpoint",
    cc.prov_clean_base("https://x.com/v1/chat/completions")
    == "https://x.com/v1")
chk("candidates v1 first",
    cc.prov_candidates({"base_url": "https://integrate.api.nvidia.com",
                        "type": "openai"}, "/chat/completions")[0]
    == "https://integrate.api.nvidia.com/v1/chat/completions")

# openai provider, root base (no /v1), dirty key
p = {"id": "t1", "name": "mock", "base_url": BASE, "type": "openai",
     "api_key": ' "Bearer testkey123" ', "models": [], "tests": {}}
ids, ms = cc.provider_fetch_models(p)
chk("fetch models via /v1", ids == ["good-model", "bad-model", "empty-model"], str(ids))
chk("auth header clean", SEEN[-1][2] == "Bearer testkey123", str(SEEN[-1]))
p["models"] = ids
res = {r["model"]: r for r in cc.provider_test_all(p)}
chk("test good tick", res["good-model"]["ok"] is True, str(res["good-model"]))
chk("test bad cross", res["bad-model"]["ok"] is False
    and "404" in res["bad-model"]["error"], str(res["bad-model"]))
chk("test empty cross (no fake tick)", res["empty-model"]["ok"] is False,
    str(res["empty-model"]))

# bad key -> clean Kurdish 401, no raw JSON
p2 = dict(p, api_key="badkey", models=["good-model"])
r = cc.provider_test_one(p2, "good-model")
chk("401 clean error", (not r["ok"]) and "کلیلەکە هەڵەیە" in r["error"]
    and "{" not in r["error"], r["error"])

# anthropic + responses header shapes
pa = {"id": "t2", "name": "a", "base_url": BASE, "type": "anthropic",
      "api_key": "akey123", "models": ["good-model"], "tests": {}}
chk("anthropic test", cc.provider_test_one(pa, "good-model")["ok"])
chk("anthropic x-api-key", SEEN[-1][3] == "akey123", str(SEEN[-1]))
pr = {"id": "t3", "name": "r", "base_url": BASE + "/v1", "type": "responses",
      "api_key": "rkey123", "models": ["good-model"], "tests": {}}
chk("responses test", cc.provider_test_one(pr, "good-model")["ok"])
chk("responses bearer", SEEN[-1][2] == "Bearer rkey123", str(SEEN[-1]))

# chat turn end-to-end (openai, streaming endpoint returns JSON -> fallback?)
events = []
try:
    out = cc.custom_turn("سلام", p, "good-model", {"history": []},
                         events.append)
    chk("chat reply", "pong" in out, out[:80])
except Exception as e:
    chk("chat reply", False, str(e))

# NVIDIA public models (real, no key) + bad-key chat clean error
pnv = {"id": "nv", "name": "nvedia",
       "base_url": "https://integrate.api.nvidia.com", "type": "openai",
       "api_key": "nvapi-invalidtestkey123", "models": [], "tests": {}}
try:
    ids, ms = cc.provider_fetch_models(pnv)
    chk("nvidia models pull (public list)",
        "minimaxai/minimax-m3.1-flash" in ids, "%d models" % len(ids))
    r = cc.provider_test_one(pnv, "minimaxai/minimax-m3.1-flash")
    chk("nvidia bad key real cross", (not r["ok"])
        and "کلیلەکە هەڵەیە" in r["error"], r["error"][:160])
except Exception as e:
    print("SKIP nvidia (network):", e)

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
