import pathlib,shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p,root/(p+'.bak-2.8'))
(root/'app/AndroidManifest.xml').write_text((root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="19"','android:versionCode="20"').replace('android:versionName="2.8"','android:versionName="2.9"'))
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.8.apk','cyber-yusf-2.9.apk'))
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java';s=p.read_text()
s=s.replace('String phone = "# Phone bridge (HOST Android, not proot Linux)\\n\\n"',
'String phone = "# Phone bridge (HOST Android, not proot Linux)\\n\\n"\n                    + "RULE: Do ALL phone work directly on the REAL phone via this bridge/Shizuku, not only inside the Linux sandbox. "\n                    + "WiFi/Bluetooth/apps/settings/files/screen/host shell = bridge first (phone helper). Sandbox Linux is only for coding/tools/files in /root/work.\\n\\n"')
anchor='''                if (agents.exists() && !readText(agents).contains("netid")) {'''
extra='''                if (agents.exists() && !readText(agents).contains("cyber-v29")) {
                    String extra = "\\n<!-- cyber-v29 -->\\n"
                            + "RULE (owner): Do ALL work directly on the REAL phone via the phone bridge/Shizuku, "
                            + "not only inside the Linux sandbox. For anything about the phone itself "
                            + "(WiFi, Bluetooth, apps, settings, files on the phone, screen, notifications, "
                            + "clipboard, location, battery, host shell) ALWAYS use the `phone` helper / bridge "
                            + "FIRST and act on the real device; never answer from sandbox Linux tools alone "
                            + "and never say you cannot reach the phone. Sandbox Linux (/root/work, proot) is "
                            + "only for coding, tools and workspace files. If Shizuku is not running, say so "
                            + "plainly and tell the user to open Shizuku and Start it, then retry.\\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
'''
assert anchor in s; s=s.replace(anchor,extra+anchor,1)
p.write_text(s);print('patched 2.9 real phone rule')
