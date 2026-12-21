import json, os, subprocess, sys, time
BASE="/tmp/cyber327shot"; os.makedirs(BASE+"/work",exist_ok=True)
os.makedirs("work/shots327",exist_ok=True)
now=int(time.time())
hist=[{"id":"m1","role":"user","text":"کارەکە بەردەوام بکە","model":"opencode/free-x"},
{"id":"m2","role":"assistant","text":"لیمیتی OpenCode دەرکەوت — جلسەیەکی نوێ دروست کرا و هەموو شتێک گوازرایەوە. ئامادەم","model":"opencode/free-x"}]
state={"version":2,"active_id":"s2","model":"opencode/free-x","oc_pins":[],
"sessions":[
 {"id":"s1","title":"کارە گەورەکە","pinned":True,"created":now-7200,"updated":now-3600,"session_id":None,"oc_session_id":"oc-old","history":hist,"seed_claude":None,"seed_oc":None},
 {"id":"s2","title":"کارە گەورەکە ↪","pinned":True,"created":now-600,"updated":now-60,"session_id":None,"oc_session_id":"oc-new","history":hist,"seed_claude":"seed","seed_oc":"seed","continued_from":"s1","continued_from_title":"کارە گەورەکە"}]}
open(BASE+"/state.json","w",encoding="utf-8").write(json.dumps(state,ensure_ascii=False))
env=dict(os.environ,CYBER_CHAT_PORT="14167",FCC_PORT="18267",OPENCODE_PORT="14117",
 CYBER_OPENCODE_BIN="/bin/false",CYBER_CHAT_STATE=BASE+"/state.json",
 CYBER_OC_CACHE=BASE+"/cache.json",CYBER_PROVIDERS_FILE=BASE+"/prov.json",
 CYBER_CHAT_WORK=BASE+"/work")
srv=subprocess.Popen([sys.executable,"app/assets/claude-chat.py"],env=env)
time.sleep(2)
CHROME="/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell"
for name,url in [("01-notice-ready-412.png","http://127.0.0.1:14167/?lang=ku")]:
    r=subprocess.run([CHROME,"--no-sandbox","--disable-gpu","--hide-scrollbars",
      "--window-size=412,915","--virtual-time-budget=6000",
      "--screenshot=work/shots327/"+name,url],capture_output=True,text=True,timeout=60)
    print(name,r.returncode,r.stderr[-300:])
srv.terminate(); print("SHOT327 DONE")
