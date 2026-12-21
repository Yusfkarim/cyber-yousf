package com.yusf.opencodelinux;

import android.content.Context;
import android.os.RemoteException;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

/** Runs inside Shizuku's process (shell uid 2000, or root if Shizuku started via root). */
public class ShizukuShellService extends IShizukuShell.Stub {
    public ShizukuShellService() { }

    public ShizukuShellService(Context context) { }

    @Override
    public String exec(String cmd) throws RemoteException {
        StringBuilder out = new StringBuilder();
        try {
            Process p = new ProcessBuilder("/system/bin/sh", "-c", cmd)
                    .redirectErrorStream(true).start();
            try (BufferedReader r = new BufferedReader(
                    new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) out.append(line).append('\n');
            }
            out.append("[exit ").append(p.waitFor()).append("]\n");
        } catch (Exception e) {
            out.append("ERROR: ").append(e).append('\n');
        }
        return out.toString();
    }

    @Override
    public void destroy() {
        System.exit(0);
    }
}
