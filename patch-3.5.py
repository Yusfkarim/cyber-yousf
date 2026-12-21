#!/usr/bin/env python3
import os, shutil, re
P="/data/muse-workspace/projects/opencode-linux-app"
MAIN=P+"/app/src/com/yusf/opencodelinux/MainActivity.java"
def read(p):
    with open(p,encoding="utf-8") as f: return f.read()
def write(p,s):
    with open(p,"w",encoding="utf-8") as f: f.write(s)
for p in [MAIN,P+"/app/AndroidManifest.xml",P+"/build.sh",P+"/app/assets/autoaccept.js"]:
    shutil.copy(p,p+".bak-3.4")
s=read(MAIN)
def rep(old,new,n=1):
    global s
    c=s.count(old)
    assert c==n, "count %d != %d for %r"%(c,n,old[:120])
    s=s.replace(old,new)

# ---- vector drawable icons (SVG paths) ----
# name -> list of (pathData, filled, strokeWidth)
def S(*paths): return [(p,False,1.8) for p in paths]
ICONS={
"ic_globe":S("M12,2.5a9.5,9.5 0 1,0 0.01,0","M2.5,12h19","M12,2.5c2.8,3.2 2.8,15.8 0,19","M12,2.5c-2.8,3.2 -2.8,15.8 0,19"),
"ic_code":S("M8,6L3,12l5,6","M16,6l5,6l-5,6","M13.5,4l-3,16"),
"ic_log":S("M9,6h11","M9,12h11","M9,18h11")+ [("M4,6h0.01",False,3.2),("M4,12h0.01",False,3.2),("M4,18h0.01",False,3.2)],
"ic_key":S("M8,15.5a4.5,4.5 0 1,0 0.01,0","M11.2,12.3L20,3.5","M16.5,7l3,3","M13.8,9.7l2.4,2.4"),
"ic_restart":S("M20,12a8,8 0 1,1-2.3,-5.7","M20.2,3.2v5h-5"),
"ic_network":S("M12,2.5a2.5,2.5 0 1,0 0.01,0","M5,16.5a2.5,2.5 0 1,0 0.01,0","M19,16.5a2.5,2.5 0 1,0 0.01,0","M12,7.5L6.2,16.8","M12,7.5l5.8,9.3","M7.5,19h9"),
"ic_shield":S("M12,3l7,2.8V12c0,4.4-2.9,7.4-7,9-4.1,-1.6-7,-4.6-7,-9V5.8z","M9,11.8l2.1,2.1L15.4,9.6"),
"ic_bolt":[("M13,2L4.5,13.5H11L9.8,22l8.7,-11.5H12z",True,0)],
"ic_pulse":S("M3,12h4l2,-6l4,12l2,-6h6"),
"ic_copy":S("M9,9h11v11H9z","M5,15H4V4h11v1"),
"ic_shuffle":S("M4,6h3.5l9,12H20","M20,6h-3.5l-2.6,3.5","M4,18h3.5l2.6,-3.5","M17.5,3.5L20,6l-2.5,2.5","M17.5,15.5L20,18l-2.5,2.5"),
"ic_check":S("M4,12.5l5,5L20,6.5"),
"ic_folder":S("M3,7a2,2 0 0,1 2,-2h4l2,2h8a2,2 0 0,1 2,2v9a2,2 0 0,1-2,2H5a2,2 0 0,1-2,-2z"),
"ic_layers":S("M12,3l9,5l-9,5l-9,-5z","M3,13l9,5l9,-5"),
"ic_eye":S("M2.5,12S6,5.5 12,5.5S21.5,12 21.5,12S18,18.5 12,18.5S2.5,12 2.5,12z","M12,9a3,3 0 1,0 0.01,0"),
"ic_download":S("M12,3v12","M6.5,10.5L12,16l5.5,-5.5","M4,20h16"),
"ic_sliders":S("M5,7h9","M18,7h1","M5,12h3","M12,12h7","M5,17h11","M16,5a2,2 0 1,0 0.01,0","M10,10a2,2 0 1,0 0.01,0","M18,15a2,2 0 1,0 0.01,0"),
"ic_battery":S("M3,8h16v8H3z","M21,11v2")+[("M6,11h7v2H6z",True,0)],
"ic_bell":S("M6,16v-5a6,6 0 0,1 12,0v5l1.5,3h-15z","M10,21a2.2,2.2 0 0,0 4,0"),
"ic_chart":S("M4,4v16h16","M8,16v-5","M12,16V8","M16,16v-8"),
"ic_person":S("M12,4.5a3.5,3.5 0 1,0 0.01,0","M5,21c0,-4 3,-6 7,-6s7,2 7,6"),
"ic_grid":S("M4,4h7v7H4z","M13,4h7v7h-7z","M4,13h7v7H4z","M13,13h7v7h-7z"),
"ic_wifi":S("M2.5,9a15,15 0 0,1 19,0","M5.5,12.5a10.5,10.5 0 0,1 13,0","M8.6,16a6,6 0 0,1 6.8,0")+[("M12,19.5h0.01",False,3.2)],
"ic_bluetooth":S("M7,8l10,8l-5,4V4l5,4L7,16"),
"ic_pin":S("M12,21s-7,-5.6-7,-11a7,7 0 0,1 14,0c0,5.4-7,11-7,11z","M12,7.5a2.5,2.5 0 1,0 0.01,0"),
"ic_lock":S("M5,11h14v10H5z","M8,11V8a4,4 0 0,1 8,0v3")+[("M12,15.5h0.01",False,3.2)],
"ic_terminal":S("M3,5h18v14H3z","M7,10l3,2.5L7,15","M12.5,15.5H17"),
"ic_camera":S("M4,8h3l2,-3h6l2,3h3v11H4z","M12,10a3.5,3.5 0 1,0 0.01,0"),
"ic_chat":S("M4,5h16v11H9l-5,4z","M8,9h8","M8,12.5h5"),
}
d=P+"/app/res/drawable"; os.makedirs(d,exist_ok=True)
for name,paths in ICONS.items():
    out=['<?xml version="1.0" encoding="utf-8"?>',
    '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
    '    android:width="24dp" android:height="24dp"',
    '    android:viewportWidth="24" android:viewportHeight="24">']
    for pd,filled,sw in paths:
        if filled:
            out.append('    <path android:fillColor="#FFFFFF" android:pathData="%s"/>'%pd)
        else:
            out.append('    <path android:fillColor="#00000000" android:strokeColor="#FFFFFF" android:strokeWidth="%s" android:pathData="%s"/>'%(sw,pd))
    out.append('</vector>')
    write(d+"/"+name+".xml","\n".join(out)+"\n")
print("icons",len(ICONS))

# ---- imports / fields ----
rep("import android.widget.FrameLayout;",
"import android.widget.FrameLayout;\nimport android.widget.ImageView;\nimport android.graphics.drawable.Drawable;\nimport android.content.res.ColorStateList;\nimport android.animation.ObjectAnimator;\nimport android.animation.ValueAnimator;")
rep("    private Button headerLangBtn;",
"    private TextView headerLangBtn;\n    private ImageView headerGlobeIcon;")
rep("// v3.4 palette:","// v3.5: compact animated globe + SVG vector icons everywhere.\n    // v3.4 palette:")

# ---- icon helpers + tab button with icon ----
rep("    private Button barButton(String label, View.OnClickListener l) {",
'''    private int iconRes(String name) {
        return getResources().getIdentifier(name, "drawable", getPackageName());
    }
    private void btnIcon(Button b, String name, int sizeDp, int tint) {
        try {
            Drawable d = getResources().getDrawable(iconRes(name), getTheme()).mutate();
            d.setBounds(0, 0, dp(sizeDp), dp(sizeDp));
            b.setCompoundDrawablesRelative(d, null, null, null);
            b.setCompoundDrawablePadding(dp(5));
            if (Build.VERSION.SDK_INT >= 23)
                b.setCompoundDrawableTintList(ColorStateList.valueOf(tint));
        } catch (Exception ignored) { }
    }
    private ImageView iconView(String name, int sizeDp, int tint, boolean chip) {
        ImageView iv = new ImageView(this);
        iv.setImageResource(iconRes(name));
        iv.setColorFilter(tint);
        iv.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        if (chip) {
            iv.setBackground(roundedBg(C_SECONDARY, C_BORDER, 12));
            iv.setPadding(dp(7), dp(7), dp(7), dp(7));
            iv.setElevation(dp(3));
        }
        iv.setLayoutParams(new LinearLayout.LayoutParams(dp(sizeDp), dp(sizeDp)));
        return iv;
    }

    private Button barButton(String label, String icon, View.OnClickListener l) {''')
rep("        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(\n                0, dp(28), 1f);",
"        btnIcon(b, icon, 15, C_ACCENT);\n        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(\n                0, dp(34), 1f);")
rep('''            if (i == selected) {
                b.setBackground(roundedBg(C_GREEN, 0, 14));
                b.setTextColor(C_ON_GREEN);
            } else {
                b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
                b.setTextColor(C_TEXT);
            }''',
'''            if (i == selected) {
                b.setBackground(roundedBg(C_GREEN, 0, 14));
                b.setTextColor(C_ON_GREEN);
                if (Build.VERSION.SDK_INT >= 23)
                    b.setCompoundDrawableTintList(ColorStateList.valueOf(C_ON_GREEN));
            } else {
                b.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
                b.setTextColor(C_TEXT);
                if (Build.VERSION.SDK_INT >= 23)
                    b.setCompoundDrawableTintList(ColorStateList.valueOf(C_ACCENT));
            }''')

# ---- header: small compact pill, animated globe icon ----
rep('''        headerLangBtn = new Button(this);
        headerLangBtn.setTextSize(10);
        headerLangBtn.setAllCaps(false);
        headerLangBtn.setTextColor(C_TEXT);
        headerLangBtn.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
        headerLangBtn.setPadding(dp(10), dp(2), dp(10), dp(2));
        headerLangBtn.setMinHeight(dp(28));
        headerLangBtn.setOnClickListener(v -> setAppLang(
                "ku".equals(appLang) ? "ar" : "ar".equals(appLang) ? "en" : "ku"));
        header.addView(headerLangBtn);''',
'''        // Small compact language pill (fixed 68x26dp): animated globe
        // vector icon + short label. No emoji, no default Button min-size.
        LinearLayout langPill = new LinearLayout(this);
        langPill.setOrientation(LinearLayout.HORIZONTAL);
        langPill.setGravity(Gravity.CENTER);
        langPill.setBackground(roundedBg(C_SECONDARY, C_BORDER, 13));
        langPill.setPadding(dp(6), dp(2), dp(6), dp(2));
        langPill.setElevation(dp(3));
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(dp(68), dp(26));
        pillLp.setMargins(dp(6), 0, dp(2), 0);
        langPill.setLayoutParams(pillLp);
        headerGlobeIcon = iconView("ic_globe", 16, C_ACCENT, false);
        headerGlobeIcon.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        langPill.addView(headerGlobeIcon);
        headerLangBtn = new TextView(this);
        headerLangBtn.setTextSize(10);
        headerLangBtn.setTextColor(C_TEXT);
        headerLangBtn.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        headerLangBtn.setSingleLine(true);
        headerLangBtn.setPadding(dp(3), 0, 0, 0);
        langPill.addView(headerLangBtn);
        langPill.setOnClickListener(v -> setAppLang(
                "ku".equals(appLang) ? "ar" : "ar".equals(appLang) ? "en" : "ku"));
        header.addView(langPill);
        // Subtle globe swing + pulse (hardware layer, tiny view, no lag).
        ObjectAnimator swing = ObjectAnimator.ofFloat(headerGlobeIcon, "rotation", -14f, 14f);
        swing.setDuration(2600);
        swing.setRepeatMode(ValueAnimator.REVERSE);
        swing.setRepeatCount(ValueAnimator.INFINITE);
        swing.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
        swing.start();
        ObjectAnimator pulseX = ObjectAnimator.ofFloat(headerGlobeIcon, "scaleX", 1f, 1.14f);
        ObjectAnimator pulseY = ObjectAnimator.ofFloat(headerGlobeIcon, "scaleY", 1f, 1.14f);
        for (ObjectAnimator a : new ObjectAnimator[]{pulseX, pulseY}) {
            a.setDuration(1300);
            a.setRepeatMode(ValueAnimator.REVERSE);
            a.setRepeatCount(ValueAnimator.INFINITE);
            a.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
            a.start();
        }''')
rep('''        liveDot.setTextSize(8);
        header.addView(liveDot);''',
'''        liveDot.setTextSize(8);
        liveDot.setPadding(dp(4), 0, 0, 0);
        header.addView(liveDot);
        ObjectAnimator dotPulse = ObjectAnimator.ofFloat(liveDot, "alpha", 1f, 0.35f);
        dotPulse.setDuration(1100);
        dotPulse.setRepeatMode(ValueAnimator.REVERSE);
        dotPulse.setRepeatCount(ValueAnimator.INFINITE);
        dotPulse.start();''')

# tabs with icons
rep('bar.addView(barButton("OpenCode", v -> show(webView)));',
    'bar.addView(barButton("OpenCode", "ic_code", v -> show(webView)));')
rep('bar.addView(barButton("\\u0644\\u06c6\\u06af", v -> show(logPanel)));',
    'bar.addView(barButton("\\u0644\\u06c6\\u06af", "ic_log", v -> show(logPanel)));')
rep('bar.addView(barButton("\\u062f\\u06d5\\u0633\\u062a\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0646", v -> { show(accessScroll); refreshAccess(); }));',
    'bar.addView(barButton("\\u062f\\u06d5\\u0633\\u062a\\u06af\\u06d5\\u06cc\\u0634\\u062a\\u0646", "ic_key", v -> { show(accessScroll); refreshAccess(); }));')
rep('bar.addView(barButton("\\u0695\\u06cc\\u0633\\u062a\\u0627\\u0631\\u062a", v -> restart()));',
    'bar.addView(barButton("\\u0695\\u06cc\\u0633\\u062a\\u0627\\u0631\\u062a", "ic_restart", v -> restart()));')

# status pulse icon
rep("        statusView.setPadding(dp(10), dp(0), dp(10), dp(2));",
'''        statusView.setPadding(dp(10), dp(0), dp(10), dp(2));
        try {
            Drawable sd = getResources().getDrawable(iconRes("ic_pulse"), getTheme()).mutate();
            sd.setBounds(0, 0, dp(13), dp(13));
            statusView.setCompoundDrawablesRelative(sd, null, null, null);
            statusView.setCompoundDrawablePadding(dp(4));
            if (Build.VERSION.SDK_INT >= 23)
                statusView.setCompoundDrawableTintList(ColorStateList.valueOf(C_ACCENT));
        } catch (Exception ignored) { }''')

# copy-log icon
rep("        LinearLayout.LayoutParams copyLp = new LinearLayout.LayoutParams(",
"        btnIcon(copyLog, \"ic_copy\", 18, C_ON_GREEN);\n        LinearLayout.LayoutParams copyLp = new LinearLayout.LayoutParams(")

# access title row with key icon chip
rep('''        TextView accessTitle = new TextView(this);''',
'''        LinearLayout accessTitleRow = new LinearLayout(this);
        accessTitleRow.setOrientation(LinearLayout.HORIZONTAL);
        accessTitleRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        accessTitleRow.setGravity(Gravity.CENTER_VERTICAL);
        ImageView accessTitleIcon = iconView("ic_key", 40, C_ACCENT, true);
        LinearLayout.LayoutParams atiLp = new LinearLayout.LayoutParams(dp(40), dp(40));
        atiLp.setMargins(dp(10), 0, 0, 0);
        accessTitleIcon.setLayoutParams(atiLp);
        accessTitleRow.addView(accessTitleIcon);
        TextView accessTitle = new TextView(this);''')
rep("        accessCol.addView(accessTitle);","        accessTitleRow.addView(accessTitle);\n        accessCol.addView(accessTitleRow);")

# cards with icons
rep('accessCard(accessCol, "\\u0632\\u0645\\u0627\\u0646','accessCard(accessCol, "ic_globe", "\\u0632\\u0645\\u0627\\u0646')
rep('accessCard(accessCol, "\\u0646\\u0627\\u0648\\u0646\\u06cc\\u0634\\u0627\\u0646\\u06cc MAC")','accessCard(accessCol, "ic_network", "\\u0646\\u0627\\u0648\\u0646\\u06cc\\u0634\\u0627\\u0646\\u06cc MAC")')
rep('accessCard(accessCol, "\\u0645\\u06c6\\u06b5\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646")','accessCard(accessCol, "ic_shield", "\\u0645\\u06c6\\u06b5\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646")')
rep('accessCard(accessCol, "\\u062f\\u06c6\\u062e")','accessCard(accessCol, "ic_pulse", "\\u062f\\u06c6\\u062e")')

# language pills icon
rep("            langPills.add(pill);","            btnIcon(pill, \"ic_globe\", 16, C_ACCENT);\n            langPills.add(pill);")
# mac buttons icons
rep("        macRow.addView(macApply);","        btnIcon(macApply, \"ic_check\", 17, C_ON_GREEN);\n        macRow.addView(macApply);")
rep("        macRow.addView(macRandom);","        btnIcon(macRandom, \"ic_shuffle\", 17, C_ACCENT);\n        macRow.addView(macRandom);")
# perms primary icon
rep('''        styledButton(permCard, "\\u0647\\u06d5\\u0645\\u0648\\u0648 \\u0645\\u06c6\\u06b5\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646 \\u0628\\u062f\\u06d5", true,
                v -> accessAction("perms"));''',
'''        Button allPermsBtn = styledButton(permCard, "\\u0647\\u06d5\\u0645\\u0648\\u0648 \\u0645\\u06c6\\u06b5\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646 \\u0628\\u062f\\u06d5", true,
                v -> accessAction("perms"));
        btnIcon(allPermsBtn, "ic_shield", 19, C_ON_GREEN);''')
# section labels with icons
rep('sectionLabel(permCard, "Shizuku");','sectionLabel(permCard, "ic_bolt", "Shizuku");')
rep('sectionLabel(permCard, "\\u0695\\u06ce\\u06a9\\u062e\\u0633\\u062a\\u0646\\u06d5 \\u062a\\u0627\\u06cc\\u0628\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646");',
    'sectionLabel(permCard, "ic_sliders", "\\u0695\\u06ce\\u06a9\\u062e\\u0633\\u062a\\u0646\\u06d5 \\u062a\\u0627\\u06cc\\u0628\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646");')
rep('sectionLabel(permCard, "\\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u0628\\u06d5 \\u062c\\u06c6\\u0631");',
    'sectionLabel(permCard, "ic_shield", "\\u0645\\u06c6\\u06b5\\u06d5\\u062a \\u0628\\u06d5 \\u062c\\u06c6\\u0631");')

# updateLangUi: short label, no emoji; pill icon tint
rep('''        if (headerLangBtn != null) headerLangBtn.setText("\\uD83C\\uDF10 " +
                ("ku".equals(appLang) ? "\\u06a9\\u0648\\u0631\\u062f\\u06cc" : "ar".equals(appLang) ? "\\u0627\\u0644\\u0639\\u0631\\u0628\\u064a\\u0629" : "English"));''',
'''        if (headerLangBtn != null) headerLangBtn.setText(
                "ku".equals(appLang) ? "\\u06a9\\u0648\\u0631\\u062f\\u06cc" : "ar".equals(appLang) ? "\\u0639\\u0631\\u0628\\u064a" : "EN");''')
rep('''            langPills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);''',
'''            langPills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);
            if (Build.VERSION.SDK_INT >= 23)
                langPills.get(i).setCompoundDrawableTintList(
                        ColorStateList.valueOf(sel ? C_ON_GREEN : C_ACCENT));''')

# accessCard / sectionLabel implementations with icon chips
rep("    private LinearLayout accessCard(LinearLayout parent, String title) {",
"    private LinearLayout accessCard(LinearLayout parent, String icon, String title) {")
rep('''        TextView dot = new TextView(this);
        dot.setText("\\u25cf");
        dot.setTextColor(C_GREEN);
        dot.setTextSize(10);
        dot.setPadding(dp(2), 0, dp(8), 0);
        titleRow.addView(dot);''',
'''        ImageView cardIcon = iconView(icon, 36, C_ACCENT, true);
        LinearLayout.LayoutParams ciLp = new LinearLayout.LayoutParams(dp(36), dp(36));
        ciLp.setMargins(dp(10), 0, 0, 0);
        cardIcon.setLayoutParams(ciLp);
        titleRow.addView(cardIcon);''')
rep('''    private void sectionLabel(LinearLayout card, String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_ACCENT);
        t.setTextSize(13);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        t.setPadding(0, dp(18), 0, 0);
        card.addView(t);
    }''',
'''    private void sectionLabel(LinearLayout card, String icon, String text) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(18), 0, 0);
        ImageView iv = iconView(icon, 18, C_ACCENT, false);
        LinearLayout.LayoutParams ivLp = new LinearLayout.LayoutParams(dp(18), dp(18));
        ivLp.setMargins(dp(7), 0, 0, 0);
        iv.setLayoutParams(ivLp);
        row.addView(iv);
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(C_ACCENT);
        t.setTextSize(13);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        row.addView(t);
        card.addView(row);
    }''')

# every access action button gets its own SVG icon
rep('''    private void addAccessButtons(LinearLayout card, String[][] buttons) {
        for (String[] b : buttons) {
            final String action = b[1];
            styledButton(card, b[0], false, v -> accessAction(action));
        }
    }''',
'''    private String actionIcon(String a) {
        if (a.startsWith("shizuku")) return "ic_bolt";
        if (a.equals("allfiles")) return "ic_folder";
        if (a.equals("overlay")) return "ic_layers";
        if (a.equals("install")) return "ic_download";
        if (a.equals("writesettings")) return "ic_sliders";
        if (a.equals("battery")) return "ic_battery";
        if (a.equals("notifications") || a.equals("notificationlistener")) return "ic_bell";
        if (a.equals("usage")) return "ic_chart";
        if (a.equals("accessibility")) return "ic_person";
        if (a.equals("deviceadmin")) return "ic_shield";
        if (a.equals("app")) return "ic_grid";
        if (a.equals("wifi")) return "ic_wifi";
        if (a.equals("bluetooth")) return "ic_bluetooth";
        if (a.equals("location")) return "ic_pin";
        if (a.equals("vpn")) return "ic_lock";
        if (a.equals("rootcheck")) return "ic_terminal";
        if (a.equals("perms-location")) return "ic_pin";
        if (a.equals("perms-bluetooth")) return "ic_bluetooth";
        if (a.equals("perms-storage")) return "ic_folder";
        if (a.equals("perms-camera")) return "ic_camera";
        if (a.equals("perms-contacts")) return "ic_person";
        if (a.equals("perms-sms")) return "ic_chat";
        if (a.equals("perms-sensors")) return "ic_pulse";
        return "ic_shield";
    }

    private void addAccessButtons(LinearLayout card, String[][] buttons) {
        for (String[] b : buttons) {
            final String action = b[1];
            Button btn = styledButton(card, b[0], false, v -> accessAction(action));
            btnIcon(btn, actionIcon(action), 18, C_ACCENT);
        }
    }''')

write(MAIN,s)

# version bump
m=read(P+"/app/AndroidManifest.xml")
assert 'android:versionCode="25"' in m and 'android:versionName="3.4"' in m
write(P+"/app/AndroidManifest.xml",m.replace('android:versionCode="25"','android:versionCode="26"').replace('android:versionName="3.4"','android:versionName="3.5"'))
b=read(P+"/build.sh"); assert b.count("cyber-yousf-3.4.apk")==2
write(P+"/build.sh",b.replace("cyber-yousf-3.4.apk","cyber-yousf-3.5.apk"))
a=read(P+"/app/assets/autoaccept.js")
write(P+"/app/assets/autoaccept.js",a.replace("__cyberV34","__cyberV35"))

# ---- tests ----
checks=[]
def chk(name,cond): checks.append((name,bool(cond))); print(("PASS " if cond else "FAIL ")+name)
chk("no globe emoji in MainActivity", "\\uD83C\\uDF10" not in s and "🌐" not in s)
chk("compact pill 68x26", "dp(68), dp(26)" in s)
chk("animated globe swing+pulse", "swing" in s and "pulseX" in s and "ic_globe" in s)
chk("tab icons", all(x in s for x in ["ic_code","ic_log","ic_key","ic_restart"]))
chk("card icons", all(x in s for x in ["ic_network","ic_shield","ic_pulse","ic_bolt"]))
chk("action icons mapping", "actionIcon" in s and s.count("ic_")>=25)
chk("icons on disk >=25", len([f for f in os.listdir(d) if f.endswith(".xml")])>=25)
chk("kurdish default kept", 'getString("appLang", "ku")' in s)
chk("autoaccept english-only marker", "__cyberV35" in read(P+"/app/assets/autoaccept.js"))
assert all(c for _,c in checks), checks
print("PATCH-3.5 OK")
