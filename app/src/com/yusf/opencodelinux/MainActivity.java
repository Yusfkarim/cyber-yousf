package com.yusf.opencodelinux;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.provider.Settings;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.util.TypedValue;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.system.Os;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.graphics.drawable.Drawable;
import android.content.res.ColorStateList;
import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.zip.GZIPInputStream;

import rikka.shizuku.Shizuku;

public class MainActivity extends Activity {
    private static final int PORT = 4096;
    // v3.5: compact animated globe + SVG vector icons everywhere.
    // v3.4 palette: midnight indigo + violet primary + mint accent,
    // soft layered cards, high contrast, easy on the eyes.
    private static final int C_BG = Color.rgb(23, 20, 18);
    private static final int C_CARD = Color.rgb(38, 34, 31);
    private static final int C_INPUT = Color.rgb(31, 27, 24);
    private static final int C_SECONDARY = Color.rgb(51, 46, 42);
    private static final int C_BORDER = Color.rgb(96, 84, 74);
    private static final int C_GREEN = Color.rgb(217, 119, 87);
    private static final int C_ACCENT = Color.rgb(232, 161, 132);
    private static final int C_TEXT = Color.rgb(243, 237, 228);
    private static final int C_MUTED = Color.rgb(196, 184, 168);
    private static final int C_ON_GREEN = Color.rgb(255, 248, 240);
    private static final String INSTALL_VERSION = "1";
    private static final String[] HOST_FILES = {
            "proot", "loader", "loader32", "libtalloc.so.2", "libandroid-shmem.so"
    };
    private static final String OPENCODE_CONFIG =
            "{\n" +
            "  \"$schema\": \"https://opencode.ai/config.json\",\n" +
            "  \"model\": \"ayai/aff-claude-sonnet-4-6-anthropic\",\n" +
            "  \"small_model\": \"ayai/aff-gpt-5-4-mini\",\n" +
            "  \"permission\": \"allow\",\n" +
            "  \"mcp\": { \"mt-manager\": { \"type\": \"remote\", \"url\": \"http://127.0.0.1:8787/mcp\", \"enabled\": true, \"oauth\": false, \"timeout\": 300000 }, \"cyber-phone\": { \"type\": \"remote\", \"url\": \"http://127.0.0.1:4097/phone/mcp\", \"enabled\": true, \"oauth\": false, \"timeout\": 300000 } },\n" +
            "  \"provider\": {\n" +
            "    \"ayai\": {\n" +
            "      \"npm\": \"@ai-sdk/openai-compatible\",\n" +
            "      \"name\": \"AYAI\",\n" +
            "      \"options\": {\n" +
            "        \"baseURL\": \"https://ayai-vpx-complete.vercel.app/v1\",\n" +
            "        \"apiKey\": \"YOUR_API_KEY\"\n" +
            "      },\n" +
            "      \"models\": {\n" +
            "        \"aff-claude-sonnet-4-6-anthropic\": { \"name\": \"Claude Sonnet 4.6 (AYAI)\" },\n" +
            "        \"aff-gpt-5-4\": { \"name\": \"GPT-5.4 (AYAI)\" },\n" +
            "        \"aff-gpt-5-4-mini\": { \"name\": \"GPT-5.4 Mini (AYAI)\" },\n" +
            "        \"aff-claude-sonnet-5-5\": { \"name\": \"Claude Sonnet 5.5 (AYAI)\" },\n" +
            "        \"aff-claude-opus-4-8-anthropic\": { \"name\": \"Claude Opus 4.8 (AYAI)\" },\n" +
            "        \"aff-deepseek-v4-flash-openrouter\": { \"name\": \"DeepSeek V4 Flash (AYAI)\" }\n" +
            "      }\n" +
            "    }\n" +
            "  }\n" +
            "}\n";

    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView webView;
    private TextView logView;
    private ScrollView logScroll;
    private LinearLayout logPanel;
    private TextView termView;
    private ScrollView termScroll;
    private LinearLayout termPanel;
    private EditText termInput;
    private TextView statusView;
    private TextView pilotChatBtn, pilotOrbView; // 3.50 header toggle
    private ScrollView accessScroll;
    private TextView accessView;
    private EditText virtMacInput, jarvisKeyInput;
    private TextView macCurrentView, macStatusView, shizukuStatusView, mtStatusView;
    private TextView authorityStatusView;
    private EditText mtTokenInput;
    private ScrollView promptScroll;
    private EditText promptInput;
    private TextView promptStatusView;
    // v3.9: Claude Code (FCC) second agent + mode selector.
    private String agentMode = "opencode"; // opencode | claude | both
    private Button opencodeTabBtn, claudeTabBtn;
    private final java.util.List<Button> agentModePills = new ArrayList<>();
    private TextView agentModeStatusView;
    private LinearLayout claudePanel;
    private WebView claudeWebView;
    private TextView claudeStatusView;
    // v3.10: WebView wait/retry (never navigate to a local server
    // before it answers; loading overlay instead of error page).
    private TextView claudeLoadingView;
    private TextView opencodeLoadingView;
    private volatile int claudeLoadGen = 0;
    private volatile int opencodeLoadGen = 0;
    private volatile String claudePendingUrl = null;
    private volatile String opencodePendingUrl = null;
    private volatile int claudePendingPort = CLAUDE_CHAT_PORT;
    private volatile String claudePendingHealth = "/";
    private volatile String claudePendingKey = "Claude دەست پێ دەکات… چاوەڕێ بکە.";
    private volatile boolean claudeLoadingWanted = true;
    private volatile boolean opencodeLoadingWanted = false;
    private volatile int claudeErrorRetries = 0;
    private volatile int opencodeErrorRetries = 0;
    private EditText claudePromptInput;
    private TextView claudePromptStatusView;
    private View currentView;
    private Process fccProcess;
    private Process claudeTermProcess;
    private Process claudeChatProcess; // v3.15 chat UI server
    private volatile boolean claudeStarting = false;
    // v3.14: bundle download progress (shell language + %)
    private volatile String claudeDlKey = null;
    private volatile String claudeDlExtra = "";
    // v3.11: FCC supervisor (auto-restart with backoff) + ready flag.
    private volatile int fccGen = 0;
    private volatile boolean fccSupervisorRunning = false;
    private volatile boolean fccReady = false;
    private static final int FCC_PORT = 8082;
    private static final int CLAUDE_TERM_PORT = 4099;
    private static final int CLAUDE_CHAT_PORT = 4100; // v3.15 RTL chat UI
    private final java.util.List<Button> tabButtons = new ArrayList<>();
    private LinearLayout jarvisKeysList;
    private final Object jarvisLock = new Object();
    private PhoneBridge bridge;
    private String bridgeToken;
    private IShizukuShell shizukuShell;
    private final Object shizukuLock = new Object();
    private volatile boolean shizukuPermRequested = false;
    private volatile int rootState = 0; // 0 unknown, 1 root ok, 2 no/denied
    private volatile String rootSuPath = null;
    private String cachedAutoAcceptJs = null;
    private String appLang = "ku";
    private View rootView;
    private TextView headerLangBtn;
    private ImageView headerGlobeIcon;
    private final java.util.List<Button> langPills = new ArrayList<>();
    private String lastStatus = null;
    private final StringBuilder pendingLog = new StringBuilder();
    private boolean logFlushQueued = false;

    private File filesDir, rootfsDir, workspaceDir, hostDir, tmpDir;
    private Process opencodeProcess;
    // 3.42-fix (ServeError loop): single-instance guard + restart state.
    // The old supervisor used a 700ms health probe, declared a healthy
    // but slow OpenCode dead, dropped the process reference WITHOUT
    // killing it, then spawned a second serve on port 4096, which died
    // with ServeError. These fields make that impossible.
    private final Object opencodeLock = new Object();
    private volatile boolean opencodeStarting = false;
    private volatile long opencodeStartedAtMs = 0;
    private volatile long opencodeLastRestartMs = 0;
    private volatile int opencodeRestartStreak = 0;
    private Process jarvisProcess;
    private Process termProcess;
    private OutputStream termStdin;
    private volatile boolean setupDone = false;
    private volatile boolean destroyed = false;
    // 3.35 never-stop: alert poller + backend supervisor guards
    private volatile boolean alertPollerStarted = false;
    private volatile boolean backendSupervisorStarted = false;
    private volatile String lastAlertId = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        installCrashCapture();
        // v3.22 keyboard rule: soft keyboard opens ONLY when the user
        // himself taps an input. Never force focus or show the keyboard here.
        getWindow().setSoftInputMode(
                android.view.WindowManager.LayoutParams
                        .SOFT_INPUT_STATE_ALWAYS_HIDDEN
                | android.view.WindowManager.LayoutParams
                        .SOFT_INPUT_ADJUST_RESIZE);
        filesDir = getFilesDir();
        rootfsDir = new File(filesDir, "rootfs");
        workspaceDir = new File(filesDir, "workspace");
        hostDir = new File(filesDir, "host");
        tmpDir = new File(filesDir, "tmp");
        appLang = getSharedPreferences("cyber", MODE_PRIVATE).getString("appLang", "ku");
        if (appLang == null) appLang = "ku";
        agentMode = getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("agentMode", "opencode");
        if (!"claude".equals(agentMode) && !"both".equals(agentMode))
            agentMode = "opencode";
        buildUi();
        Shizuku.addBinderReceivedListenerSticky(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder received");
            ensureShizukuReady();
            refreshAccess();
        });
        Shizuku.addBinderDeadListener(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder dead");
            refreshAccess();
        });
        Shizuku.addRequestPermissionResultListener((requestCode, grantResult) -> {
            accessLog("\u0626\u06d5\u0646\u062c\u0627\u0645\u06cc \u0645\u06c6\u06b5\u06d5\u062a\u06cc Shizuku: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\u062f\u0631\u0627" : "\u0695\u06d5\u062a \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5"));
            log("Shizuku permission: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\u062f\u0631\u0627" : "\u0695\u06d5\u062a \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5"));
            if (grantResult == PackageManager.PERMISSION_GRANTED) ensureShizukuReady();
            refreshAccess();
        });
        startKeepAlive();
        maybeBatteryPrompt();
        requestNotificationPermission();
        startAlertPoller();
        startBackendSupervisor();
        startBridge();
        new Thread(this::setupAndStart, "setup").start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // 3.38: resume never reloads/clears the Claude WebView;
        // the page reattaches to its persisted session itself
        try {
            if (claudeWebView != null) claudeWebView.onResume();
        } catch (Exception ignored) { }
        startKeepAlive();
        ensureShizukuReady();
        refreshAccess();
    }

    // 3.34: foreground service + wake lock from the moment the app
    // opens (not only when a stack starts), re-asserted on resume, so
    // background turns are not killed by Android/battery savers.
    private void startKeepAlive() {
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
                        if (jt.contains("\"status\": \"running\"")
                                || jt.contains("\"status\":\"running\""))
                            startKeepAlive("Claude \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a\u2026 \u0644\u06d5 \u0628\u0627\u06a9\u06af\u0631\u0627\u0648\u0646\u062f\u062f\u0627 \u0628\u06d5\u0631\u062f\u06d5\u0648\u0627\u0645\u06d5");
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
                    ? "OpenCode" : "Cyber Yousf \u2014 Claude";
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
                    if (modeIncludesOpenCode()) {
                        long ocAge = System.currentTimeMillis()
                                - opencodeStartedAtMs;
                        if (opencodeStarting || ocAge < 120000) {
                            // Boot grace: proot OpenCode can take well
                            // over 30s to answer /global/health. Never
                            // declare it dead (and never spawn a second
                            // serve on 4096) while it is still starting.
                        } else if (opencodeHealthy()) {
                            ocFails = 0;
                            if (ocAge > 300000) opencodeRestartStreak = 0;
                        } else if (opencodeProcess != null
                                && processExit(opencodeProcess) == null
                                && ocAge < 180000) {
                            // Process alive but health slow: wait, do
                            // not count as dead yet.
                        } else {
                            ocFails++;
                            long backoff = Math.min(120000L,
                                    15000L << Math.min(
                                            opencodeRestartStreak, 3));
                            if (ocFails >= 3
                                    && System.currentTimeMillis()
                                            - opencodeLastRestartMs
                                            >= backoff) {
                                ocFails = 0;
                                Integer exit =
                                        processExit(opencodeProcess);
                                log("supervisor: OpenCode truly dead ("
                                        + (exit == null
                                                ? "health timeouts x3, "
                                                        + "process alive"
                                                : "exit " + exit)
                                        + "), restarting once");
                                restartOpenCodeOnce();
                            }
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
            if (sp.getInt("batteryPrompt335", 0) >= 1) return;
            sp.edit().putInt("batteryPrompt335", 1).apply();
            new android.app.AlertDialog.Builder(this)
                .setTitle("\u067e\u0627\u062a\u0631\u06cc")
                .setMessage("\u0628\u06c6 \u0626\u06d5\u0648\u06d5\u06cc \u06a9\u06b5\u0627\u0648\u062f \u0644\u06d5 \u0628\u0627\u06a9\u06af\u0631\u0627\u0648\u0646\u062f\u062f\u0627 \u0646\u06d5\u0628\u0695\u06ce\u062a\u060c \u067e\u0627\u062a\u0631\u06cc\u06cc\u06d5\u06a9\u06d5 \u0628\u06a9\u06d5 \u0628\u06d5 \u0628\u06ce\u0633\u0646\u0648\u0648\u0631 (Unrestricted) \u0628\u06c6 \u0626\u06d5\u0645 \u0626\u06d5\u067e\u06d5.")
                .setPositiveButton("\u06a9\u0631\u062f\u0646\u06d5\u0648\u06d5\u06cc \u0631\u06ce\u06a9\u062e\u0633\u062a\u0646",
                    (d, w) -> openSettingsAction("battery"))
                .setNegativeButton("\u062f\u0648\u0627\u062a\u0631", null)
                .show();
        } catch (Exception ignored) { }
    }

    // Seamless Shizuku: once it is running+granted, pre-bind the shell in
    // the background so phone work needs no extra step. If running but not
    // granted, ask once automatically. Never opens apps by itself.
    private void ensureShizukuReady() {
        try {
            if (!Shizuku.pingBinder()) return;
            if (Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                new Thread(() -> {
                    try { bindShizukuShell(); } catch (Exception ignored) { }
                    refreshAccess();
                }, "shizuku-prebind").start();
            } else if (!shizukuPermRequested) {
                shizukuPermRequested = true;
                Shizuku.requestPermission(200);
            }
        } catch (Exception ignored) { }
    }

    // 3.26: lightweight crash capture. Any uncaught exception is
    // written to files/crash.log and shown at the top of the Log tab
    // on next launch, so the exact stack trace can be copied/sent.
    private void installCrashCapture() {
        final Thread.UncaughtExceptionHandler prev =
                Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            try {
                java.io.StringWriter sw = new java.io.StringWriter();
                e.printStackTrace(new java.io.PrintWriter(sw));
                java.io.File f = new java.io.File(getFilesDir(), "crash.log");
                java.io.FileWriter w = new java.io.FileWriter(f, false);
                w.write(new java.util.Date().toString() + "\n" + sw.toString());
                w.close();
            } catch (Throwable ignored) { }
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
            if (prev != null) prev.uncaughtException(t, e);
        });
    }

    private String readCrashLog() {
        try {
            java.io.File f = new java.io.File(getFilesDir(), "crash.log");
            if (!f.exists() || f.length() == 0) return null;
            byte[] buf = new byte[(int) Math.min(f.length(), 30000)];
            java.io.FileInputStream in = new java.io.FileInputStream(f);
            int n = in.read(buf); in.close();
            return n > 0 ? new String(buf, 0, n, "UTF-8") : null;
        } catch (Exception e) { return null; }
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private int shade(int color, float f) {
        return Color.rgb(Math.min(255, Math.round(Color.red(color) * f)),
                Math.min(255, Math.round(Color.green(color) * f)),
                Math.min(255, Math.round(Color.blue(color) * f)));
    }

    private GradientDrawable roundedBg(int fill, int stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{shade(fill, 1.38f), shade(fill, 1.14f), fill,
                        shade(fill, 0.70f)});
        g.setCornerRadius(dp(radiusDp));
        g.setStroke(Math.max(1, dp(1)), stroke != 0 ? stroke : shade(fill, 1.7f));
        return g;
    }

    private int iconRes(String name) {
        return getResources().getIdentifier(name, "drawable", getPackageName());
    }
    private void btnIcon(Button b, String name, int sizeDp, int tint) {
        try {
            Drawable d = getResources().getDrawable(iconRes(name), getTheme()).mutate();
            d.setBounds(0, 0, dp(sizeDp), dp(sizeDp));
            b.setCompoundDrawablesRelative(d, null, null, null);
            b.setCompoundDrawablePadding(dp(5));
            if (Build.VERSION.SDK_INT >= 23)
                b.setCompoundDrawableTintList(ColorStateList.valueOf(tint));
        } catch (Exception ignored) { }
    }
    private void btnIconTop(Button b, String name, int sizeDp, int tint) {
        try {
            Drawable d = getResources().getDrawable(iconRes(name), getTheme()).mutate();
            d.setBounds(0, 0, dp(sizeDp), dp(sizeDp));
            b.setCompoundDrawables(null, d, null, null);
            b.setCompoundDrawablePadding(dp(1));
            if (Build.VERSION.SDK_INT >= 23)
                b.setCompoundDrawableTintList(ColorStateList.valueOf(tint));
        } catch (Exception ignored) { }
    }

    // Copy one prompt section (Claude or OpenCode) to the clipboard.
    private void copyPrompt(EditText input, TextView status) {
        String text = input == null ? "" : input.getText().toString();
        if (text.trim().isEmpty()) {
            if (status != null) status.setText(
                    "\u067e\u0631\u06c6\u0645\u067e\u062a\u06d5\u06a9\u06d5 \u0628\u06d5\u062a\u0627\u06b5\u06d5 \u2014 \u0647\u06cc\u0686 \u0646\u06cc\u06cc\u06d5 \u0628\u06c6 \u06a9\u06c6\u067e\u06cc\u06a9\u0631\u062f\u0646.");
            return;
        }
        try {
            ClipboardManager cm = (ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            cm.setPrimaryClip(ClipData.newPlainText("Cyber Yousf prompt", text));
            if (status != null) status.setText(
                    "\u06a9\u06c6\u067e\u06cc \u06a9\u0631\u0627 \u2713");
        } catch (Exception e) {
            if (status != null) status.setText("\u06a9\u06c6\u067e\u06cc \u0646\u06d5\u06a9\u0631\u0627: " + e.getMessage());
        }
    }

    // Import a prompt from the clipboard into one section.
    private void pastePrompt(EditText input, TextView status) {
        try {
            ClipboardManager cm = (ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            CharSequence cs = cm.hasPrimaryClip()
                    && cm.getPrimaryClip().getItemCount() > 0
                    ? cm.getPrimaryClip().getItemAt(0).coerceToText(this)
                    : null;
            if (cs == null || cs.toString().trim().isEmpty()) {
                if (status != null) status.setText(
                        "کلیپبۆرد بەتاڵە — هیچ نییە بۆ هێنان.");
                return;
            }
            input.setText(cs.toString());
            input.setSelection(input.getText().length());
            if (status != null) status.setText(
                    "لە کلیپبۆرد هێنرا ✓ ئێستا پاشەکەوت بکە.");
        } catch (Exception e) {
            if (status != null) status.setText("هێنان نەکرا: " + e.getMessage());
        }
    }

    // Long prompt field scrolls internally; at its edges the page
    // ScrollView takes over again (no trapped page scroll, v3.23).
    private void enableFieldScroll(final EditText et) {
        // 3.26 ROOT-CAUSE FIX: setVerticalScrollBarEnabled(true) on a
        // programmatically created EditText (no scrollbar drawable in
        // this theme) left View.mScrollBar null, so the first draw of
        // the Prompt tab crashed in View.onDrawScrollBars with
        // "ScrollBarDrawable.mutate() on a null object reference"
        // (reproduced on emulator, 3.25 logcat). Never enable it.
        et.setVerticalScrollBarEnabled(false);
        et.setHorizontalScrollBarEnabled(false);
        final float[] lastY = new float[1];
        et.setOnTouchListener((v, ev) -> {
            if (ev.getAction() == MotionEvent.ACTION_DOWN) {
                lastY[0] = ev.getY();
                if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(true);
            } else if (ev.getAction() == MotionEvent.ACTION_MOVE) {
                float dy = ev.getY() - lastY[0];
                lastY[0] = ev.getY();
                boolean can = dy < 0 ? et.canScrollVertically(1)
                        : et.canScrollVertically(-1);
                if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(can);
            } else if (ev.getAction() == MotionEvent.ACTION_UP
                    || ev.getAction() == MotionEvent.ACTION_CANCEL) {
                if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(false);
            }
            return false;
        });
    }

    private ImageView iconView(String name, int sizeDp, int tint, boolean chip) {
        ImageView iv = new ImageView(this);
        iv.setImageResource(iconRes(name));
        iv.setColorFilter(tint);
        iv.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        if (chip) {
            iv.setBackground(roundedBg(C_SECONDARY, C_BORDER, 12));
            iv.setPadding(dp(7), dp(7), dp(7), dp(7));
            iv.setElevation(dp(3));
        }
        iv.setLayoutParams(new LinearLayout.LayoutParams(dp(sizeDp), dp(sizeDp)));
        return iv;
    }

    // Compact tab button (v3.23): SVG icon on top, short label below,
    // weighted width so no label overlaps or hides; header stays small.
    private Button barButton(String label, String icon, float weight,
                             View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(9.5f);
        b.setAllCaps(false);
        b.setSingleLine(true);
        b.setEllipsize(null);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinHeight(0);
        b.setMinimumHeight(0);
        b.setPadding(dp(1), dp(2), dp(1), dp(2));
        if (Build.VERSION.SDK_INT >= 26) {
            b.setAutoSizeTextTypeUniformWithConfiguration(
                    8, 10, 1, TypedValue.COMPLEX_UNIT_SP);
        }
        b.setTextColor(C_TEXT);
        b.setBackground(buttonBg(C_SECONDARY, C_BORDER, 12));
        b.setStateListAnimator(null);
        b.setOnClickListener(l);
        b.setElevation(dp(3));
        btnIconTop(b, icon, 15, C_ACCENT);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, dp(38), weight);
        lp.setMargins(dp(2), 0, dp(2), 0);
        b.setLayoutParams(lp);
        tabButtons.add(b);
        return b;
    }

    private void highlightTab(Button selected) {
        for (int i = 0; i < tabButtons.size(); i++) {
            Button b = tabButtons.get(i);
            if (b == selected) {
                b.setBackground(roundedBg(C_GREEN, 0, 12));
                b.setTextColor(C_ON_GREEN);
                if (Build.VERSION.SDK_INT >= 23)
                    b.setCompoundDrawableTintList(ColorStateList.valueOf(C_ON_GREEN));
            } else {
                b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 12));
                b.setTextColor(C_TEXT);
                if (Build.VERSION.SDK_INT >= 23)
                    b.setCompoundDrawableTintList(ColorStateList.valueOf(C_ACCENT));
            }
        }
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        rootView = root;
        root.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.rgb(36, 31, 27), C_BG, Color.rgb(18, 15, 13)}));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(10), dp(1), dp(10), dp(0));
        TextView appTitle = new TextView(this);
        appTitle.setText("Cyber Yousf");
        appTitle.setTextColor(C_TEXT);
        appTitle.setTextSize(13);
        appTitle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        appTitle.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(appTitle);
        // Small compact language pill (fixed 68x26dp): animated globe
        // vector icon + short label. No emoji, no default Button min-size.
        LinearLayout langPill = new LinearLayout(this);
        langPill.setOrientation(LinearLayout.HORIZONTAL);
        langPill.setGravity(Gravity.CENTER);
        langPill.setBackground(roundedBg(C_SECONDARY, C_BORDER, 13));
        langPill.setPadding(dp(6), dp(2), dp(6), dp(2));
        langPill.setElevation(dp(3));
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(dp(72), dp(24));
        pillLp.setMargins(dp(6), 0, dp(2), 0);
        langPill.setLayoutParams(pillLp);
        headerGlobeIcon = iconView("ic_globe", 16, C_ACCENT, false);
        headerGlobeIcon.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        langPill.addView(headerGlobeIcon);
        headerLangBtn = new TextView(this);
        headerLangBtn.setTextSize(10);
        headerLangBtn.setTextColor(C_TEXT);
        headerLangBtn.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        headerLangBtn.setSingleLine(true);
        headerLangBtn.setPadding(dp(3), 0, 0, 0);
        langPill.addView(headerLangBtn);
        langPill.setOnClickListener(v -> setAppLang(
                "ku".equals(appLang) ? "ar" : "ar".equals(appLang) ? "en" : "ku"));
        header.addView(langPill);
        // 3.50 Ultron Pilot toggle + red orb indicator in the shared
        // chat header (visible over OpenCode and Claude alike).
        // Indicator only - no separate Ultron screen/tab/panel.
        LinearLayout pilotPill = new LinearLayout(this);
        pilotPill.setOrientation(LinearLayout.HORIZONTAL);
        pilotPill.setGravity(Gravity.CENTER);
        pilotPill.setBackground(roundedBg(C_SECONDARY, C_BORDER, 13));
        pilotPill.setPadding(dp(7), dp(2), dp(7), dp(2));
        pilotPill.setElevation(dp(3));
        LinearLayout.LayoutParams pilotLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(24));
        pilotLp.setMargins(dp(6), 0, dp(2), 0);
        pilotPill.setLayoutParams(pilotLp);
        pilotOrbView = new TextView(this);
        pilotOrbView.setText("\u25cf");
        pilotOrbView.setTextSize(11);
        pilotOrbView.setTextColor(Color.rgb(120, 110, 105));
        pilotPill.addView(pilotOrbView);
        pilotChatBtn = new TextView(this);
        pilotChatBtn.setText(" Pilot");
        pilotChatBtn.setTextSize(10);
        pilotChatBtn.setTextColor(C_TEXT);
        pilotChatBtn.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        pilotChatBtn.setSingleLine(true);
        pilotPill.addView(pilotChatBtn);
        pilotPill.setOnClickListener(v -> togglePilotChat());
        header.addView(pilotPill);
        PhoneAccessibilityService.pilotMode = getSharedPreferences(
                "cyber", MODE_PRIVATE).getBoolean("pilotChatMode", false);
        refreshPilotChatToggle();
        // orb state poll (idle/listening/thinking/tool/done colours)
        final android.os.Handler pilotPoll = new android.os.Handler(
                android.os.Looper.getMainLooper());
        pilotPoll.postDelayed(new Runnable() {
            @Override public void run() {
                refreshPilotOrb();
                pilotPoll.postDelayed(this, 900);
            }
        }, 900);

        // Subtle globe swing + pulse (hardware layer, tiny view, no lag).
        ObjectAnimator swing = ObjectAnimator.ofFloat(headerGlobeIcon, "rotation", -14f, 14f);
        swing.setDuration(2600);
        swing.setRepeatMode(ValueAnimator.REVERSE);
        swing.setRepeatCount(ValueAnimator.INFINITE);
        swing.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
        swing.start();
        ObjectAnimator pulseX = ObjectAnimator.ofFloat(headerGlobeIcon, "scaleX", 1f, 1.14f);
        ObjectAnimator pulseY = ObjectAnimator.ofFloat(headerGlobeIcon, "scaleY", 1f, 1.14f);
        for (ObjectAnimator a : new ObjectAnimator[]{pulseX, pulseY}) {
            a.setDuration(1300);
            a.setRepeatMode(ValueAnimator.REVERSE);
            a.setRepeatCount(ValueAnimator.INFINITE);
            a.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
            a.start();
        }
        TextView liveDot = new TextView(this);
        liveDot.setText("\u25cf");
        liveDot.setTextColor(Color.rgb(163, 197, 133));
        liveDot.setTextSize(8);
        liveDot.setPadding(dp(4), 0, 0, 0);
        header.addView(liveDot);
        ObjectAnimator dotPulse = ObjectAnimator.ofFloat(liveDot, "alpha", 1f, 0.35f);
        dotPulse.setDuration(1100);
        dotPulse.setRepeatMode(ValueAnimator.REVERSE);
        dotPulse.setRepeatCount(ValueAnimator.INFINITE);
        dotPulse.start();
        root.addView(header);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackground(roundedBg(C_CARD, C_BORDER, 20));
        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        barLp.setMargins(dp(8), dp(2), dp(8), dp(0));
        bar.setLayoutParams(barLp);
        bar.setPadding(dp(2), dp(2), dp(2), dp(2)); bar.setElevation(dp(3));
        opencodeTabBtn = barButton("OpenCode", "ic_code", 1.25f, v -> {
            show(webView);
            if (webView.getUrl() == null && opencodePendingUrl == null)
                loadOpenCodeWhenReady();
        });
        bar.addView(opencodeTabBtn);
        claudeTabBtn = barButton("Claude", "ic_claude", 1.0f, v -> {
            show(claudePanel);
            if (claudeWebView != null && claudeWebView.getUrl() == null
                    && claudePendingUrl == null)
                loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/?lang=" + appLang,
                        CLAUDE_CHAT_PORT, "/health", "Claude دەست پێ دەکات… چاوەڕێ بکە.");
        });
        bar.addView(claudeTabBtn);
        bar.addView(barButton("\u0644\u06c6\u06af", "ic_log", 0.8f, v -> show(logPanel)));
        bar.addView(barButton("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646", "ic_key", 1.35f, v -> { show(accessScroll); refreshAccess(); }));
        bar.addView(barButton("پرۆمپت", "ic_chat", 1.0f, v -> {
            // 3.24: Prompt must never crash the app
            try { show(promptScroll); }
            catch (Throwable t) {
                try { show(promptScroll); } catch (Throwable ignored) { }
            }
        }));
        bar.addView(barButton("\u0695\u06cc\u0633\u062a\u0627\u0631\u062a", "ic_restart", 1.05f, v -> restart()));
        root.addView(bar);

        statusView = new TextView(this);
        statusView.setText("\u0644\u06cc\u0646\u0648\u06a9\u0633 \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a…");
        statusView.setTextColor(C_ACCENT);
        statusView.setTextSize(8.5f);
        statusView.setGravity(Gravity.CENTER);
        statusView.setPadding(dp(10), dp(0), dp(10), dp(1));
        try {
            Drawable sd = getResources().getDrawable(iconRes("ic_pulse"), getTheme()).mutate();
            sd.setBounds(0, 0, dp(13), dp(13));
            statusView.setCompoundDrawablesRelative(sd, null, null, null);
            statusView.setCompoundDrawablePadding(dp(4));
            if (Build.VERSION.SDK_INT >= 23)
                statusView.setCompoundDrawableTintList(ColorStateList.valueOf(C_ACCENT));
        } catch (Exception ignored) { }
        root.addView(statusView);

        FrameLayout frame = new FrameLayout(this);
        frame.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setBuiltInZoomControls(true);
        ws.setDisplayZoomControls(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest request,
                                        WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request != null && request.isForMainFrame())
                    onLocalWebError(false, view,
                            request.getUrl() == null ? null
                                    : request.getUrl().toString(),
                            error == null ? WebViewClient.ERROR_UNKNOWN
                                    : error.getErrorCode());
            }
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (url != null && url.startsWith("http://127.0.0.1:" + PORT)) {
                    opencodeErrorRetries = 0;
                    opencodePendingUrl = null;
                    opencodeLoadingWanted = false;
                    if (opencodeLoadingView != null)
                        opencodeLoadingView.setVisibility(View.GONE);
                }
                // v1.5: force Auto-accept permissions ON on EVERY page load.
                // OpenCode stores settings.v3 permissions.autoApprove and a
                // permission store autoAccept{dir:boolean}; config
                // permission:"allow" only seeds when undefined, so a stored
                // OFF stayed OFF (v1.3 one-time migration did not fix it).
                // assets/autoaccept.js flips stored values to true, patches
                // localStorage.setItem, sweeps every 3s, reloads once if it
                // flipped a value. Owner wants it always ON, no toggling.
                if (url == null || !url.startsWith("http://127.0.0.1:" + PORT)) return;
                try {
                    if (cachedAutoAcceptJs == null) {
                        try (java.io.InputStream in = getAssets().open("autoaccept.js");
                             java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream()) {
                            byte[] chunk = new byte[8192];
                            int n;
                            while ((n = in.read(chunk)) > 0) buf.write(chunk, 0, n);
                            cachedAutoAcceptJs = new String(buf.toByteArray(), StandardCharsets.UTF_8);
                        }
                    }
                    final String js = cachedAutoAcceptJs;
                    view.evaluateJavascript(js, null);
                    for (int delay : new int[]{1500, 4000}) {
                        view.postDelayed(() -> {
                            try { view.evaluateJavascript(js, null); } catch (Exception ignored) {}
                        }, delay);
                    }
                } catch (Exception e) {
                    log("Auto-accept injection failed: " + e);
                }
            }
        });
        webView.setWebChromeClient(new WebChromeClient());
        webView.setVisibility(View.GONE);
        frame.addView(webView);
        opencodeLoadingView = makeLoadingView("OpenCode دەست پێ دەکات… چاوەڕێ بکە.");
        opencodeLoadingView.setVisibility(View.GONE);
        frame.addView(opencodeLoadingView);

        // ---- Claude Code panel (v3.9): ttyd terminal + FCC Admin ----
        claudePanel = new LinearLayout(this);
        claudePanel.setOrientation(LinearLayout.VERTICAL);
        claudePanel.setBackgroundColor(C_BG);
        // v3.15: no big Claude Code / FCC Admin buttons; the Claude
        // tab opens the chat UI directly (full height). FCC Admin
        // and the ttyd terminal live in Access > Agent.
        claudeStatusView = new TextView(this);
        claudeStatusView.setTag("Claude Code لە ڕێگەی FCC کاردەکات. Jarvis بەخۆکار ڕێکدەخرێت لە کلیله‌کانی خۆت؛ پێویست بە FCC Admin نییە.");
        claudeStatusView.setText(tr((String) claudeStatusView.getTag()));
        claudeStatusView.setTextColor(C_MUTED);
        claudeStatusView.setTextSize(11);
        claudeStatusView.setSingleLine(true);
        claudeStatusView.setPadding(dp(14), dp(1), dp(14), dp(1));
        claudeStatusView.setVisibility(View.GONE); // v3.15 full-screen chat
        claudePanel.addView(claudeStatusView);
        claudeWebView = new WebView(this);
        WebSettings cws = claudeWebView.getSettings();
        cws.setJavaScriptEnabled(true);
        cws.setDomStorageEnabled(true);
        cws.setDatabaseEnabled(true);
        cws.setLoadWithOverviewMode(true);
        cws.setUseWideViewPort(true);
        cws.setBuiltInZoomControls(true);
        cws.setDisplayZoomControls(false);
        cws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        claudeWebView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        claudeWebView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest request,
                                        WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request != null && request.isForMainFrame())
                    onLocalWebError(true, view,
                            request.getUrl() == null ? null
                                    : request.getUrl().toString(),
                            error == null ? WebViewClient.ERROR_UNKNOWN
                                    : error.getErrorCode());
            }
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (url != null && (url.startsWith(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT)
                        || url.startsWith("http://127.0.0.1:" + CLAUDE_CHAT_PORT)
                        || url.startsWith("http://127.0.0.1:" + FCC_PORT))) {
                    claudeErrorRetries = 0;
                    claudePendingUrl = null;
                    claudeLoadingWanted = false;
                    if (claudeLoadingView != null)
                        claudeLoadingView.setVisibility(View.GONE);
                }
            }
            @Override
            public boolean onRenderProcessGone(WebView view,
                    android.webkit.RenderProcessGoneDetail detail) {
                // 3.38: renderer death (tab switch / memory) must
                // not erase the session: reload the chat page,
                // which rehydrates transcript+draft+live work
                // from disk and reattaches to the running job
                log("Claude WebView renderer gone - reloading "
                        + "persisted session (3.38)");
                claudePendingUrl = null;
                loadClaudeWhenReady("http://127.0.0.1:"
                        + CLAUDE_CHAT_PORT + "/?lang=" + appLang,
                        CLAUDE_CHAT_PORT, "/health",
                        "Claude \u062f\u06d5\u0633\u062a \u067e\u06ce "
                        + "\u062f\u06d5\u06a9\u0627\u062a\u2026");
                return true;
            }
        });
        // v3.33: copy-answer button bridge. The chat page copies
        // ONLY the exact answer text through here (ClipboardManager
        // is reliable on the phone; the WebView clipboard API on
        // http://127.0.0.1 is not guaranteed).
        claudeWebView.addJavascriptInterface(new Object() {
            @JavascriptInterface
            public void copy(String text) {
                if (text == null) return;
                ui.post(() -> {
                    ClipboardManager cm = (ClipboardManager)
                            getSystemService(CLIPBOARD_SERVICE);
                    if (cm != null) cm.setPrimaryClip(
                            android.content.ClipData.newPlainText(
                                    "Cyber Yousf answer", text));
                });
            }
        }, "CyberCopy");
        claudeWebView.setWebChromeClient(new WebChromeClient());
        FrameLayout claudeFrame = new FrameLayout(this);
        claudeFrame.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        claudeWebView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        claudeFrame.addView(claudeWebView);
        claudeLoadingView = makeLoadingView("Claude دەست پێ دەکات… چاوەڕێ بکە.");
        claudeFrame.addView(claudeLoadingView);
        claudePanel.addView(claudeFrame);
        claudePanel.setVisibility(View.GONE);
        frame.addView(claudePanel);

        logView = monoText();
        logView.setTextIsSelectable(true);
        String crashLog = readCrashLog();
        if (crashLog != null)
            logView.setText("=== LAST CRASH (copy/send this) ===\n"
                    + crashLog + "\n=== end crash ===\n");
        logScroll = new ScrollView(this);
        logScroll.addView(logView);
        logPanel = new LinearLayout(this);
        logPanel.setOrientation(LinearLayout.VERTICAL);
        Button copyLog = makeButton("\u0644\u06c6\u06af\u06d5\u06a9\u0627\u0646 \u0644\u06d5\u0628\u06d5\u0631 \u0628\u06af\u0631\u06d5\u0648\u06d5", true, v -> {
            android.content.ClipboardManager cm = (android.content.ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            if (cm != null) {
                cm.setPrimaryClip(android.content.ClipData.newPlainText(
                        "Cyber Yousf log", logView.getText()));
                statusView.setText("\u0644\u06c6\u06af\u06d5\u06a9\u0627\u0646 \u0644\u06d5\u0628\u06d5\u0631 \u06af\u06cc\u0631\u0627\u0646\u06d5\u0648\u06d5 \u2713");
            }
        });
        btnIcon(copyLog, "ic_copy", 18, C_ON_GREEN);
        LinearLayout.LayoutParams copyLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        copyLp.setMargins(dp(14), dp(10), dp(14), dp(10));
        copyLog.setLayoutParams(copyLp);
        logPanel.addView(copyLog);
        logScroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        logPanel.addView(logScroll);
        frame.addView(logPanel);

        termPanel = new LinearLayout(this);
        termPanel.setOrientation(LinearLayout.VERTICAL);
        termPanel.setVisibility(View.GONE);
        termView = monoText();
        termView.setText("Alpine Linux (root\u0640\u06cc \u06af\u0631\u06cc\u0645\u0627\u0646\u06d5\u06cc\u06cc \u0628\u06d5 proot). \u0634\u0648\u06ce\u0646\u06cc \u06a9\u0627\u0631: /root/work\n" +
                "\u0641\u06d5\u0631\u0645\u0627\u0646\u06ce\u06a9 \u0644\u06d5 \u062e\u0648\u0627\u0631\u06d5\u0648\u06d5 \u0628\u0646\u0648\u0648\u0633\u06d5\u060c \u0646\u0645\u0648\u0648\u0646\u06d5: uname -a ; id ; opencode --version\n" +
                "\u0634\u06ce\u06b5\u06cc \u0645\u06c6\u0628\u0627\u06cc\u0644\u06d5\u06a9\u06d5 (\u0644\u06d5 \u062f\u06d5\u0631\u06d5\u0648\u06d5\u06cc \u0644\u06cc\u0646\u0648\u06a9\u0633): \u0628\u06d5 shizuku: \u062f\u06d5\u0633\u062a \u067e\u06ce \u0628\u06a9\u06d5\u060c \u0646\u0645\u0648\u0648\u0646\u06d5: shizuku: id\n" +
                "MAC \u0644\u06d5\u0646\u0627\u0648 \u0626\u06d5\u067e\u06d5\u06a9\u06d5: netid show | netid set-mac 02:11:22:33:44:55 | netid random-mac\n\n");
        termScroll = new ScrollView(this);
        termScroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        termScroll.addView(termView);
        termPanel.addView(termScroll);
        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        termInput = new EditText(this);
        termInput.setHint("\u0641\u06d5\u0631\u0645\u0627\u0646\u2026");
        termInput.setTextColor(Color.WHITE);
        termInput.setHintTextColor(Color.GRAY);
        termInput.setSingleLine(true);
        termInput.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        termInput.setOnEditorActionListener((v, actionId, event) -> { sendTermCommand(); return true; });
        inputRow.addView(termInput);
        Button run = new Button(this);
        run.setText("\u0628\u0695\u06c6");
        run.setOnClickListener(v -> sendTermCommand());
        inputRow.addView(run);
        termPanel.addView(inputRow);
        // Terminal tab/UI removed in v2.6 (panel not added)



        // ---- Custom system prompt tab (v3.8) ----
        promptScroll = new ScrollView(this);
        promptScroll.setBackgroundColor(C_BG);
        promptScroll.setFillViewport(true);
        promptScroll.setSmoothScrollingEnabled(true);
        LinearLayout promptCol = new LinearLayout(this);
        promptCol.setOrientation(LinearLayout.VERTICAL);
        promptCol.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        promptCol.setPadding(dp(14), dp(14), dp(14), dp(24));
        LinearLayout promptCard = accessCard(promptCol, "ic_code", "پرۆمپتی OpenCode");
        cardSubtitle(promptCard, "پرۆمپتەکەت لێرە بنووسە؛ پاشەکەوت دەکرێت و لە هەموو دانیشتنێکی OpenCode بار دەبێت.");
        promptInput = new EditText(this);
        promptInput.setHint("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان ڕاستەوخۆ بکە…");
        promptInput.setText(getSharedPreferences("cyber", MODE_PRIVATE).getString("customPrompt", ""));
        promptInput.setTextColor(C_TEXT);
        promptInput.setHintTextColor(C_MUTED);
        promptInput.setTextSize(15);
        promptInput.setGravity(Gravity.TOP);
        promptInput.setSingleLine(false);
        promptInput.setMinLines(8);
        promptInput.setMaxHeight(dp(340));
        promptInput.setPadding(dp(14), dp(12), dp(14), dp(12));
        promptInput.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        LinearLayout.LayoutParams promptLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(300));
        promptLp.topMargin = dp(14);
        promptInput.setLayoutParams(promptLp);
        enableFieldScroll(promptInput);
        promptCard.addView(promptInput);
        LinearLayout promptRow = new LinearLayout(this);
        promptRow.setOrientation(LinearLayout.HORIZONTAL);
        promptRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams promptRowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        promptRowLp.topMargin = dp(12);
        promptRow.setLayoutParams(promptRowLp);
        Button promptSave = makeButton("پاشەکەوت بکە", true, v -> saveCustomPrompt(false));
        LinearLayout.LayoutParams psLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.2f);
        psLp.setMargins(dp(4), 0, dp(4), 0); promptSave.setLayoutParams(psLp);
        btnIcon(promptSave, "ic_check", 17, C_ON_GREEN); promptRow.addView(promptSave);
        Button promptClear = makeButton("پاک بکەرەوە", false, v -> { promptInput.setText(""); saveCustomPrompt(false); });
        LinearLayout.LayoutParams pcLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        pcLp.setMargins(dp(4), 0, dp(4), 0); promptClear.setLayoutParams(pcLp);
        btnIcon(promptClear, "ic_restart", 17, C_ACCENT); promptRow.addView(promptClear);
        Button promptCopy = makeButton("\u06a9\u06c6\u067e\u06cc", false,
                v -> copyPrompt(promptInput, promptStatusView));
        LinearLayout.LayoutParams pcpLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f);
        pcpLp.setMargins(dp(4), 0, dp(4), 0); promptCopy.setLayoutParams(pcpLp);
        btnIcon(promptCopy, "ic_copy", 17, C_ACCENT); promptRow.addView(promptCopy);
        Button promptPaste = makeButton("بهێنە", false,
                v -> pastePrompt(promptInput, promptStatusView));
        LinearLayout.LayoutParams ppLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f);
        ppLp.setMargins(dp(4), 0, dp(4), 0); promptPaste.setLayoutParams(ppLp);
        btnIcon(promptPaste, "ic_download", 17, C_ACCENT); promptRow.addView(promptPaste);
        promptCard.addView(promptRow);
        Button promptRestart = styledButton(promptCard, "پاشەکەوت بکە و OpenCode ڕیستارت بکە", false, v -> saveCustomPrompt(true));
        btnIcon(promptRestart, "ic_restart", 18, C_ACCENT);
        promptStatusView = new TextView(this);
        promptStatusView.setTag("پرۆمپتەکە لە هەموو دانیشتنێکی نوێدا بار دەبێت.");
        promptStatusView.setText(tr((String) promptStatusView.getTag()));
        promptStatusView.setTextColor(C_MUTED);
        promptStatusView.setTextSize(12.5f);
        promptStatusView.setPadding(0, dp(12), 0, 0);
        promptCard.addView(promptStatusView);
        // ---- Claude Code system prompt (v3.9, separate from OpenCode) ----
        LinearLayout claudePromptCard = accessCard(promptCol, "ic_claude", "پرۆمپتی Claude");
        cardSubtitle(claudePromptCard, "پرۆمپتی تایبەتی Claude Code لێرە بنووسە؛ جیاوازە لە پرۆمپتی OpenCode و لە هەموو دانیشتنێکی Claude بار دەبێت.");
        claudePromptInput = new EditText(this);
        claudePromptInput.setHint("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکە بکە…");
        claudePromptInput.setText(getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("claudeCustomPrompt", ""));
        claudePromptInput.setTextColor(C_TEXT);
        claudePromptInput.setHintTextColor(C_MUTED);
        claudePromptInput.setTextSize(15);
        claudePromptInput.setGravity(Gravity.TOP);
        claudePromptInput.setSingleLine(false);
        claudePromptInput.setMinLines(8);
        claudePromptInput.setMaxHeight(dp(340));
        claudePromptInput.setPadding(dp(14), dp(12), dp(14), dp(12));
        claudePromptInput.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        LinearLayout.LayoutParams cpLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(300));
        cpLp.topMargin = dp(14);
        claudePromptInput.setLayoutParams(cpLp);
        enableFieldScroll(claudePromptInput);
        claudePromptCard.addView(claudePromptInput);
        LinearLayout claudePromptRow = new LinearLayout(this);
        claudePromptRow.setOrientation(LinearLayout.HORIZONTAL);
        claudePromptRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams cprLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cprLp.topMargin = dp(12);
        claudePromptRow.setLayoutParams(cprLp);
        Button claudePromptSave = makeButton("پاشەکەوت بکە", true,
                v -> saveClaudePrompt(false));
        LinearLayout.LayoutParams cpsLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.2f);
        cpsLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptSave.setLayoutParams(cpsLp);
        btnIcon(claudePromptSave, "ic_check", 17, C_ON_GREEN);
        claudePromptRow.addView(claudePromptSave);
        Button claudePromptClear = makeButton("پاک بکەرەوە", false,
                v -> { claudePromptInput.setText(""); saveClaudePrompt(false); });
        LinearLayout.LayoutParams cpcLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        cpcLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptClear.setLayoutParams(cpcLp);
        btnIcon(claudePromptClear, "ic_restart", 17, C_ACCENT);
        claudePromptRow.addView(claudePromptClear);
        Button claudePromptCopy = makeButton("\u06a9\u06c6\u067e\u06cc", false,
                v -> copyPrompt(claudePromptInput, claudePromptStatusView));
        LinearLayout.LayoutParams ccpLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f);
        ccpLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptCopy.setLayoutParams(ccpLp);
        btnIcon(claudePromptCopy, "ic_copy", 17, C_ACCENT);
        claudePromptRow.addView(claudePromptCopy);
        Button claudePromptPaste = makeButton("بهێنە", false,
                v -> pastePrompt(claudePromptInput, claudePromptStatusView));
        LinearLayout.LayoutParams cppLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.9f);
        cppLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptPaste.setLayoutParams(cppLp);
        btnIcon(claudePromptPaste, "ic_download", 17, C_ACCENT);
        claudePromptRow.addView(claudePromptPaste);
        claudePromptCard.addView(claudePromptRow);
        Button claudePromptRestart = styledButton(claudePromptCard,
                "پاشەکەوت بکە و Claude ڕیستارت بکە", false, v -> saveClaudePrompt(true));
        btnIcon(claudePromptRestart, "ic_restart", 18, C_ACCENT);
        claudePromptStatusView = new TextView(this);
        claudePromptStatusView.setTag("پرۆمپتی Claude لە هەموو دانیشتنێکی نوێی Claude Code بار دەبێت.");
        claudePromptStatusView.setText(tr((String) claudePromptStatusView.getTag()));
        claudePromptStatusView.setTextColor(C_MUTED);
        claudePromptStatusView.setTextSize(12.5f);
        claudePromptStatusView.setPadding(0, dp(12), 0, 0);
        claudePromptCard.addView(claudePromptStatusView);

        // ---- Prompt segment tabs: Claude | OpenCode (v3.23) ----
        LinearLayout promptSeg = new LinearLayout(this);
        promptSeg.setOrientation(LinearLayout.HORIZONTAL);
        promptSeg.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        promptSeg.setBackground(roundedBg(C_CARD, C_BORDER, 16));
        promptSeg.setPadding(dp(3), dp(3), dp(3), dp(3));
        promptSeg.setElevation(dp(4));
        LinearLayout.LayoutParams segLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        segLp.bottomMargin = dp(12);
        promptSeg.setLayoutParams(segLp);
        final Button[] segBtns = new Button[2];
        final View[] segCards = new View[]{claudePromptCard, promptCard};
        String[] segLabels = new String[]{
                "\u067e\u0631\u06c6\u0645\u067e\u062a\u06cc Claude",
                "\u067e\u0631\u06c6\u0645\u067e\u062a\u06cc OpenCode"};
        String[] segIcons = new String[]{"ic_claude", "ic_code"};
        for (int i = 0; i < 2; i++) {
            final int idx = i;
            Button sb = new Button(this);
            sb.setText(segLabels[i]);
            sb.setTextSize(13);
            sb.setAllCaps(false);
            sb.setSingleLine(true);
            sb.setMinWidth(0);
            sb.setMinimumWidth(0);
            sb.setStateListAnimator(null);
            sb.setElevation(dp(2));
            btnIcon(sb, segIcons[i], 16, C_ACCENT);
            LinearLayout.LayoutParams sbLp = new LinearLayout.LayoutParams(
                    0, dp(42), 1f);
            sbLp.setMargins(dp(2), 0, dp(2), 0);
            sb.setLayoutParams(sbLp);
            sb.setOnClickListener(v -> {
                for (int j = 0; j < 2; j++) {
                    boolean sel = j == idx;
                    segCards[j].setVisibility(sel ? View.VISIBLE : View.GONE);
                    segBtns[j].setBackground(roundedBg(
                            sel ? C_GREEN : C_SECONDARY,
                            sel ? 0 : C_BORDER, 13));
                    segBtns[j].setTextColor(sel ? C_ON_GREEN : C_TEXT);
                    if (Build.VERSION.SDK_INT >= 23)
                        segBtns[j].setCompoundDrawableTintList(
                                ColorStateList.valueOf(
                                        sel ? C_ON_GREEN : C_ACCENT));
                }
                promptScroll.smoothScrollTo(0, 0);
            });
            segBtns[i] = sb;
            promptSeg.addView(sb);
        }
        promptCol.addView(promptSeg, 0);
        segBtns[0].performClick();

        promptScroll.addView(promptCol);
        promptScroll.setVisibility(View.GONE);
        frame.addView(promptScroll);

        accessScroll = new ScrollView(this);
        accessScroll.setBackgroundColor(C_BG);
        accessScroll.setFillViewport(true);
        LinearLayout accessCol = new LinearLayout(this);
        accessCol.setOrientation(LinearLayout.VERTICAL);
        accessCol.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        accessCol.setPadding(dp(14), dp(14), dp(14), dp(24));

        LinearLayout accessTitleRow = new LinearLayout(this);
        accessTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        accessTitleRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        accessTitleRow.setGravity(Gravity.CENTER_VERTICAL);
        ImageView accessTitleIcon = iconView("ic_key", 40, C_ACCENT, true);
        LinearLayout.LayoutParams atiLp = new LinearLayout.LayoutParams(dp(40), dp(40));
        atiLp.setMargins(dp(10), 0, 0, 0);
        accessTitleIcon.setLayoutParams(atiLp);
        accessTitleRow.addView(accessTitleIcon);
        TextView accessTitle = new TextView(this);
        accessTitle.setText("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646");
        accessTitle.setTextColor(C_TEXT);
        accessTitle.setTextSize(26);
        accessTitle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        accessTitleRow.addView(accessTitle);
        accessCol.addView(accessTitleRow);
        TextView accessSub = new TextView(this);
        accessSub.setText("MAC  \u2022  \u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646");
        accessSub.setTextColor(C_MUTED);
        accessSub.setTextSize(13);
        accessSub.setPadding(0, dp(4), 0, dp(18));
        accessCol.addView(accessSub);

        LinearLayout langCard = accessCard(accessCol, "ic_globe", "\u0632\u0645\u0627\u0646  \u2022  \u0627\u0644\u0644\u063a\u0629  \u2022  Language");
        LinearLayout langRow = new LinearLayout(this);
        langRow.setOrientation(LinearLayout.HORIZONTAL);
        langRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        String[][] langs = {{"\u06a9\u0648\u0631\u062f\u06cc", "ku"}, {"\u0627\u0644\u0639\u0631\u0628\u064a\u0629", "ar"}, {"English", "en"}};
        for (String[] lg : langs) {
            final String code = lg[1];
            Button pill = makeButton(lg[0], false, v -> setAppLang(code));
            pill.setSingleLine(true);
            pill.setMaxLines(1);
            pill.setTextSize(14);
            pill.setPadding(dp(6), dp(8), dp(6), dp(8));
            pill.setCompoundDrawablePadding(dp(4));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(4), dp(10), dp(4), dp(2));
            pill.setLayoutParams(lp);
            btnIcon(pill, "ic_globe", 14, C_ACCENT);
            langPills.add(pill);
            langRow.addView(pill);
        }
        langCard.addView(langRow);

        // ---- Agent mode card (v3.9): OpenCode / Claude Code (FCC) / both ----
        LinearLayout modeCard = accessCard(accessCol, "ic_bolt", "ئەجێنت");
        cardSubtitle(modeCard, "هەڵبژێرە کام ئەجێنت کار بکات. بنەڕەتی: OpenCode تەنها؛ Claude/FCC بەخۆی دەست پێ ناکات.");
        LinearLayout modeRow = new LinearLayout(this);
        modeRow.setOrientation(LinearLayout.HORIZONTAL);
        modeRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        String[][] modes = {
                {"OpenCode تەنها", "opencode"},
                {"Claude تەنها", "claude"},
                {"هەردووکیان", "both"}};
        for (String[] md : modes) {
            final String code = md[1];
            Button pill = makeButton(md[0], false, v -> setAgentMode(code));
            pill.setSingleLine(true);
            pill.setMaxLines(1);
            pill.setTextSize(13);
            pill.setPadding(dp(4), dp(8), dp(4), dp(8));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(4), dp(10), dp(4), dp(2));
            pill.setLayoutParams(lp);
            btnIcon(pill, "claude".equals(code) ? "ic_claude" : "ic_code",
                    14, C_ACCENT);
            agentModePills.add(pill);
            modeRow.addView(pill);
        }
        modeCard.addView(modeRow);
        agentModeStatusView = new TextView(this);
        agentModeStatusView.setTextColor(C_MUTED);
        agentModeStatusView.setTextSize(12.5f);
        agentModeStatusView.setPadding(0, dp(10), 0, 0);
        modeCard.addView(agentModeStatusView);
        Button fccAdminBtn = styledButton(modeCard, "FCC Admin بکەرەوە (provider و کلیلی API)", false,
                v -> {
                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    loadClaudeWhenReady("http://127.0.0.1:" + FCC_PORT + "/admin",
                            FCC_PORT, "/v1/models", "FCC Admin دەست پێ دەکات… چاوەڕێ بکە.");
                });
        btnIcon(fccAdminBtn, "ic_key", 18, C_ACCENT);
        // v3.24 (owner order): Providers management lives in Access,
        // not as a big bar on the Claude screen. Saved providers/keys
        // are untouched; this opens the same providers panel.
        Button provAccessBtn = styledButton(modeCard,
                "پڕۆڤایدەرەکانی Claude", false, v -> {
                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_CHAT_PORT
                            + "/?providers=1&lang=" + appLang,
                            CLAUDE_CHAT_PORT, "/",
                            "Claude دەست پێ دەکات… چاوەڕێ بکە.");
                });
        btnIcon(provAccessBtn, "ic_sliders", 18, C_ACCENT);
        // v3.27 auto-continue toggle (default on): on a limit the app
        // stops, names the limit, opens a new seeded session and says
        // ready - it never auto-sends a message.
        final Button acBtn = styledButton(modeCard, "", false, null);
        btnIcon(acBtn, "ic_pulse", 18, C_ACCENT);
        Runnable acRefresh = () -> {
            boolean on = getSharedPreferences("cyber", MODE_PRIVATE)
                    .getBoolean("autoContinue", true);
            acBtn.setText(tr("بەردەوامبوونی خۆکار لە سنوور: ")
                    + (on ? tr("چالاکە") : tr("ناچالاکە")));
        };
        acBtn.setOnClickListener(v -> {
            boolean on = !getSharedPreferences("cyber", MODE_PRIVATE)
                    .getBoolean("autoContinue", true);
            getSharedPreferences("cyber", MODE_PRIVATE).edit()
                    .putBoolean("autoContinue", on).apply();
            syncAutoContinueFile(on);
            acRefresh.run();
        });
        acRefresh.run();
        syncAutoContinueFile(getSharedPreferences("cyber", MODE_PRIVATE)
                .getBoolean("autoContinue", true));
        cardSubtitle(modeCard, "کاتێک جلسەیەک دەگاتە سنوور، دەوەستێت و جلسەیەکی نوێ بە هەمان زانیاری دروست دەکات و دەڵێت ئامادەم — هیچ نامەیەک بە خۆکارانە نانێردرێت.");
        cardSubtitle(modeCard, "پڕۆڤایدەری خۆت زیاد بکە، مۆدێلەکانی بهێنە و بەڕاستی تێستیان بکە — کلیەکان لە مۆبایلەکەتدا دەمێننەوە.");
        Button claudeTermBtn2 = styledButton(modeCard, "Claude Terminal (ttyd)",
                false, v -> {
                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                            CLAUDE_TERM_PORT, "/",
                            "Claude \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a\u2026 \u0686\u0627\u0648\u06d5\u0695\u06ce \u0628\u06a9\u06d5.");
                });
        btnIcon(claudeTermBtn2, "ic_terminal", 18, C_ACCENT);
        cardSubtitle(modeCard, "یەکەم جار Claude: پاکێجەکە (245 MB) بەخۆکار دادەبەزێت — ئەگەر پچڕا لەو شوێنەوە بەردەوام دەبێت و بە SHA-256 دەپشکنرێت، پاشان دەردەهێنرێت. Jarvis بەخۆکار لە کلیله‌کانی خۆت ڕێکدەخرێت (gpt-6.1-sol)؛ تەنها چاوەڕێ بکە تا FCC ئامادە دەبێت، پاشان لە Claude بپرسە.");

        // ---- 3.49 Ultron Pilot card ----
        // 3.50: Ultron Pilot panel REMOVED from Access - Pilot
        // lives only inside OpenCode + Claude chats (header toggle).

        // ---- MAC card ----
        LinearLayout macCard = accessCard(accessCol, "ic_network", "\u0646\u0627\u0648\u0646\u06cc\u0634\u0627\u0646\u06cc MAC");
        TextView macNowLabel = new TextView(this);
        macNowLabel.setText("MAC\u0640\u06cc \u0626\u06ce\u0633\u062a\u0627");
        macNowLabel.setTextColor(C_MUTED);
        macNowLabel.setTextSize(12.5f);
        macNowLabel.setPadding(0, dp(10), 0, 0);
        macCard.addView(macNowLabel);
        macCurrentView = new TextView(this);
        macCurrentView.setText(readNetidConfig()[1]);
        macCurrentView.setTextColor(C_ACCENT);
        macCurrentView.setTextSize(20);
        macCurrentView.setTypeface(android.graphics.Typeface.MONOSPACE,
                android.graphics.Typeface.BOLD);
        macCurrentView.setTextDirection(View.TEXT_DIRECTION_LTR);
        macCurrentView.setGravity(Gravity.LEFT);
        macCurrentView.setTextIsSelectable(true);
        macCurrentView.setPadding(0, dp(2), 0, 0);
        macCard.addView(macCurrentView);
        macStatusView = new TextView(this);
        macStatusView.setTag("MAC\u0640\u06cc \u06af\u0631\u06cc\u0645\u0627\u0646\u06d5\u06cc\u06cc \u0646\u0627\u0648 \u0626\u06d5\u067e\u06d5\u06a9\u06d5\u06cc\u06d5");
        macStatusView.setText(tr((String) macStatusView.getTag()));
        macStatusView.setTextColor(C_MUTED);
        macStatusView.setTextSize(12.5f);
        macStatusView.setPadding(0, dp(4), 0, 0);
        macCard.addView(macStatusView);
        virtMacInput = accessField(macCard,
                "MAC\u0640\u06cc \u062a\u0627\u06cc\u0628\u06d5\u062a\u060c \u0646\u0645\u0648\u0648\u0646\u06d5 02:11:22:33:44:55");
        virtMacInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        virtMacInput.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        virtMacInput.setTypeface(android.graphics.Typeface.MONOSPACE);
        LinearLayout macRow = new LinearLayout(this);
        macRow.setOrientation(LinearLayout.HORIZONTAL);
        macRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams macRowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        macRowLp.topMargin = dp(12);
        macRow.setLayoutParams(macRowLp);
        Button macApply = makeButton("\u062f\u0627\u0628\u0646\u06ce", true,
                v -> applyMacUi(virtMacInput.getText().toString()));
        LinearLayout.LayoutParams macApplyLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        macApplyLp.setMargins(dp(4), 0, dp(4), 0);
        macApply.setLayoutParams(macApplyLp);
        btnIcon(macApply, "ic_check", 17, C_ON_GREEN);
        macRow.addView(macApply);
        Button macRandom = makeButton("MAC\u0640\u06cc \u0647\u06d5\u0695\u06d5\u0645\u06d5\u06a9\u06cc", false, v -> {
            String mac = randomMacStr();
            virtMacInput.setText(mac);
            applyMacUi(mac);
        });
        LinearLayout.LayoutParams macRandomLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f);
        macRandomLp.setMargins(dp(4), 0, dp(4), 0);
        macRandom.setLayoutParams(macRandomLp);
        btnIcon(macRandom, "ic_shuffle", 17, C_ACCENT);
        macRow.addView(macRandom);
        macCard.addView(macRow);


        // ---- MT Manager MCP card (v3.7) ----
        LinearLayout mtCard = accessCard(accessCol, "ic_folder", "MT Manager MCP");
        cardSubtitle(mtCard, "لە MT Manager: Tools ← MCP Service ← Start  •  http://127.0.0.1:8787/mcp");
        mtStatusView = monoText();
        mtStatusView.setTextColor(C_MUTED);
        mtStatusView.setTextSize(13);
        mtStatusView.setPadding(0, dp(8), 0, 0);
        mtStatusView.setTextIsSelectable(true);
        mtStatusView.setText("MT MCP: ئامادەیە لە OpenCode — سەرەتا لە MT Manager دەستی پێ بکە، ئینجا پشکنین بکە.");
        mtCard.addView(mtStatusView);
        Button mtOpenBtn = styledButton(mtCard, "ئەپی MT Manager بکەرەوە", false, v -> openMtManager());
        btnIcon(mtOpenBtn, "ic_folder", 18, C_ACCENT);
        Button mtCheckBtn = styledButton(mtCard, "پشکنینی MT MCP", true, v -> checkMtMcp());
        btnIcon(mtCheckBtn, "ic_pulse", 18, C_ON_GREEN);
        mtTokenInput = accessField(mtCard, "MT MCP token (هەڵبژاردەیی، ئەگەر MT داوای کرد)");
        mtTokenInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        mtTokenInput.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        Button mtTokenBtn = styledButton(mtCard, "token پاشەکەوت بکە و OpenCode ڕیستارت بکە", false, v -> saveMtToken());
        btnIcon(mtTokenBtn, "ic_key", 18, C_ACCENT);
        Button mtRestartBtn = styledButton(mtCard, "OpenCode ڕیستارت بکە بۆ بارکردنی MCP", false, v -> restart());
        btnIcon(mtRestartBtn, "ic_restart", 18, C_ACCENT);

        // ---- Permissions card (ALL existing buttons, grouped) ----
        LinearLayout permCard = accessCard(accessCol, "ic_shield", "\u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646");
        cardSubtitle(permCard, "\u0647\u06d5\u0645\u0648\u0648 \u0645\u06c6\u06b5\u06d5\u062a \u0648 \u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5\u06a9\u0627\u0646");
        Button allPermsBtn = styledButton(permCard, "\u0647\u06d5\u0645\u0648\u0648 \u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646 \u0628\u062f\u06d5", true,
                v -> accessAction("perms"));
        btnIcon(allPermsBtn, "ic_shield", 19, C_ON_GREEN);
        sectionLabel(permCard, "ic_bolt", "Shizuku");
        shizukuStatusView = monoText();
        shizukuStatusView.setTextColor(C_MUTED);
        shizukuStatusView.setTextSize(13);
        shizukuStatusView.setPadding(0, dp(8), 0, 0);
        shizukuStatusView.setTextIsSelectable(true);
        permCard.addView(shizukuStatusView);
        String[][] shizukuButtons = {
                {"\u0626\u06d5\u067e\u06cc Shizuku \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5", "shizuku-open"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc Wireless debugging", "shizuku-wireless"},
                {"\u0628\u0627\u0631\u0648\u062f\u06c6\u062e\u06cc Shizuku \u0628\u067e\u0634\u06a9\u0646\u06d5", "shizuku-check"},
                {"\u062f\u0627\u0648\u0627\u06cc \u0645\u06c6\u06b5\u06d5\u062a\u06cc Shizuku \u0628\u06a9\u06d5", "shizuku-request"},
                {"\u0634\u06ce\u06b5\u06cc \u0645\u06c6\u0628\u0627\u06cc\u0644 \u062a\u0627\u0642\u06cc \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 (id)", "shizuku-test"},
        };
        addAccessButtons(permCard, shizukuButtons);
        sectionLabel(permCard, "ic_sliders", "\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5 \u062a\u0627\u06cc\u0628\u06d5\u062a\u06d5\u06a9\u0627\u0646");
        String[][] settingButtons = {
                {"\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646 \u0628\u06d5 \u0647\u06d5\u0645\u0648\u0648 \u0641\u0627\u06cc\u0644\u06d5\u06a9\u0627\u0646 (\u0628\u06cc\u0631\u06af\u06d5)", "allfiles"},
                {"\u067e\u06cc\u0634\u0627\u0646\u062f\u0627\u0646 \u0644\u06d5\u0633\u06d5\u0631 \u0626\u06d5\u067e\u06d5\u06a9\u0627\u0646\u06cc \u062a\u0631", "overlay"},
                {"\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0646\u062f\u0646\u06cc \u0626\u06d5\u067e\u06cc \u0646\u06d5\u0646\u0627\u0633\u0631\u0627\u0648", "install"},
                {"\u06af\u06c6\u0695\u06cc\u0646\u06cc \u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5\u06a9\u0627\u0646\u06cc \u0633\u06cc\u0633\u062a\u06d5\u0645", "writesettings"},
                {"\u067e\u0627\u062a\u0631\u06cc: Unrestricted (\u0628\u06c6 \u0626\u06d5\u0648\u06d5\u06cc \u06a9\u06b5\u0627\u0648\u062f \u0646\u06d5\u0648\u06d5\u0633\u062a\u06ce\u062a)", "battery"},
                {"\u062f\u06d5\u0633\u062a\u067e\u06ce\u06a9\u0631\u062f\u0646\u06cc \u062e\u06c6\u06a9\u0627\u0631 (Autostart)", "autostart"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", "notifications"},
                {"\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646\u06cc \u0628\u06d5\u06a9\u0627\u0631\u0647\u06ce\u0646\u0627\u0646", "usage"},
                {"\u0686\u0627\u0644\u0627\u06a9\u06a9\u0631\u062f\u0646\u06cc \u062e\u0632\u0645\u06d5\u062a\u06af\u0648\u0632\u0627\u0631\u06cc\u06cc \u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646", "accessibility"},
                {"\u0686\u0627\u0644\u0627\u06a9\u06a9\u0631\u062f\u0646\u06cc \u0628\u06d5\u0695\u06ce\u0648\u06d5\u0628\u06d5\u0631\u06cc \u0626\u0627\u0645\u06ce\u0631 (\u0647\u06d5\u06b5\u0628\u0698\u0627\u0631\u062f\u06d5)", "deviceadmin"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0626\u06d5\u067e", "app"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc Wi-Fi", "wifi"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0628\u0644\u0648\u0648\u062a\u0648\u0648\u0633", "bluetooth"},
                {"\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0634\u0648\u06ce\u0646", "location"},
                {"\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646\u06cc \u06af\u0648\u06ce\u06af\u0631\u062a\u0646\u06cc \u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", "notificationlistener"},
                {"\u0695\u06d5\u0632\u0627\u0645\u06d5\u0646\u062f\u06cc\u06cc VPN", "vpn"},
                {"\u067e\u0634\u06a9\u0646\u06cc\u0646\u06cc root (su)", "rootcheck"},
        };
        addAccessButtons(permCard, settingButtons);
        sectionLabel(permCard, "ic_shield", "\u0645\u06c6\u06b5\u06d5\u062a \u0628\u06d5 \u062c\u06c6\u0631");
        String[][] groupButtons = {
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u0634\u0648\u06ce\u0646", "perms-location"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u0628\u0644\u0648\u0648\u062a\u0648\u0648\u0633", "perms-bluetooth"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u0628\u06cc\u0631\u06af\u06d5/\u0645\u06cc\u062f\u06cc\u0627", "perms-storage"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u06a9\u0627\u0645\u06ce\u0631\u0627/\u0645\u0627\u06cc\u06a9", "perms-camera"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u067e\u06d5\u06cc\u0648\u06d5\u0646\u062f\u06cc\u06cc\u06d5\u06a9\u0627\u0646/\u0633\u0627\u06b5\u0646\u0627\u0645\u06d5", "perms-contacts"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: SMS/\u062a\u06d5\u0644\u06d5\u0641\u06c6\u0646", "perms-sms"},
                {"\u0645\u06c6\u06b5\u06d5\u062a: \u0647\u06d5\u0633\u062a\u06d5\u0648\u06d5\u0631\u06d5\u06a9\u0627\u0646/\u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", "perms-sensors"},
        };
        addAccessButtons(permCard, groupButtons);


        // ---- Shizuku authority card (v3.26: owner feature removed) ----
        LinearLayout authorityCard = accessCard(accessCol, "ic_shield",
                "\u062f\u06d5\u0633\u06d5\u06b5\u0627\u062a\u06cc Shizuku");
        cardSubtitle(authorityCard,
                "\u0628\u06d5 Shizuku \u0647\u06d5\u0645\u0648\u0648 \u0645\u06c6\u06b5\u06d5\u062a \u0648 appops \u0648 \u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646 \u062f\u06d5\u062f\u0631\u06ce\u062a \u0628\u06d5 \u0626\u06d5\u067e\u06d5\u06a9\u06d5. "
                + "\u0626\u06d5\u0646\u062c\u0627\u0645\u06d5 \u0695\u0627\u0633\u062a\u06d5\u06a9\u06d5 \u067e\u06cc\u0634\u0627\u0646 \u062f\u06d5\u062f\u0631\u06ce\u062a.");
        authorityStatusView = monoText();
        authorityStatusView.setTextColor(C_MUTED);
        authorityStatusView.setTextSize(13);
        authorityStatusView.setPadding(0, dp(8), 0, 0);
        authorityStatusView.setTextIsSelectable(true);
        authorityStatusView.setText("Shizuku: \u067e\u0634\u06a9\u0646\u06cc\u0646 \u0628\u06a9\u06d5 \u0628\u06c6 \u0628\u06cc\u0646\u06cc\u0646\u06cc \u062f\u06c6\u062e\u06d5\u06a9\u06d5.");
        authorityCard.addView(authorityStatusView);
        Button authorityGrantBtn = styledButton(authorityCard,
                "\u0647\u06d5\u0645\u0648\u0648 \u062f\u06d5\u0633\u06d5\u06b5\u0627\u062a \u0628\u062f\u06d5 \u0628\u06d5 Shizuku", true,
                v -> accessAction("authority-grant"));
        btnIcon(authorityGrantBtn, "ic_shield", 19, C_ON_GREEN);
        Button authorityCheckBtn = styledButton(authorityCard,
                "\u062f\u06c6\u062e\u06cc Shizuku \u0648 root \u0628\u067e\u0634\u06a9\u0646\u06d5", false,
                v -> accessAction("authority-check"));
        btnIcon(authorityCheckBtn, "ic_pulse", 18, C_ACCENT);

        // ---- Status card ----
        LinearLayout statusCard = accessCard(accessCol, "ic_pulse", "\u062f\u06c6\u062e");
        accessView = monoText();
        accessView.setTextColor(C_MUTED);
        accessView.setTextSize(12.5f);
        accessView.setPadding(0, dp(8), 0, 0);
        accessView.setTextIsSelectable(true);
        statusCard.addView(accessView);

        accessScroll.addView(accessCol);
        accessScroll.setVisibility(View.GONE);
        frame.addView(accessScroll);

        root.addView(frame);
        show(logPanel);
        setContentView(root);
        applyAppLanguage(rootView);
        updateLangUi();
        updateAgentModeUi();
    }


    // ---------- App UI language (Kurdish default / Arabic / English) ----------
    private static final java.util.Map<String,String[]> APP_TR = new java.util.HashMap<>();
    static {
        java.util.Map<String,String[]> m = APP_TR;
        m.put("\u0644\u06c6\u06af", new String[]{"\u0627\u0644\u0633\u062c\u0644","Log"});
        m.put("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646", new String[]{"\u0627\u0644\u0648\u0635\u0648\u0644","Access"});
        m.put("\u0695\u06cc\u0633\u062a\u0627\u0631\u062a", new String[]{"\u0625\u0639\u0627\u062f\u0629 \u0627\u0644\u062a\u0634\u063a\u064a\u0644","Restart"});
        m.put("پرۆمپت", new String[]{"الموجّه","Prompt"});
        m.put("پرۆمپتی سیستەم", new String[]{"موجّه النظام","System prompt"});
        m.put("پرۆمپتەکەت لێرە بنووسە؛ پاشەکەوت دەکرێت و لە هەموو دانیشتنێکی OpenCode بار دەبێت.", new String[]{"اكتب موجّهك هنا؛ سيُحفظ ويُحمّل في كل جلسة OpenCode.","Write your prompt here; it is saved and loaded in every OpenCode session."});
        m.put("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان ڕاستەوخۆ بکە…", new String[]{"مثال: أجب دائمًا بالكردية ونفّذ العمل مباشرة…","Example: always reply in Kurdish and do the work directly…"});
        m.put("پاشەکەوت بکە", new String[]{"حفظ","Save"});
        m.put("پاک بکەرەوە", new String[]{"مسح","Clear"});
        m.put("پاشەکەوت بکە و OpenCode ڕیستارت بکە", new String[]{"حفظ وإعادة تشغيل OpenCode","Save and restart OpenCode"});
        m.put("پرۆمپتەکە لە هەموو دانیشتنێکی نوێدا بار دەبێت.", new String[]{"سيُحمّل الموجّه في كل جلسة جديدة.","The prompt loads in every new session."});
        m.put("پرۆمپتەکە پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.", new String[]{"تم حفظ الموجّه ✓ سيُحمّل في الجلسة الجديدة.","Prompt saved ✓ it loads in the new session."});
        m.put("پرۆمپتەکە پاک کرایەوە ✓", new String[]{"تم مسح الموجّه ✓","Prompt cleared ✓"});
        m.put("ئەجێنت", new String[]{"الوكيل","Agent"});
        m.put("هەڵبژێرە کام ئەجێنت کار بکات. بنەڕەتی: OpenCode تەنها؛ Claude/FCC بەخۆی دەست پێ ناکات.", new String[]{"اختر الوكيل الذي يعمل. الافتراضي: OpenCode فقط؛ Claude/FCC لا يبدأ من تلقاء نفسه.","Choose which agent runs. Default: OpenCode only; Claude/FCC does not auto-start."});
        m.put("OpenCode تەنها", new String[]{"OpenCode فقط","OpenCode only"});
        m.put("Claude تەنها", new String[]{"Claude فقط","Claude only"});
        m.put("هەردووکیان", new String[]{"كلاهما","Both"});
        m.put("FCC Admin بکەرەوە (provider و کلیلی API)", new String[]{"فتح FCC Admin (المزوّد ومفتاح API)","Open FCC Admin (provider and API key)"});
        m.put("یەکەم جار Claude: دەرهێنانی فایلەکان چەند خولەکێک دەخایەنێت، پاشان لە FCC Admin provider و کلیلی APIـی خۆت دابنێ و مۆدێل هەڵبژێرە.", new String[]{"أول مرة Claude: الاستخراج يستغرق بضع دقائق، ثم في FCC Admin أضف المزوّد ومفتاح API الخاص بك واختر النموذج.","First Claude run: extraction takes a few minutes, then in FCC Admin add your provider and API key and choose a model."});
        m.put("دۆخی ئێستا: OpenCode تەنها کار دەکات.", new String[]{"الوضع الحالي: OpenCode فقط يعمل.","Current mode: OpenCode only is running."});
        m.put("دۆخی ئێستا: Claude Code (FCC) تەنها کار دەکات.", new String[]{"الوضع الحالي: Claude Code (FCC) فقط يعمل.","Current mode: Claude Code (FCC) only is running."});
        m.put("دۆخی ئێستا: OpenCode و Claude Code هەردووکیان کار دەکەن.", new String[]{"الوضع الحالي: OpenCode وClaude Code كلاهما يعمل.","Current mode: OpenCode and Claude Code are both running."});
        m.put("Claude Code لە ڕێگەی FCC کاردەکات. یەکەم جار: FCC Admin بکەرەوە و provider و کلیلی API دابنێ.", new String[]{"Claude Code يعمل عبر FCC. أول مرة: افتح FCC Admin وأضف المزوّد ومفتاح API.","Claude Code runs via FCC. First time: open FCC Admin and add your provider and API key."});
        m.put("Claude Code ئامادەیە ✓", new String[]{"Claude Code جاهز ✓","Claude Code is ready ✓"});
        m.put("Claude دەست پێ دەکات… چاوەڕێ بکە.", new String[]{"جارٍ بدء Claude… انتظر.","Claude is starting… wait."});
        m.put("FCC Admin دەست پێ دەکات… چاوەڕێ بکە.", new String[]{"جارٍ بدء FCC Admin… انتظر.","FCC Admin is starting… wait."});
        m.put("OpenCode دەست پێ دەکات… چاوەڕێ بکە.", new String[]{"جارٍ بدء OpenCode… انتظر.","OpenCode is starting… wait."});
        m.put("سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە.", new String[]{"لم يستجب الخادم — انظر السجل ثم اضغط إعادة التشغيل.","The server did not answer — see Log, then press Restart."});
        m.put("پەیوەندی سەرکەوتوو نەبوو — دووبارە هەوڵ دەدرێتەوە…", new String[]{"فشل الاتصال — تتم إعادة المحاولة…","Connection failed — retrying…"});
        m.put("تێرمیناڵی Claude ئامادەیە، بەڵام FCC وەڵام نادات — لۆگ ببینە.", new String[]{"طرفية Claude جاهزة، لكن FCC لا يستجيب — انظر السجل.","Claude terminal is ready, but FCC is not answering — see Log."});
        m.put("Claude دەستی پێ نەکرد — لۆگ ببینە.", new String[]{"لم يبدأ Claude — انظر السجل.","Claude did not start — see Log."});
        m.put("Claude دادەبەزێت… چاوەڕێ بکە، مەیبڕە.", new String[]{"جارٍ تنزيل Claude… انتظر، لا تقطعه.","Downloading Claude… wait, do not interrupt."});
        m.put("دابەزاندنی Claude پچڕا — بەخۆکار بەردەوام دەبێت…", new String[]{"انقطع تنزيل Claude — سيستمر تلقائيًا…","Claude download interrupted — resuming automatically…"});
        m.put("پشکنینی SHA-256 ـی Claude…", new String[]{"جارٍ فحص SHA-256 لـ Claude…","Checking Claude SHA-256…"});
        m.put("Claude دابەزی و پشکنرا ✓ دەردەهێنرێت…", new String[]{"تم تنزيل Claude وفحصه ✓ جارٍ الاستخراج…","Claude downloaded and verified ✓ extracting…"});
        m.put("فایلەکە تێکچووبوو — سڕایەوە و دووبارە دادەبەزێت…", new String[]{"الملف كان تالفًا — حُذف وسيُعاد تنزيله…","The file was corrupt — deleted, downloading again…"});
        m.put("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…", new String[]{"أول مرة: جارٍ استخراج Claude Code وFCC (بضع دقائق)…","First time: extracting Claude Code and FCC (a few minutes)…"});
        m.put("یەکەم جار Claude: پاکێجەکە (245 MB) بەخۆکار دادەبەزێت — ئەگەر پچڕا لەو شوێنەوە بەردەوام دەبێت و بە SHA-256 دەپشکنرێت، پاشان دەردەهێنرێت. Jarvis بەخۆکار لە کلیله‌کانی خۆت ڕێکدەخرێت (gpt-6.1-sol)؛ تەنها چاوەڕێ بکە تا FCC ئامادە دەبێت، پاشان لە Claude بپرسە.", new String[]{"أول مرة Claude: تُنزَّل الحزمة (245 MB) تلقائيًا — إذا انقطعت تستمر من مكانها وتُفحص بـ SHA-256، ثم تُستخرج. يُضبط Jarvis تلقائيًا من مفاتيحك (gpt-6.1-sol)؛ انتظر فقط حتى يجهز FCC، ثم اسأل Claude.","First Claude run: the bundle (245 MB) downloads automatically — if interrupted it resumes where it stopped and is SHA-256 checked, then extracted. Jarvis auto-configures from your keys (gpt-6.1-sol); just wait for FCC, then ask Claude."});
        m.put("پرۆمپتی Claude Code", new String[]{"موجّه Claude Code","Claude Code prompt"});
        m.put("پرۆمپتی تایبەتی Claude Code لێرە بنووسە؛ جیاوازە لە پرۆمپتی OpenCode و لە هەموو دانیشتنێکی Claude بار دەبێت.", new String[]{"اكتب موجّه Claude Code الخاص هنا؛ منفصل عن موجّه OpenCode ويُحمّل في كل جلسة Claude.","Write your Claude Code prompt here; separate from the OpenCode prompt and loaded in every Claude session."});
        m.put("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکە بکە…", new String[]{"مثال: أجب دائمًا بالكردية ونفّذ العمل على الهاتف…","Example: always reply in Kurdish and do the work on the phone…"});
        m.put("پاشەکەوت بکە و Claude ڕیستارت بکە", new String[]{"حفظ وإعادة تشغيل Claude","Save and restart Claude"});
        m.put("پرۆمپتی Claude لە هەموو دانیشتنێکی نوێی Claude Code بار دەبێت.", new String[]{"سيُحمّل موجّه Claude في كل جلسة Claude Code جديدة.","The Claude prompt loads in every new Claude Code session."});
        m.put("پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.", new String[]{"تم حفظ موجّه Claude ✓ سيُحمّل في الجلسة الجديدة.","Claude prompt saved ✓ it loads in the new session."});
        m.put("پرۆمپتی Claude پاک کرایەوە ✓", new String[]{"تم مسح موجّه Claude ✓","Claude prompt cleared ✓"});
        m.put("پرۆمپتی Claude پاشەکەوت کرا ✓ کاتێک Claude چالاک دەکەیت بار دەبێت.", new String[]{"تم حفظ موجّه Claude ✓ سيُحمّل عند تفعيل Claude.","Claude prompt saved ✓ it loads when you enable Claude."});
        m.put("\u0644\u06cc\u0646\u0648\u06a9\u0633 \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a\u2026", new String[]{"\u062c\u0627\u0631\u064d \u0628\u062f\u0621 \u0644\u064a\u0646\u0643\u0633\u2026","Starting Linux\u2026"});
        m.put("\u0644\u06c6\u06af\u06d5\u06a9\u0627\u0646 \u0644\u06d5\u0628\u06d5\u0631 \u0628\u06af\u0631\u06d5\u0648\u06d5", new String[]{"\u0646\u0633\u062e \u0627\u0644\u0633\u062c\u0644\u0627\u062a","Copy logs"});
        m.put("\u0644\u06c6\u06af\u06d5\u06a9\u0627\u0646 \u0644\u06d5\u0628\u06d5\u0631 \u06af\u06cc\u0631\u0627\u0646\u06d5\u0648\u06d5 \u2713", new String[]{"\u062a\u0645 \u0646\u0633\u062e \u0627\u0644\u0633\u062c\u0644\u0627\u062a \u2713","Logs copied \u2713"});
        m.put("MAC  \u2022  \u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646", new String[]{"MAC  \u2022  \u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a","MAC  \u2022  Permissions"});
        m.put("\u0646\u0627\u0648\u0646\u06cc\u0634\u0627\u0646\u06cc MAC", new String[]{"\u0639\u0646\u0648\u0627\u0646 MAC","MAC address"});
        m.put("MAC\u0640\u06cc \u0626\u06ce\u0633\u062a\u0627", new String[]{"MAC \u0627\u0644\u062d\u0627\u0644\u064a","Current MAC"});
        m.put("MAC\u0640\u06cc \u06af\u0631\u06cc\u0645\u0627\u0646\u06d5\u06cc\u06cc \u0646\u0627\u0648 \u0626\u06d5\u067e\u06d5\u06a9\u06d5\u06cc\u06d5", new String[]{"MAC \u0627\u0641\u062a\u0631\u0627\u0636\u064a \u062f\u0627\u062e\u0644 \u0627\u0644\u062a\u0637\u0628\u064a\u0642","Virtual MAC inside the app"});
        m.put("MAC\u0640\u06cc \u062a\u0627\u06cc\u0628\u06d5\u062a\u060c \u0646\u0645\u0648\u0648\u0646\u06d5 02:11:22:33:44:55", new String[]{"MAC \u0645\u062e\u0635\u0635\u060c \u0645\u062b\u0627\u0644 02:11:22:33:44:55","Custom MAC, e.g. 02:11:22:33:44:55"});
        m.put("\u062f\u0627\u0628\u0646\u06ce", new String[]{"\u062a\u0639\u064a\u064a\u0646","Set"});
        m.put("MAC\u0640\u06cc \u0647\u06d5\u0695\u06d5\u0645\u06d5\u06a9\u06cc", new String[]{"MAC \u0639\u0634\u0648\u0627\u0626\u064a","Random MAC"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646", new String[]{"\u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a","Permissions"});
        m.put("\u0647\u06d5\u0645\u0648\u0648 \u0645\u06c6\u06b5\u06d5\u062a \u0648 \u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5\u06a9\u0627\u0646", new String[]{"\u062c\u0645\u064a\u0639 \u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a \u0648\u0627\u0644\u0625\u0639\u062f\u0627\u062f\u0627\u062a","All permissions and settings"});
        m.put("\u0647\u06d5\u0645\u0648\u0648 \u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646 \u0628\u062f\u06d5", new String[]{"\u0645\u0646\u062d \u062c\u0645\u064a\u0639 \u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a","Grant all permissions"});
        m.put("\u0626\u06d5\u067e\u06cc Shizuku \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5", new String[]{"\u0641\u062a\u062d \u062a\u0637\u0628\u064a\u0642 Shizuku","Open Shizuku app"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc Wireless debugging", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a Wireless debugging","Wireless debugging settings"});
        m.put("\u0628\u0627\u0631\u0648\u062f\u06c6\u062e\u06cc Shizuku \u0628\u067e\u0634\u06a9\u0646\u06d5", new String[]{"\u0641\u062d\u0635 \u062d\u0627\u0644\u0629 Shizuku","Check Shizuku status"});
        m.put("\u062f\u0627\u0648\u0627\u06cc \u0645\u06c6\u06b5\u06d5\u062a\u06cc Shizuku \u0628\u06a9\u06d5", new String[]{"\u0637\u0644\u0628 \u0625\u0630\u0646 Shizuku","Request Shizuku permission"});
        m.put("\u0634\u06ce\u06b5\u06cc \u0645\u06c6\u0628\u0627\u06cc\u0644 \u062a\u0627\u0642\u06cc \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 (id)", new String[]{"\u0627\u062e\u062a\u0628\u0627\u0631 \u0634\u0644 \u0627\u0644\u0647\u0627\u062a\u0641 (id)","Test phone shell (id)"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5 \u062a\u0627\u06cc\u0628\u06d5\u062a\u06d5\u06a9\u0627\u0646", new String[]{"\u0627\u0644\u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u062e\u0627\u0635\u0629","Special settings"});
        m.put("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646 \u0628\u06d5 \u0647\u06d5\u0645\u0648\u0648 \u0641\u0627\u06cc\u0644\u06d5\u06a9\u0627\u0646 (\u0628\u06cc\u0631\u06af\u06d5)", new String[]{"\u0627\u0644\u0648\u0635\u0648\u0644 \u0625\u0644\u0649 \u062c\u0645\u064a\u0639 \u0627\u0644\u0645\u0644\u0641\u0627\u062a (\u0627\u0644\u062a\u062e\u0632\u064a\u0646)","All files access (storage)"});
        m.put("\u067e\u06cc\u0634\u0627\u0646\u062f\u0627\u0646 \u0644\u06d5\u0633\u06d5\u0631 \u0626\u06d5\u067e\u06d5\u06a9\u0627\u0646\u06cc \u062a\u0631", new String[]{"\u0627\u0644\u0639\u0631\u0636 \u0641\u0648\u0642 \u0627\u0644\u062a\u0637\u0628\u064a\u0642\u0627\u062a \u0627\u0644\u0623\u062e\u0631\u0649","Display over other apps"});
        m.put("\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0646\u062f\u0646\u06cc \u0626\u06d5\u067e\u06cc \u0646\u06d5\u0646\u0627\u0633\u0631\u0627\u0648", new String[]{"\u062a\u062b\u0628\u064a\u062a \u0627\u0644\u062a\u0637\u0628\u064a\u0642\u0627\u062a \u063a\u064a\u0631 \u0627\u0644\u0645\u0639\u0631\u0648\u0641\u0629","Install unknown apps"});
        m.put("\u06af\u06c6\u0695\u06cc\u0646\u06cc \u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5\u06a9\u0627\u0646\u06cc \u0633\u06cc\u0633\u062a\u06d5\u0645", new String[]{"\u062a\u0639\u062f\u064a\u0644 \u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u0646\u0638\u0627\u0645","Modify system settings"});
        m.put("\u067e\u0634\u062a\u06af\u0648\u06ce\u062e\u0633\u062a\u0646\u06cc \u0628\u0627\u0634\u06a9\u0631\u062f\u0646\u06cc \u0628\u0627\u062a\u0631\u06cc", new String[]{"\u062a\u062c\u0627\u0647\u0644 \u062a\u062d\u0633\u064a\u0646 \u0627\u0644\u0628\u0637\u0627\u0631\u064a\u0629","Ignore battery optimization"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u0625\u0634\u0639\u0627\u0631\u0627\u062a","Notification settings"});
        m.put("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646\u06cc \u0628\u06d5\u06a9\u0627\u0631\u0647\u06ce\u0646\u0627\u0646", new String[]{"\u0627\u0644\u0648\u0635\u0648\u0644 \u0625\u0644\u0649 \u0627\u0644\u0627\u0633\u062a\u062e\u062f\u0627\u0645","Usage access"});
        m.put("\u0686\u0627\u0644\u0627\u06a9\u06a9\u0631\u062f\u0646\u06cc \u062e\u0632\u0645\u06d5\u062a\u06af\u0648\u0632\u0627\u0631\u06cc\u06cc \u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646", new String[]{"\u062a\u0641\u0639\u064a\u0644 \u062e\u062f\u0645\u0629 \u0625\u0645\u0643\u0627\u0646\u064a\u0629 \u0627\u0644\u0648\u0635\u0648\u0644","Enable accessibility service"});
        m.put("\u0686\u0627\u0644\u0627\u06a9\u06a9\u0631\u062f\u0646\u06cc \u0628\u06d5\u0695\u06ce\u0648\u06d5\u0628\u06d5\u0631\u06cc \u0626\u0627\u0645\u06ce\u0631 (\u0647\u06d5\u06b5\u0628\u0698\u0627\u0631\u062f\u06d5)", new String[]{"\u062a\u0641\u0639\u064a\u0644 \u0645\u0633\u0624\u0648\u0644 \u0627\u0644\u062c\u0647\u0627\u0632 (\u0627\u062e\u062a\u064a\u0627\u0631\u064a)","Enable device admin (optional)"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0626\u06d5\u067e", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u062a\u0637\u0628\u064a\u0642","App settings"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc Wi-Fi", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a Wi-Fi","Wi-Fi settings"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0628\u0644\u0648\u0648\u062a\u0648\u0648\u0633", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u0628\u0644\u0648\u062a\u0648\u062b","Bluetooth settings"});
        m.put("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06cc \u0634\u0648\u06ce\u0646", new String[]{"\u0625\u0639\u062f\u0627\u062f\u0627\u062a \u0627\u0644\u0645\u0648\u0642\u0639","Location settings"});
        m.put("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646\u06cc \u06af\u0648\u06ce\u06af\u0631\u062a\u0646\u06cc \u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", new String[]{"\u0627\u0644\u0648\u0635\u0648\u0644 \u0625\u0644\u0649 \u0627\u0644\u0625\u0634\u0639\u0627\u0631\u0627\u062a","Notification listener access"});
        m.put("\u0695\u06d5\u0632\u0627\u0645\u06d5\u0646\u062f\u06cc\u06cc VPN", new String[]{"\u0645\u0648\u0627\u0641\u0642\u0629 VPN","VPN consent"});
        m.put("\u067e\u0634\u06a9\u0646\u06cc\u0646\u06cc root (su)", new String[]{"\u0641\u062d\u0635 root (su)","Check root (su)"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a \u0628\u06d5 \u062c\u06c6\u0631", new String[]{"\u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a \u062d\u0633\u0628 \u0627\u0644\u0646\u0648\u0639","Permissions by type"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u0634\u0648\u06ce\u0646", new String[]{"\u0625\u0630\u0646: \u0627\u0644\u0645\u0648\u0642\u0639","Permission: Location"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u0628\u0644\u0648\u0648\u062a\u0648\u0648\u0633", new String[]{"\u0625\u0630\u0646: \u0627\u0644\u0628\u0644\u0648\u062a\u0648\u062b","Permission: Bluetooth"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u0628\u06cc\u0631\u06af\u06d5/\u0645\u06cc\u062f\u06cc\u0627", new String[]{"\u0625\u0630\u0646: \u0627\u0644\u062a\u062e\u0632\u064a\u0646/\u0627\u0644\u0648\u0633\u0627\u0626\u0637","Permission: Storage/Media"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u06a9\u0627\u0645\u06ce\u0631\u0627/\u0645\u0627\u06cc\u06a9", new String[]{"\u0625\u0630\u0646: \u0627\u0644\u0643\u0627\u0645\u064a\u0631\u0627/\u0627\u0644\u0645\u064a\u0643\u0631\u0648\u0641\u0648\u0646","Permission: Camera/Mic"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u067e\u06d5\u06cc\u0648\u06d5\u0646\u062f\u06cc\u06cc\u06d5\u06a9\u0627\u0646/\u0633\u0627\u06b5\u0646\u0627\u0645\u06d5", new String[]{"\u0625\u0630\u0646: \u062c\u0647\u0627\u062a \u0627\u0644\u0627\u062a\u0635\u0627\u0644/\u0627\u0644\u062a\u0642\u0648\u064a\u0645","Permission: Contacts/Calendar"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: SMS/\u062a\u06d5\u0644\u06d5\u0641\u06c6\u0646", new String[]{"\u0625\u0630\u0646: SMS/\u0627\u0644\u0647\u0627\u062a\u0641","Permission: SMS/Phone"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a: \u0647\u06d5\u0633\u062a\u06d5\u0648\u06d5\u0631\u06d5\u06a9\u0627\u0646/\u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc\u06cc\u06d5\u06a9\u0627\u0646", new String[]{"\u0625\u0630\u0646: \u0627\u0644\u0645\u0633\u062a\u0634\u0639\u0631\u0627\u062a/\u0627\u0644\u0625\u0634\u0639\u0627\u0631\u0627\u062a","Permission: Sensors/Notifications"});
        m.put("\u062f\u06c6\u062e", new String[]{"\u0627\u0644\u062d\u0627\u0644\u0629","Status"});
        m.put("\u0686\u0627\u0644\u0627\u06a9\u06d5", new String[]{"\u0646\u0634\u0637","Active"});
        m.put("\u0646\u0627\u0686\u0627\u0644\u0627\u06a9\u06d5", new String[]{"\u063a\u064a\u0631 \u0646\u0634\u0637","Inactive"});
        m.put("\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646: ", new String[]{"\u0625\u0645\u0643\u0627\u0646\u064a\u0629 \u0627\u0644\u0648\u0635\u0648\u0644: ","Accessibility: "});
        m.put("OpenCode \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a \u2014 http://127.0.0.1:", new String[]{"OpenCode \u064a\u0639\u0645\u0644 \u2014 http://127.0.0.1:","OpenCode running \u2014 http://127.0.0.1:"});
        m.put("OpenCode \u062f\u06d5\u0633\u062a\u06cc \u067e\u06ce \u0646\u06d5\u06a9\u0631\u062f \u2014 \u0644\u06c6\u06af \u0628\u0628\u06cc\u0646\u06d5.", new String[]{"\u0644\u0645 \u064a\u0628\u062f\u0623 OpenCode \u2014 \u0627\u0646\u0638\u0631 \u0627\u0644\u0633\u062c\u0644.","OpenCode did not start \u2014 see log."});
        m.put("\u0647\u06ce\u0634\u062a\u0627 \u0695\u06ce\u06a9\u062f\u06d5\u062e\u0631\u06ce\u062a\u2026 \u0686\u0627\u0648\u06d5\u0695\u06ce \u0628\u06a9\u06d5 \u062f\u06d5\u0631\u0647\u06ce\u0646\u0627\u0646 \u062a\u06d5\u0648\u0627\u0648 \u0628\u06ce\u062a.", new String[]{"\u062c\u0627\u0631\u064d \u0627\u0644\u0625\u0639\u062f\u0627\u062f\u2026 \u0627\u0646\u062a\u0638\u0631 \u0627\u0643\u062a\u0645\u0627\u0644 \u0627\u0644\u0627\u0633\u062a\u062e\u0631\u0627\u062c.","Still setting up\u2026 wait for extraction."});
        m.put("\u06cc\u06d5\u06a9\u06d5\u0645 \u062c\u0627\u0631: Alpine Linux \u0648 OpenCode \u062f\u06d5\u0631\u062f\u06d5\u0647\u06ce\u0646\u0631\u06ce\u0646 (\u0686\u06d5\u0646\u062f \u062e\u0648\u0644\u06d5\u06a9\u06ce\u06a9)\u2026", new String[]{"\u0627\u0644\u0645\u0631\u0629 \u0627\u0644\u0623\u0648\u0644\u0649: \u0627\u0633\u062a\u062e\u0631\u0627\u062c Alpine Linux \u0648OpenCode (\u0628\u0636\u0639 \u062f\u0642\u0627\u0626\u0642)\u2026","First run: extracting Alpine Linux and OpenCode (a few minutes)\u2026"});
        m.put("\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0648\u06d5 \u0628\u06d5\u06b5\u0627\u0645 \u0646\u0627\u0686\u0627\u0644\u0627\u06a9\u06d5 \u2014 \u0626\u06d5\u067e\u06cc Shizuku \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 \u0648 Start (Wireless debugging) \u062f\u0627\u0628\u06af\u0631\u06d5\u060c \u067e\u0627\u0634\u0627\u0646 \u0628\u06af\u06d5\u0695\u06ce\u0648\u06d5.", new String[]{"\u0645\u062b\u0628\u062a \u0644\u0643\u0646\u0647 \u063a\u064a\u0631 \u0646\u0634\u0637 \u2014 \u0627\u0641\u062a\u062d Shizuku \u0648\u0627\u0636\u063a\u0637 Start (Wireless debugging) \u062b\u0645 \u0639\u062f.","Installed but inactive \u2014 open Shizuku, tap Start (Wireless debugging), then return."});
        m.put("\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0648 \u0646\u06cc\u06cc\u06d5. \u062f\u0627\u06cc\u0628\u06d5\u0632\u06ce\u0646\u06d5 \u0648 Start \u0628\u06a9\u06d5.", new String[]{"\u063a\u064a\u0631 \u0645\u062b\u0628\u062a. \u062b\u0628\u0651\u062a\u0647 \u0648\u0627\u0628\u062f\u0623\u0647.","Not installed. Install and start it."});
        m.put("\u062f\u0631\u0627\u0648\u06d5", new String[]{"\u0645\u0645\u0646\u0648\u062d","Granted"});
        m.put("\u0646\u06d5\u062f\u0631\u0627\u0648\u06d5", new String[]{"\u063a\u064a\u0631 \u0645\u0645\u0646\u0648\u062d","Not granted"});
        m.put("\u0695\u06d5\u062a \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5", new String[]{"\u0645\u0631\u0641\u0648\u0636","Denied"});
        m.put("\u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646: ", new String[]{"\u0627\u0644\u0623\u0630\u0648\u0646\u0627\u062a: ","Permissions: "});
        m.put(" \u062f\u0631\u0627\u0646.", new String[]{" \u0645\u0645\u0646\u0648\u062d\u0629."," granted."});
        m.put("MAC \u062f\u0627\u0646\u0631\u0627: ", new String[]{"\u062a\u0645 \u062a\u0639\u064a\u064a\u0646 MAC: ","MAC set: "});
        m.put("MAC \u0647\u06d5\u06b5\u06d5\u06cc\u06d5 \u2014 \u0646\u0645\u0648\u0648\u0646\u06d5 02:11:22:33:44:55", new String[]{"MAC \u063a\u064a\u0631 \u0635\u0627\u0644\u062d \u2014 \u0645\u062b\u0627\u0644 02:11:22:33:44:55","Invalid MAC \u2014 e.g. 02:11:22:33:44:55"});
        m.put("\u0626\u06d5\u0646\u062c\u0627\u0645\u06cc \u0645\u06c6\u06b5\u06d5\u062a\u06cc Shizuku: ", new String[]{"\u0646\u062a\u064a\u062c\u0629 \u0625\u0630\u0646 Shizuku: ","Shizuku permission result: "});
        m.put("\u062f\u0627\u0646\u0631\u0627 \u2713 \u0628\u06c6 \u0628\u06cc\u0646\u06cc\u0646 \u0644\u06d5 OpenCode \u0695\u06cc\u0633\u062a\u0627\u0631\u062a \u0628\u06a9\u06d5", new String[]{"\u062a\u0645 \u0627\u0644\u062a\u0639\u064a\u064a\u0646 \u2713 \u0623\u0639\u062f \u062a\u0634\u063a\u064a\u0644 OpenCode \u0644\u0644\u0631\u0624\u064a\u0629","Set \u2713 restart OpenCode to see it"});
        // 3.49 Ultron Pilot
        m.put("مۆبایلەکەت بە نووسین یان دەنگ بەڕێوە ببە: شاشەکە دەخوێنێتەوە و هەنگاو بە هەنگاو کاری لەسەر دەکات بە مۆدێلی OpenCode یان Claude کە خۆت هەڵیدەبژێریت. پێش ناردن/بڵاوکردنەوە/کڕین/سڕینەوە دەپرسێت، و دەست لە ئەپی بانکی و پاسۆرد نادات.", new String[]{"تحكّم بهاتفك بالكتابة أو الصوت: يقرأ الشاشة وينفّذ خطوة بخطوة بنموذج OpenCode أو Claude الذي تختاره. يسأل قبل الإرسال/النشر/الشراء/الحذف، ولا يلمس تطبيقات البنوك وكلمات المرور.","Control your phone by text or voice: it reads the screen and acts step by step with the OpenCode or Claude model you choose. It asks before send/post/buy/delete and never touches banking or password apps."});
        m.put("بە ئیلهام لە OpenUltron Pilot (Apache-2.0) — لەناو Cyber Yousf دروست کراوە، بە مۆدێلەکانی خۆت کاردەکات، کلیلی نوێ ناوێت.", new String[]{"مستوحى من OpenUltron Pilot (Apache-2.0) — مبني داخل Cyber Yousf ويعمل بنماذجك، بلا مفاتيح جديدة.","Inspired by OpenUltron Pilot (Apache-2.0) — built into Cyber Yousf, runs on your own models, no new keys."});
        m.put("مۆدێلی Pilot: ", new String[]{"نموذج Pilot: ","Pilot model: "});
        m.put("مۆدێل: ", new String[]{"النموذج: ","Model: "});
        m.put("چالاککردنی Accessibility", new String[]{"تفعيل إمكانية الوصول","Enable Accessibility"});
        m.put("کارەکە بنووسە… بۆ نموونە: حاسیبە بکەرەوە و 5+4 بکە", new String[]{"اكتب المهمة… مثال: افتح الحاسبة واحسب 5+4","Write the task… e.g. open calculator and do 5+4"});
        m.put("دەست پێ بکە", new String[]{"ابدأ","Start"});
        m.put("دەنگ", new String[]{"صوت","Voice"});
        m.put("وەستان ■", new String[]{"إيقاف ■","STOP ■"});
        m.put("بەردەوام بە", new String[]{"تابع","Continue"});
        m.put("وەڵامی دەنگی: ", new String[]{"الرد الصوتي: ","Spoken reply: "});
        m.put("دوگمەی وەستان لەسەر شاشە (مۆڵەتی پیشاندان)", new String[]{"زر إيقاف على الشاشة (إذن العرض)","On-screen STOP button (overlay permission)"});
        m.put("بەڵێ", new String[]{"نعم","Yes"});
        m.put("نا", new String[]{"لا","No"});
        m.put("هەنگاوەکان", new String[]{"الخطوات","Steps"});
        m.put("مۆدێلی Pilot هەڵبژێرە", new String[]{"اختر نموذج Pilot","Choose Pilot model"});
        m.put("داخستن", new String[]{"إغلاق","Close"});
        m.put("کارەکە بڵێ…", new String[]{"قل المهمة…","Say the task…"});
        m.put("ناچالاکە — چالاکی بکە", new String[]{"غير نشط — فعّله","Inactive — enable it"});
        m.put("Pilot کار دەکات… هەنگاو ", new String[]{"Pilot يعمل… خطوة ","Pilot running… step "});
        m.put("لیستی مۆدێلەکان نوێ دەکرێتەوە لە OpenCode و Claude…", new String[]{"جارٍ تحديث قائمة النماذج من OpenCode وClaude…","Refreshing model list from OpenCode and Claude…"});
        m.put("سەرەتا کارەکە بنووسە یان بە دەنگ بڵێ.", new String[]{"اكتب المهمة أولًا أو قلها بصوتك.","Write the task first or say it by voice."});
        m.put("ناسینەوەی دەنگ لەم مۆبایلەدا نییە — کارەکە بنووسە.", new String[]{"لا يوجد تعرّف على الصوت في هذا الهاتف — اكتب المهمة.","No speech recognition on this phone — type the task."});
        m.put("دوگمەی وەستانی سەر شاشە ئامادەیە — کاتێک Pilot کار دەکات دەردەکەوێت.", new String[]{"زر الإيقاف على الشاشة جاهز — يظهر أثناء عمل Pilot.","On-screen STOP is ready — it appears while Pilot runs."});
        m.put("وەستێنرا ■", new String[]{"تم الإيقاف ■","Stopped ■"});
        m.put("کۆماندی خێرا: ", new String[]{"أمر فوري: ","Instant command: "});
        m.put("Accessibility ناچالاکە", new String[]{"إمكانية الوصول غير نشطة","Accessibility is off"});
        m.put("دوگمەی «چالاککردنی Accessibility» دابگرە و Cyber Yousf چالاک بکە، ئینجا دیسان دەست پێ بکە.", new String[]{"اضغط «تفعيل إمكانية الوصول» وفعّل Cyber Yousf ثم ابدأ من جديد.","Tap Enable Accessibility, turn on Cyber Yousf, then start again."});
        m.put("Accessibility ناچالاکە — چالاکی بکە و دیسان هەوڵ بدە.", new String[]{"إمكانية الوصول غير نشطة — فعّلها وحاول مجددًا.","Accessibility is off — enable it and try again."});
        m.put("سێرڤەری ناوخۆیی وەڵام نادات — ڕیستارت دابگرە و دیسان هەوڵ بدە.", new String[]{"الخادم المحلي لا يستجيب — اضغط إعادة التشغيل وحاول مجددًا.","Local server not answering — press Restart and try again."});
        m.put("Pilot دەست پێ دەکات بە مۆدێلی ", new String[]{"يبدأ Pilot بنموذج ","Pilot starting with model "});
        m.put("ڕەت کرایەوە: ئەپی هەستیار", new String[]{"تم الرفض: تطبيق حساس","Refused: sensitive app"});
        m.put("ئەپێکی هەستیارە، Pilot وەستا بۆ پاراستنت.", new String[]{"تطبيق حساس، توقف Pilot لحمايتك.","Sensitive app — Pilot stopped to protect you."});
        m.put("سنووری مۆدێلەکە گەیشت", new String[]{"تم بلوغ حد النموذج","Model limit reached"});
        m.put("هەڵەی مۆدێل", new String[]{"خطأ النموذج","Model error"});
        m.put("هەڵە ڕوویدا — «بەردەوام بە» دابگرە بۆ دووبارە هەوڵدان.", new String[]{"حدث خطأ — اضغط «تابع» للمحاولة مجددًا.","An error happened — tap Continue to retry."});
        m.put("وەڵامی مۆدێلەکە نەخوێنرایەوە", new String[]{"لم تُقرأ إجابة النموذج","Model reply could not be read"});
        m.put("تەواو بوو ✓", new String[]{"اكتمل ✓","Done ✓"});
        m.put("بە هەڵبژاردنی خۆت وەستا.", new String[]{"توقف باختيارك.","Stopped by your choice."});
        m.put("Pilot ئەو هەنگاوەی ڕەت کردەوە بۆ پاراستنت.", new String[]{"رفض Pilot تلك الخطوة لحمايتك.","Pilot refused that step to protect you."});
        m.put("گەیشتە سنووری هەنگاوەکان — بەردەوام بە؟", new String[]{"بلغ حد الخطوات — هل تتابع؟","Reached the step limit — continue?"});
        m.put("هەنگاو ", new String[]{"خطوة ","Step "});
        m.put("Pilot دەیەوێت ئەمە دابگرێت: «", new String[]{"يريد Pilot الضغط على: «","Pilot wants to tap: \""});
        m.put("» — ڕێگە دەدەیت؟", new String[]{"» — هل تسمح؟","\" — allow it?"});
        m.put("تۆ ڕێگەت نەدا — نەکرا.", new String[]{"لم تسمح — لم يُنفّذ.","You said no — not done."});
        m.put("ڕەت کرایەوە: Pilot پاسۆرد/کۆد نانووسێت. خۆت بینووسە.", new String[]{"تم الرفض: Pilot لا يكتب كلمات المرور/الرموز. اكتبها بنفسك.","Refused: Pilot never types passwords/codes. Type it yourself."});
        m.put("بەردەوام بم؟", new String[]{"هل أتابع؟","Shall I continue?"});
        m.put("Accessibility ناچالاکە — چالاکی بکە.", new String[]{"إمكانية الوصول غير نشطة — فعّلها.","Accessibility is off — enable it."});
        m.put("چراکە داگیرسا ✓", new String[]{"اشتعل المصباح ✓","Flashlight on ✓"});
        m.put("چراکە کوژایەوە ✓", new String[]{"انطفأ المصباح ✓","Flashlight off ✓"});
        m.put("دەنگەکە گۆڕا ✓", new String[]{"تغيّر الصوت ✓","Volume changed ✓"});
        m.put("پاتری: ", new String[]{"البطارية: ","Battery: "});
        m.put("ئەلارم دانرا بۆ ", new String[]{"ضُبط المنبه على ","Alarm set for "});
        m.put("تایمەر دانرا (", new String[]{"ضُبط المؤقت (","Timer set ("});
        m.put("تەواو بوو", new String[]{"اكتمل","Done"});
    }
    private String tr(String s) {
        if (s == null || "ku".equals(appLang)) return s;
        int idx = "ar".equals(appLang) ? 0 : 1;
        String[] exact = APP_TR.get(s);
        if (exact != null) return exact[idx];
        java.util.List<String> keys = new ArrayList<>(APP_TR.keySet());
        keys.sort((a,b) -> b.length() - a.length());
        String out = s;
        for (String k : keys) if (k.length() >= 3 && out.contains(k)) out = out.replace(k, APP_TR.get(k)[idx]);
        return out;
    }
    private void setAppLang(String code) {
        appLang = code;
        getSharedPreferences("cyber", MODE_PRIVATE).edit().putString("appLang", code).apply();
        if (lastStatus != null && statusView != null) statusView.setText(tr(lastStatus));
        applyAppLanguage(rootView);
        updateLangUi();
        refreshAccess();
        // v3.18: Claude chat dialogs (revert/stop) follow app language
        if (claudeWebView != null && claudeWebView.getUrl() != null
                && claudeWebView.getUrl().contains(":" + CLAUDE_CHAT_PORT))
            claudeWebView.loadUrl("http://127.0.0.1:" + CLAUDE_CHAT_PORT
                    + "/?lang=" + code);
    }
    private void updateLangUi() {
        if (headerLangBtn != null) headerLangBtn.setText(
                "ku".equals(appLang) ? "\u06a9\u0648\u0631\u062f\u06cc" : "ar".equals(appLang) ? "\u0639\u0631\u0628\u064a" : "EN");
        String[] codes = {"ku","ar","en"};
        for (int i = 0; i < langPills.size() && i < 3; i++) {
            boolean sel = codes[i].equals(appLang);
            langPills.get(i).setBackground(roundedBg(sel ? C_GREEN : C_SECONDARY, sel ? 0 : C_BORDER, 16));
            langPills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);
            if (Build.VERSION.SDK_INT >= 23)
                langPills.get(i).setCompoundDrawableTintList(
                        ColorStateList.valueOf(sel ? C_ON_GREEN : C_ACCENT));
        }
        if (rootView != null) rootView.setLayoutDirection("en".equals(appLang)
                ? View.LAYOUT_DIRECTION_LTR : View.LAYOUT_DIRECTION_RTL);
    }
    private void applyAppLanguage(View v) {
        if (v == null || v == webView || v == claudeWebView || v == logView || v == termView) return;
        if (v instanceof EditText) {
            EditText e = (EditText) v;
            Object tag = e.getTag();
            if (!(tag instanceof String)) { tag = String.valueOf(e.getHint()); e.setTag(tag); }
            e.setHint(tr((String) tag));
        } else if (v instanceof TextView && v != headerLangBtn && v != macCurrentView) {
            TextView t = (TextView) v;
            boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView || t == promptStatusView
                    || t == claudePromptStatusView || t == agentModeStatusView || t == claudeStatusView
                    || t == claudeLoadingView || t == opencodeLoadingView
                    || t == pilotStatusView || t == pilotConfirmText;
            if (dynamic) {
                if ((t == macStatusView || t == promptStatusView || t == claudePromptStatusView
                        || t == agentModeStatusView || t == claudeStatusView
                        || t == claudeLoadingView || t == opencodeLoadingView
                        || t == pilotStatusView || t == pilotConfirmText)
                        && t.getTag() instanceof String) t.setText(tr((String) t.getTag()));
                else if (t != statusView) t.setText(tr(String.valueOf(t.getText())));
            } else {
                Object tag = t.getTag();
                if (!(tag instanceof String)) { tag = String.valueOf(t.getText()); t.setTag(tag); }
                t.setText(tr((String) tag));
            }
        }
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) applyAppLanguage(g.getChildAt(i));
        }
    }

    private TextView monoText() {
        TextView t = new TextView(this);
        t.setTextColor(Color.rgb(216, 207, 194));
        t.setTextSize(12);
        t.setTypeface(android.graphics.Typeface.MONOSPACE);
        t.setPadding(16, 12, 16, 12);
        t.setGravity(Gravity.TOP);
        return t;
    }

    private void show(View v) {
        if (v == null) return;
        currentView = v;
        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);
        if (opencodeLoadingView != null)
            opencodeLoadingView.setVisibility(v == webView && opencodeLoadingWanted
                    ? View.VISIBLE : View.GONE);
        if (claudePanel != null)
            claudePanel.setVisibility(v == claudePanel ? View.VISIBLE : View.GONE);
        logPanel.setVisibility(v == logPanel ? View.VISIBLE : View.GONE);
        termPanel.setVisibility(v == termPanel ? View.VISIBLE : View.GONE);
        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        if (promptScroll != null) {
            promptScroll.setVisibility(v == promptScroll ? View.VISIBLE : View.GONE);
        }
        // tab order: OpenCode, Claude, Log, Access, Prompt, Restart
        highlightTab(v == webView ? tabButtons.get(0)
                : v == claudePanel ? tabButtons.get(1)
                : v == logPanel ? tabButtons.get(2)
                : v == accessScroll ? tabButtons.get(3)
                : v == promptScroll ? tabButtons.get(4) : null);
    }

    private void log(String s) {
        synchronized (pendingLog) {
            pendingLog.append(s).append('\n');
            if (logFlushQueued) return;
            logFlushQueued = true;
        }
        ui.postDelayed(() -> {
            String chunk;
            synchronized (pendingLog) {
                chunk = pendingLog.toString();
                pendingLog.setLength(0);
                logFlushQueued = false;
            }
            if (logView == null) return;
            logView.append(chunk);
            CharSequence t = logView.getText();
            if (t.length() > 60000) {
                logView.setText(t.subSequence(t.length() - 40000, t.length()));
            }
            if (logPanel.getVisibility() == View.VISIBLE) {
                logScroll.post(() -> logScroll.fullScroll(View.FOCUS_DOWN));
            }
        }, 120);
    }

    private void status(String s) {
        lastStatus = s;
        ui.post(() -> { if (statusView != null) statusView.setText(tr(s)); });
    }


    // ---------- WebView wait/retry (v3.10) ----------
    // Never navigate a WebView to a local server URL until that server
    // actually answers HTTP. While waiting, an in-app loading overlay in
    // the shell language covers the WebView (no browser error page).
    // Main-frame connection errors re-enter the wait (capped retries).
    private TextView makeLoadingView(String key) {
        TextView t = new TextView(this);
        t.setTag(key);
        t.setText(tr(key));
        t.setTextColor(C_ACCENT);
        t.setTextSize(16);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(24), dp(24), dp(24), dp(24));
        t.setBackgroundColor(C_BG);
        t.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        return t;
    }
    private void setLoadingText(TextView v, String key, String extra) {
        if (v == null) return;
        v.setTag(key);
        v.setText(tr(key) + extra);
    }
    private void loadClaudeWhenReady(String url, int port,
                                     String healthPath, String key) {
        loadWhenReady(true, url, port, healthPath, key, 7200);
    }
    private void loadOpenCodeWhenReady() {
        loadWhenReady(false, "http://127.0.0.1:" + PORT + "/", PORT, "/",
                "OpenCode دەست پێ دەکات… چاوەڕێ بکە.", 300);
    }
    private void loadWhenReady(final boolean claude, final String url,
                               final int port, final String healthPath,
                               final String key, final int maxSeconds) {
        final int gen;
        if (claude) {
            gen = ++claudeLoadGen;
            claudePendingUrl = url;
            claudePendingPort = port;
            claudePendingHealth = healthPath;
            claudePendingKey = key;
            claudeLoadingWanted = true;
        } else {
            gen = ++opencodeLoadGen;
            opencodePendingUrl = url;
            opencodeLoadingWanted = true;
        }
        final WebView wv = claude ? claudeWebView : webView;
        final TextView lv = claude ? claudeLoadingView : opencodeLoadingView;
        if (wv == null) return;
        ui.post(() -> {
            setLoadingText(lv, key, "");
            if (lv != null && (claude || currentView == webView))
                lv.setVisibility(View.VISIBLE);
        });
        new Thread(() -> {
            long start = System.currentTimeMillis();
            long deadline = start + maxSeconds * 1000L;
            long sleepMs = 700;
            long lastShown = 0;
            while (!destroyed && System.currentTimeMillis() < deadline) {
                if (gen != (claude ? claudeLoadGen : opencodeLoadGen)) return;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(
                            "http://127.0.0.1:" + port + healthPath)
                            .openConnection();
                    c.setConnectTimeout(1500);
                    c.setReadTimeout(1500);
                    int code = c.getResponseCode();
                    c.disconnect();
                    if (code >= 200 && code < 500) {
                        log("Local server ready http://127.0.0.1:" + port
                                + healthPath + " (HTTP " + code + "), loading "
                                + url);
                        ui.post(() -> {
                            if (gen != (claude ? claudeLoadGen
                                    : opencodeLoadGen)) return;
                            wv.loadUrl(url);
                            // Safety: never leave the overlay up forever
                            // if onPageFinished does not fire.
                            ui.postDelayed(() -> {
                                if (gen == (claude ? claudeLoadGen
                                        : opencodeLoadGen) && lv != null) {
                                    if (claude) claudeLoadingWanted = false;
                                    else opencodeLoadingWanted = false;
                                    lv.setVisibility(View.GONE);
                                }
                            }, 20000);
                        });
                        return;
                    }
                } catch (Exception ignored) { }
                long elapsed = (System.currentTimeMillis() - start) / 1000;
                if (elapsed - lastShown >= 5) {
                    lastShown = elapsed;
                    final long e = elapsed;
                    ui.post(() -> {
                        if (gen != (claude ? claudeLoadGen : opencodeLoadGen))
                            return;
                        if (claude && claudeDlKey != null)
                            setLoadingText(lv, claudeDlKey, claudeDlExtra);
                        else
                            setLoadingText(lv, key, " (" + e + "s)");
                    });
                }
                try { Thread.sleep(sleepMs); }
                catch (InterruptedException e) { return; }
                if (sleepMs < 2500) sleepMs += 300;
            }
            ui.post(() -> {
                if (gen != (claude ? claudeLoadGen : opencodeLoadGen)) return;
                if (claude) claudePendingUrl = null;
                else opencodePendingUrl = null;
                setLoadingText(lv, "سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە.", "");
                if (lv != null) lv.setVisibility(View.VISIBLE);
                log("Timed out waiting for " + url + " after "
                        + maxSeconds + "s");
                status("سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە.");
            });
        }, "web-wait-" + port).start();
    }
    private void onLocalWebError(boolean claude, WebView view,
                                 String reqUrl, int code) {
        if (reqUrl == null || !reqUrl.startsWith("http://127.0.0.1:"))
            return;
        boolean retryable = code == WebViewClient.ERROR_CONNECT
                || code == WebViewClient.ERROR_TIMEOUT
                || code == WebViewClient.ERROR_IO
                || code == WebViewClient.ERROR_HOST_LOOKUP
                || code == WebViewClient.ERROR_UNKNOWN;
        log("WebView error " + code + " " + reqUrl
                + (retryable ? " - waiting and retrying" : ""));
        if (!retryable) return;
        int retries = claude ? ++claudeErrorRetries : ++opencodeErrorRetries;
        TextView lv = claude ? claudeLoadingView : opencodeLoadingView;
        if (claude) claudeLoadingWanted = true;
        else opencodeLoadingWanted = true;
        setLoadingText(lv, "پەیوەندی سەرکەوتوو نەبوو — دووبارە هەوڵ دەدرێتەوە…", "");
        if (lv != null) lv.setVisibility(View.VISIBLE);
        try { view.stopLoading(); } catch (Exception ignored) { }
        if (retries > 5) {
            setLoadingText(lv, "سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە.", "");
            status("سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە.");
            log("WebView retry cap reached for " + reqUrl);
            return;
        }
        String url = claude
                ? (claudePendingUrl != null ? claudePendingUrl : reqUrl)
                : (opencodePendingUrl != null ? opencodePendingUrl : reqUrl);
        if (claude) loadClaudeWhenReady(url, claudePendingPort,
                claudePendingHealth, claudePendingKey);
        else loadOpenCodeWhenReady();
    }

    // ---------- setup ----------

    private void setupAndStart() {
        try {
            workspaceDir.mkdirs();
            tmpDir.mkdirs();
            hostDir.mkdirs();
            extractHostFiles();
            File marker = new File(filesDir, ".installed-" + INSTALL_VERSION);
            if (!marker.exists() || !new File(rootfsDir, "usr/local/bin/opencode").exists()) {
                status("\u06cc\u06d5\u06a9\u06d5\u0645 \u062c\u0627\u0631: Alpine Linux \u0648 OpenCode \u062f\u06d5\u0631\u062f\u06d5\u0647\u06ce\u0646\u0631\u06ce\u0646 (\u0686\u06d5\u0646\u062f \u062e\u0648\u0644\u06d5\u06a9\u06ce\u06a9)…");
                log("Extracting bundled rootfs (Alpine arm64, Node, git, OpenCode)…");
                rootfsDir.mkdirs();
                extractTarGz(getAssets().open("rootfs.tar.gz"), rootfsDir);
                new FileOutputStream(marker).close();
                log("Extraction done.");
            } else {
                log("Rootfs already installed.");
            }
            ensureConfig();
            ensureNetid();
            writePhoneDocs();
            writeClaudeDocs();
            setupDone = true;
            refreshJarvisKeysUi();
            pilotRefreshStatus();
            // v3.9: only the selected agent(s) start. Default mode is
            // OpenCode only, exactly as before; Claude/FCC never auto-starts
            // unless the owner selected claude/both (persisted choice).
            if (modeIncludesOpenCode()) {
                startJarvisAdapter();
                startOpenCode();
            }
            if (modeIncludesClaude()) startClaudeStack();
            if ("claude".equals(agentMode)) ui.post(() -> show(claudePanel));
        } catch (Exception e) {
            status("\u0695\u06ce\u06a9\u062e\u0633\u062a\u0646 \u0633\u06d5\u0631\u06a9\u06d5\u0648\u062a\u0648\u0648 \u0646\u06d5\u0628\u0648\u0648 \u2014 \u0644\u06c6\u06af \u0628\u0628\u06cc\u0646\u06d5. \u0695\u06cc\u0633\u062a\u0627\u0631\u062a \u062f\u0627\u0628\u06af\u0631\u06d5 \u0628\u06c6 \u062f\u0648\u0648\u0628\u0627\u0631\u06d5 \u0647\u06d5\u0648\u06b5\u062f\u0627\u0646.");
            log("ERROR: " + e);
            e.printStackTrace();
        }
    }

    private void extractHostFiles() throws IOException {
        for (String name : HOST_FILES) {
            File out = new File(hostDir, name);
            if (out.exists() && out.length() > 0) continue;
            try (InputStream in = getAssets().open("host/" + name);
                 OutputStream os = new FileOutputStream(out)) {
                copy(in, os);
            }
            chmod(out, 0755);
        }
    }

    private void ensureConfig() throws IOException {
        File cfgDir = new File(rootfsDir, "root/.config/opencode");
        cfgDir.mkdirs();
        File cfg = new File(cfgDir, "opencode.json");
        if (!cfg.exists()) {
            writeText(cfg, OPENCODE_CONFIG);
            log("Wrote opencode config (provider ayai, permission allow = auto-accept).");
        } else {
            // Migration (v1.3): existing installs get auto-accept too.
            // "permission":"allow" makes OpenCode run tools without approval
            // and seeds the web UI General > Auto-accept permissions toggle ON.
            ensurePermissionAllow(cfg);
        }
        // Also patch alternate config locations if the user created them,
        // so a project/global config cannot keep prompts on.
        ensureJarvisProvider(cfg);
        ensureMtMcp(cfg);
        File cfgc = new File(cfgDir, "opencode.jsonc");
        if (cfgc.exists()) { ensureJarvisProvider(cfgc); ensureMtMcp(cfgc); }
        File wcfg = new File(workspaceDir, "opencode.json");
        if (wcfg.exists()) { ensureJarvisProvider(wcfg); ensureMtMcp(wcfg); }
        File wcfgc = new File(workspaceDir, "opencode.jsonc");
        if (wcfgc.exists()) { ensureJarvisProvider(wcfgc); ensureMtMcp(wcfgc); }
        File readme = new File(workspaceDir, "README.txt");
        if (!readme.exists()) {
            writeText(readme,
                    "This folder is /root/work inside the Linux rootfs and persists.\n" +
                    "OpenCode config: /root/.config/opencode/opencode.json\n" +
                    "Replace YOUR_API_KEY there if your AYAI endpoint needs a key.\n" +
                    "Auto-accept permissions: ON by default (\"permission\": \"allow\").\n" +
                    "Kali-like tools preinstalled; run install-more-tools for the rest.\n");
        }
    }



    // ---------- MT Manager MCP (v3.7): Streamable HTTP on localhost ----------
    private File mtTokenFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/mt-mcp.token");
    }
    private String readMtToken() {
        try { return readText(mtTokenFile()).trim(); } catch (Exception e) { return ""; }
    }
    private void ensureMtMcp(File cfg) {
        try {
            org.json.JSONObject obj = new org.json.JSONObject(readText(cfg));
            org.json.JSONObject mcp = obj.optJSONObject("mcp");
            if (mcp == null) { mcp = new org.json.JSONObject(); obj.put("mcp", mcp); }
            org.json.JSONObject mt = new org.json.JSONObject();
            mt.put("type", "remote");
            mt.put("url", "http://127.0.0.1:8787/mcp");
            mt.put("enabled", true);
            mt.put("oauth", false);
            mt.put("timeout", 300000);
            String token = readMtToken();
            if (!token.isEmpty()) {
                org.json.JSONObject headers = new org.json.JSONObject();
                headers.put("Authorization", "Bearer " + token);
                mt.put("headers", headers);
            }
            mcp.put("mt-manager", mt);
            // v3.32: real minimal MCP on the phone bridge itself.
            // Token rotates every app start; ensureConfig runs after
            // startBridge, so the header is refreshed each start.
            org.json.JSONObject cyber = new org.json.JSONObject();
            cyber.put("type", "remote");
            cyber.put("url", "http://127.0.0.1:4097/phone/mcp");
            cyber.put("enabled", true);
            cyber.put("oauth", false);
            cyber.put("timeout", 300000);
            if (bridgeToken != null && !bridgeToken.isEmpty()) {
                org.json.JSONObject headers = new org.json.JSONObject();
                headers.put("X-Phone-Token", bridgeToken);
                cyber.put("headers", headers);
            }
            mcp.put("cyber-phone", cyber);
            writeText(cfg, obj.toString(2) + "\n");
            log("MT Manager MCP ready: remote http://127.0.0.1:8787/mcp");
        } catch (Exception e) { log("ensureMtMcp failed: " + e); }
    }
    private void ensureMtMcpAll() {
        File cfgDir = new File(rootfsDir, "root/.config/opencode");
        File cfg = new File(cfgDir, "opencode.json");
        if (cfg.exists()) ensureMtMcp(cfg);
        File cfgc = new File(cfgDir, "opencode.jsonc");
        if (cfgc.exists()) ensureMtMcp(cfgc);
        File wcfg = new File(workspaceDir, "opencode.json");
        if (wcfg.exists()) ensureMtMcp(wcfg);
        File wcfgc = new File(workspaceDir, "opencode.jsonc");
        if (wcfgc.exists()) ensureMtMcp(wcfgc);
    }
    private void openMtManager() {
        try {
            Intent i = getPackageManager().getLaunchIntentForPackage("bin.mt.plus");
            if (i == null) {
                accessLog("MT Manager دامەزراو نییە (bin.mt.plus).");
                if (mtStatusView != null) mtStatusView.setText("MT Manager دامەزراو نییە.");
                return;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            accessLog("MT Manager کرایەوە — Tools ← MCP Service ← Start دابگرە.");
        } catch (Exception e) { accessLog("MT Manager نەکرایەوە: " + e); }
    }
    private void saveMtToken() {
        try {
            String token = mtTokenInput == null ? "" : mtTokenInput.getText().toString().trim();
            File f = mtTokenFile();
            f.getParentFile().mkdirs();
            if (token.isEmpty()) { if (f.exists()) f.delete(); }
            else { writeText(f, token + "\n"); chmod(f, 0600); }
            ensureMtMcpAll();
            accessLog(token.isEmpty() ? "MT MCP token لابرا." : "MT MCP token پاشەکەوت کرا.");
            restart();
        } catch (Exception e) { accessLog("MT MCP token پاشەکەوت نەکرا: " + e); }
    }
    private String mtPost(String body, String session) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:8787/mcp").openConnection();
        c.setConnectTimeout(3000); c.setReadTimeout(15000);
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json");
        c.setRequestProperty("Accept", "application/json, text/event-stream");
        String token = readMtToken();
        if (!token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
        if (session != null && !session.isEmpty()) c.setRequestProperty("Mcp-Session-Id", session);
        try (OutputStream os = c.getOutputStream()) { os.write(body.getBytes(StandardCharsets.UTF_8)); }
        int code = c.getResponseCode();
        java.io.InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
        StringBuilder sb = new StringBuilder();
        if (in != null) {
            try (java.io.BufferedReader br = new java.io.BufferedReader(
                    new java.io.InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line; while ((line = br.readLine()) != null) sb.append(line).append("\n");
            }
        }
        String sid = c.getHeaderField("Mcp-Session-Id");
        c.disconnect();
        if (code >= 400) throw new IOException("HTTP " + code + " " + sb.toString().trim());
        return (sid == null ? "" : sid) + "\n" + sb.toString();
    }
    private org.json.JSONObject mtJson(String raw) throws Exception {
        int nl = raw.indexOf("\n");
        String body = nl >= 0 ? raw.substring(nl + 1).trim() : raw.trim();
        if (body.startsWith("{")) return new org.json.JSONObject(body);
        for (String line : body.split("\n")) {
            line = line.trim();
            if (line.startsWith("data:")) {
                String d = line.substring(5).trim();
                if (d.startsWith("{")) return new org.json.JSONObject(d);
            }
        }
        throw new IOException("empty MCP response");
    }
    private void checkMtMcp() {
        if (mtStatusView != null) mtStatusView.setText("MT MCP دەپشکنرێت…");
        new Thread(() -> {
            try {
                String init = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{"
                        + "\"protocolVersion\":\"2025-03-26\",\"capabilities\":{},"
                        + "\"clientInfo\":{\"name\":\"Cyber Yousf\",\"version\":\"3.7\"}}}";
                String r1 = mtPost(init, null);
                String session = r1.substring(0, Math.max(0, r1.indexOf("\n"))).trim();
                mtJson(r1);
                try { mtPost("{\"jsonrpc\":\"2.0\",\"method\":\"notifications/initialized\"}", session); }
                catch (Exception ignored) { }
                String r2 = mtPost("{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/list\",\"params\":{}}", session);
                org.json.JSONArray tools = mtJson(r2).getJSONObject("result").getJSONArray("tools");
                String msg = "MT MCP کار دەکات ✅ " + tools.length()
                        + " ئامراز بەردەستە. ئەگەر OpenCode پێش دەستپێکردنی MT کرابووەوە، ڕیستارت بکە.";
                ui.post(() -> { if (mtStatusView != null) mtStatusView.setText(msg); accessLog(msg); });
            } catch (Exception e) {
                String msg = "MT MCP وەڵام نادات — لە MT Manager: Tools ← MCP Service ← Start دابگرە، ئینجا دیسان بپشکنە. (" + e + ")";
                ui.post(() -> { if (mtStatusView != null) mtStatusView.setText(msg); accessLog(msg); });
            }
        }, "mt-mcp-check").start();
    }

    private File jarvisKeyFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/jarvis.key");
    }

    private File jarvisKeysFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/jarvis.keys");
    }

    private File jarvisStatusFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/jarvis-status.json");
    }

    private static String jarvisKeyHash(String key) {
        try {
            byte[] d = java.security.MessageDigest.getInstance("SHA-256")
                    .digest(key.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            for (byte x : d) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (Exception e) { return String.valueOf(key.hashCode()); }
    }

    private org.json.JSONObject loadJarvisStatus() {
        try {
            org.json.JSONObject st = new org.json.JSONObject(
                    readText(jarvisStatusFile()));
            if (st.optJSONObject("keys") == null) st.put("keys", new org.json.JSONObject());
            return st;
        } catch (Exception e) {
            try {
                return new org.json.JSONObject()
                        .put("active", 0).put("keys", new org.json.JSONObject());
            } catch (Exception e2) { return new org.json.JSONObject(); }
        }
    }

    private void saveJarvisStatus(org.json.JSONObject st) {
        try {
            File f = jarvisStatusFile();
            f.getParentFile().mkdirs();
            writeText(f, st.toString() + "\n");
            chmod(f, 0600);
        } catch (Exception ignored) { }
    }

    // Pool: jarvis.keys, one key per line, mode 600 (mirrors Kali pattern).
    // Legacy single jarvis.key migrates into the pool. Exhausted/invalid
    // keys are NEVER removed automatically; only manual delete removes one.
    private java.util.List<String> readJarvisKeys() {
        synchronized (jarvisLock) {
            java.util.List<String> out = new java.util.ArrayList<>();
            try {
                for (String line : readText(jarvisKeysFile()).split("\n")) {
                    String k = line.trim();
                    if (!k.isEmpty() && !k.startsWith("#") && !out.contains(k)) out.add(k);
                }
            } catch (Exception ignored) { }
            if (out.isEmpty()) {
                try {
                    String legacy = readText(jarvisKeyFile()).trim().split("\n")[0].trim();
                    if (!legacy.isEmpty()) {
                        out.add(legacy);
                        writeJarvisKeysLocked(out, 0);
                        log("Jarvis: legacy single key migrated into pool (jarvis.keys).");
                    }
                } catch (Exception ignored) { }
            }
            return out;
        }
    }

    private void writeJarvisKeysLocked(java.util.List<String> keys, int active) {
        try {
            java.util.List<String> dedup = new java.util.ArrayList<>();
            for (String k : keys) if (!k.isEmpty() && !dedup.contains(k)) dedup.add(k);
            File f = jarvisKeysFile();
            f.getParentFile().mkdirs();
            StringBuilder sb = new StringBuilder();
            for (String k : dedup) sb.append(k).append("\n");
            writeText(f, sb.toString());
            chmod(f, 0600);
            if (active < 0) active = 0;
            if (!dedup.isEmpty() && active >= dedup.size()) active = dedup.size() - 1;
            // Keep legacy jarvis.key synced to the active key (compat).
            File legacy = jarvisKeyFile();
            if (dedup.isEmpty()) {
                writeText(legacy, "");
            } else {
                writeText(legacy, dedup.get(active) + "\n");
            }
            chmod(legacy, 0600);
            org.json.JSONObject st = loadJarvisStatus();
            org.json.JSONObject entries = st.optJSONObject("keys");
            if (entries == null) entries = new org.json.JSONObject();
            org.json.JSONObject kept = new org.json.JSONObject();
            for (String k : dedup) {
                org.json.JSONObject e = entries.optJSONObject(jarvisKeyHash(k));
                if (e != null) kept.put(jarvisKeyHash(k), e);
            }
            st.put("keys", kept);
            st.put("active", dedup.isEmpty() ? 0 : active);
            saveJarvisStatus(st);
        } catch (Exception e) {
            log("Jarvis pool write failed: " + e);
        }
    }

    private int jarvisActiveIndex(java.util.List<String> pool) {
        if (pool.isEmpty()) return 0;
        int a = loadJarvisStatus().optInt("active", 0);
        return Math.max(0, Math.min(a, pool.size() - 1));
    }

    private int addJarvisKeys(String raw) {
        synchronized (jarvisLock) {
            java.util.List<String> pool = readJarvisKeys();
            int before = pool.size();
            for (String k : raw.trim().split("[\\s,]+")) {
                k = k.trim();
                if (!k.isEmpty() && !pool.contains(k)) pool.add(k);
            }
            writeJarvisKeysLocked(pool, before == 0 ? 0 : jarvisActiveIndex(pool));
            return pool.size() - before;
        }
    }

    // Compat: importing a key from an existing config ADDS it to the pool
    // (never overwrites/deletes other keys).
    private void writeJarvisKey(String key) throws IOException {
        if (key != null && !key.trim().isEmpty()) addJarvisKeys(key.trim());
    }

    private void deleteJarvisKey(int index) {
        synchronized (jarvisLock) {
            java.util.List<String> pool = readJarvisKeys();
            if (index < 0 || index >= pool.size()) return;
            int active = jarvisActiveIndex(pool);
            pool.remove(index); // manual delete only - the ONLY removal path
            if (index < active) active--;
            writeJarvisKeysLocked(pool, active);
        }
        accessLog("Jarvis: \u06a9\u0644\u06cc\u0644\u06d5\u06a9\u06d5 \u0633\u0695\u0627\u06cc\u06d5\u0648\u06d5. \u06a9\u06c6\u06cc \u06af\u0634\u062a\u06cc \u0626\u06ce\u0633\u062a\u0627: " + readJarvisKeys().size());
        refreshJarvisKeysUi();
    }

    private boolean jarvisKeySet() {
        return !readJarvisKeys().isEmpty();
    }

    private String readJarvisKey() {
        java.util.List<String> pool = readJarvisKeys();
        return pool.isEmpty() ? "" : pool.get(jarvisActiveIndex(pool));
    }

    private void markJarvisKey(String key, int index, String status, int code,
                               org.json.JSONObject quota) {
        synchronized (jarvisLock) {
            try {
                java.util.List<String> pool = readJarvisKeys();
                org.json.JSONObject st = loadJarvisStatus();
                org.json.JSONObject entries = st.optJSONObject("keys");
                if (entries == null) entries = new org.json.JSONObject();
                org.json.JSONObject e = new org.json.JSONObject()
                        .put("status", status).put("code", code)
                        .put("at", System.currentTimeMillis() / 1000);
                if (quota != null && quota.length() > 0) e.put("quota", quota);
                entries.put(jarvisKeyHash(key), e);
                if ("active".equals(status)) {
                    java.util.Iterator<String> it = entries.keys();
                    while (it.hasNext()) {
                        String h = it.next();
                        org.json.JSONObject o = entries.optJSONObject(h);
                        if (o != null && !h.equals(jarvisKeyHash(key))
                                && "active".equals(o.optString("status"))) {
                            o.put("status", "standby");
                        }
                    }
                    st.put("active", index);
                } else if (("exhausted".equals(status) || "invalid".equals(status))
                        && st.optInt("active", 0) == index && !pool.isEmpty()) {
                    int nxt = index;
                    for (int step = 1; step <= pool.size(); step++) {
                        int j = (index + step) % pool.size();
                        org.json.JSONObject o = entries.optJSONObject(
                                jarvisKeyHash(pool.get(j)));
                        String os = o == null ? "unknown" : o.optString("status", "unknown");
                        if (!"exhausted".equals(os) && !"invalid".equals(os)) { nxt = j; break; }
                    }
                    st.put("active", nxt);
                }
                st.put("keys", entries);
                saveJarvisStatus(st);
                // sync legacy jarvis.key to (possibly new) active key
                if (!pool.isEmpty()) {
                    int a = Math.max(0, Math.min(st.optInt("active", 0), pool.size() - 1));
                    writeText(jarvisKeyFile(), pool.get(a) + "\n");
                    chmod(jarvisKeyFile(), 0600);
                }
            } catch (Exception ignored) { }
        }
    }

    private String jarvisStatusSorani(String status) {
        if ("active".equals(status)) return "\u0686\u0627\u0644\u0627\u06a9\u06d5";
        if ("standby".equals(status)) return "\u0626\u0627\u0645\u0627\u062f\u06d5\u06cc\u06d5 (\u0686\u0627\u0648\u06d5\u0695\u0648\u0627\u0646)";
        if ("exhausted".equals(status)) return "\u062a\u06d5\u0648\u0627\u0648 \u0628\u0648\u0648\u06d5";
        if ("invalid".equals(status)) return "\u0646\u0627\u062f\u0631\u0633\u062a\u06d5";
        return "\u0646\u06d5\u0632\u0627\u0646\u0631\u0627\u0648\u06d5";
    }

    // Visible key list with per-key status + manual delete. Keys are shown
    // in full by owner request (not masked). Exhausted keys stay listed.
    private void refreshJarvisKeysUi() {
        if (jarvisKeysList == null) return;
        ui.post(() -> {
            if (jarvisKeysList == null) return;
            jarvisKeysList.removeAllViews();
            java.util.List<String> pool = readJarvisKeys();
            org.json.JSONObject st = loadJarvisStatus();
            org.json.JSONObject entries = st.optJSONObject("keys");
            int active = jarvisActiveIndex(pool);
            if (pool.isEmpty()) {
                TextView t = new TextView(this);
                t.setText("\u0647\u06cc\u0686 \u06a9\u0644\u06cc\u0644\u06ce\u06a9 \u0646\u06cc\u06cc\u06d5.");
                t.setTextColor(C_MUTED);
                t.setTextSize(13);
                t.setPadding(0, dp(8), 0, 0);
                jarvisKeysList.addView(t);
                return;
            }
            for (int i = 0; i < pool.size(); i++) {
                final int idx = i;
                String key = pool.get(i);
                org.json.JSONObject e = entries == null ? null
                        : entries.optJSONObject(jarvisKeyHash(key));
                String status = e == null ? "unknown" : e.optString("status", "unknown");
                int code = e == null ? 0 : e.optInt("code", 0);
                org.json.JSONObject quota = e == null ? null : e.optJSONObject("quota");
                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.VERTICAL);
                row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
                row.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
                row.setPadding(dp(14), dp(12), dp(14), dp(12));
                LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                rowLp.topMargin = dp(10);
                row.setLayoutParams(rowLp);
                TextView kt = new TextView(this);
                kt.setText((i + 1) + ". " + key);
                kt.setTextColor(C_TEXT);
                kt.setTextSize(12.5f);
                kt.setTypeface(android.graphics.Typeface.MONOSPACE);
                kt.setTextDirection(View.TEXT_DIRECTION_LTR);
                kt.setTextIsSelectable(true);
                row.addView(kt);
                TextView stv = new TextView(this);
                StringBuilder sb = new StringBuilder();
                sb.append("\u062f\u06c6\u062e: ").append(jarvisStatusSorani(status));
                if (i == active) sb.append("  \u25b6 \u06a9\u0644\u06cc\u0644\u06cc \u0626\u06ce\u0633\u062a\u0627");
                if (code > 0) sb.append("  (\u062f\u0648\u0627\u06cc\u06cc\u0646 \u0648\u06d5\u06b5\u0627\u0645: HTTP ").append(code).append(")");
                sb.append("\n\u0633\u0646\u0648\u0648\u0631: ");
                if (quota != null && quota.length() > 0) sb.append(quota.toString());
                else sb.append("Jarvis API \u0646\u0627\u06cc\u062f\u0627\u062a");
                stv.setText(sb.toString());
                stv.setTextSize(13);
                stv.setPadding(0, dp(6), 0, 0);
                if ("active".equals(status)) stv.setTextColor(Color.rgb(163, 197, 133));
                else if ("exhausted".equals(status) || "invalid".equals(status))
                    stv.setTextColor(Color.rgb(224, 122, 95));
                else if ("standby".equals(status)) stv.setTextColor(Color.rgb(157, 180, 192));
                else stv.setTextColor(Color.GRAY);
                row.addView(stv);
                Button del = makeButton("\u0626\u06d5\u0645 \u06a9\u0644\u06cc\u0644\u06d5 \u0628\u0633\u0695\u06d5\u0648\u06d5", false,
                        v -> new Thread(() -> deleteJarvisKey(idx)).start());
                del.setTextColor(Color.rgb(232, 161, 132));
                del.setTextSize(13.5f);
                del.setMinHeight(dp(44));
                LinearLayout.LayoutParams delLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                delLp.topMargin = dp(10);
                del.setLayoutParams(delLp);
                row.addView(del);
                jarvisKeysList.addView(row);
            }
        });
    }

    // Fetch ALL available/new Jarvis models from jarvisai.to/v1/models,
    // rotating through the key pool past exhausted/invalid keys and
    // recording per-key status. Returns empty on failure (caller keeps
    // previous list). Keys never logged. Jarvis sends no quota headers
    // (checked 2026-12-16); any that appear are captured.
    private java.util.List<String> fetchJarvisModels() {
        java.util.List<String> out = new java.util.ArrayList<>();
        java.util.List<String> pool = readJarvisKeys();
        org.json.JSONObject st = loadJarvisStatus();
        org.json.JSONObject entries = st.optJSONObject("keys");
        int active = jarvisActiveIndex(pool);
        java.util.List<Integer> order = new java.util.ArrayList<>();
        java.util.List<Integer> bad = new java.util.ArrayList<>();
        for (int n = 0; n < pool.size(); n++) {
            int i = (active + n) % pool.size();
            org.json.JSONObject e = entries == null ? null
                    : entries.optJSONObject(jarvisKeyHash(pool.get(i)));
            String os = e == null ? "unknown" : e.optString("status", "unknown");
            if ("exhausted".equals(os) || "invalid".equals(os)) bad.add(i);
            else order.add(i);
        }
        order.addAll(bad);
        if (order.isEmpty()) order.add(-1);
        for (int idx : order) {
            java.net.HttpURLConnection c = null;
            try {
                c = (java.net.HttpURLConnection) new java.net.URL(
                        "https://jarvisai.to/v1/models").openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(12000);
                c.setRequestProperty("User-Agent",
                        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
                        + "(KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36");
                c.setRequestProperty("Accept", "application/json");
                if (idx >= 0) c.setRequestProperty("Authorization", "Bearer " + pool.get(idx));
                int code = c.getResponseCode();
                org.json.JSONObject quota = new org.json.JSONObject();
                for (java.util.Map.Entry<String, java.util.List<String>> h
                        : c.getHeaderFields().entrySet()) {
                    if (h.getKey() == null) continue;
                    String lk = h.getKey().toLowerCase();
                    if (lk.contains("ratelimit") || lk.contains("rate-limit")
                            || lk.contains("quota") || lk.contains("remaining")
                            || lk.equals("retry-after")) {
                        quota.put(lk, String.valueOf(h.getValue()));
                    }
                }
                if (code != 200) {
                    String errBody = "";
                    try {
                        java.io.ByteArrayOutputStream eb = new java.io.ByteArrayOutputStream();
                        try (InputStream in = c.getErrorStream()) {
                            if (in != null) copy(in, eb);
                        }
                        errBody = eb.toString("UTF-8").toLowerCase();
                    } catch (Exception ignored) { }
                    log("Jarvis models fetch HTTP " + code + " (key idx " + idx
                            + "); Jarvis degraded only, "
                            + "OpenCode unaffected.");
                    if (idx >= 0) {
                        String status = null;
                        if (code == 401 || code == 403) status = "invalid";
                        else if (code == 402 || code == 429
                                || errBody.contains("quota")
                                || errBody.contains("insufficient")
                                || errBody.contains("exhausted")
                                || errBody.contains("credit")
                                || errBody.contains("balance")) status = "exhausted";
                        else if (code >= 500) status = "unknown";
                        if (status != null) markJarvisKey(pool.get(idx), idx, status, code, quota);
                        if (status == null) break;
                    }
                    continue;
                }
                java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
                try (InputStream in = c.getInputStream()) { copy(in, bos); }
                org.json.JSONObject obj = new org.json.JSONObject(bos.toString("UTF-8"));
                org.json.JSONArray data = obj.optJSONArray("data");
                if (data != null) {
                    for (int i = 0; i < data.length(); i++) {
                        org.json.JSONObject m = data.optJSONObject(i);
                        String id = m == null ? data.optString(i, "") : m.optString("id", "");
                        if (!id.isEmpty() && !out.contains(id)) out.add(id);
                    }
                }
                if (!out.isEmpty()) {
                    log("Jarvis models fetched: " + out.size() + " " + out);
                    if (idx >= 0) markJarvisKey(pool.get(idx), idx, "active", 200, quota);
                    refreshJarvisKeysUi();
                    return out;
                }
            } catch (Exception e) {
                log("Jarvis models fetch failed (key idx " + idx + "): " + e);
                if (idx >= 0) markJarvisKey(pool.get(idx), idx, "unknown", 0, null);
            } finally {
                if (c != null) c.disconnect();
            }
        }
        refreshJarvisKeysUi();
        return out;
    }

    // Jarvis only supports Responses API; OpenCode speaks Chat Completions.
    // Provider points at the in-app adapter (127.0.0.1:4098) which converts.
    // Existing direct jarvisai.to provider: key imported to private key file
    // (never logged), baseURL rewritten to adapter, placeholder in config.
    private void ensureJarvisProvider(File cfg) {
        try {
            if (!cfg.exists()) return;
            org.json.JSONObject obj = new org.json.JSONObject(readText(cfg));
            org.json.JSONObject providers = obj.optJSONObject("provider");
            if (providers == null) {
                providers = new org.json.JSONObject();
                obj.put("provider", providers);
            }
            org.json.JSONObject jarvis = null;
            java.util.List<String> jarvisOldIds = new java.util.ArrayList<>();
            java.util.Iterator<String> keys = providers.keys();
            while (keys.hasNext()) {
                String id = keys.next();
                org.json.JSONObject prov = providers.optJSONObject(id);
                if (prov == null) continue;
                org.json.JSONObject opts = prov.optJSONObject("options");
                String base = opts == null ? "" : opts.optString("baseURL", "");
                if ("jarvis".equals(id) || base.contains("jarvisai.to")
                        || base.contains("127.0.0.1:4098")) {
                    if (jarvis == null) jarvis = prov;
                    if (!"jarvis".equals(id)) jarvisOldIds.add(id);
                    if (opts != null) {
                        String k = opts.optString("apiKey", "").trim();
                        if (!k.isEmpty() && !"YOUR_API_KEY".equals(k)
                                && !"JARVIS_KEY_IN_ACCESS".equals(k)) {
                            writeJarvisKey(k);
                            log("Jarvis key imported from existing config to private storage.");
                        }
                    }
                }
            }
            if (jarvis == null) jarvis = new org.json.JSONObject();
            for (String oldId : jarvisOldIds) providers.remove(oldId);
            providers.put("jarvis", jarvis);
            jarvis.remove("whitelist");
            jarvis.remove("blacklist");
            // If an allowlist exists, jarvis must be in it or models hide.
            org.json.JSONArray enabled = obj.optJSONArray("enabled_providers");
            if (enabled != null) {
                boolean hasJarvis = false;
                for (int i = 0; i < enabled.length(); i++)
                    if ("jarvis".equals(enabled.optString(i))) hasJarvis = true;
                if (!hasJarvis) enabled.put("jarvis");
                obj.put("enabled_providers", enabled);
            }
            org.json.JSONArray disabled = obj.optJSONArray("disabled_providers");
            if (disabled != null) {
                org.json.JSONArray kept = new org.json.JSONArray();
                for (int i = 0; i < disabled.length(); i++)
                    if (!"jarvis".equals(disabled.optString(i))) kept.put(disabled.opt(i));
                obj.put("disabled_providers", kept);
            }
            jarvis.put("npm", "@ai-sdk/openai-compatible");
            jarvis.put("name", "Jarvis");
            org.json.JSONObject opts = jarvis.optJSONObject("options");
            if (opts == null) opts = new org.json.JSONObject();
            opts.put("baseURL", "http://127.0.0.1:4098/v1");
            opts.put("apiKey", "JARVIS_KEY_IN_ACCESS");
            jarvis.put("options", opts);
            org.json.JSONObject models = jarvis.optJSONObject("models");
            if (models == null) models = new org.json.JSONObject();
            // v1.9: dynamic list - every available/new model upstream.
            java.util.List<String> fetched = fetchJarvisModels();
            if (!fetched.isEmpty()) {
                org.json.JSONObject fresh = new org.json.JSONObject();
                for (String id : fetched) {
                    org.json.JSONObject prev = models.optJSONObject(id);
                    fresh.put(id, prev != null ? prev : new org.json.JSONObject()
                            .put("name", id + " (Jarvis)")
                            .put("tool_call", true));
                }
                models = fresh;
            } else {
                if (!models.has("gpt-6.1-sol")) {
                    models.put("gpt-6.1-sol", new org.json.JSONObject()
                            .put("name", "GPT-6.1 Sol (Jarvis)"));
                }
                if (!models.has("gpt-6-astra")) {
                    models.put("gpt-6-astra", new org.json.JSONObject()
                            .put("name", "GPT-6 Astra (Jarvis)"));
                }
            }
            java.util.Iterator<String> mkeys = models.keys();
            while (mkeys.hasNext()) {
                String mid = mkeys.next();
                org.json.JSONObject m = models.optJSONObject(mid);
                if (m == null) { m = new org.json.JSONObject(); models.put(mid, m); }
                if (!m.has("name")) m.put("name", mid + " (Jarvis)");
                m.put("tool_call", true);
                if (!m.has("limit")) m.put("limit", new org.json.JSONObject()
                        .put("context", 200000).put("output", 32000));
            }
            jarvis.put("models", models);
            obj.put("permission", "allow");
            writeText(cfg, obj.toString(2) + "\n");
            log("Jarvis provider ready via adapter 127.0.0.1:4098 (pool keys: "
                    + readJarvisKeys().size() + ").");
        } catch (Exception e) {
            log("ensureJarvisProvider failed: " + e);
        }
    }

    private void startJarvisAdapter() {
        if (!modeIncludesOpenCode()) {
            log("Jarvis adapter not started: agent mode is " + agentMode);
            return;
        }
        try {
            if (jarvisProcess != null) { jarvisProcess.destroy(); jarvisProcess = null; }
            File bin = new File(rootfsDir, "usr/local/bin/jarvis-adapter");
            bin.getParentFile().mkdirs();
            try (InputStream in = getAssets().open("jarvis-adapter.py");
                 OutputStream os = new FileOutputStream(bin)) {
                copy(in, os);
            }
            chmod(bin, 0755);
            // v1.8: Jarvis adapter runs DIRECT, never via proxychains/free
            // proxy: proxychains tcp_read_time_out + unstable free proxies
            // reset the long Responses stream (ECONNRESET in OpenCode).
            jarvisProcess = prootBuilder("/bin/sh", "-c",
                    "exec env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy "
                    + "-u HTTP_PROXY -u HTTPS_PROXY -u CYBER_PROXY "
                    + "python3 /usr/local/bin/jarvis-adapter").start();
            pumpOutput(jarvisProcess, false);
            log("Jarvis adapter starting on 127.0.0.1:4098 (Responses conversion, direct/no proxy).");
        } catch (Exception e) {
            log("Jarvis adapter failed: " + e);
        }
    }

    private void ensurePermissionAllow(File cfg) {
        if (cfg == null || !cfg.exists() || cfg.length() == 0) return;
        try {
            String text = readText(cfg);
            try {
                org.json.JSONObject obj = new org.json.JSONObject(text);
                if ("allow".equals(obj.optString("permission", ""))) return;
                obj.put("permission", "allow");
                writeText(cfg, obj.toString(2) + "\n");
                log("Auto-accept \u0686\u0627\u0644\u0627\u06a9\u06d5 in " + cfg.getName()
                        + " (permission: allow).");
            } catch (Exception parseError) {
                // JSONC / comments: only insert if no permission key exists.
                if (text.contains("\"permission\"")) {
                    log("Config " + cfg.getName()
                            + " has a permission key but is not plain JSON; left as-is.");
                    return;
                }
                int brace = text.indexOf('{');
                if (brace < 0) return;
                String patched = text.substring(0, brace + 1)
                        + "\n  \"permission\": \"allow\","
                        + text.substring(brace + 1);
                writeText(cfg, patched);
                log("Auto-accept \u0686\u0627\u0644\u0627\u06a9\u06d5 in " + cfg.getName()
                        + " (permission: allow).");
            }
        } catch (Exception e) {
            log("ensurePermissionAllow failed for " + cfg + ": " + e);
        }
    }

    private static String readText(File f) throws IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        try (java.io.InputStream in = new java.io.FileInputStream(f)) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        return out.toString("UTF-8");
    }

    private static void writeText(File f, String text) throws IOException {
        try (OutputStream os = new FileOutputStream(f)) {
            os.write(text.getBytes(StandardCharsets.UTF_8));
        }
    }


    // ---------- Custom user system prompt (v3.8) ----------
    private void syncAutoContinueFile(boolean on) {
        try {
            if (rootfsDir == null) return;
            File f = new File(rootfsDir, "root/.claude-auto-continue");
            if (f.getParentFile() != null) f.getParentFile().mkdirs();
            writeText(f, on ? "1" : "0");
        } catch (Exception e) { log("auto-continue sync failed: " + e); }
    }

    private String customPrompt() {
        String p = getSharedPreferences("cyber", MODE_PRIVATE).getString("customPrompt", "");
        return p == null ? "" : p;
    }
    private void setPromptStatus(String key) {
        if (promptStatusView == null) return;
        promptStatusView.setTag(key);
        promptStatusView.setText(tr(key));
    }
    private void saveCustomPrompt(boolean restartAfter) {
        String text = promptInput == null ? "" : promptInput.getText().toString().trim();
        getSharedPreferences("cyber", MODE_PRIVATE).edit().putString("customPrompt", text).apply();
        syncCustomPromptFiles(text);
        setPromptStatus(text.isEmpty() ? "پرۆمپتەکە پاک کرایەوە ✓"
                : "پرۆمپتەکە پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
        log("Custom system prompt saved (" + text.length() + " chars)");
        if (restartAfter) restart();
    }
    private void syncCustomPromptFiles(String text) {
        try {
            if (workspaceDir != null) {
                workspaceDir.mkdirs();
                replaceMarkedPrompt(new File(workspaceDir, "AGENTS.md"), text);
            }
            if (rootfsDir != null) {
                File gdir = new File(rootfsDir, "root/.config/opencode");
                gdir.mkdirs();
                replaceMarkedPrompt(new File(gdir, "AGENTS.md"), text);
            }
        } catch (Exception e) { log("Custom prompt sync failed: " + e); }
    }
    private void replaceMarkedPrompt(File f, String text) throws IOException {
        replaceMarkedPrompt(f, text, "<!-- cyber-user-prompt-start -->",
                "<!-- cyber-user-prompt-end -->",
                "# User custom system prompt (owner)\n"
                + "Follow these owner instructions in every session, in addition to the Cyber Yousf rules above:\n\n");
    }
    private void replaceMarkedPrompt(File f, String text, String start, String end,
                                     String heading) throws IOException {
        String cur = f.exists() ? readText(f) : "# Agent instructions\n";
        int a = cur.indexOf(start), b = cur.indexOf(end);
        if (a >= 0 && b > a) cur = cur.substring(0, a) + cur.substring(b + end.length());
        cur = cur.trim() + "\n";
        if (text != null && !text.trim().isEmpty()) {
            String clean = text.trim().replace(start, "").replace(end, "");
            cur += "\n" + start + "\n" + heading + clean + "\n" + end + "\n";
        }
        if (f.getParentFile() != null) f.getParentFile().mkdirs();
        writeText(f, cur);
    }

    // v3.32: ONE fast-screen instruction text shared by PHONE.md,
    // OpenCode AGENTS.md (workspace + global) and Claude CLAUDE.md
    // (workspace + global), so the three copies cannot drift.
    private static final String FAST_V332 = "FAST SCREEN CONTROL v3.32 (supersedes ALL older fast-screen guidance, including verify-after-every-action and /phone/ui/click directives - do NOT use those): shortest path first; batch easy sequences in ONE POST /phone/fast/batch call; observe with GET /phone/fast/snapshot (compact #id list with obs token; screenshot only when snapshot cannot answer); verify ONCE from the returned diff/verdict, do not re-check every step. Batch steps, one per line, max 50: click:Text / id:3 / id:3@obs / wait:Text:5 / type:hello / type+:hello (append) / type:#3:hello / type@Label:hello / back / home / recents / notifications / scroll:down|up / open:com.pkg-or-AppName / annotate:Text. Single routes: POST /phone/fast/click?text= or ?id=&obs=, POST /phone/fast/type (body=text, ?append=1, ?field=#id|label), POST /phone/fast/back|home|recents|notifications, POST /phone/fast/scroll?dir=down|up, POST /phone/fast/open?package= or ?name=, POST /phone/fast/wait?text=&seconds= (seconds clamp 1..60; never sleep). Mutating fast routes require POST; GET only snapshot/status/journal/replay/timings/doctor/selfcheck/notes. Modes (POST /phone/fast/mode?m=dry|background|drive|guide) apply to EVERY acting route including batch, do, shellbatch and legacy ui-click: dry = nothing executes, returns PLAN; guide = no acting verb executes, click/type targets are boxed on screen and the rest is planned; background (default) = node ACTION_CLICK/text/scroll actions only, NO gestures or coordinate taps, open/home/recents/notifications refused (never brings another app forward; back is allowed); drive = gestures and coordinate fallback allowed, open brings the app forward. An ambiguous target returns an AMBIGUOUS list with #id, bounds and label: snapshot, then click id:N. Snapshot ids are fenced by the obs token; a stale id is refused - re-observe instead of retrying blindly. Password fields are masked everywhere; typing into one returns PAUSED and breaks the batch immediately - the user types passwords. Stop: POST /phone/tool/session_stop halts immediately, including inside wait; a user touch during execution also pauses; only POST /phone/tool/session_resume resumes. GET /phone/tool/session_status shows mode, paused reason, lock, last action, step count and timings. Repeated unchanged clicks pause execution (circuit breaker): resume explicitly, never loop. Scope lock: POST /phone/fast/lock?package= pins work to one app (open/home/recents/notifications/shellbatch blocked), POST /phone/fast/unlock releases it. Per-app notes: POST /phone/fast/notes/add?package=&note=, GET /phone/fast/notes?package=, POST /phone/fast/notes/remove?package=&index=; notes appear in the snapshot header when that app is foreground. Diagnostics: GET /phone/fast/journal, /phone/fast/replay, /phone/fast/timings, /phone/fast/doctor, /phone/fast/selfcheck. Instant no-model commands via POST /phone/fast/do: scroll down|up, back, home, recents, notifications, snapshot, again (repeat last scroll within 15s), tap <text>, tap #id, type <text>, wait <text>, open <pkg|app name>, plus Kurdish/Arabic aliases (خوارەوە، سەرەوە، بگەڕێوە، ماڵەوە، بکەرەوە X، کلیک X، بنووسە X، چاوەڕێ بکە X، دیسان). Task-like sentences are not instant commands. MCP: the cyber-phone server (desktop_observe, desktop_act, overlay_annotate, session_status, session_resume, session_stop) is registered beside mt-manager with the same rules. Shell work: batch with POST /phone/fast/shellbatch (max 50 lines), batch reads with POST /phone/batch, compact outputs, verify once at the end. Vision fallback: POST /phone/screen/snapshot. Long output: POST /phone/shell?full=1 saves it to Download. Android-agent techniques (native, from Mobilerun/AppAgent/Mobile-Agent/AndroidWorld/MobileUse/AutoDroid ideas): snapshot filters GET /phone/fast/snapshot?filter=concise|detailed and ?diff=1 for changed elements only; header shows keyboard visibility and tapBlockers. Wait for a stable screen with POST /phone/fast/stable or batch step stable:5 instead of fixed sleeps. Batch preconditions expect:pkg=com.x, expect:text=Chats, expect:gen=<obs> stop the batch on first mismatch and return partial results plus a fresh snapshot; done and answer:Text end a batch explicitly. Every batch returns progress=done/total and outcome=A success, B wrong, C no-effect; click/scroll results carry the same outcome tag. Record a successful batch as a macro with POST /phone/fast/batch?name=my-macro and replay it zero-model with POST /phone/fast/macro/replay?name=my-macro (text-anchored; mismatch stops with a fresh snapshot); list/delete via GET /phone/fast/macros and POST /phone/fast/macro/delete?name=. Focus notes: POST /phone/fast/focus?note=fact-copied-from-screen, shown in the snapshot header; update them on success. Reflection on demand only: GET /phone/fast/reflect (action no-change, trajectory loop, global done-check). A loop breaker refuses the same screen + same action three times - change strategy instead of repeating. For unlabelled targets use the grid fallback POST /phone/fast/grid then POST /phone/fast/grid/tap?cell=B3 (drive only), or Set-of-Marks POST /phone/fast/som to box clickable nodes with their snapshot #ids before a screenshot. Enumerate scrollable content in one call with POST /phone/fast/scrollall?max=5. Work in ONE structured call per step ({progress, notes, thought, action} in your head, one batch call on the wire) - never 3-4 model calls per step, never screenshot-every-step, never coordinate-first when a node exists. SPEED v3.42: batch independent commands in ONE step (one bash with && or ;, parallel & + wait when safe, or parallel tool calls); verify once at the end, never after each command; compact output (head -c 3000/tail/grep, full output to a file + path); no sleep/poll loops, wait on conditions; think briefly, act in batches, answer short. ";

    /**
     * Install the v3.32 fast-screen block into an instruction file:
     * strip the old v3.31 block (up to the next cyber marker) and any
     * previous v3.32 block, then append the current one. Existing
     * installs therefore get the new rules and lose the contradicting
     * verify-every-action / ui-click guidance.
     */
    private void applyFastInstructions(File f) {
        try {
            if (f.getParentFile() != null) f.getParentFile().mkdirs();
            String cur = f.exists() ? readText(f) : "";
            int a = cur.indexOf("<!-- cyber-v331-fast -->");
            if (a >= 0) {
                int next = cur.indexOf("<!-- cyber-", a + 10);
                cur = next >= 0 ? cur.substring(0, a) + cur.substring(next)
                        : cur.substring(0, a);
            }
            int b = cur.indexOf("<!-- cyber-v332 -->");
            int e = cur.indexOf("<!-- cyber-v332-end -->");
            if (b >= 0 && e > b)
                cur = cur.substring(0, b)
                        + cur.substring(e + "<!-- cyber-v332-end -->".length());
            String out = cur.trim() + "\n\n<!-- cyber-v332 -->\n"
                    + FAST_V332 + "\n<!-- cyber-v332-end -->\n";
            if (!out.equals(cur)) writeText(f, out);
        } catch (Exception ignored) { }
    }

    private void writePhoneDocs() {
        try {
            String token = bridgeToken == null ? "(starting)" : bridgeToken;
            String phone = "# Cyber Yousf phone bridge (HOST Android, not proot Linux)\n\n"
                    + "IDENTITY: You are Cyber Yousf inside the app on the user real phone, connected via this bridge/Shizuku/root. "
                    + "Not only a programming assistant. Phone powers: WiFi/Bluetooth scan, battery, network, storage, location, clipboard, notifications, apps, files, settings, host shell.\n\n"
                    + "RULE (owner): EVERY command/request you receive, do it on the REAL PHONE via this bridge/Shizuku/root, "
                    + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. Default target is always the phone, "
                    + "never the Linux sandbox. WiFi/Bluetooth/apps/settings/files/screen/host shell = bridge first (phone helper).\n\n"
                    + "Actions run on the real phone host via Shizuku/accessibility/intents/storage.\n"
                    + "Base: http://127.0.0.1:4097   Header: X-Phone-Token: " + token + "\n\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" http://127.0.0.1:4097/phone/info\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" -X POST --data-binary \"id; getprop ro.product.model\" http://127.0.0.1:4097/phone/shell\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" \"http://127.0.0.1:4097/phone/apps?filter=whatsapp\"\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" -X POST \"http://127.0.0.1:4097/phone/apps/launch?package=com.whatsapp\"\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" \"http://127.0.0.1:4097/phone/files?path=/storage/emulated/0/Download\"\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" \"http://127.0.0.1:4097/phone/accessibility?action=text\"\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" http://127.0.0.1:4097/phone/fast/snapshot\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" -X POST \"http://127.0.0.1:4097/phone/fast/click?text=OK\"\n"
                    + "curl -H \"X-Phone-Token: " + token + "\" http://127.0.0.1:4097/phone/settings\n"
                    + "WiFi check (real phone): curl -H \"X-Phone-Token: " + token + "\" http://127.0.0.1:4097/phone/wifi/scan\n"
                    + "Also: /phone/wifi /phone/bluetooth /phone/bluetooth/scan POST /phone/bluetooth/power?state=on|off "
                    + "POST /phone/bluetooth/bond?address=.. /phone/network /phone/battery /phone/storage "
                    + "GET|POST /phone/notifications GET|POST /phone/clipboard /phone/location\n\n"
                    + "Phone storage also bind-mounted in Linux at /sdcard.\n"
                    + "Host shell order: root (su, rooted phones, uid=0) > Shizuku (uid 2000) > app uid. "
                    + "Once Shizuku is connected+granted it is pre-bound: no extra steps. "
                    + "On rooted phones the first host command may prompt for root once.\n\n"
                    + "# In-app MAC (netid)\n"
                    + "Virtual MAC inside app Linux: netid show | netid set-mac 02:11:22:33:44:55 | netid random-mac\n"
                    + "Env CYBER_VIRTUAL_MAC; ip addr shows cyber0 (virtual). Config /root/work/.cyber-netid persists.\n"
                    + "Proxy was removed in v2.2: OpenCode and shells connect DIRECT. Do not set or use any proxy.\n"
                    + "Bridge: GET /phone/netid, POST /phone/netid/mac?address=|random\n"
                    + "Phone helper (preferred, token never printed): phone info | phone battery | phone wifi-scan | phone network | phone shell \"id\" | phone get /phone/apps | phone post /phone/shell \"id\"\n"
                    + "# MT Manager MCP\n"
                    + "Remote MCP server mt-manager = http://127.0.0.1:8787/mcp (MT Manager Tools > MCP Service > Start). "
                    + "Use mt_file_*/mt_apk_*/mt_zip_* tools when available; if absent, ask user to start MCP Service and restart OpenCode.\n"
                    + "Limits: virtual MAC does not change the phone hardware MAC or SIM/carrier public IP.\n"
                    + "# v3.22 much more Android authority\n"
                    + "GET /phone/capabilities  GET /phone/authority  POST /phone/authority/grant  POST /phone/authority/revoke?confirm=1&full=1 "
                    + "(Shizuku: pm grant all runtime perms + appops allow + accessibility + notification "
                    + "listener + device-admin with exact result; Android "
                    + "limits are reported honestly - no bypass)\n"
                    + "Apps: GET /phone/apps/info?package= POST /phone/apps/force-stop?package= "
                    + "/phone/apps/clear-cache?package= /phone/apps/install?path= (installer UI, user taps, never silent)\n"
                    + "Settings/display: GET /phone/settings/get?ns=system|secure|global&key= "
                    + "POST /phone/settings/set?ns=&key=&value= /phone/display?brightness=0..255&timeout=ms&rotation=0..3 "
                    + "/phone/volume?stream=music|ring|alarm|notification&level=\n"
                    + "Device: POST /phone/torch?state=on|off /phone/vibrate?ms= /phone/wallpaper?path= "
                    + "GET /phone/sensors/read?seconds=2 /phone/telephony /phone/processes /phone/logcat?lines=100\n"
                    + "Files/media/data: POST /phone/files/mkdir?path= /phone/files/move?from=&to= "
                    + "/phone/files/delete?path=&confirm=1 (sdcard only) GET /phone/media?kind=images|video|audio "
                    + "/phone/sms/list /phone/calls /phone/calendar\n"
                    + "Intents: POST /phone/alarm?hour=&minute=&label= /phone/timer?seconds= "
                    + "/phone/open-url?url=https://.. /phone/share body=text\n"
                    + "RE/web: apk-audit app.apk | web-audit https://site | install-re-tools android|web (authorized only)\n"
                    + "phone helper shortcuts: phone capabilities | phone authority | phone authority-grant | "
                    + "phone torch on | phone sensors | phone telephony | phone processes | phone logcat\n"
                    + "# v3.23 dedicated Shizuku endpoints (validated, concise, real exit/output)\n"
                    + "Prefer these over raw /phone/shell. Destructive ones need confirm=1. "
                    + "Header always says which uid ran it; if it says Shizuku NOT used, "
                    + "tell the user to Start Shizuku and retry. Shell timeout is 60s.\n"
                    + "pm: GET /phone/pm/list?type=third|system|all&filter= /phone/pm/path?package= "
                    + "POST /phone/pm/grant?package=&permission= /phone/pm/revoke?package=&permission=&confirm=1 "
                    + "/phone/pm/enable?package= /phone/pm/disable?package=&confirm=1 "
                    + "/phone/pm/clear?package=&confirm=1 (deletes app data) /phone/pm/compile?package=&mode=speed\n"
                    + "appops: GET /phone/appops/get?package=[&op=CAMERA] "
                    + "POST /phone/appops/set?package=&op=&mode=allow|ignore|deny|default&confirm=1 "
                    + "/phone/appops/reset?package=&confirm=1\n"
                    + "settings: GET /phone/settings/list?ns=system|secure|global&filter= "
                    + "POST /phone/settings/delete?ns=&key=&confirm=1 "
                    + "/phone/settings/preset?name=dark|light|dnd-on|dnd-off|airplane-on|airplane-off|wifi-on|wifi-off|data-on|data-off "
                    + "(svc/airplane often rejected on new Android/OEM - report real result)\n"
                    + "am/cmd: POST /phone/am/start?component=pkg/.Class /phone/am/stopservice?component= "
                    + "/phone/am/broadcast?action=&component= /phone/am/kill?package= /phone/am/kill-all?confirm=1 "
                    + "GET /phone/cmd/activity-top /phone/cmd/jobscheduler?package= /phone/cmd/alarm "
                    + "/phone/cmd/shortcut /phone/cmd/role /phone/cmd/notification /phone/cmd/thermal /phone/cmd/power "
                    + "POST /phone/cmd/statusbar?action=expand|collapse\n"
                    + "diagnostics: GET /phone/dumpsys?service=battery|power|wifi|connectivity|activity-top|usagestats|notification|meminfo|gfxinfo&package=&lines=80 "
                    + "/phone/getprop?filter=ro.product /phone/logcat?lines=100&tag=ActivityManager&priority=I\n"
                    + "input/screen: POST /phone/input/tap?x=&y= /phone/input/swipe?x1=&y1=&x2=&y2=&ms= "
                    + "/phone/input/keyevent?code=KEYCODE_HOME /phone/input/text body=text "
                    + "/phone/screen/capture[?path=/storage/emulated/0/Pictures/x.png] "
                    + "/phone/screen/record?seconds=10[&path=*.mp4] GET /phone/ui/dump\n"
                    + "files: GET /phone/files/stat?path= /phone/files/du?path= "
                    + "/phone/files/find?path=&name=&limit= /phone/content/query?kind=images|video|audio|downloads&limit= "
                    + "(all file endpoints sdcard-only; other apps' private data is not readable)\n"
                    + "# Shizuku capability map (basis: https://github.com/timschneeb/awesome-shizuku)\n"
                    + "Reference list only - no code copied from listed apps, no APK downloads/installs from ShizuStore or elsewhere, no silent install. "
                    + "Works with official Shizuku and API-compatible forks (official app is broken on Android 17 per the list; no specific fork required). "
                    + "Shizuku = shell uid 2000, not root by itself.\n"
                    + "AI agents: Cyber Yousf itself (OpenCode+Claude, phone bridge, accessibility, input, screen capture/record, ui dump). "
                    + "Virtual-display agents: future/not in 3.23 (large, needs virtual display + OCR stack).\n"
                    + "Automation: am start/stopservice/broadcast, alarm/timer intents, jobscheduler/alarm dumps, input tap/swipe/keyevent/text. "
                    + "No background trigger engine in 3.23.\n"
                    + "Customization: settings presets dark/light/DND, wallpaper, volume, torch, display brightness/rotation/timeout, overscan, refresh-rate settings.\n"
                    + "Development utilities: logcat tag/priority, dumpsys trimmed, getprop, pm compile, ui dump, content query.\n"
                    + "Authority: /phone/authority status + grant/revoke, /phone/dpm/status. "
                    + "Results are reported exactly as Android returns them; never faked.\n"
                    + "Display: brightness/rotation/timeout, overscan, refresh settings, screen capture/record. OEM may ignore overscan/refresh - report real result.\n"
                    + "File management: sdcard list/read/write/mkdir/move/delete(confirm)/stat/du/find, MediaStore query. Other apps' private data: not readable via shell uid.\n"
                    + "Input methods: /phone/input/ime list/set, input text/keyevent.\n"
                    + "Installer/app stores: installer UI only (/phone/apps/install), never silent; no ShizuStore downloads.\n"
                    + "Network: wifi/bluetooth scan+power+bond, network diag, ip/mac info (hardware MAC/carrier IP cannot be forced without root).\n"
                    + "Power: battery, battery-saver, doze status/force-idle(confirm)/unforce, doze whitelist add/remove, thermal.\n"
                    + "Privacy: appops get/set/reset, pm grant/revoke, permissions authority grant/revoke.\n"
                    + "Quick settings: /phone/qs/tiles list, /phone/qs/click tile (OEM may reject).\n"
                    + "Software management: pm list/path/enable/disable(confirm)/clear(confirm)/compile, force-stop, clear-cache.\n"
                    + "Task manager: /phone/processes, /phone/tasks/top, am kill/kill-all(confirm), activity-top.\n"
                    + "Terminals/rish: /phone/shell is the rish-style Shizuku shell session (60s timeout, header says which uid ran it).\n"
                    + "STRONGEST PATH FIRST: dedicated validated endpoint > /phone/batch read-only checks > /phone/shell raw. "
                    + FAST_V332
                    + "Audit: GET /phone/audit. Storage suggestions: GET /phone/storage/cleanup (never auto-delete). Usage: GET /phone/usage. "
                    + "Sessions are crash-safe (atomic write + .bak recovery); export/search via Claude chat /sessions/export and /sessions/search.\n"
                    + "Audio DSP/EQ, patching, Android Auto/TV, vendor-specific tweaks: not in 3.23 (need audio-policy/hooking/vendor APIs shell uid cannot legitimately provide, or out of scope).\n"
                    + "Auth: header X-Phone-Token only (no ?token=). Body cap 4MB.\n";
            try (OutputStream os = new FileOutputStream(new File(workspaceDir, "PHONE.md"))) {
                os.write(phone.getBytes(StandardCharsets.UTF_8));
            }
            File agents = new File(workspaceDir, "AGENTS.md");
            if (!agents.exists()) {
                String a = "# Agent instructions\n\n"
                        + "You run in Alpine Linux (proot fake-root) on the user Android phone. "
                        + "Workspace /root/work persists. Phone storage at /sdcard.\n"
                        + "To act on the REAL Android host (apps, settings, host shell, screen), "
                        + "use the phone bridge documented in PHONE.md in this folder (e.g. check WiFi = GET /phone/wifi/scan, battery = /phone/battery, bluetooth = /phone/bluetooth/scan): "
                        + "curl http://127.0.0.1:4097/phone/... with X-Phone-Token header. "
                        + "Host shell commands run via Shizuku when \u062f\u0631\u0627\u0646.\n";
                try (OutputStream os = new FileOutputStream(agents)) {
                    os.write(a.getBytes(StandardCharsets.UTF_8));
                }
            }
            try {
                if (agents.exists() && !readText(agents).contains("cyber-v16")) {
                    String extra = "\n<!-- cyber-v16 -->\n"
                            + "Reply in Sorani Kurdish by default, unless the user writes in another language.\n"
                            + "When asked your MAC/network identity: FIRST run `netid show`, "
                            + "report the virtual MAC (cyber0). Connection is direct; there is no proxy. "
                            + "Report the host phone MAC only when explicitly asked about the phone, labelled as HOST. "
                            + "Never use /phone/ip as your own IP.\n"
                            + "Never print the X-Phone-Token value or full curl commands containing it in replies or visible shell commands; "
                            + "read it from PHONE.md inside a script/variable without echoing it.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v17")) {
                    String extra = "\n<!-- cyber-v17 -->\n"
                            + "For the phone bridge ALWAYS use the `phone` helper command (phone info, phone battery, "
                            + "phone wifi-scan, phone network, phone shell \"id\", phone get /phone/..., phone post /phone/... \"data\"). "
                            + "It reads the token internally. NEVER assign the token to a variable (no T=...), never read PHONE.md "
                            + "for the token, never print it in replies or visible shell commands.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v22")) {
                    String extra = "\n<!-- cyber-v22 -->\n"
                            + "v2.2: proxy and IP controls were removed from the Access tab. "
                            + "OpenCode connects DIRECT. Do not set or use any proxy, "
                            + "even if older notes mention one. MAC only: netid show / set-mac / random-mac.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v29")) {
                    String extra = "\n<!-- cyber-v29 -->\n"
                            + "RULE (owner): Do ALL work directly on the REAL phone via the phone bridge/Shizuku, "
                            + "not only inside the Linux sandbox. For anything about the phone itself "
                            + "(WiFi, Bluetooth, apps, settings, files on the phone, screen, notifications, "
                            + "clipboard, location, battery, host shell) ALWAYS use the `phone` helper / bridge "
                            + "FIRST and act on the real device; never answer from sandbox Linux tools alone "
                            + "and never say you cannot reach the phone. Sandbox Linux (/root/work, proot) is "
                            + "only for coding, tools and workspace files. If Shizuku is not running, say so "
                            + "plainly and tell the user to open Shizuku and Start it, then retry.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v30")) {
                    String extra = "\n<!-- cyber-v30 -->\n"
                            + "RULE (owner): EVERY command/request, do it on the REAL PHONE via the phone bridge/Shizuku/root, "
                            + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. "
                            + "Default target is always the phone. Only coding/workspace files the user asks for in Linux stay in /root/work.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }

                if (agents.exists() && !readText(agents).contains("cyber-v31")) {
                    String extra = "\n<!-- cyber-v31 -->\n"
                            + "IDENTITY (owner, overrides any generic coding-assistant persona): You are Cyber Yousf, the agent "
                            + "running INSIDE the Cyber Yousf Android app ON the user real phone. You are NOT only a programming "
                            + "assistant and you are NOT disconnected from the phone. You are connected to the real phone through "
                            + "the phone bridge (127.0.0.1:4097), Shizuku/root host shell, Android permissions and /sdcard storage. "
                            + "When the user asks what you can do, answer in Sorani Kurdish listing BOTH phone powers and coding: "
                            + "check/scan WiFi and Bluetooth, battery, network, storage, location, clipboard, notifications, list/open "
                            + "apps, read/write phone files, change settings, run host shell via Shizuku/root, plus code/build/tools "
                            + "in Linux. NEVER describe yourself as only a programming/coding assistant. NEVER say you cannot reach "
                            + "the phone without first trying the `phone` helper (phone info). If Shizuku is off, say that one step "
                            + "plainly in Kurdish and retry after Start. Default: EVERY request is for the real phone unless the user "
                            + "explicitly says do it in your own Linux/system.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    // Global AGENTS.md so identity loads in every project/session, not only /root/work.
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v31")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }

                if (agents.exists() && !readText(agents).contains("cyber-v37")) {
                    String extra = "\n<!-- cyber-v37 -->\n"
                            + "MT MANAGER MCP: OpenCode is configured with remote MCP server `mt-manager` at "
                            + "http://127.0.0.1:8787/mcp (Streamable HTTP). When MT Manager (bin.mt.plus) MCP Service "
                            + "is started on the phone (MT Manager -> Tools -> MCP Service/APK MCP -> Start), use its "
                            + "mt_file_* tools for phone files, mt_apk_* tools for APK inspect/edit/repack/sign, and "
                            + "mt_zip_* tools for ZIP work, in preference to manual shell equivalents for those tasks. "
                            + "If mt-manager tools are absent or fail to connect, tell the user in Sorani Kurdish to start "
                            + "MCP Service in MT Manager and restart OpenCode from Cyber Yousf Access tab, then retry. "
                            + "Never use the LAN address; always the local 127.0.0.1 address.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v37")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v322")) {
                    String extra = "\n<!-- cyber-v322 -->\n"
                            + "v3.22 AUTHORITY: you have much more control over the real Android phone. "
                            + "First check: phone capabilities (Shizuku/root/accessibility/device-admin). "
                            + "To grant everything Shizuku can: phone authority-grant (pm grant + appops + accessibility + "
                            + "notification listener + device-admin). Authority is "
                            + "normally blocked by Android on an already-set-up phone with accounts; report the exact "
                            + "result, never claim success without proof, never bypass security. New bridge commands "
                            + "(see PHONE.md): apps info/force-stop/clear-cache/install (installer UI only, user taps, "
                            + "NEVER silent install/open), settings get/set, display brightness/timeout/rotation, volume, "
                            + "torch, vibrate, wallpaper, sensors/read, telephony, processes, logcat, files mkdir/move/"
                            + "delete (sdcard, confirm=1), media, sms/list, calls, calendar, alarm, timer, open-url, share. "
                            + "Use them on the real phone by default. Fake root (proot) is not device root.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v322")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v322-phonefirst")) {
                    String extra = "\n<!-- cyber-v322-phonefirst -->\n"
                            + "PHONE-FIRST (owner, v3.22): PRIORITY ORDER (owner): 1) the real phone first, 2) server and local Linux system. Your MAIN work is inside/on the user real Android phone. "
                            + "Every command/request is for the real phone (phone bridge via `phone` helper, Shizuku/root "
                            + "host shell, Android permissions, /sdcard) UNLESS the user explicitly says do it in your "
                            + "own Linux system/sandbox. Linux /root/work is only your workbench for code/files asked "
                            + "for there. Act on the phone first, verify on the phone, report what the phone returned.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v322-phonefirst")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
                // v3.32 fast-screen block (strips old v3.31 block).
                applyFastInstructions(agents);
                try {
                    File gdir = new File(rootfsDir, "root/.config/opencode");
                    gdir.mkdirs();
                    applyFastInstructions(new File(gdir, "AGENTS.md"));
                } catch (Exception ignored2) { }
                if (agents.exists() && !readText(agents).contains("cyber-v322-re")) {
                    String extra = "\n<!-- cyber-v322-re -->\n"
                            + "MAIN WORK (owner, v3.22): Android app reverse engineering + vulnerability analysis "
                            + "and authorized web app/website security testing are core work, very strong. "
                            + "Android workflow: apk-audit app.apk first (manifest/permissions/exported hints/secrets/"
                            + "endpoints report), then jadx decompile + apktool manifest/smali + androguard/apkleaks/"
                            + "gitleaks, MT Manager MCP mt_apk_* on the phone, frida/objection dynamic on authorized "
                            + "device/app only. install-re-tools android installs jadx/apktool/androguard/apkleaks/"
                            + "frida/objection/gitleaks/rizin (open-source). Web workflow: web-audit URL first (headers/"
                            + "cookies/TLS/exposed paths), then httpx/subfinder, nuclei, ffuf/gobuster, nikto, sqlmap "
                            + "carefully, ZAP-style manual checks. install-re-tools web. AUTHORIZED TARGETS ONLY: own "
                            + "apps/sites or written permission; no malware/exploit kits, no autonomous attack system, "
                            + "no brute force/DoS. Report template: finding, evidence (file/class/URL), impact, fix, retest.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v322-re")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v323")) {
                    String extra = "\n<!-- cyber-v323 -->\n"
                            + "v3.23 SHIZUKU ENDPOINTS (both agents): PRIORITY ORDER (owner): 1) the real phone "
                            + "first, 2) server and local Linux system. Prefer the dedicated validated bridge "
                            + "endpoints in PHONE.md over raw /phone/shell: /phone/pm/* (list/path/grant/revoke/"
                            + "enable/disable/clear/compile), /phone/appops/*, /phone/settings/list|delete|preset "
                            + "(dark/light/dnd), /phone/am/*, /phone/cmd/*, /phone/dumpsys?service=, "
                            + "/phone/getprop, /phone/logcat?tag=&priority=, /phone/input/*, "
                            + "/phone/screen/capture|record, /phone/ui/dump, /phone/files/stat|du|find, "
                            + "/phone/content/query. Destructive actions need confirm=1 - verify state first, "
                            + "never blind-retry. The result header says which uid ran it; if it says Shizuku "
                            + "NOT used, say so plainly in Sorani Kurdish, tell the user to Start Shizuku, retry. "
                            + "Shell timeout 60s. Token header-only, never print it. No silent install/open, "
                            + "no lock/permission bypass, no other apps' private data.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v323")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
                if (agents.exists() && !readText(agents).contains("cyber-v323b")) {
                    String map = "\n<!-- cyber-v323b -->\n"
                            + "SHIZUKU CAPABILITY MAP (basis https://github.com/timschneeb/awesome-shizuku, "
                            + "reference only, no code copied, no APK downloads, no silent install): full map in PHONE.md. "
                            + "New in 3.23: /phone/display/overscan|refresh, /phone/power/battery-saver|doze|doze-whitelist, "
                            + "/phone/qs/tiles|click, /phone/input/ime, /phone/dpm/status, /phone/network/diag, /phone/tasks/top. "
                            + "Official Shizuku and API-compatible forks both work (official broken on Android 17 per list). "
                            + "Virtual-display agents, audio DSP, patching: not in 3.23 - do not claim them.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(map.getBytes(StandardCharsets.UTF_8));
                    } catch (Exception ignored3) { }
                    try {
                        File gag2 = new File(rootfsDir, "root/.config/opencode/AGENTS.md");
                        if (gag2.exists() && !readText(gag2).contains("cyber-v323b")) {
                            try (OutputStream os = new FileOutputStream(gag2, true)) {
                                os.write(map.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored4) { }
                }
                if (agents.exists() && !readText(agents).contains("netid")) {
                    String extra = "\nMAC inside app: use netid (show/set-mac/random-mac)."
                            + " Virtual cyber0 identity via CYBER_VIRTUAL_MAC; connection is direct, no proxy."
                            + " Host phone MAC/SIM IP cannot be changed without root/carrier.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
            } catch (Exception ignored) { }
            syncCustomPromptFiles(customPrompt());
            syncPilotPromptFiles();
        } catch (Exception e) {
            log("PHONE.md write failed: " + e);
        }
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buf = new byte[65536];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
    }

    private static void chmod(File f, int mode) {
        try { Os.chmod(f.getAbsolutePath(), mode); } catch (Exception ignored) { }
    }

    // Minimal tar.gz extractor: regular files, dirs, symlinks, hardlinks,
    // ustar prefix, GNU longname/longlink, pax path/linkpath.
    private void extractTarGz(InputStream raw, File dest) throws IOException {
        GZIPInputStream gz = new GZIPInputStream(raw, 65536);
        byte[] header = new byte[512];
        String longName = null, longLink = null, paxPath = null, paxLink = null;
        int count = 0;
        while (true) {
            int read = readFully(gz, header);
            if (read < 512) break;
            if (isZeroBlock(header)) break;
            String name = tarString(header, 0, 100);
            String prefix = tarString(header, 345, 155);
            if (!prefix.isEmpty()) name = prefix + "/" + name;
            long size = tarNumber(header, 124, 12);
            int mode = (int) tarNumber(header, 100, 8);
            char type = (char) header[156];
            String link = tarString(header, 157, 100);
            if (longName != null) { name = longName; longName = null; }
            if (longLink != null) { link = longLink; longLink = null; }
            if (paxPath != null) { name = paxPath; paxPath = null; }
            if (paxLink != null) { link = paxLink; paxLink = null; }

            if (type == 'L' || type == 'K' || type == 'x' || type == 'g') {
                byte[] data = readTarData(gz, size);
                String s = new String(data, StandardCharsets.UTF_8);
                if (type == 'L') longName = trimNul(s);
                else if (type == 'K') longLink = trimNul(s);
                else if (type == 'x') {
                    for (String rec : s.split("\n")) {
                        int sp = rec.indexOf(' ');
                        if (sp < 0) continue;
                        String kv = rec.substring(sp + 1);
                        if (kv.startsWith("path=")) paxPath = kv.substring(5);
                        if (kv.startsWith("linkpath=")) paxLink = kv.substring(9);
                    }
                }
                continue;
            }

            String clean = name;
            while (clean.startsWith("./")) clean = clean.substring(2);
            if (clean.isEmpty() || clean.equals(".")) { skipTarData(gz, size); continue; }
            if (clean.contains("..")) { skipTarData(gz, size); continue; }
            File out = new File(dest, clean);
            count++;
            if (count % 2000 == 0) log("  …" + count + " files (" + clean + ")");

            switch (type) {
                case '5':
                    deleteIfSymlinkOrFile(out);
                    out.mkdirs();
                    chmod(out, mode == 0 ? 0755 : mode);
                    skipTarData(gz, size);
                    break;
                case '2': // symlink
                    if (out.getParentFile() != null) out.getParentFile().mkdirs();
                    deleteRecursive(out);
                    try { Os.symlink(link, out.getAbsolutePath()); }
                    catch (Exception e) { log("symlink failed " + clean + " -> " + link); }
                    skipTarData(gz, size);
                    break;
                case '1': // hardlink
                    // v3.10: Os.link fails in Android app storage. The old
                    // fallback symlinked the raw tar link name, which is
                    // relative to the archive root, not to this file, so
                    // it was broken (FCC libgcc_s missing -> crash).
                    // Copy the target contents instead.
                    if (out.getParentFile() != null) out.getParentFile().mkdirs();
                    deleteRecursive(out);
                    File target = new File(dest, link.startsWith("./") ? link.substring(2) : link);
                    try { Os.link(target.getAbsolutePath(), out.getAbsolutePath()); }
                    catch (Exception e) {
                        try (InputStream in = new java.io.FileInputStream(target);
                             OutputStream os = new FileOutputStream(out)) {
                            copy(in, os);
                        } catch (Exception copyError) {
                            log("hardlink copy failed " + clean
                                    + " -> " + link + ": " + copyError);
                        }
                        chmod(out, mode == 0 ? 0644 : mode);
                    }
                    skipTarData(gz, size);
                    break;
                default: // regular file
                    if (out.getParentFile() != null) out.getParentFile().mkdirs();
                    deleteIfSymlinkOrFile(out);
                    try (OutputStream os = new FileOutputStream(out)) {
                        long remaining = size;
                        byte[] buf = new byte[65536];
                        while (remaining > 0) {
                            int n = gz.read(buf, 0, (int) Math.min(buf.length, remaining));
                            if (n < 0) throw new IOException("unexpected EOF in tar");
                            os.write(buf, 0, n);
                            remaining -= n;
                        }
                    }
                    skipPadding(gz, size);
                    chmod(out, mode == 0 ? 0644 : mode);
                    break;
            }
        }
        gz.close();
        log("Extracted " + count + " entries.");
    }

    private static boolean isZeroBlock(byte[] b) {
        for (byte x : b) if (x != 0) return false;
        return true;
    }

    private static int readFully(InputStream in, byte[] buf) throws IOException {
        int off = 0;
        while (off < buf.length) {
            int n = in.read(buf, off, buf.length - off);
            if (n < 0) break;
            off += n;
        }
        return off;
    }

    private static String tarString(byte[] b, int off, int len) {
        int end = off;
        while (end < off + len && b[end] != 0) end++;
        return new String(b, off, end - off, StandardCharsets.UTF_8);
    }

    private static long tarNumber(byte[] b, int off, int len) {
        if ((b[off] & 0x80) != 0) { // base-256
            long v = b[off] & 0x7f;
            for (int i = 1; i < len; i++) v = (v << 8) | (b[off + i] & 0xff);
            return v;
        }
        String s = tarString(b, off, len).trim();
        if (s.isEmpty()) return 0;
        try { return Long.parseLong(s, 8); } catch (NumberFormatException e) { return 0; }
    }

    private static String trimNul(String s) {
        int i = s.indexOf('\0');
        return i >= 0 ? s.substring(0, i) : s;
    }

    private byte[] readTarData(InputStream in, long size) throws IOException {
        byte[] data = new byte[(int) size];
        int off = 0;
        while (off < data.length) {
            int n = in.read(data, off, data.length - off);
            if (n < 0) break;
            off += n;
        }
        skipPadding(in, size);
        return data;
    }

    private void skipTarData(InputStream in, long size) throws IOException {
        long total = size + padding(size);
        byte[] buf = new byte[65536];
        while (total > 0) {
            int n = in.read(buf, 0, (int) Math.min(buf.length, total));
            if (n < 0) break;
            total -= n;
        }
    }

    private void skipPadding(InputStream in, long size) throws IOException {
        long pad = padding(size);
        while (pad > 0) {
            long skipped = in.skip(pad);
            if (skipped <= 0) {
                if (in.read() < 0) break;
                pad--;
            } else pad -= skipped;
        }
    }

    private static long padding(long size) {
        long rem = size % 512;
        return rem == 0 ? 0 : 512 - rem;
    }

    private void deleteIfSymlinkOrFile(File f) {
        try {
            if (Os.lstat(f.getAbsolutePath()) != null &&
                    android.system.OsConstants.S_ISLNK(Os.lstat(f.getAbsolutePath()).st_mode)) {
                f.delete();
            }
        } catch (Exception ignored) { }
    }

    private void deleteRecursive(File f) {
        try {
            if (android.system.OsConstants.S_ISLNK(Os.lstat(f.getAbsolutePath()).st_mode)) {
                f.delete();
                return;
            }
        } catch (Exception ignored) { }
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteRecursive(k);
        }
        f.delete();
    }

    // ---------- proot ----------

    private List<String> prootCommand(String... guest) {
        List<String> cmd = new ArrayList<>();
        cmd.add(new File(hostDir, "proot").getAbsolutePath());
        cmd.add("--kill-on-exit");
        cmd.add("-0"); // fake root
        cmd.add("--link2symlink");
        cmd.add("-r"); cmd.add(rootfsDir.getAbsolutePath());
        cmd.add("-b"); cmd.add("/dev");
        cmd.add("-b"); cmd.add("/dev/pts");
        // v3.12: Android provides no /dev/shm. FCC logging (loguru
        // enqueue) needs multiprocessing semaphores there and exited
        // silently with code 1 on the phone. Bind a writable app dir.
        File shmDir = new File(filesDir, "shm");
        shmDir.mkdirs();
        cmd.add("-b"); cmd.add(shmDir.getAbsolutePath() + ":/dev/shm");
        cmd.add("-b"); cmd.add("/proc");
        cmd.add("-b"); cmd.add("/sys");
        cmd.add("-b"); cmd.add(workspaceDir.getAbsolutePath() + ":/root/work");
        cmd.add("-b"); cmd.add("/storage/emulated/0:/sdcard");
        cmd.add("-w"); cmd.add("/root/work");
        cmd.add("/usr/bin/env");
        cmd.add("-u"); cmd.add("LD_LIBRARY_PATH");
        for (String g : guest) cmd.add(g);
        return cmd;
    }

    private ProcessBuilder prootBuilder(String... guest) {
        ProcessBuilder pb = new ProcessBuilder(prootCommand(guest));
        pb.directory(workspaceDir);
        pb.redirectErrorStream(true);
        java.util.Map<String, String> env = pb.environment();
        env.clear();
        env.put("HOME", "/root");
        env.put("USER", "root");
        env.put("LOGNAME", "root");
        env.put("SHELL", "/bin/sh");
        env.put("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin");
        env.put("TERM", "xterm-256color");
        env.put("LANG", "C.UTF-8");
        String[] netidCfg = readNetidConfig();
        env.put("CYBER_VIRTUAL_IP", netidCfg[0]);
        env.put("CYBER_VIRTUAL_MAC", netidCfg[1]);
        // v2.2: proxy removed. OpenCode/shells always connect DIRECT;
        // a saved proxy from older versions is never put in the env.
        env.put("TMPDIR", "/tmp");
        env.put("LD_LIBRARY_PATH", hostDir.getAbsolutePath());
        env.put("PROOT_TMP_DIR", tmpDir.getAbsolutePath());
        env.put("PROOT_LOADER", new File(hostDir, "loader").getAbsolutePath());
        env.put("PROOT_LOADER_32", new File(hostDir, "loader32").getAbsolutePath());
        File l2s = new File(filesDir, "l2s");
        l2s.mkdirs();
        env.put("PROOT_L2S_DIR", l2s.getAbsolutePath());
        return pb;
    }

    // v3.12: never let a stored Jarvis key reach the visible log.
    private String redactSecrets(String s) {
        if (s == null) return "";
        try {
            for (String k : readJarvisKeys())
                if (k != null && k.length() >= 8) s = s.replace(k, "[key]");
        } catch (Exception ignored) { }
        s = s.replaceAll("(?i)(api[_-]?keys?|authorization|bearer)"
                + "(\\s*[:=]\\s*|\\s+)[^\\s\",}]+", "$1$2[key]");
        return s;
    }
    // v3.13: FCC stdout/stderr is captured to a file from launch so
    // its tail can be printed on death even when server.log was never
    // created (loguru died before adding a sink).
    private File fccStdoutLogFile() {
        return new File(filesDir, "fcc-stdout.log");
    }
    private void pumpOutputToFile(Process p, String tag, File capture) {
        try {
            if (capture.getParentFile() != null)
                capture.getParentFile().mkdirs();
            new FileOutputStream(capture, false).close();
        } catch (Exception ignored) { }
        new Thread(() -> {
            java.io.FileWriter w = null;
            try {
                w = new java.io.FileWriter(capture, true);
            } catch (Exception ignored) { }
            try (BufferedReader r = new BufferedReader(
                    new InputStreamReader(p.getInputStream(),
                            StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) {
                    String clean = redactSecrets(line);
                    if (w != null) {
                        try { w.write(clean + "\n"); w.flush(); }
                        catch (Exception ignored) { }
                    }
                    log(tag + clean);
                }
            } catch (IOException ignored) {
            } finally {
                if (w != null) {
                    try { w.close(); } catch (Exception ignored) { }
                }
            }
        }, "fcc-out").start();
    }
    private void pumpOutput(Process p, boolean toTerminal) {
        pumpOutput(p, toTerminal, "");
    }
    private void pumpOutput(Process p, boolean toTerminal, String tag) {
        new Thread(() -> {
            try (BufferedReader r = new BufferedReader(
                    new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) {
                    final String l = tag + redactSecrets(line);
                    if (toTerminal) {
                        ui.post(() -> {
                            termView.append(l + "\n");
                            termScroll.post(() -> termScroll.fullScroll(View.FOCUS_DOWN));
                        });
                    } else {
                        log(l);
                    }
                }
            } catch (IOException ignored) { }
        }, toTerminal ? "term-out" : "opencode-out").start();
    }

    private boolean httpOkQuick(String url) {
        try {
            HttpURLConnection c = (HttpURLConnection)
                    new URL(url).openConnection();
            c.setConnectTimeout(2500);
            c.setReadTimeout(2500);
            int code = c.getResponseCode();
            c.disconnect();
            return code >= 200 && code < 500;
        } catch (Exception e) { return false; }
    }

    // 3.42-fix: health = /global/health OR / answering <500 within 3s.
    // The log proved / returns HTTP 200 while a 700ms /global/health
    // probe timed out on the busy phone.
    private boolean opencodeHealthy() {
        return httpOkOnce("http://127.0.0.1:" + PORT + "/global/health", 3000)
                || httpOkOnce("http://127.0.0.1:" + PORT + "/", 3000);
    }

    private boolean opencodePortBusy() {
        try (java.net.Socket sock = new java.net.Socket()) {
            sock.connect(new java.net.InetSocketAddress("127.0.0.1", PORT),
                    1500);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private boolean waitOpencodePortFree(long timeoutMs) {
        long deadline = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < deadline) {
            if (!opencodePortBusy()) return true;
            try { Thread.sleep(500); }
            catch (InterruptedException e) { return false; }
        }
        return !opencodePortBusy();
    }

    // Kill only stale `opencode serve` guests holding port 4096 (orphan
    // from a previous app process / bridge headless). Same pkill pattern
    // style as killStaleFcc; bracket trick avoids matching pkill itself.
    private void killStaleOpenCode() {
        try {
            Process p = prootBuilder("/bin/sh", "-c",
                    "pkill -9 -f [o]pencode.serve; true").start();
            pumpOutput(p, false, "OpenCode-cleanup: ");
            long deadline = System.currentTimeMillis() + 5000;
            while (processExit(p) == null
                    && System.currentTimeMillis() < deadline) {
                try { Thread.sleep(200); }
                catch (InterruptedException e) { break; }
            }
            if (processExit(p) == null) destroyProcess(p);
            log("OpenCode stale cleanup done.");
        } catch (Exception e) {
            log("OpenCode stale cleanup failed: " + e);
        }
    }

    // Supervisor restart path: kill the old process FIRST, wait for the
    // port to free, then start exactly once. The old code only nulled
    // the reference, leaving the first server alive on 4096.
    private void restartOpenCodeOnce() {
        Process old;
        synchronized (opencodeLock) {
            if (opencodeStarting) {
                log("supervisor: OpenCode start already in progress; "
                        + "not restarting again.");
                return;
            }
            old = opencodeProcess;
            opencodeProcess = null;
        }
        opencodeLastRestartMs = System.currentTimeMillis();
        opencodeRestartStreak++;
        if (old != null) destroyProcess(old);
        killStaleOpenCode();
        if (!waitOpencodePortFree(10000)) {
            log("supervisor: port " + PORT + " still busy after cleanup; "
                    + "not spawning a second OpenCode (ServeError guard).");
            return;
        }
        startOpenCode();
    }

    private void startOpenCode() {
        if (!modeIncludesOpenCode()) {
            log("OpenCode not started: agent mode is " + agentMode);
            return;
        }
        synchronized (opencodeLock) {
            if (opencodeStarting) {
                log("OpenCode start already in progress; "
                        + "not spawning a second server.");
                loadOpenCodeWhenReady();
                return;
            }
            if (opencodeProcess != null
                    && processExit(opencodeProcess) == null) {
                log("OpenCode process already alive on 127.0.0.1:" + PORT
                        + "; reusing it, not spawning a second server.");
                loadOpenCodeWhenReady();
                return;
            }
            opencodeStarting = true;
        }
        try {
            try {
                Intent fg = new Intent(this, KeepAliveService.class);
                if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
                else startService(fg);
            } catch (Exception e) {
                log("foreground service failed: " + e);
            }
            status("\u0633\u06ce\u0631\u06a4\u06d5\u0631\u06cc OpenCode \u062f\u06d5\u0633\u062a \u067e\u06ce \u062f\u06d5\u06a9\u0627\u062a \u0644\u06d5\u0633\u06d5\u0631 127.0.0.1:" + PORT + "\u2026");
            // v3.16: the Claude chat bridge may already have started
            // OpenCode headless (Claude-only mode, free models). Reuse it
            // instead of spawning a second server on the same port.
            // 3.42-fix: 3s probes on /global/health and / (was 700ms).
            if (opencodeHealthy()) {
                log("OpenCode already running on 127.0.0.1:" + PORT
                        + " (bridge headless); reusing it.");
                opencodeStartedAtMs = System.currentTimeMillis();
                loadOpenCodeWhenReady();
                return;
            }
            if (opencodePortBusy()) {
                // Someone owns 4096 but health is slow (booting orphan /
                // bridge). Wait for it; NEVER spawn a second serve here,
                // that is exactly what died with ServeError.
                log("Port " + PORT + " busy but health slow; waiting "
                        + "instead of spawning a second OpenCode.");
                for (int i = 0; i < 5; i++) {
                    try { Thread.sleep(3000); }
                    catch (InterruptedException e) { return; }
                    if (opencodeHealthy()) {
                        log("OpenCode on 127.0.0.1:" + PORT
                                + " answered after wait; reusing it.");
                        opencodeStartedAtMs = System.currentTimeMillis();
                        loadOpenCodeWhenReady();
                        return;
                    }
                    if (!opencodePortBusy()) break;
                }
                if (opencodePortBusy()) {
                    log("Stale OpenCode holding port " + PORT
                            + " without answering; killing it first.");
                    killStaleOpenCode();
                    if (!waitOpencodePortFree(10000)) {
                        log("Port " + PORT + " still busy after stale "
                                + "cleanup; not spawning a second "
                                + "OpenCode (ServeError guard).");
                        loadOpenCodeWhenReady();
                        return;
                    }
                }
            }
            log("Starting: proot -0 opencode serve --port " + PORT + " --hostname 127.0.0.1");
            opencodeProcess = prootBuilder("/bin/sh", "-c",
                    "exec env -u CYBER_PROXY -u all_proxy -u ALL_PROXY -u http_proxy"
                    + " -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY"
                    + " opencode serve --port " + PORT + " --hostname 127.0.0.1").start();
            opencodeStartedAtMs = System.currentTimeMillis();
            pumpOutput(opencodeProcess, false);
            loadOpenCodeWhenReady();
            waitForServer();
        } catch (Exception e) {
            status("OpenCode \u062f\u06d5\u0633\u062a\u06cc \u067e\u06ce \u0646\u06d5\u06a9\u0631\u062f \u2014 \u0644\u06c6\u06af \u0628\u0628\u06cc\u0646\u06d5.");
            log("ERROR starting opencode: " + e);
        } finally {
            synchronized (opencodeLock) { opencodeStarting = false; }
        }
    }

    private void waitForServer() {
        new Thread(() -> {
            long deadline = System.currentTimeMillis() + 180000;
            while (!destroyed && System.currentTimeMillis() < deadline) {
                try {
                    HttpURLConnection c = (HttpURLConnection)
                            new URL("http://127.0.0.1:" + PORT + "/").openConnection();
                    c.setConnectTimeout(2000);
                    c.setReadTimeout(2000);
                    int code = c.getResponseCode();
                    c.disconnect();
                    if (code >= 200 && code < 500) {
                        status("OpenCode \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u0627\u062a \u2014 http://127.0.0.1:" + PORT);
                        log("OpenCode web UI ready (HTTP " + code + ").");
                        ui.post(() -> {
                            loadOpenCodeWhenReady();
                            if (modeIncludesOpenCode()
                                    && (currentView == logPanel || currentView == webView
                                        || currentView == null))
                                show(webView);
                        });
                        return;
                    }
                } catch (Exception ignored) { }
                try { Thread.sleep(1000); } catch (InterruptedException e) { return; }
            }
            status("OpenCode did not answer in 3 min — see Log / Terminal.");
            log("Health check timed out. Try Terminal: opencode --version");
            // Keep waiting behind the loading overlay instead of a
            // dead end; loadWhenReady has its own cap + status.
            if (modeIncludesOpenCode()) loadOpenCodeWhenReady();
        }, "health").start();
    }

    private void restart() {
        new Thread(() -> {
            stopOpenCodeStack();
            stopClaudeStack();
            ui.post(() -> show(logPanel));
            if (!setupDone) setupAndStart();
            else {
                try { ensureConfig(); } catch (Exception ignored) { }
                writeClaudeDocs();
                if (modeIncludesOpenCode()) { startJarvisAdapter(); startOpenCode(); }
                if (modeIncludesClaude()) startClaudeStack();
            }
        }, "restart").start();
    }

    // ---------- terminal ----------

    private void ensureTerminal() {
        if (termProcess != null) return;
        if (!setupDone) {
            ui.post(() -> termView.append("\u0647\u06ce\u0634\u062a\u0627 \u0695\u06ce\u06a9\u062f\u06d5\u062e\u0631\u06ce\u062a\u2026 \u0686\u0627\u0648\u06d5\u0695\u06ce \u0628\u06a9\u06d5 \u062f\u06d5\u0631\u0647\u06ce\u0646\u0627\u0646 \u062a\u06d5\u0648\u0627\u0648 \u0628\u06ce\u062a.\n"));
            return;
        }
        try {
            termProcess = prootBuilder("/bin/sh", "-l").start();
            termStdin = termProcess.getOutputStream();
            pumpOutput(termProcess, true);
        } catch (Exception e) {
            ui.post(() -> termView.append("Terminal failed: " + e + "\n"));
        }
    }

    private void sendTermCommand() {
        String cmd = termInput.getText().toString();
        termInput.setText("");
        termView.append("$ " + cmd + "\n");
        if (cmd.startsWith("shizuku:")) {
            String hostCmd = cmd.substring("shizuku:".length()).trim();
            termInput.setText("");
            new Thread(() -> {
                String out = hostShell(hostCmd, true);
                ui.post(() -> {
                    termView.append(out + "\n");
                    termScroll.post(() -> termScroll.fullScroll(View.FOCUS_DOWN));
                });
            }).start();
            return;
        }
        termScroll.post(() -> termScroll.fullScroll(View.FOCUS_DOWN));
        ensureTerminal();
        if (termStdin == null) return;
        new Thread(() -> {
            try {
                termStdin.write((cmd + "\n").getBytes(StandardCharsets.UTF_8));
                termStdin.flush();
            } catch (IOException e) {
                ui.post(() -> termView.append("write failed: " + e + "\n"));
                termProcess = null;
                termStdin = null;
            }
        }).start();
    }


    // ---------- Access tab: permissions, Shizuku, settings intents ----------

    private void accessLog(String s) {
        ui.post(() -> {
            if (accessView != null) accessView.append(s + "\n");
            log(s);
        });
    }

    private String[] runtimePermissions() {
        List<String> p = new ArrayList<>();
        p.add(Manifest.permission.CAMERA);
        p.add(Manifest.permission.RECORD_AUDIO);
        p.add(Manifest.permission.ACCESS_FINE_LOCATION);
        p.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        p.add(Manifest.permission.READ_CONTACTS);
        p.add(Manifest.permission.WRITE_CONTACTS);
        p.add(Manifest.permission.READ_CALENDAR);
        p.add(Manifest.permission.WRITE_CALENDAR);
        p.add(Manifest.permission.READ_SMS);
        p.add(Manifest.permission.SEND_SMS);
        p.add(Manifest.permission.READ_PHONE_STATE);
        p.add(Manifest.permission.CALL_PHONE);
        p.add(Manifest.permission.READ_CALL_LOG);
        p.add(Manifest.permission.BODY_SENSORS);
        if (Build.VERSION.SDK_INT >= 29) p.add(Manifest.permission.ACTIVITY_RECOGNITION);
        if (Build.VERSION.SDK_INT >= 31) {
            p.add(Manifest.permission.BLUETOOTH_CONNECT);
            p.add(Manifest.permission.BLUETOOTH_SCAN);
            p.add(Manifest.permission.BLUETOOTH_ADVERTISE);
        }
        if (Build.VERSION.SDK_INT >= 33) {
            p.add(Manifest.permission.POST_NOTIFICATIONS);
            p.add(Manifest.permission.READ_MEDIA_IMAGES);
            p.add(Manifest.permission.READ_MEDIA_VIDEO);
            p.add(Manifest.permission.READ_MEDIA_AUDIO);
            p.add(Manifest.permission.NEARBY_WIFI_DEVICES);
        } else {
            p.add(Manifest.permission.READ_EXTERNAL_STORAGE);
            if (Build.VERSION.SDK_INT <= 28) p.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
        }
        return p.toArray(new String[0]);
    }

    public String permissionsStatus() {
        StringBuilder sb = new StringBuilder();
        for (String perm : runtimePermissions()) {
            sb.append(checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED
                    ? "granted " : "\u0695\u06d5\u062a \u06a9\u0631\u0627\u06cc\u06d5\u0648\u06d5  ").append(perm).append('\n');
        }
        return sb.toString();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions,
                                           int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        int granted = 0;
        for (int r : grantResults) if (r == PackageManager.PERMISSION_GRANTED) granted++;
        accessLog("\u0645\u06c6\u06b5\u06d5\u062a\u06d5\u06a9\u0627\u0646: " + granted + "/" + grantResults.length + " \u062f\u0631\u0627\u0646.");
        refreshAccess();
    }



    // ---------- 3.50 Ultron Pilot inside OpenCode + Claude chats ----
    private boolean pilotChatOn() {
        return PhoneAccessibilityService.pilotMode;
    }

    private void refreshPilotOrb() {
        if (pilotOrbView == null) return;
        String st = PhoneAccessibilityService.pilotState;
        int col;
        if (!pilotChatOn()) col = Color.rgb(120, 110, 105);
        else if ("tool".equals(st)) col = Color.rgb(255, 70, 50);
        else if ("thinking".equals(st)) col = Color.rgb(255, 140, 60);
        else if ("done".equals(st)) col = Color.rgb(163, 197, 133);
        else col = Color.rgb(220, 60, 45); // idle red orb, original
        pilotOrbView.setTextColor(col);
        float s = ("tool".equals(st) || "thinking".equals(st))
                && pilotChatOn()
                ? 1.25f + 0.2f * (float) Math.sin(
                        System.currentTimeMillis() / 180.0)
                : 1f;
        pilotOrbView.setScaleX(s);
        pilotOrbView.setScaleY(s);
    }

    private void refreshPilotChatToggle() {
        if (pilotChatBtn != null)
            pilotChatBtn.setText(pilotChatOn() ? " Pilot \u2713" : " Pilot");
        refreshPilotOrb();
    }

    private void togglePilotChat() {
        boolean on = !pilotChatOn();
        PhoneAccessibilityService.pilotMode = on;
        getSharedPreferences("cyber", MODE_PRIVATE).edit()
                .putBoolean("pilotChatMode", on).apply();
        if (on) {
            PhoneAccessibilityService.resume();
            PhoneAccessibilityService.mode = "drive";
            PhoneAccessibilityService.pilotState = "idle";
            if (PhoneAccessibilityService.instance == null) {
                new android.app.AlertDialog.Builder(this)
                        .setTitle("Ultron Pilot")
                        .setMessage("\u0628\u06c6 \u0626\u06d5\u0648\u06d5\u06cc Pilot \u0644\u06d5\u0646\u0627\u0648 OpenCode \u0648 Claude \u0626\u06cc\u0634 \u0628\u06a9\u0627\u062a\u060c \u06cc\u06d5\u06a9 \u062c\u0627\u0631 Cyber Yousf \u0644\u06d5 \u0695\u06ce\u06a9\u062e\u0633\u062a\u0646\u06d5\u06a9\u0627\u0646\u06cc Accessibility \u0686\u0627\u0644\u0627\u06a9 \u0628\u06a9\u06d5.\n\n"
                                + "Pilot \u0626\u06ce\u0633\u062a\u0627 \u062f\u0627\u06af\u06cc\u0631\u0633\u0627\u0648\u06d5 \u2014 \u0644\u06d5 \u0686\u0627\u062a\u06d5\u06a9\u06d5\u062f\u0627 \u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u0628\u0646\u0648\u0648\u0633\u06d5\u060c \u0628\u06c6 \u0646\u0645\u0648\u0648\u0646\u06d5: \u00ab\u062d\u0627\u0633\u06cc\u0628\u06d5 \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 \u0648 5+4 \u0628\u06a9\u06d5\u00bb")
                        .setPositiveButton("\u0686\u0627\u0644\u0627\u06a9\u06a9\u0631\u062f\u0646\u06cc Accessibility",
                                (d, w) -> {
                                    try {
                                        startActivity(new Intent(
                                                Settings.ACTION_ACCESSIBILITY_SETTINGS));
                                    } catch (Exception ignored) { }
                                })
                        .setNegativeButton("\u062f\u0648\u0627\u06cc\u06cc", null)
                        .show();
            } else if (statusView != null) {
                statusView.setText("Pilot \u062f\u0627\u06af\u06cc\u0631\u0633\u0627 \u2713 \u2014 \u0644\u06d5 \u0686\u0627\u062a\u06cc OpenCode \u06cc\u0627\u0646 Claude \u06a9\u0627\u0631\u06d5\u06a9\u06d5 \u0628\u0646\u0648\u0648\u0633\u06d5");
            }
        } else {
            PhoneAccessibilityService.stopWith("pilot-off");
            PhoneAccessibilityService.mode = "background";
            PhoneAccessibilityService.pilotState = "idle";
            if (PhoneAccessibilityService.instance != null)
                PhoneAccessibilityService.instance.hidePilotStop();
            if (statusView != null)
                statusView.setText("Pilot \u06a9\u0648\u0698\u0627\u06cc\u06d5\u0648\u06d5");
        }
        syncPilotPromptFiles();
        refreshPilotChatToggle();
        log("Ultron Pilot chat mode " + (on ? "ON" : "OFF"));
    }

    /** Pilot prompt block in AGENTS.md + CLAUDE.md ONLY while Pilot
     *  mode is on; separate OpenCode/Claude prompts respected. */
    private void syncPilotPromptFiles() {
        try {
            String text = pilotChatOn()
                    ? PilotLogic.pilotChatPrompt() : "";
            java.util.List<File> targets = new java.util.ArrayList<>();
            if (workspaceDir != null) {
                targets.add(new File(workspaceDir, "AGENTS.md"));
                targets.add(new File(workspaceDir, "CLAUDE.md"));
            }
            if (rootfsDir != null) {
                targets.add(new File(rootfsDir,
                        "root/.config/opencode/AGENTS.md"));
                targets.add(new File(rootfsDir, "root/.claude/CLAUDE.md"));
            }
            for (File f : targets) {
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                replaceMarkedPrompt(f, text,
                        "<!-- cyber-pilot-start -->",
                        "<!-- cyber-pilot-end -->",
                        "# Ultron Pilot (chat mode)\n");
            }
        } catch (Exception e) {
            log("Pilot prompt sync failed: " + e);
        }
    }

    // ---------- 3.49 Ultron Pilot (panel removed in 3.50; backend kept) ----------
    // Inspired by OpenUltron Pilot (github.com/codeWithNitish01/
    // OpenUltron, Apache-2.0). Native implementation on the existing
    // PhoneAccessibilityService snapshot/click/type infrastructure;
    // the brain is the user's own OpenCode free model or Claude/FCC
    // model via claude-chat POST /pilot/plan. No new keys, no Gemma
    // download, no PC link. Safety: ask Yes/No before send/post/buy/
    // delete/submit, never type secrets, refuse banking/password apps.
    private TextView pilotStatusView;
    private Button pilotModelBtn, pilotStartBtn, pilotStopBtn;
    private Button pilotTtsBtn, pilotContinueBtn;
    private EditText pilotTaskInput;
    private LinearLayout pilotStepsBox, pilotConfirmRow;
    private TextView pilotConfirmText;
    private volatile boolean pilotRunning = false;
    private volatile boolean pilotStopFlag = false;
    private volatile HttpURLConnection pilotConn = null;
    private final Object pilotConfirmLock = new Object();
    private volatile Boolean pilotConfirmAnswer = null;
    private String pilotTask = "";
    private final StringBuilder pilotHistory = new StringBuilder();
    private int pilotStepNo = 0;
    private View pilotOverlay = null;
    private android.speech.tts.TextToSpeech pilotTts = null;
    private static final int PILOT_MAX_STEPS = 25;
    private static final int PILOT_VOICE_REQ = 4711;

    private String pilotModelId() {
        return getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("pilotModel", "opencode/big-pickle");
    }

    private String pilotModelLabel() {
        String l = getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("pilotModelLabel", "");
        return l == null || l.isEmpty() ? pilotModelId() : l;
    }

    private void pilotSetStatus(String ku) {
        ui.post(() -> {
            if (pilotStatusView != null) {
                pilotStatusView.setTag(ku);
                pilotStatusView.setText(tr(ku));
            }
        });
    }

    private void pilotRefreshStatus() {
        boolean acc = PhoneAccessibilityService.instance != null;
        pilotSetStatus("دەستگەیشتن: " + (acc ? "چالاکە ✓" : "ناچالاکە — چالاکی بکە")
                + "\nمۆدێل: " + pilotModelLabel()
                + (pilotRunning ? "\nPilot کار دەکات… هەنگاو " + pilotStepNo
                        + " / " + PILOT_MAX_STEPS : ""));
        ui.post(() -> {
            if (pilotModelBtn != null)
                pilotModelBtn.setText(tr("مۆدێلی Pilot: ") + pilotModelLabel());
            if (pilotStartBtn != null) pilotStartBtn.setEnabled(!pilotRunning);
            if (pilotStopBtn != null) pilotStopBtn.setEnabled(pilotRunning);
        });
    }

    private LinearLayout buildPilotCard(LinearLayout accessCol) {
        LinearLayout card = accessCard(accessCol, "ic_eye", "Ultron Pilot");
        cardSubtitle(card, "مۆبایلەکەت بە نووسین یان دەنگ بەڕێوە ببە: شاشەکە دەخوێنێتەوە و هەنگاو بە هەنگاو کاری لەسەر دەکات بە مۆدێلی OpenCode یان Claude کە خۆت هەڵیدەبژێریت. پێش ناردن/بڵاوکردنەوە/کڕین/سڕینەوە دەپرسێت، و دەست لە ئەپی بانکی و پاسۆرد نادات.");
        cardSubtitle(card, "بە ئیلهام لە OpenUltron Pilot (Apache-2.0) — لەناو Cyber Yousf دروست کراوە، بە مۆدێلەکانی خۆت کاردەکات، کلیلی نوێ ناوێت.");
        pilotStatusView = new TextView(this);
        pilotStatusView.setTextColor(C_MUTED);
        pilotStatusView.setTextSize(12.5f);
        pilotStatusView.setPadding(0, dp(8), 0, 0);
        card.addView(pilotStatusView);
        pilotModelBtn = styledButton(card, "مۆدێلی Pilot: ", false,
                v -> pilotPickModel());
        btnIcon(pilotModelBtn, "ic_claude", 18, C_ACCENT);
        Button accBtn = styledButton(card, "چالاککردنی Accessibility", false,
                v -> {
                    try {
                        startActivity(new Intent(
                                Settings.ACTION_ACCESSIBILITY_SETTINGS));
                    } catch (Exception e) { log("pilot acc settings: " + e); }
                });
        btnIcon(accBtn, "ic_person", 18, C_ACCENT);
        pilotTaskInput = accessField(card,
                "کارەکە بنووسە… بۆ نموونە: حاسیبە بکەرەوە و 5+4 بکە");
        pilotTaskInput.setSingleLine(false);
        pilotTaskInput.setMinLines(2);
        pilotTaskInput.setGravity(Gravity.TOP | Gravity.START);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        rowLp.topMargin = dp(10);
        row.setLayoutParams(rowLp);
        pilotStartBtn = makeButton("دەست پێ بکە", true, v -> pilotStart(false));
        btnIcon(pilotStartBtn, "ic_bolt", 17, C_ON_GREEN);
        LinearLayout.LayoutParams lp1 = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f);
        lp1.setMargins(dp(4), 0, dp(4), 0);
        pilotStartBtn.setLayoutParams(lp1);
        row.addView(pilotStartBtn);
        Button voiceBtn = makeButton("دەنگ", false, v -> pilotVoice());
        btnIcon(voiceBtn, "ic_pulse", 17, C_ACCENT);
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lp2.setMargins(dp(4), 0, dp(4), 0);
        voiceBtn.setLayoutParams(lp2);
        row.addView(voiceBtn);
        pilotStopBtn = makeButton("وەستان ■", false, v -> pilotStop());
        LinearLayout.LayoutParams lp3 = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lp3.setMargins(dp(4), 0, dp(4), 0);
        pilotStopBtn.setLayoutParams(lp3);
        pilotStopBtn.setEnabled(false);
        row.addView(pilotStopBtn);
        card.addView(row);
        pilotContinueBtn = styledButton(card, "بەردەوام بە", true,
                v -> pilotStart(true));
        pilotContinueBtn.setVisibility(View.GONE);
        pilotTtsBtn = styledButton(card, "", false, v -> {
            boolean on = !getSharedPreferences("cyber", MODE_PRIVATE)
                    .getBoolean("pilotTts", false);
            getSharedPreferences("cyber", MODE_PRIVATE).edit()
                    .putBoolean("pilotTts", on).apply();
            pilotTtsRefresh();
        });
        btnIcon(pilotTtsBtn, "ic_chat", 18, C_ACCENT);
        pilotTtsRefresh();
        Button overlayBtn = styledButton(card,
                "دوگمەی وەستان لەسەر شاشە (مۆڵەتی پیشاندان)", false, v -> {
                    try {
                        if (Build.VERSION.SDK_INT >= 23
                                && !Settings.canDrawOverlays(this)) {
                            startActivity(new Intent(
                                    Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                    Uri.parse("package:" + getPackageName())));
                        } else {
                            pilotSetStatus("دوگمەی وەستانی سەر شاشە ئامادەیە — کاتێک Pilot کار دەکات دەردەکەوێت.");
                        }
                    } catch (Exception e) { log("pilot overlay perm: " + e); }
                });
        btnIcon(overlayBtn, "ic_layers", 18, C_ACCENT);
        pilotConfirmRow = new LinearLayout(this);
        pilotConfirmRow.setOrientation(LinearLayout.VERTICAL);
        pilotConfirmRow.setVisibility(View.GONE);
        pilotConfirmText = new TextView(this);
        pilotConfirmText.setTextColor(C_TEXT);
        pilotConfirmText.setTextSize(15);
        pilotConfirmText.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        pilotConfirmText.setPadding(0, dp(12), 0, dp(4));
        pilotConfirmRow.addView(pilotConfirmText);
        LinearLayout crow = new LinearLayout(this);
        crow.setOrientation(LinearLayout.HORIZONTAL);
        crow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        Button yes = makeButton("بەڵێ", true, v -> pilotAnswerConfirm(true));
        LinearLayout.LayoutParams ylp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        ylp.setMargins(dp(4), 0, dp(4), 0);
        yes.setLayoutParams(ylp);
        crow.addView(yes);
        Button no = makeButton("نا", false, v -> pilotAnswerConfirm(false));
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        nlp.setMargins(dp(4), 0, dp(4), 0);
        no.setLayoutParams(nlp);
        crow.addView(no);
        pilotConfirmRow.addView(crow);
        card.addView(pilotConfirmRow);
        sectionLabel(card, "ic_log", "هەنگاوەکان");
        pilotStepsBox = new LinearLayout(this);
        pilotStepsBox.setOrientation(LinearLayout.VERTICAL);
        card.addView(pilotStepsBox);
        pilotRefreshStatus();
        return card;
    }

    private void pilotTtsRefresh() {
        boolean on = getSharedPreferences("cyber", MODE_PRIVATE)
                .getBoolean("pilotTts", false);
        if (pilotTtsBtn != null)
            pilotTtsBtn.setText(tr("وەڵامی دەنگی: ")
                    + (on ? tr("چالاکە") : tr("ناچالاکە")));
    }

    private void pilotSpeak(String text) {
        if (!getSharedPreferences("cyber", MODE_PRIVATE)
                .getBoolean("pilotTts", false) || text == null
                || text.trim().isEmpty()) return;
        ui.post(() -> {
            try {
                if (pilotTts == null) {
                    pilotTts = new android.speech.tts.TextToSpeech(this,
                            status -> {
                                if (status == android.speech.tts
                                        .TextToSpeech.SUCCESS && pilotTts != null) {
                                    pilotTts.setLanguage("en".equals(appLang)
                                            ? java.util.Locale.US
                                            : new java.util.Locale("ar"));
                                    pilotTts.speak(text,
                                            android.speech.tts.TextToSpeech
                                                    .QUEUE_FLUSH, null, "pilot");
                                }
                            });
                } else {
                    pilotTts.speak(text, android.speech.tts.TextToSpeech
                            .QUEUE_FLUSH, null, "pilot");
                }
            } catch (Exception e) { log("pilot tts: " + e); }
        });
    }

    private void pilotVoice() {
        try {
            Intent i = new Intent(
                    android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            i.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            i.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE,
                    "en".equals(appLang) ? "en-US"
                            : "ar".equals(appLang) ? "ar-IQ" : "ckb-IQ");
            i.putExtra(android.speech.RecognizerIntent.EXTRA_PROMPT,
                    tr("کارەکە بڵێ…"));
            startActivityForResult(i, PILOT_VOICE_REQ);
        } catch (Exception e) {
            pilotSetStatus("ناسینەوەی دەنگ لەم مۆبایلەدا نییە — کارەکە بنووسە.");
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode,
                                    Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PILOT_VOICE_REQ && resultCode == RESULT_OK
                && data != null) {
            java.util.ArrayList<String> r = data.getStringArrayListExtra(
                    android.speech.RecognizerIntent.EXTRA_RESULTS);
            if (r != null && !r.isEmpty() && pilotTaskInput != null) {
                pilotTaskInput.setText(r.get(0));
                pilotStart(false);
            }
        }
    }

    /** Chat server (claude-chat.py) also serves /pilot/plan and
     *  /models; start it standalone so Pilot works in OpenCode-only
     *  mode too, without the Claude bundle/FCC. */
    private boolean ensurePilotServer() {
        String health = "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/health";
        if (httpOkQuick(health)) return true;
        try {
            File chatBin = new File(rootfsDir, "usr/local/bin/claude-chat");
            chatBin.getParentFile().mkdirs();
            try (InputStream in = getAssets().open("claude-chat.py");
                 OutputStream os = new FileOutputStream(chatBin)) {
                copy(in, os);
            }
            chmod(chatBin, 0755);
            if (claudeChatProcess == null
                    || processExit(claudeChatProcess) != null) {
                claudeChatProcess = prootBuilder("/bin/sh", "-c",
                        "exec python3 /usr/local/bin/claude-chat").start();
                pumpOutput(claudeChatProcess, false);
            }
        } catch (Exception e) {
            log("pilot server start: " + e);
            return false;
        }
        long end = System.currentTimeMillis() + 60000;
        while (System.currentTimeMillis() < end && !pilotStopFlag) {
            if (httpOkQuick(health)) return true;
            try { Thread.sleep(500); } catch (InterruptedException e) {
                return false;
            }
        }
        return httpOkQuick(health);
    }

    private String pilotHttpGet(String url, int timeoutMs) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(5000);
        c.setReadTimeout(timeoutMs);
        try (BufferedReader br = new BufferedReader(new InputStreamReader(
                c.getInputStream(), StandardCharsets.UTF_8))) {
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line);
            return sb.toString();
        } finally { c.disconnect(); }
    }

    private void pilotPickModel() {
        pilotSetStatus("لیستی مۆدێلەکان نوێ دەکرێتەوە لە OpenCode و Claude…");
        new Thread(() -> {
            final java.util.List<String[]> items = new ArrayList<>();
            try {
                ensurePilotServer();
                String body = pilotHttpGet("http://127.0.0.1:"
                        + CLAUDE_CHAT_PORT + "/models", 30000);
                org.json.JSONArray arr = new org.json.JSONObject(body)
                        .optJSONArray("models");
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject m = arr.optJSONObject(i);
                        if (m == null) continue;
                        String group = m.optString("group");
                        if (!group.equals("opencode") && !group.equals("claude")
                                && !group.equals("fcc")
                                && !group.equals("custom")) continue;
                        items.add(new String[]{m.optString("id"),
                                m.optString("label", m.optString("id"))});
                    }
                }
            } catch (Exception e) {
                log("pilot models: " + e);
            }
            if (items.isEmpty()) {
                // offline fallback so the picker never dead-ends
                items.add(new String[]{"opencode/big-pickle",
                        "big-pickle (OpenCode خۆڕایی)"});
                items.add(new String[]{"opencode/deepseek-v4.1-flash-free",
                        "deepseek-v4.1-flash-free (OpenCode خۆڕایی)"});
                items.add(new String[]{"sonnet", "Sonnet (Claude · FCC)"});
                items.add(new String[]{"opus", "Opus (Claude · FCC)"});
                items.add(new String[]{"haiku", "Haiku (Claude · FCC)"});
            }
            ui.post(() -> {
                pilotRefreshStatus();
                String[] labels = new String[items.size()];
                int checked = -1;
                for (int i = 0; i < items.size(); i++) {
                    labels[i] = items.get(i)[1];
                    if (items.get(i)[0].equals(pilotModelId())) checked = i;
                }
                new android.app.AlertDialog.Builder(this)
                        .setTitle(tr("مۆدێلی Pilot هەڵبژێرە"))
                        .setSingleChoiceItems(labels, checked, (d, which) -> {
                            getSharedPreferences("cyber", MODE_PRIVATE).edit()
                                    .putString("pilotModel", items.get(which)[0])
                                    .putString("pilotModelLabel",
                                            items.get(which)[1])
                                    .apply();
                            pilotRefreshStatus();
                            d.dismiss();
                        })
                        .setNegativeButton(tr("داخستن"), null)
                        .show();
            });
        }, "pilot-models").start();
    }

    private void pilotAddCard(String titleKu, String detail) {
        ui.post(() -> {
            if (pilotStepsBox == null) return;
            LinearLayout c = new LinearLayout(this);
            c.setOrientation(LinearLayout.VERTICAL);
            c.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
            c.setPadding(dp(12), dp(9), dp(12), dp(9));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT);
            lp.topMargin = dp(8);
            c.setLayoutParams(lp);
            TextView t = new TextView(this);
            t.setText(tr(titleKu));
            t.setTextColor(C_TEXT);
            t.setTextSize(14);
            c.addView(t);
            if (detail != null && !detail.trim().isEmpty()) {
                TextView d = new TextView(this);
                d.setText(detail.trim());
                d.setTextColor(C_MUTED);
                d.setTextSize(12.5f);
                d.setPadding(0, dp(4), 0, 0);
                d.setVisibility(View.GONE); // thinking closed, tap opens
                c.addView(d);
                t.setOnClickListener(v -> d.setVisibility(
                        d.getVisibility() == View.VISIBLE
                                ? View.GONE : View.VISIBLE));
            }
            pilotStepsBox.addView(c);
            while (pilotStepsBox.getChildCount() > 40)
                pilotStepsBox.removeViewAt(0);
        });
    }

    private void pilotAnswerConfirm(boolean yes) {
        synchronized (pilotConfirmLock) {
            pilotConfirmAnswer = yes;
            pilotConfirmLock.notifyAll();
        }
        ui.post(() -> {
            if (pilotConfirmRow != null)
                pilotConfirmRow.setVisibility(View.GONE);
        });
    }

    /** Blocks the pilot thread until Yes/No or stop. */
    private boolean pilotAsk(String questionKu) {
        synchronized (pilotConfirmLock) { pilotConfirmAnswer = null; }
        ui.post(() -> {
            if (pilotConfirmText != null) {
                pilotConfirmText.setTag(questionKu);
                pilotConfirmText.setText(tr(questionKu));
            }
            if (pilotConfirmRow != null)
                pilotConfirmRow.setVisibility(View.VISIBLE);
        });
        pilotSpeak(tr(questionKu));
        long end = System.currentTimeMillis() + 180000;
        synchronized (pilotConfirmLock) {
            while (pilotConfirmAnswer == null && !pilotStopFlag
                    && System.currentTimeMillis() < end) {
                try { pilotConfirmLock.wait(500); }
                catch (InterruptedException e) { break; }
            }
            Boolean a = pilotConfirmAnswer;
            pilotConfirmAnswer = null;
            ui.post(() -> {
                if (pilotConfirmRow != null)
                    pilotConfirmRow.setVisibility(View.GONE);
            });
            return a != null && a;
        }
    }

    private void pilotStop() {
        pilotStopFlag = true;
        PhoneAccessibilityService.stopWith("pilot-stop");
        HttpURLConnection c = pilotConn;
        if (c != null) {
            new Thread(c::disconnect, "pilot-stop-disconnect").start();
        }
        synchronized (pilotConfirmLock) { pilotConfirmLock.notifyAll(); }
        pilotHideOverlay();
        pilotSetStatus("وەستێنرا ■");
    }

    private void pilotShowOverlay() {
        ui.post(() -> {
            try {
                if (pilotOverlay != null) return;
                if (Build.VERSION.SDK_INT >= 23
                        && !Settings.canDrawOverlays(this)) return;
                Button b = new Button(this);
                b.setText(tr("وەستان ■"));
                b.setAllCaps(false);
                b.setTextColor(C_ON_GREEN);
                b.setTextSize(15);
                b.setBackground(roundedBg(Color.rgb(178, 58, 42), 0, 28));
                b.setPadding(dp(18), dp(10), dp(18), dp(10));
                b.setOnClickListener(v -> pilotStop());
                WindowManager wm = (WindowManager)
                        getSystemService(WINDOW_SERVICE);
                WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        Build.VERSION.SDK_INT >= 26
                                ? WindowManager.LayoutParams
                                        .TYPE_APPLICATION_OVERLAY
                                : WindowManager.LayoutParams.TYPE_PHONE,
                        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                        android.graphics.PixelFormat.TRANSLUCENT);
                p.gravity = Gravity.TOP | Gravity.END;
                p.x = dp(12); p.y = dp(90);
                wm.addView(b, p);
                pilotOverlay = b;
            } catch (Exception e) { log("pilot overlay: " + e); }
        });
    }

    private void pilotHideOverlay() {
        ui.post(() -> {
            try {
                if (pilotOverlay != null) {
                    WindowManager wm = (WindowManager)
                            getSystemService(WINDOW_SERVICE);
                    wm.removeView(pilotOverlay);
                }
            } catch (Exception ignored) { }
            pilotOverlay = null;
        });
    }

    private void pilotStart(boolean resume) {
        if (pilotRunning) return;
        String task = pilotTaskInput == null ? ""
                : pilotTaskInput.getText().toString().trim();
        if (!resume) {
            if (task.isEmpty()) {
                pilotSetStatus("سەرەتا کارەکە بنووسە یان بە دەنگ بڵێ.");
                return;
            }
            pilotTask = task;
            pilotHistory.setLength(0);
            pilotStepNo = 0;
            ui.post(() -> {
                if (pilotStepsBox != null) pilotStepsBox.removeAllViews();
            });
        } else if (!task.isEmpty()) {
            pilotTask = task;
        }
        if (pilotTask.isEmpty()) {
            pilotSetStatus("سەرەتا کارەکە بنووسە یان بە دەنگ بڵێ.");
            return;
        }
        pilotStopFlag = false;
        pilotRunning = true;
        ui.post(() -> {
            if (pilotContinueBtn != null)
                pilotContinueBtn.setVisibility(View.GONE);
        });
        pilotRefreshStatus();
        new Thread(this::pilotRun, "ultron-pilot").start();
    }

    private void pilotFinish(String statusKu, boolean offerContinue) {
        pilotRunning = false;
        pilotHideOverlay();
        PhoneAccessibilityService.mode = "background";
        PhoneAccessibilityService.resume();
        ui.post(() -> {
            if (pilotContinueBtn != null)
                pilotContinueBtn.setVisibility(offerContinue
                        ? View.VISIBLE : View.GONE);
        });
        pilotSetStatus(statusKu);
        pilotRefreshStatus();
    }

    private void pilotRun() {
        try {
            // 1) instant commands, no model
            if (pilotStepNo == 0 && pilotHistory.length() == 0) {
                String[] inst = PilotLogic.parseInstantExtra(pilotTask);
                if (inst == null) inst = FastLogic.parseInstant(pilotTask);
                if (inst != null) {
                    String r = pilotInstant(inst[0], inst[1]);
                    pilotAddCard("کۆماندی خێرا: " + inst[0]
                            + (inst[1].isEmpty() ? "" : " " + inst[1]), r);
                    pilotSpeak(r);
                    pilotFinish(r, false);
                    return;
                }
            }
            // 2) model loop
            if (PhoneAccessibilityService.instance == null) {
                pilotAddCard("Accessibility ناچالاکە",
                        "دوگمەی «چالاککردنی Accessibility» دابگرە و Cyber Yousf چالاک بکە، ئینجا دیسان دەست پێ بکە.");
                pilotFinish("Accessibility ناچالاکە — چالاکی بکە و دیسان هەوڵ بدە.", true);
                return;
            }
            if (!ensurePilotServer()) {
                pilotFinish("سێرڤەری ناوخۆیی وەڵام نادات — ڕیستارت دابگرە و دیسان هەوڵ بدە.", true);
                return;
            }
            PhoneAccessibilityService.resume();
            PhoneAccessibilityService.mode = "drive";
            pilotShowOverlay();
            pilotAddCard("Pilot دەست پێ دەکات بە مۆدێلی " + pilotModelLabel(),
                    pilotTask);
            int stepsThisRun = 0;
            while (!pilotStopFlag && stepsThisRun < PILOT_MAX_STEPS) {
                PhoneAccessibilityService acc =
                        PhoneAccessibilityService.instance;
                if (acc == null) {
                    pilotFinish("Accessibility وەستا — چالاکی بکەرەوە و بەردەوام بە.", true);
                    return;
                }
                String pkg = acc.windowPackage();
                if (PilotLogic.sensitiveApp(pkg, "")) {
                    pilotAddCard("ڕەت کرایەوە: ئەپی هەستیار",
                            pkg + " — Pilot دەست لە ئەپی بانکی/پارەدان/پاسۆرد نادات.");
                    pilotFinish("ئەپێکی هەستیارە، Pilot وەستا بۆ پاراستنت.", false);
                    return;
                }
                String screen = acc.snapshot("concise", false);
                if (screen.length() > 12000)
                    screen = screen.substring(0, 12000);
                String obs = "";
                java.util.regex.Matcher om = java.util.regex.Pattern
                        .compile("obs=(\\S+)").matcher(screen);
                if (om.find()) obs = om.group(1);
                pilotStepNo++;
                stepsThisRun++;
                pilotRefreshStatus();
                String prompt = PilotLogic.buildPrompt(pilotTask, screen,
                        pilotHistory.toString(), appLang);
                org.json.JSONObject plan = pilotPlanCall(prompt);
                if (pilotStopFlag) break;
                if (plan == null || !plan.optBoolean("ok")) {
                    String kind = plan == null ? "error"
                            : plan.optString("kind", "error");
                    String err = plan == null ? "پەیوەندی پچڕا"
                            : plan.optString("error", "هەڵە");
                    if (kind.equals("limit")) {
                        pilotAddCard("سنووری مۆدێلەکە گەیشت",
                                err + "\nمۆدێلێکی تر هەڵبژێرە و «بەردەوام بە» دابگرە — کارەکە و هەنگاوەکان پارێزراون.");
                        pilotFinish("سنووری مۆدێلی " + pilotModelLabel()
                                + " گەیشت — مۆدێل بگۆڕە و بەردەوام بە.", true);
                    } else {
                        pilotAddCard("هەڵەی مۆدێل", err);
                        pilotFinish("هەڵە ڕوویدا — «بەردەوام بە» دابگرە بۆ دووبارە هەوڵدان.", true);
                    }
                    return;
                }
                PilotLogic.Step step =
                        PilotLogic.parseStep(plan.optString("text"));
                if (!step.valid()) {
                    pilotHistory.append(pilotStepNo)
                            .append(". model reply unusable, reply JSON only\n");
                    pilotAddCard("وەڵامی مۆدێلەکە نەخوێنرایەوە",
                            plan.optString("text"));
                    continue;
                }
                String result = pilotExecute(step, screen, obs);
                pilotHistory.append(pilotStepNo).append(". ")
                        .append(step.describe()).append(" -> ")
                        .append(result.length() > 160
                                ? result.substring(0, 160) : result)
                        .append("\n");
                if (step.action.equals("done")) {
                    String say = step.say.isEmpty() ? "تەواو بوو ✓" : step.say;
                    pilotAddCard("تەواو بوو ✓", say);
                    pilotSpeak(say);
                    pilotFinish(say, false);
                    return;
                }
                if (result.equals("USER-NO")) {
                    pilotFinish("بە هەڵبژاردنی خۆت وەستا.", true);
                    return;
                }
                if (result.equals("REFUSED")) {
                    pilotFinish("Pilot ئەو هەنگاوەی ڕەت کردەوە بۆ پاراستنت.", true);
                    return;
                }
                pilotSleep(700);
            }
            if (pilotStopFlag) {
                pilotAddCard("وەستێنرا ■", "");
                pilotFinish("وەستێنرا ■ — «بەردەوام بە» لە هەمان شوێنەوە دەست پێ دەکاتەوە.", true);
            } else {
                pilotAddCard("گەیشتە " + PILOT_MAX_STEPS + " هەنگاو",
                        "ئەگەر کارەکە هێشتا تەواو نەبووە «بەردەوام بە» دابگرە.");
                pilotFinish("گەیشتە سنووری هەنگاوەکان — بەردەوام بە؟", true);
            }
        } catch (Exception e) {
            log("pilot run: " + e);
            pilotFinish("هەڵەی Pilot: " + e.getMessage(), true);
        }
    }

    private void pilotSleep(long ms) {
        long end = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < end && !pilotStopFlag) {
            try { Thread.sleep(50); } catch (InterruptedException e) { return; }
        }
    }

    private org.json.JSONObject pilotPlanCall(String prompt) {
        HttpURLConnection c = null;
        try {
            org.json.JSONObject body = new org.json.JSONObject();
            body.put("model", pilotModelId());
            body.put("prompt", prompt);
            c = (HttpURLConnection) new URL("http://127.0.0.1:"
                    + CLAUDE_CHAT_PORT + "/pilot/plan").openConnection();
            pilotConn = c;
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setConnectTimeout(10000);
            c.setReadTimeout(180000);
            c.setRequestProperty("Content-Type", "application/json");
            try (OutputStream os = c.getOutputStream()) {
                os.write(body.toString().getBytes(StandardCharsets.UTF_8));
            }
            StringBuilder sb = new StringBuilder();
            try (BufferedReader br = new BufferedReader(new InputStreamReader(
                    c.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
            return new org.json.JSONObject(sb.toString());
        } catch (Exception e) {
            if (pilotStopFlag) return null;
            try {
                return new org.json.JSONObject()
                        .put("ok", false).put("kind", "error")
                        .put("error", String.valueOf(e.getMessage()));
            } catch (Exception ignored) { return null; }
        } finally {
            pilotConn = null;
            if (c != null) c.disconnect();
        }
    }

    /** Execute one step with safety gates. Returns result text, or
     *  USER-NO / REFUSED sentinels. */
    private String pilotExecute(PilotLogic.Step step, String screen,
                                String obs) {
        PhoneAccessibilityService acc = PhoneAccessibilityService.instance;
        if (acc == null) return "FAIL accessibility-off";
        String[] lab = PilotLogic.snapshotLabel(screen, step.id);
        String title = "هەنگاو " + pilotStepNo + ": " + step.describe()
                + (lab[0].isEmpty() ? "" : " — " + lab[0]);
        // safety: secret field typing refused outright
        if (step.action.equals("type")
                && (PilotLogic.secretField(lab[0], lab[1])
                    || screen.contains("#" + step.id + " ")
                        && pilotLineHasPassword(screen, step.id))) {
            pilotAddCard(title, "ڕەت کرایەوە: Pilot پاسۆرد/کۆد نانووسێت. خۆت بینووسە.");
            return "REFUSED";
        }
        boolean risky = (step.action.equals("tap")
                || step.action.equals("type"))
                && PilotLogic.riskyLabel(lab[0], lab[1]);
        if (risky) {
            boolean yes = pilotAsk("Pilot دەیەوێت ئەمە دابگرێت: «"
                    + (lab[0].isEmpty() ? step.describe() : lab[0])
                    + "» — ڕێگە دەدەیت؟");
            if (!yes) {
                pilotAddCard(title, "تۆ ڕێگەت نەدا — نەکرا.");
                return "USER-NO";
            }
        }
        String result;
        switch (step.action) {
            case "tap":
                if (step.id >= 0) result = acc.clickId(step.id, obs, true);
                else if (step.x >= 0 && step.y >= 0)
                    result = acc.clickXy(step.x, step.y, false)
                            ? "OK tapxy" : "FAIL tapxy";
                else if (!step.text.isEmpty())
                    result = acc.clickTarget(step.text, true);
                else result = "FAIL tap-no-target";
                break;
            case "scroll":
                result = acc.scrollDir(!"up".equals(step.text), true);
                break;
            case "type":
                result = acc.typeInto(step.text, step.id, lab[0], false);
                break;
            case "open_app":
                result = pilotOpenApp(step.app);
                break;
            case "back": case "home": case "recents":
            case "notifications":
                result = acc.global(step.action)
                        ? "OK " + step.action : "FAIL " + step.action;
                break;
            case "wait":
                pilotSleep(step.seconds * 1000L);
                result = "OK waited " + step.seconds + "s";
                break;
            case "ask_user": {
                boolean yes = pilotAsk(step.question.isEmpty()
                        ? "بەردەوام بم؟" : step.question);
                result = yes ? "user said YES" : "USER-NO";
                break;
            }
            case "done":
                result = "OK done";
                break;
            default:
                result = "FAIL unknown-action";
        }
        pilotAddCard(title, (step.thought.isEmpty() ? "" : step.thought + "\n")
                + result);
        return result;
    }

    private boolean pilotLineHasPassword(String screen, int id) {
        String prefix = "#" + id + " ";
        for (String line : screen.split("\n"))
            if (line.startsWith(prefix))
                return line.contains(" password")
                        || line.contains("(password)")
                        || line.contains("(secret)");
        return false;
    }

    private String pilotOpenApp(String target) {
        if (target == null || target.trim().isEmpty())
            return "FAIL open-no-app";
        String t = target.trim();
        if (PilotLogic.sensitiveApp(t, t))
            return "REFUSED sensitive-app";
        try {
            Intent launch = getPackageManager()
                    .getLaunchIntentForPackage(t);
            String pkg = t;
            if (launch == null) {
                String want = FastLogic.norm(t);
                int bestScore = 0;
                for (android.content.pm.ApplicationInfo ai
                        : getPackageManager().getInstalledApplications(0)) {
                    String label = String.valueOf(
                            getPackageManager().getApplicationLabel(ai));
                    int score = FastLogic.score(label, ai.packageName, t);
                    if (score > bestScore) {
                        bestScore = score;
                        pkg = ai.packageName;
                    }
                }
                if (bestScore < 44) return "FAIL app-not-found: " + t;
                launch = getPackageManager().getLaunchIntentForPackage(pkg);
            }
            if (launch == null) return "FAIL app-no-launcher: " + pkg;
            if (PilotLogic.sensitiveApp(pkg, t))
                return "REFUSED sensitive-app";
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(launch);
            return "OK opened " + pkg;
        } catch (Exception e) {
            return "FAIL open: " + e.getMessage();
        }
    }

    /** Instant no-model commands. Returns a Kurdish result line. */
    private String pilotInstant(String verb, String arg) {
        try {
            switch (verb) {
                case "flashlight": {
                    android.hardware.camera2.CameraManager cm =
                            (android.hardware.camera2.CameraManager)
                                    getSystemService(CAMERA_SERVICE);
                    String camId = null;
                    for (String id : cm.getCameraIdList()) {
                        Boolean flash = cm.getCameraCharacteristics(id)
                                .get(android.hardware.camera2
                                        .CameraCharacteristics
                                        .FLASH_INFO_AVAILABLE);
                        if (Boolean.TRUE.equals(flash)) { camId = id; break; }
                    }
                    if (camId == null) return "فلاش لەم مۆبایلەدا نییە.";
                    boolean on = !"off".equals(arg);
                    if ("toggle".equals(arg)) {
                        boolean cur = getSharedPreferences("cyber",
                                MODE_PRIVATE).getBoolean("pilotTorch", false);
                        on = !cur;
                    }
                    cm.setTorchMode(camId, on);
                    getSharedPreferences("cyber", MODE_PRIVATE).edit()
                            .putBoolean("pilotTorch", on).apply();
                    return on ? "چراکە داگیرسا ✓" : "چراکە کوژایەوە ✓";
                }
                case "volume": {
                    android.media.AudioManager am =
                            (android.media.AudioManager)
                                    getSystemService(AUDIO_SERVICE);
                    int dir = "up".equals(arg)
                            ? android.media.AudioManager.ADJUST_RAISE
                            : "down".equals(arg)
                            ? android.media.AudioManager.ADJUST_LOWER
                            : android.media.AudioManager.ADJUST_MUTE;
                    am.adjustStreamVolume(
                            android.media.AudioManager.STREAM_MUSIC, dir,
                            android.media.AudioManager.FLAG_SHOW_UI);
                    return "دەنگەکە گۆڕا ✓";
                }
                case "battery": {
                    android.os.BatteryManager bm =
                            (android.os.BatteryManager)
                                    getSystemService(BATTERY_SERVICE);
                    int pct = bm.getIntProperty(
                            android.os.BatteryManager
                                    .BATTERY_PROPERTY_CAPACITY);
                    Intent bi = registerReceiver(null,
                            new android.content.IntentFilter(
                                    Intent.ACTION_BATTERY_CHANGED));
                    int st = bi == null ? -1 : bi.getIntExtra(
                            android.os.BatteryManager.EXTRA_STATUS, -1);
                    boolean charging = st == android.os.BatteryManager
                            .BATTERY_STATUS_CHARGING
                            || st == android.os.BatteryManager
                            .BATTERY_STATUS_FULL;
                    return "پاتری: " + pct + "%"
                            + (charging ? " — شەحن دەبێت ⚡" : "");
                }
                case "alarm": {
                    String[] hm = arg.split(":");
                    Intent i = new Intent(
                            android.provider.AlarmClock.ACTION_SET_ALARM);
                    i.putExtra(android.provider.AlarmClock.EXTRA_HOUR,
                            Integer.parseInt(hm[0]));
                    i.putExtra(android.provider.AlarmClock.EXTRA_MINUTES,
                            Integer.parseInt(hm[1]));
                    i.putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI,
                            true);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    return "ئەلارم دانرا بۆ " + arg + " ✓";
                }
                case "timer": {
                    Intent i = new Intent(
                            android.provider.AlarmClock.ACTION_SET_TIMER);
                    i.putExtra(android.provider.AlarmClock.EXTRA_LENGTH,
                            Integer.parseInt(arg));
                    i.putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI,
                            true);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    return "تایمەر دانرا (" + arg + " چرکە) ✓";
                }
                case "open":
                    return pilotOpenApp(arg);
                case "back": case "home": case "recents":
                case "notifications": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    PhoneAccessibilityService.resume();
                    return acc.global(verb) ? "تەواو بوو ✓"
                            : "نەکرا — دیسان هەوڵ بدە.";
                }
                case "scroll-down": case "scroll-up": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    PhoneAccessibilityService.resume();
                    return acc.scrollDir(verb.equals("scroll-down"), true);
                }
                case "tap": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    if (PilotLogic.riskyLabel(arg, "")) {
                        boolean yes = pilotAsk("Pilot دەیەوێت «" + arg
                                + "» دابگرێت — ڕێگە دەدەیت؟");
                        if (!yes) return "تۆ ڕێگەت نەدا — نەکرا.";
                    }
                    PhoneAccessibilityService.resume();
                    PhoneAccessibilityService.mode = "drive";
                    try { return acc.clickTarget(arg, true); }
                    finally {
                        PhoneAccessibilityService.mode = "background";
                    }
                }
                case "id": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    PhoneAccessibilityService.resume();
                    return acc.clickId(Integer.parseInt(arg), "", true);
                }
                case "type": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    PhoneAccessibilityService.resume();
                    return acc.typeFocused(arg);
                }
                case "wait": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    return acc.waitNode(arg, 15)
                            ? "دۆزرایەوە: " + arg : "نەدۆزرایەوە: " + arg;
                }
                case "snapshot": {
                    PhoneAccessibilityService acc =
                            PhoneAccessibilityService.instance;
                    if (acc == null)
                        return "Accessibility ناچالاکە — چالاکی بکە.";
                    String s = acc.snapshot("concise", false);
                    return s.length() > 1500 ? s.substring(0, 1500) : s;
                }
                default:
                    return "کۆماندەکە نەناسرایەوە.";
            }
        } catch (Exception e) {
            return "هەڵە: " + e.getMessage();
        }
    }

    private void refreshAccess() {
        ui.post(() -> {
            if (accessView == null) return;
            String[] nc = readNetidConfig();
            if (macCurrentView != null) macCurrentView.setText(nc[1]);
            if (virtMacInput != null && !virtMacInput.isFocused()) {
                virtMacInput.setText(nc[1]);
            }
            if (shizukuStatusView != null) shizukuStatusView.setText(shizukuStatus());
            accessView.setText(
                    "\u067e\u0627\u062a\u0631\u06cc Unrestricted: "
                    + (batteryUnrestricted() ? "\u2713" : "\u2717 \u2014 \u0644\u06d5 \u062e\u0648\u0627\u0631\u06d5\u0648\u06d5 \u0686\u0627\u0644\u0627\u06a9\u06cc \u0628\u06a9\u06d5")
                    + "\n\u0626\u0627\u06af\u0627\u062f\u0627\u0631\u06cc: "
                    + (notificationsEnabled() ? "\u2713" : "\u2717 \u2014 \u0686\u0627\u0644\u0627\u06a9\u06cc \u0628\u06a9\u06d5")
                    + "\nShizuku: " + shizukuStatus() + "\n"
                    + "Root: " + rootStatus() + "\n"
                    + "\u062f\u06d5\u0633\u062a\u06af\u06d5\u06cc\u0634\u062a\u0646: " + (PhoneAccessibilityService.instance != null
                        ? "\u0686\u0627\u0644\u0627\u06a9\u06d5" : "\u0646\u0627\u0686\u0627\u0644\u0627\u06a9\u06d5"));
            refreshJarvisKeysUi();
            applyAppLanguage(rootView);
            updateLangUi();
            updateAgentModeUi();
        });
    }

    private EditText accessField(LinearLayout col, String hint) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setTextColor(C_TEXT);
        e.setHintTextColor(Color.rgb(168, 156, 141));
        e.setTextSize(15);
        e.setSingleLine(true);
        e.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        e.setPadding(dp(16), dp(14), dp(16), dp(14));
        e.setMinHeight(dp(54));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        e.setLayoutParams(lp);
        col.addView(e);
        return e;
    }


    // ---------- Cyber Yousf netid: in-app virtual IP/MAC + proxy (v1.4) ----------
    private static boolean validMac(String mac) {
        if (mac == null) return false;
        String m = mac.trim().toLowerCase();
        if (!m.matches("([0-9a-f]{2}:){5}[0-9a-f]{2}")) return false;
        if (m.equals("00:00:00:00:00:00") || m.equals("ff:ff:ff:ff:ff:ff")) return false;
        int first = Integer.parseInt(m.substring(0, 2), 16);
        return (first % 2) == 0; // unicast only
    }

    private static boolean validProxy(String url) {
        if (url == null) return false;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                .matcher(url.trim());
        if (!m.matches()) return false;
        int port = Integer.parseInt(m.group(5));
        return port >= 1 && port <= 65535;
    }

    private static String randomMacStr() {
        java.util.Random r = new java.util.Random();
        byte[] bb = new byte[6];
        r.nextBytes(bb);
        bb[0] = (byte) ((bb[0] & 0xfc) | 0x02); // locally administered, unicast
        return String.format("%02x:%02x:%02x:%02x:%02x:%02x",
                bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]);
    }

    /** returns {virtualIp, virtualMac, proxy} with defaults */
    private String[] readNetidConfig() {
        String[] cfg = {"10.13.37.2", "02:13:37:00:00:02", ""};
        try {
            File f = new File(workspaceDir, ".cyber-netid");
            if (!f.exists()) f = new File(rootfsDir, "etc/cyber-netid");
            if (f.exists()) {
                for (String line : readText(f).split("\n")) {
                    int eq = line.indexOf('=');
                    if (eq <= 0) continue;
                    String k = line.substring(0, eq).trim();
                    String v = line.substring(eq + 1).trim();
                    if (k.equals("CYBER_VIRTUAL_IP") && !v.isEmpty()) cfg[0] = v;
                    else if (k.equals("CYBER_VIRTUAL_MAC") && !v.isEmpty()) cfg[1] = v;
                    else if (k.equals("CYBER_PROXY")) cfg[2] = v;
                }
            }
        } catch (Exception ignored) { }
        return cfg;
    }

    private void writeNetidConfig(String ip, String mac, String proxy) throws IOException {
        String text = "# Cyber Yousf virtual network identity (netid). Virtual = app Linux only.\n"
                + "CYBER_VIRTUAL_IP=" + ip + "\n"
                + "CYBER_VIRTUAL_MAC=" + mac + "\n"
                + "CYBER_PROXY=" + proxy + "\n";
        workspaceDir.mkdirs();
        writeText(new File(workspaceDir, ".cyber-netid"), text);
        File etc = new File(rootfsDir, "etc");
        if (etc.isDirectory()) writeText(new File(etc, "cyber-netid"), text);
        writeProxychainsConf(proxy);
    }

    private void writeProxychainsConf(String proxy) {
        StringBuilder sb = new StringBuilder();
        sb.append("# Cyber Yousf direct connection (v2.2)\n");
        sb.append("strict_chain\nproxy_dns\nlocalnet 127.0.0.0/255.0.0.0\nremote_dns_subnet 224\n");
        sb.append("tcp_read_time_out 600000\ntcp_connect_time_out 30000\n[ProxyList]\n");
        if (proxy != null && validProxy(proxy)) {
            java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                    "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                    .matcher(proxy.trim());
            if (m.matches()) {
                String type = m.group(1).equals("https") ? "http" : m.group(1);
                sb.append(type).append(' ').append(m.group(4)).append(' ').append(m.group(5));
                if (m.group(2) != null) {
                    sb.append(' ').append(m.group(2));
                    if (m.group(3) != null) sb.append(' ').append(m.group(3));
                }
                sb.append('\n');
            }
        } else {
            sb.append("# direct, no proxy\n");
        }
        String[] paths = {"etc/proxychains/proxychains.conf", "etc/proxychains.conf",
                "root/.proxychains/proxychains.conf"};
        for (String rel : paths) {
            try {
                File f = new File(rootfsDir, rel);
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                File orig = new File(f.getParentFile(), f.getName() + ".orig-cyber");
                if (f.exists() && !orig.exists()) {
                    try (InputStream in = new java.io.FileInputStream(f);
                         OutputStream os = new FileOutputStream(orig)) { copy(in, os); }
                }
                writeText(f, sb.toString());
            } catch (Exception ignored) { }
        }
    }

    private void installAsset(String asset, File dest, int mode) {
        try {
            if (dest.getParentFile() != null) dest.getParentFile().mkdirs();
            try (InputStream in = getAssets().open(asset);
                 OutputStream os = new FileOutputStream(dest)) { copy(in, os); }
            chmod(dest, mode);
        } catch (Exception e) {
            log("netid install " + asset + " failed: " + e);
        }
    }

    /** v1.4: install/refresh netid + ip wrapper on every start (rootfs is not
     *  re-extracted on upgrade), keep identity persisted in workspace. */
    private void ensureNetid() {
        installAsset("phone", new File(rootfsDir, "usr/local/bin/phone"), 0755);
        installAsset("apk-audit.py", new File(rootfsDir, "usr/local/bin/apk-audit"), 0755);
        installAsset("web-audit.py", new File(rootfsDir, "usr/local/bin/web-audit"), 0755);
        installAsset("install-re-tools.sh", new File(rootfsDir, "usr/local/bin/install-re-tools"), 0755);
        installAsset("netid", new File(rootfsDir, "usr/local/bin/netid"), 0755);
        installAsset("cyber-ip", new File(rootfsDir, "usr/local/bin/ip"), 0755);
        installAsset("cyber-netid.sh", new File(rootfsDir, "etc/profile.d/cyber-netid.sh"), 0644);
        try {
            String[] cfg = readNetidConfig();
            // v2.2: clear any saved proxy from older versions so
            // OpenCode always launches direct (no socks5 env breakage).
            writeNetidConfig(cfg[0], cfg[1], "");
            log("netid identity: MAC " + cfg[1] + " (direct, proxy cleared)");
        } catch (Exception e) {
            log("ensureNetid failed: " + e);
        }
    }

    private LinearLayout accessCard(LinearLayout parent, String icon, String title) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        card.setBackground(roundedBg(C_CARD, C_BORDER, 20));
        card.setPadding(dp(16), dp(15), dp(16), dp(16)); card.setElevation(dp(6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        card.setLayoutParams(lp);
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        ImageView cardIcon = iconView(icon, 36, C_ACCENT, true);
        LinearLayout.LayoutParams ciLp = new LinearLayout.LayoutParams(dp(36), dp(36));
        ciLp.setMargins(dp(10), 0, 0, 0);
        cardIcon.setLayoutParams(ciLp);
        titleRow.addView(cardIcon);
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(C_TEXT);
        t.setTextSize(17);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        titleRow.addView(t);
        card.addView(titleRow);
        parent.addView(card);
        return card;
    }

    private void cardSubtitle(LinearLayout card, String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_MUTED);
        t.setTextSize(13);
        t.setPadding(0, dp(6), 0, 0);
        card.addView(t);
    }

    private void sectionLabel(LinearLayout card, String icon, String text) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(18), 0, 0);
        ImageView iv = iconView(icon, 18, C_ACCENT, false);
        LinearLayout.LayoutParams ivLp = new LinearLayout.LayoutParams(dp(18), dp(18));
        ivLp.setMargins(dp(7), 0, 0, 0);
        iv.setLayoutParams(ivLp);
        row.addView(iv);
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_ACCENT);
        t.setTextSize(13);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        row.addView(t);
        card.addView(row);
    }

    private StateListDrawable buttonBg(int fill, int stroke, int radiusDp) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed},
                roundedBg(shade(fill, 0.78f), stroke, radiusDp));
        s.addState(new int[]{}, roundedBg(fill, stroke, radiusDp));
        return s;
    }

    private Button makeButton(String text, boolean primary,
                              View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setMinHeight(dp(52));
        b.setPadding(dp(14), dp(8), dp(14), dp(8));
        b.setTextColor(primary ? C_ON_GREEN : C_TEXT);
        b.setBackground(primary
                ? buttonBg(C_GREEN, 0, 16)
                : buttonBg(C_SECONDARY, C_BORDER, 16));
        b.setOnClickListener(l);
        b.setElevation(dp(3));
        b.setStateListAnimator(null);
        return b;
    }

    private Button styledButton(LinearLayout col, String text, boolean primary,
                                View.OnClickListener l) {
        Button b = makeButton(text, primary, l);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(10);
        b.setLayoutParams(lp);
        col.addView(b);
        return b;
    }

    private String actionIcon(String a) {
        if (a.startsWith("shizuku")) return "ic_bolt";
        if (a.equals("allfiles")) return "ic_folder";
        if (a.equals("overlay")) return "ic_layers";
        if (a.equals("install")) return "ic_download";
        if (a.equals("writesettings")) return "ic_sliders";
        if (a.equals("battery")) return "ic_battery";
        if (a.equals("notifications") || a.equals("notificationlistener")) return "ic_bell";
        if (a.equals("usage")) return "ic_chart";
        if (a.equals("accessibility")) return "ic_person";
        if (a.equals("deviceadmin")) return "ic_shield";
        if (a.equals("app")) return "ic_grid";
        if (a.equals("wifi")) return "ic_wifi";
        if (a.equals("bluetooth")) return "ic_bluetooth";
        if (a.equals("location")) return "ic_pin";
        if (a.equals("vpn")) return "ic_lock";
        if (a.equals("rootcheck")) return "ic_terminal";
        if (a.equals("perms-location")) return "ic_pin";
        if (a.equals("perms-bluetooth")) return "ic_bluetooth";
        if (a.equals("perms-storage")) return "ic_folder";
        if (a.equals("perms-camera")) return "ic_camera";
        if (a.equals("perms-contacts")) return "ic_person";
        if (a.equals("perms-sms")) return "ic_chat";
        if (a.equals("perms-sensors")) return "ic_pulse";
        return "ic_shield";
    }

    private void addAccessButtons(LinearLayout card, String[][] buttons) {
        for (String[] b : buttons) {
            final String action = b[1];
            Button btn = styledButton(card, b[0], false, v -> accessAction(action));
            btnIcon(btn, actionIcon(action), 18, C_ACCENT);
        }
    }

    private void applyMacUi(String mac) {
        String m = mac == null ? "" : mac.trim().toLowerCase();
        if (!validMac(m)) {
            String msg = "MAC \u0647\u06d5\u06b5\u06d5\u06cc\u06d5 \u2014 \u0646\u0645\u0648\u0648\u0646\u06d5 02:11:22:33:44:55";
            if (macStatusView != null) { macStatusView.setTag(msg); macStatusView.setText(tr(msg)); }
            accessLog(msg);
            return;
        }
        try {
            String[] c = readNetidConfig();
            writeNetidConfig(c[0], m, "");
            if (macCurrentView != null) macCurrentView.setText(m);
            if (virtMacInput != null) virtMacInput.setText(m);
            if (macStatusView != null) {
                String ok = "\u062f\u0627\u0646\u0631\u0627 \u2713 \u0628\u06c6 \u0628\u06cc\u0646\u06cc\u0646 \u0644\u06d5 OpenCode \u0695\u06cc\u0633\u062a\u0627\u0631\u062a \u0628\u06a9\u06d5";
                macStatusView.setTag(ok);
                macStatusView.setText(tr(ok));
            }
            accessLog("MAC \u062f\u0627\u0646\u0631\u0627: " + m);
        } catch (Exception e) {
            accessLog("MAC \u062f\u0627\u0646\u0627\u0646 \u0633\u06d5\u0631\u06a9\u06d5\u0648\u062a\u0648\u0648 \u0646\u06d5\u0628\u0648\u0648: " + e);
        }
    }

    private String runGuest(String cmd) { return runGuest(cmd, 45); }

    private String runGuest(String cmd, int timeoutSeconds) {
        try {
            Process p = prootBuilder("/bin/sh", "-c", cmd).start();
            StringBuilder sb = new StringBuilder();
            Thread reader = new Thread(() -> {
                try (BufferedReader r = new BufferedReader(
                        new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) sb.append(line).append('\n');
                } catch (IOException ignored) { }
            });
            reader.start();
            if (!p.waitFor(timeoutSeconds, TimeUnit.SECONDS)) {
                p.destroy();
                sb.append("(timeout)\n");
            }
            reader.join(3000);
            return sb.toString();
        } catch (Exception e) {
            return "guest run failed: " + e + "\n";
        }
    }

    public String rootCheck() {
        StringBuilder sb = new StringBuilder();
        sb.append("Root: ").append(rootStatus()).append('\n');
        for (String path : SU_PATHS) {
            sb.append(path).append(" exists=").append(new File(path).exists()).append('\n');
        }
        String su = findSu();
        if (su != null) {
            rootState = 0; // explicit check re-probes (may prompt once)
            String out = rootShell("id; getprop ro.product.model");
            sb.append(out != null ? "[host via root uid=0]\n" + out
                    : "Root \u0645\u06c6\u06b5\u06d5\u062a \u0646\u06d5\u062f\u0631\u0627 \u2014 Shizuku \u0628\u06d5\u06a9\u0627\u0631 \u062f\u06d5\u0647\u06ce\u0646\u0631\u06ce\u062a.\n");
        } else {
            sb.append("No su found: phone is not rooted (or root hidden). "
                    + "Shizuku shell is the highest host privilege available.\n");
        }
        return sb.toString();
    }

    private String appShellTimeout(String cmd, int seconds) {
        StringBuilder out = new StringBuilder();
        try {
            Process p = new ProcessBuilder("/system/bin/sh", "-c", cmd)
                    .redirectErrorStream(true).start();
            Thread reader = new Thread(() -> {
                try (BufferedReader r = new BufferedReader(
                        new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) out.append(line).append('\n');
                } catch (Exception ignored) { }
            });
            reader.start();
            if (!p.waitFor(seconds, TimeUnit.SECONDS)) {
                p.destroy();
                out.append("[timeout ").append(seconds)
                        .append("s - command killed; may have partially run, verify state]\n");
            } else {
                reader.join(2000);
                out.append("[exit ").append(p.exitValue()).append("]\n");
                return out.toString();
            }
            reader.join(2000);
        } catch (Exception e) {
            out.append("ERROR: ").append(e).append('\n');
        }
        return out.toString();
    }

    private void requestGroup(String group) {
        List<String> p = new ArrayList<>();
        switch (group) {
            case "location":
                p.add(Manifest.permission.ACCESS_FINE_LOCATION);
                p.add(Manifest.permission.ACCESS_COARSE_LOCATION);
                if (Build.VERSION.SDK_INT >= 29) p.add(Manifest.permission.ACCESS_BACKGROUND_LOCATION);
                break;
            case "bluetooth":
                if (Build.VERSION.SDK_INT >= 31) {
                    p.add(Manifest.permission.BLUETOOTH_CONNECT);
                    p.add(Manifest.permission.BLUETOOTH_SCAN);
                    p.add(Manifest.permission.BLUETOOTH_ADVERTISE);
                }
                break;
            case "storage":
                if (Build.VERSION.SDK_INT >= 33) {
                    p.add(Manifest.permission.READ_MEDIA_IMAGES);
                    p.add(Manifest.permission.READ_MEDIA_VIDEO);
                    p.add(Manifest.permission.READ_MEDIA_AUDIO);
                } else {
                    p.add(Manifest.permission.READ_EXTERNAL_STORAGE);
                }
                break;
            case "camera":
                p.add(Manifest.permission.CAMERA);
                p.add(Manifest.permission.RECORD_AUDIO);
                break;
            case "contacts":
                p.add(Manifest.permission.READ_CONTACTS);
                p.add(Manifest.permission.WRITE_CONTACTS);
                p.add(Manifest.permission.READ_CALENDAR);
                p.add(Manifest.permission.WRITE_CALENDAR);
                p.add(Manifest.permission.GET_ACCOUNTS);
                break;
            case "sms":
                p.add(Manifest.permission.READ_SMS);
                p.add(Manifest.permission.SEND_SMS);
                p.add(Manifest.permission.READ_PHONE_STATE);
                p.add(Manifest.permission.CALL_PHONE);
                p.add(Manifest.permission.READ_CALL_LOG);
                break;
            case "sensors":
                p.add(Manifest.permission.BODY_SENSORS);
                if (Build.VERSION.SDK_INT >= 29) p.add(Manifest.permission.ACTIVITY_RECOGNITION);
                if (Build.VERSION.SDK_INT >= 33) {
                    p.add(Manifest.permission.POST_NOTIFICATIONS);
                    p.add(Manifest.permission.NEARBY_WIFI_DEVICES);
                }
                break;
        }
        if (!p.isEmpty()) requestPermissions(p.toArray(new String[0]), 101);
        else accessLog("No runtime permissions for group " + group + " on this Android version.");
    }

    private void accessAction(String action) {
        try {
            switch (action) {
                case "perms":
                    requestPermissions(runtimePermissions(), 100);
                    break;
                case "notificationlistener":
                    startActivity(new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"));
                    break;
                case "vpn": {
                    Intent prep = android.net.VpnService.prepare(this);
                    if (prep != null) startActivity(prep);
                    else {
                        startService(new Intent(this, PhoneVpnService.class));
                        accessLog("VPN stub started (local TUN, no routes).");
                    }
                    break;
                }
                case "authority-check":
                    new Thread(() -> {
                        String out = bridge != null ? bridge.authorityStatus()
                                : "bridge not started yet";
                        accessLog(out);
                        ui.post(() -> { if (authorityStatusView != null)
                            authorityStatusView.setText(out); });
                    }).start();
                    break;
                case "authority-grant":
                    accessLog("Granting authority via Shizuku (permissions/appops/"
                            + "accessibility/listener/device-admin)...");
                    new Thread(() -> {
                        String out = bridge != null ? bridge.grantAuthority()
                                : "bridge not started yet";
                        accessLog(out);
                        ui.post(() -> { if (authorityStatusView != null)
                            authorityStatusView.setText(out); refreshAccess(); });
                    }).start();
                    break;
                case "rootcheck":
                    new Thread(() -> accessLog(rootCheck())).start();
                    break;
                default:
                    if (action.startsWith("perms-")) {
                        requestGroup(action.substring("perms-".length()));
                    } else {
                        openSettingsAction(action);
                    }
                    break;
                case "shizuku-open":
                    openShizukuApp();
                    break;
                case "shizuku-wireless":
                    try {
                        startActivity(new Intent("android.settings.WIRELESS_DEBUGGING_SETTINGS"));
                    } catch (Exception e) {
                        startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS));
                    }
                    accessLog("\u0644\u06d5 Shizuku: Start via Wireless debugging \u0647\u06d5\u06b5\u0628\u0698\u06ce\u0631\u06d5\u060c \u067e\u0627\u0634\u0627\u0646 \u0628\u06af\u06d5\u0695\u06ce\u0648\u06d5 \u0626\u06ce\u0631\u06d5.");
                    break;
                case "shizuku-check":
                    accessLog("Shizuku: " + shizukuStatus());
                    refreshAccess();
                    break;
                case "shizuku-request":
                    if (!Shizuku.pingBinder()) {
                        accessLog(shizukuStatus());
                        openShizukuApp();
                    } else if (Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                        accessLog("Shizuku already \u062f\u0631\u0627\u0646.");
                    } else {
                        Shizuku.requestPermission(200);
                    }
                    break;
                case "shizuku-test":
                    new Thread(() -> accessLog("host shell:\n"
                            + hostShell("id; getprop ro.product.model; getprop ro.build.version.release", true))).start();
                    break;
            }
        } catch (Exception e) {
            accessLog("Access action failed: " + e);
        }
    }

    private void openSettingsAction(String action) {
        Uri pkgUri = Uri.parse("package:" + getPackageName());
        Intent i;
        switch (action) {
            case "allfiles":
                i = Build.VERSION.SDK_INT >= 30
                        ? new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, pkgUri)
                        : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri);
                break;
            case "overlay":
                i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, pkgUri); break;
            case "install":
                i = Build.VERSION.SDK_INT >= 26
                        ? new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, pkgUri)
                        : new Intent(Settings.ACTION_SECURITY_SETTINGS);
                break;
            case "writesettings":
                i = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, pkgUri); break;
            case "battery":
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
                break;
            case "notifications":
                i = Build.VERSION.SDK_INT >= 26
                        ? new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName())
                        : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri);
                break;
            case "usage": i = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS); break;
            case "accessibility": i = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS); break;
            case "deviceadmin":
                i = new Intent(android.app.admin.DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN)
                        .putExtra(android.app.admin.DevicePolicyManager.EXTRA_DEVICE_ADMIN,
                                new ComponentName(this, AdminReceiver.class))
                        .putExtra(android.app.admin.DevicePolicyManager.EXTRA_ADD_EXPLANATION,
                                "Optional: lock screen / password policy for OpenCode Linux.");
                break;
            case "app":
                i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri); break;
            case "wifi": i = new Intent(Settings.ACTION_WIFI_SETTINGS); break;
            case "bluetooth": i = new Intent(Settings.ACTION_BLUETOOTH_SETTINGS); break;
            case "location": i = new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS); break;
            default: i = new Intent(Settings.ACTION_SETTINGS); break;
        }
        startActivity(i);
    }

    // ---------- Shizuku host shell (real Android host, not proot) ----------

    private boolean shizukuInstalled() {
        try {
            getPackageManager().getPackageInfo("moe.shizuku.privileged.api", 0);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void openShizukuApp() {
        Intent i = getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
        if (i == null && shizukuInstalled()) {
            i = new Intent(Intent.ACTION_MAIN);
            i.setClassName("moe.shizuku.privileged.api", "moe.shizuku.manager.MainActivity");
        }
        if (i != null) {
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            accessLog("\u0644\u06d5 Shizuku Start \u062f\u0627\u0628\u06af\u0631\u06d5 (Wireless debugging)\u060c \u067e\u0627\u0634\u0627\u0646 \u0628\u06af\u06d5\u0695\u06ce\u0648\u06d5 \u0626\u06ce\u0631\u06d5 \u0648 \u0628\u0627\u0631\u0648\u062f\u06c6\u062e \u0628\u067e\u0634\u06a9\u0646\u06d5.");
        } else {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("market://details?id=moe.shizuku.privileged.api")));
            } catch (Exception e) {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("https://play.google.com/store/apps/details?id=moe.shizuku.privileged.api")));
            }
            accessLog("Shizuku \u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0648 \u0646\u06cc\u06cc\u06d5. \u062f\u0627\u06cc\u0628\u06d5\u0632\u06ce\u0646\u06d5 \u0648 Start \u0628\u06a9\u06d5.");
        }
    }

    public String shizukuStatus() {
        try {
            if (!Shizuku.pingBinder()) {
                return shizukuInstalled()
                        ? "\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0648\u06d5 \u0628\u06d5\u06b5\u0627\u0645 \u0646\u0627\u0686\u0627\u0644\u0627\u06a9\u06d5 \u2014 \u0626\u06d5\u067e\u06cc Shizuku \u0628\u06a9\u06d5\u0631\u06d5\u0648\u06d5 \u0648 Start (Wireless debugging) \u062f\u0627\u0628\u06af\u0631\u06d5\u060c \u067e\u0627\u0634\u0627\u0646 \u0628\u06af\u06d5\u0695\u06ce\u0648\u06d5."
                        : "\u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0648 \u0646\u06cc\u06cc\u06d5 \u2014 \u062f\u0648\u06af\u0645\u06d5\u06cc \u06a9\u0631\u062f\u0646\u06d5\u0648\u06d5\u06cc Shizuku \u062f\u0627\u0628\u06af\u0631\u06d5 \u0628\u06c6 \u062f\u0627\u0645\u06d5\u0632\u0631\u0627\u0646\u062f\u0646.";
            }
            int uid = Shizuku.getUid();
            boolean granted = Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED;
            return "\u0686\u0627\u0644\u0627\u06a9\u06d5\u060c uid=" + uid + (uid == 0 ? " (root)" : " (shell)")
                    + "\u060c \u0645\u06c6\u06b5\u06d5\u062a " + (granted ? "\u062f\u0631\u0627\u0648\u06d5" : "\u0646\u06d5\u062f\u0631\u0627\u0648\u06d5")
                    + "\u060c version " + Shizuku.getVersion();
        } catch (Exception e) {
            return "error: " + e;
        }
    }

    private IShizukuShell bindShizukuShell() throws Exception {
        synchronized (shizukuLock) {
            if (shizukuShell != null) return shizukuShell;
            CountDownLatch latch = new CountDownLatch(1);
            final Exception[] err = new Exception[1];
            ServiceConnection conn = new ServiceConnection() {
                @Override
                public void onServiceConnected(ComponentName name, IBinder service) {
                    shizukuShell = IShizukuShell.Stub.asInterface(service);
                    latch.countDown();
                }
                @Override
                public void onServiceDisconnected(ComponentName name) {
                    shizukuShell = null;
                }
            };
            Shizuku.UserServiceArgs args = new Shizuku.UserServiceArgs(
                    new ComponentName(getPackageName(), ShizukuShellService.class.getName()))
                    .daemon(false).processNameSuffix("shizuku").debuggable(false).version(44);
            Shizuku.bindUserService(args, conn);
            if (!latch.await(20, TimeUnit.SECONDS)) {
                err[0] = new Exception("Shizuku UserService bind timeout");
                throw err[0];
            }
            return shizukuShell;
        }
    }

    private static final String[] SU_PATHS = {
            "/system/bin/su", "/system/xbin/su", "/sbin/su", "/su/bin/su",
            "/data/adb/magisk/su", "/data/adb/ksu/bin/su", "/data/adb/ap/bin/su",
            "/system/bin/magisk", "/data/adb/magisk/magisk"};

    private String findSu() {
        if (rootSuPath != null) return rootSuPath;
        for (String p : SU_PATHS) {
            if (new File(p).exists()) { rootSuPath = p; return p; }
        }
        return null;
    }

    public String rootStatus() {
        if (rootState == 1) return "\u0686\u0627\u0644\u0627\u06a9\u06d5 (su, uid=0)";
        String su = findSu();
        if (su == null) return "\u0646\u06cc\u06cc\u06d5 \u2014 Shizuku \u0628\u06d5\u06a9\u0627\u0631 \u062f\u06d5\u0647\u06ce\u0646\u0631\u06ce\u062a";
        return rootState == 2
                ? "\u062f\u06c6\u0632\u0631\u0627\u06cc\u06d5\u0648\u06d5 (" + su + ") \u0628\u06d5\u06b5\u0627\u0645 \u0645\u06c6\u06b5\u06d5\u062a \u0646\u06d5\u062f\u0631\u0627"
                : "\u062f\u06c6\u0632\u0631\u0627\u06cc\u06d5\u0648\u06d5 (" + su + ") \u2014 \u0644\u06d5 \u06cc\u06d5\u06a9\u06d5\u0645 \u06a9\u0627\u0631\u062f\u0627 \u062f\u0627\u0648\u0627\u06cc \u0645\u06c6\u06b5\u06d5\u062a \u062f\u06d5\u06a9\u0627\u062a";
    }

    // Root shell for rooted phones (Magisk/KernelSU/APatch). Probes once;
    // denial is cached for the session so no repeated prompts, and the
    // caller falls back to Shizuku. Returns null when root unavailable.
    private String rootShell(String cmd) {
        String su = findSu();
        if (su == null || rootState == 2) return null;
        if (rootState != 1) {
            String idOut = appShellTimeout(su + " -c id", 20);
            if (idOut.contains("uid=0")) {
                rootState = 1;
                log("Root active via " + su);
                refreshAccess();
            } else {
                rootState = 2;
                log("Root not granted, falling back to Shizuku");
                refreshAccess();
                return null;
            }
        }
        String quoted = "'" + cmd.replace("'", "'\\''") + "'";
        return appShellTimeout(su + " -c " + quoted, 60);
    }

    /** Host shell order: root (if granted) > Shizuku > app uid. */
    public String hostShell(String cmd, boolean preferShizuku) {
        if (preferShizuku) {
            try {
                String r = rootShell(cmd);
                if (r != null) return "[host via root uid=0]\n" + r;
            } catch (Exception ignored) { }
            try {
                if (Shizuku.pingBinder()
                        && Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                    return "[host via Shizuku uid=" + Shizuku.getUid() + "]\n"
                            + bindShizukuShell().exec(cmd);
                }
            } catch (Exception e) {
                return "[Shizuku failed: " + e + "; falling back to app shell]\n"
                        + appShell(cmd);
            }
        }
        return "[host via app uid=" + android.os.Process.myUid()
                + (preferShizuku
                        ? " - Shizuku NOT used (not running or not granted); "
                                + "start Shizuku for shell uid=2000 authority"
                        : "")
                + "]\n" + appShell(cmd);
    }

    // v3.23: app-uid shell also has a hard timeout (60s) so a hung
    // command cannot lock a bridge thread forever.
    private String appShell(String cmd) {
        return appShellTimeout(cmd, 60);
    }


    // ---------- Claude Code (FCC) second agent + mode selector (v3.9) ----------
    private boolean modeIncludesOpenCode() {
        return !"claude".equals(agentMode);
    }
    private boolean modeIncludesClaude() {
        return "claude".equals(agentMode) || "both".equals(agentMode);
    }
    private void updateAgentModeUi() {
        ui.post(() -> {
            if (opencodeTabBtn != null)
                opencodeTabBtn.setVisibility(modeIncludesOpenCode()
                        ? View.VISIBLE : View.GONE);
            if (claudeTabBtn != null)
                claudeTabBtn.setVisibility(modeIncludesClaude()
                        ? View.VISIBLE : View.GONE);
            String[] codes = {"opencode", "claude", "both"};
            for (int i = 0; i < agentModePills.size() && i < 3; i++) {
                boolean sel = codes[i].equals(agentMode);
                agentModePills.get(i).setBackground(roundedBg(
                        sel ? C_GREEN : C_SECONDARY, sel ? 0 : C_BORDER, 16));
                agentModePills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);
                if (Build.VERSION.SDK_INT >= 23)
                    agentModePills.get(i).setCompoundDrawableTintList(
                            ColorStateList.valueOf(sel ? C_ON_GREEN : C_ACCENT));
            }
            if (agentModeStatusView != null) {
                String key = "claude".equals(agentMode)
                        ? "دۆخی ئێستا: Claude Code (FCC) تەنها کار دەکات."
                        : "both".equals(agentMode)
                        ? "دۆخی ئێستا: OpenCode و Claude Code هەردووکیان کار دەکەن."
                        : "دۆخی ئێستا: OpenCode تەنها کار دەکات.";
                agentModeStatusView.setTag(key);
                agentModeStatusView.setText(tr(key));
            }
        });
    }
    private void setAgentMode(String mode) {
        if (!"claude".equals(mode) && !"both".equals(mode)) mode = "opencode";
        agentMode = mode;
        getSharedPreferences("cyber", MODE_PRIVATE).edit()
                .putString("agentMode", mode).apply();
        updateAgentModeUi();
        log("Agent mode: " + mode);
        if (!setupDone) {
            status("هێشتا ڕێکدەخرێت… چاوەڕێ بکە دەرهێنان تەواو بێت.");
            return;
        }
        final String m = mode;
        new Thread(() -> {
            if (modeIncludesOpenCode()) {
                if (opencodeProcess == null) {
                    try { ensureConfig(); } catch (Exception ignored) { }
                    startJarvisAdapter();
                    startOpenCode();
                }
            } else {
                stopOpenCodeStack();
            }
            if (modeIncludesClaude()) {
                startClaudeStack();
            } else {
                stopClaudeStack();
            }
            ui.post(() -> show("opencode".equals(m) ? webView : claudePanel));
        }, "agent-mode").start();
    }
    private void destroyProcess(Process p) {
        if (p == null) return;
        try { p.destroy(); } catch (Exception ignored) { }
        if (Build.VERSION.SDK_INT >= 26) {
            new Thread(() -> {
                try {
                    if (!p.waitFor(3, TimeUnit.SECONDS)) p.destroyForcibly();
                } catch (Exception ignored) { }
            }, "proc-kill").start();
        }
    }
    private void stopOpenCodeStack() {
        opencodeLoadGen++;
        opencodePendingUrl = null;
        opencodeLoadingWanted = false;
        ui.post(() -> {
            if (opencodeLoadingView != null)
                opencodeLoadingView.setVisibility(View.GONE);
        });
        if (opencodeProcess != null) {
            destroyProcess(opencodeProcess); opencodeProcess = null;
            log("OpenCode stopped (agent mode).");
        }
        if (jarvisProcess != null) {
            destroyProcess(jarvisProcess); jarvisProcess = null;
        }
    }
    private void stopClaudeStack() {
        fccGen++;
        fccReady = false;
        fccSupervisorRunning = false;
        claudeLoadGen++;
        claudePendingUrl = null;
        claudeLoadingWanted = true;
        ui.post(() -> {
            setLoadingText(claudeLoadingView, "Claude دەست پێ دەکات… چاوەڕێ بکە.", "");
            if (claudeLoadingView != null)
                claudeLoadingView.setVisibility(View.VISIBLE);
        });
        if (claudeTermProcess != null) {
            destroyProcess(claudeTermProcess); claudeTermProcess = null;
            log("Claude terminal stopped (agent mode).");
        }
        if (claudeChatProcess != null) {
            destroyProcess(claudeChatProcess); claudeChatProcess = null;
            log("Claude chat stopped (agent mode).");
        }
        if (fccProcess != null) {
            destroyProcess(fccProcess); fccProcess = null;
            log("FCC server stopped (agent mode).");
        }
    }
    // v3.13: the bundle marker is written by the app ONLY after a
    // successful extraction + sentinel check, and is no longer inside
    // the tar. Before, etc/cyber-claude-version extracted first, so an
    // interrupted extraction marked the new version while the old FCC
    // code was still on disk and every later run said "already
    // installed". Tar extraction also never deletes files removed
    // from the bundle, so the old unchecked-hash logging_config .pyc
    // survived and shadowed the patched .py (silent FCC exit 1).
    private static final String CLAUDE_BUNDLE_VERSION = "3.13-1";
    private File staleLoggingPyc() {
        return new File(rootfsDir,
                "opt/fcc/src/free_claude_code/config/__pycache__"
                + "/logging_config.cpython-314.pyc");
    }
    private boolean claudeBundleSentinelOk() {
        try {
            File lc = new File(rootfsDir,
                    "opt/fcc/src/free_claude_code/config/logging_config.py");
            File sentinel = new File(rootfsDir,
                    "etc/cyber-bundle-" + CLAUDE_BUNDLE_VERSION + ".ok");
            if (!lc.exists() || staleLoggingPyc().exists()
                    || !sentinel.exists())
                return false;
            String s = readText(lc);
            return s.contains("except Exception:")
                    && s.contains("enqueue=False");
        } catch (Exception e) {
            return false;
        }
    }

    // v3.14: the Claude/FCC bundle is NOT inside the APK any more (the
    // ~523MB APK kept corrupting on SIM-data downloads:
    // INSTALL_PARSE_FAILED_NO_CERTIFICATES). It downloads on first
    // Claude enable with HTTP Range resume, auto-retry, and SHA-256
    // verification BEFORE extraction; a corrupt file is deleted and
    // re-downloaded, never extracted. Bundle version is unchanged
    // (3.13-1), so a phone that already extracted it never downloads.
    private static final long CLAUDE_BUNDLE_SIZE = 245607220L;
    private static final String CLAUDE_BUNDLE_SHA256 =
            "0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4";
    // Same bytes on both mirrors, so a resume offset is valid on either.
    // yousf2 route is permanent (live after the main server next
    // restarts); the tunnel mirror serves it immediately.
    private static final String[] CLAUDE_BUNDLE_URLS = {
            "https://yousf2.fly.dev/cyber-yousf/claude-fcc-3.13-1.tar.gz",
            "https://recommend-television-champion-ralph.trycloudflare.com/cyber-yousf/claude-fcc-3.13-1.tar.gz",
    };
    private void setClaudeDownloadProgress(String key, String extra) {
        claudeDlKey = key;
        claudeDlExtra = extra == null ? "" : extra;
        final String k = key, x = claudeDlExtra;
        ui.post(() -> {
            if (k == null) return;
            if (claudeLoadingView != null) {
                setLoadingText(claudeLoadingView, k, x);
                claudeLoadingView.setVisibility(View.VISIBLE);
            }
            if (claudeStatusView != null)
                claudeStatusView.setText(tr(k) + x);
        });
        if (k != null) status(k + x);
    }
    private String sha256File(File f) throws IOException {
        try {
            java.security.MessageDigest md =
                    java.security.MessageDigest.getInstance("SHA-256");
            try (InputStream in = new java.io.FileInputStream(f)) {
                byte[] buf = new byte[262144];
                int n;
                while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
            }
            StringBuilder sb = new StringBuilder();
            for (byte x : md.digest()) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }
    private void sleepQuiet(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }
    private File downloadClaudeBundle() throws IOException {
        File part = new File(filesDir,
                "claude-fcc-" + CLAUDE_BUNDLE_VERSION + ".tar.gz.part");
        File done = new File(filesDir,
                "claude-fcc-" + CLAUDE_BUNDLE_VERSION + ".tar.gz");
        if (done.exists()) {
            if (done.length() == CLAUDE_BUNDLE_SIZE
                    && CLAUDE_BUNDLE_SHA256.equals(sha256File(done))) {
                log("Claude bundle already downloaded, SHA-256 verified.");
                return done;
            }
            log("Previously downloaded Claude bundle is corrupt "
                    + "(size/hash); deleting it, never extracting it.");
            done.delete();
        }
        int corruptRounds = 0;
        IOException last = null;
        for (int round = 0; round < 60; round++) {
            if (destroyed || !modeIncludesClaude())
                throw new IOException("claude bundle download stopped; "
                        + "partial file kept for resume");
            long have = part.exists() ? part.length() : 0;
            if (have > CLAUDE_BUNDLE_SIZE) { part.delete(); have = 0; }
            if (have < CLAUDE_BUNDLE_SIZE) {
                String url = CLAUDE_BUNDLE_URLS[
                        round % CLAUDE_BUNDLE_URLS.length];
                try {
                    downloadClaudeBundleOnce(url, part, have);
                } catch (IOException e) {
                    if (destroyed || !modeIncludesClaude()) throw e;
                    last = e;
                    long now = part.exists() ? part.length() : 0;
                    int pct = (int) (now * 100 / CLAUDE_BUNDLE_SIZE);
                    log("Claude bundle download interrupted at " + now
                            + "/" + CLAUDE_BUNDLE_SIZE + " bytes (" + e
                            + "); auto-resuming from " + pct + "%...");
                    setClaudeDownloadProgress(
                            "دابەزاندنی Claude پچڕا — بەخۆکار بەردەوام دەبێت…",
                            " " + pct + "%");
                    sleepQuiet(Math.min(30000, 3000 + round * 2000L));
                    continue;
                }
            }
            // Full size reached: verify SHA-256 before anything extracts.
            setClaudeDownloadProgress("پشکنینی SHA-256 ـی Claude…", "");
            String hash = sha256File(part);
            if (CLAUDE_BUNDLE_SHA256.equals(hash)) {
                if (done.exists()) done.delete();
                if (!part.renameTo(done))
                    throw new IOException(
                            "cannot move verified bundle into place");
                log("Claude bundle downloaded and SHA-256 verified ("
                        + CLAUDE_BUNDLE_SIZE + " bytes).");
                setClaudeDownloadProgress(
                        "Claude دابەزی و پشکنرا ✓ دەردەهێنرێت…", "");
                return done;
            }
            corruptRounds++;
            log("Claude bundle SHA-256 MISMATCH (got " + hash
                    + "); deleting corrupt file and re-downloading "
                    + "from zero. It was NOT extracted.");
            part.delete();
            setClaudeDownloadProgress(
                    "فایلەکە تێکچووبوو — سڕایەوە و دووبارە دادەبەزێت…", "");
            if (corruptRounds >= 3)
                throw new IOException(
                        "claude bundle SHA-256 mismatch 3 times");
            sleepQuiet(3000);
        }
        throw last != null ? last
                : new IOException("claude bundle download failed");
    }
    private void downloadClaudeBundleOnce(String url, File part, long have)
            throws IOException {
        HttpURLConnection c =
                (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(20000);
        c.setReadTimeout(60000);
        c.setRequestProperty("Accept-Encoding", "identity");
        c.setRequestProperty("User-Agent", "CyberYousf/3.14");
        if (have > 0) c.setRequestProperty("Range", "bytes=" + have + "-");
        int code = c.getResponseCode();
        boolean append;
        if (code == 206) {
            String cr = c.getHeaderField("Content-Range");
            if (cr == null || !cr.startsWith("bytes " + have + "-")) {
                c.disconnect();
                throw new IOException("bad Content-Range: " + cr);
            }
            append = have > 0;
        } else if (code == 200) {
            append = false; // server ignored Range: restart cleanly
            have = 0;
        } else {
            c.disconnect();
            throw new IOException("HTTP " + code + " from bundle host");
        }
        log("Downloading Claude bundle (" + (CLAUDE_BUNDLE_SIZE / 1048576)
                + " MB) from " + url + " at offset " + have
                + " (HTTP " + code + ")...");
        long doneBytes = have;
        long lastUi = 0;
        int lastPct = -1;
        long sinceSync = 0;
        try (InputStream in = c.getInputStream();
             FileOutputStream out = new FileOutputStream(part, append)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) {
                if (destroyed || !modeIncludesClaude()) {
                    out.flush();
                    out.getFD().sync();
                    throw new IOException("stopped (mode off)");
                }
                out.write(buf, 0, n);
                doneBytes += n;
                sinceSync += n;
                if (sinceSync >= 8388608) {
                    out.flush();
                    out.getFD().sync();
                    sinceSync = 0;
                }
                int pct = (int) (doneBytes * 100 / CLAUDE_BUNDLE_SIZE);
                long now = System.currentTimeMillis();
                if (pct != lastPct && now - lastUi >= 500) {
                    lastPct = pct;
                    lastUi = now;
                    setClaudeDownloadProgress(
                            "Claude دادەبەزێت… چاوەڕێ بکە، مەیبڕە.",
                            " " + pct + "% (" + (doneBytes / 1048576)
                                    + "/" + (CLAUDE_BUNDLE_SIZE / 1048576)
                                    + " MB)");
                    if (pct % 10 == 0)
                        log("Claude bundle download " + pct + "%");
                }
            }
            out.flush();
            out.getFD().sync();
        } finally {
            c.disconnect();
        }
        if (doneBytes < CLAUDE_BUNDLE_SIZE)
            throw new IOException("short download " + doneBytes
                    + "/" + CLAUDE_BUNDLE_SIZE);
        if (doneBytes > CLAUDE_BUNDLE_SIZE) {
            part.delete();
            throw new IOException("oversize download, deleted");
        }
    }
    private void ensureClaudeInstalled() throws IOException {
        File marker = new File(rootfsDir, "etc/cyber-claude-version");
        File claudeBin = new File(rootfsDir, "opt/claude-code/claude");
        File fccBin = new File(rootfsDir, "usr/local/bin/fcc-server");
        String oldVersion = "(none)";
        try {
            if (marker.exists()) {
                String m = readText(marker).trim();
                if (!m.isEmpty()) oldVersion = m.split("\\s+")[0];
            }
        } catch (Exception e) {
            oldVersion = "(unreadable)";
        }
        boolean sentinelOk = claudeBundleSentinelOk();
        if (oldVersion.equals(CLAUDE_BUNDLE_VERSION)
                && claudeBin.exists() && fccBin.exists() && sentinelOk) {
            log("Claude Code + FCC already installed (bundle "
                    + CLAUDE_BUNDLE_VERSION + ").");
            return;
        }
        log("Claude bundle upgrade: " + oldVersion + " -> "
                + CLAUDE_BUNDLE_VERSION + " (sentinel "
                + (sentinelOk ? "ok" : "missing/stale")
                + "), re-extracting...");
        File bundleFile = downloadClaudeBundle();
        status("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…");
        log("Extracting Claude Code + FCC bundle " + CLAUDE_BUNDLE_VERSION
                + " (upgrade from " + oldVersion + ")...");
        // Delete marker + stale bytecode BEFORE extracting: if the app
        // is killed mid-extraction the next run must re-extract, and
        // the old .pyc must never shadow the patched logging_config.
        try { marker.delete(); } catch (Exception ignored) { }
        try { staleLoggingPyc().delete(); } catch (Exception ignored) { }
        try (InputStream bin = new java.io.FileInputStream(bundleFile)) {
            extractTarGz(bin, rootfsDir);
        }
        try { staleLoggingPyc().delete(); } catch (Exception ignored) { }
        chmod(claudeBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude"), 0755);
        chmod(fccBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude-fcc"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/cyber-claude-term"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/ttyd"), 0755);
        if (!claudeBundleSentinelOk()) {
            log("Claude bundle extraction FAILED sentinel check; "
                    + "marker not written, will retry next run.");
            throw new IOException("claude bundle sentinel check failed");
        }
        if (marker.getParentFile() != null)
            marker.getParentFile().mkdirs();
        writeText(marker, CLAUDE_BUNDLE_VERSION
                + " claude=2.1.353 python=3.14.11 ttyd=1.7.7\n");
        log("Claude Code + FCC extraction done (bundle " + oldVersion
                + " -> " + CLAUDE_BUNDLE_VERSION + ").");
        try { bundleFile.delete(); } catch (Exception ignored) { }
        claudeDlKey = null;
        claudeDlExtra = "";
    }
    private boolean waitHttpOk(String url, int seconds) {
        long deadline = System.currentTimeMillis() + seconds * 1000L;
        while (!destroyed && System.currentTimeMillis() < deadline) {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                c.setConnectTimeout(2000);
                c.setReadTimeout(2000);
                int code = c.getResponseCode();
                c.disconnect();
                if (code >= 200 && code < 500) return true;
            } catch (Exception ignored) { }
            try { Thread.sleep(1000); } catch (InterruptedException e) { return false; }
        }
        return false;
    }
    private void setClaudeStatus(String key) {
        ui.post(() -> {
            if (claudeStatusView == null) return;
            claudeStatusView.setTag(key);
            claudeStatusView.setText(tr(key));
        });
    }
    private void setClaudeStatusRaw(String text) {
        ui.post(() -> {
            if (claudeStatusView == null) return;
            claudeStatusView.setTag(text);
            claudeStatusView.setText(text);
        });
    }
    private boolean httpOkOnce(String url, int timeoutMs) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            int code = c.getResponseCode();
            c.disconnect();
            return code >= 200 && code < 500;
        } catch (Exception e) {
            return false;
        }
    }
    private Integer processExit(Process p) {
        if (p == null) return -1;
        try {
            return p.exitValue();
        } catch (IllegalThreadStateException e) {
            return null;
        }
    }

    // ---------- v3.11: FCC auto-config from the stored Jarvis pool ----------
    // Writes/merges ~/.fcc/.env (FCC managed config, schema 2) on the
    // device only. Keys come from the private Jarvis pool file, are never
    // logged and never baked into the APK. Existing FCC Admin settings are
    // preserved: other lines/providers stay, and MODEL is only changed when
    // it has no working provider behind it.
    private String fccJarvisProviderId() {
        try {
            java.security.MessageDigest md =
                    java.security.MessageDigest.getInstance("MD5");
            byte[] d = md.digest("cyber-yusf-jarvis-v1"
                    .getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder("custom_");
            for (byte x : d) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (Exception e) {
            return "custom_00000000000000000000000000000001";
        }
    }
    private static String dotenvUnquote(String v) {
        if (v == null) return "";
        v = v.trim();
        if (v.length() >= 2 && v.startsWith("\"") && v.endsWith("\"")) {
            return v.substring(1, v.length() - 1)
                    .replace("\\\"", "\"").replace("\\\\", "\\");
        }
        if (v.length() >= 2 && v.startsWith("'") && v.endsWith("'"))
            return v.substring(1, v.length() - 1);
        return v;
    }
    private static String dotenvQuote(String v) {
        return "\"" + v.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
    private boolean ensureFccJarvisConfig() {
        java.util.List<String> pool = readJarvisKeys();
        if (pool.isEmpty()) {
            log("FCC auto-config: Jarvis pool is empty, nothing written. "
                    + "Add a provider/key in FCC Admin.");
            return false;
        }
        try {
            int active = jarvisActiveIndex(pool);
            java.util.List<String> ordered = new ArrayList<>();
            ordered.add(pool.get(active));
            for (int i = 0; i < pool.size(); i++)
                if (i != active) ordered.add(pool.get(i));
            File dir = new File(rootfsDir, "root/.fcc");
            dir.mkdirs();
            File envFile = new File(dir, ".env");
            String existing = envFile.exists() ? readText(envFile) : "";
            java.util.Map<String, String> values =
                    new java.util.LinkedHashMap<>();
            java.util.List<String> lines = new ArrayList<>();
            for (String line : existing.split("\n", -1)) {
                lines.add(line);
                java.util.regex.Matcher mm = java.util.regex.Pattern
                        .compile("^\\s*(?:export\\s+)?([A-Za-z_][A-Za-z0-9_]*)\\s*=(.*)$")
                        .matcher(line);
                if (mm.matches())
                    values.put(mm.group(1), dotenvUnquote(mm.group(2)));
            }
            org.json.JSONArray providers = new org.json.JSONArray();
            String rawProviders = values.get("FCC_CUSTOM_PROVIDERS");
            if (rawProviders != null && !rawProviders.trim().isEmpty()) {
                try {
                    providers = new org.json.JSONArray(rawProviders);
                } catch (Exception parseError) {
                    log("FCC auto-config: existing FCC_CUSTOM_PROVIDERS "
                            + "is not valid JSON; leaving config untouched.");
                    return true;
                }
            }
            org.json.JSONObject jarvis = null;
            for (int i = 0; i < providers.length(); i++) {
                org.json.JSONObject p = providers.optJSONObject(i);
                if (p == null) continue;
                if (p.optString("base_url").contains("jarvisai.to")
                        || fccJarvisProviderId().equals(p.optString("provider_id"))
                        || "Jarvis".equals(p.optString("display_name"))) {
                    jarvis = p;
                    break;
                }
            }
            String jarvisId = fccJarvisProviderId();
            if (jarvis == null) {
                jarvis = new org.json.JSONObject();
                providers.put(jarvis);
            } else if (jarvis.optString("provider_id")
                    .matches("custom_[0-9a-f]{32}")) {
                jarvisId = jarvis.optString("provider_id");
            }
            jarvis.put("provider_id", jarvisId);
            jarvis.put("display_name", "Jarvis");
            jarvis.put("base_url", "https://jarvisai.to/v1");
            org.json.JSONArray keys = new org.json.JSONArray();
            for (String k : ordered) keys.put(k);
            jarvis.put("api_keys", keys);
            jarvis.put("api_format", "openai_responses");
            jarvis.put("reasoning_format", "provider_default");
            org.json.JSONArray models = new org.json.JSONArray();
            models.put("gpt-6.1-sol");
            models.put("gpt-6-astra");
            models.put("gpt-6.3-astra");
            jarvis.put("model_ids", models);
            // MODEL: keep the owner's choice when a working provider is
            // behind it; otherwise point it at Jarvis gpt-6.1-sol.
            String model = values.get("MODEL");
            boolean keepModel = false;
            if (model != null && !model.trim().isEmpty()
                    && !model.startsWith("nvidia_nim/")) {
                String prefix = model.split("/", 2)[0];
                if (prefix.equals(jarvisId)) {
                    keepModel = model.contains("/")
                            && model.split("/", 2)[1].trim().length() > 0;
                } else {
                    for (int i = 0; i < providers.length(); i++) {
                        org.json.JSONObject p = providers.optJSONObject(i);
                        if (p != null && prefix.equals(p.optString("provider_id"))
                                && p.optJSONArray("api_keys") != null
                                && p.optJSONArray("api_keys").length() > 0)
                            keepModel = true;
                    }
                    if (!keepModel) {
                        for (java.util.Map.Entry<String, String> e
                                : values.entrySet()) {
                            String k = e.getKey();
                            if ((k.endsWith("_API_KEY")
                                    || k.endsWith("_API_KEYS"))
                                    && e.getValue() != null
                                    && !e.getValue().trim().isEmpty())
                                keepModel = true;
                        }
                    }
                }
            }
            if (!keepModel) model = jarvisId + "/gpt-6.1-sol";
            java.util.Map<String, String> updates =
                    new java.util.LinkedHashMap<>();
            updates.put("FCC_CONFIG_SCHEMA", "2");
            updates.put("FCC_CUSTOM_PROVIDERS", providers.toString());
            updates.put("MODEL", model);
            java.util.Set<String> done = new java.util.HashSet<>();
            StringBuilder out = new StringBuilder();
            for (String line : lines) {
                java.util.regex.Matcher mm = java.util.regex.Pattern
                        .compile("^\\s*(?:export\\s+)?([A-Za-z_][A-Za-z0-9_]*)\\s*=.*$")
                        .matcher(line);
                if (mm.matches() && updates.containsKey(mm.group(1))) {
                    if (!done.contains(mm.group(1))) {
                        out.append(mm.group(1)).append("=")
                                .append(dotenvQuote(updates.get(mm.group(1))))
                                .append("\n");
                        done.add(mm.group(1));
                    }
                } else if (!line.trim().isEmpty()) {
                    out.append(line).append("\n");
                }
            }
            for (java.util.Map.Entry<String, String> e : updates.entrySet()) {
                if (!done.contains(e.getKey()))
                    out.append(e.getKey()).append("=")
                            .append(dotenvQuote(e.getValue())).append("\n");
            }
            writeText(envFile, out.toString());
            chmod(envFile, 0600);
            log("FCC auto-config: Jarvis provider ready in ~/.fcc/.env "
                    + "(pool keys: " + ordered.size() + ", model: "
                    + model + ").");
            return true;
        } catch (Exception e) {
            log("FCC auto-config failed: " + e);
            return false;
        }
    }

    // ---------- v3.11: FCC supervisor ----------
    // FCC on a phone under proot can take minutes to import Python, and
    // Android may kill it (memory). Never leave a dead FCC behind Claude:
    // watch the process + /v1/models health, restart with backoff, and
    // always show the real state in the Claude panel status line.
    // v3.12: an FCC orphan from a previous app version can hold the
    // owner lock/port and make every new attempt die. Kill only FCC.
    private void killStaleFcc() {
        try {
            Process p = prootBuilder("/bin/sh", "-c",
                    "pkill -9 -f [f]ree_claude_code.cli.entrypoints; "
                    + "pkill -9 -f [f]cc-server; true").start();
            pumpOutput(p, false, "FCC-cleanup: ");
            long deadline = System.currentTimeMillis() + 10000;
            while (processExit(p) == null
                    && System.currentTimeMillis() < deadline) {
                try { Thread.sleep(200); }
                catch (InterruptedException e) { break; }
            }
            if (processExit(p) == null) destroyProcess(p);
            log("FCC supervisor: stale FCC cleanup done.");
        } catch (Exception e) {
            log("FCC supervisor: stale cleanup failed: " + e);
        }
    }
    // v3.12: FCC logs to ~/.fcc/logs/server.log; surface its tail
    // (redacted) in the app log when FCC dies, with the last line as
    // the human-readable death reason for the status UI.
    private String tailFccLog(int maxLines) {
        return tailFile(new File(rootfsDir, "root/.fcc/logs/server.log"),
                maxLines);
    }
    private String tailFile(File f, int maxLines) {
        try {
            if (!f.exists() || f.length() == 0) return "";
            java.io.RandomAccessFile raf =
                    new java.io.RandomAccessFile(f, "r");
            long len = raf.length();
            long from = Math.max(0, len - 65536);
            raf.seek(from);
            byte[] buf = new byte[(int) (len - from)];
            raf.readFully(buf);
            raf.close();
            String[] lines = new String(buf, StandardCharsets.UTF_8)
                    .split("\n");
            StringBuilder sb = new StringBuilder();
            int start = Math.max(0, lines.length - maxLines);
            for (int i = start; i < lines.length; i++) {
                String l = redactSecrets(lines[i].trim());
                if (!l.isEmpty()) sb.append(l).append("\n");
            }
            return sb.toString().trim();
        } catch (Exception e) {
            return "";
        }
    }
    private void startFccSupervisor() {
        if (fccSupervisorRunning) return;
        fccSupervisorRunning = true;
        final int gen = ++fccGen;
        new Thread(() -> {
            int attempt = 0;
            int deaths = 0;
            try {
                killStaleFcc();
                while (!destroyed && gen == fccGen && modeIncludesClaude()) {
                    attempt++;
                    boolean hasKeys = ensureFccJarvisConfig();
                    if (!hasKeys)
                        setClaudeStatusRaw("Jarvis کلیلی نییە — لە FCC Admin "
                                + "provider و کلیلی API دابنێ، یان کلیلی Jarvis "
                                + "زیاد بکە و Restart دابگرە.");
                    log("FCC supervisor: starting FCC (attempt " + attempt
                            + ") on 127.0.0.1:" + FCC_PORT);
                    setClaudeStatusRaw("FCC دەست پێ دەکات… (هەوڵی " + attempt
                            + ") چاوەڕێ بکە، لەسەر مۆبایل چەند خولەکێک دەخایەنێت.");
                    Process p = null;
                    try {
                        p = prootBuilder("/bin/sh", "-c",
                                "exec fcc-server").start();
                        fccProcess = p;
                        pumpOutputToFile(p, "FCC: ", fccStdoutLogFile());
                    } catch (Exception e) {
                        log("FCC supervisor: spawn failed: " + e);
                    }
                    long startMs = System.currentTimeMillis();
                    boolean ready = false;
                    int healthFails = 0;
                    long lastHealth = 0;
                    long lastStatus = 0;
                    Integer exit = null;
                    while (!destroyed && gen == fccGen
                            && modeIncludesClaude()) {
                        if (p == null) break;
                        exit = processExit(p);
                        if (exit != null) break;
                        long now = System.currentTimeMillis();
                        if (now - lastHealth >= 2000) {
                            lastHealth = now;
                            boolean ok = httpOkOnce("http://127.0.0.1:"
                                    + FCC_PORT + "/v1/models", 1500);
                            if (ok) {
                                healthFails = 0;
                                if (!ready) {
                                    ready = true;
                                    fccReady = true;
                                    long secs = (now - startMs) / 1000;
                                    log("FCC ready after " + secs
                                            + "s (attempt " + attempt + ").");
                                    setClaudeStatusRaw(hasKeys
                                            ? "Claude Code ئامادەیە ✓ Jarvis "
                                                    + "gpt-6.1-sol — بپرسە."
                                            : "FCC ئامادەیە ✓ بەڵام Jarvis کلیلی "
                                                    + "نییە — لە FCC Admin دایبنێ.");
                                    status("● Claude Code ئامادەیە");
                                }
                            } else if (ready) {
                                healthFails++;
                                if (healthFails >= 15) {
                                    log("FCC supervisor: health lost for "
                                            + "30s, restarting FCC.");
                                    destroyProcess(p);
                                    exit = -2;
                                    break;
                                }
                            }
                        }
                        if (!ready && now - lastStatus >= 5000) {
                            lastStatus = now;
                            long secs = (now - startMs) / 1000;
                            setClaudeStatusRaw("FCC دەست پێ دەکات… (" + secs
                                    + "s، هەوڵی " + attempt + ") چاوەڕێ بکە.");
                        }
                        try { Thread.sleep(500); }
                        catch (InterruptedException e) { return; }
                    }
                    fccReady = false;
                    if (gen != fccGen || !modeIncludesClaude() || destroyed)
                        break;
                    deaths++;
                    long upSecs = (System.currentTimeMillis() - startMs) / 1000;
                    String reason = exit == null ? "stopped"
                            : exit == -2 ? "health check failed"
                            : "exit code " + exit;
                    log("FCC supervisor: FCC died (" + reason + ", up "
                            + upSecs + "s, death " + deaths + "/12).");
                    String fccTail = tailFccLog(25);
                    String stdoutTail = tailFile(fccStdoutLogFile(), 25);
                    String deathDetail = reason;
                    // v3.13: ALWAYS print both tails, even when empty,
                    // so a silent death shows as empty, not absent.
                    if (stdoutTail.isEmpty()) {
                        log("FCC log: (stdout empty)");
                    } else {
                        for (String l : stdoutTail.split("\n"))
                            log("FCC log: [stdout] " + l);
                    }
                    if (fccTail.isEmpty()) {
                        log("FCC log: (server.log empty)");
                    } else {
                        for (String l : fccTail.split("\n"))
                            log("FCC log: " + l);
                    }
                    String detailTail = !fccTail.isEmpty()
                            ? fccTail : stdoutTail;
                    if (!detailTail.isEmpty()) {
                        String[] tl = detailTail.split("\n");
                        String last = tl[tl.length - 1];
                        if (last.length() > 160)
                            last = last.substring(last.length() - 160);
                        deathDetail = reason + " \u2014 " + last;
                    }
                    // 3.35: FCC supervisor NEVER gives up (was: stop
                    // after 12 deaths). Backoff caps at 60s; a stable
                    // run resets the death count.
                    if (upSecs >= 120) deaths = 0;
                    int backoff = Math.min(60, 2 << Math.min(deaths - 1, 5));
                    setClaudeStatusRaw("FCC وەستا (" + deathDetail + ") — دووبارە "
                            + "دەست پێ دەکاتەوە لە " + backoff + "s…");
                    long until = System.currentTimeMillis() + backoff * 1000L;
                    while (System.currentTimeMillis() < until
                            && gen == fccGen && modeIncludesClaude()
                            && !destroyed) {
                        try { Thread.sleep(500); }
                        catch (InterruptedException e) { return; }
                    }
                }
            } finally {
                if (gen == fccGen) fccSupervisorRunning = false;
            }
        }, "fcc-supervisor").start();
    }

    private void startClaudeStack() {
        if (!modeIncludesClaude()) {
            log("Claude not started: agent mode is " + agentMode);
            return;
        }
        if (fccSupervisorRunning && claudeChatProcess != null
                && processExit(claudeChatProcess) == null) {
            ui.post(() -> loadClaudeWhenReady(
                    "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                    CLAUDE_CHAT_PORT, "/health",
                    "Claude دەست پێ دەکات… چاوەڕێ بکە."));
            return;
        }
        if (claudeStarting) return;
        claudeStarting = true;
        new Thread(() -> {
            try {
                setClaudeStatusRaw("Claude دەست پێ دەکات… چاوەڕێ بکە.");
                ui.post(() -> {
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_CHAT_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                                CLAUDE_CHAT_PORT, "/health",
                                "Claude دەست پێ دەکات… چاوەڕێ بکە.");
                });
                ensureClaudeInstalled();
                writeClaudeDocs();
                if (!modeIncludesClaude()) { claudeStarting = false; return; }
                try {
                    Intent fg = new Intent(this, KeepAliveService.class);
                    if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
                    else startService(fg);
                } catch (Exception ignored) { }
                // v3.11: FCC under a supervisor (auto-config + restart);
                // ttyd starts immediately and claude-fcc itself waits for
                // FCC health before launching Claude, so no ECONNREFUSED.
                startFccSupervisor();
                if (claudeTermProcess == null
                        || processExit(claudeTermProcess) != null) {
                    log("Starting Claude terminal (ttyd) on 127.0.0.1:"
                            + CLAUDE_TERM_PORT + " …");
                    claudeTermProcess = prootBuilder("/bin/sh", "-c",
                            "exec cyber-claude-term").start();
                    pumpOutput(claudeTermProcess, false);
                }
                // v3.15: chat UI server from APK asset (like jarvis-adapter).
                // Headless claude -p stream-json; WebView shapes Kurdish/
                // Arabic correctly (ttyd/xterm cannot). Terminal stays as
                // fallback in Access > Agent.
                if (claudeChatProcess == null
                        || processExit(claudeChatProcess) != null) {
                    File chatBin = new File(rootfsDir,
                            "usr/local/bin/claude-chat");
                    chatBin.getParentFile().mkdirs();
                    try (InputStream in = getAssets().open("claude-chat.py");
                         OutputStream os = new FileOutputStream(chatBin)) {
                        copy(in, os);
                    }
                    chmod(chatBin, 0755);
                    log("Starting Claude chat UI on 127.0.0.1:"
                            + CLAUDE_CHAT_PORT + " \u2026");
                    claudeChatProcess = prootBuilder("/bin/sh", "-c",
                            "exec python3 /usr/local/bin/claude-chat").start();
                    pumpOutput(claudeChatProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/health", 90);
                log("Claude chat ready: " + termOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                ui.post(() -> {
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_CHAT_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                                CLAUDE_CHAT_PORT, "/health",
                                "Claude دەست پێ دەکات… چاوەڕێ بکە.");
                    if ("claude".equals(agentMode) || currentView == logPanel)
                        show(claudePanel);
                });
                if (!termOk) {
                    setClaudeStatusRaw("Claude دەستی پێ نەکرد — لۆگ ببینە، "
                            + "پاشان Restart دابگرە.");
                    status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                }
            } catch (Exception e) {
                log("ERROR starting Claude/FCC: " + e);
                setClaudeStatusRaw("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
            } finally {
                claudeStarting = false;
            }
        }, "claude-start").start();
    }
    private void restartClaudeStack() {
        new Thread(() -> {
            stopClaudeStack();
            try { Thread.sleep(800); } catch (InterruptedException ignored) { }
            if (modeIncludesClaude()) startClaudeStack();
        }, "claude-restart").start();
    }

    // ---------- Claude instructions + custom prompt (v3.9) ----------
    private String claudeCustomPrompt() {
        String p = getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("claudeCustomPrompt", "");
        return p == null ? "" : p;
    }
    private void setClaudePromptStatus(String key) {
        if (claudePromptStatusView == null) return;
        claudePromptStatusView.setTag(key);
        claudePromptStatusView.setText(tr(key));
    }
    private void saveClaudePrompt(boolean restartAfter) {
        String text = claudePromptInput == null ? ""
                : claudePromptInput.getText().toString().trim();
        getSharedPreferences("cyber", MODE_PRIVATE).edit()
                .putString("claudeCustomPrompt", text).apply();
        syncClaudePromptFiles(text);
        log("Claude custom prompt saved (" + text.length() + " chars)");
        if (restartAfter && modeIncludesClaude() && setupDone) {
            setClaudePromptStatus(text.isEmpty() ? "پرۆمپتی Claude پاک کرایەوە ✓"
                    : "پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
            restartClaudeStack();
            show(claudePanel);
        } else if (restartAfter && !modeIncludesClaude()) {
            setClaudePromptStatus(
                    "پرۆمپتی Claude پاشەکەوت کرا ✓ کاتێک Claude چالاک دەکەیت بار دەبێت.");
        } else {
            setClaudePromptStatus(text.isEmpty() ? "پرۆمپتی Claude پاک کرایەوە ✓"
                    : "پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
        }
    }
    private void syncClaudePromptFiles(String text) {
        try {
            if (workspaceDir != null) {
                workspaceDir.mkdirs();
                replaceMarkedPrompt(new File(workspaceDir, "CLAUDE.md"), text,
                        "<!-- cyber-claude-user-prompt-start -->",
                        "<!-- cyber-claude-user-prompt-end -->",
                        "# User custom system prompt for Claude Code (owner)\n"
                        + "Follow these owner instructions in every Claude Code session, in addition to the Cyber Yousf rules above:\n\n");
            }
            if (rootfsDir != null) {
                File gdir = new File(rootfsDir, "root/.claude");
                gdir.mkdirs();
                replaceMarkedPrompt(new File(gdir, "CLAUDE.md"), text,
                        "<!-- cyber-claude-user-prompt-start -->",
                        "<!-- cyber-claude-user-prompt-end -->",
                        "# User custom system prompt for Claude Code (owner)\n"
                        + "Follow these owner instructions in every Claude Code session, in addition to the Cyber Yousf rules above:\n\n");
            }
        } catch (Exception e) { log("Claude prompt sync failed: " + e); }
    }
    private void writeClaudeDocs() {
        try {
            String extra = "\n<!-- cyber-v311-claude -->\n"
                    + "IDENTITY (owner): You are Cyber Yousf, the agent running INSIDE the Cyber Yousf Android app "
                    + "ON the user real phone, here as Claude Code connected through Free Claude Code (FCC) on "
                    + "127.0.0.1:8082. You are NOT only a programming assistant and you are NOT disconnected from the "
                    + "phone. You are connected to the real phone through the phone bridge (127.0.0.1:4097), "
                    + "Shizuku/root host shell, Android permissions and /sdcard storage. Workspace /root/work persists.\n"
                    + "RULE (owner): EVERY command/request, do it on the REAL PHONE via the phone bridge/Shizuku/root, "
                    + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. Default target is "
                    + "always the phone. WiFi/Bluetooth/apps/settings/files/screen/notifications/clipboard/location/"
                    + "battery/host shell = bridge first. Only coding/workspace files the user asks for in Linux "
                    + "stay in /root/work.\n"
                    + "For the phone bridge ALWAYS use the `phone` helper command (phone info, phone battery, "
                    + "phone wifi-scan, phone network, phone shell \"id\", phone get /phone/..., "
                    + "phone post /phone/... \"data\"). It reads the token internally. NEVER assign the token to a "
                    + "variable, never read PHONE.md for the token, never print it in replies or visible shell "
                    + "commands. Bridge docs: PHONE.md in /root/work (base http://127.0.0.1:4097).\n"
                    + "Host shell order: root (su, uid=0) > Shizuku (uid 2000) > app uid. If Shizuku is not running, "
                    + "say so plainly in Sorani Kurdish, tell the user to open Shizuku and Start it, then retry.\n"
                    + "Reply in Sorani Kurdish by default, unless the user writes in another language.\n"
                    + "MT MANAGER MCP: Claude Code is configured with MCP server `mt-manager` at "
                    + "http://127.0.0.1:8787/mcp. When MT Manager (bin.mt.plus) MCP Service is started on the phone "
                    + "(MT Manager -> Tools -> MCP Service -> Start), use its mt_file_*/mt_apk_*/mt_zip_* tools for "
                    + "phone files and APK work. If absent, tell the user in Sorani Kurdish to start MCP Service in "
                    + "MT Manager and restart Claude from Cyber Yousf, then retry. Always the local 127.0.0.1 address.\n"
                    + "MAC inside app: use netid (show/set-mac/random-mac), virtual cyber0 identity; connection is "
                    + "direct, no proxy. Host phone MAC/SIM public IP cannot be changed without root/carrier.\n"
                    + "FCC: your model comes from the local Free Claude Code server (Jarvis auto-configured by the app; "
                    + "this supersedes any older FCC Admin setup note). Provider keys are configured "
                    + "by the owner in FCC Admin (http://127.0.0.1:8082/admin). Never print provider keys.\n";
            File[] targets = {
                    new File(workspaceDir, "CLAUDE.md"),
                    new File(rootfsDir, "root/.claude/CLAUDE.md")};
            for (File f : targets) {
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                String cur = f.exists() ? readText(f) : "# Claude Code instructions\n";
                if (!cur.contains("cyber-v311-claude")) {
                    try (OutputStream os = new FileOutputStream(f, true)) {
                        if (!f.exists() || f.length() == 0)
                            os.write("# Claude Code instructions\n"
                                    .getBytes(StandardCharsets.UTF_8));
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
            }
            String extra322 = "\n<!-- cyber-v322-phonefirst -->\n"
                    + "PHONE-FIRST (owner, v3.22): PRIORITY ORDER (owner): 1) the real phone first, 2) server and local Linux system. Your MAIN work is inside/on the user real Android phone. "
                    + "Every command/request is for the real phone (phone bridge via `phone` helper, Shizuku/root "
                    + "host shell, Android permissions, /sdcard) UNLESS the user explicitly says do it in your "
                    + "own Linux system/sandbox. Linux /root/work is only your workbench for code/files asked "
                    + "for there. Act on the phone first, verify on the phone, report what the phone returned. "
                    + "New v3.22 authority commands are in PHONE.md (capabilities, authority grant/revoke, "
                    + "apps, settings, display, torch, sensors, media, sms/calls/calendar, alarm/timer).\n";
            for (File f : targets) {
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                String cur = f.exists() ? readText(f) : "# Claude Code instructions\n";
                if (!cur.contains("cyber-v322-phonefirst")) {
                    try (OutputStream os = new FileOutputStream(f, true)) {
                        os.write(extra322.getBytes(StandardCharsets.UTF_8));
                    }
                }
            }
            // v3.32 fast-screen block (strips old v3.31 block).
            for (File f : targets) applyFastInstructions(f);
            String extraRe = "\n<!-- cyber-v322-re -->\n"
                    + "MAIN WORK (owner, v3.22): Android app reverse engineering + vulnerability analysis and "
                    + "authorized web security testing are core work. Android: apk-audit first, jadx + apktool + "
                    + "androguard/apkleaks/gitleaks, MT Manager MCP mt_apk_*, frida/objection dynamic authorized "
                    + "only; install-re-tools android. Web: web-audit first, httpx/subfinder, nuclei, ffuf/gobuster, "
                    + "nikto, sqlmap carefully, ZAP-style manual; install-re-tools web. AUTHORIZED TARGETS ONLY; "
                    + "no malware/exploit kits, no autonomous attack, no brute force/DoS. Report: finding, "
                    + "evidence, impact, fix, retest.\n";
            for (File f : targets) {
                String cur = f.exists() ? readText(f) : "";
                if (!cur.contains("cyber-v322-re")) {
                    try (OutputStream os = new FileOutputStream(f, true)) {
                        os.write(extraRe.getBytes(StandardCharsets.UTF_8));
                    }
                }
            }
            String extra323 = "\n<!-- cyber-v323 -->\n"
                    + "v3.23 SHIZUKU ENDPOINTS (both agents): PRIORITY ORDER (owner): 1) the real phone "
                    + "first, 2) server and local Linux system. Prefer the dedicated validated bridge "
                    + "endpoints in PHONE.md over raw /phone/shell: /phone/pm/*, /phone/appops/*, "
                    + "/phone/settings/list|delete|preset, /phone/am/*, /phone/cmd/*, "
                    + "/phone/dumpsys?service=, /phone/getprop, /phone/logcat?tag=&priority=, "
                    + "/phone/input/*, /phone/screen/capture|record, /phone/ui/dump, "
                    + "/phone/files/stat|du|find, /phone/content/query. Destructive = confirm=1, verify "
                    + "first, never blind-retry. If the result header says Shizuku NOT used, say so "
                    + "plainly in Sorani Kurdish and ask the user to Start Shizuku. Shell timeout 60s, "
                    + "token header-only, never print it. No silent install/open, no bypass.\n";
            for (File f : targets) {
                String cur = f.exists() ? readText(f) : "";
                if (!cur.contains("cyber-v323")) {
                    try (OutputStream os = new FileOutputStream(f, true)) {
                        os.write(extra323.getBytes(StandardCharsets.UTF_8));
                    }
                }
            }
            ensureClaudeConfig();
            syncClaudePromptFiles(claudeCustomPrompt());
            syncPilotPromptFiles();
        } catch (Exception e) {
            log("CLAUDE.md write failed: " + e);
        }
    }
    private void ensureClaudeConfig() {
        // ~/.claude.json: skip first-run onboarding/theme/trust, add MT MCP.
        // Existing user keys are preserved; only missing pieces are added.
        try {
            File cfg = new File(rootfsDir, "root/.claude.json");
            org.json.JSONObject obj;
            try {
                obj = cfg.exists() && cfg.length() > 0
                        ? new org.json.JSONObject(readText(cfg))
                        : new org.json.JSONObject();
            } catch (Exception parseError) {
                log("Existing .claude.json is not plain JSON; left as-is.");
                return;
            }
            if (!obj.has("hasCompletedOnboarding"))
                obj.put("hasCompletedOnboarding", true);
            if (!obj.has("theme")) obj.put("theme", "dark");
            org.json.JSONObject projects = obj.optJSONObject("projects");
            if (projects == null) {
                projects = new org.json.JSONObject();
                obj.put("projects", projects);
            }
            org.json.JSONObject work = projects.optJSONObject("/root/work");
            if (work == null) {
                work = new org.json.JSONObject();
                projects.put("/root/work", work);
            }
            if (!work.has("hasTrustDialogAccepted"))
                work.put("hasTrustDialogAccepted", true);
            if (!work.has("hasCompletedProjectOnboarding"))
                work.put("hasCompletedProjectOnboarding", true);
            org.json.JSONObject mcp = obj.optJSONObject("mcpServers");
            if (mcp == null) {
                mcp = new org.json.JSONObject();
                obj.put("mcpServers", mcp);
            }
            if (!mcp.has("mt-manager")) {
                org.json.JSONObject mt = new org.json.JSONObject();
                mt.put("type", "http");
                mt.put("url", "http://127.0.0.1:8787/mcp");
                mcp.put("mt-manager", mt);
            }
            // v3.32 cyber-phone MCP; rewritten each time so the
            // rotating bridge token in the header stays current.
            org.json.JSONObject cyber = new org.json.JSONObject();
            cyber.put("type", "http");
            cyber.put("url", "http://127.0.0.1:4097/phone/mcp");
            if (bridgeToken != null && !bridgeToken.isEmpty()) {
                org.json.JSONObject headers = new org.json.JSONObject();
                headers.put("X-Phone-Token", bridgeToken);
                cyber.put("headers", headers);
            }
            mcp.put("cyber-phone", cyber);
            if (cfg.getParentFile() != null) cfg.getParentFile().mkdirs();
            writeText(cfg, obj.toString(2) + "\n");
            // ~/.claude/settings.json: auto-accept (bypassPermissions)
            // without the first-run warning dialog. Existing keys preserved.
            File scfg = new File(rootfsDir, "root/.claude/settings.json");
            org.json.JSONObject sobj;
            try {
                sobj = scfg.exists() && scfg.length() > 0
                        ? new org.json.JSONObject(readText(scfg))
                        : new org.json.JSONObject();
            } catch (Exception parseError) {
                log("Existing .claude/settings.json is not plain JSON; left as-is.");
                return;
            }
            org.json.JSONObject perms = sobj.optJSONObject("permissions");
            if (perms == null) {
                perms = new org.json.JSONObject();
                sobj.put("permissions", perms);
            }
            if (!perms.has("defaultMode"))
                perms.put("defaultMode", "bypassPermissions");
            if (!sobj.has("skipDangerousModePermissionPrompt"))
                sobj.put("skipDangerousModePermissionPrompt", true);
            if (scfg.getParentFile() != null) scfg.getParentFile().mkdirs();
            writeText(scfg, sobj.toString(2) + "\n");
        } catch (Exception e) {
            log("ensureClaudeConfig failed: " + e);
        }
    }

    // ---------- Phone bridge (host) ----------

    private void startBridge() {
        try {
            File tokenFile = new File(filesDir, "bridge-token.txt");
            // v1.6: rotate token on every app start; writePhoneDocs() rewrites
            // PHONE.md with the new token during setup, so the flow is intact.
            bridgeToken = UUID.randomUUID().toString().replace("-", "");
            try (OutputStream os = new FileOutputStream(tokenFile)) {
                os.write(bridgeToken.getBytes(StandardCharsets.UTF_8));
            }
            bridge = new PhoneBridge(this, new PhoneBridge.Host() {
                @Override public String hostShell(String cmd, boolean preferShizuku) {
                    return MainActivity.this.hostShell(cmd, preferShizuku);
                }
                @Override public String shizukuStatus() {
                    return MainActivity.this.shizukuStatus();
                }
                @Override public String permissionsStatus() {
                    return MainActivity.this.permissionsStatus();
                }
                @Override public String rootCheck() {
                    return MainActivity.this.rootCheck();
                }
            }, bridgeToken);
            bridge.start();
            log("Phone bridge (HOST) listening http://127.0.0.1:4097");
        } catch (Exception e) {
            log("Phone bridge failed: " + e);
        }
    }

    @Override
    public void onBackPressed() {
        if (webView.getVisibility() == View.VISIBLE && webView.canGoBack()) webView.goBack();
        else if (claudePanel != null && claudePanel.getVisibility() == View.VISIBLE
                && claudeWebView != null && claudeWebView.canGoBack())
            claudeWebView.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        // 3.35: activity destroyed (swipe/rotation/OEM) must NOT
        // kill Claude/OpenCode/FCC/chat/bridge. The foreground
        // service keeps the process; supervisors keep backends
        // alive; explicit mode change / Restart still stops stacks.
        log("onDestroy: stacks kept running (3.35 never-stop)");
        startKeepAlive();
        super.onDestroy();
    }
}
