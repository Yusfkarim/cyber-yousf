import pathlib,shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p,root/(p+'.bak-2.6'))
(root/'app/AndroidManifest.xml').write_text((root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="17"','android:versionCode="18"').replace('android:versionName="2.6"','android:versionName="2.7"'))
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.6.apk','cyber-yusf-2.7.apk'))
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java';s=p.read_text()
s=s.replace('private ScrollView logScroll;','private ScrollView logScroll;\n    private LinearLayout logPanel;')
old='''        logView = monoText();
        logScroll = new ScrollView(this);
        logScroll.addView(logView);
        frame.addView(logScroll);'''
new='''        logView = monoText();
        logView.setTextIsSelectable(true);
        logScroll = new ScrollView(this);
        logScroll.addView(logView);
        logPanel = new LinearLayout(this);
        logPanel.setOrientation(LinearLayout.VERTICAL);
        Button copyLog = makeButton("\\u0644\\u06c6\\u06af\\u06d5\\u06a9\\u0627\\u0646 \\u0644\\u06d5\\u0628\\u06d5\\u0631 \\u0628\\u06af\\u0631\\u06d5\\u0648\\u06d5", true, v -> {
            android.content.ClipboardManager cm = (android.content.ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            if (cm != null) {
                cm.setPrimaryClip(android.content.ClipData.newPlainText(
                        "Cyber Yusf log", logView.getText()));
                statusView.setText("\\u0644\\u06c6\\u06af\\u06d5\\u06a9\\u0627\\u0646 \\u0644\\u06d5\\u0628\\u06d5\\u0631 \\u06af\\u06cc\\u0631\\u0627\\u0646\\u06d5\\u0648\\u06d5 \\u2713");
            }
        });
        LinearLayout.LayoutParams copyLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        copyLp.setMargins(dp(12), dp(8), dp(12), dp(8));
        copyLog.setLayoutParams(copyLp);
        logPanel.addView(copyLog);
        logScroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        logPanel.addView(logScroll);
        frame.addView(logPanel);'''
assert old in s; s=s.replace(old,new)
s=s.replace('bar.addView(barButton("\\u0644\\u06c6\\u06af", v -> show(logScroll)));','bar.addView(barButton("\\u0644\\u06c6\\u06af", v -> show(logPanel)));')
s=s.replace('show(logScroll);','show(logPanel);')
s=s.replace('logScroll.setVisibility(v == logScroll ? View.VISIBLE : View.GONE);','logPanel.setVisibility(v == logPanel ? View.VISIBLE : View.GONE);')
s=s.replace('v == logScroll ? 1','v == logPanel ? 1')
s=s.replace('ui.post(() -> show(logScroll));','ui.post(() -> show(logPanel));')
p.write_text(s);print('patched 2.7 copy log')
