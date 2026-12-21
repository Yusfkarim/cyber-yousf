package com.yusf.opencodelinux;

import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import java.util.ArrayList;
import java.util.List;

/** Optional: user enables in Settings > Notifications > Notification access. */
public class PhoneNotificationListener extends NotificationListenerService {
    public static volatile PhoneNotificationListener instance;
    private static final List<String> RECENT = new ArrayList<>();

    @Override
    public void onListenerConnected() {
        instance = this;
    }

    @Override
    public void onListenerDisconnected() {
        instance = null;
    }

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        synchronized (RECENT) {
            RECENT.add(System.currentTimeMillis() + "\t" + sbn.getPackageName() + "\t"
                    + String.valueOf(sbn.getNotification().extras.getCharSequence("android.title"))
                    + "\t" + String.valueOf(sbn.getNotification().extras.getCharSequence("android.text")));
            while (RECENT.size() > 100) RECENT.remove(0);
        }
    }

    public static String recent() {
        if (instance == null) {
            return "notification listener NOT enabled. Settings > Notifications > "
                    + "Notification access > OpenCode Linux (Access tab button).\n";
        }
        StringBuilder sb = new StringBuilder();
        try {
            StatusBarNotification[] active = instance.getActiveNotifications();
            sb.append("active=").append(active == null ? 0 : active.length).append('\n');
            if (active != null) {
                for (StatusBarNotification sbn : active) {
                    sb.append(sbn.getPackageName()).append('\t')
                            .append(sbn.getNotification().extras.getCharSequence("android.title"))
                            .append('\t')
                            .append(sbn.getNotification().extras.getCharSequence("android.text"))
                            .append('\n');
                }
            }
        } catch (Exception e) {
            sb.append("active error: ").append(e).append('\n');
        }
        synchronized (RECENT) {
            sb.append("recent posted:\n");
            for (String r : RECENT) sb.append(r).append('\n');
        }
        return sb.toString();
    }
}
