import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
class M(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        body = json.dumps({"object": "list",
                           "data": [{"id": "gpt-6.1-sol"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
threading.Thread(target=HTTPServer(("127.0.0.1", 18228), M).serve_forever,
                 daemon=True).start()
os.makedirs("/tmp/cyber317shot/work", exist_ok=True)
prov = [{"id": "dummy-1234abcd", "name": "My Provider",
         "base_url": "https://api.example.com/v1",
         "api_key": "dummy-not-real-9876", "type": "openai",
         "models": ["model-alpha", "model-beta", "model-gamma"],
         "tests": {
             "model-alpha": {"ok": True, "latency_ms": 342, "error": "",
                             "ts": 1},
             "model-beta": {"ok": True, "latency_ms": 518, "error": "",
                            "ts": 1},
             "model-gamma": {"ok": False, "latency_ms": 901,
                             "error": "HTTP 500: model unavailable",
                             "ts": 1}},
         "created": 1}]
with open("/tmp/cyber317shot/providers.json", "w") as f:
    json.dump(prov, f)
os.chmod("/tmp/cyber317shot/providers.json", 0o600)
state = {"session_id": None, "oc_session_id": None,
         "model": "custom:dummy-1234abcd/model-alpha",
         "history": [
             {"role": "user", "text": "سڵاو، فۆنتە نوێیەکە چۆنە؟"},
             {"role": "assistant",
              "text": "سڵاو یوسف! ئەمە فۆنتی Noto Naskh Arabicـە بە پیتی "
                      "پەیوەستەکان و ڕیزبەندییەکی ڕوون؛ ڕ، ڵ، ە، ێ، ۆ، ڤ "
                      "هەموویان بە جوانی دەردەکەون."}]}
with open("/tmp/cyber317shot/state.json", "w") as f:
    json.dump(state, f, ensure_ascii=False)
env = dict(os.environ, CYBER_CHAT_PORT="14127", FCC_PORT="18228",
           OPENCODE_PORT="14097", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE="/tmp/cyber317shot/state.json",
           CYBER_OC_CACHE="/tmp/cyber317shot/cache.json",
           CYBER_PROVIDERS_FILE="/tmp/cyber317shot/providers.json",
           CYBER_CHAT_WORK="/tmp/cyber317shot/work")
srv = subprocess.Popen([sys.executable,
    "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],
    env=env)
time.sleep(2)
chrome = ("/.cache/ms-playwright/chromium_headless_shell-1260/"
          "chrome-headless-shell-linux64/chrome-headless-shell")
for name, url in (("chat317-shot.png", "http://127.0.0.1:14127/?providers=1"),
                  ("chat317-main.png", "http://127.0.0.1:14127/")):
    subprocess.run([chrome, "--no-sandbox", "--disable-gpu",
                    "--hide-scrollbars", "--window-size=412,915",
                    "--force-device-scale-factor=2",
                    "--virtual-time-budget=9000",
                    "--screenshot=/data/muse-workspace/projects/"
                    "opencode-linux-app/work/" + name, url], timeout=120)
    print(name, "ok")
srv.terminate()
print("SHOT OK")
