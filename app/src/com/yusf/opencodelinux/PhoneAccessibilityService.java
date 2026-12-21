package com.yusf.opencodelinux;

import android.accessibilityservice.AccessibilityService;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.List;
import android.graphics.Path;
import android.accessibilityservice.GestureDescription;

/** Optional accessibility service: screen text dump, click-by-text, global actions.
 *  User must enable it manually in Settings > Accessibility. */
public class PhoneAccessibilityService extends AccessibilityService {
    public static volatile PhoneAccessibilityService instance;

    @Override
    protected void onServiceConnected() {
        instance = this;
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) { }

    @Override
    public void onInterrupt() { }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        instance = null;
        return super.onUnbind(intent);
    }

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
        if ((text != null && text.length() > 0) || (desc != null && desc.length() > 0)) {
            for (int i = 0; i < depth; i++) sb.append("  ");
            sb.append(node.getClassName());
            if (text != null) sb.append(" text=\"").append(text).append('"');
            if (desc != null) sb.append(" desc=\"").append(desc).append('"');
            if (node.isClickable()) sb.append(" [clickable]");
            sb.append('\n');
        }
        for (int i = 0; i < node.getChildCount(); i++) dump(node.getChild(i), sb, depth + 1);
    }

    public boolean clickText(String target) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        List<AccessibilityNodeInfo> found = root.findAccessibilityNodeInfosByText(target);
        for (AccessibilityNodeInfo n : found) {
            AccessibilityNodeInfo cur = n;
            while (cur != null) {
                if (cur.isClickable() && cur.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                    return true;
                }
                cur = cur.getParent();
            }
        }
        return false;
    }

    public boolean setText(String target, String value) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        List<AccessibilityNodeInfo> found = root.findAccessibilityNodeInfosByText(target);
        for (AccessibilityNodeInfo n : found) {
            Bundle args = new Bundle();
            args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, value);
            if (n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) return true;
        }
        return false;
    }

    /** Fast click with one short retry while UI loads (safe: retry only
     *  when performAction reported NOT performed / node not found). */
    public boolean clickTextFast(String target) {
        for (int attempt = 0; attempt < 3; attempt++) {
            if (clickText(target)) return true;
            try { Thread.sleep(180); } catch (InterruptedException ignored) { }
        }
        return false;
    }

    public boolean hasText(String target) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        List<AccessibilityNodeInfo> found =
                root.findAccessibilityNodeInfosByText(target);
        return found != null && !found.isEmpty();
    }

    /** Poll fast (100ms) until text appears or timeout; replaces sleeps. */
    public boolean waitText(String target, int seconds) {
        long deadline = System.currentTimeMillis() + seconds * 1000L;
        while (System.currentTimeMillis() < deadline) {
            if (hasText(target)) return true;
            try { Thread.sleep(100); } catch (InterruptedException ignored) { }
        }
        return hasText(target);
    }

    public String windowPackage() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        return root == null || root.getPackageName() == null
                ? "" : root.getPackageName().toString();
    }

    public boolean clickXy(int x, int y, boolean longPress) {
        if (android.os.Build.VERSION.SDK_INT < 24) return false;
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
                if (android.os.Build.VERSION.SDK_INT >= 28) code = GLOBAL_ACTION_LOCK_SCREEN;
                else return false;
                break;
            default: return false;
        }
        return performGlobalAction(code);
    }
}
