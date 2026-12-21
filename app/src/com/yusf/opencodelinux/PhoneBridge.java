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
                server = new ServerSocket(PORT, 16, InetAddress.getByName("127.0.0.1"));
                while (running) {
                    Socket s = server.accept();
                    new Thread(() -> handle(s)).start();
                }
            } catch (IOException ignored) { }
        }, "phone-bridge").start();
    }

    public void stop() {
        running = false;
        try { if (server != null) server.close(); } catch (IOException ignored) { }
    }

    private void handle(Socket s) {
        try (Socket sock = s) {
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(sock.getInputStream(), StandardCharsets.UTF_8));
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
            StringBuilder body = new StringBuilder();
            for (int i = 0; i < contentLength; i++) {
                int c = in.read();
                if (c < 0) break;
                body.append((char) c);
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

            String given = headers.get("x-phone-token");
            if (given == null) given = q.get("token");
            int code = 200;
            String result;
            if (!token.equals(given)) {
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
            byte[] bytes = result.getBytes(StandardCharsets.UTF_8);
            OutputStream out = sock.getOutputStream();
            out.write(("HTTP/1.1 " + code + " OK\r\nContent-Type: text/plain; charset=utf-8\r\n"
                    + "Content-Length: " + bytes.length + "\r\nConnection: close\r\n\r\n")
                    .getBytes(StandardCharsets.UTF_8));
            out.write(bytes);
            out.flush();
        } catch (IOException ignored) { }
    }

    private String route(String method, String path, Map<String, String> q, String body)
            throws Exception {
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
                if (cmd.isEmpty()) return "usage: POST /phone/shell body=<host shell command>\n";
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
                return listFiles(p);
            }
            case "/phone/files/read": {
                String p = q.getOrDefault("path", "");
                File f = new File(p);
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
                File f = new File(p);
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
                        + "Auth: header X-Phone-Token (token in /root/work/PHONE.md)\n";
        }
    }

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
        return sb.toString();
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
