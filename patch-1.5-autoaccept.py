
import re
p="/data/muse-workspace/projects/opencode-linux-app/app/src/com/yusf/opencodelinux/MainActivity.java"
s=open(p).read()
start=s.index("            public void onPageFinished(WebView view, String url) {")
end=s.index("        });", start)
old=s[start:end]
assert "autoAcceptMigration13" in old
new = """            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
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
                    String js;
                    try (java.io.InputStream in = getAssets().open("autoaccept.js")) {
                        js = new String(in.readAllBytes(), StandardCharsets.UTF_8);
                    }
                    view.evaluateJavascript(js, value ->
                            log("Auto-accept forced ON: " + value));
                } catch (Exception e) {
                    log("Auto-accept injection failed: " + e);
                }
            }
"""
s=s[:start]+new+s[end:]
assert "autoAcceptMigration13" not in s
open(p,"w").write(s)
print("MainActivity auto-accept every-load patch ok")
# README append
r="/data/muse-workspace/projects/opencode-linux-app/README.md"
t=open(r).read()
t += """
- Auto-accept permissions FORCED ON (v1.5 fix): v1.3/v1.4 one-time migration
  did not work on the owner phone (toggle stayed OFF, could not enable).
  Root cause from bundled OpenCode bundle: settings store
  rr("settings.v3", {permissions:{autoApprove:false}}) and permission store
  serverGlobal(scope,"permission",["permission.v3"]) {autoAccept:{dir:bool}};
  config "permission":"allow" only seeds autoAccept[dir]=true when undefined.
  Fix: app/assets/autoaccept.js injected on EVERY WebView page load (no
  one-time flag) flips all stored autoAccept/autoAcceptEdits/autoApprove to
  true, patches localStorage.setItem so OFF writes store as ON, sweeps every
  3s, reloads once per session if it flipped a value. opencode.json
  permission:"allow" still ensured on every start. User never needs to toggle.
"""
open(r,"w").write(t)
print("README auto-accept appended")
