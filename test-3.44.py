#!/usr/bin/env python3
"""3.44 Tor IP Changer tests: bundled tor/privoxy/lyrebird (zero
download), error-detail surfacing, apk fallback, + 3.43 regression.
FAILS: [] required."""
import ast, hashlib, importlib.util, json, os, pathlib, platform
import struct, tarfile, tempfile, threading, time
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: fails.append(name)

c = (ROOT/"app/assets/claude-chat.py").read_text()
x = (ROOT/"app/AndroidManifest.xml").read_text()
java = (ROOT/"app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
ip = (ROOT/"app/assets/ip-changer.py").read_text()
build = (ROOT/"build.sh").read_text()
bundle_path = ROOT/"app/assets/tor-bundle.tar.gz"
ck("version 3.44/65", 'versionName="3.44"' in x and 'versionCode="65"' in x)
ck("ui v3.44", "v3.44</span>" in c)
ck("access card ku", "گۆڕەری IP — Tor" in java and "openIpPanel()" in java)
ck("panel ku/ar/en", all(s in ip for s in ["گۆڕەری IP — تۆڕی Tor","مغيّر IP — شبكة Tor","IP Changer — Tor network"]))
ck("panel rtl/ltr", "document.documentElement.dir=(lang==='en')?'ltr':'rtl'" in ip)
ck("panel mock states", all(s in ip for s in ["mockState","'connecting'","'connected'","'installing'","'error'"]))
ck("panel honest warn", "not a full-device tunnel" in ip and "block Tor exit" in ip)
ck("panel no-download text ku/ar/en", all(s in ip for s in [
    "دادەمەزرێت لەناو ئەپەکە… بێ دابەزاندن",
    "جارٍ التثبيت من داخل التطبيق… بدون تنزيل",
    "Installing from inside the app… no download"]))
ck("panel error detail ku/ar/en", all(s in ip for s in [
    "وردەکاری هەڵە (لۆگی ڕاستەقینە)", "تفاصيل الخطأ (السجل الحقيقي)",
    "Error detail (real log)", 'id="errdetail"', "errdetailpre",
    "s.errorDetail"]))
ck("java syncs bundle into alpine", "syncTorBundle()" in java
   and "usr/local/share/cyber/tor-bundle.tar.gz" in java
   and 'getAssets().openFd("tor-bundle.tar.gz")' in java)
ck("build.sh requires bundle", "app/assets/tor-bundle.tar.gz missing" in build
   and "cyber-yousf-3.44.apk" in build)
ck("bundle asset present", bundle_path.is_file()
   and bundle_path.stat().st_size > 7_000_000,
   str(bundle_path.stat().st_size) if bundle_path.is_file() else "missing")
mk = (ROOT/"make-tor-bundle.py").read_text()
ck("make-tor-bundle pinned", all(s in mk for s in [
    "tor\", \"0.4.9.18-r0", "privoxy\", \"3.0.34-r3",
    "lyrebird\", \"0.6.1-r6", "libseccomp\", \"2.6.2-r0",
    "3d86a08523d40ae21fbe5bacf018d789b638b98aeb04905241eaec8271260a9d",
    "dl-cdn.alpinelinux.org/alpine/v3.22"]))
# Java proxy set/restore/watchdog/stale/data (static, phone-only paths)
ck("proxy prev saved only if not ours", "if (!ours.equals(cur))" in java and "ipPrevProxy" in java)
ck("proxy set+verify", "settings put global http_proxy \" + ours" in java and "ipProxySetByUs = ours.equals(verify)" in java)
ck("proxy restore prev/:0", '":0"' in java and "restoreSystemProxy()" in java)
ck("watchdog clears dead proxy", "down >= 3" in java and "backend down, clearing proxy" in java and "Tor \" + state + \", clearing proxy" in java)
ck("stale proxy cleanup", "stale proxy found, clearing" in java and "checkStaleIpProxy()" in java)
ck("relaunch proxy reapply", "Relaunch auto-apply" in java)
ck("backend supervisor autostart", "ensureIpBackend();\n                    checkStaleIpProxy();" in java)
ck("data cycle max5+restore finally", "attempt <= 5" in java and "svc data enable" in java and "airplane_mode_on 0" in java and "Connectivity is ALWAYS restored (finally)" in java)
ck("agent routing env+no_proxy", "ipRoutingOn()" in java and '"no_proxy", "127.0.0.1,localhost"' in java)
ck("sessions not wiped routing", "sessions never wiped" in java)
# 3.42/3.41 regression
ck("speed kept", "SPEED v3.42" in java and "instant_fast_do" in c)
ck("one closed think card", "turnThinkParts" in c and "pruneEmptyThink" in c)
ck("watchdog180/stop/vpn kept", "CYBER_NO_PROGRESS_S" in c and "_request_stop" in c and "is_genuine_oc_limit" in c)

tmp = tempfile.mkdtemp(prefix="cyber344-")
prefix = tmp + "/rootfs"
os.environ.update({"CYBER_IP_HOME": tmp+"/base", "CYBER_IP_STATE": tmp+"/state.json",
                   "CYBER_IP_BRIDGES": tmp+"/bridges.txt",
                   "CYBER_TOR_PREFIX": prefix,
                   "CYBER_TOR_BUNDLE": str(bundle_path)})
spec = importlib.util.spec_from_file_location("ip_changer", ROOT/"app/assets/ip-changer.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
mod.APPINTERNAL_FILE = tmp+"/appinternal"
ck("auto-rotate default 5", mod.S["autoRotateMin"] == 5)
ck("defaults appInternal+systemProxy on", mod.S["appInternal"] is True and mod.S["systemProxy"] is True)
ck("ports", (mod.PORT, mod.PRIVOXY_PORT, mod.SOCKS_PORT, mod.CONTROL_PORT) == (4110, 8119, 9052, 9053))
ck("bundle id matches make script", mod.BUNDLE_ID in mk, mod.BUNDLE_ID)

# ---------- bundle contents: ELF aarch64 + lib closure ----------
def elf_needed(path):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF" and d[4] == 2 and d[5] == 1
    machine = struct.unpack_from("<H", d, 18)[0]
    phoff = struct.unpack_from("<Q", d, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", d, 54)
    loads, dyn, interp = [], None, ""
    for i in range(phnum):
        off = phoff + i*phentsize
        p_type = struct.unpack_from("<I", d, off)[0]
        p_offset, p_vaddr, _pp, p_filesz = struct.unpack_from("<QQQQ", d, off+8)
        if p_type == 1: loads.append((p_vaddr, p_offset, p_filesz))
        elif p_type == 2: dyn = (p_offset, p_filesz)
        elif p_type == 3:
            interp = d[p_offset:p_offset+p_filesz].split(b"\0")[0].decode()
    needed = []
    if dyn:
        entries, strtab = [], None
        for j in range(dyn[1]//16):
            tag, val = struct.unpack_from("<qQ", d, dyn[0]+j*16)
            entries.append((tag, val))
            if tag == 5: strtab = val
        so = strtab
        for va, off, sz in loads:
            if va <= strtab < va+sz: so = off + (strtab-va)
        for tag, val in entries:
            if tag == 1:
                needed.append(d[so+val:d.index(b"\0", so+val)].decode())
    return machine, interp, needed

with tarfile.open(bundle_path, "r:gz") as tf:
    names = tf.getnames()
    manifest = json.load(tf.extractfile("usr/share/cyber-tor/bundle.json"))
ck("bundle members exact", sorted(names) == sorted([
    "usr/bin/lyrebird", "usr/bin/obfs4proxy", "usr/bin/tor",
    "usr/lib/libseccomp.so.2", "usr/lib/libseccomp.so.2.6.2",
    "usr/sbin/privoxy", "usr/share/cyber-tor/bundle.json"]), str(names))
ck("bundle no geoip (size)", not any("geoip" in n for n in names))
ck("bundle manifest id+packages", manifest["bundleId"] == mod.BUNDLE_ID
   and [p["name"] for p in manifest["packages"]] ==
       ["tor", "privoxy", "lyrebird", "libseccomp"]
   and manifest["arch"] == "aarch64")

# rootfs library set (cache list if present, else stream the tar)
rootfs_libs = set()
cache_list = ROOT/"work-344/rootfs-list.txt"
if cache_list.is_file():
    rootfs_names = cache_list.read_text().splitlines()
else:
    with tarfile.open(ROOT/"app/assets/rootfs.tar.gz", "r:gz") as tf:
        rootfs_names = tf.getnames()
for n in rootfs_names:
    if "/lib/" in n or n.startswith("lib/"):
        rootfs_libs.add(os.path.basename(n))
ck("rootfs is alpine aarch64 musl", "lib/ld-musl-aarch64.so.1" in rootfs_names
   and "etc/apk/repositories" in rootfs_names)

# ---------- fresh install, download BLOCKED ----------
# Any apk/download attempt during ensure_installed fails the test.
apk_attempts = []
real_apk_add, real_run_apk = mod.apk_add, mod.run_apk
def blocked_apk(*a, **k):
    apk_attempts.append(a)
    return False, ["BLOCKED in test"]
mod.apk_add = blocked_apk
mod.run_apk = blocked_apk
# aarch64 binaries cannot exec on this x86_64 server; simulate the
# phone verify success, but first prove real verify captures detail.
real_verify = mod.verify_binaries
ck("fresh: nothing installed", not mod.installed() and not mod.transport_bin())
t0 = time.time()
ok_extract, elines = mod.extract_bundle()
ck("fresh extract ok (no network)", ok_extract, "; ".join(elines[-2:]))
ck("binaries present+exec", mod.installed() and bool(mod.transport_bin())
   and mod.tor_bin().endswith("/usr/bin/tor")
   and mod.privoxy_bin().endswith("/usr/sbin/privoxy")
   and mod.transport_bin().endswith("/usr/bin/obfs4proxy"))
for rel in ("usr/bin/tor", "usr/sbin/privoxy", "usr/bin/lyrebird",
            "usr/lib/libseccomp.so.2.6.2"):
    p = os.path.join(prefix, rel)
    machine, interp, needed = elf_needed(p)
    bundle_libs = {"libseccomp.so.2"}
    missing = [n for n in needed
               if n not in rootfs_libs and n not in bundle_libs]
    ck("ELF aarch64+closure " + rel,
       machine == 183 and not missing
       and (interp in ("", "/lib/ld-musl-aarch64.so.1")),
       "needed=%s missing=%s interp=%s" % (needed, missing, interp))
    meta = manifest["files"][rel]
    data = open(p, "rb").read()
    ck("manifest hash " + rel, len(data) == meta["size"]
       and hashlib.sha256(data).hexdigest() == meta["sha256"])
ck("libseccomp symlink", os.readlink(os.path.join(
    prefix, "usr/lib/libseccomp.so.2")) == "libseccomp.so.2.6.2")
if platform.machine() != "aarch64":
    vok, vlines = real_verify()
    ck("verify on wrong arch fails with detail", not vok
       and any("tor --version" in l for l in vlines), str(vlines))
mod.verify_binaries = lambda: (True, ["tor --version rc=0: Tor version 0.4.9.18.",
                                     "privoxy --version rc=0: Privoxy version 3.0.34"])
# wipe extracted files to prove ensure_installed does the whole job
import shutil
shutil.rmtree(prefix)
mod.S.update(state="off", enabled=True, error="", errorDetail="")
ck("ensure_installed bundled, download blocked",
   mod.ensure_installed() is True and apk_attempts == []
   and mod.S["bundle"] == "bundled" and mod.S["installPct"] == 100
   and mod.bundle_marker_ok(), "apk_attempts=%s" % apk_attempts)
print("INFO fresh bundled install seconds %.2f" % (time.time()-t0))
# idempotent: second call must not re-extract
extract_calls = []
real_extract = mod.extract_bundle
mod.extract_bundle = lambda: extract_calls.append(1) or real_extract()
ck("ensure_installed idempotent", mod.ensure_installed() is True
   and extract_calls == [] and apk_attempts == [])
# self-heal: delete tor, marker stays -> re-extract restores it
os.remove(os.path.join(prefix, "usr/bin/tor"))
ck("self-heal missing tor", mod.ensure_installed() is True
   and extract_calls == [1] and mod.installed())
# corrupt marker -> re-extract
pathlib.Path(mod._marker_path()).write_text("stale\n")
ck("self-heal stale marker", mod.ensure_installed() is True
   and extract_calls == [1, 1] and mod.bundle_marker_ok())
mod.extract_bundle = real_extract
mod.apk_add, mod.run_apk = real_apk_add, real_run_apk

# ---------- error detail surfacing (bundle+apk both fail) ----------
saved_paths = mod.BUNDLE_PATHS
mod.BUNDLE_PATHS = [tmp+"/no-such-bundle.tar.gz"]
shutil.rmtree(prefix)
mod.verify_binaries = lambda: (False, ["tor --version failed: missing"])
mod.apk_add = lambda pkgs, note, timeout=420: (
    False, ["== apk attempt 1/3 via https://dl-cdn.alpinelinux.org/alpine ==",
            "ERROR: unable to select packages:",
            "  tor (no such package): required by: world[tor]",
            "apk rc=1"])
real_which = mod.shutil.which
mod.shutil.which = lambda n: "/sbin/apk" if n == "apk" else real_which(n)
mod.S.update(state="off", enabled=True, error="", errorDetail="")
ck("install fail honest + real detail",
   mod.ensure_installed() is False
   and mod.S["state"] == "error" and mod.S["error"] == "install_failed"
   and "tor-bundle.tar.gz not found" in mod.S["errorDetail"]
   and "ERROR: unable to select packages" in mod.S["errorDetail"]
   and "apk rc=1" in mod.S["errorDetail"],
   mod.S["errorDetail"][-200:])
st = mod.status_json()
ck("status_json carries errorDetail+bundled flag",
   "ERROR: unable" in st["errorDetail"] and st["bundled"] is False
   and "_installDetail" not in st)
mod.BUNDLE_PATHS = saved_paths
mod.shutil.which = real_which
mod.apk_add = real_apk_add
mod.verify_binaries = lambda: (True, ["ok"])
ck("recover after failure (bundle back)",
   mod.ensure_installed() is True and mod.installed())

# ---------- apk fallback mechanics ----------
rc, lines = real_run_apk(["/bin/sh", "-c",
                          "echo hello-real-error; echo '(1/2) Installing x'; exit 3"],
                         "test", timeout=30)
ck("run_apk captures real output+rc", rc == 3
   and any("hello-real-error" in l for l in lines)
   and mod.S["installPct"] == 50, str(lines))
# resolv.conf fix
os.makedirs(prefix+"/etc", exist_ok=True)
pathlib.Path(prefix+"/etc/resolv.conf").write_text("")
note = mod.fix_resolv_conf()
ck("resolv.conf empty -> public DNS", "1.1.1.1" in note
   and "nameserver 8.8.8.8" in pathlib.Path(prefix+"/etc/resolv.conf").read_text())
pathlib.Path(prefix+"/etc/resolv.conf").write_text("nameserver 9.9.9.9\n")
note = mod.fix_resolv_conf()
ck("resolv.conf existing preserved", "9.9.9.9" in note
   and pathlib.Path(prefix+"/etc/resolv.conf").read_text() == "nameserver 9.9.9.9\n")
# mirrors + repositories-file + timeout, backoff patched out
apk_calls = []
mod.shutil.which = lambda n: "/sbin/apk" if n == "apk" else real_which(n)
mod.run_apk = lambda args, note, timeout=420: apk_calls.append(
    (args, pathlib.Path(mod.BASE+"/apk-repositories").read_text())) or (1, ["fail-line"])
real_sleep = time.sleep
mod.time.sleep = lambda s: None
mod.S.update(state="installing")
ok, detail = real_apk_add(["tor", "privoxy"], "tor+privoxy")
mod.shutil.which = real_which
mod.time.sleep = real_sleep
mod.run_apk = real_run_apk
ck("apk fallback tries 3 mirrors", not ok and len(apk_calls) == 3
   and all("--repositories-file" in a and "--timeout" in a
           and a[-2:] == ["tor", "privoxy"] for a, _r in apk_calls)
   and "https://dl-cdn.alpinelinux.org/alpine/v3.22/main" in apk_calls[0][1]
   and "http://dl-cdn.alpinelinux.org/alpine/v3.22/community" in apk_calls[1][1]
   and "mirror.leaseweb.com/alpine/v3.22/main" in apk_calls[2][1],
   str([r.splitlines()[0] for _a, r in apk_calls]))
ck("apk fallback detail has attempts", detail.count(
    "fail-line") == 3 and any("attempt 3/3" in l for l in detail))

# ---------- config generation (3.43 regression) ----------
tr = mod.torrc_text("/data/tor")
ck("torrc direct", "SocksPort 127.0.0.1:9052" in tr and "ControlPort 127.0.0.1:9053" in tr
   and "CookieAuthentication 1" in tr and "UseBridges" not in tr and "ClientOnly 1" in tr)
b = mod.FALLBACK_BRIDGES[0]
trb = mod.torrc_text("/data/tor", [b], "/usr/bin/obfs4proxy", 300)
ck("torrc bridges", "UseBridges 1" in trb and "ClientTransportPlugin obfs4 exec /usr/bin/obfs4proxy" in trb
   and ("Bridge "+b) in trb and "MaxCircuitDirtiness 300" in trb)
pv = mod.privoxy_text()
ck("privoxy socks5t remote dns", "listen-address 127.0.0.1:8119" in pv
   and "forward-socks5t / 127.0.0.1:9052 ." in pv and "enable-remote-toggle 0" in pv)
ck("parse bootstrap", mod.parse_bootstrap("x Bootstrapped 10% y Bootstrapped 65%") == 65
   and mod.parse_bootstrap("none") is None)
ck("valid bridge", mod.valid_bridge(b) and not mod.valid_bridge("obfs4 junk") and not mod.valid_bridge(""))

# NEWNYM retry same->same->new
mod.fetch_country = lambda ip_: "Netherlands"
mod.S.update(enabled=True, state="connected", exitIp="1.1.1.1", autoRotateMin=5)
seq = iter([("1.1.1.1",100),("1.1.1.1",100),("2.2.2.2",800)])
sleeps=[]; nnym=[]
r = mod.rotate_ip(_newnym=lambda: nnym.append(1), _fetch=lambda: next(seq), _sleep=sleeps.append)
ck("newnym retry same->new", r["ok"] and r["attempts"]==3 and r["new"]=="2.2.2.2" and len(nnym)==3, str(r))
ck("rotate next +300s", abs(mod.S["nextRotateAt"]-(mod.now()+300)) <= 2)
ck("rotate state connected+log", mod.S["state"]=="connected" and mod.S["log"][0]["event"]=="rotate")
mod.S["exitIp"]="3.3.3.3"
r = mod.rotate_ip(_newnym=lambda: None, _fetch=lambda: ("3.3.3.3",50), _sleep=lambda s: None)
ck("newnym max5 honest fail", (not r["ok"]) and r["attempts"]==5)
real_time = mod.time
class FakeTime:
    def __init__(self): self.slept=[]
    def time(self): return real_time.time()
    def sleep(self,s): self.slept.append(s)
ft=FakeTime(); mod.time=ft; mod._last_newnym[0]=real_time.time()
cmds=[]; mod.control_cmd=lambda cmd,timeout=10: cmds.append(cmd) or "250 OK"
mod.signal_newnym(); mod.time=real_time
ck("newnym respects 10s gap", ft.slept and ft.slept[0] > 9 and cmds==["SIGNAL NEWNYM"], str(ft.slept))

# first-on auto flow + install fail + bridge fallback
orig = {k:getattr(mod,k) for k in ["ensure_installed","start_tor","refresh_direct_ip","ensure_obfs4","kill_proc"]}
mod.refresh_direct_ip=lambda: "9.9.9.9"
calls=[]
mod.ensure_installed=lambda: True
mod.start_tor=lambda bridges,timeout=120: calls.append(bridges) or True
mod.S.update(enabled=False,state="off"); mod.master_on()
ck("first-on auto direct", calls==[False] and mod.S["enabled"] is True)
calls.clear(); mod.ensure_installed=lambda: False; mod.master_on()
ck("first-on install fail honest off", calls==[] and mod.S["enabled"] is False)
seq2=iter([False,True]); calls.clear()
mod.ensure_installed=lambda: True; mod.ensure_obfs4=lambda: True
mod.start_tor=lambda bridges,timeout=120: calls.append(bridges) or next(seq2)
mod.master_on()
ck("bootstrap-fail bridge fallback", calls==[False,True] and mod.S["enabled"] is True)
killed=[]; mod.kill_proc=lambda h: killed.append(h)
mod.start_tor=lambda bridges,timeout=120: False
mod.master_on()
ck("bootstrap+bridges fail error+cleanup+detail", mod.S["enabled"] is False and mod.S["state"]=="error"
   and mod.S["error"]=="bootstrap_failed_bridges" and len(killed)==2
   and "errorDetail" in mod.S)
for k,v in orig.items(): setattr(mod,k,v)

# bridge source priority: user file > embedded fallback
pathlib.Path(tmp+"/bridges.txt").write_text("junk line\n"+b+"\n")
lines,src = mod.bridge_lines()
ck("bridge user file first", src=="file" and lines==[b])
os.remove(tmp+"/bridges.txt")
orig_opener=mod._opener
def boom(via): raise OSError("blocked")
mod._opener=boom; lines,src=mod.bridge_lines(); mod._opener=orig_opener
ck("bridge embedded fallback", src=="embedded" and lines==mod.FALLBACK_BRIDGES)

# stop cleanup
class FakeProc:
    def __init__(self): self.terminated=False
    def poll(self): return None
    def terminate(self): self.terminated=True
    def wait(self,timeout=None): return 0
    def kill(self): pass
tp,pp=FakeProc(),FakeProc(); mod._tor["proc"]=tp; mod._privoxy["proc"]=pp
mod.S.update(enabled=True,state="connected",exitIp="2.2.2.2",directIp="9.9.9.9")
mod.master_off()
ck("stop cleanup procs+off+flag0", tp.terminated and pp.terminated and mod.S["enabled"] is False
   and mod.S["state"]=="off" and pathlib.Path(mod.APPINTERNAL_FILE).read_text()=="0"
   and mod._tor["proc"] is None and mod._privoxy["proc"] is None)

# relaunch autostart state restore
pathlib.Path(mod.STATE_FILE).write_text(json.dumps({"enabled":True,"autoRotateMin":5,"appInternal":True,"systemProxy":True}))
mod.S.update(enabled=False,autoRotateMin=0); mod.load_state()
ck("relaunch state enabled+5min", mod.S["enabled"] is True and mod.S["autoRotateMin"]==5)
ck("relaunch main autostart", "auto-start on launch" in ip and "threading.Thread(target=master_on" in ip)

# Tor death recovery via supervisor thread (mock start_tor, fast sleep)
class DeadProc:
    def poll(self): return 1
class AliveProc:
    def poll(self): return None
mod._tor["proc"]=DeadProc(); mod.S.update(enabled=True,state="connected",bridgeMode="direct",autoRotateMin=0)
started=[]
def fake_start(bridges,timeout=120):
    started.append(bridges); mod._tor["proc"]=AliveProc(); mod.set_state("connected"); return True
orig_start=mod.start_tor; mod.start_tor=fake_start
class FastTime:
    def time(self): return real_time.time()
    def sleep(self,s): real_time.sleep(0.02)
mod.time=FastTime()
th=threading.Thread(target=mod.supervisor,daemon=True); th.start()
deadline=time.time()+3
while time.time()<deadline and not started: time.sleep(0.05)
mod.S.update(enabled=False,state="off"); real_time.sleep(0.1); mod.time=real_time; mod.start_tor=orig_start
ck("tor death supervisor restart", started==[False] and mod.S["restarts"]>=1, str(started))

# claude-chat proxy env only when ON
tree=ast.parse(c); fn=None
for n in tree.body:
    if isinstance(n,ast.FunctionDef) and n.name=="_apply_ip_env": fn=n
ns={"_ip_routing":lambda: True}; exec(compile(ast.Module([fn],[]),"<x>","exec"),ns)
env=ns["_apply_ip_env"]({"http_proxy":"old"})
ck("claude env via tor+no_proxy", env["http_proxy"]=="http://127.0.0.1:8119" and env["no_proxy"]=="127.0.0.1,localhost")
ns["_ip_routing"]=lambda: False
env=ns["_apply_ip_env"]({"http_proxy":"x","https_proxy":"y","CYBER_PROXY":"z"})
ck("claude env direct when off", "http_proxy" not in env and "CYBER_PROXY" not in env)

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
