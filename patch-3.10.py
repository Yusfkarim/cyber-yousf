import io, shutil
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
MAIN = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
shutil.copy2(MAIN, MAIN + ".bak-3.9")
shutil.copy2(PROJ + "/app/AndroidManifest.xml", PROJ + "/app/AndroidManifest.xml.bak-3.9")
shutil.copy2(PROJ + "/build.sh", PROJ + "/build.sh.bak-3.9")
s = io.open(MAIN, encoding="utf-8").read()

def rep(old, new, count=1):
    global s
    assert old in s, "ANCHOR NOT FOUND: " + old[:120]
    s = s.replace(old, new, count)

K_CLAUDE = "Claude دەست پێ دەکات… چاوەڕێ بکە."
K_FCC = "FCC Admin دەست پێ دەکات… چاوەڕێ بکە."
K_OC = "OpenCode دەست پێ دەکات… چاوەڕێ بکە."
K_TIMEOUT = "سێرڤەرەکە وەڵامی نەدایەوە — لۆگ ببینە، پاشان ڕیستارت دابگرە."
K_RETRY = "پەیوەندی سەرکەوتوو نەبوو — دووبارە هەوڵ دەدرێتەوە…"
K_TERM_FCC = "تێرمیناڵی Claude ئامادەیە، بەڵام FCC وەڵام نادات — لۆگ ببینە."

# ---- imports ----
rep("import android.webkit.WebChromeClient;",
    "import android.webkit.WebChromeClient;\n"
    "import android.webkit.WebResourceError;\n"
    "import android.webkit.WebResourceRequest;")

# ---- fields ----
rep("    private TextView claudeStatusView;",
    "    private TextView claudeStatusView;\n"
    "    // v3.10: WebView wait/retry (never navigate to a local server\n"
    "    // before it answers; loading overlay instead of error page).\n"
    "    private TextView claudeLoadingView;\n"
    "    private TextView opencodeLoadingView;\n"
    "    private volatile int claudeLoadGen = 0;\n"
    "    private volatile int opencodeLoadGen = 0;\n"
    "    private volatile String claudePendingUrl = null;\n"
    "    private volatile String opencodePendingUrl = null;\n"
    "    private volatile int claudePendingPort = CLAUDE_TERM_PORT;\n"
    "    private volatile String claudePendingHealth = \"/\";\n"
    "    private volatile String claudePendingKey = \"" + K_CLAUDE + "\";\n"
    "    private volatile boolean claudeLoadingWanted = true;\n"
    "    private volatile boolean opencodeLoadingWanted = false;\n"
    "    private volatile int claudeErrorRetries = 0;\n"
    "    private volatile int opencodeErrorRetries = 0;")

# ---- tab buttons: ensure a waited load when tapped early ----
rep('opencodeTabBtn = barButton("OpenCode", "ic_code", v -> show(webView));',
    'opencodeTabBtn = barButton("OpenCode", "ic_code", v -> {\n'
    '            show(webView);\n'
    '            if (webView.getUrl() == null && opencodePendingUrl == null)\n'
    '                loadOpenCodeWhenReady();\n'
    '        });')
rep('claudeTabBtn = barButton("Claude", "ic_terminal", v -> show(claudePanel));',
    'claudeTabBtn = barButton("Claude", "ic_terminal", v -> {\n'
    '            show(claudePanel);\n'
    '            if (claudeWebView != null && claudeWebView.getUrl() == null\n'
    '                    && claudePendingUrl == null)\n'
    '                loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",\n'
    '                        CLAUDE_TERM_PORT, "/", "' + K_CLAUDE + '");\n'
    '        });')

# ---- OpenCode WebView client: hide loading + error retry ----
rep("""        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);""",
    """        webView.setWebViewClient(new WebViewClient() {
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
                }""")

rep("""        webView.setWebChromeClient(new WebChromeClient());
        webView.setVisibility(View.GONE);
        frame.addView(webView);""",
    """        webView.setWebChromeClient(new WebChromeClient());
        webView.setVisibility(View.GONE);
        frame.addView(webView);
        opencodeLoadingView = makeLoadingView(\"""" + K_OC + """\");
        opencodeLoadingView.setVisibility(View.GONE);
        frame.addView(opencodeLoadingView);""")

# ---- Claude buttons: waited loads ----
rep("""        Button claudeTermBtn = makeButton("Claude Code", true, v -> {
            if (claudeWebView != null)
                claudeWebView.loadUrl("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/");
        });""",
    """        Button claudeTermBtn = makeButton("Claude Code", true, v ->
                loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                        CLAUDE_TERM_PORT, "/", \"""" + K_CLAUDE + """\"));""")
rep("""        Button claudeAdminBtn = makeButton("FCC Admin", false, v -> {
            if (claudeWebView != null)
                claudeWebView.loadUrl("http://127.0.0.1:" + FCC_PORT + "/admin");
        });""",
    """        Button claudeAdminBtn = makeButton("FCC Admin", false, v ->
                loadClaudeWhenReady("http://127.0.0.1:" + FCC_PORT + "/admin",
                        FCC_PORT, "/v1/models", \"""" + K_FCC + """\"));""")

# ---- Claude WebView client + loading overlay frame ----
rep("""        claudeWebView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        claudeWebView.setWebViewClient(new WebViewClient());
        claudeWebView.setWebChromeClient(new WebChromeClient());
        claudeWebView.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        claudePanel.addView(claudeWebView);""",
    """        claudeWebView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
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
                        || url.startsWith("http://127.0.0.1:" + FCC_PORT))) {
                    claudeErrorRetries = 0;
                    claudePendingUrl = null;
                    claudeLoadingWanted = false;
                    if (claudeLoadingView != null)
                        claudeLoadingView.setVisibility(View.GONE);
                }
            }
        });
        claudeWebView.setWebChromeClient(new WebChromeClient());
        FrameLayout claudeFrame = new FrameLayout(this);
        claudeFrame.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        claudeWebView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        claudeFrame.addView(claudeWebView);
        claudeLoadingView = makeLoadingView(\"""" + K_CLAUDE + """\");
        claudeFrame.addView(claudeLoadingView);
        claudePanel.addView(claudeFrame);""")

# ---- Access FCC Admin button ----
rep("""                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    if (claudeWebView != null)
                        claudeWebView.loadUrl("http://127.0.0.1:" + FCC_PORT + "/admin");""",
    """                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    loadClaudeWhenReady("http://127.0.0.1:" + FCC_PORT + "/admin",
                            FCC_PORT, "/v1/models", \"""" + K_FCC + """\");""")

# ---- translations for new keys ----
anchor = 'm.put("' + K_CLAUDE + '", new String[]{"جارٍ بدء Claude… انتظر.","Claude is starting… wait."});'
assert anchor in s, "tr anchor"
rep(anchor, anchor + "\n"
    '        m.put("' + K_FCC + '", new String[]{"جارٍ بدء FCC Admin… انتظر.","FCC Admin is starting… wait."});\n'
    '        m.put("' + K_OC + '", new String[]{"جارٍ بدء OpenCode… انتظر.","OpenCode is starting… wait."});\n'
    '        m.put("' + K_TIMEOUT + '", new String[]{"لم يستجب الخادم — انظر السجل ثم اضغط إعادة التشغيل.","The server did not answer — see Log, then press Restart."});\n'
    '        m.put("' + K_RETRY + '", new String[]{"فشل الاتصال — تتم إعادة المحاولة…","Connection failed — retrying…"});\n'
    '        m.put("' + K_TERM_FCC + '", new String[]{"طرفية Claude جاهزة، لكن FCC لا يستجيب — انظر السجل.","Claude terminal is ready, but FCC is not answering — see Log."});')

# ---- applyAppLanguage: loading views are dynamic tag views ----
rep("|| t == claudePromptStatusView || t == agentModeStatusView || t == claudeStatusView;",
    "|| t == claudePromptStatusView || t == agentModeStatusView || t == claudeStatusView\n"
    "                    || t == claudeLoadingView || t == opencodeLoadingView;")
rep("""                if ((t == macStatusView || t == promptStatusView || t == claudePromptStatusView
                        || t == agentModeStatusView || t == claudeStatusView)""",
    """                if ((t == macStatusView || t == promptStatusView || t == claudePromptStatusView
                        || t == agentModeStatusView || t == claudeStatusView
                        || t == claudeLoadingView || t == opencodeLoadingView)""")

# ---- show(): opencode loading overlay follows tab ----
rep("""        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);""",
    """        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);
        if (opencodeLoadingView != null)
            opencodeLoadingView.setVisibility(v == webView && opencodeLoadingWanted
                    ? View.VISIBLE : View.GONE);""")

# ---- generic wait/retry loader (insert before setup section) ----
loader = '''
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
        loadWhenReady(true, url, port, healthPath, key, 360);
    }
    private void loadOpenCodeWhenReady() {
        loadWhenReady(false, "http://127.0.0.1:" + PORT + "/", PORT, "/",
                "''' + K_OC + '''", 300);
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
                        if (gen == (claude ? claudeLoadGen : opencodeLoadGen))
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
                setLoadingText(lv, "''' + K_TIMEOUT + '''", "");
                if (lv != null) lv.setVisibility(View.VISIBLE);
                log("Timed out waiting for " + url + " after "
                        + maxSeconds + "s");
                status("''' + K_TIMEOUT + '''");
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
        setLoadingText(lv, "''' + K_RETRY + '''", "");
        if (lv != null) lv.setVisibility(View.VISIBLE);
        try { view.stopLoading(); } catch (Exception ignored) { }
        if (retries > 5) {
            setLoadingText(lv, "''' + K_TIMEOUT + '''", "");
            status("''' + K_TIMEOUT + '''");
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

'''
rep("    // ---------- setup ----------", loader + "    // ---------- setup ----------")

# ---- extractor hardlink: copy fallback (root cause of FCC crash) ----
rep("""                case '1': // hardlink: copy target if present, else symlink
                    if (out.getParentFile() != null) out.getParentFile().mkdirs();
                    deleteRecursive(out);
                    File target = new File(dest, link.startsWith("./") ? link.substring(2) : link);
                    try { Os.link(target.getAbsolutePath(), out.getAbsolutePath()); }
                    catch (Exception e) {
                        try { Os.symlink(link, out.getAbsolutePath()); } catch (Exception ignored) { }
                    }
                    skipTarData(gz, size);
                    break;""",
    """                case '1': // hardlink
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
                    break;""")

# ---- mode guards: never start a non-selected agent ----
rep("""    private void startJarvisAdapter() {
        try {""",
    """    private void startJarvisAdapter() {
        if (!modeIncludesOpenCode()) {
            log("Jarvis adapter not started: agent mode is " + agentMode);
            return;
        }
        try {""")
rep("""    private void startOpenCode() {
        try {""",
    """    private void startOpenCode() {
        if (!modeIncludesOpenCode()) {
            log("OpenCode not started: agent mode is " + agentMode);
            return;
        }
        try {""")
rep("""    private void startClaudeStack() {
        if (claudeStarting) return;""",
    """    private void startClaudeStack() {
        if (!modeIncludesClaude()) {
            log("Claude not started: agent mode is " + agentMode);
            return;
        }
        if (claudeStarting) return;""")

# ---- OpenCode start: loading overlay + waited load ----
rep("""            pumpOutput(opencodeProcess, false);
            waitForServer();""",
    """            pumpOutput(opencodeProcess, false);
            loadOpenCodeWhenReady();
            waitForServer();""")
rep("""                        ui.post(() -> {
                            webView.loadUrl("http://127.0.0.1:" + PORT + "/");
                            if (modeIncludesOpenCode()
                                    && (currentView == logPanel || currentView == webView
                                        || currentView == null))
                                show(webView);
                        });""",
    """                        ui.post(() -> {
                            loadOpenCodeWhenReady();
                            if (modeIncludesOpenCode()
                                    && (currentView == logPanel || currentView == webView
                                        || currentView == null))
                                show(webView);
                        });""")
rep("""            status("OpenCode did not answer in 3 min — see Log / Terminal.");
            log("Health check timed out. Try Terminal: opencode --version");""",
    """            status("OpenCode did not answer in 3 min — see Log / Terminal.");
            log("Health check timed out. Try Terminal: opencode --version");
            // Keep waiting behind the loading overlay instead of a
            // dead end; loadWhenReady has its own cap + status.
            if (modeIncludesOpenCode()) loadOpenCodeWhenReady();""")

# ---- stop stacks cancel pending loads ----
rep("""    private void stopOpenCodeStack() {
        if (opencodeProcess != null) {""",
    """    private void stopOpenCodeStack() {
        opencodeLoadGen++;
        opencodePendingUrl = null;
        opencodeLoadingWanted = false;
        ui.post(() -> {
            if (opencodeLoadingView != null)
                opencodeLoadingView.setVisibility(View.GONE);
        });
        if (opencodeProcess != null) {""")
rep("""    private void stopClaudeStack() {
        if (claudeTermProcess != null) {""",
    """    private void stopClaudeStack() {
        claudeLoadGen++;
        claudePendingUrl = null;
        claudeLoadingWanted = true;
        ui.post(() -> {
            setLoadingText(claudeLoadingView, \"""" + K_CLAUDE + """\", "");
            if (claudeLoadingView != null)
                claudeLoadingView.setVisibility(View.VISIBLE);
        });
        if (claudeTermProcess != null) {""")

# ---- Claude bundle marker bump (force re-extract over broken 3.9) ----
rep('&& readText(marker).startsWith("3.9-1")) {',
    '&& readText(marker).startsWith("3.10-1")) {')

# ---- startClaudeStack: loading now, ttyd not blocked behind FCC wait ----
rep("""                setClaudeStatus(\"""" + K_CLAUDE + """\");
                ensureClaudeInstalled();""",
    """                setClaudeStatus(\"""" + K_CLAUDE + """\");
                ui.post(() -> {
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_TERM_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                CLAUDE_TERM_PORT, "/", \"""" + K_CLAUDE + """\");
                });
                ensureClaudeInstalled();""")

old_block = """                boolean fccOk = waitHttpOk(
                        "http://127.0.0.1:" + FCC_PORT + "/v1/models", 240);
                log("FCC /v1/models ready: " + fccOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                if (claudeTermProcess == null) {
                    log("Starting Claude terminal (ttyd) on 127.0.0.1:"
                            + CLAUDE_TERM_PORT + " …");
                    claudeTermProcess = prootBuilder("/bin/sh", "-c",
                            "exec cyber-claude-term").start();
                    pumpOutput(claudeTermProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/", 90);
                log("Claude terminal ready: " + termOk);
                if (fccOk && termOk) {
                    setClaudeStatus("Claude Code ئامادەیە ✓");
                    status("Claude Code کار دەکات — http://127.0.0.1:" + CLAUDE_TERM_PORT);
                    ui.post(() -> {
                        if (claudeWebView != null)
                            claudeWebView.loadUrl(
                                    "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/");
                        if ("claude".equals(agentMode) || currentView == logPanel)
                            show(claudePanel);
                    });
                } else {"""
new_block = """                // v3.10: start ttyd immediately, do not block it behind
                // the FCC wait (in 3.9 an FCC crash meant 4099 never
                // started). Both processes run in parallel; waits follow.
                if (claudeTermProcess == null) {
                    log("Starting Claude terminal (ttyd) on 127.0.0.1:"
                            + CLAUDE_TERM_PORT + " …");
                    claudeTermProcess = prootBuilder("/bin/sh", "-c",
                            "exec cyber-claude-term").start();
                    pumpOutput(claudeTermProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/", 90);
                log("Claude terminal ready: " + termOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                ui.post(() -> {
                    // Load the terminal unless the owner is waiting for
                    // FCC Admin; loadWhenReady polls until it answers.
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_TERM_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                CLAUDE_TERM_PORT, "/", \"""" + K_CLAUDE + """\");
                });
                boolean fccOk = waitHttpOk(
                        "http://127.0.0.1:" + FCC_PORT + "/v1/models", 240);
                log("FCC /v1/models ready: " + fccOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                if (fccOk && termOk) {
                    setClaudeStatus("Claude Code ئامادەیە ✓");
                    status("Claude Code کار دەکات — http://127.0.0.1:" + CLAUDE_TERM_PORT);
                    ui.post(() -> {
                        if (claudePendingUrl == null
                                || claudePendingUrl.contains(
                                        ":" + CLAUDE_TERM_PORT))
                            loadClaudeWhenReady(
                                    "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                    CLAUDE_TERM_PORT, "/", \"""" + K_CLAUDE + """\");
                        if ("claude".equals(agentMode) || currentView == logPanel)
                            show(claudePanel);
                    });
                } else if (termOk) {
                    setClaudeStatus(\"""" + K_TERM_FCC + """\");
                    status(\"""" + K_TERM_FCC + """\");
                    ui.post(() -> {
                        if ("claude".equals(agentMode) || currentView == logPanel)
                            show(claudePanel);
                    });
                } else {"""
rep(old_block, new_block)

io.open(MAIN, "w", encoding="utf-8").write(s)
print("MainActivity patched, loadUrl count:", s.count("loadUrl"))
print("brace delta:", s.count("{") - s.count("}"))

# ---- manifest + build.sh version ----
mf = PROJ + "/app/AndroidManifest.xml"
t = io.open(mf, encoding="utf-8").read()
assert 'android:versionCode="30"' in t and 'android:versionName="3.9"' in t
t = t.replace('android:versionCode="30"', 'android:versionCode="31"')
t = t.replace('android:versionName="3.9"', 'android:versionName="3.10"')
io.open(mf, "w", encoding="utf-8").write(t)
print("manifest 3.10 / 31")

bs = PROJ + "/build.sh"
t = io.open(bs, encoding="utf-8").read()
assert t.count("cyber-yousf-3.9.apk") == 2, t.count("cyber-yousf-3.9.apk")
t = t.replace("cyber-yousf-3.9.apk", "cyber-yousf-3.10.apk")
io.open(bs, "w", encoding="utf-8").write(t)
print("build.sh 3.10")
print("PATCH-3.10-OK")
