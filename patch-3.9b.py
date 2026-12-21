import io
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
# 1) wrapper in stage: drop --dangerously-skip-permissions (settings defaultMode instead)
w = PROJ + "/work/claude39/stage/usr/local/bin/claude-fcc"
s = io.open(w, encoding="utf-8").read()
assert "--dangerously-skip-permissions" in s
s = s.replace("/opt/claude-code/claude --dangerously-skip-permissions \"$@\"",
              "/opt/claude-code/claude \"$@\"")
io.open(w, "w", encoding="utf-8").write(s)
print("wrapper updated")
# 2) MainActivity ensureClaudeConfig: also merge ~/.claude/settings.json
MAIN = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
s = io.open(MAIN, encoding="utf-8").read()
old = """            if (cfg.getParentFile() != null) cfg.getParentFile().mkdirs();
            writeText(cfg, obj.toString(2) + "\\n");"""
new = """            if (cfg.getParentFile() != null) cfg.getParentFile().mkdirs();
            writeText(cfg, obj.toString(2) + "\\n");
            // ~/.claude/settings.json: auto-accept (bypassPermissions)
            // without the first-run warning dialog. Existing keys preserved.
            File scfg = new File(rootfsDir, "root/.claude/settings.json");
            org.json.JSONObject sobj;
            try {
                sobj = scfg.exists() && scfg.length() > 0
                        ? new org.json.JSONObject(readText(scfg))
                        : new org.json.JSONObject();
            } catch (Exception parseError) {
                log("Existing .claude/settings.json is not plain JSON; left as-is.");
                return;
            }
            org.json.JSONObject perms = sobj.optJSONObject("permissions");
            if (perms == null) {
                perms = new org.json.JSONObject();
                sobj.put("permissions", perms);
            }
            if (!perms.has("defaultMode"))
                perms.put("defaultMode", "bypassPermissions");
            if (!sobj.has("skipDangerousModePermissionPrompt"))
                sobj.put("skipDangerousModePermissionPrompt", true);
            if (scfg.getParentFile() != null) scfg.getParentFile().mkdirs();
            writeText(scfg, sobj.toString(2) + "\\n");"""
assert old in s
s = s.replace(old, new, 1)
io.open(MAIN, "w", encoding="utf-8").write(s)
print("MainActivity settings merge added")
print("PATCH-3.9B-OK")
