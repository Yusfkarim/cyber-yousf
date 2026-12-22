#!/usr/bin/env python3
"""3.35: Claude must never stop. Root fixes:
- Turn decoupled from HTTP/WebView connection (background job + queue +
  persisted state + reconnect/poll). Client disconnect no longer kills
  Claude/OpenCode (old BrokenPipe handler killed the proc).
- Claude/FCC: no 180s FCC cap, heartbeat, death retry with --resume
  (backoff), FCC supervisor never gives up, chat/OpenCode supervisors.
- Android: FGS specialUse + wake/wifi locks renewed, boot receiver,
  onTaskRemoved/onDestroy no longer kill stacks, crash restart alarm,
  battery/autostart/notifications guidance in Access, alert poller ->
  system notification (completion + genuine OpenCode limit VPN alert).
- Genuine OpenCode limit ONLY -> beautiful VPN alert card + notification
  «بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە»; pending work preserved;
  «بەردەوام بە» resumes it. Kill/timeout/empty/stream-drop auto-recover
  silently, never that alert.
"""
import os, pathlib
P = pathlib.Path(os.environ.get(
    "CYBER_ROOT", "/data/muse-workspace/projects/opencode-linux-app"))

def rep(path, old, new, cnt=1):
    p = P / path; s = p.read_text()
    assert old in s, (path, old[:120])
    p.write_text(s.replace(old, new, cnt))

def write(path, text):
    p = P / path; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)

# ---------- version / manifest / build ----------
rep("app/AndroidManifest.xml", 'android:versionCode="55"',
    'android:versionCode="56"')
rep("app/AndroidManifest.xml", 'android:versionName="3.34"',
    'android:versionName="3.35"')
rep("app/AndroidManifest.xml",
    '<service android:name=".KeepAliveService" android:exported="false"',
    '<service android:name=".KeepAliveService" android:exported="false"\n'
    '            android:stopWithTask="false"')
rep("app/AndroidManifest.xml",
    '        <service android:name=".PhoneAccessibilityService"',
    '''        <receiver android:name=".BootReceiver" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.QUICKBOOT_POWERON" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>
        <service android:name=".PhoneAccessibilityService"''')
rep("build.sh", "cyber-yousf-3.34.apk", "cyber-yousf-3.35.apk", 2)

# ---------- KeepAliveService: full hardening ----------
write("app/src/com/yusf/opencodelinux/KeepAliveService.java", '''package com.yusf.opencodelinux;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;

/** 3.35: foreground service (specialUse) + wake lock + wifi lock,
 *  renewed forever while work runs. START_STICKY, stopWithTask=false,
 *  re-asserts itself on task removal / destroy via alarm. Honest
 *  limit: force-stop or restricted battery can still kill it. */
public class KeepAliveService extends Service {
    public static final String EXTRA_STATUS = "status";
    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;
    private volatile boolean renewing = false;
    private String statusText =
            "Claude / OpenCode \\u0644\\u06d5 \\u0628\\u0627\\u06a9\\u06af\\u0631\\u0627\\u0648\\u0646\\u062f\\u062f\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u06d5\\u0646";

    public static void start(Context c, String status) {
        try {
            Intent fg = new Intent(c, KeepAliveService.class);
            if (status != null) fg.putExtra(EXTRA_STATUS, status);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(fg);
            else c.startService(fg);
        } catch (Exception ignored) { }
    }

    private Notification buildNotification() {
        String channelId = "opencode-linux";
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(channelId,
                    "Cyber Yousf", NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            NotificationManager nm =
                    getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP
                | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23
                        ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent pi = PendingIntent.getActivity(this, 7, open, flags);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, channelId)
                : new Notification.Builder(this);
        return b.setContentTitle("Cyber Yousf \\u2014 Claude")
                .setContentText(statusText)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setOngoing(true)
                .setContentIntent(pi)
                .build();
    }

    private synchronized void assertAlive() {
        try { startForeground(1, buildNotification()); }
        catch (Exception ignored) { }
        try {
            PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
            if (pm != null) {
                if (wakeLock == null) {
                    wakeLock = pm.newWakeLock(
                            PowerManager.PARTIAL_WAKE_LOCK,
                            "opencodelinux:keepalive");
                    wakeLock.setReferenceCounted(false);
                }
                // timed acquire, renewed by the thread below: a
                // forgotten lock can never drain forever, and work
                // never loses the lock while the service lives.
                wakeLock.acquire(6 * 60 * 60 * 1000L);
            }
        } catch (Exception ignored) { }
        try {
            WifiManager wm = (WifiManager) getApplicationContext()
                    .getSystemService(WIFI_SERVICE);
            if (wm != null) {
                if (wifiLock == null) {
                    int mode = Build.VERSION.SDK_INT >= 29
                            ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                            : WifiManager.WIFI_MODE_FULL;
                    wifiLock = wm.createWifiLock(mode,
                            "opencodelinux:wifi");
                    wifiLock.setReferenceCounted(false);
                }
                if (!wifiLock.isHeld()) wifiLock.acquire();
            }
        } catch (Exception ignored) { }
        if (!renewing) {
            renewing = true;
            new Thread(() -> {
                while (renewing) {
                    try { Thread.sleep(30 * 60 * 1000L); }
                    catch (InterruptedException e) { return; }
                    assertAlive();
                }
            }, "keepalive-renew").start();
        }
    }

    private void scheduleRestart(long delayMs) {
        try {
            Intent fg = new Intent(this, KeepAliveService.class);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT
                    | (Build.VERSION.SDK_INT >= 23
                            ? PendingIntent.FLAG_IMMUTABLE : 0);
            PendingIntent pi = PendingIntent.getService(this, 8, fg, flags);
            AlarmManager am = (AlarmManager) getSystemService(ALARM_SERVICE);
            if (am != null) {
                long at = SystemClock.elapsedRealtime() + delayMs;
                if (Build.VERSION.SDK_INT >= 23)
                    am.setAndAllowWhileIdle(
                            AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi);
                else
                    am.set(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi);
            }
        } catch (Exception ignored) { }
    }

    @Override public void onCreate() {
        super.onCreate();
        assertAlive();
    }

    @Override public int onStartCommand(Intent intent, int flags,
                                        int startId) {
        if (intent != null && intent.hasExtra(EXTRA_STATUS)) {
            String s = intent.getStringExtra(EXTRA_STATUS);
            if (s != null && !s.isEmpty()) statusText = s;
        }
        assertAlive();
        return START_STICKY;
    }

    @Override public void onTaskRemoved(Intent rootIntent) {
        // Swiping the app away must not stop Claude's work.
        scheduleRestart(1000);
        assertAlive();
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        renewing = false;
        scheduleRestart(2000);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
''')

write("app/src/com/yusf/opencodelinux/BootReceiver.java", '''package com.yusf.opencodelinux;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 3.35: re-assert the foreground service after boot / app update,
 *  so Claude/OpenCode background work survives a restart. */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        KeepAliveService.start(context, null);
    }
}
''')
print("patch part1 ok")

# ---------- MainActivity hardening ----------
m = "app/src/com/yusf/opencodelinux/MainActivity.java"

# fields
rep(m, "    private volatile boolean destroyed = false;",
"""    private volatile boolean destroyed = false;
    // 3.35 never-stop: alert poller + backend supervisor guards
    private volatile boolean alertPollerStarted = false;
    private volatile boolean backendSupervisorStarted = false;
    private volatile String lastAlertId = "";""")

# onCreate: notification permission + pollers
rep(m, """        startKeepAlive();
        maybeBatteryPrompt();
        startBridge();""",
"""        startKeepAlive();
        maybeBatteryPrompt();
        requestNotificationPermission();
        startAlertPoller();
        startBackendSupervisor();
        startBridge();""")

# startKeepAlive delegates + new helpers inserted after it
rep(m, """    private void startKeepAlive() {
        try {
            Intent fg = new Intent(this, KeepAliveService.class);
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
            else startService(fg);
        } catch (Exception e) {
            log("foreground service failed: " + e);
        }
    }""",
"""    private void startKeepAlive() {
        KeepAliveService.start(this, null);
    }

    private void startKeepAlive(String status) {
        KeepAliveService.start(this, status);
    }

    // 3.35: completion + genuine-limit alerts need notifications.
    private void requestNotificationPermission() {
        try {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
                    Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{
                        Manifest.permission.POST_NOTIFICATIONS}, 335);
        } catch (Exception ignored) { }
    }

    private boolean batteryUnrestricted() {
        try {
            android.os.PowerManager pm = (android.os.PowerManager)
                    getSystemService(POWER_SERVICE);
            return pm != null && pm.isIgnoringBatteryOptimizations(
                    getPackageName());
        } catch (Exception e) { return false; }
    }

    private boolean notificationsEnabled() {
        try {
            android.app.NotificationManager nm =
                    (android.app.NotificationManager)
                    getSystemService(NOTIFICATION_SERVICE);
            return nm != null && nm.areNotificationsEnabled();
        } catch (Exception e) { return false; }
    }

    // 3.35: claude-chat (inside Linux) writes .claude-alert.json for
    // a finished long turn or the genuine OpenCode limit; poll it and
    // post a real system notification in the app language. The VPN
    // alert fires ONLY for that verified limit (python decides).
    private void startAlertPoller() {
        if (alertPollerStarted) return;
        alertPollerStarted = true;
        new Thread(() -> {
            while (true) {
                try {
                    File f = new File(rootfsDir, "root/.claude-alert.json");
                    if (f.exists()) {
                        String t = readText(f);
                        String id = jsonField(t, "id");
                        if (!id.isEmpty() && !id.equals(lastAlertId)) {
                            lastAlertId = id;
                            String type = jsonField(t, "type");
                            String ku = jsonField(t, "ku");
                            String ar = jsonField(t, "ar");
                            String en = jsonField(t, "en");
                            String text = "ar".equals(appLang) && !ar.isEmpty()
                                    ? ar : "en".equals(appLang)
                                    && !en.isEmpty() ? en : ku;
                            postAlertNotification(type, text);
                            log("alert: " + type + " " + text);
                        }
                    }
                    // FGS status follows the running job
                    File jf = new File(rootfsDir,
                            "root/.claude-chat-job.json");
                    if (jf.exists()) {
                        String jt = readText(jf);
                        if (jt.contains("\\"status\\": \\"running\\"")
                                || jt.contains("\\"status\\":\\"running\\""))
                            startKeepAlive("Claude \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 \\u0644\\u06d5 \\u0628\\u0627\\u06a9\\u06af\\u0631\\u0627\\u0648\\u0646\\u062f\\u062f\\u0627 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645\\u06d5");
                    }
                } catch (Exception ignored) { }
                try { Thread.sleep(5000); }
                catch (InterruptedException e) { return; }
            }
        }, "alert-poller").start();
    }

    private String jsonField(String json, String key) {
        try {
            org.json.JSONObject o = new org.json.JSONObject(json);
            return o.optString(key, "");
        } catch (Exception e) { return ""; }
    }

    private void postAlertNotification(String type, String text) {
        try {
            String channelId = "cyber-alerts";
            android.app.NotificationManager nm =
                    (android.app.NotificationManager)
                    getSystemService(NOTIFICATION_SERVICE);
            if (nm == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                android.app.NotificationChannel ch =
                        new android.app.NotificationChannel(channelId,
                                "Cyber Yousf alerts",
                                android.app.NotificationManager
                                        .IMPORTANCE_HIGH);
                nm.createNotificationChannel(ch);
            }
            Intent open = new Intent(this, MainActivity.class);
            open.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP
                    | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            int flags = android.app.PendingIntent.FLAG_UPDATE_CURRENT
                    | (Build.VERSION.SDK_INT >= 23
                            ? android.app.PendingIntent.FLAG_IMMUTABLE : 0);
            android.app.PendingIntent pi =
                    android.app.PendingIntent.getActivity(
                            this, 9, open, flags);
            android.app.Notification.Builder b =
                    Build.VERSION.SDK_INT >= 26
                    ? new android.app.Notification.Builder(this, channelId)
                    : new android.app.Notification.Builder(this);
            String title = "vpn".equals(type)
                    ? "OpenCode" : "Cyber Yousf \\u2014 Claude";
            nm.notify("vpn".equals(type) ? 3351 : 3352,
                    b.setContentTitle(title)
                     .setContentText(text)
                     .setStyle(new android.app.Notification
                             .BigTextStyle().bigText(text))
                     .setSmallIcon(android.R.drawable
                             .stat_sys_download_done)
                     .setContentIntent(pi)
                     .setAutoCancel(true)
                     .build());
        } catch (Exception ignored) { }
    }

    // 3.35: backend supervisor. Claude chat server and OpenCode are
    // restarted with backoff if Android/OEM kills them, as long as
    // their agent mode is enabled. FCC has its own supervisor.
    private void startBackendSupervisor() {
        if (backendSupervisorStarted) return;
        backendSupervisorStarted = true;
        new Thread(() -> {
            int ocFails = 0, chatFails = 0;
            while (true) {
                try { Thread.sleep(10000); }
                catch (InterruptedException e) { return; }
                try {
                    if (!setupDone) continue;
                    startKeepAlive();
                    if (modeIncludesOpenCode()
                            && !httpOkQuick("http://127.0.0.1:" + PORT
                                    + "/global/health")) {
                        ocFails++;
                        if (ocFails >= 3) {
                            ocFails = 0;
                            log("supervisor: OpenCode dead, restarting");
                            opencodeProcess = null;
                            startOpenCode();
                        }
                    } else ocFails = 0;
                    if (modeIncludesClaude()
                            && !httpOkQuick("http://127.0.0.1:"
                                    + CLAUDE_CHAT_PORT + "/health")) {
                        chatFails++;
                        if (chatFails >= 3 && !claudeStarting) {
                            chatFails = 0;
                            log("supervisor: Claude chat dead, "
                                    + "restarting stack");
                            claudeChatProcess = null;
                            if (!fccSupervisorRunning) startClaudeStack();
                            else {
                                // FCC alive: only respawn chat server
                                File chatBin = new File(rootfsDir,
                                        "usr/local/bin/claude-chat");
                                try (InputStream in = getAssets()
                                        .open("claude-chat.py");
                                     OutputStream os =
                                        new FileOutputStream(chatBin)) {
                                    copy(in, os);
                                }
                                chmod(chatBin, 0755);
                                claudeChatProcess = prootBuilder(
                                        "/bin/sh", "-c",
                                        "exec python3 "
                                        + "/usr/local/bin/claude-chat")
                                        .start();
                                pumpOutput(claudeChatProcess, false);
                            }
                        }
                    } else chatFails = 0;
                } catch (Exception e) {
                    log("supervisor: " + e);
                }
            }
        }, "backend-supervisor").start();
    }""")

# battery prompt: re-ask once for 3.35 with honest guidance
rep(m, 'sp.getInt("batteryPrompt334", 0)', 'sp.getInt("batteryPrompt335", 0)')
rep(m, 'sp.edit().putInt("batteryPrompt334", 1).apply()',
    'sp.edit().putInt("batteryPrompt335", 1).apply()')

# crash capture: restart service + app after uncaught exception
rep(m, """            } catch (Throwable ignored) { }
            if (prev != null) prev.uncaughtException(t, e);""",
"""            } catch (Throwable ignored) { }
            // 3.35: crash recovery - restart keep-alive + app so
            // persisted Claude work resumes instead of dying.
            try {
                KeepAliveService.start(getApplicationContext(), null);
                Intent relaunch = new Intent(getApplicationContext(),
                        MainActivity.class);
                relaunch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                int fl = android.app.PendingIntent.FLAG_UPDATE_CURRENT
                        | (Build.VERSION.SDK_INT >= 23
                                ? android.app.PendingIntent.FLAG_IMMUTABLE
                                : 0);
                android.app.PendingIntent pi =
                        android.app.PendingIntent.getActivity(
                                getApplicationContext(), 10, relaunch, fl);
                android.app.AlarmManager am =
                        (android.app.AlarmManager)
                        getSystemService(ALARM_SERVICE);
                if (am != null) am.set(
                        android.app.AlarmManager.ELAPSED_REALTIME_WAKEUP,
                        android.os.SystemClock.elapsedRealtime() + 1500,
                        pi);
            } catch (Throwable ignored) { }
            if (prev != null) prev.uncaughtException(t, e);""")

# Access: autostart button + translations
rep(m, '''                {"\\u067e\\u0634\\u062a\\u06af\\u0648\\u06ce\\u062e\\u0633\\u062a\\u0646\\u06cc \\u0628\\u0627\\u0634\\u06a9\\u0631\\u062f\\u0646\\u06cc \\u0628\\u0627\\u062a\\u0631\\u06cc", "battery"},''',
'''                {"\\u067e\\u0627\\u062a\\u0631\\u06cc: Unrestricted (\\u0628\\u06c6 \\u0626\\u06d5\\u0648\\u06d5\\u06cc \\u06a9\\u06b5\\u0627\\u0648\\u062f \\u0646\\u06d5\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u062a)", "battery"},
                {"\\u062f\\u06d5\\u0633\\u062a\\u067e\\u06ce\\u06a9\\u0631\\u062f\\u0646\\u06cc \\u062e\\u06c6\\u06a9\\u0627\\u0631 (Autostart)", "autostart"},''')

# openSettingsAction: autostart OEM intents + battery fallback
rep(m, '''            case "battery":
                i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, pkgUri); break;''',
'''            case "battery":
                i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, pkgUri); break;
            case "autostart":
                // 3.35: OEM autostart screens (Xiaomi/Oppo/Vivo/
                // Huawei/Samsung/OnePlus...), fallback app settings.
                String[][] oem = {
                    {"com.miui.securitycenter",
                     "com.miui.permcenter.autostart.AutoStartManagementActivity"},
                    {"com.coloros.safecenter",
                     "com.coloros.safecenter.permission.startup.StartupAppListActivity"},
                    {"com.oppo.safe",
                     "com.oppo.safe.permission.startup.StartupAppListActivity"},
                    {"com.vivo.permissionmanager",
                     "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"},
                    {"com.huawei.systemmanager",
                     "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"},
                    {"com.samsung.android.lool",
                     "com.samsung.android.sm.ui.battery.BatteryActivity"},
                    {"com.oneplus.security",
                     "com.oneplus.security.chainlaunch.view.ChainLaunchAppListActivity"},
                };
                i = null;
                for (String[] c : oem) {
                    try {
                        Intent cand = new Intent();
                        cand.setComponent(new ComponentName(c[0], c[1]));
                        cand.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(cand);
                        i = cand;
                        break;
                    } catch (Exception ignored) { }
                }
                if (i != null) return;
                i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        pkgUri);
                break;''')

# refreshAccess: never-stop status lines
rep(m, '''            accessView.setText("Shizuku: " + shizukuStatus() + "\\n"''',
'''            accessView.setText(
                    "\\u067e\\u0627\\u062a\\u0631\\u06cc Unrestricted: "
                    + (batteryUnrestricted() ? "\\u2713" : "\\u2717 \\u2014 \\u0644\\u06d5 \\u062e\\u0648\\u0627\\u0631\\u06d5\\u0648\\u06d5 \\u0686\\u0627\\u0644\\u0627\\u06a9\\u06cc \\u0628\\u06a9\\u06d5")
                    + "\\n\\u0626\\u0627\\u06af\\u0627\\u062f\\u0627\\u0631\\u06cc: "
                    + (notificationsEnabled() ? "\\u2713" : "\\u2717 \\u2014 \\u0686\\u0627\\u0644\\u0627\\u06a9\\u06cc \\u0628\\u06a9\\u06d5")
                    + "\\nShizuku: " + shizukuStatus() + "\\n"''')

# FCC supervisor: never give up after 12 deaths; reset after stable run
rep(m, """                    if (deaths >= 12) {
                        setClaudeStatusRaw("FCC دەستی پێ نەکرد — " + deathDetail
                                + ". لۆگ ببینە، پاشان Restart دابگرە.");
                        status("FCC دەستی پێ نەکرد — لۆگ ببینە.");
                        break;
                    }""",
"""                    // 3.35: FCC supervisor NEVER gives up (was: stop
                    // after 12 deaths). Backoff caps at 60s; a stable
                    // run resets the death count.
                    if (upSecs >= 120) deaths = 0;""")

# onDestroy: do not kill stacks (activity death != work death)
rep(m, """    protected void onDestroy() {
        destroyed = true;
        fccGen++;
        if (opencodeProcess != null) opencodeProcess.destroy();
        if (jarvisProcess != null) jarvisProcess.destroy();
        if (claudeTermProcess != null) claudeTermProcess.destroy();
        if (claudeChatProcess != null) claudeChatProcess.destroy();
        if (fccProcess != null) fccProcess.destroy();
        if (termProcess != null) termProcess.destroy();
        if (bridge != null) bridge.stop();
        super.onDestroy();
    }""",
"""    protected void onDestroy() {
        // 3.35: activity destroyed (swipe/rotation/OEM) must NOT
        // kill Claude/OpenCode/FCC/chat/bridge. The foreground
        // service keeps the process; supervisors keep backends
        // alive; explicit mode change / Restart still stops stacks.
        log("onDestroy: stacks kept running (3.35 never-stop)");
        startKeepAlive();
        super.onDestroy();
    }""")
print("patch part2 ok")

# ---------- claude-chat.py: never-stop + isolation + VPN alert ----------
c = "app/assets/claude-chat.py"

# --- session isolation: per-session model, load specific session ---
rep(c, '''            "seed_custom": src.get("seed_custom"),''',
'''            "seed_custom": src.get("seed_custom"),
            "model": src.get("model"),''')
rep(c, '''def load_state():
    with _store_lock:
        store = load_store()
        out = dict(_active(store))
        out["model"] = store.get("model")
        return out''',
'''def load_state():
    with _store_lock:
        store = load_store()
        out = dict(_active(store))
        out["model"] = out.get("model") or store.get("model")
        return out

def load_state_for(sid):
    """3.35 isolation: load ONE named session, never the active one
    by accident. Returns None if it no longer exists."""
    with _store_lock:
        store = load_store()
        for x in store["sessions"]:
            if x.get("id") == sid:
                out = dict(x)
                out["model"] = out.get("model") or store.get("model")
                return out
        return None''')
rep(c, '''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path"):''',
'''            for k in ("session_id", "oc_session_id", "seed_claude",
                      "seed_oc", "seed_custom", "continued_from",
                      "continued_from_title", "handoff_path", "model"):''')

# --- strict genuine OpenCode limit + resume words + alert texts ---
rep(c, '''def _handoff_summary(history, pending, reason):''',
'''# 3.35: VPN alert ONLY for a VERIFIED genuine OpenCode limit while
# using an OpenCode model inside Claude chat. Strict: explicit
# quota/rate-limit payload required. Timeout, background kill, empty
# reply, stream drop, overloaded, 5xx, bare "limit", bare 429 with
# no limit wording = uncertain -> NO alert, auto-recover silently.
VPN_ALERT = {
    "ku": "\\u0628\\u0695\\u06c6 VPN \\u062f\\u0627\\u06af\\u06cc\\u0631\\u0633\\u06ce\\u0646\\u06d5 \\u0648 \\u0628\\u06b5\\u06ce \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5",
    "ar": "\\u0634\\u063a\\u0651\\u0644 VPN \\u0648\\u0642\\u0644 \\u0627\\u0633\\u062a\\u0645\\u0631",
    "en": "Turn on VPN and say continue",
}
RESUME_WORDS = ("\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5",
                "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645",
                "\\u0627\\u0633\\u062a\\u0645\\u0631", "continue", "resume")

def is_resume_word(text):
    t = (text or "").strip().strip(".!\\u060c").lower()
    return t in RESUME_WORDS

def is_genuine_oc_limit(msg, status=0, name=""):
    t = ((msg or "") + " " + (name or "")).lower()
    uncertain = ("timeout", "timed out", "killed", "empty", "silent",
                 "no reply", "connection", "econn", "socket", "dropped",
                 "overloaded", "not running", "background", "abort",
                 "502", "503", "504", "internal server")
    if any(k in t for k in uncertain):
        return False
    strong = ("rate limit", "rate_limit", "ratelimit",
              "quota exceeded", "quota_exceeded", "insufficient_quota",
              "exceeded your current quota", "usage limit reached",
              "limit reached", "reached your limit",
              "too many requests", "free usage exceeded",
              "credits exhausted", "credit balance is too low",
              "daily limit", "monthly limit")
    if any(k in t for k in strong):
        return True
    # 429 counts only with explicit limit/quota wording in payload
    if status == 429 and ("limit" in t or "quota" in t):
        return True
    return False

def _handoff_summary(history, pending, reason):''')

# --- bridge isolation: other OC sessions' errors never leak in ---
rep(c, '''        if typ == "message.updated":
            info = props.get("info") or {}''',
'''        if typ == "message.updated":
            info = props.get("info") or {}
            if info.get("sessionID") not in (None, sid):
                return  # 3.35: another session, never mix''')
rep(c, '''                if info.get("error"):
                    err = info["error"]
                    msg = (err.get("data") or {}).get("message") or err.get("name") or "error"
                    result["error"] = redact(str(msg))[:1000]''',
'''                if info.get("error") and info.get("sessionID") == sid:
                    err = info["error"]
                    msg = (err.get("data") or {}).get("message") or err.get("name") or "error"
                    result["error"] = redact(str(msg))[:1000]
                    result["error_name"] = str(err.get("name") or "")
                    result["error_status"] = int(
                        (err.get("data") or {}).get("statusCode") or 0)''')
rep(c, '''        elif typ == "session.error":
            if props.get("sessionID") in (None, sid):
                err = props.get("error") or {}
                msg = (err.get("data") or {}).get("message") or err.get("name") or "OpenCode error"
                result["error"] = redact(str(msg))[:1000]
                done.set()''',
'''        elif typ == "session.error":
            if props.get("sessionID") == sid:
                err = props.get("error") or {}
                msg = (err.get("data") or {}).get("message") or err.get("name") or "OpenCode error"
                result["error"] = redact(str(msg))[:1000]
                result["error_name"] = str(err.get("name") or "")
                result["error_status"] = int(
                    (err.get("data") or {}).get("statusCode") or 0)
                done.set()''')
rep(c, '''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False}''',
'''    result = {"text": "", "error": None, "oc_user_msg_id": None,
              "last_activity": time.time(), "saw_event": False,
              "error_name": "", "error_status": 0}''')
rep(c, '''    state["_last_error"] = result["error"]''',
'''    state["_last_error"] = result["error"]
    state["_last_error_name"] = result.get("error_name") or ""
    state["_last_error_status"] = result.get("error_status") or 0''')

# bridge: no 1800s silence abort; heartbeat + backend restart only
rep(c, '''        if idle > 1800:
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
            break''',
'''        # 3.35: long silence alone NEVER aborts (long tool steps).
        # Heartbeat above + dead-backend restart; only user Stop or
        # a real session error/idle ends the turn.''')

# bash tool: no hard kill on long silent work; heartbeat instead
rep(c, '''        deadline = time.time() + 3600
        last_out = time.time()''',
'''        last_out = time.time()
        last_hb = time.time()''')
rep(c, '''            if time.time() > deadline or \\
                    time.time() - last_out > 900:
                try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception: pass
                out += "\\n[timeout: no output for 900s]"
                emit({"t": "tool_output", "id": tool_id or "bash",
                      "text": "\\n[timeout: no output for 900s]"})
                break''',
'''            if time.time() - last_out > 300 and \\
                    time.time() - last_hb > 300:
                # 3.35: silent long command keeps running; heartbeat
                last_hb = time.time()
                emit({"t": "wait", "text":
                      "\\u0641\\u06d5\\u0631\\u0645\\u0627\\u0646\\u06d5\\u06a9\\u06d5 \\u0647\\u06ce\\u0634\\u062a\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 (" +
                      str(int(time.time() - last_out)) + "s)"})''')

# provider stream socket timeout 900 -> 3600 (inactivity only)
p = P / c; s = p.read_text()
assert s.count("timeout=900") == 3, s.count("timeout=900")
p.write_text(s.replace("timeout=900", "timeout=3600"))
print("patch part3 ok")

# --- job manager: turn decoupled from connection, queue, recovery ---
JOB_CODE = '''
# ---------- 3.35 never-stop job manager ----------
# A turn runs in a background worker, NOT inside the HTTP request.
# WebView/background disconnect can no longer kill Claude/OpenCode.
# Queue + pending-limit work are persisted per chat session (isolation:
# session A pending/queue never resumes inside session B).
JOB_FILE = os.environ.get("CYBER_JOB_FILE", "/root/.claude-chat-job.json")
ALERT_FILE = os.environ.get("CYBER_ALERT_FILE", "/root/.claude-alert.json")
_job_lock = threading.Lock()
_job = {"status": "idle", "queue": [], "pending": {}, "events": [],
        "current": None, "last_done_id": None, "attached": 0,
        "worker": False}

def _job_save_locked():
    try:
        data = {"status": _job["status"], "queue": _job["queue"],
                "pending": _job["pending"], "current": _job["current"],
                "last_done_id": _job["last_done_id"],
                "events": _job["events"][-300:]}
        tmp = JOB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, JOB_FILE)
    except Exception:
        pass

def _job_load():
    try:
        with open(JOB_FILE, encoding="utf-8") as f:
            d = json.load(f)
        _job["queue"] = d.get("queue") or []
        _job["pending"] = d.get("pending") or {}
        _job["last_done_id"] = d.get("last_done_id")
        cur = d.get("current")
        if d.get("status") == "running" and cur and cur.get("text"):
            # crash/background-kill recovery: same session, same text,
            # front of queue. Nothing is forgotten or mixed.
            cur = dict(cur); cur["recovered"] = True
            _job["queue"] = [cur] + _job["queue"]
        _job["status"] = "idle"; _job["current"] = None
    except Exception:
        pass

def _write_alert(kind):
    texts = {
        "vpn": VPN_ALERT,
        "done": {"ku": "Claude \\u062a\\u06d5\\u0648\\u0627\\u0648 \\u0628\\u0648\\u0648 \\u2713",
                 "ar": "\\u0627\\u0646\\u062a\\u0647\\u0649 Claude \\u2713",
                 "en": "Claude finished \\u2713"},
    }
    t = texts.get(kind) or texts["done"]
    try:
        tmp = ALERT_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"id": uuid.uuid4().hex, "type": kind,
                       "ts": int(time.time()), "ku": t["ku"],
                       "ar": t["ar"], "en": t["en"]}, f,
                      ensure_ascii=False)
        os.replace(tmp, ALERT_FILE)
    except Exception:
        pass

def _set_pending(session_id, text, model):
    with _job_lock:
        _job["pending"][session_id] = {
            "text": text, "model": model, "ts": int(time.time())}
        _job_save_locked()

def _pop_pending(session_id):
    with _job_lock:
        p = _job["pending"].pop(session_id, None)
        if p:
            _job_save_locked()
        return p

def _enqueue(text, session_id, model):
    item = {"id": uuid.uuid4().hex[:12], "text": text,
            "session_id": session_id, "model": model,
            "ts": int(time.time())}
    with _job_lock:
        _job["queue"].append(item)
        pos = len(_job["queue"]) - (1 if _job["status"] == "running"
                                    else 0)
        _job_save_locked()
        start = not _job["worker"]
        if start:
            _job["worker"] = True
    if start:
        threading.Thread(target=_job_worker, daemon=True,
                         name="claude-job").start()
    return item["id"], max(pos, 0)

def _job_worker():
    while True:
        with _job_lock:
            if not _job["queue"]:
                _job["status"] = "idle"; _job["current"] = None
                _job["worker"] = False
                _job_save_locked()
                return
            item = _job["queue"].pop(0)
            _job["status"] = "running"; _job["current"] = item
            _job["events"] = []
            _job_save_locked()
        started = time.time()
        last_save = [0.0]
        def emit(ev):
            with _job_lock:
                _job["events"].append(ev)
                if len(_job["events"]) > 3000:
                    del _job["events"][:1000]
                if time.time() - last_save[0] > 5:
                    last_save[0] = time.time()
                    _job_save_locked()
        with _lock:
            try:
                _run_send_turn(item["text"], emit,
                               item.get("session_id"),
                               item.get("model"))
            except Exception as e:
                emit({"t": "error", "text": redact(str(e))[:500]})
                emit({"t": "done", "model": item.get("model")})
        dur = time.time() - started
        with _job_lock:
            _job["last_done_id"] = item["id"]
            _job["status"] = "idle"; _job["current"] = None
            attached = _job["attached"]
            _job_save_locked()
        if dur > 45 and not _current["stopped"]:
            _write_alert("done")

def _job_public(since=0):
    with _job_lock:
        return {"status": _job["status"],
                "current_id": (_job["current"] or {}).get("id"),
                "current_session": (_job["current"] or {}).get(
                    "session_id"),
                "last_done_id": _job["last_done_id"],
                "queue": [{"id": q["id"],
                           "session_id": q.get("session_id")}
                          for q in _job["queue"]],
                "pending_sessions": list(_job["pending"].keys()),
                "events": _job["events"][since:],
                "event_count": len(_job["events"])}

def _custom_turn_retry(text, prov, cmodel, state, emit):
    # stream drop / 5xx: silent retry with backoff; limit: no retry
    for attempt in range(4):
        try:
            return custom_turn(text, prov, cmodel, state, emit)
        except ProvError as e:
            if classify_limit(e.msg, e.status) or attempt == 3 or \\
                    e.status not in (0, 502, 503, 504):
                raise
            emit({"t": "wait", "text":
                  "\\u067e\\u06d5\\u06cc\\u0648\\u06d5\\u0646\\u062f\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u067e\\u0686\\u0695\\u0627\\u060c \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645\\u2026"})
            time.sleep(3 * (attempt + 1))
        except Exception as e:
            t = str(e).lower()
            if attempt == 3 or not any(k in t for k in (
                    "connection", "econn", "socket", "timed out",
                    "timeout", "reset", "broken pipe")):
                raise
            emit({"t": "wait", "text":
                  "\\u067e\\u06d5\\u06cc\\u0648\\u06d5\\u0646\\u062f\\u06cc\\u06cc\\u06d5\\u06a9\\u06d5 \\u067e\\u0686\\u0695\\u0627\\u060c \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645\\u2026"})
            time.sleep(3 * (attempt + 1))

def _bridge_supervisor():
    # OpenCode<->Claude bridge: if OpenCode dies while a job runs or
    # the selected model is an OpenCode model, restart it. Heartbeat
    # supervision, backoff inside ensure_opencode spawn lock.
    while True:
        time.sleep(15)
        try:
            with _job_lock:
                running = _job["status"] == "running"
                cur_model = ((_job["current"] or {}).get("model")
                             or "")
            want = running and cur_model.startswith("opencode/")
            if want and not oc_health(2):
                ensure_opencode(wait=120)
        except Exception:
            pass

_job_load()
threading.Thread(target=_bridge_supervisor, daemon=True,
                 name="bridge-supervisor").start()
if _job["queue"]:
    with _job_lock:
        _job["worker"] = True
    threading.Thread(target=_job_worker, daemon=True,
                     name="claude-job-recovery").start()

'''
rep(c, "\nclass H(BaseHTTPRequestHandler):",
    "\n" + JOB_CODE + "\nclass H(BaseHTTPRequestHandler):")

# GET /job for reconnect/poll
rep(c, '''        elif self.path == "/health":''',
'''        elif self.path.startswith("/job"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            since = int((q.get("since") or ["0"])[0] or 0)
            self._send(200, json.dumps(_job_public(since),
                                       ensure_ascii=False))
        elif self.path == "/health":''')
print("patch part4 ok")

# --- transform /send: background job, disconnect never kills work ---
p = P / c; s = p.read_text()
start = s.index('        if self.path != "/send":')
end = s.index("\ndef _oc_abort")
seg = s[start:end]
emit_def = ('            def emit(ev):\n'
            '                self.wfile.write((json.dumps(ev, '
            'ensure_ascii=False) + "\\n").encode("utf-8"))\n'
            '                self.wfile.flush()\n')
assert emit_def in seg
body = seg[seg.index(emit_def) + len(emit_def):]
# dedent 4: try-contents 12->8, except/finally 8->4
lines = []
for ln in body.split("\n"):
    lines.append(ln[4:] if ln.startswith("    ") else ln)
body = "\n".join(lines)

def brep(old, new, cnt=1):
    global body
    assert old in body, old[:140]
    body = body.replace(old, new, cnt)

brep('''        state = load_state()
        model = state.get("model") or "gpt-6.1-sol"''',
'''        state = load_state_for(session_id) or load_state()
        session_id = state.get("id")
        model = model_override or state.get("model") or "gpt-6.1-sol"
        state["model"] = model
        # 3.35 resume: «بەردەوام بە» in the SAME session resumes the
        # preserved pending work (genuine-limit pause). Another
        # session saying it is a normal turn, never consumes it.
        if is_resume_word(text):
            _pend = _pop_pending(session_id)
            if _pend and _pend.get("text"):
                emit({"t": "notice", "text":
                      "\\u0644\\u06d5\\u0648 \\u0634\\u0648\\u06ce\\u0646\\u06d5\\u0648\\u06d5 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645 \\u06a9\\u06d5 \\u0648\\u06d5\\u0633\\u062a\\u0627\\u0628\\u0648\\u0648\\u2026"})
                text = (_pend["text"] +
                        "\\n\\n[\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5 \\u2014 continue exactly from where "
                        "you stopped, full context above.]")''')

# custom provider: silent stream-drop retry
body = body.replace("reply = custom_turn(text, prov, cmodel, state, emit)",
                    "reply = _custom_turn_retry(text, prov, cmodel, "
                    "state, emit)")
body = body.replace("reply = custom_turn(text, prov, cmodel,\n"
                    "                                                state, emit)",
                    "reply = _custom_turn_retry(text, prov, cmodel,\n"
                    "                                                state, emit)")

# --- OpenCode branch: retries, strict genuine limit, VPN alert ---
oc_start = body.index('        if model.startswith("opencode/"):')
oc_end = body.index('        waited = 0')
oc_new = '''        if model.startswith("opencode/"):
            # bridge path: bypass FCC, straight to local OpenCode.
            # 3.35: kill/empty/transient/stream-drop auto-recover
            # silently (retry + backend restart, backoff). ONLY a
            # verified genuine OpenCode limit shows the VPN alert.
            reply = ""; oc_err = None; oc_kind = None
            genuine = False
            for attempt in range(4):
                reply = bridge_turn(text, model.split("/", 1)[1],
                                    state, emit)
                oc_err = state.pop("_last_error", None)
                oc_kind = state.pop("_last_error_kind", None)
                oc_name = state.pop("_last_error_name", "")
                oc_status = state.pop("_last_error_status", 0)
                genuine = is_genuine_oc_limit(oc_err, oc_status,
                                              oc_name)
                if reply or _current["stopped"] or genuine:
                    break
                if attempt == 3:
                    break
                if oc_kind in ("kill", "empty"):
                    emit({"t": "wait", "text":
                          "OpenCode \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u062f\\u06d5\\u0633\\u062a\\u06cc \\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0631\\u06ce\\u062a\\u06d5\\u0648\\u06d5 \\u0648 \\u0647\\u06d5\\u0645\\u0627\\u0646 \\u06a9\\u0627\\u0631 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u06ce\\u062a\\u2026"})
                    ensure_opencode(wait=120, emit=emit)
                    time.sleep(3 * (attempt + 1))
                    continue
                if oc_err and classify_limit(oc_err) == "transient":
                    emit({"t": "wait", "text":
                          "\\u0633\\u0646\\u0648\\u0648\\u0631\\u06cc \\u06a9\\u0627\\u062a\\u06cc\\u06cc\\u06d5\\u060c \\u06a9\\u06d5\\u0645\\u06ce\\u06a9 \\u0686\\u0627\\u0648\\u06d5\\u0695\\u06ce \\u062f\\u06d5\\u06a9\\u06d5\\u0645 \\u0648 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u0645\\u2026"})
                    time.sleep(5 * (attempt + 1))
                    continue
                break
            if genuine and not _current["stopped"]:
                # TRULY the OpenCode limit, OpenCode model in Claude:
                # preserve pending work per session, beautiful VPN
                # alert + system notification, input ready with
                # «بەردەوام بە». Rollover (3.27) still applies first
                # when it is a rollover-class limit.
                target_sid = session_id
                if reply:
                    state.setdefault("history", []).append(user_entry)
                    state["history"].append(
                        {"id": new_msg_id(), "role": "assistant",
                         "text": reply, "model": model})
                    append_seed(state, "oc", text, reply)
                    save_state(state)
                    _set_pending(target_sid,
                                 "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5 \\u0644\\u06d5\\u0648 \\u0634\\u0648\\u06ce\\u0646\\u06d5\\u0648\\u06d5 \\u06a9\\u06d5 \\u0648\\u06d5\\u0633\\u062a\\u0627\\u06cc\\u062a",
                                 model)
                else:
                    if classify_limit(oc_err) == "rollover":
                        ns = rollover_events(state, text, oc_err,
                                             "opencode", emit)
                        if ns is not None:
                            target_sid = ns.get("id") or target_sid
                    _set_pending(target_sid, text, model)
                _write_alert("vpn")
                emit({"t": "vpn_alert", "text": VPN_ALERT["ku"],
                      "ar": VPN_ALERT["ar"], "en": VPN_ALERT["en"],
                      "restore_input": "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5",
                      "backend": "opencode", "model": model})
                emit({"t": "done", "session_id": target_sid,
                      "model": model})
                return
            if oc_err and classify_limit(oc_err) == "rollover" \\
                    and not _current["stopped"]:
                # context/session rollover, NOT a genuine quota
                # limit: 3.27 handoff, no VPN alert.
                ns = rollover_events(state, text, oc_err,
                                     "opencode", emit)
                if ns is not None:
                    emit({"t": "done",
                          "session_id": ns.get("oc_session_id"),
                          "model": model})
                    return
            if _current["stopped"]:
                emit({"t": "error", "text": "\\u0648\\u06d5\\u0633\\u062a\\u06ce\\u0646\\u0631\\u0627 \\u25a0"})
            elif not reply and oc_kind in ("kill", "empty"):
                # recovery exhausted: honest named cause, NO VPN
                # alert, pending preserved for «بەردەوام بە»
                _set_pending(session_id, text, model)
                emit({"t": "error", "text":
                      "OpenCode \\u0648\\u06d5\\u06b5\\u0627\\u0645\\u06cc \\u0646\\u06d5\\u062f\\u0627\\u06cc\\u06d5\\u0648\\u06d5 \\u0648 \\u0686\\u06d5\\u0646\\u062f \\u062c\\u0627\\u0631 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u0647\\u06d5\\u0648\\u06b5\\u0645 \\u062f\\u0627\\u06cc\\u06d5\\u0648\\u06d5 \\u2014 \\u06a9\\u0627\\u0631\\u06d5\\u06a9\\u06d5 \\u067e\\u0627\\u0631\\u06ce\\u0632\\u0631\\u0627\\u0648\\u06d5\\u060c \\u0628\\u06b5\\u06ce \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5.",
                      "restore_input": "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5"})
            oc_mid = state.pop("_oc_user_msg_id", None)
            oc_sid_used = state.pop("_oc_session_used", None)
            if oc_mid:
                user_entry["oc_message_id"] = oc_mid
                user_entry["oc_session_id"] = oc_sid_used
            if reply or not oc_kind:
                state.setdefault("history", []).append(user_entry)
            if reply:
                state["history"].append(
                    {"id": new_msg_id(), "role": "assistant",
                     "text": reply, "model": model})
            append_seed(state, "oc", text, reply)
            save_state(state)
            emit({"t": "done", "session_id": state.get("oc_session_id"),
                  "model": model})
            return
'''
body = body[:oc_start] + oc_new + body[oc_end:]

# --- Claude branch: FCC wait heartbeat, no 180s cap ---
brep('''        waited = 0
        while not fcc_ok() and waited < 180:
            if waited == 0:
                emit({"t": "wait", "text": "FCC دەست پێ دەکات… چاوەڕێ بکە"})
            time.sleep(2); waited += 2
        if not fcc_ok():
            emit({"t": "error", "text": "FCC وەڵام نادات — لۆگ ببینە و Restart دابگرە."})
            emit({"t": "done"})
            return''',
'''        waited = 0
        while not fcc_ok() and waited < 1800 \\
                and not _current["stopped"]:
            if waited % 30 == 0:
                emit({"t": "wait", "text":
                      "FCC \\u062f\\u06d5\\u0633\\u062a \\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 \\u0686\\u0627\\u0648\\u06d5\\u0695\\u06ce \\u0628\\u06a9\\u06d5 (" +
                      str(waited) + "s)"})
            time.sleep(2); waited += 2
        if not fcc_ok():
            _set_pending(session_id, text, model)
            emit({"t": "error", "text":
                  "FCC \\u0648\\u06d5\\u06b5\\u0627\\u0645 \\u0646\\u0627\\u062f\\u0627\\u062a \\u2014 \\u06a9\\u0627\\u0631\\u06d5\\u06a9\\u06d5 \\u067e\\u0627\\u0631\\u06ce\\u0632\\u0631\\u0627\\u0648\\u06d5\\u060c \\u0628\\u06b5\\u06ce \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5.",
                  "restore_input": "\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5"})
            emit({"t": "done", "model": model})
            return''')

# Claude proc heartbeat + death retry with resume
brep('''            held = []
            for line in proc.stdout:''',
'''            held = []
            _last_line = [time.time()]
            def _hb():
                while proc.poll() is None:
                    time.sleep(20)
                    if time.time() - _last_line[0] > 60:
                        emit({"t": "wait", "text":
                              "Claude \\u0647\\u06ce\\u0634\\u062a\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 (" +
                              str(int(time.time() - _last_line[0])) +
                              "s)"})
                        _last_line[0] = time.time()
            threading.Thread(target=_hb, daemon=True).start()
            for line in proc.stdout:
                _last_line[0] = time.time()''')

brep('''        ctx, held, rc, err_tail = run_turn(bool(state.get("session_id")))
        no_conv = any("No conversation found" in (e.get("text") or "")
                      for e in held)
        if no_conv and not ctx["text"] and not _current["stopped"]:
            state["session_id"] = None
            ctx, held, rc, err_tail = run_turn(False)''',
'''        _orig_prompt = prompt_text
        ctx, held, rc, err_tail = run_turn(bool(state.get("session_id")))
        no_conv = any("No conversation found" in (e.get("text") or "")
                      for e in held)
        if no_conv and not ctx["text"] and not _current["stopped"]:
            state["session_id"] = None
            prompt_text = _orig_prompt
            ctx, held, rc, err_tail = run_turn(False)
        # 3.35: Claude/FCC death mid-turn -> silent auto-recovery:
        # wait for FCC (supervisor restarts it), resume the SAME
        # Claude session, continue. Never a VPN alert here.
        for _attempt in range(5):
            _held_txt = " ".join(e.get("text") or "" for e in held)
            _err_txt = (_held_txt + " " + "\\n".join(err_tail)).lower()
            _death = (rc not in (0, None) or
                      any(k in _err_txt for k in (
                          "econnrefused", "econnreset", "connection",
                          "socket", "fetch failed", "network")))
            if (not _death or _current["stopped"] or
                    classify_limit(_held_txt) == "rollover"):
                break
            emit({"t": "wait", "text":
                  "Claude \\u067e\\u0686\\u0695\\u0627\\u060c \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u062f\\u0648\\u0648\\u0628\\u0627\\u0631\\u06d5 \\u062f\\u06d5\\u0633\\u062a\\u06cc \\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u06d5\\u0648\\u06d5 \\u0648 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u06ce\\u062a\\u2026"})
            _w = 0
            while not fcc_ok() and _w < 600 \\
                    and not _current["stopped"]:
                time.sleep(2); _w += 2
            time.sleep(3 * (_attempt + 1))
            _prev_text = ctx.get("text") or ""
            if ctx.get("session_id"):
                state["session_id"] = ctx["session_id"]
            prompt_text = ("\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5 \\u0644\\u06d5\\u0648 \\u0634\\u0648\\u06ce\\u0646\\u06d5\\u0648\\u06d5 \\u06a9\\u06d5 \\u0648\\u06d5\\u0633\\u062a\\u0627\\u06cc\\u062a"
                           if _prev_text else _orig_prompt)
            ctx, held, rc, err_tail = run_turn(
                bool(state.get("session_id")))
            if _prev_text and ctx.get("text"):
                ctx["text"] = _prev_text + ctx["text"]
            elif _prev_text:
                ctx["text"] = _prev_text''')

# Claude final failure: preserve pending (no VPN alert)
brep('''        elif rc not in (0, None) and ctx["result"] is None and not held:''',
'''        elif rc not in (0, None) and ctx["result"] is None and not held:
            _set_pending(session_id, text, model)''')

# disconnect/exception: NEVER kill work
bp_start = body.index("    except (BrokenPipeError, ConnectionResetError):")
bp_end = body.index("    finally:")
body = (body[:bp_start] +
'''    except (BrokenPipeError, ConnectionResetError):
        # 3.35: client disconnected - work continues in background.
        pass
    except Exception as e:
        try:
            emit({"t": "error", "text": redact(str(e))[:500]})
        except Exception:
            pass
''' + body[bp_end:])
body = body.replace("        _lock.release()\n", "")

handler = '''        if self.path == "/queue":
            try:
                qtext = (json.loads(raw or b"{}").get("text")
                         or "").strip()
            except Exception:
                qtext = ""
            if not qtext:
                self._send(400, '{"error":"empty"}'); return
            _st = load_state()
            _jid, _pos = _enqueue(qtext, _st.get("id"),
                                  _st.get("model"))
            self._send(200, json.dumps(
                {"ok": True, "queued": _pos, "job_id": _jid},
                ensure_ascii=False))
            return
        if self.path != "/send":
            self._send(404, "{}")
            return
        try:
            text = (json.loads(raw or b"{}").get("text") or "").strip()
        except Exception:
            text = ""
        if not text:
            self._send(400, '{"error":"empty"}')
            return
        _st = load_state()
        _jid, _pos = _enqueue(text, _st.get("id"), _st.get("model"))
        # stream this job events; disconnect only detaches the
        # viewer, the background job keeps running (3.35 root fix)
        try:
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            with _job_lock:
                _job["attached"] += 1
            _since = 0; _hb_at = time.time()
            if _pos > 0:
                self.wfile.write((json.dumps(
                    {"t": "queued", "pos": _pos},
                    ensure_ascii=False) + "\\n").encode("utf-8"))
                self.wfile.flush()
            while True:
                with _job_lock:
                    _cur = (_job["current"] or {}).get("id")
                    _done_id = _job["last_done_id"]
                    _evs = list(_job["events"][_since:]) \\
                        if _cur == _jid or _done_id == _jid else []
                    if _cur == _jid or _done_id == _jid:
                        _since = len(_job["events"])
                for _ev in _evs:
                    self.wfile.write((json.dumps(
                        _ev, ensure_ascii=False) + "\\n").encode("utf-8"))
                if _evs:
                    self.wfile.flush(); _hb_at = time.time()
                if _done_id == _jid and not _evs:
                    break
                if time.time() - _hb_at > 25:
                    self.wfile.write(b'{"t":"ping"}\\n')
                    self.wfile.flush(); _hb_at = time.time()
                time.sleep(0.25)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with _job_lock:
                _job["attached"] = max(0, _job["attached"] - 1)
        return

def _run_send_turn(text, emit, session_id=None, model_override=None):
    try:
'''
s = s[:start] + handler + body + s[end:]
p.write_text(s)
print("patch part5 ok")

# --- fix job event race: keep finished job events snapshot ---
rep(c, '''        with _job_lock:
            _job["last_done_id"] = item["id"]''',
'''        with _job_lock:
            _job["last_done_id"] = item["id"]
            _job["last_events"] = list(_job["events"])''')
rep(c, '''                    _evs = list(_job["events"][_since:]) \\
                        if _cur == _jid or _done_id == _jid else []
                    if _cur == _jid or _done_id == _jid:
                        _since = len(_job["events"])''',
'''                    if _cur == _jid:
                        _src = _job["events"]
                    elif _done_id == _jid:
                        _src = _job.get("last_events") or []
                    else:
                        _src = []
                    _evs = list(_src[_since:])
                    _since = len(_src)''')

# --- JS: beautiful VPN alert card, queue, reconnect ---
rep(c, "</style>", """
.vpnalert{display:flex;gap:12px;align-items:center;margin:14px 4px;
 padding:16px 18px;border-radius:18px;direction:rtl;
 background:linear-gradient(145deg,#2e2a26,#241f1c);
 border:1px solid #d97757;box-shadow:0 8px 28px rgba(0,0,0,.45),
 inset 0 1px 0 rgba(243,237,228,.08)}
.vpnalert svg{flex:0 0 auto}
.vpnalert .vt{font-family:CyberVazir,CyberNaskh,CyberArabic,sans-serif;
 font-size:21px;font-weight:700;line-height:1.9;color:#f3ede4;
 letter-spacing:0}
.vpnalert .vs{font-family:CyberVazir,CyberNaskh,sans-serif;
 font-size:14.5px;line-height:1.8;color:#c4b8a8}
</style>""", 1)

rep(c, """    else if(ev.t==='notice'){thinkDone();line('sys','✻',ev.text);
     if(ev.restore_input){const inp=document.getElementById('inp');
      if(inp&&!inp.value)inp.value=ev.restore_input}}""",
"""     else if(ev.t==='vpn_alert'){thinkDone();finishSeg();cur=null;acc='';
      vpnCard(ev);
      if(ev.restore_input){inp.value=ev.restore_input;
       inp.style.height='auto'}}
     else if(ev.t==='queued'){status.textContent='\\u0644\\u06d5 \\u0695\\u06cc\\u0632\\u062f\\u0627\\u06cc\\u06d5 ('+ev.pos+') \\u2014 \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u0646\\u06ce\\u0631\\u062f\\u0631\\u06ce\\u062a'}
    else if(ev.t==='notice'){thinkDone();line('sys','✻',ev.text);
     if(ev.restore_input){const inp=document.getElementById('inp');
      if(inp&&!inp.value)inp.value=ev.restore_input}}
     else if(ev.t==='error'&&ev.restore_input){inp.value=ev.restore_input}""")

# vpnCard function + job recovery on load, before hist();health()
rep(c, "hist();health();models(false);",
"""function vpnCard(ev){
 const t=LANG==='ar'?(ev.ar||ev.text):LANG==='en'?(ev.en||ev.text):ev.text;
 const sub=LANG==='ar'?'\\u0627\\u0644\\u0639\\u0645\\u0644 \\u0645\\u062d\\u0641\\u0648\\u0638 \\u2014 \\u0633\\u064a\\u0643\\u0645\\u0644 \\u0645\\u0646 \\u062d\\u064a\\u062b \\u062a\\u0648\\u0642\\u0641'
  :LANG==='en'?'Your work is saved \\u2014 it resumes where it stopped'
  :'\\u06a9\\u0627\\u0631\\u06d5\\u06a9\\u06d5\\u062a \\u067e\\u0627\\u0631\\u06ce\\u0632\\u0631\\u0627\\u0648\\u06d5 \\u2014 \\u0644\\u06d5\\u0648 \\u0634\\u0648\\u06ce\\u0646\\u06d5\\u0648\\u06d5 \\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u062f\\u06d5\\u0628\\u06ce\\u062a';
 const d=document.createElement('div');d.className='vpnalert';
 d.setAttribute('dir',LANG==='en'?'ltr':'rtl');
 d.innerHTML='<svg width="34" height="34" viewBox="0 0 24 24" fill="none">'
  +'<circle cx="12" cy="12" r="10" stroke="#d97757" stroke-width="1.6"/>'
  +'<path d="M12 7v6" stroke="#e8a184" stroke-width="2.2" stroke-linecap="round"/>'
  +'<circle cx="12" cy="16.6" r="1.4" fill="#e8a184"/></svg>'
  +'<div><div class="vt"></div><div class="vs"></div></div>';
 d.querySelector('.vt').textContent=t;
 d.querySelector('.vs').textContent=sub;
 chat.appendChild(d);scrollEnd()}
async function jobRecover(){
 try{const r=await fetch('/job');const j=await r.json();
  if(j.pending_sessions&&j.pending_sessions.length&&!inp.value){
   inp.value='\\u0628\\u06d5\\u0631\\u062f\\u06d5\\u0648\\u0627\\u0645 \\u0628\\u06d5'}
  if(j.status==='running'){
   status.textContent='Claude \\u0647\\u06ce\\u0634\\u062a\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026';
   const iv=setInterval(async()=>{
    try{const r2=await fetch('/job');const j2=await r2.json();
     if(j2.status!=='running'){clearInterval(iv);hist();
      status.textContent='\\u0626\\u0627\\u0645\\u0627\\u062f\\u06d5\\u06cc\\u06d5 \\u2713'}}
    catch(e){}},4000)}
 }catch(e){}}
hist();health();models(false);jobRecover();""")

# queue while busy: Enter/send with text queues instead of dropping
rep(c, "async function go(){const text=inp.value.trim();if(!text||busy)return;",
"""async function go(){const text=inp.value.trim();if(!text)return;
 if(busy){try{await fetch('/queue',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({text})});
  inp.value='';inp.style.height='auto';
  line('sys','✻','\\u0644\\u06d5 \\u0695\\u06cc\\u0632\\u062f\\u0627\\u06cc\\u06d5 \\u2014 \\u0628\\u06d5\\u062e\\u06c6\\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u0646\\u06ce\\u0631\\u062f\\u0631\\u06ce\\u062a: '+text)}
  catch(e){}return}""")

# stream drop in UI: job continues server-side, poll + reload result
rep(c, " catch(e){thinkDone();finishSeg();line('err','●','هەڵە: '+e)}",
""" catch(e){thinkDone();finishSeg();
   status.textContent='Claude \\u0647\\u06ce\\u0634\\u062a\\u0627 \\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026';
   jobRecover()}""")

rep(c, 'print("claude-chat 3.24 on', 'print("claude-chat 3.35 on')
print("patch 3.35 ok")

# --- README 3.35 entry ---
_rp = P / "README.md"
_rs = _rp.read_text()
_entry = """## v3.35 (2026-12-22) - Claude never stops
- Turn decoupled from the WebView/HTTP connection: background job
  worker + persisted per-session queue/pending; disconnect, swipe
  away, activity death no longer kill Claude/OpenCode work.
- FGS specialUse + wake/wifi locks renewed, boot receiver,
  onTaskRemoved/crash restart, battery Unrestricted + autostart +
  notifications guidance in Access, completion notification.
- Claude/FCC: no 180s FCC cap, heartbeat, death retry with
  --resume; FCC supervisor never gives up; Claude chat + OpenCode
  + bridge supervisors restart dead backends with backoff.
- Session isolation: each chat session own id/history/model/
  queue/pending; resume/rollover/recovery never mix sessions.
- Genuine OpenCode limit ONLY (OpenCode model inside Claude,
  verified quota/rate-limit payload): beautiful VPN alert card
  (Vazirmatn, Claude colours) + system notification
  «بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە»; pending work preserved,
  «بەردەوام بە» resumes it. Kill/timeout/empty/stream-drop/
  uncertain errors auto-recover silently, never that alert.
- Honest limit: force-stop or restricted battery can still kill
  the app; set battery Unrestricted, allow notifications, do
  not force-stop.

"""
if "## v3.35" not in _rs:
    _i = _rs.index("\n## v")
    _rp.write_text(_rs[:_i + 1] + _entry + _rs[_i + 1:])
print("readme ok")
rep(c, '<span class="dim">v3.25</span>', '<span class="dim">v3.35</span>')
print("header version ok")
