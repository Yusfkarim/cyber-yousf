import pathlib
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path,old,new,cnt=1):
    p=P/path; s=p.read_text(); assert old in s,(path,old[:80])
    p.write_text(s.replace(old,new,cnt))

rep('app/AndroidManifest.xml','android:versionCode="51"','android:versionCode="52"')
rep('app/AndroidManifest.xml','android:versionName="3.30"','android:versionName="3.31"')
rep('build.sh','cyber-yousf-3.30.apk','cyber-yousf-3.31.apk',2)

# ---- PhoneAccessibilityService: compact snapshot / fuzzy click / diff ----
f='app/src/com/yusf/opencodelinux/PhoneAccessibilityService.java'
p=P/f; s=p.read_text()
s=s.replace('import java.util.List;','import java.util.*;\nimport android.graphics.Rect;')
addition=r'''
    // ---- v3.31 fast screen control (Observe-Act-Verify) ----
    private List<AccessibilityNodeInfo> snapNodes=new ArrayList<>();
    private List<String> snapSigs=new ArrayList<>();
    private String label(AccessibilityNodeInfo n){
        CharSequence t=n.getText(), d=n.getContentDescription();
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
        List<AccessibilityNodeInfo> out=new ArrayList<>();
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root!=null) collect(root,out,0);
        return out;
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
'''
assert s.rstrip().endswith('}')
s=s.rstrip()[:-1]+addition+'}\n'
p.write_text(s)

# ---- PhoneBridge: /phone/fast/* routes + batch ----
f='app/src/com/yusf/opencodelinux/PhoneBridge.java'
routes=r'''
            case "/phone/fast/snapshot": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                String snap = svc.snapshot();
                return snap + "ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/fast/click": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                java.util.Set<String> before = svc.signatures();
                String r = q.containsKey("id")
                    ? svc.clickId(clampInt(q.get("id"),0,1000,-1))
                    : svc.clickTarget(q.getOrDefault("text", body.trim()));
                sleepMs(200);
                return r + " window=" + svc.windowPackage() + " " + svc.diff(before)
                    + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
            case "/phone/fast/type": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                return svc.typeFocused(body) + "\n";
            }
            case "/phone/fast/back":
            case "/phone/fast/home": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String a = path.endsWith("back") ? "back" : "home";
                java.util.Set<String> before = svc.signatures();
                boolean ok = svc.global(a); sleepMs(200);
                return a + " -> " + ok + " window=" + svc.windowPackage()
                    + " " + svc.diff(before) + "\n";
            }
            case "/phone/fast/scroll": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                java.util.Set<String> before = svc.signatures();
                String r = svc.scrollDir(!"up".equals(q.getOrDefault("dir","down")));
                sleepMs(200);
                return r + " " + svc.diff(before) + "\n";
            }
            case "/phone/fast/open": {
                String pkg = q.getOrDefault("package", body.trim());
                return launchApp(pkg);
            }
            case "/phone/fast/wait": {
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                String text = q.getOrDefault("text", body.trim());
                int secs = clampInt(q.getOrDefault("seconds","10"),1,60,10);
                long t0 = System.currentTimeMillis();
                boolean found = svc.waitNode(text, secs);
                return "wait \"" + text + "\" -> " + found + " ms="
                    + (System.currentTimeMillis()-t0) + " window="
                    + svc.windowPackage() + "\n";
            }
            case "/phone/fast/batch": {
                // One call, many steps: click:OK / id:3 / wait:Text:5 /
                // type:hello / back / home / scroll:down / open:com.pkg
                PhoneAccessibilityService svc = PhoneAccessibilityService.instance;
                if (svc == null) return a11yOff();
                long t0 = System.currentTimeMillis();
                java.util.Set<String> before = svc.signatures();
                StringBuilder out = new StringBuilder();
                int step = 0;
                for (String line : body.split("\n")) {
                    String s2 = line.trim(); if (s2.isEmpty()) continue;
                    step++;
                    String r;
                    try {
                        if (s2.startsWith("click:")) r = svc.clickTarget(s2.substring(6));
                        else if (s2.startsWith("id:"))
                            r = svc.clickId(Integer.parseInt(s2.substring(3).trim()));
                        else if (s2.startsWith("wait:")) {
                            String rest = s2.substring(5);
                            int ci = rest.lastIndexOf(':');
                            int secs = 10; String txt = rest;
                            if (ci > 0) { try { secs = Integer.parseInt(rest.substring(ci+1));
                                txt = rest.substring(0, ci); } catch (Exception e) {} }
                            r = "wait " + txt + " -> " + svc.waitNode(txt, secs);
                        }
                        else if (s2.startsWith("type:")) r = svc.typeFocused(s2.substring(5));
                        else if (s2.equals("back")) r = "back -> " + svc.global("back");
                        else if (s2.equals("home")) r = "home -> " + svc.global("home");
                        else if (s2.startsWith("scroll:"))
                            r = svc.scrollDir(!s2.endsWith("up"));
                        else if (s2.startsWith("open:"))
                            r = launchApp(s2.substring(5).trim()).trim();
                        else r = "FAIL unknown-step: " + s2;
                    } catch (Exception e) { r = "FAIL " + e.getMessage(); }
                    out.append(step).append(". ").append(r).append('\n');
                    if (r.startsWith("FAIL") || r.startsWith("AMBIGUOUS")
                            || r.contains("-> false")) break;
                    sleepMs(150);
                }
                return out.toString() + "window=" + svc.windowPackage() + " "
                    + svc.diff(before) + " ms=" + (System.currentTimeMillis()-t0) + "\n";
            }
'''
rep(f,'            case "/phone/ui/text": {',routes+'            case "/phone/ui/text": {')
# helper sleepMs if absent
p=P/f; s=p.read_text()
if 'void sleepMs' not in s:
    s=s.replace('    private String a11yOff()',
      '    private void sleepMs(long ms){ try{Thread.sleep(ms);}catch(InterruptedException ignored){} }\n    private String a11yOff()',1)
    p.write_text(s)
assert 'sleepMs' in (P/f).read_text()

# ---- instructions: MainActivity PHONE.md + AGENTS fast blocks ----
f='app/src/com/yusf/opencodelinux/MainActivity.java'
fast=('FAST SCREEN CONTROL v3.31 (shortest path first): for screen tasks use ONE '
 'call: POST /phone/fast/batch with lines click:Text / wait:Text:5 / type:hello / '
 'back / home / scroll:down / open:com.pkg / id:3 - it runs the whole easy sequence '
 'in-app and returns step results + diff. Observe with GET /phone/fast/snapshot '
 '(compact #id list, no screenshot). Click by text or #id (ACTION_CLICK, fuzzy, '
 'retry-once built in). Wait with /phone/fast/wait, never sleep. Screenshot ONLY '
 'when snapshot cannot answer. Do not over-plan easy tasks: batch them in one call. ')
rep(f,'"For vision use POST /phone/screen/snapshot',
    '"'+fast+'For vision fallback use POST /phone/screen/snapshot')
p=P/f; s=p.read_text()
s=s.replace('cyber-v322-fast','cyber-v331-fast')
s=s.replace('FAST + NO MISTAKES (owner, v3.22): execute phone commands fast: reuse the bridge ',
            'FAST SCREEN v3.31: batch easy screen sequences in ONE POST /phone/fast/batch call (click:/wait:/type:/back/home/scroll:/open:/id: lines); observe via GET /phone/fast/snapshot compact #id list, screenshot only as fallback; click by text/#id; wait via /phone/fast/wait never sleep; do not over-plan easy tasks. Also: ')
s=s.replace('FAST + NO MISTAKES (owner, v3.22): execute phone commands fast: batch read-only checks ',
            'FAST SCREEN v3.31: batch easy screen sequences in ONE POST /phone/fast/batch call (click:/wait:/type:/back/home/scroll:/open:/id: lines); observe via GET /phone/fast/snapshot, screenshot only as fallback; do not over-plan easy tasks. Also batch read-only checks ')
p.write_text(s)

p=P/'README.md'; s=p.read_text()
p.write_text(s+"""
## 3.31
- Fast screen control (techniques from Freefall/DeskDive-style agents, implemented
  natively for Android; those desktop projects cannot run on Android):
  /phone/fast/snapshot compact accessibility tree with #ids, /phone/fast/click
  by text/#id via ACTION_CLICK with fuzzy match + ambiguity list + retry-once,
  /phone/fast/batch one-call sequences, /phone/fast/wait wait-for-condition,
  type/back/home/scroll/open fast endpoints, verify diff (changed nodes only).
  Model instructions: shortest path first, batch easy tasks, no screenshot when
  snapshot suffices.
""")
print("patched ok")
