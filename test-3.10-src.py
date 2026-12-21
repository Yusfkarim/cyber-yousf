import io, sys
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
s = io.open(PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java",
            encoding="utf-8").read()
mf = io.open(PROJ + "/app/AndroidManifest.xml", encoding="utf-8").read()
bs = io.open(PROJ + "/build.sh", encoding="utf-8").read()
fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

chk("version 3.10 code 31", 'versionName="3.10"' in mf and 'versionCode="31"' in mf)
chk("build apk name 3.10", bs.count("cyber-yousf-3.10.apk") == 2)
chk("only one loadUrl (inside loader)", s.count("loadUrl") == 1 and "wv.loadUrl(url)" in s)
chk("poll health before load", "loadWhenReady" in s and "getResponseCode" in s
    and "web-wait-" in s)
chk("backoff sleep", "sleepMs < 2500" in s)
chk("cap claude 360 opencode 300", "loadWhenReady(true, url, port, healthPath, key, 360)" in s
    and 'PORT, "/",' in s and ", 300)" in s)
chk("loading overlays", "claudeLoadingView = makeLoadingView" in s
    and "opencodeLoadingView = makeLoadingView" in s)
chk("onReceivedError both", s.count("public void onReceivedError") == 2
    and "isForMainFrame" in s and "ERROR_CONNECT" in s)
chk("retry cap 5", "retries > 5" in s)
chk("claude term waited", s.count("CLAUDE_TERM_PORT, \"/\"") >= 3)
chk("fcc admin waited health models", 'FCC_PORT, "/v1/models"' in s)
chk("opencode waited", "loadOpenCodeWhenReady()" in s)
chk("hardlink copy fallback", "hardlink copy failed" in s
    and s.count("Os.symlink(link, out.getAbsolutePath())") == 1)
chk("marker 3.10-1", 'startsWith("3.10-1")' in s and 'startsWith("3.9-1")' not in s)
chk("mode guard opencode", "OpenCode not started: agent mode is" in s)
chk("mode guard jarvis", "Jarvis adapter not started: agent mode is" in s)
chk("mode guard claude", "Claude not started: agent mode is" in s)
chk("ttyd before fcc wait", s.index("exec cyber-claude-term")
    < s.index('"/v1/models", 240'))
chk("stop cancels loads", "claudeLoadGen++" in s and "opencodeLoadGen++" in s)
chk("tr keys ar/en", "FCC Admin is starting" in s and "OpenCode is starting" in s
    and "Connection failed" in s)
chk("brace delta like v3.9", s.count("{") - s.count("}") == 3)
print("RESULT", "ALL PASS" if not fails else "FAILURES %s" % fails)
sys.exit(1 if fails else 0)
