#!/usr/bin/env python3
"""3.49 Ultron Pilot tests: PilotLogic JVM self-check (step JSON
parse/repair, safety gates, instant ku/ar/en), /pilot/plan routing
against a mock FCC chat server (Claude route + 429 limit kind),
and source markers (panel, no Tor/VPN). Live OpenCode free-model
planning call is separate/manual (needs local OpenCode running).
"""
import importlib.util
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
fails = []
count = [0]

def check(name, ok, extra=""):
    count[0] += 1
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " " + extra))
    if not ok:
        fails.append(name)

# 1) PilotLogic + FastLogic JVM self-checks
jdk = "/data/muse-workspace/tools/jdk17/bin"
tmp = "/tmp/pilottest349"
os.makedirs(tmp + "/com/yusf/opencodelinux", exist_ok=True)
for f in ("PilotLogic.java", "FastLogic.java"):
    src = os.path.join(ROOT, "app/src/com/yusf/opencodelinux", f)
    dst = os.path.join(tmp, "com/yusf/opencodelinux", f)
    with open(src, "rb") as a, open(dst, "wb") as b:
        b.write(a.read())
with open(tmp + "/com/yusf/opencodelinux/T.java", "w") as f:
    f.write("package com.yusf.opencodelinux; public class T {"
            " public static void main(String[] a) {"
            " System.out.println(PilotLogic.selfCheck());"
            " System.out.println(FastLogic.selfCheck()); } }")
r = subprocess.run([jdk + "/javac", "-encoding", "UTF-8",
                    tmp + "/com/yusf/opencodelinux/PilotLogic.java",
                    tmp + "/com/yusf/opencodelinux/FastLogic.java",
                    tmp + "/com/yusf/opencodelinux/T.java"],
                   capture_output=True, text=True)
check("javac PilotLogic+FastLogic", r.returncode == 0, r.stderr[:500])
r = subprocess.run([jdk + "/java", "-cp", tmp,
                    "com.yusf.opencodelinux.T"],
                   capture_output=True, text=True)
check("PilotLogic selfCheck PASS 31", "PASS 31" in r.stdout, r.stdout[:300])
check("FastLogic regression FAILS []", "FAILS: []" in r.stdout)

# 2) mock FCC chat server -> Claude route + limit classification
class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = b'{"data":[{"id":"sonnet"}]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        req = json.loads(self.rfile.read(n) or b"{}")
        if req.get("model") == "limited-model":
            body = json.dumps({"error": {
                "type": "rate_limit_error",
                "message": "Free usage limit reached"}}).encode()
            self.send_response(429)
        else:
            body = json.dumps({"choices": [{"message": {"content":
                '{"thought":"tap 5","action":"tap","id":4}'}}]}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["FCC_PORT"] = str(srv.server_address[1])
os.environ["CYBER_CHAT_PORT"] = "14199"
spec = importlib.util.spec_from_file_location(
    "claude_chat", os.path.join(ROOT, "app/assets/claude-chat.py"))
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

out = cc.pilot_plan("sonnet", "TASK: tap 5\nSCREEN: #4 5 click")
check("claude/FCC route ok", out.get("ok") is True
      and '"tap"' in out.get("text", ""), str(out)[:300])
out = cc.pilot_plan("limited-model", "TASK: x")
check("429 classified limit", out.get("ok") is False
      and out.get("kind") == "limit", str(out)[:300])
out = cc.pilot_plan("", "")
check("empty model/prompt rejected", out.get("ok") is False)
out = cc.pilot_plan("custom:nope/model", "TASK: x")
check("unknown custom provider honest error", out.get("ok") is False)

# 3) source markers
main = open(os.path.join(
    ROOT, "app/src/com/yusf/opencodelinux/MainActivity.java"),
    encoding="utf-8").read()
for marker in ("buildPilotCard", "pilotPickModel", "pilotExecute",
               "pilotAsk", "pilotShowOverlay", "PilotLogic.parseStep",
               "ensurePilotServer", "OpenUltron"):
    check("marker " + marker, marker in main)
chat = open(os.path.join(ROOT, "app/assets/claude-chat.py"),
            encoding="utf-8").read()
for marker in ("/pilot/plan", "def pilot_plan", "_pilot_oc_plan",
               "Ultron Pilot"):
    check("chat marker " + marker, marker in chat)
check("no Tor asset", not os.path.exists(
    os.path.join(ROOT, "app/assets/tor-bundle.tar.gz")))
check("no ip-changer asset", not os.path.exists(
    os.path.join(ROOT, "app/assets/ip-changer.py")))
man = open(os.path.join(ROOT, "app/AndroidManifest.xml"),
           encoding="utf-8").read()
check("version 3.49 vc71", 'versionName="3.49"' in man
      and 'versionCode="71"' in man)

print("TOTAL %d FAILS %s" % (count[0], fails))
sys.exit(1 if fails else 0)
