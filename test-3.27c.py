import importlib.util, json, os, sys, tempfile
tmp=tempfile.mkdtemp()
os.environ.update(CYBER_CHAT_STATE=tmp+"/s.json",CYBER_HANDOFF_DIR=tmp+"/ho",
 CYBER_AUTO_CONTINUE_FILE=tmp+"/ac",CYBER_PROVIDERS_FILE=tmp+"/p.json")
spec=importlib.util.spec_from_file_location("cc","/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py")
cc=importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
cc.oc_request=lambda path,data=None,timeout=30:(200,{"id":"oc-"+str(abs(hash(path+str(data)))%99999)})
hist=[{"id":"m1","role":"user","text":"goal with api_key=supersecretvalue1234567890 and Bearer abcdefghijklmnopqrstuvwxyz0123456789"}]
for i in range(200): hist.append({"id":str(i),"role":"assistant","text":"x"*500+" step %d"%i})
cc.save_store({"version":2,"active_id":"s0","model":"opencode/free-x","oc_pins":[],"sessions":[
 {"id":"s0","title":"huge","pinned":False,"created":1,"updated":1,"session_id":None,
  "oc_session_id":"oc0","history":hist,"seed_claude":None,"seed_oc":None}]})
fails=[]
cur=cc.load_state()
for n in range(3):
    ns=cc.rollover_events(cur,"pending %d"%n,"context length exceeded","opencode",lambda e:None)
    if not ns: fails.append("chain%d"%n); break
    cur=ns
    arch=open(ns["handoff_path"],encoding="utf-8").read()
    if "supersecretvalue" in arch: fails.append("secret leak")
    if cc.validate_handoff(ns["handoff_summary"]): fails.append("validation %s"%cc.validate_handoff(ns["handoff_summary"]))
    print("rollover",n,"seed tokens est",ns["handoff_tokens_est"],"archive bytes",len(arch))
pub=cc.sessions_public(cc.load_store())
print("sessions",len(pub["sessions"]),"chain badges",sum(1 for r in pub["sessions"] if r.get("continued_from")))
if len(pub["sessions"])!=4: fails.append("session count")
print("FAILS:",fails); sys.exit(1 if fails else 0)
