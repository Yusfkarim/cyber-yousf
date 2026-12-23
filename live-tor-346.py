#!/usr/bin/env python3
"""Live Tor 3.46: direct vs agent-env proxied vs panel exit,
localhost-through-privoxy, rotate keeps routing, Tor-kill bounded
failure, master_off closes privoxy + direct restored.
x86_64 server: system tor + privoxy from work-343 (bundle is
aarch64 for the phone; extraction itself is real)."""
import importlib.util, json, os, pathlib, shutil, socket, subprocess
import threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
LIVE = ROOT / "work-346/live"
shutil.rmtree(LIVE, ignore_errors=True)
LIVE.mkdir(parents=True)
os.environ.update({
    "CYBER_IP_PORT": "14121", "CYBER_PRIVOXY_PORT": "18130",
    "CYBER_TOR_SOCKS": "19064", "CYBER_TOR_CONTROL": "19065",
    "CYBER_IP_HOME": str(LIVE / "base"),
    "CYBER_IP_STATE": str(LIVE / "state.json"),
    "CYBER_IP_BRIDGES": str(LIVE / "bridges.txt"),
    "CYBER_TOR_PREFIX": str(LIVE / "rootfs"),
    "CYBER_TOR_BUNDLE": str(ROOT / "app/assets/tor-bundle.tar.gz"),
    "CYBER_TOR_BIN": "/usr/sbin/tor",
    "CYBER_PRIVOXY_BIN": str(ROOT / "work-343/live/px/usr/sbin/privoxy"),
    "LD_LIBRARY_PATH": str(ROOT / "work-343/live/px/usr/lib/x86_64-linux-gnu"),
})
spec = importlib.util.spec_from_file_location(
    "ip_changer", ROOT / "app/assets/ip-changer.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
mod.APPINTERNAL_FILE = str(LIVE / "appinternal")

def curl_ip(env):
    r = subprocess.run(["curl", "-s", "-m", "25", "https://api.ipify.org"],
                       env=env, capture_output=True, text=True, timeout=40)
    return r.stdout.strip()

clean = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
direct0 = curl_ip(clean)
print("DIRECT_BEFORE", direct0, flush=True)
assert direct0

# localhost target server (FCC/OpenCode stand-in)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = b"LOCAL-OK"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
srv = None
for _p in (18299, 18399, 18499, 18599):
    try:
        srv = HTTPServer(("127.0.0.1", _p), H); LOCAL_PORT = _p; break
    except OSError:
        continue
assert srv, "no free local port"
print("LOCAL_PORT", LOCAL_PORT, flush=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()

t0 = time.time(); mod.master_on()
print("MASTER_ON_SECONDS %.1f" % (time.time() - t0), flush=True)
print("STATE", json.dumps({k: mod.S[k] for k in (
    "state", "enabled", "exitIp", "directIp", "fastestMs",
    "systemProxy", "trafficIp", "trafficOk")}), flush=True)
assert mod.S["state"] == "connected", mod.S
assert mod.S["systemProxy"] is False, "global proxy must default OFF"
exit1 = mod.S["exitIp"]
assert exit1 and exit1 != direct0, (exit1, direct0)

# other-app path: direct curl unaffected while Tor on (no global proxy)
direct1 = curl_ip(clean)
print("DIRECT_WHILE_TOR_ON", direct1, flush=True)
assert direct1 == direct0

# agent route: curl with ONLY agent proxy env == panel exit
agent1 = curl_ip(mod.agent_proxy_env(clean))
print("AGENT_ENV_IP", agent1, "PANEL_EXIT", exit1, flush=True)
assert agent1 and agent1 != direct0, (agent1, exit1)

# host-shell style export prefix (Java hostShellProxyPrefix shape)
px = "http://127.0.0.1:18130"
prefix = ("export http_proxy=%s https_proxy=%s HTTP_PROXY=%s "
          "HTTPS_PROXY=%s all_proxy=socks5h://127.0.0.1:19064 "
          "ALL_PROXY=socks5h://127.0.0.1:19064 "
          "no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost; "
          % (px, px, px, px))
r = subprocess.run(["/bin/sh", "-c",
                    prefix + "curl -s -m 25 https://api.ipify.org"],
                   env=clean, capture_output=True, text=True, timeout=40)
print("HOST_SHELL_PREFIX_IP", r.stdout.strip(), flush=True)
assert r.stdout.strip() and r.stdout.strip() != direct0

# verify_traffic real
ok = mod.verify_traffic()
print("VERIFY_TRAFFIC", ok, mod.S["trafficIp"], mod.S["trafficOk"], flush=True)
assert ok is True and mod.S["trafficIp"] != direct0

# localhost through privoxy must go direct (forward 127.0.0.1 .)
r = subprocess.run(["curl", "-s", "-m", "15", "-x",
                    "http://127.0.0.1:18130", "http://127.0.0.1:%d/" % LOCAL_PORT],
                   env=clean, capture_output=True, text=True, timeout=30)
print("LOCALHOST_VIA_PRIVOXY", r.stdout.strip(), r.returncode, flush=True)
assert r.stdout.strip() == "LOCAL-OK"
# and with agent env (no_proxy) too
r = subprocess.run(["curl", "-s", "-m", "15", "http://127.0.0.1:%d/" % LOCAL_PORT],
                   env=mod.agent_proxy_env(clean),
                   capture_output=True, text=True, timeout=30)
assert r.stdout.strip() == "LOCAL-OK"

# rotate: exit changes, agent route follows, direct untouched
t0 = time.time(); res = mod.rotate_ip()
print("ROTATE_SECONDS %.1f" % (time.time() - t0), json.dumps(res), flush=True)
exit2 = mod.S["exitIp"]
print("EXIT_AFTER_ROTATE", exit2, flush=True)
assert res["ok"] and exit2 != exit1
agent2 = curl_ip(mod.agent_proxy_env(clean))
print("AGENT_ENV_IP_AFTER_ROTATE", agent2, flush=True)
assert agent2 and agent2 != direct0 and agent2 != exit1
assert mod.verify_traffic() is True
assert curl_ip(clean) == direct0

# Tor kill: proxied fetch fails BOUNDED (watchdog/fallback trigger),
# direct still works (other apps unaffected)
mod.kill_proc(mod._tor)
t0 = time.time()
dead = mod.traffic_ip_via_agent_env(timeout=8)
dt = time.time() - t0
print("TOR_KILLED_TRAFFIC", dead, "SECONDS %.1f" % dt, flush=True)
assert dead is None and dt < 60
assert curl_ip(clean) == direct0
print("DIRECT_AFTER_TOR_KILL_OK", flush=True)

mod.master_off()
time.sleep(1)
s = socket.socket(); s.settimeout(2)
try:
    s.connect(("127.0.0.1", 18130)); print("PRIVOXY_PORT_STILL_OPEN")
    raise SystemExit(1)
except OSError:
    print("PRIVOXY_PORT_CLOSED", flush=True)
assert curl_ip(clean) == direct0
print("LIVE346_DONE direct=%s exit1=%s exit2=%s" % (direct0, exit1, exit2),
      flush=True)
