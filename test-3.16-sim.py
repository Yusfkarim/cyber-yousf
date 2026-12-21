import hashlib, json, os, shutil, signal, subprocess, sys, threading, time
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
PROJ="/data/muse-workspace/projects/opencode-linux-app"
ROOT=PROJ+"/work/claude313/phoneroot"; W=PROJ+"/work/claude313"; TOOLS=PROJ+"/work/claude39/tools"
KU="سڵاو یوسف! ئەمە وەڵامێکی کوردییە بە پیتە پەیوەستەکان؛ ڕیزبەندییەکەی دروستە."
fails=[]
def chk(n,c,x=""):
    print(("PASS " if c else "FAIL ")+n+" "+str(x),flush=True)
    if not c: fails.append(n)
def guest_cmd(args,extra=None):
    open("/tmp/shmfile316","a").close()
    cmd=[TOOLS+"/proot","-q",TOOLS+"/qemu-aarch64-static","-0","-r",ROOT,
         "-b","/dev","-b","/dev/pts","-b","/proc","-b","/sys",
         "-b","/tmp/shmfile316:/dev/shm","-w","/root/work","/usr/bin/env","-i",
         "HOME=/root","USER=root","LOGNAME=root","SHELL=/bin/sh",
         "TERM=xterm-256color","LANG=C.UTF-8","TMPDIR=/tmp",
         "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"]
    if extra: cmd+=extra
    return cmd+args
def genv(): return {"HOME":"/root","PATH":"/usr/bin:/bin",
    "LD_LIBRARY_PATH":TOOLS+"/proot-libs","PROOT_TMP_DIR":W+"/proot-tmp"}
def http(url,data=None,headers=None,timeout=30):
    try:
        req=urllib.request.Request(url,data=data,headers=headers or {})
        with urllib.request.urlopen(req,timeout=timeout) as r:
            return r.status,r.read().decode("utf-8","replace")
    except urllib.error.HTTPError as e:
        return e.code,e.read().decode("utf-8","replace")
    except Exception as e: return None,str(e)

class Mock(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        body=json.dumps({"object":"list","data":[{"id":"gpt-6.1-sol","object":"model"}]}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        n=int(self.headers.get("Content-Length",0)); self.rfile.read(n)
        ev=[{"type":"response.created","response":{"id":"r1","object":"response","model":"gpt-6.1-sol","status":"in_progress","output":[]}},
         {"type":"response.output_item.added","output_index":0,"item":{"id":"m1","type":"message","role":"assistant","status":"in_progress","content":[]}},
         {"type":"response.content_part.added","item_id":"m1","output_index":0,"content_index":0,"part":{"type":"output_text","text":"","annotations":[]}},
         {"type":"response.output_text.delta","item_id":"m1","output_index":0,"content_index":0,"delta":KU},
         {"type":"response.output_text.done","item_id":"m1","output_index":0,"content_index":0,"text":KU},
         {"type":"response.content_part.done","item_id":"m1","output_index":0,"content_index":0,"part":{"type":"output_text","text":KU,"annotations":[]}},
         {"type":"response.output_item.done","output_index":0,"item":{"id":"m1","type":"message","role":"assistant","status":"completed","content":[{"type":"output_text","text":KU,"annotations":[]}]}},
         {"type":"response.completed","response":{"id":"r1","object":"response","model":"gpt-6.1-sol","status":"completed","output":[{"id":"m1","type":"message","role":"assistant","status":"completed","content":[{"type":"output_text","text":KU,"annotations":[]}]}],"usage":{"input_tokens":10,"output_tokens":20,"total_tokens":30}}}]
        body="".join("data: "+json.dumps(e,ensure_ascii=False)+"\n\n" for e in ev).encode()
        self.send_response(200);self.send_header("Content-Type","text/event-stream")
        self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
mock=HTTPServer(("127.0.0.1",18199),Mock)
threading.Thread(target=mock.serve_forever,daemon=True).start()

pid="custom_"+hashlib.md5(b"cyber-yusf-jarvis-v1").hexdigest()
providers=[{"provider_id":pid,"display_name":"Jarvis","base_url":"http://127.0.0.1:18199/v1",
 "api_keys":["dummy-sim-key-one"],"api_format":"openai_responses",
 "reasoning_format":"provider_default","model_ids":["gpt-6.1-sol"]}]
def q(v): return '"'+v.replace("\\","\\\\").replace('"','\\"')+'"'
os.makedirs(ROOT+"/root/.fcc",exist_ok=True)
tok=""
try:
    for l in open(ROOT+"/root/.fcc/.env"):
        if l.startswith("ANTHROPIC_AUTH_TOKEN="): tok=l.strip()
except Exception: pass
with open(ROOT+"/root/.fcc/.env","w") as fh:
    if tok: fh.write(tok+"\n")
    fh.write("FCC_CONFIG_SCHEMA="+q("2")+"\n")
    fh.write("FCC_CUSTOM_PROVIDERS="+q(json.dumps(providers))+"\n")
    fh.write("MODEL="+q(pid+"/gpt-6.1-sol")+"\n")
os.chmod(ROOT+"/root/.fcc/.env",0o600)
with open(ROOT+"/root/.claude.json","w") as fh:
    json.dump({"hasCompletedOnboarding":True,"theme":"dark",
      "projects":{"/root/work":{"hasTrustDialogAccepted":True,
      "hasCompletedProjectOnboarding":True}}},fh)
os.makedirs(ROOT+"/root/work",exist_ok=True)
shutil.copy(PROJ+"/app/assets/claude-chat.py",ROOT+"/usr/local/bin/claude-chat")
os.chmod(ROOT+"/usr/local/bin/claude-chat",0o755)
for f in [ROOT+"/root/.claude-chat-state.json",ROOT+"/root/.claude-chat-oc-models.json"]:
    if os.path.exists(f): os.remove(f)

procs=[]
def start(args,extra,logname):
    logf=open(W+"/"+logname,"w")
    p=subprocess.Popen(guest_cmd(args,extra),env=genv(),stdout=logf,
        stderr=subprocess.STDOUT,start_new_session=True)
    procs.append(p); return p
fcc=start(["/bin/sh","-c","exec fcc-server"],["PORT=18188"],"fcc-316.log")
code=None;t0=time.time()
while time.time()-t0<300:
    if fcc.poll() is not None: break
    code,_=http("http://127.0.0.1:18188/v1/models",timeout=3)
    if code==200: break
    time.sleep(2)
chk("FCC up",code==200,code)
# Claude-only simulation: nothing on OPENCODE_PORT 14097; bridge must auto-start it
chat=start(["/bin/sh","-c","exec python3 /usr/local/bin/claude-chat"],
           ["CYBER_CHAT_PORT=14102","FCC_PORT=18188","OPENCODE_PORT=14097"],"chat-316.log")
code=None;t0=time.time()
while time.time()-t0<120:
    if chat.poll() is not None: break
    code,body=http("http://127.0.0.1:14102/health",timeout=3)
    if code==200: break
    time.sleep(2)
chk("chat server up",code==200,body if code else chat.poll())
code,html=http("http://127.0.0.1:14102/")
chk("UI terminal logo+header","Claude Code" in html and "▐▛███▜▌" in html)
chk("UI auto mode line","auto mode on" in html)
chk("UI prompt gt", 'id="gt"' in html and "&gt;" in html)
chk("UI big font 20px","font-size:20px" in html)
chk("UI dir auto + naskh",'dir="auto"' in html and "Noto Naskh Arabic" in html)
chk("UI no letter-spacing break","letter-spacing:0" in html)
chk("UI no chat bubbles","border-radius:22px" not in html and "userline" in html)
chk("UI ctl faint+small","opacity:.5" in html and "width:34px" in html)

mj=None;t0=time.time()
while time.time()-t0<300:
    code,mb=http("http://127.0.0.1:14102/models",timeout=60)
    mj=json.loads(mb)
    print("MODELS try source",mj.get("source"),"stale",mj.get("stale"),
          "oc",mj.get("opencode"),flush=True)
    if not mj.get("stale"): break
    time.sleep(5)
ids=[m["id"] for m in mj["models"]]
print("MODELS",mj["current"],ids,flush=True)
chk("picker jarvis 3",all(x in ids for x in ["gpt-6.1-sol","gpt-6-astra","gpt-6.3-astra"]))
oc=[m for m in mj["models"] if m["id"].startswith("opencode/")]
chk("picker opencode free UNLOCKED",bool(oc) and all(m["available"] for m in oc),oc[:2])
chk("models fresh from local opencode",mj.get("source")=="local-opencode" and not mj.get("stale"),mj.get("source"))
chk("bridge auto-started opencode (claude-only)",bool(mj.get("opencode")))
code,_=http("http://127.0.0.1:14102/model",data=json.dumps({"model":"opencode/big-pickle"}).encode(),headers={"Content-Type":"application/json"})
chk("select free model ok",code==200,code)
def send(text,timeout=600):
    data=json.dumps({"text":text},ensure_ascii=False).encode()
    req=urllib.request.Request("http://127.0.0.1:14102/send",data=data,
        headers={"Content-Type":"application/json"})
    evs=[]
    with urllib.request.urlopen(req,timeout=timeout) as r:
        for line in r:
            line=line.decode("utf-8","replace").strip()
            if line: evs.append(json.loads(line))
    return evs
evs=send("سڵاو، بە یەک ڕستەی کوردی وەڵام بدەرەوە.")
print("OC EVENTS",json.dumps(evs,ensure_ascii=False)[:1200],flush=True)
deltas="".join(e.get("text","") for e in evs if e.get("t")=="delta")
chk("free model Kurdish reply streamed",len(deltas)>3 and "بە یەک ڕستەی کوردی وەڵام بدەرەوە" not in deltas,deltas[:160])
chk("free model done",any(e.get("t")=="done" for e in evs))
# Jarvis path still works via FCC
code,_=http("http://127.0.0.1:14102/model",data=json.dumps({"model":"gpt-6.1-sol"}).encode(),headers={"Content-Type":"application/json"})
chk("select jarvis ok",code==200,code)
evs2=send("سڵاو، بە کوردی وەڵام بدەرەوە")
d2="".join(e.get("text","") for e in evs2 if e.get("t")=="delta")
chk("jarvis reply still works",KU in d2,d2[:120])
code,hist=http("http://127.0.0.1:14102/history")
h=json.loads(hist)
chk("history persisted 4",len(h.get("history",[]))==4,len(h.get("history",[])))
open(W+"/chat316.html","w",encoding="utf-8").write(html)
open(W+"/chat316-history.json","w",encoding="utf-8").write(hist)
for p in procs:
    try: os.killpg(os.getpgid(p.pid),signal.SIGTERM)
    except Exception: pass
time.sleep(3)
for p in procs:
    try: os.killpg(os.getpgid(p.pid),signal.SIGKILL)
    except Exception: pass
print("RESULT","ALL PASS" if not fails else "FAILURES %s"%fails,flush=True)
sys.exit(1 if fails else 0)
