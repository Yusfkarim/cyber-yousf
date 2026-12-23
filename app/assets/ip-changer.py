#!/usr/bin/env python3
# Cyber Yousf 3.46: IP Changer — Tor network inside the app Alpine.
# ONE master switch, everything automatic: tor + privoxy + lyrebird
# (obfs4 transport) + libseccomp are BUNDLED inside the APK
# (assets/tor-bundle.tar.gz, Alpine v3.22 aarch64, see
# make-tor-bundle.py) and extracted locally on first ON — zero
# download. 3.43 downloaded them with apk on first use and that
# failed on the real phone even with internet on (apk output was
# discarded, so the exact phone error was invisible; the rootfs apk
# database also only registers the 16 minirootfs base packages, so
# apk had to fetch the whole dependency tree over SIM data).
# apk remains only as a fallback (mirrors + DNS fix + real error
# detail shown in the panel). Then it configures and
# bootstraps Tor, falls back to obfs4 bridges when direct bootstrap
# is blocked/stuck, supervises Tor (auto-restart with backoff,
# bootstrap watchdog, periodic health check), auto-rotates the exit
# IP every 5 minutes by default (NEWNYM + verify, retry x5), and
# serves a polished panel + JSON API on 127.0.0.1:4110.
# privoxy (127.0.0.1:8119) forwards via SOCKS5t (remote DNS, no
# local DNS leak for proxied traffic). Tor SOCKS 127.0.0.1:9052,
# control 127.0.0.1:9053 with cookie auth generated on device.
# Localhost-only listeners, no traffic logging, no credentials here.
# Shizuku system proxy + data-cycle live in MainActivity (Java
# bridge); this backend never touches Android settings itself.
import json, os, re, secrets, shutil, signal, socket, ssl
import subprocess, tarfile
import threading, time
import urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "3.46"
PORT = int(os.environ.get("CYBER_IP_PORT", "4110"))
PRIVOXY_PORT = int(os.environ.get("CYBER_PRIVOXY_PORT", "8119"))
SOCKS_PORT = int(os.environ.get("CYBER_TOR_SOCKS", "9052"))
CONTROL_PORT = int(os.environ.get("CYBER_TOR_CONTROL", "9053"))
BASE = os.environ.get("CYBER_IP_HOME", "/root/.ip-changer")
STATE_FILE = os.environ.get("CYBER_IP_STATE", "/root/.ip-changer-state.json")
BRIDGE_FILE = os.environ.get("CYBER_IP_BRIDGES", "/root/.ip-changer-bridges.txt")
APPINTERNAL_FILE = "/root/.ip-changer-appinternal"
TOR_BIN = os.environ.get("CYBER_TOR_BIN", "tor")
PRIVOXY_BIN = os.environ.get("CYBER_PRIVOXY_BIN", "privoxy")
# 3.44 bundled binaries: Java copies assets/tor-bundle.tar.gz into
# the Alpine rootfs at usr/local/share/cyber/ before starting this
# backend; extraction target is the rootfs root (PREFIX="" on the
# phone, a temp dir in tests via CYBER_TOR_PREFIX).
BUNDLE_ID = ("3.44-tor0.4.9.18-privoxy3.0.34-lyrebird0.6.1-"
             "libseccomp2.6.2")
PREFIX = os.environ.get("CYBER_TOR_PREFIX", "")
BUNDLE_PATHS = [p for p in (
    os.environ.get("CYBER_TOR_BUNDLE", ""),
    "/usr/local/share/cyber/tor-bundle.tar.gz",
    os.path.join(PREFIX, "usr/local/share/cyber/tor-bundle.tar.gz")
    if PREFIX else "",
    "/root/tor-bundle.tar.gz") if p]
APK_MIRRORS = ("https://dl-cdn.alpinelinux.org/alpine",
               "http://dl-cdn.alpinelinux.org/alpine",
               "https://mirror.leaseweb.com/alpine")
# Public Tor Browser default obfs4 bridges (config text only),
# fetched from bridges.torproject.org/moat circumvention/builtin
# 2026-12-24. At runtime the builtin list is refreshed first when
# reachable; these are only the offline fallback. A user file
# BRIDGE_FILE (one bridge line per line) overrides both.
FALLBACK_BRIDGES = [
    "obfs4 45.145.95.6:27015 C5B7CD6946FF10C5B3E89691A7D3F2C122D2117C cert=TD7PbUO0/0k6xYHMPW3vJxICfkMZNdkRrb63Zhl5j9dW3iRGiCx0A7mPhe5T2EDzQ35+Zw iat-mode=0",
    "obfs4 209.148.46.65:443 74FAD13168806246602538555B5521A0383A1875 cert=ssH+9rP8dG2NLDN2XuFw63hIO/9MNNinLmxQDpVa+7kTOa9/m+tGWT1SmSYpQ9uTBGa6Hw iat-mode=0",
    "obfs4 146.57.248.225:22 10A6CD36A537FCE513A322361547444B393989F0 cert=K1gDtDAIcUfeLqbstggjIw2rtgIKqdIhUlHp82XRqNSq/mtAjp1BIC9vHKJ2FAEpGssTPw iat-mode=0",
    "obfs4 51.222.13.177:80 5EDAC3B810E12B01F6FD8050D2FD3E277B289A08 cert=2uplIpLQ0q9+0qMFrK5pkaYRDOe460LL9WHBvatgkuRr/SL31wBOEupaMMJ6koRE6Ld0ew iat-mode=0",
]
IP_URLS = ("https://api.ipify.org", "https://check.torproject.org/api/ip",
           "http://api.ipify.org")
NEWNYM_MIN_GAP = 10.0          # Tor control rate limit (seconds)
BOOTSTRAP_TIMEOUT = 120        # direct, then bridges, then honest error
HEALTH_EVERY = 120             # privoxy IP/latency check (SIM-light)
RACE_N = 5                     # SOCKS identities raced in parallel
RACE_TIMEOUT = 8.0             # per-identity cap, seconds
RACE_HOST = "api.ipify.org"    # tiny HTTPS reply: latency + exit IP

_lock = threading.Lock()
S = {  # live status (persisted subset marked in save_state)
    "state": "off",            # off|installing|starting|bootstrapping|
                               # connected|rotating|stopping|error
    "enabled": False,          # master switch (persisted)
    "bootstrap": 0,
    "installPct": None, "installNote": "",
    "exitIp": "", "prevIp": "", "directIp": "", "country": "",
    "latencyMs": None, "fastestMs": None, "racing": False,
    "raceInfo": "", "bridgeMode": "direct",  # direct|obfs4
    "error": "",               # error code, panel translates
    "errorDetail": "",         # REAL last log lines (panel <details>)
    "bundle": "",              # bundled|apk|"" how tor was installed
    "attempt": 0, "restarts": 0,
    "autoRotateMin": 5,        # default ON, 5 min (persisted)
    "appInternal": True,       # route agents via Tor (persisted)
    # 3.46: global/system proxy DEFAULT OFF. 3.45 default ON broke
    # his other apps (global HTTP proxy -> slow/dead privoxy, apps
    # mishandling it, QUIC/UDP). Tor routes Cyber Yousf itself;
    # all-phone proxy is manual opt-in only.
    "systemProxy": False,      # want Shizuku proxy (persisted)
    "sysProxyMigrated346": False,
    "lastRotation": None,      # {ts,ok,old,new,attempts,auto}
    # 3.46: REAL traffic verification (curl with the exact proxy
    # env agents get). trafficOk True only when that IP is the Tor
    # exit and not the real IP; False = bypass detected.
    "trafficIp": "", "trafficOk": None, "trafficAt": 0,
    "connectedAt": 0, "nextRotateAt": 0,
    "log": [],                 # last changes, newest first (persisted)
}
_tor = {"proc": None}
_privoxy = {"proc": None}
_last_newnym = [0.0]
_country_cache = {}
_busy = threading.Lock()       # one start/stop/rotate at a time
_identity = [None]             # chosen SOCKS identity (user, pass)
_identity_gen = [0]


def now():
    return int(time.time())


def save_state():
    try:
        d = {k: S[k] for k in ("enabled", "autoRotateMin", "appInternal",
                               "systemProxy", "sysProxyMigrated346",
                               "exitIp", "prevIp",
                               "fastestMs",
                               "lastRotation", "log", "bridgeMode",
                               "errorDetail", "bundle")}
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass
    try:  # agent routing flag read by claude-chat.py / MainActivity
        with open(APPINTERNAL_FILE, "w") as f:
            f.write("1" if (S["enabled"] and S["appInternal"]) else "0")
    except Exception:
        pass


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            d = json.load(f)
        for k in ("enabled", "autoRotateMin", "appInternal",
                  "systemProxy", "sysProxyMigrated346",
                  "exitIp", "prevIp", "fastestMs",
                  "lastRotation",
                  "log", "bridgeMode", "errorDetail", "bundle"):
            if k in d:
                S[k] = d[k]
    except Exception:
        pass
    # 3.46 migration: a systemProxy=True persisted by 3.45 was the
    # old DEFAULT, not his choice, and it broke his other apps.
    # Force it OFF once; Java clears the stale global proxy so
    # other apps recover immediately. A manual enable after this
    # migration persists normally.
    if not S.get("sysProxyMigrated346"):
        S["systemProxy"] = False
        S["sysProxyMigrated346"] = True


def log_event(event, old="", new="", ok=True, note=""):
    with _lock:
        S["log"] = ([{"ts": now(), "event": event, "old": old,
                      "new": new, "ok": bool(ok), "note": note}]
                    + S["log"])[:30]
    save_state()


def set_state(state, error="", detail=None):
    with _lock:
        S["state"] = state
        S["error"] = error
        if detail is not None:
            S["errorDetail"] = detail[-4000:]


def tail_lines(path, n=20):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()[-16384:].strip().splitlines()[-n:]
    except Exception:
        return []


def tor_error_detail():
    """Real tor/privoxy log tails for the panel (never generic)."""
    lines = []
    for label, path in (
            ("tor", os.path.join(BASE, "tor", "tor.log")),
            ("tor-stdout", os.path.join(BASE, "tor-stdout.log")),
            ("privoxy-stdout", os.path.join(BASE, "privoxy-stdout.log"))):
        tail = tail_lines(path, 12)
        if tail:
            lines.append("== %s (%s) ==" % (label, path))
            lines.extend(tail)
    return "\n".join(lines[-24:])


# ---------- config generation (pure, unit-tested) ----------
def torrc_text(data_dir, bridge_lines=(), transport_bin="",
               max_dirtiness=600):
    lines = [
        "SocksPort 127.0.0.1:%d IsolateSOCKSAuth" % SOCKS_PORT,
        "ControlPort 127.0.0.1:%d" % CONTROL_PORT,
        "CookieAuthentication 1",
        "CookieAuthFile %s/control_auth_cookie" % data_dir,
        "DataDirectory %s" % data_dir,
        "Log notice file %s/tor.log" % data_dir,
        "ClientOnly 1",
        "AvoidDiskWrites 1",
        "SafeLogging 1",
        "CircuitBuildTimeout 25",
        "LearnCircuitBuildTimeout 1",
        "MaxClientCircuitsPending 64",
        "NewCircuitPeriod 30",
        "MaxCircuitDirtiness %d" % max(60, int(max_dirtiness)),
        "NumEntryGuards 3",
    ]
    if bridge_lines:
        lines.append("UseBridges 1")
        if transport_bin:
            lines.append("ClientTransportPlugin obfs4 exec %s"
                         % transport_bin)
        for b in bridge_lines:
            lines.append("Bridge " + b.strip())
    return "\n".join(lines) + "\n"


def privoxy_text(identity=None):
    # forward-socks5t = SOCKS5 with remote DNS (no local DNS leak).
    # identity=(user,pass) pins privoxy to the fastest raced circuit
    # (Tor IsolateSOCKSAuth: one SOCKS auth pair = one circuit).
    auth = ("%s:%s@" % identity) if identity else ""
    return "\n".join([
        "listen-address 127.0.0.1:%d" % PRIVOXY_PORT,
        "forward-socks5t / %s127.0.0.1:%d ." % (auth, SOCKS_PORT),
        # 3.46: localhost DIRECT (listed after the socks rule;
        # privoxy uses the last matching forward). Local agent
        # endpoints (FCC/OpenCode/bridge/chat) must never enter
        # Tor, even from clients that ignore no_proxy.
        "forward 127.0.0.1 .",
        "forward localhost .",
        "forward ::1 .",
        "toggle 1",
        "enable-remote-toggle 0",
        "enable-edit-actions 0",
        "enable-remote-http-toggle 0",
        "accept-intercepted-requests 0",
        "logfile %s/privoxy.log" % BASE,
        "debug 0",
        "max-client-connections 256",
        "keep-alive-timeout 15",
        "socket-timeout 60",
    ]) + "\n"


def parse_bootstrap(log_text):
    """Last 'Bootstrapped NN%' in tor log text, else None."""
    pct = None
    for m in re.finditer(r"Bootstrapped (\d+)%", log_text or ""):
        pct = int(m.group(1))
    return pct


def valid_bridge(line):
    return bool(re.match(
        r"^(obfs4|webtunnel|snowflake)\s+\S+:\d+\s+[0-9A-Fa-f]{40}\b",
        (line or "").strip()))


# ---------- network helpers ----------
def _opener(via_proxy):
    if via_proxy:
        h = urllib.request.ProxyHandler(
            {"http": "http://127.0.0.1:%d" % PRIVOXY_PORT,
             "https": "http://127.0.0.1:%d" % PRIVOXY_PORT})
    else:
        h = urllib.request.ProxyHandler({})  # direct, ignore env
    return urllib.request.build_opener(h)


def fetch_ip(via_proxy, timeout=25):
    """(ip, latency_ms) or (None, None). Tries IP_URLS in order."""
    opener = _opener(via_proxy)
    for url in IP_URLS:
        t0 = time.time()
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "CyberYousf-IP/3.46"})
            with opener.open(req, timeout=timeout) as r:
                body = r.read(4096).decode("utf-8", "ignore")
            m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", body)
            if m:
                return m.group(1), int((time.time() - t0) * 1000)
        except Exception:
            continue
    return None, None


def fetch_country(ip):
    """Country of the EXIT ip only; fail silently. Cached."""
    if not ip:
        return ""
    if ip in _country_cache:
        return _country_cache[ip]
    country = ""
    try:
        req = urllib.request.Request(
            "https://ipwho.is/%s?fields=country" % ip,
            headers={"User-Agent": "CyberYousf-IP/3.46"})
        with _opener(True).open(req, timeout=15) as r:
            country = (json.load(r).get("country") or "").strip()
    except Exception:
        country = ""
    _country_cache[ip] = country
    return country


def refresh_exit_ip():
    ip, lat = fetch_ip(True)
    if ip:
        with _lock:
            if S["exitIp"] and S["exitIp"] != ip:
                S["prevIp"] = S["exitIp"]
            S["exitIp"] = ip
            S["latencyMs"] = lat
        country = fetch_country(ip)
        with _lock:
            S["country"] = country
        save_state()
    return ip


def refresh_direct_ip():
    ip, _ = fetch_ip(False, timeout=15)
    if ip:
        with _lock:
            S["directIp"] = ip
    return ip


def agent_proxy_env(base=None):
    """The EXACT proxy env OpenCode/Claude/bash children receive
    (MainActivity prootBuilder + claude-chat _apply_ip_env)."""
    env = dict(os.environ if base is None else base)
    for k in list(env):
        if "proxy" in k.lower():
            env.pop(k, None)
    px = "http://127.0.0.1:%d" % PRIVOXY_PORT
    for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        env[k] = px
    env["all_proxy"] = "socks5h://127.0.0.1:%d" % SOCKS_PORT
    env["ALL_PROXY"] = env["all_proxy"]
    env["no_proxy"] = "127.0.0.1,localhost"
    env["NO_PROXY"] = "127.0.0.1,localhost"
    return env


def traffic_ip_via_agent_env(timeout=25, _run=None):
    """IP seen by a REAL child process using only the agent proxy
    env (curl if present, else python urllib honouring env).
    This is the route OpenCode bash / Claude bash actually take;
    panel exitIp alone proved nothing on the phone (3.45)."""
    env = agent_proxy_env()
    run = _run or subprocess.run
    curl = shutil.which("curl")
    for url in IP_URLS:
        try:
            if curl:
                cmd = [curl, "-s", "-m", str(timeout), url]
            else:
                cmd = ["python3", "-c",
                       "import sys,urllib.request;"
                       "sys.stdout.write(urllib.request.urlopen("
                       "sys.argv[1],timeout=%d).read().decode("
                       "'utf-8','ignore'))" % timeout, url]
            r = run(cmd, env=env, capture_output=True, text=True,
                    timeout=timeout + 10)
            m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b",
                          getattr(r, "stdout", "") or "")
            if m:
                return m.group(1)
        except Exception:
            continue
    return None


def verify_traffic(_fetch=None):
    """Compare agent-route IP vs Tor exit vs real IP.
    Returns True (routed), False (bypass/direct), None (unknown:
    check itself failed, never claim either way)."""
    fetch = _fetch or traffic_ip_via_agent_env
    ip = fetch()
    if ip and not S["directIp"]:
        refresh_direct_ip()
    with _lock:
        exit_ip = S["exitIp"]
        direct_ip = S["directIp"]
        S["trafficAt"] = now()
        if ip:
            S["trafficIp"] = ip
    if not ip or not direct_ip:
        with _lock:
            S["trafficOk"] = None
        return None
    # Routed = agent-route IP is NOT the real IP. Exact equality
    # with the last panel exit is too strict: exit relays carry
    # several IPs and circuits rebuild (live test .18 -> .143 on
    # the same pinned privoxy identity). Update panel exit to the
    # current truth; bypass is traffic == real direct IP.
    ok = ip != direct_ip
    with _lock:
        S["trafficOk"] = ok
        if ok and ip != exit_ip:
            if exit_ip:
                S["prevIp"] = exit_ip
            S["exitIp"] = ip
    if not ok:
        log_event("traffic_bypass", direct_ip, ip, False,
                  "agent traffic equals real IP, Tor exit was "
                  + (exit_ip or "?"))
    save_state()
    return ok


def verify_traffic_async():
    threading.Thread(target=lambda: verify_traffic(),
                     daemon=True).start()



# ---------- fastest circuit race (3.45) ----------
def _socks5_https_ip(identity, timeout=RACE_TIMEOUT, host=RACE_HOST):
    """One tiny HTTPS GET through Tor SOCKS with this identity.
    Returns (exit_ip, latency_ms) or (None, None). IsolateSOCKSAuth
    gives each (user,pass) pair its own circuit, so racing 5 pairs
    races 5 circuits; the winner is pinned in privoxy."""
    t0 = time.time()
    def left():
        return max(0.5, timeout - (time.time() - t0))
    user, pw = identity
    raw = socket.create_connection(("127.0.0.1", SOCKS_PORT),
                                   timeout=left())
    try:
        raw.settimeout(left())
        raw.sendall(b"\x05\x02\x00\x02")  # no-auth or user/pass
        resp = raw.recv(2)
        if len(resp) < 2 or resp[0] != 5:
            return None, None
        if resp[1] == 2:
            ub, pb = user.encode(), pw.encode()
            raw.sendall(b"\x01" + bytes([len(ub)]) + ub
                        + bytes([len(pb)]) + pb)
            resp = raw.recv(2)
            if len(resp) < 2 or resp[1] != 0:
                return None, None
        elif resp[1] != 0:
            return None, None
        hb = host.encode()
        raw.sendall(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb
                    + (443).to_bytes(2, "big"))
        head = raw.recv(4)
        if len(head) < 4 or head[1] != 0:
            return None, None
        atyp = head[3]
        if atyp == 1:
            raw.recv(4)
        elif atyp == 3:
            n = raw.recv(1)
            if n:
                raw.recv(n[0])
        elif atyp == 4:
            raw.recv(16)
        raw.recv(2)  # bound port
        raw.settimeout(left())
        ctx = ssl.create_default_context()
        with ctx.wrap_socket(raw, server_hostname=host) as tls:
            raw = None
            tls.settimeout(left())
            tls.sendall(("GET / HTTP/1.1\r\nHost: %s\r\n"
                         "User-Agent: CyberYousf-IP/3.45\r\n"
                         "Connection: close\r\n\r\n" % host).encode())
            body = b""
            while len(body) < 4096:
                chunk = tls.recv(1024)
                if not chunk:
                    break
                body += chunk
        m = re.search(rb"\b(\d{1,3}(?:\.\d{1,3}){3})\b", body)
        if m:
            return m.group(1).decode(), int((time.time() - t0) * 1000)
        return None, None
    except Exception:
        return None, None
    finally:
        if raw is not None:
            try:
                raw.close()
            except Exception:
                pass


def new_identities(n=RACE_N):
    _identity_gen[0] += 1
    gen = _identity_gen[0]
    tag = secrets.token_hex(3)
    return [("cyber%d-%d-%s" % (gen, i, tag),
             "cyber%d-%d-%s" % (gen, i, tag)) for i in range(n)]


def race_circuits(n=RACE_N, timeout=RACE_TIMEOUT, exclude_ip="",
                  _probe=None, _identities=None):
    """Race n fresh SOCKS identities in parallel. Returns
    (chosen_or_None, results). Chosen = fastest success, preferring
    an exit IP != exclude_ip (rotation). All-fail -> (None, results)
    and the caller keeps the current circuit: connectivity first."""
    probe = _probe or _socks5_https_ip
    identities = _identities or new_identities(n)
    results = [None] * len(identities)
    with _lock:
        S["racing"] = True
        S["raceInfo"] = "0/%d" % len(identities)
    def work(i, ident):
        try:
            ip, ms = probe(ident, timeout)
        except Exception:
            ip, ms = None, None
        results[i] = {"identity": ident, "ip": ip, "ms": ms,
                      "ok": bool(ip and ms is not None)}
        with _lock:
            done = sum(1 for r in results if r is not None)
            S["raceInfo"] = "%d/%d" % (done, len(identities))
    threads = [threading.Thread(target=work, args=(i, ident),
                                 daemon=True)
               for i, ident in enumerate(identities)]
    for t in threads:
        t.start()
    deadline = time.time() + timeout + 2
    for t in threads:
        t.join(max(0.1, deadline - time.time()))
    with _lock:
        S["racing"] = False
    done = [r for r in results if r is not None]
    ok = sorted([r for r in done if r["ok"]], key=lambda r: r["ms"])
    if not ok:
        return None, done
    if exclude_ip:
        fresh = [r for r in ok if r["ip"] != exclude_ip]
        if fresh:
            return fresh[0], done
        return None, done  # all same exit: caller retries NEWNYM
    return ok[0], done


def should_rerace(latency_ms, fastest_ms):
    """Degraded badly: >4s absolute, or >2.5x the chosen fastest."""
    if not latency_ms:
        return False
    return latency_ms > 4000 or bool(
        fastest_ms and latency_ms > 2.5 * fastest_ms)


def apply_identity(identity):
    """Pin privoxy to identity: rewrite conf, restart privoxy fast
    on the SAME port (system proxy never points elsewhere), wait
    until it listens again. On failure restore the old conf and
    respawn, so a dead privoxy is never left behind."""
    conf = os.path.join(BASE, "privoxy.conf")
    try:
        with open(conf, encoding="utf-8") as f:
            old_text = f.read()
    except Exception:
        old_text = privoxy_text(_identity[0])
    with open(conf, "w") as f:
        f.write(privoxy_text(identity))
    if restart_privoxy():
        _identity[0] = identity
        return True
    with open(conf, "w") as f:
        f.write(old_text)
    restart_privoxy()
    return False


def restart_privoxy():
    kill_proc(_privoxy)
    deadline = time.time() + 3
    while time.time() < deadline and _port_open(PRIVOXY_PORT):
        time.sleep(0.1)
    try:
        env = _clean_env()
        plog = open(os.path.join(BASE, "privoxy-stdout.log"), "ab")
        _privoxy["proc"] = subprocess.Popen(
            [privoxy_bin(), "--no-daemon",
             os.path.join(BASE, "privoxy.conf")],
            stdout=plog, stderr=subprocess.STDOUT, env=env,
            start_new_session=True)
        _write_pid("privoxy", _privoxy["proc"].pid)
    except Exception:
        return False
    deadline = time.time() + 6
    while time.time() < deadline:
        if _privoxy["proc"].poll() is not None:
            return False
        if _port_open(PRIVOXY_PORT):
            return True
        time.sleep(0.15)
    return False


def _port_open(port, timeout=0.4):
    try:
        with socket.create_connection(("127.0.0.1", port),
                                      timeout=timeout):
            return True
    except Exception:
        return False


def _write_pid(name, pid):
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(os.path.join(BASE, name + ".pid"), "w") as f:
            f.write(str(int(pid)))
    except Exception:
        pass


def _read_pid(name):
    try:
        with open(os.path.join(BASE, name + ".pid")) as f:
            return int(f.read().strip())
    except Exception:
        return None


def _pid_alive(pid):
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _proc_cmdline(pid):
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return f.read().replace(b"\x00", b" ").decode(
                "utf-8", "ignore")
    except Exception:
        return ""


def kill_stale(needles, pid_names=()):
    """Kill leftover tor/privoxy/backend from a previous version.
    Matches pidfiles first, then /proc cmdlines containing a needle.
    Never kills ourselves or our parent shell. Best-effort, quiet."""
    me = os.getpid()
    victims = set()
    for name in pid_names:
        pid = _read_pid(name)
        if pid and pid != me and _pid_alive(pid):
            victims.add(pid)
    try:
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            pid = int(entry)
            if pid == me or pid == os.getppid():
                continue
            cmd = _proc_cmdline(pid)
            if cmd and any(n in cmd for n in needles):
                victims.add(pid)
    except Exception:
        pass
    for pid in victims:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    if victims:
        deadline = time.time() + 4
        while time.time() < deadline and any(
                _pid_alive(p) for p in victims):
            time.sleep(0.2)
        for pid in victims:
            if _pid_alive(pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except Exception:
                    pass
    return sorted(victims)


# ---------- Tor control ----------
def control_cmd(cmd, timeout=10):
    cookie_path = os.path.join(BASE, "tor", "control_auth_cookie")
    with open(cookie_path, "rb") as f:
        cookie = f.read().hex()
    with socket.create_connection(("127.0.0.1", CONTROL_PORT),
                                  timeout=timeout) as s:
        f = s.makefile("rwb", buffering=0)
        f.write(("AUTHENTICATE %s\r\n" % cookie).encode())
        resp = f.readline().decode("utf-8", "ignore")
        if not resp.startswith("250"):
            raise IOError("control auth failed")
        f.write((cmd + "\r\n").encode())
        resp = f.readline().decode("utf-8", "ignore")
        f.write(b"QUIT\r\n")
        return resp


def signal_newnym(wait_rate_limit=True):
    gap = NEWNYM_MIN_GAP - (time.time() - _last_newnym[0])
    if wait_rate_limit and gap > 0:
        time.sleep(gap)
    resp = control_cmd("SIGNAL NEWNYM")
    _last_newnym[0] = time.time()
    if not resp.startswith("250"):
        raise IOError("NEWNYM refused: " + resp.strip()[:80])


def rotate_ip(auto=False, max_attempts=5, _newnym=None, _fetch=None,
              _sleep=None, _race=None, _apply=None):
    """NEWNYM + fastest-circuit race; exit IP must change, retry x5
    (NEWNYM 10s rate limit respected by signal_newnym). The chosen
    circuit is both a NEW exit and the fastest of the raced set.
    Race all-fail -> keep current circuit, verify via privoxy.
    Test seams: _newnym/_fetch/_sleep/_race/_apply."""
    newnym = _newnym or signal_newnym
    fetch = _fetch or (lambda: fetch_ip(True))
    sleep = _sleep or time.sleep
    race = _race or (lambda exclude: race_circuits(exclude_ip=exclude))
    apply_id = _apply or apply_identity
    old = S["exitIp"]
    if not old:
        old, _ = fetch()
    result = {"ts": now(), "ok": False, "old": old or "", "new": "",
              "attempts": 0, "auto": bool(auto), "fastestMs": None}
    set_state("rotating")
    last_fastest = None
    try:
        for attempt in range(1, max_attempts + 1):
            result["attempts"] = attempt
            with _lock:
                S["attempt"] = attempt
            newnym()
            sleep(1)  # race probes build the new circuits themselves
            chosen, results = race(old or "")
            ok_res = [r for r in results if r.get("ok")]
            if ok_res:
                last_fastest = min(ok_res, key=lambda r: r["ms"])
            if chosen and chosen["ip"] != old:
                if apply_id(chosen["identity"]):
                    ip, lat = fetch()
                    ip = ip or chosen["ip"]
                    if ip != old:
                        with _lock:
                            S["prevIp"] = old or S["prevIp"]
                            S["exitIp"] = ip
                            S["latencyMs"] = lat or chosen["ms"]
                            S["fastestMs"] = chosen["ms"]
                        result.update(ok=True, new=ip,
                                      fastestMs=chosen["ms"])
                        break
                    result["new"] = ip  # same exit; keep trying
                else:
                    result["new"] = chosen["ip"]
                continue
            if chosen is None and ok_res:
                # every raced circuit exits at the old IP: retry
                result["new"] = old or ""
                continue
            # race all-fail: fall back to plain NEWNYM verification,
            # current circuit/privoxy untouched (connectivity first)
            ip, lat = fetch()
            if ip and ip != old:
                with _lock:
                    S["prevIp"] = old or S["prevIp"]
                    S["exitIp"] = ip
                    S["latencyMs"] = lat
                result.update(ok=True, new=ip)
                break
            if ip:
                result["new"] = ip
        if not result["ok"] and last_fastest is not None:
            # IP would not change, but still pin the fastest circuit
            # found so traffic is as fast as tested (honest ok=False).
            if apply_id(last_fastest["identity"]):
                with _lock:
                    S["fastestMs"] = last_fastest["ms"]
                    S["exitIp"] = last_fastest["ip"] or S["exitIp"]
                result["fastestMs"] = last_fastest["ms"]
                result["new"] = last_fastest["ip"]
        if result["ok"]:
            with _lock:
                S["country"] = ""
            country = fetch_country(result["new"])
            with _lock:
                S["country"] = country
    except Exception as e:
        result["error"] = str(e)[:120]
    with _lock:
        S["lastRotation"] = result
        S["attempt"] = 0
        S["racing"] = False
        if S["autoRotateMin"]:
            S["nextRotateAt"] = now() + int(S["autoRotateMin"]) * 60
    set_state("connected" if S["enabled"] else "off")
    if S["enabled"]:
        verify_traffic_async()  # 3.46: rotation keeps routing
    log_event("rotate", result["old"], result["new"], result["ok"],
              "auto" if auto else "manual")
    save_state()
    return result


# ---------- install: bundled first (zero download), apk fallback ----------
def _prefix_path(rel):
    return os.path.join(PREFIX, rel) if PREFIX else "/" + rel


def bin_path(env_bin, name, *rels):
    """Resolve a binary: explicit env override, bundled location
    under PREFIX, then PATH."""
    if env_bin and env_bin != name:
        return env_bin
    for rel in rels:
        p = _prefix_path(rel)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    if PREFIX:
        # isolated prefix (tests): never fall back to host PATH,
        # a host tor must not mask a missing bundled tor
        return _prefix_path(rels[0])
    return shutil.which(name) or _prefix_path(rels[0])


def tor_bin():
    return bin_path(TOR_BIN, "tor", "usr/bin/tor")


def privoxy_bin():
    return bin_path(PRIVOXY_BIN, "privoxy", "usr/sbin/privoxy",
                    "usr/bin/privoxy")


def installed():
    return all(os.path.isfile(p) and os.access(p, os.X_OK)
               for p in (tor_bin(), privoxy_bin()))


def transport_bin():
    for name in ("obfs4proxy", "lyrebird"):
        p = bin_path(name, name, "usr/bin/" + name)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return ""


def _clean_env():
    env = dict(os.environ)
    for k in list(env):
        if "proxy" in k.lower():
            env.pop(k, None)  # install/verify direct, never via Tor
    env["no_proxy"] = "127.0.0.1,localhost"
    env["NO_PROXY"] = "127.0.0.1,localhost"
    return env


def verify_binaries():
    """Run tor/privoxy --version. (ok, detail_lines). This is the
    proof the bundled aarch64 binaries + rootfs libraries actually
    load on this device; failure detail is shown in the panel."""
    lines, ok = [], True
    for label, path, needle in (("tor", tor_bin(), "tor version"),
                                ("privoxy", privoxy_bin(),
                                 "privoxy version")):
        try:
            r = subprocess.run([path, "--version"], capture_output=True,
                               text=True, timeout=20, env=_clean_env())
            out = (r.stdout + r.stderr).strip().splitlines()
            lines.append("%s --version rc=%s: %s"
                         % (label, r.returncode,
                            out[0] if out else "(no output)"))
            if r.returncode != 0 or needle not in " ".join(out).lower():
                ok = False
                lines.extend(out[1:6])
        except Exception as e:
            ok = False
            lines.append("%s --version failed: %s" % (label, e))
    return ok, lines


def _marker_path():
    return _prefix_path("usr/share/cyber-tor/installed-id")


def bundle_marker_ok():
    try:
        with open(_marker_path(), encoding="utf-8") as f:
            return f.read().strip() == BUNDLE_ID
    except Exception:
        return False


_BUNDLE_ALLOWED = ("usr/bin/", "usr/sbin/", "usr/lib/",
                   "usr/share/cyber-tor/")


def extract_bundle():
    """Extract tor-bundle.tar.gz into the rootfs. Idempotent and
    safe: only allow-listed paths, no absolute/.. members, symlinks
    must point at a plain basename in the same directory. Files go
    to a staging dir first and are moved into place only after the
    whole archive validated, so a corrupt bundle never leaves a
    half-installed tor. Returns (ok, detail_lines)."""
    lines = []
    bundle = next((p for p in BUNDLE_PATHS if os.path.isfile(p)), "")
    if not bundle:
        return False, ["tor-bundle.tar.gz not found in: "
                       + ", ".join(BUNDLE_PATHS)]
    lines.append("bundle: %s (%d bytes)"
                 % (bundle, os.path.getsize(bundle)))
    stage = os.path.join(BASE, "bundle-stage")
    try:
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage, exist_ok=True)
        with tarfile.open(bundle, "r:gz") as tf:
            members = tf.getmembers()
            total = sum(m.size for m in members if m.isfile()) or 1
            # validate manifest first
            manifest = None
            for m in members:
                if m.name == "usr/share/cyber-tor/bundle.json":
                    manifest = json.load(tf.extractfile(m))
            if not manifest or manifest.get("bundleId") != BUNDLE_ID:
                return False, lines + [
                    "bundle.json bundleId mismatch: %r (want %r)"
                    % ((manifest or {}).get("bundleId"), BUNDLE_ID)]
            done = 0
            for m in members:
                name = m.name.strip("/")
                if (name.startswith("/") or ".." in name.split("/")
                        or not name.startswith(_BUNDLE_ALLOWED)):
                    return False, lines + ["refusing bundle member: "
                                           + m.name]
                dest = os.path.join(stage, name)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                if m.issym():
                    if "/" in m.linkname or m.linkname in ("", ".", ".."):
                        return False, lines + [
                            "refusing bundle symlink: %s -> %s"
                            % (name, m.linkname)]
                    if os.path.lexists(dest):
                        os.remove(dest)
                    os.symlink(m.linkname, dest)
                elif m.isfile():
                    src = tf.extractfile(m)
                    with open(dest, "wb") as f:
                        shutil.copyfileobj(src, f, 1 << 20)
                    os.chmod(dest, 0o644 if name.endswith(".json")
                             else 0o755)
                    done += m.size
                    with _lock:
                        S["installPct"] = 5 + int(85 * done / total)
                else:
                    return False, lines + ["refusing bundle member "
                                           "type: " + m.name]
        # move staged files into place (same filesystem as rootfs
        # on the phone for usr/*; BASE staging may differ, so copy)
        for dirpath, _dirs, files in os.walk(stage):
            for fn in files:
                src = os.path.join(dirpath, fn)
                rel = os.path.relpath(src, stage)
                dest = _prefix_path(rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                if os.path.islink(src):
                    if os.path.lexists(dest):
                        os.remove(dest)
                    os.symlink(os.readlink(src), dest)
                else:
                    tmp = dest + ".tmp-cyber"
                    shutil.copyfile(src, tmp)
                    os.chmod(tmp, 0o644 if rel.endswith(".json")
                             else 0o755)
                    os.replace(tmp, dest)
                lines.append("installed " + rel)
        shutil.rmtree(stage, ignore_errors=True)
        return True, lines
    except Exception as e:
        shutil.rmtree(stage, ignore_errors=True)
        return False, lines + ["bundle extract failed: %r" % (e,)]


def ensure_bundle():
    """Bundled install path. True only when tor+privoxy+transport
    are present AND actually run. Re-extracts when the marker is
    missing/stale or verification fails (self-healing)."""
    set_state("installing")
    with _lock:
        S["installNote"] = "bundle"
        if S["installPct"] is None:
            S["installPct"] = 0
    detail = []
    if bundle_marker_ok() and installed() and transport_bin():
        ok, vlines = verify_binaries()
        detail.extend(vlines)
        if ok:
            with _lock:
                S["bundle"] = "bundled"
                S["installPct"] = 100
            return True
        detail.append("bundled binaries present but do not run; "
                      "re-extracting")
    ok, elines = extract_bundle()
    detail.extend(elines)
    if not ok:
        with _lock:
            S["_installDetail"] = detail
        return False
    if not (installed() and transport_bin()):
        detail.append("after extract: tor=%s privoxy=%s transport=%s"
                      % (tor_bin(), privoxy_bin(),
                         transport_bin() or "(missing)"))
        with _lock:
            S["_installDetail"] = detail
        return False
    ok, vlines = verify_binaries()
    detail.extend(vlines)
    if not ok:
        with _lock:
            S["_installDetail"] = detail
        return False
    try:
        os.makedirs(os.path.dirname(_marker_path()), exist_ok=True)
        with open(_marker_path(), "w", encoding="utf-8") as f:
            f.write(BUNDLE_ID + "\n")
    except Exception as e:
        detail.append("marker write failed: %r" % (e,))
    with _lock:
        S["bundle"] = "bundled"
        S["installPct"] = 100
        S["_installDetail"] = detail
    return True


def fix_resolv_conf():
    """apk fallback only: if Alpine has no nameserver (or the file
    is empty), write public resolvers so dl-cdn can resolve even
    when the carrier DNS is not visible inside proot."""
    path = _prefix_path("etc/resolv.conf")
    try:
        cur = ""
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="ignore") as f:
                cur = f.read()
        if re.search(r"(?m)^\s*nameserver\s+\S+", cur):
            return "resolv.conf ok: " + "; ".join(
                l.strip() for l in cur.splitlines()
                if "nameserver" in l)[:120]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("nameserver 1.1.1.1\nnameserver 8.8.8.8\n")
        return "resolv.conf had no nameserver; wrote 1.1.1.1/8.8.8.8"
    except Exception as e:
        return "resolv.conf fix failed: %r" % (e,)


def run_apk(args, note, timeout=420):
    """Run apk, capture the REAL output (last lines kept for the
    panel), parse progress %, hard deadline for slow SIM data,
    abort if the user switched Tor off meanwhile.
    Returns (rc, detail_lines)."""
    set_state("installing")
    with _lock:
        S["installNote"] = note
        S["installPct"] = 0
    lines = ["$ " + " ".join(args)]
    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True,
                             env=_clean_env())
    except Exception as e:
        return 127, lines + ["apk spawn failed: %r" % (e,)]
    deadline = time.time() + timeout
    try:
        for line in p.stdout:
            line = line.rstrip()
            if line:
                lines.append(line)
                lines = lines[-60:]
            m = re.search(r"\((\d+)/(\d+)\)", line)
            if m and int(m.group(2)):
                with _lock:
                    S["installPct"] = int(100 * int(m.group(1))
                                          / int(m.group(2)))
            if S["state"] == "off":
                p.kill()
                return 130, lines + ["aborted: switched off"]
            if time.time() > deadline:
                p.kill()
                return 124, lines + ["apk timeout after %ds" % timeout]
        rc = p.wait(timeout=max(1, int(deadline - time.time())))
    except Exception as e:
        try:
            p.kill()
        except Exception:
            pass
        return 1, lines + ["apk run failed: %r" % (e,)]
    lines.append("apk rc=%s" % rc)
    return rc, lines


def apk_add(packages, note, timeout=420):
    """Fallback download: try each Alpine mirror (https CDN, http
    CDN — apk still verifies package signatures — then a mirror),
    with backoff. Returns (ok, detail_lines)."""
    detail = [fix_resolv_conf()]
    if not shutil.which("apk"):
        return False, detail + ["apk not found in Alpine PATH"]
    os.makedirs(BASE, exist_ok=True)
    repos = os.path.join(BASE, "apk-repositories")
    for i, mirror in enumerate(APK_MIRRORS):
        if S["state"] == "off":
            return False, detail + ["aborted: switched off"]
        try:
            with open(repos, "w", encoding="utf-8") as f:
                f.write("%s/v3.22/main\n%s/v3.22/community\n"
                        % (mirror, mirror))
        except Exception:
            repos = None
        args = ["apk", "add", "--no-cache", "--timeout", "30"]
        if repos:
            args += ["--repositories-file", repos]
        args += list(packages)
        detail.append("== apk attempt %d/%d via %s =="
                      % (i + 1, len(APK_MIRRORS), mirror))
        rc, lines = run_apk(args, note, timeout=timeout)
        detail.extend(lines[-25:])
        if rc == 0:
            return True, detail
        if i + 1 < len(APK_MIRRORS):
            time.sleep(3 * (i + 1))
    return False, detail


def ensure_obfs4():
    """obfs4 transport: bundled lyrebird first, apk only as a
    fallback. Retried at bridge-fallback time."""
    if transport_bin():
        return True
    if S.get("bundle") != "apk" and ensure_bundle() \
            and transport_bin():
        return True
    ok, detail = apk_add(["lyrebird"], "obfs4", timeout=300)
    if not transport_bin():
        ok2, detail2 = apk_add(["obfs4proxy"], "obfs4", timeout=300)
        detail.extend(detail2)
    if transport_bin():
        return True
    with _lock:
        S["_installDetail"] = (S.get("_installDetail") or []) + detail
    return False


def ensure_installed():
    """First ON: bundled extraction (no network). Only if that
    fails AND no working tor/privoxy exists do we fall back to
    downloading with apk. Real failure detail is kept in
    S['errorDetail'] for the panel."""
    detail = []
    if ensure_bundle():
        log_event("install", ok=True, note="bundled " + BUNDLE_ID)
        save_state()
        return True
    with _lock:
        detail.extend(S.get("_installDetail") or [])
    if installed():
        ok, vlines = verify_binaries()
        detail.extend(vlines)
        if ok:
            # e.g. tor/privoxy already apk-installed by 3.43 and
            # the bundle file is missing: keep working, no download.
            with _lock:
                S["bundle"] = S["bundle"] or "apk"
                S["installPct"] = 100
            if not transport_bin():
                ensure_obfs4()
            log_event("install", ok=True, note="already installed")
            return True
    if not shutil.which("apk"):
        set_state("error", "no_apk",
                  detail="\n".join(detail[-24:]))
        log_event("install", ok=False, note="no apk, bundle failed")
        return False
    detail.append("bundle path failed; falling back to apk download")
    ok, alines = apk_add(["tor", "privoxy"], "tor+privoxy")
    detail.extend(alines)
    if ok and installed():
        vok, vlines = verify_binaries()
        detail.extend(vlines)
        if vok:
            with _lock:
                S["bundle"] = "apk"
                S["installPct"] = 100
            ensure_obfs4()
            log_event("install", ok=True,
                      note="apk fallback, obfs4=%s"
                           % bool(transport_bin()))
            save_state()
            return True
    set_state("error", "install_failed",
              detail="\n".join(detail[-24:]))
    log_event("install", ok=False, note="bundle+apk failed")
    return False


# ---------- bridges ----------
def bridge_lines():
    """User file > fresh Tor Project builtin list > embedded."""
    try:
        with open(BRIDGE_FILE, encoding="utf-8") as f:
            lines = [l.strip() for l in f
                     if valid_bridge(l) and l.strip().startswith("obfs4")]
        if lines:
            return lines[:8], "file"
    except Exception:
        pass
    try:
        req = urllib.request.Request(
            "https://bridges.torproject.org/moat/circumvention/builtin",
            data=b"{}", method="POST",
            headers={"Content-Type": "application/vnd.api+json",
                     "User-Agent": "CyberYousf-IP/3.45"})
        with _opener(False).open(req, timeout=20) as r:
            data = json.load(r)
        lines = [l for l in data.get("obfs4", []) if valid_bridge(l)]
        # builtin list repeats lines; dedupe, keep order
        seen, uniq = set(), []
        for l in lines:
            if l not in seen:
                seen.add(l)
                uniq.append(l)
        if uniq:
            return uniq[:8], "builtin"
    except Exception:
        pass
    return list(FALLBACK_BRIDGES), "embedded"


# ---------- process management ----------
def kill_proc(holder):
    p = holder.get("proc")
    holder["proc"] = None
    if p and p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


def tor_alive():
    p = _tor.get("proc")
    return bool(p and p.poll() is None)


def write_configs(use_bridges):
    os.makedirs(os.path.join(BASE, "tor"), exist_ok=True)
    lines, src = ([], "")
    if use_bridges:
        lines, src = bridge_lines()
    dirtiness = 600
    if S["autoRotateMin"]:
        dirtiness = max(60, int(S["autoRotateMin"]) * 60)
    with open(os.path.join(BASE, "torrc"), "w") as f:
        f.write(torrc_text(os.path.join(BASE, "tor"), lines,
                           transport_bin(), dirtiness))
    with open(os.path.join(BASE, "privoxy.conf"), "w") as f:
        f.write(privoxy_text(_identity[0]))
    return src


def spawn_tor_privoxy():
    # 3.45: a previous version's tor/privoxy may still hold
    # 9052/8119 after an upgrade (backend replaced, children kept
    # running). Kill only OUR stale pair before spawning fresh.
    kill_stale(("tor -f " + os.path.join(BASE, "torrc"),
                "privoxy --no-daemon " + os.path.join(BASE,
                                                      "privoxy.conf")),
               pid_names=("tor", "privoxy"))
    env = _clean_env()
    logf = open(os.path.join(BASE, "tor-stdout.log"), "ab")
    _tor["proc"] = subprocess.Popen(
        [tor_bin(), "-f", os.path.join(BASE, "torrc")],
        stdout=logf, stderr=subprocess.STDOUT, env=env,
        start_new_session=True)
    _write_pid("tor", _tor["proc"].pid)
    plog = open(os.path.join(BASE, "privoxy-stdout.log"), "ab")
    _privoxy["proc"] = subprocess.Popen(
        [privoxy_bin(), "--no-daemon",
         os.path.join(BASE, "privoxy.conf")],
        stdout=plog, stderr=subprocess.STDOUT, env=env,
        start_new_session=True)
    _write_pid("privoxy", _privoxy["proc"].pid)


def wait_bootstrap(timeout):
    """Poll tor log; True at 100%. Watchdog: stuck progress counts
    against the same deadline, caller restarts/falls back."""
    deadline = time.time() + timeout
    log_path = os.path.join(BASE, "tor", "tor.log")
    while time.time() < deadline:
        if not S["enabled"]:
            return False
        if not tor_alive():
            return False
        try:
            with open(log_path, encoding="utf-8", errors="ignore") as f:
                pct = parse_bootstrap(f.read()[-65536:])
        except Exception:
            pct = None
        if pct is not None:
            with _lock:
                S["bootstrap"] = pct
            if pct >= 100:
                return True
        time.sleep(1)
    return False


def start_tor(use_bridges, timeout=BOOTSTRAP_TIMEOUT):
    kill_proc(_privoxy)
    kill_proc(_tor)
    src = write_configs(use_bridges)
    with _lock:
        S["bridgeMode"] = "obfs4" if use_bridges else "direct"
        S["bootstrap"] = 0
    set_state("bootstrapping")
    # fresh log so bootstrap % is this run only
    try:
        os.remove(os.path.join(BASE, "tor", "tor.log"))
    except Exception:
        pass
    try:
        spawn_tor_privoxy()
    except Exception as e:
        with _lock:
            S["errorDetail"] = ("spawn tor/privoxy failed: %r\n"
                                "tor=%s privoxy=%s"
                                % (e, tor_bin(), privoxy_bin()))
        return False
    ok = wait_bootstrap(timeout)
    if ok:
        # 3.45: every connect picks the fastest circuit: race 5
        # SOCKS identities, pin privoxy to the winner. All-fail
        # keeps the plain circuit (never break connectivity).
        try:
            chosen, _res = race_circuits()
            if chosen and apply_identity(chosen["identity"]):
                with _lock:
                    S["fastestMs"] = chosen["ms"]
                    S["exitIp"] = chosen["ip"]
        except Exception:
            pass
        ip = refresh_exit_ip()
        if ip:
            with _lock:
                S["connectedAt"] = now()
                if S["autoRotateMin"]:
                    S["nextRotateAt"] = now() + int(S["autoRotateMin"]) * 60
            set_state("connected")
            verify_traffic_async()  # 3.46: prove agent route
            log_event("connected", S["directIp"], ip, True,
                      S["bridgeMode"] + ("/" + src if src else ""))
            save_state()
            return True
        ok = False  # bootstrapped but no exit IP check passed
    return False


def master_on():
    """Full automatic flow. Runs in its own thread."""
    if not _busy.acquire(blocking=False):
        return
    try:
        with _lock:
            S["enabled"] = True
            S["error"] = ""
            S["errorDetail"] = ""
            S["installPct"] = None
        save_state()
        refresh_direct_ip()
        if not ensure_installed():
            with _lock:
                S["enabled"] = False
            save_state()
            return
        set_state("starting")
        if start_tor(False):
            return
        if not S["enabled"]:
            return
        # Direct blocked/stuck: automatic obfs4 bridge fallback.
        if ensure_obfs4():
            log_event("bridge_fallback", ok=True, note="direct failed")
            if start_tor(True):
                return
            if not S["enabled"]:
                return
            set_state("error", "bootstrap_failed_bridges",
                      detail=tor_error_detail())
        else:
            set_state("error", "bootstrap_failed_no_obfs4",
                      detail=tor_error_detail())
        kill_proc(_privoxy)
        kill_proc(_tor)
        with _lock:
            S["enabled"] = False
        log_event("connected", ok=False, note=S["error"])
        save_state()
    finally:
        _busy.release()


def master_off():
    if not _busy.acquire(blocking=False):
        # a start/rotate is running: flag off, it will stop itself;
        # still kill processes so no dead proxy is left behind
        with _lock:
            S["enabled"] = False
        kill_proc(_privoxy)
        kill_proc(_tor)
        set_state("off")
        save_state()
        return
    try:
        set_state("stopping")
        with _lock:
            S["enabled"] = False
            S["bootstrap"] = 0
            S["nextRotateAt"] = 0
        kill_proc(_privoxy)
        kill_proc(_tor)
        with _lock:
            S["trafficIp"] = ""
            S["trafficOk"] = None
        set_state("off")
        log_event("off", S["exitIp"], S["directIp"], True)
        save_state()
    finally:
        _busy.release()


# ---------- supervisor: death / stuck / health / auto-rotate ----------
def supervisor():
    backoff = 2
    last_health = 0
    health_fails = 0
    while True:
        time.sleep(5)
        try:
            if not S["enabled"] or S["state"] in (
                    "installing", "starting", "bootstrapping",
                    "rotating", "stopping"):
                continue
            if S["state"] == "connected" and not tor_alive():
                # Tor died while ON: restart fast; Java watchdog
                # clears the system proxy if we stay down.
                with _lock:
                    S["restarts"] += 1
                log_event("tor_died_restart", ok=False,
                          note="backoff %ss" % backoff)
                set_state("starting")
                time.sleep(backoff)
                backoff = min(30, backoff * 2)
                if not S["enabled"]:
                    continue
                if _busy.acquire(blocking=False):
                    try:
                        ok = start_tor(S["bridgeMode"] == "obfs4",
                                       timeout=90)
                        if not ok and S["bridgeMode"] != "obfs4" \
                                and transport_bin() and S["enabled"]:
                            ok = start_tor(True, timeout=90)
                        if ok:
                            backoff = 2
                        elif S["enabled"]:
                            set_state("error", "restart_failed",
                                      detail=tor_error_detail())
                            kill_proc(_privoxy)
                            kill_proc(_tor)
                            with _lock:
                                S["enabled"] = False
                            save_state()
                    finally:
                        _busy.release()
                continue
            if S["state"] == "connected":
                backoff = 2
                if S["autoRotateMin"] and S["nextRotateAt"] \
                        and now() >= S["nextRotateAt"]:
                    if _busy.acquire(blocking=False):
                        try:
                            rotate_ip(auto=True)
                        finally:
                            _busy.release()
                    continue
                if now() - last_health >= HEALTH_EVERY:
                    last_health = now()
                    ip, lat = fetch_ip(True, timeout=30)
                    if ip:
                        health_fails = 0
                        if verify_traffic() is False:
                            # bypass: privoxy identity may be stale;
                            # re-race + re-pin, then verify again.
                            try:
                                chosen, _r = race_circuits()
                                if chosen and apply_identity(
                                        chosen["identity"]):
                                    with _lock:
                                        S["exitIp"] = chosen["ip"]
                                        S["fastestMs"] = chosen["ms"]
                                    verify_traffic()
                            except Exception:
                                pass
                        with _lock:
                            S["exitIp"] = ip
                            S["latencyMs"] = lat
                            fastest = S["fastestMs"]
                        # Degraded badly (>2.5x chosen or >4s):
                        # re-race and pin the new fastest circuit.
                        if should_rerace(lat, fastest):
                            if _busy.acquire(blocking=False):
                                try:
                                    chosen, _r = race_circuits()
                                    if chosen and apply_identity(
                                            chosen["identity"]):
                                        with _lock:
                                            S["fastestMs"] = \
                                                chosen["ms"]
                                            S["exitIp"] = chosen["ip"]
                                            S["latencyMs"] = \
                                                chosen["ms"]
                                        log_event(
                                            "fastest_rerace", ip,
                                            chosen["ip"], True,
                                            "%dms" % chosen["ms"])
                                        save_state()
                                finally:
                                    _busy.release()
                    else:
                        health_fails += 1
                        log_event("health_fail", ok=False,
                                  note=str(health_fails))
                        if health_fails >= 2:
                            health_fails = 0
                            kill_proc(_tor)  # supervisor restarts it
        except Exception:
            pass


def status_json():
    with _lock:
        d = dict(S)
    d["installed"] = installed()
    d["obfs4"] = bool(transport_bin())
    d["bundled"] = bundle_marker_ok()
    d.pop("_installDetail", None)
    d["version"] = VERSION
    d["pid"] = os.getpid()
    d["torAlive"] = tor_alive()
    d["privoxyPort"] = PRIVOXY_PORT
    d["socksPort"] = SOCKS_PORT
    d["now"] = now()
    return d


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass  # no traffic logging

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            body = PANEL_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/status":
            self._json(status_json())
        elif path == "/api/directip":
            ip = refresh_direct_ip()
            self._json({"ip": ip or "", "ok": bool(ip)})
        elif path == "/health":
            self._json({"ok": True, "app": "cyber-ip-changer",
                        "version": VERSION, "pid": os.getpid(),
                        "state": S["state"]})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:
            data = {}
        if path == "/api/on":
            threading.Thread(target=master_on, daemon=True).start()
            self._json({"ok": True})
        elif path == "/api/off":
            threading.Thread(target=master_off, daemon=True).start()
            self._json({"ok": True})
        elif path == "/api/newip":
            def go():
                if _busy.acquire(blocking=False):
                    try:
                        if S["enabled"] and S["state"] == "connected":
                            rotate_ip(auto=False)
                    finally:
                        _busy.release()
            threading.Thread(target=go, daemon=True).start()
            self._json({"ok": True})
        elif path == "/api/shutdown":
            # newer backend replacing us: stop tor/privoxy cleanly,
            # then exit so the port frees. Sessions/state on disk
            # are untouched; new backend auto-resumes if enabled.
            self._json({"ok": True, "version": VERSION})
            def _die():
                time.sleep(0.2)
                kill_proc(_privoxy)
                kill_proc(_tor)
                os._exit(0)
            threading.Thread(target=_die, daemon=True).start()
        elif path == "/api/verifytraffic":
            threading.Thread(target=lambda: verify_traffic(),
                             daemon=True).start()
            self._json({"ok": True})
        elif path == "/api/config":
            with _lock:
                if "autoRotateMin" in data:
                    v = int(data["autoRotateMin"])
                    S["autoRotateMin"] = v if v in (0, 1, 5, 10, 30) else 5
                    S["nextRotateAt"] = (now() + S["autoRotateMin"] * 60
                                         if S["autoRotateMin"] else 0)
                if "appInternal" in data:
                    S["appInternal"] = bool(data["appInternal"])
                if "systemProxy" in data:
                    S["systemProxy"] = bool(data["systemProxy"])
            save_state()
            self._json(status_json())
        else:
            self._json({"error": "not found"}, 404)


PANEL_HTML = r"""<!DOCTYPE html>
<html lang="ku" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>IP Changer</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#171412;color:#f0eee6;font-family:system-ui,"Noto Naskh Arabic",sans-serif;padding:14px 14px 28px}
.card{background:linear-gradient(160deg,#2e2823,#221e1a);border:1px solid #453b32;border-radius:20px;padding:16px;margin-bottom:12px;box-shadow:0 10px 24px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.06)}
h1{font-size:19px;margin:0;display:flex;align-items:center;gap:9px}
.sub{color:#b8ab9c;font-size:12.5px;line-height:1.7;margin-top:6px}
.orbwrap{display:flex;align-items:center;gap:14px}
.orb{width:58px;height:58px;border-radius:50%;flex:0 0 58px;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 32% 28%,#4a4038,#26211d 70%);box-shadow:0 8px 18px rgba(0,0,0,.5),inset 0 2px 3px rgba(255,255,255,.15);transition:.4s}
.orb.on{background:radial-gradient(circle at 32% 28%,#ffb59d,#d97757 55%,#9c4a2f);box-shadow:0 0 26px rgba(217,119,87,.65),0 8px 18px rgba(0,0,0,.5)}
.orb.busy{animation:pulse 1.2s infinite}
@keyframes pulse{50%{transform:scale(1.07);box-shadow:0 0 30px rgba(217,119,87,.8)}}
.state{font-size:17px;font-weight:700}
.ip{font-family:ui-monospace,monospace;font-size:21px;font-weight:700;direction:ltr;text-align:right;color:#ffb59d;word-break:break-all}
html[dir=ltr] .ip{text-align:left}
.meta{color:#b8ab9c;font-size:12.5px;line-height:1.9}
.meta b{color:#f0eee6;font-family:ui-monospace,monospace;font-weight:600}
.bar{height:9px;background:#171412;border-radius:99px;overflow:hidden;margin-top:10px;border:1px solid #453b32}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#d97757,#ffb59d);border-radius:99px;transition:width .5s}
.switchrow{display:flex;align-items:center;justify-content:space-between;gap:12px}
.switch{width:76px;height:42px;border-radius:99px;background:#3a332c;border:1px solid #55483c;position:relative;flex:0 0 76px;cursor:pointer;transition:.3s;box-shadow:inset 0 3px 8px rgba(0,0,0,.5)}
.switch i{position:absolute;top:3px;inset-inline-start:3px;width:34px;height:34px;border-radius:50%;background:linear-gradient(160deg,#e8e2d8,#b8ab9c);transition:.3s;box-shadow:0 3px 8px rgba(0,0,0,.5)}
.switch.on{background:linear-gradient(160deg,#e08a68,#c05f3c)}
.switch.on i{transform:translateX(-34px);background:#fff}
html[dir=ltr] .switch.on i{transform:translateX(34px)}
.btn{display:block;width:100%;padding:14px;border-radius:15px;border:1px solid #55483c;background:linear-gradient(160deg,#38302a,#2a2521);color:#f0eee6;font-size:15.5px;font-weight:700;cursor:pointer;margin-top:10px;box-shadow:0 6px 14px rgba(0,0,0,.4),inset 0 1px 0 rgba(255,255,255,.07)}
.btn:active{transform:translateY(1px)}
.btn.primary{background:linear-gradient(160deg,#e08a68,#c05f3c);border-color:#e08a68;color:#fff}
.btn:disabled{opacity:.45}
.row{display:flex;gap:8px}
.row .btn{flex:1}
.pills{display:flex;gap:7px;flex-wrap:wrap;margin-top:9px}
.pill{padding:8px 13px;border-radius:99px;border:1px solid #55483c;background:#2a2521;color:#d8cfc2;font-size:13.5px;cursor:pointer}
.pill.sel{background:#d97757;color:#fff;border-color:#d97757;font-weight:700}
.tgl{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 0;border-top:1px solid #38302a;font-size:14px;line-height:1.6}
.tgl small{display:block;color:#b8ab9c;font-size:12px}
.mini{width:54px;height:31px;flex-basis:54px}
.mini i{width:24px;height:24px}
.switch.mini.on i{transform:translateX(-23px)}
html[dir=ltr] .switch.mini.on i{transform:translateX(23px)}
.errdetail{margin-top:10px;border:1px solid rgba(220,90,70,.4);border-radius:14px;padding:10px 12px;background:rgba(0,0,0,.25)}
.errdetail summary{cursor:pointer;font-size:13px;font-weight:700;color:#ffb4a2}
.errdetail pre{direction:ltr;text-align:left;font-family:ui-monospace,monospace;font-size:11px;line-height:1.55;color:#e8dcc8;white-space:pre-wrap;word-break:break-word;max-height:260px;overflow:auto;margin:8px 0 2px}
.err{background:rgba(200,60,40,.14);border:1px solid rgba(220,90,70,.55);color:#ffb4a2;border-radius:14px;padding:12px;font-size:13.5px;line-height:1.7;display:none;margin-top:10px}
.log{font-size:12.5px;line-height:2;color:#cbbfab}
.log .t{color:#8d7f6e;font-family:ui-monospace,monospace}
.log b{font-family:ui-monospace,monospace;color:#f0eee6;font-weight:600}
.warn{font-size:12.5px;color:#d8c9a8;line-height:1.8}
.lbl{font-size:13px;color:#b8ab9c;font-weight:700;margin-top:4px}
</style></head><body>
<div class="card">
 <div class="orbwrap"><div class="orb" id="orb">
  <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.7"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.7 2.6 4 5.7 4 9s-1.3 6.4-4 9c-2.7-2.6-4-5.7-4-9s1.3-6.4 4-9z"/></svg>
 </div><div style="flex:1;min-width:0">
  <h1 id="title"></h1><div class="state" id="state"></div>
  <div class="meta" id="statemeta"></div>
 </div></div>
 <div class="bar" id="barwrap" style="display:none"><i id="bar"></i></div>
 <div class="err" id="err"></div>
 <details class="errdetail" id="errdetail" style="display:none"><summary id="errdetaillbl"></summary><pre id="errdetailpre"></pre></details>
 <button class="btn primary" id="retry" style="display:none"></button>
</div>
<div class="card">
 <div class="switchrow"><div><div style="font-size:16px;font-weight:700" id="masterlbl"></div>
 <div class="sub" id="mastersub"></div></div>
 <div class="switch" id="master"><i></i></div></div>
 <button class="btn" id="newip"></button>
 <div class="lbl" id="rotlbl" style="margin-top:14px"></div>
 <div class="pills" id="rotpills"></div>
</div>
<div class="card">
 <div class="lbl" id="iplbl"></div>
 <div class="ip" id="exitip">—</div>
 <div class="meta" id="ipmeta"></div>
</div>
<div class="card">
 <div class="tgl" style="border-top:0;padding-top:2px"><div><span id="syslbl"></span><small id="syssub"></small></div>
  <div class="switch mini" id="systgl"><i></i></div></div>
 <div class="tgl"><div><span id="applbl"></span><small id="appsub"></small></div>
  <div class="switch mini" id="apptgl"><i></i></div></div>
 <div class="meta" id="shizukumeta"></div>
</div>
<div class="card">
 <div class="lbl" id="datalbl"></div>
 <div class="sub" id="datasub"></div>
 <div class="row"><button class="btn" id="databtn"></button>
 <button class="btn" id="datacancel" style="display:none"></button></div>
 <div class="meta" id="datameta"></div>
</div>
<div class="card"><div class="warn" id="warn"></div></div>
<div class="card"><div class="lbl" id="loglbl"></div><div class="log" id="log"></div></div>
<script>
const Q=new URLSearchParams(location.search);
let lang=Q.get('lang')||(window.IpBridge&&IpBridge.getLang&&IpBridge.getLang())||'ku';
if(!['ku','ar','en'].includes(lang))lang='ku';
const T={
ku:{title:'گۆڕەری IP — تۆڕی Tor',off:'کوژاوەتەوە',installing:'دادەمەزرێت لەناو ئەپەکە… بێ دابەزاندن',starting:'دەست پێ دەکات…',bootstrapping:'پەیوەست دەبێت بە تۆڕی Tor…',connected:'پەیوەستە ✓ IP گۆڕاوە',rotating:'IPـی نوێ دەهێنێت…',stopping:'دەکوژێتەوە…',error:'هەڵە ڕوویدا',master:'Tor داگیرسێنە',mastersub:'هەمووی خۆکارە و لەناو ئەپەکەدایە: ڕێکخستن، پەیوەستبوون، گۆڕینی IP — هیچ دابەزاندنێک نییە.',newip:'IPـی نوێ',retry:'دووبارە هەوڵ بدە',rot:'گۆڕینی خۆکارانەی IP',offm:'کوژاوە',min:'خولەک',iplbl:'IPـی دەرچوونی ئێستا',prev:'پێشوو',direct:'IPـی ڕاستەقینەی خۆت',country:'وڵات',latency:'خێرایی پشکنین',lastrot:'دوایین گۆڕین',attempt:'هەوڵ',bridge:'ڕێگا',directm:'بێ بریج',sys:'پرۆکسی گشتی بۆ هەموو مۆبایلەکە (Shizuku)',sysok:'پرۆکسی گشتی دانرا و پشکنرا ✓ IP: ',sysfail:'پرۆکسی گشتی دانەنرا — Tor وەڵامی نەدایەوە، ئەپەکانی تر وەک خۆیان کاردەکەن',syschecking:'پرۆکسی گشتی دەپشکنرێت پێش دانان…',syssub:'بە بنەڕەت کوژاوەیە تا ئەپەکانی ترت کار بکەن. Tor لەناو ئەپەکەدا ڕێگا متمانەپێکراوەکەیە؛ پرۆکسی گشتی هەندێک ئەپ دەشکێنێت (هێواش/QUIC). تەنها بە دەستی خۆت دایگیرسێنە.',app:'Claude و OpenCode بە Torـدا',appsub:'یەکسەر کاردەکات: OpenCode و Claude خۆکار دەگوازرێنەوە بۆ Tor؛ دانیشتنەکان ناسڕدرێنەوە.',noshizuku:'Shizuku ناچالاکە — Tor تەنها لەناو ئەپەکە کاردەکات. بۆ هەموو مۆبایلەکە Shizuku داگیرسێنە.',shizukuok:'Shizuku چالاکە ✓',data:'ڕێگای دووەم: گۆڕینی IP بە داتا',datasub:'داتا دەکوژێنێتەوە و داگیرسێنێتەوە تا IP بگۆڕێت (زۆرترین ٥ هەوڵ). پەیوەندی هەمیشە دەگەڕێتەوە.',databtn:'بە داتا IP بگۆڕە',cancel:'وەستاندن',warn:'⚠ Tor هێواشترە و داتا/پاتری زیاتر دەخوات. هەندێک ئەپ پرۆکسی سیستەم پشتگوێ دەخەن (ئەمە تونێلی تەواوی مۆبایل نییە) و هەندێک ماڵپەڕ IPـی Tor بلۆک دەکەن. IPـی نوێ هەمیشە دەپشکنرێت.',log:'دوایین گۆڕینەکان',nextrot:'گۆڕینی داهاتوو لە',sec:'چرکە',err_install_failed:'دامەزراندنی tor/privoxy سەرکەوتوو نەبوو. وردەکارییەکە لە خوارەوە بکەرەوە و دووبارە هەوڵ بدە.',detail:'وردەکاری هەڵە (لۆگی ڕاستەقینە)',err_no_apk:'apk نەدۆزرایەوە لەناو Alpine.',err_bootstrap_failed_bridges:'پەیوەستبوون بە Tor سەرکەوتوو نەبوو، تەنانەت بە bridgeـەکانیش. ڕەنگە ئینتەرنێتەکەت Tor بلۆک بکات — دواتر دووبارە هەوڵ بدە.',err_bootstrap_failed_no_obfs4:'پەیوەستبوون ڕاستەوخۆ بە Tor سەرکەوتوو نەبوو و obfs4 بەردەست نییە بۆ bridge.',err_restart_failed:'Tor وەستا و دەستپێکردنەوەی خۆکار سەرکەوتوو نەبوو. پرۆکسی سیستەم پاک کرایەوە.',connectedEv:'پەیوەست بوو',rotateEv:'IP گۆڕا',offEv:'کوژایەوە',installEv:'دامەزرا',bridgeEv:'bridge بەکارهات',diedEv:'Tor وەستا — خۆکار دەست پێ دەکاتەوە',healthEv:'پشکنینی تەندروستی سەرکەوتوو نەبوو',dataEv:'گۆڕین بە داتا',sameip:'IP هەر وەک خۆی مایەوە دوای هەموو هەوڵەکان',changed:'گۆڕا ✓',fastest:'خێراترین',racing:'خێراترین دەدۆزێتەوە…',raceEv:'خێراترین هەڵبژێردرا',traffic:'IPـی ڕاستەقینەی ترافیک',trafficok:'ترافیک بە Torدا دەڕوات ✓',trafficbad:'⚠ ترافیک بە Torدا ناڕوات! خۆکار چاک دەکرێتەوە…',trafficwait:'ترافیک دەپشکنرێت…',bypassEv:'ترافیک بە Torدا نەڕۆیشت'},
ar:{title:'مغيّر IP — شبكة Tor',off:'مطفأ',installing:'جارٍ التثبيت من داخل التطبيق… بدون تنزيل',starting:'جارٍ البدء…',bootstrapping:'جارٍ الاتصال بشبكة Tor…',connected:'متصل ✓ تغيّر IP',rotating:'جارٍ جلب IP جديد…',stopping:'جارٍ الإطفاء…',error:'حدث خطأ',master:'تشغيل Tor',mastersub:'كل شيء تلقائي وداخل التطبيق: الإعداد والاتصال وتغيير IP — بدون أي تنزيل.',newip:'IP جديد',retry:'حاول مجدداً',rot:'تغيير IP تلقائياً',offm:'مطفأ',min:'دقيقة',iplbl:'IP الخروج الحالي',prev:'السابق',direct:'IP الحقيقي',country:'الدولة',latency:'زمن الفحص',lastrot:'آخر تغيير',attempt:'محاولة',bridge:'المسار',directm:'بدون جسر',sys:'بروكسي عام لكل الهاتف (Shizuku)',sysok:'وُضع البروكسي العام وتُحقق منه ✓ IP: ',sysfail:'لم يُوضع البروكسي العام — Tor لم يرد، تطبيقاتك الأخرى تعمل كما هي',syschecking:'جارٍ فحص البروكسي العام قبل وضعه…',syssub:'مطفأ افتراضياً حتى تعمل تطبيقاتك الأخرى. Tor داخل التطبيق هو الطريق الموثوق؛ البروكسي العام يكسر بعض التطبيقات. شغّله يدوياً فقط.',app:'Claude وOpenCode عبر Tor',appsub:'يعمل فوراً: يُنقل OpenCode وClaude تلقائياً عبر Tor؛ الجلسات لا تُمسح.',noshizuku:'Shizuku غير نشط — Tor يعمل داخل التطبيق فقط. شغّل Shizuku لكل الهاتف.',shizukuok:'Shizuku يعمل ✓',data:'الطريقة الثانية: تغيير IP بالبيانات',datasub:'يطفئ البيانات ويشغّلها حتى يتغيّر IP (٥ محاولات كحد أقصى). الاتصال يعود دائماً.',databtn:'غيّر IP بالبيانات',cancel:'إيقاف',warn:'⚠ Tor أبطأ ويستهلك بيانات وبطارية أكثر. بعض التطبيقات تتجاهل بروكسي النظام (ليس نفقاً كاملاً للهاتف) وبعض المواقع تحظر IP الخاص بـ Tor. يُتحقق دائماً من IP الجديد.',log:'آخر التغييرات',nextrot:'التغيير التالي بعد',sec:'ثانية',err_install_failed:'فشل تثبيت tor/privoxy. افتح التفاصيل بالأسفل وحاول مجدداً.',detail:'تفاصيل الخطأ (السجل الحقيقي)',err_no_apk:'لم يُعثر على apk داخل Alpine.',err_bootstrap_failed_bridges:'فشل الاتصال بـ Tor حتى عبر الجسور. ربما يحظر مزوّدك Tor — حاول لاحقاً.',err_bootstrap_failed_no_obfs4:'فشل الاتصال المباشر بـ Tor وobfs4 غير متاح للجسور.',err_restart_failed:'توقف Tor وفشلت إعادة التشغيل التلقائية. نُظّف بروكسي النظام.',connectedEv:'اتصل',rotateEv:'تغيّر IP',offEv:'أُطفئ',installEv:'تم التثبيت',bridgeEv:'استُخدم جسر',diedEv:'توقف Tor — إعادة تشغيل تلقائية',healthEv:'فشل فحص الصحة',dataEv:'تغيير بالبيانات',sameip:'بقي IP كما هو بعد كل المحاولات',changed:'تغيّر ✓',fastest:'الأسرع',racing:'جارٍ البحث عن الأسرع…',raceEv:'اختير الأسرع',traffic:'IP حركة المرور الحقيقي',trafficok:'حركة المرور عبر Tor ✓',trafficbad:'⚠ حركة المرور لا تمر عبر Tor! يُصلح تلقائياً…',trafficwait:'جارٍ فحص حركة المرور…',bypassEv:'حركة المرور لم تمر عبر Tor'},
en:{title:'IP Changer — Tor network',off:'Off',installing:'Installing from inside the app… no download',starting:'Starting…',bootstrapping:'Connecting to Tor network…',connected:'Connected ✓ IP changed',rotating:'Getting a new IP…',stopping:'Turning off…',error:'Something failed',master:'Turn Tor on',mastersub:'Everything automatic, built into the app: setup, connect, IP rotation — no download needed.',newip:'New IP',retry:'Try again',rot:'Automatic IP rotation',offm:'Off',min:'min',iplbl:'Current exit IP',prev:'Previous',direct:'Your real IP',country:'Country',latency:'Check latency',lastrot:'Last rotation',attempt:'attempt',bridge:'Route',directm:'no bridge',sys:'All-phone system proxy (Shizuku)',sysok:'System proxy set and verified ✓ IP: ',sysfail:'System proxy NOT set — Tor did not answer, your other apps keep working',syschecking:'Verifying system proxy before setting…',syssub:'OFF by default so your other apps keep working. Tor inside this app is the reliable route; a global proxy breaks some apps (slow/QUIC). Enable manually only.',app:'Claude & OpenCode via Tor',appsub:'Applies immediately: OpenCode & Claude are re-routed via Tor automatically; sessions are never wiped.',noshizuku:'Shizuku is off — Tor works inside the app only. Start Shizuku for the whole phone.',shizukuok:'Shizuku is on ✓',data:'Second method: change IP via mobile data',datasub:'Cycles data off/on until the IP changes (max 5 tries). Connectivity always restored.',databtn:'Change IP via data',cancel:'Stop',warn:'⚠ Tor is slower and uses more data/battery. Some apps ignore the system proxy (this is not a full-device tunnel) and some sites block Tor exit IPs. The new IP is always verified.',log:'Recent changes',nextrot:'Next rotation in',sec:'s',err_install_failed:'Installing tor/privoxy failed. Open the detail below and retry.',detail:'Error detail (real log)',err_no_apk:'apk not found inside Alpine.',err_bootstrap_failed_bridges:'Could not connect to Tor, even via bridges. Your ISP may block Tor — try again later.',err_bootstrap_failed_no_obfs4:'Direct Tor connection failed and obfs4 is unavailable for bridges.',err_restart_failed:'Tor died and auto-restart failed. System proxy was cleared.',connectedEv:'Connected',rotateEv:'IP changed',offEv:'Turned off',installEv:'Installed',bridgeEv:'Bridge used',diedEv:'Tor died — auto-restarting',healthEv:'Health check failed',dataEv:'Data cycle',sameip:'IP stayed the same after all attempts',changed:'Changed ✓',fastest:'Fastest',racing:'Finding the fastest…',raceEv:'Fastest chosen',traffic:'Real traffic IP',trafficok:'Traffic goes via Tor ✓',trafficbad:'⚠ Traffic is NOT going via Tor! Auto-fixing…',trafficwait:'Checking traffic…',bypassEv:'Traffic bypassed Tor'}};
const t=T[lang];
document.documentElement.lang=lang;
document.documentElement.dir=(lang==='en')?'ltr':'rtl';
const $=id=>document.getElementById(id);
$('title').textContent=t.title;$('masterlbl').textContent=t.master;
$('mastersub').textContent=t.mastersub;$('newip').textContent=t.newip;
$('retry').textContent=t.retry;$('rotlbl').textContent=t.rot;
$('iplbl').textContent=t.iplbl;$('syslbl').textContent=t.sys;
$('syssub').textContent=t.syssub;$('applbl').textContent=t.app;
$('appsub').textContent=t.appsub;$('datalbl').textContent=t.data;
$('datasub').textContent=t.datasub;$('databtn').textContent=t.databtn;
$('datacancel').textContent=t.cancel;$('warn').textContent=t.warn;
$('loglbl').textContent=t.log;$('errdetaillbl').textContent=t.detail;
let S=null,proxyApplied=false;
const rotVals=[0,1,5,10,30];
rotVals.forEach(v=>{const b=document.createElement('button');b.className='pill';
 b.textContent=v===0?t.offm:v+' '+t.min;b.dataset.v=v;
 b.onclick=()=>post('/api/config',{autoRotateMin:v});$('rotpills').appendChild(b)});
async function post(p,d){try{await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d||{})});poll()}catch(e){}}
function bridgePrefs(){try{return JSON.parse(IpBridge.getPrefs())}catch(e){return{}}}
function fmtTime(ts){if(!ts)return'';const d=new Date(ts*1000);
 return d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}
const evName={connected:'connectedEv',rotate:'rotateEv',off:'offEv',install:'installEv',bridge_fallback:'bridgeEv',tor_died_restart:'diedEv',health_fail:'healthEv',data:'dataEv',fastest_rerace:'raceEv',traffic_bypass:'bypassEv'};
function render(s){S=s;
 $('master').classList.toggle('on',!!s.enabled);
 $('systgl').classList.toggle('on',!!s.systemProxy);
 $('apptgl').classList.toggle('on',!!s.appInternal);
 [...$('rotpills').children].forEach(b=>b.classList.toggle('sel',+b.dataset.v===s.autoRotateMin));
 const busy=['installing','starting','bootstrapping','rotating','stopping'].includes(s.state);
 $('orb').className='orb'+(s.state==='connected'?' on':busy?' on busy':'');
 let st=t[s.state]||s.state;
 if(s.state==='bootstrapping')st+=' '+s.bootstrap+'%';
 if(s.state==='installing'&&s.installPct!=null)st+=' '+s.installPct+'%';
 if(s.state==='rotating'&&s.attempt)st+=' ('+t.attempt+' '+s.attempt+'/5)';
 if(s.racing)st=t.racing+(s.raceInfo?' ('+s.raceInfo+')':'');
 $('state').textContent=st;
 $('statemeta').textContent=s.state==='connected'
   ?t.bridge+': '+(s.bridgeMode==='obfs4'?'obfs4 bridge':t.directm)
   +(s.nextRotateAt&&s.autoRotateMin?' • '+t.nextrot+' '+Math.max(0,s.nextRotateAt-s.now)+' '+t.sec:''):'';
 const showBar=s.state==='bootstrapping'||s.state==='installing';
 $('barwrap').style.display=showBar?'block':'none';
 $('bar').style.width=(s.state==='installing'?s.installPct||0:s.bootstrap||0)+'%';
 const err=s.state==='error'?(t['err_'+s.error]||s.error):'';
 $('err').style.display=err?'block':'none';$('err').textContent=err;
 const det=(s.state==='error'&&s.errorDetail)?s.errorDetail:'';
 $('errdetail').style.display=det?'block':'none';
 if(det)$('errdetailpre').textContent=det;
 $('retry').style.display=err?'block':'none';
 $('newip').disabled=s.state!=='connected';
 $('exitip').textContent=s.exitIp||'—';
 let m='';
 if(s.country)m+=t.country+': <b>'+s.country+'</b><br>';
 if(s.prevIp)m+=t.prev+': <b>'+s.prevIp+'</b><br>';
 if(s.directIp)m+=t.direct+': <b>'+s.directIp+'</b><br>';
 if(s.fastestMs!=null&&s.exitIp)m+=t.fastest+': <b>'+s.fastestMs+' ms</b><br>';
 else if(s.latencyMs!=null&&s.exitIp)m+=t.latency+': <b>'+s.latencyMs+' ms</b><br>';
 if(s.state==='connected'&&s.appInternal){
   if(s.trafficIp)m+=t.traffic+': <b dir="ltr">'+s.trafficIp+'</b><br>';
   m+=(s.trafficOk===true?'<span style="color:#8fd18a">'+t.trafficok+'</span>'
     :s.trafficOk===false?'<span style="color:#ff9d8a;font-weight:700">'+t.trafficbad+'</span>'
     :t.trafficwait)+'<br>'}
 if(s.lastRotation){const r=s.lastRotation;
   m+=t.lastrot+' '+fmtTime(r.ts)+': <b dir="ltr">'+(r.old||'?')+' → '+(r.new||'?')+'</b> '
   +(r.ok?t.changed:t.sameip)+' ('+r.attempts+' '+t.attempt+')'}
 $('ipmeta').innerHTML=m;
 const prefs=window.IpBridge?bridgePrefs():{};
 $('shizukumeta').textContent=window.IpBridge?(prefs.shizuku?t.shizukuok:t.noshizuku):'';
 // automatic system proxy: apply once when connected, clear on off/error
 if(window.IpBridge&&IpBridge.setSystemProxy){
   if(s.state==='connected'&&s.systemProxy&&!proxyApplied){
     proxyApplied=true;IpBridge.setSystemProxy(true)}
   if(((s.state==='off'||s.state==='error')||!s.systemProxy)&&proxyApplied){
     proxyApplied=false;IpBridge.setSystemProxy(false)}
 }
 $('log').innerHTML=(s.log||[]).map(e=>'<div><span class="t">'+fmtTime(e.ts)
   +'</span> '+(t[evName[e.event]]||e.event)
   +(e.old||e.new?' <b dir="ltr">'+(e.old||'')+(e.new?' → '+e.new:'')+'</b>':'')
   +(e.ok?'':' ✗')+'</div>').join('');
}
async function poll(){
 const mock=Q.get('mock');
 if(mock){render(mockState(mock));return}
 try{const r=await fetch('/api/status');render(await r.json())}catch(e){}
}
function mockState(kind){
 const base={enabled:false,state:'off',bootstrap:0,installPct:null,exitIp:'',prevIp:'',directIp:'185.10.20.30',country:'',latencyMs:null,bridgeMode:'direct',error:'',attempt:0,autoRotateMin:5,appInternal:true,systemProxy:false,lastRotation:null,nextRotateAt:0,now:Math.floor(Date.now()/1000),log:[]};
 if(kind==='connecting')return{...base,enabled:true,state:'bootstrapping',bootstrap:65};
 if(kind==='installing')return{...base,enabled:true,state:'installing',installPct:42};
 if(kind==='connected')return{...base,enabled:true,state:'connected',bootstrap:100,exitIp:'193.32.127.14',prevIp:'185.10.20.30',country:'Netherlands',latencyMs:842,fastestMs:642,racing:false,raceInfo:'5/5',trafficIp:'193.32.127.14',trafficOk:true,trafficAt:base.now-30,nextRotateAt:base.now+213,lastRotation:{ts:base.now-87,ok:true,old:'185.10.20.30',new:'193.32.127.14',attempts:2,auto:true},log:[{ts:base.now-87,event:'rotate',old:'185.10.20.30',new:'193.32.127.14',ok:true},{ts:base.now-300,event:'connected',old:'185.10.20.30',new:'185.10.20.31',ok:true}]};
 if(kind==='error')return{...base,state:'error',error:'install_failed',errorDetail:'bundle: /usr/local/share/cyber/tor-bundle.tar.gz (7542238 bytes)\ntor --version rc=0: Tor version 0.4.9.18.\n== apk attempt 1/3 via https://dl-cdn.alpinelinux.org/alpine ==\nERROR: unable to select packages:\n  tor (no such package):\n    required by: world[tor]\napk rc=1'};
 return base;
}
$('master').onclick=()=>{
 if(S&&S.enabled){if(window.IpBridge&&IpBridge.setSystemProxy){proxyApplied=false;IpBridge.setSystemProxy(false)}post('/api/off')}
 else post('/api/on');
 if(window.IpBridge&&IpBridge.notifyTorToggle)IpBridge.notifyTorToggle()};
$('retry').onclick=()=>post('/api/on');
$('newip').onclick=()=>post('/api/newip');
$('systgl').onclick=()=>{const v=!(S&&S.systemProxy);
 post('/api/config',{systemProxy:v});
 if(window.IpBridge&&IpBridge.setSystemProxy){
   if(!v&&proxyApplied){proxyApplied=false;IpBridge.setSystemProxy(false)}
   if(v&&S&&S.state==='connected'&&!proxyApplied){proxyApplied=true;IpBridge.setSystemProxy(true)}}};
$('apptgl').onclick=()=>{const v=!(S&&S.appInternal);
 post('/api/config',{appInternal:v});
 if(window.IpBridge&&IpBridge.setAppInternal)IpBridge.setAppInternal(v)};
$('databtn').onclick=()=>{if(window.IpBridge&&IpBridge.dataCycle){
  $('datacancel').style.display='block';$('databtn').disabled=true;IpBridge.dataCycle()}};
$('datacancel').onclick=()=>{if(window.IpBridge&&IpBridge.cancelData)IpBridge.cancelData()};
window.__sysProxyResult=j=>{try{const d=JSON.parse(j);
 $('shizukumeta').textContent=d.ok?(t.sysok+(d.ip||'')):t.sysfail;
 if(!d.ok){proxyApplied=false;poll()}}catch(e){}};
window.__dataCycle=j=>{try{const d=JSON.parse(j);
 $('datameta').textContent=d.msg||'';
 if(d.done){$('datacancel').style.display='none';$('databtn').disabled=false;poll()}
 }catch(e){}};
poll();setInterval(poll,1500);
</script></body></html>
"""


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _probe_health(timeout=1.5):
    """Health dict of whoever serves PORT, or None. Direct, no proxy
    env (localhost must never go through Tor/privoxy)."""
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:%d/health" % PORT,
                         timeout=timeout) as r:
            return json.loads(r.read(4096).decode("utf-8", "ignore"))
    except Exception:
        return None


def _request_shutdown():
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}))
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/shutdown" % PORT,
            data=b"{}", headers={"Content-Type": "application/json"})
        opener.open(req, timeout=2).read()
    except Exception:
        pass


def _wait_port_free(timeout=6):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _port_open(PORT, 0.3):
            return True
        time.sleep(0.2)
    return not _port_open(PORT, 0.3)


def main():
    os.makedirs(BASE, exist_ok=True)
    # 3.45 single instance: the 3.44 crash-loop was duplicate
    # backends bind-failing with tracebacks (Java respawned while
    # the first was still starting). Now: same version already
    # serving -> reuse and exit quietly; older version -> replace
    # it cleanly (shutdown endpoint, then pidfile//proc kill).
    existing = _probe_health()
    if existing and existing.get("version") == VERSION:
        print("IP Changer %s already running on 127.0.0.1:%d, "
              "reusing it." % (VERSION, PORT), flush=True)
        return
    if existing or _port_open(PORT, 0.5):
        print("IP Changer: replacing stale backend on 127.0.0.1:%d "
              "(was %s)..." % (PORT, (existing or {}).get(
                  "version", "unknown")), flush=True)
        _request_shutdown()
        if not _wait_port_free(4):
            kill_stale(("ip-changer",), pid_names=("backend",))
            _wait_port_free(6)
    load_state()
    save_state()
    server = None
    for attempt in range(6):
        try:
            server = _Server(("127.0.0.1", PORT), Handler)
            break
        except OSError:
            # someone won the race: reuse if it is us, else back off
            existing = _probe_health()
            if existing and existing.get("version") == VERSION:
                print("IP Changer %s already running on "
                      "127.0.0.1:%d, reusing it."
                      % (VERSION, PORT), flush=True)
                return
            if attempt == 2:
                kill_stale(("ip-changer",), pid_names=("backend",))
            time.sleep(min(8, 1 << attempt))
    if server is None:
        print("IP Changer: port %d still busy, exiting quietly; "
              "supervisor will retry." % PORT, flush=True)
        return
    _write_pid("backend", os.getpid())
    threading.Thread(target=supervisor, daemon=True).start()
    if S["enabled"]:
        # Tor was ON before app restart: auto-start, fully automatic.
        log_event("connected", ok=True, note="auto-start on launch")
        threading.Thread(target=master_on, daemon=True).start()
    else:
        threading.Thread(target=refresh_direct_ip, daemon=True).start()
    print("IP Changer backend %s on 127.0.0.1:%d"
          % (VERSION, PORT), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
