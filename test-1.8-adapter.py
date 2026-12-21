import subprocess, os, time, json, urllib.request, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Mock(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        n=int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
        time.sleep(20)  # Jarvis thinking, no headers yet
        body=(b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"OK"}\n\n'
              b'event: response.completed\ndata: {"type":"response.completed","response":{"usage":{"input_tokens":1,"output_tokens":1,"total_tokens":2}}}\n\n')
        self.send_response(200); self.send_header("Content-Type","text/event-stream")
        self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
srv=ThreadingHTTPServer(("127.0.0.1",18099),Mock); threading.Thread(target=srv.serve_forever,daemon=True).start()
env=dict(os.environ, JARVIS_UPSTREAM="http://127.0.0.1:18099/v1", JARVIS_API_KEY="testkey", JARVIS_ADAPTER_PORT="14098",
         http_proxy="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9")
p=subprocess.Popen(["python3","app/assets/jarvis-adapter.py"],env=env,stderr=subprocess.PIPE,text=True)
time.sleep(1)
try:
    t0=time.time(); req=urllib.request.Request("http://127.0.0.1:14098/v1/chat/completions",
        data=json.dumps({"model":"gpt-6.1-sol","stream":True,"messages":[{"role":"user","content":"hi"}]}).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer x"})
    first=None; keep=0; text=""
    with urllib.request.urlopen(req,timeout=60) as r:
        for line in r:
            if first is None: first=time.time()-t0
            s=line.decode()
            if "keepalive" in s: keep+=1
            text+=s
    print(f"MOCK first_byte={first:.1f}s total={time.time()-t0:.1f}s keepalives={keep} ok={'OK' in text} done={'[DONE]' in text}")
    assert first<3 and keep>=2 and "OK" in text
    print("MOCK PASS")
finally:
    p.terminate()
