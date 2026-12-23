#!/usr/bin/env python3
"""3.43 Tor IP Changer tests + 3.42 regression. FAILS: [] required."""
import ast, importlib.util, json, os, pathlib, tempfile, threading, time
ROOT = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
fails = []
def ck(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond: fails.append(name)

c = (ROOT/"app/assets/claude-chat.py").read_text()
x = (ROOT/"app/AndroidManifest.xml").read_text()
java = (ROOT/"app/src/com/yusf/opencodelinux/MainActivity.java").read_text()
ip = (ROOT/"app/assets/ip-changer.py").read_text()
ck("version 3.43/64", 'versionName="3.43"' in x and 'versionCode="64"' in x)
ck("ui v3.43", "v3.43</span>" in c)
ck("access card ku", "گۆڕەری IP — Tor" in java and "openIpPanel()" in java)
ck("panel ku/ar/en", all(s in ip for s in ["گۆڕەری IP — تۆڕی Tor","مغيّر IP — شبكة Tor","IP Changer — Tor network"]))
ck("panel rtl/ltr", "document.documentElement.dir=(lang==='en')?'ltr':'rtl'" in ip)
ck("panel mock states", all(s in ip for s in ["mockState","'connecting'","'connected'","'installing'"]))
ck("panel honest warn", "not a full-device tunnel" in ip and "block Tor exit" in ip)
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

tmp = tempfile.mkdtemp(prefix="cyber343-")
os.environ.update({"CYBER_IP_HOME": tmp+"/base", "CYBER_IP_STATE": tmp+"/state.json",
                   "CYBER_IP_BRIDGES": tmp+"/bridges.txt"})
spec = importlib.util.spec_from_file_location("ip_changer", ROOT/"app/assets/ip-changer.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
mod.APPINTERNAL_FILE = tmp+"/appinternal"
ck("auto-rotate default 5", mod.S["autoRotateMin"] == 5)
ck("defaults appInternal+systemProxy on", mod.S["appInternal"] is True and mod.S["systemProxy"] is True)
ck("ports", (mod.PORT, mod.PRIVOXY_PORT, mod.SOCKS_PORT, mod.CONTROL_PORT) == (4110, 8119, 9052, 9053))

# config generation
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
# max 5 same
mod.S["exitIp"]="3.3.3.3"
r = mod.rotate_ip(_newnym=lambda: None, _fetch=lambda: ("3.3.3.3",50), _sleep=lambda s: None)
ck("newnym max5 honest fail", (not r["ok"]) and r["attempts"]==5)
# NEWNYM 10s rate limit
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
# bootstrap fail -> bridge fallback
seq2=iter([False,True]); calls.clear()
mod.ensure_installed=lambda: True; mod.ensure_obfs4=lambda: True
mod.start_tor=lambda bridges,timeout=120: calls.append(bridges) or next(seq2)
mod.master_on()
ck("bootstrap-fail bridge fallback", calls==[False,True] and mod.S["enabled"] is True)
# both fail -> error, cleanup, enabled off
killed=[]; mod.kill_proc=lambda h: killed.append(h)
mod.start_tor=lambda bridges,timeout=120: False
mod.master_on()
ck("bootstrap+bridges fail error+cleanup", mod.S["enabled"] is False and mod.S["state"]=="error"
   and mod.S["error"]=="bootstrap_failed_bridges" and len(killed)==2)
for k,v in orig.items(): setattr(mod,k,v)

# ensure_installed first-use download flow (mock apk)
orig_inst, orig_apk, orig_obfs = mod.installed, mod.run_apk, mod.ensure_obfs4
orig_which = mod.shutil.which
seq3=iter([False,True]); apk_calls=[]
mod.installed=lambda: next(seq3); mod.run_apk=lambda a,n: apk_calls.append(a) or 0
mod.ensure_obfs4=lambda: True; mod.shutil.which=lambda n: "/sbin/apk"
ck("first-use apk tor+privoxy", mod.ensure_installed() is True
   and apk_calls==[["apk","add","--no-cache","tor","privoxy"]], str(apk_calls))
mod.installed, mod.run_apk, mod.ensure_obfs4 = orig_inst, orig_apk, orig_obfs
mod.shutil.which = orig_which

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
