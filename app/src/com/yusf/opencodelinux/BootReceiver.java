package com.yusf.opencodelinux;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 3.35: re-assert the foreground service after boot / app update,
 *  so Claude/OpenCode background work survives a restart. */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        KeepAliveService.start(context, null);
    }
}
