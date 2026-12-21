import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
BASE = "/tmp/cyber320shot"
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
        ntool = sum(1 for m in msgs if isinstance(m, dict)
                    and m.get("role") == "tool")
        has_tool = ntool >= 2
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        def ev(obj):
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.flush()
        if ntool == 1:
            wargs = json.dumps({"path": "hello.txt",
                "content": "سڵاو لە Cyber Yousf 3.20\n"})
            ev({"choices": [{"delta": {"reasoning_content":
                "ئێستا فایلەکە دەنووسم…"}}]})
            time.sleep(0.4)
            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,
                "id": "call_write", "function": {"name": "write_file",
                "arguments": wargs[:25]}}]}}]})
            time.sleep(0.5)
            ev({"choices": [{"delta": {"tool_calls": [{"index": 0,
                "function": {"arguments": wargs[25:]}}]}}]})
        elif has_tool:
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
    ("127.0.0.1", 18258), Mock).serve_forever, daemon=True).start()

prov = [{"id": "dummy-320", "name": "My Provider",
         "base_url": "http://127.0.0.1:18258/v1",
         "api_key": "dummy-not-real-319", "type": "openai",
         "models": ["model-alpha"], "tests": {}, "created": 1}]
with open(BASE + "/providers.json", "w") as f:
    json.dump(prov, f)
os.chmod(BASE + "/providers.json", 0o600)
state = {"session_id": None, "oc_session_id": None,
         "model": "custom:dummy-320/model-alpha",
         "history": [
             {"id": "mshot1", "role": "user",
              "text": "سڵاو، ئەمڕۆ چی دەکەین؟", "model": "custom:dummy-320/model-alpha"},
             {"id": "mshot2", "role": "assistant",
              "text": "سڵاو یوسف! ئامادەم — هەر کارێک بڵێ.",
              "model": "custom:dummy-320/model-alpha"}]}
with open(BASE + "/state.json", "w") as f:
    json.dump(state, f, ensure_ascii=False)
env = dict(os.environ, CYBER_CHAT_PORT="14158", FCC_PORT="18258",
           OPENCODE_PORT="14108", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work")
srv = subprocess.Popen([sys.executable,
    "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],
    env=env)
time.sleep(2)
r = subprocess.run(["node", "/tmp/shot320.js"], timeout=120,
                   capture_output=True, text=True)
print(r.stdout[-2000:])
print(r.stderr[-2000:])
srv.terminate()
print("SHOT DONE rc", r.returncode)
