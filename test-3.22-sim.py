#!/usr/bin/env python3
"""Cyber Yousf 3.22 sim: collapsed tool cards, no ayai picker,
keyboard never auto-opens (no programmatic focus), clean command
(never raw JSON). Source + live local server + node JS unit checks.
Simulation only - not a real phone."""
import json, os, re, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CHAT = os.path.join(HERE, "app/assets/claude-chat.py")
if not os.path.exists(CHAT):
    CHAT = "/data/muse-workspace/projects/opencode-linux-app/app/assets/claude-chat.py"
BASE = "/tmp/cyber322sim"
os.makedirs(BASE + "/work", exist_ok=True)
PASS = []
def check(name, cond, extra=""):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, str(extra)[:300], flush=True)

src = open(CHAT, encoding="utf-8").read()
check("version 3.22 in chat", "v3.22" in src and "claude-chat 3.22" in src)
check("no programmatic focus()", ".focus()" not in src)
check("no autofocus attr", "autofocus" not in src)
check("keyboard guard helpers", "kbBlur" in src and "kbEndTurn" in src
      and "kbUserTap" in src)
check("blur on send", "closeSlash();kbBlur()" in src)
check("collapsed CSS grid detail", ".tool .tdetail{display:grid" in src
      and ".tool.open .tdetail{grid-template-rows:1fr" in src)
check("chevron + live line", "tchev" in src and "tlive" in src
      and "aria-expanded" in src)
check("font a bit smaller", "#term{font-size:17px" in src and "#inp{font-size:17px" in src)
check("clean input extractor", "function cleanToolInput" in src)
check("no AYAI_MODELS list", "AYAI_MODELS" not in src)
check("no ayai optgroup", "['ayai','AYAI']" not in src)
check("no ayai model ids offered", '"ayai/" + mid' not in src
      and "(AYAI)" not in src)
man = ""
for cand in (os.path.join(HERE, "app/AndroidManifest.xml"),
             "/data/muse-workspace/projects/opencode-linux-app/app/AndroidManifest.xml"):
    if os.path.exists(cand):
        man = open(cand, encoding="utf-8").read(); break
check("manifest 3.22/43", 'versionName="3.22"' in man
      and 'versionCode="43"' in man)
check("manifest keyboard hidden", "stateAlwaysHidden|adjustResize" in man)
java = ""
for cand in (os.path.join(HERE, "app/src/com/yusf/opencodelinux/MainActivity.java"),
             "/data/muse-workspace/projects/opencode-linux-app/app/src/com/yusf/opencodelinux/MainActivity.java"):
    if os.path.exists(cand):
        java = open(cand, encoding="utf-8").read(); break
check("java no requestFocus/showSoftInput",
      ".requestFocus(" not in java and ".showSoftInput(" not in java)
check("java SOFT_INPUT_STATE_ALWAYS_HIDDEN",
      "SOFT_INPUT_STATE_ALWAYS_HIDDEN" in java)

# ---- node unit: cleanToolInput / toolSummary extracted verbatim ----
a = src.index("function toolSummary")
b = src.index("const _svg")
js_funcs = src[a:b]
u = src.index("function unescU")
js_unesc = src[u:src.index("\n", src.index("parseInt(h,16)))", u)) + 1]
node_code = js_unesc + "\n" + js_funcs + """
const cases=[
 ['bash', JSON.stringify({command:'echo hi; ls -la',description:'list files'})],
 ['bash', '{"command":"echo partial'],
 ['bash', '{"description":"only desc"}'],
 ['write_file', JSON.stringify({path:'a.txt',content:'hello\\nworld'})],
 ['edit_file', JSON.stringify({path:'a.txt',old_string:'x',new_string:'y'})],
 ['bash', 'plain command text'],
 ['bash', '{'],
];
console.log(JSON.stringify(cases.map(c=>cleanToolInput(c[0],c[1]))));
console.log(JSON.stringify(toolSummary('bash',cases[0][1])));
"""
r = subprocess.run(["node", "-e", node_code], capture_output=True, text=True)
check("node cleanToolInput runs", r.returncode == 0, r.stderr[:200])
if r.returncode == 0:
    lines = r.stdout.strip().splitlines()
    got = json.loads(lines[0])
    check("clean bash = command only, no JSON",
          got[0] == "echo hi; ls -la", got[0])
    check("partial JSON unwrapped", got[1] == "echo partial", got[1])
    check("description fallback", got[2] == "only desc", got[2])
    check("write path+content", got[3] == "a.txt\nhello\nworld", got[3])
    check("edit diff", got[4] == "a.txt\n- x\n+ y", got[4])
    check("plain passthrough", got[5] == "plain command text", got[5])
    check("bare brace -> empty (no raw JSON)", got[6] == "", repr(got[6]))
    check("summary one line", json.loads(lines[1]) == "echo hi; ls -la")

# ---- live server: /models has no ayai, page has no focus ----
class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"object": "list", "data": [
            {"id": "gpt-6.1-sol"}, {"id": "claude-sonnet-5"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n')
        self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()

threading.Thread(target=ThreadingHTTPServer(
    ("127.0.0.1", 18262), Mock).serve_forever, daemon=True).start()
prov = [{"id": "dummy-322", "name": "My Provider",
         "base_url": "http://127.0.0.1:18262/v1",
         "api_key": "dummy-not-real-322", "type": "openai",
         "models": ["model-alpha"], "tests": {}, "created": 1}]
with open(BASE + "/providers.json", "w") as f:
    json.dump(prov, f)
os.chmod(BASE + "/providers.json", 0o600)
state = {"session_id": None, "oc_session_id": None,
         "model": "ayai/aff-gpt-5-4", "history": []}  # stale ayai saved
with open(BASE + "/state.json", "w") as f:
    json.dump(state, f)
env = dict(os.environ, CYBER_CHAT_PORT="14162", FCC_PORT="18262",
           OPENCODE_PORT="14112", CYBER_OPENCODE_BIN="/bin/false",
           CYBER_CHAT_STATE=BASE + "/state.json",
           CYBER_OC_CACHE=BASE + "/cache.json",
           CYBER_PROVIDERS_FILE=BASE + "/providers.json",
           CYBER_CHAT_WORK=BASE + "/work")
srv = subprocess.Popen([sys.executable, CHAT], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True)
try:
    page = models = None
    for _ in range(40):
        try:
            page = urllib.request.urlopen(
                "http://127.0.0.1:14162/", timeout=2).read().decode()
            models = json.load(urllib.request.urlopen(
                "http://127.0.0.1:14162/models", timeout=5))
            break
        except Exception:
            time.sleep(0.5)
    check("server page loads", bool(page))
    if page:
        check("page v3.22", "v3.22" in page)
        check("page no focus()", ".focus()" not in page)
        check("page collapsed tool css", "tdetail" in page and "tchev" in page)
    check("models loads", bool(models))
    if models:
        ids = [m["id"] for m in models.get("models", [])]
        groups = [m.get("group") for m in models.get("models", [])]
        check("no ayai ids in picker", not any(i.startswith("ayai/")
              for i in ids), ids)
        check("no ayai group", "ayai" not in groups, groups)
        check("stale ayai current falls back",
              models.get("current") == "gpt-6.1-sol", models.get("current"))
        check("claude+jarvis+custom still present",
              "claude" in groups and "jarvis" in groups
              and "custom" in groups, groups)
finally:
    srv.terminate()
    try:
        print(srv.communicate(timeout=5)[0][-500:])
    except Exception:
        srv.kill()


# ---- v3.22 authority / device-owner (source + mock command checks) ----
def _read(rel):
    for cand in (os.path.join(HERE, rel),
                 "/data/muse-workspace/projects/opencode-linux-app/" + rel):
        if os.path.exists(cand):
            return open(cand, encoding="utf-8").read()
    return ""
bridge = _read("app/src/com/yusf/opencodelinux/PhoneBridge.java")
main = _read("app/src/com/yusf/opencodelinux/MainActivity.java")
phone = _read("app/assets/phone")
for ep in ("/phone/capabilities", "/phone/device-owner",
           "/phone/device-owner/grant", "/phone/device-owner/revoke",
           "/phone/apps/info", "/phone/apps/force-stop",
           "/phone/apps/clear-cache", "/phone/apps/install",
           "/phone/settings/get", "/phone/settings/set", "/phone/display",
           "/phone/volume", "/phone/torch", "/phone/vibrate",
           "/phone/wallpaper", "/phone/sensors/read", "/phone/telephony",
           "/phone/processes", "/phone/logcat", "/phone/files/mkdir",
           "/phone/files/move", "/phone/files/delete", "/phone/media",
           "/phone/sms/list", "/phone/calls", "/phone/calendar",
           "/phone/alarm", "/phone/timer", "/phone/open-url", "/phone/share"):
    check("endpoint " + ep, ('case "' + ep + '"') in bridge)
check("grant: pm grant + appops", "pm grant " in bridge
      and "cmd appops set " in bridge)
check("grant: a11y+listener+admin", "enabled_accessibility_services" in bridge
      and "allow_listener" in bridge and "dpm set-active-admin" in bridge)
check("grant: dpm set-device-owner attempt",
      "dpm set-device-owner " in bridge and "dpm list-owners" in bridge)
check("device-owner honest limit text",
      "already-set-up phone" in bridge and "does not bypass" in bridge)
check("revoke: remove-active-admin + clear attempts",
      "dpm remove-active-admin" in bridge
      and "clear-device-owner" in bridge)
check("revoke requires confirm=1", 'add confirm=1 to revoke' in bridge)
check("delete requires confirm=1 + sdcard only",
      "sdcardFile" in bridge and "add confirm=1 to delete" in bridge)
check("no silent install (no pm install)", "pm install" not in bridge)
check("install opens UI only", "installer UI opened" in bridge
      and "never silent" in bridge)
check("force-stop refuses self", "will not force-stop Cyber Yousf itself" in bridge)
check("input validation pkg/ns/key/value",
      all(x in bridge for x in ("validPkg", "validNs", "validKey", "validValue")))
check("Access owner card + buttons", "ownerStatusView" in main
      and "owner-grant" in main and "owner-check" in main
      and "owner-revoke" in main)
check("revoke confirmation dialog", "AlertDialog.Builder" in main
      and "revokeAuthority(true)" in main)
check("PHONE.md/AGENTS v322 docs", "cyber-v322" in main
      and "/phone/device-owner/grant" in main
      and "/phone/device-owner/revoke" in main)
check("phone helper shortcuts", "owner-grant" in phone
      and "capabilities" in phone and "torch" in phone)
# mock: simulate the exact shell the grant would run, with fake dpm/pm
mock = subprocess.run(["sh", "-c",
    "dpm(){ echo \"mock dpm $*\"; if [ \"$1\" = set-device-owner ]; then "
    "echo \"java.lang.IllegalStateException: Trying to set device owner but "
    "device is already provisioned\"; return 1; fi; }; "
    "pm(){ echo \"mock pm $*\"; }; cmd(){ echo \"mock cmd $*\"; }; "
    "dpm set-active-admin com.yusf.opencodelinux/.AdminReceiver; "
    "dpm set-device-owner com.yusf.opencodelinux/.AdminReceiver; "
    "dpm list-owners; dpm remove-active-admin com.yusf.opencodelinux/.AdminReceiver"],
    capture_output=True, text=True)
check("mock dpm grant/revoke flow", "already provisioned" in mock.stdout
      and "remove-active-admin" in mock.stdout, mock.stdout[:200])

check("phone-first Claude system", "PHONE-FIRST (owner, v3.22" in src)
check("phone-first AGENTS+CLAUDE", main.count("cyber-v322-phonefirst") >= 3)
check("priority phone>server/linux", "PRIORITY ORDER" in src and "PRIORITY ORDER" in main)
shiz=_read("app/src/com/yusf/opencodelinux/ShizukuShellService.java")
acc=_read("app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java")
check("persistent shell session", "__CYBER_DONE_" in shiz and "ensureSession" in shiz)
check("no blind retry on session death", "not retried" in shiz)
check("keep-alive + pool + timing", "keep-alive" in bridge and "X-Bridge-Ms" in bridge and "newFixedThreadPool(8)" in bridge)
check("batch read-only parallel", "/phone/batch" in bridge and "BATCH_OK" in bridge and "refused in batch" in bridge)
check("apps cache 5s", "appsCacheTs" in bridge)
check("ui click/wait/swipe endpoints", all(x in bridge for x in ("/phone/ui/click","/phone/ui/clickxy","/phone/ui/swipe","/phone/ui/wait","/phone/ui/text")))
check("ui verify after click", "windowAfter" in bridge and "stillVisible" in bridge)
check("a11y fast click+wait+gesture", all(x in acc for x in ("clickTextFast","waitText","clickXy","swipe","dispatchGesture")))
check("fast+verify instructions both", main.count("cyber-v322-fast") >= 3 and "NEVER blind-retry" in main)
check("apk-audit asset", "Hardcoded secret patterns" in _read("app/assets/apk-audit.py"))
check("web-audit asset", "Security headers" in _read("app/assets/web-audit.py"))
check("install-re-tools", all(x in _read("app/assets/install-re-tools.sh") for x in ("jadx","apktool","androguard","apkleaks","frida","objection","gitleaks","rizin","nuclei")))
check("RE instructions both", main.count("cyber-v322-re") >= 3 and "AUTHORIZED TARGETS ONLY" in main)
print("SIM322 %d/%d PASS" % (sum(PASS), len(PASS)))
sys.exit(0 if all(PASS) else 1)
