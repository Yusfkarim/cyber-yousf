#!/usr/bin/env python3
"""3.23 simulation screenshots: real Claude chat UI (sessions) +
faithful native-layout mock (header/prompt/access) at 412x915 / 360."""
import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = "/tmp/cyber323shot"
os.makedirs(BASE + "/work", exist_ok=True)
os.makedirs("work/shots323", exist_ok=True)

now = int(time.time())
def sess(i, title, pinned, mins, msgs):
    return {"id": "s%d" % i, "title": title, "pinned": pinned,
            "created": now - mins * 60, "updated": now - mins * 60,
            "session_id": None, "oc_session_id": None,
            "history": [{"id": "m%d-%d" % (i, j),
                         "role": "user" if j % 2 == 0 else "assistant",
                         "text": "پەیامی نموونە %d" % j, "model": ""}
                        for j in range(msgs)],
            "seed_claude": None, "seed_oc": None}

state = {"version": 2, "active_id": "s2", "model": "",
         "oc_pins": ["oc1"],
         "sessions": [
             sess(1, "چاککردنی هیدەر و ڕەنگەکان", True, 60 * 26, 14),
             sess(2, "دانیشتنەکانی Claude و OpenCode", False, 35, 8),
             sess(3, "پرۆمپتی سیستەم بۆ Claude", False, 60 * 5, 6),
             sess(4, "پشکنینی Shizuku لەسەر مۆبایل", False, 60 * 49, 20)]}
with open(BASE + "/state.json", "w", encoding="utf-8") as f:
    json.dump(state, f, ensure_ascii=False)

class MockOC(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/session"):
            body = json.dumps([
                {"id": "oc1", "title": "OpenCode: چاککردنی ئاپەکە",
                 "time": {"created": (now - 86400) * 1000,
                          "updated": (now - 3600) * 1000}},
                {"id": "oc2", "title": "OpenCode: پشکنینی فایلەکان",
                 "time": {"created": (now - 172800) * 1000,
                          "updated": (now - 7200) * 1000}}]).encode()
        else:
            body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

threading.Thread(target=ThreadingHTTPServer(
    ("127.0.0.1", 14113), MockOC).serve_forever, daemon=True).start()

# ---- native layout mock (same metrics/palette as MainActivity) ----
CSS = """
*{box-sizing:border-box;margin:0;font-family:sans-serif}
body{background:linear-gradient(#241f1b,#171412 40%,#120f0d);color:#f3ede4;
 min-height:915px}
.hdr{display:flex;align-items:center;padding:1px 10px 0;height:25px;direction:rtl}
.title{flex:1;font-size:13px;font-weight:700}
.pill{display:flex;align-items:center;gap:3px;background:linear-gradient(#4a423c,#332e2a,#241f1b);
 border:1px solid #60544a;border-radius:13px;width:72px;height:24px;
 justify-content:center;font-size:10px;font-weight:700;box-shadow:0 3px 6px rgba(0,0,0,.45)}
.dot{color:#a3c585;font-size:8px;padding-left:4px}
.bar{display:flex;background:linear-gradient(#3a342f,#26221f,#1a1714);
 border:1px solid #60544a;border-radius:20px;margin:2px 8px 0;padding:2px;
 box-shadow:0 3px 8px rgba(0,0,0,.5)}
.tab{height:38px;margin:0 2px;border-radius:12px;border:1px solid #60544a;
 background:linear-gradient(#4a423c,#332e2a,#241f1b);color:#f3ede4;
 display:flex;flex-direction:column;align-items:center;justify-content:center;
 font-size:9.5px;white-space:nowrap;box-shadow:0 2px 5px rgba(0,0,0,.45)}
.tab.on{background:linear-gradient(#e8936f,#d97757,#a34e30);color:#fff8f0;
 border-color:#e8a184}
.tab svg{width:15px;height:15px;color:#e8a184}
.tab.on svg{color:#fff8f0}
.status{text-align:center;color:#e8a184;font-size:8.5px;padding:1px 10px}
.col{padding:18px 16px 28px;direction:rtl}
.seg{display:flex;background:linear-gradient(#3a342f,#26221f,#1a1714);
 border:1px solid #60544a;border-radius:16px;padding:3px;margin-bottom:12px;
 box-shadow:0 4px 10px rgba(0,0,0,.5)}
.seg button{flex:1;height:42px;margin:0 2px;border-radius:13px;font-size:13px;
 border:1px solid #60544a;background:linear-gradient(#4a423c,#332e2a,#241f1b);
 color:#f3ede4}
.seg button.on{background:linear-gradient(#e8936f,#d97757,#a34e30);
 color:#fff8f0;border-color:#e8a184;font-weight:700}
.card{background:linear-gradient(#3d3731,#26221f 45%,#1c1917);
 border:1px solid #60544a;border-radius:20px;padding:16px 18px 18px;
 margin-bottom:14px;box-shadow:0 6px 16px rgba(0,0,0,.55)}
.card h2{font-size:17px;display:flex;align-items:center;gap:8px}
.card h2 svg{width:22px;height:22px;color:#e8a184}
.sub{color:#c4b8a8;font-size:12.5px;line-height:1.7;margin-top:6px}
.field{margin-top:14px;height:300px;border-radius:16px;border:1px solid #60544a;
 background:linear-gradient(#2b2622,#1f1b18,#171412);padding:12px 14px;
 font-size:15px;line-height:1.8;color:#f3ede4;overflow:hidden}
.row{display:flex;margin-top:12px}
.btn{flex:1;margin:0 4px;height:46px;border-radius:14px;font-size:14px;
 border:1px solid #60544a;background:linear-gradient(#4a423c,#332e2a,#241f1b);
 color:#f3ede4;box-shadow:0 3px 7px rgba(0,0,0,.5)}
.btn.pri{flex:1.2;background:linear-gradient(#e8936f,#d97757,#a34e30);
 color:#fff8f0;border-color:#e8a184;font-weight:700}
.wide{width:100%;margin-top:10px}
.st{color:#c4b8a8;font-size:12.5px;margin-top:12px}
.acard{display:flex;align-items:center;gap:10px}
.acard .ic{width:40px;height:40px;border-radius:12px;display:flex;
 align-items:center;justify-content:center;border:1px solid #60544a;
 background:linear-gradient(#4a423c,#332e2a,#241f1b);color:#e8a184}
.acard .ic svg{width:22px;height:22px}
.acard b{font-size:15px}.acard p{color:#c4b8a8;font-size:12px;margin-top:2px}
"""
ICON = {
 "code": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M8 6l-6 6 6 6M16 6l6 6-6 6"/></svg>',
 "term": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 17l6-6-6-6M12 19h8"/></svg>',
 "log": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 3h12v18H6zM9 8h6M9 12h6M9 16h4"/></svg>',
 "key": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="8" cy="15" r="5"/><path d="M11 12l9-9M17 4l3 3M14 7l3 3"/></svg>',
 "chat": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z"/></svg>',
 "rst": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 12a8 8 0 1 1-2-5M20 3v5h-5"/></svg>',
 "globe": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;height:16px;color:#e8a184"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></svg>',
 "shield": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l8 3v6c0 5-3 8-8 9-5-1-8-4-8-9V6z"/></svg>',
 "wifi": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 9a15 15 0 0 1 20 0M5 13a10 10 0 0 1 14 0M8 17a5 5 0 0 1 8 0"/><circle cx="12" cy="20" r="1" fill="currentColor"/></svg>',
 "folder": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
}
def header(lang_label, labels, active, status):
    tabs = ""
    weights = [1.25, 1.0, 0.8, 1.35, 1.0, 1.05]
    icons = ["code", "term", "log", "key", "chat", "rst"]
    for i, (lab, w, ic) in enumerate(zip(labels, weights, icons)):
        tabs += ('<div class="tab%s" style="flex:%s">%s<span>%s</span></div>'
                 % (" on" if i == active else "", w, ICON[ic], lab))
    return ('<div class="hdr"><div class="title">Cyber Yousf</div>'
            '<div class="pill">%s<span>%s</span></div>'
            '<div class="dot">●</div></div>'
            '<div class="bar" dir="ltr">%s</div>'
            '<div class="status">%s</div>'
            % (ICON["globe"], lang_label, tabs, status))

KU = ["OpenCode", "Claude", "لۆگ", "دەستگەیشتن", "پرۆمپت", "ڕیستارت"]
AR = ["OpenCode", "Claude", "السجل", "الوصول", "الموجّه", "إعادة"]
EN = ["OpenCode", "Claude", "Log", "Access", "Prompt", "Restart"]

def page(body):
    return ("<!DOCTYPE html><html><head><meta charset=utf-8><style>"
            + CSS + "</style></head><body>" + body + "</body></html>")

def prompt_page(which):
    seg = ('<div class="seg"><button class="%s">پرۆمپتی Claude</button>'
           '<button class="%s">پرۆمپتی OpenCode</button></div>'
           % ("on" if which == "claude" else "",
              "on" if which == "oc" else ""))
    name = "Claude" if which == "claude" else "OpenCode"
    sub = ("پرۆمپتی تایبەتی Claude لێرە بنووسە؛ جیاوازە لە پرۆمپتی OpenCode و "
           "وەک سیستەم-پرۆمپت لە هەموو دانیشتنێکی Claude بار دەبێت."
           if which == "claude" else
           "پرۆمپتەکەت لێرە بنووسە؛ پاشەکەوت دەکرێت و لە هەموو "
           "دانیشتنێکی OpenCode بار دەبێت.")
    field = ("هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکەم "
             "بکە، نەک لەناو لینوکسەکە…")
    card = ('<div class="card"><h2>%s پرۆمپتی %s</h2><div class="sub">%s</div>'
            '<div class="field">%s</div>'
            '<div class="row"><button class="btn pri">پاشەکەوت بکە</button>'
            '<button class="btn">پاک بکەرەوە</button>'
            '<button class="btn">کۆپی</button></div>'
            '<button class="btn wide">پاشەکەوت بکە و %s ڕیستارت بکە</button>'
            '<div class="st">پرۆمپتەکە لە هەموو دانیشتنێکی نوێدا بار دەبێت.</div></div>'
            % (ICON["term" if which == "claude" else "code"], name, sub,
               field, name))
    return page(header("کوردی", KU, 4, "ئامادەیە ✓")
                + '<div class="col">' + seg + card + "</div>")

def access_page():
    cards = [("key", "دەستگەیشتن", "مۆڵەتەکان و Shizuku و root"),
             ("shield", "مۆڵەتەکان", "هەموو مۆڵەتەکان چالاکن ✓"),
             ("wifi", "تۆڕ و MAC", "ناونیشانی MAC و IP"),
             ("folder", "MT Manager MCP", "پەیوەندی بە MT Manager"),
             ("term", "دۆخ", "Claude و OpenCode ئامادەن")]
    body = header("کوردی", KU, 3, "ئامادەیە ✓") + '<div class="col">'
    for ic, t, p in cards:
        body += ('<div class="card acard"><div class="ic">%s</div>'
                 '<div><b>%s</b><p>%s</p></div></div>' % (ICON[ic], t, p))
    return page(body + "</div>")

pages = {
 "mock-header-ku.html": page(header("کوردی", KU, 1, "ئامادەیە ✓")),
 "mock-header-ar.html": page(header("العربية", AR, 1, "جاهز ✓")),
 "mock-header-en.html": page(header("English", EN, 0, "Ready ✓")),
 "mock-prompt-claude.html": prompt_page("claude"),
 "mock-prompt-opencode.html": prompt_page("oc"),
 "mock-access.html": access_page(),
}
for name, html in pages.items():
    with open(BASE + "/" + name, "w", encoding="utf-8") as f:
        f.write(html)

env = dict(os.environ, CYBER_CHAT_PORT="14163", FCC_PORT="18263",
           OPENCODE_PORT="14113", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work")
with open(BASE + "/providers.json", "w") as f:
    json.dump([], f)
srv = subprocess.Popen([sys.executable,
    "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"],
    env=env)
time.sleep(2)
r = subprocess.run(["node", "shot323.js"], timeout=180,
                   capture_output=True, text=True)
print(r.stdout[-4000:])
print(r.stderr[-2000:])
srv.terminate()
print("SHOT323 DONE rc", r.returncode)
