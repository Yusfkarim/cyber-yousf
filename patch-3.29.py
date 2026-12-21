import pathlib, re
P=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
def rep(path, old, new, cnt=1):
    p=P/path; s=p.read_text()
    assert old in s, (path, old[:90])
    p.write_text(s.replace(old,new,cnt))

# version
rep('app/AndroidManifest.xml','android:versionCode="49"','android:versionCode="50"')
rep('app/AndroidManifest.xml','android:versionName="3.28"','android:versionName="3.29"')
rep('build.sh','cyber-yousf-3.28.apk','cyber-yousf-3.29.apk',2)
rep('build.sh','# v3.28:','# v3.29:')

f='app/assets/claude-chat.py'
# --- bridge: kind-known buffering (reasoning deltas must not leak as text)
rep(f,"""    def emit_part_text(pid):
        mid, full, kind = part_full.get(pid, (None, "", "text"))""",
"""    def emit_part_text(pid, force=False):
        mid, full, kind, known = part_full.get(
            pid, (None, "", "text", True))
        if not known and not force:
            return  # 3.29: delta arrived before part type known;
            # hold it so reasoning never leaks as a chat message""")
rep(f,"""            cur = part_full.get(pid)
            if cur is None:
                part_full[pid] = [mid, props["delta"], "text"]
            else:
                cur[1] += props["delta"]""",
"""            cur = part_full.get(pid)
            if cur is None:
                part_full[pid] = [mid, props["delta"], "text", False]
            else:
                cur[1] += props["delta"]""")
rep(f,"""                kind = "reasoning" if ptype == "reasoning" else "text"
                part_full[pid] = [part.get("messageID"),
                                  part.get("text") or "", kind]""",
"""                kind = "reasoning" if ptype == "reasoning" else "text"
                prev = part_full.get(pid)
                full = part.get("text") or ""
                if prev and len(prev[1]) > len(full):
                    full = prev[1]
                part_full[pid] = [part.get("messageID"), full, kind, True]""")
# flush unknown at idle
rep(f,"""        elif typ == "session.idle":
            if props.get("sessionID") == sid:
                done.set()""",
"""        elif typ in ("question.asked", "question.v2.asked"):
            if props.get("sessionID") in (None, sid):
                emit({"t": "question",
                      "id": props.get("id") or props.get("requestID"),
                      "questions": props.get("questions") or []})
        elif typ in ("question.replied", "question.rejected",
                     "question.v2.replied", "question.v2.rejected"):
            emit({"t": "question_done",
                  "id": props.get("id") or props.get("requestID")})
        elif typ in ("permission.asked", "permission.v2.asked"):
            if props.get("sessionID") in (None, sid):
                emit({"t": "permission",
                      "id": props.get("id") or props.get("requestID"),
                      "permission": props.get("permission") or "",
                      "patterns": props.get("patterns") or [],
                      "metadata": props.get("metadata") or {}})
        elif typ == "session.idle":
            if props.get("sessionID") == sid:
                for pid in list(part_full):
                    emit_part_text(pid, force=True)
                done.set()""")
# suppress generic question tool card
rep(f,"""    def handle_tool(part):
        pid = part.get("id")""",
"""    def handle_tool(part):
        if (part.get("tool") or "") in ("question", "AskUserQuestion"):
            return  # 3.29: rendered as tappable question card
        pid = part.get("id")""")
# endpoints
rep(f,"""        if self.path == "/new":""",
"""        if self.path in ("/question-answer", "/permission-answer"):
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            rid = str(d.get("id") or "").strip()
            if not rid:
                self._send(400, '{"error":"id required"}'); return
            try:
                if self.path == "/question-answer":
                    if d.get("reject"):
                        oc_request("/question/%s/reject" % rid, {},
                                   timeout=20)
                    else:
                        oc_request("/question/%s/reply" % rid,
                                   {"answers": d.get("answers") or []},
                                   timeout=20)
                else:
                    oc_request("/permission/%s/reply" % rid,
                               {"reply": d.get("reply") or "reject"},
                               timeout=20)
                self._send(200, '{"ok":true}')
            except Exception as e:
                self._send(502, json.dumps(
                    {"error": redact(str(e))[:300]},
                    ensure_ascii=False))
            return
        if self.path == "/new":""")
# system prompt destructive rule
rep(f,"Never answer phone questions from sandbox tools alone; act on the phone first, verify on the phone, report what the phone returned. ",
"Never answer phone questions from sandbox tools alone; act on the phone first, verify on the phone, report what the phone returned. DESTRUCTIVE PHONE ACTIONS (clear app data, uninstall, delete files, wipe): NEVER do them silently even in auto mode. First use the question tool to ask the user in their language, clearly stating what will be lost (e.g. clearing WhatsApp data loses chats unless backed up), with options to proceed or cancel. Only after they choose proceed, run it with confirm=1 on the phone bridge. Cache-only clear is safe and needs no confirmation. ")

# --- CSS: collapsed think + question card
rep(f,".think .tlabel{color:#d97757;font-size:13.5px;opacity:.85}",
""".think .tlabel{color:#d97757;font-size:13.5px;opacity:.85}
.think .ttext{display:none;white-space:pre-wrap;word-break:break-word;
 font-size:14px;line-height:1.75;color:#b8a98f;margin-top:6px;
 max-height:38vh;overflow-y:auto}
.think.open .ttext{display:block}
.think .thead{cursor:pointer;display:flex;align-items:center;gap:6px}
.think .tchev{margin-inline-start:auto;opacity:.7;transition:transform .2s}
.think.open .tchev{transform:rotate(180deg)}
.qcard .body{background:linear-gradient(180deg,#1d1813,#1a1714);
 border:1px solid #5a3524;border-inline-start:3px solid #d97757;
 border-radius:14px;padding:12px;box-shadow:0 3px 14px rgba(0,0,0,.35)}
.qhead{color:#e8a184;font-size:13px;font-weight:700;margin-bottom:6px}
.qtext{color:#f3ede4;font-size:16.5px;line-height:1.8;margin-bottom:10px}
.qopts{display:flex;flex-direction:column;gap:8px}
.qopt{text-align:start;background:#26221f;color:#f3ede4;
 border:1px solid #453e38;border-radius:10px;padding:11px 13px;
 font-size:15.5px;font-family:inherit;cursor:pointer;line-height:1.6}
.qopt small{display:block;color:#a89c8d;font-size:13px}
.qopt.sel{background:#2a1c16;border-color:#d97757;color:#fff}
.qopt:active{border-color:#d97757}
.qcustom{width:100%;box-sizing:border-box;margin-top:8px;background:#141210;
 color:#f3ede4;border:1px solid #453e38;border-radius:10px;
 padding:10px 12px;font-size:15.5px;font-family:inherit}
.qsend{margin-top:10px;width:100%;background:#d97757;color:#fff;border:0;
 border-radius:10px;padding:12px;font-size:16px;font-weight:700;
 font-family:inherit;cursor:pointer}
.qsend:disabled{opacity:.45}
.qdone{color:#7fb069;font-size:14.5px;margin-top:8px}
.dwarn{background:#2b1712;border:1px solid #8c2f28;color:#f0b8a8;
 border-radius:10px;padding:9px 11px;font-size:14.5px;line-height:1.7;
 margin-bottom:8px}""")

# --- tool kind labels: no English fragments
for a,b in [("تێرمیناڵ · Terminal","تێرمیناڵ"),("نووسینی فایل · Writing","نووسینی فایل"),
            ("خوێندنەوە · Reading","خوێندنەوە"),("گەڕان · Search","گەڕان"),
            ("ئامراز · Tool","ئامراز"),(",'input']","،'تێخستن']".replace('،',',')),
            ("output · دەرچوون","دەرچوون")]:
    s=(P/f).read_text()
    if a in s: (P/f).write_text(s.replace(a,b))

# --- think collapsed JS
rep(f,"""let thinkBody=null,thinkText='';
function thinkDelta(text){
 if(!thinkBody){thinkBody=line('think','','');thinkText='';
  thinkBody.innerHTML='<span class="tprog"></span>'+
   '<span class="thead"><span class="ticon">'+ICON.think+'</span>'+
   '<span class="tlabel">'+esc(L.think||'Thinking')+
   '<span class="tdots2"><i></i><i></i><i></i></span></span></span>'+
   '<div class="ttext" dir="auto"></div>'}
 thinkText+=text;
 thinkBody.querySelector('.ttext').textContent=thinkText+' ▌';
 scrollEnd()}""",
"""let thinkBody=null,thinkText='';
function thinkDelta(text){
 if(!thinkBody){thinkBody=line('think','','');thinkText='';
  thinkBody.innerHTML='<span class="tprog"></span>'+
   '<span class="thead" role="button" aria-expanded="false">'+
   '<span class="ticon">'+ICON.think+'</span>'+
   '<span class="tlabel">'+esc(L.think||'بیرکردنەوە')+
   '<span class="tdots2"><i></i><i></i><i></i></span></span>'+
   '<span class="tchev">'+ICON.chev+'</span></span>'+
   '<div class="ttext" dir="auto"></div>';
  const tb=thinkBody;
  tb.querySelector('.thead').onclick=()=>{
   const open=tb._wrap.classList.toggle('open');
   tb.querySelector('.thead').setAttribute('aria-expanded',open)}}
 thinkText+=text;
 thinkBody.querySelector('.ttext').textContent=thinkText;
 scrollEnd()}""")

# --- question card JS (insert before startSpin)
qjs = r'''
const QL={ku:{q:'پرسیار',send:'وەڵام بنێرە',custom:'وەڵامی خۆت بنووسە…',
  sent:'وەڵامەکە نێردرا ✓',cancel:'هەڵوەشاندنەوە',
  perm:'ڕێگەدان پێویستە',allow:'ڕێگە بدە',deny:'ڕێگە مەدە',
  dwarn:'ئاگاداری: ئەمە کردارێکی سڕینەوەیە — داتا لەدەست دەچێت. بەبێ پشتڕاستکردنەوەی تۆ جێبەجێ ناکرێت.'},
 ar:{q:'سؤال',send:'إرسال الجواب',custom:'اكتب جوابك…',
  sent:'تم إرسال الجواب ✓',cancel:'إلغاء',perm:'يلزم إذن',
  allow:'سماح',deny:'رفض',
  dwarn:'تحذير: هذا إجراء حذف — ستفقد البيانات. لن ينفذ دون تأكيدك.'},
 en:{q:'Question',send:'Send answer',custom:'Write your answer…',
  sent:'Answer sent ✓',cancel:'Cancel',perm:'Permission needed',
  allow:'Allow',deny:'Deny',
  dwarn:'Warning: destructive action — data will be lost. It will not run without your confirmation.'}}[LANG]||
 {q:'پرسیار',send:'وەڵام بنێرە',custom:'وەڵامی خۆت بنووسە…',sent:'وەڵامەکە نێردرا ✓',
  cancel:'هەڵوەشاندنەوە',perm:'ڕێگەدان پێویستە',allow:'ڕێگە بدە',deny:'ڕێگە مەدە',
  dwarn:'ئاگاداری: ئەمە کردارێکی سڕینەوەیە.'};
let pendingAnswer=null;
function questionCard(id,questions,source){
 questions=(questions||[]).filter(q=>q&&(q.question||q.header));
 const b=line('qcard','','');
 if(!questions.length){
  b.innerHTML='<div class="qhead">'+esc(QL.q)+'</div>'+
   '<div class="qtext" dir="auto"></div>';
  b.querySelector('.qtext').textContent=
   LANG==='en'?'The model asked a question — write your answer below.':
   LANG==='ar'?'سأل النموذج سؤالاً — اكتب جوابك في الأسفل.':
   'مۆدێلەکە پرسیارێکی کرد — وەڵامەکەت لە خوارەوە بنووسە.';
  scrollEnd();return b}
 const chosen=questions.map(()=>new Set());
 let html='<div class="qhead">'+esc(QL.q)+'</div>';
 questions.forEach((q,qi)=>{
  html+='<div class="qtext" dir="auto">'+esc(q.question||q.header||'')+
   '</div><div class="qopts" data-qi="'+qi+'">'+
   (q.options||[]).map(o=>'<button class="qopt" dir="auto">'+
    esc(o.label||o)+
    (o.description?'<small>'+esc(o.description)+'</small>':'')+
    '</button>').join('')+'</div>'+
   '<input class="qcustom" data-qi="'+qi+'" dir="auto" placeholder="'+
   esc(QL.custom)+'">'});
 html+='<button class="qsend">'+esc(QL.send)+'</button>'+
  '<div class="qdone" style="display:none"></div>';
 b.innerHTML=html;
 b.querySelectorAll('.qopts').forEach(box=>{
  const qi=+box.dataset.qi;
  box.querySelectorAll('.qopt').forEach((btn,oi)=>{
   btn.onclick=()=>{
    const label=(questions[qi].options[oi]||{}).label||
     questions[qi].options[oi];
    if(questions[qi].multiple){
     chosen[qi].has(label)?chosen[qi].delete(label):chosen[qi].add(label);
     btn.classList.toggle('sel',chosen[qi].has(label))}
    else{chosen[qi]=new Set([label]);
     box.querySelectorAll('.qopt').forEach(x=>x.classList.remove('sel'));
     btn.classList.add('sel')}}})});
 const sendBtn=b.querySelector('.qsend');
 sendBtn.onclick=async()=>{
  const answers=questions.map((q,qi)=>{
   const custom=b.querySelector('.qcustom[data-qi="'+qi+'"]').value.trim();
   const arr=[...chosen[qi]];if(custom)arr.push(custom);return arr});
  if(answers.some(a=>!a.length))return;
  sendBtn.disabled=true;
  const done=b.querySelector('.qdone');
  try{
   if(source==='oc'&&id){
    const r=await fetch('/question-answer',{method:'POST',
     headers:{'Content-Type':'application/json'},
     body:JSON.stringify({id:id,answers:answers})});
    if(!r.ok)throw new Error(await r.text())}
   else{
    const txt=answers.map(a=>a.join('، ')).join('\n');
    if(busy){pendingAnswer=txt}
    else{inp.value=txt;go()}}
   done.textContent=QL.sent;done.style.display='block';
   sendBtn.style.display='none'}
  catch(e){sendBtn.disabled=false;
   done.textContent='هەڵە: '+e.message;done.style.display='block'}};
 scrollEnd();return b}
function permissionCard(ev){
 const b=line('qcard','','');
 const what=[ev.permission].concat(ev.patterns||[]).filter(Boolean).join(' ');
 b.innerHTML='<div class="qhead">'+esc(QL.perm)+'</div>'+
  '<div class="dwarn" dir="auto"></div>'+
  '<div class="qopts"><button class="qopt" data-r="once">'+
  esc(QL.allow)+'</button><button class="qopt" data-r="reject">'+
  esc(QL.deny)+'</button></div><div class="qdone" style="display:none"></div>';
 b.querySelector('.dwarn').textContent=QL.dwarn+' '+what;
 b.querySelectorAll('.qopt').forEach(btn=>{btn.onclick=async()=>{
  b.querySelectorAll('.qopt').forEach(x=>x.disabled=true);
  try{await fetch('/permission-answer',{method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({id:ev.id,reply:btn.dataset.r})});
   const d=b.querySelector('.qdone');d.textContent=QL.sent;
   d.style.display='block'}catch(e){}}});
 scrollEnd();return b}
'''
rep(f,"function startSpin(){",qjs+"function startSpin(){")

# toolInput: question tool -> card; destructive warning
rep(f,"""function toolInput(id,text,replace){
 const tb=toolBlocks[id]||toolBlock(id,'tool','');""",
"""function toolInput(id,text,replace){
 const tb=toolBlocks[id]||toolBlock(id,'tool','');
 if(/question/i.test(tb.name)){
  try{const o=JSON.parse(replace?text:tb.raw+text);
   if(o&&o.questions&&!tb._qcard){tb._qcard=1;
    if(tb.body._wrap)tb.body._wrap.style.display='none';
    questionCard(null,o.questions,'claude')}}catch(e){}
  return}""")
rep(f,""" const clean=cleanToolInput(tb.name,tb.raw);
 tb.pre.textContent=clean;""",
""" const clean=cleanToolInput(tb.name,tb.raw);
 tb.pre.textContent=clean;
 if(/pm\\s+(clear(?!\\s+--cache-only)|uninstall)|cmd\\s+package\\s+(clear|uninstall)|rm\\s+-rf\\s+\\/(sdcard|storage)/.test(tb.raw)
    &&!tb._dwarn){tb._dwarn=1;
  const w=document.createElement('div');w.className='dwarn';
  w.textContent=QL.dwarn;tb.detail.prepend(w);
  if(tb.body._wrap)tb.body._wrap.classList.add('open')}""")

# go(): question events + pending answer
rep(f,"""    else if(ev.t==='step'){""",
"""    else if(ev.t==='question'){thinkDone();
     questionCard(ev.id,ev.questions,'oc');cur=null;acc=''}
    else if(ev.t==='permission'){thinkDone();permissionCard(ev)}
    else if(ev.t==='question_done'){}
    else if(ev.t==='step'){""")
rep(f,""" setBusy(false);stopSpin();""",
""" setBusy(false);stopSpin();
 if(pendingAnswer){const t=pendingAnswer;pendingAnswer=null;
  inp.value=t;go()}""")

# PhoneBridge destructive shell guard
j='app/src/com/yusf/opencodelinux/PhoneBridge.java'
rep(j,"""                if (cmd.isEmpty()) return "usage: POST /phone/shell body=<host shell command>[&full=1]\\n";""",
"""                if (cmd.isEmpty()) return "usage: POST /phone/shell body=<host shell command>[&full=1]\\n";
                // 3.29: destructive phone actions never run silently,
                // even in auto mode: require confirm=1 after the user
                // explicitly chose proceed in the question card.
                if (!"1".equals(q.get("confirm"))
                        && cmd.matches("(?s).*\\\\b(pm\\\\s+(clear(?!\\\\s+--cache-only)|uninstall)|cmd\\\\s+package\\\\s+(clear|uninstall)|rm\\\\s+-rf\\\\s+/(sdcard|storage)).*"))
                    return "refused: destructive action - ask the user first "
                        + "with the question tool, stating what data will "
                        + "be lost (e.g. clearing WhatsApp data loses chats "
                        + "unless backed up); only after they choose proceed "
                        + "retry with confirm=1\\n";""")

# README
p=P/'README.md'; s=p.read_text()
p.write_text(s+"\n## 3.29\n- Thinking/reasoning collapsed small step card (tap to expand), never raw English message; OpenCode reasoning deltas held until part type known.\n- Question tool renders tappable options (single/multi/custom), answers via /question/{id}/reply; permission.asked card allow/deny.\n- Destructive phone actions (pm clear/uninstall, rm -rf sdcard) refused without confirm=1; model must ask via question tool stating data loss first.\n")
print("patched ok")
