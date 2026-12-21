#!/usr/bin/env python3
import io, os, shutil
ROOT = "/data/muse-workspace/projects/opencode-linux-app"
os.chdir(ROOT)
p = "app/src/com/yusf/opencodelinux/MainActivity.java"
if not os.path.exists(p + ".bak-3.26"):
    shutil.copy2(p, p + ".bak-3.26")
s = io.open(p, encoding="utf-8").read()

anchor = '        btnIcon(provAccessBtn, "ic_sliders", 18, C_ACCENT);'
assert anchor in s
toggle = anchor + '''
        // v3.27 auto-continue toggle (default on): on a limit the app
        // stops, names the limit, opens a new seeded session and says
        // ready - it never auto-sends a message.
        final Button acBtn = styledButton(modeCard, "", false, null);
        btnIcon(acBtn, "ic_pulse", 18, C_ACCENT);
        Runnable acRefresh = () -> {
            boolean on = getSharedPreferences("cyber", MODE_PRIVATE)
                    .getBoolean("autoContinue", true);
            acBtn.setText(tr("بەردەوامبوونی خۆکار لە سنوور: ")
                    + (on ? tr("چالاکە") : tr("ناچالاکە")));
        };
        acBtn.setOnClickListener(v -> {
            boolean on = !getSharedPreferences("cyber", MODE_PRIVATE)
                    .getBoolean("autoContinue", true);
            getSharedPreferences("cyber", MODE_PRIVATE).edit()
                    .putBoolean("autoContinue", on).apply();
            syncAutoContinueFile(on);
            acRefresh.run();
        });
        acRefresh.run();
        syncAutoContinueFile(getSharedPreferences("cyber", MODE_PRIVATE)
                .getBoolean("autoContinue", true));
        cardSubtitle(modeCard, "کاتێک جلسەیەک دەگاتە سنوور، دەوەستێت و جلسەیەکی نوێ بە هەمان زانیاری دروست دەکات و دەڵێت ئامادەم — هیچ نامەیەک بە خۆکارانە نانێردرێت.");'''
s = s.replace(anchor, toggle, 1)

helper_anchor = "    private String customPrompt() {"
assert helper_anchor in s
helper = '''    private void syncAutoContinueFile(boolean on) {
        try {
            if (rootfsDir == null) return;
            File f = new File(rootfsDir, "root/.claude-auto-continue");
            if (f.getParentFile() != null) f.getParentFile().mkdirs();
            writeText(f, on ? "1" : "0");
        } catch (Exception e) { log("auto-continue sync failed: " + e); }
    }

'''
s = s.replace(helper_anchor, helper + helper_anchor, 1)
io.open(p, "w", encoding="utf-8").write(s)
print("patched java")
