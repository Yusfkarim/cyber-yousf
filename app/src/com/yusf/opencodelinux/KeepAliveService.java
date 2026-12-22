package com.yusf.opencodelinux;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;

/** 3.35: foreground service (specialUse) + wake lock + wifi lock,
 *  renewed forever while work runs. START_STICKY, stopWithTask=false,
 *  re-asserts itself on task removal / destroy via alarm. Honest
 *  limit: force-stop or restricted battery can still kill it. */
public class KeepAliveService extends Service {
    public static final String EXTRA_STATUS = "status";
    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;
    private volatile boolean renewing = false;
    private String statusText =
            "Claude / OpenCode \u0644\u06d5 \u0628\u0627\u06a9\u06af\u0631\u0627\u0648\u0646\u062f\u062f\u0627 \u06a9\u0627\u0631 \u062f\u06d5\u06a9\u06d5\u0646";

    public static void start(Context c, String status) {
        try {
            Intent fg = new Intent(c, KeepAliveService.class);
            if (status != null) fg.putExtra(EXTRA_STATUS, status);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(fg);
            else c.startService(fg);
        } catch (Exception ignored) { }
    }

    private Notification buildNotification() {
        String channelId = "opencode-linux";
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(channelId,
                    "Cyber Yousf", NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            NotificationManager nm =
                    getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP
                | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= 23
                        ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent pi = PendingIntent.getActivity(this, 7, open, flags);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, channelId)
                : new Notification.Builder(this);
        return b.setContentTitle("Cyber Yousf \u2014 Claude")
                .setContentText(statusText)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setOngoing(true)
                .setContentIntent(pi)
                .build();
    }

    private synchronized void assertAlive() {
        try { startForeground(1, buildNotification()); }
        catch (Exception ignored) { }
        try {
            PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
            if (pm != null) {
                if (wakeLock == null) {
                    wakeLock = pm.newWakeLock(
                            PowerManager.PARTIAL_WAKE_LOCK,
                            "opencodelinux:keepalive");
                    wakeLock.setReferenceCounted(false);
                }
                // timed acquire, renewed by the thread below: a
                // forgotten lock can never drain forever, and work
                // never loses the lock while the service lives.
                wakeLock.acquire(6 * 60 * 60 * 1000L);
            }
        } catch (Exception ignored) { }
        try {
            WifiManager wm = (WifiManager) getApplicationContext()
                    .getSystemService(WIFI_SERVICE);
            if (wm != null) {
                if (wifiLock == null) {
                    int mode = Build.VERSION.SDK_INT >= 29
                            ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                            : WifiManager.WIFI_MODE_FULL;
                    wifiLock = wm.createWifiLock(mode,
                            "opencodelinux:wifi");
                    wifiLock.setReferenceCounted(false);
                }
                if (!wifiLock.isHeld()) wifiLock.acquire();
            }
        } catch (Exception ignored) { }
        if (!renewing) {
            renewing = true;
            new Thread(() -> {
                while (renewing) {
                    try { Thread.sleep(30 * 60 * 1000L); }
                    catch (InterruptedException e) { return; }
                    assertAlive();
                }
            }, "keepalive-renew").start();
        }
    }

    private void scheduleRestart(long delayMs) {
        try {
            Intent fg = new Intent(this, KeepAliveService.class);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT
                    | (Build.VERSION.SDK_INT >= 23
                            ? PendingIntent.FLAG_IMMUTABLE : 0);
            PendingIntent pi = PendingIntent.getService(this, 8, fg, flags);
            AlarmManager am = (AlarmManager) getSystemService(ALARM_SERVICE);
            if (am != null) {
                long at = SystemClock.elapsedRealtime() + delayMs;
                if (Build.VERSION.SDK_INT >= 23)
                    am.setAndAllowWhileIdle(
                            AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi);
                else
                    am.set(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi);
            }
        } catch (Exception ignored) { }
    }

    @Override public void onCreate() {
        super.onCreate();
        assertAlive();
    }

    @Override public int onStartCommand(Intent intent, int flags,
                                        int startId) {
        if (intent != null && intent.hasExtra(EXTRA_STATUS)) {
            String s = intent.getStringExtra(EXTRA_STATUS);
            if (s != null && !s.isEmpty()) statusText = s;
        }
        assertAlive();
        return START_STICKY;
    }

    @Override public void onTaskRemoved(Intent rootIntent) {
        // Swiping the app away must not stop Claude's work.
        scheduleRestart(1000);
        assertAlive();
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        renewing = false;
        scheduleRestart(2000);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
