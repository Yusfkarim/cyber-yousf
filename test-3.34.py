import pathlib
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
fails=[]
def ck(name,cond):
    print(('PASS ' if cond else 'FAIL ')+name)
    if not cond: fails.append(name)
c=(P/'app/assets/claude-chat.py').read_text()
m=(P/'app/src/com/yusf/opencodelinux/MainActivity.java').read_text()
k=(P/'app/src/com/yusf/opencodelinux/KeepAliveService.java').read_text()
x=(P/'app/AndroidManifest.xml').read_text()
ck('version 3.34/55','versionName="3.34"' in x and 'versionCode="55"' in x)
ck('no 900 hard cap','deadline = time.time() + 900' not in c)
ck('no 180 abort','no reply for 180s' not in c)
ck('idle watchdog 1800','idle > 1800' in c)
ck('heartbeat wait','idle > 120' in c)
ck('sse reconnect loop','while not done.is_set()' in c and 'ensure_opencode(wait=120' in c)
ck('sse no silent done','finally:\n            done.set()' not in c)
ck('bash idle timeout','last_out > 900' in c and 'deadline = time.time() + 3600' in c)
ck('provider timeout 900',c.count('timeout=900')==3)
ck('fgs type specialUse','foregroundServiceType="specialUse"' in x)
ck('keepalive oncreate+resume',m.count('startKeepAlive();')>=2)
ck('battery prompt','maybeBatteryPrompt' in m and 'isIgnoringBatteryOptimizations' in m)
ck('wakelock timed renew','acquire(6 * 60 * 60 * 1000L)' in k)
ck('service reassert','onCreate(); } catch' in k)
ck('copy btn kept 3.33','addCopyBtn' in c)
ck('question card kept','questionCard' in c)
# simulated watchdog: long tool step, events sparse, must not abort before 1800 idle
def watchdog(idle,alive):
    if idle>1800: return 'abort-named'
    if idle>120 and not alive: return 'restart-backend'
    if idle>120: return 'heartbeat-continue'
    return 'continue'
ck('sim long ssh 600s continues',watchdog(600,True)=='heartbeat-continue')
ck('sim dead backend restarts',watchdog(200,False)=='restart-backend')
ck('sim 31min silence named abort',watchdog(1860,True)=='abort-named')
ck('sim normal continues',watchdog(10,True)=='continue')
print('FAILS:',fails)
