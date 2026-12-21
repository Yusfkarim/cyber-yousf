import io, re, sys
path = sys.argv[1] if len(sys.argv) > 1 else \
    "/data/muse-workspace/projects/opencode-linux-app/app/src/com/yusf/opencodelinux/MainActivity.java"
s = io.open(path, encoding="utf-8").read()
fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

chk("default mode opencode field", 'private String agentMode = "opencode"' in s)
chk("default pref opencode", '.getString("agentMode", "opencode")' in s)
chk("mode persisted", '.putString("agentMode", mode)' in s)
chk("setup: opencode only if includes", "if (modeIncludesOpenCode()) {\n                startJarvisAdapter();" in s)
chk("setup: claude only if includes", "if (modeIncludesClaude()) startClaudeStack();" in s)
chk("no unconditional startClaudeStack in setup",
    s.count("startClaudeStack()") >= 3 and "setupDone = true;\n            refreshJarvisKeysUi();\n            // v3.9" in s)
chk("switch stops opencode", "stopOpenCodeStack();" in s and "else {\n                stopOpenCodeStack();" in s)
chk("switch stops claude", "else {\n                stopClaudeStack();" in s)
chk("claude tab visibility by mode", "claudeTabBtn.setVisibility(modeIncludesClaude()" in s)
chk("opencode tab visibility by mode", "opencodeTabBtn.setVisibility(modeIncludesOpenCode()" in s)
chk("three mode pills", all(x in s for x in ['"OpenCode تەنها", "opencode"', '"Claude تەنها", "claude"', '"هەردووکیان", "both"']))
chk("fcc admin url", '"/admin"' in s and "FCC_PORT" in s)
chk("ttyd port 4099", "CLAUDE_TERM_PORT = 4099" in s)
chk("fcc port 8082", "FCC_PORT = 8082" in s)
chk("claude prompt separate pref key", '"claudeCustomPrompt"' in s and '"customPrompt"' in s)
chk("claude prompt markers", "cyber-claude-user-prompt-start" in s and "cyber-claude-user-prompt-end" in s)
chk("opencode prompt markers kept", "cyber-user-prompt-start" in s)
chk("claude prompt global CLAUDE.md", 'new File(gdir, "CLAUDE.md")' in s)
chk("claude prompt workspace CLAUDE.md", 'new File(workspaceDir, "CLAUDE.md")' in s)
chk("claude prompt save+restart", "saveClaudePrompt(true)" in s and "restartClaudeStack()" in s)
chk("claude docs phone rule", "cyber-v39-claude" in s and "127.0.0.1:4097" in s)
chk("claude mt mcp config", '"mt-manager"' in s and "8787/mcp" in s)
chk("extract asset only on claude install", 'getAssets().open("claude-fcc.tar.gz")' in s)
chk("autoaccept kept", "autoaccept.js" in s)
chk("prompt tab kept", "saveCustomPrompt" in s)
chk("brace balance delta like v3.8", s.count("{") - s.count("}") == 3)
print("RESULT", "ALL PASS" if not fails else f"FAILURES {fails}")
sys.exit(1 if fails else 0)
