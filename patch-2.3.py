import pathlib, shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p, root/(p+'.bak-2.2'))
m=(root/'app/AndroidManifest.xml').read_text()
m=m.replace('android:versionCode="13"','android:versionCode="14"').replace('android:versionName="2.2"','android:versionName="2.3"')
if '<queries>' not in m:
    m=m.replace('    <uses-feature android:name="android.hardware.touchscreen"',
'''    <queries>
        <package android:name="moe.shizuku.privileged.api" />
    </queries>
    <uses-feature android:name="android.hardware.touchscreen"''')
(root/'app/AndroidManifest.xml').write_text(m)
b=(root/'build.sh').read_text().replace('cyber-yusf-2.2.apk','cyber-yusf-2.3.apk')
(root/'build.sh').write_text(b)
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java'
s=p.read_text()
s=s.replace('private TextView macCurrentView, macStatusView;','private TextView macCurrentView, macStatusView, shizukuStatusView;')
# binder listeners + permission refresh
old='''        Shizuku.addRequestPermissionResultListener((requestCode, grantResult) -> {'''
new='''        Shizuku.addBinderReceivedListenerSticky(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder received");
            refreshAccess();
        });
        Shizuku.addBinderDeadListener(() -> {
            synchronized (shizukuLock) { shizukuShell = null; }
            log("Shizuku binder dead");
            refreshAccess();
        });
        Shizuku.addRequestPermissionResultListener((requestCode, grantResult) -> {'''
assert old in s; s=s.replace(old,new,1)
s=s.replace('''            log("Shizuku permission: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\\u062f\\u0631\\u0627" : "\\u0695\\u06d5\\u062a \\u06a9\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5"));
        });''','''            log("Shizuku permission: "
                    + (grantResult == PackageManager.PERMISSION_GRANTED ? "\\u062f\\u0631\\u0627" : "\\u0695\\u06d5\\u062a \\u06a9\\u0631\\u0627\\u06cc\\u06d5\\u0648\\u06d5"));
            refreshAccess();
        });''',1)
# onResume after onCreate closing: insert before dp method
s=s.replace('''    private int dp(int v) {''','''    @Override
    protected void onResume() {
        super.onResume();
        refreshAccess();
    }

    private int dp(int v) {''',1)
# UI status + buttons
old='''        sectionLabel(permCard, "Shizuku");
        String[][] shizukuButtons = {'''
new='''        sectionLabel(permCard, "Shizuku");
        shizukuStatusView = monoText();
        shizukuStatusView.setTextColor(C_MUTED);
        shizukuStatusView.setTextSize(13);
        shizukuStatusView.setPadding(0, dp(8), 0, 0);
        shizukuStatusView.setTextIsSelectable(true);
        permCard.addView(shizukuStatusView);
        String[][] shizukuButtons = {
                {"\\u0626\\u06d5\\u067e\\u06cc Shizuku \\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5", "shizuku-open"},
                {"\\u0695\\u06ce\\u06a9\\u062e\\u0633\\u062a\\u0646\\u06cc Wireless debugging", "shizuku-wireless"},'''
assert old in s; s=s.replace(old,new,1)
# refreshAccess update status view (accessView may be log; keep both)
s=s.replace('''            accessView.setText("Shizuku: " + shizukuStatus() + "\\n"''','''            if (shizukuStatusView != null) shizukuStatusView.setText(shizukuStatus());
            accessView.setText("Shizuku: " + shizukuStatus() + "\\n"''',1)
# actions
old='''                case "shizuku-check":'''
new='''                case "shizuku-open":
                    openShizukuApp();
                    break;
                case "shizuku-wireless":
                    try {
                        startActivity(new Intent("android.settings.WIRELESS_DEBUGGING_SETTINGS"));
                    } catch (Exception e) {
                        startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS));
                    }
                    accessLog("\\u0644\\u06d5 Shizuku: Start via Wireless debugging \\u0647\\u06d5\\u06b5\\u0628\\u0698\\u06ce\\u0631\\u06d5\\u060c \\u067e\\u0627\\u0634\\u0627\\u0646 \\u0628\\u06af\\u06d5\\u0695\\u06ce\\u0648\\u06d5 \\u0626\\u06ce\\u0631\\u06d5.");
                    break;
                case "shizuku-check":'''
assert old in s; s=s.replace(old,new,1)
s=s.replace('''                        accessLog("Shizuku not running. Install Shizuku app and start it "
                                + "(wireless debugging / adb / root), then retry.");''','''                        accessLog(shizukuStatus());
                        openShizukuApp();''',1)
# status + helpers replace shizukuStatus method
import re
pattern=r'''    public String shizukuStatus\(\) \{.*?    \}\n\n    private IShizukuShell'''
repl='''    private boolean shizukuInstalled() {
        try {
            getPackageManager().getPackageInfo("moe.shizuku.privileged.api", 0);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void openShizukuApp() {
        Intent i = getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
        if (i == null && shizukuInstalled()) {
            i = new Intent(Intent.ACTION_MAIN);
            i.setClassName("moe.shizuku.privileged.api", "moe.shizuku.manager.MainActivity");
        }
        if (i != null) {
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            accessLog("\\u0644\\u06d5 Shizuku Start \\u062f\\u0627\\u0628\\u06af\\u0631\\u06d5 (Wireless debugging)\\u060c \\u067e\\u0627\\u0634\\u0627\\u0646 \\u0628\\u06af\\u06d5\\u0695\\u06ce\\u0648\\u06d5 \\u0626\\u06ce\\u0631\\u06d5 \\u0648 \\u0628\\u0627\\u0631\\u0648\\u062f\\u06c6\\u062e \\u0628\\u067e\\u0634\\u06a9\\u0646\\u06d5.");
        } else {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("market://details?id=moe.shizuku.privileged.api")));
            } catch (Exception e) {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("https://play.google.com/store/apps/details?id=moe.shizuku.privileged.api")));
            }
            accessLog("Shizuku \\u062f\\u0627\\u0645\\u06d5\\u0632\\u0631\\u0627\\u0648 \\u0646\\u06cc\\u06cc\\u06d5. \\u062f\\u0627\\u06cc\\u0628\\u06d5\\u0632\\u06ce\\u0646\\u06d5 \\u0648 Start \\u0628\\u06a9\\u06d5.");
        }
    }

    public String shizukuStatus() {
        try {
            if (!Shizuku.pingBinder()) {
                return shizukuInstalled()
                        ? "\\u062f\\u0627\\u0645\\u06d5\\u0632\\u0631\\u0627\\u0648\\u06d5 \\u0628\\u06d5\\u06b5\\u0627\\u0645 \\u0646\\u0627\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5 \\u2014 \\u0626\\u06d5\\u067e\\u06cc Shizuku \\u0628\\u06a9\\u06d5\\u0631\\u06d5\\u0648\\u06d5 \\u0648 Start (Wireless debugging) \\u062f\\u0627\\u0628\\u06af\\u0631\\u06d5\\u060c \\u067e\\u0627\\u0634\\u0627\\u0646 \\u0628\\u06af\\u06d5\\u0695\\u06ce\\u0648\\u06d5."
                        : "\\u062f\\u0627\\u0645\\u06d5\\u0632\\u0631\\u0627\\u0648 \\u0646\\u06cc\\u06cc\\u06d5 \\u2014 \\u062f\\u0648\\u06af\\u0645\\u06d5\\u06cc \\u06a9\\u0631\\u062f\\u0646\\u06d5\\u0648\\u06d5\\u06cc Shizuku \\u062f\\u0627\\u0628\\u06af\\u0631\\u06d5 \\u0628\\u06c6 \\u062f\\u0627\\u0645\\u06d5\\u0632\\u0631\\u0627\\u0646\\u062f\\u0646.";
            }
            int uid = Shizuku.getUid();
            boolean granted = Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED;
            return "\\u0686\\u0627\\u0644\\u0627\\u06a9\\u06d5\\u060c uid=" + uid + (uid == 0 ? " (root)" : " (shell)")
                    + "\\u060c \\u0645\\u06c6\\u06b5\\u06d5\\u062a " + (granted ? "\\u062f\\u0631\\u0627\\u0648\\u06d5" : "\\u0646\\u06d5\\u062f\\u0631\\u0627\\u0648\\u06d5")
                    + "\\u060c version " + Shizuku.getVersion();
        } catch (Exception e) {
            return "error: " + e;
        }
    }

    private IShizukuShell'''
s2,n=re.subn(pattern,lambda m: repl,s,flags=re.S)
assert n==1,n
s=s2
p.write_text(s)
print('patched 2.3')
