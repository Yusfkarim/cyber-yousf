#!/usr/bin/env python3
"""3.27 auto-continue tests: mock limits on OC/custom/claude paths.
Owner behaviour: STOP, name limit, new seeded session, ready, NO
message sent to model, pending text restored to input."""
import importlib.util, json, os, sys, tempfile, threading, time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

tmp = tempfile.mkdtemp(prefix="cy327-")
os.environ["CYBER_CHAT_STATE"] = tmp + "/state.json"
os.environ["CYBER_HANDOFF_DIR"] = tmp + "/handoffs"
os.environ["CYBER_AUTO_CONTINUE_FILE"] = tmp + "/ac"
os.environ["CYBER_PROVIDERS_FILE"] = tmp + "/providers.json"
os.environ["CYBER_CHAT_PORT"] = "44127"
spec = importlib.util.spec_from_file_location(
    "cc", "/data/muse-workspace/projects/opencode-linux-app/"
          "app/assets/claude-chat.py")
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
FAILS = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: FAILS.append(name)

# classify
check("classify context", cc.classify_limit("context length exceeded") == "rollover")
check("classify quota", cc.classify_limit("insufficient_quota") == "rollover")
check("classify 429 transient", cc.classify_limit("rate limit", 429) == "transient")
check("classify other", cc.classify_limit("bad key", 401) is None)

# long fake session with key facts
hist = [{"id": "m1", "role": "user",
         "text": "Goal: build the thing in /root/work/app.py, always reply Kurdish"},
        {"id": "m2", "role": "assistant",
         "text": "decided: use SQLite. Ran $ python3 /root/work/app.py ok. "
                 "error: first attempt failed then fixed."}]
for i in range(30):
    hist.append({"id": "u%d" % i, "role": "user", "text": "step %d keep going" % i})
    hist.append({"id": "a%d" % i, "role": "assistant", "text": "done step %d" % i})
store = {"version": 2, "active_id": "sold", "model": "opencode/free-x",
         "oc_pins": [], "sessions": [
             {"id": "sold", "title": "کارە گەورەکە", "pinned": False,
              "created": 1, "updated": 2, "session_id": "cli-uuid-1",
              "oc_session_id": "oc-old-1", "history": hist,
              "seed_claude": None, "seed_oc": None}]}
cc.save_store(store)

# --- OpenCode path rollover (explicit) ---
oc_calls = []
def fake_oc(path, data=None, timeout=30):
    oc_calls.append((path, data))
    if path == "/session":
        return 200, {"id": "oc-new-1"}
    return 200, {}
cc.oc_request = fake_oc
events = []
state = cc.load_state()
ns = cc.rollover_events(state, "pending question XYZ",
                        "context length exceeded", "opencode",
                        events.append)
check("oc notice names limit",
      events[0]["text"] == "لیمیتی OpenCode دەرکەوت", events[0]["text"])
check("oc ready shown", "ئامادەم" in events[1]["text"])
check("oc input restored", events[1].get("restore_input") == "pending question XYZ")
check("oc new session in opencode", ns and ns.get("oc_session_id") == "oc-new-1")
prompts = [c for c in oc_calls if "prompt" in c[0]]
check("oc ZERO tokens at rollover (no prompt sent at all)",
      len(prompts) == 0, str(prompts))
seed = ns.get("seed_oc") or ""
print("rollover model tokens: 0; first-message context est tokens:",
      len(seed)//4, "seed chars:", len(seed))
check("seed has goal/files/decisions",
      "/root/work/app.py" in seed and "SQLite" in seed and "HANDOFF" in seed)
check("seed has recent verbatim", "done step 29" in seed)
check("seed has archive pointer", "archived at:" in seed and ".md" in seed)
arch = ns["handoff_path"]
arch_text = open(arch, encoding="utf-8").read()
check("archive full verbatim", "step 0 keep going" in arch_text
      and "pending question XYZ" in arch_text
      and "Goal: build the thing" in arch_text)
link = json.load(open(arch + ".json", encoding="utf-8"))
check("chain link old->new", link["old_session"] == "sold"
      and link["new_oc_session"] == "oc-new-1")
pub = cc.sessions_public(cc.load_store())
newrow = [r for r in pub["sessions"] if r["id"] == ns["id"]][0]
check("sessions chain marker", newrow.get("continued_from") == "sold")
check("old session kept",
      any(r["id"] == "sold" for r in pub["sessions"]))
check("new session active", pub["active_id"] == ns["id"])

# --- Claude + custom rollover (no OC creation) ---
for backend, notice in (("claude", "لیمیتی Claude دەرکەوت"),
                        ("custom", "لیمیتی پرۆڤایدەرەکە دەرکەوت")):
    ev = []
    ns2 = cc.rollover_events(cc.load_state(), "p2", "usage limit reached",
                             backend, ev.append)
    check(backend + " notice+ready+seed",
          ev[0]["text"] == notice and "ئامادەم" in ev[1]["text"]
          and bool(ns2.get("seed_claude")) and bool(ns2.get("seed_custom")))

# toggle off -> no rollover
open(tmp + "/ac", "w").write("0")
check("toggle off blocks", cc.make_rollover(cc.load_state(), "x", "y",
                                            "claude") is None)
os.remove(tmp + "/ac")

# loop guard: 6/hour already logged
st = cc.load_store(); st["rollover_log"] = [cc._now()] * 6; cc.save_store(st)
check("loop guard blocks", cc.make_rollover(cc.load_state(), "x", "y",
                                            "claude") is None)
st = cc.load_store(); st["rollover_log"] = []; cc.save_store(st)

# --- HTTP integration: custom provider mock returns context error ---
req_count = {"n": 0}
class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        req_count["n"] += 1
        body = json.dumps({"error": {"message":
            "maximum context length exceeded"}}).encode()
        self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
mock = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=mock.serve_forever, daemon=True).start()
cc.providers_save([{"id": "mock1", "name": "mock", "type": "openai",
                    "base_url": "http://127.0.0.1:%d/v1" % mock.server_port,
                    "api_key": "test-key", "models": ["m1"]}])
st = cc.load_store(); st["model"] = "custom:mock1/m1"; cc.save_store(st)
srv = ThreadingHTTPServer(("127.0.0.1", 44127), cc.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.3)
req = urllib.request.Request(
    "http://127.0.0.1:44127/send",
    data=json.dumps({"text": "hello pending"}).encode(),
    headers={"Content-Type": "application/json"})
out = urllib.request.urlopen(req, timeout=30).read().decode()
evs = [json.loads(l) for l in out.splitlines() if l.strip()]
texts = [e.get("text", "") for e in evs]
check("http limit notice", any("لیمیتی پرۆڤایدەرەکە دەرکەوت" in t for t in texts), out[:400])
check("http ready + restore",
      any("ئامادەم" in t for t in texts)
      and any(e.get("restore_input") == "hello pending" for e in evs))
check("http exactly one provider request (no resend)", req_count["n"] == 1,
      str(req_count))
check("http no assistant delta", not any(e.get("t") == "delta" for e in evs))
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
