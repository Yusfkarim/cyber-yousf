package com.yusf.opencodelinux;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Intent;
import android.net.VpnService;
import android.os.Build;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileOutputStream;

import hev.htproxy.TProxyService;

/**
 * Cyber Yousf 3.47 real VPN.
 *
 * Android VpnService TUN -> hev-socks5-tunnel (tun2socks, MIT,
 * built from heiher/hev-socks5-tunnel) -> local SOCKS5
 * 127.0.0.1:10808 (vpn-manager.py) -> chosen free SOCKS5 server.
 *
 * All other apps and the Shizuku phone shell (uid 2000) route
 * through the TUN, so they keep working with the VPN exit IP.
 * Cyber Yousf itself is excluded from the TUN
 * (addDisallowedApplication) — the standard loop-prevention every
 * tun2socks client uses (v2rayNG does the same): the local proxy
 * upstream sockets must egress on the physical network. The app's
 * own agents (OpenCode/Claude/terminal/curl) are routed through
 * the same local proxy by env, so they show the same VPN exit IP.
 *
 * DNS: hev mapdns fake-DNS (198.18.0.2). Domain names are carried
 * to the upstream SOCKS5 server and resolved there (no local DNS
 * leak, works even when the free server has no UDP relay).
 * Switching/rotating the upstream server happens inside
 * vpn-manager.py; the TUN stays up, so rotation does not drop
 * other apps. IPv4 route 0.0.0.0/0 + IPv6 route ::/0 (no leak).
 */
public class PhoneVpnService extends VpnService {
    public static volatile boolean running = false;
    private ParcelFileDescriptor tun;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && "stop".equals(intent.getAction())) {
            stopVpn();
            stopSelf();
            return START_NOT_STICKY;
        }
        if (tun == null) {
            try {
                Builder b = new Builder()
                        .setSession("Cyber Yousf VPN")
                        .setMtu(8500)
                        .addAddress("198.18.0.1", 32)
                        .addRoute("0.0.0.0", 0)
                        .addAddress("fc00::1", 128)
                        .addRoute("::", 0)
                        .addDnsServer("198.18.0.2")
                        .setBlocking(false);
                try {
                    b.addDisallowedApplication(getPackageName());
                } catch (Exception ignored) { }
                tun = b.establish();
                if (tun == null) {
                    running = false;
                    stopSelf();
                    return START_NOT_STICKY;
                }
                File cfg = writeHevConfig();
                boolean ok = TProxyService.TProxyStartService(
                        cfg.getAbsolutePath(), tun.getFd());
                running = ok;
                if (!ok) {
                    stopVpn();
                    stopSelf();
                    return START_NOT_STICKY;
                }
                startForegroundNotice();
            } catch (Exception e) {
                running = false;
                stopVpn();
                stopSelf();
                return START_NOT_STICKY;
            }
        }
        return START_STICKY;
    }

    private File writeHevConfig() throws Exception {
        File dir = new File(getFilesDir(), "vpn");
        dir.mkdirs();
        File cfg = new File(dir, "hev.yml");
        String yml =
                "tunnel:\n"
                + "  mtu: 8500\n"
                + "  ipv4: 198.18.0.1\n"
                + "  ipv6: 'fc00::1'\n"
                + "  icmp: 'reply'\n"
                + "socks5:\n"
                + "  port: 10808\n"
                + "  address: 127.0.0.1\n"
                + "  udp: 'udp'\n"
                + "mapdns:\n"
                + "  address: 198.18.0.2\n"
                + "  port: 53\n"
                + "  network: 100.64.0.0\n"
                + "  netmask: 255.192.0.0\n"
                + "  cache-size: 10000\n"
                + "misc:\n"
                + "  task-stack-size: 86016\n"
                + "  connect-timeout: 10000\n"
                + "  log-level: warn\n";
        try (FileOutputStream os = new FileOutputStream(cfg)) {
            os.write(yml.getBytes("UTF-8"));
        }
        return cfg;
    }

    private void startForegroundNotice() {
        try {
            String ch = "cyber-vpn";
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationManager nm = (NotificationManager)
                        getSystemService(NOTIFICATION_SERVICE);
                if (nm != null && nm.getNotificationChannel(ch) == null) {
                    nm.createNotificationChannel(new NotificationChannel(
                            ch, "Cyber Yousf VPN",
                            NotificationManager.IMPORTANCE_LOW));
                }
            }
            Notification.Builder nb = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(this, ch)
                    : new Notification.Builder(this);
            Notification n = nb
                    .setContentTitle("Cyber Yousf VPN")
                    .setContentText("VPN داگیرساوە — هەموو ئەپەکان بە VPNدا دەڕۆن")
                    .setSmallIcon(android.R.drawable.stat_sys_warning)
                    .setOngoing(true)
                    .build();
            startForeground(4711, n);
        } catch (Exception ignored) { }
    }

    private void stopVpn() {
        try { TProxyService.TProxyStopService(); } catch (Exception ignored) { }
        try { if (tun != null) tun.close(); } catch (Exception ignored) { }
        tun = null;
        running = false;
        try { stopForeground(true); } catch (Exception ignored) { }
    }

    @Override
    public void onDestroy() {
        stopVpn();
        super.onDestroy();
    }

    @Override
    public void onRevoke() {
        stopVpn();
        stopSelf();
    }
}
