import json,os,subprocess,time,urllib.request
from http.server import BaseHTTPRequestHandler,HTTPServer
import threading
class H(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def do_GET(self):
  assert self.headers.get('Authorization')=='Bearer dummy'
  b=json.dumps({'data':[{'id':'gpt-6.1-sol'},{'id':'new-model-x'},{'id':'gpt-6-astra'}]}).encode()
  self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
srv=HTTPServer(('127.0.0.1',18099),H);threading.Thread(target=srv.serve_forever,daemon=True).start()
env=dict(os.environ,JARVIS_UPSTREAM='http://127.0.0.1:18099/v1',JARVIS_API_KEY='dummy',JARVIS_ADAPTER_PORT='14098')
# upstream path /v1/models -> handler any GET ok
p=subprocess.Popen(['python3','app/assets/jarvis-adapter.py'],env=env,stderr=subprocess.PIPE,text=True)
time.sleep(1)
try:
 for url in ['http://127.0.0.1:14098/v1/models','http://127.0.0.1:14098/v1/models?refresh=1','http://127.0.0.1:14098/health']:
  with urllib.request.urlopen(url,timeout=5) as r: print(url,r.status,r.read().decode())
finally:
 p.terminate();print(p.stderr.read()[-500:])
