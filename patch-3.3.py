import pathlib, shutil
base=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path,pairs):
 p=base/path; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.2')
 for a,b in pairs:
  assert a in s,a; s=s.replace(a,b,1)
 p.write_text(s)
rep('app/AndroidManifest.xml',[('android:versionCode="23"','android:versionCode="24"'),('android:versionName="3.2"','android:versionName="3.3"')])
rep('build.sh',[('cyber-yousf-3.2.apk','cyber-yousf-3.3.apk'),('out/cyber-yousf-3.2.apk','out/cyber-yousf-3.3.apk')])
p=base/'app/assets/autoaccept.js'; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.2')
s=s.replace('window.__cyberV32','window.__cyberV33').replace('cyber-v32-on','cyber-v33-on')
fn=r'''
    function fixSpinner() {
      try {
        if (document.getElementById("cyber-spinner-css")) return;
        var st = document.createElement("style");
        st.id = "cyber-spinner-css";
        st.textContent = "@keyframes cyber-spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}"
          + ".animate-spin,[class*=spinner],[class*=Spinner],[data-slot*=spinner],[data-component*=spinner]{animation:cyber-spin 0.9s linear infinite!important;animation-play-state:running!important;transform-origin:center}"
          + "[class*=loading] svg,[data-status=working] svg,[data-state=working] svg{animation:cyber-spin 0.9s linear infinite!important;animation-play-state:running!important;transform-origin:center}";
        (document.head || document.documentElement).appendChild(st);
      } catch (e) {}
    }
'''
anchor='    function maskTokens(root) {'
assert anchor in s; s=s.replace(anchor,fn+anchor,1)
s=s.replace('translate(document.body); forceKurdish();','fixSpinner(); translate(document.body); forceKurdish();')
p.write_text(s)
print('patch 3.3 ok')
