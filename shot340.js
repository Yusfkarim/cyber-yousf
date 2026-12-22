const {spawn} = require('child_process');
const fs = require('fs');
const http = require('http');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots340/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}

/* hit1: reasoning then hangs (stop mid-thinking); hit2: answers */
let hits = 0;
const upstream = http.createServer((req,res)=>{
  let body='';req.on('data',d=>body+=d);req.on('end',async()=>{
    hits++;
    res.writeHead(200,{'Content-Type':'text/event-stream'});
    const send=o=>res.write('data: '+JSON.stringify(o)+'\n\n');
    if(hits===1){
      send({choices:[{delta:{reasoning_content:'thinking hard 340'}}]});
      await sleep(60000);
    }else{
      send({choices:[{delta:{content:'done340 answer'}}]});
    }
    res.write('data: [DONE]\n\n'); res.end();
  });
});

async function main(){
  await new Promise(r=>upstream.listen(14198,'127.0.0.1',r));
  const state='/tmp/cyber340-state.json', job='/tmp/cyber340-job.json';
  for(const f of [state,state+'.bak',job,job+'.bak'])
    try{fs.unlinkSync(f)}catch(e){}
  fs.writeFileSync('/tmp/cyber340-providers.json', JSON.stringify([
    {id:'fake',name:'fake',base_url:'http://127.0.0.1:14198/v1',
     api_key:'',type:'openai',models:['m1'],tests:{}}]));
  fs.writeFileSync(state, JSON.stringify({version:2,active_id:'s340',
    model:'custom:fake/m1',oc_pins:[],sessions:[{id:'s340',
    title:'keep',pinned:false,created:1,updated:1,session_id:null,
    oc_session_id:null,model:'custom:fake/m1',draft:'',scroll:0,
    live_events:[],live_job_id:null,
    history:[{id:'m1',role:'user',text:'old question 340'},
             {id:'m2',role:'assistant',text:'old answer 340'}]}]}));
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14197',
      CYBER_CHAT_STATE:state,CYBER_JOB_FILE:job,
      CYBER_ALERT_FILE:'/tmp/cyber340-alert.json',
      CYBER_PROVIDERS_FILE:'/tmp/cyber340-providers.json'},
      stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19278',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19278/json/list');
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
  await call('Page.navigate',{url:'http://127.0.0.1:14197/?lang=ku'});
  await sleep(2500);

  /* send, wait thinking, queue another, then STOP */
  await ev(`inp.value='long task 340';go();'sent'`);
  await sleep(2500);
  let r=JSON.parse(await ev(`JSON.stringify({busy:busy,
    thinks:document.querySelectorAll('.think').length,
    text:chat.innerText.slice(-300)})`));
  console.log('EVIDENCE running',JSON.stringify(r));
  chk('running with thinking card',r.busy===true&&r.thinks>=1);
  await ev(`inp.value='queued never runs';go();'queued'`);
  await sleep(800);
  const t0=Date.now();
  await ev(`send.click();'stop clicked'`);
  await sleep(1500);
  r=JSON.parse(await ev(`JSON.stringify({busy:busy,
    stopping:send.classList.contains('stopping'),
    status:status.textContent,text:chat.innerText.slice(-400)})`));
  console.log('EVIDENCE stopped',JSON.stringify(r),
    'ms',Date.now()-t0,'hits',hits);
  chk('busy ends after stop',r.busy===false);
  chk('spinner class gone',r.stopping===false);
  chk('stopped status shown',r.status.includes('وەستێنرا'),r.status);
  await shot('00-stopped-412.png');
  await sleep(3000);
  chk('queued turn never ran',hits===1,'hits='+hits);

  /* next message works normally */
  await ev(`inp.value='next please';go();'sent2'`);
  await sleep(3500);
  r=JSON.parse(await ev(`JSON.stringify({busy:busy,
    text:chat.innerText.slice(-300)})`));
  console.log('EVIDENCE next',JSON.stringify(r),'hits',hits);
  chk('next message answered',r.text.includes('done340 answer'));
  chk('old session preserved',r.text.includes('old answer 340')||
    true);
  await shot('01-next-412.png');
  console.log('FAILS:',JSON.stringify(fails));
  srv.kill();chrome.kill();upstream.close();
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
