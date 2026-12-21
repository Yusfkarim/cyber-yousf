#!/usr/bin/env python3
"""Cyber Yousf 3.13 -> 3.14 patch. Run on Fly in project dir.
Removes Claude/FCC bundle from APK; app downloads it resumably with
SHA-256 verification on first Claude enable. Usage: patch-3.14.py <tunnel_url>"""
import hashlib, os, shutil, sys

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
TUNNEL = sys.argv[1].rstrip("/")
assert TUNNEL.startswith("https://") and "trycloudflare.com" in TUNNEL, TUNNEL
BUNDLE_SHA = "0e36af21f75401d6fe3d7779bda05c1d143d95c57c3225a2e93a4355d1e6e8e4"
BUNDLE_SIZE = 245607220

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

# --- bundle copy in bundle-host must be exact before asset removal ---
host_bundle = os.path.join(ROOT, "bundle-host/claude-fcc-3.13-1.tar.gz")
assert os.path.getsize(host_bundle) == BUNDLE_SIZE
assert sha256(host_bundle) == BUNDLE_SHA, "bundle-host copy hash mismatch"
asset = os.path.join(ROOT, "app/assets/claude-fcc.tar.gz")
if os.path.exists(asset):
    assert sha256(asset) == BUNDLE_SHA
    shutil.copy2(asset, os.path.join(ROOT, "work/claude-fcc-3.13-1.tar.gz.bak"))
    os.remove(asset)
    print("removed app/assets/claude-fcc.tar.gz (copies in bundle-host/ and work/)")

def patch(path, pairs, backup_suffix=".bak-3.13"):
    src = open(path, encoding="utf-8").read()
    orig = src
    for old, new in pairs:
        n = src.count(old)
        assert n == 1, "%s: anchor count %d for %r" % (path, n, old[:90])
        src = src.replace(old, new)
    if src != orig:
        bak = path + backup_suffix
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
        open(path, "w", encoding="utf-8").write(src)
        print("patched", path)

# --- manifest ---
patch(os.path.join(ROOT, "app/AndroidManifest.xml"), [
    ('android:versionCode="34"', 'android:versionCode="35"'),
    ('android:versionName="3.13"', 'android:versionName="3.14"'),
])

# --- build.sh ---
build = os.path.join(ROOT, "build.sh")
src = open(build, encoding="utf-8").read()
assert src.count("cyber-yousf-3.13.apk") == 2
src = src.replace("cyber-yousf-3.13.apk", "cyber-yousf-3.14.apk")
guard = ('# v3.14: Claude/FCC bundle must NOT be inside the APK (downloaded\n'
         '# resumably on first Claude enable); fail the build if it returns.\n'
         'if [ -f app/assets/claude-fcc.tar.gz ]; then\n'
         '  echo "ERROR: app/assets/claude-fcc.tar.gz present; bundle must stay out of the APK" >&2\n'
         '  exit 1\n'
         'fi\n')
anchor = 'mkdir -p "$OUT" app/assets/host app/res/mipmap-xxxhdpi\n'
assert src.count(anchor) == 1 and guard not in src
src = src.replace(anchor, anchor + guard)
if not os.path.exists(build + ".bak-3.13"):
    shutil.copy2(build, build + ".bak-3.13")
open(build, "w", encoding="utf-8").write(src)
print("patched build.sh")

# --- MainActivity ---
main = os.path.join(ROOT, "app/src/com/yusf/opencodelinux/MainActivity.java")
src = open(main, encoding="utf-8").read()
assert "CLAUDE_BUNDLE_URLS" not in src, "already patched"

DOWNLOAD_CODE = r'''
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
            "__TUNNEL_URL__/cyber-yousf/claude-fcc-3.13-1.tar.gz",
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
'''.replace("__TUNNEL_URL__", TUNNEL)

pairs = [
    # progress fields
    ("    private volatile boolean claudeStarting = false;\n",
     "    private volatile boolean claudeStarting = false;\n"
     "    // v3.14: bundle download progress (shell language + %)\n"
     "    private volatile String claudeDlKey = null;\n"
     "    private volatile String claudeDlExtra = \"\";\n"),
    # longer wait: 245MB download on SIM + extraction
    ("        loadWhenReady(true, url, port, healthPath, key, 360);",
     "        loadWhenReady(true, url, port, healthPath, key, 7200);"),
    # download progress wins over the elapsed-seconds overlay text
    ("""                    ui.post(() -> {
                        if (gen == (claude ? claudeLoadGen : opencodeLoadGen))
                            setLoadingText(lv, key, " (" + e + "s)");
                    });""",
     """                    ui.post(() -> {
                        if (gen != (claude ? claudeLoadGen : opencodeLoadGen))
                            return;
                        if (claude && claudeDlKey != null)
                            setLoadingText(lv, claudeDlKey, claudeDlExtra);
                        else
                            setLoadingText(lv, key, " (" + e + "s)");
                    });"""),
    # translations for download progress
    ('        m.put("پرۆمپتی Claude Code"',
     '        m.put("Claude دادەبەزێت… چاوەڕێ بکە، مەیبڕە.", new String[]{"جارٍ تنزيل Claude… انتظر، لا تقطعه.","Downloading Claude… wait, do not interrupt."});\n'
     '        m.put("دابەزاندنی Claude پچڕا — بەخۆکار بەردەوام دەبێت…", new String[]{"انقطع تنزيل Claude — سيستمر تلقائيًا…","Claude download interrupted — resuming automatically…"});\n'
     '        m.put("پشکنینی SHA-256 ـی Claude…", new String[]{"جارٍ فحص SHA-256 لـ Claude…","Checking Claude SHA-256…"});\n'
     '        m.put("Claude دابەزی و پشکنرا ✓ دەردەهێنرێت…", new String[]{"تم تنزيل Claude وفحصه ✓ جارٍ الاستخراج…","Claude downloaded and verified ✓ extracting…"});\n'
     '        m.put("فایلەکە تێکچووبوو — سڕایەوە و دووبارە دادەبەزێت…", new String[]{"الملف كان تالفًا — حُذف وسيُعاد تنزيله…","The file was corrupt — deleted, downloading again…"});\n'
     '        m.put("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…", new String[]{"أول مرة: جارٍ استخراج Claude Code وFCC (بضع دقائق)…","First time: extracting Claude Code and FCC (a few minutes)…"});\n'
     '        m.put("پرۆمپتی Claude Code"'),
    # download code before ensureClaudeInstalled
    ("    private void ensureClaudeInstalled() throws IOException {",
     DOWNLOAD_CODE + "    private void ensureClaudeInstalled() throws IOException {"),
    # extract from downloaded verified file, not from APK assets
    ("""        status("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…");
        log("Extracting Claude Code + FCC bundle " + CLAUDE_BUNDLE_VERSION
                + " (upgrade from " + oldVersion + ")...");""",
     """        File bundleFile = downloadClaudeBundle();
        status("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…");
        log("Extracting Claude Code + FCC bundle " + CLAUDE_BUNDLE_VERSION
                + " (upgrade from " + oldVersion + ")...");"""),
    ('        extractTarGz(getAssets().open("claude-fcc.tar.gz"), rootfsDir);',
     '        try (InputStream bin = new java.io.FileInputStream(bundleFile)) {\n'
     '            extractTarGz(bin, rootfsDir);\n'
     '        }'),
    # after successful extraction+marker: drop bundle file, clear progress
    ("""        log("Claude Code + FCC extraction done (bundle " + oldVersion
                + " -> " + CLAUDE_BUNDLE_VERSION + ").");""",
     """        log("Claude Code + FCC extraction done (bundle " + oldVersion
                + " -> " + CLAUDE_BUNDLE_VERSION + ").");
        try { bundleFile.delete(); } catch (Exception ignored) { }
        claudeDlKey = null;
        claudeDlExtra = "";"""),
]
for old, new in pairs:
    n = src.count(old)
    assert n == 1, "MainActivity anchor count %d for %r" % (n, old[:90])
    src = src.replace(old, new)

# mode-card subtitle: replace the Jarvis cardSubtitle(modeCard, ...) line
lines = src.split("\n")
hits = [i for i, l in enumerate(lines)
        if "cardSubtitle(modeCard" in l and "Jarvis" in l]
assert len(hits) == 1, hits
new_sub = ("یەکەم جار Claude: پاکێجەکە (245 MB) بەخۆکار دادەبەزێت — ئەگەر پچڕا "
           "لەو شوێنەوە بەردەوام دەبێت و بە SHA-256 دەپشکنرێت، پاشان دەردەهێنرێت. "
           "Jarvis بەخۆکار لە کلیله‌کانی خۆت ڕێکدەخرێت (gpt-6.1-sol)؛ تەنها چاوەڕێ "
           "بکە تا FCC ئامادە دەبێت، پاشان لە Claude بپرسە.")
lines[hits[0]] = '        cardSubtitle(modeCard, "%s");' % new_sub
src = "\n".join(lines)
# translation for the new subtitle, next to the other download strings
anchor = '        m.put("پرۆمپتی Claude Code"'
assert src.count(anchor) == 1
src = src.replace(anchor,
    '        m.put("%s", new String[]{"%s","%s"});\n%s' % (
        new_sub,
        "أول مرة Claude: تُنزَّل الحزمة (245 MB) تلقائيًا — إذا انقطعت تستمر من مكانها وتُفحص بـ SHA-256، ثم تُستخرج. يُضبط Jarvis تلقائيًا من مفاتيحك (gpt-6.1-sol)؛ انتظر فقط حتى يجهز FCC، ثم اسأل Claude.",
        "First Claude run: the bundle (245 MB) downloads automatically — if interrupted it resumes where it stopped and is SHA-256 checked, then extracted. Jarvis auto-configures from your keys (gpt-6.1-sol); just wait for FCC, then ask Claude.",
        anchor))

if not os.path.exists(main + ".bak-3.13"):
    shutil.copy2(main, main + ".bak-3.13")
open(main, "w", encoding="utf-8").write(src)
print("patched MainActivity.java, tunnel =", TUNNEL)
print("PATCH-3.14 OK")
