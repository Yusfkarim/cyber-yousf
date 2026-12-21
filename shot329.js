const {spawn}=require('child_process');const fs=require('fs');
const CHROME='/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const OUT='/data/muse-workspace/projects/opencode-linux-app/work/shots329/';
fs.mkdirSync(OUT,{recursive:true});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
 const srv=spawn('python3',['app/assets/claude-chat.py'],{cwd:'/data/muse-workspace/projects/opencode-linux-app',env:{...process.env,CYBER_CHAT_PORT:'14169'},stdio:'ignore'});
 const chrome=spawn(CHROME,['--no-sandbox','--disable-gpu','--hide-scrollbars','--remote-debugging-port=19249','--window-size=412,915','about:blank'],{stdio:'ignore'});
 let wsUrl=null;
 for(let i=0;i<40&&!wsUrl;i++){try{const r=await fetch('http://127.0.0.1:19249/json/list');const j=await r.json();if(j[0])wsUrl=j[0].webSocketDebuggerUrl}catch(e){} if(!wsUrl)await sleep(500)}
 const ws=new WebSocket(wsUrl);await new Promise(r=>ws.onopen=r);
 let id=0;const pending={};
 ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id&&pending[d.id]){pending[d.id](d);delete pending[d.id]}};
 const call=(method,params)=>new Promise(res=>{const i=++id;pending[i]=res;ws.send(JSON.stringify({id:i,method,params:params||{}}))});
 const ev=async expr=>{const r=await call('Runtime.evaluate',{expression:expr,returnByValue:true,awaitPromise:true});
  if(r.result&&r.result.exceptionDetails)console.log('EVAL ERR',JSON.stringify(r.result.exceptionDetails).slice(0,500));
  return r.result&&r.result.result&&r.result.result.value};
 await call('Page.enable');
 await call('Emulation.setDeviceMetricsOverride',{width:412,height:915,deviceScaleFactor:2,mobile:true,hasTouch:true});
 await sleep(2500);
 await call('Page.navigate',{url:'http://127.0.0.1:14169/?lang=ku'});
 await sleep(4000);
 console.log('setup:',await ev(`(()=>{chat.innerHTML='';
  userLine({text:'واتساپ پاک بکەرەوە'});
  thinkDelta('I should ask. Use question tool with multiple? Single select. Also note: clearing WhatsApp data loses chats unless backed up. Let me ask.');
  thinkDone();
  questionCard('q1',[{question:'کامەیان بکەم؟',multiple:false,options:[
   {label:'تەنها cache پاک بکەرەوە',description:'سەلامەتە، چاتەکان دەمێننەوە'},
   {label:'WhatsApp Business لابەرە',description:' uninstall'},
   {label:'داتای هەردووکیان بسڕەوە',description:'مێژووی چات دەڕوات'}]},
   {question:'چی تر؟',multiple:true,options:[{label:'A'},{label:'B'}]}],'oc');
  const tt=document.querySelector('.think .ttext');
  return JSON.stringify({thinkVisible:getComputedStyle(tt).display,
   opts:document.querySelectorAll('.qopt').length,
   qsend:!!document.querySelector('.qsend')})})()`));
 await sleep(600);
 const r=await call('Page.captureScreenshot',{format:'png'});
 fs.writeFileSync(OUT+'01-question-412.png',Buffer.from(r.result.data,'base64'));
 console.log('click:',await ev(`(()=>{document.querySelectorAll('.qopt')[0].click();
  document.querySelectorAll('.qopt')[3].click();
  document.querySelectorAll('.qopt')[4].click();
  return JSON.stringify({sel:document.querySelectorAll('.qopt.sel').length})})()`));
 chrome.kill();srv.kill();console.log('SHOT329 DONE');
}
main().catch(e=>{console.error(e);process.exit(1)});
