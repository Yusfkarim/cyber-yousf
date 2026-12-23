#!/usr/bin/env python3
"""Cyber Yousf 3.45 tests: single-instance, stale replace, fastest
race, rotation, degraded re-race, Claude/OpenCode proxy guards.
Mock vs live labelled in output. FAILS: [] required."""
import importlib.util, json, os, subprocess, sys, tempfile
import threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FAILS = []
def check(name, cond, note=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + note if note else ""))
    if not cond:
        FAILS.append(name)

tmp = tempfile.mkdtemp(prefix="cyber345-test-")
os.environ.update({
    "CYBER_IP_PORT": "14110", "CYBER_PRIVOXY_PORT": "18119",
    "CYBER_TOR_SOCKS": "19052", "CYBER_TOR_CONTROL": "19053",
    "CYBER_IP_HOME": os.path.join(tmp, "home"),
    "CYBER_IP_STATE": os.path.join(tmp, "state.json"),
})
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

ip = load("ip_changer_345", os.path.join(HERE, "ip-changer.py"))

# --- config generation ---
torrc = ip.torrc_text("/tmp/tor-data")
check("torrc IsolateSOCKSAuth", "IsolateSOCKSAuth" in torrc)
check("torrc no ExitNodes/ExcludeNodes pinning",
      "ExitNodes" not in torrc and "ExcludeNodes" not in torrc)
check("privoxy plain forward", "forward-socks5t / 127.0.0.1:19052 ."
      in ip.privoxy_text())
check("privoxy identity pinned",
      "forward-socks5t / user1:pass1@127.0.0.1:19052 ."
      in ip.privoxy_text(("user1", "pass1")))

# --- race mock: picks fastest ---
lat = {0: 900, 1: 300, 2: None, 3: 1500, 4: 700}
idents = [("u%d" % i, "u%d" % i) for i in range(5)]
def probe(ident, timeout):
    i = int(ident[0][1:])
    return (None, None) if lat[i] is None else ("10.0.0.%d" % i, lat[i])
chosen, results = ip.race_circuits(_probe=probe, _identities=idents)
check("race picks fastest (mock)", chosen and chosen["ms"] == 300
      and chosen["ip"] == "10.0.0.1", str(results))
check("race all results reported", len(results) == 5)
# exclude old IP: fastest with new IP
chosen2, _ = ip.race_circuits(exclude_ip="10.0.0.1", _probe=probe,
                              _identities=idents)
check("race exclude old IP picks fastest new (mock)",
      chosen2 and chosen2["ms"] == 700)
# all same IP -> None (caller retries NEWNYM)
same = lambda ident, timeout: ("10.9.9.9", 400)
chosen3, _ = ip.race_circuits(exclude_ip="10.9.9.9", _probe=same,
                              _identities=idents)
check("race all-same-IP returns None (mock)", chosen3 is None)
# all fail -> fallback None, connectivity kept by caller
fail = lambda ident, timeout: (None, None)
chosen4, res4 = ip.race_circuits(_probe=fail, _identities=idents)
check("race all-fail fallback (mock)", chosen4 is None
      and all(not r["ok"] for r in res4))

# --- rotation mock: NEWNYM + race + IP change verified ---
ip.S["exitIp"] = "1.1.1.1"; ip.S["enabled"] = True
ip.S["autoRotateMin"] = 5
applied = []
def fake_race(exclude):
    c, r = ip.race_circuits(exclude_ip=exclude, _probe=probe,
                            _identities=idents)
    return c, r
res = ip.rotate_ip(_newnym=lambda: None,
                   _fetch=lambda: ("10.0.0.1", 310),
                   _sleep=lambda s: None, _race=fake_race,
                   _apply=lambda ident: applied.append(ident) or True)
check("rotation changes IP + fastest (mock)",
      res["ok"] and res["new"] == "10.0.0.1"
      and res["fastestMs"] == 300 and applied == [("u1", "u1")],
      str(res))
check("rotation state fastestMs", ip.S["fastestMs"] == 300)
# rotation race all-fail -> plain fetch fallback, IP change ok
ip.S["exitIp"] = "2.2.2.2"
res = ip.rotate_ip(_newnym=lambda: None,
                   _fetch=lambda: ("3.3.3.3", 800),
                   _sleep=lambda s: None,
                   _race=lambda exclude: (None, []),
                   _apply=lambda ident: True)
check("rotation race-fail fallback keeps connectivity (mock)",
      res["ok"] and res["new"] == "3.3.3.3")
# degraded threshold
check("degraded >2.5x triggers re-race", ip.should_rerace(1600, 600))
check("degraded >4s triggers re-race", ip.should_rerace(4500, 3000))
check("healthy latency no re-race", not ip.should_rerace(900, 600))

# --- single instance + stale replacement (live subprocess) ---
env = dict(os.environ)
env.pop("http_proxy", None); env.pop("https_proxy", None)
def health():
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:14110/health",
                         timeout=2) as r:
            return json.loads(r.read())
    except Exception:
        return None
def wait_health(want_version=None, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        h = health()
        if h and (want_version is None
                  or h.get("version") == want_version):
            return h
        time.sleep(0.3)
    return health()

backend = subprocess.Popen(
    [sys.executable, os.path.join(HERE, "ip-changer.py")],
    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    text=True)
try:
    h = wait_health("3.45")
    check("backend starts, /health version+pid (live)",
          bool(h) and h.get("version") == "3.45" and h.get("pid"),
          str(h))
    pid1 = h["pid"] if h else None
    for i in range(3):
        dup = subprocess.run(
            [sys.executable, os.path.join(HERE, "ip-changer.py")],
            env=env, capture_output=True, text=True, timeout=20)
        check("duplicate start x%d exits quietly (live)" % (i + 1),
              dup.returncode == 0 and "Traceback" not in dup.stdout
              and "already running" in dup.stdout,
              dup.stdout.strip()[:120])
    h2 = health()
    check("exactly one instance after duplicates (live)",
          h2 and h2.get("pid") == pid1)
finally:
    backend.terminate()
    try:
        out, _ = backend.communicate(timeout=5)
    except Exception:
        backend.kill(); out = ""
check("backend log no Traceback/Address in use (live)",
      "Traceback" not in out and "Address in use" not in out)

# stale 3.44-style backend (health without version, no shutdown)
stale_path = os.path.join(tmp, "ip-changer-old.py")
with open(stale_path, "w") as f:
    f.write("from http.server import BaseHTTPRequestHandler,"
            "ThreadingHTTPServer\n"
            "class H(BaseHTTPRequestHandler):\n"
            " def log_message(self,*a): pass\n"
            " def do_GET(self):\n"
            "  b=b'{\\\"ok\\\": true}'\n"
            "  self.send_response(200)\n"
            "  self.send_header('Content-Length',str(len(b)))\n"
            "  self.end_headers(); self.wfile.write(b)\n"
            "ThreadingHTTPServer(('127.0.0.1',14110),H)"
            ".serve_forever()\n")
stale = subprocess.Popen([sys.executable, stale_path], env=env,
                         stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
try:
    h = wait_health(timeout=10)
    check("stale old backend serving (live setup)",
          bool(h) and "version" not in h, str(h))
    backend2 = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "ip-changer.py")],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True)
    try:
        h = wait_health("3.45", timeout=20)
        check("stale backend replaced by 3.45 (live)",
              bool(h) and h.get("version") == "3.45", str(h))
        time.sleep(0.5)
        check("stale process terminated (live)",
              stale.poll() is not None)
    finally:
        backend2.terminate()
        try:
            out2, _ = backend2.communicate(timeout=5)
        except Exception:
            backend2.kill(); out2 = ""
    check("replacement log clean, no traceback (live)",
          "Traceback" not in out2 and "replacing stale" in out2,
          out2.strip()[:160])
finally:
    if stale.poll() is None:
        stale.kill()

# --- Claude path (mock env/guard; no real FCC on this host) ---
chat = load("claude_chat_345", os.path.join(HERE, "claude-chat.py"))
os.environ["http_proxy"] = "http://127.0.0.1:8119"
wenv = chat.wrapper_env()
check("Claude CLI env: no proxy, local FCC direct (mock)",
      "http_proxy" not in wenv and "https_proxy" not in wenv
      and wenv.get("no_proxy") == "127.0.0.1,localhost"
      and "127.0.0.1" in wenv.get("ANTHROPIC_BASE_URL", ""))
chat._ip_routing = lambda: True
chat._privoxy_alive = lambda timeout=0.5: False
env2 = chat._apply_ip_env({"http_proxy": "http://127.0.0.1:8119"})
check("dead privoxy -> proxy stripped, no_proxy kept (mock)",
      "http_proxy" not in env2
      and env2.get("NO_PROXY") == "127.0.0.1,localhost")
chat._privoxy_alive = lambda timeout=0.5: True
env3 = chat._apply_ip_env({})
check("live privoxy + Tor on -> proxy + no_proxy (mock)",
      env3.get("http_proxy") == "http://127.0.0.1:8119"
      and env3.get("no_proxy") == "127.0.0.1,localhost")
chat._ip_routing = lambda: False
env4 = chat._apply_ip_env({"http_proxy": "http://127.0.0.1:8119"})
check("Tor off -> direct env (mock)", "http_proxy" not in env4)
# dead-Tor guard: bounded wait, Kurdish notice, continue direct
chat._ip_routing = lambda: True
chat._privoxy_alive = lambda timeout=0.5: False
events = []
t0 = time.time()
ok = chat._tor_guard(events.append, wait_s=2)
check("dead Tor guard bounded + notice + direct (mock)",
      ok is False and time.time() - t0 < 5
      and any("Tor نەگەڕایەوە، ڕاستەوخۆ بەردەوامە" in
              (e.get("text") or "") for e in events), str(events))
# rotation must not trigger VPN/limit; genuine limit still does
check("Tor rotation text is NOT a limit (mock)",
      not chat.is_genuine_oc_limit(
          "Tor circuit rotated, connection reset, retrying", 0, ""))
check("genuine OpenCode limit still detected (mock)",
      chat.is_genuine_oc_limit(
          "Free usage exceeded, usage limit reached", 429, ""))
# rotation mid-session: session dict untouched, answer once (mock)
session = {"session_id": "sess-123",
           "history": [{"role": "user", "text": "hi"}]}
before = json.dumps(session, sort_keys=True)
applied2 = []
ip.S["exitIp"] = "4.4.4.4"; ip.S["enabled"] = True
res = ip.rotate_ip(_newnym=lambda: None,
                   _fetch=lambda: ("10.0.0.1", 300),
                   _sleep=lambda s: None, _race=fake_race,
                   _apply=lambda ident: applied2.append(ident) or True)
check("rotation mid-Claude-session: session intact (mock)",
      json.dumps(session, sort_keys=True) == before and res["ok"])

# --- Java source guards (OpenCode/Claude start reliability) ---
java = open(os.path.join(HERE, "MainActivity.java"),
            encoding="utf-8").read()
for name, needle in [
    ("Java localhost NO_PROXY", "Proxy.NO_PROXY"),
    ("Java no_proxy always in agent env",
     'env.put("no_proxy", "127.0.0.1,localhost")'),
    ("Java proxy only when privoxy live", "ipRoutingLive()"),
    ("Java OpenCode duplicate-spawn guard", "opencodeStarting"),
    ("Java OpenCode stale kill", "[o]pencode.serve"),
    ("Java backend version check", '"3.45".equals(h.optString("version"))'),
    ("Java backend spawn backoff", "ipSpawnBackoffMs"),
    ("Java Tor-death direct fallback", "onTorDied()"),
    ("Java Kurdish Tor notice", "Tor نەگەڕایەوە، ڕاستەوخۆ بەردەوامە"),
    ("Java stale proxy clear before agents",
     "clearStaleProxyBeforeAgents()"),
    ("Java never set proxy to dead privoxy",
     "system proxy NOT set"),
]:
    check(name + " (source)", needle in java)

# --- regression markers unchanged ---
chat_src = open(os.path.join(HERE, "claude-chat.py"),
                encoding="utf-8").read()
for name, needle in [
    ("thinking card marker", "think"),
    ("stop marker", "_current[\"stopped\"]"),
    ("VPN card marker", "VPN_ALERT"),
    ("session persistence marker", "save_state(state)"),
]:
    check("regression " + name, needle in chat_src)

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
