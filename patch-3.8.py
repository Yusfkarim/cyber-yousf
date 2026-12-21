import pathlib, shutil
base=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
java=base/'app/src/com/yusf/opencodelinux/MainActivity.java'
manifest=base/'app/AndroidManifest.xml'
build=base/'build.sh'
for p in [java,manifest,build]:
    shutil.copy2(p,str(p)+'.bak-3.7')
s=java.read_text(encoding='utf-8')
def rep(old,new):
    global s
    assert old in s, old[:120]
    s=s.replace(old,new,1)
rep('private EditText mtTokenInput;','private EditText mtTokenInput;\n    private ScrollView promptScroll;\n    private EditText promptInput;\n    private TextView promptStatusView;')
rep('bar.addView(barButton("\\u0695\\u06cc\\u0633\\u062a\\u0627\\u0631\\u062a", "ic_restart", v -> restart()));',
    'bar.addView(barButton("پرۆمپت", "ic_chat", v -> show(promptScroll)));\n        bar.addView(barButton("\\u0695\\u06cc\\u0633\\u062a\\u0627\\u0631\\u062a", "ic_restart", v -> restart()));')
prompt_ui=r'''
        // ---- Custom system prompt tab (v3.8) ----
        promptScroll = new ScrollView(this);
        promptScroll.setBackgroundColor(C_BG);
        promptScroll.setFillViewport(true);
        LinearLayout promptCol = new LinearLayout(this);
        promptCol.setOrientation(LinearLayout.VERTICAL);
        promptCol.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        promptCol.setPadding(dp(16), dp(18), dp(16), dp(28));
        LinearLayout promptCard = accessCard(promptCol, "ic_chat", "پرۆمپتی سیستەم");
        cardSubtitle(promptCard, "پرۆمپتەکەت لێرە بنووسە؛ پاشەکەوت دەکرێت و لە هەموو دانیشتنێکی OpenCode بار دەبێت.");
        promptInput = new EditText(this);
        promptInput.setHint("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان ڕاستەوخۆ بکە…");
        promptInput.setText(getSharedPreferences("cyber", MODE_PRIVATE).getString("customPrompt", ""));
        promptInput.setTextColor(C_TEXT);
        promptInput.setHintTextColor(C_MUTED);
        promptInput.setTextSize(15);
        promptInput.setGravity(Gravity.TOP);
        promptInput.setSingleLine(false);
        promptInput.setMinLines(12);
        promptInput.setPadding(dp(14), dp(12), dp(14), dp(12));
        promptInput.setBackground(roundedBg(C_INPUT, C_BORDER, 16));
        LinearLayout.LayoutParams promptLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(340));
        promptLp.topMargin = dp(14);
        promptInput.setLayoutParams(promptLp);
        promptCard.addView(promptInput);
        LinearLayout promptRow = new LinearLayout(this);
        promptRow.setOrientation(LinearLayout.HORIZONTAL);
        promptRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        LinearLayout.LayoutParams promptRowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        promptRowLp.topMargin = dp(12);
        promptRow.setLayoutParams(promptRowLp);
        Button promptSave = makeButton("پاشەکەوت بکە", true, v -> saveCustomPrompt(false));
        LinearLayout.LayoutParams psLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.2f);
        psLp.setMargins(dp(4), 0, dp(4), 0); promptSave.setLayoutParams(psLp);
        btnIcon(promptSave, "ic_check", 17, C_ON_GREEN); promptRow.addView(promptSave);
        Button promptClear = makeButton("پاک بکەرەوە", false, v -> { promptInput.setText(""); saveCustomPrompt(false); });
        LinearLayout.LayoutParams pcLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        pcLp.setMargins(dp(4), 0, dp(4), 0); promptClear.setLayoutParams(pcLp);
        btnIcon(promptClear, "ic_copy", 17, C_ACCENT); promptRow.addView(promptClear);
        promptCard.addView(promptRow);
        Button promptRestart = styledButton(promptCard, "پاشەکەوت بکە و OpenCode ڕیستارت بکە", false, v -> saveCustomPrompt(true));
        btnIcon(promptRestart, "ic_restart", 18, C_ACCENT);
        promptStatusView = new TextView(this);
        promptStatusView.setTag("پرۆمپتەکە لە هەموو دانیشتنێکی نوێدا بار دەبێت.");
        promptStatusView.setText(tr((String) promptStatusView.getTag()));
        promptStatusView.setTextColor(C_MUTED);
        promptStatusView.setTextSize(12.5f);
        promptStatusView.setPadding(0, dp(12), 0, 0);
        promptCard.addView(promptStatusView);
        promptScroll.addView(promptCol);
        promptScroll.setVisibility(View.GONE);
        frame.addView(promptScroll);

'''
rep('        accessScroll = new ScrollView(this);',prompt_ui+'        accessScroll = new ScrollView(this);')
# translations after restart entry
anchor='        m.put("\\u0695\\u06cc\\u0633\\u062a\\u0627\\u0631\\u062a", new String[]{"\\u0625\\u0639\\u0627\\u062f\\u0629 \\u0627\\u0644\\u062a\\u0634\\u063a\\u064a\\u0644","Restart"});'
trans=anchor+r'''
        m.put("پرۆمپت", new String[]{"الموجّه","Prompt"});
        m.put("پرۆمپتی سیستەم", new String[]{"موجّه النظام","System prompt"});
        m.put("پرۆمپتەکەت لێرە بنووسە؛ پاشەکەوت دەکرێت و لە هەموو دانیشتنێکی OpenCode بار دەبێت.", new String[]{"اكتب موجّهك هنا؛ سيُحفظ ويُحمّل في كل جلسة OpenCode.","Write your prompt here; it is saved and loaded in every OpenCode session."});
        m.put("بۆ نموونە: هەمیشە بە کوردی وەڵام بدەرەوە و کارەکان ڕاستەوخۆ بکە…", new String[]{"مثال: أجب دائمًا بالكردية ونفّذ العمل مباشرة…","Example: always reply in Kurdish and do the work directly…"});
        m.put("پاشەکەوت بکە", new String[]{"حفظ","Save"});
        m.put("پاک بکەرەوە", new String[]{"مسح","Clear"});
        m.put("پاشەکەوت بکە و OpenCode ڕیستارت بکە", new String[]{"حفظ وإعادة تشغيل OpenCode","Save and restart OpenCode"});
        m.put("پرۆمپتەکە لە هەموو دانیشتنێکی نوێدا بار دەبێت.", new String[]{"سيُحمّل الموجّه في كل جلسة جديدة.","The prompt loads in every new session."});
        m.put("پرۆمپتەکە پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.", new String[]{"تم حفظ الموجّه ✓ سيُحمّل في الجلسة الجديدة.","Prompt saved ✓ it loads in the new session."});
        m.put("پرۆمپتەکە پاک کرایەوە ✓", new String[]{"تم مسح الموجّه ✓","Prompt cleared ✓"});'''
rep(anchor,trans)
rep('boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView;',
    'boolean dynamic = t == statusView || t == accessView || t == shizukuStatusView || t == macStatusView || t == promptStatusView;')
rep('if (t == macStatusView && t.getTag() instanceof String) t.setText(tr((String) t.getTag()));',
    'if ((t == macStatusView || t == promptStatusView) && t.getTag() instanceof String) t.setText(tr((String) t.getTag()));')
rep('''        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        highlightTab(v == webView ? 0 : v == logPanel ? 1
                : v == accessScroll ? 2 : -1);''',
'''        if (accessScroll != null) {
            accessScroll.setVisibility(v == accessScroll ? View.VISIBLE : View.GONE);
        }
        if (promptScroll != null) {
            promptScroll.setVisibility(v == promptScroll ? View.VISIBLE : View.GONE);
        }
        highlightTab(v == webView ? 0 : v == logPanel ? 1
                : v == accessScroll ? 2 : v == promptScroll ? 3 : -1);''')
methods=r'''
    // ---------- Custom user system prompt (v3.8) ----------
    private String customPrompt() {
        String p = getSharedPreferences("cyber", MODE_PRIVATE).getString("customPrompt", "");
        return p == null ? "" : p;
    }
    private void setPromptStatus(String key) {
        if (promptStatusView == null) return;
        promptStatusView.setTag(key);
        promptStatusView.setText(tr(key));
    }
    private void saveCustomPrompt(boolean restartAfter) {
        String text = promptInput == null ? "" : promptInput.getText().toString().trim();
        getSharedPreferences("cyber", MODE_PRIVATE).edit().putString("customPrompt", text).apply();
        syncCustomPromptFiles(text);
        setPromptStatus(text.isEmpty() ? "پرۆمپتەکە پاک کرایەوە ✓"
                : "پرۆمپتەکە پاشەکەوت کرا ✓ لە دانیشتنی نوێدا بار دەبێت.");
        log("Custom system prompt saved (" + text.length() + " chars)");
        if (restartAfter) restart();
    }
    private void syncCustomPromptFiles(String text) {
        try {
            if (workspaceDir != null) {
                workspaceDir.mkdirs();
                replaceMarkedPrompt(new File(workspaceDir, "AGENTS.md"), text);
            }
            if (rootfsDir != null) {
                File gdir = new File(rootfsDir, "root/.config/opencode");
                gdir.mkdirs();
                replaceMarkedPrompt(new File(gdir, "AGENTS.md"), text);
            }
        } catch (Exception e) { log("Custom prompt sync failed: " + e); }
    }
    private void replaceMarkedPrompt(File f, String text) throws IOException {
        String cur = f.exists() ? readText(f) : "# Agent instructions\n";
        String start = "<!-- cyber-user-prompt-start -->";
        String end = "<!-- cyber-user-prompt-end -->";
        int a = cur.indexOf(start), b = cur.indexOf(end);
        if (a >= 0 && b > a) cur = cur.substring(0, a) + cur.substring(b + end.length());
        cur = cur.trim() + "\n";
        if (text != null && !text.trim().isEmpty()) {
            String clean = text.trim().replace(start, "").replace(end, "");
            cur += "\n" + start + "\n# User custom system prompt (owner)\n"
                    + "Follow these owner instructions in every session, in addition to the Cyber Yousf rules above:\n\n"
                    + clean + "\n" + end + "\n";
        }
        if (f.getParentFile() != null) f.getParentFile().mkdirs();
        writeText(f, cur);
    }

'''
rep('    private void writePhoneDocs() {',methods+'    private void writePhoneDocs() {')
rep('''            } catch (Exception ignored) { }
        } catch (Exception e) {
            log("PHONE.md write failed: " + e);''',
'''            } catch (Exception ignored) { }
            syncCustomPromptFiles(customPrompt());
        } catch (Exception e) {
            log("PHONE.md write failed: " + e);''')
java.write_text(s,encoding='utf-8')
m=manifest.read_text(); m=m.replace('android:versionCode="28"','android:versionCode="29"').replace('android:versionName="3.7"','android:versionName="3.8"'); manifest.write_text(m)
b=build.read_text(); b=b.replace('cyber-yousf-3.7.apk','cyber-yousf-3.8.apk'); build.write_text(b)
print('patched 3.8 prompt')
