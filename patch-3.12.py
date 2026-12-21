import io, os, shutil
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
JAVA = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
src = io.open(JAVA, encoding="utf-8").read()
orig = src
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:80])
    src = src.replace(old, new)

# 1. bundle marker 3.12-1 (forces re-extract with fixed FCC)
rep('readText(marker).startsWith("3.11-1")',
    'readText(marker).startsWith("3.12-1")')

# 2. /dev/shm bind: Android has none; FCC loguru enqueue (multiprocessing
# semaphores) died silently exit 1 without it (phone log 2026-12-21).
rep('''        cmd.add("-b"); cmd.add("/dev/pts");''',
'''        cmd.add("-b"); cmd.add("/dev/pts");
        // v3.12: Android provides no /dev/shm. FCC logging (loguru
        // enqueue) needs multiprocessing semaphores there and exited
        // silently with code 1 on the phone. Bind a writable app dir.
        File shmDir = new File(filesDir, "shm");
        shmDir.mkdirs();
        cmd.add("-b"); cmd.add(shmDir.getAbsolutePath() + ":/dev/shm");''')

# 3. tagged + redacted process output pump
rep('''    private void pumpOutput(Process p, boolean toTerminal) {
        new Thread(() -> {
            try (BufferedReader r = new BufferedReader(
                    new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) {
                    final String l = line;''',
'''    // v3.12: never let a stored Jarvis key reach the visible log.
    private String redactSecrets(String s) {
        if (s == null) return "";
        try {
            for (String k : readJarvisKeys())
                if (k != null && k.length() >= 8) s = s.replace(k, "[key]");
        } catch (Exception ignored) { }
        s = s.replaceAll("(?i)(api[_-]?keys?|authorization|bearer)"
                + "(\\\\s*[:=]\\\\s*|\\\\s+)[^\\\\s\\",}]+", "$1$2[key]");
        return s;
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
                    final String l = tag + redactSecrets(line);''')

# 4. FCC output tagged in supervisor
rep('''                        fccProcess = p;
                        pumpOutput(p, false);''',
'''                        fccProcess = p;
                        pumpOutput(p, false, "FCC: ");''')

# 5. stale-FCC cleanup + death-reason helpers, inserted before supervisor
rep('''    private void startFccSupervisor() {''',
'''    // v3.12: an FCC orphan from a previous app version can hold the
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
        try {
            File f = new File(rootfsDir, "root/.fcc/logs/server.log");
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
                    .split("\\n");
            StringBuilder sb = new StringBuilder();
            int start = Math.max(0, lines.length - maxLines);
            for (int i = start; i < lines.length; i++) {
                String l = redactSecrets(lines[i].trim());
                if (!l.isEmpty()) sb.append(l).append("\\n");
            }
            return sb.toString().trim();
        } catch (Exception e) {
            return "";
        }
    }
    private void startFccSupervisor() {''')

# 6. run cleanup once at supervisor start
rep('''            int attempt = 0;
            int deaths = 0;
            try {''',
'''            int attempt = 0;
            int deaths = 0;
            try {
                killStaleFcc();''')

# 7. death: log FCC file-log tail + reason detail in status UI
rep('''                    log("FCC supervisor: FCC died (" + reason + ", up "
                            + upSecs + "s, death " + deaths + "/12).");''',
'''                    log("FCC supervisor: FCC died (" + reason + ", up "
                            + upSecs + "s, death " + deaths + "/12).");
                    String fccTail = tailFccLog(25);
                    String deathDetail = reason;
                    if (!fccTail.isEmpty()) {
                        for (String l : fccTail.split("\\n"))
                            log("FCC log: " + l);
                        String[] tl = fccTail.split("\\n");
                        String last = tl[tl.length - 1];
                        if (last.length() > 160)
                            last = last.substring(last.length() - 160);
                        deathDetail = reason + " \\u2014 " + last;
                    }''')
rep('" + reason\n', '" + deathDetail\n')
rep('(" + reason + ") ', '(" + deathDetail + ") ')

assert src != orig
bak = JAVA + ".bak-3.11"
if not os.path.exists(bak):
    shutil.copy2(JAVA, bak)
io.open(JAVA, "w", encoding="utf-8", newline="\n").write(src)
print("MainActivity patched, bytes", len(src))

# manifest + build.sh version bump
man = PROJ + "/app/AndroidManifest.xml"
m = io.open(man, encoding="utf-8").read()
assert 'android:versionCode="32"' in m and 'android:versionName="3.11"' in m
m = m.replace('android:versionCode="32"', 'android:versionCode="33"')
m = m.replace('android:versionName="3.11"', 'android:versionName="3.12"')
io.open(man, "w", encoding="utf-8", newline="\n").write(m)
print("manifest 3.12/33")
bs = PROJ + "/build.sh"
b = io.open(bs, encoding="utf-8").read()
assert b.count("cyber-yousf-3.11.apk") == 2
b = b.replace("cyber-yousf-3.11.apk", "cyber-yousf-3.12.apk")
io.open(bs, "w", encoding="utf-8", newline="\n").write(b)
print("build.sh 3.12")
print("PATCH-3.12-OK")
