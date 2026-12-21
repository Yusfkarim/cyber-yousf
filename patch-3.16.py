import shutil
P="/data/muse-workspace/projects/opencode-linux-app"
F=P+"/app/src/com/yusf/opencodelinux/MainActivity.java"
s=open(F,encoding="utf-8").read(); orig=s
def rep(old,new):
    global s
    assert old in s, "NOT FOUND: "+old[:100]
    s=s.replace(old,new,1)
if "httpOkQuick" not in s:
    rep("    private void startOpenCode() {",
"""    private boolean httpOkQuick(String url) {
        try {
            HttpURLConnection c = (HttpURLConnection)
                    new URL(url).openConnection();
            c.setConnectTimeout(700);
            c.setReadTimeout(700);
            int code = c.getResponseCode();
            c.disconnect();
            return code >= 200 && code < 500;
        } catch (Exception e) { return false; }
    }

    private void startOpenCode() {""")
    rep('            log("Starting: proot -0 opencode serve --port " + PORT + " --hostname 127.0.0.1");',
"""            // v3.16: the Claude chat bridge may already have started
            // OpenCode headless (Claude-only mode, free models). Reuse it
            // instead of spawning a second server on the same port.
            if (httpOkQuick("http://127.0.0.1:" + PORT + "/global/health")) {
                log("OpenCode already running on 127.0.0.1:" + PORT
                        + " (bridge headless); reusing it.");
                loadOpenCodeWhenReady();
                return;
            }
            log("Starting: proot -0 opencode serve --port " + PORT + " --hostname 127.0.0.1");""")
assert s!=orig or "httpOkQuick" in s
if s!=orig:
    shutil.copy(F,F+".bak-3.15")
    open(F,"w",encoding="utf-8").write(s)
print("MainActivity patched")
M=P+"/app/AndroidManifest.xml"; m=open(M).read()
if 'android:versionName="3.15"' in m:
    assert 'android:versionCode="36"' in m
    shutil.copy(M,M+".bak-3.15")
    m=m.replace('android:versionCode="36"','android:versionCode="37"')
    m=m.replace('android:versionName="3.15"','android:versionName="3.16"')
    open(M,"w").write(m)
B=P+"/build.sh"; b=open(B).read()
if "cyber-yousf-3.15.apk" in b:
    assert b.count("cyber-yousf-3.15.apk")==2
    shutil.copy(B,B+".bak-3.15")
    b=b.replace("cyber-yousf-3.15.apk","cyber-yousf-3.16.apk")
    b=b.replace("# v3.15: Claude/FCC bundle","# v3.16: Claude/FCC bundle")
    open(B,"w").write(b)
print("manifest+build.sh bumped to 3.16/37")
