import pathlib, shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def patch(path, pairs):
    p=root/path
    bak=p.with_name(p.name+'.bak-3.6')
    if not bak.exists(): shutil.copy2(p,bak)
    s=p.read_text(encoding='utf-8')
    for a,b in pairs:
        if b in s and a not in s: continue
        if a not in s: raise SystemExit(f'anchor missing in {path}: {a[:120]}')
        s=s.replace(a,b,1)
    p.write_text(s,encoding='utf-8')

patch('app/AndroidManifest.xml',[
 ('android:versionCode="27"','android:versionCode="28"'),
 ('android:versionName="3.6"','android:versionName="3.7"'),
 ('<package android:name="moe.shizuku.privileged.api" />','<package android:name="moe.shizuku.privileged.api" />\n        <package android:name="bin.mt.plus" />'),
])
patch('build.sh',[('cyber-yousf-3.6.apk','cyber-yousf-3.7.apk'),('out/cyber-yousf-3.6.apk','out/cyber-yousf-3.7.apk')])

mt_card=r'''
        // ---- MT Manager MCP card (v3.7) ----
        LinearLayout mtCard = accessCard(accessCol, "ic_folder", "MT Manager MCP");
        cardSubtitle(mtCard, "لە MT Manager: Tools ← MCP Service ← Start  •  http://127.0.0.1:8787/mcp");
        mtStatusView = monoText();
        mtStatusView.setTextColor(C_MUTED);
        mtStatusView.setTextSize(13);
        mtStatusView.setPadding(0, dp(8), 0, 0);
        mtStatusView.setTextIsSelectable(true);
        mtStatusView.setText("MT MCP: ئامادەیە لە OpenCode — سەرەتا لە MT Manager دەستی پێ بکە، ئینجا پشکنین بکە.");
        mtCard.addView(mtStatusView);
        Button mtOpenBtn = styledButton(mtCard, "ئەپی MT Manager بکەرەوە", false, v -> openMtManager());
        btnIcon(mtOpenBtn, "ic_folder", 18, C_ACCENT);
        Button mtCheckBtn = styledButton(mtCard, "پشکنینی MT MCP", true, v -> checkMtMcp());
        btnIcon(mtCheckBtn, "ic_pulse", 18, C_ON_GREEN);
        mtTokenInput = accessField(mtCard, "MT MCP token (هەڵبژاردەیی، ئەگەر MT داوای کرد)");
        mtTokenInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        mtTokenInput.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        Button mtTokenBtn = styledButton(mtCard, "token پاشەکەوت بکە و OpenCode ڕیستارت بکە", false, v -> saveMtToken());
        btnIcon(mtTokenBtn, "ic_key", 18, C_ACCENT);
        Button mtRestartBtn = styledButton(mtCard, "OpenCode ڕیستارت بکە بۆ بارکردنی MCP", false, v -> restart());
        btnIcon(mtRestartBtn, "ic_restart", 18, C_ACCENT);

'''
mt_methods=r'''
    // ---------- MT Manager MCP (v3.7): Streamable HTTP on localhost ----------
    private File mtTokenFile() {
        return new File(rootfsDir, "root/.config/cyber-yusf/mt-mcp.token");
    }
    private String readMtToken() {
        try { return readText(mtTokenFile()).trim(); } catch (Exception e) { return ""; }
    }
    private void ensureMtMcp(File cfg) {
        try {
            org.json.JSONObject obj = new org.json.JSONObject(readText(cfg));
            org.json.JSONObject mcp = obj.optJSONObject("mcp");
            if (mcp == null) { mcp = new org.json.JSONObject(); obj.put("mcp", mcp); }
            org.json.JSONObject mt = new org.json.JSONObject();
            mt.put("type", "remote");
            mt.put("url", "http://127.0.0.1:8787/mcp");
            mt.put("enabled", true);
            mt.put("oauth", false);
            mt.put("timeout", 300000);
            String token = readMtToken();
            if (!token.isEmpty()) {
                org.json.JSONObject headers = new org.json.JSONObject();
                headers.put("Authorization", "Bearer " + token);
                mt.put("headers", headers);
            }
            mcp.put("mt-manager", mt);
            writeText(cfg, obj.toString(2) + "\n");
            log("MT Manager MCP ready: remote http://127.0.0.1:8787/mcp");
        } catch (Exception e) { log("ensureMtMcp failed: " + e); }
    }
    private void ensureMtMcpAll() {
        File cfgDir = new File(rootfsDir, "root/.config/opencode");
        File cfg = new File(cfgDir, "opencode.json");
        if (cfg.exists()) ensureMtMcp(cfg);
        File cfgc = new File(cfgDir, "opencode.jsonc");
        if (cfgc.exists()) ensureMtMcp(cfgc);
        File wcfg = new File(workspaceDir, "opencode.json");
        if (wcfg.exists()) ensureMtMcp(wcfg);
        File wcfgc = new File(workspaceDir, "opencode.jsonc");
        if (wcfgc.exists()) ensureMtMcp(wcfgc);
    }
    private void openMtManager() {
        try {
            Intent i = getPackageManager().getLaunchIntentForPackage("bin.mt.plus");
            if (i == null) {
                accessLog("MT Manager دامەزراو نییە (bin.mt.plus).");
                if (mtStatusView != null) mtStatusView.setText("MT Manager دامەزراو نییە.");
                return;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            accessLog("MT Manager کرایەوە — Tools ← MCP Service ← Start دابگرە.");
        } catch (Exception e) { accessLog("MT Manager نەکرایەوە: " + e); }
    }
    private void saveMtToken() {
        try {
            String token = mtTokenInput == null ? "" : mtTokenInput.getText().toString().trim();
            File f = mtTokenFile();
            f.getParentFile().mkdirs();
            if (token.isEmpty()) { if (f.exists()) f.delete(); }
            else { writeText(f, token + "\n"); chmod(f, 0600); }
            ensureMtMcpAll();
            accessLog(token.isEmpty() ? "MT MCP token لابرا." : "MT MCP token پاشەکەوت کرا.");
            restart();
        } catch (Exception e) { accessLog("MT MCP token پاشەکەوت نەکرا: " + e); }
    }
    private String mtPost(String body, String session) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:8787/mcp").openConnection();
        c.setConnectTimeout(3000); c.setReadTimeout(15000);
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json");
        c.setRequestProperty("Accept", "application/json, text/event-stream");
        String token = readMtToken();
        if (!token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
        if (session != null && !session.isEmpty()) c.setRequestProperty("Mcp-Session-Id", session);
        try (OutputStream os = c.getOutputStream()) { os.write(body.getBytes(StandardCharsets.UTF_8)); }
        int code = c.getResponseCode();
        java.io.InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
        StringBuilder sb = new StringBuilder();
        if (in != null) {
            try (java.io.BufferedReader br = new java.io.BufferedReader(
                    new java.io.InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line; while ((line = br.readLine()) != null) sb.append(line).append("\n");
            }
        }
        String sid = c.getHeaderField("Mcp-Session-Id");
        c.disconnect();
        if (code >= 400) throw new IOException("HTTP " + code + " " + sb.toString().trim());
        return (sid == null ? "" : sid) + "\n" + sb.toString();
    }
    private org.json.JSONObject mtJson(String raw) throws Exception {
        int nl = raw.indexOf("\n");
        String body = nl >= 0 ? raw.substring(nl + 1).trim() : raw.trim();
        if (body.startsWith("{")) return new org.json.JSONObject(body);
        for (String line : body.split("\n")) {
            line = line.trim();
            if (line.startsWith("data:")) {
                String d = line.substring(5).trim();
                if (d.startsWith("{")) return new org.json.JSONObject(d);
            }
        }
        throw new IOException("empty MCP response");
    }
    private void checkMtMcp() {
        if (mtStatusView != null) mtStatusView.setText("MT MCP دەپشکنرێت…");
        new Thread(() -> {
            try {
                String init = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{"
                        + "\"protocolVersion\":\"2025-03-26\",\"capabilities\":{},"
                        + "\"clientInfo\":{\"name\":\"Cyber Yousf\",\"version\":\"3.7\"}}}";
                String r1 = mtPost(init, null);
                String session = r1.substring(0, Math.max(0, r1.indexOf("\n"))).trim();
                mtJson(r1);
                try { mtPost("{\"jsonrpc\":\"2.0\",\"method\":\"notifications/initialized\"}", session); }
                catch (Exception ignored) { }
                String r2 = mtPost("{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/list\",\"params\":{}}", session);
                org.json.JSONArray tools = mtJson(r2).getJSONObject("result").getJSONArray("tools");
                String msg = "MT MCP کار دەکات ✅ " + tools.length()
                        + " ئامراز بەردەستە. ئەگەر OpenCode پێش دەستپێکردنی MT کرابووەوە، ڕیستارت بکە.";
                ui.post(() -> { if (mtStatusView != null) mtStatusView.setText(msg); accessLog(msg); });
            } catch (Exception e) {
                String msg = "MT MCP وەڵام نادات — لە MT Manager: Tools ← MCP Service ← Start دابگرە، ئینجا دیسان بپشکنە. (" + e + ")";
                ui.post(() -> { if (mtStatusView != null) mtStatusView.setText(msg); accessLog(msg); });
            }
        }, "mt-mcp-check").start();
    }

'''
v37=r'''
                if (agents.exists() && !readText(agents).contains("cyber-v37")) {
                    String extra = "\n<!-- cyber-v37 -->\n"
                            + "MT MANAGER MCP: OpenCode is configured with remote MCP server `mt-manager` at "
                            + "http://127.0.0.1:8787/mcp (Streamable HTTP). When MT Manager (bin.mt.plus) MCP Service "
                            + "is started on the phone (MT Manager -> Tools -> MCP Service/APK MCP -> Start), use its "
                            + "mt_file_* tools for phone files, mt_apk_* tools for APK inspect/edit/repack/sign, and "
                            + "mt_zip_* tools for ZIP work, in preference to manual shell equivalents for those tasks. "
                            + "If mt-manager tools are absent or fail to connect, tell the user in Sorani Kurdish to start "
                            + "MCP Service in MT Manager and restart OpenCode from Cyber Yousf Access tab, then retry. "
                            + "Never use the LAN address; always the local 127.0.0.1 address.\n";
                    try (OutputStream os = new FileOutputStream(agents, true)) {
                        os.write(extra.getBytes(StandardCharsets.UTF_8));
                    }
                    try {
                        File gdir = new File(rootfsDir, "root/.config/opencode");
                        gdir.mkdirs();
                        File gag = new File(gdir, "AGENTS.md");
                        String cur = gag.exists() ? readText(gag) : "";
                        if (!cur.contains("cyber-v37")) {
                            try (OutputStream os = new FileOutputStream(gag, true)) {
                                os.write(extra.getBytes(StandardCharsets.UTF_8));
                            }
                        }
                    } catch (Exception ignored2) { }
                }
'''
pairs=[
 ('private TextView macCurrentView, macStatusView, shizukuStatusView;',
  'private TextView macCurrentView, macStatusView, shizukuStatusView, mtStatusView;\n    private EditText mtTokenInput;'),
 ('            "  \\"permission\\": \\"allow\\",\\n" +',
  '            "  \\"permission\\": \\"allow\\",\\n" +\n            "  \\"mcp\\": { \\"mt-manager\\": { \\"type\\": \\"remote\\", \\"url\\": \\"http://127.0.0.1:8787/mcp\\", \\"enabled\\": true, \\"oauth\\": false, \\"timeout\\": 300000 } },\\n" +'),
 ('        // ---- Permissions card (ALL existing buttons, grouped) ----',
  mt_card+'        // ---- Permissions card (ALL existing buttons, grouped) ----'),
 ('        ensureJarvisProvider(cfg);','        ensureJarvisProvider(cfg);\n        ensureMtMcp(cfg);'),
 ('        if (cfgc.exists()) ensureJarvisProvider(cfgc);','        if (cfgc.exists()) { ensureJarvisProvider(cfgc); ensureMtMcp(cfgc); }'),
 ('        if (wcfg.exists()) ensureJarvisProvider(wcfg);','        if (wcfg.exists()) { ensureJarvisProvider(wcfg); ensureMtMcp(wcfg); }'),
 ('        if (wcfgc.exists()) ensureJarvisProvider(wcfgc);','        if (wcfgc.exists()) { ensureJarvisProvider(wcfgc); ensureMtMcp(wcfgc); }'),
 ('    private File jarvisKeyFile() {', mt_methods+'    private File jarvisKeyFile() {'),
 ('                    + "Limits: virtual MAC does not change',
  '                    + "# MT Manager MCP\\n"\n                    + "Remote MCP server mt-manager = http://127.0.0.1:8787/mcp (MT Manager Tools > MCP Service > Start). "\n                    + "Use mt_file_*/mt_apk_*/mt_zip_* tools when available; if absent, ask user to start MCP Service and restart OpenCode.\\n"\n                    + "Limits: virtual MAC does not change'),
 ('                if (agents.exists() && !readText(agents).contains("netid")) {',
  v37+'                if (agents.exists() && !readText(agents).contains("netid")) {'),
]
patch('app/src/com/yusf/opencodelinux/MainActivity.java',pairs)
print('patched 3.7 MT MCP')
