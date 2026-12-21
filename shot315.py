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
state={"session_id":"sim","model":"gpt-6.1-sol","history":[
 {"role":"user","text":"سڵاو، بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکەم بکە"},
 {"role":"assistant","text":"سڵاو یوسف! ئەمە وەڵامێکی کوردییە بە پیتە پەیوەستەکان؛ ڕیزبەندییەکەی دروستە و بە جوانی و ڕوونی دەخوێنرێتەوە. دەتوانم لەسەر مۆبایلەکەت کار بکەم: وایفای، بەرنامەکان، فایلەکان و ڕێکخستنەکان."},
 {"role":"user","text":"زۆر باشە، بەردەوام بە"},
 {"role":"assistant","text":"بەڵێ، ئامادەم. چی بکەم بۆت؟"}]}
open("/tmp/chat315-state.json","w",encoding="utf-8").write(json.dumps(state,ensure_ascii=False))
env=dict(os.environ,CYBER_CHAT_PORT="14101",FCC_PORT="18188",
         CYBER_CHAT_STATE="/tmp/chat315-state.json")
srv=subprocess.Popen([sys.executable,
  "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],env=env)
time.sleep(2)
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--no-sandbox"])
    pg=b.new_page(viewport={"width":412,"height":915},device_scale_factor=2)
    pg.goto("http://127.0.0.1:14101/",wait_until="networkidle",timeout=60000)
    pg.wait_for_timeout(2500)
    pg.screenshot(path="/data/muse-workspace/projects/opencode-linux-app/work/chat315-shot.png")
    print("title",pg.title())
    print(pg.evaluate("document.getElementById('chat').innerText")[:300])
    b.close()
srv.terminate()
print("SHOT OK")
