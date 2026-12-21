#!/usr/bin/env python3
"""3.28 test: long chat, scroll buttons timing + screenshots via CDP."""
import json, os, subprocess, sys, time

BASE = "/tmp/cyber328shot"
os.makedirs(BASE + "/work", exist_ok=True)
now = int(time.time())
hist = []
for i in range(60):
    hist.append({"id": "u%d" % i, "role": "user",
                 "text": "\u067e\u0631\u0633\u06cc\u0627\u0631 %d: \u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645 \u0628\u06a9\u06d5 \u0648 \u0647\u06d5\u0645\u0648\u0648 \u0634\u062a\u06ce\u06a9 \u0628\u06be\u06ce\u0646\u06d5\u0631\u06d5\u0648\u06d5" % i,
                 "model": "opencode/free-x"})
    hist.append({"id": "a%d" % i, "role": "assistant",
                 "text": "\u0648\u06d5\u06b5\u0627\u0645 %d: \u062a\u06d5\u0648\u0627\u0648 \u0628\u0648\u0648\u060c \u0647\u06d5\u0646\u06af\u0627\u0648\u06d5\u06a9\u06d5 \u062c\u06ce\u0628\u06d5\u062c\u06ce \u06a9\u0631\u0627 \u0648 \u0626\u06d5\u0646\u062c\u0627\u0645\u06d5\u06a9\u06d5 \u067e\u0634\u062a\u0695\u0627\u0633\u062a \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5." % i,
                 "model": "opencode/free-x"})
state = {"version": 2, "active_id": "s1", "model": "opencode/free-x",
         "oc_pins": [],
         "sessions": [{"id": "s1", "title": "\u06a9\u0627\u0631\u06d5 \u06af\u06d5\u0648\u0631\u06d5\u06a9\u06d5",
                       "pinned": True, "created": now - 7200,
                       "updated": now - 60, "session_id": None,
                       "oc_session_id": "oc-1", "history": hist,
                       "seed_claude": None, "seed_oc": None}]}
open(BASE + "/state.json", "w", encoding="utf-8").write(
    json.dumps(state, ensure_ascii=False))
env = dict(os.environ, CYBER_CHAT_PORT="14168", FCC_PORT="18268",
           OPENCODE_PORT="14118", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/prov.json",
           CYBER_CHAT_WORK=BASE + "/work")
srv = subprocess.Popen([sys.executable, "app/assets/claude-chat.py"], env=env)
time.sleep(2)
try:
    r = subprocess.run(["node", "shot328.js"], capture_output=True,
                       text=True, timeout=120)
    print(r.stdout)
    print(r.stderr[-1000:])
    assert "SHOT328 DONE" in r.stdout
finally:
    srv.terminate()
print("TEST328 DONE")
