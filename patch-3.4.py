import pathlib, shutil, re
root=pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
js=root/"app/assets/autoaccept.js"
man=root/"app/AndroidManifest.xml"
build=root/"build.sh"
for p in [js,man,build]:
    shutil.copy2(p, str(p)+".bak-3.3")
s=js.read_text()
start=s.index("    // ---- Kurdish dictionary")
end=s.index("    function fixSpinner()")
restore='''    // ---- restore original OpenCode English UI ----
    function restoreEnglish() {
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i), v = localStorage.getItem(k);
          if (!k || !v) continue;
          if (/language|locale/i.test(k) && (v === "ckb" || v === "\\"ckb\\"" || v === "ku" || v === "\\"ku\\"")) {
            try { origSet(k, v.indexOf("\\"") === 0 ? "\\"en\\"" : "en"); } catch (e) {}
          }
        }
        document.querySelectorAll("option[value=ckb],option[value=ku]").forEach(function (o) { o.remove(); });
        document.documentElement.setAttribute("lang", "en");
        document.documentElement.setAttribute("dir", "ltr");
      } catch (e) {}
    }

'''
s=s[:start]+restore+s[end:]
s=s.replace("force Auto-accept ON + Sorani Kurdish UI translation", "force Auto-accept ON; original English OpenCode UI")
s=s.replace("and translates exact short UI strings.", "No UI translation is injected.")
s=s.replace("__cyberV33", "__cyberV34")
s=s.replace("translate(document.body); forceKurdish();", "restoreEnglish();")
s=s.replace("cyber-v33-on", "cyber-v34-on")
assert "var KU" not in s and "function translate" not in s and "forceKurdish" not in s
assert "restoreEnglish" in s and "fixSpinner" in s and "maskTokens" in s
js.write_text(s)
m=man.read_text().replace('android:versionCode="24"','android:versionCode="25"').replace('android:versionName="3.3"','android:versionName="3.4"')
assert 'versionCode="25"' in m and 'versionName="3.4"' in m
man.write_text(m)
b=build.read_text().replace("cyber-yousf-3.3.apk","cyber-yousf-3.4.apk")
assert "cyber-yousf-3.4.apk" in b
build.write_text(b)
print("patched", len(s))
