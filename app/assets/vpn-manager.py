#!/usr/bin/env python3
# Cyber Yousf 3.47 VPN manager (old IP changer removed completely).
# - Live catalogue of FREE public SOCKS5 servers from multiple public
#   lists (hundreds/thousands listed, all countries the sources give).
# - EVERY listed server is individually tested: SOCKS5 handshake +
#   real HTTP fetch through it + exit IP + latency. Only verified
#   working servers are connectable. Parallel batches, cached.
# - Local SOCKS5 (10808) + HTTP proxy (10809) forward to the chosen
#   upstream server. Android VpnService TUN (hev-socks5-tunnel)
#   points at the local SOCKS5, so all other apps + phone shell go
#   through the VPN; Cyber Yousf agents use the local proxy env and
#   show the same VPN exit IP. Switching upstream never drops TUN.
# - Auto: fastest verified overall, or fastest verified in a chosen
#   country; auto-rotate; watchdog fallback to next verified server.
# Honest limits: free public servers have unknown owners. HTTPS is
# encrypted end-to-end; never send banking/passwords through them.
import concurrent.futures as cf
import json
import os
import re
import socket
import struct
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "3.47"
API_PORT = 4110
SOCKS_PORT = 10808
HTTP_PORT = 10809
STATE_DIR = os.environ.get("CYBER_VPN_DIR", "/root/.cyber-vpn")
STATE_FILE = os.path.join(STATE_DIR, "state.json")
CACHE_FILE = os.path.join(STATE_DIR, "catalogue.json")
FLAG_FILE = os.environ.get("CYBER_VPN_FLAG", "/root/.cyber-vpn-routing")


def write_flag(on):
    """claude-chat/jarvis read this per request to route via VPN."""
    try:
        with open(FLAG_FILE, "w") as f:
            f.write("1" if on else "0")
    except Exception:
        pass
MAX_CATALOGUE = 1600          # listed+individually tested cap
TEST_WORKERS = 64
TEST_TIMEOUT = 7.0
CACHE_TTL = 1800              # retest after 30 min / on refresh

SOURCES = [
    ("monosans", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies.json", "monosans"),
    ("proxyscrape", "https://cdn.jsdelivr.net/gh/proxyscrape/free-proxy-list@main/proxies/protocols/socks5/data.json", "proxyscrape"),
    ("proxyscrape-api", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=10000&country=all", "txt"),
    ("thespeedx", "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt", "txt"),
    ("fusion", "https://raw.githubusercontent.com/FusionProxies/free-proxy-list/main/proxies/socks5.txt", "txt"),
    ("hookzof", "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt", "txt"),
    ("vakhov", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/socks5.txt", "txt"),
]
# Offline fallback (labelled as such, never counted as live): filled
# at build time with servers verified working in the server test.
FALLBACK = [
    {"host": "47.245.165.201", "port": 1080, "cc": "DE", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "45.137.98.74", "port": 1080, "cc": "DE", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "80.68.183.166", "port": 1080, "cc": "IT", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "79.136.112.244", "port": 1080, "cc": "SE", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "213.29.3.173", "port": 1080, "cc": "CZ", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "176.241.182.72", "port": 1080, "cc": "BG", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "176.122.117.59", "port": 1080, "cc": "UA", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "109.100.133.66", "port": 1080, "cc": "RO", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "62.162.197.140", "port": 1080, "cc": "MK", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "195.66.181.58", "port": 1080, "cc": "ME", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "88.84.204.217", "port": 1080, "cc": "RU", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "91.106.247.198", "port": 1080, "cc": "TR", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "70.38.101.182", "port": 40000, "cc": "CA", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "89.106.84.72", "port": 1080, "cc": "US", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "194.182.187.78", "port": 1080, "cc": "AT", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "157.250.206.170", "port": 1080, "cc": "US", "country": "", "src": "offline-fallback", "srcMs": 9999},
    {"host": "79.98.32.17", "port": 1080, "cc": "GB", "country": "", "src": "offline-fallback", "srcMs": 9999},
]

KU_COUNTRY = {
    "US": "ئەمریکا", "GB": "بەڕیتانیا", "DE": "ئەڵمانیا", "FR": "فەڕەنسا",
    "NL": "هۆڵەندا", "SE": "سوید", "FI": "فینلاند", "NO": "نەرویج",
    "DK": "دانیمارک", "CH": "سویسرا", "AT": "نەمسا", "BE": "بەلجیکا",
    "ES": "ئیسپانیا", "IT": "ئیتاڵیا", "PT": "پورتوگال", "PL": "پۆڵەندا",
    "CZ": "چیک", "SK": "سلۆڤاکیا", "HU": "هەنگاریا", "RO": "ڕۆمانیا",
    "BG": "بولگاریا", "GR": "یۆنان", "TR": "تورکیا", "RU": "ڕووسیا",
    "UA": "ئۆکرانیا", "BY": "بێلاڕووس", "LT": "لیتوانیا", "LV": "لاتڤیا",
    "EE": "ئیستۆنیا", "IE": "ئیرلەندا", "IS": "ئایسلاند", "LU": "لوکسەمبۆرگ",
    "MD": "مۆڵدۆڤا", "RS": "سڕبیا", "HR": "کڕۆاتیا", "SI": "سلۆڤێنیا",
    "BA": "بۆسنیا", "ME": "مۆنتینیگرۆ", "MK": "مەقدۆنیای باکوور",
    "AL": "ئەلبانیا", "CY": "قوبرس", "MT": "ماڵتا", "IQ": "عێراق",
    "IR": "ئێران", "SY": "سووریا", "JO": "ئوردن", "LB": "لوبنان",
    "IL": "ئیسرائیل", "PS": "فەلەستین", "SA": "سعوودیە", "AE": "ئیمارات",
    "QA": "قەتەر", "KW": "کوەیت", "OM": "عومان", "YE": "یەمەن",
    "EG": "میسر", "LY": "لیبیا", "TN": "تونس", "DZ": "جەزائیر",
    "MA": "مەغریب", "SD": "سودان", "NG": "نایجیریا", "KE": "کینیا",
    "ZA": "ئەفریقای باشوور", "GH": "گانا", "ET": "ئیسیۆپیا",
    "IN": "هیندستان", "PK": "پاکستان", "BD": "بەنگلادیش", "NP": "نیپاڵ",
    "LK": "سریلانکا", "CN": "چین", "HK": "هۆنگ کۆنگ", "TW": "تایوان",
    "JP": "ژاپۆن", "KR": "کۆریای باشوور", "SG": "سینگاپور",
    "MY": "مالیزیا", "ID": "ئیندۆنیزیا", "TH": "تایلاند", "VN": "ڤێتنام",
    "PH": "فیلیپین", "MM": "میانمار", "KH": "کەمبۆدیا", "AU": "ئوسترالیا",
    "NZ": "نیوزیلاند", "CA": "کەنەدا", "MX": "مەکسیک", "BR": "بەڕازیل",
    "AR": "ئەرجەنتین", "CL": "چیلی", "CO": "کۆڵۆمبیا", "PE": "پێروو",
    "VE": "ڤەنزوێلا", "EC": "ئیکوادۆر", "BO": "بۆلیڤیا", "PY": "پاراگوای",
    "UY": "ئوروگوای", "KZ": "کازاخستان", "UZ": "ئۆزبەکستان",
    "GE": "جۆرجیا", "AM": "ئەرمینیا", "AZ": "ئازەربایجان",
    "AF": "ئەفغانستان", "MN": "مەنگۆلیا", "??": "نەزانراو",
}

lock = threading.RLock()
state = {
    "enabled": False, "state": "off", "country": "",  # "" = all/fastest
    "rotateMin": 5, "current": None, "exitIp": "", "directIp": "",
    "trafficIp": "", "trafficOk": None, "error": "", "own": [],
    "lastRotate": 0, "lastChange": "", "prevExitIp": "",
    "posIndex": -1, "posTotal": 0, "note": "",
}
catalogue = []      # [{host,port,cc,country,src,srcMs}]
results = {}        # "host:port" -> {ok,ms,exitIp,at}
progress = {"phase": "idle", "listed": 0, "deduped": 0, "tested": 0,
            "working": 0, "countries": 0, "fetchedAt": 0, "sources": {}}
testing = threading.Event()
connecting = threading.Event()


def log(*a):
    print("[vpn]", *a, flush=True)


def save_state():
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        keep = {k: state.get(k) for k in
                ("enabled", "country", "rotateMin", "own", "current",
                 "posIndex", "exitIp")}
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(keep, f)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        log("save_state", e)


def load_state():
    try:
        with open(STATE_FILE) as f:
            keep = json.load(f)
        for k in ("country", "rotateMin", "own", "current",
                  "posIndex"):
            if keep.get(k) is not None:
                state[k] = keep[k]
        if keep.get("exitIp"):
            state["prevExitIp"] = keep["exitIp"]
        # enabled/current restored by auto-resume in main()
        return keep
    except Exception:
        return {}


def save_cache():
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"catalogue": catalogue, "results": results,
                       "progress": progress}, f)
        os.replace(tmp, CACHE_FILE)
    except Exception as e:
        log("save_cache", e)


def load_cache():
    global catalogue, results, progress
    try:
        with open(CACHE_FILE) as f:
            d = json.load(f)
        catalogue = d.get("catalogue", [])
        results = d.get("results", {})
        progress.update(d.get("progress", {}))
        return bool(catalogue)
    except Exception:
        return False


# ---------- SOCKS5 client ----------
def _recvn(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("eof")
        buf += chunk
    return buf


def socks5_connect(up_host, up_port, dst_host, dst_port,
                   user=None, password=None, timeout=TEST_TIMEOUT):
    s = socket.create_connection((up_host, up_port), timeout=timeout)
    s.settimeout(timeout)
    try:
        methods = b"\x00\x02" if user else b"\x00"
        s.sendall(b"\x05" + bytes([len(methods)]) + methods)
        ver, method = _recvn(s, 2)
        if ver != 5 or method == 0xFF:
            raise ConnectionError("no auth method")
        if method == 2:
            u = (user or "").encode(); p = (password or "").encode()
            s.sendall(b"\x01" + bytes([len(u)]) + u +
                      bytes([len(p)]) + p)
            if _recvn(s, 2)[1] != 0:
                raise ConnectionError("auth failed")
        try:
            packed = socket.inet_aton(dst_host)
            req = b"\x05\x01\x00\x01" + packed
        except OSError:
            h = dst_host.encode()
            req = b"\x05\x01\x00\x03" + bytes([len(h)]) + h
        s.sendall(req + struct.pack("!H", dst_port))
        head = _recvn(s, 4)
        if head[1] != 0:
            raise ConnectionError("socks reply %d" % head[1])
        atyp = head[3]
        if atyp == 1:
            _recvn(s, 4)
        elif atyp == 3:
            _recvn(s, _recvn(s, 1)[0])
        elif atyp == 4:
            _recvn(s, 16)
        _recvn(s, 2)
        return s
    except Exception:
        try:
            s.close()
        except Exception:
            pass
        raise


def fetch_exit_ip_via(host, port, user=None, password=None,
                      timeout=TEST_TIMEOUT):
    """Real fetch through the server; returns (exit_ip, ms)."""
    t0 = time.time()
    s = socks5_connect(host, port, "api.ipify.org", 80,
                       user, password, timeout)
    try:
        s.sendall(b"GET / HTTP/1.0\r\nHost: api.ipify.org\r\n"
                   b"User-Agent: CyberYousf/3.47\r\n\r\n")
        data = b""
        while len(data) < 4096:
            chunk = s.recv(1024)
            if not chunk:
                break
            data += chunk
            if b"\r\n\r\n" in data and len(data.split(b"\r\n\r\n", 1)[1]) >= 7:
                break
    finally:
        s.close()
    body = data.split(b"\r\n\r\n", 1)[-1].decode(errors="ignore")
    m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", body)
    if not m:
        raise ConnectionError("no exit ip in reply")
    return m.group(1), int((time.time() - t0) * 1000)


def direct_ip(timeout=8):
    for url in ("https://api.ipify.org", "http://api.ipify.org"):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "CyberYousf/3.47"})
            # explicit no-proxy opener: env must never reroute this
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=timeout) as r:
                txt = r.read().decode(errors="ignore")
            m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", txt)
            if m:
                return m.group(1)
        except Exception:
            continue
    return ""


# ---------- catalogue ----------
def _fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 CyberYousf/3.47"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return r.read()


def _valid_host_port(host, port):
    try:
        port = int(port)
    except Exception:
        return False
    if not (1 <= port <= 65535) or not host:
        return False
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        return all(int(x) <= 255 for x in host.split("."))
    return bool(re.fullmatch(r"[A-Za-z0-9.-]+", host))


def fetch_catalogue():
    """Aggregate all sources; metadata sources first (they carry
    country + source latency), then plain lists fill up to cap."""
    global catalogue
    found = {}   # host:port -> entry (first/best wins)
    listed = 0
    per_source = {}
    for name, url, kind in SOURCES:
        entries = []
        try:
            raw = _fetch(url)
            if kind == "monosans":
                for x in json.loads(raw):
                    if x.get("protocol") != "socks5":
                        continue
                    geo = (x.get("geolocation") or {}).get("country") or {}
                    entries.append({
                        "host": x.get("host"), "port": x.get("port"),
                        "cc": (geo.get("iso_code") or "??").upper(),
                        "country": (geo.get("names") or {}).get("en", ""),
                        "srcMs": int((x.get("timeout") or 9) * 1000)})
            elif kind == "proxyscrape":
                for x in json.loads(raw):
                    entries.append({
                        "host": x.get("ip"), "port": x.get("port"),
                        "cc": (x.get("country_code") or "??").upper(),
                        "country": x.get("country", ""),
                        "srcMs": int(x.get("latency_ms") or 9999)})
            else:
                for line in raw.decode(errors="ignore").splitlines():
                    line = line.strip()
                    line = re.sub(r"^socks5://", "", line)
                    m = re.fullmatch(r"([\w.-]+):(\d{1,5})", line)
                    if m:
                        entries.append({"host": m.group(1),
                                        "port": int(m.group(2)),
                                        "cc": "??", "country": "",
                                        "srcMs": 9999})
        except Exception as e:
            log("source", name, "failed:", e)
        per_source[name] = len(entries)
        listed += len(entries)
        for e in entries:
            if not _valid_host_port(e["host"], e["port"]):
                continue
            e["port"] = int(e["port"])
            e["src"] = name
            key = "%s:%d" % (e["host"], e["port"])
            old = found.get(key)
            if old is None or (old["cc"] == "??" and e["cc"] != "??"):
                found[key] = e
    # own servers always in catalogue, country unknown unless set
    for o in state.get("own", []):
        key = "%s:%d" % (o["host"], o["port"])
        found[key] = {"host": o["host"], "port": o["port"],
                      "cc": o.get("cc", "??"), "country": o.get("country", ""),
                      "src": "own", "srcMs": 0,
                      "user": o.get("user"), "password": o.get("password")}
    all_entries = sorted(found.values(),
                         key=lambda e: (e["cc"] == "??", e["srcMs"]))
    with lock:
        catalogue = all_entries[:MAX_CATALOGUE]
        progress.update({
            "listed": listed, "deduped": len(found),
            "countries": len(set(e["cc"] for e in catalogue
                                 if e["cc"] != "??")),
            "fetchedAt": int(time.time()), "sources": per_source})
    log("catalogue listed=%d deduped=%d kept=%d countries=%d sources=%s"
        % (listed, len(found), len(catalogue),
           progress["countries"], per_source))
    return catalogue


def test_one(entry):
    key = "%s:%d" % (entry["host"], entry["port"])
    try:
        ip, ms = fetch_exit_ip_via(entry["host"], entry["port"],
                                   entry.get("user"),
                                   entry.get("password"))
        return key, {"ok": True, "ms": ms, "exitIp": ip,
                     "at": int(time.time())}
    except Exception:
        return key, {"ok": False, "ms": 0, "exitIp": "",
                     "at": int(time.time())}


def working_entries(country=""):
    out = []
    with lock:
        for e in catalogue:
            r = results.get("%s:%d" % (e["host"], e["port"]))
            if r and r.get("ok") and (not country or e["cc"] == country):
                out.append((r["ms"], e, r))
    out.sort(key=lambda t: t[0])
    return out


def test_all(refresh_catalogue=True):
    """Individually test EVERY catalogue server (parallel batches)."""
    if testing.is_set():
        return
    testing.set()
    try:
        with lock:
            progress["phase"] = "fetching"
        if refresh_catalogue or not catalogue:
            fetch_catalogue()
        with lock:
            entries = list(catalogue)
            progress.update({"phase": "testing", "tested": 0,
                             "working": 0, "total": len(entries)})
        done = 0
        with cf.ThreadPoolExecutor(max_workers=TEST_WORKERS) as ex:
            for key, res in ex.map(test_one, entries):
                with lock:
                    results[key] = res
                    done += 1
                    progress["tested"] = done
                    if res["ok"]:
                        progress["working"] += 1
        with lock:
            progress["phase"] = "done"
            progress["testedAt"] = int(time.time())
        save_cache()
        log("tested %d/%d working %d" % (progress["tested"],
            len(entries), progress["working"]))
    except Exception as e:
        log("test_all failed:", e)
        with lock:
            progress["phase"] = "error"
    finally:
        testing.clear()


def ensure_fresh(force=False):
    age = time.time() - progress.get("testedAt", 0)
    if force or not catalogue or age > CACHE_TTL:
        threading.Thread(target=test_all, daemon=True,
                         name="vpn-test").start()
        return True
    return False


# ---------- connect / rotate / fallback ----------
def _try_entry(entry, exclude_exit=""):
    """Individually re-test one server live; connect state on success."""
    try:
        ip, live_ms = fetch_exit_ip_via(
            entry["host"], entry["port"], entry.get("user"),
            entry.get("password"), timeout=10)
    except Exception:
        with lock:
            results["%s:%d" % (entry["host"], entry["port"])] = \
                {"ok": False, "ms": 0, "exitIp": "",
                 "at": int(time.time())}
        return False
    if state.get("directIp") and ip == state["directIp"]:
        return False  # does not change IP: reject
    if exclude_exit and ip == exclude_exit:
        return False  # rotation must truly change exit IP
    ordered = working_entries(state.get("country", ""))
    idx = -1
    for i, (ms, e, r) in enumerate(ordered):
        if e["host"] == entry["host"] and e["port"] == entry["port"]:
            idx = i
            break
    with lock:
        prev = state.get("exitIp", "") or state.get("prevExitIp", "")
        prev_cur = state.get("current") or {}
        if prev_cur and (prev_cur.get("host") != entry["host"]
                         or prev_cur.get("port") != entry["port"]):
            state["prevServer"] = "%s:%s %s" % (
                prev_cur.get("host"), prev_cur.get("port"),
                prev_cur.get("cc", ""))
            state["prevExitIp"] = prev
        state.update({
            "current": {"host": entry["host"], "port": entry["port"],
                        "cc": entry["cc"],
                        "country": entry.get("country", ""),
                        "user": entry.get("user"),
                        "password": entry.get("password")},
            "exitIp": ip, "latencyMs": live_ms,
            "state": "connected", "error": "",
            "lastRotate": int(time.time()),
            "trafficIp": ip, "trafficOk": True,
            "lastChange": time.strftime("%H:%M"),
            "posIndex": idx, "posTotal": len(ordered)})
        results["%s:%d" % (entry["host"], entry["port"])] = \
            {"ok": True, "ms": live_ms, "exitIp": ip,
             "at": int(time.time())}
    save_state()
    write_flag(True)
    log("connected #%d/%d via %s:%d %s exit %s %dms"
        % (idx + 1, len(ordered), entry["host"], entry["port"],
           entry["cc"], ip, live_ms))
    return True


def _wait_candidates(country, deadline_s=90):
    deadline = time.time() + deadline_s
    while True:
        cands = working_entries(country)
        if cands:
            return cands
        if time.time() > deadline:
            return []
        ensure_fresh(force=not catalogue)
        if not testing.is_set() and progress.get("phase") == "done":
            return []
        time.sleep(2)


def connect_fastest(country):
    """First-ever connect / explicit country tap: fastest verified."""
    for ms, entry, res in _wait_candidates(country)[:15]:
        if _try_entry(entry):
            state["note"] = ""
            return True
    return False


def connect_resume():
    """Reopen / toggle back on: SAME server as before (position
    persisted), re-tested individually first. Only if it is dead
    or gone: the NEXT server after it in the verified list —
    never back to #1/fastest."""
    cur = state.get("current")
    country = state.get("country", "")
    if not cur:
        return connect_fastest(country)
    entry = {"host": cur["host"], "port": cur["port"],
             "cc": cur.get("cc", "??"),
             "country": cur.get("country", ""),
             "user": cur.get("user"), "password": cur.get("password")}
    if _try_entry(entry):
        state["note"] = ""
        log("resumed same server %s:%d (position kept)"
            % (cur["host"], cur["port"]))
        return True
    # dead/gone: next after its old position
    log("saved server %s:%d dead/gone, moving to NEXT after it"
        % (cur["host"], cur["port"]))
    state["note"] = "prev-gone"
    cands = _wait_candidates(country)
    if not cands:
        return False
    # dead server drops out of the verified list, shifting the
    # next server into its old index: start there, not after it.
    start = state.get("posIndex", -1)
    n = len(cands)
    cur_idx = None
    for i, (ms, e, r) in enumerate(cands):
        if e["host"] == cur["host"] and e["port"] == cur["port"]:
            cur_idx = i
            break
    first = (cur_idx + 1) if cur_idx is not None else max(start, 0)
    order = [(first + i) % n for i in range(n)]
    for i in order[:25]:
        ms, e, r = cands[i]
        if e["host"] == cur["host"] and e["port"] == cur["port"]:
            continue
        if _try_entry(e):
            return True
    return False


def set_enabled(on, country=None, fresh=False):
    if on:
        if connecting.is_set():
            return
        connecting.set()
        try:
            with lock:
                state["enabled"] = True
                country_changed = country is not None and \
                    country != state.get("country", "")
                if country is not None:
                    state["country"] = country
                state["state"] = "connecting"
                state["error"] = ""
            save_state()
            if not state.get("directIp"):
                state["directIp"] = direct_ip()
            ensure_fresh()
            if fresh or country_changed or not state.get("current"):
                ok = connect_fastest(state.get("country", ""))
            else:
                ok = connect_resume()
            if not ok:
                with lock:
                    state["state"] = "error"
                    state["error"] = "no-working-server"
                log("no working server found (country=%s)"
                    % state.get("country"))
        finally:
            connecting.clear()
    else:
        # keep current server + position: turning back on resumes
        # from exactly here, never resets to the first server.
        with lock:
            state.update({"enabled": False, "state": "off",
                          "prevExitIp": state.get("exitIp", "")
                          or state.get("prevExitIp", ""),
                          "exitIp": "", "trafficIp": "",
                          "trafficOk": None, "error": ""})
        save_state()
        write_flag(False)
        log("vpn off (direct); server position kept #%s"
            % (state.get("posIndex", -1) + 1))


def rotate(reason="manual"):
    """Rotation changes the server itself: NEW server (next in verified
    list after current position) + NEW exit IP, verified live.
    Dead/same-IP candidates are skipped; bounded attempts, then
    keep the current working server — never leave phone offline."""
    if not state.get("enabled"):
        return
    with lock:
        state["state"] = "rotating"
    ensure_fresh()
    country = state.get("country", "")
    cands = _wait_candidates(country, deadline_s=30)
    cur = state.get("current") or {}
    cur_key = "%s:%s" % (cur.get("host"), cur.get("port"))
    start = state.get("posIndex", -1)
    # locate current in fresh ordered list (position may shift
    # after retest; identity wins over stored index)
    for i, (ms, e, r) in enumerate(cands):
        if "%s:%d" % (e["host"], e["port"]) == cur_key:
            start = i
            break
    ok = False
    if cands:
        n = len(cands)
        for step in range(1, min(n, 25) + 1):
            ms, e, r = cands[(start + step) % n]
            if "%s:%d" % (e["host"], e["port"]) == cur_key:
                continue
            if _try_entry(e, exclude_exit=state.get("exitIp", "")):
                state["note"] = ""
                ok = True
                break
    if not ok:
        with lock:
            if state.get("current"):
                state["state"] = "connected"
                state["note"] = "rotate-kept"
            else:
                state["state"] = "error"
                state["error"] = "no-working-server"
    log("rotate", reason, "ok" if ok else "kept current")


def watchdog():
    fails = 0
    while True:
        time.sleep(15)
        try:
            if not state.get("directIp"):
                state["directIp"] = direct_ip()
            if not state.get("enabled"):
                fails = 0
                continue
            # auto-rotate
            rm = state.get("rotateMin", 5)
            if rm and state.get("state") == "connected" and \
                    time.time() - state.get("lastRotate", 0) >= rm * 60:
                rotate("auto-%dmin" % rm)
                continue
            cur = state.get("current")
            if not cur:
                if state.get("state") == "error":
                    set_enabled(True)   # keep trying, never give up
                continue
            try:
                ip, ms = fetch_exit_ip_via(cur["host"], cur["port"],
                                           cur.get("user"),
                                           cur.get("password"),
                                           timeout=10)
                fails = 0
                with lock:
                    state["exitIp"] = ip
                    state["latencyMs"] = ms
                    state["trafficIp"] = ip
                    state["trafficOk"] = bool(
                        ip and ip != state.get("directIp"))
                    if state["state"] in ("error", "connecting"):
                        state["state"] = "connected"
                        state["error"] = ""
            except Exception:
                fails += 1
                log("watchdog upstream fail", fails)
                if fails >= 2:
                    fails = 0
                    rotate("fallback")
        except Exception as e:
            log("watchdog", e)


# ---------- local proxies -> chosen upstream ----------
def upstream():
    cur = state.get("current")
    if not state.get("enabled") or not cur:
        return None
    return cur


def relay(a, b):
    def pump(src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except Exception:
            pass
        try:
            dst.shutdown(socket.SHUT_WR)
        except Exception:
            pass
    t = threading.Thread(target=pump, args=(a, b), daemon=True)
    t.start()
    pump(b, a)
    for s in (a, b):
        try:
            s.close()
        except Exception:
            pass


def handle_local_socks(client):
    try:
        client.settimeout(30)
        head = _recvn(client, 2)
        if head[0] != 5:
            return
        _recvn(client, head[1])
        client.sendall(b"\x05\x00")
        req = _recvn(client, 4)
        cmd, atyp = req[1], req[3]
        if atyp == 1:
            dst = socket.inet_ntoa(_recvn(client, 4))
        elif atyp == 3:
            dst = _recvn(client, _recvn(client, 1)[0]).decode()
        elif atyp == 4:
            dst = socket.inet_ntop(socket.AF_INET6, _recvn(client, 16))
        else:
            return
        dport = struct.unpack("!H", _recvn(client, 2))[0]
        up = upstream()
        if up is None:
            client.sendall(b"\x05\x01\x00\x01\x00\x00\x00\x00\x00\x00")
            return
        if cmd == 1:  # CONNECT
            remote = socks5_connect(up["host"], up["port"], dst, dport,
                                    up.get("user"), up.get("password"),
                                    timeout=20)
            client.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01"
                           + struct.pack("!H", SOCKS_PORT))
            client.settimeout(None)
            remote.settimeout(None)
            relay(client, remote)
        elif cmd == 3:  # UDP ASSOCIATE
            udp_relay(client, up)
        else:
            client.sendall(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
    except Exception:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass


def udp_relay(client, up):
    """SOCKS5 UDP: ask upstream for UDP relay, forward datagrams.
    If upstream has no UDP, DNS still works via hev mapdns (domain
    names are sent to upstream on TCP CONNECT); other UDP fails."""
    ctrl = socket.create_connection((up["host"], up["port"]), timeout=15)
    ctrl.settimeout(15)
    user, password = up.get("user"), up.get("password")
    methods = b"\x00\x02" if user else b"\x00"
    ctrl.sendall(b"\x05" + bytes([len(methods)]) + methods)
    ver, method = _recvn(ctrl, 2)
    if method == 2:
        u = (user or "").encode(); p = (password or "").encode()
        ctrl.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
        _recvn(ctrl, 2)
    ctrl.sendall(b"\x05\x03\x00\x01\x00\x00\x00\x00\x00\x00")
    head = _recvn(ctrl, 4)
    if head[1] != 0:
        raise ConnectionError("udp associate refused")
    atyp = head[3]
    if atyp == 1:
        relay_host = socket.inet_ntoa(_recvn(ctrl, 4))
    elif atyp == 3:
        relay_host = _recvn(ctrl, _recvn(ctrl, 1)[0]).decode()
    else:
        relay_host = socket.inet_ntop(socket.AF_INET6, _recvn(ctrl, 16))
    relay_port = struct.unpack("!H", _recvn(ctrl, 2))[0]
    if relay_host in ("0.0.0.0", "::"):
        relay_host = up["host"]
    local = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    local.bind(("127.0.0.1", 0))
    local.settimeout(120)
    client.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01"
                   + struct.pack("!H", local.getsockname()[1]))
    peer = [None]

    def from_upstream():
        usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        usock.settimeout(120)
        udp_relay._up = usock
        while True:
            try:
                data, _ = usock.recvfrom(65535)
            except Exception:
                return
            if peer[0]:
                try:
                    local.sendto(data, peer[0])
                except Exception:
                    return
    threading.Thread(target=from_upstream, daemon=True).start()
    # keep ctrl open while client TCP lives; forward client datagrams
    client.settimeout(120)
    try:
        while True:
            try:
                data, addr = local.recvfrom(65535)
                peer[0] = addr
                udp_relay._up.sendto(data, (relay_host, relay_port))
            except socket.timeout:
                # check control connection still wanted
                client.settimeout(0.1)
                try:
                    if client.recv(1, socket.MSG_PEEK) == b"":
                        break
                except BlockingIOError:
                    pass
                except Exception:
                    break
                client.settimeout(120)
    finally:
        for s in (local, ctrl):
            try:
                s.close()
            except Exception:
                pass


def handle_local_http(client):
    try:
        client.settimeout(30)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 65536:
            chunk = client.recv(4096)
            if not chunk:
                return
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        lines = head.decode(errors="ignore").split("\r\n")
        method, target = lines[0].split(" ")[:2]
        up = upstream()
        if up is None:
            client.sendall(b"HTTP/1.1 502 VPN off\r\n\r\n")
            return
        if method.upper() == "CONNECT":
            host, _, port = target.rpartition(":")
            remote = socks5_connect(up["host"], up["port"],
                                    host.strip("[]"), int(port or 443),
                                    up.get("user"), up.get("password"),
                                    timeout=20)
            client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            if rest:
                remote.sendall(rest)
            client.settimeout(None)
            remote.settimeout(None)
            relay(client, remote)
        else:
            m = re.match(r"http://([^/:]+)(?::(\d+))?(/.*)?$", target)
            if not m:
                client.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                return
            host, port, path = m.group(1), int(m.group(2) or 80), \
                m.group(3) or "/"
            remote = socks5_connect(up["host"], up["port"], host, port,
                                    up.get("user"), up.get("password"),
                                    timeout=20)
            lines[0] = "%s %s HTTP/1.1" % (method, path)
            lines = [l for l in lines
                     if not l.lower().startswith("proxy-")]
            remote.sendall(("\r\n".join(lines) + "\r\n\r\n").encode()
                           + rest)
            client.settimeout(None)
            remote.settimeout(None)
            relay(client, remote)
    except Exception:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass


def serve_tcp(port, handler, name):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(128)
    log(name, "listening 127.0.0.1:%d" % port)
    while True:
        try:
            client, _ = srv.accept()
            threading.Thread(target=handler, args=(client,),
                             daemon=True).start()
        except Exception as e:
            log(name, "accept", e)
            time.sleep(0.5)


# ---------- status / API ----------
def flag(cc):
    if not cc or len(cc) != 2 or cc == "??":
        return "🌐"
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc.upper())


def country_name(cc, en=""):
    return KU_COUNTRY.get(cc, en or cc or "نەزانراو")


def status_json():
    # position from CURRENT verified order; identity wins, refresh
    # never resets it (server 10/200 -> ... -> 200 -> wrap to 1)
    ordered = working_entries(state.get("country", ""))
    cur0 = state.get("current") or {}
    dyn_idx, dyn_total = state.get("posIndex", -1), len(ordered)
    for i, (ms, e, r) in enumerate(ordered):
        if e["host"] == cur0.get("host") and e["port"] == cur0.get("port"):
            dyn_idx = i
            break
    with lock:
        cur = state.get("current") or {}
        rm = state.get("rotateMin", 5)
        nxt = 0
        if state.get("enabled") and rm and state.get("lastRotate"):
            nxt = max(0, int(state["lastRotate"] + rm * 60 - time.time()))
        return {
            "version": VERSION, "enabled": state["enabled"],
            "state": state["state"], "country": state.get("country", ""),
            "rotateMin": rm, "nextRotateIn": nxt,
            "exitIp": state.get("exitIp", ""),
            "prevExitIp": state.get("prevExitIp", ""),
            "prevServer": state.get("prevServer", ""),
            "directIp": state.get("directIp", ""),
            "trafficIp": state.get("trafficIp", ""),
            "trafficOk": state.get("trafficOk"),
            "latencyMs": state.get("latencyMs", 0),
            "server": ("%s:%s" % (cur.get("host"), cur.get("port")))
                      if cur else "",
            "serverCc": cur.get("cc", ""),
            "serverCountry": country_name(cur.get("cc", ""),
                                          cur.get("country", "")),
            "error": state.get("error", ""),
            "lastChange": state.get("lastChange", ""),
            "appInternal": True, "systemProxy": False,
            "listed": progress.get("listed", 0),
            "deduped": progress.get("deduped", 0),
            "total": progress.get("total", len(catalogue)),
            "tested": progress.get("tested", 0),
            "working": progress.get("working", 0),
            "countries": progress.get("countries", 0),
            "phase": progress.get("phase", "idle"),
            "fetchedAt": progress.get("fetchedAt", 0),
            "testedAt": progress.get("testedAt", 0),
            "sources": progress.get("sources", {}),
            "posIndex": dyn_idx,
            "posTotal": dyn_total,
            "note": state.get("note", ""),
            "own": [{"host": o["host"], "port": o["port"]}
                    for o in state.get("own", [])],
        }


def servers_json():
    countries = {}
    with lock:
        for e in catalogue:
            c = countries.setdefault(e["cc"], {
                "cc": e["cc"], "name": country_name(e["cc"],
                                                    e.get("country", "")),
                "en": e.get("country", ""), "flag": flag(e["cc"]),
                "listed": 0, "working": 0, "bestMs": 0})
            c["listed"] += 1
            r = results.get("%s:%d" % (e["host"], e["port"]))
            if r and r.get("ok"):
                c["working"] += 1
                if not c["bestMs"] or r["ms"] < c["bestMs"]:
                    c["bestMs"] = r["ms"]
    clist = sorted(countries.values(),
                   key=lambda c: (-c["working"], c["name"]))
    top = []
    for ms, e, r in working_entries("")[:60]:
        top.append({"host": e["host"], "port": e["port"], "cc": e["cc"],
                    "country": country_name(e["cc"], e.get("country", "")),
                    "flag": flag(e["cc"]), "ms": ms,
                    "exitIp": r["exitIp"]})
    return {"countries": clist, "top": top,
            "tested": progress.get("tested", 0),
            "total": progress.get("total", len(catalogue)),
            "working": progress.get("working", 0),
            "phase": progress.get("phase", "idle")}


PANEL = r"""<!DOCTYPE html><html lang="ckb" dir="rtl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>VPN</title><style>
*{box-sizing:border-box;font-family:system-ui,sans-serif}
body{margin:0;background:#171412;color:#f3e9dc;padding:14px}
.card{background:linear-gradient(160deg,#2a2320,#1e1917);border:1px solid #3d332c;
border-radius:18px;padding:16px;margin-bottom:12px;box-shadow:0 6px 18px #0008}
h1{font-size:20px;margin:0 0 4px}.sub{color:#b8a894;font-size:13px;line-height:1.7}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px}
.switch{width:74px;height:42px;border-radius:24px;background:#4a3f36;border:none;
position:relative;cursor:pointer;flex:none;transition:.2s}
.switch::after{content:"";position:absolute;top:4px;inset-inline-start:4px;width:34px;
height:34px;border-radius:50%;background:#e8dcc8;transition:.2s}
.switch.on{background:#c96f4a}.switch.on::after{transform:translateX(-32px)}
[dir=ltr] .switch.on::after{transform:translateX(32px)}
.big{font-size:26px;font-weight:700;direction:ltr;text-align:end;color:#e8a07c}
.btn{background:#c96f4a;color:#fff;border:none;border-radius:14px;padding:13px;
width:100%;font-size:16px;font-weight:700;cursor:pointer;margin-top:10px}
.btn2{background:#332a25;color:#f3e9dc;border:1px solid #4a3f36}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.chip{background:#332a25;border:1px solid #4a3f36;color:#f3e9dc;border-radius:999px;
padding:8px 14px;cursor:pointer;font-size:14px}
.chip.on{background:#c96f4a;border-color:#c96f4a;color:#fff}
input{width:100%;background:#241e1b;border:1px solid #4a3f36;color:#f3e9dc;
border-radius:12px;padding:12px;font-size:15px;margin-top:10px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}
.country{background:#241e1b;border:1px solid #3d332c;border-radius:14px;
padding:11px;cursor:pointer;text-align:start;color:#f3e9dc}
.country.on{border-color:#c96f4a;background:#3a2a22}
.country b{display:block;font-size:15px}.country span{color:#b8a894;font-size:12px}
.country .none{color:#d98a7a}
.bar{height:10px;background:#332a25;border-radius:6px;overflow:hidden;margin-top:8px}
.bar i{display:block;height:100%;background:#c96f4a;width:0;transition:.4s}
.warn{color:#e0b48a;font-size:12.5px;line-height:1.8}
.ok{color:#9fd08a}.bad{color:#e08a7a}.muted{color:#b8a894;font-size:13px;line-height:1.8}
.ltr{direction:ltr;unicode-bidi:isolate}
</style></head><body>
<div class="card"><div class="row"><div>
<h1 id="t-title">VPN — هەموو وڵاتەکان</h1>
<div class="sub" id="t-sub"></div></div>
<button id="sw" class="switch" onclick="toggle()"></button></div>
<div class="row" style="margin-top:12px"><div class="muted" id="st"></div>
<div class="big" id="exitIp">—</div></div>
<div class="muted" id="detail"></div>
<button class="btn" id="newip" onclick="newIp()"></button>
<div class="muted" id="rotateInfo"></div>
<div class="chips" id="rotateChips"></div></div>

<div class="card"><b id="t-counts"></b>
<div class="muted" id="counts"></div>
<div class="bar"><i id="bar"></i></div>
<div class="muted" id="progress"></div>
<button class="btn btn2" id="refresh" onclick="refresh()"></button></div>

<div class="card"><b id="t-countries"></b>
<input id="search" oninput="renderCountries()">
<div class="grid" id="countries"></div></div>

<div class="card"><b id="t-own"></b>
<div class="sub" id="t-ownsub"></div>
<input id="own" dir="ltr" placeholder="host:port:user:pass">
<button class="btn btn2" id="ownbtn" onclick="addOwn()"></button>
<div class="muted" id="ownlist"></div></div>

<div class="card warn" id="t-warn"></div>
<script>
const lang=new URLSearchParams(location.search).get('lang')||'ckb';
const L={
ckb:{dir:'rtl',title:'VPN — هەموو وڵاتەکان',sub:'یەک سویچ: سەدان سێرڤەری بەلاش لە هەموو وڵاتەکان، دانەدانە تاقی دەکرێنەوە، خێراترینە کارکەرەکە خۆکار هەڵدەبژێردرێت و هەر جارێک سێرڤەرەکە دەگۆڕێت. VPN بۆ هەموو مۆبایلەکەیە: هەموو ئەپەکانت بە VPNدا دەڕۆن و کاردەکەن.',
on:'داگیرساوە ✓',off:'کوژاوەتەوە',connecting:'پەیوەست دەبێت… سێرڤەرەکان دانەدانە تاقی دەکرێنەوە',rotating:'سێرڤەر دەگۆڕێت…',error:'هەڵە — سێرڤەری کارکەر نەدۆزرایەوە، خۆکار دیسان هەوڵ دەدات',
newip:'IPـی نوێ (سێرڤەری نوێ)',counts:'سێرڤەرەکان',countries:'وڵاتەکان — دەست لە وڵاتێک بدە',
search:'گەڕان بە ناوی وڵات…',refresh:'نوێکردنەوە و تاقیکردنەوەی هەموو سێرڤەرەکان دانەدانە',
own:'سێرڤەری خۆت زیاد بکە',ownsub:'SOCKS5ی خۆت: host:port یان host:port:user:pass',ownbtn:'زیادکردن',
warn:'⚠ سێرڤەرە بەلاشەکان خاوەنەکانیان نەزانراون. ماڵپەڕی HTTPS پارێزراوە، بەڵام وشەی نهێنی و بانک لە ڕێگەی ئەمانەوە مەنێرە. خێرایی دەگۆڕێت و هەندێک سێرڤەر دەمرن — خۆکار دەچێتە سێرڤەری دواتر.',
all:'هەموو وڵاتەکان (خێراترین)',working:'کارکەر',listed:'لیستکراو',tested:'تاقیکراوە',none:'ئێستا سێرڤەری کارکەر نییە',
realip:'IPـی ڕاستەقینەی خۆت',server:'سێرڤەر',nextrot:'گۆڕینی داهاتوو لە',sec:'چرکە',lastchg:'دوایین گۆڕین',autorot:'گۆڕینی خۆکارانەی سێرڤەر',min:'خولەک',off2:'کوژاوە',traffic:'IPـی ڕاستەقینەی ترافیک',pos:'سێرڤەر',prevgone:'سێرڤەرە پێشووەکە نەمابوو، چووینە سێرڤەری دوای ئەو',rotkept:'سێرڤەری نوێ نەدۆزرایەوە، هەر لەسەر ئەم سێرڤەرە مایتەوە'},
ar:{dir:'rtl',title:'VPN — كل الدول',sub:'مفتاح واحد: مئات الخوادم المجانية من كل الدول، تُختبر واحداً واحداً، يُختار الأسرع العامل تلقائياً ويتغير الخادم كل مرة. كل تطبيقاتك تمر عبر VPN.',
on:'متصل ✓',off:'مطفأ',connecting:'جارٍ الاتصال… تُختبر الخوادم واحداً واحداً',rotating:'جارٍ تغيير الخادم…',error:'خطأ — لم يوجد خادم عامل، ستتم إعادة المحاولة تلقائياً',
newip:'IP جديد (خادم جديد)',counts:'الخوادم',countries:'الدول — اضغط دولة',search:'ابحث باسم الدولة…',
refresh:'تحديث واختبار كل الخوادم واحداً واحداً',own:'أضف خادمك',ownsub:'SOCKS5 الخاص بك: host:port أو host:port:user:pass',ownbtn:'إضافة',
warn:'⚠ الخوادم المجانية أصحابها مجهولون. مواقع HTTPS محمية، لكن لا ترسل كلمات مرور أو بنك عبرها. السرعة تتغير وبعض الخوادم تموت — ينتقل تلقائياً للخادم التالي.',
all:'كل الدول (الأسرع)',working:'عامل',listed:'مدرج',tested:'تم اختباره',none:'لا يوجد خادم عامل الآن',
realip:'IP الحقيقي',server:'الخادم',nextrot:'التغيير التالي بعد',sec:'ثانية',lastchg:'آخر تغيير',autorot:'تغيير الخادم تلقائياً',min:'دقيقة',off2:'مطفأ',traffic:'IP الترافيك الحقيقي',pos:'الخادم',prevgone:'الخادم السابق اختفى، انتقلنا للخادم الذي بعده',rotkept:'لم يوجد خادم جديد، بقيت على هذا الخادم'},
en:{dir:'ltr',title:'VPN — all countries',sub:'One switch: hundreds of free servers from all countries, each tested one by one, fastest working picked automatically, server changes every rotation. All your apps go through the VPN.',
on:'Connected ✓',off:'Off',connecting:'Connecting… testing servers one by one',rotating:'Changing server…',error:'Error — no working server found, retrying automatically',
newip:'New IP (new server)',counts:'Servers',countries:'Countries — tap a country',search:'Search country…',
refresh:'Refresh and test every server one by one',own:'Add your own server',ownsub:'Your SOCKS5: host:port or host:port:user:pass',ownbtn:'Add',
warn:'⚠ Free servers have unknown owners. HTTPS sites are encrypted, but never send passwords or banking through them. Speed varies and servers die — it auto-moves to the next server.',
all:'All countries (fastest)',working:'working',listed:'listed',tested:'tested',none:'No working server now',
realip:'Your real IP',server:'Server',nextrot:'Next change in',sec:'s',lastchg:'Last change',autorot:'Auto server rotation',min:'min',off2:'Off',traffic:'Real traffic IP',pos:'Server',prevgone:'Previous server was gone, moved to the next one',rotkept:'No new server found, kept current server'}};
const t=L[lang]||L.ckb;document.documentElement.dir=t.dir;
for(const[id,k]of[['t-title','title'],['t-sub','sub'],['newip','newip'],['t-counts','counts'],
['t-countries','countries'],['refresh','refresh'],['t-own','own'],['t-ownsub','ownsub'],
['ownbtn','ownbtn'],['t-warn','warn']])document.getElementById(id).textContent=t[k];
document.getElementById('search').placeholder=t.search;
let S=null,COUNTRIES=[];
async function api(path,body){const r=await fetch(path,body?{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});return r.json();}
async function toggle(){if(!S)return;
 if(S.enabled){await api('/api/off',{});try{IpBridge.stopVpn()}catch(e){}}
 else{try{IpBridge.startVpn()}catch(e){} await api('/api/on',{});}
 try{IpBridge.notifyToggle()}catch(e){} poll();}
async function newIp(){await api('/api/rotate',{});poll();}
async function refresh(){await api('/api/refresh',{});poll();}
async function pick(cc){try{IpBridge.startVpn()}catch(e){}
 await api('/api/on',{country:cc,fresh:true});try{IpBridge.notifyToggle()}catch(e){}poll();}
async function setRotate(m){await api('/api/config',{rotateMin:m});poll();}
async function addOwn(){const v=document.getElementById('own').value.trim();if(!v)return;
 await api('/api/own',{add:v});document.getElementById('own').value='';poll();}
function renderCountries(){const q=document.getElementById('search').value.toLowerCase();
 const el=document.getElementById('countries');el.innerHTML='';
 const all=document.createElement('button');all.className='country'+(S&&!S.country?' on':'');
 all.innerHTML='<b>🌐 '+t.all+'</b><span>'+(S?S.working:0)+' '+t.working+' / '+(S?S.total:0)+'</span>';
 all.onclick=()=>pick('');el.appendChild(all);
 for(const c of COUNTRIES){if(q&&!(c.name.toLowerCase().includes(q)||
   (c.en||'').toLowerCase().includes(q)||c.cc.toLowerCase().includes(q)))continue;
  const b=document.createElement('button');
  b.className='country'+(S&&S.country===c.cc?' on':'');
  b.innerHTML='<b>'+c.flag+' '+c.name+'</b><span>'+c.cc+' · '+
   (c.working?c.working+' '+t.working+' · '+c.bestMs+'ms'
             :'<span class="none">'+t.none+'</span>')+
   ' / '+c.listed+' '+t.listed+'</span>';
  b.onclick=()=>pick(c.cc);el.appendChild(b);}}
async function poll(){try{S=await api('/api/status');
 const sv=await api('/api/servers');COUNTRIES=sv.countries;
 document.getElementById('sw').className='switch'+(S.enabled?' on':'');
 document.getElementById('st').textContent=
  S.state==='connected'?t.on:S.state==='connecting'?t.connecting:
  S.state==='rotating'?t.rotating:S.state==='error'?t.error:t.off;
 document.getElementById('exitIp').textContent=S.exitIp||'—';
 document.getElementById('detail').innerHTML=S.server?
  t.server+': <span class="ltr">'+S.server+'</span> · '+S.serverCountry+
  ' · '+S.latencyMs+'ms · '+t.pos+' '+(S.posIndex+1)+'/'+S.posTotal+
  (S.note==='prev-gone'?'<br><span class="bad">'+t.prevgone+'</span>':'')+
  (S.note==='rotate-kept'?'<br><span class="bad">'+t.rotkept+'</span>':'')+
  '<br>'+t.realip+': <span class="ltr">'+S.directIp+'</span>'+
  '<br>'+t.traffic+': <span class="ltr '+(S.trafficOk?'ok':'bad')+'">'+
  (S.trafficIp||'—')+'</span>':'';
 document.getElementById('rotateInfo').innerHTML=S.enabled?
  t.autorot+': '+(S.rotateMin?S.rotateMin+' '+t.min:t.off2)+
  (S.nextRotateIn?' · '+t.nextrot+' '+S.nextRotateIn+' '+t.sec:'')+
  (S.prevServer?'<br>'+t.lastchg+' '+S.lastChange+': <span class="ltr">'+
   S.prevServer+' ('+S.prevExitIp+') → '+S.server+' ('+S.exitIp+')</span>':''):'';
 const rc=document.getElementById('rotateChips');rc.innerHTML='';
 for(const m of[0,1,5,10,30]){const c=document.createElement('button');
  c.className='chip'+(S.rotateMin===m?' on':'');
  c.textContent=m?m+' '+t.min:t.off2;c.onclick=()=>setRotate(m);rc.appendChild(c);}
 document.getElementById('counts').textContent=
  S.total+' '+t.listed+' · '+S.working+' '+t.working+' · '+
  S.countries+' 🌐 · '+S.listed+' / '+S.deduped;
 document.getElementById('bar').style.width=
  (S.total?Math.round(100*S.tested/S.total):0)+'%';
 document.getElementById('progress').textContent=
  t.tested+' '+S.tested+' / '+S.total+' · '+S.working+' '+t.working+
  (S.phase==='testing'||S.phase==='fetching'?' …':' ✓');
 document.getElementById('ownlist').textContent=
  S.own.map(o=>o.host+':'+o.port).join('  ');
 renderCountries();
}catch(e){}}
poll();setInterval(poll,2500);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            self._send(200, PANEL, "text/html")
        elif path == "/health":
            self._send(200, json.dumps({"ok": True, "version": VERSION}))
        elif path == "/api/status":
            self._send(200, json.dumps(status_json()))
        elif path == "/api/servers":
            self._send(200, json.dumps(servers_json()))
        elif path == "/api/directip":
            ip = direct_ip()
            if ip:
                state["directIp"] = ip
            self._send(200, json.dumps({"directIp": ip}))
        else:
            self._send(404, "{}")

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            body = {}
        if path == "/api/on":
            country = body.get("country")  # None = resume position
            threading.Thread(
                target=set_enabled,
                args=(True, country, bool(body.get("fresh"))),
                daemon=True).start()
        elif path == "/api/off":
            set_enabled(False)
        elif path == "/api/rotate":
            threading.Thread(target=rotate, args=("manual",),
                             daemon=True).start()
        elif path == "/api/refresh":
            ensure_fresh(force=True)
        elif path == "/api/config":
            if "rotateMin" in body:
                state["rotateMin"] = int(body["rotateMin"])
                save_state()
            if "country" in body:
                state["country"] = body["country"]
                save_state()
        elif path == "/api/own":
            add = (body.get("add") or "").strip()
            parts = add.split(":")
            if len(parts) >= 2 and _valid_host_port(parts[0], parts[1]):
                own = [o for o in state.get("own", [])
                       if not (o["host"] == parts[0]
                               and o["port"] == int(parts[1]))]
                own.append({"host": parts[0], "port": int(parts[1]),
                            "user": parts[2] if len(parts) > 2 else None,
                            "password": parts[3] if len(parts) > 3 else None})
                state["own"] = own
                save_state()
                ensure_fresh(force=True)
        elif path == "/api/verifytraffic":
            def verify():
                cur = state.get("current")
                if cur and state.get("enabled"):
                    try:
                        ip, ms = fetch_exit_ip_via(
                            cur["host"], cur["port"], cur.get("user"),
                            cur.get("password"), timeout=12)
                        state["trafficIp"] = ip
                        state["trafficOk"] = bool(
                            ip and ip != state.get("directIp"))
                        state["exitIp"] = ip
                        state["latencyMs"] = ms
                    except Exception:
                        state["trafficOk"] = False
            threading.Thread(target=verify, daemon=True).start()
        else:
            self._send(404, "{}")
            return
        self._send(200, json.dumps(status_json()))


def main():
    os.makedirs(STATE_DIR, exist_ok=True)
    keep = load_state()
    load_cache()
    if not catalogue and FALLBACK:
        # offline fallback only until first live fetch completes
        catalogue.extend(FALLBACK)
        progress["total"] = len(catalogue)
    threading.Thread(target=serve_tcp,
                     args=(SOCKS_PORT, handle_local_socks, "socks"),
                     daemon=True).start()
    threading.Thread(target=serve_tcp,
                     args=(HTTP_PORT, handle_local_http, "http-proxy"),
                     daemon=True).start()
    threading.Thread(target=watchdog, daemon=True,
                     name="vpn-watchdog").start()

    def boot():
        state["directIp"] = direct_ip()
        ensure_fresh()          # live refresh + test every server
        if keep.get("enabled"):
            log("auto-resume VPN (was on)")
            set_enabled(True)
    threading.Thread(target=boot, daemon=True).start()
    log("vpn-manager", VERSION, "panel 127.0.0.1:%d" % API_PORT)
    ThreadingHTTPServer(("127.0.0.1", API_PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
