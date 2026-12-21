import pathlib, sys
root = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")

def patch(rel, pairs):
    p = root / rel
    s = p.read_text()
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            print(f"FAIL {rel}: anchor count={n} for: {old[:90]!r}")
            sys.exit(1)
        s = s.replace(old, new)
    p.write_text(s)
    print("patched", rel)

# ---------- MainActivity ----------
helpers = r'''
    // ---------- Cyber Yusf netid: in-app virtual IP/MAC + proxy (v1.4) ----------
    private static boolean validIp(String ip) {
        if (ip == null) return false;
        String[] parts = ip.trim().split("\\.", -1);
        if (parts.length != 4) return false;
        for (String part : parts) {
            if (part.isEmpty() || part.length() > 3) return false;
            if (part.length() > 1 && part.startsWith("0")) return false;
            for (char c : part.toCharArray()) if (!Character.isDigit(c)) return false;
            if (Integer.parseInt(part) > 255) return false;
        }
        return !"0.0.0.0".equals(ip.trim()) && !"255.255.255.255".equals(ip.trim());
    }

    private static boolean validMac(String mac) {
        if (mac == null) return false;
        String m = mac.trim().toLowerCase();
        if (!m.matches("([0-9a-f]{2}:){5}[0-9a-f]{2}")) return false;
        if (m.equals("00:00:00:00:00:00") || m.equals("ff:ff:ff:ff:ff:ff")) return false;
        int first = Integer.parseInt(m.substring(0, 2), 16);
        return (first % 2) == 0; // unicast only
    }

    private static boolean validProxy(String url) {
        if (url == null) return false;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                .matcher(url.trim());
        if (!m.matches()) return false;
        int port = Integer.parseInt(m.group(5));
        return port >= 1 && port <= 65535;
    }

    private static String randomMacStr() {
        java.util.Random r = new java.util.Random();
        byte[] bb = new byte[6];
        r.nextBytes(bb);
        bb[0] = (byte) ((bb[0] & 0xfc) | 0x02); // locally administered, unicast
        return String.format("%02x:%02x:%02x:%02x:%02x:%02x",
                bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]);
    }

    private static String randomIpStr() {
        java.util.Random r = new java.util.Random();
        return "10." + r.nextInt(256) + "." + r.nextInt(256) + "." + (2 + r.nextInt(253));
    }

    /** returns {virtualIp, virtualMac, proxy} with defaults */
    private String[] readNetidConfig() {
        String[] cfg = {"10.13.37.2", "02:13:37:00:00:02", ""};
        try {
            File f = new File(workspaceDir, ".cyber-netid");
            if (!f.exists()) f = new File(rootfsDir, "etc/cyber-netid");
            if (f.exists()) {
                for (String line : readText(f).split("\n")) {
                    int eq = line.indexOf('=');
                    if (eq <= 0) continue;
                    String k = line.substring(0, eq).trim();
                    String v = line.substring(eq + 1).trim();
                    if (k.equals("CYBER_VIRTUAL_IP") && !v.isEmpty()) cfg[0] = v;
                    else if (k.equals("CYBER_VIRTUAL_MAC") && !v.isEmpty()) cfg[1] = v;
                    else if (k.equals("CYBER_PROXY")) cfg[2] = v;
                }
            }
        } catch (Exception ignored) { }
        return cfg;
    }

    private void writeNetidConfig(String ip, String mac, String proxy) throws IOException {
        String text = "# Cyber Yusf virtual network identity (netid). Virtual = app Linux only.\n"
                + "CYBER_VIRTUAL_IP=" + ip + "\n"
                + "CYBER_VIRTUAL_MAC=" + mac + "\n"
                + "CYBER_PROXY=" + proxy + "\n";
        workspaceDir.mkdirs();
        writeText(new File(workspaceDir, ".cyber-netid"), text);
        File etc = new File(rootfsDir, "etc");
        if (etc.isDirectory()) writeText(new File(etc, "cyber-netid"), text);
        writeProxychainsConf(proxy);
    }

    private void writeProxychainsConf(String proxy) {
        StringBuilder sb = new StringBuilder();
        sb.append("# Written by Cyber Yusf netid (Access tab / netid proxy)\n");
        sb.append("strict_chain\nproxy_dns\nremote_dns_subnet 224\n");
        sb.append("tcp_read_time_out 15000\ntcp_connect_time_out 8000\n[ProxyList]\n");
        if (proxy != null && validProxy(proxy)) {
            java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                    "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                    .matcher(proxy.trim());
            if (m.matches()) {
                String type = m.group(1).equals("https") ? "http" : m.group(1);
                sb.append(type).append(' ').append(m.group(4)).append(' ').append(m.group(5));
                if (m.group(2) != null) {
                    sb.append(' ').append(m.group(2));
                    if (m.group(3) != null) sb.append(' ').append(m.group(3));
                }
                sb.append('\n');
            }
        } else {
            sb.append("# proxy OFF (netid proxy socks5://host:port to enable)\n");
        }
        String[] paths = {"etc/proxychains/proxychains.conf", "etc/proxychains.conf",
                "root/.proxychains/proxychains.conf"};
        for (String rel : paths) {
            try {
                File f = new File(rootfsDir, rel);
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                File orig = new File(f.getParentFile(), f.getName() + ".orig-cyber");
                if (f.exists() && !orig.exists()) {
                    try (InputStream in = new java.io.FileInputStream(f);
                         OutputStream os = new FileOutputStream(orig)) { copy(in, os); }
                }
                writeText(f, sb.toString());
            } catch (Exception ignored) { }
        }
    }

    private void installAsset(String asset, File dest, int mode) {
        try {
            if (dest.getParentFile() != null) dest.getParentFile().mkdirs();
            try (InputStream in = getAssets().open(asset);
                 OutputStream os = new FileOutputStream(dest)) { copy(in, os); }
            chmod(dest, mode);
        } catch (Exception e) {
            log("netid install " + asset + " failed: " + e);
        }
    }

    /** v1.4: install/refresh netid + ip wrapper on every start (rootfs is not
     *  re-extracted on upgrade), keep identity persisted in workspace. */
    private void ensureNetid() {
        installAsset("netid", new File(rootfsDir, "usr/local/bin/netid"), 0755);
        installAsset("cyber-ip", new File(rootfsDir, "usr/local/bin/ip"), 0755);
        installAsset("cyber-netid.sh", new File(rootfsDir, "etc/profile.d/cyber-netid.sh"), 0644);
        try {
            String[] cfg = readNetidConfig();
            writeNetidConfig(cfg[0], cfg[1], cfg[2]);
            log("netid identity: virtual IP " + cfg[0] + " MAC " + cfg[1]
                    + " proxy " + (cfg[2].isEmpty() ? "OFF" : cfg[2]));
        } catch (Exception e) {
            log("ensureNetid failed: " + e);
        }
    }

    private String netidSummary() {
        String[] c = readNetidConfig();
        return "In-app identity (cyber0): IP " + c[0] + "  MAC " + c[1]
                + "\nProxy (real public IP): " + (c[2].isEmpty() ? "OFF (direct SIM/WiFi)" : c[2])
                + "\nChange below or in Terminal: netid show / set-ip / set-mac / random-mac / proxy / public-ip\n";
    }

    private Button accessButton(LinearLayout col, String text, View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setOnClickListener(l);
        col.addView(b);
        return b;
    }

    private void applyVirtualUi(String ip, String mac) {
        if (!validIp(ip)) { accessLog("Invalid virtual IP: " + ip + " (example 10.13.37.50)"); return; }
        if (!validMac(mac)) { accessLog("Invalid virtual MAC: " + mac + " (example 02:11:22:33:44:55)"); return; }
        try {
            String[] c = readNetidConfig();
            writeNetidConfig(ip.trim(), mac.trim().toLowerCase(), c[2]);
            accessLog("Virtual identity applied inside app:\n  IP " + ip.trim()
                    + "\n  MAC " + mac.trim().toLowerCase()
                    + "\nSaved (persists). New Terminal/OpenCode sessions see it"
                    + " (env CYBER_VIRTUAL_IP/MAC, ip addr shows cyber0)."
                    + " Restart OpenCode to refresh its env."
                    + "\nNote: this is the app Linux identity; phone hardware MAC / SIM IP unchanged."
                    + " For a real new public IP use Proxy below.\n");
            refreshAccess();
        } catch (Exception e) {
            accessLog("Apply virtual identity failed: " + e);
        }
    }

    private void applyProxyUi(String proxy) {
        try {
            String[] c = readNetidConfig();
            if (proxy == null || proxy.trim().isEmpty() || proxy.trim().equalsIgnoreCase("off")) {
                writeNetidConfig(c[0], c[1], "");
                accessLog("Proxy OFF - direct connection (SIM/WiFi public IP)."
                        + " Restart OpenCode/Terminal for env change."
                        + " Verify: Show identity + public IP button / netid public-ip\n");
            } else if (!validProxy(proxy)) {
                accessLog("Invalid proxy: " + proxy
                        + " (example socks5://1.2.3.4:1080 or http://1.2.3.4:8080,"
                        + " auth socks5://user:pass@host:port)");
                return;
            } else {
                writeNetidConfig(c[0], c[1], proxy.trim());
                accessLog("Proxy applied: " + proxy.trim()
                        + "\nproxychains4 config + proxy env written."
                        + " Restart OpenCode so its traffic uses the proxy;"
                        + " new Terminal sessions use it automatically."
                        + " Verify real new public IP: Show identity + public IP / netid public-ip\n");
            }
            refreshAccess();
        } catch (Exception e) {
            accessLog("Apply proxy failed: " + e);
        }
    }

    private String runGuest(String cmd) {
        try {
            Process p = prootBuilder("/bin/sh", "-c", cmd).start();
            StringBuilder sb = new StringBuilder();
            Thread reader = new Thread(() -> {
                try (BufferedReader r = new BufferedReader(
                        new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) sb.append(line).append('\n');
                } catch (IOException ignored) { }
            });
            reader.start();
            if (!p.waitFor(45, TimeUnit.SECONDS)) {
                p.destroy();
                sb.append("(timeout)\n");
            }
            reader.join(3000);
            return sb.toString();
        } catch (Exception e) {
            return "guest run failed: " + e + "\n";
        }
    }

'''

ui_block = r'''        TextView netidLabel = new TextView(this);
        netidLabel.setText("=== In-app IP / MAC (Cyber Yusf Linux identity) ===\n"
                + "Virtual IP/MAC works inside the app (OpenCode/Terminal see cyber0).\n"
                + "Proxy = real new public IP. Phone hardware MAC/SIM IP need root/carrier (below).");
        netidLabel.setTextColor(Color.rgb(180, 255, 180));
        netidLabel.setPadding(16, 16, 16, 4);
        accessCol.addView(netidLabel);
        virtIpInput = accessField(accessCol, "Virtual IP e.g. 10.13.37.50");
        virtMacInput = accessField(accessCol, "Virtual MAC e.g. 02:11:22:33:44:55");
        accessButton(accessCol, "Apply virtual IP / MAC (inside app)", v ->
                applyVirtualUi(virtIpInput.getText().toString(), virtMacInput.getText().toString()));
        accessButton(accessCol, "Random virtual MAC", v -> {
            String mac = randomMacStr();
            virtMacInput.setText(mac);
            applyVirtualUi(virtIpInput.getText().toString().trim().isEmpty()
                    ? readNetidConfig()[0] : virtIpInput.getText().toString(), mac);
        });
        accessButton(accessCol, "Random virtual IP", v -> {
            String ip = randomIpStr();
            virtIpInput.setText(ip);
            applyVirtualUi(ip, virtMacInput.getText().toString().trim().isEmpty()
                    ? readNetidConfig()[1] : virtMacInput.getText().toString());
        });
        accessButton(accessCol, "Reset virtual identity", v -> {
            virtIpInput.setText("10.13.37.2");
            virtMacInput.setText("02:13:37:00:00:02");
            applyVirtualUi("10.13.37.2", "02:13:37:00:00:02");
        });
        proxyInput = accessField(accessCol, "Proxy e.g. socks5://host:1080 or http://host:8080");
        accessButton(accessCol, "Apply proxy (real public IP change)", v ->
                applyProxyUi(proxyInput.getText().toString()));
        accessButton(accessCol, "Proxy OFF", v -> { proxyInput.setText(""); applyProxyUi("off"); });
        accessButton(accessCol, "Show identity + public IP", v -> new Thread(() -> {
            if (setupDone) accessLog(runGuest("netid show; netid public-ip"));
            else accessLog(netidSummary() + "(Linux still setting up; public IP check needs setup done)\n");
        }).start());
        TextView hostLabel = new TextView(this);
        hostLabel.setText("=== HOST phone IP/MAC attempt (needs real root on stock Android) ===");
        hostLabel.setTextColor(Color.rgb(255, 200, 150));
        hostLabel.setPadding(16, 16, 16, 4);
        accessCol.addView(hostLabel);
'''

patch("app/src/com/yusf/opencodelinux/MainActivity.java", [
    ("    private TextView accessView;\n",
     "    private TextView accessView;\n    private EditText virtIpInput, virtMacInput, proxyInput;\n"),
    ('                "HOST Android shell (outside Linux): prefix with  shizuku:   e.g.  shizuku: id; pm list packages | head\\n\\n");',
     '                "HOST Android shell (outside Linux): prefix with  shizuku:   e.g.  shizuku: id; pm list packages | head\\n" +\n                "IP/MAC inside app:  netid show | netid set-ip 10.13.37.50 | netid random-mac | netid proxy socks5://host:port | netid public-ip\\n\\n");'),
    ("        EditText ipInput = accessField(accessCol, \"Static IP e.g. 192.168.1.50\");",
     ui_block + "        EditText ipInput = accessField(accessCol, \"HOST static IP (root) e.g. 192.168.1.50\");"),
    ('        EditText macInput = accessField(accessCol, "Custom MAC e.g. 02:11:22:33:44:55");',
     '        EditText macInput = accessField(accessCol, "HOST custom MAC (root) e.g. 02:11:22:33:44:55");'),
    ('        staticIpBtn.setText("Apply static IP (attempt + settings)");',
     '        staticIpBtn.setText("HOST static IP attempt (root + settings)");'),
    ('        randomMacBtn.setText("Random MAC (attempt via Shizuku)");',
     '        randomMacBtn.setText("HOST random MAC attempt (Shizuku/root)");'),
    ('        customMacBtn.setText("Custom MAC (attempt via Shizuku)");',
     '        customMacBtn.setText("HOST custom MAC attempt (Shizuku/root)");'),
    ('        ipMacBtn.setText("Show current IP / MAC config");',
     '        ipMacBtn.setText("Show HOST phone IP / MAC config");'),
    ("            ensureConfig();\n            writePhoneDocs();",
     "            ensureConfig();\n            ensureNetid();\n            writePhoneDocs();"),
    ('                    + "Shizuku shell = Android shell uid 2000 (or root if Shizuku runs as root). Not full root by itself.\\n";',
     '                    + "Shizuku shell = Android shell uid 2000 (or root if Shizuku runs as root). Not full root by itself.\\n\\n"\n'
     '                    + "# In-app IP/MAC (netid, v1.4)\\n"\n'
     '                    + "Virtual identity inside app Linux: netid show | netid set-ip 10.13.37.50 | netid set-mac 02:11:22:33:44:55 | netid random-mac | netid random-ip | netid reset\\n"\n'
     '                    + "Env CYBER_VIRTUAL_IP/CYBER_VIRTUAL_MAC; ip addr shows cyber0 (virtual). Config /root/work/.cyber-netid persists.\\n"\n'
     '                    + "Real public-IP change: netid proxy socks5://host:port (or http://host:port), verify netid public-ip, off: netid proxy off. proxychains4 also configured.\\n"\n'
     '                    + "Bridge: GET /phone/netid, POST /phone/netid/ip?address=, /phone/netid/mac?address=|random, /phone/netid/proxy?url=|off, /phone/netid/reset\\n"\n'
     '                    + "Limits: virtual IP/MAC does not change phone hardware MAC or SIM/carrier public IP; host MAC/static IP need real root on stock Android.\\n";'),
    ('        } catch (Exception e) {\n            log("PHONE.md write failed: " + e);',
     '            try {\n'
     '                if (agents.exists() && !readText(agents).contains("netid")) {\n'
     '                    String extra = "\\nIP/MAC inside app: use netid (show/set-ip/set-mac/random-mac/random-ip/proxy/public-ip/reset)."\n'
     '                            + " Virtual cyber0 identity via CYBER_VIRTUAL_IP/MAC; proxy changes real egress IP."\n'
     '                            + " Host phone MAC/SIM IP cannot be changed without root/carrier.\\n";\n'
     '                    try (OutputStream os = new FileOutputStream(agents, true)) {\n'
     '                        os.write(extra.getBytes(StandardCharsets.UTF_8));\n'
     '                    }\n'
     '                }\n'
     '            } catch (Exception ignored) { }\n'
     '        } catch (Exception e) {\n            log("PHONE.md write failed: " + e);'),
    ('        env.put("LANG", "C.UTF-8");',
     '        env.put("LANG", "C.UTF-8");\n'
     '        String[] netidCfg = readNetidConfig();\n'
     '        env.put("CYBER_VIRTUAL_IP", netidCfg[0]);\n'
     '        env.put("CYBER_VIRTUAL_MAC", netidCfg[1]);\n'
     '        if (!netidCfg[2].isEmpty()) {\n'
     '            env.put("CYBER_PROXY", netidCfg[2]);\n'
     '            env.put("http_proxy", netidCfg[2]);\n'
     '            env.put("https_proxy", netidCfg[2]);\n'
     '            env.put("all_proxy", netidCfg[2]);\n'
     '            env.put("HTTP_PROXY", netidCfg[2]);\n'
     '            env.put("HTTPS_PROXY", netidCfg[2]);\n'
     '            env.put("ALL_PROXY", netidCfg[2]);\n'
     '            env.put("no_proxy", "127.0.0.1,localhost");\n'
     '            env.put("NO_PROXY", "127.0.0.1,localhost");\n'
     '        }'),
    ("            if (accessView == null) return;\n",
     "            if (accessView == null) return;\n"
     "            String[] nc = readNetidConfig();\n"
     "            if (virtIpInput != null) virtIpInput.setText(nc[0]);\n"
     "            if (virtMacInput != null) virtMacInput.setText(nc[1]);\n"
     "            if (proxyInput != null) proxyInput.setText(nc[2]);\n"),
    ('                    + "Bridge: http://127.0.0.1:4097 (token in /root/work/PHONE.md)\\n\\n");',
     '                    + "Bridge: http://127.0.0.1:4097 (token in /root/work/PHONE.md)\\n"\n'
     '                    + netidSummary() + "\\n");'),
    ("    public String rootCheck() {", helpers + "    public String rootCheck() {"),
])

# ---------- PhoneBridge ----------
bridge_cases = r'''            case "/phone/netid":
                return netidShow();
            case "/phone/netid/ip": {
                String ip = q.getOrDefault("address", q.getOrDefault("ip", body.trim()));
                if (!validIpB(ip)) return "ERROR invalid IPv4: " + ip + " usage: POST /phone/netid/ip?address=10.13.37.50\n";
                String[] c = readNetidB(); c[0] = ip.trim(); writeNetidB(c);
                return "virtual IP set inside app: " + c[0] + "\n" + netidShow();
            }
            case "/phone/netid/mac": {
                String mac = q.getOrDefault("address", body.trim()).toLowerCase();
                if (mac.equals("random") || q.containsKey("random")) {
                    java.util.Random r = new java.util.Random();
                    byte[] bb = new byte[6]; r.nextBytes(bb);
                    bb[0] = (byte) ((bb[0] & 0xfc) | 0x02);
                    mac = String.format("%02x:%02x:%02x:%02x:%02x:%02x",
                            bb[0], bb[1], bb[2], bb[3], bb[4], bb[5]);
                }
                if (!validMacB(mac)) return "ERROR invalid MAC: " + mac + " usage: POST /phone/netid/mac?address=02:11:22:33:44:55 or ?address=random\n";
                String[] c = readNetidB(); c[1] = mac; writeNetidB(c);
                return "virtual MAC set inside app: " + c[1] + "\n" + netidShow();
            }
            case "/phone/netid/proxy": {
                String url = q.getOrDefault("url", body.trim());
                String[] c = readNetidB();
                if (url.isEmpty() || url.equalsIgnoreCase("off")) {
                    c[2] = ""; writeNetidB(c);
                    return "proxy OFF (direct SIM/WiFi IP). Restart OpenCode for env change.\n" + netidShow();
                }
                if (!validProxyB(url)) return "ERROR invalid proxy: " + url + " usage: POST /phone/netid/proxy?url=socks5://host:1080 (URL-encode) or url=off\n";
                c[2] = url.trim(); writeNetidB(c);
                return "proxy set: " + c[2] + " (proxychains4 + env for new sessions; restart OpenCode). Verify: netid public-ip\n" + netidShow();
            }
            case "/phone/netid/reset": {
                writeNetidB(new String[]{"10.13.37.2", "02:13:37:00:00:02", ""});
                return "identity reset, proxy off\n" + netidShow();
            }
'''
bridge_helpers = r'''
    // ---- Cyber Yusf netid (v1.4): in-app virtual identity + proxy ----
    private static boolean validIpB(String ip) {
        if (ip == null) return false;
        String[] parts = ip.trim().split("\\.", -1);
        if (parts.length != 4) return false;
        for (String part : parts) {
            if (part.isEmpty() || part.length() > 3) return false;
            if (part.length() > 1 && part.startsWith("0")) return false;
            for (char ch : part.toCharArray()) if (!Character.isDigit(ch)) return false;
            if (Integer.parseInt(part) > 255) return false;
        }
        return !"0.0.0.0".equals(ip.trim()) && !"255.255.255.255".equals(ip.trim());
    }

    private static boolean validMacB(String mac) {
        if (mac == null) return false;
        String m = mac.trim().toLowerCase();
        if (!m.matches("([0-9a-f]{2}:){5}[0-9a-f]{2}")) return false;
        if (m.equals("00:00:00:00:00:00") || m.equals("ff:ff:ff:ff:ff:ff")) return false;
        return (Integer.parseInt(m.substring(0, 2), 16) % 2) == 0;
    }

    private static boolean validProxyB(String url) {
        if (url == null) return false;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                .matcher(url.trim());
        if (!m.matches()) return false;
        int port = Integer.parseInt(m.group(5));
        return port >= 1 && port <= 65535;
    }

    private String[] readNetidB() {
        String[] cfg = {"10.13.37.2", "02:13:37:00:00:02", ""};
        try {
            File f = new File(context.getFilesDir(), "workspace/.cyber-netid");
            if (f.exists()) {
                byte[] data = new byte[(int) f.length()];
                try (FileInputStream fis = new FileInputStream(f)) {
                    int off = 0;
                    while (off < data.length) {
                        int n = fis.read(data, off, data.length - off);
                        if (n < 0) break;
                        off += n;
                    }
                }
                for (String line : new String(data, StandardCharsets.UTF_8).split("\n")) {
                    int eq = line.indexOf('=');
                    if (eq <= 0) continue;
                    String k = line.substring(0, eq).trim();
                    String v = line.substring(eq + 1).trim();
                    if (k.equals("CYBER_VIRTUAL_IP") && !v.isEmpty()) cfg[0] = v;
                    else if (k.equals("CYBER_VIRTUAL_MAC") && !v.isEmpty()) cfg[1] = v;
                    else if (k.equals("CYBER_PROXY")) cfg[2] = v;
                }
            }
        } catch (Exception ignored) { }
        return cfg;
    }

    private void writeNetidB(String[] cfg) throws IOException {
        String text = "# Cyber Yusf virtual network identity (netid). Virtual = app Linux only.\n"
                + "CYBER_VIRTUAL_IP=" + cfg[0] + "\n"
                + "CYBER_VIRTUAL_MAC=" + cfg[1] + "\n"
                + "CYBER_PROXY=" + cfg[2] + "\n";
        File ws = new File(context.getFilesDir(), "workspace");
        ws.mkdirs();
        try (FileOutputStream fos = new FileOutputStream(new File(ws, ".cyber-netid"))) {
            fos.write(text.getBytes(StandardCharsets.UTF_8));
        }
        File rootfs = new File(context.getFilesDir(), "rootfs");
        File etc = new File(rootfs, "etc");
        if (etc.isDirectory()) {
            try (FileOutputStream fos = new FileOutputStream(new File(etc, "cyber-netid"))) {
                fos.write(text.getBytes(StandardCharsets.UTF_8));
            }
        }
        // proxychains4 config
        StringBuilder sb = new StringBuilder(
                "# Written by Cyber Yusf netid\nstrict_chain\nproxy_dns\nremote_dns_subnet 224\n"
                + "tcp_read_time_out 15000\ntcp_connect_time_out 8000\n[ProxyList]\n");
        if (validProxyB(cfg[2])) {
            java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                    "^(socks5|socks4|http|https)://(?:([^:@/ ]+)(?::([^@/ ]*))?@)?([^:/ ]+):([0-9]{1,5})/?$")
                    .matcher(cfg[2].trim());
            if (m.matches()) {
                sb.append(m.group(1).equals("https") ? "http" : m.group(1))
                        .append(' ').append(m.group(4)).append(' ').append(m.group(5));
                if (m.group(2) != null) {
                    sb.append(' ').append(m.group(2));
                    if (m.group(3) != null) sb.append(' ').append(m.group(3));
                }
                sb.append('\n');
            }
        } else {
            sb.append("# proxy OFF\n");
        }
        String[] paths = {"etc/proxychains/proxychains.conf", "etc/proxychains.conf",
                "root/.proxychains/proxychains.conf"};
        for (String rel : paths) {
            try {
                File f = new File(rootfs, rel);
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                try (FileOutputStream fos = new FileOutputStream(f)) {
                    fos.write(sb.toString().getBytes(StandardCharsets.UTF_8));
                }
            } catch (Exception ignored) { }
        }
    }

    private String netidShow() {
        String[] c = readNetidB();
        return "Cyber Yusf in-app identity (cyber0, virtual)\n"
                + "virtualIP=" + c[0] + "\nvirtualMAC=" + c[1] + "\n"
                + "proxy=" + (c[2].isEmpty() ? "OFF (direct SIM/WiFi)" : c[2]) + "\n"
                + "Linux: netid show/set-ip/set-mac/random-mac/random-ip/proxy/public-ip/reset\n"
                + "Note: virtual identity does not change phone hardware MAC or SIM public IP; proxy changes real egress IP.\n";
    }
'''

pb = root / "app/src/com/yusf/opencodelinux/PhoneBridge.java"
s = pb.read_text()
anchor = '            case "/phone/sensors": {'
assert s.count(anchor) == 1, s.count(anchor)
s = s.replace(anchor, bridge_cases + anchor)
# help text
old_help = None
for line in s.splitlines():
    if "/phone/mac/custom?address=02:11:22:33:44:55" in line and "POST" in line:
        old_help = line
        break
assert old_help, "help anchor"
s = s.replace(old_help, old_help + '\n                        + "GET  /phone/netid  in-app virtual IP/MAC + proxy\\n"\n'
                '                        + "POST /phone/netid/ip?address=10.13.37.50  /phone/netid/mac?address=02:11:22:33:44:55|random\\n"\n'
                '                        + "POST /phone/netid/proxy?url=socks5://host:1080|off  /phone/netid/reset\\n"')
assert s.rstrip().endswith("}")
s = s.rstrip()
s = s[:s.rfind("\n}")] + "\n" + bridge_helpers + "}\n"
pb.write_text(s)
print("patched PhoneBridge")

# ---------- manifest / build.sh / build_rootfs ----------
patch("app/AndroidManifest.xml", [
    ('android:versionCode="4"', 'android:versionCode="5"'),
    ('android:versionName="1.3"', 'android:versionName="1.4"'),
])
b = root / "build.sh"
s = b.read_text()
assert s.count("cyber-yusf-1.3.apk") == 2
b.write_text(s.replace("cyber-yusf-1.3.apk", "cyber-yusf-1.4.apk"))
print("patched build.sh")

patch("build_rootfs.py", [
    ('    write("etc/motd",',
     '    # v1.4 netid: in-app virtual IP/MAC + proxy (source: app/assets/)\n'
     '    for _src, _dst, _mode in [("netid", "usr/local/bin/netid", 0o755),\n'
     '                              ("cyber-ip", "usr/local/bin/ip", 0o755),\n'
     '                              ("cyber-netid.sh", "etc/profile.d/cyber-netid.sh", 0o644)]:\n'
     '        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "assets", _src)\n'
     '        if os.path.exists(_p):\n'
     '            write(_dst, open(_p).read(), mode=_mode)\n'
     '    write("etc/cyber-netid",\n'
     '          "CYBER_VIRTUAL_IP=10.13.37.2\\nCYBER_VIRTUAL_MAC=02:13:37:00:00:02\\nCYBER_PROXY=\\n")\n'
     '    write("etc/motd",'),
    ('          "Host Android: see /root/work/PHONE.md (bridge http://127.0.0.1:4097)\\n")',
     '          "IP/MAC inside app: netid show | netid set-ip 10.13.37.50 | netid random-mac | netid proxy socks5://host:port | netid public-ip\\n"\n'
     '          "Host Android: see /root/work/PHONE.md (bridge http://127.0.0.1:4097)\\n")'),
])
print("ALL PATCHES OK")
