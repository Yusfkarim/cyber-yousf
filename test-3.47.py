#!/usr/bin/env python3
"""Cyber Yousf 3.47 tests: unit (sequence/wrap/resume/skip) +
integration against live backend on 127.0.0.1:4110 (Fly)."""
import importlib.util, json, os, sys, time, urllib.request

os.environ["CYBER_VPN_DIR"] = "/tmp/cyber-vpn-unit"
spec = importlib.util.spec_from_file_location(
    "vpn", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "vpn-manager.py"))
vpn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vpn)

PASS = []
def check(name, cond, extra=""):
    PASS.append((name, bool(cond), extra))
    print(("PASS" if cond else "FAIL"), name, extra)

# ---- unit: sequence 1->2->...->last->wrap 1, resume, skip dead ----
entries = [{"host": "10.0.0.%d" % i, "port": 1080, "cc": "DE",
            "country": "Germany", "src": "t", "srcMs": i}
           for i in range(1, 6)]  # 5 servers
vpn.catalogue = entries
vpn.results = {"10.0.0.%d:1080" % i: {"ok": True, "ms": i * 100,
               "exitIp": "1.1.1.%d" % i, "at": 0} for i in range(1, 6)}
vpn.state.update({"enabled": True, "country": "", "directIp": "9.9.9.9",
                  "current": None, "posIndex": -1, "exitIp": ""})
dead = set()
def fake_try(entry, exclude_exit=""):
    key = "%s:%d" % (entry["host"], entry["port"])
    if key in dead:
        vpn.results[key] = {"ok": False, "ms": 0, "exitIp": "", "at": 0}
        return False
    ip = "1.1.1." + entry["host"].split(".")[-1]
    if exclude_exit and ip == exclude_exit:
        return False
    ordered = vpn.working_entries("")
    idx = [i for i, (m, e, r) in enumerate(ordered)
           if e["host"] == entry["host"]][0]
    vpn.state.update({"current": dict(entry), "exitIp": ip,
                      "posIndex": idx, "posTotal": len(ordered),
                      "state": "connected"})
    return True
vpn._try_entry = fake_try
vpn.ensure_fresh = lambda force=False: False
vpn._wait_candidates = lambda c, deadline_s=90: vpn.working_entries(c)

check("first connect = fastest #1", vpn.connect_fastest("")
      and vpn.state["posIndex"] == 0, str(vpn.state["current"]))
seq = [vpn.state["current"]["host"]]
for _ in range(5):
    vpn.rotate("unit")
    seq.append(vpn.state["current"]["host"])
check("sequence 1-2-3-4-5-wrap-1",
      seq == ["10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.4",
              "10.0.0.5", "10.0.0.1"], str(seq))
# resume: off/on keeps same server (position 3 example)
vpn.rotate("unit"); vpn.rotate("unit")   # now #3
check("at #3", vpn.state["posIndex"] == 2, vpn.state["current"]["host"])
vpn.set_enabled(False)
check("off keeps server+position",
      vpn.state["current"]["host"] == "10.0.0.3"
      and vpn.state["posIndex"] == 2)
vpn.state["enabled"] = True
check("resume same server, not #1", vpn.connect_resume()
      and vpn.state["current"]["host"] == "10.0.0.3")
# dead saved server -> NEXT after it, not #1
dead.add("10.0.0.3:1080")
check("dead saved -> next (#4), not #1", vpn.connect_resume()
      and vpn.state["current"]["host"] == "10.0.0.4"
      and vpn.state["note"] == "prev-gone", vpn.state["current"]["host"])
# rotate skips dead in sequence
dead.add("10.0.0.5:1080")
vpn.rotate("unit")
check("rotate skips dead #5 -> wraps #1",
      vpn.state["current"]["host"] == "10.0.0.1",
      vpn.state["current"]["host"])
# country mode sequence within country
vpn.catalogue = entries + [{"host": "10.0.1.1", "port": 1080, "cc": "US",
                            "country": "United States", "src": "t",
                            "srcMs": 1},
                           {"host": "10.0.1.2", "port": 1080, "cc": "US",
                            "country": "United States", "src": "t",
                            "srcMs": 2}]
vpn.results.update({"10.0.1.1:1080": {"ok": True, "ms": 50,
                    "exitIp": "2.2.2.1", "at": 0},
                    "10.0.1.2:1080": {"ok": True, "ms": 60,
                    "exitIp": "2.2.2.2", "at": 0}})
vpn.state["country"] = "US"
check("country fastest", vpn.connect_fastest("US")
      and vpn.state["current"]["host"] == "10.0.1.1")
vpn.rotate("unit")
check("country next", vpn.state["current"]["host"] == "10.0.1.2")
vpn.rotate("unit")
check("country wrap after last", vpn.state["current"]["host"] == "10.0.1.1")
# panel/API shape + no Tor text
st = vpn.status_json()
check("status has position/counts",
      "posIndex" in st and "working" in st and "countries" in st)
check("panel no Tor text", "Tor" not in vpn.PANEL)
check("sources >= 7", len(vpn.SOURCES) >= 7, str(len(vpn.SOURCES)))
check("fallback labelled offline",
      all(e["src"] == "offline-fallback" for e in vpn.FALLBACK)
      and len(vpn.FALLBACK) >= 10, str(len(vpn.FALLBACK)))

if "--integration" in sys.argv:
    B = "http://127.0.0.1:4110"
    def api(path, body=None):
        req = urllib.request.Request(
            B + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    def wait_state(want, timeout=120):
        t0 = time.time()
        while time.time() - t0 < timeout:
            s = api("/api/status")
            if s["state"] == want:
                return s
            time.sleep(2)
        return api("/api/status")
    s = api("/api/status")
    print("live counts listed/deduped/total/tested/working/countries:",
          s["listed"], s["deduped"], s["total"], s["tested"],
          s["working"], s["countries"], s["phase"])
    check("hundreds listed+tested", s["total"] >= 500
          and s["tested"] >= 500, "%d/%d" % (s["tested"], s["total"]))
    check("hundreds working", s["working"] >= 100, str(s["working"]))
    check("many countries", s["countries"] >= 50, str(s["countries"]))
    api("/api/on", {"country": "", "fresh": True})
    s = wait_state("connected")
    check("connect fastest verified", s["state"] == "connected"
          and s["exitIp"] and s["exitIp"] != s["directIp"],
          "%s %s pos %d/%d %dms" % (s["server"], s["exitIp"],
          s["posIndex"] + 1, s["posTotal"], s["latencyMs"]))
    # real fetch through local HTTP proxy + SOCKS = VPN exit
    import subprocess
    out = subprocess.run(["curl", "-s", "-m", "20", "-x",
                          "http://127.0.0.1:10809",
                          "http://api.ipify.org"],
                         capture_output=True, text=True).stdout.strip()
    check("local http proxy exit = VPN IP", out == s["exitIp"], out)
    out2 = subprocess.run(["curl", "-s", "-m", "20", "--socks5-hostname",
                           "127.0.0.1:10808", "http://api.ipify.org"],
                          capture_output=True, text=True).stdout.strip()
    check("local socks exit = VPN IP", out2 == s["exitIp"], out2)
    first = (s["server"], s["exitIp"], s["posIndex"])
    api("/api/rotate", {})
    s = wait_state("connected")
    check("rotate = new server + new IP, next position",
          s["server"] != first[0] and s["exitIp"] != first[1],
          "%s/%s -> %s/%s pos %d->%d" % (first[0], first[1],
          s["server"], s["exitIp"], first[2] + 1, s["posIndex"] + 1))
    second = (s["server"], s["exitIp"], s["posIndex"])
    api("/api/off", {})
    time.sleep(1)
    api("/api/on", {})   # resume
    s = wait_state("connected")
    check("off/on resumes SAME server (not #1)",
          s["server"] == second[0],
          "%s pos %d/%d" % (s["server"], s["posIndex"] + 1, s["posTotal"]))
    api("/api/on", {"country": "DE", "fresh": True})
    s = wait_state("connected")
    check("country DE connect", s["serverCc"] == "DE",
          "%s %s pos %d/%d" % (s["server"], s["exitIp"],
          s["posIndex"] + 1, s["posTotal"]))
    de1 = s["server"]
    api("/api/rotate", {})
    s = wait_state("connected")
    check("country rotate stays DE, new server",
          s["serverCc"] == "DE" and s["server"] != de1,
          "%s -> %s" % (de1, s["server"]))
    api("/api/off", {})

fails = [p for p in PASS if not p[1]]
print("TOTAL %d PASS %d FAIL %s" % (len(PASS) - len(fails),
      len(fails), [f[0] for f in fails]))
sys.exit(1 if fails else 0)
