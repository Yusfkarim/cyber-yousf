const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots336/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
function chk(n,c,x){console.log((c?'PASS ':'FAIL ')+n,x||'');if(!c)fails.push(n)}
async function main(){
  const srv = spawn('python3',['app/assets/claude-chat.py'],
    {cwd:ROOT,env:{...process.env,CYBER_CHAT_PORT:'14176',
      CYBER_CHAT_STATE:'/tmp/cyber336-state.json',
      CYBER_JOB_FILE:'/tmp/cyber336-job.json',
      CYBER_ALERT_FILE:'/tmp/cyber336-alert.json'},stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu',
    '--hide-scrollbars','--remote-debugging-port=19256',
    '--window-size=412,915','about:blank'],{stdio:'ignore'});
  let wsUrl=null;
  for(let i=0;i<40&&!wsUrl;i++){
    try{const r=await fetch('http://127.0.0.1:19256/json/list');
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
  await call('Page.navigate',{url:'http://127.0.0.1:14176/?lang=ku'});
  await sleep(4000);
  let r=await ev(`(()=>{chat.innerHTML='';startSpin();setBusy(true);
    vpnCard({text:'بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە',
      ar:'شغّل VPN وقل استمر',en:'Turn on VPN and say continue'});
    stopSpin();setBusy(false);inp.value='بەردەوام بە';
    const card=document.querySelector('.vpnalert');
    const vt=document.querySelector('.vpnalert .vt');
    const cs=getComputedStyle(vt);
    return JSON.stringify({card:!!card,text:vt.textContent,
      font:cs.fontFamily,size:cs.fontSize,weight:cs.fontWeight,
      dir:card.getAttribute('dir'),input:inp.value,
      svg:!!card.querySelector('svg'),
      width:card.getBoundingClientRect().width,spinDisplay:spin.style.display,busy:busy})})()`);
  let j=JSON.parse(r); console.log('EVIDENCE',JSON.stringify(j));
  chk('vpn card shown',j.card===true);
  chk('vpn text exact',j.text==='بڕۆ VPN داگیرسێنە و بڵێ بەردەوام بە',j.text);
  chk('beautiful font CyberVazir',j.font.includes('CyberVazir'),j.font);
  chk('rtl',j.dir==='rtl');
  chk('input ready continue',j.input==='بەردەوام بە');
  chk('svg icon',j.svg===true);
  chk('spinner stopped',j.spinDisplay==='none',j.spinDisplay);
  chk('busy cleared',j.busy===false,String(j.busy));
  chk('fits 412',j.width<=412,String(j.width));
  await sleep(600);
  await shot('00-vpn-alert-ku-412.png');
  console.log('FAILS:',JSON.stringify(fails));
  chrome.kill();srv.kill();
  console.log('SHOT336 DONE');
  process.exit(fails.length?1:0);
}
main().catch(e=>{console.error(e);process.exit(1)});
