#!/usr/bin/env python3
"""3.24 screenshots: real Claude UI top + providers panel, 412/360."""
import json, os, subprocess, sys, time
BASE = "/tmp/cyber324shot"
os.makedirs(BASE + "/work", exist_ok=True)
os.makedirs("work/shots324", exist_ok=True)
now = int(time.time())
state = {"version": 2, "active_id": "s1",
         "model": "custom:nvedia-c26e21b2/minimaxai/minimax-m3.1-flash",
         "oc_pins": [],
         "sessions": [{"id": "s1", "title": "چاککردنی پرۆڤایدەرەکان",
                       "pinned": False, "created": now - 3600,
                       "updated": now - 600, "session_id": None,
                       "oc_session_id": None,
                       "history": [
                           {"id": "m1", "role": "user", "text": "سڵاو",
                            "model": ""},
                           {"id": "m2", "role": "assistant",
                            "text": "سڵاو! چۆنی؟ چ پێویستە؟", "model": ""}],
                       "seed_claude": None, "seed_oc": None}]}
with open(BASE + "/state.json", "w", encoding="utf-8") as f:
    json.dump(state, f, ensure_ascii=False)
provs = [{"id": "nvedia-c26e21b2", "name": "nvedia",
          "base_url": "https://integrate.api.nvidia.com/v1",
          "api_key": "nvapi-testkey1234", "type": "openai",
          "models": ["minimaxai/minimax-m3.1-flash",
                     "meta/llama-3.3-70b-instruct", "bad/model-x"],
          "tests": {
              "minimaxai/minimax-m3.1-flash":
                  {"ok": True, "latency_ms": 842, "error": "", "ts": now},
              "meta/llama-3.3-70b-instruct":
                  {"ok": True, "latency_ms": 1204, "error": "", "ts": now},
              "bad/model-x":
                  {"ok": False, "latency_ms": 310, "ts": now,
                   "error": "کلیلەکە هەڵەیە یان کار ناکات (HTTP 401) — "
                            "کلیلی ڕاست دابنێ."}}}]
with open(BASE + "/providers.json", "w", encoding="utf-8") as f:
    json.dump(provs, f, ensure_ascii=False)
env = dict(os.environ, CYBER_CHAT_PORT="14164", FCC_PORT="18264",
           OPENCODE_PORT="14114", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work")
srv = subprocess.Popen([sys.executable,
    "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],
    env=env)
time.sleep(2)
r = subprocess.run(["node", "shot324.js"], timeout=180,
                   capture_output=True, text=True)
print(r.stdout[-4000:]); print(r.stderr[-2000:])
srv.terminate()
print("SHOT324 DONE rc", r.returncode)
