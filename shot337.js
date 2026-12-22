const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots337/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}
async function main(){
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14177',
      CYBER_CHAT_STATE:'/tmp/cyber337-state.json',
      CYBER_JOB_FILE:'/tmp/cyber337-job.json',
      CYBER_ALERT_FILE:'/tmp/cyber337-alert.json'},stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19257',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19257/json/list');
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
      console.log('EVAL ERR',JSON.stringify(r.result.exceptionDetails).slice(0,500));
    return r.result&&r.result.result&&r.result.result.value};
  const shot=async name=>{const r=await call('Page.captureScreenshot',
    {format:'png'});fs.writeFileSync(OUT+name,
    Buffer.from(r.result.data,'base64'));console.log('shot',name)};
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',
    {width:412,height:915,deviceScaleFactor:2,mobile:true,hasTouch:true});
  await sleep(2000);
  await call('Page.navigate',{url:'http://127.0.0.1:14177/?lang=ku'});
  await sleep(4000);
  let r=await ev(`(()=>{
    chat.innerHTML='';lastThinkText='';
    const frags=[[0,'2'],[1,'/v1'],[4,' login'],[10,' sendCode']];
    /* card 1: every chunk delivered twice (same id+offset) */
    for(const [off,t] of frags){thinkDelta(t,'p1',off);thinkDelta(t,'p1',off)}
    thinkDone();
    toolBlock('tool1','bash',JSON.stringify({command:'ssh host true'}));
    toolOutput('tool1','ok',false);toolDone('tool1',false);
    /* card 2: identical duplicate thinking part -> removed */
    for(const [off,t] of frags)thinkDelta(t,'p3',off);
    thinkDone();
    /* card 3: different thinking -> kept */
    thinkDelta('checking the result now','p4',0);thinkDone();
    /* answer segment dedupe + replace correction */
    const segs={},order=[];
    segAppend(segs,order,'a1',0,'Hello');segAppend(segs,order,'a1',0,'Hello');
    segAppend(segs,order,'a1',5,' world');
    const ans1=segText(segs,order);
    segAppend(segs,order,'a1',0,'Hello world!',true);
    const ans2=segText(segs,order);
    document.querySelectorAll('.think').forEach(el=>el.classList.add('open'));
    const cards=[...document.querySelectorAll('.think')];
    return JSON.stringify({
      cards:cards.length,
      texts:cards.map(el=>el.querySelector('.ttext').textContent),
      labels:cards.map(el=>el.querySelector('.tlabel').textContent.trim()),
      ans1,ans2,
      width:cards[0].getBoundingClientRect().width})})()`);
  let j=JSON.parse(r); console.log('EVIDENCE',JSON.stringify(j));
  chk('duplicate card removed, different kept',j.cards===2,String(j.cards));
  chk('card1 text once complete',j.texts[0]==='2/v1 login sendCode',j.texts[0]);
  chk('card2 different kept',j.texts[1]==='checking the result now',j.texts[1]);
  chk('answer chunk dedupe',j.ans1==='Hello world',j.ans1);
  chk('answer replace correction',j.ans2==='Hello world!',j.ans2);
  chk('fits 412',j.width<=412,String(j.width));
  await sleep(600);
  await shot('00-dedupe-thinking-ku-412.png');
  console.log('FAILS:',JSON.stringify(fails));
  chrome.kill();srv.kill();
  console.log('SHOT337 DONE');
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
