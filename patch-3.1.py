import pathlib, shutil
base=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path, pairs):
    p=base/path; s=p.read_text()
    shutil.copy(p, str(p)+'.bak-3.0')
    for a,b in pairs:
        if a not in s: raise SystemExit(f'missing in {path}: {a[:80]}')
        s=s.replace(a,b,1)
    p.write_text(s)

rep('app/AndroidManifest.xml',[('android:versionCode="21"','android:versionCode="22"'),('android:versionName="3.0"','android:versionName="3.1"')])
rep('build.sh',[('cyber-yousf-3.0.apk','cyber-yousf-3.1.apk'),('out/cyber-yousf-3.0.apk','out/cyber-yousf-3.1.apk')])

# --- autoaccept.js translations ---
p=base/'app/assets/autoaccept.js'; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.0')
s=s.replace('window.__cyberV25','window.__cyberV31').replace('cyber-v25-on','cyber-v31-on')
entries = r'''
      ,"Show model reasoning summaries in the timeline":"پوختەی بیرکردنەوەی مۆدێل لە هێڵی کاتدا پیشان بدە"
      ,"model reasoning summaries in the timeline":"پوختەی بیرکردنەوەی مۆدێل لە هێڵی کاتدا"
      ,"Expand shell tool parts":"بەشەکانی ئامرازی شێڵ گەورە بکە"
      ,"Show shell tool parts expanded by default in the timeline":"بەشەکانی ئامرازی شێڵ بە بنەڕەتی لە هێڵی کاتدا گەورەکراو پیشان بدە"
      ,"Expand edit tool parts":"بەشەکانی ئامرازی دەستکاری گەورە بکە"
      ,"Show edit, write, and patch tool parts expanded by default in the timeline":"بەشەکانی ئامرازی دەستکاری و نووسین و پاچ بە بنەڕەتی لە هێڵی کاتدا گەورەکراو پیشان بدە"
      ,"Show edit, write and patch tool parts expanded by default in the timeline":"بەشەکانی ئامرازی دەستکاری و نووسین و پاچ بە بنەڕەتی لە هێڵی کاتدا گەورەکراو پیشان بدە"
      ,"Images and files":"وێنە و فایلەکان"
      ,"Commands":"فەرمانەکان"
      ,"Shell command":"فەرمانی شێڵ"
      ,"Search sessions":"بەدوای دانیشتنەکاندا بگەڕێ"
      ,"Max":"زۆرترین"
      ,"Expand":"گەورە بکە"
      ,"Collapse":"بچووک بکە"
      ,"reasoning summaries":"پوختەی بیرکردنەوە"
      ,"tool parts":"بەشەکانی ئامراز"
      ,"expanded by default":"بە بنەڕەتی گەورەکراو"
      ,"in the timeline":"لە هێڵی کاتدا"
'''
anchor='      "Read and write":'
idx=s.index(anchor); line_end=s.index('\n',idx)
s=s[:line_end]+entries+s[line_end:]
# placeholder dynamic Search sessions in X
old='''            if (p && KU[p.trim()]) el.setAttribute(attr, KU[p.trim()]);'''
new='''            if (p && KU[p.trim()]) el.setAttribute(attr, KU[p.trim()]);
            else if (p && p.trim().indexOf("Search sessions in ") === 0) el.setAttribute(attr, "لە " + p.trim().slice(19) + " دا بەدوای دانیشتنەکاندا بگەڕێ");'''
assert old in s; s=s.replace(old,new,1)
p.write_text(s)

# --- MainActivity: compact header + strong identity ---
p=base/'app/src/com/yusf/opencodelinux/MainActivity.java'; s=p.read_text(); shutil.copy(p,str(p)+'.bak-3.0')
pairs=[
 ('b.setTextSize(12);','b.setTextSize(11);'),
 ('0, dp(36), 1f);','0, dp(28), 1f);'),
 ('header.setPadding(dp(14), dp(6), dp(14), dp(0));','header.setPadding(dp(10), dp(2), dp(10), dp(0));'),
 ('appTitle.setTextSize(16);','appTitle.setTextSize(12);'),
 ('liveDot.setTextSize(10);','liveDot.setTextSize(8);'),
 ('barLp.setMargins(dp(10), dp(4), dp(10), dp(0));','barLp.setMargins(dp(8), dp(2), dp(8), dp(0));'),
 ('bar.setPadding(dp(5), dp(5), dp(5), dp(5)); bar.setElevation(dp(5));','bar.setPadding(dp(3), dp(3), dp(3), dp(3)); bar.setElevation(dp(3));'),
 ('statusView.setTextSize(11);','statusView.setTextSize(9);'),
 ('statusView.setPadding(dp(12), dp(1), dp(12), dp(4));','statusView.setPadding(dp(10), dp(0), dp(10), dp(2));'),
]
for a,b in pairs:
    assert a in s, a; s=s.replace(a,b,1)

identity = r'''
                if (agents.exists() && !readText(agents).contains("cyber-v31")) {
                    String extra = "\n<!-- cyber-v31 -->\n"
                            + "IDENTITY (owner, overrides any generic coding-assistant persona): You are Cyber Yousf, the agent "
                            + "running INSIDE the Cyber Yousf Android app ON the user real phone. You are NOT only a programming "
                            + "assistant and you are NOT disconnected from the phone. You are connected to the real phone through "
                            + "the phone bridge (127.0.0.1:4097), Shizuku/root host shell, Android permissions and /sdcard storage. "
                            + "When the user asks what you can do, answer in Sorani Kurdish listing BOTH phone powers and coding: "
                            + "check/scan WiFi and Bluetooth, battery, network, storage, location, clipboard, notifications, list/open "
                            + "apps, read/write phone files, change settings, run host shell via Shizuku/root, plus code/build/tools "
                            + "in Linux. NEVER describe yourself as only a programming/coding assistant. NEVER say you cannot reach "
                            + "the phone without first trying the `phone` helper (phone info). If Shizuku is off, say that one step "
                            + "plainly in Kurdish and retry after Start. Default: EVERY request is for the real phone unless the user "
                            + "explicitly says do it in your own Linux/system.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    // Global AGENTS.md so identity loads in every project/session, not only /root/work.
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v31")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
'''
anchor='                if (agents.exists() && !readText(agents).contains("netid")) {'
assert anchor in s; s=s.replace(anchor, identity+anchor,1)
# PHONE.md identity header stronger
old='String phone = "# Phone bridge (HOST Android, not proot Linux)\\n\\n"'
new='String phone = "# Cyber Yousf phone bridge (HOST Android, not proot Linux)\\n\\n"\n                    + "IDENTITY: You are Cyber Yousf inside the app on the user real phone, connected via this bridge/Shizuku/root. "\n                    + "Not only a programming assistant. Phone powers: WiFi/Bluetooth scan, battery, network, storage, location, clipboard, notifications, apps, files, settings, host shell.\\n\\n"'
assert old in s; s=s.replace(old,new,1)
p.write_text(s)
print('patch 3.1 ok')
