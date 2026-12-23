#!/usr/bin/env python3
"""Cyber Yousf 3.46 unit/source tests: Tor really routes agents."""
import importlib.util, os, pathlib, re, sys, tempfile

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
PASS = []
def ok(name, cond, extra=""):
    PASS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""))
    return cond

tmp = tempfile.mkdtemp(prefix="cyber346-")
os.environ.update({
    "CYBER_IP_PORT": "14121", "CYBER_PRIVOXY_PORT": "18130",
    "CYBER_TOR_SOCKS": "19064", "CYBER_TOR_CONTROL": "19065",
    "CYBER_IP_HOME": tmp + "/base", "CYBER_IP_STATE": tmp + "/state.json",
    "CYBER_IP_BRIDGES": tmp + "/bridges.txt",
})
spec = importlib.util.spec_from_file_location("ip_changer", ROOT / "app/assets/ip-changer.py")
ip = importlib.util.module_from_spec(spec); spec.loader.exec_module(ip)
ip.APPINTERNAL_FILE = tmp + "/appinternal"

ok("version 3.46", ip.VERSION == "3.46")
pt = ip.privoxy_text(("u", "p"))
lines = pt.splitlines()
socks_i = next(i for i, l in enumerate(lines) if l.startswith("forward-socks5t"))
ok("privoxy socks identity pinned", "u:p@127.0.0.1:19064" in lines[socks_i])
for pat in ("forward 127.0.0.1 .", "forward localhost .", "forward ::1 ."):
    ok("privoxy localhost direct after socks: " + pat,
       pat in lines and lines.index(pat) > socks_i)

env = ip.agent_proxy_env({"PATH": "/usr/bin", "http_proxy": "http://old:1", "FOO": "x"})
ok("agent env http privoxy", env["http_proxy"] == "http://127.0.0.1:18130"
   and env["HTTPS_PROXY"] == "http://127.0.0.1:18130")
ok("agent env all_proxy socks5h", env["all_proxy"] == "socks5h://127.0.0.1:19064"
   and env["ALL_PROXY"] == env["all_proxy"])
ok("agent env no_proxy localhost", env["no_proxy"] == "127.0.0.1,localhost"
   and env["NO_PROXY"] == "127.0.0.1,localhost")
ok("agent env keeps other vars", env["FOO"] == "x" and env["PATH"] == "/usr/bin")

# traffic_ip_via_agent_env: fake runner captures env, returns IP
seen = {}
class R: stdout = "203.0.113.9\n"
def fake_run(cmd, env=None, capture_output=None, text=None, timeout=None):
    seen["cmd"] = cmd; seen["env"] = env; return R()
got = ip.traffic_ip_via_agent_env(_run=fake_run)
ok("traffic check parses IP", got == "203.0.113.9")
ok("traffic check uses agent proxy env",
   seen["env"]["https_proxy"] == "http://127.0.0.1:18130"
   and seen["env"]["all_proxy"].startswith("socks5h://"))
ok("traffic check is real child curl/python", bool(seen["cmd"]))

# verify_traffic verdicts
ip.S.update(exitIp="203.0.113.9", directIp="198.51.100.7", enabled=True)
ok("verify routed True", ip.verify_traffic(_fetch=lambda: "203.0.113.9") is True
   and ip.S["trafficOk"] is True and ip.S["trafficIp"] == "203.0.113.9")
ok("verify bypass False (real IP)", ip.verify_traffic(_fetch=lambda: "198.51.100.7") is False
   and ip.S["trafficOk"] is False)
ip.S.update(exitIp="203.0.113.9", directIp="198.51.100.7")
ok("verify exit-relay IP drift True + exit updated",
   ip.verify_traffic(_fetch=lambda: "203.0.113.44") is True
   and ip.S["exitIp"] == "203.0.113.44" and ip.S["prevIp"] == "203.0.113.9")
ok("verify unknown None (check failed)", ip.verify_traffic(_fetch=lambda: None) is None
   and ip.S["trafficOk"] is None)
ip.S.update(exitIp="", directIp="")
_real_refresh = ip.refresh_direct_ip
ip.refresh_direct_ip = lambda: None
ok("verify unknown None (no direct known)",
   ip.verify_traffic(_fetch=lambda: "203.0.113.9") is None)
ip.refresh_direct_ip = _real_refresh

html = ip.PANEL_HTML
ok("panel traffic label ku", "IPـی ڕاستەقینەی ترافیک" in html)
ok("panel traffic ok/bad ku", "ترافیک بە Torدا دەڕوات" in html and "ترافیک بە Torدا ناڕوات" in html)
ok("panel appsub immediate ku", "یەکسەر کاردەکات" in html)
ok("panel no next-start appsub", "لە دەستپێکی داهاتووی ئەجێنتەکە" not in html
   and "From next agent start" not in html)
ok("panel rotation LTR isolated", '<b dir="ltr">' in html and "r.old" in html)
ok("panel traffic render gate", "s.trafficOk===true" in html and "s.trafficOk===false" in html)
src_ip = (ROOT / "app/assets/ip-changer.py").read_text(encoding="utf-8")
ok("verify after connect+rotate", src_ip.count("verify_traffic_async()") >= 2)
ok("verify endpoint", "/api/verifytraffic" in src_ip)
ok("health re-verify + repin", "verify_traffic() is False" in src_ip)

# ---- claude-chat
os.environ["CYBER_CHAT_STATE"] = tmp + "/chat-state.json"
spec2 = importlib.util.spec_from_file_location("claude_chat", ROOT / "app/assets/claude-chat.py")
cc = importlib.util.module_from_spec(spec2)
try:
    spec2.loader.exec_module(cc)
    cc._ip_routing = lambda: True
    cc._privoxy_alive = lambda timeout=0.5: True
    e = cc._apply_ip_env({})
    ok("claude env routed", e["https_proxy"] == "http://127.0.0.1:8119"
       and e["all_proxy"] == "socks5h://127.0.0.1:9052"
       and e["no_proxy"] == "127.0.0.1,localhost")
    we = cc.wrapper_env()
    ok("claude CLI/bash env routed (3.45 leak fixed)",
       we.get("https_proxy") == "http://127.0.0.1:8119"
       and we.get("all_proxy", "").startswith("socks5h://")
       and we.get("no_proxy") == "127.0.0.1,localhost")
    op = cc._ext_opener()
    proxies = []
    for h in op.handlers:
        if hasattr(h, "proxies"):
            proxies.append(h.proxies)
    ok("provider opener via Tor when on",
       any(p.get("https") == "http://127.0.0.1:8119" for p in proxies), proxies)
    cc._ip_routing = lambda: False
    e2 = cc._apply_ip_env({"http_proxy": "x", "all_proxy": "y"})
    ok("claude env direct when Tor off", "http_proxy" not in e2 and "all_proxy" not in e2
       and e2["no_proxy"] == "127.0.0.1,localhost")
    op2 = cc._ext_opener()
    proxies2 = [h.proxies for h in op2.handlers if hasattr(h, "proxies")]
    ok("provider opener direct when Tor off", all(not p for p in proxies2), proxies2)
    cc._ip_routing = lambda: True
    cc._privoxy_alive = lambda timeout=0.5: False
    e3 = cc._apply_ip_env({})
    ok("claude env direct when privoxy dead (no hang)", "https_proxy" not in e3)
except SystemExit:
    ok("claude-chat import", False, "SystemExit")
src_cc = (ROOT / "app/assets/claude-chat.py").read_text(encoding="utf-8")
ok("no bare urlopen left in claude-chat",
   len(re.findall(r"urllib\.request\.urlopen\(", src_cc)) == 0)
ok("oc localhost no-proxy opener", src_cc.count("_local_opener().open") >= 2)
ok("bash env live at spawn", "env = _apply_ip_env(dict(os.environ))" in src_cc)

# ---- jarvis
src_jv = (ROOT / "app/assets/jarvis-adapter.py").read_text(encoding="utf-8")
ok("jarvis no forced-direct OPENER", "OPENER" not in src_jv)
ok("jarvis per-request Tor opener", src_jv.count("_opener().open") == 2
   and "127.0.0.1:8119" in src_jv)

# ---- Java source audit
java = (ROOT / "app/src/com/yusf/opencodelinux/MainActivity.java").read_text(encoding="utf-8")
for name, needle in [
    ("reroute machinery", "private void rerouteAgents("),
    ("maybeReroute", "private void maybeReroute("),
    ("desired from backend", "Boolean desired = null;"),
    ("bypass warn ku", "ترافیک بە Torدا ناڕوات"),
    ("bypass auto-fix", "traffic bypass auto-fix"),
    ("host shell proxy prefix", "hostShellProxyPrefix()"),
    ("host shell prefix applied", "cmd = hostShellProxyPrefix() + cmd;"),
    ("extConn Tor", "private HttpURLConnection extConn("),
    ("jarvis models extConn", 'extConn("https://jarvisai.to/v1/models")'),
    ("bundle extConn", "HttpURLConnection c = extConn(url);"),
    ("oc spawn flag", "ocTorRouted = ipRoutingLive();"),
    ("fcc spawn flag", "fccTorRouted = ipRoutingLive();"),
    ("jarvis spawn flag", "jarvisTorRouted = ipRoutingLive();"),
    ("term spawn flag", "termTorRouted = ipRoutingLive();"),
    ("shell term flag", "shellTermTorRouted = ipRoutingLive();"),
    ("toggle fast poll", "private void ipToggleSoon()"),
    ("verify after reroute", "ipVerifyTrafficSoon()"),
    ("backend 3.46 gate", '"3.46".equals(h.optString("version"))'),
    ("instruction v346", "cyber-v346-tor"),
    ("all_proxy in proot env", 'env.put("all_proxy", "socks5h://127.0.0.1:9052")'),
]:
    ok("java: " + name, needle in java)
ok("java: no next-start log", "(next agent start)" not in java)
man = (ROOT / "app/AndroidManifest.xml").read_text(encoding="utf-8")
ok("manifest 67/3.46", 'versionCode="67"' in man and 'versionName="3.46"' in man)
build = (ROOT / "build.sh").read_text(encoding="utf-8")
ok("build apk 3.46", build.count("cyber-yousf-3.46.apk") == 2)


# ---- 3.46 addition: other apps keep working
ok("systemProxy default OFF", ip.S["systemProxy"] is False)
ok("privoxy max connections 256", "max-client-connections 256" in pt)
ok("panel syssub honest ku", "بە بنەڕەت کوژاوەیە تا ئەپەکانی ترت کار بکەن" in html)
ok("panel sys label all-phone", "پرۆکسی گشتی بۆ هەموو مۆبایلەکە" in html)
# migration: 3.45 persisted systemProxy=true -> forced off once
import json as _json
mig = tmp + "/mig-state.json"
open(mig, "w").write(_json.dumps({"enabled": True, "systemProxy": True,
                                  "autoRotateMin": 1}))
ip.STATE_FILE = mig
ip.S.update(systemProxy=True, sysProxyMigrated346=False)
ip.load_state()
ok("migration forces 3.45 systemProxy OFF",
   ip.S["systemProxy"] is False and ip.S["sysProxyMigrated346"] is True)
# manual enable after migration persists
ip.S["systemProxy"] = True
ip.save_state()
ip.S.update(systemProxy=False)
ip.load_state()
ok("manual systemProxy after migration persists",
   ip.S["systemProxy"] is True)
ip.S.update(systemProxy=False)
for name, needle in [
    ("verified fetch helper", "private String privoxyFetchIp("),
    ("enable only after verified fetch", "String exitIp = privoxyAlive()"),
    ("fetch fail does not set", "system proxy NOT set, privoxy "),
    ("watchdog 5s", "Thread.sleep(5000)"),
    ("watchdog privoxy dead clear", "privoxy dead, clearing "),
    ("watchdog fetch health", "privoxyFetchIp(12000)"),
    ("watchdog config off", "ipPostSystemProxyConfig(false)"),
    ("stale keep only manual+wanted", "boolean wanted = s != null"),
    ("stale clear msg ku", "پرۆکسی گشتی کۆن پاک کرایەوە"),
    ("exclusion localhost", "global_http_proxy_exclusion_list"),
    ("refresh clears on toggle off", "clearing global proxy (toggle/Tor off)"),
]:
    ok("java-add: " + name, needle in java)
ok("java-add: verified fetch before settings put",
   java.index("privoxyFetchIp(15000)")
   < java.index("settings put global http_proxy \" + ours"))
ok("java-add: no default-true systemProxy",
   'optBoolean("systemProxy", true)' not in java)

fails = [n for n, c in PASS if not c]
print("TOTAL %d PASS %d FAIL %s" % (len(PASS) - len(fails), len(fails), fails))
sys.exit(1 if fails else 0)
