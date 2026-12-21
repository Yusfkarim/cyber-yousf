import io, os, shutil
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
JAVA = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
src = io.open(JAVA, encoding="utf-8").read()
orig = src
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:100])
    src = src.replace(old, new)

# ---- 1. ensureClaudeInstalled: marker written only after success ----
old_ensure = r'''    private void ensureClaudeInstalled() throws IOException {
        File marker = new File(rootfsDir, "etc/cyber-claude-version");
        File claudeBin = new File(rootfsDir, "opt/claude-code/claude");
        File fccBin = new File(rootfsDir, "usr/local/bin/fcc-server");
        if (marker.exists() && claudeBin.exists() && fccBin.exists()
                && readText(marker).startsWith("3.12-1")) {
            log("Claude Code + FCC already installed.");
            return;
        }'''
new_ensure = r'''    // v3.13: the bundle marker is written by the app ONLY after a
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
                + "), re-extracting...");'''
rep(old_ensure, new_ensure)

old_extract = r'''        log("Extracting Claude Code + FCC bundle (first Claude run)…");
        extractTarGz(getAssets().open("claude-fcc.tar.gz"), rootfsDir);
        chmod(claudeBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude"), 0755);
        chmod(fccBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude-fcc"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/cyber-claude-term"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/ttyd"), 0755);
        log("Claude Code + FCC extraction done.");'''
new_extract = r'''        log("Extracting Claude Code + FCC bundle " + CLAUDE_BUNDLE_VERSION
                + " (upgrade from " + oldVersion + ")...");
        // Delete marker + stale bytecode BEFORE extracting: if the app
        // is killed mid-extraction the next run must re-extract, and
        // the old .pyc must never shadow the patched logging_config.
        try { marker.delete(); } catch (Exception ignored) { }
        try { staleLoggingPyc().delete(); } catch (Exception ignored) { }
        extractTarGz(getAssets().open("claude-fcc.tar.gz"), rootfsDir);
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
                + " -> " + CLAUDE_BUNDLE_VERSION + ").");'''
rep(old_extract, new_extract)

# ---- 2. FCC stdout/stderr capture to file (supervisor launch) ----
old_pump = r'''    private void pumpOutput(Process p, boolean toTerminal) {
        pumpOutput(p, toTerminal, "");
    }'''
new_pump = r'''    // v3.13: FCC stdout/stderr is captured to a file from launch so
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
    }'''
rep(old_pump, new_pump)

rep(r'''                        fccProcess = p;
                        pumpOutput(p, false, "FCC: ");''',
    r'''                        fccProcess = p;
                        pumpOutputToFile(p, "FCC: ", fccStdoutLogFile());''')

# ---- 3. generic tail + always print both tails on death ----
old_tail = r'''    private String tailFccLog(int maxLines) {
        try {
            File f = new File(rootfsDir, "root/.fcc/logs/server.log");'''
new_tail = r'''    private String tailFccLog(int maxLines) {
        return tailFile(new File(rootfsDir, "root/.fcc/logs/server.log"),
                maxLines);
    }
    private String tailFile(File f, int maxLines) {
        try {'''
rep(old_tail, new_tail)

old_death = r'''                    String fccTail = tailFccLog(25);
                    String deathDetail = reason;
                    if (!fccTail.isEmpty()) {
                        for (String l : fccTail.split("\n"))
                            log("FCC log: " + l);
                        String[] tl = fccTail.split("\n");
                        String last = tl[tl.length - 1];
                        if (last.length() > 160)
                            last = last.substring(last.length() - 160);
                        deathDetail = reason + " \u2014 " + last;
                    }'''
new_death = r'''                    String fccTail = tailFccLog(25);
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
                    }'''
rep(old_death, new_death)

assert src != orig
bak = JAVA + ".bak-3.12"
if not os.path.exists(bak):
    shutil.copy2(JAVA, bak)
io.open(JAVA, "w", encoding="utf-8", newline="\n").write(src)
print("MainActivity patched, bytes", len(src))

man = PROJ + "/app/AndroidManifest.xml"
m = io.open(man, encoding="utf-8").read()
assert 'android:versionCode="33"' in m and 'android:versionName="3.12"' in m
mbak = man + ".bak-3.12"
if not os.path.exists(mbak):
    shutil.copy2(man, mbak)
m = m.replace('android:versionCode="33"', 'android:versionCode="34"')
m = m.replace('android:versionName="3.12"', 'android:versionName="3.13"')
io.open(man, "w", encoding="utf-8", newline="\n").write(m)
print("manifest 3.13/34")

bs = PROJ + "/build.sh"
b = io.open(bs, encoding="utf-8").read()
assert b.count("cyber-yousf-3.12.apk") == 2
bbak = bs + ".bak-3.12"
if not os.path.exists(bbak):
    shutil.copy2(bs, bbak)
b = b.replace("cyber-yousf-3.12.apk", "cyber-yousf-3.13.apk")
io.open(bs, "w", encoding="utf-8", newline="\n").write(b)
print("build.sh 3.13")
print("PATCH-3.13-OK")
