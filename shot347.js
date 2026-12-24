const {spawn} = require('child_process');
const fs = require('fs');
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work-347/shots/';
fs.mkdirSync(OUT, {recursive: true});
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function main(){
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu','--hide-scrollbars','--remote-debugging-port=19386','--window-size=412,915','about:blank'],{stdio:'ignore'});
  try{
    await sleep(1500);
    let wsUrl=null;
    for(let i=0;i<40&&!wsUrl;i++){
      try{const r=await fetch('http://127.0.0.1:19386/json/list');const j=await r.json();if(j[0])wsUrl=j[0].webSocketDebuggerUrl;}catch(e){}
      if(!wsUrl)await sleep(500);}
    if(!wsUrl) throw new Error('no chrome ws');
    const ws=new WebSocket(wsUrl);
    await new Promise(r=>ws.onopen=r);
    let id=0;const pending={};
    ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id&&pending[d.id]){pending[d.id](d);delete pending[d.id]}};
    const call=(method,params)=>new Promise(res=>{const i=++id;pending[i]=res;ws.send(JSON.stringify({id:i,method,params:params||{}}))});
    const shot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});fs.writeFileSync(OUT+name,Buffer.from(r.result.data,'base64'));console.log('shot',name,fs.statSync(OUT+name).size)};
    await call('Page.enable');
    for(const w of [412,360]){
      await call('Emulation.setDeviceMetricsOverride',{width:w,height:915,deviceScaleFactor:2,mobile:true,hasTouch:true});
      await call('Page.navigate',{url:'http://127.0.0.1:4110/?lang=ckb'});
      await sleep(3500);
      await shot('panel-vpn-'+w+'.png');
    }
    ws.close();
  } finally { chrome.kill(); }
}
main().catch(e=>{console.error(e);process.exit(1)});
