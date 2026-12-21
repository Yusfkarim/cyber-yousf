package com.yusf.opencodelinux;

import android.app.admin.DeviceAdminReceiver;
import android.content.Context;
import android.content.Intent;
import android.widget.Toast;

/** Optional device-admin receiver. User enables it manually in Settings.
 *  Gives lock-now / password-policy style powers only; not root, not device owner. */
public class AdminReceiver extends DeviceAdminReceiver {
    @Override
    public void onEnabled(Context context, Intent intent) {
        Toast.makeText(context, "OpenCode Linux device admin enabled", Toast.LENGTH_SHORT).show();
    }

    @Override
    public void onDisabled(Context context, Intent intent) {
        Toast.makeText(context, "OpenCode Linux device admin disabled", Toast.LENGTH_SHORT).show();
    }
}
