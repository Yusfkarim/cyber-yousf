const {spawn} = require('child_process');
const fs = require('fs');
const http = require('http');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots339/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}

/* fake OpenAI provider: whitespace reasoning + bash tool call, then
   real reasoning + answer (end-to-end bash rendering) */
let hits = 0;
const upstream = http.createServer((req,res)=>{
  let body='';req.on('data',d=>body+=d);req.on('end',async()=>{
    hits++;
    res.writeHead(200,{'Content-Type':'text/event-stream'});
    const send=o=>res.write('data: '+JSON.stringify(o)+'\n\n');
    if(hits===1){
      send({choices:[{delta:{reasoning_content:'   '}}]});
      await sleep(200);
      send({choices:[{delta:{tool_calls:[{index:0,id:'call1',
        function:{name:'bash',
          arguments:'{"command":"echo bash339-visible"}'}}]}}]});
    }else{
      send({choices:[{delta:{reasoning_content:'real reasoning 339'}}]});
      await sleep(200);
      send({choices:[{delta:{content:'done339'}}]});
    }
    res.write('data: [DONE]\n\n'); res.end();
  });
});

async function main(){
  await new Promise(r=>upstream.listen(14188,'127.0.0.1',r));
  const state='/tmp/cyber339-state.json', job='/tmp/cyber339-job.json';
  for(const f of [state,state+'.bak',job,job+'.bak'])
    try{fs.unlinkSync(f)}catch(e){}
  fs.writeFileSync('/tmp/cyber339-providers.json', JSON.stringify([
    {id:'fake',name:'fake',base_url:'http://127.0.0.1:14188/v1',
     api_key:'',type:'openai',models:['m1'],tests:{}}]));
  fs.writeFileSync(state, JSON.stringify({version:2,active_id:'s339',
    model:'custom:fake/m1',oc_pins:[],sessions:[{id:'s339',
    title:'keep',pinned:false,created:1,updated:1,session_id:null,
    oc_session_id:null,model:'custom:fake/m1',draft:'',scroll:0,
    live_events:[],live_job_id:null,
    history:[{id:'m1',role:'user',text:'old question 339'},
             {id:'m2',role:'assistant',text:'old answer 339',
              think:'   ',
              tools:[{id:'oldbash',name:'bash',
                input:'{"command":"echo restored-bash"}',
                output:'restored-bash\n'}]}]}]}));
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14187',
      CYBER_CHAT_STATE:state,CYBER_JOB_FILE:job,
      CYBER_ALERT_FILE:'/tmp/cyber339-alert.json',
      CYBER_PROVIDERS_FILE:'/tmp/cyber339-providers.json'},
      stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19268',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19268/json/list');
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
  await call('Page.navigate',{url:'http://127.0.0.1:14187/?lang=ku'});
  await sleep(2500);

  /* restored: empty think gone, bash card with command present */
  let r=JSON.parse(await ev(`JSON.stringify({
    thinks:document.querySelectorAll('.think').length,
    tools:document.querySelectorAll('.tool').length,
    text:chat.innerText})`));
  console.log('EVIDENCE restore',JSON.stringify(r).slice(0,400));
  chk('restored empty think dropped',r.thinks===0,String(r.thinks));
  chk('restored bash card renders',r.tools===1&&
      r.text.includes('echo restored-bash'),String(r.tools));

  /* screenshot shape: 6 empty reasoning steps + bash each, then
     consecutive real reasoning parts merge into ONE card */
  r=JSON.parse(await ev(`(()=>{
    chat.innerHTML='';resetTurnCtx(null);
    for(const k in toolBlocks)delete toolBlocks[k];
    for(let i=0;i<6;i++){
      handleEv({t:'think',text:'',id:'empty'+i,off:0});
      handleEv({t:'think',text:'   ',id:'ws'+i,off:0});
      handleEv({t:'think',text:'\\u200b',id:'zw'+i,off:0});
      handleEv({t:'tool',id:'bash'+i,name:'Bash',input:''});
      handleEv({t:'tool_input',id:'bash'+i,
        text:JSON.stringify({command:'echo step'+i}),replace:true});
      handleEv({t:'tool_result',id:'bash'+i,
        text:'step'+i,is_error:false});
    }
    /* same bash command again after done: new visible card */
    handleEv({t:'tool',id:'bash-repeat',name:'Bash',
      input:JSON.stringify({command:'echo step5'})});
    handleEv({t:'tool_result',id:'bash-repeat',text:'step5',
      is_error:false});
    /* consecutive reasoning parts: one card, merged text */
    handleEv({t:'think',text:'',id:'r0',off:0});
    handleEv({t:'think',text:'checking ',id:'r1',off:0});
    handleEv({t:'think',text:'the command',id:'r2',off:0});
    handleEv({t:'think',text:'',id:'r3',off:0});
    const cards=[...document.querySelectorAll('.think')];
    const tools=[...document.querySelectorAll('.tool')];
    return JSON.stringify({cards:cards.length,
      texts:cards.map(el=>el.querySelector('.ttext').textContent),
      open:cards.map(el=>el.classList.contains('open')),
      tools:tools.length,
      sums:tools.map(el=>el.querySelector('.tsum').textContent),
      width:tools[0].getBoundingClientRect().width})})()`));
  console.log('EVIDENCE shape',JSON.stringify(r));
  chk('zero empty think cards, one real card',r.cards===1&&
      r.texts[0]==='checking the command',JSON.stringify(r.texts));
  chk('think text visible (open)',r.open[0]===true);
  chk('all bash cards render incl repeat',r.tools===7,String(r.tools));
  chk('bash commands in headers',
      r.sums.every((s,i)=>s==='echo step'+Math.min(i,5)),
      JSON.stringify(r.sums));
  chk('fits 412',r.width<=412,String(r.width));
  await ev(`document.querySelectorAll('.tool')[5]
    .classList.add('open');
    document.querySelector('.think').scrollIntoView();'ok'`);
  await sleep(500);
  await shot('00-no-empty-think-bash-412.png');

  /* end-to-end live turn: whitespace reasoning, bash, real think */
  await call('Page.navigate',{url:'http://127.0.0.1:14187/?lang=ku'});
  await sleep(2500);
  await ev(`inp.value='run bash please';go();'sent'`);
  for(let i=0;i<20;i++){await sleep(1000);
    r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText,
      busy:busy,thinks:document.querySelectorAll('.think').length,
      tools:document.querySelectorAll('.tool').length})`));
    if(r.text.includes('done339')&&!r.busy)break;}
  console.log('EVIDENCE live',JSON.stringify(r).slice(0,500),'hits',hits);
  chk('live answer done',r.text.includes('done339'));
  chk('live bash command visible',
      r.text.includes('echo bash339-visible'));
  chk('live one think card (real only)',r.thinks===1,String(r.thinks));
  await ev(`document.querySelectorAll('.tool')
    .forEach(el=>el.classList.add('open'));scrollEnd();'ok'`);
  await sleep(500);
  await shot('01-live-bash-one-think-412.png');

  /* reload: restored session keeps bash+think, no empties */
  await call('Page.navigate',{url:'http://127.0.0.1:14187/?lang=ku'});
  await sleep(2500);
  r=JSON.parse(await ev(`JSON.stringify({text:chat.innerText,
    thinks:document.querySelectorAll('.think').length})`));
  console.log('EVIDENCE reload',JSON.stringify(r).slice(0,400));
  chk('reload bash kept',r.text.includes('echo bash339-visible'));
  chk('reload no empty think resurrect',r.thinks<=1,String(r.thinks));

  console.log('FAILS:',JSON.stringify(fails));
  srv.kill();chrome.kill();upstream.close();
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
