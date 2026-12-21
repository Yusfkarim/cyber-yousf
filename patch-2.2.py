#!/usr/bin/env python3
# Cyber Yusf v2.2: Access tab redesign. Remove IP/proxy/host UI + long texts.
# Keep: MAC (custom+random), Jarvis key pool, ALL permission buttons.
import re, shutil, sys, os

ROOT = "/data/muse-workspace/projects/opencode-linux-app"
MAIN = ROOT + "/app/src/com/yusf/opencodelinux/MainActivity.java"

def esc(s):
    # Kurdish -> Java unicode escapes (source file style), leave ASCII as-is
    return "".join(c if ord(c) < 128 else "\\u%04x" % ord(c) for c in s)

def backup(path, dest=None):
    dest = dest or (path + ".bak-2.1")
    if not os.path.exists(dest):
        shutil.copy2(path, dest)
        print("backup", dest)

src = open(MAIN, encoding="utf-8").read()
orig_len = len(src.splitlines())

def sub(pattern, repl, name, count=1, flags=0):
    global src
    src2, n = re.subn(pattern, lambda m: repl, src, count=count, flags=flags)
    assert n == count, "FAILED %s (%d)" % (name, n)
    src = src2
    print("ok", name)

def rep(old, new, name):
    global src
    assert src.count(old) == 1, "FAILED %s count=%d" % (name, src.count(old))
    src = src.replace(old, new)
    print("ok", name)

# ---------- imports + fields ----------
rep("import android.graphics.Color;",
    "import android.graphics.Color;\nimport android.graphics.drawable.GradientDrawable;\nimport android.util.TypedValue;",
    "imports")

rep("    private static final int PORT = 4096;",
    esc("""    private static final int PORT = 4096;
    // v2.2 design palette: near-black + green accent (matches owner icon)
    private static final int C_BG = Color.rgb(9, 12, 10);
    private static final int C_CARD = Color.rgb(18, 23, 20);
    private static final int C_INPUT = Color.rgb(13, 17, 15);
    private static final int C_SECONDARY = Color.rgb(28, 36, 31);
    private static final int C_BORDER = Color.rgb(38, 48, 42);
    private static final int C_GREEN = Color.rgb(46, 204, 113);
    private static final int C_ACCENT = Color.rgb(110, 231, 160);
    private static final int C_TEXT = Color.rgb(240, 246, 241);
    private static final int C_MUTED = Color.rgb(160, 175, 166);
    private static final int C_ON_GREEN = Color.rgb(6, 20, 12);"""),
    "palette")

rep("    private EditText virtIpInput, virtMacInput, proxyInput, jarvisKeyInput;",
    "    private EditText virtMacInput, jarvisKeyInput;\n"
    "    private TextView macCurrentView, macStatusView;\n"
    "    private final java.util.List<Button> tabButtons = new ArrayList<>();",
    "fields")

# ---------- tab bar ----------
sub(r"    private Button barButton\(String label, View\.OnClickListener l\) \{.*?\n    \}\n",
    esc("""    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable roundedBg(int fill, int stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (stroke != 0) g.setStroke(Math.max(1, dp(1)), stroke);
        return g;
    }

    private Button barButton(String label, View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(12);
        b.setAllCaps(false);
        b.setSingleLine(true);
        b.setEllipsize(null);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setPadding(dp(2), 0, dp(2), 0);
        if (Build.VERSION.SDK_INT >= 26) {
            b.setAutoSizeTextTypeUniformWithConfiguration(
                    9, 12, 1, TypedValue.COMPLEX_UNIT_SP);
        }
        b.setTextColor(C_TEXT);
        b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
        b.setOnClickListener(l);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, dp(44), 1f);
        lp.setMargins(dp(3), 0, dp(3), 0);
        b.setLayoutParams(lp);
        tabButtons.add(b);
        return b;
    }

    private void highlightTab(int selected) {
        for (int i = 0; i < tabButtons.size(); i++) {
            Button b = tabButtons.get(i);
            if (i == selected) {
                b.setBackground(roundedBg(C_GREEN, 0, 14));
                b.setTextColor(C_ON_GREEN);
            } else {
                b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
                b.setTextColor(C_TEXT);
            }
        }
    }
"""), "barButton", flags=re.S)

rep("        root.setBackgroundColor(Color.rgb(18, 18, 20));",
    "        root.setBackgroundColor(C_BG);", "root bg")

rep("""        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);""",
    """        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(C_BG);
        bar.setPadding(dp(8), dp(10), dp(8), dp(4));""", "bar style")

rep("""        statusView.setTextColor(Color.rgb(160, 220, 160));
        statusView.setTextSize(13);
        statusView.setPadding(16, 6, 16, 6);""",
    """        statusView.setTextColor(C_ACCENT);
        statusView.setTextSize(12.5f);
        statusView.setGravity(Gravity.CENTER);
        statusView.setPadding(dp(16), dp(2), dp(16), dp(8));""", "status style")

# terminal intro: drop proxy/IP clutter (other tabs otherwise unchanged)
sub(r'                "IP/MAC [^"]*\\n\\n"\);',
    esc('                + "MAC لەناو ئەپەکە: netid show | netid set-mac 02:11:22:33:44:55 | netid random-mac\\n\\n");'),
    "term intro")

# ---------- Access tab: full replacement of the old column ----------
ACCESS = esc(r'''
        accessScroll = new ScrollView(this);
        accessScroll.setBackgroundColor(C_BG);
        accessScroll.setFillViewport(true);
        LinearLayout accessCol = new LinearLayout(this);
        accessCol.setOrientation(LinearLayout.VERTICAL);
        accessCol.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        accessCol.setPadding(dp(16), dp(18), dp(16), dp(28));

        TextView accessTitle = new TextView(this);
        accessTitle.setText("دەستگەیشتن");
        accessTitle.setTextColor(C_TEXT);
        accessTitle.setTextSize(26);
        accessTitle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        accessCol.addView(accessTitle);
        TextView accessSub = new TextView(this);
        accessSub.setText("MAC  •  کلیلەکانی Jarvis  •  مۆڵەتەکان");
        accessSub.setTextColor(C_MUTED);
        accessSub.setTextSize(13);
        accessSub.setPadding(0, dp(4), 0, dp(18));
        accessCol.addView(accessSub);

        // ---- MAC card ----
        LinearLayout macCard = accessCard(accessCol, "ناونیشانی MAC");
        TextView macNowLabel = new TextView(this);
        macNowLabel.setText("MACـی ئێستا");
        macNowLabel.setTextColor(C_MUTED);
        macNowLabel.setTextSize(12.5f);
        macNowLabel.setPadding(0, dp(10), 0, 0);
        macCard.addView(macNowLabel);
        macCurrentView = new TextView(this);
        macCurrentView.setText(readNetidConfig()[1]);
        macCurrentView.setTextColor(C_ACCENT);
        macCurrentView.setTextSize(20);
        macCurrentView.setTypeface(android.graphics.Typeface.MONOSPACE,
                android.graphics.Typeface.BOLD);
        macCurrentView.setTextDirection(View.TEXT_DIRECTION_LTR);
        macCurrentView.setGravity(Gravity.LEFT);
        macCurrentView.setTextIsSelectable(true);
        macCurrentView.setPadding(0, dp(2), 0, 0);
        macCard.addView(macCurrentView);
        macStatusView = new TextView(this);
        macStatusView.setText("MACـی گریمانەیی ناو ئەپەکەیە");
        macStatusView.setTextColor(C_MUTED);
        macStatusView.setTextSize(12.5f);
        macStatusView.setPadding(0, dp(4), 0, 0);
        macCard.addView(macStatusView);
        virtMacInput = accessField(macCard,
                "MACـی تایبەت، نموونە 02:11:22:33:44:55");
        virtMacInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        virtMacInput.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        virtMacInput.setTypeface(android.graphics.Typeface.MONOSPACE);
        LinearLayout macRow = new LinearLayout(this);
        macRow.setOrientation(LinearLayout.HORIZONTAL);
        macRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams macRowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        macRowLp.topMargin = dp(12);
        macRow.setLayoutParams(macRowLp);
        Button macApply = makeButton("دابنێ", true,
                v -> applyMacUi(virtMacInput.getText().toString()));
        LinearLayout.LayoutParams macApplyLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        macApplyLp.setMargins(dp(4), 0, dp(4), 0);
        macApply.setLayoutParams(macApplyLp);
        macRow.addView(macApply);
        Button macRandom = makeButton("MACـی هەڕەمەکی", false, v -> {
            String mac = randomMacStr();
            virtMacInput.setText(mac);
            applyMacUi(mac);
        });
        LinearLayout.LayoutParams macRandomLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f);
        macRandomLp.setMargins(dp(4), 0, dp(4), 0);
        macRandom.setLayoutParams(macRandomLp);
        macRow.addView(macRandom);
        macCard.addView(macRow);

        // ---- Jarvis keys card (pool behaviour unchanged) ----
        LinearLayout jarvisCard = accessCard(accessCol, "کلیلەکانی Jarvis");
        cardSubtitle(jarvisCard, "هەر دێڕێک کلیلێک — بە ئاشکرا دەبینرێن");
        jarvisKeyInput = accessField(jarvisCard,
                "کلیلەکانی Jarvis، هەر دێڕێک کلیلێک (sk-...)");
        jarvisKeyInput.setSingleLine(false);
        jarvisKeyInput.setMinLines(3);
        jarvisKeyInput.setGravity(Gravity.TOP | Gravity.LEFT);
        jarvisKeyInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        jarvisKeyInput.setTypeface(android.graphics.Typeface.MONOSPACE);
        // Keys stay VISIBLE by owner request: plain text, no password mask.
        jarvisKeyInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        styledButton(jarvisCard, "زیاد بکە / پاشەکەوت بکە", true, v -> {
            String raw = jarvisKeyInput.getText().toString().trim();
            if (raw.isEmpty()) {
                accessLog("Jarvis: هیچ کلیلێک نەنووسراوە.");
                return;
            }
            new Thread(() -> {
                try {
                    int added = addJarvisKeys(raw);
                    ensureConfig();
                    restart();
                    accessLog("Jarvis: " + added + " کلیل زیاد کرا (کۆی گشتی: "
                            + readJarvisKeys().size() + ").");
                    ui.post(() -> jarvisKeyInput.setText(""));
                    refreshJarvisKeysUi();
                } catch (Exception e) {
                    accessLog("Jarvis save failed: " + e);
                }
            }).start();
        });
        styledButton(jarvisCard, "مۆدێلەکانی Jarvis نوێ بکەرەوە", false, v -> {
            new Thread(() -> {
                try {
                    ensureConfig();
                    restart();
                    refreshJarvisKeysUi();
                    accessLog("Jarvis: مۆدێلەکان نوێ کرانەوە.");
                } catch (Exception e) {
                    accessLog("Jarvis refresh failed: " + e);
                }
            }).start();
        });
        sectionLabel(jarvisCard, "کلیلە پاشەکەوتکراوەکان");
        jarvisKeysList = new LinearLayout(this);
        jarvisKeysList.setOrientation(LinearLayout.VERTICAL);
        jarvisCard.addView(jarvisKeysList);
        refreshJarvisKeysUi();

        // ---- Permissions card (ALL existing buttons, grouped) ----
        LinearLayout permCard = accessCard(accessCol, "مۆڵەتەکان");
        cardSubtitle(permCard, "هەموو مۆڵەت و ڕێکخستنەکان");
        styledButton(permCard, "هەموو مۆڵەتەکان بدە", true,
                v -> accessAction("perms"));
        sectionLabel(permCard, "Shizuku");
        String[][] shizukuButtons = {
                {"بارودۆخی Shizuku بپشکنە", "shizuku-check"},
                {"داوای مۆڵەتی Shizuku بکە", "shizuku-request"},
                {"شێڵی مۆبایل تاقی بکەرەوە (id)", "shizuku-test"},
        };
        addAccessButtons(permCard, shizukuButtons);
        sectionLabel(permCard, "ڕێکخستنە تایبەتەکان");
        String[][] settingButtons = {
                {"دەستگەیشتن بە هەموو فایلەکان (بیرگە)", "allfiles"},
                {"پیشاندان لەسەر ئەپەکانی تر", "overlay"},
                {"دامەزراندنی ئەپی نەناسراو", "install"},
                {"گۆڕینی ڕێکخستنەکانی سیستەم", "writesettings"},
                {"پشتگوێخستنی باشکردنی باتری", "battery"},
                {"ڕێکخستنی ئاگادارییەکان", "notifications"},
                {"دەستگەیشتنی بەکارهێنان", "usage"},
                {"چالاککردنی خزمەتگوزاریی دەستگەیشتن", "accessibility"},
                {"چالاککردنی بەڕێوەبەری ئامێر (هەڵبژاردە)", "deviceadmin"},
                {"ڕێکخستنی ئەپ", "app"},
                {"ڕێکخستنی Wi-Fi", "wifi"},
                {"ڕێکخستنی بلووتووس", "bluetooth"},
                {"ڕێکخستنی شوێن", "location"},
                {"دەستگەیشتنی گوێگرتنی ئاگادارییەکان", "notificationlistener"},
                {"ڕەزامەندیی VPN", "vpn"},
                {"پشکنینی root (su)", "rootcheck"},
        };
        addAccessButtons(permCard, settingButtons);
        sectionLabel(permCard, "مۆڵەت بە جۆر");
        String[][] groupButtons = {
                {"مۆڵەت: شوێن", "perms-location"},
                {"مۆڵەت: بلووتووس", "perms-bluetooth"},
                {"مۆڵەت: بیرگە/میدیا", "perms-storage"},
                {"مۆڵەت: کامێرا/مایک", "perms-camera"},
                {"مۆڵەت: پەیوەندییەکان/ساڵنامە", "perms-contacts"},
                {"مۆڵەت: SMS/تەلەفۆن", "perms-sms"},
                {"مۆڵەت: هەستەوەرەکان/ئاگادارییەکان", "perms-sensors"},
        };
        addAccessButtons(permCard, groupButtons);

        // ---- Status card ----
        LinearLayout statusCard = accessCard(accessCol, "دۆخ");
        accessView = monoText();
        accessView.setTextColor(C_MUTED);
        accessView.setTextSize(12.5f);
        accessView.setPadding(0, dp(8), 0, 0);
        accessView.setTextIsSelectable(true);
        statusCard.addView(accessView);

        accessScroll.addView(accessCol);
        accessScroll.setVisibility(View.GONE);
        frame.addView(accessScroll);

''')

sub(r"        accessView = monoText\(\);\n        accessScroll = new ScrollView\(this\);.*?\n        root\.addView\(frame\);",
    ACCESS + "        root.addView(frame);\n        show(logScroll);",
    "access column", flags=re.S)

# ---------- show() tab highlight ----------
sub(r"    private void show\(View v\) \{.*?\n    \}\n",
    esc("""    private void show(View v) {
        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);
        logScroll.setVisibility(v == logScroll ? View.VISIBLE : View.GONE);
        termPanel.setVisibility(v == termPanel ? View.VISIBLE : View.GONE);
        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        highlightTab(v == webView ? 0 : v == termPanel ? 1
                : v == logScroll ? 2 : v == accessScroll ? 3 : -1);
    }
"""), "show", flags=re.S)

# ---------- Jarvis key rows restyle ----------
rep('                t.setText("' + esc("هیچ کلیلێکی Jarvis نییە. لە سەرەوە کلیل زیاد بکە.") + '");\n'
    "                t.setTextColor(Color.GRAY);\n"
    "                t.setPadding(16, 4, 16, 4);",
    '                t.setText("' + esc("هیچ کلیلێک نییە.") + '");\n'
    "                t.setTextColor(C_MUTED);\n"
    "                t.setTextSize(13);\n"
    "                t.setPadding(0, dp(8), 0, 0);",
    "jarvis empty")

rep("""                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.VERTICAL);
                row.setPadding(16, 8, 16, 8);""",
    """                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.VERTICAL);
                row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
                row.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
                row.setPadding(dp(14), dp(12), dp(14), dp(12));
                LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                rowLp.topMargin = dp(10);
                row.setLayoutParams(rowLp);""", "jarvis row")

rep("""                kt.setTextColor(Color.WHITE);
                kt.setTextSize(12);""",
    """                kt.setTextColor(C_TEXT);
                kt.setTextSize(12.5f);""", "jarvis key text")

sub(r'                sb\.append\("\\n[^"]*"\);\n                if \(quota != null && quota\.length\(\) > 0\) sb\.append\(quota\.toString\(\)\);\n                else sb\.append\("[^"]*"\);',
    esc('                sb.append("\\nسنوور: ");\n'
        '                if (quota != null && quota.length() > 0) sb.append(quota.toString());\n'
        '                else sb.append("Jarvis API نایدات");'),
    "jarvis quota line")

rep("""                stv.setText(sb.toString());
                stv.setTextSize(13);""",
    """                stv.setText(sb.toString());
                stv.setTextSize(13);
                stv.setPadding(0, dp(6), 0, 0);""", "jarvis status pad")

sub(r"                Button del = new Button\(this\);\n                del\.setText\(\"[^\"]*\"\);\n                del\.setAllCaps\(false\);\n                del\.setOnClickListener\(v -> new Thread\(\(\) -> deleteJarvisKey\(idx\)\)\.start\(\)\);\n                row\.addView\(del\);",
    esc("""                Button del = makeButton("ئەم کلیلە بسڕەوە", false,
                        v -> new Thread(() -> deleteJarvisKey(idx)).start());
                del.setTextColor(Color.rgb(255, 140, 140));
                del.setTextSize(13.5f);
                del.setMinHeight(dp(44));
                LinearLayout.LayoutParams delLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                delLp.topMargin = dp(10);
                del.setLayoutParams(delLp);
                row.addView(del);"""),
    "jarvis delete button")

# ---------- phone docs: MAC only, no proxy instructions ----------
sub(r'                    \+ "# In-app IP/MAC \(netid, v1\.4\)\\n"\n.*?                    \+ "Limits:[^"]*\\n";',
    esc('                    + "# In-app MAC (netid)\\n"\n'
        '                    + "Virtual MAC inside app Linux: netid show | netid set-mac 02:11:22:33:44:55 | netid random-mac\\n"\n'
        '                    + "Env CYBER_VIRTUAL_MAC; ip addr shows cyber0 (virtual). Config /root/work/.cyber-netid persists.\\n"\n'
        '                    + "Proxy was removed in v2.2: OpenCode and shells connect DIRECT. Do not set or use any proxy.\\n"\n'
        '                    + "Bridge: GET /phone/netid, POST /phone/netid/mac?address=|random\\n"\n'
        '                    + "Phone helper (preferred, token never printed): phone info | phone battery | phone wifi-scan | phone network | phone shell \\"id\\" | phone get /phone/apps | phone post /phone/shell \\"id\\"\\n"\n'
        '                    + "Limits: virtual MAC does not change the phone hardware MAC or SIM/carrier public IP.\\n";'),
    "phone docs netid", flags=re.S)

sub(r'                            \+ "When asked your IP/MAC/network identity: FIRST run `netid show` and `netid public-ip`, "\n                            \+ "report the virtual IP/MAC \(cyber0\), the proxy if set, and the egress public IP\. "\n                            \+ "Report the host phone IP/MAC only when explicitly asked about the phone, labelled as HOST\. "',
    esc('                            + "When asked your MAC/network identity: FIRST run `netid show`, "\n'
        '                            + "report the virtual MAC (cyber0). Connection is direct; there is no proxy. "\n'
        '                            + "Report the host phone MAC only when explicitly asked about the phone, labelled as HOST. "'),
    "agents v16")

# v22 note appended for existing installs (old AGENTS.md may mention proxy)
rep('''                if (agents.exists() && !readText(agents).contains("netid")) {''',
    esc('''                if (agents.exists() && !readText(agents).contains("cyber-v22")) {
                    String extra = "\\n<!-- cyber-v22 -->\\n"
                            + "v2.2: proxy and IP controls were removed from the Access tab. "
                            + "OpenCode connects DIRECT. Do not set or use any proxy, "
                            + "even if older notes mention one. MAC only: netid show / set-mac / random-mac.\\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
                if (agents.exists() && !readText(agents).contains("netid")) {'''),
    "agents v22")

sub(r'                    String extra = "\\nIP/MAC inside app: use netid \(show/set-ip/set-mac/random-mac/random-ip/proxy/public-ip/reset\)\."\n                            \+ " Virtual cyber0 identity via CYBER_VIRTUAL_IP/MAC; proxy changes real egress IP\."\n                            \+ " Host phone MAC/SIM IP cannot be changed without root/carrier\.\\n";',
    esc('                    String extra = "\\nMAC inside app: use netid (show/set-mac/random-mac)."\n'
        '                            + " Virtual cyber0 identity via CYBER_VIRTUAL_MAC; connection is direct, no proxy."\n'
        '                            + " Host phone MAC/SIM IP cannot be changed without root/carrier.\\n";'),
    "agents netid extra")

# ---------- proot env: direct, never proxy ----------
sub(r"        if \(!netidCfg\[2\]\.isEmpty\(\)\) \{.*?\n        \}\n",
    esc("""        // v2.2: proxy removed. OpenCode/shells always connect DIRECT;
        // a saved proxy from older versions is never put in the env.
"""), "proot proxy env", flags=re.S)

# ---------- startOpenCode: direct, no proxychains ----------
sub(r'            opencodeProcess = prootBuilder\("/bin/sh", "-c",\n.*?\.start\(\);',
    esc('''            opencodeProcess = prootBuilder("/bin/sh", "-c",
                    "exec env -u CYBER_PROXY -u all_proxy -u ALL_PROXY -u http_proxy"
                    + " -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY"
                    + " opencode serve --port " + PORT + " --hostname 127.0.0.1").start();'''),
    "opencode direct", flags=re.S)

# ---------- refreshAccess + accessField, drop macAttemptUi ----------
sub(r"    private void refreshAccess\(\) \{.*?\n    private EditText accessField\(LinearLayout col, String hint\) \{.*?\n    \}\n\n    private void macAttemptUi\(String mac\) \{.*?\n    \}\n",
    esc(r'''    private void refreshAccess() {
        ui.post(() -> {
            if (accessView == null) return;
            String[] nc = readNetidConfig();
            if (macCurrentView != null) macCurrentView.setText(nc[1]);
            if (virtMacInput != null && !virtMacInput.isFocused()) {
                virtMacInput.setText(nc[1]);
            }
            accessView.setText("Shizuku: " + shizukuStatus() + "\n"
                    + "دەستگەیشتن: " + (PhoneAccessibilityService.instance != null
                        ? "چالاکە" : "ناچالاکە"));
            refreshJarvisKeysUi();
        });
    }

    private EditText accessField(LinearLayout col, String hint) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setTextColor(C_TEXT);
        e.setHintTextColor(Color.rgb(110, 125, 116));
        e.setTextSize(15);
        e.setSingleLine(true);
        e.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        e.setPadding(dp(16), dp(14), dp(16), dp(14));
        e.setMinHeight(dp(54));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        e.setLayoutParams(lp);
        col.addView(e);
        return e;
    }
'''), "refreshAccess+field", flags=re.S)

# ---------- drop unused IP helpers ----------
sub(r"    private static boolean validIp\(String ip\) \{.*?\n    \}\n\n", "", "validIp", flags=re.S)
sub(r"    private static String randomIpStr\(\) \{.*?\n    \}\n\n", "", "randomIpStr", flags=re.S)

# ensureNetid: clear any saved proxy on every start/upgrade
rep("            writeNetidConfig(cfg[0], cfg[1], cfg[2]);\n"
    '            log("netid identity: virtual IP " + cfg[0] + " MAC " + cfg[1]\n'
    '                    + " proxy " + (cfg[2].isEmpty() ? "OFF" : cfg[2]));',
    esc('            // v2.2: clear any saved proxy from older versions so\n'
        '            // OpenCode always launches direct (no socks5 env breakage).\n'
        '            writeNetidConfig(cfg[0], cfg[1], "");\n'
        '            log("netid identity: MAC " + cfg[1] + " (direct, proxy cleared)");'),
    "ensureNetid clear proxy")

# drop netidSummary (long IP/proxy text)
sub(r"    private String netidSummary\(\) \{.*?\n    \}\n\n", "", "netidSummary", flags=re.S)

# ---------- card/button helpers + applyMacUi (replace accessButton/applyVirtual/applyProxy) ----------
sub(r"    private Button accessButton\(LinearLayout col, String text, View\.OnClickListener l\) \{.*?\n    private String runGuest",
    esc(r'''    private LinearLayout accessCard(LinearLayout parent, String title) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        card.setBackground(roundedBg(C_CARD, C_BORDER, 20));
        card.setPadding(dp(18), dp(16), dp(18), dp(18));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(14);
        card.setLayoutParams(lp);
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView dot = new TextView(this);
        dot.setText("●");
        dot.setTextColor(C_GREEN);
        dot.setTextSize(10);
        dot.setPadding(dp(2), 0, dp(8), 0);
        titleRow.addView(dot);
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(C_TEXT);
        t.setTextSize(17);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        titleRow.addView(t);
        card.addView(titleRow);
        parent.addView(card);
        return card;
    }

    private void cardSubtitle(LinearLayout card, String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_MUTED);
        t.setTextSize(13);
        t.setPadding(0, dp(6), 0, 0);
        card.addView(t);
    }

    private void sectionLabel(LinearLayout card, String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_ACCENT);
        t.setTextSize(13);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        t.setPadding(0, dp(18), 0, 0);
        card.addView(t);
    }

    private Button makeButton(String text, boolean primary,
                              View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setMinHeight(dp(52));
        b.setPadding(dp(14), dp(8), dp(14), dp(8));
        b.setTextColor(primary ? C_ON_GREEN : C_TEXT);
        b.setBackground(primary
                ? roundedBg(C_GREEN, 0, 16)
                : roundedBg(C_SECONDARY, C_BORDER, 16));
        b.setOnClickListener(l);
        return b;
    }

    private Button styledButton(LinearLayout col, String text, boolean primary,
                                View.OnClickListener l) {
        Button b = makeButton(text, primary, l);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(10);
        b.setLayoutParams(lp);
        col.addView(b);
        return b;
    }

    private void addAccessButtons(LinearLayout card, String[][] buttons) {
        for (String[] b : buttons) {
            final String action = b[1];
            styledButton(card, b[0], false, v -> accessAction(action));
        }
    }

    private void applyMacUi(String mac) {
        String m = mac == null ? "" : mac.trim().toLowerCase();
        if (!validMac(m)) {
            String msg = "MAC هەڵەیە — نموونە 02:11:22:33:44:55";
            if (macStatusView != null) macStatusView.setText(msg);
            accessLog(msg);
            return;
        }
        try {
            String[] c = readNetidConfig();
            writeNetidConfig(c[0], m, "");
            if (macCurrentView != null) macCurrentView.setText(m);
            if (virtMacInput != null) virtMacInput.setText(m);
            if (macStatusView != null) {
                macStatusView.setText(
                        "دانرا ✓ بۆ بینین لە OpenCode ڕیستارت بکە");
            }
            accessLog("MAC دانرا: " + m);
        } catch (Exception e) {
            accessLog("MAC دانان سەرکەوتوو نەبوو: " + e);
        }
    }

    private String runGuest'''),
    "helpers+applyMacUi", flags=re.S)

# sanity: removed UI strings must be gone from MainActivity
for bad in ["proxyInput", "virtIpInput", "applyProxyUi", "applyVirtualUi",
            "macAttemptUi", "netidSummary", "randomIpStr"]:
    assert bad not in src, "still present: " + bad
for bad_ku in ["پرۆکسی فری بهێنە", "پرۆکسی بکوژێنەوە", "IPـی گشتی پیشان",
               "IPـی جێگیری مۆبایل", "Gateway", "هەوڵی MAC"]:
    assert esc(bad_ku) not in src and bad_ku not in src, "still present: " + bad_ku
for good in ["MACـی هەڕەمەکی", "کلیلەکانی Jarvis", "مۆڵەتەکان",
             "هەموو مۆڵەتەکان بدە", "ناونیشانی MAC"]:
    assert esc(good) in src, "missing: " + good

backup(MAIN)
open(MAIN, "w", encoding="utf-8").write(src)
print("MainActivity lines", orig_len, "->", len(src.splitlines()))

# ---------- manifest + build.sh version ----------
man = ROOT + "/app/AndroidManifest.xml"
s = open(man, encoding="utf-8").read()
assert 'android:versionCode="12"' in s and 'android:versionName="2.1"' in s
backup(man)
s = s.replace('android:versionCode="12"', 'android:versionCode="13"')
s = s.replace('android:versionName="2.1"', 'android:versionName="2.2"')
open(man, "w", encoding="utf-8").write(s)
print("ok manifest 2.2/13")

bsh = ROOT + "/build.sh"
s = open(bsh, encoding="utf-8").read()
assert s.count("cyber-yusf-2.1.apk") == 2, s.count("cyber-yusf-2.1.apk")
backup(bsh)
s = s.replace("cyber-yusf-2.1.apk", "cyber-yusf-2.2.apk")
open(bsh, "w", encoding="utf-8").write(s)
print("ok build.sh 2.2")

# ---------- cyber-netid.sh: proxy env always off ----------
sh = ROOT + "/app/assets/cyber-netid.sh"
backup(sh, ROOT + "/bak-2.1-assets/cyber-netid.sh.bak-2.1")
open(sh, "w", encoding="utf-8").write("""# Cyber Yusf netid: export virtual MAC identity for new shells.
# v2.2: proxy removed - proxy env is always unset, connection is direct.
# Config written by `netid` / Access tab: /root/work/.cyber-netid (persisted)
_cyber_cfg=/root/work/.cyber-netid
[ -f "$_cyber_cfg" ] || _cyber_cfg=/etc/cyber-netid
if [ -f "$_cyber_cfg" ]; then
  CYBER_VIRTUAL_IP=$(grep '^CYBER_VIRTUAL_IP=' "$_cyber_cfg" 2>/dev/null | tail -n 1 | cut -d= -f2-)
  CYBER_VIRTUAL_MAC=$(grep '^CYBER_VIRTUAL_MAC=' "$_cyber_cfg" 2>/dev/null | tail -n 1 | cut -d= -f2-)
  [ -n "$CYBER_VIRTUAL_IP" ] && export CYBER_VIRTUAL_IP
  [ -n "$CYBER_VIRTUAL_MAC" ] && export CYBER_VIRTUAL_MAC
fi
unset CYBER_PROXY http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
unset _cyber_cfg
""")
print("ok cyber-netid.sh direct")

# README backup only; v2.2 section appended after upload (link/md5)
backup(ROOT + "/README.md")
print("PATCH DONE")
