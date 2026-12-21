import pathlib,shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p,root/(p+'.bak-2.5'))
(root/'app/AndroidManifest.xml').write_text((root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="16"','android:versionCode="17"').replace('android:versionName="2.5"','android:versionName="2.6"'))
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.5.apk','cyber-yusf-2.6.apk'))
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java';s=p.read_text()
line='        bar.addView(barButton("\\u062a\\u06ce\\u0631\\u0645\\u06cc\\u0646\\u0627\\u06b5", v -> { show(termPanel); ensureTerminal(); }));\n'
assert line in s; s=s.replace(line,'')
s=s.replace('        frame.addView(termPanel);','        // Terminal tab/UI removed in v2.6 (panel not added)')
s=s.replace('''        highlightTab(v == webView ? 0 : v == termPanel ? 1
                : v == logScroll ? 2 : v == accessScroll ? 3 : -1);''','''        highlightTab(v == webView ? 0 : v == logScroll ? 1
                : v == accessScroll ? 2 : -1);''')
p.write_text(s);print('patched 2.6 no terminal')
