import pathlib, shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path, pairs):
    p=root/path; s=p.read_text()
    bak=p.with_name(p.name+'.bak-2.9')
    if not bak.exists(): shutil.copy(p,bak)
    for a,b in pairs:
        if a not in s: raise SystemExit(f'MISSING in {path}: {a[:120]!r}')
        s=s.replace(a,b)
    p.write_text(s); print('patched',path)

rep('app/AndroidManifest.xml',[
 ('android:versionCode="20"','android:versionCode="21"'),
 ('android:versionName="2.9"','android:versionName="3.0"'),
 ('Cyber Yusf','Cyber Yousf'),
])
rep('app/res/values/strings.xml',[('Cyber Yusf','Cyber Yousf')])
rep('build.sh',[('cyber-yusf-2.9.apk','cyber-yousf-3.0.apk')])

main='app/src/com/yusf/opencodelinux/MainActivity.java'
rep(main,[
 ('import android.graphics.drawable.GradientDrawable;',
  'import android.graphics.drawable.GradientDrawable;\nimport android.graphics.drawable.StateListDrawable;'),
 # readable slate/teal palette (was orange/gold, eye-hurting)
 ('''    // v2.2 design palette: near-black + green accent (matches owner icon)
    private static final int C_BG = Color.rgb(14, 8, 3);
    private static final int C_CARD = Color.rgb(38, 22, 8);
    private static final int C_INPUT = Color.rgb(26, 15, 5);
    private static final int C_SECONDARY = Color.rgb(56, 32, 10);
    private static final int C_BORDER = Color.rgb(150, 84, 18);
    private static final int C_GREEN = Color.rgb(255, 138, 0);
    private static final int C_ACCENT = Color.rgb(255, 193, 7);
    private static final int C_TEXT = Color.rgb(255, 244, 224);
    private static final int C_MUTED = Color.rgb(216, 178, 128);
    private static final int C_ON_GREEN = Color.rgb(42, 20, 0);''',
  '''    // v3.0 palette: deep slate + soft teal/sky, easy on the eyes, high
    // contrast text (owner: orange/gold hurt the eyes).
    private static final int C_BG = Color.rgb(13, 18, 24);
    private static final int C_CARD = Color.rgb(24, 32, 42);
    private static final int C_INPUT = Color.rgb(17, 24, 33);
    private static final int C_SECONDARY = Color.rgb(32, 43, 56);
    private static final int C_BORDER = Color.rgb(62, 82, 102);
    private static final int C_GREEN = Color.rgb(45, 212, 191);
    private static final int C_ACCENT = Color.rgb(125, 211, 252);
    private static final int C_TEXT = Color.rgb(241, 245, 249);
    private static final int C_MUTED = Color.rgb(182, 194, 210);
    private static final int C_ON_GREEN = Color.rgb(6, 32, 28);'''),
 ('Cyber Yusf','Cyber Yousf'),
 # state fields
 ('''    private IShizukuShell shizukuShell;
    private final Object shizukuLock = new Object();''',
  '''    private IShizukuShell shizukuShell;
    private final Object shizukuLock = new Object();
    private volatile boolean shizukuPermRequested = false;
    private volatile int rootState = 0; // 0 unknown, 1 root ok, 2 no/denied
    private volatile String rootSuPath = null;
    private String cachedAutoAcceptJs = null;
    private final StringBuilder pendingLog = new StringBuilder();
    private boolean logFlushQueued = false;'''),
 # seamless Shizuku: auto-request once + pre-bind on binder/permission
 ('''        Shizuku.addBinderReceivedListenerSticky(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder received");
            refreshAccess();
        });''',
  '''        Shizuku.addBinderReceivedListenerSticky(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder received");
            ensureShizukuReady();
            refreshAccess();
        });'''),
 ('''            log("Shizuku permission: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\\u062f\\u0631\\u0627" : "\\u0695\\u06d5\\u062a \\u06a9\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5"));
            refreshAccess();''',
  '''            log("Shizuku permission: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\\u062f\\u0631\\u0627" : "\\u0695\\u06d5\\u062a \\u06a9\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5"));
            if (grantResult == PackageManager.PERMISSION_GRANTED) ensureShizukuReady();
            refreshAccess();'''),
 ('''    protected void onResume() {
        super.onResume();
        refreshAccess();
    }''',
  '''    protected void onResume() {
        super.onResume();
        ensureShizukuReady();
        refreshAccess();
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
    }'''),
 # nicer softer 3D + pressed state
 ('''        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{shade(fill, 1.45f), fill, shade(fill, 0.62f)});''',
  '''        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{shade(fill, 1.22f), fill, shade(fill, 0.80f)});'''),
 ('''    private Button makeButton(String text, boolean primary,
                              View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setMinHeight(dp(52));
        b.setPadding(dp(14), dp(8), dp(14), dp(8));
        b.setTextColor(primary ? C_ON_GREEN : C_TEXT);
        b.setBackground(primary
                ? roundedBg(C_GREEN, 0, 16)
                : roundedBg(C_SECONDARY, C_BORDER, 16));
        b.setOnClickListener(l);
        b.setElevation(dp(4));
        return b;
    }''',
  '''    private StateListDrawable buttonBg(int fill, int stroke, int radiusDp) {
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
    }'''),
 # tab pressed state too
 ('''        b.setTextColor(C_TEXT);
        b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));''',
  '''        b.setTextColor(C_TEXT);
        b.setBackground(buttonBg(C_SECONDARY, C_BORDER, 14));
        b.setStateListAnimator(null);'''),
 # WebView speed: hardware layer + cache, cache JS, fewer reinjects
 ('''        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);''',
  '''        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);'''),
 ('''                try {
                    String js;
                    try (java.io.InputStream in = getAssets().open("autoaccept.js");
                         java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream()) {
                        byte[] chunk = new byte[4096];
                        int n;
                        while ((n = in.read(chunk)) > 0) buf.write(chunk, 0, n);
                        js = new String(buf.toByteArray(), StandardCharsets.UTF_8);
                    }
                    view.evaluateJavascript(js, value ->
                            log("Auto-accept/Kurdish v1.6: " + value));
                    for (int delay : new int[]{1500, 4000, 8000}) {''',
  '''                try {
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
                    for (int delay : new int[]{1500, 4000}) {'''),
 # log batching + cap (no lag from append/fullScroll storms)
 ('''    private void log(String s) {
        ui.post(() -> {
            logView.append(s + "\\n");
            logScroll.post(() -> logScroll.fullScroll(View.FOCUS_DOWN));
        });
    }''',
  '''    private void log(String s) {
        synchronized (pendingLog) {
            pendingLog.append(s).append('\\n');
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
    }'''),
 # root status in Access status card
 ('''            accessView.setText("Shizuku: " + shizukuStatus() + "\\n"
                    + "\\u062f\\u06d5\\u0633\\u062a\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0646: " + (PhoneAccessibilityService.instance != null
                        ? "\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5" : "\\u0646\\u0627\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5"));''',
  '''            accessView.setText("Shizuku: " + shizukuStatus() + "\\n"
                    + "Root: " + rootStatus() + "\\n"
                    + "\\u062f\\u06d5\\u0633\\u062a\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0646: " + (PhoneAccessibilityService.instance != null
                        ? "\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5" : "\\u0646\\u0627\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5"));'''),
 # root detection/use + hostShell order root>shizuku>app
 ('''    /** Host-side shell: Shizuku (uid 2000/root) if available, else app-uid shell. */
    public String hostShell(String cmd, boolean preferShizuku) {
        if (preferShizuku) {''',
  '''    private static final String[] SU_PATHS = {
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
        if (rootState == 1) return "\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5 (su, uid=0)";
        String su = findSu();
        if (su == null) return "\\u0646\\u06cc\\u06cc\\u06d5 \\u2014 Shizuku \\u0628\\u06d5\\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u0647\\u06ce\\u0646\\u0631\\u06ce\\u062a";
        return rootState == 2
                ? "\\u062f\\u06c6\\u0632\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5 (" + su + ") \\u0628\\u06d5\\u06b5\\u0627\\u0645 \\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u0646\\u06d5\\u062f\\u0631\\u0627"
                : "\\u062f\\u06c6\\u0632\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5 (" + su + ") \\u2014 \\u0644\\u06d5 \\u06cc\\u06d5\\u06a9\\u06d5\\u0645 \\u06a9\\u0627\\u0631\\u062f\\u0627 \\u062f\\u0627\\u0648\\u0627\\u06cc \\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u062f\\u06d5\\u06a9\\u0627\\u062a";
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
        String quoted = "'" + cmd.replace("'", "'\\\\''") + "'";
        return appShellTimeout(su + " -c " + quoted, 60);
    }

    /** Host shell order: root (if granted) > Shizuku > app uid. */
    public String hostShell(String cmd, boolean preferShizuku) {
        if (preferShizuku) {
            try {
                String r = rootShell(cmd);
                if (r != null) return "[host via root uid=0]\\n" + r;
            } catch (Exception ignored) { }'''),
 # rootcheck uses new detection, Kurdish summary first
 ('''    public String rootCheck() {
        StringBuilder sb = new StringBuilder();
        String[] paths = {"/system/bin/su", "/system/xbin/su", "/sbin/su", "/data/adb/magisk/su",
                "/system/bin/magisk", "/data/adb/ksu/bin/su"};
        boolean found = false;
        for (String path : paths) {
            boolean exists = new File(path).exists();
            sb.append(path).append(" exists=").append(exists).append('\\n');
            if (exists) found = true;
        }
        sb.append(hostShell("which su; ls -la /system/bin/su /system/xbin/su 2>&1", true));
        if (found) {
            sb.append("su present, trying (may prompt on phone, 8s timeout):\\n");
            sb.append(appShellTimeout("su -c id", 8));
        } else {
            sb.append("No su found: phone is not rooted (or root hidden). "
                    + "Shizuku shell is the highest host privilege available.\\n");
        }
        return sb.toString();
    }''',
  '''    public String rootCheck() {
        StringBuilder sb = new StringBuilder();
        sb.append("Root: ").append(rootStatus()).append('\\n');
        for (String path : SU_PATHS) {
            sb.append(path).append(" exists=").append(new File(path).exists()).append('\\n');
        }
        String su = findSu();
        if (su != null) {
            rootState = 0; // explicit check re-probes (may prompt once)
            String out = rootShell("id; getprop ro.product.model");
            sb.append(out != null ? "[host via root uid=0]\\n" + out
                    : "Root \\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u0646\\u06d5\\u062f\\u0631\\u0627 \\u2014 Shizuku \\u0628\\u06d5\\u06a9\\u0627\\u0631 \\u062f\\u06d5\\u0647\\u06ce\\u0646\\u0631\\u06ce\\u062a.\\n");
        } else {
            sb.append("No su found: phone is not rooted (or root hidden). "
                    + "Shizuku shell is the highest host privilege available.\\n");
        }
        return sb.toString();
    }'''),
 # docs mention root/Shizuku seamless
 ('''+ "Shizuku shell = Android shell uid 2000 (or root if Shizuku runs as root). Not full root by itself.\\n\\n"''',
  '''+ "Host shell order: root (su, rooted phones, uid=0) > Shizuku (uid 2000) > app uid. "
                    + "Once Shizuku is connected+granted it is pre-bound: no extra steps. "
                    + "On rooted phones the first host command may prompt for root once.\\n\\n"'''),
])
# PhoneBridge rename in identity strings
rep('app/src/com/yusf/opencodelinux/PhoneBridge.java',[('Cyber Yusf','Cyber Yousf')])
print('OK')
