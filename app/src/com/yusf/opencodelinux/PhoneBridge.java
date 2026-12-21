package com.yusf.opencodelinux;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationManager;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.wifi.ScanResult;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Environment;
import android.os.StatFs;
import android.telephony.TelephonyManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * HOST-side phone bridge (runs in the Android app process, NOT in proot Linux).
 * OpenCode/agent inside Linux reaches it at http://127.0.0.1:4097 (proot shares
 * the host network namespace, so localhost is the phone itself).
 * Actions execute on the real Android host: Shizuku shell (uid 2000/root),
 * app-uid shell, PackageManager, Settings, accessibility service, host files.
 */
public class PhoneBridge {
    public interface Host {
        /** Run on Android host via Shizuku if available+granted, else app shell. */
        String hostShell(String cmd, boolean preferShizuku);
        String shizukuStatus();
        String permissionsStatus();
        String rootCheck();
    }

    public static final int PORT = 4097;
    private final Context context;
    private final Host host;
    private final String token;
    private volatile boolean running = false;
    private ServerSocket server;

    public PhoneBridge(Context context, Host host, String token) {
        this.context = context.getApplicationContext();
        this.host = host;
        this.token = token;
    }

    public void start() {
        if (running) return;
        running = true;
        new Thread(() -> {
            try {
                server = new ServerSocket(PORT, 32, InetAddress.getByName("127.0.0.1"));
                java.util.concurrent.ExecutorService pool =
                        java.util.concurrent.Executors.newFixedThreadPool(8);
                while (running) {
                    Socket s = server.accept();
                    try { s.setTcpNoDelay(true); } catch (Exception ignored) { }
                    pool.execute(() -> handle(s));
                }
            } catch (IOException ignored) { }
        }, "phone-bridge").start();
    }

    public void stop() {
        running = false;
        try { if (server != null) server.close(); } catch (IOException ignored) { }
    }

    private void handle(Socket s) {
        // v3.22 SPEED: HTTP keep-alive (reuse one connection for many
        // commands) + buffered reads. 5s idle timeout frees the thread.
        try (Socket sock = s) {
            sock.setSoTimeout(5000);
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(sock.getInputStream(), StandardCharsets.UTF_8),
                    16384);
            while (true) {
            long t0 = System.nanoTime();
            String requestLine = in.readLine();
            if (requestLine == null) return;
            String[] parts = requestLine.split(" ");
            String method = parts[0];
            String rawPath = parts.length > 1 ? parts[1] : "/";
            Map<String, String> headers = new HashMap<>();
            String line;
            int contentLength = 0;
            while ((line = in.readLine()) != null && !line.isEmpty()) {
                int colon = line.indexOf(':');
                if (colon > 0) {
                    String k = line.substring(0, colon).trim().toLowerCase();
                    String v = line.substring(colon + 1).trim();
                    headers.put(k, v);
                    if (k.equals("content-length")) {
                        try { contentLength = Integer.parseInt(v); } catch (Exception ignored) { }
                    }
                }
            }
            if (contentLength < 0 || contentLength > 4_000_000) {
                byte[] msg = ("request body too large: " + contentLength
                        + " bytes (cap 4000000)\n").getBytes(StandardCharsets.UTF_8);
                OutputStream o = sock.getOutputStream();
                o.write(("HTTP/1.1 413 Payload Too Large\r\n"
                        + "Content-Type: text/plain; charset=utf-8\r\n"
                        + "Content-Length: " + msg.length
                        + "\r\nConnection: close\r\n\r\n")
                        .getBytes(StandardCharsets.UTF_8));
                o.write(msg);
                o.flush();
                return;
            }
            StringBuilder body = new StringBuilder();
            char[] buf = new char[8192];
            int remaining = contentLength;
            while (remaining > 0) {
                int n = in.read(buf, 0, Math.min(buf.length, remaining));
                if (n < 0) break;
                body.append(buf, 0, n);
                remaining -= n;
            }

            String path = rawPath;
            Map<String, String> q = new HashMap<>();
            int qi = rawPath.indexOf('?');
            if (qi >= 0) {
                path = rawPath.substring(0, qi);
                for (String pair : rawPath.substring(qi + 1).split("&")) {
                    int eq = pair.indexOf('=');
                    if (eq > 0) q.put(URLDecoder.decode(pair.substring(0, eq), "UTF-8"),
                            URLDecoder.decode(pair.substring(eq + 1), "UTF-8"));
                }
            }

            // v3.23: header-only token (no ?token= in URLs/logs),
            // constant-time compare. Clients (phone helper, PHONE.md
            // examples) already send the header.
            String given = headers.get("x-phone-token");
            int code = 200;
            String result;
            boolean tokenOk = given != null && java.security.MessageDigest.isEqual(
                    token.getBytes(StandardCharsets.UTF_8),
                    given.getBytes(StandardCharsets.UTF_8));
            if (!tokenOk) {
                code = 401;
                result = "unauthorized: send header X-Phone-Token (see /root/work/PHONE.md)\n";
            } else {
                try {
                    result = route(method, path, q, body.toString());
                } catch (Exception e) {
                    code = 500;
                    result = "ERROR: " + e + "\n";
                }
            }
            long ms = (System.nanoTime() - t0) / 1_000_000;
            byte[] bytes = result.getBytes(StandardCharsets.UTF_8);
            OutputStream out = sock.getOutputStream();
            boolean close = "close".equalsIgnoreCase(
                    headers.getOrDefault("connection", ""));
            out.write(("HTTP/1.1 " + code + " OK\r\nContent-Type: text/plain; charset=utf-8\r\n"
                    + "Content-Length: " + bytes.length
                    + "\r\nX-Bridge-Ms: " + ms
                    + "\r\nConnection: " + (close ? "close" : "keep-alive")
                    + "\r\n\r\n").getBytes(StandardCharsets.UTF_8));
            out.write(bytes);
            out.flush();
            if (close) return;
            }
        } catch (IOException ignored) { }
    }

    // Local audit log of phone actions (method+path only, never
    // bodies or tokens). Viewable/clearable via /phone/audit.
    private void audit(String method, String path) {
        if (path.equals("/phone/health") || path.equals("/phone/audit"))
            return;
        try {
            File f = new File(context.getFilesDir(), "phone-audit.log");
            if (f.length() > 262144) {
                byte[] all = new byte[(int) f.length()];
                try (FileInputStream in = new FileInputStream(f)) {
                    int n = in.read(all);
                    try (FileOutputStream o = new FileOutputStream(f)) {
                        o.write(all, n / 2, n - n / 2);
                    }
                }
            }
            try (FileOutputStream o = new FileOutputStream(f, true)) {
                o.write((System.currentTimeMillis() + " " + method + " "
                        + path + "\n").getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) { }
    }

    private String route(String method, String path, Map<String, String> q, String body)
            throws Exception {
        audit(method, path);
        switch (path) {
            case "/phone/health":
                return "ok host-bridge android=" + Build.VERSION.RELEASE
                        + " sdk=" + Build.VERSION.SDK_INT + " device=" + Build.MODEL + "\n";
            case "/phone/info":
                return info();
            case "/phone/shell": {
                String cmd = body.trim();
                boolean preferShizuku = true;
                if (cmd.startsWith("{")) {
                    JSONObject j = new JSONObject(cmd);
                    cmd = j.optString("cmd", "");
                    preferShizuku = !"app".equals(j.optString("via", "shizuku"));
                }
                if (q.containsKey("cmd")) cmd = q.get("cmd");
                if ("app".equals(q.get("via"))) preferShizuku = false;
                if (cmd.isEmpty()) return "usage: POST /phone/shell body=<host shell command>[&full=1]\n";
                if ("1".equals(q.get("full"))) {
                    String out = "/storage/emulated/0/Download/cyber-shell-"
                            + System.currentTimeMillis() + ".txt";
                    return host.hostShell("{ " + cmd + " ; } > "
                            + shellQuote(out) + " 2>&1; echo saved-to " + out
                            + "; wc -c " + shellQuote(out)
                            + "; tail -c 20000 " + shellQuote(out),
                            preferShizuku);
                }
                return host.hostShell(cmd, preferShizuku);
            }
            case "/phone/apps":
                return listApps(q.getOrDefault("filter", ""));
            case "/phone/apps/launch": {
                String pkg = q.getOrDefault("package", body.trim());
                return launchApp(pkg);
            }
            case "/phone/settings":
                return dumpSettings();
            case "/phone/settings/open": {
                String action = q.getOrDefault("action", body.trim());
                return openSettings(action);
            }
            case "/phone/files": {
                String p = q.getOrDefault("path", "/storage/emulated/0");
                File dir = sdcardPath(p, true);
                if (dir == null)
                    return "path must be under /storage/emulated/0 (sdcard only)\n";
                return listFiles(dir.getPath());
            }
            case "/phone/files/read": {
                String p = q.getOrDefault("path", "");
                File f = sdcardPath(p, false);
                if (f == null)
                    return "path must be under /storage/emulated/0 (sdcard only; "
                            + "other apps' private data is not readable)\n";
                if (!f.isFile()) return "not a file: " + p + "\n";
                if (f.length() > 2_000_000) return "too large: " + f.length() + " bytes\n";
                byte[] data = new byte[(int) f.length()];
                try (FileInputStream fis = new FileInputStream(f)) {
                    int off = 0;
                    while (off < data.length) {
                        int n = fis.read(data, off, data.length - off);
                        if (n < 0) break;
                        off += n;
                    }
                }
                return new String(data, StandardCharsets.UTF_8);
            }
            case "/phone/files/write": {
                String p = q.getOrDefault("path", "");
                if (p.isEmpty()) return "usage: POST /phone/files/write?path=/storage/emulated/0/x.txt body=content\n";
                File f = sdcardPath(p, false);
                if (f == null)
                    return "path must be under /storage/emulated/0 (sdcard only)\n";
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                try (FileOutputStream fos = new FileOutputStream(f)) {
                    fos.write(body.getBytes(StandardCharsets.UTF_8));
                }
                return "wrote " + body.getBytes(StandardCharsets.UTF_8).length + " bytes to " + p + "\n";
            }
            case "/phone/accessibility": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) {
                    return "accessibility service NOT enabled. Open Settings > Accessibility > "
                            + "OpenCode Linux and enable it (Access tab button).\n";
                }
                String action = q.getOrDefault("action", "text");
                switch (action) {
                    case "text": return svc.dumpText();
                    case "click": return "click " + q.get("text") + " -> "
                            + svc.clickText(q.getOrDefault("text", "")) + "\n";
                    case "settext": return "settext -> "
                            + svc.setText(q.getOrDefault("text", ""), q.getOrDefault("value", "")) + "\n";
                    default: return "global " + action + " -> " + svc.global(action) + "\n";
                }
            }
            case "/phone/wifi":
                return wifiInfo();
            case "/phone/wifi/scan":
                return wifiScan();
            case "/phone/bluetooth":
                return bluetoothInfo();
            case "/phone/bluetooth/scan":
                return bluetoothScan();
            case "/phone/bluetooth/power": {
                String state = q.getOrDefault("state", body.trim());
                if (!state.equals("on") && !state.equals("off")) {
                    return "usage: POST /phone/bluetooth/power?state=on|off\n";
                }
                String out = host.hostShell("svc bluetooth " + (state.equals("on") ? "enable" : "disable")
                        + "; settings get global bluetooth_on", true);
                return out + "(if Shizuku not granted, Android 13+ apps cannot toggle Bluetooth "
                        + "directly; use POST /phone/settings/open?action=bluetooth)\n";
            }
            case "/phone/bluetooth/bond": {
                String addr = q.getOrDefault("address", body.trim());
                return bluetoothBond(addr);
            }
            case "/phone/network":
                return networkInfo();
            case "/phone/battery":
                return batteryInfo();
            case "/phone/storage":
                return storageInfo();
            case "/phone/notifications": {
                if (method.equals("POST")) return postNotification(body.trim());
                NotificationManager nm = (NotificationManager)
                        context.getSystemService(Context.NOTIFICATION_SERVICE);
                return "notificationsEnabled=" + (nm != null && nm.areNotificationsEnabled())
                        + "\nPOST body=text to post a notification. Reading other apps notifications "
                        + "needs a NotificationListener the user enables; not included.\n";
            }
            case "/phone/clipboard": {
                ClipboardManager cm = (ClipboardManager)
                        context.getSystemService(Context.CLIPBOARD_SERVICE);
                if (method.equals("POST")) {
                    cm.setPrimaryClip(ClipData.newPlainText("opencode", body));
                    return "clipboard set (" + body.length() + " chars)\n";
                }
                ClipData clip = cm.getPrimaryClip();
                if (clip == null || clip.getItemCount() == 0) {
                    return "(clipboard empty or blocked: Android 10+ blocks background clipboard reads; "
                            + "bring OpenCode Linux to foreground and retry)\n";
                }
                CharSequence t = clip.getItemAt(0).coerceToText(context);
                return (t == null ? "" : t.toString()) + "\n";
            }
            case "/phone/location":
                return locationInfo();
            case "/phone/root":
                return host.rootCheck();
            case "/phone/ip":
                return ipConfig();
            case "/phone/ip/static": {
                String ip = q.getOrDefault("ip", "");
                String gw = q.getOrDefault("gateway", "");
                String dns = q.getOrDefault("dns", "1.1.1.1");
                String prefix = q.getOrDefault("prefix", "24");
                if (ip.isEmpty()) return "usage: POST /phone/ip/static?ip=192.168.1.50&gateway=192.168.1.1&dns=1.1.1.1&prefix=24\n";
                StringBuilder sb = new StringBuilder();
                sb.append("Requested static IP ").append(ip).append('/').append(prefix)
                        .append(" gw ").append(gw).append(" dns ").append(dns).append("\n");
                sb.append(host.hostShell("cmd wifi status; cmd wifi list-networks", true));
                sb.append(host.hostShell("ip addr add " + ip + "/" + prefix + " dev wlan0; ip route add default via " + gw + " dev wlan0; ip addr show wlan0", true));
                sb.append("HONEST LIMIT: Android does not let apps/Shizuku-shell set per-network static IP. "
                        + "Above ip-addr attempt normally fails without real root. Working way: Settings > WiFi > "
                        + "your network > IP settings > Static, enter IP/gateway/DNS there. Opening WiFi settings now.\n");
                sb.append(openSettings("wifi"));
                return sb.toString();
            }
            case "/phone/mac":
                return macInfo();
            case "/phone/mac/random": {
                java.util.Random r = new java.util.Random();
                byte[] b = new byte[6];
                r.nextBytes(b);
                b[0] = (byte) ((b[0] & 0xfc) | 0x02); // locally administered, unicast
                String mac = String.format("%02x:%02x:%02x:%02x:%02x:%02x",
                        b[0], b[1], b[2], b[3], b[4], b[5]);
                return macAttempt(mac);
            }
            case "/phone/mac/custom": {
                String mac = q.getOrDefault("address", body.trim()).toLowerCase();
                if (!mac.matches("([0-9a-f]{2}:){5}[0-9a-f]{2}")) {
                    return "usage: POST /phone/mac/custom?address=02:11:22:33:44:55\n";
                }
                return macAttempt(mac);
            }
            case "/phone/netid":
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
            case "/phone/sensors": {
                android.hardware.SensorManager sm = (android.hardware.SensorManager)
                        context.getSystemService(Context.SENSOR_SERVICE);
                StringBuilder sb = new StringBuilder();
                if (sm != null) {
                    for (android.hardware.Sensor sensor : sm.getSensorList(android.hardware.Sensor.TYPE_ALL)) {
                        sb.append(sensor.getType()).append('\t').append(sensor.getName())
                                .append('\t').append(sensor.getVendor()).append('\n');
                    }
                }
                return sb.toString();
            }
            case "/phone/nfc": {
                android.nfc.NfcAdapter nfc = android.nfc.NfcAdapter.getDefaultAdapter(context);
                return nfc == null ? "no NFC hardware\n"
                        : "nfcEnabled=" + nfc.isEnabled() + "\n";
            }
            case "/phone/usb": {
                android.hardware.usb.UsbManager um = (android.hardware.usb.UsbManager)
                        context.getSystemService(Context.USB_SERVICE);
                StringBuilder sb = new StringBuilder();
                if (um != null) {
                    for (android.hardware.usb.UsbDevice d : um.getDeviceList().values()) {
                        sb.append(d.getDeviceName()).append('\t').append(d.getProductName())
                                .append(" vid=").append(d.getVendorId())
                                .append(" pid=").append(d.getProductId()).append('\n');
                    }
                }
                return sb.length() == 0 ? "no USB devices attached\n" : sb.toString();
            }
            case "/phone/notifications/list":
                return PhoneNotificationListener.recent();
            case "/phone/sms/send": {
                String to = q.getOrDefault("to", "");
                String text = q.getOrDefault("text", body);
                if (to.isEmpty() || text.isEmpty()) return "usage: POST /phone/sms/send?to=+964...&text=hello\n";
                if (!hasPerm(Manifest.permission.SEND_SMS)) return "SEND_SMS not granted (Access tab)\n";
                android.telephony.SmsManager.getDefault().sendTextMessage(to, null, text, null, null);
                return "SMS sent to " + to + "\n";
            }
            case "/phone/call": {
                String number = q.getOrDefault("number", body.trim());
                if (number.isEmpty()) return "usage: POST /phone/call?number=+964...\n";
                Intent i = new Intent(hasPerm(Manifest.permission.CALL_PHONE)
                        ? Intent.ACTION_CALL : Intent.ACTION_DIAL,
                        Uri.parse("tel:" + number));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "call intent started for " + number + "\n";
            }
            case "/phone/contacts": {
                if (!hasPerm(Manifest.permission.READ_CONTACTS)) return "READ_CONTACTS not granted (Access tab)\n";
                String filter = q.getOrDefault("filter", "").toLowerCase();
                StringBuilder sb = new StringBuilder();
                android.database.Cursor c = context.getContentResolver().query(
                        android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                        new String[]{android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                                android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER},
                        null, null, null);
                if (c != null) {
                    while (c.moveToNext() && sb.length() < 50000) {
                        String name = c.getString(0), num = c.getString(1);
                        if (filter.isEmpty() || (name != null && name.toLowerCase().contains(filter))) {
                            sb.append(name).append('\t').append(num).append('\n');
                        }
                    }
                    c.close();
                }
                return sb.length() == 0 ? "no contacts matched\n" : sb.toString();
            }
            case "/phone/camera": {
                Intent i = new Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "camera capture intent opened on phone\n";
            }
            case "/phone/vpn": {
                String state = q.getOrDefault("state", "prepare");
                if (state.equals("stop")) {
                    context.startService(new Intent(context, PhoneVpnService.class).setAction("stop"));
                    return "VPN stub stop requested\n";
                }
                Intent prep = android.net.VpnService.prepare(context);
                if (prep != null) {
                    prep.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(prep);
                    return "VPN consent dialog opened on phone; approve, then POST /phone/vpn?state=start\n";
                }
                context.startService(new Intent(context, PhoneVpnService.class));
                return "VPN stub started (local TUN, no routes; traffic unchanged)\n";
            }
            case "/phone/intent": {
                // POST body JSON {"action":"android.settings.WIFI_SETTINGS","data":"...","package":"..."}
                JSONObject j = new JSONObject(body.isEmpty() ? "{}" : body);
                Intent i = new Intent(j.optString("action", Intent.ACTION_VIEW));
                if (j.has("data")) i.setData(Uri.parse(j.getString("data")));
                if (j.has("package")) i.setPackage(j.getString("package"));
                if (j.has("component")) {
                    String[] c = j.getString("component").split("/", 2);
                    i.setComponent(new ComponentName(c[0], c.length > 1 ? c[1] : ""));
                }
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "intent started: " + i + "\n";
            }
            case "/phone/capabilities":
                return capabilities();
            case "/phone/authority":
                return authorityStatus();
            case "/phone/authority/grant":
                return grantAuthority();
            case "/phone/authority/revoke": {
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to revoke owner authority"
                            + " (device-admin removal via Shizuku)\n";
                return revokeAuthority("1".equals(q.get("full")));
            }
            case "/phone/apps/info": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: GET /phone/apps/info?package=com.example\n";
                return host.hostShell("dumpsys package " + pkg
                        + " | head -n 80; cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER " + pkg, true);
            }
            case "/phone/apps/force-stop": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: POST /phone/apps/force-stop?package=com.example\n";
                if (pkg.equals(context.getPackageName()))
                    return "refused: will not force-stop Cyber Yousf itself\n";
                return host.hostShell("am force-stop " + pkg + "; echo force-stopped " + pkg, true);
            }
            case "/phone/apps/clear-cache": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: POST /phone/apps/clear-cache?package=com.example\n";
                return host.hostShell("pm clear --cache-only " + pkg
                        + " || cmd package clear-cache " + pkg
                        + "; echo cache-clear attempted " + pkg, true);
            }
            case "/phone/apps/install": {
                // NEVER silent: opens the system installer UI; user taps Install.
                String p = q.getOrDefault("path", body.trim());
                File f = new File(p);
                if (!f.isFile() || !p.toLowerCase().endsWith(".apk"))
                    return "usage: POST /phone/apps/install?path=/storage/emulated/0/app.apk"
                            + " (opens installer UI; user must tap Install - never silent)\n";
                Intent i = new Intent(Intent.ACTION_VIEW);
                i.setDataAndType(Uri.fromFile(f),
                        "application/vnd.android.package-archive");
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                context.startActivity(i);
                return "installer UI opened for " + p
                        + " - tap Install on the phone to confirm (never silent)\n";
            }
            case "/phone/settings/get": {
                String ns = q.getOrDefault("ns", "system");
                String key = q.getOrDefault("key", "");
                if (!validNs(ns) || !validKey(key))
                    return "usage: GET /phone/settings/get?ns=system|secure|global&key=screen_brightness\n";
                return host.hostShell("settings get " + ns + " " + key, true);
            }
            case "/phone/settings/set": {
                String ns = q.getOrDefault("ns", "system");
                String key = q.getOrDefault("key", "");
                String value = q.getOrDefault("value", body.trim());
                if (!validNs(ns) || !validKey(key) || !validValue(value))
                    return "usage: POST /phone/settings/set?ns=system|secure|global&key=screen_brightness&value=128"
                            + " (secure/global need Shizuku/root)\n";
                return host.hostShell("settings put " + ns + " " + key + " " + value
                        + "; settings get " + ns + " " + key, true);
            }
            case "/phone/display": {
                StringBuilder sb = new StringBuilder();
                if (q.containsKey("brightness")) {
                    int b = clampInt(q.get("brightness"), 0, 255, -1);
                    if (b < 0) return "usage: POST /phone/display?brightness=0..255&timeout=ms&rotation=0..3\n";
                    sb.append(host.hostShell("settings put system screen_brightness_mode 0;"
                            + " settings put system screen_brightness " + b
                            + "; settings get system screen_brightness", true));
                }
                if (q.containsKey("timeout")) {
                    int t = clampInt(q.get("timeout"), 5000, 1800000, -1);
                    if (t < 0) return "timeout must be 5000..1800000 ms\n";
                    sb.append(host.hostShell("settings put system screen_off_timeout " + t
                            + "; settings get system screen_off_timeout", true));
                }
                if (q.containsKey("rotation")) {
                    int r = clampInt(q.get("rotation"), 0, 3, -1);
                    if (r < 0) return "rotation must be 0..3\n";
                    sb.append(host.hostShell("settings put system accelerometer_rotation 0;"
                            + " settings put system user_rotation " + r
                            + "; settings get system user_rotation", true));
                }
                if (sb.length() == 0)
                    return "usage: POST /phone/display?brightness=0..255&timeout=ms&rotation=0..3\n";
                return sb.toString();
            }
            case "/phone/volume": {
                android.media.AudioManager am = (android.media.AudioManager)
                        context.getSystemService(Context.AUDIO_SERVICE);
                if (am == null) return "no AudioManager\n";
                String stream = q.getOrDefault("stream", "music");
                int st = stream.equals("ring") ? android.media.AudioManager.STREAM_RING
                        : stream.equals("alarm") ? android.media.AudioManager.STREAM_ALARM
                        : stream.equals("notification") ? android.media.AudioManager.STREAM_NOTIFICATION
                        : android.media.AudioManager.STREAM_MUSIC;
                if (q.containsKey("level")) {
                    int lvl = clampInt(q.get("level"), 0, am.getStreamMaxVolume(st), -1);
                    if (lvl < 0) return "level must be 0.." + am.getStreamMaxVolume(st) + "\n";
                    am.setStreamVolume(st, lvl, 0);
                }
                return "stream=" + stream + " level=" + am.getStreamVolume(st)
                        + " max=" + am.getStreamMaxVolume(st) + "\n";
            }
            case "/phone/torch": {
                String state = q.getOrDefault("state", body.trim());
                if (!state.equals("on") && !state.equals("off"))
                    return "usage: POST /phone/torch?state=on|off\n";
                android.hardware.camera2.CameraManager cm =
                        (android.hardware.camera2.CameraManager)
                                context.getSystemService(Context.CAMERA_SERVICE);
                if (cm == null) return "no CameraManager\n";
                for (String id : cm.getCameraIdList()) {
                    android.hardware.camera2.CameraCharacteristics ch =
                            cm.getCameraCharacteristics(id);
                    Boolean flash = ch.get(android.hardware.camera2
                            .CameraCharacteristics.FLASH_INFO_AVAILABLE);
                    if (flash != null && flash) {
                        cm.setTorchMode(id, state.equals("on"));
                        return "torch " + state + " (camera " + id + ")\n";
                    }
                }
                return "no flash unit found\n";
            }
            case "/phone/vibrate": {
                int ms = clampInt(q.getOrDefault("ms", "300"), 1, 5000, 300);
                android.os.Vibrator vib = (android.os.Vibrator)
                        context.getSystemService(Context.VIBRATOR_SERVICE);
                if (vib == null) return "no vibrator\n";
                if (Build.VERSION.SDK_INT >= 26) {
                    vib.vibrate(android.os.VibrationEffect.createOneShot(ms,
                            android.os.VibrationEffect.DEFAULT_AMPLITUDE));
                } else {
                    vib.vibrate(ms);
                }
                return "vibrated " + ms + "ms\n";
            }
            case "/phone/wallpaper": {
                String p = q.getOrDefault("path", body.trim());
                File f = new File(p);
                if (!f.isFile()) return "usage: POST /phone/wallpaper?path=/storage/emulated/0/pic.jpg\n";
                try (FileInputStream fis = new FileInputStream(f)) {
                    android.app.WallpaperManager.getInstance(context).setStream(fis);
                }
                return "wallpaper set from " + p + "\n";
            }
            case "/phone/sensors/read":
                return sensorsRead(clampInt(q.getOrDefault("seconds", "2"), 1, 5, 2));
            case "/phone/telephony":
                return telephonyInfo();
            case "/phone/processes":
                return host.hostShell("ps -A -o PID,PPID,USER,NAME 2>/dev/null | head -n 60"
                        + " || ps | head -n 60", true);
            case "/phone/logcat": {
                int lines = clampInt(q.getOrDefault("lines", "100"), 1, 500, 100);
                String tag = q.getOrDefault("tag", "");
                String prio = q.getOrDefault("priority", "");
                if (!tag.isEmpty() && !tag.matches("[A-Za-z0-9_.-]{1,64}"))
                    return "usage: GET /phone/logcat?lines=100[&tag=ActivityManager&priority=I|D|W|E|F|V]\n";
                if (!prio.isEmpty() && !prio.matches("[VDIWEF]"))
                    return "priority must be one of V D I W E F\n";
                String cmd = "logcat -d -t " + lines;
                if (!tag.isEmpty())
                    cmd += " -s " + tag + ":" + (prio.isEmpty() ? "V" : prio) + " *:S";
                else if (!prio.isEmpty())
                    cmd += " *:" + prio;
                return host.hostShell(cmd, true);
            }
            case "/phone/files/mkdir": {
                String p = q.getOrDefault("path", body.trim());
                File f = sdcardFile(p);
                if (f == null) return "path must be under /storage/emulated/0\n";
                return "mkdir " + p + " -> " + (f.isDirectory() || f.mkdirs()) + "\n";
            }
            case "/phone/files/move": {
                File from = sdcardFile(q.getOrDefault("from", ""));
                File to = sdcardFile(q.getOrDefault("to", ""));
                if (from == null || to == null || !from.exists())
                    return "usage: POST /phone/files/move?from=/storage/emulated/0/a&to=/storage/emulated/0/b (both under sdcard)\n";
                if (to.getParentFile() != null) to.getParentFile().mkdirs();
                return "move -> " + from.renameTo(to) + " " + to.getPath() + "\n";
            }
            case "/phone/files/delete": {
                File f = sdcardFile(q.getOrDefault("path", body.trim()));
                if (f == null || !f.exists())
                    return "usage: POST /phone/files/delete?path=/storage/emulated/0/x&confirm=1 (sdcard only)\n";
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to delete " + f.getPath() + "\n";
                return "deleted " + f.getPath() + " -> " + deleteTree(f) + "\n";
            }
            case "/phone/media": {
                String kind = q.getOrDefault("kind", "images");
                int limit = clampInt(q.getOrDefault("limit", "30"), 1, 200, 30);
                return mediaList(kind, limit);
            }
            case "/phone/sms/list":
                return smsList(clampInt(q.getOrDefault("limit", "30"), 1, 200, 30));
            case "/phone/calls":
                return callsList(clampInt(q.getOrDefault("limit", "30"), 1, 200, 30));
            case "/phone/calendar":
                return calendarList(clampInt(q.getOrDefault("limit", "30"), 1, 200, 30));
            case "/phone/alarm": {
                int hour = clampInt(q.getOrDefault("hour", "-1"), 0, 23, -1);
                int minute = clampInt(q.getOrDefault("minute", "0"), 0, 59, -1);
                if (hour < 0 || minute < 0)
                    return "usage: POST /phone/alarm?hour=7&minute=30&label=wake\n";
                Intent i = new Intent(android.provider.AlarmClock.ACTION_SET_ALARM)
                        .putExtra(android.provider.AlarmClock.EXTRA_HOUR, hour)
                        .putExtra(android.provider.AlarmClock.EXTRA_MINUTES, minute)
                        .putExtra(android.provider.AlarmClock.EXTRA_MESSAGE,
                                q.getOrDefault("label", "Cyber Yousf"))
                        .putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI, false)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "alarm UI opened " + hour + ":" + minute + " (confirm on phone)\n";
            }
            case "/phone/timer": {
                int secs = clampInt(q.getOrDefault("seconds", "-1"), 1, 86400, -1);
                if (secs < 0) return "usage: POST /phone/timer?seconds=300&label=tea\n";
                Intent i = new Intent(android.provider.AlarmClock.ACTION_SET_TIMER)
                        .putExtra(android.provider.AlarmClock.EXTRA_LENGTH, secs)
                        .putExtra(android.provider.AlarmClock.EXTRA_MESSAGE,
                                q.getOrDefault("label", "Cyber Yousf"))
                        .putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI, false)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "timer UI opened " + secs + "s (confirm on phone)\n";
            }
            case "/phone/open-url": {
                String url = q.getOrDefault("url", body.trim());
                if (!url.startsWith("http://") && !url.startsWith("https://"))
                    return "usage: POST /phone/open-url?url=https://example.com\n";
                Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(i);
                return "opened " + url + "\n";
            }
            case "/phone/share": {
                String text = q.getOrDefault("text", body);
                if (text.isEmpty()) return "usage: POST /phone/share body=text\n";
                Intent i = new Intent(Intent.ACTION_SEND)
                        .setType("text/plain")
                        .putExtra(Intent.EXTRA_TEXT, text)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(Intent.createChooser(i, "Share")
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                return "share chooser opened on phone\n";
            }


            case "/phone/fast/mode": {
                String m = q.getOrDefault("m", body.trim()).toLowerCase();
                if (!m.equals("dry")&&!m.equals("background")&&!m.equals("drive")&&!m.equals("guide"))
                    return "usage: POST /phone/fast/mode?m=dry|background|drive|guide\n";
                PhoneAccessibilityService.mode = m;
                return "mode=" + m + "\n";
            }
            case "/phone/tool/desktop_observe": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String snap = svc.snapshot();
                return snap + "bytes=" + snap.length() + " ms="
                    + (System.currentTimeMillis()-t0) + " mode="
                    + PhoneAccessibilityService.mode + "\n";
            }
            case "/phone/tool/overlay_annotate": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return svc.annotate(q.getOrDefault("text", body.trim())) + "\n";
            }
            case "/phone/tool/session_status":
                return "mode=" + PhoneAccessibilityService.mode + " stopped="
                    + PhoneAccessibilityService.stopped + " a11y="
                    + (PhoneAccessibilityService.instance!=null) + "\n";
            case "/phone/tool/session_stop":
                PhoneAccessibilityService.stopped = true;
                return "STOPPED (execution halts between steps)\n";
            case "/phone/tool/session_resume":
                PhoneAccessibilityService.stopped = false;
                return "RESUMED mode=" + PhoneAccessibilityService.mode + "\n";
            case "/phone/fast/do": {
                // Instant no-model commands: scroll down/up, back, home,
                // open <pkg>, tap <text>
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String cmd = q.getOrDefault("cmd", body.trim()).trim();
                String low = cmd.toLowerCase(); String r;
                if (low.equals("scroll down")) r = svc.scrollDir(true);
                else if (low.equals("scroll up")) r = svc.scrollDir(false);
                else if (low.equals("back")) r = "back -> " + svc.global("back");
                else if (low.equals("home")) r = "home -> " + svc.global("home");
                else if (low.startsWith("open ")) r = launchApp(cmd.substring(5).trim()).trim();
                else if (low.startsWith("tap ")) r = svc.clickTarget(cmd.substring(4).trim());
                else r = "usage: scroll down|scroll up|back|home|open <pkg>|tap <text>";
                return r + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }

            case "/phone/fast/shellbatch": {
                // Many shell commands, ONE call, compact capped output each.
                long t0 = System.currentTimeMillis();
                StringBuilder out = new StringBuilder(); int i = 0;
                for (String line : body.split("\n")) {
                    String c = line.trim(); if (c.isEmpty()) continue;
                    i++;
                    String r = host.hostShell(c, true);
                    if (r.length() > 600) r = r.substring(0,600) + "...[capped]\n";
                    out.append("== ").append(i).append(": ").append(c).append("\n").append(r);
                }
                return out.toString() + "ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/fast/snapshot": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String snap = svc.snapshot();
                return snap + "ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/fast/click": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                java.util.Set<String> before = svc.signatures();
                String r = q.containsKey("id")
                    ? svc.clickId(clampInt(q.get("id"),0,1000,-1))
                    : svc.clickTarget(q.getOrDefault("text", body.trim()));
                sleepMs(200);
                return r + " window=" + svc.windowPackage() + " " + svc.diff(before)
                    + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/fast/type": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return svc.typeFocused(body) + "\n";
            }
            case "/phone/fast/back":
            case "/phone/fast/home": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String a = path.endsWith("back") ? "back" : "home";
                java.util.Set<String> before = svc.signatures();
                boolean ok = svc.global(a); sleepMs(200);
                return a + " -> " + ok + " window=" + svc.windowPackage()
                    + " " + svc.diff(before) + "\n";
            }
            case "/phone/fast/scroll": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                java.util.Set<String> before = svc.signatures();
                String r = svc.scrollDir(!"up".equals(q.getOrDefault("dir","down")));
                sleepMs(200);
                return r + " " + svc.diff(before) + "\n";
            }
            case "/phone/fast/open": {
                String pkg = q.getOrDefault("package", body.trim());
                return launchApp(pkg);
            }
            case "/phone/fast/wait": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String text = q.getOrDefault("text", body.trim());
                int secs = clampInt(q.getOrDefault("seconds","10"),1,60,10);
                long t0 = System.currentTimeMillis();
                boolean found = svc.waitNode(text, secs);
                return "wait \"" + text + "\" -> " + found + " ms="
                    + (System.currentTimeMillis()-t0) + " window="
                    + svc.windowPackage() + "\n";
            }
            case "/phone/tool/desktop_act":
            case "/phone/fast/batch": {
                // One call, many steps: click:OK / id:3 / wait:Text:5 /
                // type:hello / back / home / scroll:down / open:com.pkg
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                java.util.Set<String> before = svc.signatures();
                StringBuilder out = new StringBuilder();
                int step = 0;
                for (String line : body.split("\n")) {
                    String s2 = line.trim(); if (s2.isEmpty()) continue;
                    step++;
                    if (PhoneAccessibilityService.stopped) { out.append("STOPPED at step ").append(step).append("\n"); break; }
                    if (PhoneAccessibilityService.mode.equals("dry")) { out.append(step).append(". PLAN ").append(s2).append("\n"); continue; }
                    String r;
                    try {
                        if (s2.startsWith("click:")) r = PhoneAccessibilityService.mode.equals("guide") ? svc.annotate(s2.substring(6)) : svc.clickTarget(s2.substring(6));
                        else if (s2.startsWith("id:"))
                            r = svc.clickId(Integer.parseInt(s2.substring(3).trim()));
                        else if (s2.startsWith("wait:")) {
                            String rest = s2.substring(5);
                            int ci = rest.lastIndexOf(':');
                            int secs = 10; String txt = rest;
                            if (ci > 0) { try { secs = Integer.parseInt(rest.substring(ci+1));
                                txt = rest.substring(0, ci); } catch (Exception e) {} }
                            r = "wait " + txt + " -> " + svc.waitNode(txt, secs);
                        }
                        else if (s2.startsWith("type:")) r = svc.typeFocused(s2.substring(5));
                        else if (s2.equals("back")) r = "back -> " + svc.global("back");
                        else if (s2.equals("home")) r = "home -> " + svc.global("home");
                        else if (s2.startsWith("scroll:"))
                            r = svc.scrollDir(!s2.endsWith("up"));
                        else if (s2.startsWith("open:"))
                            r = launchApp(s2.substring(5).trim()).trim();
                        else r = "FAIL unknown-step: " + s2;
                    } catch (Exception e) { r = "FAIL " + e.getMessage(); }
                    out.append(step).append(". ").append(r).append('\n');
                    if (r.startsWith("FAIL") || r.startsWith("AMBIGUOUS")
                            || r.contains("-> false")) break;
                    sleepMs(150);
                }
                return out.toString() + "window=" + svc.windowPackage() + " "
                    + svc.diff(before) + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/ui/text": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return "window=" + svc.windowPackage() + "\n" + svc.dumpText();
            }
            case "/phone/ui/click": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String text = q.getOrDefault("text", body.trim());
                if (text.isEmpty()) return "usage: POST /phone/ui/click?text=OK\n";
                String before = svc.windowPackage();
                boolean ok = svc.clickTextFast(text);
                // verify after execution (fast, no blind retry)
                try { Thread.sleep(250); } catch (InterruptedException ignored) { }
                return "click \"" + text + "\" -> " + ok
                        + " windowBefore=" + before
                        + " windowAfter=" + svc.windowPackage()
                        + " stillVisible=" + svc.hasText(text) + "\n";
            }
            case "/phone/ui/clickxy": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                int x = clampInt(q.getOrDefault("x", "-1"), 0, 10000, -1);
                int y = clampInt(q.getOrDefault("y", "-1"), 0, 10000, -1);
                if (x < 0 || y < 0)
                    return "usage: POST /phone/ui/clickxy?x=540&y=1200[&long=1]\n";
                boolean ok = svc.clickXy(x, y, "1".equals(q.get("long")));
                try { Thread.sleep(250); } catch (InterruptedException ignored) { }
                return "clickxy " + x + "," + y + " -> " + ok
                        + " windowAfter=" + svc.windowPackage() + "\n";
            }
            case "/phone/ui/swipe": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                int x1 = clampInt(q.getOrDefault("x1", "-1"), 0, 10000, -1);
                int y1 = clampInt(q.getOrDefault("y1", "-1"), 0, 10000, -1);
                int x2 = clampInt(q.getOrDefault("x2", "-1"), 0, 10000, -1);
                int y2 = clampInt(q.getOrDefault("y2", "-1"), 0, 10000, -1);
                int ms = clampInt(q.getOrDefault("ms", "300"), 50, 2000, 300);
                if (x1 < 0 || y1 < 0 || x2 < 0 || y2 < 0)
                    return "usage: POST /phone/ui/swipe?x1=&y1=&x2=&y2=&ms=300\n";
                return "swipe -> " + svc.swipe(x1, y1, x2, y2, ms)
                        + " windowAfter=" + svc.windowPackage() + "\n";
            }
            case "/phone/ui/wait": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String text = q.getOrDefault("text", "");
                int secs = clampInt(q.getOrDefault("seconds", "10"), 1, 60, 10);
                if (text.isEmpty()) return "usage: GET /phone/ui/wait?text=OK&seconds=10\n";
                long t0 = System.currentTimeMillis();
                boolean found = svc.waitText(text, secs);
                return "wait \"" + text + "\" -> " + found + " in "
                        + (System.currentTimeMillis() - t0) + "ms window="
                        + svc.windowPackage() + "\n";
            }

            // ---- v3.23: dedicated validated Shizuku endpoints ----
            // Same authority as /phone/shell (Shizuku uid 2000 / root),
            // but typed + validated + concise, confirm=1 for
            // destructive actions. Real exit/output always returned;
            // Android/OEM rejections are reported, never faked.
            case "/phone/pm/list": {
                String type = q.getOrDefault("type", "third");
                String flag = type.equals("system") ? " -s"
                        : type.equals("all") ? "" : " -3";
                String filter = q.getOrDefault("filter", "");
                if (!filter.isEmpty() && !filter.matches("[A-Za-z0-9_.-]{1,64}"))
                    return "usage: GET /phone/pm/list?type=third|system|all&filter=x\\n";
                String cmd = "pm list packages" + flag;
                if (!filter.isEmpty()) cmd += " | grep -i " + filter;
                return host.hostShell(cmd + " | head -n 300", true);
            }
            case "/phone/pm/path": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: GET /phone/pm/path?package=com.example\\n";
                return host.hostShell("pm path " + pkg, true);
            }
            case "/phone/pm/grant":
            case "/phone/pm/revoke": {
                boolean grant = path.endsWith("grant");
                String pkg = q.getOrDefault("package", "");
                String perm = q.getOrDefault("permission", "");
                if (!validPkg(pkg) || !validPerm(perm))
                    return "usage: POST /phone/pm/" + (grant ? "grant" : "revoke?confirm=1")
                            + "&package=com.example&permission=android.permission.CAMERA\\n";
                if (!grant && !"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to revoke " + perm + " from " + pkg + "\\n";
                return host.hostShell("pm " + (grant ? "grant " : "revoke ")
                        + pkg + " " + perm + "; echo pm-" + (grant ? "grant" : "revoke")
                        + " done " + pkg + " " + perm, true);
            }
            case "/phone/pm/enable":
            case "/phone/pm/disable": {
                boolean enable = path.endsWith("enable");
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg))
                    return "usage: POST /phone/pm/" + (enable ? "enable" : "disable?confirm=1")
                            + "&package=com.example\\n";
                String own = ownPkgRefusal(pkg, enable ? "enable" : "disable");
                if (own != null) return own;
                if (!enable && !"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to disable " + pkg
                            + " (system apps may be rejected by Android)\\n";
                return host.hostShell(enable
                        ? "pm enable " + pkg
                        : "pm disable-user --user 0 " + pkg, true);
            }
            case "/phone/pm/clear": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: POST /phone/pm/clear?package=com.example&confirm=1\\n";
                String own = ownPkgRefusal(pkg, "clear data of");
                if (own != null) return own;
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 - pm clear DELETES all data of " + pkg + "\\n";
                return host.hostShell("pm clear " + pkg, true);
            }
            case "/phone/pm/compile": {
                String pkg = q.getOrDefault("package", body.trim());
                String mode = q.getOrDefault("mode", "speed");
                if (!validPkg(pkg) || !(mode.equals("speed") || mode.equals("verify")
                        || mode.equals("quicken")))
                    return "usage: POST /phone/pm/compile?package=com.example&mode=speed|verify|quicken (slow)\\n";
                return host.hostShell("cmd package compile -m " + mode + " -f " + pkg, true);
            }
            case "/phone/appops/get": {
                String pkg = q.getOrDefault("package", body.trim());
                String op = q.getOrDefault("op", "");
                if (!validPkg(pkg) || (!op.isEmpty() && !validOp(op)))
                    return "usage: GET /phone/appops/get?package=com.example[&op=CAMERA]\\n";
                return host.hostShell("cmd appops get " + pkg
                        + (op.isEmpty() ? "" : " " + op), true);
            }
            case "/phone/appops/set": {
                String pkg = q.getOrDefault("package", "");
                String op = q.getOrDefault("op", "");
                String mode = q.getOrDefault("mode", "");
                if (!validPkg(pkg) || !validOp(op) || !(mode.equals("allow")
                        || mode.equals("ignore") || mode.equals("deny")
                        || mode.equals("default")))
                    return "usage: POST /phone/appops/set?package=&op=CAMERA&mode=allow|ignore|deny|default&confirm=1\\n";
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to set appop " + op + "=" + mode
                            + " for " + pkg + "\\n";
                return host.hostShell("cmd appops set " + pkg + " " + op + " " + mode
                        + "; cmd appops get " + pkg + " " + op, true);
            }
            case "/phone/appops/reset": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: POST /phone/appops/reset?package=com.example&confirm=1\\n";
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to reset all appops of " + pkg + "\\n";
                return host.hostShell("cmd appops reset " + pkg, true);
            }
            case "/phone/settings/list": {
                String ns = q.getOrDefault("ns", "system");
                String filter = q.getOrDefault("filter", "");
                if (!validNs(ns) || (!filter.isEmpty()
                        && !filter.matches("[A-Za-z0-9_.-]{1,64}")))
                    return "usage: GET /phone/settings/list?ns=system|secure|global[&filter=brightness]\\n";
                String cmd = "settings list " + ns;
                if (!filter.isEmpty()) cmd += " | grep -i " + filter;
                return host.hostShell(cmd + " | head -n 200", true);
            }
            case "/phone/settings/delete": {
                String ns = q.getOrDefault("ns", "system");
                String key = q.getOrDefault("key", "");
                if (!validNs(ns) || !validKey(key))
                    return "usage: POST /phone/settings/delete?ns=&key=&confirm=1\\n";
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 to delete " + ns + "/" + key + "\\n";
                return host.hostShell("settings delete " + ns + " " + key
                        + "; settings get " + ns + " " + key, true);
            }
            case "/phone/settings/preset": {
                String name = q.getOrDefault("name", body.trim());
                String cmd;
                switch (name) {
                    case "dark": cmd = "cmd uimode night yes; cmd uimode night"; break;
                    case "light": cmd = "cmd uimode night no; cmd uimode night"; break;
                    case "dnd-on": cmd = "settings put global zen_mode 1; settings get global zen_mode"; break;
                    case "dnd-off": cmd = "settings put global zen_mode 0; settings get global zen_mode"; break;
                    case "airplane-on":
                        cmd = "settings put global airplane_mode_on 1; am broadcast -a android.intent.action.AIRPLANE_MODE --ez state true; settings get global airplane_mode_on"; break;
                    case "airplane-off":
                        cmd = "settings put global airplane_mode_on 0; am broadcast -a android.intent.action.AIRPLANE_MODE --ez state false; settings get global airplane_mode_on"; break;
                    case "wifi-on": cmd = "svc wifi enable; settings get global wifi_on"; break;
                    case "wifi-off": cmd = "svc wifi disable; settings get global wifi_on"; break;
                    case "data-on": cmd = "svc data enable; settings get global mobile_data"; break;
                    case "data-off": cmd = "svc data disable; settings get global mobile_data"; break;
                    default:
                        return "usage: POST /phone/settings/preset?name=dark|light|dnd-on|dnd-off|airplane-on|airplane-off|wifi-on|wifi-off|data-on|data-off"
                                + " (svc/airplane are often rejected on new Android/OEM - real result returned)\\n";
                }
                return host.hostShell(cmd, true);
            }
            case "/phone/am/start":
            case "/phone/am/stopservice": {
                boolean start = path.endsWith("start");
                String comp = q.getOrDefault("component", body.trim());
                if (!validComponent(comp))
                    return "usage: POST /phone/am/" + (start ? "start" : "stopservice")
                            + "?component=com.example/.MainActivity (exported components only)\\n";
                return host.hostShell("am " + (start ? "start -n " : "stopservice -n ")
                        + comp, true);
            }
            case "/phone/am/broadcast": {
                String action = q.getOrDefault("action", "");
                String comp = q.getOrDefault("component", "");
                if (!validAction(action) || (!comp.isEmpty() && !validComponent(comp)))
                    return "usage: POST /phone/am/broadcast?action=com.example.ACTION[&component=com.example/.Receiver]\\n";
                return host.hostShell("am broadcast -a " + action
                        + (comp.isEmpty() ? "" : " -n " + comp), true);
            }
            case "/phone/am/kill": {
                String pkg = q.getOrDefault("package", body.trim());
                if (!validPkg(pkg)) return "usage: POST /phone/am/kill?package=com.example\\n";
                String own = ownPkgRefusal(pkg, "kill");
                if (own != null) return own;
                return host.hostShell("am kill " + pkg + "; echo kill attempted " + pkg, true);
            }
            case "/phone/am/kill-all": {
                if (!"1".equals(q.get("confirm")))
                    return "refused: add confirm=1 for am kill-all (kills background processes)\\n";
                return host.hostShell("am kill-all; echo kill-all done", true);
            }
            case "/phone/cmd/activity-top":
                return host.hostShell("dumpsys activity top | head -n 60", true);
            case "/phone/cmd/jobscheduler": {
                String pkg = q.getOrDefault("package", "");
                if (!pkg.isEmpty() && !validPkg(pkg))
                    return "usage: GET /phone/cmd/jobscheduler[?package=com.example]\\n";
                return host.hostShell("dumpsys jobscheduler"
                        + (pkg.isEmpty() ? " | head -n 80" : " | grep -i " + pkg + " | head -n 60"), true);
            }
            case "/phone/cmd/alarm":
                return host.hostShell("dumpsys alarm | head -n 80", true);
            case "/phone/cmd/shortcut":
                return host.hostShell("cmd shortcut get-default-launcher; dumpsys shortcut | head -n 40", true);
            case "/phone/cmd/role":
                return host.hostShell("dumpsys role | head -n 80", true);
            case "/phone/cmd/notification":
                return host.hostShell("cmd notification list | head -n 80", true);
            case "/phone/cmd/statusbar": {
                String action = q.getOrDefault("action", "expand");
                if (!action.equals("expand") && !action.equals("collapse"))
                    return "usage: POST /phone/cmd/statusbar?action=expand|collapse\\n";
                return host.hostShell("cmd statusbar "
                        + (action.equals("expand") ? "expand-notifications" : "collapse"), true);
            }
            case "/phone/cmd/thermal":
                return host.hostShell("dumpsys thermalservice | head -n 60", true);
            case "/phone/cmd/power":
                return host.hostShell("dumpsys power | head -n 60", true);
            case "/phone/dumpsys": {
                String svcName = q.getOrDefault("service", "");
                String pkg = q.getOrDefault("package", "");
                int lines = clampInt(q.getOrDefault("lines", "80"), 5, 300, 80);
                String cmd;
                switch (svcName) {
                    case "battery": cmd = "dumpsys battery"; break;
                    case "power": cmd = "dumpsys power"; break;
                    case "wifi": cmd = "dumpsys wifi"; break;
                    case "connectivity": cmd = "dumpsys connectivity"; break;
                    case "activity-top": cmd = "dumpsys activity top"; break;
                    case "usagestats": cmd = "dumpsys usagestats"; break;
                    case "notification": cmd = "dumpsys notification"; break;
                    case "meminfo":
                        if (!validPkg(pkg)) return "usage: GET /phone/dumpsys?service=meminfo&package=com.example\\n";
                        cmd = "dumpsys meminfo " + pkg; break;
                    case "gfxinfo":
                        if (!validPkg(pkg)) return "usage: GET /phone/dumpsys?service=gfxinfo&package=com.example\\n";
                        cmd = "dumpsys gfxinfo " + pkg; break;
                    default:
                        return "usage: GET /phone/dumpsys?service=battery|power|wifi|connectivity|activity-top|usagestats|notification|meminfo|gfxinfo[&package=&lines=80]\\n";
                }
                return host.hostShell(cmd + " | head -n " + lines, true);
            }
            case "/phone/getprop": {
                String filter = q.getOrDefault("filter", "");
                if (!filter.isEmpty() && !filter.matches("[A-Za-z0-9_.-]{1,64}"))
                    return "usage: GET /phone/getprop[?filter=ro.product]\\n";
                return host.hostShell("getprop"
                        + (filter.isEmpty() ? " | head -n 120" : " | grep -i " + filter), true);
            }
            case "/phone/input/tap": {
                int x = clampInt(q.getOrDefault("x", "-1"), 0, 10000, -1);
                int y = clampInt(q.getOrDefault("y", "-1"), 0, 10000, -1);
                if (x < 0 || y < 0) return "usage: POST /phone/input/tap?x=540&y=1200\\n";
                return host.hostShell("input tap " + x + " " + y + "; echo tap " + x + "," + y, true);
            }
            case "/phone/input/swipe": {
                int x1 = clampInt(q.getOrDefault("x1", "-1"), 0, 10000, -1);
                int y1 = clampInt(q.getOrDefault("y1", "-1"), 0, 10000, -1);
                int x2 = clampInt(q.getOrDefault("x2", "-1"), 0, 10000, -1);
                int y2 = clampInt(q.getOrDefault("y2", "-1"), 0, 10000, -1);
                int ms = clampInt(q.getOrDefault("ms", "300"), 50, 5000, 300);
                if (x1 < 0 || y1 < 0 || x2 < 0 || y2 < 0)
                    return "usage: POST /phone/input/swipe?x1=&y1=&x2=&y2=&ms=300\\n";
                return host.hostShell("input swipe " + x1 + " " + y1 + " " + x2 + " " + y2
                        + " " + ms + "; echo swipe done", true);
            }
            case "/phone/input/keyevent": {
                String code = q.getOrDefault("code", body.trim());
                if (!code.matches("[0-9]{1,4}|KEYCODE_[A-Z0-9_]{1,40}"))
                    return "usage: POST /phone/input/keyevent?code=KEYCODE_HOME|3\\n";
                return host.hostShell("input keyevent " + code + "; echo keyevent " + code, true);
            }
            case "/phone/input/text": {
                String text = body.isEmpty() ? q.getOrDefault("text", "") : body;
                if (text.isEmpty() || text.length() > 500)
                    return "usage: POST /phone/input/text body=text to type (max 500 chars)\\n";
                String enc = text.replace(" ", "%s");
                return host.hostShell("input text " + shellQuote(enc) + "; echo text sent", true);
            }
            case "/phone/screen/capture": {
                String p = q.getOrDefault("path",
                        "/storage/emulated/0/Pictures/cyber-" + System.currentTimeMillis() + ".png");
                File f = sdcardPath(p, false);
                if (f == null || !p.toLowerCase().endsWith(".png"))
                    return "usage: POST /phone/screen/capture[?path=/storage/emulated/0/Pictures/x.png]"
                            + " (protected/banking screens may come out black)\\n";
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                return host.hostShell("screencap -p " + shellQuote(f.getPath())
                        + "; ls -l " + shellQuote(f.getPath()), true);
            }
            case "/phone/screen/record": {
                int secs = clampInt(q.getOrDefault("seconds", "10"), 1, 30, 10);
                String p = q.getOrDefault("path",
                        "/storage/emulated/0/Movies/cyber-" + System.currentTimeMillis() + ".mp4");
                File f = sdcardPath(p, false);
                if (f == null || !p.toLowerCase().endsWith(".mp4"))
                    return "usage: POST /phone/screen/record?seconds=1..30[&path=/storage/emulated/0/Movies/x.mp4]\\n";
                if (f.getParentFile() != null) f.getParentFile().mkdirs();
                return host.hostShell("screenrecord --time-limit " + secs + " "
                        + shellQuote(f.getPath()) + "; ls -l " + shellQuote(f.getPath()), true);
            }
            case "/phone/ui/dump": {
                String p = "/storage/emulated/0/cyber-ui.xml";
                return host.hostShell("uiautomator dump --compressed " + p
                        + " >/dev/null 2>&1; head -c 20000 " + p + "; echo; echo [dump: " + p + "]", true);
            }
            case "/phone/files/stat": {
                File f = sdcardPath(q.getOrDefault("path", ""), true);
                if (f == null) return "usage: GET /phone/files/stat?path=/storage/emulated/0/x (sdcard only)\\n";
                return host.hostShell("stat " + shellQuote(f.getPath())
                        + " 2>/dev/null || ls -ld " + shellQuote(f.getPath()), true);
            }
            case "/phone/files/du": {
                File f = sdcardPath(q.getOrDefault("path", ""), true);
                if (f == null) return "usage: GET /phone/files/du?path=/storage/emulated/0/Download (sdcard only)\\n";
                return host.hostShell("du -sh " + shellQuote(f.getPath())
                        + " 2>/dev/null | head -n 5", true);
            }
            case "/phone/files/find": {
                File f = sdcardPath(q.getOrDefault("path", "/storage/emulated/0"), true);
                String name = q.getOrDefault("name", "");
                int limit = clampInt(q.getOrDefault("limit", "50"), 1, 300, 50);
                if (f == null || !name.matches("[A-Za-z0-9_. -]{1,64}"))
                    return "usage: GET /phone/files/find?path=/storage/emulated/0&name=photo&limit=50 (sdcard only)\\n";
                return host.hostShell("find " + shellQuote(f.getPath())
                        + " -maxdepth 4 -iname " + shellQuote("*" + name + "*")
                        + " 2>/dev/null | head -n " + limit, true);
            }
            case "/phone/content/query": {
                String kind = q.getOrDefault("kind", "images");
                int limit = clampInt(q.getOrDefault("limit", "30"), 1, 200, 30);
                String uri;
                switch (kind) {
                    case "images": uri = "content://media/external/images/media"; break;
                    case "video": uri = "content://media/external/video/media"; break;
                    case "audio": uri = "content://media/external/audio/media"; break;
                    case "downloads": uri = "content://downloads/all_downloads"; break;
                    default: return "usage: GET /phone/content/query?kind=images|video|audio|downloads&limit=30\\n";
                }
                return host.hostShell("content query --uri " + uri
                        + " --projection _id:_display_name:_size 2>&1 | head -n " + limit, true);
            }
            // ---- v3.23 awesome-shizuku basis additions ----
            // Reference: https://github.com/timschneeb/awesome-shizuku
            // (capability map only; no code copied, no APK downloads).
            case "/phone/display/overscan": {
                if ("1".equals(q.get("reset")))
                    return host.hostShell("wm overscan reset; wm overscan", true);
                int l = clampInt(q.get("left"), 0, 500, -1);
                int t = clampInt(q.get("top"), 0, 500, -1);
                int r = clampInt(q.get("right"), 0, 500, -1);
                int b = clampInt(q.get("bottom"), 0, 500, -1);
                if (l < 0 || t < 0 || r < 0 || b < 0)
                    return "usage: POST /phone/display/overscan?left=0&top=0&right=0&bottom=0"
                            + " or ?reset=1 (OEM may ignore; real result returned)\n";
                return host.hostShell("wm overscan " + l + "," + t + ","
                        + r + "," + b + "; wm overscan", true);
            }
            case "/phone/display/refresh": {
                String v = q.getOrDefault("hz", "");
                if (!v.matches("[0-9]{2,3}(\\.[0-9])?"))
                    return "usage: POST /phone/display/refresh?hz=60|90|120"
                            + " (peak/min refresh settings; OEM may ignore)\n";
                return host.hostShell("settings put system peak_refresh_rate " + v
                        + "; settings put system min_refresh_rate " + v
                        + "; settings get system peak_refresh_rate", true);
            }
            case "/phone/power/battery-saver": {
                String st = q.getOrDefault("state", "");
                if (!st.equals("on") && !st.equals("off"))
                    return "usage: POST /phone/power/battery-saver?state=on|off\n";
                int v = st.equals("on") ? 1 : 0;
                return host.hostShell("settings put global low_power " + v
                        + "; cmd power set-adaptive-power-saver-enabled "
                        + (v == 1) + "; settings get global low_power", true);
            }
            case "/phone/power/doze-whitelist": {
                String action = q.getOrDefault("action", "list");
                String pkg = q.getOrDefault("package", "");
                if (action.equals("list"))
                    return host.hostShell(
                            "dumpsys deviceidle whitelist | head -n 80", true);
                if ((!action.equals("add") && !action.equals("remove"))
                        || !validPkg(pkg))
                    return "usage: GET /phone/power/doze-whitelist?action=list"
                            + " POST ?action=add|remove&package=com.x\n";
                return host.hostShell("dumpsys deviceidle whitelist "
                        + (action.equals("add") ? "+" : "-") + pkg
                        + "; dumpsys deviceidle whitelist | grep -F " + pkg, true);
            }
            case "/phone/power/doze": {
                String st = q.getOrDefault("state", "status");
                switch (st) {
                    case "status":
                        return host.hostShell("dumpsys deviceidle | head -n 40", true);
                    case "unforce":
                        return host.hostShell("dumpsys deviceidle unforce", true);
                    case "force-idle":
                        if (!"1".equals(q.get("confirm")))
                            return "refused: add confirm=1 to force doze idle\n";
                        return host.hostShell("dumpsys deviceidle force-idle", true);
                    default:
                        return "usage: GET /phone/power/doze?state=status"
                                + " POST ?state=unforce|force-idle&confirm=1\n";
                }
            }
            case "/phone/qs/tiles":
                return host.hostShell("settings get secure sysui_qs_tiles"
                        + "; cmd statusbar get-tile 2>&1 | head -n 5", true);
            case "/phone/qs/click": {
                String tile = q.getOrDefault("tile", "");
                if (!tile.matches("[A-Za-z0-9_./:()-]{1,120}"))
                    return "usage: POST /phone/qs/click?tile=wifi"
                            + " (tile spec from /phone/qs/tiles; OEM may reject)\n";
                return host.hostShell("cmd statusbar click-tile "
                        + shellQuote(tile) + "; echo qs click " + shellQuote(tile), true);
            }
            case "/phone/input/ime": {
                String id = q.getOrDefault("id", "");
                if (id.isEmpty())
                    return host.hostShell("ime list -s 2>/dev/null | head -n 40"
                            + "; settings get secure default_input_method", true);
                if (!id.matches("[A-Za-z0-9_./]{1,160}"))
                    return "usage: GET /phone/input/ime"
                            + " POST /phone/input/ime?id=com.pkg/.ImeService\n";
                return host.hostShell("ime enable " + shellQuote(id)
                        + "; ime set " + shellQuote(id)
                        + "; settings get secure default_input_method", true);
            }
            case "/phone/dpm/status":
                return host.hostShell("dumpsys device_policy 2>/dev/null"
                        + " | head -n 60", true);
            case "/phone/network/diag":
                return host.hostShell("ip -brief addr 2>/dev/null; ip route 2>/dev/null"
                        + " | head -n 10; cmd wifi status 2>&1 | head -n 20", true);
            case "/phone/tasks/top":
                return host.hostShell("ps -A -o PID,USER,%CPU,%MEM,NAME 2>/dev/null"
                        + " | head -n 41 || ps | head -n 41", true);
            case "/phone/audit": {
                if ("1".equals(q.get("clear"))) {
                    if (!"1".equals(q.get("confirm")))
                        return "refused: add confirm=1 to clear audit log\n";
                    new File(context.getFilesDir(), "phone-audit.log").delete();
                    return "audit log cleared\n";
                }
                int lines = clampInt(q.getOrDefault("lines", "100"), 1, 1000, 100);
                File f = new File(context.getFilesDir(), "phone-audit.log");
                if (!f.exists()) return "audit log empty\n";
                StringBuilder sb = new StringBuilder();
                try (BufferedReader r = new BufferedReader(
                        new InputStreamReader(new FileInputStream(f),
                                StandardCharsets.UTF_8))) {
                    java.util.ArrayDeque<String> dq = new java.util.ArrayDeque<>();
                    String ln;
                    while ((ln = r.readLine()) != null) {
                        dq.addLast(ln);
                        while (dq.size() > lines) dq.removeFirst();
                    }
                    for (String x : dq) sb.append(x).append("\n");
                }
                return sb.toString();
            }
            case "/phone/screen/snapshot": {
                String p = "/storage/emulated/0/Pictures/cyber-"
                        + System.currentTimeMillis() + ".png";
                return host.hostShell("mkdir -p /storage/emulated/0/Pictures;"
                        + " screencap -p " + shellQuote(p)
                        + "; ls -l " + shellQuote(p)
                        + "; uiautomator dump --compressed"
                        + " /storage/emulated/0/cyber-ui.xml >/dev/null 2>&1;"
                        + " head -c 20000 /storage/emulated/0/cyber-ui.xml", true);
            }
            case "/phone/storage/cleanup":
                return host.hostShell("df -h /storage/emulated/0 | tail -n 1;"
                        + " du -sh /storage/emulated/0/Android/data/*/cache"
                        + " 2>/dev/null | sort -rh | head -n 15;"
                        + " echo suggestions-only nothing deleted", true);
            case "/phone/usage":
                return host.hostShell("dumpsys batterystats 2>/dev/null"
                        + " | head -n 40; dumpsys netstats 2>/dev/null"
                        + " | head -n 30", true);
            case "/phone/batch": {
                // Parallel READ-ONLY batch: body lines are GET paths.
                // Writes/destructive actions are refused here (run singly,
                // verify each). Safe parallelism only.
                String[] lines = body.split("\n");
                java.util.List<java.util.concurrent.Future<String>> futs =
                        new java.util.ArrayList<>();
                java.util.concurrent.ExecutorService pool =
                        java.util.concurrent.Executors.newFixedThreadPool(4);
                for (String rawLine : lines) {
                    final String p = rawLine.trim();
                    if (p.isEmpty()) continue;
                    futs.add(pool.submit(() -> {
                        try { return "== " + p + " ==\n" + batchOne(p); }
                        catch (Exception e) { return "== " + p + " ==\nERROR " + e + "\n"; }
                    }));
                }
                StringBuilder sb = new StringBuilder();
                for (java.util.concurrent.Future<String> f : futs) {
                    try { sb.append(f.get(30, TimeUnit.SECONDS)); }
                    catch (Exception e) { sb.append("batch item timeout/error: ")
                            .append(e).append('\n'); }
                }
                pool.shutdownNow();
                return sb.length() == 0
                        ? "usage: POST /phone/batch body=one read-only GET path per line\n"
                        : sb.toString();
            }
            default:
                return "Phone bridge (HOST Android, not proot). Endpoints:\n"
                        + "GET  /phone/health\nGET  /phone/info\n"
                        + "POST /phone/shell            body=command (Shizuku host shell, fallback app shell; ?via=app)\n"
                        + "GET  /phone/apps?filter=x\nPOST /phone/apps/launch?package=com.x\n"
                        + "GET  /phone/settings\nPOST /phone/settings/open?action=wifi|bluetooth|location|accessibility|app|overlay|install|allfiles|battery|notifications|usage|writesettings\n"
                        + "GET  /phone/files?path=/storage/emulated/0\n"
                        + "GET  /phone/files/read?path=...\nPOST /phone/files/write?path=... body=content\n"
                        + "GET  /phone/accessibility?action=text|click&text=OK|home|back|recents|notifications|lock\n"
                        + "POST /phone/intent           JSON {action,data,package,component}\n"
                        + "GET  /phone/wifi             current WiFi connection\n"
                        + "GET  /phone/wifi/scan        scan real WiFi networks (needs location perm + location on)\n"
                        + "GET  /phone/bluetooth        adapter + paired devices\n"
                        + "GET  /phone/bluetooth/scan   discovery scan ~12s\n"
                        + "POST /phone/bluetooth/power?state=on|off   via Shizuku svc bluetooth\n"
                        + "POST /phone/bluetooth/bond?address=AA:BB:CC:DD:EE:FF\n"
                        + "GET  /phone/network          active network / operator\n"
                        + "GET  /phone/battery          level/charging/temp\n"
                        + "GET  /phone/storage          internal storage free/total\n"
                        + "GET|POST /phone/notifications  status / post notification body=text\n"
                        + "GET|POST /phone/clipboard    read (foreground only) / set body=text\n"
                        + "GET  /phone/location         last known + single update if permitted\n"
                        + "GET  /phone/root             detect su/root (detect + use if present)\n"
                        + "GET  /phone/ip               current IP config\n"
                        + "POST /phone/ip/static?ip=&gateway=&dns=&prefix=24  attempt + settings fallback\n"
                        + "GET  /phone/mac              current WiFi MAC\n"
                        + "POST /phone/mac/random       attempt random MAC via Shizuku ip link\n"
                        + "POST /phone/mac/custom?address=02:11:22:33:44:55\n"
                        + "GET  /phone/netid  in-app virtual IP/MAC + proxy\n"
                        + "POST /phone/netid/ip?address=10.13.37.50  /phone/netid/mac?address=02:11:22:33:44:55|random\n"
                        + "POST /phone/netid/proxy?url=socks5://host:1080|off  /phone/netid/reset\n"
                        + "GET  /phone/sensors /phone/nfc /phone/usb /phone/notifications/list\n"
                        + "POST /phone/sms/send?to=&text=  POST /phone/call?number=  GET /phone/contacts?filter=\n"
                        + "POST /phone/camera  POST /phone/vpn?state=prepare|start|stop\n"
                        + "v3.22 authority: GET /phone/capabilities /phone/authority  POST /phone/authority/grant (Shizuku pm grant+appops+a11y+listener+admin+owner attempt)  POST /phone/authority/revoke?confirm=1[&full=1]\n"
                        + "GET /phone/apps/info?package=  POST /phone/apps/force-stop?package= /phone/apps/clear-cache?package= /phone/apps/install?path= (installer UI, never silent)\n"
                        + "GET /phone/settings/get?ns=&key=  POST /phone/settings/set?ns=&key=&value= /phone/display?brightness=&timeout=&rotation= /phone/volume?stream=&level=\n"
                        + "POST /phone/torch?state=on|off /phone/vibrate?ms= /phone/wallpaper?path=  GET /phone/sensors/read?seconds= /phone/telephony /phone/processes /phone/logcat?lines=\n"
                        + "POST /phone/files/mkdir|move|delete?confirm=1 (sdcard only)  GET /phone/media?kind=images|video|audio /phone/sms/list /phone/calls /phone/calendar\n"
                        + "FAST UI: GET /phone/ui/text /phone/ui/wait?text=&seconds=  POST /phone/ui/click?text= /phone/ui/clickxy?x=&y= /phone/ui/swipe?x1=&y1=&x2=&y2= (verified after)\n"
                        + "v3.23 Shizuku endpoints: GET /phone/pm/list?type=third|system|all&filter= /phone/pm/path?package= POST /phone/pm/grant|revoke?confirm=1|enable|disable?confirm=1|clear?confirm=1|compile?package=&mode=\n"
                        + "GET /phone/appops/get?package=&op= POST /phone/appops/set?package=&op=&mode=&confirm=1 /phone/appops/reset?package=&confirm=1\n"
                        + "GET /phone/settings/list?ns=&filter= POST /phone/settings/delete?ns=&key=&confirm=1 /phone/settings/preset?name=dark|light|dnd-on|dnd-off|airplane-on|off|wifi-on|off|data-on|off\n"
                        + "POST /phone/am/start|stopservice?component=pkg/.Class /phone/am/broadcast?action=&component= /phone/am/kill?package= /phone/am/kill-all?confirm=1\n"
                        + "GET /phone/cmd/activity-top|jobscheduler|alarm|shortcut|role|notification|thermal|power POST /phone/cmd/statusbar?action=expand|collapse\n"
                        + "GET /phone/dumpsys?service=battery|power|wifi|connectivity|activity-top|usagestats|notification|meminfo|gfxinfo&package=&lines= /phone/getprop?filter= /phone/logcat?lines=&tag=&priority=\n"
                        + "POST /phone/input/tap?x=&y= /phone/input/swipe?x1=&y1=&x2=&y2=&ms= /phone/input/keyevent?code=KEYCODE_HOME /phone/input/text body=text\n"
                        + "POST /phone/screen/capture[?path=*.png] /phone/screen/record?seconds=&path=*.mp4 GET /phone/ui/dump\n"
                        + "GET /phone/files/stat|du?path= /phone/files/find?path=&name=&limit= /phone/content/query?kind=images|video|audio|downloads&limit= (sdcard only)\n"
                        + "v3.23 awesome-shizuku basis (https://github.com/timschneeb/awesome-shizuku): "
                        + "POST /phone/display/overscan?left=&top=&right=&bottom=|reset=1 /phone/display/refresh?hz= "
                        + "/phone/power/battery-saver?state=on|off /phone/power/doze-whitelist?action=list|add|remove&package= "
                        + "/phone/power/doze?state=status|unforce|force-idle&confirm=1 GET /phone/qs/tiles POST /phone/qs/click?tile= "
                        + "GET|POST /phone/input/ime[?id=] GET /phone/dpm/status /phone/network/diag /phone/tasks/top\n"
                        + "v3.23 awesome-shizuku basis (https://github.com/timschneeb/awesome-shizuku): "
                        + "POST /phone/display/overscan?left=&top=&right=&bottom=|reset=1 /phone/display/refresh?hz= "
                        + "/phone/power/battery-saver?state=on|off /phone/power/doze-whitelist?action=list|add|remove&package= "
                        + "/phone/power/doze?state=status|unforce|force-idle&confirm=1 GET /phone/qs/tiles POST /phone/qs/click?tile= "
                        + "GET|POST /phone/input/ime[?id=] GET /phone/dpm/status /phone/network/diag /phone/tasks/top\n"
                        + "v3.23 strengthening: GET /phone/audit?lines= POST /phone/audit?clear=1&confirm=1 "
                        + "POST /phone/screen/snapshot (screenshot+UI dump) GET /phone/storage/cleanup (suggestions, no delete) "
                        + "/phone/usage POST /phone/shell?full=1 (full output to Download file)\n"
                        + "POST /phone/batch body=read-only GET paths, one per line (parallel, writes refused)\n"
                        + "POST /phone/alarm?hour=&minute= /phone/timer?seconds= /phone/open-url?url= /phone/share body=text\n"
                        + "Auth: header X-Phone-Token (token in /root/work/PHONE.md)\n";
        }
    }

    private void sleepMs(long ms){ try{Thread.sleep(ms);}catch(InterruptedException ignored){} }
    private String a11yOff() {
        return "accessibility service NOT enabled. Open Settings > Accessibility > "
                + "OpenCode Linux and enable it (Access tab), or POST "
                + "/phone/authority/grant via Shizuku.\n";
    }

    private static final java.util.Set<String> BATCH_OK =
            new java.util.HashSet<>(java.util.Arrays.asList(
                    "/phone/health", "/phone/info", "/phone/capabilities",
                    "/phone/battery", "/phone/storage", "/phone/network",
                    "/phone/wifi", "/phone/bluetooth", "/phone/settings",
                    "/phone/apps", "/phone/location", "/phone/sensors",
                    "/phone/telephony", "/phone/processes", "/phone/ui/text",
                    "/phone/pm/list", "/phone/pm/path", "/phone/appops/get",
                    "/phone/settings/list", "/phone/dumpsys", "/phone/getprop",
                    "/phone/cmd/activity-top", "/phone/cmd/thermal",
                    "/phone/cmd/power", "/phone/files/stat",
                    "/phone/qs/tiles", "/phone/input/ime",
                    "/phone/dpm/status", "/phone/network/diag",
                    "/phone/tasks/top", "/phone/power/doze",
                    "/phone/audit", "/phone/storage/cleanup",
                    "/phone/usage"));

    private String batchOne(String p) throws Exception {
        String path = p;
        Map<String, String> q = new HashMap<>();
        int qi = p.indexOf('?');
        if (qi >= 0) {
            path = p.substring(0, qi);
            for (String pair : p.substring(qi + 1).split("&")) {
                int eq = pair.indexOf('=');
                if (eq > 0) q.put(URLDecoder.decode(pair.substring(0, eq), "UTF-8"),
                        URLDecoder.decode(pair.substring(eq + 1), "UTF-8"));
            }
        }
        if (!BATCH_OK.contains(path)) {
            return "refused in batch (read-only allowlist only; run writes "
                    + "singly and verify): " + path + "\n";
        }
        return route("GET", path, q, "");
    }

    // short-TTL cache for expensive read-only lists (speed, still fresh)
    private volatile String appsCacheKey = "";
    private volatile String appsCacheVal = "";
    private volatile long appsCacheTs = 0;

    private String info() {
        StringBuilder sb = new StringBuilder();
        sb.append("device=").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n');
        sb.append("android=").append(Build.VERSION.RELEASE)
                .append(" sdk=").append(Build.VERSION.SDK_INT).append('\n');
        sb.append("shizuku: ").append(host.shizukuStatus()).append('\n');
        sb.append("accessibility: ").append(PhoneAccessibilityService.instance != null
                ? "enabled" : "not enabled").append('\n');
        sb.append("permissions:\n").append(host.permissionsStatus());
        return sb.toString();
    }

    private String listApps(String filter) {
        long now = System.currentTimeMillis();
        if (filter.equals(appsCacheKey) && now - appsCacheTs < 5000
                && !appsCacheVal.isEmpty()) {
            return appsCacheVal;
        }
        PackageManager pm = context.getPackageManager();
        List<ApplicationInfo> apps = pm.getInstalledApplications(0);
        StringBuilder sb = new StringBuilder();
        for (ApplicationInfo a : apps) {
            String label = String.valueOf(pm.getApplicationLabel(a));
            if (!filter.isEmpty()
                    && !a.packageName.toLowerCase().contains(filter.toLowerCase())
                    && !label.toLowerCase().contains(filter.toLowerCase())) continue;
            sb.append(a.packageName).append('\t').append(label)
                    .append((a.flags & ApplicationInfo.FLAG_SYSTEM) != 0 ? "\t[system]" : "")
                    .append('\n');
        }
        appsCacheKey = filter;
        appsCacheVal = sb.toString();
        appsCacheTs = System.currentTimeMillis();
        return appsCacheVal;
    }

    private String launchApp(String pkg) {
        if (pkg.isEmpty()) return "usage: POST /phone/apps/launch?package=com.example\n";
        Intent i = context.getPackageManager().getLaunchIntentForPackage(pkg);
        if (i == null) return "no launch intent for " + pkg + "\n";
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        context.startActivity(i);
        return "launched " + pkg + "\n";
    }

    private String dumpSettings() {
        StringBuilder sb = new StringBuilder();
        String[][] keys = {
                {"global", "wifi_on"}, {"global", "bluetooth_on"}, {"global", "airplane_mode_on"},
                {"global", "adb_enabled"}, {"secure", "location_mode"},
                {"system", "screen_brightness"}, {"system", "screen_off_timeout"},
                {"global", "stay_on_while_plugged_in"}, {"secure", "enabled_accessibility_services"},
        };
        for (String[] k : keys) {
            String v;
            try {
                if (k[0].equals("global")) v = Settings.Global.getString(context.getContentResolver(), k[1]);
                else if (k[0].equals("secure")) v = Settings.Secure.getString(context.getContentResolver(), k[1]);
                else v = Settings.System.getString(context.getContentResolver(), k[1]);
            } catch (Exception e) {
                v = "err:" + e.getMessage();
            }
            sb.append(k[0]).append('.').append(k[1]).append('=').append(v).append('\n');
        }
        sb.append("canDrawOverlays=").append(Settings.canDrawOverlays(context)).append('\n');
        if (Build.VERSION.SDK_INT >= 26) {
            sb.append("canRequestPackageInstalls=")
                    .append(context.getPackageManager().canRequestPackageInstalls()).append('\n');
        }
        sb.append("canWriteSettings=").append(Settings.System.canWrite(context)).append('\n');
        if (Build.VERSION.SDK_INT >= 30) {
            sb.append("isExternalStorageManager=")
                    .append(android.os.Environment.isExternalStorageManager()).append('\n');
        }
        return sb.toString();
    }

    private String openSettings(String action) {
        Intent i;
        Uri pkgUri = Uri.parse("package:" + context.getPackageName());
        switch (action) {
            case "wifi": i = new Intent(Settings.ACTION_WIFI_SETTINGS); break;
            case "bluetooth": i = new Intent(Settings.ACTION_BLUETOOTH_SETTINGS); break;
            case "location": i = new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS); break;
            case "accessibility": i = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS); break;
            case "app": i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri); break;
            case "overlay":
                i = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, pkgUri); break;
            case "install":
                i = Build.VERSION.SDK_INT >= 26
                        ? new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, pkgUri)
                        : new Intent(Settings.ACTION_SECURITY_SETTINGS);
                break;
            case "allfiles":
                i = Build.VERSION.SDK_INT >= 30
                        ? new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, pkgUri)
                        : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri);
                break;
            case "battery":
                i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, pkgUri); break;
            case "notifications":
                i = Build.VERSION.SDK_INT >= 26
                        ? new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, context.getPackageName())
                        : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkgUri);
                break;
            case "usage": i = new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS); break;
            case "writesettings":
                i = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, pkgUri); break;
            case "notificationlistener":
                i = new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"); break;
            case "deviceadmin":
                i = new Intent(android.app.admin.DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN)
                        .putExtra(android.app.admin.DevicePolicyManager.EXTRA_DEVICE_ADMIN,
                                new ComponentName(context, AdminReceiver.class))
                        .putExtra(android.app.admin.DevicePolicyManager.EXTRA_ADD_EXPLANATION,
                                "Optional: lets OpenCode Linux lock the screen / apply password policy.");
                break;
            default: i = new Intent(Settings.ACTION_SETTINGS); break;
        }
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        context.startActivity(i);
        return "opened settings: " + action + "\n";
    }

    private String listFiles(String path) {
        File dir = new File(path);
        File[] kids = dir.listFiles();
        if (kids == null) return "cannot list " + path
                + " (permission? grant All-files access in Access tab, or use Shizuku shell)\n";
        StringBuilder sb = new StringBuilder();
        java.util.Arrays.sort(kids, (a, b) -> a.getName().compareToIgnoreCase(b.getName()));
        for (File f : kids) {
            sb.append(f.isDirectory() ? "d " : "- ").append(f.length()).append('\t')
                    .append(f.getName()).append('\n');
        }
        return sb.toString();
    }
    private boolean hasPerm(String perm) {
        return context.checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }

    private String wifiInfo() {
        WifiManager wm = (WifiManager) context.getApplicationContext()
                .getSystemService(Context.WIFI_SERVICE);
        if (wm == null) return "no WifiManager\n";
        StringBuilder sb = new StringBuilder();
        sb.append("wifiEnabled=").append(wm.isWifiEnabled()).append('\n');
        WifiInfo info = wm.getConnectionInfo();
        if (info != null) {
            sb.append("ssid=").append(info.getSSID()).append('\n');
            sb.append("bssid=").append(info.getBSSID()).append('\n');
            sb.append("rssi=").append(info.getRssi()).append(" dBm\n");
            sb.append("linkSpeed=").append(info.getLinkSpeed()).append(" Mbps\n");
            sb.append("frequency=").append(info.getFrequency()).append(" MHz\n");
            int ip = info.getIpAddress();
            sb.append("ip=").append(ip & 0xff).append('.').append((ip >> 8) & 0xff)
                    .append('.').append((ip >> 16) & 0xff).append('.')
                    .append((ip >> 24) & 0xff).append('\n');
        }
        sb.append("locationPermission=").append(hasPerm(Manifest.permission.ACCESS_FINE_LOCATION))
                .append(" (needed for SSID/scan on Android 10+)\n");
        return sb.toString();
    }

    private String wifiScan() throws Exception {
        WifiManager wm = (WifiManager) context.getApplicationContext()
                .getSystemService(Context.WIFI_SERVICE);
        if (wm == null) return "no WifiManager\n";
        if (!wm.isWifiEnabled()) {
            return "WiFi is OFF. Turn it on: POST /phone/settings/open?action=wifi "
                    + "or Shizuku shell: svc wifi enable\n";
        }
        boolean locPerm = hasPerm(Manifest.permission.ACCESS_FINE_LOCATION)
                || (Build.VERSION.SDK_INT >= 33 && hasPerm(Manifest.permission.NEARBY_WIFI_DEVICES));
        LocationManager lm = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
        boolean locOn = lm != null && (lm.isProviderEnabled(LocationManager.GPS_PROVIDER)
                || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER));
        CountDownLatch latch = new CountDownLatch(1);
        BroadcastReceiver receiver = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) { latch.countDown(); }
        };
        context.registerReceiver(receiver,
                new IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION));
        boolean started = false;
        try {
            started = wm.startScan();
            latch.await(15, TimeUnit.SECONDS);
        } finally {
            try { context.unregisterReceiver(receiver); } catch (Exception ignored) { }
        }
        List<ScanResult> results;
        try {
            results = wm.getScanResults();
        } catch (SecurityException e) {
            return "scan blocked: " + e.getMessage()
                    + "\nGrant Location permission (Access tab) and turn Location ON.\n";
        }
        StringBuilder sb = new StringBuilder();
        sb.append("scanStarted=").append(started)
                .append(" locationPermission=").append(locPerm)
                .append(" locationServicesOn=").append(locOn).append('\n');
        if (results == null || results.isEmpty()) {
            sb.append("No networks returned. Android throttles scans (4 per 2 min) and "
                    + "requires Location permission + Location services ON for results.\n");
            return sb.toString();
        }
        java.util.Collections.sort(results, (a, b) -> b.level - a.level);
        for (ScanResult r : results) {
            sb.append(r.level).append(" dBm\t").append(r.frequency).append(" MHz\t")
                    .append(r.SSID == null || r.SSID.isEmpty() ? "(hidden)" : r.SSID)
                    .append('\t').append(r.BSSID).append('\t').append(r.capabilities).append('\n');
        }
        return sb.toString();
    }

    private String bluetoothInfo() {
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null) return "no Bluetooth adapter\n";
        StringBuilder sb = new StringBuilder();
        sb.append("enabled=").append(adapter.isEnabled()).append('\n');
        if (Build.VERSION.SDK_INT >= 31 && !hasPerm(Manifest.permission.BLUETOOTH_CONNECT)) {
            sb.append("BLUETOOTH_CONNECT not granted (Access tab) - name/paired hidden\n");
            return sb.toString();
        }
        try {
            sb.append("name=").append(adapter.getName()).append('\n');
            sb.append("address=").append(adapter.getAddress()).append('\n');
            Set<BluetoothDevice> paired = adapter.getBondedDevices();
            sb.append("paired=").append(paired == null ? 0 : paired.size()).append('\n');
            if (paired != null) {
                for (BluetoothDevice d : paired) {
                    sb.append(d.getAddress()).append('\t').append(d.getName()).append('\n');
                }
            }
        } catch (SecurityException e) {
            sb.append("blocked: ").append(e.getMessage()).append('\n');
        }
        return sb.toString();
    }

    private String bluetoothScan() throws Exception {
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null) return "no Bluetooth adapter\n";
        if (!adapter.isEnabled()) {
            return "Bluetooth OFF. POST /phone/bluetooth/power?state=on (Shizuku) "
                    + "or settings intent action=bluetooth\n";
        }
        if (Build.VERSION.SDK_INT >= 31 && !hasPerm(Manifest.permission.BLUETOOTH_SCAN)) {
            return "BLUETOOTH_SCAN not granted (Access tab > Grant runtime permissions)\n";
        }
        StringBuilder found = new StringBuilder();
        CountDownLatch latch = new CountDownLatch(1);
        BroadcastReceiver receiver = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                if (BluetoothDevice.ACTION_FOUND.equals(i.getAction())) {
                    BluetoothDevice d = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
                    short rssi = i.getShortExtra(BluetoothDevice.EXTRA_RSSI, Short.MIN_VALUE);
                    if (d != null) {
                        String name = null;
                        try { name = d.getName(); } catch (SecurityException ignored) { }
                        found.append(rssi).append(" dBm\t").append(d.getAddress())
                                .append('\t').append(name).append('\n');
                    }
                } else if (BluetoothAdapter.ACTION_DISCOVERY_FINISHED.equals(i.getAction())) {
                    latch.countDown();
                }
            }
        };
        IntentFilter filter = new IntentFilter();
        filter.addAction(BluetoothDevice.ACTION_FOUND);
        filter.addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED);
        context.registerReceiver(receiver, filter);
        try {
            adapter.startDiscovery();
            latch.await(14, TimeUnit.SECONDS);
            adapter.cancelDiscovery();
        } finally {
            try { context.unregisterReceiver(receiver); } catch (Exception ignored) { }
        }
        return found.length() == 0
                ? "no classic Bluetooth devices found (BLE-only devices may not appear)\n"
                : found.toString();
    }

    private String bluetoothBond(String addr) {
        if (addr.isEmpty()) return "usage: POST /phone/bluetooth/bond?address=AA:BB:CC:DD:EE:FF\n";
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null || !adapter.isEnabled()) return "Bluetooth off/unavailable\n";
        try {
            BluetoothDevice d = adapter.getRemoteDevice(addr.toUpperCase());
            boolean ok = d.createBond();
            return "createBond " + addr + " -> " + ok
                    + " (pairing dialog may appear on phone; actual connect is per-profile "
                    + "GATT/SPP in the target app, use settings for audio devices)\n";
        } catch (Exception e) {
            return "bond failed: " + e + "\n";
        }
    }

    private String networkInfo() {
        StringBuilder sb = new StringBuilder();
        sb.append(netidShow());
        sb.append("egressPublicIP=see Linux: netid public-ip (proxy-aware)\n");
        ConnectivityManager cm = (ConnectivityManager)
                context.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (cm != null) {
            Network n = cm.getActiveNetwork();
            sb.append("activeNetwork=").append(n).append('\n');
            if (n != null) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(n);
                if (caps != null) {
                    sb.append("wifi=").append(caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI))
                            .append(" cellular=").append(caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR))
                            .append(" vpn=").append(caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN))
                            .append('\n');
                    sb.append("downKbps=").append(caps.getLinkDownstreamBandwidthKbps())
                            .append(" upKbps=").append(caps.getLinkUpstreamBandwidthKbps()).append('\n');
                }
                LinkProperties lp = cm.getLinkProperties(n);
                if (lp != null) {
                    sb.append("interface=").append(lp.getInterfaceName()).append('\n');
                    sb.append("addresses=").append(lp.getLinkAddresses()).append('\n');
                    sb.append("dns=").append(lp.getDnsServers()).append('\n');
                }
            }
        }
        TelephonyManager tm = (TelephonyManager)
                context.getSystemService(Context.TELEPHONY_SERVICE);
        if (tm != null) {
            sb.append("operator=").append(tm.getNetworkOperatorName()).append('\n');
            sb.append("simOperator=").append(tm.getSimOperatorName()).append('\n');
            sb.append("dataState=").append(tm.getDataState()).append('\n');
        }
        return sb.toString();
    }

    private String batteryInfo() {
        Intent i = context.registerReceiver(null,
                new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (i == null) return "no battery intent\n";
        int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
        int status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
        int plugged = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
        int temp = i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0);
        int voltage = i.getIntExtra(BatteryManager.EXTRA_VOLTAGE, 0);
        return "level=" + (scale > 0 ? level * 100 / scale : level) + "%\n"
                + "charging=" + (status == BatteryManager.BATTERY_STATUS_CHARGING
                    || status == BatteryManager.BATTERY_STATUS_FULL) + "\n"
                + "plugged=" + plugged + " (0=battery 1=AC 2=USB 4=wireless)\n"
                + "temperature=" + (temp / 10.0) + " C\n"
                + "voltage=" + voltage + " mV\n";
    }

    private String storageInfo() {
        StringBuilder sb = new StringBuilder();
        for (String path : new String[]{"/storage/emulated/0", "/data"}) {
            try {
                StatFs fs = new StatFs(path);
                long total = fs.getTotalBytes();
                long free = fs.getAvailableBytes();
                sb.append(path).append(" total=").append(total / 1_000_000).append("MB free=")
                        .append(free / 1_000_000).append("MB used=")
                        .append((total - free) * 100 / Math.max(1, total)).append("%\n");
            } catch (Exception e) {
                sb.append(path).append(" error ").append(e).append('\n');
            }
        }
        sb.append("externalStorageState=").append(Environment.getExternalStorageState()).append('\n');
        if (Build.VERSION.SDK_INT >= 30) {
            sb.append("allFilesAccess=").append(Environment.isExternalStorageManager()).append('\n');
        }
        return sb.toString();
    }

    private String postNotification(String text) {
        if (text.isEmpty()) text = "OpenCode Linux";
        NotificationManager nm = (NotificationManager)
                context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return "no NotificationManager\n";
        String channelId = "opencode-agent";
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel(channelId,
                    "OpenCode agent", NotificationManager.IMPORTANCE_DEFAULT));
        }
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(context, channelId)
                : new Notification.Builder(context);
        nm.notify((int) (System.currentTimeMillis() % 100000),
                b.setContentTitle("OpenCode").setContentText(text)
                        .setStyle(new Notification.BigTextStyle().bigText(text))
                        .setSmallIcon(android.R.drawable.stat_notify_chat).build());
        return "notification posted (enabled=" + nm.areNotificationsEnabled() + ")\n";
    }

    private String locationInfo() throws Exception {
        if (!hasPerm(Manifest.permission.ACCESS_FINE_LOCATION)
                && !hasPerm(Manifest.permission.ACCESS_COARSE_LOCATION)) {
            return "location permission not granted (Access tab > Grant runtime permissions)\n";
        }
        LocationManager lm = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
        if (lm == null) return "no LocationManager\n";
        StringBuilder sb = new StringBuilder();
        Location best = null;
        for (String provider : lm.getProviders(true)) {
            try {
                Location l = lm.getLastKnownLocation(provider);
                sb.append(provider).append(" lastKnown=").append(l).append('\n');
                if (l != null && (best == null || l.getTime() > best.getTime())) best = l;
            } catch (SecurityException ignored) { }
        }
        if (best != null) {
            sb.append("lat=").append(best.getLatitude()).append(" lon=").append(best.getLongitude())
                    .append(" accuracy=").append(best.getAccuracy()).append("m ageSec=")
                    .append((System.currentTimeMillis() - best.getTime()) / 1000).append('\n');
        } else {
            sb.append("no last known location; ensure Location services ON and retry\n");
        }
        return sb.toString();
    }


    private String ipConfig() {
        StringBuilder sb = new StringBuilder();
        sb.append(netidShow());
        sb.append("egressPublicIP=see Linux: netid public-ip (proxy-aware)\n");
        sb.append("HOST phone config below (not the app identity):\n");
        sb.append(wifiInfo());
        sb.append(networkInfo());
        sb.append(host.hostShell("ip addr show wlan0; ip route; getprop | grep -i dns", true));
        return sb.toString();
    }

    private String macInfo() {
        StringBuilder sb = new StringBuilder();
        WifiManager wm = (WifiManager) context.getApplicationContext()
                .getSystemService(Context.WIFI_SERVICE);
        if (wm != null && wm.getConnectionInfo() != null) {
            sb.append("wifiMac=").append(wm.getConnectionInfo().getMacAddress())
                    .append(" (02:00:00:00:00:00 = Android hides it from apps)\\n");
        }
        sb.append(host.hostShell("ip link show wlan0; cat /sys/class/net/wlan0/address", true));
        sb.append("Note: Android already randomizes WiFi MAC per network by default "
                + "(Settings > WiFi > network > Privacy > Use randomized MAC).\\n");
        return sb.toString();
    }

    private String macAttempt(String mac) {
        StringBuilder sb = new StringBuilder();
        sb.append("Attempting MAC change to ").append(mac).append(" via Shizuku host shell:\\n");
        sb.append(host.hostShell("ip link set wlan0 down; ip link set wlan0 address " + mac
                + "; ip link set wlan0 up; ip link show wlan0; cat /sys/class/net/wlan0/address", true));
        sb.append("HONEST LIMIT: without real root this normally fails with Operation not permitted; "
                + "Shizuku shell uid 2000 cannot change MAC. Android per-network MAC randomization "
                + "is in Settings > WiFi > network > Privacy. Opening WiFi settings.\\n");
        try { sb.append(openSettings("wifi")); } catch (Exception ignored) { }
        return sb.toString();
    }




    // ---- v3.22: much more Android authority (permissions/Shizuku/root) ----
    private static boolean validPkg(String p) {
        return p != null && p.matches("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+");
    }
    private static boolean validNs(String ns) {
        return "system".equals(ns) || "secure".equals(ns) || "global".equals(ns);
    }
    private static boolean validKey(String k) {
        return k != null && k.matches("[a-zA-Z0-9_.-]{1,80}");
    }
    private static boolean validValue(String v) {
        return v != null && v.matches("[a-zA-Z0-9_.,:+-]{1,120}");
    }
    private static int clampInt(String s, int lo, int hi, int dflt) {
        try {
            int v = Integer.parseInt(String.valueOf(s).trim());
            return (v < lo || v > hi) ? dflt : v;
        } catch (Exception e) { return dflt; }
    }
    private File sdcardFile(String p) {
        return sdcardPath(p, false);
    }
    // Canonical path under /storage/emulated/0 only (symlinks resolved,
    // so ../ and linked dirs cannot escape). Root itself only when
    // allowRoot (list/stat/du/find); never for write/delete/move.
    private File sdcardPath(String p, boolean allowRoot) {
        try {
            if (p == null || p.isEmpty()) return null;
            if (p.equals("/sdcard")) p = "/storage/emulated/0";
            else if (p.startsWith("/sdcard/"))
                p = "/storage/emulated/0" + p.substring("/sdcard".length());
            File base = new File("/storage/emulated/0").getCanonicalFile();
            File f = new File(p).getCanonicalFile();
            String bp = base.getPath(), fp = f.getPath();
            if (fp.equals(bp)) return allowRoot ? f : null;
            return fp.startsWith(bp + "/") ? f : null;
        } catch (Exception e) { return null; }
    }
    private static boolean validPerm(String p) {
        return p != null && p.matches("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+");
    }
    private static boolean validOp(String op) {
        return op != null && op.matches("[A-Z][A-Z0-9_]{1,60}");
    }
    private static boolean validComponent(String c) {
        // pkg/Class or pkg/.Class
        return c != null && c.matches(
                "[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+/"
                + "(\\.?[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)*)");
    }
    private static boolean validAction(String a) {
        return a != null && a.matches("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+");
    }
    private static String shellQuote(String s) {
        return "'" + s.replace("'", "'\\''") + "'";
    }
    private String ownPkgRefusal(String pkg, String what) {
        return pkg.equals(context.getPackageName())
                ? "refused: will not " + what + " Cyber Yousf itself\n" : null;
    }
    private boolean deleteTree(File f) {
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteTree(k);
        }
        return f.delete();
    }

    public String capabilities() {
        StringBuilder sb = new StringBuilder();
        sb.append("Cyber Yousf Android authority (v3.23)\n");
        sb.append("shizuku: ").append(host.shizukuStatus()).append('\n');
        sb.append(authorityStatus());
        sb.append("accessibility: ").append(PhoneAccessibilityService.instance != null
                ? "enabled" : "not enabled").append('\n');
        sb.append("notificationListener: ")
                .append(PhoneNotificationListener.instance != null
                        ? "enabled" : "not enabled").append('\n');
        sb.append("canDrawOverlays=").append(Settings.canDrawOverlays(context)).append('\n');
        sb.append("canWriteSettings=").append(Settings.System.canWrite(context)).append('\n');
        if (Build.VERSION.SDK_INT >= 26) {
            sb.append("canRequestPackageInstalls=")
                    .append(context.getPackageManager().canRequestPackageInstalls())
                    .append(" (installer UI only, never silent)\n");
        }
        if (Build.VERSION.SDK_INT >= 30) {
            sb.append("allFilesAccess=")
                    .append(Environment.isExternalStorageManager()).append('\n');
        }
        sb.append("permissions:\n").append(host.permissionsStatus());
        sb.append("Grant more: POST /phone/authority/grant (Shizuku pm grant + appops"
                + " + accessibility/notification listener + device-admin)\n");
        sb.append("Limits: no silent install/open without user tap, no bypassing Android"
                + " security, fake root (proot) is not device root.\n");
        return sb.toString();
    }

    public String authorityStatus() {
        String pkg = context.getPackageName();
        StringBuilder sb = new StringBuilder();
        try {
            android.app.admin.DevicePolicyManager dpm =
                    (android.app.admin.DevicePolicyManager)
                            context.getSystemService(Context.DEVICE_POLICY_SERVICE);
            ComponentName admin = new ComponentName(context, AdminReceiver.class);
            if (dpm != null) {
                sb.append("deviceAdminActive=").append(dpm.isAdminActive(admin)).append('\n');
            }
        } catch (Exception e) {
            sb.append("authority check error: ").append(e).append('\n');
        }
        sb.append(host.hostShell("dpm list-owners; echo ---; id", true));
        return sb.toString();
    }

    /** Grant everything Shizuku shell (uid 2000) / root can grant,
     *  reporting the exact result of each step. */
    public String grantAuthority() {
        String pkg = context.getPackageName();
        String admin = pkg + "/com.yusf.opencodelinux.AdminReceiver";
        String a11y = pkg + "/com.yusf.opencodelinux.PhoneAccessibilityService";
        String listener = pkg + "/com.yusf.opencodelinux.PhoneNotificationListener";
        // merge accessibility services instead of overwriting others
        String cur = Settings.Secure.getString(context.getContentResolver(),
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        String merged = (cur == null || cur.isEmpty()) ? a11y
                : (cur.contains(a11y) ? cur : cur + ":" + a11y);
        String[] perms = {
                "android.permission.ACCESS_FINE_LOCATION",
                "android.permission.ACCESS_COARSE_LOCATION",
                "android.permission.ACCESS_BACKGROUND_LOCATION",
                "android.permission.CAMERA",
                "android.permission.RECORD_AUDIO",
                "android.permission.READ_CONTACTS",
                "android.permission.WRITE_CONTACTS",
                "android.permission.READ_CALENDAR",
                "android.permission.WRITE_CALENDAR",
                "android.permission.READ_SMS",
                "android.permission.SEND_SMS",
                "android.permission.RECEIVE_SMS",
                "android.permission.READ_PHONE_STATE",
                "android.permission.READ_PHONE_NUMBERS",
                "android.permission.CALL_PHONE",
                "android.permission.READ_CALL_LOG",
                "android.permission.ANSWER_PHONE_CALLS",
                "android.permission.BODY_SENSORS",
                "android.permission.ACTIVITY_RECOGNITION",
                "android.permission.POST_NOTIFICATIONS",
                "android.permission.NEARBY_WIFI_DEVICES",
                "android.permission.BLUETOOTH_CONNECT",
                "android.permission.BLUETOOTH_SCAN",
                "android.permission.BLUETOOTH_ADVERTISE",
                "android.permission.READ_MEDIA_IMAGES",
                "android.permission.READ_MEDIA_VIDEO",
                "android.permission.READ_MEDIA_AUDIO",
                "android.permission.ACCESS_MEDIA_LOCATION",
                "android.permission.GET_ACCOUNTS",
        };
        StringBuilder cmd = new StringBuilder();
        cmd.append("echo == whoami ==; id; ");
        cmd.append("echo == pm grant runtime permissions ==; ");
        for (String p : perms) {
            cmd.append("pm grant ").append(pkg).append(' ').append(p)
                    .append(" 2>&1 | head -n 1; ");
        }
        cmd.append("echo == appops allow ==; ");
        String[] ops = {"MANAGE_EXTERNAL_STORAGE", "SYSTEM_ALERT_WINDOW",
                "WRITE_SETTINGS", "GET_USAGE_STATS", "REQUEST_INSTALL_PACKAGES",
                "ACCESS_NOTIFICATIONS", "SCHEDULE_EXACT_ALARM",
                "MANAGE_MEDIA", "ACCESS_RESTRICTED_SETTINGS"};
        for (String op : ops) {
            cmd.append("cmd appops set ").append(pkg).append(' ').append(op)
                    .append(" allow 2>&1 | head -n 1; ");
        }
        cmd.append("echo == accessibility + notification listener ==; ");
        cmd.append("settings put secure enabled_accessibility_services ")
                .append(merged).append("; ");
        cmd.append("settings put secure accessibility_enabled 1; ");
        cmd.append("cmd notification allow_listener ").append(listener)
                .append(" 2>&1 | head -n 2; ");
        cmd.append("echo == device admin ==; ");
        cmd.append("dpm set-active-admin ").append(admin).append(" 2>&1; ");
        cmd.append("echo == done ==; ");
        String out = host.hostShell(cmd.toString(), true);
        return "Grant authority via Shizuku/root (v3.26)\n" + out
                + "\n" + authorityStatus()
                + "Everything Shizuku can grant (permissions, appops, "
                + "accessibility, notification listener, device-admin) was "
                + "attempted above with its exact result.\n";
    }

    /** Revoke authority via Shizuku/root: remove device-admin; full=true also resets appops and removes accessibility/listener entries. */
    public String revokeAuthority(boolean full) {
        String pkg = context.getPackageName();
        String admin = pkg + "/com.yusf.opencodelinux.AdminReceiver";
        String a11y = pkg + "/com.yusf.opencodelinux.PhoneAccessibilityService";
        String listener = pkg + "/com.yusf.opencodelinux.PhoneNotificationListener";
        StringBuilder cmd = new StringBuilder();

        cmd.append("echo == remove device admin ==; ");
        cmd.append("dpm remove-active-admin ").append(admin).append(" 2>&1; ");

        if (full) {
            cmd.append("echo == appops reset + listener/a11y remove ==; ");
            cmd.append("cmd appops reset ").append(pkg).append(" 2>&1 | head -n 2; ");
            cmd.append("cmd notification disallow_listener ").append(listener)
                    .append(" 2>&1 | head -n 2; ");
            String cur = Settings.Secure.getString(context.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (cur != null && cur.contains(a11y)) {
                String cleaned = cur.replace(a11y, "").replace("::", ":");
                if (cleaned.startsWith(":")) cleaned = cleaned.substring(1);
                if (cleaned.endsWith(":"))
                    cleaned = cleaned.substring(0, cleaned.length() - 1);
                cmd.append("settings put secure enabled_accessibility_services ")
                        .append(cleaned.isEmpty() ? "null" : cleaned).append("; ");
            }
        }

        String out = host.hostShell(cmd.toString(), true);
        return "Revoke authority via Shizuku/root (v3.26, full=" + full + ")\n"
                + out + "\n" + authorityStatus()
                + "Exact results above; no security bypass is used.\n";
    }

    private String sensorsRead(int seconds) throws Exception {
        android.hardware.SensorManager sm = (android.hardware.SensorManager)
                context.getSystemService(Context.SENSOR_SERVICE);
        if (sm == null) return "no SensorManager\n";
        final java.util.Map<String, String> latest =
                new java.util.concurrent.ConcurrentHashMap<>();
        android.hardware.SensorEventListener listener =
                new android.hardware.SensorEventListener() {
                    @Override public void onSensorChanged(
                            android.hardware.SensorEvent e) {
                        StringBuilder v = new StringBuilder();
                        for (int i = 0; i < Math.min(3, e.values.length); i++) {
                            if (i > 0) v.append(',');
                            v.append(String.format(java.util.Locale.US,
                                    "%.3f", e.values[i]));
                        }
                        latest.put(e.sensor.getName(), v.toString());
                    }
                    @Override public void onAccuracyChanged(
                            android.hardware.Sensor s, int a) { }
                };
        int[] types = {android.hardware.Sensor.TYPE_ACCELEROMETER,
                android.hardware.Sensor.TYPE_GYROSCOPE,
                android.hardware.Sensor.TYPE_LIGHT,
                android.hardware.Sensor.TYPE_PROXIMITY,
                android.hardware.Sensor.TYPE_MAGNETIC_FIELD,
                android.hardware.Sensor.TYPE_PRESSURE,
                android.hardware.Sensor.TYPE_STEP_COUNTER};
        int registered = 0;
        for (int t : types) {
            android.hardware.Sensor s = sm.getDefaultSensor(t);
            if (s != null && sm.registerListener(listener, s,
                    android.hardware.SensorManager.SENSOR_DELAY_NORMAL)) {
                registered++;
            }
        }
        Thread.sleep(seconds * 1000L);
        sm.unregisterListener(listener);
        StringBuilder sb = new StringBuilder();
        sb.append("sensorsRegistered=").append(registered)
                .append(" sampledSeconds=").append(seconds).append('\n');
        for (java.util.Map.Entry<String, String> e : latest.entrySet()) {
            sb.append(e.getKey()).append('=').append(e.getValue()).append('\n');
        }
        if (latest.isEmpty()) sb.append("no samples (sensor permission / hardware?)\n");
        return sb.toString();
    }

    private String telephonyInfo() {
        StringBuilder sb = new StringBuilder();
        TelephonyManager tm = (TelephonyManager)
                context.getSystemService(Context.TELEPHONY_SERVICE);
        if (tm != null) {
            sb.append("operator=").append(tm.getNetworkOperatorName()).append('\n');
            sb.append("simOperator=").append(tm.getSimOperatorName()).append('\n');
            sb.append("simState=").append(tm.getSimState()).append('\n');
            sb.append("phoneType=").append(tm.getPhoneType()).append('\n');
            sb.append("dataState=").append(tm.getDataState()).append('\n');
            sb.append("networkRoaming=").append(tm.isNetworkRoaming()).append('\n');
            try {
                sb.append("dataNetworkType=").append(tm.getDataNetworkType()).append('\n');
            } catch (Exception ignored) { }
        }
        sb.append(host.hostShell(
                "getprop gsm.operator.alpha; getprop gsm.network.type;"
                + " getprop gsm.sim.state; dumpsys telephony.registry"
                + " | grep -m 5 -i signal", true));
        return sb.toString();
    }

    private String mediaList(String kind, int limit) {
        android.net.Uri uri;
        if (kind.equals("video")) uri = android.provider.MediaStore.Video.Media.EXTERNAL_CONTENT_URI;
        else if (kind.equals("audio")) uri = android.provider.MediaStore.Audio.Media.EXTERNAL_CONTENT_URI;
        else uri = android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI;
        StringBuilder sb = new StringBuilder();
        android.database.Cursor c = context.getContentResolver().query(uri,
                new String[]{android.provider.MediaStore.MediaColumns.DISPLAY_NAME,
                        android.provider.MediaStore.MediaColumns.DATA,
                        android.provider.MediaStore.MediaColumns.SIZE},
                null, null, android.provider.MediaStore.MediaColumns.DATE_ADDED + " DESC");
        if (c != null) {
            int n = 0;
            while (c.moveToNext() && n < limit) {
                sb.append(c.getString(0)).append('\t').append(c.getLong(2))
                        .append('\t').append(c.getString(1)).append('\n');
                n++;
            }
            c.close();
        }
        return sb.length() == 0
                ? "no media found (grant media permission / all-files in Access)\n"
                : sb.toString();
    }

    private String smsList(int limit) {
        if (!hasPerm(Manifest.permission.READ_SMS))
            return "READ_SMS not granted (Access tab, or POST /phone/authority/grant via Shizuku)\n";
        StringBuilder sb = new StringBuilder();
        android.database.Cursor c = context.getContentResolver().query(
                Uri.parse("content://sms/inbox"),
                new String[]{"address", "body", "date"}, null, null, "date DESC");
        if (c != null) {
            int n = 0;
            while (c.moveToNext() && n < limit) {
                String body = c.getString(1);
                if (body != null && body.length() > 200) body = body.substring(0, 200);
                sb.append(new java.util.Date(c.getLong(2))).append('\t')
                        .append(c.getString(0)).append('\t').append(body).append('\n');
                n++;
            }
            c.close();
        }
        return sb.length() == 0 ? "no SMS in inbox\n" : sb.toString();
    }

    private String callsList(int limit) {
        if (!hasPerm(Manifest.permission.READ_CALL_LOG))
            return "READ_CALL_LOG not granted (Access tab, or POST /phone/authority/grant via Shizuku)\n";
        StringBuilder sb = new StringBuilder();
        android.database.Cursor c = context.getContentResolver().query(
                android.provider.CallLog.Calls.CONTENT_URI,
                new String[]{android.provider.CallLog.Calls.NUMBER,
                        android.provider.CallLog.Calls.TYPE,
                        android.provider.CallLog.Calls.DATE,
                        android.provider.CallLog.Calls.DURATION},
                null, null, android.provider.CallLog.Calls.DATE + " DESC");
        if (c != null) {
            int n = 0;
            while (c.moveToNext() && n < limit) {
                sb.append(new java.util.Date(c.getLong(2))).append('\t')
                        .append(c.getString(0)).append("\ttype=").append(c.getInt(1))
                        .append("\tdur=").append(c.getLong(3)).append("s\n");
                n++;
            }
            c.close();
        }
        return sb.length() == 0 ? "no call log entries\n" : sb.toString();
    }

    private String calendarList(int limit) {
        if (!hasPerm(Manifest.permission.READ_CALENDAR))
            return "READ_CALENDAR not granted (Access tab, or POST /phone/authority/grant via Shizuku)\n";
        StringBuilder sb = new StringBuilder();
        long now = System.currentTimeMillis();
        android.database.Cursor c = context.getContentResolver().query(
                android.provider.CalendarContract.Events.CONTENT_URI,
                new String[]{android.provider.CalendarContract.Events.TITLE,
                        android.provider.CalendarContract.Events.DTSTART,
                        android.provider.CalendarContract.Events.EVENT_LOCATION},
                android.provider.CalendarContract.Events.DTSTART + " >= ?",
                new String[]{String.valueOf(now)},
                android.provider.CalendarContract.Events.DTSTART + " ASC");
        if (c != null) {
            int n = 0;
            while (c.moveToNext() && n < limit) {
                sb.append(new java.util.Date(c.getLong(1))).append('\t')
                        .append(c.getString(0)).append('\t')
                        .append(c.getString(2)).append('\n');
                n++;
            }
            c.close();
        }
        return sb.length() == 0 ? "no upcoming calendar events\n" : sb.toString();
    }

    // ---- Cyber Yousf netid (v1.4): in-app virtual identity + proxy ----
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
        String text = "# Cyber Yousf virtual network identity (netid). Virtual = app Linux only.\n"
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
                "# Written by Cyber Yousf netid\nstrict_chain\nproxy_dns\nremote_dns_subnet 224\n"
                + "tcp_read_time_out 600000\ntcp_connect_time_out 30000\n[ProxyList]\n");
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
        return "Cyber Yousf in-app identity (cyber0, virtual)\n"
                + "virtualIP=" + c[0] + "\nvirtualMAC=" + c[1] + "\n"
                + "proxy=" + (c[2].isEmpty() ? "OFF (direct SIM/WiFi)" : c[2]) + "\n"
                + "Linux: netid show/set-ip/set-mac/random-mac/random-ip/proxy/public-ip/reset\n"
                + "Note: virtual identity does not change phone hardware MAC or SIM public IP; proxy changes real egress IP.\n";
    }
}
