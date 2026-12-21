import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
class M(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        body=json.dumps({"object":"list","data":[{"id":"gpt-6.1-sol"}]}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)));self.end_headers()
        self.wfile.write(body)
threading.Thread(target=HTTPServer(("127.0.0.1",18188),M).serve_forever,daemon=True).start()
env=dict(os.environ,CYBER_CHAT_PORT="14103",FCC_PORT="18188",OPENCODE_PORT="14097",
         CYBER_CHAT_STATE="/tmp/chat316-state.json",CYBER_OC_CACHE="/tmp/chat316-cache.json")
srv=subprocess.Popen([sys.executable,
  "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],env=env)
time.sleep(2)
subprocess.run(["/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell",
 "--no-sandbox","--disable-gpu","--hide-scrollbars","--window-size=412,915",
 "--force-device-scale-factor=2","--virtual-time-budget=9000",
 "--screenshot=/data/muse-workspace/projects/opencode-linux-app/work/chat316-shot.png",
 "http://127.0.0.1:14103/"],timeout=120)
srv.terminate()
print("SHOT OK")
