import io, re
PROJ = "/data/muse-workspace/projects/opencode-linux-app"
MAIN = PROJ + "/app/src/com/yusf/opencodelinux/MainActivity.java"
s = io.open(MAIN, encoding="utf-8").read()

NEW = r'''    private void setClaudeStatusRaw(String text) {
        ui.post(() -> {
            if (claudeStatusView == null) return;
            claudeStatusView.setTag(text);
            claudeStatusView.setText(text);
        });
    }
    private boolean httpOkOnce(String url, int timeoutMs) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            int code = c.getResponseCode();
            c.disconnect();
            return code >= 200 && code < 500;
        } catch (Exception e) {
            return false;
        }
    }
    private Integer processExit(Process p) {
        if (p == null) return -1;
        try {
            return p.exitValue();
        } catch (IllegalThreadStateException e) {
            return null;
        }
    }

    // ---------- v3.11: FCC auto-config from the stored Jarvis pool ----------
    // Writes/merges ~/.fcc/.env (FCC managed config, schema 2) on the
    // device only. Keys come from the private Jarvis pool file, are never
    // logged and never baked into the APK. Existing FCC Admin settings are
    // preserved: other lines/providers stay, and MODEL is only changed when
    // it has no working provider behind it.
    private String fccJarvisProviderId() {
        try {
            java.security.MessageDigest md =
                    java.security.MessageDigest.getInstance("MD5");
            byte[] d = md.digest("cyber-yusf-jarvis-v1"
                    .getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder("custom_");
            for (byte x : d) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (Exception e) {
            return "custom_00000000000000000000000000000001";
        }
    }
    private static String dotenvUnquote(String v) {
        if (v == null) return "";
        v = v.trim();
        if (v.length() >= 2 && v.startsWith("\"") && v.endsWith("\"")) {
            return v.substring(1, v.length() - 1)
                    .replace("\\\"", "\"").replace("\\\\", "\\");
        }
        if (v.length() >= 2 && v.startsWith("'") && v.endsWith("'"))
            return v.substring(1, v.length() - 1);
        return v;
    }
    private static String dotenvQuote(String v) {
        return "\"" + v.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
    private boolean ensureFccJarvisConfig() {
        java.util.List<String> pool = readJarvisKeys();
        if (pool.isEmpty()) {
            log("FCC auto-config: Jarvis pool is empty, nothing written. "
                    + "Add a provider/key in FCC Admin.");
            return false;
        }
        try {
            int active = jarvisActiveIndex(pool);
            java.util.List<String> ordered = new ArrayList<>();
            ordered.add(pool.get(active));
            for (int i = 0; i < pool.size(); i++)
                if (i != active) ordered.add(pool.get(i));
            File dir = new File(rootfsDir, "root/.fcc");
            dir.mkdirs();
            File envFile = new File(dir, ".env");
            String existing = envFile.exists() ? readText(envFile) : "";
            java.util.Map<String, String> values =
                    new java.util.LinkedHashMap<>();
            java.util.List<String> lines = new ArrayList<>();
            for (String line : existing.split("\n", -1)) {
                lines.add(line);
                java.util.regex.Matcher mm = java.util.regex.Pattern
                        .compile("^\\s*(?:export\\s+)?([A-Za-z_][A-Za-z0-9_]*)\\s*=(.*)$")
                        .matcher(line);
                if (mm.matches())
                    values.put(mm.group(1), dotenvUnquote(mm.group(2)));
            }
            org.json.JSONArray providers = new org.json.JSONArray();
            String rawProviders = values.get("FCC_CUSTOM_PROVIDERS");
            if (rawProviders != null && !rawProviders.trim().isEmpty()) {
                try {
                    providers = new org.json.JSONArray(rawProviders);
                } catch (Exception parseError) {
                    log("FCC auto-config: existing FCC_CUSTOM_PROVIDERS "
                            + "is not valid JSON; leaving config untouched.");
                    return true;
                }
            }
            org.json.JSONObject jarvis = null;
            for (int i = 0; i < providers.length(); i++) {
                org.json.JSONObject p = providers.optJSONObject(i);
                if (p == null) continue;
                if (p.optString("base_url").contains("jarvisai.to")
                        || fccJarvisProviderId().equals(p.optString("provider_id"))
                        || "Jarvis".equals(p.optString("display_name"))) {
                    jarvis = p;
                    break;
                }
            }
            String jarvisId = fccJarvisProviderId();
            if (jarvis == null) {
                jarvis = new org.json.JSONObject();
                providers.put(jarvis);
            } else if (jarvis.optString("provider_id")
                    .matches("custom_[0-9a-f]{32}")) {
                jarvisId = jarvis.optString("provider_id");
            }
            jarvis.put("provider_id", jarvisId);
            jarvis.put("display_name", "Jarvis");
            jarvis.put("base_url", "https://jarvisai.to/v1");
            org.json.JSONArray keys = new org.json.JSONArray();
            for (String k : ordered) keys.put(k);
            jarvis.put("api_keys", keys);
            jarvis.put("api_format", "openai_responses");
            jarvis.put("reasoning_format", "provider_default");
            org.json.JSONArray models = new org.json.JSONArray();
            models.put("gpt-6.1-sol");
            models.put("gpt-6-astra");
            models.put("gpt-6.3-astra");
            jarvis.put("model_ids", models);
            // MODEL: keep the owner's choice when a working provider is
            // behind it; otherwise point it at Jarvis gpt-6.1-sol.
            String model = values.get("MODEL");
            boolean keepModel = false;
            if (model != null && !model.trim().isEmpty()
                    && !model.startsWith("nvidia_nim/")) {
                String prefix = model.split("/", 2)[0];
                if (prefix.equals(jarvisId)) {
                    keepModel = model.contains("/")
                            && model.split("/", 2)[1].trim().length() > 0;
                } else {
                    for (int i = 0; i < providers.length(); i++) {
                        org.json.JSONObject p = providers.optJSONObject(i);
                        if (p != null && prefix.equals(p.optString("provider_id"))
                                && p.optJSONArray("api_keys") != null
                                && p.optJSONArray("api_keys").length() > 0)
                            keepModel = true;
                    }
                    if (!keepModel) {
                        for (java.util.Map.Entry<String, String> e
                                : values.entrySet()) {
                            String k = e.getKey();
                            if ((k.endsWith("_API_KEY")
                                    || k.endsWith("_API_KEYS"))
                                    && e.getValue() != null
                                    && !e.getValue().trim().isEmpty())
                                keepModel = true;
                        }
                    }
                }
            }
            if (!keepModel) model = jarvisId + "/gpt-6.1-sol";
            java.util.Map<String, String> updates =
                    new java.util.LinkedHashMap<>();
            updates.put("FCC_CONFIG_SCHEMA", "2");
            updates.put("FCC_CUSTOM_PROVIDERS", providers.toString());
            updates.put("MODEL", model);
            java.util.Set<String> done = new java.util.HashSet<>();
            StringBuilder out = new StringBuilder();
            for (String line : lines) {
                java.util.regex.Matcher mm = java.util.regex.Pattern
                        .compile("^\\s*(?:export\\s+)?([A-Za-z_][A-Za-z0-9_]*)\\s*=.*$")
                        .matcher(line);
                if (mm.matches() && updates.containsKey(mm.group(1))) {
                    if (!done.contains(mm.group(1))) {
                        out.append(mm.group(1)).append("=")
                                .append(dotenvQuote(updates.get(mm.group(1))))
                                .append("\n");
                        done.add(mm.group(1));
                    }
                } else if (!line.trim().isEmpty()) {
                    out.append(line).append("\n");
                }
            }
            for (java.util.Map.Entry<String, String> e : updates.entrySet()) {
                if (!done.contains(e.getKey()))
                    out.append(e.getKey()).append("=")
                            .append(dotenvQuote(e.getValue())).append("\n");
            }
            writeText(envFile, out.toString());
            chmod(envFile, 0600);
            log("FCC auto-config: Jarvis provider ready in ~/.fcc/.env "
                    + "(pool keys: " + ordered.size() + ", model: "
                    + model + ").");
            return true;
        } catch (Exception e) {
            log("FCC auto-config failed: " + e);
            return false;
        }
    }

    // ---------- v3.11: FCC supervisor ----------
    // FCC on a phone under proot can take minutes to import Python, and
    // Android may kill it (memory). Never leave a dead FCC behind Claude:
    // watch the process + /v1/models health, restart with backoff, and
    // always show the real state in the Claude panel status line.
    private void startFccSupervisor() {
        if (fccSupervisorRunning) return;
        fccSupervisorRunning = true;
        final int gen = ++fccGen;
        new Thread(() -> {
            int attempt = 0;
            int deaths = 0;
            try {
                while (!destroyed && gen == fccGen && modeIncludesClaude()) {
                    attempt++;
                    boolean hasKeys = ensureFccJarvisConfig();
                    if (!hasKeys)
                        setClaudeStatusRaw("Jarvis کلیلی نییە — لە FCC Admin "
                                + "provider و کلیلی API دابنێ، یان کلیلی Jarvis "
                                + "زیاد بکە و Restart دابگرە.");
                    log("FCC supervisor: starting FCC (attempt " + attempt
                            + ") on 127.0.0.1:" + FCC_PORT);
                    setClaudeStatusRaw("FCC دەست پێ دەکات… (هەوڵی " + attempt
                            + ") چاوەڕێ بکە، لەسەر مۆبایل چەند خولەکێک دەخایەنێت.");
                    Process p = null;
                    try {
                        p = prootBuilder("/bin/sh", "-c",
                                "exec fcc-server").start();
                        fccProcess = p;
                        pumpOutput(p, false);
                    } catch (Exception e) {
                        log("FCC supervisor: spawn failed: " + e);
                    }
                    long startMs = System.currentTimeMillis();
                    boolean ready = false;
                    int healthFails = 0;
                    long lastHealth = 0;
                    long lastStatus = 0;
                    Integer exit = null;
                    while (!destroyed && gen == fccGen
                            && modeIncludesClaude()) {
                        if (p == null) break;
                        exit = processExit(p);
                        if (exit != null) break;
                        long now = System.currentTimeMillis();
                        if (now - lastHealth >= 2000) {
                            lastHealth = now;
                            boolean ok = httpOkOnce("http://127.0.0.1:"
                                    + FCC_PORT + "/v1/models", 1500);
                            if (ok) {
                                healthFails = 0;
                                if (!ready) {
                                    ready = true;
                                    fccReady = true;
                                    long secs = (now - startMs) / 1000;
                                    log("FCC ready after " + secs
                                            + "s (attempt " + attempt + ").");
                                    setClaudeStatusRaw(hasKeys
                                            ? "Claude Code ئامادەیە ✓ Jarvis "
                                                    + "gpt-6.1-sol — بپرسە."
                                            : "FCC ئامادەیە ✓ بەڵام Jarvis کلیلی "
                                                    + "نییە — لە FCC Admin دایبنێ.");
                                    status("Claude Code کار دەکات — http://127.0.0.1:"
                                            + CLAUDE_TERM_PORT);
                                }
                            } else if (ready) {
                                healthFails++;
                                if (healthFails >= 15) {
                                    log("FCC supervisor: health lost for "
                                            + "30s, restarting FCC.");
                                    destroyProcess(p);
                                    exit = -2;
                                    break;
                                }
                            }
                        }
                        if (!ready && now - lastStatus >= 5000) {
                            lastStatus = now;
                            long secs = (now - startMs) / 1000;
                            setClaudeStatusRaw("FCC دەست پێ دەکات… (" + secs
                                    + "s، هەوڵی " + attempt + ") چاوەڕێ بکە.");
                        }
                        try { Thread.sleep(500); }
                        catch (InterruptedException e) { return; }
                    }
                    fccReady = false;
                    if (gen != fccGen || !modeIncludesClaude() || destroyed)
                        break;
                    deaths++;
                    long upSecs = (System.currentTimeMillis() - startMs) / 1000;
                    String reason = exit == null ? "stopped"
                            : exit == -2 ? "health check failed"
                            : "exit code " + exit;
                    log("FCC supervisor: FCC died (" + reason + ", up "
                            + upSecs + "s, death " + deaths + "/12).");
                    if (deaths >= 12) {
                        setClaudeStatusRaw("FCC دەستی پێ نەکرد — " + reason
                                + ". لۆگ ببینە، پاشان Restart دابگرە.");
                        status("FCC دەستی پێ نەکرد — لۆگ ببینە.");
                        break;
                    }
                    int backoff = Math.min(60, 2 << Math.min(deaths - 1, 5));
                    setClaudeStatusRaw("FCC وەستا (" + reason + ") — دووبارە "
                            + "دەست پێ دەکاتەوە لە " + backoff + "s…");
                    long until = System.currentTimeMillis() + backoff * 1000L;
                    while (System.currentTimeMillis() < until
                            && gen == fccGen && modeIncludesClaude()
                            && !destroyed) {
                        try { Thread.sleep(500); }
                        catch (InterruptedException e) { return; }
                    }
                }
            } finally {
                if (gen == fccGen) fccSupervisorRunning = false;
            }
        }, "fcc-supervisor").start();
    }

    private void startClaudeStack() {
        if (!modeIncludesClaude()) {
            log("Claude not started: agent mode is " + agentMode);
            return;
        }
        if (fccSupervisorRunning && claudeTermProcess != null
                && processExit(claudeTermProcess) == null) {
            ui.post(() -> loadClaudeWhenReady(
                    "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                    CLAUDE_TERM_PORT, "/",
                    "Claude دەست پێ دەکات… چاوەڕێ بکە."));
            return;
        }
        if (claudeStarting) return;
        claudeStarting = true;
        new Thread(() -> {
            try {
                setClaudeStatusRaw("Claude دەست پێ دەکات… چاوەڕێ بکە.");
                ui.post(() -> {
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_TERM_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                CLAUDE_TERM_PORT, "/",
                                "Claude دەست پێ دەکات… چاوەڕێ بکە.");
                });
                ensureClaudeInstalled();
                writeClaudeDocs();
                if (!modeIncludesClaude()) { claudeStarting = false; return; }
                try {
                    Intent fg = new Intent(this, KeepAliveService.class);
                    if (Build.VERSION.SDK_INT >= 26) startForegroundService(fg);
                    else startService(fg);
                } catch (Exception ignored) { }
                // v3.11: FCC under a supervisor (auto-config + restart);
                // ttyd starts immediately and claude-fcc itself waits for
                // FCC health before launching Claude, so no ECONNREFUSED.
                startFccSupervisor();
                if (claudeTermProcess == null
                        || processExit(claudeTermProcess) != null) {
                    log("Starting Claude terminal (ttyd) on 127.0.0.1:"
                            + CLAUDE_TERM_PORT + " …");
                    claudeTermProcess = prootBuilder("/bin/sh", "-c",
                            "exec cyber-claude-term").start();
                    pumpOutput(claudeTermProcess, false);
                }
                boolean termOk = waitHttpOk(
                        "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/", 90);
                log("Claude terminal ready: " + termOk);
                if (!modeIncludesClaude()) {
                    stopClaudeStack(); claudeStarting = false; return;
                }
                ui.post(() -> {
                    if (claudePendingUrl == null
                            || claudePendingUrl.contains(
                                    ":" + CLAUDE_TERM_PORT))
                        loadClaudeWhenReady(
                                "http://127.0.0.1:" + CLAUDE_TERM_PORT + "/",
                                CLAUDE_TERM_PORT, "/",
                                "Claude دەست پێ دەکات… چاوەڕێ بکە.");
                    if ("claude".equals(agentMode) || currentView == logPanel)
                        show(claudePanel);
                });
                if (!termOk) {
                    setClaudeStatusRaw("Claude دەستی پێ نەکرد — لۆگ ببینە، "
                            + "پاشان Restart دابگرە.");
                    status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                }
            } catch (Exception e) {
                log("ERROR starting Claude/FCC: " + e);
                setClaudeStatusRaw("Claude دەستی پێ نەکرد — لۆگ ببینە.");
                status("Claude دەستی پێ نەکرد — لۆگ ببینە.");
            } finally {
                claudeStarting = false;
            }
        }, "claude-start").start();
    }
'''

pat = re.compile(r"    private void startClaudeStack\(\) \{.*?\n    private void restartClaudeStack\(\) \{",
                 re.DOTALL)
assert len(pat.findall(s)) == 1, "startClaudeStack block not found once"
s = pat.sub(lambda m: NEW + "    private void restartClaudeStack() {", s, count=1)

# writeClaudeDocs: v3.11 marker + auto-config wording (append superseding block)
old = 'String extra = "\\n<!-- cyber-v39-claude -->\\n"'
assert old in s
s = s.replace(old, 'String extra = "\\n<!-- cyber-v311-claude -->\\n"', 1)
old2 = 'if (!cur.contains("cyber-v39-claude")) {'
assert old2 in s
s = s.replace(old2, 'if (!cur.contains("cyber-v311-claude")) {', 1)
old3 = '+ "FCC: your model comes from the local Free Claude Code server; provider/API keys are configured "'
assert old3 in s
s = s.replace(old3, '+ "FCC: your model comes from the local Free Claude Code server (Jarvis auto-configured by the app; "'
                    '\n                    + "this supersedes any older FCC Admin setup note). Provider keys are configured "', 1)

io.open(MAIN, "w", encoding="utf-8", newline="\n").write(s)
print("PART2 OK, lines", s.count("\n"))
