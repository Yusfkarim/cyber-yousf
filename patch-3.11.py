import io, os, shutil, sys
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
MAIN = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
def read(p): return io.open(p, encoding="utf-8").read()
def write(p, s): io.open(p, "w", encoding="utf-8", newline="\n").write(s)
def rep(s, old, new, name):
    assert old in s, "ANCHOR MISSING: " + name
    assert s.count(old) == 1, "ANCHOR NOT UNIQUE %s x%d" % (name, s.count(old))
    print("patched", name)
    return s.replace(old, new, 1)

for p, bak in [(MAIN, MAIN + ".bak-3.10"),
               (PROJ + "/app/AndroidManifest.xml", PROJ + "/app/AndroidManifest.xml.bak-3.10"),
               (PROJ + "/build.sh", PROJ + "/build.sh.bak-3.10")]:
    if not os.path.exists(bak):
        shutil.copy2(p, bak); print("backup", bak)

# ---- manifest + build.sh ----
m = read(PROJ + "/app/AndroidManifest.xml")
m = m.replace('android:versionCode="31"', 'android:versionCode="32"')
m = m.replace('android:versionName="3.10"', 'android:versionName="3.11"')
write(PROJ + "/app/AndroidManifest.xml", m)
b = read(PROJ + "/build.sh")
assert b.count("cyber-yousf-3.1") >= 2
b = b.replace("cyber-yousf-3.10.apk", "cyber-yousf-3.11.apk")
write(PROJ + "/build.sh", b); print("patched build.sh apk name x2")

s = read(MAIN)

# ---- 1) fields ----
s = rep(s, """    private Process fccProcess;
    private Process claudeTermProcess;
    private volatile boolean claudeStarting = false;""",
"""    private Process fccProcess;
    private Process claudeTermProcess;
    private volatile boolean claudeStarting = false;
    // v3.11: FCC supervisor (auto-restart with backoff) + ready flag.
    private volatile int fccGen = 0;
    private volatile boolean fccSupervisorRunning = false;
    private volatile boolean fccReady = false;""", "fields")

# ---- 2) panel initial status: auto-config text ----
s = rep(s, 'claudeStatusView.setTag("Claude Code لە ڕێگەی FCC کاردەکات. یەکەم جار: FCC Admin بکەرەوە و provider و کلیلی API دابنێ.");',
        'claudeStatusView.setTag("Claude Code لە ڕێگەی FCC کاردەکات. Jarvis بەخۆکار ڕێکدەخرێت لە کلیله‌کانی خۆت؛ پێویست بە FCC Admin نییە.");',
        "panel status text")

# ---- 3) mode card first-run subtitle ----
import re as _re
s2 = _re.sub(r"cardSubtitle\(modeCard, \"[^\"]*FCC Admin provider[^\"]*\"\);",
        "cardSubtitle(modeCard, \"یەکەم جار Claude: دەرهێنانی فایلەکان چەند خولەکێک دەخایەنێت. Jarvis بەخۆکار لە کلیله‌کانی خۆت ڕێکدەخرێت (gpt-6.1-sol)؛ تەنها چاوەڕێ بکە تا FCC ئامادە دەبێت، پاشان لە Claude بپرسە.\");", s, count=1)
assert s2 != s, "mode card subtitle regex"
s = s2; print("patched mode card subtitle")

# ---- 4) setAgentMode: always delegate to guarded startClaudeStack ----
s = rep(s, """            if (modeIncludesClaude()) {
                if (fccProcess == null && claudeTermProcess == null)
                    startClaudeStack();
            } else {""",
"""            if (modeIncludesClaude()) {
                startClaudeStack();
            } else {""", "setAgentMode claude start")

# ---- 5) stopClaudeStack: stop supervisor ----
s = rep(s, """    private void stopClaudeStack() {
        claudeLoadGen++;""",
"""    private void stopClaudeStack() {
        fccGen++;
        fccReady = false;
        fccSupervisorRunning = false;
        claudeLoadGen++;""", "stopClaudeStack supervisor")

# ---- 6) bundle marker ----
s = rep(s, '&& readText(marker).startsWith("3.10-1")) {',
        '&& readText(marker).startsWith("3.11-1")) {', "bundle marker check")

# ---- 7) onDestroy ----
s = rep(s, """        destroyed = true;
        if (opencodeProcess != null) opencodeProcess.destroy();""",
"""        destroyed = true;
        fccGen++;
        if (opencodeProcess != null) opencodeProcess.destroy();""", "onDestroy fccGen")

write(MAIN, s)
print("PART1 OK")
