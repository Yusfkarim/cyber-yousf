import pathlib, shutil
P = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
chat = P / "app/assets/claude-chat.py"
old = chat.read_text(encoding="utf-8")
new = pathlib.Path("/tmp/claude-chat-318.py").read_text(encoding="utf-8")
# splice the embedded font lines back in (unchanged from 3.17)
font_lines = [l for l in old.splitlines() if "data:font/woff2;base64," in l]
assert len(font_lines) == 2, len(font_lines)
assert "\nFONT1\n" in new and "\nFONT2\n" in new
new = new.replace("\nFONT1\n", "\n" + font_lines[0] + "\n")
new = new.replace("\nFONT2\n", "\n" + font_lines[1] + "\n")
assert "3.18" in new and "revbtn" in new and "stopbar" in new
shutil.copy(chat, str(chat) + ".bak-3.17")
chat.write_text(new, encoding="utf-8")
print("claude-chat.py", len(new.encode()))

man = P / "app/AndroidManifest.xml"
m = man.read_text(encoding="utf-8")
assert 'versionCode="38"' in m and 'versionName="3.17"' in m
shutil.copy(man, str(man) + ".bak-3.17")
man.write_text(m.replace('versionCode="38"', 'versionCode="39"')
                 .replace('versionName="3.17"', 'versionName="3.18"'),
               encoding="utf-8")
print("manifest 3.18/39")

b = P / "build.sh"
bs = b.read_text(encoding="utf-8")
assert "cyber-yousf-3.17.apk" in bs
shutil.copy(b, str(b) + ".bak-3.17")
b.write_text(bs.replace("cyber-yousf-3.17.apk", "cyber-yousf-3.18.apk")
               .replace("# v3.17: Claude/FCC bundle",
                        "# v3.18: Claude/FCC bundle"), encoding="utf-8")
print("build.sh 3.18")

ma = P / "app/src/com/yusf/opencodelinux/MainActivity.java"
java = ma.read_text(encoding="utf-8")
old_url = ('loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/",')
assert old_url in java
java = java.replace(old_url,
    'loadClaudeWhenReady("http://127.0.0.1:" + CLAUDE_CHAT_PORT + "/?lang=" + appLang,')
old_lang = """        applyAppLanguage(rootView);
        updateLangUi();
        refreshAccess();
    }"""
assert old_lang in java
java = java.replace(old_lang, """        applyAppLanguage(rootView);
        updateLangUi();
        refreshAccess();
        // v3.18: Claude chat dialogs (revert/stop) follow app language
        if (claudeWebView != null && claudeWebView.getUrl() != null
                && claudeWebView.getUrl().contains(":" + CLAUDE_CHAT_PORT))
            claudeWebView.loadUrl("http://127.0.0.1:" + CLAUDE_CHAT_PORT
                    + "/?lang=" + code);
    }""", 1)
shutil.copy(ma, str(ma) + ".bak-3.17")
ma.write_text(java, encoding="utf-8")
print("MainActivity lang param")
print("PATCH 3.18 OK")
