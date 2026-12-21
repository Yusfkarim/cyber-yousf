import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
BASE = "/tmp/cyber318shot"
os.makedirs(BASE + "/work", exist_ok=True)

class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"object": "list",
                           "data": [{"id": "gpt-6.1-sol"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        msgs = body.get("messages") or []
        has_tool = any(m.get("role") == "tool" for m in msgs
                       if isinstance(m, dict))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        def ev(obj):
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.flush()
        if has_tool:
            ev({"choices": [{"delta": {"content":
                "تەواو بوو ✓ هەردوو هێڵەکە بە زیندوویی دەرکەوتن."}}]})
        else:
            args = json.dumps({"command":
                "echo هێڵی-یەکەم; sleep 4; echo هێڵی-دووەم"})
            ev({"choices": [{"delta": {"reasoning_content":
                "بیر دەکەمەوە… سەرەتا bash بەکاردەهێنم بۆ پشکنینی فایلەکان، "
                "پاشان ئەنجامەکە دەڵێم."}}]})
            time.sleep(0.4)
            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,
                "id": "call_shot", "function": {"name": "bash",
                "arguments": args[:30]}}]}}]})
            time.sleep(0.4)
            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,
                "function": {"arguments": args[30:]}}]}}]})
        self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()

threading.Thread(target=ThreadingHTTPServer(
    ("127.0.0.1", 18248), Mock).serve_forever, daemon=True).start()

prov = [{"id": "dummy-318", "name": "My Provider",
         "base_url": "http://127.0.0.1:18248/v1",
         "api_key": "dummy-not-real-318", "type": "openai",
         "models": ["model-alpha"], "tests": {}, "created": 1}]
with open(BASE + "/providers.json", "w") as f:
    json.dump(prov, f)
os.chmod(BASE + "/providers.json", 0o600)
state = {"session_id": None, "oc_session_id": None,
         "model": "custom:dummy-318/model-alpha",
         "history": [
             {"id": "mshot1", "role": "user",
              "text": "سڵاو، ئەمڕۆ چی دەکەین؟", "model": "custom:dummy-318/model-alpha"},
             {"id": "mshot2", "role": "assistant",
              "text": "سڵاو یوسف! ئامادەم — هەر کارێک بڵێ.",
              "model": "custom:dummy-318/model-alpha"}]}
with open(BASE + "/state.json", "w") as f:
    json.dump(state, f, ensure_ascii=False)
env = dict(os.environ, CYBER_CHAT_PORT="14148", FCC_PORT="18248",
           OPENCODE_PORT="14098", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work")
srv = subprocess.Popen([sys.executable,
    "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],
    env=env)
time.sleep(2)
r = subprocess.run(["node", "/tmp/shot318.js"], timeout=120,
                   capture_output=True, text=True)
print(r.stdout[-2000:])
print(r.stderr[-2000:])
srv.terminate()
print("SHOT DONE rc", r.returncode)
