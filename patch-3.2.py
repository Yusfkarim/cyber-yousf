import pathlib, shutil
base=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path,pairs):
 p=base/path; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.1')
 for a,b in pairs:
  assert a in s,a; s=s.replace(a,b,1)
 p.write_text(s)
rep('app/AndroidManifest.xml',[('android:versionCode="22"','android:versionCode="23"'),('android:versionName="3.1"','android:versionName="3.2"')])
rep('build.sh',[('cyber-yousf-3.1.apk','cyber-yousf-3.2.apk'),('out/cyber-yousf-3.1.apk','out/cyber-yousf-3.2.apk')])
p=base/'app/assets/autoaccept.js'; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.1')
s=s.replace('window.__cyberV31','window.__cyberV32').replace('cyber-v31-on','cyber-v32-on')
entries=r'''
      ,"Shell used by the terminal":"شێڵی بەکارهاتوو لە تێرمیناڵدا"
      ,"The shell used by the terminal":"شێڵی بەکارهاتوو لە تێرمیناڵدا"
      ,"Shell used by terminal":"شێڵی بەکارهاتوو لە تێرمیناڵدا"
      ,"Default shell":"شێڵی بنەڕەتی"
      ,"Terminal shell settings":"ڕێکخستنەکانی شێڵی تێرمیناڵ"
      ,"Kurdish":"کوردی"
      ,"Sorani Kurdish":"کوردی سۆرانی"
      ,"Kurdish (Sorani)":"کوردی (سۆرانی)"
'''
anchor='      ,"Shell command":'
idx=s.index(anchor); line_end=s.index('\n',idx); s=s[:line_end]+entries+s[line_end:]
# Kurdish default: storage + select injection, called in run()
fn=r'''
    function forceKurdish() {
      try {
        for (var i = 0; i < localStorage.length; i++) {
          var k = localStorage.key(i), v = localStorage.getItem(k);
          if (!k || !v) continue;
          if (/language|locale/i.test(k) && (v === "en" || v === "en-US" || v === "\"en\"")) {
            try { localStorage.setItem(k, v.indexOf("\"") === 0 ? "\"ckb\"" : "ckb"); } catch (e) {}
          }
        }
        document.querySelectorAll("select").forEach(function (sel) {
          var hasEn = false, hasKu = false;
          sel.querySelectorAll("option").forEach(function (o) {
            if (/english/i.test(o.textContent || "") || o.value === "en") hasEn = true;
            if (o.value === "ckb") hasKu = true;
          });
          if (hasEn && !hasKu) {
            var o = document.createElement("option");
            o.value = "ckb"; o.textContent = "کوردی (سۆرانی)"; o.selected = true;
            sel.insertBefore(o, sel.firstChild); sel.value = "ckb";
          }
        });
        // Custom dropdown: selected language label English -> Kurdish (our UI is Kurdish by default)
        document.querySelectorAll("button,[role=combobox],[role=listbox]").forEach(function (el) {
          if ((el.textContent || "").trim() === "English") el.textContent = "کوردی (سۆرانی)";
        });
        document.documentElement.setAttribute("lang", "ckb");
        document.documentElement.setAttribute("dir", "rtl");
      } catch (e) {}
    }
'''
anchor='    function maskTokens(root) {'
assert anchor in s; s=s.replace(anchor,fn+anchor,1)
s=s.replace('translate(document.body); maskTokens(document.body);','translate(document.body); forceKurdish(); maskTokens(document.body);')
p.write_text(s)
print('patch 3.2 ok')
