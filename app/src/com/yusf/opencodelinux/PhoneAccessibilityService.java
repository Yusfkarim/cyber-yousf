package com.yusf.opencodelinux;

import android.accessibilityservice.AccessibilityService;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.*;
import android.graphics.Rect;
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
    public void onAccessibilityEvent(AccessibilityEvent event) { if(event.getEventType()==AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) invalidate(); }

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

    // ---- v3.31 fast screen control (Observe-Act-Verify) ----
    private List<AccessibilityNodeInfo> snapNodes=new ArrayList<>();
    private List<String> snapSigs=new ArrayList<>();
    private String label(AccessibilityNodeInfo n){
        CharSequence t=n.getText(), d=n.getContentDescription();
        if(n.isPassword()) return "(password)";
        String v=t!=null&&t.length()>0?t.toString():(d!=null?d.toString():"");
        return v.replace('\n',' ').trim();
    }
    private String rid(AccessibilityNodeInfo n){
        String r=n.getViewIdResourceName(); if(r==null) return "";
        int i=r.lastIndexOf('/'); return i>=0?r.substring(i+1):r;
    }
    private String sig(AccessibilityNodeInfo n){
        Rect b=new Rect(); n.getBoundsInScreen(b);
        return label(n)+"|"+rid(n)+"|"+b.left+","+b.top+","+b.right+","+b.bottom;
    }
    private void collect(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> out,int depth){
        if(n==null||depth>30||out.size()>=140) return;
        if(n.isVisibleToUser()&&(n.isClickable()||n.isEditable()||n.isScrollable()
                ||!label(n).isEmpty())) out.add(n);
        for(int i=0;i<n.getChildCount();i++) collect(n.getChild(i),out,depth+1);
    }
    private List<AccessibilityNodeInfo> nodes(){
        long now=System.currentTimeMillis();
        if(cache!=null&&now-cacheAt<250) return cache;
        List<AccessibilityNodeInfo> out=new ArrayList<>();
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root!=null) collect(root,out,0);
        cache=out; cacheAt=now; return out;
    }
    /** Compact snapshot: #id label rid bounds flags, clickable/text only. */
    public String snapshot(){
        snapNodes=nodes(); snapSigs=new ArrayList<>();
        StringBuilder sb=new StringBuilder();
        sb.append("window=").append(windowPackage()).append(" nodes=")
          .append(snapNodes.size()).append('\n');
        for(int i=0;i<snapNodes.size();i++){
            AccessibilityNodeInfo n=snapNodes.get(i); snapSigs.add(sig(n));
            Rect b=new Rect(); n.getBoundsInScreen(b);
            sb.append('#').append(i).append(' ').append(label(n));
            if(!rid(n).isEmpty()) sb.append(" [").append(rid(n)).append(']');
            sb.append(' ').append(b.left).append(',').append(b.top)
              .append('-').append(b.right).append(',').append(b.bottom);
            if(n.isClickable()) sb.append(" click");
            if(n.isEditable()) sb.append(" edit");
            if(n.isScrollable()) sb.append(" scroll");
            sb.append('\n');
        }
        return sb.toString();
    }
    public Set<String> signatures(){
        Set<String> out=new HashSet<>();
        for(AccessibilityNodeInfo n:nodes()) out.add(sig(n));
        return out;
    }
    /** Verify diff: only added/removed labels since before-set. */
    public String diff(Set<String> before){
        Set<String> after=signatures();
        StringBuilder sb=new StringBuilder();
        int shown=0;
        for(String x:after) if(!before.contains(x)&&shown<15){
            sb.append("+").append(x.split("\\|")[0]).append(' '); shown++; }
        for(String x:before) if(!after.contains(x)&&shown<30){
            sb.append("-").append(x.split("\\|")[0]).append(' '); shown++; }
        return sb.length()==0?"diff=none":"diff: "+sb.toString().trim();
    }
    private int score(AccessibilityNodeInfo n,String q){
        String l=label(n).toLowerCase(), r=rid(n).toLowerCase(), t=q.toLowerCase();
        if(l.equals(t)||r.equals(t)) return 100;
        if(l.startsWith(t)) return 80;
        if(l.contains(t)||r.contains(t)) return 60;
        return 0;
    }
    private boolean clickNode(AccessibilityNodeInfo n){
        AccessibilityNodeInfo cur=n;
        while(cur!=null){
            if(cur.isClickable()&&cur.performAction(AccessibilityNodeInfo.ACTION_CLICK))
                return true;
            cur=cur.getParent();
        }
        Rect b=new Rect(); n.getBoundsInScreen(b);
        return clickXy(b.centerX(),b.centerY(),false);
    }
    /** Fuzzy click by text/desc/resource-id; ambiguity list; retry once. */
    public String clickTarget(String target){
        for(int attempt=0;attempt<2;attempt++){
            List<AccessibilityNodeInfo> all=nodes();
            int best=0; List<AccessibilityNodeInfo> hits=new ArrayList<>();
            for(AccessibilityNodeInfo n:all){
                int sc=score(n,target);
                if(sc>best){best=sc;hits.clear();hits.add(n);}
                else if(sc==best&&sc>0) hits.add(n);
            }
            if(best==0){
                if(attempt==0){ sleep(250); continue; }
                return "FAIL not-found: "+target;
            }
            if(hits.size()>1){
                StringBuilder sb=new StringBuilder("AMBIGUOUS "+hits.size()+":");
                for(AccessibilityNodeInfo n:hits)
                    sb.append(" [").append(label(n)).append('|').append(rid(n)).append(']');
                return sb.toString();
            }
            if(clickNode(hits.get(0))) return "OK clicked "+label(hits.get(0));
            if(attempt==0) sleep(250);
        }
        return "FAIL click-not-performed: "+target;
    }
    public String clickId(int id){
        if(id<0||id>=snapNodes.size()) return "FAIL bad-id "+id+" (snapshot first)";
        String want=snapSigs.get(id);
        if(clickNode(snapNodes.get(id))) return "OK clicked #"+id;
        sleep(250); // node may be stale: re-observe, match signature, retry once
        for(AccessibilityNodeInfo n:nodes())
            if(sig(n).equals(want)&&clickNode(n)) return "OK clicked #"+id+" (retry)";
        return "FAIL stale-node #"+id;
    }
    public String typeFocused(String value){
        AccessibilityNodeInfo root=getRootInActiveWindow();
        AccessibilityNodeInfo n=root==null?null:root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(n==null) for(AccessibilityNodeInfo x:nodes()) if(x.isEditable()){n=x;break;}
        if(n==null) return "FAIL no-editable-field";
        if(n.isPassword()) return "PAUSED password-field (user types it)";
        Bundle a=new Bundle();
        a.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value);
        return n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,a)
            ?"OK typed "+value.length()+" chars":"FAIL set-text-rejected";
    }
    public String scrollDir(boolean down){
        for(AccessibilityNodeInfo n:nodes()) if(n.isScrollable()){
            int act=down?AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                        :AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD;
            if(n.performAction(act)) return "OK scroll "+(down?"down":"up");
        }
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null) return "FAIL no-window";
        Rect b=new Rect(); root.getBoundsInScreen(b);
        int cx=b.centerX(), y1=down?b.bottom*3/4:b.bottom/4, y2=down?b.bottom/4:b.bottom*3/4;
        return swipe(cx,y1,cx,y2,250)?"OK swipe "+(down?"down":"up"):"FAIL scroll";
    }
    public boolean waitNode(String target,int seconds){
        long end=System.currentTimeMillis()+seconds*1000L;
        while(System.currentTimeMillis()<end){
            for(AccessibilityNodeInfo n:nodes()) if(score(n,target)>0) return true;
            sleep(60);
        }
        return false;
    }
    private void sleep(long ms){ try{Thread.sleep(ms);}catch(InterruptedException ignored){} }

    // ---- v3.31 modes + stop + overlay (Freefall/DeskDive architecture) ----
    public static volatile String mode="background"; // dry|background|drive|guide
    public static volatile boolean stopped=false;
    public static volatile long lastActionMs=0;
    private List<AccessibilityNodeInfo> cache=null; private long cacheAt=0;
    public void invalidate(){ cache=null; }
    public String annotate(String target){
        for(AccessibilityNodeInfo n:nodes()) if(score(n,target)>0){
            Rect b=new Rect(); n.getBoundsInScreen(b);
            showMarker(b,label(n)); return "OK annotated "+label(n)+" at "+b.centerX()+","+b.centerY();
        }
        return "FAIL not-found: "+target;
    }
    private android.view.View marker=null;
    private void showMarker(final Rect b,final String text){
        new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
            try{
                android.view.WindowManager wm=(android.view.WindowManager)
                    getSystemService(WINDOW_SERVICE);
                if(marker!=null){ wm.removeView(marker); marker=null; }
                android.widget.TextView tv=new android.widget.TextView(this);
                tv.setText("▼ "+text); tv.setTextColor(0xFFFFFFFF);
                tv.setBackgroundColor(0xFFD97757); tv.setPadding(16,8,16,8);
                int type=android.os.Build.VERSION.SDK_INT>=26
                    ?android.view.WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                    :android.view.WindowManager.LayoutParams.TYPE_PHONE;
                android.view.WindowManager.LayoutParams lp=
                    new android.view.WindowManager.LayoutParams(
                        android.view.WindowManager.LayoutParams.WRAP_CONTENT,
                        android.view.WindowManager.LayoutParams.WRAP_CONTENT,
                        type,
                        android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        |android.view.WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                        android.graphics.PixelFormat.TRANSLUCENT);
                lp.gravity=android.view.Gravity.TOP|android.view.Gravity.LEFT;
                lp.x=Math.max(0,b.left); lp.y=Math.max(0,b.top-90);
                wm.addView(tv,lp); marker=tv;
                tv.postDelayed(()->{ try{wm.removeView(tv);}catch(Exception ignored){}
                    if(marker==tv) marker=null; },3000);
            }catch(Exception ignored){}
        });
    }
}
