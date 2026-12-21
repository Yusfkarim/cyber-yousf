import pathlib,shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p,root/(p+'.bak-2.7'))
(root/'app/AndroidManifest.xml').write_text((root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="18"','android:versionCode="19"').replace('android:versionName="2.7"','android:versionName="2.8"'))
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.7.apk','cyber-yusf-2.8.apk'))
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java';s=p.read_text()
# performance: lighter shadows, static gradients only, no blur/animation
s=s.replace('card.setElevation(dp(10));','card.setElevation(dp(6));')
s=s.replace('b.setElevation(dp(7));','b.setElevation(dp(4));')
s=s.replace('b.setElevation(dp(6));','b.setElevation(dp(3));')
s=s.replace('bar.setElevation(dp(8));','bar.setElevation(dp(5));')
p.write_text(s);print('patched 2.8 pro 3d light')
