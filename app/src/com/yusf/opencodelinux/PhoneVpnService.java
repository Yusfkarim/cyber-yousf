package com.yusf.opencodelinux;

import android.content.Intent;
import android.net.VpnService;
import android.os.ParcelFileDescriptor;

/** VPN stub: establishes a local TUN with no routes (traffic unchanged).
 *  Real VPN routing/filtering would need a packet engine; this reserves the
 *  permission flow so the user can grant VPN consent from Access tab. */
public class PhoneVpnService extends VpnService {
    private ParcelFileDescriptor tun;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && "stop".equals(intent.getAction())) {
            stopVpn();
            stopSelf();
            return START_NOT_STICKY;
        }
        try {
            if (tun == null) {
                tun = new Builder()
                        .setSession("OpenCode Linux")
                        .addAddress("10.8.0.2", 32)
                        .addDnsServer("1.1.1.1")
                        .setMtu(1500)
                        .establish();
            }
        } catch (Exception ignored) { }
        return START_STICKY;
    }

    private void stopVpn() {
        try { if (tun != null) tun.close(); } catch (Exception ignored) { }
        tun = null;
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
