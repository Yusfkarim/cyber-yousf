package com.yusf.opencodelinux;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.view.accessibility.AccessibilityWindowInfo;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Optional accessibility service: screen text dump, click-by-text,
 * global actions, and the v3.31/v3.32 fast screen control
 * (Observe-Act-Verify). User must enable it manually in
 * Settings > Accessibility.
 *
 * v3.32: modes apply to every acting verb (enforced in PhoneBridge
 * via FastLogic.modeDecision), observation-envelope fencing for
 * click-by-id, post-click verify with re-sample + circuit breaker,
 * scroll verification, user-touch stop, scope lock, journal/timings,
 * per-app notes in the snapshot header, overlay boxes with honest
 * permission reporting, password masking everywhere.
 */
public class PhoneAccessibilityService extends AccessibilityService {
    public static volatile PhoneAccessibilityService instance;

    // ---- shared fast-control state (synchronised where noted) ----
    public static volatile String mode = "background"; // dry|background|drive|guide
    public static volatile boolean stopped = false;
    public static volatile String pausedReason = "";
    public static volatile String lockPkg = "";
    public static volatile long lastActionMs = 0;
    public static volatile String lastActionDesc = "";
    public static volatile int stepCount = 0;
    public static volatile boolean executing = false;
    // 3.50 Ultron Pilot inside OpenCode + Claude chats
    public static volatile boolean pilotMode = false;
    public static volatile String pilotState = "idle"; // idle|thinking|tool|done
    private android.view.View pilotStopOverlay = null;

    /** Red STOP button on top while Pilot works in other apps
     *  (original OpenUltron behaviour). Needs overlay permission;
     *  silently absent without it, chat stop still works. */
    public void showPilotStop() {
        android.os.Handler h = new android.os.Handler(
                android.os.Looper.getMainLooper());
        h.post(() -> {
            try {
                if (pilotStopOverlay != null) return;
                if (android.os.Build.VERSION.SDK_INT >= 23
                        && !Settings.canDrawOverlays(this)) return;
                android.widget.Button b = new android.widget.Button(this);
                b.setText("STOP \u25a0 Pilot");
                b.setTextColor(0xFFFFFFFF);
                b.setTextSize(13);
                android.graphics.drawable.GradientDrawable bg =
                        new android.graphics.drawable.GradientDrawable();
                bg.setColor(0xFFB23227);
                bg.setCornerRadius(48f);
                b.setBackground(bg);
                b.setOnClickListener(v -> {
                    stopWith("pilot-overlay-stop");
                    pilotState = "idle";
                    hidePilotStop();
                });
                android.view.WindowManager wm = (android.view.WindowManager)
                        getSystemService(WINDOW_SERVICE);
                int type = android.os.Build.VERSION.SDK_INT >= 26
                        ? android.view.WindowManager.LayoutParams
                                .TYPE_APPLICATION_OVERLAY
                        : android.view.WindowManager.LayoutParams.TYPE_PHONE;
                android.view.WindowManager.LayoutParams lp =
                        new android.view.WindowManager.LayoutParams(
                                android.view.WindowManager.LayoutParams
                                        .WRAP_CONTENT,
                                android.view.WindowManager.LayoutParams
                                        .WRAP_CONTENT,
                                type,
                                android.view.WindowManager.LayoutParams
                                        .FLAG_NOT_FOCUSABLE,
                                android.graphics.PixelFormat.TRANSLUCENT);
                lp.gravity = android.view.Gravity.TOP
                        | android.view.Gravity.CENTER_HORIZONTAL;
                lp.y = 90;
                wm.addView(b, lp);
                pilotStopOverlay = b;
            } catch (Exception ignored) { }
        });
    }

    public void hidePilotStop() {
        android.os.Handler h = new android.os.Handler(
                android.os.Looper.getMainLooper());
        h.post(() -> {
            try {
                if (pilotStopOverlay != null) {
                    android.view.WindowManager wm =
                            (android.view.WindowManager)
                                    getSystemService(WINDOW_SERVICE);
                    wm.removeView(pilotStopOverlay);
                }
            } catch (Exception ignored) { }
            pilotStopOverlay = null;
        });
    }
    public static volatile boolean lastScrollDown = true;
    public static volatile long lastScrollMs = 0;
    public static final FastLogic.Journal journal = new FastLogic.Journal();
    public static final FastLogic.Timings timings = new FastLogic.Timings();
    public static final FastLogic.Notes notes = new FastLogic.Notes();
    public static final FastLogic.Breaker breaker = new FastLogic.Breaker();
    public static final FastLogic.FocusNotes focusNotes =
            new FastLogic.FocusNotes();
    public static final FastLogic.Macros macros = new FastLogic.Macros();
    private static final java.util.ArrayDeque<String> stateHashes =
            new java.util.ArrayDeque<>();

    /** Loop breaker: same package+visible-text+action 3x in last 5. */
    public static boolean recordStateHash(String hash) {
        synchronized (stateHashes) {
            boolean loop = FastLogic.loopDetected(
                    new java.util.ArrayList<>(stateHashes), hash);
            stateHashes.addLast(hash);
            while (stateHashes.size() > 20) stateHashes.removeFirst();
            return loop;
        }
    }
    /** Guards snapshot/cache/observation state. */
    public static final Object STATE = new Object();

    public static void markAction(String desc) {
        lastActionMs = System.currentTimeMillis();
        lastActionDesc = desc;
        stepCount++;
    }

    public static void stopWith(String reason) {
        stopped = true;
        pausedReason = reason;
    }

    public static void resume() {
        stopped = false;
        pausedReason = "";
        breaker.reset();
    }

    @Override
    protected void onServiceConnected() {
        instance = this;
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        int t = event.getEventType();
        // Cache invalidation: any content/structure change makes the
        // cached tree unsafe to act on.
        if (t == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                || t == AccessibilityEvent.TYPE_WINDOWS_CHANGED
                || t == AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED
                || t == AccessibilityEvent.TYPE_VIEW_CLICKED
                || t == AccessibilityEvent.TYPE_VIEW_LONG_CLICKED
                || t == AccessibilityEvent.TYPE_VIEW_SCROLLED
                || t == AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED
                || t == AccessibilityEvent.TYPE_VIEW_FOCUSED) {
            invalidate();
        }
        // User-touch stop: a real user tap while the agent is executing
        // (and not within 1.2s of the agent's own last action, whose
        // click event this could be) pauses execution until an
        // explicit session_resume.
        if ((t == AccessibilityEvent.TYPE_VIEW_CLICKED
                || t == AccessibilityEvent.TYPE_TOUCH_INTERACTION_START)
                && executing && !stopped
                && System.currentTimeMillis() - lastActionMs > 1200) {
            stopWith("user-touch");
            journal.add("stop", "user-touch",
                    "PAUSED user touched the screen", false, 0, 0, 0);
        }
    }

    @Override
    public void onInterrupt() { }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        instance = null;
        return super.onUnbind(intent);
    }

    // ---------------- legacy text dump / click / set-text ----------------

    public String dumpText() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return "(no active window)";
        StringBuilder sb = new StringBuilder();
        dump(root, sb, 0);
        return sb.toString();
    }

    private void dump(AccessibilityNodeInfo node, StringBuilder sb, int depth) {
        if (node == null || depth > 25 || sb.length() > 60000) return;
        CharSequence text = node.getText();
        CharSequence desc = node.getContentDescription();
        if (node.isPassword()) text = "(password)"; // never leak passwords
        else if (text != null && FastLogic.isSecretText(text.toString(),
                String.valueOf(node.getViewIdResourceName())))
            text = "(secret)";
        if ((text != null && text.length() > 0)
                || (desc != null && desc.length() > 0)) {
            for (int i = 0; i < depth; i++) sb.append("  ");
            sb.append(node.getClassName());
            if (text != null) sb.append(" text=\"").append(text).append('"');
            if (desc != null) sb.append(" desc=\"").append(desc).append('"');
            if (node.isClickable()) sb.append(" [clickable]");
            sb.append('\n');
        }
        for (int i = 0; i < node.getChildCount(); i++)
            dump(node.getChild(i), sb, depth + 1);
    }

    public boolean clickText(String target) {
        if (target == null || target.trim().isEmpty()) return false;
        return clickTarget(target, false).startsWith("OK");
    }

    public boolean setText(String target, String value) {
        return typeInto(value, -1, target, false).startsWith("OK");
    }

    /** Fast click with one short retry while UI loads (safe: retry only
     *  when performAction reported NOT performed / node not found). */
    public boolean clickTextFast(String target) {
        for (int attempt = 0; attempt < 3; attempt++) {
            if (clickText(target)) return true;
            if (stopped) return false;
            sleep(180);
        }
        return false;
    }

    public boolean hasText(String target) {
        if (target == null || target.trim().isEmpty()) return false;
        for (AccessibilityNodeInfo n : nodesFresh())
            if (FastLogic.score(label(n), rid(n), target) > 0) return true;
        return false;
    }

    /** Poll fast (100ms) until text appears or timeout; stop-aware. */
    public boolean waitText(String target, int seconds) {
        return waitNode(target, seconds);
    }

    public String windowPackage() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        return root == null || root.getPackageName() == null
                ? "" : root.getPackageName().toString();
    }

    public boolean clickXy(int x, int y, boolean longPress) {
        if (android.os.Build.VERSION.SDK_INT < 24) return false;
        markAction("tapxy " + x + "," + y);
        Path path = new Path();
        path.moveTo(x, y);
        GestureDescription gesture = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(
                        path, 0, longPress ? 600 : 60))
                .build();
        return dispatchGesture(gesture, null, null);
    }

    public boolean swipe(int x1, int y1, int x2, int y2, int ms) {
        if (android.os.Build.VERSION.SDK_INT < 24) return false;
        markAction("swipe");
        Path path = new Path();
        path.moveTo(x1, y1);
        path.lineTo(x2, y2);
        GestureDescription gesture = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(
                        path, 0, Math.max(50, Math.min(2000, ms))))
                .build();
        return dispatchGesture(gesture, null, null);
    }

    public boolean global(String action) {
        int code;
        switch (action) {
            case "home": code = GLOBAL_ACTION_HOME; break;
            case "back": code = GLOBAL_ACTION_BACK; break;
            case "recents": code = GLOBAL_ACTION_RECENTS; break;
            case "notifications": code = GLOBAL_ACTION_NOTIFICATIONS; break;
            case "quicksettings": code = GLOBAL_ACTION_QUICK_SETTINGS; break;
            case "power": code = GLOBAL_ACTION_POWER_DIALOG; break;
            case "lock":
                if (android.os.Build.VERSION.SDK_INT >= 28)
                    code = GLOBAL_ACTION_LOCK_SCREEN;
                else return false;
                break;
            default: return false;
        }
        markAction(action);
        return performGlobalAction(code);
    }

    // ---------------- fast screen control (v3.31 + v3.32) ----------------

    private List<AccessibilityNodeInfo> snapNodes = new ArrayList<>();
    private List<String> snapSigs = new ArrayList<>();
    private long obsRev = 0;
    private String obsToken = "";
    private List<AccessibilityNodeInfo> cache = null;
    private long cacheAt = 0;
    private int lastTruncated = 0;
    private static final int MAX_NODES = 200;

    public void invalidate() {
        synchronized (STATE) { cache = null; }
    }

    public long cacheAgeMs() {
        synchronized (STATE) {
            return cache == null ? -1
                    : System.currentTimeMillis() - cacheAt;
        }
    }

    public String obsToken() {
        synchronized (STATE) { return obsToken; }
    }

    private String rawLabel(AccessibilityNodeInfo n) {
        CharSequence t = n.getText(), d = n.getContentDescription();
        String v = t != null && t.length() > 0 ? t.toString()
                : (d != null ? d.toString() : "");
        return v.replace('\n', ' ').trim();
    }

    private String label(AccessibilityNodeInfo n) {
        if (n.isPassword()) return "(password)";
        String v = rawLabel(n);
        // Secret masking: OTP/code-like values in code fields.
        String hint = android.os.Build.VERSION.SDK_INT >= 26
                ? String.valueOf(n.getHintText()) : "";
        if (FastLogic.isSecretText(v, rid(n) + " " + hint))
            return "(secret)";
        // AutoDroid-style merge: a clickable/editable parent with no
        // own label borrows its first descendant text, so it can be
        // found and clicked by that text.
        if (v.isEmpty() && (n.isClickable() || n.isEditable()))
            v = descendantLabel(n, 0);
        return v.length() > 80 ? v.substring(0, 80) + "…" : v;
    }

    private String descendantLabel(AccessibilityNodeInfo n, int depth) {
        if (n == null || depth > 3) return "";
        for (int i = 0; i < n.getChildCount(); i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null) continue;
            if (!c.isPassword()) {
                String v = rawLabel(c);
                if (!v.isEmpty()) return v;
            }
            String deep = descendantLabel(c, depth + 1);
            if (!deep.isEmpty()) return deep;
        }
        return "";
    }

    private String rid(AccessibilityNodeInfo n) {
        String r = n.getViewIdResourceName();
        if (r == null) return "";
        int i = r.lastIndexOf('/');
        return i >= 0 ? r.substring(i + 1) : r;
    }

    private String classShort(AccessibilityNodeInfo n) {
        CharSequence c = n.getClassName();
        if (c == null) return "?";
        String s = c.toString();
        int i = s.lastIndexOf('.');
        return i >= 0 ? s.substring(i + 1) : s;
    }

    private String sig(AccessibilityNodeInfo n) {
        Rect b = new Rect();
        n.getBoundsInScreen(b);
        return label(n) + "|" + rid(n) + "|" + classShort(n) + "|"
                + b.left + "," + b.top + "," + b.right + "," + b.bottom
                + "|" + (n.isChecked() ? "c" : "") + (n.isEnabled() ? "e" : "")
                + (n.isFocused() ? "f" : "") + (n.isSelected() ? "s" : "");
    }

    private void collect(AccessibilityNodeInfo n,
                         List<AccessibilityNodeInfo> out,
                         Set<String> seen, int[] total, int depth) {
        if (n == null || depth > 30) return;
        if (n.isVisibleToUser() && (n.isClickable() || n.isEditable()
                || n.isScrollable() || !label(n).isEmpty())) {
            String key = String.valueOf(n.getPackageName()) + "|" + sig(n);
            if (seen.add(key)) {
                total[0]++;
                if (out.size() < MAX_NODES) out.add(n);
            }
        }
        for (int i = 0; i < n.getChildCount(); i++)
            collect(n.getChild(i), out, seen, total, depth + 1);
    }

    /**
     * Collect from the active window AND other interactive windows
     * (dialogs, popups) via getWindows where available, de-duplicated.
     */
    private volatile boolean keyboardVisible = false;

    public boolean keyboardVisible() { return keyboardVisible; }

    private List<AccessibilityNodeInfo> collectAll() {
        List<AccessibilityNodeInfo> out = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        int[] total = {0};
        boolean anyWindow = false;
        keyboardVisible = false;
        try {
            List<AccessibilityWindowInfo> wins = getWindows();
            if (wins != null) {
                for (AccessibilityWindowInfo w : wins) {
                    if (w.getType()
                            == AccessibilityWindowInfo.TYPE_INPUT_METHOD)
                        keyboardVisible = true;
                    AccessibilityNodeInfo root = w.getRoot();
                    if (root != null) {
                        anyWindow = true;
                        collect(root, out, seen, total, 0);
                    }
                }
            }
        } catch (Exception ignored) { }
        if (!anyWindow) {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root != null) collect(root, out, seen, total, 0);
        }
        out = dedupe(out);
        lastTruncated = Math.max(0, total[0] - out.size());
        return out;
    }

    /**
     * AppAgent/AutoDroid dedupe: same label with centres within 30px,
     * or bounds mostly overlapping (parent merged-label vs child text),
     * keeps one node - preferring clickable/editable.
     */
    private List<AccessibilityNodeInfo> dedupe(
            List<AccessibilityNodeInfo> in) {
        List<AccessibilityNodeInfo> out = new ArrayList<>();
        for (AccessibilityNodeInfo n : in) {
            String ln = FastLogic.norm(label(n));
            Rect bn = new Rect();
            n.getBoundsInScreen(bn);
            int dup = -1;
            if (!ln.isEmpty()) {
                for (int i = 0; i < out.size(); i++) {
                    AccessibilityNodeInfo m = out.get(i);
                    if (!FastLogic.norm(label(m)).equals(ln)) continue;
                    Rect bm = new Rect();
                    m.getBoundsInScreen(bm);
                    double dist = Math.hypot(bn.centerX() - bm.centerX(),
                            bn.centerY() - bm.centerY());
                    Rect inter = new Rect();
                    boolean overlap = inter.setIntersect(bn, bm)
                            && inter.width() * inter.height() * 5
                                    >= Math.min(bn.width() * bn.height(),
                                            bm.width() * bm.height()) * 4;
                    if (dist < 30 || overlap) { dup = i; break; }
                }
            }
            if (dup < 0) {
                out.add(n);
            } else {
                AccessibilityNodeInfo m = out.get(dup);
                boolean nBetter = (n.isClickable() || n.isEditable())
                        && !(m.isClickable() || m.isEditable());
                if (nBetter) out.set(dup, n);
            }
        }
        return out;
    }

    /** Cached nodes (250ms, invalidated by accessibility events). */
    private List<AccessibilityNodeInfo> nodes() {
        synchronized (STATE) {
            long now = System.currentTimeMillis();
            if (cache != null && now - cacheAt < 250) return cache;
            List<AccessibilityNodeInfo> out = collectAll();
            cache = out;
            cacheAt = now;
            return out;
        }
    }

    /** Fresh collect, bypassing (and refreshing) the cache. */
    public List<AccessibilityNodeInfo> nodesFresh() {
        synchronized (STATE) {
            List<AccessibilityNodeInfo> out = collectAll();
            cache = out;
            cacheAt = System.currentTimeMillis();
            return out;
        }
    }

    /**
     * Compact snapshot with observation envelope. Header carries the
     * obs token (revision:hash) that click-by-id is fenced against,
     * truncation count, mode/stop/lock state, and per-app notes when
     * the noted app is foreground. Each line: #id label [rid] Class
     * bounds c=cx,cy flags.
     */
    public String snapshot() {
        return snapshot("concise", false);
    }

    private Set<String> prevSnapSigs = new HashSet<>();

    /**
     * Mobilerun-style filters: concise prunes tiny non-actionable
     * nodes; detailed keeps everything collected. diffOnly returns
     * only elements changed since the previous snapshot.
     */
    public String snapshot(String filter, boolean diffOnly) {
        boolean detailed = "detailed".equals(filter);
        List<AccessibilityNodeInfo> all = new ArrayList<>();
        for (AccessibilityNodeInfo n : nodes()) {
            if (!detailed && !n.isClickable() && !n.isEditable()
                    && !n.isScrollable()) {
                Rect b = new Rect();
                n.getBoundsInScreen(b);
                if (b.width() < 8 || b.height() < 8) continue; // tiny
            }
            all.add(n);
        }
        String pkg = windowPackage();
        StringBuilder sb = new StringBuilder();
        synchronized (STATE) {
            snapNodes = new ArrayList<>(all);
            snapSigs = new ArrayList<>();
            for (AccessibilityNodeInfo n : snapNodes) snapSigs.add(sig(n));
            obsRev++;
            obsToken = obsRev + ":" + FastLogic.obsHash(snapSigs);
            int blockers = 0;
            android.util.DisplayMetrics dm0 =
                    getResources().getDisplayMetrics();
            long screenArea = (long) dm0.widthPixels * dm0.heightPixels;
            for (AccessibilityNodeInfo n : snapNodes) {
                if (n.isClickable() && !n.isScrollable()) {
                    Rect b = new Rect();
                    n.getBoundsInScreen(b);
                    if ((long) b.width() * b.height() > screenArea * 3 / 5)
                        blockers++;
                }
            }
            sb.append("window=").append(pkg)
                    .append(" nodes=").append(snapNodes.size())
                    .append(" truncated=").append(lastTruncated)
                    .append(" obs=").append(obsToken)
                    .append(" mode=").append(mode)
                    .append(" stopped=").append(stopped)
                    .append(" filter=").append(detailed ? "detailed" : "concise")
                    .append(" keyboard=")
                    .append(keyboardVisible ? "visible" : "hidden")
                    .append(" tapBlockers=").append(blockers);
            if (!lockPkg.isEmpty()) sb.append(" locked=").append(lockPkg);
            sb.append('\n');
            java.util.List<String> appNotes = notes.list(pkg);
            if (!appNotes.isEmpty()) {
                for (String note : appNotes)
                    sb.append("note: ").append(note).append('\n');
            } else {
                // Similarity-selected notes (AutoDroid): notes from a
                // similarly-named package when this app has none.
                for (String key : notes.keys()) {
                    if (FastLogic.score(key, "", pkg) >= 60) {
                        for (String note : notes.list(key))
                            sb.append("similar-note[").append(key)
                                    .append("]: ").append(note).append('\n');
                        break;
                    }
                }
            }
            java.util.List<String> focus = focusNotes.list();
            for (int i = Math.max(0, focus.size() - 5);
                    i < focus.size(); i++)
                sb.append("focus: ").append(focus.get(i)).append('\n');
            if (diffOnly) {
                Set<String> now = new HashSet<>(snapSigs);
                int changed = 0;
                for (int i = 0; i < snapNodes.size(); i++) {
                    if (!prevSnapSigs.contains(snapSigs.get(i))) {
                        sb.append('+').append('#').append(i).append(' ')
                                .append(label(snapNodes.get(i))).append('\n');
                        changed++;
                    }
                }
                for (String old : prevSnapSigs)
                    if (!now.contains(old)) {
                        sb.append('-').append(old.split("\\|")[0])
                                .append('\n');
                        changed++;
                    }
                sb.append("changed=").append(changed).append('\n');
                prevSnapSigs = now;
                return sb.toString();
            }
            prevSnapSigs = new HashSet<>(snapSigs);
            for (int i = 0; i < snapNodes.size(); i++) {
                AccessibilityNodeInfo n = snapNodes.get(i);
                Rect b = new Rect();
                n.getBoundsInScreen(b);
                sb.append('#').append(i).append(' ').append(label(n));
                if (!rid(n).isEmpty())
                    sb.append(" [").append(rid(n)).append(']');
                sb.append(' ').append(classShort(n));
                sb.append(' ').append(b.left).append(',').append(b.top)
                        .append('-').append(b.right).append(',').append(b.bottom);
                sb.append(" c=").append(b.centerX()).append(',')
                        .append(b.centerY());
                if (n.isClickable()) sb.append(" click");
                if (n.isEditable()) sb.append(" edit");
                if (n.isScrollable()) sb.append(" scroll");
                if (n.isLongClickable()) sb.append(" long");
                if (n.isChecked()) sb.append(" checked");
                if (n.isFocused()) sb.append(" focused");
                if (n.isSelected()) sb.append(" selected");
                if (!n.isEnabled()) sb.append(" disabled");
                if (n.isPassword()) sb.append(" password");
                if (n.isClickable() && !n.isScrollable()
                        && (long) b.width() * b.height()
                                > screenArea * 3 / 5)
                    sb.append(" blocker");
                sb.append('\n');
            }
        }
        return sb.toString();
    }

    public Set<String> signatures() {
        Set<String> out = new HashSet<>();
        for (AccessibilityNodeInfo n : nodesFresh()) out.add(sig(n));
        return out;
    }

    private String diffText(Set<String> before, Set<String> after) {
        StringBuilder sb = new StringBuilder();
        int shown = 0;
        for (String x : after) if (!before.contains(x) && shown < 15) {
            sb.append("+").append(x.split("\\|")[0]).append(' ');
            shown++;
        }
        for (String x : before) if (!after.contains(x) && shown < 30) {
            sb.append("-").append(x.split("\\|")[0]).append(' ');
            shown++;
        }
        return sb.length() == 0 ? "diff=none"
                : "diff: " + sb.toString().trim();
    }

    /** Verify diff: only added/removed labels since before-set. */
    public String diff(Set<String> before) {
        return diffText(before, signatures());
    }

    private int score(AccessibilityNodeInfo n, String q) {
        return FastLogic.score(label(n), rid(n), q);
    }

    /** Best-score hits (indices into all) for a target, or empty. */
    private List<Integer> bestHits(List<AccessibilityNodeInfo> all,
                                   String target) {
        int best = 0;
        List<Integer> hits = new ArrayList<>();
        for (int i = 0; i < all.size(); i++) {
            int sc = score(all.get(i), target);
            if (sc > best) { best = sc; hits.clear(); hits.add(i); }
            else if (sc == best && sc > 0) hits.add(i);
        }
        return hits;
    }

    private String ambiguousText(List<AccessibilityNodeInfo> all,
                                 List<Integer> hits, String what) {
        StringBuilder sb = new StringBuilder("AMBIGUOUS ")
                .append(hits.size()).append(' ').append(what).append(':');
        for (int idx : hits) {
            AccessibilityNodeInfo n = all.get(idx);
            Rect b = new Rect();
            n.getBoundsInScreen(b);
            sb.append('\n').append(FastLogic.ambiguousLine(idx, label(n),
                    rid(n), b.left, b.top, b.right, b.bottom));
        }
        sb.append("\n(snapshot, then click id:N)");
        return sb.toString();
    }

    private boolean clickNode(AccessibilityNodeInfo n, boolean allowGesture) {
        markAction("click " + label(n));
        AccessibilityNodeInfo cur = n;
        while (cur != null) {
            if (cur.isClickable()
                    && cur.performAction(AccessibilityNodeInfo.ACTION_CLICK))
                return true;
            cur = cur.getParent();
        }
        if (!allowGesture) return false; // background: node actions only
        Rect b = new Rect();
        n.getBoundsInScreen(b);
        return clickXy(b.centerX(), b.centerY(), false);
    }

    /**
     * Post-click verification: settle 220ms, diff; if nothing changed
     * re-sample once more before declaring soft-unchanged. Feeds the
     * circuit breaker; three unchanged clicks on the same target pause
     * execution with a clear message.
     */
    private String verifyClick(Set<String> before, String targetSig,
                               String okText) {
        long v0 = System.currentTimeMillis();
        sleepInterruptible(220);
        Set<String> after = signatures();
        String d = diffText(before, after);
        boolean changed = !d.equals("diff=none");
        if (!changed && !stopped) {
            sleepInterruptible(220); // re-sample once (slow UI)
            after = signatures();
            d = diffText(before, after);
            changed = !d.equals("diff=none");
        }
        long verifyMs = System.currentTimeMillis() - v0;
        String verdict = changed ? "verified " + d
                : "soft-unchanged " + d + " (rechecked)";
        boolean pause = breaker.record(targetSig, changed);
        String r = okText + " " + verdict + " outcome="
                + (changed ? "A" : "C") + " verifyMs=" + verifyMs;
        if (pause) {
            stopWith("unchanged-clicks");
            r += " PAUSED unchanged-clicks x" + FastLogic.Breaker.LIMIT
                    + " on same target (session_resume to continue)";
        }
        return r;
    }

    public String clickTarget(String target) {
        return clickTarget(target, FastLogic.gesturesAllowed(mode));
    }

    /**
     * Fuzzy click by text/desc/resource-id; ambiguity list with #id and
     * bounds; retry once only when the click was NOT performed.
     */
    public String clickTarget(String target, boolean allowGesture) {
        if (target == null || target.trim().isEmpty())
            return "FAIL empty-target";
        for (int attempt = 0; attempt < 2; attempt++) {
            if (stopped) return "STOPPED " + pausedReason;
            List<AccessibilityNodeInfo> all = nodesFresh();
            List<Integer> hits = bestHits(all, target.trim());
            if (hits.isEmpty()) {
                if (attempt == 0) { sleepInterruptible(250); continue; }
                return "FAIL not-found: " + target;
            }
            if (hits.size() > 1)
                return ambiguousText(all, hits, "matches for " + target);
            AccessibilityNodeInfo n = all.get(hits.get(0));
            Set<String> before = new HashSet<>();
            for (AccessibilityNodeInfo x : all) before.add(sig(x));
            String targetSig = sig(n);
            if (clickNode(n, allowGesture))
                return verifyClick(before, targetSig,
                        "OK clicked " + label(n));
            if (attempt == 0) sleepInterruptible(250);
        }
        return "FAIL click-not-performed: " + target
                + (allowGesture ? "" : " (background: node action only,"
                + " try drive mode for coordinate tap)");
    }

    public String clickId(int id) {
        return clickId(id, "", FastLogic.gesturesAllowed(mode));
    }

    /**
     * Click by snapshot #id with envelope fencing: the node now at
     * that id must still have the snapshot signature (and the obs
     * token, when supplied, must match), otherwise the id is stale
     * and refused with a re-observe message. Never clicks a moved node.
     */
    public String clickId(int id, String givenObs, boolean allowGesture) {
        String want;
        String currentObs;
        synchronized (STATE) {
            if (id < 0 || id >= snapNodes.size())
                return "FAIL bad-id " + id + " (snapshot first)";
            want = snapSigs.get(id);
            currentObs = obsToken;
        }
        if (givenObs != null && !givenObs.isEmpty()
                && !givenObs.equals(currentObs))
            return "FAIL stale-observation obs=" + givenObs
                    + " current=" + currentObs + " (re-observe: snapshot)";
        List<AccessibilityNodeInfo> all = nodesFresh();
        if (id >= all.size()
                || !FastLogic.envelopeOk(want, sig(all.get(id)),
                        givenObs, currentObs))
            return "FAIL stale-id #" + id
                    + " (screen changed since snapshot; re-observe: snapshot)";
        AccessibilityNodeInfo n = all.get(id);
        Set<String> before = new HashSet<>();
        for (AccessibilityNodeInfo x : all) before.add(sig(x));
        if (clickNode(n, allowGesture))
            return verifyClick(before, want, "OK clicked #" + id
                    + " " + label(n));
        return "FAIL click-not-performed: #" + id
                + (allowGesture ? "" : " (background: node action only)");
    }

    public String typeFocused(String value) {
        return typeInto(value, -1, "", false);
    }

    /**
     * Type into a chosen field: by snapshot #id, by label, else the
     * focused editable, else the only editable. Multiple editable
     * fields with none focused is AMBIGUOUS (never silently the
     * first). Password fields pause. Append mode supported. The text
     * is read back and verified (non-password only).
     */
    public String typeInto(String value, int selId, String selLabel,
                           boolean append) {
        if (value == null || value.isEmpty()) return "FAIL empty-text";
        List<AccessibilityNodeInfo> all = nodesFresh();
        AccessibilityNodeInfo field = null;
        if (selId >= 0) {
            String want;
            synchronized (STATE) {
                if (selId >= snapSigs.size())
                    return "FAIL bad-id " + selId + " (snapshot first)";
                want = snapSigs.get(selId);
            }
            if (selId >= all.size() || !sig(all.get(selId)).equals(want))
                return "FAIL stale-id #" + selId
                        + " (re-observe: snapshot)";
            field = all.get(selId);
            if (!field.isEditable())
                return "FAIL not-editable #" + selId + " " + label(field);
        } else if (selLabel != null && !selLabel.trim().isEmpty()) {
            List<Integer> hits = new ArrayList<>();
            int best = 0;
            for (int i = 0; i < all.size(); i++) {
                if (!all.get(i).isEditable()) continue;
                int sc = score(all.get(i), selLabel.trim());
                if (sc > best) { best = sc; hits.clear(); hits.add(i); }
                else if (sc == best && sc > 0) hits.add(i);
            }
            if (hits.isEmpty())
                return "FAIL no-editable-field matching: " + selLabel;
            if (hits.size() > 1)
                return ambiguousText(all, hits, "fields for " + selLabel);
            field = all.get(hits.get(0));
        } else {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            AccessibilityNodeInfo focus = root == null ? null
                    : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (focus != null && focus.isEditable()) {
                field = focus;
            } else {
                List<Integer> editables = new ArrayList<>();
                for (int i = 0; i < all.size(); i++)
                    if (all.get(i).isEditable()) editables.add(i);
                if (editables.isEmpty()) return "FAIL no-editable-field";
                if (editables.size() > 1)
                    return ambiguousText(all, editables,
                            "fields (none focused; pick type:#id:text)");
                field = all.get(editables.get(0));
            }
        }
        if (field.isPassword())
            return "PAUSED password-field (user types it)";
        String existing = "";
        if (append) {
            CharSequence cur = field.getText();
            boolean hint = android.os.Build.VERSION.SDK_INT >= 26
                    && field.isShowingHintText();
            if (cur != null && !hint) existing = cur.toString();
        }
        String expected = existing + value;
        markAction("type " + value.length() + " chars");
        Bundle a = new Bundle();
        a.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                expected);
        if (!field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, a))
            return "FAIL set-text-rejected";
        // Verify the text actually landed (read back, non-password).
        sleepInterruptible(80);
        String readback = null;
        try {
            if (field.refresh()) {
                CharSequence t = field.getText();
                readback = t == null ? "" : t.toString();
            }
        } catch (Exception ignored) { }
        if (readback == null) {
            for (AccessibilityNodeInfo n : nodesFresh()) {
                if (n.isEditable() && !n.isPassword()
                        && rid(n).equals(rid(field))) {
                    CharSequence t = n.getText();
                    readback = t == null ? "" : t.toString();
                    break;
                }
            }
        }
        if (readback != null && readback.contains(value))
            return "OK typed " + value.length() + " chars verified"
                    + (append ? " (append)" : "");
        return "FAIL type-not-verified readback=\""
                + (readback == null ? "?" : readback.length() > 40
                        ? readback.substring(0, 40) + "…" : readback)
                + "\"";
    }

    public String scrollDir(boolean down) {
        return scrollDir(down, FastLogic.gesturesAllowed(mode));
    }

    /**
     * Scroll with verification: tree signatures before/after a 120ms
     * settle give verified / no-shift / inconclusive. Background mode
     * uses the node scroll action only (no swipe gesture).
     */
    public String scrollDir(boolean down, boolean allowGesture) {
        List<AccessibilityNodeInfo> all = nodesFresh();
        Set<String> before = new HashSet<>();
        for (AccessibilityNodeInfo x : all) before.add(sig(x));
        String how = null;
        for (AccessibilityNodeInfo n : all) {
            if (n.isScrollable()) {
                int act = down ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                        : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
                markAction("scroll " + (down ? "down" : "up"));
                if (n.performAction(act)) { how = "node"; break; }
            }
        }
        if (how == null) {
            if (!allowGesture)
                return "FAIL no-scrollable-node (background: node action"
                        + " only, try drive mode for swipe)";
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root == null) return "FAIL no-window";
            Rect b = new Rect();
            root.getBoundsInScreen(b);
            int cx = b.centerX();
            int y1 = down ? b.bottom * 3 / 4 : b.bottom / 4;
            int y2 = down ? b.bottom / 4 : b.bottom * 3 / 4;
            if (!swipe(cx, y1, cx, y2, 250)) return "FAIL scroll";
            how = "swipe";
        }
        lastScrollDown = down;
        lastScrollMs = System.currentTimeMillis();
        sleepInterruptible(120);
        Set<String> after = signatures();
        String verdict = before.isEmpty() || after.isEmpty()
                ? "inconclusive"
                : (before.equals(after) ? "no-shift" : "verified");
        return "OK scroll " + (down ? "down" : "up") + " via " + how
                + " " + verdict + " outcome="
                + (verdict.equals("verified") ? "A" : "C")
                + " " + diffText(before, after);
    }

    /** Interruptible wait-for-node; stop breaks it immediately. */
    public boolean waitNode(String target, int seconds) {
        if (target == null || target.trim().isEmpty()) return false;
        int secs = FastLogic.clampWait(seconds);
        long end = System.currentTimeMillis() + secs * 1000L;
        while (System.currentTimeMillis() < end) {
            if (stopped) return false;
            for (AccessibilityNodeInfo n : nodesFresh())
                if (score(n, target.trim()) > 0) return true;
            sleep(60);
        }
        if (stopped) return false;
        for (AccessibilityNodeInfo n : nodesFresh())
            if (score(n, target.trim()) > 0) return true;
        return false;
    }

    private void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }

    /** Sleep in small slices so a stop lands immediately. */
    public void sleepInterruptible(long ms) {
        long end = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < end) {
            if (stopped) return;
            sleep(Math.min(20, Math.max(1, end - System.currentTimeMillis())));
        }
    }

    /**
     * Screen stabilisation (Mobilerun): sample the tree hash every
     * 150ms until it is unchanged twice in a row or timeout.
     * Returns stable=true/false with elapsed ms. Stop-aware.
     */
    public String waitStable(int seconds) {
        int secs = FastLogic.clampWait(seconds);
        long t0 = System.currentTimeMillis();
        long end = t0 + secs * 1000L;
        String prev = null;
        int same = 0;
        while (System.currentTimeMillis() < end) {
            if (stopped) return "STOPPED " + pausedReason
                    + " during stable-wait";
            String hash = FastLogic.obsHash(
                    new ArrayList<>(signatures()));
            if (hash.equals(prev)) {
                if (++same >= 2)
                    return "OK stable=true ms="
                            + (System.currentTimeMillis() - t0);
            } else {
                same = 0;
                prev = hash;
            }
            sleep(150);
        }
        return "OK stable=false ms=" + (System.currentTimeMillis() - t0)
                + " (screen kept changing)";
    }

    /**
     * Scroll-traversal enumeration (AutoDroid): scroll down collecting
     * unique visible labels until nothing new appears or the cap.
     */
    public String scrollEnumerate(int maxScrolls, boolean allowGesture) {
        int cap = Math.max(1, Math.min(10, maxScrolls));
        java.util.LinkedHashSet<String> labels =
                new java.util.LinkedHashSet<>();
        for (int i = 0; i <= cap; i++) {
            if (stopped) return "STOPPED " + pausedReason;
            int beforeCount = labels.size();
            for (AccessibilityNodeInfo n : nodesFresh()) {
                String l = label(n);
                if (!l.isEmpty() && labels.size() < 300) labels.add(l);
            }
            if (i == cap || (i > 0 && labels.size() == beforeCount))
                break;
            String r = scrollDir(true, allowGesture);
            if (r.startsWith("FAIL")) return r;
            sleepInterruptible(200);
        }
        StringBuilder sb = new StringBuilder("scroll-enumerate labels=")
                .append(labels.size()).append('\n');
        for (String l : labels) sb.append(l).append('\n');
        return sb.toString().trim();
    }

    // ---------------- overlay annotate ----------------

    public String annotate(String target) {
        List<String> one = new ArrayList<>();
        one.add(target);
        return annotateMulti(one);
    }

    /**
     * Annotate one or more targets: best-score match only, ambiguity
     * reported (nothing drawn for that target), overlay permission
     * checked honestly, box outline + label drawn around each node,
     * clipped to the screen.
     */
    public String annotateMulti(List<String> targets) {
        if (targets == null || targets.isEmpty())
            return "FAIL empty-target";
        if (!Settings.canDrawOverlays(this))
            return "FAIL overlay-permission (grant: Settings > Apps >"
                    + " Cyber Yousf > Display over other apps, or POST"
                    + " /phone/settings/open?action=overlay)";
        List<AccessibilityNodeInfo> all = nodesFresh();
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        List<Rect> boxes = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        StringBuilder out = new StringBuilder();
        for (String target : targets) {
            if (target == null || target.trim().isEmpty()) {
                out.append("FAIL empty-target\n");
                continue;
            }
            List<Integer> hits = bestHits(all, target.trim());
            if (hits.isEmpty()) {
                out.append("FAIL not-found: ").append(target).append('\n');
                continue;
            }
            if (hits.size() > 1) {
                out.append(ambiguousText(all, hits,
                        "matches for " + target)).append('\n');
                continue;
            }
            AccessibilityNodeInfo n = all.get(hits.get(0));
            Rect b = new Rect();
            n.getBoundsInScreen(b);
            Rect clipped = new Rect(
                    Math.max(0, b.left), Math.max(0, b.top),
                    Math.min(dm.widthPixels, b.right),
                    Math.min(dm.heightPixels, b.bottom));
            boxes.add(clipped);
            labels.add(label(n));
            out.append("OK annotated #").append(hits.get(0)).append(' ')
                    .append(label(n)).append(" at ")
                    .append(b.centerX()).append(',').append(b.centerY())
                    .append('\n');
        }
        if (!boxes.isEmpty()) showBoxes(boxes, labels);
        return out.toString().trim();
    }

    private View marker = null;

    private static class BoxView extends View {
        final List<Rect> boxes;
        final List<String> labels;
        final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

        BoxView(android.content.Context ctx, List<Rect> boxes,
                List<String> labels) {
            super(ctx);
            this.boxes = boxes;
            this.labels = labels;
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeWidth(5f);
            stroke.setColor(0xFFD97757);
            fill.setStyle(Paint.Style.FILL);
            fill.setColor(0xFFD97757);
            text.setColor(0xFFFFFFFF);
            text.setTextSize(40f);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            for (int i = 0; i < boxes.size(); i++) {
                Rect b = boxes.get(i);
                canvas.drawRect(b, stroke);
                String label = "▼ " + labels.get(i);
                float w = text.measureText(label) + 24f;
                float top = Math.max(0f, b.top - 56f);
                canvas.drawRect(b.left, top, b.left + w, top + 52f, fill);
                canvas.drawText(label, b.left + 12f, top + 40f, text);
            }
        }
    }

    private void showBoxes(final List<Rect> boxes,
                           final List<String> labels) {
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            try {
                android.view.WindowManager wm =
                        (android.view.WindowManager)
                                getSystemService(WINDOW_SERVICE);
                if (marker != null) {
                    try { wm.removeView(marker); } catch (Exception ignored) { }
                    marker = null;
                }
                BoxView view = new BoxView(this, boxes, labels);
                int type = android.os.Build.VERSION.SDK_INT >= 26
                        ? android.view.WindowManager.LayoutParams
                                .TYPE_APPLICATION_OVERLAY
                        : android.view.WindowManager.LayoutParams.TYPE_PHONE;
                android.view.WindowManager.LayoutParams lp =
                        new android.view.WindowManager.LayoutParams(
                                android.view.WindowManager.LayoutParams
                                        .MATCH_PARENT,
                                android.view.WindowManager.LayoutParams
                                        .MATCH_PARENT,
                                type,
                                android.view.WindowManager.LayoutParams
                                        .FLAG_NOT_FOCUSABLE
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_NOT_TOUCHABLE
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_LAYOUT_IN_SCREEN
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_LAYOUT_NO_LIMITS,
                                android.graphics.PixelFormat.TRANSLUCENT);
                lp.gravity = android.view.Gravity.TOP
                        | android.view.Gravity.LEFT;
                lp.x = 0;
                lp.y = 0;
                wm.addView(view, lp);
                marker = view;
                view.postDelayed(() -> {
                    try { wm.removeView(view); } catch (Exception ignored) { }
                    if (marker == view) marker = null;
                }, 4000);
            } catch (Exception ignored) { }
        });
    }

    /** Annotate a snapshot #id (guide mode for id steps). */
    public String annotateId(int id) {
        if (!Settings.canDrawOverlays(this))
            return "FAIL overlay-permission (grant Display over other"
                    + " apps, or POST /phone/settings/open?action=overlay)";
        AccessibilityNodeInfo n;
        synchronized (STATE) {
            if (id < 0 || id >= snapNodes.size())
                return "FAIL bad-id " + id + " (snapshot first)";
            n = snapNodes.get(id);
        }
        Rect b = new Rect();
        n.getBoundsInScreen(b);
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        Rect clipped = new Rect(Math.max(0, b.left), Math.max(0, b.top),
                Math.min(dm.widthPixels, b.right),
                Math.min(dm.heightPixels, b.bottom));
        List<Rect> boxes = new ArrayList<>();
        boxes.add(clipped);
        List<String> labels = new ArrayList<>();
        labels.add(label(n));
        showBoxes(boxes, labels);
        return "OK annotated #" + id + " " + label(n) + " at "
                + b.centerX() + "," + b.centerY();
    }

    public String clearAnnotate() {
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            try {
                if (marker != null) {
                    android.view.WindowManager wm =
                            (android.view.WindowManager)
                                    getSystemService(WINDOW_SERVICE);
                    wm.removeView(marker);
                    marker = null;
                }
            } catch (Exception ignored) { }
        });
        return "OK annotation cleared";
    }

    /** Grid fallback overlay (AppAgent) for unlabelled targets. */
    public String showGrid(int cols, int rows) {
        if (!Settings.canDrawOverlays(this))
            return "FAIL overlay-permission (grant Display over other"
                    + " apps, or POST /phone/settings/open?action=overlay)";
        final int c = Math.max(2, Math.min(8, cols));
        final int r = Math.max(2, Math.min(12, rows));
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            try {
                android.view.WindowManager wm =
                        (android.view.WindowManager)
                                getSystemService(WINDOW_SERVICE);
                if (marker != null) {
                    try { wm.removeView(marker); } catch (Exception ignored) { }
                    marker = null;
                }
                View view = new View(this) {
                    final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
                    final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
                    {
                        line.setColor(0x88D97757);
                        line.setStrokeWidth(3f);
                        text.setColor(0xFFD97757);
                        text.setTextSize(44f);
                    }
                    @Override protected void onDraw(Canvas canvas) {
                        super.onDraw(canvas);
                        int w = getWidth(), h = getHeight();
                        for (int i = 1; i < c; i++)
                            canvas.drawLine(w * i / c, 0, w * i / c, h, line);
                        for (int i = 1; i < r; i++)
                            canvas.drawLine(0, h * i / r, w, h * i / r, line);
                        for (int col = 0; col < c; col++)
                            for (int row = 0; row < r; row++)
                                canvas.drawText(
                                        String.valueOf((char) ('A' + col))
                                                + (row + 1),
                                        w * col / c + 16, h * row / r + 52,
                                        text);
                    }
                };
                int type = android.os.Build.VERSION.SDK_INT >= 26
                        ? android.view.WindowManager.LayoutParams
                                .TYPE_APPLICATION_OVERLAY
                        : android.view.WindowManager.LayoutParams.TYPE_PHONE;
                android.view.WindowManager.LayoutParams lp =
                        new android.view.WindowManager.LayoutParams(
                                android.view.WindowManager.LayoutParams
                                        .MATCH_PARENT,
                                android.view.WindowManager.LayoutParams
                                        .MATCH_PARENT,
                                type,
                                android.view.WindowManager.LayoutParams
                                        .FLAG_NOT_FOCUSABLE
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_NOT_TOUCHABLE
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_LAYOUT_IN_SCREEN
                                | android.view.WindowManager.LayoutParams
                                        .FLAG_LAYOUT_NO_LIMITS,
                                android.graphics.PixelFormat.TRANSLUCENT);
                lp.gravity = android.view.Gravity.TOP
                        | android.view.Gravity.LEFT;
                wm.addView(view, lp);
                marker = view;
                view.postDelayed(() -> {
                    try { wm.removeView(view); } catch (Exception ignored) { }
                    if (marker == view) marker = null;
                }, 6000);
            } catch (Exception ignored) { }
        });
        return "OK grid " + c + "x" + r
                + " (tap a cell: POST /phone/fast/grid/tap?cell=B3)";
    }

    /**
     * Set-of-Marks (AppAgent): box every clickable snapshot node with
     * its #id label, so a screenshot and the snapshot share numbers.
     */
    public String annotateIds() {
        if (!Settings.canDrawOverlays(this))
            return "FAIL overlay-permission (grant Display over other"
                    + " apps, or POST /phone/settings/open?action=overlay)";
        List<Rect> boxes = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        synchronized (STATE) {
            if (snapNodes.isEmpty())
                return "FAIL no-snapshot (GET /phone/fast/snapshot first)";
            for (int i = 0; i < snapNodes.size() && boxes.size() < 40; i++) {
                AccessibilityNodeInfo n = snapNodes.get(i);
                if (!n.isClickable() && !n.isEditable()) continue;
                Rect b = new Rect();
                n.getBoundsInScreen(b);
                boxes.add(b);
                labels.add("#" + i);
            }
        }
        if (boxes.isEmpty()) return "FAIL no-clickable-nodes";
        showBoxes(boxes, labels);
        return "OK som marks=" + boxes.size()
                + " (numbers match snapshot #ids)";
    }
}
