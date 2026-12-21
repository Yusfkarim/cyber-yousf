#!/usr/bin/env python3
"""Marker test: Claude prompt applied as system prompt on all paths,
OpenCode prompt separate, clear removes. Run in project root on Fly."""
import importlib.util, io, os, tempfile

tmp = tempfile.mkdtemp(prefix="cyber323-")
os.environ["CYBER_CHAT_WORK"] = tmp
os.environ["CYBER_CHAT_STATE"] = os.path.join(tmp, "state.json")

MARK_C = "MARKER-CLAUDE-323-XYZ"
MARK_O = "MARKER-OPENCODE-323-XYZ"

claude_md = ("# Cyber Yousf rules\nbuilt-in phone instructions\n\n"
             "<!-- cyber-claude-user-prompt-start -->\n"
             "# User custom system prompt for Claude Code (owner)\n"
             "Follow these owner instructions:\n\n" + MARK_C + "\n"
             "<!-- cyber-claude-user-prompt-end -->\n")
agents_md = ("# Agent instructions\nbuilt-in\n\n"
             "<!-- cyber-user-prompt-start -->\n" + MARK_O + "\n"
             "<!-- cyber-user-prompt-end -->\n")
io.open(os.path.join(tmp, "CLAUDE.md"), "w", encoding="utf-8").write(claude_md)
io.open(os.path.join(tmp, "AGENTS.md"), "w", encoding="utf-8").write(agents_md)

spec = importlib.util.spec_from_file_location(
    "cc", "app/assets/claude-chat.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

fails = []
def chk(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

up = cc.claude_user_prompt()
chk("claude_user_prompt extracts marker", MARK_C in up)
chk("claude_user_prompt has no OpenCode marker", MARK_O not in up)
chk("custom_system contains Claude marker", MARK_C in cc.custom_system())
chk("custom_system has no OpenCode marker", MARK_O not in cc.custom_system())
chk("claude_system_prompt (bridge) contains Claude marker",
    MARK_C in cc.claude_system_prompt())
chk("bridge system has no OpenCode marker",
    MARK_O not in cc.claude_system_prompt())

src = io.open("app/assets/claude-chat.py", encoding="utf-8").read()
chk("FCC/CLI cmd uses --append-system-prompt",
    '"--append-system-prompt", user_sys' in src)
chk("bridge body system set from claude_system_prompt",
    'body["system"] = sys_prompt' in src)

ma = io.open("app/src/com/yusf/opencodelinux/MainActivity.java",
             encoding="utf-8").read()
chk("OpenCode prompt -> AGENTS.md marked block",
    "cyber-user-prompt-start" in ma and '"AGENTS.md"' in ma)
chk("Claude prompt -> CLAUDE.md marked block",
    "cyber-claude-user-prompt-start" in ma and '"CLAUDE.md"' in ma)
chk("separate prefs keys preserved",
    '"customPrompt"' in ma and '"claudeCustomPrompt"' in ma)
chk("segment tabs present", "promptSeg" in ma)
chk("copy buttons both sections",
    ma.count("copyPrompt(promptInput") == 1
    and ma.count("copyPrompt(claudePromptInput") == 1)
chk("field scroll both", ma.count("enableFieldScroll(") >= 3)
chk("compact tab bar icon-top", "btnIconTop(b, icon, 15" in ma
    and "0, dp(38), weight" in ma)
chk("Claude palette clay", "Color.rgb(217, 119, 87)" in ma)
chk("old violet gone", "Color.rgb(129, 92, 246)" not in ma)
chk("sessions panel present", "sesspanel" in src)
chk("warm CSS bg", "#171412" in src and "#0f0f0f" not in src)

# clear removes marker
io.open(os.path.join(tmp, "CLAUDE.md"), "w", encoding="utf-8").write(
    "# Cyber Yousf rules\nbuilt-in only\n")
chk("clear removes Claude marker", cc.claude_user_prompt() == ""
    and MARK_C not in cc.custom_system())

print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
