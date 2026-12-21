#!/usr/bin/env python3
import pathlib, re, shutil
root = pathlib.Path("/home/hatch/workspace/cyber-yousf-326/repo-src-326")
def edit(rel, pairs, required=True):
    p = root / rel
    s = p.read_text(encoding="utf-8")
    orig = s
    for old, new in pairs:
        n = s.count(old)
        if required and n == 0:
            raise SystemExit(f"MISS in {rel}: {old[:120]!r}")
        s = s.replace(old, new)
        print(rel, "replaced", n, old[:60].replace("\n"," "))
    if s != orig:
        shutil.copy(p, str(p) + ".bak-3.25")
        p.write_text(s, encoding="utf-8")

M = "app/src/com/yusf/opencodelinux/MainActivity.java"
B = "app/src/com/yusf/opencodelinux/PhoneBridge.java"

# ---- 1) Prompt crash root-cause fix ----
edit(M, [
    ("""    private void enableFieldScroll(final EditText et) {
        et.setVerticalScrollBarEnabled(true);
        et.setScrollbarFadingEnabled(false);""",
     """    private void enableFieldScroll(final EditText et) {
        // 3.26 ROOT-CAUSE FIX: setVerticalScrollBarEnabled(true) on a
        // programmatically created EditText (no scrollbar drawable in
        // this theme) left View.mScrollBar null, so the first draw of
        // the Prompt tab crashed in View.onDrawScrollBars with
        // "ScrollBarDrawable.mutate() on a null object reference"
        // (reproduced on emulator, 3.25 logcat). Never enable it.
        et.setVerticalScrollBarEnabled(false);
        et.setHorizontalScrollBarEnabled(false);"""),
])

# cap prompt field height so a huge saved prompt cannot make a huge draw
s = (root/M).read_text(encoding="utf-8")
assert s.count("setMinLines(12);") == 2, s.count("setMinLines(12);")
s = s.replace("setMinLines(12);", "setMinLines(8);\n        promptInput.setMaxHeight(dp(340));", 1)
s = s.replace("setMinLines(12);", "setMinLines(8);\n        claudePromptInput.setMaxHeight(dp(340));", 1)
# fix indentation var names are correct by construction above
(root/M).write_text(s, encoding="utf-8")
print("prompt field height capped")

# ---- 2) crash capture ----
edit(M, [
    ("""    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);""",
     """    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        installCrashCapture();"""),
    ("""    private int dp(int v) {""",
     """    // 3.26: lightweight crash capture. Any uncaught exception is
    // written to files/crash.log and shown at the top of the Log tab
    // on next launch, so the exact stack trace can be copied/sent.
    private void installCrashCapture() {
        final Thread.UncaughtExceptionHandler prev =
                Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            try {
                java.io.StringWriter sw = new java.io.StringWriter();
                e.printStackTrace(new java.io.PrintWriter(sw));
                java.io.File f = new java.io.File(getFilesDir(), "crash.log");
                java.io.FileWriter w = new java.io.FileWriter(f, false);
                w.write(new java.util.Date().toString() + "\\n" + sw.toString());
                w.close();
            } catch (Throwable ignored) { }
            if (prev != null) prev.uncaughtException(t, e);
        });
    }

    private String readCrashLog() {
        try {
            java.io.File f = new java.io.File(getFilesDir(), "crash.log");
            if (!f.exists() || f.length() == 0) return null;
            byte[] buf = new byte[(int) Math.min(f.length(), 30000)];
            java.io.FileInputStream in = new java.io.FileInputStream(f);
            int n = in.read(buf); in.close();
            return n > 0 ? new String(buf, 0, n, "UTF-8") : null;
        } catch (Exception e) { return null; }
    }

    private int dp(int v) {"""),
])

# show crash log in Log tab: after logView creation block
edit(M, [
    ("""        logView = monoText();
        logView.setTextIsSelectable(true);""",
     """        logView = monoText();
        logView.setTextIsSelectable(true);
        String crashLog = readCrashLog();
        if (crashLog != null)
            logView.setText("=== LAST CRASH (copy/send this) ===\\n"
                    + crashLog + "\\n=== end crash ===\\n");"""),
], required=False)

# ---- 3) remove owner UI from Access ----
s = (root/M).read_text(encoding="utf-8")
start = s.index("        // ---- Device owner / authority card")
end = s.index("        // ---- Status card ----")
new_card = '''        // ---- Shizuku authority card (v3.26: owner feature removed) ----
        LinearLayout authorityCard = accessCard(accessCol, "ic_shield",
                "\\u062f\\u06d5\\u0633\\u06d5\\u06b5\\u0627\\u062a\\u06cc Shizuku");
        cardSubtitle(authorityCard,
                "\\u0628\\u06d5 Shizuku \\u0647\\u06d5\\u0645\\u0648\\u0648 \\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u0648 appops \\u0648 \\u062f\\u06d5\\u0633\\u062a\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0646 \\u062f\\u06d5\\u062f\\u0631\\u06ce\\u062a \\u0628\\u06d5 \\u0626\\u06d5\\u067e\\u06d5\\u06a9\\u06d5. "
                + "\\u0626\\u06d5\\u0646\\u062c\\u0627\\u0645\\u06d5 \\u0695\\u0627\\u0633\\u062a\\u06d5\\u06a9\\u06d5 \\u067e\\u06cc\\u0634\\u0627\\u0646 \\u062f\\u06d5\\u062f\\u0631\\u06ce\\u062a.");
        authorityStatusView = monoText();
        authorityStatusView.setTextColor(C_MUTED);
        authorityStatusView.setTextSize(13);
        authorityStatusView.setPadding(0, dp(8), 0, 0);
        authorityStatusView.setTextIsSelectable(true);
        authorityStatusView.setText("Shizuku: \\u067e\\u0634\\u06a9\\u0646\\u06cc\\u0646 \\u0628\\u06a9\\u06d5 \\u0628\\u06c6 \\u0628\\u06cc\\u0646\\u06cc\\u0646\\u06cc \\u062f\\u06c6\\u062e\\u06d5\\u06a9\\u06d5.");
        authorityCard.addView(authorityStatusView);
        Button authorityGrantBtn = styledButton(authorityCard,
                "\\u0647\\u06d5\\u0645\\u0648\\u0648 \\u062f\\u06d5\\u0633\\u06d5\\u06b5\\u0627\\u062a \\u0628\\u062f\\u06d5 \\u0628\\u06d5 Shizuku", true,
                v -> accessAction("authority-grant"));
        btnIcon(authorityGrantBtn, "ic_shield", 19, C_ON_GREEN);
        Button authorityCheckBtn = styledButton(authorityCard,
                "\\u062f\\u06c6\\u062e\\u06cc Shizuku \\u0648 root \\u0628\\u067e\\u0634\\u06a9\\u0646\\u06d5", false,
                v -> accessAction("authority-check"));
        btnIcon(authorityCheckBtn, "ic_pulse", 18, C_ACCENT);

'''
s = s[:start] + new_card + s[end:]
s = s.replace("private TextView ownerStatusView;", "private TextView authorityStatusView;")
s = s.replace("ownerStatusView", "authorityStatusView")
(root/M).write_text(s, encoding="utf-8")
print("owner card removed")

# accessAction owner cases -> authority, drop revoke case
s = (root/M).read_text(encoding="utf-8")
s = s.replace('case "owner-check":', 'case "authority-check":')
s = s.replace('case "owner-grant":', 'case "authority-grant":')
s = s.replace("bridge.deviceOwnerStatus()", "bridge.authorityStatus()")
s = s.replace('''                    accessLog("Granting authority via Shizuku (permissions/appops/"
                            + "accessibility/listener/device-admin/device-owner attempt)...");''',
              '''                    accessLog("Granting authority via Shizuku (permissions/appops/"
                            + "accessibility/listener/device-admin)...");''')
# remove owner-revoke case block
i = s.index('                case "owner-revoke":')
j = s.index('                case "rootcheck":')
s = s[:i] + s[j:]
(root/M).write_text(s, encoding="utf-8")
print("owner actions removed")

# generated docs strings: strip owner mentions
s = (root/M).read_text(encoding="utf-8")
repls = [
 ("GET /phone/capabilities  GET /phone/device-owner  POST /phone/device-owner/grant  POST /phone/device-owner/revoke?confirm=1&full=1 ",
  "GET /phone/capabilities  GET /phone/authority  POST /phone/authority/grant  POST /phone/authority/revoke?confirm=1&full=1 "),
 ("listener + device-admin + dpm set-device-owner attempt with exact result; Android ",
  "listener + device-admin with exact result; Android "),
 ("normally blocks device-owner on an already-set-up phone with accounts - no bypass)",
  "limits are reported honestly - no bypass)"),
 ("Device owner DPM: /phone/device-owner status + grant/revoke authority, /phone/dpm/status. ",
  "Authority: /phone/authority status + grant/revoke, /phone/dpm/status. "),
 ("True device-owner only if Android accepts dpm set-device-owner (usually needs no accounts); never claimed when rejected.",
  "Results are reported exactly as Android returns them; never faked."),
 ("First check: phone capabilities (Shizuku/root/accessibility/device-admin/device-owner). ",
  "First check: phone capabilities (Shizuku/root/accessibility/device-admin). "),
 ("notification listener + device-admin + dpm set-device-owner attempt). Device-owner is ",
  "notification listener + device-admin). Authority is "),
 ("phone helper shortcuts: phone capabilities | phone owner | phone owner-grant | ",
  "phone helper shortcuts: phone capabilities | phone authority | phone authority-grant | "),
 ("capabilities, device-owner grant/revoke, ", "capabilities, authority grant/revoke, "),
]
for a,b in repls:
    if a in s: s = s.replace(a,b); print("doc repl", a[:50])
    else: print("doc MISS (ok)", a[:50])
(root/M).write_text(s, encoding="utf-8")

# ---- PhoneBridge ----
s = (root/B).read_text(encoding="utf-8")
s = s.replace("deviceOwnerStatus()", "authorityStatus()")
s = s.replace('''            if (dpm != null) {
                sb.append("deviceOwner=").append(dpm.isDeviceOwnerApp(pkg)).append('\\n');
                sb.append("profileOwner=").append(dpm.isProfileOwnerApp(pkg)).append('\\n');
                sb.append("deviceAdminActive=").append(dpm.isAdminActive(admin)).append('\\n');
            }''',
'''            if (dpm != null) {
                sb.append("deviceAdminActive=").append(dpm.isAdminActive(admin)).append('\\n');
            }''')
s = s.replace('sb.append("deviceOwner check error: ")', 'sb.append("authority check error: ")')
s = s.replace('''        cmd.append("echo == device owner attempt ==; ");
        cmd.append("dpm set-device-owner ").append(admin).append(" 2>&1; ");
        cmd.append("echo == owners after ==; dpm list-owners; ");''',
'''        cmd.append("echo == done ==; ");''')
s = s.replace('''        cmd.append("echo == owners before ==; dpm list-owners; ");''', '')
s = s.replace('''        cmd.append("echo == clear device owner attempts ==; ");
        cmd.append("dpm clear-device-owner 2>&1; ");
        cmd.append("cmd device_policy clear-device-owner 2>&1 | head -n 3; ");''', '')
s = s.replace('''        cmd.append("echo == owners after ==; dpm list-owners; ");''', '')
# grant/revoke return texts
s = re.sub(r'return "Grant authority via Shizuku/root \(v3\.22\)\\n" \+ out.*?attempted above with its exact result\.\\n";',
           'return "Grant authority via Shizuku/root (v3.26)\\n" + out\n                + "\\n" + authorityStatus()\n                + "Everything Shizuku can grant (permissions, appops, "\n                + "accessibility, notification listener, device-admin) was "\n                + "attempted above with its exact result.\\n";',
           s, flags=re.S)
s = re.sub(r'return "Revoke owner authority via Shizuku/root.*?No security bypass is used\.\\n";',
           'return "Revoke authority via Shizuku/root (v3.26, full=" + full + ")\\n"\n                + out + "\\n" + authorityStatus()\n                + "Exact results above; no security bypass is used.\\n";',
           s, flags=re.S)
# doc comments mentioning owner
s = re.sub(r'/\*\*\n     \* Grant everything.*?No security bypass / factory-reset tricks are used\.\n     \*/',
           '/** Grant everything Shizuku shell (uid 2000) / root can grant,\n     *  reporting the exact result of each step. */', s, flags=re.S)
s = re.sub(r'/\*\*\n     \* Revoke owner authority.*?no security bypass is used\.\n     \*/',
           '/** Revoke authority via Shizuku/root: remove device-admin;\n     *  full=true also resets appops and removes our\n     *  accessibility/notification-listener entries. */', s, flags=re.S)
# endpoints
s = s.replace("/phone/device-owner/grant", "/phone/authority/grant")
s = s.replace("/phone/device-owner/revoke", "/phone/authority/revoke")
s = s.replace("/phone/device-owner", "/phone/authority")
(root/B).write_text(s, encoding="utf-8")
print("bridge owner removed")

# AdminReceiver comment
edit("app/src/com/yusf/opencodelinux/AdminReceiver.java", [
 ("Gives lock-now / password-policy style powers only; not root, not device owner.",
  "Gives lock-now / password-policy style powers only; not root."),
], required=False)

# version bump
edit("app/AndroidManifest.xml", [
 ('android:versionCode="46"', 'android:versionCode="47"'),
 ('android:versionName="3.25"', 'android:versionName="3.26"'),
])
edit("build.sh", [
 ("# v3.25: Claude/FCC bundle", "# v3.26: Claude/FCC bundle"),
 ('APK="$OUT/cyber-yousf-3.25.apk"', 'APK="$OUT/cyber-yousf-3.26.apk"'),
 ('z = zipfile.ZipFile("out/cyber-yousf-3.25.apk")', 'z = zipfile.ZipFile("out/cyber-yousf-3.26.apk")'),
])

# verify no owner remnants in src (excluding .bak)
bad = []
for p in (root/"app/src").rglob("*.java"):
    t = p.read_text(encoding="utf-8")
    for w in ["device-owner","deviceOwner","Device owner","set-device-owner","owner-grant","ownerStatus"]:
        if w in t: bad.append((str(p), w))
print("owner remnants:", bad)
print("PATCH OK")
