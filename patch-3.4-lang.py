import pathlib, json, shutil
root=pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p=root/"app/src/com/yusf/opencodelinux/MainActivity.java"
shutil.copy2(p,str(p)+".bak-3.4-prelang")
s=p.read_text()
# palette
repl={
"Color.rgb(13, 18, 24)":"Color.rgb(9, 11, 26)",
"Color.rgb(24, 32, 42)":"Color.rgb(24, 28, 52)",
"Color.rgb(17, 24, 33)":"Color.rgb(15, 18, 38)",
"Color.rgb(32, 43, 56)":"Color.rgb(38, 44, 78)",
"Color.rgb(62, 82, 102)":"Color.rgb(99, 110, 175)",
"Color.rgb(45, 212, 191)":"Color.rgb(129, 92, 246)",
"Color.rgb(125, 211, 252)":"Color.rgb(94, 234, 212)",
"Color.rgb(241, 245, 249)":"Color.rgb(248, 250, 252)",
"Color.rgb(182, 194, 210)":"Color.rgb(193, 201, 226)",
"Color.rgb(6, 32, 28)":"Color.rgb(255, 255, 255)",
}
for a,b in repl.items(): s=s.replace(a,b)
s=s.replace("v3.0 palette: deep slate + soft teal/sky, easy on the eyes, high\n    // contrast text (owner: orange/gold hurt the eyes).",
"v3.4 palette: midnight indigo + violet primary + mint accent,\n    // soft layered cards, high contrast, easy on the eyes.")
# fields
s=s.replace("    private String cachedAutoAcceptJs = null;",
"""    private String cachedAutoAcceptJs = null;
    private String appLang = "ku";
    private View rootView;
    private Button headerLangBtn;
    private final java.util.List<Button> langPills = new ArrayList<>();
    private String lastStatus = null;""")
# load pref
s=s.replace("        buildUi();",
"""        appLang = getSharedPreferences("cyber", MODE_PRIVATE).getString("appLang", "ku");
        if (appLang == null) appLang = "ku";
        buildUi();""",1)
# root gradient + field
s=s.replace("        root.setBackgroundColor(C_BG);",
"""        rootView = root;
        root.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.rgb(16, 18, 44), C_BG, Color.rgb(7, 9, 22)}));""",1)
# header language button before liveDot
s=s.replace("        TextView liveDot = new TextView(this);",
"""        headerLangBtn = new Button(this);
        headerLangBtn.setTextSize(10);
        headerLangBtn.setAllCaps(false);
        headerLangBtn.setTextColor(C_TEXT);
        headerLangBtn.setBackground(roundedBg(C_SECONDARY, C_BORDER, 14));
        headerLangBtn.setPadding(dp(10), dp(2), dp(10), dp(2));
        headerLangBtn.setMinHeight(dp(28));
        headerLangBtn.setOnClickListener(v -> setAppLang(
                "ku".equals(appLang) ? "ar" : "ar".equals(appLang) ? "en" : "ku"));
        header.addView(headerLangBtn);
        TextView liveDot = new TextView(this);""",1)
# language card after accessSub
anchor="        accessCol.addView(accessSub);\n"
card=anchor+"""
        LinearLayout langCard = accessCard(accessCol, "\\u0632\\u0645\\u0627\\u0646  \\u2022  \\u0627\\u0644\\u0644\\u063a\\u0629  \\u2022  Language");
        LinearLayout langRow = new LinearLayout(this);
        langRow.setOrientation(LinearLayout.HORIZONTAL);
        langRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        String[][] langs = {{"\\u06a9\\u0648\\u0631\\u062f\\u06cc", "ku"}, {"\\u0627\\u0644\\u0639\\u0631\\u0628\\u064a\\u0629", "ar"}, {"English", "en"}};
        for (String[] lg : langs) {
            final String code = lg[1];
            Button pill = makeButton(lg[0], false, v -> setAppLang(code));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(4), dp(10), dp(4), dp(2));
            pill.setLayoutParams(lp);
            langPills.add(pill);
            langRow.addView(pill);
        }
        langCard.addView(langRow);
"""
assert anchor in s
s=s.replace(anchor,card,1)
# apply at end buildUi
s=s.replace("        show(logPanel);\n        setContentView(root);",
"        show(logPanel);\n        setContentView(root);\n        applyAppLanguage(rootView);\n        updateLangUi();",1)
# status translate + remember
s=s.replace("    private void status(String s) {\n        ui.post(() -> statusView.setText(s));\n    }",
"    private void status(String s) {\n        lastStatus = s;\n        ui.post(() -> { if (statusView != null) statusView.setText(tr(s)); });\n    }")
# refreshAccess apply after dynamic set (before refreshJarvis)
s=s.replace("            refreshJarvisKeysUi();\n        });\n    }",
"            refreshJarvisKeysUi();\n            applyAppLanguage(rootView);\n            updateLangUi();\n        });\n    }",1)
# translations
T={
"لۆگ":("السجل","Log"),"دەستگەیشتن":("الوصول","Access"),"ڕیستارت":("إعادة التشغيل","Restart"),
"لینوکس دەست پێ دەکات…":("جارٍ بدء لينكس…","Starting Linux…"),
"لۆگەکان لەبەر بگرەوە":("نسخ السجلات","Copy logs"),"لۆگەکان لەبەر گیرانەوە ✓":("تم نسخ السجلات ✓","Logs copied ✓"),
"MAC  •  مۆڵەتەکان":("MAC  •  الأذونات","MAC  •  Permissions"),"ناونیشانی MAC":("عنوان MAC","MAC address"),
"MACـی ئێستا":("MAC الحالي","Current MAC"),"MACـی گریمانەیی ناو ئەپەکەیە":("MAC افتراضي داخل التطبيق","Virtual MAC inside the app"),
"MACـی تایبەت، نموونە 02:11:22:33:44:55":("MAC مخصص، مثال 02:11:22:33:44:55","Custom MAC, e.g. 02:11:22:33:44:55"),
"دابنێ":("تعيين","Set"),"MACـی هەڕەمەکی":("MAC عشوائي","Random MAC"),
"مۆڵەتەکان":("الأذونات","Permissions"),"هەموو مۆڵەت و ڕێکخستنەکان":("جميع الأذونات والإعدادات","All permissions and settings"),
"هەموو مۆڵەتەکان بدە":("منح جميع الأذونات","Grant all permissions"),
"ئەپی Shizuku بکەرەوە":("فتح تطبيق Shizuku","Open Shizuku app"),
"ڕێکخستنی Wireless debugging":("إعدادات Wireless debugging","Wireless debugging settings"),
"بارودۆخی Shizuku بپشکنە":("فحص حالة Shizuku","Check Shizuku status"),
"داوای مۆڵەتی Shizuku بکە":("طلب إذن Shizuku","Request Shizuku permission"),
"شێڵی مۆبایل تاقی بکەرەوە (id)":("اختبار شل الهاتف (id)","Test phone shell (id)"),
"ڕێکخستنە تایبەتەکان":("الإعدادات الخاصة","Special settings"),
"دەستگەیشتن بە هەموو فایلەکان (بیرگە)":("الوصول إلى جميع الملفات (التخزين)","All files access (storage)"),
"پیشاندان لەسەر ئەپەکانی تر":("العرض فوق التطبيقات الأخرى","Display over other apps"),
"دامەزراندنی ئەپی نەناسراو":("تثبيت التطبيقات غير المعروفة","Install unknown apps"),
"گۆڕینی ڕێکخستنەکانی سیستەم":("تعديل إعدادات النظام","Modify system settings"),
"پشتگوێخستنی باشکردنی باتری":("تجاهل تحسين البطارية","Ignore battery optimization"),
"ڕێکخستنی ئاگادارییەکان":("إعدادات الإشعارات","Notification settings"),
"دەستگەیشتنی بەکارهێنان":("الوصول إلى الاستخدام","Usage access"),
"چالاککردنی خزمەتگوزاریی دەستگەیشتن":("تفعيل خدمة إمكانية الوصول","Enable accessibility service"),
"چالاککردنی بەڕێوەبەری ئامێر (هەڵبژاردە)":("تفعيل مسؤول الجهاز (اختياري)","Enable device admin (optional)"),
"ڕێکخستنی ئەپ":("إعدادات التطبيق","App settings"),"ڕێکخستنی Wi-Fi":("إعدادات Wi-Fi","Wi-Fi settings"),
"ڕێکخستنی بلووتووس":("إعدادات البلوتوث","Bluetooth settings"),"ڕێکخستنی شوێن":("إعدادات الموقع","Location settings"),
"دەستگەیشتنی گوێگرتنی ئاگادارییەکان":("الوصول إلى الإشعارات","Notification listener access"),
"ڕەزامەندیی VPN":("موافقة VPN","VPN consent"),"پشکنینی root (su)":("فحص root (su)","Check root (su)"),
"مۆڵەت بە جۆر":("الأذونات حسب النوع","Permissions by type"),
"مۆڵەت: شوێن":("إذن: الموقع","Permission: Location"),"مۆڵەت: بلووتووس":("إذن: البلوتوث","Permission: Bluetooth"),
"مۆڵەت: بیرگە/میدیا":("إذن: التخزين/الوسائط","Permission: Storage/Media"),
"مۆڵەت: کامێرا/مایک":("إذن: الكاميرا/الميكروفون","Permission: Camera/Mic"),
"مۆڵەت: پەیوەندییەکان/ساڵنامە":("إذن: جهات الاتصال/التقويم","Permission: Contacts/Calendar"),
"مۆڵەت: SMS/تەلەفۆن":("إذن: SMS/الهاتف","Permission: SMS/Phone"),
"مۆڵەت: هەستەوەرەکان/ئاگادارییەکان":("إذن: المستشعرات/الإشعارات","Permission: Sensors/Notifications"),
"دۆخ":("الحالة","Status"),"چالاکە":("نشط","Active"),"ناچالاکە":("غير نشط","Inactive"),
"دەستگەیشتن: ":("إمكانية الوصول: ","Accessibility: "),
"OpenCode کار دەکات — http://127.0.0.1:":("OpenCode يعمل — http://127.0.0.1:","OpenCode running — http://127.0.0.1:"),
"OpenCode دەستی پێ نەکرد — لۆگ ببینە.":("لم يبدأ OpenCode — انظر السجل.","OpenCode did not start — see log."),
"هێشتا ڕێکدەخرێت… چاوەڕێ بکە دەرهێنان تەواو بێت.":("جارٍ الإعداد… انتظر اكتمال الاستخراج.","Still setting up… wait for extraction."),
"یەکەم جار: Alpine Linux و OpenCode دەردەهێنرێن (چەند خولەکێک)…":("المرة الأولى: استخراج Alpine Linux وOpenCode (بضع دقائق)…","First run: extracting Alpine Linux and OpenCode (a few minutes)…"),
"دامەزراوە بەڵام ناچالاکە — ئەپی Shizuku بکەرەوە و Start (Wireless debugging) دابگرە، پاشان بگەڕێوە.":("مثبت لكنه غير نشط — افتح Shizuku واضغط Start (Wireless debugging) ثم عد.","Installed but inactive — open Shizuku, tap Start (Wireless debugging), then return."),
"دامەزراو نییە. دایبەزێنە و Start بکە.":("غير مثبت. ثبّته وابدأه.","Not installed. Install and start it."),
"دراوە":("ممنوح","Granted"),"نەدراوە":("غير ممنوح","Not granted"),"ڕەت کرایەوە":("مرفوض","Denied"),
"مۆڵەتەکان: ":("الأذونات: ","Permissions: ")," دران.":(" ممنوحة."," granted."),
"MAC دانرا: ":("تم تعيين MAC: ","MAC set: "),"MAC هەڵەیە — نموونە 02:11:22:33:44:55":("MAC غير صالح — مثال 02:11:22:33:44:55","Invalid MAC — e.g. 02:11:22:33:44:55"),
"ئەنجامی مۆڵەتی Shizuku: ":("نتيجة إذن Shizuku: ","Shizuku permission result: "),
}
entries=""
for k,(ar,en) in T.items():
    entries+=f"        m.put({json.dumps(k,ensure_ascii=True)}, new String[]{{{json.dumps(ar,ensure_ascii=True)},{json.dumps(en,ensure_ascii=True)}}});\n"
methods=f'''
    // ---------- App UI language (Kurdish default / Arabic / English) ----------
    private static final java.util.Map<String,String[]> APP_TR = new java.util.HashMap<>();
    static {{
        java.util.Map<String,String[]> m = APP_TR;
{entries}    }}
    private String tr(String s) {{
        if (s == null || "ku".equals(appLang)) return s;
        int idx = "ar".equals(appLang) ? 0 : 1;
        String[] exact = APP_TR.get(s);
        if (exact != null) return exact[idx];
        java.util.List<String> keys = new ArrayList<>(APP_TR.keySet());
        keys.sort((a,b) -> b.length() - a.length());
        String out = s;
        for (String k : keys) if (k.length() >= 3 && out.contains(k)) out = out.replace(k, APP_TR.get(k)[idx]);
        return out;
    }}
    private void setAppLang(String code) {{
        appLang = code;
        getSharedPreferences("cyber", MODE_PRIVATE).edit().putString("appLang", code).apply();
        if (lastStatus != null && statusView != null) statusView.setText(tr(lastStatus));
        applyAppLanguage(rootView);
        updateLangUi();
        refreshAccess();
    }}
    private void updateLangUi() {{
        if (headerLangBtn != null) headerLangBtn.setText("\\uD83C\\uDF10 " +
                ("ku".equals(appLang) ? "\\u06a9\\u0648\\u0631\\u062f\\u06cc" : "ar".equals(appLang) ? "\\u0627\\u0644\\u0639\\u0631\\u0628\\u064a\\u0629" : "English"));
        String[] codes = {{"ku","ar","en"}};
        for (int i = 0; i < langPills.size() && i < 3; i++) {{
            boolean sel = codes[i].equals(appLang);
            langPills.get(i).setBackground(roundedBg(sel ? C_GREEN : C_SECONDARY, sel ? 0 : C_BORDER, 16));
            langPills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);
        }}
        if (rootView != null) rootView.setLayoutDirection("en".equals(appLang)
                ? View.LAYOUT_DIRECTION_LTR : View.LAYOUT_DIRECTION_RTL);
    }}
    private void applyAppLanguage(View v) {{
        if (v == null || v == webView || v == logView || v == termView) return;
        if (v instanceof EditText) {{
            EditText e = (EditText) v;
            Object tag = e.getTag();
            if (!(tag instanceof String)) {{ tag = String.valueOf(e.getHint()); e.setTag(tag); }}
            e.setHint(tr((String) tag));
        }} else if (v instanceof TextView && v != headerLangBtn && v != macCurrentView) {{
            TextView t = (TextView) v;
            boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView;
            if (dynamic) {{
                if (t != statusView) t.setText(tr(String.valueOf(t.getText())));
            }} else {{
                Object tag = t.getTag();
                if (!(tag instanceof String)) {{ tag = String.valueOf(t.getText()); t.setTag(tag); }}
                t.setText(tr((String) tag));
            }}
        }}
        if (v instanceof ViewGroup) {{
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) applyAppLanguage(g.getChildAt(i));
        }}
    }}

'''
s=s.replace("    private TextView monoText() {", methods+"    private TextView monoText() {",1)
assert "APP_TR" in s and "headerLangBtn" in s and "langCard" in s
p.write_text(s)
print("ok",len(T))
