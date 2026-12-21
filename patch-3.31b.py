import pathlib
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path,old,new,cnt=1):
    p=P/path; s=p.read_text(); assert old in s,(path,old[:80])
    p.write_text(s.replace(old,new,cnt))

f='app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java'
# password masking in label()
rep(f,'        String v=t!=null&&t.length()>0?t.toString():(d!=null?d.toString():"");',
      '        if(n.isPassword()) return "(password)";\n        String v=t!=null&&t.length()>0?t.toString():(d!=null?d.toString():"");')
# typeFocused password pause
rep(f,'        if(n==null) return "FAIL no-editable-field";',
      '        if(n==null) return "FAIL no-editable-field";\n        if(n.isPassword()) return "PAUSED password-field (user types it)";')
# modes/stop/cache/overlay additions before final }
p=P/f; s=p.read_text()
addition=r'''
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
'''
s=s.rstrip()[:-1]+addition+'}\n'
# cache in nodes(): 250ms reuse
s=s.replace('''    private List<AccessibilityNodeInfo> nodes(){
        List<AccessibilityNodeInfo> out=new ArrayList<>();
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root!=null) collect(root,out,0);
        return out;
    }''','''    private List<AccessibilityNodeInfo> nodes(){
        long now=System.currentTimeMillis();
        if(cache!=null&&now-cacheAt<250) return cache;
        List<AccessibilityNodeInfo> out=new ArrayList<>();
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root!=null) collect(root,out,0);
        cache=out; cacheAt=now; return out;
    }''')
s=s.replace('public void onAccessibilityEvent(AccessibilityEvent event) { }',
 'public void onAccessibilityEvent(AccessibilityEvent event) { if(event.getEventType()==AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) invalidate(); }')
p.write_text(s)

# Bridge: mode/tool/instant routes + dry/guide/stop in batch & click
f='app/src/com/yusf/opencodelinux/PhoneBridge.java'
routes=r'''
            case "/phone/fast/mode": {
                String m = q.getOrDefault("m", body.trim()).toLowerCase();
                if (!m.equals("dry")&&!m.equals("background")&&!m.equals("drive")&&!m.equals("guide"))
                    return "usage: POST /phone/fast/mode?m=dry|background|drive|guide\n";
                PhoneAccessibilityService.mode = m;
                return "mode=" + m + "\n";
            }
            case "/phone/tool/desktop_observe": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String snap = svc.snapshot();
                return snap + "bytes=" + snap.length() + " ms="
                    + (System.currentTimeMillis()-t0) + " mode="
                    + PhoneAccessibilityService.mode + "\n";
            }
            case "/phone/tool/overlay_annotate": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return svc.annotate(q.getOrDefault("text", body.trim())) + "\n";
            }
            case "/phone/tool/session_status":
                return "mode=" + PhoneAccessibilityService.mode + " stopped="
                    + PhoneAccessibilityService.stopped + " a11y="
                    + (PhoneAccessibilityService.instance!=null) + "\n";
            case "/phone/tool/session_stop":
                PhoneAccessibilityService.stopped = true;
                return "STOPPED (execution halts between steps)\n";
            case "/phone/tool/session_resume":
                PhoneAccessibilityService.stopped = false;
                return "RESUMED mode=" + PhoneAccessibilityService.mode + "\n";
            case "/phone/fast/do": {
                // Instant no-model commands: scroll down/up, back, home,
                // open <pkg>, tap <text>
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String cmd = q.getOrDefault("cmd", body.trim()).trim();
                String low = cmd.toLowerCase(); String r;
                if (low.equals("scroll down")) r = svc.scrollDir(true);
                else if (low.equals("scroll up")) r = svc.scrollDir(false);
                else if (low.equals("back")) r = "back -> " + svc.global("back");
                else if (low.equals("home")) r = "home -> " + svc.global("home");
                else if (low.startsWith("open ")) r = launchApp(cmd.substring(5).trim()).trim();
                else if (low.startsWith("tap ")) r = svc.clickTarget(cmd.substring(4).trim());
                else r = "usage: scroll down|scroll up|back|home|open <pkg>|tap <text>";
                return r + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
'''
rep(f,'            case "/phone/fast/snapshot": {',routes+'            case "/phone/fast/snapshot": {')
# desktop_act = batch alias: add case label
rep(f,'            case "/phone/fast/batch": {',
    '            case "/phone/tool/desktop_act":\n            case "/phone/fast/batch": {')
# dry/guide/stop handling inside batch loop
rep(f,'                    step++;\n                    String r;',
    '                    step++;\n                    if (PhoneAccessibilityService.stopped) { out.append("STOPPED at step ").append(step).append("\\n"); break; }\n                    if (PhoneAccessibilityService.mode.equals("dry")) { out.append(step).append(". PLAN ").append(s2).append("\\n"); continue; }\n                    String r;')
rep(f,'                        if (s2.startsWith("click:")) r = svc.clickTarget(s2.substring(6));',
    '                        if (s2.startsWith("click:")) r = PhoneAccessibilityService.mode.equals("guide") ? svc.annotate(s2.substring(6)) : svc.clickTarget(s2.substring(6));')
# compact shell batch: /phone/fast/shellbatch lines of shell cmds, one call
routes2=r'''
            case "/phone/fast/shellbatch": {
                // Many shell commands, ONE call, compact capped output each.
                long t0 = System.currentTimeMillis();
                StringBuilder out = new StringBuilder(); int i = 0;
                for (String line : body.split("\n")) {
                    String c = line.trim(); if (c.isEmpty()) continue;
                    i++;
                    String r = host.hostShell(c, true);
                    if (r.length() > 600) r = r.substring(0,600) + "...[capped]\n";
                    out.append("== ").append(i).append(": ").append(c).append("\n").append(r);
                }
                return out.toString() + "ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
'''
rep(f,'            case "/phone/fast/snapshot": {',routes2+'            case "/phone/fast/snapshot": {')

# instructions: all work heavy/easy
f='app/src/com/yusf/opencodelinux/MainActivity.java'
p=P/f; s=p.read_text()
s=s.replace('Do not over-plan easy tasks: batch them in one call. ',
 'Do not over-plan easy tasks: batch them in one call. Modes: POST /phone/fast/mode?m=dry|background|drive|guide (default background). Tools: /phone/tool/desktop_observe, desktop_act, overlay_annotate, session_status/resume/stop. Instant: POST /phone/fast/do cmd=scroll down|back|home|open <pkg>|tap <text>. ALL work heavy or easy: shortest path, parallelise independent steps, batch shell via /phone/fast/shellbatch (many commands one call, compact output), batch reads /phone/batch, compact outputs, no repeated checks, verify once at end. ')
p.write_text(s)
p=P/'README.md'; s=p.read_text()
p.write_text(s+"""- Four modes dry/background/drive/guide, MCP-style tools desktop_observe/
  desktop_act/overlay_annotate/session_status/session_resume/session_stop,
  instant /phone/fast/do commands, /phone/fast/shellbatch for all work,
  password fields masked and typing paused, cached tree (250ms).
""")
print("patched2 ok")
