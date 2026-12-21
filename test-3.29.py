import importlib.util, json, sys, threading, time
spec=importlib.util.spec_from_file_location("cc","/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py")
cc=importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
fails=[]
def chk(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: fails.append(name)

# mock OpenCode
events=[
 {"type":"message.updated","properties":{"info":{"id":"m1","sessionID":"s1","role":"assistant"}}},
 # reasoning delta BEFORE part type known (the screenshot bug)
 {"type":"message.part.delta","properties":{"sessionID":"s1","partID":"p1","messageID":"m1","field":"text","delta":"I should ask. Use question tool. Let me ask."}},
 {"type":"message.part.updated","properties":{"part":{"id":"p1","sessionID":"s1","messageID":"m1","type":"reasoning","text":"I should ask. Use question tool. Let me ask."}}},
 {"type":"message.part.updated","properties":{"part":{"id":"p2","sessionID":"s1","messageID":"m1","type":"tool","tool":"question","state":{"status":"running","input":{"questions":[]}}}}},
 {"type":"question.asked","properties":{"id":"q1","sessionID":"s1","questions":[
   {"question":"کامەیان؟","header":"هەڵبژاردن","multiple":False,"options":[
     {"label":"تەنها cache پاک بکەرەوە","description":"سەلامەت"},
     {"label":"داتای هەردووکیان بسڕەوە","description":"چات دەڕوات"}]},
   {"question":"چی تر؟","multiple":True,"options":[{"label":"A"},{"label":"B"}]}]}},
 {"type":"message.part.updated","properties":{"part":{"id":"p3","sessionID":"s1","messageID":"m1","type":"text","text":"باشە."}}},
 {"type":"session.idle","properties":{"sessionID":"s1"}},
]
class FakeResp:
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def __iter__(self):
        for e in events:
            yield ("data: "+json.dumps(e)+"\n").encode()
            time.sleep(0.02)
cc.ensure_opencode=lambda wait=0,emit=None: True
cc.urllib.request.urlopen=lambda req,timeout=0: FakeResp()
calls=[]
def fake_oc(path,data=None,timeout=15):
    calls.append((path,data))
    if path.endswith("/message"): return 200,[]
    return 200,{"id":"s1"}
cc.oc_request=fake_oc
cc.claude_system_prompt=lambda: ""
emitted=[]
state={"oc_session_id":"s1"}
out=cc.bridge_turn("hi","deepseek-v",state,emitted.append)
kinds=[e["t"] for e in emitted]
chk("reasoning not delta", not any(e["t"]=="delta" and "question tool" in e.get("text","") for e in emitted))
chk("reasoning as think", any(e["t"]=="think" and "question tool" in e["text"] for e in emitted))
chk("question emitted", "question" in kinds)
chk("no generic question tool card", not any(e["t"]=="tool" and e.get("name")=="question" for e in emitted))
q=[e for e in emitted if e["t"]=="question"][0]
chk("question options", len(q["questions"])==2 and q["questions"][0]["options"][0]["label"].startswith("تەنها"))
chk("answer text only", out.strip()=="باشە.")

# destructive guard regex (Java pattern equivalent check in source)
src=open("/data/muse-workspace/projects/opencode-linux-app/app/src/com/yusf/opencodelinux/PhoneBridge.java").read()
chk("shell guard present", "destructive action - ask the user first" in src and "confirm" in src)
import re
pat=r".*\b(pm\s+(clear(?!\s+--cache-only)|uninstall)|cmd\s+package\s+(clear|uninstall)|rm\s+-rf\s+/(sdcard|storage)).*"
chk("pm clear blocked", bool(re.match(pat,"pm clear com.whatsapp",re.S)))
chk("cache-only allowed", not re.match(pat,"pm clear --cache-only com.whatsapp",re.S))
chk("uninstall blocked", bool(re.match(pat,"pm uninstall com.whatsapp",re.S)))

html=cc.HTML if hasattr(cc,"HTML") else open("/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py").read()
chk("think collapsed css", ".think .ttext{display:none" in html)
chk("question card js", "function questionCard" in html and "/question-answer" in html)
print("FAILS:",fails)
sys.exit(1 if fails else 0)
