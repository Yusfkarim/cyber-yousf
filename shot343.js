const {spawn} = require('child_process');
const fs = require('fs');
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots343/';
fs.mkdirSync(OUT, {recursive: true});
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function main(){
  const srv = spawn('python3',[ROOT+'/work-343/panel_server.py'],{cwd:ROOT,stdio:'ignore'});
  const chrome = spawn(CHROME,['--no-sandbox','--disable-gpu','--hide-scrollbars',
    '--remote-debugging-port=19383','--window-size=412,915','about:blank'],{stdio:'ignore'});
  try{
    let wsUrl=null;
    for(let i=0;i<40&&!wsUrl;i++){
      try{const r=await fetch('http://127.0.0.1:19383/json/list');
        const j=await r.json(); if(j[0])wsUrl=j[0].webSocketDebuggerUrl;}
      catch(e){} if(!wsUrl)await sleep(500);}
    if(!wsUrl) throw new Error('no chrome ws');
    const ws=new WebSocket(wsUrl);
    await new Promise(r=>ws.onopen=r);
    let id=0;const pending={};
    ws.onmessage=m=>{const d=JSON.parse(m.data);
      if(d.id&&pending[d.id]){pending[d.id](d);delete pending[d.id]}};
    const call=(method,params)=>new Promise(res=>{const i=++id;
      pending[i]=res;ws.send(JSON.stringify({id:i,method,params:params||{}}))});
    const ev=async expr=>{const r=await call('Runtime.evaluate',
      {expression:expr,returnByValue:true,awaitPromise:true});
      return r.result&&r.result.result&&r.result.result.value};
    const shot=async name=>{const r=await call('Page.captureScreenshot',{format:'png'});
      fs.writeFileSync(OUT+name,Buffer.from(r.result.data,'base64'));
      console.log('shot',name,fs.statSync(OUT+name).size)};
    await call('Page.enable');
    await call('Emulation.setDeviceMetricsOverride',
      {width:412,height:915,deviceScaleFactor:2,mobile:true,hasTouch:true});
    const states=[['off','00-off-412.png'],['connecting','01-connecting-412.png'],['connected','02-connected-412.png']];
    for(const [mock,name] of states){
      await call('Page.navigate',{url:'http://127.0.0.1:14111/?lang=ku&mock='+mock});
      await sleep(1800);
      const info=await ev(`JSON.stringify({state:document.getElementById('state').textContent,
        ip:document.getElementById('exitip').textContent,
        master:document.getElementById('master').className,
        dir:document.documentElement.dir, sw:document.documentElement.scrollWidth})`);
      console.log(mock,info);
      await shot(name);
    }
    ws.close();
  } finally { chrome.kill(); srv.kill(); }
  console.log('SHOTS_DONE');
}
main().catch(e=>{console.error('SHOT_FAIL',e);process.exit(1)});
