import re, shutil
P="/data/muse-workspace/projects/opencode-linux-app"
F=P+"/app/src/com/yusf/opencodelinux/MainActivity.java"
s=open(F,encoding="utf-8").read()
orig=s
def rep(old,new,n=1):
    global s
    assert s.count(old)>=n, "NOT FOUND: "+old[:120]
    s=s.replace(old,new,n)

# fields + port
rep("    private Process claudeTermProcess;",
    "    private Process claudeTermProcess;\n    private Process claudeChatProcess; // v3.15 chat UI server")
rep("    private static final int CLAUDE_TERM_PORT = 4099;",
    "    private static final int CLAUDE_TERM_PORT = 4099;\n"
    "    private static final int CLAUDE_CHAT_PORT = 4100; // v3.15 RTL chat UI")
rep("    private volatile int claudePendingPort = CLAUDE_TERM_PORT;",
    "    private volatile int claudePendingPort = CLAUDE_CHAT_PORT;")

# Claude tab opens chat directly
rep('''                loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                        CLAUDE_TERM_PORT, "/",''',
    '''                loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                        CLAUDE_CHAT_PORT, "/health",''')

# Panel: remove the two big buttons row entirely (v3.15)
start=s.index("        LinearLayout claudeRow = new LinearLayout(this);")
end=s.index("        claudeStatusView = new TextView(this);")
removed=s[start:end]
assert "Claude Code" in removed and "FCC Admin" in removed
s=s[:start]+("        // v3.15: no big Claude Code / FCC Admin buttons; the Claude\n"
             "        // tab opens the chat UI directly (full height). FCC Admin\n"
             "        // and the ttyd terminal live in Access > Agent.\n")+s[end:]

# status chrome hidden (chat UI has its own slim status)
rep('''        claudeStatusView.setTextSize(12);
        claudeStatusView.setPadding(dp(14), dp(2), dp(14), dp(4));''',
    '''        claudeStatusView.setTextSize(11);
        claudeStatusView.setSingleLine(true);
        claudeStatusView.setPadding(dp(14), dp(1), dp(14), dp(1));
        claudeStatusView.setVisibility(View.GONE); // v3.15 full-screen chat''')

# page-finished recognises chat port too
rep('''                                "http://127.0.0.1:" + CLAUDE_TERM_PORT)
                        || url.startsWith("http://127.0.0.1:" + FCC_PORT))) {''',
    '''                                "http://127.0.0.1:" + CLAUDE_TERM_PORT)
                        || url.startsWith("http://127.0.0.1:" + CLAUDE_CHAT_PORT)
                        || url.startsWith("http://127.0.0.1:" + FCC_PORT))) {''')

# Access > Agent: small terminal fallback button after FCC Admin button
rep('''        btnIcon(fccAdminBtn, "ic_key", 18, C_ACCENT);''',
    '''        btnIcon(fccAdminBtn, "ic_key", 18, C_ACCENT);
        Button claudeTermBtn2 = styledButton(modeCard, "Claude Terminal (ttyd)",
                false, v -> {
                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                            CLAUDE_TERM_PORT, "/",
                            "Claude \\u062f\\u06d5\\u0633\\u062a \\u067e\\u06ce \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u2026 \\u0686\\u0627\\u0648\\u06d5\\u0695\\u06ce \\u0628\\u06a9\\u06d5.");
                });
        btnIcon(claudeTermBtn2, "ic_terminal", 18, C_ACCENT);''')

# stop stack: also stop chat server
rep('''        if (claudeTermProcess != null) {
            destroyProcess(claudeTermProcess); claudeTermProcess = null;
            log("Claude terminal stopped (agent mode).");
        }''',
    '''        if (claudeTermProcess != null) {
            destroyProcess(claudeTermProcess); claudeTermProcess = null;
            log("Claude terminal stopped (agent mode).");
        }
        if (claudeChatProcess != null) {
            destroyProcess(claudeChatProcess); claudeChatProcess = null;
            log("Claude chat stopped (agent mode).");
        }''')

# startClaudeStack: default loads -> chat; install+start chat server
rep('''        if (fccSupervisorRunning && claudeTermProcess != null
                && processExit(claudeTermProcess) == null) {
            ui.post(() -> loadClaudeWhenReady(
                    "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                    CLAUDE_TERM_PORT, "/",''',
    '''        if (fccSupervisorRunning && claudeChatProcess != null
                && processExit(claudeChatProcess) == null) {
            ui.post(() -> loadClaudeWhenReady(
                    "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                    CLAUDE_CHAT_PORT, "/health",''')
# remaining pending-url guards + loads inside startClaudeStack (3 spots)
s=s.replace(''':" + CLAUDE_TERM_PORT))''', ''':" + CLAUDE_CHAT_PORT))''')
s=s.replace('''                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                CLAUDE_TERM_PORT, "/",''',
            '''                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",
                                CLAUDE_CHAT_PORT, "/health",''')
assert s.count("CLAUDE_CHAT_PORT")>=8, s.count("CLAUDE_CHAT_PORT")

rep('''                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/", 90);
                log("Claude terminal ready: " + termOk);''',
    '''                // v3.15: chat UI server from APK asset (like jarvis-adapter).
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
                            + CLAUDE_CHAT_PORT + " \\u2026");
                    claudeChatProcess = prootBuilder("/bin/sh", "-c",
                            "exec python3 /usr/local/bin/claude-chat").start();
                    pumpOutput(claudeChatProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/health", 90);
                log("Claude chat ready: " + termOk);''')

# onDestroy
rep("        if (claudeTermProcess != null) claudeTermProcess.destroy();",
    "        if (claudeTermProcess != null) claudeTermProcess.destroy();\n"
    "        if (claudeChatProcess != null) claudeChatProcess.destroy();")

assert s!=orig
shutil.copy(F,F+".bak-3.14")
open(F,"w",encoding="utf-8").write(s)
print("MainActivity patched, lines", s.count("\n")+1)

# manifest + build.sh version
M=P+"/app/AndroidManifest.xml"; m=open(M).read()
assert 'android:versionCode="35"' in m and 'android:versionName="3.14"' in m
m=m.replace('android:versionCode="35"','android:versionCode="36"')
m=m.replace('android:versionName="3.14"','android:versionName="3.15"')
open(M,"w").write(m)
B=P+"/build.sh"; b=open(B).read()
assert b.count("cyber-yousf-3.14.apk")==2
b=b.replace("cyber-yousf-3.14.apk","cyber-yousf-3.15.apk")
b=b.replace("# v3.14: Claude/FCC bundle","# v3.15: Claude/FCC bundle")
open(B,"w").write(b)
print("manifest+build.sh bumped to 3.15/36")
