package com.yusf.opencodelinux;

import android.content.Context;
import android.os.RemoteException;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Runs inside Shizuku's process (shell uid 2000, or root if Shizuku started via root).
 *  One persistent /system/bin/sh session reused for every command (no
 *  process spawn per command). Marker protocol returns the exact exit
 *  code. If the session dies mid-command the command is NOT blindly
 *  retried (it may have partially run); the session restarts for the
 *  next command and the error is reported honestly.
 *  v3.23: hard 60s timeout - a hung command (logcat without -d, a
 *  command waiting for input) can no longer lock the shell forever;
 *  the session is killed and restarted, partial output is returned
 *  with an explicit timeout note. Output cap lowered to 1MB. */
public class ShizukuShellService extends IShizukuShell.Stub {
    public ShizukuShellService() { }

    public ShizukuShellService(Context context) { }

    private static final int TIMEOUT_SECONDS = 60;
    private static final int OUTPUT_CAP = 1_000_000;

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

    private void killSession() {
        try { if (proc != null) proc.destroy(); } catch (Exception ignored) { }
        proc = null;
        stdin = null;
        stdout = null;
    }

    @Override
    public synchronized String exec(String cmd) throws RemoteException {
        final StringBuilder out = new StringBuilder();
        try {
            ensureSession();
            final String marker = "__CYBER_DONE_" + (++seq) + "__";
            stdin.write(cmd);
            stdin.write("\necho " + marker + ":$?\n");
            stdin.flush();
            final BufferedReader reader = stdout;
            final CountDownLatch done = new CountDownLatch(1);
            final boolean[] eof = {false};
            Thread worker = new Thread(() -> {
                try {
                    String line;
                    boolean capped = false;
                    while ((line = reader.readLine()) != null) {
                        if (line.startsWith(marker + ":")) {
                            synchronized (out) {
                                if (capped) out.append("[output truncated]\n");
                                out.append("[exit ")
                                        .append(line.substring(marker.length() + 1).trim())
                                        .append("]\n");
                            }
                            done.countDown();
                            return;
                        }
                        if (!capped) {
                            synchronized (out) {
                                out.append(line).append('\n');
                                if (out.length() > OUTPUT_CAP) capped = true;
                            }
                        }
                        // when capped, keep draining to the marker so
                        // the session stays in sync
                    }
                    eof[0] = true;
                } catch (Exception ignored) {
                    eof[0] = true;
                }
                done.countDown();
            }, "shizuku-shell-reader");
            worker.setDaemon(true);
            worker.start();
            if (!done.await(TIMEOUT_SECONDS, TimeUnit.SECONDS)) {
                killSession();
                synchronized (out) {
                    out.append("[timeout ").append(TIMEOUT_SECONDS)
                            .append("s - command killed, shell session restarted; ")
                            .append("it may have partially run, verify state before retry]\n");
                    return out.toString();
                }
            }
            if (eof[0]) {
                // EOF: session died during the command. Do NOT retry blindly.
                killSession();
                synchronized (out) {
                    out.append("ERROR: shell session ended during command; "
                            + "not retried (may have partially run). "
                            + "Verify state, then re-run if safe.\n");
                    return out.toString();
                }
            }
            synchronized (out) {
                return out.toString();
            }
        } catch (Exception e) {
            killSession();
            synchronized (out) {
                out.append("ERROR: ").append(e).append('\n');
                return out.toString();
            }
        }
    }

    @Override
    public void destroy() {
        System.exit(0);
    }
}
