const {spawn} = require('child_process');
const fs = require('fs');
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots341/';
fs.mkdirSync(OUT, {recursive: true});
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}

async function main(){
  const state='/tmp/cyber341-state.json', job='/tmp/cyber341-job.json';
  for(const f of [state,state+'.bak',job,job+'.bak'])
    try{fs.unlinkSync(f)}catch(e){}
  fs.writeFileSync('/tmp/cyber341-providers.json', JSON.stringify([
    {id:'fake',name:'fake',base_url:'http://127.0.0.1:14298/v1',
     api_key:'',type:'openai',models:['m1'],tests:{}}]));
  fs.writeFileSync(state, JSON.stringify({version:2,active_id:'s341',
    model:'custom:fake/m1',oc_pins:[],sessions:[{id:'s341',
    title:'keep',pinned:false,created:1,updated:1,session_id:null,
    oc_session_id:null,model:'custom:fake/m1',draft:'',scroll:0,
    live_events:[],live_job_id:null,
    history:[{id:'m1',role:'user',text:'old question 341'},
             {id:'m2',role:'assistant',text:'old answer 341'}]}]}));
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14297',
      CYBER_CHAT_STATE:state,CYBER_JOB_FILE:job,
      CYBER_ALERT_FILE:'/tmp/cyber341-alert.json',
      CYBER_PROVIDERS_FILE:'/tmp/cyber341-providers.json'},
      stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19378',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19378/json/list');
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
  await call('Page.navigate',{url:'http://127.0.0.1:14297/?lang=ku'});
  await sleep(2500);

  /* screenshot shape: bash done, then FOUR empty/punct reasoning
     steps, more commands with real reasoning, final answer */
  let r=JSON.parse(await ev(`(function(){
    chat.innerHTML='';resetTurnCtx(null);turnStopped=false;
    const H=e=>handleEv(e);
    H({t:'think',text:'first reasoning 341',id:'r1',off:0});
    H({t:'tool',id:'b1',name:'bash',input:'{"command":"ls -la"}'});
    H({t:'tool_result',id:'b1',text:'file341 done 24s',is_error:false});
    ['...','\\n\\n','\\u2014','\\u00b7\\u00b7\\u00b7'].forEach((x,i)=>{
      H({t:'think',text:x,id:'e'+i,off:0});thinkDone()});
    H({t:'think',text:'second reasoning 341',id:'r2',off:0});
    H({t:'tool',id:'b2',name:'bash',input:'{"command":"pwd"}'});
    H({t:'tool_result',id:'b2',text:'/root/work',is_error:false});
    H({t:'think',text:'third reasoning 341',id:'r3',off:0});
    H({t:'delta',text:'final answer 341',id:'a1',off:0});
    H({t:'done'});
    const cards=[...document.querySelectorAll('.think')];
    const c=cards[0];
    return JSON.stringify({n:cards.length,
      open:c?c.classList.contains('open'):null,
      aria:c?c.querySelector('.thead').getAttribute('aria-expanded'):null,
      disp:c?getComputedStyle(c.querySelector('.ttext')).display:null,
      text:c?c.querySelector('.ttext').textContent:'',
      tools:document.querySelectorAll('.tool').length,
      body:chat.innerText.slice(-500)})})()`));
  console.log('EVIDENCE multi',JSON.stringify(r));
  chk('exactly one thinking card per turn',r.n===1,'n='+r.n);
  chk('closed by default',r.open===false&&r.aria==='false'&&r.disp==='none',
      JSON.stringify([r.open,r.aria,r.disp]));
  chk('all real reasoning in the one card',
      r.text.includes('first reasoning 341')&&
      r.text.includes('second reasoning 341')&&
      r.text.includes('third reasoning 341'),r.text);
  chk('separator between steps',r.text.includes('\u2014'));
  chk('bash cards still visible',r.tools===2&&r.body.includes('bash'));
  chk('final answer shown',r.body.includes('final answer 341'));
  await shot('00-one-closed-think-412.png');

  /* tap opens, tap closes */
  r=JSON.parse(await ev(`(function(){
    const c=document.querySelector('.think');
    c.querySelector('.thead').click();
    const o1=c.classList.contains('open'),
      a1=c.querySelector('.thead').getAttribute('aria-expanded'),
      d1=getComputedStyle(c.querySelector('.ttext')).display;
    return JSON.stringify({o1:o1,a1:a1,d1:d1})})()`));
  chk('tap opens',r.o1===true&&r.a1==='true'&&r.d1==='block',JSON.stringify(r));
  await shot('01-think-open-412.png');
  r=JSON.parse(await ev(`(function(){
    const c=document.querySelector('.think');
    c.querySelector('.thead').click();
    return JSON.stringify({o:c.classList.contains('open'),
      a:c.querySelector('.thead').getAttribute('aria-expanded')})})()`));
  chk('tap closes again',r.o===false&&r.a==='false',JSON.stringify(r));

  /* empty-only turn: zero cards */
  r=JSON.parse(await ev(`(function(){
    chat.innerHTML='';resetTurnCtx(null);
    ['...','\\n','\\u2014 \\u00b7','   '].forEach((x,i)=>{
      handleEv({t:'think',text:x,id:'x'+i,off:0});thinkDone()});
    handleEv({t:'done'});
    return JSON.stringify({n:document.querySelectorAll('.think').length})})()`));
  chk('empty/punct-only turn zero cards',r.n===0,'n='+r.n);

  /* prune pre-existing empty .think on replay */
  r=JSON.parse(await ev(`(function(){
    const d=document.createElement('div');d.className='line think open';
    d.innerHTML='<div class="body"><span class="thead" aria-expanded="true">x</span><div class="ttext">...</div></div>';
    chat.appendChild(d);
    const before=document.querySelectorAll('.think').length;
    replayEvents([],'prune341');
    return JSON.stringify({before:before,
      after:document.querySelectorAll('.think').length})})()`));
  chk('prune empty think on replay',r.before===1&&r.after===0,JSON.stringify(r));

  /* history/restore: punct think dropped, real think one closed */
  r=JSON.parse(await ev(`(function(){
    renderHist([
      {role:'user',text:'q341'},
      {role:'assistant',text:'ans punct',think:'...\\n\\u2014'},
      {role:'assistant',text:'ans real',think:'hist reasoning 341',
       tools:[{id:'hb',name:'bash',input:'ls',output:'out341'}]}]);
    const cards=[...document.querySelectorAll('.think')];
    return JSON.stringify({n:cards.length,
      open:cards[0]?cards[0].classList.contains('open'):null,
      aria:cards[0]?cards[0].querySelector('.thead').getAttribute('aria-expanded'):null,
      text:cards[0]?cards[0].querySelector('.ttext').textContent:'',
      body:chat.innerText})})()`));
  console.log('EVIDENCE hist',JSON.stringify(r));
  chk('history exactly one think card',r.n===1,'n='+r.n);
  chk('history card closed',r.open===false&&r.aria==='false');
  chk('history real think kept, bash kept',
      r.text.includes('hist reasoning 341')&&r.body.includes('out341'));
  await shot('02-history-closed-412.png');

  console.log('FAILS:',JSON.stringify(fails));
  srv.kill();chrome.kill();
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
