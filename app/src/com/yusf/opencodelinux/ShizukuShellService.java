package com.yusf.opencodelinux;

import android.content.Context;
import android.os.RemoteException;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;

/** Runs inside Shizuku's process (shell uid 2000, or root if Shizuku started via root).
 *  v3.22 SPEED: one persistent /system/bin/sh session reused for every
 *  command (no process spawn per command). Marker protocol returns the
 *  exact exit code. If the session dies mid-command the command is NOT
 *  blindly retried (it may have partially run); the session restarts
 *  for the next command and the error is reported honestly. */
public class ShizukuShellService extends IShizukuShell.Stub {
    public ShizukuShellService() { }

    public ShizukuShellService(Context context) { }

    private Process proc;
    private BufferedWriter stdin;
    private BufferedReader stdout;
    private long seq = 0;

    private void ensureSession() throws Exception {
        if (proc != null) {
            try {
                proc.exitValue();
                proc = null; // died; restart below
            } catch (IllegalThreadStateException alive) {
                return;
            }
        }
        proc = new ProcessBuilder("/system/bin/sh")
                .redirectErrorStream(true).start();
        stdin = new BufferedWriter(new OutputStreamWriter(
                proc.getOutputStream(), StandardCharsets.UTF_8));
        stdout = new BufferedReader(new InputStreamReader(
                proc.getInputStream(), StandardCharsets.UTF_8));
    }

    @Override
    public synchronized String exec(String cmd) throws RemoteException {
        StringBuilder out = new StringBuilder();
        try {
            ensureSession();
            String marker = "__CYBER_DONE_" + (++seq) + "__";
            stdin.write(cmd);
            stdin.write("\necho " + marker + ":$?\n");
            stdin.flush();
            String line;
            while ((line = stdout.readLine()) != null) {
                if (line.startsWith(marker + ":")) {
                    out.append("[exit ")
                            .append(line.substring(marker.length() + 1).trim())
                            .append("]\n");
                    return out.toString();
                }
                out.append(line).append('\n');
                if (out.length() > 2_000_000) {
                    out.append("[output truncated]\n");
                    // drain to marker to keep the session in sync
                    while ((line = stdout.readLine()) != null
                            && !line.startsWith(marker + ":")) { }
                    out.append("[exit ?]\n");
                    return out.toString();
                }
            }
            // EOF: session died during the command. Do NOT retry blindly.
            proc = null;
            out.append("ERROR: shell session ended during command; "
                    + "not retried (may have partially run). "
                    + "Verify state, then re-run if safe.\n");
            return out.toString();
        } catch (Exception e) {
            proc = null;
            out.append("ERROR: ").append(e).append('\n');
            return out.toString();
        }
    }

    @Override
    public void destroy() {
        System.exit(0);
    }
}
