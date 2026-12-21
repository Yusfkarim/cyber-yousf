#!/usr/bin/env python3
"""Cyber Yousf v3.9 patch: Claude Code (FCC) as second agent + agent mode
selector + separate Claude system prompt. Applied on top of v3.8 source."""
import io, os, sys

PROJ = "/data/muse-workspace/projects/opencode-linux-app"
MAIN = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
MANIFEST = PROJ + "/app/AndroidManifest.xml"
BUILD = PROJ + "/build.sh"

def load(p):
    with io.open(p, encoding="utf-8") as f:
        return f.read()

def save(p, s):
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(s)

def rep(s, old, new, count=1):
    assert old in s, "NOT FOUND: " + old[:120]
    return s.replace(old, new, count)

# backups (once)
for p in (MAIN, MANIFEST, BUILD):
    bak = p + ".bak-3.8"
    if not os.path.exists(bak):
        save(bak, load(p))

s = load(MAIN)
assert "agentMode" not in s, "already patched"

# ---------- 1. fields ----------
s = rep(s, """    private ScrollView promptScroll;
    private EditText promptInput;
    private TextView promptStatusView;""",
"""    private ScrollView promptScroll;
    private EditText promptInput;
    private TextView promptStatusView;
    // v3.9: Claude Code (FCC) second agent + mode selector.
    private String agentMode = "opencode"; // opencode | claude | both
    private Button opencodeTabBtn, claudeTabBtn;
    private final java.util.List<Button> agentModePills = new ArrayList<>();
    private TextView agentModeStatusView;
    private LinearLayout claudePanel;
    private WebView claudeWebView;
    private TextView claudeStatusView;
    private EditText claudePromptInput;
    private TextView claudePromptStatusView;
    private View currentView;
    private Process fccProcess;
    private Process claudeTermProcess;
    private volatile boolean claudeStarting = false;
    private static final int FCC_PORT = 8082;
    private static final int CLAUDE_TERM_PORT = 4099;""")

# ---------- 2. onCreate read mode ----------
s = rep(s, """        appLang = getSharedPreferences("cyber", MODE_PRIVATE).getString("appLang", "ku");
        if (appLang == null) appLang = "ku";""",
"""        appLang = getSharedPreferences("cyber", MODE_PRIVATE).getString("appLang", "ku");
        if (appLang == null) appLang = "ku";
        agentMode = getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("agentMode", "opencode");
        if (!"claude".equals(agentMode) && !"both".equals(agentMode))
            agentMode = "opencode";""")

# ---------- 3. tab bar: Claude tab ----------
s = rep(s, """        bar.addView(barButton("OpenCode", "ic_code", v -> show(webView)));""",
"""        opencodeTabBtn = barButton("OpenCode", "ic_code", v -> show(webView));
        bar.addView(opencodeTabBtn);
        claudeTabBtn = barButton("Claude", "ic_terminal", v -> show(claudePanel));
        bar.addView(claudeTabBtn);""")

# ---------- 4. Claude panel after webView ----------
s = rep(s, """        webView.setVisibility(View.GONE);
        frame.addView(webView);""",
"""        webView.setVisibility(View.GONE);
        frame.addView(webView);

        // ---- Claude Code panel (v3.9): ttyd terminal + FCC Admin ----
        claudePanel = new LinearLayout(this);
        claudePanel.setOrientation(LinearLayout.VERTICAL);
        claudePanel.setBackgroundColor(C_BG);
        LinearLayout claudeRow = new LinearLayout(this);
        claudeRow.setOrientation(LinearLayout.HORIZONTAL);
        claudeRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        claudeRow.setPadding(dp(8), dp(6), dp(8), dp(2));
        Button claudeTermBtn = makeButton("Claude Code", true, v -> {
            if (claudeWebView != null)
                claudeWebView.loadUrl("http://127.0.0.1:" + CLAUDE_TERM_PORT + "/");
        });
        LinearLayout.LayoutParams ctLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        ctLp.setMargins(dp(4), 0, dp(4), 0);
        claudeTermBtn.setLayoutParams(ctLp);
        btnIcon(claudeTermBtn, "ic_terminal", 17, C_ON_GREEN);
        claudeRow.addView(claudeTermBtn);
        Button claudeAdminBtn = makeButton("FCC Admin", false, v -> {
            if (claudeWebView != null)
                claudeWebView.loadUrl("http://127.0.0.1:" + FCC_PORT + "/admin");
        });
        LinearLayout.LayoutParams caLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        caLp.setMargins(dp(4), 0, dp(4), 0);
        claudeAdminBtn.setLayoutParams(caLp);
        btnIcon(claudeAdminBtn, "ic_key", 17, C_ACCENT);
        claudeRow.addView(claudeAdminBtn);
        claudePanel.addView(claudeRow);
        claudeStatusView = new TextView(this);
        claudeStatusView.setTag("Claude Code لە ڕێگەی FCC کاردەکات. یەکەم جار: FCC Admin بکەرەوە و provider و کلیلی API دابنێ.");
        claudeStatusView.setText(tr((String) claudeStatusView.getTag()));
        claudeStatusView.setTextColor(C_MUTED);
        claudeStatusView.setTextSize(12);
        claudeStatusView.setPadding(dp(14), dp(2), dp(14), dp(4));
        claudePanel.addView(claudeStatusView);
        claudeWebView = new WebView(this);
        WebSettings cws = claudeWebView.getSettings();
        cws.setJavaScriptEnabled(true);
        cws.setDomStorageEnabled(true);
        cws.setDatabaseEnabled(true);
        cws.setLoadWithOverviewMode(true);
        cws.setUseWideViewPort(true);
        cws.setBuiltInZoomControls(true);
        cws.setDisplayZoomControls(false);
        cws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        claudeWebView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        claudeWebView.setWebViewClient(new WebViewClient());
        claudeWebView.setWebChromeClient(new WebChromeClient());
        claudeWebView.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        claudePanel.addView(claudeWebView);
        claudePanel.setVisibility(View.GONE);
        frame.addView(claudePanel);""")

# ---------- 5. Claude prompt card in Prompt tab ----------
s = rep(s, """        promptScroll.addView(promptCol);""",
"""        // ---- Claude Code system prompt (v3.9, separate from OpenCode) ----
        LinearLayout claudePromptCard = accessCard(promptCol, "ic_terminal", "پرۆمپتی Claude Code");
        cardSubtitle(claudePromptCard, "پرۆمپتی تایبەتی Claude Code لێرە بنووسە؛ جیاوازە لە پرۆمپتی OpenCode و لە هەموو دانیشتنێکی Claude بار دەبێت.");
        claudePromptInput = new EditText(this);
        claudePromptInput.setHint("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکە بکە…");
        claudePromptInput.setText(getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("claudeCustomPrompt", ""));
        claudePromptInput.setTextColor(C_TEXT);
        claudePromptInput.setHintTextColor(C_MUTED);
        claudePromptInput.setTextSize(15);
        claudePromptInput.setGravity(Gravity.TOP);
        claudePromptInput.setSingleLine(false);
        claudePromptInput.setMinLines(12);
        claudePromptInput.setPadding(dp(14), dp(12), dp(14), dp(12));
        claudePromptInput.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        LinearLayout.LayoutParams cpLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(340));
        cpLp.topMargin = dp(14);
        claudePromptInput.setLayoutParams(cpLp);
        claudePromptCard.addView(claudePromptInput);
        LinearLayout claudePromptRow = new LinearLayout(this);
        claudePromptRow.setOrientation(LinearLayout.HORIZONTAL);
        claudePromptRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams cprLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cprLp.topMargin = dp(12);
        claudePromptRow.setLayoutParams(cprLp);
        Button claudePromptSave = makeButton("پاشەکەوت بکە", true,
                v -> saveClaudePrompt(false));
        LinearLayout.LayoutParams cpsLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.2f);
        cpsLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptSave.setLayoutParams(cpsLp);
        btnIcon(claudePromptSave, "ic_check", 17, C_ON_GREEN);
        claudePromptRow.addView(claudePromptSave);
        Button claudePromptClear = makeButton("پاک بکەرەوە", false,
                v -> { claudePromptInput.setText(""); saveClaudePrompt(false); });
        LinearLayout.LayoutParams cpcLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        cpcLp.setMargins(dp(4), 0, dp(4), 0);
        claudePromptClear.setLayoutParams(cpcLp);
        btnIcon(claudePromptClear, "ic_copy", 17, C_ACCENT);
        claudePromptRow.addView(claudePromptClear);
        claudePromptCard.addView(claudePromptRow);
        Button claudePromptRestart = styledButton(claudePromptCard,
                "پاشەکەوت بکە و Claude ڕیستارت بکە", false, v -> saveClaudePrompt(true));
        btnIcon(claudePromptRestart, "ic_restart", 18, C_ACCENT);
        claudePromptStatusView = new TextView(this);
        claudePromptStatusView.setTag("پرۆمپتی Claude لە هەموو دانیشتنێکی نوێی Claude Code بار دەبێت.");
        claudePromptStatusView.setText(tr((String) claudePromptStatusView.getTag()));
        claudePromptStatusView.setTextColor(C_MUTED);
        claudePromptStatusView.setTextSize(12.5f);
        claudePromptStatusView.setPadding(0, dp(12), 0, 0);
        claudePromptCard.addView(claudePromptStatusView);

        promptScroll.addView(promptCol);""")

# ---------- 6. Agent mode card in Access (after language card) ----------
s = rep(s, """        langCard.addView(langRow);""",
"""        langCard.addView(langRow);

        // ---- Agent mode card (v3.9): OpenCode / Claude Code (FCC) / both ----
        LinearLayout modeCard = accessCard(accessCol, "ic_bolt", "ئەجێنت");
        cardSubtitle(modeCard, "هەڵبژێرە کام ئەجێنت کار بکات. بنەڕەتی: OpenCode تەنها؛ Claude/FCC بەخۆی دەست پێ ناکات.");
        LinearLayout modeRow = new LinearLayout(this);
        modeRow.setOrientation(LinearLayout.HORIZONTAL);
        modeRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        String[][] modes = {
                {"OpenCode تەنها", "opencode"},
                {"Claude تەنها", "claude"},
                {"هەردووکیان", "both"}};
        for (String[] md : modes) {
            final String code = md[1];
            Button pill = makeButton(md[0], false, v -> setAgentMode(code));
            pill.setSingleLine(true);
            pill.setMaxLines(1);
            pill.setTextSize(13);
            pill.setPadding(dp(4), dp(8), dp(4), dp(8));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(4), dp(10), dp(4), dp(2));
            pill.setLayoutParams(lp);
            btnIcon(pill, "claude".equals(code) ? "ic_terminal" : "ic_code",
                    14, C_ACCENT);
            agentModePills.add(pill);
            modeRow.addView(pill);
        }
        modeCard.addView(modeRow);
        agentModeStatusView = new TextView(this);
        agentModeStatusView.setTextColor(C_MUTED);
        agentModeStatusView.setTextSize(12.5f);
        agentModeStatusView.setPadding(0, dp(10), 0, 0);
        modeCard.addView(agentModeStatusView);
        Button fccAdminBtn = styledButton(modeCard, "FCC Admin بکەرەوە (provider و کلیلی API)", false,
                v -> {
                    if (!modeIncludesClaude()) setAgentMode("both");
                    show(claudePanel);
                    if (claudeWebView != null)
                        claudeWebView.loadUrl("http://127.0.0.1:" + FCC_PORT + "/admin");
                });
        btnIcon(fccAdminBtn, "ic_key", 18, C_ACCENT);
        cardSubtitle(modeCard, "یەکەم جار Claude: دەرهێنانی فایلەکان چەند خولەکێک دەخایەنێت، پاشان لە FCC Admin provider و کلیلی APIـی خۆت دابنێ و مۆدێل هەڵبژێرە.");""")

# ---------- 7. buildUi end: apply mode UI ----------
s = rep(s, """        root.addView(frame);
        show(logPanel);
        setContentView(root);
        applyAppLanguage(rootView);
        updateLangUi();""",
"""        root.addView(frame);
        show(logPanel);
        setContentView(root);
        applyAppLanguage(rootView);
        updateLangUi();
        updateAgentModeUi();""")

# ---------- 8. translations ----------
s = rep(s, """        m.put("پرۆمپتەکە پاک کرایەوە ✓", new String[]{"تم مسح الموجّه ✓","Prompt cleared ✓"});""",
"""        m.put("پرۆمپتەکە پاک کرایەوە ✓", new String[]{"تم مسح الموجّه ✓","Prompt cleared ✓"});
        m.put("ئەجێنت", new String[]{"الوكيل","Agent"});
        m.put("هەڵبژێرە کام ئەجێنت کار بکات. بنەڕەتی: OpenCode تەنها؛ Claude/FCC بەخۆی دەست پێ ناکات.", new String[]{"اختر الوكيل الذي يعمل. الافتراضي: OpenCode فقط؛ Claude/FCC لا يبدأ من تلقاء نفسه.","Choose which agent runs. Default: OpenCode only; Claude/FCC does not auto-start."});
        m.put("OpenCode تەنها", new String[]{"OpenCode فقط","OpenCode only"});
        m.put("Claude تەنها", new String[]{"Claude فقط","Claude only"});
        m.put("هەردووکیان", new String[]{"كلاهما","Both"});
        m.put("FCC Admin بکەرەوە (provider و کلیلی API)", new String[]{"فتح FCC Admin (المزوّد ومفتاح API)","Open FCC Admin (provider and API key)"});
        m.put("یەکەم جار Claude: دەرهێنانی فایلەکان چەند خولەکێک دەخایەنێت، پاشان لە FCC Admin provider و کلیلی APIـی خۆت دابنێ و مۆدێل هەڵبژێرە.", new String[]{"أول مرة Claude: الاستخراج يستغرق بضع دقائق، ثم في FCC Admin أضف المزوّد ومفتاح API الخاص بك واختر النموذج.","First Claude run: extraction takes a few minutes, then in FCC Admin add your provider and API key and choose a model."});
        m.put("دۆخی ئێستا: OpenCode تەنها کار دەکات.", new String[]{"الوضع الحالي: OpenCode فقط يعمل.","Current mode: OpenCode only is running."});
        m.put("دۆخی ئێستا: Claude Code (FCC) تەنها کار دەکات.", new String[]{"الوضع الحالي: Claude Code (FCC) فقط يعمل.","Current mode: Claude Code (FCC) only is running."});
        m.put("دۆخی ئێستا: OpenCode و Claude Code هەردووکیان کار دەکەن.", new String[]{"الوضع الحالي: OpenCode وClaude Code كلاهما يعمل.","Current mode: OpenCode and Claude Code are both running."});
        m.put("Claude Code لە ڕێگەی FCC کاردەکات. یەکەم جار: FCC Admin بکەرەوە و provider و کلیلی API دابنێ.", new String[]{"Claude Code يعمل عبر FCC. أول مرة: افتح FCC Admin وأضف المزوّد ومفتاح API.","Claude Code runs via FCC. First time: open FCC Admin and add your provider and API key."});
        m.put("Claude Code ئامادەیە ✓", new String[]{"Claude Code جاهز ✓","Claude Code is ready ✓"});
        m.put("Claude دەست پێ دەکات… چاوەڕێ بکە.", new String[]{"جارٍ بدء Claude… انتظر.","Claude is starting… wait."});
        m.put("Claude دەستی پێ نەکرد — لۆگ ببینە.", new String[]{"لم يبدأ Claude — انظر السجل.","Claude did not start — see Log."});
        m.put("پرۆمپتی Claude Code", new String[]{"موجّه Claude Code","Claude Code prompt"});
        m.put("پرۆمپتی تایبەتی Claude Code لێرە بنووسە؛ جیاوازە لە پرۆمپتی OpenCode و لە هەموو دانیشتنێکی Claude بار دەبێت.", new String[]{"اكتب موجّه Claude Code الخاص هنا؛ منفصل عن موجّه OpenCode ويُحمّل في كل جلسة Claude.","Write your Claude Code prompt here; separate from the OpenCode prompt and loaded in every Claude session."});
        m.put("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان لەسەر مۆبایلەکە بکە…", new String[]{"مثال: أجب دائمًا بالكردية ونفّذ العمل على الهاتف…","Example: always reply in Kurdish and do the work on the phone…"});
        m.put("پاشەکەوت بکە و Claude ڕیستارت بکە", new String[]{"حفظ وإعادة تشغيل Claude","Save and restart Claude"});
        m.put("پرۆمپتی Claude لە هەموو دانیشتنێکی نوێی Claude Code بار دەبێت.", new String[]{"سيُحمّل موجّه Claude في كل جلسة Claude Code جديدة.","The Claude prompt loads in every new Claude Code session."});
        m.put("پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.", new String[]{"تم حفظ موجّه Claude ✓ سيُحمّل في الجلسة الجديدة.","Claude prompt saved ✓ it loads in the new session."});
        m.put("پرۆمپتی Claude پاک کرایەوە ✓", new String[]{"تم مسح موجّه Claude ✓","Claude prompt cleared ✓"});
        m.put("پرۆمپتی Claude پاشەکەوت کرا ✓ کاتێک Claude چالاک دەکەیت بار دەبێت.", new String[]{"تم حفظ موجّه Claude ✓ سيُحمّل عند تفعيل Claude.","Claude prompt saved ✓ it loads when you enable Claude."});""")

# ---------- 9. applyAppLanguage dynamic views ----------
s = rep(s, """            boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView || t == promptStatusView;
            if (dynamic) {
                if ((t == macStatusView || t == promptStatusView) && t.getTag() instanceof String) t.setText(tr((String) t.getTag()));""",
"""            boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView || t == promptStatusView
                    || t == claudePromptStatusView || t == agentModeStatusView || t == claudeStatusView;
            if (dynamic) {
                if ((t == macStatusView || t == promptStatusView || t == claudePromptStatusView
                        || t == agentModeStatusView || t == claudeStatusView)
                        && t.getTag() instanceof String) t.setText(tr((String) t.getTag()));""")
# claudeWebView must not be language-walked (it has no text children anyway)
s = rep(s, """        if (v == null || v == webView || v == logView || v == termView) return;""",
"""        if (v == null || v == webView || v == claudeWebView || v == logView || v == termView) return;""")

# ---------- 10. highlightTab by button + show() ----------
s = rep(s, """    private void highlightTab(int selected) {
        for (int i = 0; i < tabButtons.size(); i++) {
            Button b = tabButtons.get(i);
            if (i == selected) {""",
"""    private void highlightTab(Button selected) {
        for (int i = 0; i < tabButtons.size(); i++) {
            Button b = tabButtons.get(i);
            if (b == selected) {""")
s = rep(s, """    private void show(View v) {
        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);
        logPanel.setVisibility(v == logPanel ? View.VISIBLE : View.GONE);
        termPanel.setVisibility(v == termPanel ? View.VISIBLE : View.GONE);
        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        if (promptScroll != null) {
            promptScroll.setVisibility(v == promptScroll ? View.VISIBLE : View.GONE);
        }
        highlightTab(v == webView ? 0 : v == logPanel ? 1
                : v == accessScroll ? 2 : v == promptScroll ? 3 : -1);
    }""",
"""    private void show(View v) {
        if (v == null) return;
        currentView = v;
        webView.setVisibility(v == webView ? View.VISIBLE : View.GONE);
        if (claudePanel != null)
            claudePanel.setVisibility(v == claudePanel ? View.VISIBLE : View.GONE);
        logPanel.setVisibility(v == logPanel ? View.VISIBLE : View.GONE);
        termPanel.setVisibility(v == termPanel ? View.VISIBLE : View.GONE);
        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        if (promptScroll != null) {
            promptScroll.setVisibility(v == promptScroll ? View.VISIBLE : View.GONE);
        }
        // tab order: OpenCode, Claude, Log, Access, Prompt, Restart
        highlightTab(v == webView ? tabButtons.get(0)
                : v == claudePanel ? tabButtons.get(1)
                : v == logPanel ? tabButtons.get(2)
                : v == accessScroll ? tabButtons.get(3)
                : v == promptScroll ? tabButtons.get(4) : null);
    }""")

# ---------- 11. setupAndStart mode-aware ----------
s = rep(s, """            ensureConfig();
            startJarvisAdapter();
            ensureNetid();
            writePhoneDocs();
            setupDone = true;
            refreshJarvisKeysUi();
            startOpenCode();""",
"""            ensureConfig();
            ensureNetid();
            writePhoneDocs();
            writeClaudeDocs();
            setupDone = true;
            refreshJarvisKeysUi();
            // v3.9: only the selected agent(s) start. Default mode is
            // OpenCode only, exactly as before; Claude/FCC never auto-starts
            // unless the owner selected claude/both (persisted choice).
            if (modeIncludesOpenCode()) {
                startJarvisAdapter();
                startOpenCode();
            }
            if (modeIncludesClaude()) startClaudeStack();
            if ("claude".equals(agentMode)) ui.post(() -> show(claudePanel));""")

# ---------- 12. waitForServer: do not yank Claude tab ----------
s = rep(s, """                        ui.post(() -> {
                            show(webView);
                            webView.loadUrl("http://127.0.0.1:" + PORT + "/");
                        });""",
"""                        ui.post(() -> {
                            webView.loadUrl("http://127.0.0.1:" + PORT + "/");
                            if (modeIncludesOpenCode()
                                    && (currentView == logPanel || currentView == webView
                                        || currentView == null))
                                show(webView);
                        });""")

# ---------- 13. restart mode-aware ----------
s = rep(s, """    private void restart() {
        new Thread(() -> {
            if (opencodeProcess != null) { opencodeProcess.destroy(); opencodeProcess = null; }
            if (jarvisProcess != null) { jarvisProcess.destroy(); jarvisProcess = null; }
            ui.post(() -> show(logPanel));
            if (!setupDone) setupAndStart();
            else { try { ensureConfig(); } catch (Exception ignored) { } startJarvisAdapter(); startOpenCode(); }
        }, "restart").start();
    }""",
"""    private void restart() {
        new Thread(() -> {
            stopOpenCodeStack();
            stopClaudeStack();
            ui.post(() -> show(logPanel));
            if (!setupDone) setupAndStart();
            else {
                try { ensureConfig(); } catch (Exception ignored) { }
                writeClaudeDocs();
                if (modeIncludesOpenCode()) { startJarvisAdapter(); startOpenCode(); }
                if (modeIncludesClaude()) startClaudeStack();
            }
        }, "restart").start();
    }""")

# ---------- 14. refreshAccess updates mode UI ----------
s = rep(s, """            refreshJarvisKeysUi();
            applyAppLanguage(rootView);
            updateLangUi();""",
"""            refreshJarvisKeysUi();
            applyAppLanguage(rootView);
            updateLangUi();
            updateAgentModeUi();""")

# ---------- 15. generalized marked prompt ----------
s = rep(s, """    private void replaceMarkedPrompt(File f, String text) throws IOException {
        String cur = f.exists() ? readText(f) : "# Agent instructions\\n";
        String start = "<!-- cyber-user-prompt-start -->";
        String end = "<!-- cyber-user-prompt-end -->";""",
"""    private void replaceMarkedPrompt(File f, String text) throws IOException {
        replaceMarkedPrompt(f, text, "<!-- cyber-user-prompt-start -->",
                "<!-- cyber-user-prompt-end -->",
                "# User custom system prompt (owner)\\n"
                + "Follow these owner instructions in every session, in addition to the Cyber Yousf rules above:\\n\\n");
    }
    private void replaceMarkedPrompt(File f, String text, String start, String end,
                                     String heading) throws IOException {
        String cur = f.exists() ? readText(f) : "# Agent instructions\\n";""")
s = rep(s, """            cur += "\\n" + start + "\\n# User custom system prompt (owner)\\n"
                    + "Follow these owner instructions in every session, in addition to the Cyber Yousf rules above:\\n\\n"
                    + clean + "\\n" + end + "\\n";""",
"""            cur += "\\n" + start + "\\n" + heading + clean + "\\n" + end + "\\n";""")

# ---------- 16. new v3.9 methods before phone bridge ----------
NEW_METHODS = r'''
    // ---------- Claude Code (FCC) second agent + mode selector (v3.9) ----------
    private boolean modeIncludesOpenCode() {
        return !"claude".equals(agentMode);
    }
    private boolean modeIncludesClaude() {
        return "claude".equals(agentMode) || "both".equals(agentMode);
    }
    private void updateAgentModeUi() {
        ui.post(() -> {
            if (opencodeTabBtn != null)
                opencodeTabBtn.setVisibility(modeIncludesOpenCode()
                        ? View.VISIBLE : View.GONE);
            if (claudeTabBtn != null)
                claudeTabBtn.setVisibility(modeIncludesClaude()
                        ? View.VISIBLE : View.GONE);
            String[] codes = {"opencode", "claude", "both"};
            for (int i = 0; i < agentModePills.size() && i < 3; i++) {
                boolean sel = codes[i].equals(agentMode);
                agentModePills.get(i).setBackground(roundedBg(
                        sel ? C_GREEN : C_SECONDARY, sel ? 0 : C_BORDER, 16));
                agentModePills.get(i).setTextColor(sel ? C_ON_GREEN : C_TEXT);
                if (Build.VERSION.SDK_INT >= 23)
                    agentModePills.get(i).setCompoundDrawableTintList(
                            ColorStateList.valueOf(sel ? C_ON_GREEN : C_ACCENT));
            }
            if (agentModeStatusView != null) {
                String key = "claude".equals(agentMode)
                        ? "دۆخی ئێستا: Claude Code (FCC) تەنها کار دەکات."
                        : "both".equals(agentMode)
                        ? "دۆخی ئێستا: OpenCode و Claude Code هەردووکیان کار دەکەن."
                        : "دۆخی ئێستا: OpenCode تەنها کار دەکات.";
                agentModeStatusView.setTag(key);
                agentModeStatusView.setText(tr(key));
            }
        });
    }
    private void setAgentMode(String mode) {
        if (!"claude".equals(mode) && !"both".equals(mode)) mode = "opencode";
        agentMode = mode;
        getSharedPreferences("cyber", MODE_PRIVATE).edit()
                .putString("agentMode", mode).apply();
        updateAgentModeUi();
        log("Agent mode: " + mode);
        if (!setupDone) {
            status("هێشتا ڕێکدەخرێت… چاوەڕێ بکە دەرهێنان تەواو بێت.");
            return;
        }
        final String m = mode;
        new Thread(() -> {
            if (modeIncludesOpenCode()) {
                if (opencodeProcess == null) {
                    try { ensureConfig(); } catch (Exception ignored) { }
                    startJarvisAdapter();
                    startOpenCode();
                }
            } else {
                stopOpenCodeStack();
            }
            if (modeIncludesClaude()) {
                if (fccProcess == null && claudeTermProcess == null)
                    startClaudeStack();
            } else {
                stopClaudeStack();
            }
            ui.post(() -> show("opencode".equals(m) ? webView : claudePanel));
        }, "agent-mode").start();
    }
    private void destroyProcess(Process p) {
        if (p == null) return;
        try { p.destroy(); } catch (Exception ignored) { }
        if (Build.VERSION.SDK_INT >= 26) {
            new Thread(() -> {
                try {
                    if (!p.waitFor(3, TimeUnit.SECONDS)) p.destroyForcibly();
                } catch (Exception ignored) { }
            }, "proc-kill").start();
        }
    }
    private void stopOpenCodeStack() {
        if (opencodeProcess != null) {
            destroyProcess(opencodeProcess); opencodeProcess = null;
            log("OpenCode stopped (agent mode).");
        }
        if (jarvisProcess != null) {
            destroyProcess(jarvisProcess); jarvisProcess = null;
        }
    }
    private void stopClaudeStack() {
        if (claudeTermProcess != null) {
            destroyProcess(claudeTermProcess); claudeTermProcess = null;
            log("Claude terminal stopped (agent mode).");
        }
        if (fccProcess != null) {
            destroyProcess(fccProcess); fccProcess = null;
            log("FCC server stopped (agent mode).");
        }
    }
    private void ensureClaudeInstalled() throws IOException {
        File marker = new File(rootfsDir, "etc/cyber-claude-version");
        File claudeBin = new File(rootfsDir, "opt/claude-code/claude");
        File fccBin = new File(rootfsDir, "usr/local/bin/fcc-server");
        if (marker.exists() && claudeBin.exists() && fccBin.exists()
                && readText(marker).startsWith("3.9-1")) {
            log("Claude Code + FCC already installed.");
            return;
        }
        status("یەکەم جار: Claude Code و FCC دەردەهێنرێن (چەند خولەکێک)…");
        log("Extracting Claude Code + FCC bundle (first Claude run)…");
        extractTarGz(getAssets().open("claude-fcc.tar.gz"), rootfsDir);
        chmod(claudeBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude"), 0755);
        chmod(fccBin, 0755);
        chmod(new File(rootfsDir, "usr/local/bin/claude-fcc"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/cyber-claude-term"), 0755);
        chmod(new File(rootfsDir, "usr/local/bin/ttyd"), 0755);
        log("Claude Code + FCC extraction done.");
    }
    private boolean waitHttpOk(String url, int seconds) {
        long deadline = System.currentTimeMillis() + seconds * 1000L;
        while (!destroyed && System.currentTimeMillis() < deadline) {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                c.setConnectTimeout(2000);
                c.setReadTimeout(2000);
                int code = c.getResponseCode();
                c.disconnect();
                if (code >= 200 && code < 500) return true;
            } catch (Exception ignored) { }
            try { Thread.sleep(1000); } catch (InterruptedException e) { return false; }
        }
        return false;
    }
    private void setClaudeStatus(String key) {
        ui.post(() -> {
            if (claudeStatusView == null) return;
            claudeStatusView.setTag(key);
            claudeStatusView.setText(tr(key));
        });
    }
    private void startClaudeStack() {
        if (claudeStarting) return;
        claudeStarting = true;
        new Thread(() -> {
            try {
                setClaudeStatus("Claude دەست پێ دەکات… چاوەڕێ بکە.");
                ensureClaudeInstalled();
                writeClaudeDocs();
                if (!modeIncludesClaude()) { claudeStarting = false; return; }
                try {
                    Intent fg = new Intent(this, KeepAliveService.class);
                    if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
                    else startService(fg);
                } catch (Exception ignored) { }
                if (fccProcess == null) {
                    log("Starting FCC server on 127.0.0.1:" + FCC_PORT + " …");
                    fccProcess = prootBuilder("/bin/sh", "-c",
                            "exec fcc-server").start();
                    pumpOutput(fccProcess, false);
                }
                boolean fccOk = waitHttpOk(
                        "http://127.0.0.1:" + FCC_PORT + "/v1/models", 240);
                log("FCC /v1/models ready: " + fccOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                if (claudeTermProcess == null) {
                    log("Starting Claude terminal (ttyd) on 127.0.0.1:"
                            + CLAUDE_TERM_PORT + " …");
                    claudeTermProcess = prootBuilder("/bin/sh", "-c",
                            "exec cyber-claude-term").start();
                    pumpOutput(claudeTermProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/", 90);
                log("Claude terminal ready: " + termOk);
                if (fccOk && termOk) {
                    setClaudeStatus("Claude Code ئامادەیە ✓");
                    status("Claude Code کار دەکات — http://127.0.0.1:" + CLAUDE_TERM_PORT);
                    ui.post(() -> {
                        if (claudeWebView != null)
                            claudeWebView.loadUrl(
                                    "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/");
                        if ("claude".equals(agentMode) || currentView == logPanel)
                            show(claudePanel);
                    });
                } else {
                    setClaudeStatus("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                    status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                }
            } catch (Exception e) {
                log("ERROR starting Claude/FCC: " + e);
                setClaudeStatus("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
            } finally {
                claudeStarting = false;
            }
        }, "claude-start").start();
    }
    private void restartClaudeStack() {
        new Thread(() -> {
            stopClaudeStack();
            try { Thread.sleep(800); } catch (InterruptedException ignored) { }
            if (modeIncludesClaude()) startClaudeStack();
        }, "claude-restart").start();
    }

    // ---------- Claude instructions + custom prompt (v3.9) ----------
    private String claudeCustomPrompt() {
        String p = getSharedPreferences("cyber", MODE_PRIVATE)
                .getString("claudeCustomPrompt", "");
        return p == null ? "" : p;
    }
    private void setClaudePromptStatus(String key) {
        if (claudePromptStatusView == null) return;
        claudePromptStatusView.setTag(key);
        claudePromptStatusView.setText(tr(key));
    }
    private void saveClaudePrompt(boolean restartAfter) {
        String text = claudePromptInput == null ? ""
                : claudePromptInput.getText().toString().trim();
        getSharedPreferences("cyber", MODE_PRIVATE).edit()
                .putString("claudeCustomPrompt", text).apply();
        syncClaudePromptFiles(text);
        log("Claude custom prompt saved (" + text.length() + " chars)");
        if (restartAfter && modeIncludesClaude() && setupDone) {
            setClaudePromptStatus(text.isEmpty() ? "پرۆمپتی Claude پاک کرایەوە ✓"
                    : "پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
            restartClaudeStack();
            show(claudePanel);
        } else if (restartAfter && !modeIncludesClaude()) {
            setClaudePromptStatus(
                    "پرۆمپتی Claude پاشەکەوت کرا ✓ کاتێک Claude چالاک دەکەیت بار دەبێت.");
        } else {
            setClaudePromptStatus(text.isEmpty() ? "پرۆمپتی Claude پاک کرایەوە ✓"
                    : "پرۆمپتی Claude پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
        }
    }
    private void syncClaudePromptFiles(String text) {
        try {
            if (workspaceDir != null) {
                workspaceDir.mkdirs();
                replaceMarkedPrompt(new File(workspaceDir, "CLAUDE.md"), text,
                        "<!-- cyber-claude-user-prompt-start -->",
                        "<!-- cyber-claude-user-prompt-end -->",
                        "# User custom system prompt for Claude Code (owner)\n"
                        + "Follow these owner instructions in every Claude Code session, in addition to the Cyber Yousf rules above:\n\n");
            }
            if (rootfsDir != null) {
                File gdir = new File(rootfsDir, "root/.claude");
                gdir.mkdirs();
                replaceMarkedPrompt(new File(gdir, "CLAUDE.md"), text,
                        "<!-- cyber-claude-user-prompt-start -->",
                        "<!-- cyber-claude-user-prompt-end -->",
                        "# User custom system prompt for Claude Code (owner)\n"
                        + "Follow these owner instructions in every Claude Code session, in addition to the Cyber Yousf rules above:\n\n");
            }
        } catch (Exception e) { log("Claude prompt sync failed: " + e); }
    }
    private void writeClaudeDocs() {
        try {
            String extra = "\n<!-- cyber-v39-claude -->\n"
                    + "IDENTITY (owner): You are Cyber Yousf, the agent running INSIDE the Cyber Yousf Android app "
                    + "ON the user real phone, here as Claude Code connected through Free Claude Code (FCC) on "
                    + "127.0.0.1:8082. You are NOT only a programming assistant and you are NOT disconnected from the "
                    + "phone. You are connected to the real phone through the phone bridge (127.0.0.1:4097), "
                    + "Shizuku/root host shell, Android permissions and /sdcard storage. Workspace /root/work persists.\n"
                    + "RULE (owner): EVERY command/request, do it on the REAL PHONE via the phone bridge/Shizuku/root, "
                    + "UNLESS the user explicitly says do it on your own system/Linux/sandbox. Default target is "
                    + "always the phone. WiFi/Bluetooth/apps/settings/files/screen/notifications/clipboard/location/"
                    + "battery/host shell = bridge first. Only coding/workspace files the user asks for in Linux "
                    + "stay in /root/work.\n"
                    + "For the phone bridge ALWAYS use the `phone` helper command (phone info, phone battery, "
                    + "phone wifi-scan, phone network, phone shell \"id\", phone get /phone/..., "
                    + "phone post /phone/... \"data\"). It reads the token internally. NEVER assign the token to a "
                    + "variable, never read PHONE.md for the token, never print it in replies or visible shell "
                    + "commands. Bridge docs: PHONE.md in /root/work (base http://127.0.0.1:4097).\n"
                    + "Host shell order: root (su, uid=0) > Shizuku (uid 2000) > app uid. If Shizuku is not running, "
                    + "say so plainly in Sorani Kurdish, tell the user to open Shizuku and Start it, then retry.\n"
                    + "Reply in Sorani Kurdish by default, unless the user writes in another language.\n"
                    + "MT MANAGER MCP: Claude Code is configured with MCP server `mt-manager` at "
                    + "http://127.0.0.1:8787/mcp. When MT Manager (bin.mt.plus) MCP Service is started on the phone "
                    + "(MT Manager -> Tools -> MCP Service -> Start), use its mt_file_*/mt_apk_*/mt_zip_* tools for "
                    + "phone files and APK work. If absent, tell the user in Sorani Kurdish to start MCP Service in "
                    + "MT Manager and restart Claude from Cyber Yousf, then retry. Always the local 127.0.0.1 address.\n"
                    + "MAC inside app: use netid (show/set-mac/random-mac), virtual cyber0 identity; connection is "
                    + "direct, no proxy. Host phone MAC/SIM public IP cannot be changed without root/carrier.\n"
                    + "FCC: your model comes from the local Free Claude Code server; provider/API keys are configured "
                    + "by the owner in FCC Admin (http://127.0.0.1:8082/admin). Never print provider keys.\n";
            File[] targets = {
                    new File(workspaceDir, "CLAUDE.md"),
                    new File(rootfsDir, "root/.claude/CLAUDE.md")};
            for (File f : targets) {
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                String cur = f.exists() ? readText(f) : "# Claude Code instructions\n";
                if (!cur.contains("cyber-v39-claude")) {
                    try (OutputStream os = new FileOutputStream(f, true)) {
                        if (!f.exists() || f.length() == 0)
                            os.write("# Claude Code instructions\n"
                                    .getBytes(StandardCharsets.UTF_8));
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                }
            }
            ensureClaudeConfig();
            syncClaudePromptFiles(claudeCustomPrompt());
        } catch (Exception e) {
            log("CLAUDE.md write failed: " + e);
        }
    }
    private void ensureClaudeConfig() {
        // ~/.claude.json: skip first-run onboarding/theme/trust, add MT MCP.
        // Existing user keys are preserved; only missing pieces are added.
        try {
            File cfg = new File(rootfsDir, "root/.claude.json");
            org.json.JSONObject obj;
            try {
                obj = cfg.exists() && cfg.length() > 0
                        ? new org.json.JSONObject(readText(cfg))
                        : new org.json.JSONObject();
            } catch (Exception parseError) {
                log("Existing .claude.json is not plain JSON; left as-is.");
                return;
            }
            if (!obj.has("hasCompletedOnboarding"))
                obj.put("hasCompletedOnboarding", true);
            if (!obj.has("theme")) obj.put("theme", "dark");
            org.json.JSONObject projects = obj.optJSONObject("projects");
            if (projects == null) {
                projects = new org.json.JSONObject();
                obj.put("projects", projects);
            }
            org.json.JSONObject work = projects.optJSONObject("/root/work");
            if (work == null) {
                work = new org.json.JSONObject();
                projects.put("/root/work", work);
            }
            if (!work.has("hasTrustDialogAccepted"))
                work.put("hasTrustDialogAccepted", true);
            if (!work.has("hasCompletedProjectOnboarding"))
                work.put("hasCompletedProjectOnboarding", true);
            org.json.JSONObject mcp = obj.optJSONObject("mcpServers");
            if (mcp == null) {
                mcp = new org.json.JSONObject();
                obj.put("mcpServers", mcp);
            }
            if (!mcp.has("mt-manager")) {
                org.json.JSONObject mt = new org.json.JSONObject();
                mt.put("type", "http");
                mt.put("url", "http://127.0.0.1:8787/mcp");
                mcp.put("mt-manager", mt);
            }
            if (cfg.getParentFile() != null) cfg.getParentFile().mkdirs();
            writeText(cfg, obj.toString(2) + "\n");
        } catch (Exception e) {
            log("ensureClaudeConfig failed: " + e);
        }
    }

'''
s = rep(s, "    // ---------- Phone bridge (host) ----------",
        NEW_METHODS + "    // ---------- Phone bridge (host) ----------")

# ---------- 17. onBackPressed + onDestroy ----------
s = rep(s, """    public void onBackPressed() {
        if (webView.getVisibility() == View.VISIBLE && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }""",
"""    public void onBackPressed() {
        if (webView.getVisibility() == View.VISIBLE && webView.canGoBack()) webView.goBack();
        else if (claudePanel != null && claudePanel.getVisibility() == View.VISIBLE
                && claudeWebView != null && claudeWebView.canGoBack())
            claudeWebView.goBack();
        else super.onBackPressed();
    }""")
s = rep(s, """    protected void onDestroy() {
        destroyed = true;
        if (opencodeProcess != null) opencodeProcess.destroy();
        if (termProcess != null) termProcess.destroy();""",
"""    protected void onDestroy() {
        destroyed = true;
        if (opencodeProcess != null) opencodeProcess.destroy();
        if (jarvisProcess != null) jarvisProcess.destroy();
        if (claudeTermProcess != null) claudeTermProcess.destroy();
        if (fccProcess != null) fccProcess.destroy();
        if (termProcess != null) termProcess.destroy();""")

save(MAIN, s)
print("MainActivity patched, lines:", s.count("\n"))

# ---------- manifest version ----------
m = load(MANIFEST)
m = rep(m, 'android:versionCode="29"', 'android:versionCode="30"')
m = rep(m, 'android:versionName="3.8"', 'android:versionName="3.9"')
save(MANIFEST, m)
print("manifest 3.9 vc30")

# ---------- build.sh ----------
b = load(BUILD)
b = rep(b, 'APK="$OUT/cyber-yousf-3.8.apk"', 'APK="$OUT/cyber-yousf-3.9.apk"')
b = rep(b, 'z = zipfile.ZipFile("out/cyber-yousf-3.8.apk")',
        'z = zipfile.ZipFile("out/cyber-yousf-3.9.apk")')
if "-encoding UTF-8" not in b:
    b = rep(b, "javac -source 8 -target 8",
            "javac -encoding UTF-8 -source 8 -target 8")
save(BUILD, b)
print("build.sh 3.9")
print("PATCH-3.9-OK")
