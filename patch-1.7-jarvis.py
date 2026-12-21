import pathlib, shutil
proj = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
p = proj / "app/src/com/yusf/opencodelinux/MainActivity.java"
s = p.read_text()
shutil.copy(p, str(p) + ".bak-1.7-prejarvis")

def rep(old, new, n=1):
    global s
    assert old in s, old[:120]
    s = s.replace(old, new, n)

rep("    private EditText virtIpInput, virtMacInput, proxyInput;",
    "    private EditText virtIpInput, virtMacInput, proxyInput, jarvisKeyInput;")
rep("    private Process opencodeProcess;",
    "    private Process opencodeProcess;\n    private Process jarvisProcess;")

# Access UI: Jarvis key field before netid label
old = """        TextView netidLabel = new TextView(this);"""
new = """        TextView jarvisLabel = new TextView(this);
        jarvisLabel.setText("=== Jarvis (gpt-6.1-sol / gpt-6-astra) ===\\n"
                + "Jarvis \\u062a\\u06d5\\u0646\\u0647\\u0627 Responses API \\u067e\\u0634\\u062a\\u06af\\u06cc\\u0631\\u06cc \\u062f\\u06d5\\u06a9\\u0627\\u062a\\u060c \\u0646\\u06d5\\u06a9 Chat Completions. "
                + "Cyber Yusf adapter\\u0640\\u06cc \\u0646\\u0627\\u0648\\u062e\\u06c6\\u06cc (127.0.0.1:4098) \\u062f\\u06d5\\u06af\\u06c6\\u0695\\u06ce\\u062a. "
                + "\\u06a9\\u0644\\u06cc\\u0644\\u06d5\\u06a9\\u06d5\\u062a \\u0644\\u06ce\\u0631\\u06d5 \\u062f\\u0627\\u0628\\u0646\\u06ce\\u060c \\u062f\\u0648\\u0627\\u06cc \\u067e\\u0627\\u0634\\u06d5\\u06a9\\u06d5\\u0648\\u062a\\u06a9\\u0631\\u062f\\u0646 \\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06d5\\u06a9\\u06d5 \\u0647\\u06d5\\u06b5\\u0628\\u0698\\u06ce\\u0631\\u06d5.");
        jarvisLabel.setTextColor(Color.rgb(180, 220, 255));
        jarvisLabel.setPadding(16, 16, 16, 4);
        accessCol.addView(jarvisLabel);
        jarvisKeyInput = accessField(accessCol, "Jarvis API key (sk-...)");
        jarvisKeyInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        accessButton(accessCol, "\\u06a9\\u0644\\u06cc\\u0644\\u06cc Jarvis \\u067e\\u0627\\u0634\\u06d5\\u06a9\\u06d5\\u0648\\u062a \\u0628\\u06a9\\u06d5", v -> {
            String k = jarvisKeyInput.getText().toString().trim();
            if (k.isEmpty()) { accessLog("Jarvis: \\u06a9\\u0644\\u06cc\\u0644\\u06d5\\u06a9\\u06d5 \\u0628\\u06d5\\u062a\\u0627\\u06b5\\u06d5."); return; }
            new Thread(() -> {
                try {
                    writeJarvisKey(k);
                    ensureConfig();
                    startJarvisAdapter();
                    accessLog("Jarvis: \\u06a9\\u0644\\u06cc\\u0644 \\u067e\\u0627\\u0634\\u06d5\\u06a9\\u06d5\\u0648\\u062a \\u06a9\\u0631\\u0627 (adapter 127.0.0.1:4098). "
                            + "\\u0626\\u06ce\\u0633\\u062a\\u0627 \\u0645\\u06c6\\u062f\\u06ce\\u0644\\u06cc gpt-6.1-sol \\u0647\\u06d5\\u06b5\\u0628\\u0698\\u06ce\\u0631\\u06d5.");
                    ui.post(() -> jarvisKeyInput.setText(""));
                } catch (Exception e) {
                    accessLog("Jarvis save failed: " + e);
                }
            }).start();
        });
        TextView netidLabel = new TextView(this);"""
rep(old, new)

# ensureConfig: add jarvis migration
rep("""        ensurePermissionAllow(new File(cfgDir, "opencode.jsonc"));""",
    """        ensureJarvisProvider(cfg);
        ensurePermissionAllow(new File(cfgDir, "opencode.jsonc"));""")

# setup: start adapter before opencode
rep("""            ensureConfig();
            ensureNetid();""",
    """            ensureConfig();
            startJarvisAdapter();
            ensureNetid();""")

# restart: restart adapter too
rep("""            if (opencodeProcess != null) { opencodeProcess.destroy(); opencodeProcess = null; }""",
    """            if (opencodeProcess != null) { opencodeProcess.destroy(); opencodeProcess = null; }
            if (jarvisProcess != null) { jarvisProcess.destroy(); jarvisProcess = null; }""")
rep("""            if (!setupDone) setupAndStart();
            else startOpenCode();""",
    """            if (!setupDone) setupAndStart();
            else { try { ensureConfig(); } catch (Exception ignored) { } startJarvisAdapter(); startOpenCode(); }""")

# helper methods before ensurePermissionAllow
helpers = r'''
    private File jarvisKeyFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/jarvis.key");
    }

    private void writeJarvisKey(String key) throws IOException {
        File f = jarvisKeyFile();
        f.getParentFile().mkdirs();
        writeText(f, key.trim() + "\n");
        chmod(f, 0600);
    }

    private boolean jarvisKeySet() {
        File f = jarvisKeyFile();
        return f.exists() && f.length() > 3;
    }

    // Jarvis only supports Responses API; OpenCode speaks Chat Completions.
    // Provider points at the in-app adapter (127.0.0.1:4098) which converts.
    // Existing direct jarvisai.to provider: key imported to private key file
    // (never logged), baseURL rewritten to adapter, placeholder in config.
    private void ensureJarvisProvider(File cfg) {
        try {
            if (!cfg.exists()) return;
            org.json.JSONObject obj = new org.json.JSONObject(readText(cfg));
            org.json.JSONObject providers = obj.optJSONObject("provider");
            if (providers == null) {
                providers = new org.json.JSONObject();
                obj.put("provider", providers);
            }
            org.json.JSONObject jarvis = null;
            java.util.Iterator<String> keys = providers.keys();
            while (keys.hasNext()) {
                String id = keys.next();
                org.json.JSONObject prov = providers.optJSONObject(id);
                if (prov == null) continue;
                org.json.JSONObject opts = prov.optJSONObject("options");
                String base = opts == null ? "" : opts.optString("baseURL", "");
                if ("jarvis".equals(id) || base.contains("jarvisai.to")
                        || base.contains("127.0.0.1:4098")) {
                    jarvis = prov;
                    if (opts != null) {
                        String k = opts.optString("apiKey", "").trim();
                        if (!k.isEmpty() && !"YOUR_API_KEY".equals(k)
                                && !"JARVIS_KEY_IN_ACCESS".equals(k)) {
                            writeJarvisKey(k);
                            log("Jarvis key imported from existing config to private storage.");
                        }
                    }
                }
            }
            if (jarvis == null) {
                jarvis = new org.json.JSONObject();
                providers.put("jarvis", jarvis);
            }
            jarvis.put("npm", "@ai-sdk/openai-compatible");
            jarvis.put("name", "Jarvis");
            org.json.JSONObject opts = jarvis.optJSONObject("options");
            if (opts == null) opts = new org.json.JSONObject();
            opts.put("baseURL", "http://127.0.0.1:4098/v1");
            opts.put("apiKey", "JARVIS_KEY_IN_ACCESS");
            jarvis.put("options", opts);
            org.json.JSONObject models = jarvis.optJSONObject("models");
            if (models == null) models = new org.json.JSONObject();
            if (!models.has("gpt-6.1-sol")) {
                models.put("gpt-6.1-sol", new org.json.JSONObject()
                        .put("name", "GPT-6.1 Sol (Jarvis)"));
            }
            if (!models.has("gpt-6-astra")) {
                models.put("gpt-6-astra", new org.json.JSONObject()
                        .put("name", "GPT-6 Astra (Jarvis)"));
            }
            jarvis.put("models", models);
            obj.put("permission", "allow");
            writeText(cfg, obj.toString(2) + "\n");
            log("Jarvis provider ready via adapter 127.0.0.1:4098 (key "
                    + (jarvisKeySet() ? "set" : "NOT set - Access tab") + ").");
        } catch (Exception e) {
            log("ensureJarvisProvider failed: " + e);
        }
    }

    private void startJarvisAdapter() {
        try {
            if (jarvisProcess != null) { jarvisProcess.destroy(); jarvisProcess = null; }
            File bin = new File(rootfsDir, "usr/local/bin/jarvis-adapter");
            bin.getParentFile().mkdirs();
            try (InputStream in = getAssets().open("jarvis-adapter.py");
                 OutputStream os = new FileOutputStream(bin)) {
                copy(in, os);
            }
            chmod(bin, 0755);
            jarvisProcess = prootBuilder("/bin/sh", "-c",
                    "if [ -n \"$CYBER_PROXY\" ] && command -v proxychains4 >/dev/null 2>&1; "
                    + "then exec env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy "
                    + "-u HTTP_PROXY -u HTTPS_PROXY proxychains4 -q python3 "
                    + "/usr/local/bin/jarvis-adapter; "
                    + "else exec python3 /usr/local/bin/jarvis-adapter; fi").start();
            pumpOutput(jarvisProcess, false);
            log("Jarvis adapter starting on 127.0.0.1:4098 (Responses conversion).");
        } catch (Exception e) {
            log("Jarvis adapter failed: " + e);
        }
    }

'''
rep("    private void ensurePermissionAllow(File cfg) {",
    helpers + "    private void ensurePermissionAllow(File cfg) {")

p.write_text(s)
print("patched", len(s))
