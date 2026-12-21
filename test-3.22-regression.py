#!/usr/bin/env python3
"""Cyber Yousf 3.22 regression sim (from 3.21 suite): live step streaming (think/tool input/bash
output) + revert + stop, for custom providers (3 types), OpenCode
bridge (mock OC), Jarvis/FCC (mock claude bin + stream parser)."""
import importlib.util, json, os, subprocess, sys, threading, time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROJ = "/data/muse-workspace/projects/opencode-linux-app"
BASE = "/tmp/cyber322reg"
os.makedirs(BASE + "/work", exist_ok=True)
PASS = []
def check(name, cond, extra=""):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name, str(extra)[:300], flush=True)

REC = {"provider": [], "oc_revert": [], "oc_abort": [], "claude_argv": []}

# ---------------- mock custom provider ----------------
class Prov(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def _sse(self, events, delays=None):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for i, ev in enumerate(events):
            if delays and delays.get(i):
                time.sleep(delays[i])
            try:
                self.wfile.write(b"data: " + json.dumps(ev).encode() + b"\n\n")
                self.wfile.flush()
            except Exception:
                return
        try:
            self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
        except Exception:
            pass
    def do_GET(self):
        if self.path.endswith("/models"):
            self._json({"data": [{"id": m} for m in
                        ("mock-think-tool", "mock-write", "mock-slow",
                         "mock-sleep-tool", "mock-plain")]})
        else:
            self._json({}, 404)
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        REC["provider"].append((self.path, body))
        model = body.get("model") or ""
        msgs = body.get("messages") or body.get("input") or []
        has_tool_result = any(
            (isinstance(m, dict) and m.get("role") == "tool") or
            (isinstance(m, dict) and m.get("type") == "function_call_output") or
            (isinstance(m, dict) and isinstance(m.get("content"), list) and
             any(isinstance(c, dict) and c.get("type") == "tool_result"
                 for c in m["content"]))
            for m in msgs)
        if self.path.endswith("/chat/completions"):
            if model == "mock-slow":
                self._sse([
                    {"choices": [{"delta": {"content": "دەست پێکرد… "}}]},
                    {"choices": [{"delta": {"content": "کۆتایی"}}]},
                ], delays={1: 6})
            elif has_tool_result:
                self._sse([{"choices": [{"delta": {"content": "تەواو بوو ✓"}}]}])
            elif model == "mock-write":
                args = json.dumps({"path": "hello319.txt",
                                   "content": "سڵاو لە فایلەکەوە\n"})
                self._sse([
                    {"choices": [{"delta": {"reasoning_content": "فایلەکە دەنووسم…"}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                        "id": "call_w", "function": {"name": "write_file",
                        "arguments": args[:20]}}]}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                        "function": {"arguments": args[20:]}}]}}]},
                ])
            elif model == "mock-sleep-tool":
                args = json.dumps({"command":
                    "sleep 3; touch " + BASE + "/work/stop-marker"})
                self._sse([{"choices": [{"delta": {"tool_calls": [
                    {"index": 0, "id": "call_s", "function": {
                        "name": "bash", "arguments": args}}]}}]}])
            elif model == "mock-think-tool":
                args = json.dumps({"command":
                    "echo line-one-319; sleep 1; echo line-two-319"})
                self._sse([
                    {"choices": [{"delta": {"reasoning_content": "بیر دەکەمەوە… "}}]},
                    {"choices": [{"delta": {"reasoning_content": "bash بەکاردەهێنم"}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                        "id": "call_b", "function": {"name": "bash",
                        "arguments": args[:25]}}]}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                        "function": {"arguments": args[25:]}}]}}]},
                ])
            else:
                self._sse([{"choices": [{"delta": {"content": "وەڵامی سادە ✓"}}]}])
        elif self.path.endswith("/messages"):
            if has_tool_result:
                self._sse([
                    {"type": "content_block_start", "index": 0,
                     "content_block": {"type": "text", "text": ""}},
                    {"type": "content_block_delta", "index": 0,
                     "delta": {"type": "text_delta", "text": "تەواو بوو ✓"}},
                    {"type": "message_stop"}])
            else:
                args = json.dumps({"command": "echo anthropic-319"})
                self._sse([
                    {"type": "content_block_start", "index": 0,
                     "content_block": {"type": "thinking", "thinking": ""}},
                    {"type": "content_block_delta", "index": 0,
                     "delta": {"type": "thinking_delta",
                               "thinking": "بیرکردنەوەی Anthropic…"}},
                    {"type": "content_block_start", "index": 1,
                     "content_block": {"type": "tool_use", "id": "toolu_1",
                                       "name": "bash", "input": {}}},
                    {"type": "content_block_delta", "index": 1,
                     "delta": {"type": "input_json_delta",
                               "partial_json": args[:20]}},
                    {"type": "content_block_delta", "index": 1,
                     "delta": {"type": "input_json_delta",
                               "partial_json": args[20:]}},
                    {"type": "message_stop"}])
        elif self.path.endswith("/responses"):
            if has_tool_result:
                self._sse([{"type": "response.output_text.delta",
                            "delta": "تەواو بوو ✓"}])
            else:
                args = json.dumps({"command": "echo responses-319"})
                self._sse([
                    {"type": "response.reasoning_summary_text.delta",
                     "delta": "بیرکردنەوەی Responses…"},
                    {"type": "response.output_item.added", "output_index": 0,
                     "item": {"type": "function_call", "call_id": "call_r",
                              "name": "bash", "arguments": ""}},
                    {"type": "response.function_call_arguments.delta",
                     "output_index": 0, "delta": args[:20]},
                    {"type": "response.function_call_arguments.delta",
                     "output_index": 0, "delta": args[20:]},
                    {"type": "response.output_item.done", "output_index": 0,
                     "item": {"type": "function_call", "call_id": "call_r",
                              "name": "bash", "arguments": args}}])
        else:
            self._json({}, 404)

# ---------------- mock OpenCode ----------------
OC = {"msgs": [], "seq": 0, "slow": False}
class OCMock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/global/health":
            self._json({"healthy": True, "version": "mock"})
        elif self.path == "/config/providers":
            self._json({"providers": [{"id": "opencode", "models": {
                "big-pickle": {"name": "Big Pickle",
                               "cost": {"input": 0, "output": 0}}}}]})
        elif self.path == "/event":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            OC["event_wfile"] = self.wfile
            try:
                while not OC.get("event_stop"):
                    time.sleep(0.2)
            except Exception:
                pass
        elif self.path.endswith("/message"):
            self._json(list(reversed(OC["msgs"])))
        else:
            self._json({}, 404)
    def _emit(self, ev):
        w = OC.get("event_wfile")
        if w:
            w.write(b"data: " + json.dumps(ev).encode() + b"\n\n")
            w.flush()
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/session":
            self._json({"id": "ses_mock319"})
        elif self.path.endswith("/revert"):
            REC["oc_revert"].append(body)
            self._json({"id": "ses_mock319", "revert": body})
        elif self.path.endswith("/abort"):
            REC["oc_abort"].append(body)
            self._json(True)
        elif self.path.endswith("/prompt_async"):
            self._json(None, 204)
            text = "".join(p.get("text") or "" for p in body.get("parts") or [])
            OC["seq"] += 1
            uid = "msg_user%d" % OC["seq"]
            OC["msgs"].append({"info": {"id": uid, "role": "user",
                                        "sessionID": "ses_mock319"},
                               "parts": [{"type": "text", "text": text}]})
            if body.get("noReply"):
                return
            threading.Thread(target=self._turn, args=(uid, text),
                             daemon=True).start()
        else:
            self._json({}, 404)
    def _turn(self, uid, text):
        time.sleep(0.4)
        aid = "msg_asst%d" % OC["seq"]
        sid = "ses_mock319"
        def part(pid, ptype, **kw):
            p = {"id": pid, "sessionID": sid, "messageID": aid,
                 "type": ptype}
            p.update(kw)
            self._emit({"type": "message.part.updated",
                        "properties": {"part": p}})
        self._emit({"type": "message.updated", "properties": {"info": {
            "id": uid, "role": "user", "sessionID": sid}}})
        self._emit({"type": "message.updated", "properties": {"info": {
            "id": aid, "role": "assistant", "sessionID": sid}}})
        if OC["slow"]:
            part("prt_r", "reasoning", text="بیر دەکەمەوە بە هێواشی…")
            time.sleep(8)
        part("prt_r", "reasoning", text="بیر دەکەمەوە… bash بەکاردەهێنم")
        part("prt_t", "tool", tool="bash", callID="c1", state={
            "status": "running", "input": {"command": "echo oc-line"},
            "metadata": {"output": "oc-line-one\n"}})
        time.sleep(0.6)
        part("prt_t", "tool", tool="bash", callID="c1", state={
            "status": "running", "input": {"command": "echo oc-line"},
            "metadata": {"output": "oc-line-one\noc-line-two\n"}})
        part("prt_t", "tool", tool="bash", callID="c1", state={
            "status": "completed", "input": {"command": "echo oc-line"},
            "output": "oc-line-one\noc-line-two\n", "title": "bash",
            "metadata": {}})
        part("prt_x", "text", text="وەڵامی OpenCode ")
        self._emit({"type": "message.part.delta", "properties": {
            "sessionID": sid, "messageID": aid, "partID": "prt_x",
            "field": "text", "delta": "تەواو ✓"}})
        OC["msgs"].append({"info": {"id": aid, "role": "assistant",
                                    "sessionID": sid},
                           "parts": [{"type": "text",
                                      "text": "وەڵامی OpenCode تەواو ✓"}]})
        self._emit({"type": "session.idle",
                    "properties": {"sessionID": sid}})

# ---------------- mock FCC + claude bin ----------------
class FCC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = json.dumps({"data": [{"id": "gpt-6.1-sol"}, {"id": "claude-sonnet-5"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

claude_bin = BASE + "/mock-claude"
with open(claude_bin, "w") as f:
    f.write("#!/usr/bin/env python3\n"
            "import json,sys,time\n"
            "open(%r,'a').write(json.dumps(sys.argv)+'\\n')\n"
            "if 'SLOWCLAUDE' in sys.argv[-1]: time.sleep(8)\n"
            "print(json.dumps({'type':'system','subtype':'init',"
            "'session_id':'sess319','model':'gpt-6.1-sol'}),flush=True)\n"
            "print(json.dumps({'type':'stream_event','event':"
            "{'type':'content_block_start','index':0,'content_block':"
            "{'type':'thinking','thinking':''}}}),flush=True)\n"
            "print(json.dumps({'type':'stream_event','event':"
            "{'type':'content_block_delta','index':0,'delta':"
            "{'type':'thinking_delta','thinking':'بیرکردنەوەی Jarvis…'}}}),flush=True)\n"
            "print(json.dumps({'type':'stream_event','event':"
            "{'type':'content_block_start','index':1,'content_block':"
            "{'type':'tool_use','id':'toolu_j','name':'Bash','input':{}}}}),flush=True)\n"
            "print(json.dumps({'type':'stream_event','event':"
            "{'type':'content_block_delta','index':1,'delta':"
            "{'type':'input_json_delta','partial_json':'{\\\"command\\\": \\\"echo jarvis-319\\\"}'}}}),flush=True)\n"
            "print(json.dumps({'type':'assistant','message':{'content':"
            "[{'type':'tool_use','id':'toolu_j','name':'Bash',"
            "'input':{'command':'echo jarvis-319'}}]}}),flush=True)\n"
            "print(json.dumps({'type':'user','message':{'content':"
            "[{'type':'tool_result','tool_use_id':'toolu_j',"
            "'content':'jarvis-319'}]}}),flush=True)\n"
            "print(json.dumps({'type':'stream_event','event':"
            "{'type':'content_block_delta','index':2,'delta':"
            "{'type':'text_delta','text':'وەڵامی Jarvis تەواو ✓'}}}),flush=True)\n"
            "print(json.dumps({'type':'result','subtype':'success',"
            "'session_id':'sess319','result':'وەڵامی Jarvis تەواو ✓'}),flush=True)\n"
            % (BASE + "/claude-argv.log"))
os.chmod(claude_bin, 0o755)

for srv, port in ((Prov, 18238), (OCMock, 14197), (FCC, 18239)):
    threading.Thread(target=ThreadingHTTPServer(
        ("127.0.0.1", port), srv).serve_forever, daemon=True).start()

state = {"session_id": None, "oc_session_id": None, "model": None,
         "history": []}
with open(BASE + "/state.json", "w") as f:
    json.dump(state, f)
provs = []
for pid, typ in (("mock-oai", "openai"), ("mock-ant", "anthropic"),
                 ("mock-resp", "responses")):
    provs.append({"id": pid, "name": pid,
                  "base_url": "http://127.0.0.1:18238/v1",
                  "api_key": "dummy-319", "type": typ,
                  "models": ["mock-think-tool", "mock-write", "mock-slow",
                             "mock-sleep-tool", "mock-plain"],
                  "tests": {}, "created": 1})
with open(BASE + "/providers.json", "w") as f:
    json.dump(provs, f)
os.chmod(BASE + "/providers.json", 0o600)

env = dict(os.environ, CYBER_CHAT_PORT="14138", FCC_PORT="18239",
           OPENCODE_PORT="14197", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work", CYBER_CHAT_CLAUDE=claude_bin)
srv = subprocess.Popen([sys.executable, PROJ + "/app/assets/claude-chat.py"],
                       env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
CHAT = "http://127.0.0.1:14138"
def req(path, data=None, timeout=60):
    r = urllib.request.Request(CHAT + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if data is not None else "GET")
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read() or b"{}")
def send(text, timeout=60):
    """returns [(ts,event)]"""
    r = urllib.request.Request(CHAT + "/send",
        data=json.dumps({"text": text}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    out = []
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if line:
                out.append((time.time(), json.loads(line)))
    return out
def set_model(m):
    return req("/model", {"model": m})
def kinds(evs):
    return [e.get("t") for _, e in evs]
def texts(evs, t):
    return "".join(e.get("text") or "" for _, e in evs if e.get("t") == t)

try:
    for _ in range(40):
        try:
            req("/health", timeout=3); break
        except Exception:
            time.sleep(0.5)
    html = urllib.request.urlopen(CHAT + "/?lang=ku", timeout=10).read().decode()
    check("UI v3.22", "v3.22" in html)
    check("UI no focus()", ".focus()" not in html)
    check("UI collapsed tools", "tdetail" in html and "tchev" in html)
    check("UI revert btn + modal, NO floating stop, send-as-stop",
          "revbtn" in html and "revmodal" in html and "stopside" not in html
          and "stopbtn" not in html and "stopmode" in html
          and "slashmenu" in html and "optgroup" in html
          and "revrow" in html)
    check("UI fonts+providers kept, ctl+slash button removed, typed-slash menu + SVG steps",
          html.count("data:font/woff2;base64,") == 2
          and "provpanel" in html and "ctrlb" not in html
          and "slashb" not in html and "renderSlash" in html
          and "moveSlash" in html and "ICON" in html
          and "<svg" in html and "18.5px" in html)

    # ---- custom openai: think + tool input + LIVE bash output ----
    set_model("custom:mock-oai/mock-think-tool")
    evs = send("bash بەکاربهێنە")
    ks = kinds(evs)
    check("openai think streamed", "بیر دەکەمەوە" in texts(evs, "think"), ks)
    check("openai tool header before output",
          ks.index("tool") < ks.index("tool_output"), ks)
    check("openai tool_input streamed in chunks",
          ks.count("tool_input") >= 2, ks)
    t1 = next(ts for ts, e in evs if e.get("t") == "tool_output"
              and "line-one-319" in (e.get("text") or ""))
    t2 = next(ts for ts, e in evs if e.get("t") == "tool_output"
              and "line-two-319" in (e.get("text") or ""))
    check("openai bash output LIVE (line1 ~1s before line2)",
          t2 - t1 >= 0.7, "gap=%.2f" % (t2 - t1))
    check("openai final reply", "تەواو بوو" in texts(evs, "delta"))
    check("user id event", any(e.get("t") == "user" and e.get("id")
                               for _, e in evs))

    # ---- custom write_file ----
    set_model("custom:mock-oai/mock-write")
    evs = send("فایل بنووسە")
    check("write_file tool + file created",
          any(e.get("t") == "tool" and e.get("name") == "write_file"
              for _, e in evs)
          and open(BASE + "/work/hello319.txt").read().startswith("سڵاو"))
    check("write_file input streamed (content live)",
          "hello319" in texts(evs, "tool_input"))

    # ---- anthropic + responses thinking/tool streaming ----
    set_model("custom:mock-ant/mock-plain")
    evs = send("anthropic تێست")
    check("anthropic think+tool_input+output",
          "Anthropic" in texts(evs, "think")
          and kinds(evs).count("tool_input") >= 2
          and "anthropic-319" in texts(evs, "tool_output"), kinds(evs))
    set_model("custom:mock-resp/mock-plain")
    evs = send("responses تێست")
    check("responses think+tool_input+output",
          "Responses" in texts(evs, "think")
          and kinds(evs).count("tool_input") >= 2
          and "responses-319" in texts(evs, "tool_output"), kinds(evs))

    # ---- revert custom: truncate + text back + context exact ----
    set_model("custom:mock-oai/mock-plain")
    send("پەیامی یەکەم ALPHA")
    send("پەیامی دووەم BETA")
    hist = req("/history")["history"]
    beta = [m for m in hist if m["role"] == "user"
            and "BETA" in m["text"]][0]
    check("history ids present", all(m.get("id") for m in hist))
    r = req("/revert", {"id": beta["id"]})
    check("revert returns message text for input box",
          "BETA" in r["text"], r.get("method"))
    check("revert truncated history",
          all("BETA" not in m["text"] for m in r["history"])
          and any("ALPHA" in m["text"] for m in r["history"]))
    REC["provider"].clear()
    send("پەیامی نوێ GAMMA")
    sent = json.dumps(REC["provider"][-1][1], ensure_ascii=False)
    check("custom context after revert: ALPHA+GAMMA, no BETA",
          "ALPHA" in sent and "GAMMA" in sent and "BETA" not in sent)

    # ---- stop custom slow stream ----
    set_model("custom:mock-oai/mock-slow")
    box = {}
    def slow_send():
        t0 = time.time()
        box["evs"] = send("هێواش", timeout=30)
        box["dt"] = time.time() - t0
    th = threading.Thread(target=slow_send); th.start()
    time.sleep(1.5)
    req("/stop", {})
    th.join(timeout=10)
    check("stop custom stream aborts quickly",
          not th.is_alive() and box.get("dt", 99) < 4.5,
          "dt=%s" % box.get("dt"))
    check("stop event shown", "وەستێنرا" in texts(box["evs"], "error"))

    # ---- stop during bash tool ----
    set_model("custom:mock-oai/mock-sleep-tool")
    marker = BASE + "/work/stop-marker"
    if os.path.exists(marker):
        os.remove(marker)
    box = {}
    th = threading.Thread(target=lambda: box.update(
        evs=send("bash هێواش", timeout=30), t0=time.time()))
    t0 = time.time(); th.start()
    time.sleep(1.2)
    req("/stop", {})
    th.join(timeout=10)
    check("stop bash tool aborts quickly",
          not th.is_alive() and time.time() - t0 < 4.5,
          "dt=%.1f" % (time.time() - t0))
    time.sleep(3)
    check("stopped bash never finished (no marker)",
          not os.path.exists(marker))

    # ---- OpenCode bridge streaming ----
    set_model("opencode/big-pickle")
    evs = send("پرسیاری OpenCode DELTA")
    ks = kinds(evs)
    check("bridge think streamed", "بیر دەکەمەوە" in texts(evs, "think"), ks)
    check("bridge tool output live chunks",
          ks.count("tool_output") >= 2
          and "oc-line-one" in texts(evs, "tool_output")
          and "oc-line-two" in texts(evs, "tool_output"), ks)
    check("bridge text delta (part.delta)", "تەواو ✓" in texts(evs, "delta"))
    hist = req("/history")["history"]
    delta = [m for m in hist if m["role"] == "user"
             and "DELTA" in m["text"]][0]
    check("bridge oc_message_id stored", bool(delta.get("oc_message_id")),
          delta.get("oc_message_id"))
    r = req("/revert", {"id": delta["id"]})
    check("bridge revert = true OpenCode revert",
          r["method"] == "opencode-revert"
          and REC["oc_revert"] and
          REC["oc_revert"][-1]["messageID"] == delta["oc_message_id"],
          r["method"])
    check("bridge revert text back", "DELTA" in r["text"])

    # ---- stop bridge ----
    OC["slow"] = True
    box = {}
    th = threading.Thread(target=lambda: box.update(
        evs=send("OpenCode هێواش", timeout=30)))
    t0 = time.time(); th.start()
    time.sleep(2)
    req("/stop", {})
    th.join(timeout=10)
    OC["slow"] = False
    check("stop bridge aborts + OC abort called",
          not th.is_alive() and time.time() - t0 < 6
          and len(REC["oc_abort"]) >= 1, "dt=%.1f" % (time.time() - t0))

    # ---- Jarvis/FCC streaming + revert seed + stop ----
    set_model("gpt-6.1-sol")
    evs = send("پرسیاری Jarvis EPSILON")
    ks = kinds(evs)
    check("jarvis think streamed", "Jarvis" in texts(evs, "think"), ks)
    check("jarvis tool input streamed, no duplicate header",
          ks.count("tool") == 1 and "jarvis-319" in texts(evs, "tool_input"),
          ks)
    check("jarvis tool_result + reply",
          "jarvis-319" in texts(evs, "tool_result")
          and "وەڵامی Jarvis" in texts(evs, "delta"))
    hist = req("/history")["history"]
    eps = [m for m in hist if m["role"] == "user"
           and "EPSILON" in m["text"]][0]
    r = req("/revert", {"id": eps["id"]})
    check("jarvis revert local fork", r["method"] == "local-fork-seed",
          r["method"])
    send("پرسیاری دوای گەڕانەوە ZETA")
    argv_log = open(BASE + "/claude-argv.log").read()
    last_argv = json.loads(argv_log.strip().splitlines()[-1])
    check("jarvis seeded fresh session with kept context, no EPSILON",
          "ZETA" in last_argv[-1] and "EPSILON" not in last_argv[-1]
          and "--continue" not in last_argv, last_argv[-1][:160])
    box = {}
    th = threading.Thread(target=lambda: box.update(
        evs=send("SLOWCLAUDE هێواش", timeout=30)))
    t0 = time.time(); th.start()
    time.sleep(1.5)
    req("/stop", {})
    th.join(timeout=10)
    check("stop jarvis kills claude proc quickly",
          not th.is_alive() and time.time() - t0 < 5,
          "dt=%.1f" % (time.time() - t0))

    # ---- 3.21 Claude models section via FCC ----
    mj = req("/models", timeout=60)
    byid = {m["id"]: m for m in mj["models"]}
    check("claude section opus/sonnet/haiku present+available",
          all(byid.get(x, {}).get("group") == "claude"
              and byid[x]["available"]
              for x in ("claude-opus-4-5", "claude-sonnet-4-5",
                        "claude-haiku-4-5")),
          [m["id"] for m in mj["models"][:8]])
    check("live FCC claude id joins claude section",
          byid.get("claude-sonnet-5", {}).get("group") == "claude")
    check("picker groups claude/jarvis/opencode/custom present",
          {m.get("group") for m in mj["models"]}
          >= {"claude", "jarvis", "opencode", "custom"},
          sorted({str(m.get("group")) for m in mj["models"]}))
    set_model("claude-opus-4-5")
    evs = send("Claude OPUS321")
    argv_log = open(BASE + "/claude-argv.log").read()
    last_argv = json.loads(argv_log.strip().splitlines()[-1])
    check("claude opus routed via FCC claude bin --model",
          "--model" in last_argv and "claude-opus-4-5" in last_argv
          and "OPUS321" in last_argv[-1], last_argv)
    check("claude opus reply streamed", bool(texts(evs, "delta")),
          kinds(evs))

    # ---- parser unit: thinking/tool dedupe ----
    spec = importlib.util.spec_from_file_location(
        "cc319", PROJ + "/app/assets/claude-chat.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ctx = {"partial": False, "text": "", "session_id": None, "result": None}
    evs2 = []
    for line in (
        '{"type":"stream_event","event":{"type":"content_block_delta",'
        '"index":0,"delta":{"type":"thinking_delta","thinking":"hmm"}}}',
        '{"type":"assistant","message":{"content":[{"type":"thinking",'
        '"thinking":"hmm"}]}}'):
        evs2 += mod.parse_stream_line(line, ctx)
    check("parser think not duplicated",
          [e["t"] for e in evs2].count("think") == 1, evs2)
finally:
    OC["event_stop"] = True
    srv.terminate()
    try:
        out, _ = srv.communicate(timeout=5)
        print("server log tail:", out[-400:])
    except Exception:
        srv.kill()

print("RESULT", "ALL PASS" if all(PASS) else "FAILURES %d/%d" %
      (PASS.count(False), len(PASS)))
sys.exit(0 if all(PASS) else 1)
