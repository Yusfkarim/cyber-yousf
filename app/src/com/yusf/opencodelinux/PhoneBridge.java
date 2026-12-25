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
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URLEncoder;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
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
            if (given == null) {
                String auth = headers.get("authorization");
                if (auth != null && auth.startsWith("Bearer "))
                    given = auth.substring(7).trim();
            }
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
        // v3.32: mutating fast/tool routes require POST. GET is only
        // for observe/status/snapshot/journal/replay/timings/doctor/
        // selfcheck/notes-list.
        if (path.startsWith("/phone/fast/") || path.startsWith("/phone/tool/")
                || path.equals("/phone/mcp")) {
            boolean getOk = path.equals("/phone/fast/snapshot")
                    || path.equals("/phone/fast/status")
                    || path.equals("/phone/fast/journal")
                    || path.equals("/phone/fast/replay")
                    || path.equals("/phone/fast/timings")
                    || path.equals("/phone/fast/doctor")
                    || path.equals("/phone/fast/selfcheck")
                    || path.equals("/phone/fast/notes")
                    || path.equals("/phone/fast/macros")
                    || path.equals("/phone/fast/focus")
                    || path.equals("/phone/fast/reflect")
                    || path.equals("/phone/tool/desktop_observe")
                    || path.equals("/phone/tool/session_status");
            if (method.equals("GET") && !getOk)
                return "FAIL method: POST required for " + path + "\n";
            if (!method.equals("GET") && !method.equals("POST"))
                return "FAIL method: " + method + " not allowed for "
                        + path + "\n";
        }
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
                if (action.equals("text"))
                    return "window=" + svc.windowPackage() + "\n"
                            + svc.dumpText();
                if (!method.equals("POST"))
                    return "FAIL method: POST required for accessibility"
                            + " action=" + action + "\n";
                switch (action) {
                    case "click": {
                        String text = q.getOrDefault("text", "").trim();
                        if (text.isEmpty())
                            return "usage: POST /phone/accessibility"
                                    + "?action=click&text=OK\n";
                        return fastAct("click", text) + "\n";
                    }
                    case "settext": {
                        String text = q.getOrDefault("text", "").trim();
                        String value = q.getOrDefault("value", body);
                        if (value.isEmpty())
                            return "usage: POST /phone/accessibility"
                                    + "?action=settext&text=field&value=x\n";
                        return fastAct("type", value, "", -1, text,
                                false, 10) + "\n";
                    }
                    case "back": case "home": case "recents":
                    case "notifications":
                        return fastAct(action, "") + "\n";
                    case "lock": {
                        String decision = FastLogic.modeDecision(
                                PhoneAccessibilityService.mode, "home");
                        if (decision.equals("PLAN"))
                            return "PLAN lock (dry: nothing executed)\n";
                        if (decision.equals("ANNOTATE"))
                            return "GUIDE would lock the screen"
                                    + " (not executed)\n";
                        if (PhoneAccessibilityService.stopped)
                            return "STOPPED "
                                    + PhoneAccessibilityService.pausedReason
                                    + "\n";
                        return "global lock -> " + svc.global("lock") + "\n";
                    }
                    default:
                        return "usage: action=text|click|settext|back|home|"
                                + "recents|notifications|lock\n";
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


            // ---- v3.31/v3.32 fast screen control + MCP-style tools ----
            // Every acting verb goes through fastAct(): mode matrix
            // (dry=plan, guide=annotate only, background=node actions
            // only, drive=gestures+bring-forward), stop, scope lock,
            // journal + timings. Mutating routes require POST (guard
            // at the top of route()).
            case "/phone/fast/mode": {
                String m = q.getOrDefault("m", body.trim())
                        .toLowerCase(java.util.Locale.ROOT);
                if (!m.equals("dry") && !m.equals("background")
                        && !m.equals("drive") && !m.equals("guide"))
                    return "usage: POST /phone/fast/mode?m=dry|background|drive|guide\n";
                PhoneAccessibilityService.mode = m;
                PhoneAccessibilityService.journal.add("mode", m,
                        "OK mode=" + m, false, 0, 0, 0);
                return "mode=" + m + "\n";
            }
            case "/phone/tool/desktop_observe":
            case "/phone/fast/snapshot": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String snap = svc.snapshot(
                        q.getOrDefault("filter", "concise"),
                        "1".equals(q.get("diff")));
                return snap + "bytes=" + snap.length() + " ms="
                        + (System.currentTimeMillis() - t0) + " mode="
                        + PhoneAccessibilityService.mode + "\n";
            }
            case "/phone/tool/overlay_annotate":
            case "/phone/fast/annotate": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                java.util.List<String> targets = new java.util.ArrayList<>();
                String text = q.getOrDefault("text", "");
                if (!text.trim().isEmpty()) targets.add(text.trim());
                for (String line : body.split("\n"))
                    if (!line.trim().isEmpty()) targets.add(line.trim());
                if (targets.isEmpty())
                    return "usage: POST /phone/tool/overlay_annotate?text=Send"
                            + " (or body=one target per line)\n";
                return svc.annotateMulti(targets) + "\n";
            }
            case "/phone/fast/annotate/clear":
            case "/phone/tool/overlay_clear": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return svc.clearAnnotate() + "\n";
            }
            case "/phone/tool/session_status":
            case "/phone/fast/status":
                return sessionStatus() + "\n";
            case "/phone/tool/session_stop":
            case "/phone/fast/stop":
                PhoneAccessibilityService.stopWith("session_stop");
                PhoneAccessibilityService.journal.add("stop", "session_stop",
                        "STOPPED", false, 0, 0, 0);
                return "STOPPED (execution halts immediately, incl. inside"
                        + " wait; session_resume to continue)\n";
            case "/phone/tool/session_resume":
            case "/phone/fast/resume":
                PhoneAccessibilityService.resume();
                PhoneAccessibilityService.journal.add("resume", "",
                        "RESUMED", false, 0, 0, 0);
                return "RESUMED mode=" + PhoneAccessibilityService.mode + "\n";
            case "/phone/fast/lock": {
                String arg = q.getOrDefault("package", body.trim()).trim();
                if (arg.isEmpty())
                    return "usage: POST /phone/fast/lock?package=com.example"
                            + " (or app name)\n";
                String[] err = new String[1];
                String pkg = resolveApp(arg, err);
                if (pkg == null) return err[0] + "\n";
                PhoneAccessibilityService.lockPkg = pkg;
                PhoneAccessibilityService.journal.add("lock", pkg,
                        "OK locked", false, 0, 0, 0);
                return "OK locked to " + pkg + " (" + appLabel(pkg)
                        + "); open/home/recents/notifications blocked until"
                        + " POST /phone/fast/unlock\n";
            }
            case "/phone/fast/unlock":
                PhoneAccessibilityService.lockPkg = "";
                PhoneAccessibilityService.journal.add("unlock", "",
                        "OK unlocked", false, 0, 0, 0);
                return "OK unlocked\n";
            case "/phone/fast/notes": {
                String pkg = q.getOrDefault("package", "").trim();
                if (pkg.isEmpty()) {
                    PhoneAccessibilityService svc =
                            PhoneAccessibilityService.instance;
                    pkg = svc == null ? "" : svc.windowPackage();
                }
                java.util.List<String> list =
                        PhoneAccessibilityService.notes.list(pkg);
                StringBuilder sb = new StringBuilder("notes for ")
                        .append(pkg).append(" (").append(list.size())
                        .append('/').append(FastLogic.Notes.MAX_PER_APP)
                        .append("):\n");
                for (int i = 0; i < list.size(); i++)
                    sb.append(i + 1).append(". ").append(list.get(i))
                            .append('\n');
                return sb.toString();
            }
            case "/phone/fast/notes/add": {
                String pkg = q.getOrDefault("package", "").trim();
                String note = q.getOrDefault("note", body.trim()).trim();
                if (pkg.isEmpty()) {
                    PhoneAccessibilityService svc =
                            PhoneAccessibilityService.instance;
                    pkg = svc == null ? "" : svc.windowPackage();
                }
                return PhoneAccessibilityService.notes.add(pkg, note) + "\n";
            }
            case "/phone/fast/notes/remove": {
                String pkg = q.getOrDefault("package", "").trim();
                int idx = clampInt(q.getOrDefault("index", "0"), 1, 99, 0);
                return PhoneAccessibilityService.notes.remove(pkg, idx) + "\n";
            }
            case "/phone/fast/journal": {
                int limit = clampInt(q.getOrDefault("limit", "30"), 1, 100, 30);
                StringBuilder sb = new StringBuilder();
                int shown = 0;
                for (FastLogic.Journal.Entry e
                        : PhoneAccessibilityService.journal.list()) {
                    if (shown++ >= limit) break;
                    sb.append(e.line()).append('\n');
                }
                return sb.length() == 0 ? "(journal empty)\n" : sb.toString();
            }
            case "/phone/fast/replay": {
                StringBuilder sb = new StringBuilder();
                int i = 0;
                for (FastLogic.Journal.Entry e
                        : PhoneAccessibilityService.journal.replay())
                    sb.append(++i).append(". ").append(e.line()).append('\n');
                return sb.length() == 0 ? "(journal empty)\n" : sb.toString();
            }
            case "/phone/fast/timings":
                return PhoneAccessibilityService.timings.summary() + "\n";
            case "/phone/fast/doctor":
                return doctorJson() + "\n";
            case "/phone/fast/selfcheck":
                return FastLogic.selfCheck();
            case "/phone/fast/stable": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                if (PhoneAccessibilityService.stopped)
                    return "STOPPED " + PhoneAccessibilityService.pausedReason + "\n";
                int secs = FastLogic.parseWait(
                        q.getOrDefault("seconds", "5"), 5);
                return svc.waitStable(secs) + "\n";
            }
            case "/phone/fast/scrollall": {
                // Acting verb: mode/stop/scope via fastAct scroll rules
                // are checked here explicitly (traversal = many scrolls).
                String decision = FastLogic.modeDecision(
                        PhoneAccessibilityService.mode, "scroll");
                if (decision.equals("PLAN"))
                    return "PLAN scrollall (dry: nothing executed)\n";
                if (decision.equals("ANNOTATE"))
                    return "GUIDE would scroll-traverse and enumerate"
                            + " labels (not executed)\n";
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                if (PhoneAccessibilityService.stopped)
                    return "STOPPED " + PhoneAccessibilityService.pausedReason + "\n";
                if (FastLogic.scopeBlocks(PhoneAccessibilityService.lockPkg,
                        "scroll", svc.windowPackage()))
                    return "FAIL scope-locked to "
                            + PhoneAccessibilityService.lockPkg + "\n";
                int max = clampInt(q.getOrDefault("max", "5"), 1, 10, 5);
                enterExec();
                try {
                    return svc.scrollEnumerate(max,
                            FastLogic.gesturesAllowed(
                                    PhoneAccessibilityService.mode)) + "\n";
                } finally { exitExec(); }
            }
            case "/phone/fast/grid": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                int cols = clampInt(q.getOrDefault("cols", "4"), 2, 8, 4);
                int rows = clampInt(q.getOrDefault("rows", "6"), 2, 12, 6);
                return svc.showGrid(cols, rows) + "\n";
            }
            case "/phone/fast/grid/tap": {
                String cell = q.getOrDefault("cell", body.trim()).trim();
                if (cell.isEmpty())
                    return "usage: POST /phone/fast/grid/tap?cell=B3"
                            + "[&cols=4&rows=6] (drive mode only)\n";
                return fastAct("gridtap", cell + ","
                        + clampInt(q.getOrDefault("cols", "4"), 2, 8, 4)
                        + "," + clampInt(q.getOrDefault("rows", "6"),
                                2, 12, 6)) + "\n";
            }
            case "/phone/fast/som": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String snap = svc.snapshot();
                return svc.annotateIds() + "\n" + snap;
            }
            case "/phone/fast/macros": {
                loadMacros();
                StringBuilder sb = new StringBuilder();
                for (String name : PhoneAccessibilityService.macros.names()) {
                    java.util.List<String> steps =
                            PhoneAccessibilityService.macros.get(name);
                    sb.append(name).append(" steps=")
                            .append(steps == null ? 0 : steps.size())
                            .append('\n');
                }
                return sb.length() == 0 ? "(no macros; record with POST"
                        + " /phone/fast/batch?name=my-macro)\n"
                        : sb.toString();
            }
            case "/phone/fast/macro/replay": {
                loadMacros();
                String name = q.getOrDefault("name", body.trim()).trim();
                java.util.List<String> steps =
                        PhoneAccessibilityService.macros.get(name);
                if (steps == null) return "FAIL no-macro " + name + "\n";
                // Zero-model replay, text-anchored; on mismatch the
                // batch stops and returns partial + fresh snapshot.
                StringBuilder bodySteps = new StringBuilder();
                for (String step : steps) bodySteps.append(step).append('\n');
                return "macro " + name + " replay (zero-model):\n"
                        + fastBatch(bodySteps.toString(), null, true) + "\n";
            }
            case "/phone/fast/macro/delete": {
                loadMacros();
                String name = q.getOrDefault("name", body.trim()).trim();
                String r = PhoneAccessibilityService.macros.delete(name);
                saveMacros();
                return r + "\n";
            }
            case "/phone/fast/focus": {
                if (method.equals("POST")) {
                    String note = q.getOrDefault("note", body.trim()).trim();
                    if (note.isEmpty())
                        return "usage: POST /phone/fast/focus?note=fact"
                                + " copied from screen\n";
                    PhoneAccessibilityService.focusNotes.add(note);
                    return "OK focus note stored ("
                            + PhoneAccessibilityService.focusNotes.list()
                                    .size() + ")\n";
                }
                StringBuilder sb = new StringBuilder();
                for (String note
                        : PhoneAccessibilityService.focusNotes.list())
                    sb.append("focus: ").append(note).append('\n');
                return sb.length() == 0 ? "(no focus notes)\n"
                        : sb.toString();
            }
            case "/phone/fast/focus/clear":
                PhoneAccessibilityService.focusNotes.clear();
                return "OK focus notes cleared\n";
            case "/phone/fast/reflect":
                return reflect() + "\n";
            case "/phone/pilot/mode": {
                boolean on = !"0".equals(q.getOrDefault("on", "1"));
                return pilotModeSet(on) + "\n";
            }
            case "/phone/pilot/stop":
                return pilotCall("pilot_stop", new JSONObject()) + "\n";
            case "/phone/pilot/status":
                return pilotCall("pilot_status", new JSONObject()) + "\n";
            case "/phone/pilot/instant": {
                JSONObject ia = new JSONObject();
                ia.put("command", q.getOrDefault("cmd", body.trim()));
                return pilotCall("pilot_instant", ia) + "\n";
            }
            case "/phone/mcp":
                return mcp(body);
            case "/phone/fast/do": {
                // Instant no-model commands (conservative grammar,
                // English/Kurdish/Arabic): scroll down|up, back, home,
                // recents, notifications, snapshot, again, tap <text>,
                // tap #id, type <text>, wait <text>, open <pkg|name>.
                String cmd = q.getOrDefault("cmd", body.trim()).trim();
                if (cmd.isEmpty())
                    return "usage: POST /phone/fast/do cmd=scroll down|back|"
                            + "home|recents|notifications|snapshot|again|"
                            + "tap <text>|tap #id|type <text>|wait <text>|"
                            + "open <pkg|app name>\n";
                long t0 = System.currentTimeMillis();
                String[] parsed = FastLogic.parseInstant(cmd);
                if (parsed == null)
                    return "FAIL not-instant-command: " + cmd
                            + " (task-like text goes to the model)\n";
                String r = instantAct(parsed[0], parsed[1]);
                return r + " ms=" + (System.currentTimeMillis() - t0) + "\n";
            }
            case "/phone/fast/shellbatch": {
                // Many shell commands, ONE call. Caps: 50 lines, 600
                // chars per command, 20000 chars total. Stop checked
                // between lines; dry/guide plan only; scope lock blocks.
                java.util.List<String> lines = new java.util.ArrayList<>();
                for (String line : body.split("\n"))
                    if (!line.trim().isEmpty()) lines.add(line.trim());
                if (lines.isEmpty())
                    return "usage: POST /phone/fast/shellbatch body=one"
                            + " command per line\n";
                if (lines.size() > FastLogic.MAX_SHELL_LINES)
                    return "FAIL too-many-lines " + lines.size() + " > "
                            + FastLogic.MAX_SHELL_LINES
                            + " (nothing executed)\n";
                if (!PhoneAccessibilityService.lockPkg.isEmpty())
                    return "FAIL scope-locked to "
                            + PhoneAccessibilityService.lockPkg
                            + " (shellbatch blocked while locked; unlock first)\n";
                String decision = FastLogic.modeDecision(
                        PhoneAccessibilityService.mode, "shellbatch");
                if (!decision.equals("EXECUTE")) {
                    StringBuilder plan = new StringBuilder();
                    for (int i = 0; i < lines.size(); i++)
                        plan.append(i + 1).append(". PLAN shell: ")
                                .append(lines.get(i)).append('\n');
                    return plan.toString() + "("
                            + PhoneAccessibilityService.mode
                            + ": nothing executed)\n";
                }
                long t0 = System.currentTimeMillis();
                StringBuilder out = new StringBuilder();
                enterExec();
                try {
                    for (int i = 0; i < lines.size(); i++) {
                        if (PhoneAccessibilityService.stopped) {
                            out.append("STOPPED at line ").append(i + 1)
                                    .append(" (")
                                    .append(PhoneAccessibilityService.pausedReason)
                                    .append(")\n");
                            break;
                        }
                        PhoneAccessibilityService.markAction(
                                "shellbatch line " + (i + 1));
                        String r = host.hostShell(lines.get(i), true);
                        if (r.length() > 600)
                            r = r.substring(0, 600) + "...[capped]\n";
                        out.append("== ").append(i + 1).append(": ")
                                .append(lines.get(i)).append('\n').append(r);
                        if (out.length() > FastLogic.MAX_SHELL_OUTPUT) {
                            out.append("...[total output capped at ")
                                    .append(FastLogic.MAX_SHELL_OUTPUT)
                                    .append(" chars, remaining lines not run]\n");
                            break;
                        }
                    }
                } finally { exitExec(); }
                PhoneAccessibilityService.journal.add("shellbatch",
                        lines.size() + " lines", "done", false, 0,
                        System.currentTimeMillis() - t0, 0);
                return out.toString() + "ms="
                        + (System.currentTimeMillis() - t0) + "\n";
            }
            case "/phone/fast/click": {
                long t0 = System.currentTimeMillis();
                String r;
                if (q.containsKey("id")) {
                    int id = clampInt(q.get("id"), 0, 1000, -1);
                    if (id < 0) return "usage: POST /phone/fast/click?id=3"
                            + "[&obs=<token from snapshot>]\n";
                    r = fastAct("id", String.valueOf(id),
                            q.getOrDefault("obs", ""), -1, "", false, 10);
                } else {
                    String text = q.getOrDefault("text", body.trim()).trim();
                    if (text.isEmpty())
                        return "usage: POST /phone/fast/click?text=OK"
                                + " or ?id=3\n";
                    r = fastAct("click", text);
                }
                return r + " ms=" + (System.currentTimeMillis() - t0) + "\n";
            }
            case "/phone/fast/type": {
                if (body.isEmpty() && !q.containsKey("text"))
                    return "usage: POST /phone/fast/type body=text"
                            + "[&append=1][&field=#id|label]\n";
                String value = q.containsKey("text") ? q.get("text") : body;
                String field = q.getOrDefault("field", "").trim();
                int selId = -1;
                String selLabel = "";
                if (field.startsWith("#")) {
                    selId = clampInt(field.substring(1), 0, 1000, -1);
                    if (selId < 0) return "FAIL bad-field " + field + "\n";
                } else if (!field.isEmpty()) {
                    selLabel = field;
                }
                return fastAct("type", value, "", selId, selLabel,
                        "1".equals(q.get("append")), 10) + "\n";
            }
            case "/phone/fast/back":
            case "/phone/fast/home":
            case "/phone/fast/recents":
            case "/phone/fast/notifications": {
                String verb = path.substring("/phone/fast/".length());
                return fastAct(verb, "") + "\n";
            }
            case "/phone/fast/scroll": {
                String dir = q.getOrDefault("dir", body.trim())
                        .toLowerCase(java.util.Locale.ROOT);
                if (!dir.equals("down") && !dir.equals("up")
                        && !dir.isEmpty())
                    return "usage: POST /phone/fast/scroll?dir=down|up\n";
                return fastAct("scroll", dir.equals("up") ? "up" : "down")
                        + "\n";
            }
            case "/phone/fast/open": {
                String arg = q.getOrDefault("package",
                        q.getOrDefault("name", body.trim())).trim();
                if (arg.isEmpty())
                    return "usage: POST /phone/fast/open?package=com.example"
                            + " or ?name=WhatsApp\n";
                return fastAct("open", arg) + "\n";
            }
            case "/phone/fast/wait": {
                String text = q.getOrDefault("text", body.trim()).trim();
                if (text.isEmpty())
                    return "usage: POST /phone/fast/wait?text=Chats&seconds=10"
                            + " (seconds clamp 1..60)\n";
                int secs = FastLogic.parseWait(
                        q.getOrDefault("seconds", "10"), 10);
                long t0 = System.currentTimeMillis();
                String r = fastAct("wait", text, "", -1, "", false, secs);
                return r + " ms=" + (System.currentTimeMillis() - t0) + "\n";
            }
            case "/phone/tool/desktop_act":
            case "/phone/fast/batch":
                return fastBatch(body, q.getOrDefault("name", ""), false)
                        + "\n";
            case "/phone/ui/text": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return "window=" + svc.windowPackage() + "\n" + svc.dumpText();
            }
            case "/phone/ui/click": {
                // Legacy route, same mode/stop/scope rules as fast.
                if (!method.equals("POST"))
                    return "FAIL method: POST required for /phone/ui/click\n";
                String text = q.getOrDefault("text", body.trim()).trim();
                if (text.isEmpty())
                    return "usage: POST /phone/ui/click?text=OK"
                            + " (prefer POST /phone/fast/click)\n";
                return fastAct("click", text) + "\n";
            }
            case "/phone/ui/clickxy": {
                if (!method.equals("POST"))
                    return "FAIL method: POST required for /phone/ui/clickxy\n";
                int x = clampInt(q.getOrDefault("x", "-1"), 0, 10000, -1);
                int y = clampInt(q.getOrDefault("y", "-1"), 0, 10000, -1);
                if (x < 0 || y < 0)
                    return "usage: POST /phone/ui/clickxy?x=540&y=1200[&long=1]"
                            + " (drive mode only)\n";
                return fastAct("tapxy", x + "," + y + ","
                        + ("1".equals(q.get("long")) ? "1" : "0")) + "\n";
            }
            case "/phone/ui/swipe": {
                if (!method.equals("POST"))
                    return "FAIL method: POST required for /phone/ui/swipe\n";
                int x1 = clampInt(q.getOrDefault("x1", "-1"), 0, 10000, -1);
                int y1 = clampInt(q.getOrDefault("y1", "-1"), 0, 10000, -1);
                int x2 = clampInt(q.getOrDefault("x2", "-1"), 0, 10000, -1);
                int y2 = clampInt(q.getOrDefault("y2", "-1"), 0, 10000, -1);
                int ms = clampInt(q.getOrDefault("ms", "300"), 50, 2000, 300);
                if (x1 < 0 || y1 < 0 || x2 < 0 || y2 < 0)
                    return "usage: POST /phone/ui/swipe?x1=&y1=&x2=&y2=&ms=300"
                            + " (drive mode only)\n";
                return fastAct("swipe", x1 + "," + y1 + "," + x2 + "," + y2
                        + "," + ms) + "\n";
            }
            case "/phone/ui/wait": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String text = q.getOrDefault("text", body.trim()).trim();
                int secs = FastLogic.parseWait(
                        q.getOrDefault("seconds", "10"), 10);
                if (text.isEmpty())
                    return "usage: POST /phone/ui/wait?text=OK&seconds=10"
                            + " (seconds clamp 1..60)\n";
                long t0 = System.currentTimeMillis();
                boolean found = svc.waitNode(text, secs);
                if (PhoneAccessibilityService.stopped)
                    return "STOPPED " + PhoneAccessibilityService.pausedReason
                            + " during wait\n";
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
                        + "v3.32 ANDROID-AGENT: GET /phone/fast/snapshot?filter=concise|detailed&diff=1, POST /phone/fast/stable|scrollall|grid|grid/tap|som, GET /phone/fast/macros|focus|reflect, POST /phone/fast/macro/replay|macro/delete|focus|focus/clear, batch expect:pkg=|text=|gen=, done, answer:, stable: steps, macro record via batch?name=.\n"
                        + "v3.32 FAST SCREEN: GET /phone/fast/snapshot|status|journal|replay|timings|doctor|selfcheck|notes?package=  POST /phone/fast/batch|click|type|back|home|recents|notifications|scroll|open|wait|do|mode|lock|unlock|annotate|annotate/clear|shellbatch|notes/add|notes/remove  POST /phone/tool/desktop_observe is GET, desktop_act|overlay_annotate|session_stop|session_resume POST, session_status GET  POST /phone/mcp JSON-RPC MCP (cyber-phone). Modes dry|background|drive|guide apply to ALL acting routes; mutating fast routes require POST.\n"
                        + "Auth: header X-Phone-Token (token in /root/work/PHONE.md)\n";
        }
    }


    // ---- v3.32 fast-control helpers ----

    private final Object actLock = new Object(); // single-writer acting lock
    private final java.util.concurrent.atomic.AtomicInteger execDepth =
            new java.util.concurrent.atomic.AtomicInteger(0);

    private void enterExec() {
        PhoneAccessibilityService.executing =
                execDepth.incrementAndGet() > 0;
    }

    private void exitExec() {
        PhoneAccessibilityService.executing =
                execDepth.decrementAndGet() > 0;
    }

    private String sessionStatus() {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        String lock = PhoneAccessibilityService.lockPkg;
        return "mode=" + PhoneAccessibilityService.mode
                + " stopped=" + PhoneAccessibilityService.stopped
                + (PhoneAccessibilityService.pausedReason.isEmpty() ? ""
                        : " pausedReason="
                                + PhoneAccessibilityService.pausedReason)
                + " a11y=" + (svc != null)
                + " locked=" + (lock.isEmpty() ? "none"
                        : lock + " (" + appLabel(lock) + ")")
                + " foreground=" + (svc == null ? "" : svc.windowPackage())
                + " lastAction=" + PhoneAccessibilityService.lastActionDesc
                + " stepCount=" + PhoneAccessibilityService.stepCount
                + " cacheAgeMs=" + (svc == null ? -1 : svc.cacheAgeMs())
                + " obs=" + (svc == null ? "" : svc.obsToken())
                + " " + PhoneAccessibilityService.timings.summary();
    }

    private String appLabel(String pkg) {
        try {
            PackageManager pm = context.getPackageManager();
            return String.valueOf(pm.getApplicationLabel(
                    pm.getApplicationInfo(pkg, 0)));
        } catch (Exception e) {
            return pkg;
        }
    }

    /**
     * Resolve a package name OR an app display name to a package.
     * Ambiguous names open nothing and list the candidates.
     * Returns null and fills err[0] on failure.
     */
    private String resolveApp(String arg, String[] err) {
        if (arg == null || arg.trim().isEmpty()) {
            err[0] = "FAIL empty-target";
            return null;
        }
        String a = arg.trim();
        PackageManager pm = context.getPackageManager();
        if (validPkg(a)) {
            try {
                pm.getApplicationInfo(a, 0);
                return a;
            } catch (Exception ignored) { }
        }
        int best = 0;
        java.util.List<String> hits = new java.util.ArrayList<>();
        for (ApplicationInfo app : pm.getInstalledApplications(0)) {
            String label = String.valueOf(pm.getApplicationLabel(app));
            int sc = FastLogic.score(label, app.packageName, a);
            if (sc > best) { best = sc; hits.clear(); hits.add(app.packageName); }
            else if (sc == best && sc > 0) hits.add(app.packageName);
        }
        if (best == 0 || hits.isEmpty()) {
            err[0] = "FAIL app-not-found: " + a;
            return null;
        }
        if (hits.size() > 1) {
            StringBuilder sb = new StringBuilder("AMBIGUOUS ")
                    .append(hits.size()).append(" apps for ").append(a)
                    .append(':');
            for (String p : hits)
                sb.append('\n').append(appLabel(p)).append(" | ").append(p);
            sb.append("\n(open by exact package; nothing opened)");
            err[0] = sb.toString();
            return null;
        }
        return hits.get(0);
    }

    private String fastAct(String verb, String arg) {
        return fastAct(verb, arg, "", -1, "", false, 10);
    }

    /**
     * Central acting dispatcher. ALL fast acting routes and batch
     * steps go through here so the mode matrix, stop, scope lock,
     * journal and timings cannot be bypassed by a single route.
     * dry -> PLAN (nothing executes); guide -> annotate/plan only
     * (no acting verb executes); background -> node actions only, no
     * gestures, no bringing another app forward; drive -> gestures
     * and bring-forward allowed.
     */
    private String fastAct(String verb, String arg, String obs, int selId,
                           String selLabel, boolean append, int waitSecs) {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        String mode = PhoneAccessibilityService.mode;
        String shownArg = verb.equals("type")
                ? (arg == null ? 0 : arg.length()) + " chars"
                : String.valueOf(arg);
        if (PhoneAccessibilityService.stopped)
            return "STOPPED " + PhoneAccessibilityService.pausedReason
                    + " (session_resume to continue)";
        String decision = FastLogic.modeDecision(mode, verb);
        if (decision.equals("PLAN"))
            return "PLAN " + verb + " " + shownArg
                    + " (dry: nothing executed)";
        if (decision.equals("ANNOTATE")) {
            if (svc == null) return a11yOff();
            switch (verb) {
                case "click":
                    return "GUIDE (not executed) " + svc.annotate(arg);
                case "id": {
                    int id = clampInt(arg, 0, 1000, -1);
                    return "GUIDE (not executed) " + svc.annotateId(id);
                }
                case "type":
                    if (selId >= 0)
                        return "GUIDE (not executed) would type "
                                + shownArg + " into #" + selId + " "
                                + svc.annotateId(selId);
                    if (!selLabel.isEmpty())
                        return "GUIDE (not executed) would type "
                                + shownArg + " into field " + selLabel
                                + " " + svc.annotate(selLabel);
                    return "GUIDE would type " + shownArg
                            + " into the focused field (not executed)";
                case "open":
                    return "GUIDE would open " + arg + " (not executed)";
                default:
                    return "GUIDE would " + verb + " " + shownArg
                            + " (not executed)";
            }
        }
        // EXECUTE (background or drive)
        if (svc == null && !verb.equals("open")) return a11yOff();
        String foreground = svc == null ? "" : svc.windowPackage();
        String lock = PhoneAccessibilityService.lockPkg;
        if (verb.equals("open")) {
            String[] err = new String[1];
            String pkg = resolveApp(arg, err);
            if (pkg == null) return err[0];
            if (!lock.isEmpty() && !pkg.equals(lock))
                return "FAIL scope-locked to " + lock + " (" + appLabel(lock)
                        + "); open " + pkg + " blocked (unlock first)";
            if (pkg.equals(foreground))
                return "OK already-foreground " + pkg
                        + " (" + appLabel(pkg) + ")";
            if (mode.equals("background"))
                return "FAIL background-open: " + pkg
                        + " is not foreground and background mode does not"
                        + " bring apps forward (use drive mode)";
            long t0 = System.currentTimeMillis();
            String r;
            synchronized (actLock) {
                enterExec();
                try { r = launchApp(pkg).trim(); }
                finally { exitExec(); }
            }
            long ms = System.currentTimeMillis() - t0;
            PhoneAccessibilityService.journal.add("open", pkg, r,
                    FastLogic.undoableFor("open"), 0, ms, 0);
            PhoneAccessibilityService.timings.add(0, ms, 0);
            return r + " (" + appLabel(pkg) + ")";
        }
        if (FastLogic.scopeBlocks(lock, verb, foreground))
            return "FAIL scope-locked to " + lock + " (" + appLabel(lock)
                    + "); " + verb + " blocked (foreground=" + foreground
                    + ", unlock first)";
        if (mode.equals("background") && FastLogic.bringsForward(verb))
            return "FAIL background-mode: " + verb
                    + " brings another app/launcher forward"
                    + " (use drive mode)";
        if (mode.equals("background")
                && (verb.equals("tapxy") || verb.equals("swipe")
                        || verb.equals("gridtap")))
            return "FAIL background-mode: coordinate gestures are"
                    + " drive-only (background = node actions only)";

        // Loop breaker (MobileUse): same package+visible-text+action
        // three times in the last five forces a strategy change.
        if (svc != null && !verb.equals("wait")) {
            String visibleHash = FastLogic.obsHash(
                    new java.util.ArrayList<>(svc.signatures()));
            String hash = FastLogic.stateHash(foreground, visibleHash,
                    verb + " " + shownArg);
            if (PhoneAccessibilityService.recordStateHash(hash))
                return "FAIL loop-detected: same screen + same action "
                        + verb + " repeated; change strategy (snapshot,"
                        + " different target, back, or ask the user)";
        }
        long t0 = System.currentTimeMillis();
        String r;
        synchronized (actLock) {
            enterExec();
            try {
                boolean gestures = FastLogic.gesturesAllowed(mode);
                switch (verb) {
                    case "click":
                        r = svc.clickTarget(arg, gestures);
                        break;
                    case "id": {
                        int id = clampInt(arg, 0, 1000, -1);
                        r = id < 0 ? "FAIL bad-id " + arg
                                : svc.clickId(id, obs, gestures);
                        break;
                    }
                    case "type":
                        r = svc.typeInto(arg, selId, selLabel, append);
                        break;
                    case "scroll":
                        r = svc.scrollDir(!"up".equals(arg), gestures);
                        break;
                    case "back":
                    case "home":
                    case "recents":
                    case "notifications": {
                        java.util.Set<String> before = svc.signatures();
                        boolean ok = svc.global(verb);
                        svc.sleepInterruptible(200);
                        r = verb + " -> " + ok + " window="
                                + svc.windowPackage() + " " + svc.diff(before);
                        break;
                    }
                    case "wait": {
                        int secs = FastLogic.clampWait(waitSecs);
                        boolean found = svc.waitNode(arg, secs);
                        if (PhoneAccessibilityService.stopped)
                            r = "STOPPED "
                                    + PhoneAccessibilityService.pausedReason
                                    + " during wait \"" + arg + "\"";
                        else
                            r = "wait \"" + arg + "\" -> " + found
                                    + " window=" + svc.windowPackage();
                        break;
                    }
                    case "tapxy": {
                        String[] p = arg.split(",");
                        int x = clampInt(p[0], 0, 10000, -1);
                        int y = p.length > 1 ? clampInt(p[1], 0, 10000, -1) : -1;
                        boolean lng = p.length > 2 && p[2].equals("1");
                        if (x < 0 || y < 0) { r = "FAIL bad-xy " + arg; break; }
                        boolean ok = svc.clickXy(x, y, lng);
                        svc.sleepInterruptible(200);
                        r = "clickxy " + x + "," + y + " -> " + ok
                                + " window=" + svc.windowPackage();
                        break;
                    }
                    case "gridtap": {
                        String[] p = arg.split(",");
                        android.util.DisplayMetrics dm = context
                                .getResources().getDisplayMetrics();
                        int[] centre = p.length >= 3
                                ? FastLogic.gridCellCentre(p[0],
                                        clampInt(p[1], 2, 8, 4),
                                        clampInt(p[2], 2, 12, 6),
                                        dm.widthPixels, dm.heightPixels)
                                : null;
                        if (centre == null) {
                            r = "FAIL bad-cell " + arg;
                            break;
                        }
                        boolean ok = svc.clickXy(centre[0], centre[1],
                                false);
                        svc.sleepInterruptible(200);
                        r = "gridtap " + p[0] + " -> " + ok + " at "
                                + centre[0] + "," + centre[1] + " window="
                                + svc.windowPackage();
                        break;
                    }
                    case "swipe": {
                        String[] p = arg.split(",");
                        if (p.length < 5) { r = "FAIL bad-swipe " + arg; break; }
                        boolean ok = svc.swipe(
                                clampInt(p[0], 0, 10000, 0),
                                clampInt(p[1], 0, 10000, 0),
                                clampInt(p[2], 0, 10000, 0),
                                clampInt(p[3], 0, 10000, 0),
                                clampInt(p[4], 50, 2000, 300));
                        svc.sleepInterruptible(200);
                        r = "swipe -> " + ok + " window="
                                + svc.windowPackage();
                        break;
                    }
                    default:
                        r = "FAIL unknown-verb: " + verb;
                        break;
                }
            } finally { exitExec(); }
        }
        long totalMs = System.currentTimeMillis() - t0;
        long verifyMs = 0;
        int vi = r.indexOf("verifyMs=");
        if (vi >= 0) {
            try {
                verifyMs = Long.parseLong(r.substring(vi + 9)
                        .split("\\s")[0]);
            } catch (Exception ignored) { }
        }
        long actMs = Math.max(0, totalMs - verifyMs);
        String firstLine = r.split("\n")[0];
        if (firstLine.length() > 120)
            firstLine = firstLine.substring(0, 120);
        PhoneAccessibilityService.journal.add(verb,
                shownArg.length() > 60 ? shownArg.substring(0, 60) : shownArg,
                firstLine, FastLogic.undoableFor(verb), 0, actMs, verifyMs);
        PhoneAccessibilityService.timings.add(0, actMs, verifyMs);
        return r;
    }

    /**
     * One call, many steps (cap 50, refused whole above the cap):
     * click:Text / id:3 / id:3@obs / wait:Text:5 / type:hello /
     * type+:hello (append) / type:#3:hello / type@Label:hello /
     * back / home / recents / notifications / scroll:down /
     * open:pkg-or-name / annotate:Text.
     * PAUSED (password / unchanged-clicks), STOPPED, FAIL and
     * AMBIGUOUS break the batch immediately. Per-step timings shown.
     */
    private String fastBatch(String body) {
        return fastBatch(body, "", false);
    }

    private String fastBatch(String body, String macroName,
                             boolean isReplay) {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        if (svc == null) return a11yOff();
        java.util.List<String> steps = new java.util.ArrayList<>();
        for (String line : body.split("\n"))
            if (!line.trim().isEmpty()) steps.add(line.trim());
        if (steps.isEmpty())
            return "usage: POST /phone/fast/batch body=one step per line"
                    + " (click:Text, wait:Text:5, type:hello, back, home,"
                    + " scroll:down, open:com.pkg, id:3)";
        if (steps.size() > FastLogic.MAX_BATCH_STEPS)
            return "FAIL too-many-steps " + steps.size() + " > "
                    + FastLogic.MAX_BATCH_STEPS + " (nothing executed)";
        long t0 = System.currentTimeMillis();
        boolean executingMode = FastLogic.modeDecision(
                PhoneAccessibilityService.mode, "click").equals("EXECUTE");
        java.util.Set<String> before = executingMode
                ? svc.signatures() : null;
        boolean hasExpect = false;
        for (String step : steps)
            if (step.startsWith("expect:")) hasExpect = true;
        StringBuilder out = new StringBuilder();
        int doneSteps = 0;
        String breakReason = "";
        enterExec();
        try {
            for (int i = 0; i < steps.size(); i++) {
                String s2 = steps.get(i);
                if (PhoneAccessibilityService.stopped) {
                    out.append("STOPPED at step ").append(i + 1).append(" (")
                            .append(PhoneAccessibilityService.pausedReason)
                            .append(")\n");
                    breakReason = "STOPPED";
                    break;
                }
                long s0 = System.currentTimeMillis();
                String r;
                try {
                    r = batchStep(s2);
                } catch (Exception e) {
                    r = "FAIL " + e.getMessage();
                }
                out.append(i + 1).append(". ").append(r)
                        .append(" (").append(System.currentTimeMillis() - s0)
                        .append("ms)\n");
                if (r.startsWith("FAIL") || r.startsWith("AMBIGUOUS")
                        || r.startsWith("PAUSED") || r.startsWith("STOPPED")
                        || r.contains(" PAUSED ") || r.contains("-> false")) {
                    breakReason = r.split("\\s")[0];
                    break;
                }
                doneSteps = i + 1;
                if (s2.equals("done")) break;
                // With preconditions present, a no-change click is a
                // mismatch: stop with partial results + fresh snapshot.
                if (hasExpect && r.contains("soft-unchanged")) {
                    breakReason = "NO-CHANGE";
                    break;
                }
                if (executingMode) svc.sleepInterruptible(120);
            }
        } finally { exitExec(); }
        String finalDiff = before == null ? "" : svc.diff(before);
        String outcome = !breakReason.isEmpty() ? "B"
                : (executingMode && finalDiff.equals("diff=none")
                        ? "C" : "A");
        out.append("window=").append(svc.windowPackage());
        if (before != null) out.append(' ').append(finalDiff);
        out.append(" progress=").append(doneSteps).append('/')
                .append(steps.size())
                .append(" outcome=").append(outcome)
                .append(outcome.equals("A") ? " (success)"
                        : outcome.equals("B") ? " (wrong)" : " (no-effect)")
                .append(" mode=").append(PhoneAccessibilityService.mode)
                .append(" ms=").append(System.currentTimeMillis() - t0);
        if (outcome.equals("A") && executingMode && !isReplay) {
            PhoneAccessibilityService.focusNotes.add("last success: "
                    + steps.get(0) + " (" + steps.size() + " steps, "
                    + svc.windowPackage() + ")");
            if (macroName != null && !macroName.trim().isEmpty()) {
                loadMacros();
                String mr = PhoneAccessibilityService.macros.put(
                        macroName.trim(), steps);
                saveMacros();
                out.append("\n").append(mr)
                        .append(" (replay: POST /phone/fast/macro/replay"
                                + "?name=").append(macroName.trim())
                        .append(')');
            }
        }
        if (!breakReason.isEmpty()
                && (hasExpect || isReplay)) {
            // Partial results + fresh snapshot for fallback planning.
            out.append("\npartial: stopped (").append(breakReason)
                    .append("); fresh snapshot:\n").append(svc.snapshot());
        }
        return out.toString();
    }

    private String batchStep(String s2) {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        if (s2.startsWith("expect:")) {
            String[] e = FastLogic.parseExpect(s2);
            if (e[0].equals("bad"))
                return "FAIL bad-precondition: " + s2
                        + " (want expect:pkg=|text=|gen=)";
            if (e[0].equals("pkg"))
                return svc.windowPackage().equals(e[1])
                        ? "OK expect pkg=" + e[1]
                        : "FAIL precondition pkg expected=" + e[1]
                                + " actual=" + svc.windowPackage();
            if (e[0].equals("text"))
                return svc.hasText(e[1])
                        ? "OK expect text=" + e[1]
                        : "FAIL precondition text not visible: " + e[1];
            return svc.obsToken().equals(e[1])
                    ? "OK expect gen=" + e[1]
                    : "FAIL precondition gen expected=" + e[1]
                            + " actual=" + svc.obsToken()
                            + " (re-observe)";
        }
        if (s2.equals("done")) return "OK done outcome=A";
        if (s2.startsWith("answer:")) {
            String a = s2.substring(7).trim();
            return a.isEmpty() ? "FAIL empty-answer" : "OK answer: " + a;
        }
        if (s2.startsWith("stable:")) {
            int secs = FastLogic.parseWait(s2.substring(7), 5);
            String decision = FastLogic.modeDecision(
                    PhoneAccessibilityService.mode, "wait");
            if (decision.equals("PLAN"))
                return "PLAN stable:" + secs + " (dry: nothing executed)";
            if (decision.equals("ANNOTATE"))
                return "GUIDE would wait for a stable screen (not executed)";
            return svc.waitStable(secs);
        }
        if (s2.startsWith("click:")) {
            String a = s2.substring(6).trim();
            return a.isEmpty() ? "FAIL empty-target" : fastAct("click", a);
        }
        if (s2.startsWith("id:")) {
            String a = s2.substring(3).trim();
            String obs = "";
            int at = a.indexOf('@');
            if (at > 0) { obs = a.substring(at + 1); a = a.substring(0, at); }
            return a.isEmpty() ? "FAIL empty-target"
                    : fastAct("id", a, obs, -1, "", false, 10);
        }
        if (s2.startsWith("wait:")) {
            String rest = s2.substring(5);
            int ci = rest.lastIndexOf(':');
            int secs = 10;
            String txt = rest.trim();
            if (ci > 0) {
                try {
                    secs = FastLogic.clampWait(
                            Integer.parseInt(rest.substring(ci + 1).trim()));
                    txt = rest.substring(0, ci).trim();
                } catch (Exception ignored) { }
            }
            return txt.isEmpty() ? "FAIL empty-target"
                    : fastAct("wait", txt, "", -1, "", false, secs);
        }
        if (s2.startsWith("type+:")) {
            String a = s2.substring(6);
            return a.isEmpty() ? "FAIL empty-text"
                    : fastAct("type", a, "", -1, "", true, 10);
        }
        if (s2.startsWith("type:#")) {
            String rest = s2.substring(6);
            int ci = rest.indexOf(':');
            if (ci <= 0) return "FAIL bad-step: " + s2
                    + " (want type:#id:text)";
            int id = clampInt(rest.substring(0, ci), 0, 1000, -1);
            String a = rest.substring(ci + 1);
            if (id < 0 || a.isEmpty()) return "FAIL bad-step: " + s2;
            return fastAct("type", a, "", id, "", false, 10);
        }
        if (s2.startsWith("type@")) {
            String rest = s2.substring(5);
            int ci = rest.indexOf(':');
            if (ci <= 0) return "FAIL bad-step: " + s2
                    + " (want type@Label:text)";
            String label = rest.substring(0, ci).trim();
            String a = rest.substring(ci + 1);
            if (label.isEmpty() || a.isEmpty())
                return "FAIL bad-step: " + s2;
            return fastAct("type", a, "", -1, label, false, 10);
        }
        if (s2.startsWith("type:")) {
            String a = s2.substring(5);
            return a.isEmpty() ? "FAIL empty-text" : fastAct("type", a);
        }
        if (s2.equals("back") || s2.equals("home") || s2.equals("recents")
                || s2.equals("notifications"))
            return fastAct(s2, "");
        if (s2.startsWith("scroll:")) {
            String d = s2.substring(7).trim()
                    .toLowerCase(java.util.Locale.ROOT);
            if (!d.equals("down") && !d.equals("up"))
                return "FAIL bad-step: " + s2 + " (want scroll:down|up)";
            return fastAct("scroll", d);
        }
        if (s2.startsWith("open:")) {
            String a = s2.substring(5).trim();
            return a.isEmpty() ? "FAIL empty-target" : fastAct("open", a);
        }
        if (s2.startsWith("annotate:")) {
            String a = s2.substring(9).trim();
            return a.isEmpty() ? "FAIL empty-target" : svc.annotate(a);
        }
        return "FAIL unknown-step: " + s2;
    }

    /** Instant-command dispatch (parser: FastLogic.parseInstant). */
    private String instantAct(String verb, String arg) {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        switch (verb) {
            case "scroll-down": return fastAct("scroll", "down");
            case "scroll-up": return fastAct("scroll", "up");
            case "back": case "home": case "recents": case "notifications":
                return fastAct(verb, "");
            case "tap": return fastAct("click", arg);
            case "id": return fastAct("id", arg);
            case "type": return fastAct("type", arg);
            case "wait": return fastAct("wait", arg, "", -1, "", false, 10);
            case "open": return fastAct("open", arg);
            case "snapshot":
                if (svc == null) return a11yOff();
                return svc.snapshot().trim();
            case "again": {
                long age = System.currentTimeMillis()
                        - PhoneAccessibilityService.lastScrollMs;
                if (PhoneAccessibilityService.lastScrollMs == 0 || age > 15000)
                    return "FAIL no-recent-scroll (again repeats a scroll"
                            + " within 15s)";
                return fastAct("scroll",
                        PhoneAccessibilityService.lastScrollDown
                                ? "down" : "up");
            }
            default: return "FAIL not-instant-command: " + verb;
        }
    }

    /**
     * Deterministic 3-level reflection (MobileUse), on demand only:
     * 1 action no-change, 2 trajectory loop, 3 global done-check.
     */
    private String reflect() {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        FastLogic.Journal.Entry last =
                PhoneAccessibilityService.journal.last();
        StringBuilder sb = new StringBuilder("reflection:\n");
        sb.append("level1-action: ");
        if (last == null) sb.append("no actions yet\n");
        else sb.append(last.action).append(' ').append(last.target)
                .append(" -> ").append(last.result)
                .append(" outcome=")
                .append(FastLogic.outcomeFor(last.result)).append('\n');
        java.util.List<FastLogic.Journal.Entry> recent =
                PhoneAccessibilityService.journal.list();
        int repeats = 0;
        if (last != null) {
            for (int i = 0; i < Math.min(5, recent.size()); i++) {
                FastLogic.Journal.Entry e = recent.get(i);
                if (e.action.equals(last.action)
                        && e.target.equals(last.target)) repeats++;
            }
        }
        sb.append("level2-trajectory: repeats-in-last-5=").append(repeats)
                .append(repeats >= 3
                        ? " LOOP - change strategy\n" : " ok\n");
        sb.append("level3-done-check: mode=")
                .append(PhoneAccessibilityService.mode)
                .append(" stopped=").append(PhoneAccessibilityService.stopped)
                .append(" foreground=")
                .append(svc == null ? "" : svc.windowPackage())
                .append(" focusNotes=")
                .append(PhoneAccessibilityService.focusNotes.list().size())
                .append(" (confirm the goal from the snapshot, not"
                        + " from step count)\n");
        return sb.toString().trim();
    }

    // Macro persistence (name TAB step1 LF step2 ... blank line).
    private File macrosFile() {
        return new File(context.getFilesDir(), "fast-macros.txt");
    }

    private synchronized void loadMacros() {
        if (!PhoneAccessibilityService.macros.names().isEmpty()) return;
        try {
            File f = macrosFile();
            if (!f.exists()) return;
            String text = new String(java.nio.file.Files.readAllBytes(
                    f.toPath()), StandardCharsets.UTF_8);
            for (String block : text.split("\n\n")) {
                String[] lines = block.split("\n");
                if (lines.length < 2) continue;
                java.util.List<String> steps = new java.util.ArrayList<>();
                for (int i = 1; i < lines.length; i++)
                    if (!lines[i].trim().isEmpty()) steps.add(lines[i]);
                PhoneAccessibilityService.macros.put(lines[0].trim(), steps);
            }
        } catch (Exception ignored) { }
    }

    private synchronized void saveMacros() {
        try {
            StringBuilder sb = new StringBuilder();
            for (String name : PhoneAccessibilityService.macros.names()) {
                sb.append(name).append('\n');
                java.util.List<String> steps =
                        PhoneAccessibilityService.macros.get(name);
                if (steps != null)
                    for (String step : steps) sb.append(step).append('\n');
                sb.append('\n');
            }
            try (FileOutputStream o = new FileOutputStream(macrosFile())) {
                o.write(sb.toString().getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception ignored) { }
    }

    /**
     * Doctor: JSON health checks. Never probes root with su (that can
     * prompt); root is reported as su-presence only. Every failing
     * check carries a one-line fix.
     */
    private String doctorJson() {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        String shizuku = host.shizukuStatus();
        boolean shizukuOk = shizuku.contains("uid=")
                && !shizuku.contains("نەدراوە");
        boolean suPresent = new File("/system/bin/su").exists()
                || new File("/system/xbin/su").exists()
                || new File("/sbin/su").exists()
                || new File("/data/adb/magisk").exists();
        StringBuilder sb = new StringBuilder();
        sb.append("{\"version\":\"3.32\",\"mode\":\"")
                .append(PhoneAccessibilityService.mode)
                .append("\",\"stopped\":")
                .append(PhoneAccessibilityService.stopped)
                .append(",\"locked\":\"")
                .append(FastLogic.jsonEscape(
                        PhoneAccessibilityService.lockPkg))
                .append("\",\"checks\":[");
        sb.append(FastLogic.doctorCheck("accessibility", svc != null,
                svc != null ? "enabled, foreground=" + svc.windowPackage()
                        : "not enabled",
                "Settings > Accessibility > Cyber Yousf > On, or POST"
                        + " /phone/authority/grant via Shizuku"));
        sb.append(',').append(FastLogic.doctorCheck("overlay",
                Settings.canDrawOverlays(context),
                Settings.canDrawOverlays(context) ? "granted" : "denied",
                "POST /phone/settings/open?action=overlay and allow"
                        + " Display over other apps"));
        sb.append(',').append(FastLogic.doctorCheck("shizuku", shizukuOk,
                shizuku,
                "Open Shizuku, Start it (Wireless debugging), grant Cyber"
                        + " Yousf, then retry"));
        sb.append(',').append(FastLogic.doctorCheck("root", true,
                suPresent ? "su present (not probed; doctor never prompts)"
                        : "no su found; Shizuku shell is the highest"
                                + " privilege available",
                ""));
        sb.append(',').append(FastLogic.doctorCheck("mode", true,
                "mode=" + PhoneAccessibilityService.mode
                        + " stopped=" + PhoneAccessibilityService.stopped
                        + " locked=" + (PhoneAccessibilityService.lockPkg
                                .isEmpty() ? "none"
                                : PhoneAccessibilityService.lockPkg),
                ""));
        long cacheAge = svc == null ? -1 : svc.cacheAgeMs();
        sb.append(',').append(FastLogic.doctorCheck("cache", true,
                cacheAge < 0 ? "cold (next snapshot collects fresh)"
                        : "ageMs=" + cacheAge + " (invalidated on UI events)",
                ""));
        sb.append("]}");
        return sb.toString();
    }

    // ---- minimal real MCP (JSON-RPC 2.0 over HTTP, 127.0.0.1 only) ----
    // Registered in OpenCode + Claude config as cyber-phone alongside
    // mt-manager, with the existing bridge token header. Tools:
    // desktop_observe, desktop_act, overlay_annotate, session_status,
    // session_resume, session_stop. Same fastAct() rules apply.
    private String mcp(String body) throws Exception {
        JSONObject req;
        try {
            req = new JSONObject(body == null ? "" : body.trim());
        } catch (Exception e) {
            return mcpError(null, -32700, "parse error");
        }
        String method = req.optString("method", "");
        Object id = req.has("id") ? req.get("id") : null;
        if (method.startsWith("notifications/")) return "";
        JSONObject params = req.optJSONObject("params");
        if (params == null) params = new JSONObject();
        switch (method) {
            case "initialize": {
                JSONObject result = new JSONObject();
                result.put("protocolVersion",
                        params.optString("protocolVersion", "2025-03-26"));
                result.put("capabilities",
                        new JSONObject().put("tools", new JSONObject()));
                JSONObject info = new JSONObject();
                info.put("name", "cyber-phone");
                info.put("version", "3.50");
                result.put("serverInfo", info);
                return mcpResult(id, result);
            }
            case "ping":
                return mcpResult(id, new JSONObject());
            case "tools/list":
                return mcpResult(id, new JSONObject().put("tools", mcpTools()));
            case "tools/call": {
                String name = params.optString("name", "");
                JSONObject args = params.optJSONObject("arguments");
                if (args == null) args = new JSONObject();
                String text = mcpCall(name, args);
                boolean isError = text.startsWith("FAIL")
                        || text.startsWith("AMBIGUOUS")
                        || text.startsWith("STOPPED")
                        || text.startsWith("PAUSED")
                        || text.startsWith("CONFIRM_REQUIRED")
                        || text.startsWith("REFUSED");
                JSONObject result = new JSONObject();
                org.json.JSONArray content = new org.json.JSONArray();
                content.put(new JSONObject().put("type", "text")
                        .put("text", text));
                if (name.equals("camera_capture") && !isError) {
                    String b64 = pilotCameraBase64();
                    if (b64 != null) content.put(new JSONObject()
                            .put("type", "image").put("data", b64)
                            .put("mimeType", "image/jpeg"));
                }
                result.put("content", content);
                result.put("isError", isError);
                return mcpResult(id, result);
            }
            default:
                return mcpError(id, -32601, "method not found: " + method);
        }
    }

    private String mcpResult(Object id, JSONObject result) throws Exception {
        JSONObject out = new JSONObject();
        out.put("jsonrpc", "2.0");
        out.put("id", id == null ? JSONObject.NULL : id);
        out.put("result", result);
        return out.toString() + "\n";
    }

    private String mcpError(Object id, int code, String message)
            throws Exception {
        JSONObject out = new JSONObject();
        out.put("jsonrpc", "2.0");
        out.put("id", id == null ? JSONObject.NULL : id);
        out.put("error", new JSONObject().put("code", code)
                .put("message", message));
        return out.toString() + "\n";
    }

    private org.json.JSONArray mcpTools() throws Exception {
        org.json.JSONArray tools = new org.json.JSONArray();
        tools.put(mcpTool("desktop_observe",
                "Compact accessibility snapshot (#id list, obs token,"
                        + " notes). No screenshot needed.",
                new JSONObject()));
        JSONObject actProps = new JSONObject();
        actProps.put("steps", new JSONObject().put("type", "string")
                .put("description", "Batch steps, one per line:"
                        + " click:Text / id:3 / wait:Text:5 / type:hello /"
                        + " back / home / scroll:down / open:com.pkg"));
        actProps.put("verb", new JSONObject().put("type", "string")
                .put("description", "Single verb: click|id|type|back|"
                        + "home|scroll|open|wait|recents|notifications"));
        actProps.put("arg", new JSONObject().put("type", "string"));
        tools.put(mcpTool("desktop_act",
                "Act on the phone screen. Mode/stop/scope-lock rules"
                        + " apply exactly as the HTTP fast routes.",
                actProps));
        JSONObject annProps = new JSONObject();
        annProps.put("text", new JSONObject().put("type", "string")
                .put("description", "Target label to box on screen"));
        tools.put(mcpTool("overlay_annotate",
                "Draw a box + label around a screen element (guide).",
                annProps));
        tools.put(mcpTool("session_status",
                "Mode, stopped/paused reason, lock, last action, timings.",
                new JSONObject()));
        tools.put(mcpTool("session_resume",
                "Resume after a stop/pause (explicit).", new JSONObject()));
        tools.put(mcpTool("session_stop",
                "Stop execution immediately, incl. inside wait.",
                new JSONObject()));

        // ---- 3.50 Ultron Pilot inside OpenCode + Claude chats ----
        tools.put(mcpTool("pilot_snapshot",
                "Ultron Pilot: read current screen elements (#id label "
                + "[rid] bounds click/edit/scroll/password, passwords "
                + "masked). Call first and after every action to verify.",
                new JSONObject()));
        JSONObject tapP = new JSONObject();
        tapP.put("id", new JSONObject().put("type", "integer")
                .put("description", "element #id from pilot_snapshot"));
        tapP.put("label", new JSONObject().put("type", "string")
                .put("description", "element label if no id"));
        tapP.put("x", new JSONObject().put("type", "integer"));
        tapP.put("y", new JSONObject().put("type", "integer"));
        tapP.put("confirmed", new JSONObject().put("type", "boolean")
                .put("description", "true ONLY after user said Yes to "
                        + "a CONFIRM_REQUIRED send/post/buy/delete"));
        tools.put(mcpTool("pilot_tap",
                "Tap one element. Risky send/post/buy/delete taps "
                + "return CONFIRM_REQUIRED until confirmed=true.",
                tapP));
        JSONObject scrollP = new JSONObject();
        scrollP.put("direction", new JSONObject().put("type", "string")
                .put("description", "down|up"));
        tools.put(mcpTool("pilot_scroll", "Scroll the screen.", scrollP));
        JSONObject typeP = new JSONObject();
        typeP.put("text", new JSONObject().put("type", "string"));
        typeP.put("id", new JSONObject().put("type", "integer")
                .put("description", "edit field #id"));
        typeP.put("label", new JSONObject().put("type", "string"));
        tools.put(mcpTool("pilot_type",
                "Type into an edit field. Password/OTP fields refused.",
                typeP));
        JSONObject openP = new JSONObject();
        openP.put("app", new JSONObject().put("type", "string")
                .put("description", "app name or package"));
        tools.put(mcpTool("pilot_open_app",
                "Open an app by name/package. Banking/password apps "
                + "refused.", openP));
        tools.put(mcpTool("pilot_back", "Android Back.", new JSONObject()));
        tools.put(mcpTool("pilot_home", "Android Home.", new JSONObject()));
        JSONObject waitP = new JSONObject();
        waitP.put("seconds", new JSONObject().put("type", "integer"));
        waitP.put("text", new JSONObject().put("type", "string")
                .put("description", "wait until this text appears"));
        tools.put(mcpTool("pilot_wait", "Wait seconds or for text.",
                waitP));
        tools.put(mcpTool("pilot_status",
                "Pilot mode/state/accessibility/foreground app.",
                new JSONObject()));
        tools.put(mcpTool("pilot_stop",
                "Stop Pilot actions immediately.", new JSONObject()));
        tools.put(mcpTool("pilot_resume",
                "Resume Pilot after stop, only when user said continue.",
                new JSONObject()));
        JSONObject doneP = new JSONObject();
        doneP.put("summary", new JSONObject().put("type", "string"));
        tools.put(mcpTool("pilot_done",
                "Finish: hide STOP overlay, back to background mode. "
                + "Call only after verifying result on screen.", doneP));
        JSONObject instP = new JSONObject();
        instP.put("command", new JSONObject().put("type", "string")
                .put("description", "e.g. flashlight on, alarm 7:30, "
                        + "battery, volume up, next song, call 0750..., "
                        + "wifi settings, open Calculator (ku/ar/en)"));
        tools.put(mcpTool("pilot_instant",
                "Instant Ultron command, no planning needed.", instP));
        tools.put(mcpTool("camera_capture",
                "Capture screen image for vision models (returned as "
                + "image + file path). Protected screens may be black.",
                new JSONObject()));
        JSONObject memP = new JSONObject();
        memP.put("text", new JSONObject().put("type", "string"));
        tools.put(mcpTool("memory_remember",
                "Remember a fact locally. Secrets refused.", memP));
        JSONObject recP = new JSONObject();
        recP.put("query", new JSONObject().put("type", "string"));
        tools.put(mcpTool("memory_recall",
                "Recall remembered facts matching query (empty=all).",
                recP));
        tools.put(mcpTool("memory_delete",
                "Delete remembered facts matching text.", memP));
        tools.put(mcpTool("routines_list", "List Ultron routines.",
                new JSONObject()));
        JSONObject rouP = new JSONObject();
        rouP.put("name", new JSONObject().put("type", "string"));
        rouP.put("commands", new JSONObject().put("type", "string")
                .put("description", "instant commands separated by ;;"));
        tools.put(mcpTool("routines_create",
                "Create routine: name + instant commands separated ;;",
                rouP));
        JSONObject runP = new JSONObject();
        runP.put("name", new JSONObject().put("type", "string"));
        tools.put(mcpTool("routines_run", "Run a saved routine.", runP));
        tools.put(mcpTool("routines_delete", "Delete a routine.", runP));
        JSONObject cityP = new JSONObject();
        cityP.put("city", new JSONObject().put("type", "string"));
        tools.put(mcpTool("weather", "Current weather for a city.",
                cityP));
        tools.put(mcpTool("news", "Latest world news headlines.",
                new JSONObject()));
        JSONObject searchP = new JSONObject();
        searchP.put("query", new JSONObject().put("type", "string"));
        tools.put(mcpTool("web_search", "Search the web, top results.",
                searchP));
        return tools;
    }

    private JSONObject mcpTool(String name, String description,
                               JSONObject properties) throws Exception {
        JSONObject schema = new JSONObject();
        schema.put("type", "object");
        schema.put("properties", properties);
        JSONObject tool = new JSONObject();
        tool.put("name", name);
        tool.put("description", description);
        tool.put("inputSchema", schema);
        return tool;
    }

    private String mcpCall(String name, JSONObject args) {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        switch (name) {
            case "desktop_observe":
                return svc == null ? a11yOff() : svc.snapshot();
            case "desktop_act": {
                String steps = args.optString("steps", "");
                if (!steps.trim().isEmpty()) return fastBatch(steps);
                String verb = args.optString("verb", "").trim();
                String arg = args.optString("arg", "");
                if (verb.isEmpty())
                    return "FAIL usage: desktop_act {steps} or {verb,arg}";
                return fastAct(verb, arg);
            }
            case "overlay_annotate":
                return svc == null ? a11yOff()
                        : svc.annotate(args.optString("text", ""));
            case "session_status":
                return sessionStatus();
            case "session_resume":
                PhoneAccessibilityService.resume();
                return "RESUMED mode=" + PhoneAccessibilityService.mode;
            case "session_stop":
                PhoneAccessibilityService.stopWith("session_stop");
                return "STOPPED";
            default:
                if (name.startsWith("pilot_")
                        || name.equals("camera_capture")
                        || name.startsWith("memory_")
                        || name.startsWith("routines_")
                        || name.equals("weather") || name.equals("news")
                        || name.equals("web_search"))
                    return pilotCall(name, args);
                return "FAIL unknown-tool: " + name;
        }
    }

    // ---------- 3.50 Ultron Pilot inside OpenCode + Claude chats ----------
    // Same tools, safety and stop in both chats; the model selected
    // in the chat is the planner. Inspired by OpenUltron Pilot
    // (Apache-2.0); native implementation, no code copied.

    private String pilotModeSet(boolean on) {
        PhoneAccessibilityService.pilotMode = on;
        if (on) {
            PhoneAccessibilityService.resume();
            PhoneAccessibilityService.mode = "drive";
            PhoneAccessibilityService.pilotState = "idle";
        } else {
            PhoneAccessibilityService.stopWith("pilot-off");
            PhoneAccessibilityService.mode = "background";
            PhoneAccessibilityService.pilotState = "idle";
            PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
            if (svc != null) svc.hidePilotStop();
        }
        return "OK pilot=" + (on ? "on" : "off")
                + " accessibility=" + (PhoneAccessibilityService.instance != null
                        ? "enabled" : "NOT-enabled");
    }

    private String pilotGate() {
        if (!PhoneAccessibilityService.pilotMode)
            return "FAIL pilot-off: Pilot is OFF. Tell the user in "
                    + "Sorani Kurdish to tap the Pilot toggle in the "
                    + "chat header (Claude chat: /pilot), then retry.";
        if (PhoneAccessibilityService.instance == null)
            return "FAIL accessibility-off: tell the user in Sorani "
                    + "Kurdish to tap the Pilot toggle and enable "
                    + "Cyber Yousf in Android Accessibility settings, "
                    + "then retry.";
        if (PhoneAccessibilityService.stopped)
            return "STOPPED " + PhoneAccessibilityService.pausedReason
                    + " - stop now; only pilot_resume after the user "
                    + "says continue.";
        return null;
    }

    private String pilotSensitive() {
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        if (svc == null) return null;
        String pkg = svc.windowPackage();
        if (PilotLogic.sensitiveApp(pkg, appLabel(pkg)))
            return "REFUSED sensitive-app: " + pkg + " - Pilot never "
                    + "reads or acts in banking/payment/password apps. "
                    + "Tell the user to do this part themselves.";
        return null;
    }

    private void pilotActing() {
        PhoneAccessibilityService.resume();
        PhoneAccessibilityService.mode = "drive";
        PhoneAccessibilityService.pilotState = "tool";
        PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
        if (svc != null) svc.showPilotStop();
    }

    private String pilotCall(String name, JSONObject args) {
        try {
            switch (name) {
                case "pilot_status": {
                    PhoneAccessibilityService svc =
                            PhoneAccessibilityService.instance;
                    return "pilot=" + (PhoneAccessibilityService.pilotMode
                            ? "on" : "off")
                            + " state=" + PhoneAccessibilityService.pilotState
                            + " accessibility=" + (svc != null
                                    ? "enabled" : "NOT-enabled")
                            + " stopped=" + PhoneAccessibilityService.stopped
                            + " window=" + (svc == null ? "-"
                                    : svc.windowPackage());
                }
                case "pilot_stop": {
                    PhoneAccessibilityService.stopWith("pilot-stop");
                    PhoneAccessibilityService.pilotState = "idle";
                    PhoneAccessibilityService.mode = "background";
                    PhoneAccessibilityService svc =
                            PhoneAccessibilityService.instance;
                    if (svc != null) svc.hidePilotStop();
                    return "STOPPED pilot actions halted immediately";
                }
                case "pilot_resume": {
                    if (!PhoneAccessibilityService.pilotMode)
                        return pilotGate();
                    PhoneAccessibilityService.resume();
                    PhoneAccessibilityService.mode = "drive";
                    PhoneAccessibilityService.pilotState = "idle";
                    return "OK pilot resumed";
                }
                case "pilot_done": {
                    PhoneAccessibilityService.pilotState = "done";
                    PhoneAccessibilityService.mode = "background";
                    PhoneAccessibilityService svc =
                            PhoneAccessibilityService.instance;
                    if (svc != null) svc.hidePilotStop();
                    return "OK pilot done: " + args.optString("summary", "");
                }
                case "pilot_instant":
                    return pilotInstant(args.optString("command", ""));
                case "memory_remember": return pilotMemoryRemember(
                        args.optString("text", ""));
                case "memory_recall": return pilotMemoryRecall(
                        args.optString("query", ""));
                case "memory_delete": return pilotMemoryDelete(
                        args.optString("text", ""));
                case "routines_list": return pilotRoutinesList();
                case "routines_create": return pilotRoutinesCreate(
                        args.optString("name", ""),
                        args.optString("commands", ""));
                case "routines_run": return pilotRoutinesRun(
                        args.optString("name", ""));
                case "routines_delete": return pilotRoutinesDelete(
                        args.optString("name", ""));
                case "weather": return pilotWeather(
                        args.optString("city", ""));
                case "news": return pilotNews();
                case "web_search": return pilotWebSearch(
                        args.optString("query", ""));
                case "camera_capture": {
                    String g = pilotGate();
                    if (g != null) return g;
                    String s = pilotSensitive();
                    if (s != null) return s;
                    Map<String, String> q = new HashMap<>();
                    q.put("path", "/storage/emulated/0/Pictures/"
                            + "cyber-pilot.png");
                    String r = route("POST", "/phone/screen/capture",
                            q, "");
                    return "OK image=/storage/emulated/0/Pictures/"
                            + "cyber-pilot.png " + r.trim()
                            + "\nDescribe only what you can actually "
                            + "see in the image; if you cannot view "
                            + "images, say so honestly.";
                }
                default: break;
            }
            // acting tools below need Pilot on + accessibility
            String gate = pilotGate();
            if (gate != null) return gate;
            String sens = pilotSensitive();
            if (sens != null && !name.equals("pilot_back")
                    && !name.equals("pilot_home")) return sens;
            PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
            pilotActing();
            switch (name) {
                case "pilot_snapshot": {
                    PhoneAccessibilityService.pilotState = "thinking";
                    String snap = svc.snapshot("concise", false);
                    if (snap.length() > 12000)
                        snap = snap.substring(0, 12000);
                    return "pilot=on window=" + svc.windowPackage()
                            + "\n" + snap;
                }
                case "pilot_tap": {
                    int id = args.has("id") ? args.optInt("id", -1) : -1;
                    String label = args.optString("label", "");
                    if (id >= 0) {
                        String[] lab = PilotLogic.snapshotLabel(
                                svc.snapshot("concise", false), id);
                        if (label.isEmpty()) label = lab[0];
                        if (PilotLogic.riskyLabel(lab[0], lab[1])
                                && !args.optBoolean("confirmed", false))
                            return "CONFIRM_REQUIRED tap \"" + lab[0]
                                    + "\": ask the user in this chat "
                                    + "Yes/No first; only if they clearly "
                                    + "say yes, call pilot_tap again with "
                                    + "confirmed=true. A No ends it.";
                    } else if (!label.isEmpty()
                            && PilotLogic.riskyLabel(label, "")
                            && !args.optBoolean("confirmed", false)) {
                        return "CONFIRM_REQUIRED tap \"" + label
                                + "\": ask the user in this chat Yes/No "
                                + "first; only if they clearly say yes, "
                                + "call pilot_tap again confirmed=true.";
                    }
                    String r;
                    if (id >= 0) r = fastAct("id", String.valueOf(id));
                    else if (args.has("x") && args.has("y"))
                        r = fastAct("tapxy", args.optInt("x") + ","
                                + args.optInt("y"));
                    else if (!label.isEmpty()) r = fastAct("click", label);
                    else return "FAIL pilot_tap needs id, label or x/y";
                    return r + "\nVERIFY: pilot_snapshot now and check "
                            + "the result on screen before next step.";
                }
                case "pilot_scroll":
                    return fastAct("scroll",
                            "up".equals(args.optString("direction", "down"))
                                    ? "up" : "down")
                            + "\nVERIFY: pilot_snapshot now.";
                case "pilot_type": {
                    String text = args.optString("text", "");
                    int id = args.has("id") ? args.optInt("id", -1) : -1;
                    String label = args.optString("label", "");
                    if (id >= 0) {
                        String[] lab = PilotLogic.snapshotLabel(
                                svc.snapshot("concise", false), id);
                        if (label.isEmpty()) label = lab[0];
                        if (PilotLogic.secretField(lab[0], lab[1]))
                            return "REFUSED secret-field: Pilot never "
                                    + "types passwords/PIN/OTP. Tell the "
                                    + "user to type it themselves.";
                    } else if (PilotLogic.secretField(label, "")) {
                        return "REFUSED secret-field: Pilot never types "
                                + "passwords/PIN/OTP.";
                    }
                    if (text.isEmpty()) return "FAIL pilot_type no text";
                    String r = fastAct("type", text, "", id, label,
                            false, 10);
                    return r + "\nVERIFY: pilot_snapshot now.";
                }
                case "pilot_open_app": {
                    String app = args.optString("app", "");
                    if (app.isEmpty()) return "FAIL pilot_open_app no app";
                    if (PilotLogic.sensitiveApp(app, app))
                        return "REFUSED sensitive-app: " + app;
                    String r = fastAct("open", app);
                    sleepMs(900);
                    String s2 = pilotSensitive();
                    if (s2 != null) return r + "\n" + s2;
                    return r + "\nVERIFY: pilot_snapshot now.";
                }
                case "pilot_back":
                    return fastAct("back", "")
                            + "\nVERIFY: pilot_snapshot now.";
                case "pilot_home":
                    return fastAct("home", "")
                            + "\nVERIFY: pilot_snapshot now.";
                case "pilot_wait": {
                    String text = args.optString("text", "");
                    int secs = Math.max(1, Math.min(30,
                            args.optInt("seconds", 3)));
                    if (!text.isEmpty())
                        return fastAct("wait", text, "", -1, "", false,
                                secs) + "\nVERIFY: pilot_snapshot now.";
                    long end = System.currentTimeMillis() + secs * 1000L;
                    while (System.currentTimeMillis() < end) {
                        if (PhoneAccessibilityService.stopped)
                            return "STOPPED during wait";
                        sleepMs(200);
                    }
                    return "OK waited " + secs
                            + "s\nVERIFY: pilot_snapshot now.";
                }
                default:
                    return "FAIL unknown-tool: " + name;
            }
        } catch (Exception e) {
            return "FAIL pilot: " + e.getMessage();
        }
    }

    private String pilotCameraBase64() {
        try {
            File f = new File("/storage/emulated/0/Pictures/"
                    + "cyber-pilot.png");
            if (!f.exists() || f.length() == 0) return null;
            Bitmap bmp = BitmapFactory.decodeFile(f.getPath());
            if (bmp == null) return null;
            int w = bmp.getWidth(), h = bmp.getHeight();
            if (w > 720) {
                bmp = Bitmap.createScaledBitmap(bmp, 720,
                        Math.max(1, h * 720 / w), true);
            }
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bmp.compress(Bitmap.CompressFormat.JPEG, 72, out);
            return Base64.encodeToString(out.toByteArray(),
                    Base64.NO_WRAP);
        } catch (Exception e) {
            return null;
        }
    }

    // ---- instant commands (original Ultron, no model) ----
    private String pilotInstant(String command) {
        String cmd = command == null ? "" : command.trim();
        if (cmd.isEmpty()) return "FAIL pilot_instant no command";
        String[] inst = PilotLogic.parseInstantExtra(cmd);
        if (inst == null) inst = FastLogic.parseInstant(cmd);
        if (inst == null)
            return "FAIL not-instant-command: " + cmd
                    + " (task-like text: use pilot_snapshot + steps)";
        return pilotInstantExec(inst[0], inst[1]);
    }

    private String pilotInstantExec(String verb, String arg) {
        try {
            switch (verb) {
                case "flashlight": {
                    android.hardware.camera2.CameraManager cm =
                            (android.hardware.camera2.CameraManager)
                                    context.getSystemService(
                                            Context.CAMERA_SERVICE);
                    String camId = null;
                    for (String id : cm.getCameraIdList()) {
                        Boolean flash = cm.getCameraCharacteristics(id)
                                .get(android.hardware.camera2
                                        .CameraCharacteristics
                                        .FLASH_INFO_AVAILABLE);
                        if (Boolean.TRUE.equals(flash)) {
                            camId = id; break;
                        }
                    }
                    if (camId == null) return "FAIL no-flashlight";
                    boolean on = !"off".equals(arg);
                    if ("toggle".equals(arg)) {
                        boolean cur = context.getSharedPreferences(
                                "cyber", Context.MODE_PRIVATE)
                                .getBoolean("pilotTorch", false);
                        on = !cur;
                    }
                    cm.setTorchMode(camId, on);
                    context.getSharedPreferences("cyber",
                            Context.MODE_PRIVATE).edit()
                            .putBoolean("pilotTorch", on).apply();
                    return "OK flashlight " + (on ? "on" : "off");
                }
                case "volume": {
                    android.media.AudioManager am =
                            (android.media.AudioManager)
                                    context.getSystemService(
                                            Context.AUDIO_SERVICE);
                    int dir = "up".equals(arg)
                            ? android.media.AudioManager.ADJUST_RAISE
                            : "down".equals(arg)
                            ? android.media.AudioManager.ADJUST_LOWER
                            : android.media.AudioManager.ADJUST_MUTE;
                    am.adjustStreamVolume(
                            android.media.AudioManager.STREAM_MUSIC, dir,
                            android.media.AudioManager.FLAG_SHOW_UI);
                    return "OK volume " + arg;
                }
                case "battery": {
                    android.os.BatteryManager bm =
                            (android.os.BatteryManager)
                                    context.getSystemService(
                                            Context.BATTERY_SERVICE);
                    int pct = bm.getIntProperty(android.os.BatteryManager
                            .BATTERY_PROPERTY_CAPACITY);
                    return "OK battery " + pct + "%";
                }
                case "alarm": {
                    String[] hm = arg.split(":");
                    Intent i = new Intent(
                            android.provider.AlarmClock.ACTION_SET_ALARM);
                    i.putExtra(android.provider.AlarmClock.EXTRA_HOUR,
                            Integer.parseInt(hm[0]));
                    i.putExtra(android.provider.AlarmClock.EXTRA_MINUTES,
                            hm.length > 1 ? Integer.parseInt(hm[1]) : 0);
                    i.putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI,
                            true);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(i);
                    return "OK alarm " + arg;
                }
                case "timer": {
                    Intent i = new Intent(
                            android.provider.AlarmClock.ACTION_SET_TIMER);
                    i.putExtra(android.provider.AlarmClock.EXTRA_LENGTH,
                            Integer.parseInt(arg));
                    i.putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI,
                            true);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(i);
                    return "OK timer " + arg + "s";
                }
                case "music": {
                    android.media.AudioManager am =
                            (android.media.AudioManager)
                                    context.getSystemService(
                                            Context.AUDIO_SERVICE);
                    int code = "next".equals(arg)
                            ? android.view.KeyEvent.KEYCODE_MEDIA_NEXT
                            : "prev".equals(arg)
                            ? android.view.KeyEvent.KEYCODE_MEDIA_PREVIOUS
                            : "pause".equals(arg)
                            ? android.view.KeyEvent.KEYCODE_MEDIA_PAUSE
                            : android.view.KeyEvent.KEYCODE_MEDIA_PLAY;
                    am.dispatchMediaKeyEvent(new android.view.KeyEvent(
                            android.view.KeyEvent.ACTION_DOWN, code));
                    am.dispatchMediaKeyEvent(new android.view.KeyEvent(
                            android.view.KeyEvent.ACTION_UP, code));
                    return "OK music " + arg;
                }
                case "play": {
                    Intent i = new Intent(Intent.ACTION_SEARCH);
                    i.setPackage("com.google.android.youtube");
                    i.putExtra("query", arg);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    try {
                        context.startActivity(i);
                    } catch (Exception e) {
                        Intent w = new Intent(Intent.ACTION_VIEW,
                                Uri.parse("https://www.youtube.com/"
                                        + "results?search_query="
                                        + URLEncoder.encode(arg, "UTF-8")));
                        w.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        context.startActivity(w);
                    }
                    return "OK play " + arg;
                }
                case "call": {
                    Intent i = new Intent(Intent.ACTION_DIAL,
                            Uri.parse("tel:" + arg));
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(i);
                    return "OK dialer opened for " + arg
                            + " (user presses call)";
                }
                case "settings": {
                    Intent i = new Intent("wifi".equals(arg)
                            ? Settings.ACTION_WIFI_SETTINGS
                            : Settings.ACTION_SETTINGS);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(i);
                    return "OK settings " + arg;
                }
                case "open": {
                    if (PilotLogic.sensitiveApp(arg, arg))
                        return "REFUSED sensitive-app: " + arg;
                    PhoneAccessibilityService.pilotMode = true;
                    pilotActing();
                    return fastAct("open", arg);
                }
                case "back": case "home": case "recents":
                case "notifications": case "scroll-down":
                case "scroll-up": case "tap": case "id":
                case "type": case "wait": case "snapshot": {
                    String g = pilotGate();
                    if (g != null) return g;
                    pilotActing();
                    if (verb.equals("snapshot"))
                        return pilotCall("pilot_snapshot",
                                new JSONObject());
                    if (verb.equals("tap")) {
                        if (PilotLogic.riskyLabel(arg, ""))
                            return "CONFIRM_REQUIRED tap \"" + arg
                                    + "\": ask user Yes/No in chat first.";
                        return fastAct("click", arg);
                    }
                    if (verb.equals("id")) return fastAct("id", arg);
                    if (verb.equals("type")) return fastAct("type", arg);
                    if (verb.equals("wait"))
                        return fastAct("wait", arg, "", -1, "", false, 15);
                    if (verb.startsWith("scroll"))
                        return fastAct("scroll",
                                verb.equals("scroll-up") ? "up" : "down");
                    return fastAct(verb, "");
                }
                default:
                    return "FAIL unknown-instant: " + verb;
            }
        } catch (Exception e) {
            return "FAIL instant " + verb + ": " + e.getMessage();
        }
    }

    // ---- memory / routines (local files, secrets refused) ----
    private File pilotFile(String name) {
        return new File(context.getFilesDir(), name);
    }

    private java.util.List<String> pilotReadLines(String name) {
        java.util.List<String> out = new java.util.ArrayList<>();
        try {
            File f = pilotFile(name);
            if (!f.exists()) return out;
            BufferedReader br = new BufferedReader(new InputStreamReader(
                    new FileInputStream(f), StandardCharsets.UTF_8));
            String line;
            while ((line = br.readLine()) != null)
                if (!line.trim().isEmpty()) out.add(line);
            br.close();
        } catch (Exception ignored) { }
        return out;
    }

    private void pilotWriteLines(String name,
                                 java.util.List<String> lines)
            throws Exception {
        File f = pilotFile(name);
        try (OutputStream os = new FileOutputStream(f)) {
            for (String l : lines)
                os.write((l + "\n").getBytes(StandardCharsets.UTF_8));
        }
    }

    private String pilotMemoryRemember(String text) throws Exception {
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return "FAIL memory_remember no text";
        if (PilotLogic.looksSecret(t))
            return "REFUSED secret-memory: passwords/codes/cards are "
                    + "never stored.";
        java.util.List<String> lines = pilotReadLines("ultron-memory.txt");
        lines.add(t.replace("\n", " "));
        pilotWriteLines("ultron-memory.txt", lines);
        return "OK remembered (" + lines.size() + " facts)";
    }

    private String pilotMemoryRecall(String query) {
        java.util.List<String> lines = pilotReadLines("ultron-memory.txt");
        String q = query == null ? "" : query.trim().toLowerCase();
        StringBuilder sb = new StringBuilder();
        int n = 0;
        for (String l : lines) {
            if (q.isEmpty() || l.toLowerCase().contains(q)
                    || q.contains(l.toLowerCase())) {
                sb.append("- ").append(l).append("\n");
                n++;
            }
        }
        if (n == 0) {
            // loose recall: return all so the model can match meaning
            for (String l : lines) sb.append("- ").append(l).append("\n");
            n = lines.size();
        }
        return n == 0 ? "OK memory empty"
                : "OK memory " + n + " fact(s):\n" + sb;
    }

    private String pilotMemoryDelete(String text) throws Exception {
        String t = text == null ? "" : text.trim().toLowerCase();
        if (t.isEmpty()) return "FAIL memory_delete no text";
        java.util.List<String> lines = pilotReadLines("ultron-memory.txt");
        int before = lines.size();
        lines.removeIf(l -> l.toLowerCase().contains(t));
        pilotWriteLines("ultron-memory.txt", lines);
        return "OK memory deleted " + (before - lines.size())
                + ", left " + lines.size();
    }

    private String pilotRoutinesList() {
        java.util.List<String> lines =
                pilotReadLines("ultron-routines.txt");
        if (lines.isEmpty()) return "OK routines empty";
        StringBuilder sb = new StringBuilder("OK routines:\n");
        for (String l : lines) sb.append("- ").append(l).append("\n");
        return sb.toString();
    }

    private String pilotRoutinesCreate(String name, String commands)
            throws Exception {
        String n = name == null ? "" : name.trim();
        String c = commands == null ? "" : commands.trim();
        if (n.isEmpty() || c.isEmpty())
            return "FAIL routines_create needs name + commands (;;)";
        java.util.List<String> lines =
                pilotReadLines("ultron-routines.txt");
        lines.removeIf(l -> l.toLowerCase().startsWith(
                n.toLowerCase() + "\t"));
        lines.add(n.replace("\t", " ") + "\t"
                + c.replace("\n", " "));
        pilotWriteLines("ultron-routines.txt", lines);
        return "OK routine saved: " + n;
    }

    private String pilotRoutinesDelete(String name) throws Exception {
        String n = name == null ? "" : name.trim().toLowerCase();
        java.util.List<String> lines =
                pilotReadLines("ultron-routines.txt");
        int before = lines.size();
        lines.removeIf(l -> l.toLowerCase().startsWith(n + "\t"));
        pilotWriteLines("ultron-routines.txt", lines);
        return "OK routines deleted " + (before - lines.size());
    }

    private String pilotRoutinesRun(String name) {
        String n = name == null ? "" : name.trim().toLowerCase();
        for (String l : pilotReadLines("ultron-routines.txt")) {
            int tab = l.indexOf('\t');
            if (tab < 0) continue;
            if (!l.substring(0, tab).trim().toLowerCase().equals(n))
                continue;
            StringBuilder sb = new StringBuilder("routine ")
                    .append(name).append(":\n");
            for (String cmd : l.substring(tab + 1).split(";;")) {
                String c = cmd.trim();
                if (c.isEmpty()) continue;
                sb.append(c).append(" -> ")
                        .append(pilotInstant(c)).append("\n");
                if (PhoneAccessibilityService.stopped) {
                    sb.append("STOPPED\n");
                    break;
                }
            }
            return sb.toString();
        }
        return "FAIL routine-not-found: " + name
                + " (routines_list shows saved ones)";
    }

    // ---- weather / news / search (no keys) ----
    private String pilotHttpGet(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection)
                new java.net.URL(url).openConnection();
        c.setConnectTimeout(8000);
        c.setReadTimeout(12000);
        c.setRequestProperty("User-Agent", "CyberYousf/3.50");
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(
                c.getInputStream(), StandardCharsets.UTF_8))) {
            char[] buf = new char[8192];
            int n;
            while ((n = br.read(buf)) > 0) {
                sb.append(buf, 0, n);
                if (sb.length() > 300000) break;
            }
        } finally {
            c.disconnect();
        }
        return sb.toString();
    }

    private String pilotWeather(String city) {
        try {
            String c = city == null || city.trim().isEmpty()
                    ? "Erbil" : city.trim();
            String geo = pilotHttpGet("https://geocoding-api.open-meteo"
                    + ".com/v1/search?count=1&name="
                    + URLEncoder.encode(c, "UTF-8"));
            JSONObject g = new JSONObject(geo);
            org.json.JSONArray results = g.optJSONArray("results");
            if (results == null || results.length() == 0)
                return "FAIL weather city-not-found: " + c;
            JSONObject place = results.getJSONObject(0);
            String fc = pilotHttpGet("https://api.open-meteo.com/v1/"
                    + "forecast?current=temperature_2m,weather_code,"
                    + "wind_speed_10m&latitude=" + place.getDouble("latitude")
                    + "&longitude=" + place.getDouble("longitude"));
            JSONObject cur = new JSONObject(fc).getJSONObject("current");
            return "OK weather " + place.optString("name", c)
                    + " " + cur.optDouble("temperature_2m") + "C"
                    + " wind " + cur.optDouble("wind_speed_10m")
                    + " km/h code " + cur.optInt("weather_code")
                    + " (Open-Meteo)";
        } catch (Exception e) {
            return "FAIL weather: " + e.getMessage();
        }
    }

    private String pilotNews() {
        try {
            String xml = pilotHttpGet(
                    "https://feeds.bbci.co.uk/news/world/rss.xml");
            java.util.regex.Matcher m = java.util.regex.Pattern
                    .compile("<item>.*?<title>(?:<!\\[CDATA\\[)?(.*?)(?:\\]\\]>)?</title>",
                            java.util.regex.Pattern.DOTALL)
                    .matcher(xml);
            StringBuilder sb = new StringBuilder("OK news (BBC World):\n");
            int n = 0;
            while (m.find() && n < 5) {
                sb.append("- ").append(m.group(1).trim()).append("\n");
                n++;
            }
            return n == 0 ? "FAIL news empty" : sb.toString();
        } catch (Exception e) {
            return "FAIL news: " + e.getMessage();
        }
    }

    private String pilotWebSearch(String query) {
        try {
            String q = query == null ? "" : query.trim();
            if (q.isEmpty()) return "FAIL web_search no query";
            String json = pilotHttpGet("https://api.duckduckgo.com/?q="
                    + URLEncoder.encode(q, "UTF-8")
                    + "&format=json&no_html=1&skip_disambig=1");
            JSONObject o = new JSONObject(json);
            StringBuilder sb = new StringBuilder("OK search: ")
                    .append(q).append("\n");
            String abs = o.optString("AbstractText", "");
            if (!abs.isEmpty())
                sb.append(abs).append("\n")
                        .append(o.optString("AbstractURL", ""))
                        .append("\n");
            org.json.JSONArray topics = o.optJSONArray("RelatedTopics");
            int n = 0;
            if (topics != null) {
                for (int i = 0; i < topics.length() && n < 5; i++) {
                    JSONObject t = topics.optJSONObject(i);
                    if (t == null) continue;
                    String text = t.optString("Text", "");
                    if (text.isEmpty()) continue;
                    sb.append("- ").append(text).append("\n  ")
                            .append(t.optString("FirstURL", ""))
                            .append("\n");
                    n++;
                }
            }
            if (abs.isEmpty() && n == 0)
                return "FAIL search no-results for: " + q
                        + " (try different words)";
            return sb.toString();
        } catch (Exception e) {
            return "FAIL web_search: " + e.getMessage();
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
                    "/phone/usage", "/phone/fast/snapshot",
                    "/phone/fast/status", "/phone/fast/journal",
                    "/phone/fast/replay", "/phone/fast/timings",
                    "/phone/fast/doctor", "/phone/fast/selfcheck",
                    "/phone/fast/notes", "/phone/fast/macros",
                    "/phone/fast/focus", "/phone/fast/reflect",
                    "/phone/tool/desktop_observe",
                    "/phone/tool/session_status"));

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
