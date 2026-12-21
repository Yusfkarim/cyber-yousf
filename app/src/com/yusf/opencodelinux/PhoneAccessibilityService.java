package com.yusf.opencodelinux;

import android.accessibilityservice.AccessibilityService;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.List;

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
