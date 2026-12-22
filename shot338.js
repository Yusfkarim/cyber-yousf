const {spawn} = require('child_process');
const fs = require('fs');
const http = require('http');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots338/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}

/* fake slow OpenAI provider: think cumulative+delta duplicates,
   repeated bash step, slow answer so we can switch/reload mid-turn */
let upstreamHits = 0;
const upstream = http.createServer((req,res)=>{
  let body='';req.on('data',d=>body+=d);req.on('end',async()=>{
    upstreamHits++;
    res.writeHead(200,{'Content-Type':'text/event-stream'});
    const send=o=>res.write('data: '+JSON.stringify(o)+'\n\n');
    const think=t=>send({choices:[{delta:{reasoning_content:t}}]});
    const delta=t=>send({choices:[{delta:{content:t}}]});
    think('first.'); await sleep(300);
    think('first.'); await sleep(300);          /* delta repeat */
    think(' first.'); await sleep(300);         /* cumulative dup */
    delta('Working'); await sleep(2500);
    delta(' still'); await sleep(2500);
    delta(' done338');
    res.write('data: [DONE]\n\n'); res.end();
  });
});

async function main(){
  await new Promise(r=>upstream.listen(14178,'127.0.0.1',r));
  const state='/tmp/cyber338-state.json', job='/tmp/cyber338-job.json';
  for(const f of [state,state+'.bak',job,job+'.bak'])
    try{fs.unlinkSync(f)}catch(e){}
  fs.writeFileSync('/tmp/cyber338-providers.json', JSON.stringify([
    {id:'fake',name:'fake',base_url:'http://127.0.0.1:14178/v1',
     api_key:'',type:'openai',models:['m1'],tests:{}}]));
  fs.writeFileSync(state, JSON.stringify({version:2,active_id:'s338',
    model:'custom:fake/m1',oc_pins:[],sessions:[{id:'s338',
    title:'keep',pinned:false,created:1,updated:1,session_id:null,
    oc_session_id:null,model:'custom:fake/m1',draft:'draft-338',
    scroll:0,live_events:[],live_job_id:null,
    history:[{id:'m1',role:'user',text:'old question 338'},
             {id:'m2',role:'assistant',text:'old answer 338'}]}]}));
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14177',
      CYBER_CHAT_STATE:state,CYBER_JOB_FILE:job,
      CYBER_ALERT_FILE:'/tmp/cyber338-alert.json',
      CYBER_PROVIDERS_FILE:'/tmp/cyber338-providers.json'},
      stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19258',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19258/json/list');
      const j=await r.json(); if(j[0])wsUrl=j[0].webSocketDebuggerUrl;}
    catch(e){} if(!wsUrl)await sleep(500);}
  const ws=new WebSocket(wsUrl);
  await new Promise(r=>ws.onopen=r);
  let id=0;const pending={};
  ws.onmessage=m=>{const d=JSON.parse(m.data);
    if(d.id&&pending[d.id]){pending[d.id](d);delete pending[d.id]}};
  const call=(method,params)=>new Promise(res=>{const i=++id;
    pending[i]=res;ws.send(JSON.stringify({id:i,method,params:params||{}}))});
  const ev=async expr=>{const r=await call('Runtime.evaluate',
    {expression:expr,returnByValue:true,awaitPromise:true});
    if(r.result&&r.result.exceptionDetails)
      console.log('EVAL ERR',JSON.stringify(r.result.exceptionDetails).slice(0,600));
    return r.result&&r.result.result&&r.result.result.value};
  const shot=async name=>{const r=await call('Page.captureScreenshot',
    {format:'png'});fs.writeFileSync(OUT+name,
    Buffer.from(r.result.data,'base64'));console.log('shot',name)};
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',
    {width:412,height:915,deviceScaleFactor:2,mobile:true,hasTouch:true});
  await sleep(1500);
  const nav=async()=>{await call('Page.navigate',
    {url:'http://127.0.0.1:14177/?lang=ku'});await sleep(2500)};
  await nav();
  let r=JSON.parse(await ev(`JSON.stringify({
    text:chat.innerText,draft:inp.value,model:curModel})`));
  console.log('EVIDENCE restore',JSON.stringify(r));
  chk('history restored',r.text.includes('old question 338')&&
      r.text.includes('old answer 338'));
  chk('draft restored',r.draft==='draft-338',r.draft);
  chk('model restored',r.model==='custom:fake/m1',r.model);

  /* one thinking card per command: screenshot shapes */
  r=JSON.parse(await ev(`(()=>{
    chat.innerHTML='';resetTurnCtx(null);
    /* command 1: cumulative + delta + cumulative-duplicate */
    thinkDelta('first.','p1',0);
    thinkDelta('first.','p2',0);
    thinkDelta('first. first.','p3',0);
    thinkDone();
    toolBlock('b1','bash',JSON.stringify({command:'ssh host true'}));
    toolBlock('b2','bash',JSON.stringify({command:'ssh host true'}));
    toolDone('b1',false);
    /* repeat of same thinking after command: merges, no new card */
    thinkDelta('first.','p4',0);thinkDone();
    /* command 2: different reasoning = its own single card */
    thinkDelta('second command reasoning','p5',0);
    thinkDelta('second command reasoning','p6',0);
    thinkDone();
    toolBlock('b3','bash',JSON.stringify({command:'ls'}));
    document.querySelectorAll('.think').forEach(el=>el.classList.add('open'));
    const cards=[...document.querySelectorAll('.think')];
    return JSON.stringify({cards:cards.length,
      texts:cards.map(el=>el.querySelector('.ttext').textContent),
      tools:document.querySelectorAll('.tool').length,
      width:cards[0].getBoundingClientRect().width})})()`));
  console.log('EVIDENCE think',JSON.stringify(r));
  chk('one think card per command',r.cards===2,String(r.cards));
  chk('first card single text',r.texts[0]==='first.',r.texts[0]);
  chk('second card single text',
      r.texts[1]==='second command reasoning',r.texts[1]);
  chk('identical bash step once + ls',r.tools===2,String(r.tools));
  chk('fits 412',r.width<=412,String(r.width));
  await shot('00-one-think-per-command-412.png');

  /* repeated switch/restart (reload) never loses session */
  await nav();
  await ev(`inp.value='draft-338';saveUiState();'ok'`);
  await sleep(600);
  for(let i=0;i<5;i++){
    await nav();
    r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText,
      draft:inp.value,model:curModel})`));
    chk('switch/restart '+(i+1)+' exact',
      r.text.includes('old answer 338')&&r.draft==='draft-338'&&
      r.model==='custom:fake/m1',JSON.stringify(r).slice(0,160));
  }

  /* mid-turn: send, then repeatedly reload (tab switch/restart)
     while work runs; it must continue and reattach every time */
  await ev(`inp.value='run slow work';go();'sent'`);
  await sleep(1800);
  for(let i=0;i<3;i++){
    await nav(); /* reload mid-turn */
    r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText,
      busy:busy,attached:jobAttached})`));
    console.log('EVIDENCE midturn '+(i+1),JSON.stringify(r).slice(0,300));
    chk('mid-turn reload '+(i+1)+' session exact',
      r.text.includes('old answer 338')&&
      r.text.includes('run slow work'));
    chk('mid-turn reload '+(i+1)+' work continues',
      r.busy===true||r.text.includes('done338'));
    await sleep(700);
  }
  /* wait for completion */
  for(let i=0;i<20;i++){await sleep(1000);
    r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText,busy:busy})`));
    if(r.text.includes('done338')&&!r.busy)break;}
  console.log('EVIDENCE final',JSON.stringify(r).slice(0,400),
    'upstreamHits',upstreamHits);
  chk('work finished after switches',r.text.includes('done338'));
  chk('answer once',(r.text.match(/done338/g)||[]).length===1);
  chk('user once',(r.text.match(/run slow work/g)||[]).length===1);
  chk('upstream ran once (not restarted)',upstreamHits===1,
      String(upstreamHits));
  const thinks=await ev(`document.querySelectorAll('.think').length`);
  chk('one think card in live turn',thinks===1,String(thinks));
  await ev(`document.querySelectorAll('.think')
    .forEach(el=>el.classList.add('open'));scrollEnd();'ok'`);
  await sleep(500);
  await shot('01-restored-session-412.png');
  /* final reload: completed session restored exactly */
  await nav();
  r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText})`));
  chk('restart after done exact',
    r.text.includes('run slow work')&&r.text.includes('done338')&&
    r.text.includes('old answer 338'));
  console.log('FAILS:',JSON.stringify(fails));
  srv.kill();chrome.kill();upstream.close();
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
