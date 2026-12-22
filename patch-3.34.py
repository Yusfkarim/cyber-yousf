import pathlib
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path,old,new,cnt=1):
    p=P/path; s=p.read_text()
    assert old in s,(path,old[:100])
    p.write_text(s.replace(old,new,cnt))

rep('app/AndroidManifest.xml','android:versionCode="54"','android:versionCode="55"')
rep('app/AndroidManifest.xml','android:versionName="3.33"','android:versionName="3.34"')
rep('app/AndroidManifest.xml',
 '<service android:name=".KeepAliveService" android:exported="false" />',
 '<service android:name=".KeepAliveService" android:exported="false"\n            android:foregroundServiceType="specialUse">\n            <property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"\n                android:value="Keeps the on-device Linux agent (OpenCode/Claude) running while a turn executes in the background" />\n        </service>')
rep('build.sh','cyber-yousf-3.33.apk','cyber-yousf-3.34.apk',2)

# --- KeepAliveService: re-assert on every start, timed wakelock renewed ---
k='app/src/com/yusf/opencodelinux/KeepAliveService.java'
rep(k,'        startForeground(1, n);',
    '        try { startForeground(1, n); } catch (Exception ignored) { }')
rep(k,'            wakeLock.acquire();',
    '            wakeLock.acquire(6 * 60 * 60 * 1000L);')
rep(k,'''    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_STICKY;
    }''',
'''    public int onStartCommand(Intent intent, int flags, int startId) {
        // 3.34: re-assert foreground + wake lock on every start so a
        // system-killed/restarted service recovers fully.
        try { onCreate(); } catch (Exception ignored) { }
        return START_STICKY;
    }''')

# --- MainActivity: keep-alive from onCreate/onResume + battery prompt ---
m='app/src/com/yusf/opencodelinux/MainActivity.java'
rep(m,'        startBridge();\n        new Thread(this::setupAndStart, "setup").start();',
'''        startKeepAlive();
        maybeBatteryPrompt();
        startBridge();
        new Thread(this::setupAndStart, "setup").start();''')
rep(m,'''    protected void onResume() {
        super.onResume();
        ensureShizukuReady();''',
'''    protected void onResume() {
        super.onResume();
        startKeepAlive();
        ensureShizukuReady();''')
rep(m,'    // Seamless Shizuku:',
'''    // 3.34: foreground service + wake lock from the moment the app
    // opens (not only when a stack starts), re-asserted on resume, so
    // background turns are not killed by Android/battery savers.
    private void startKeepAlive() {
        try {
            Intent fg = new Intent(this, KeepAliveService.class);
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
            else startService(fg);
        } catch (Exception e) {
            log("foreground service failed: " + e);
        }
    }

    // 3.34: if battery optimization still applies, explain once per
    // version in Kurdish and offer the system exemption screen.
    private void maybeBatteryPrompt() {
        try {
            android.os.PowerManager pm = (android.os.PowerManager)
                    getSystemService(POWER_SERVICE);
            if (pm == null || pm.isIgnoringBatteryOptimizations(getPackageName()))
                return;
            android.content.SharedPreferences sp =
                    getSharedPreferences("cyber", MODE_PRIVATE);
            if (sp.getInt("batteryPrompt334", 0) >= 1) return;
            sp.edit().putInt("batteryPrompt334", 1).apply();
            new android.app.AlertDialog.Builder(this)
                .setTitle("\\u067e\\u0627\\u062a\\u0631\\u06cc")
                .setMessage("\\u0628\\u06c6 \\u0626\\u06d5\\u0648\\u06d5\\u06cc \\u06a9\\u06b5\\u0627\\u0648\\u062f \\u0644\\u06d5 \\u0628\\u0627\\u06a9\\u06af\\u0631\\u0627\\u0648\\u0646\\u062f\\u062f\\u0627 \\u0646\\u06d5\\u0628\\u0695\\u06ce\\u062a\\u060c \\u067e\\u0627\\u062a\\u0631\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u0628\\u06a9\\u06d5 \\u0628\\u06d5 \\u0628\\u06ce\\u0633\\u0646\\u0648\\u0648\\u0631 (Unrestricted) \\u0628\\u06c6 \\u0626\\u06d5\\u0645 \\u0626\\u06d5\\u067e\\u06d5.")
                .setPositiveButton("\\u06a9\\u0631\\u062f\\u0646\\u06d5\\u0648\\u06d5\\u06cc \\u0631\\u06ce\\u06a9\\u062e\\u0633\\u062a\\u0646",
                    (d, w) -> openSettingsAction("battery"))
                .setNegativeButton("\\u062f\\u0648\\u0627\\u062a\\u0631", null)
                .show();
        } catch (Exception ignored) { }
    }

    // Seamless Shizuku:''')

# --- claude-chat.py: no hard caps that cut working turns ---
c='app/assets/claude-chat.py'
# SSE: reconnect instead of silently ending the turn
rep(c,'''    def event_loop():
        try:
            req = urllib.request.Request(OC_BASE + "/event",
                                         headers={"Accept": "text/event-stream"})
            with urllib.request.urlopen(req, timeout=900) as r:
                for raw in r:
                    if done.is_set() or _current["stopped"]:
                        break
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    try:
                        handle_event(json.loads(line[5:].strip()))
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            done.set()''',
'''    def event_loop():
        # 3.34: a dropped SSE stream (background freeze, backend
        # restart) must NOT end the turn silently. Reconnect until the
        # session is idle/stopped; restart a dead backend.
        while not done.is_set() and not _current["stopped"]:
            try:
                req = urllib.request.Request(
                    OC_BASE + "/event",
                    headers={"Accept": "text/event-stream"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    for raw in r:
                        if done.is_set() or _current["stopped"]:
                            break
                        line = raw.decode("utf-8", "replace").strip()
                        if not line.startswith("data:"):
                            continue
                        try:
                            handle_event(json.loads(line[5:].strip()))
                        except Exception:
                            pass
            except Exception:
                pass
            if done.is_set() or _current["stopped"]:
                break
            if not oc_health(2):
                emit({"t": "wait", "text":
                      "OpenCode \\u0648\\u06d5\\u0633\\u062a\\u0627\\u0648\\u06d5\\u060c "
                      "\\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 "
                      "\\u062f\\u06d5\\u0633\\u062a\\u06cc "
                      "\\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0631\\u06ce\\u062a\\u06d5\\u0648\\u06d5\\u2026"})
                ensure_opencode(wait=120, emit=emit)
            time.sleep(2)''')
# Watchdog: activity-based, no 180s abort / 900s hard cap
import re
p=P/c; s=p.read_text()
start=s.index('    deadline = time.time() + 900')
end=s.index('    if not result["text"] and not result["error"]',start)
new='''    # 3.34: no hard total cap and no 180s abort while work runs.
    # Long tool/ssh steps emit no events; only a dead backend or a
    # very long total silence (30 min, backend checked) ends the turn,
    # with a named cause. Heartbeat keeps the UI informed.
    _hb = time.time()
    while not done.wait(1):
        if _current["stopped"]:
            try:
                oc_request("/session/%s/abort" % sid, {}, timeout=10)
            except Exception:
                pass
            break
        idle = time.time() - result["last_activity"]
        if idle > 120 and time.time() - _hb > 120:
            _hb = time.time()
            emit({"t": "wait", "text":
                  "OpenCode \\u0647\\u06ce\\u0634\\u062a\\u0627 "
                  "\\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 ("
                  + str(int(idle)) + "s)"})
            if not oc_health(2):
                emit({"t": "wait", "text":
                      "OpenCode \\u0648\\u06d5\\u0633\\u062a\\u0627\\u0648\\u06d5\\u060c "
                      "\\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 "
                      "\\u062f\\u06d5\\u0633\\u062a\\u06cc "
                      "\\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0631\\u06ce\\u062a\\u06d5\\u0648\\u06d5\\u2026"})
                ensure_opencode(wait=120, emit=emit)
        if idle > 1800:
            result["error"] = result["error"] or (
                "OpenCode silent for 1800s (backend alive: %s)"
                % oc_health(2))
            emit({"t": "error", "text":
                  "OpenCode 30 \\u062e\\u0648\\u0644\\u06d5\\u06a9\\u06d5 "
                  "\\u0628\\u06ce\\u062f\\u06d5\\u0646\\u06af\\u06d5 \\u2014 "
                  "\\u0644\\u06d5\\u0648\\u0627\\u0646\\u06d5\\u06cc\\u06d5 "
                  "\\u0645\\u06c6\\u062f\\u06cc\\u0644\\u06d5\\u06a9\\u06d5 "
                  "\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0628\\u06ce\\u062a\\u06d5 "
                  "\\u0633\\u0646\\u0648\\u0648\\u0631. "
                  "\\u0645\\u06c6\\u062f\\u06cc\\u0644\\u06ce\\u06a9\\u06cc "
                  "\\u062a\\u0631 \\u062a\\u0627\\u0642\\u06cc "
                  "\\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5."})
            try:
                oc_request("/session/%s/abort" % sid, {}, timeout=10)
            except Exception:
                pass
            break
'''
p.write_text(s[:start]+new+s[end:])
# Bash tool: idle-based kill, not 180s total
rep(c,'        deadline = time.time() + 180',
    '        deadline = time.time() + 3600\n        last_out = time.time()')
rep(c,'''            if time.time() > deadline:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception: pass
                out += "\\n[timeout 180s]"
                emit({"t": "tool_output", "id": tool_id or "bash",
                      "text": "\\n[timeout 180s]"})
                break''',
'''            if time.time() > deadline or \\
                    time.time() - last_out > 900:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception: pass
                out += "\\n[timeout: no output for 900s]"
                emit({"t": "tool_output", "id": tool_id or "bash",
                      "text": "\\n[timeout: no output for 900s]"})
                break''')
rep(c,'                if chunk:\n                    buf += chunk',
    '                if chunk:\n                    last_out = time.time()\n                    buf += chunk')
# Provider streams: 300s socket -> 900s
s=(P/c).read_text()
assert s.count('timeout=300')==3, s.count('timeout=300')
(P/c).write_text(s.replace('timeout=300','timeout=900'))

p=P/'README.md'; s=p.read_text()
p.write_text(s+"""
## 3.34
- Background turns no longer cut off: removed the 900s hard cap and
  180s no-reply abort in the OpenCode bridge (long tool/ssh steps emit
  no events); activity-based watchdog (30 min silence, backend health
  checked, named cause), heartbeat status, SSE auto-reconnect with
  dead-backend restart, bash tool idle-based timeout (900s no output,
  3600s cap), provider stream socket timeout 900s.
- KeepAlive foreground service (specialUse type) starts on app open and
  re-asserts on resume/restart with renewed wake lock; one-time Kurdish
  battery-optimization exemption prompt (Unrestricted) if still applied.
""")
print("patched ok")
