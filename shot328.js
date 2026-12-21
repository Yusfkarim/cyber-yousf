const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const OUT = '/data/muse-workspace/projects/opencode-linux-app/work/shots328/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function main() {
  const chrome = spawn(CHROME, ['--no-sandbox', '--disable-gpu',
    '--hide-scrollbars', '--remote-debugging-port=19248',
    '--window-size=412,915', 'about:blank'], {stdio: 'ignore'});
  let wsUrl = null;
  for (let i = 0; i < 40 && !wsUrl; i++) {
    try {
      const r = await fetch('http://127.0.0.1:19248/json/list');
      const j = await r.json();
      if (j[0]) wsUrl = j[0].webSocketDebuggerUrl;
    } catch (e) {}
    if (!wsUrl) await sleep(500);
  }
  const ws = new WebSocket(wsUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const pending = {};
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && pending[d.id]) { pending[d.id](d); delete pending[d.id]; }
  };
  const call = (method, params) => new Promise(res => {
    const i = ++id; pending[i] = res;
    ws.send(JSON.stringify({id: i, method, params: params || {}}));
  });
  const ev = async expr => {
    const r = await call('Runtime.evaluate',
      {expression: expr, returnByValue: true, awaitPromise: true});
    if (r.result && r.result.exceptionDetails)
      console.log('EVAL ERR', JSON.stringify(r.result.exceptionDetails).slice(0, 400));
    return r.result && r.result.result && r.result.result.value;
  };
  const shot = async name => {
    const r = await call('Page.captureScreenshot', {format: 'png'});
    fs.writeFileSync(OUT + name, Buffer.from(r.result.data, 'base64'));
    console.log('shot', name);
  };
  const metrics = async w => call('Emulation.setDeviceMetricsOverride',
    {width: w, height: 915, deviceScaleFactor: 2, mobile: true, hasTouch: true});
  await call('Page.enable');
  await metrics(412);
  await call('Page.navigate', {url: 'http://127.0.0.1:14168/?lang=ku'});
  await sleep(5000);
  console.log('types:', await ev(`JSON.stringify({hist:typeof hist,
    renderHist:typeof renderHist,scrollEnd:typeof scrollEnd,
    btns:!!document.getElementById('scrollbtns')})`));
  console.log('render:', await ev(`(()=>{try{
    renderHist([{role:'user',text:'hi'},{role:'assistant',text:'hello'}]);
    return document.getElementById('chat').children.length}
    catch(e){return 'ERR '+e.stack.slice(0,300)}})()`));
  console.log('histcall:', await ev(`hist().then(()=>
    document.getElementById('chat').children.length)
    .catch(e=>'ERR '+e.message)`));
  console.log('dbg:', await ev(`fetch('/history').then(r=>r.json()).then(j=>
    JSON.stringify({hist:(j.history||[]).length,
     chatKids:document.getElementById('chat').children.length,
     termH:document.getElementById('term').scrollHeight,
     clientH:document.getElementById('term').clientHeight}))`));
  // go to middle so both buttons show
  console.log('mid:', await ev(`(()=>{const t=document.getElementById('term');
    t.scrollTop=(t.scrollHeight-t.clientHeight)/2;
    return JSON.stringify({scrollTop:t.scrollTop,max:t.scrollHeight-t.clientHeight})})()`));
  await sleep(600);
  console.log('btns412:', await ev(`(()=>{const u=document.getElementById('scrollup'),
    d=document.getElementById('scrolldown'),r=u.getBoundingClientRect(),
    inp=document.getElementById('promptwrap').getBoundingClientRect();
    return JSON.stringify({upHidden:u.classList.contains('hide'),
     downHidden:d.classList.contains('hide'),btnW:r.width,btnRight:innerWidth-r.right,
     btnBottomAboveInput:Math.round(inp.top-r.bottom),
     label:u.getAttribute('aria-label')})})()`));
  await shot('01-chat-btns-412.png');
  // timing: up to top (~1000ms)
  console.log('upMs:', await ev(`new Promise(res=>{const t=document.getElementById('term');
    const t0=performance.now();document.getElementById('scrollup').click();
    const iv=setInterval(()=>{if(t.scrollTop===0){clearInterval(iv);
     res(Math.round(performance.now()-t0))}},16)})`));
  await sleep(400);
  console.log('atTop:', await ev(`JSON.stringify({
    upHidden:document.getElementById('scrollup').classList.contains('hide'),
    downHidden:document.getElementById('scrolldown').classList.contains('hide')})`));
  // timing: down to bottom (~250ms)
  console.log('downMs:', await ev(`new Promise(res=>{const t=document.getElementById('term');
    const max=t.scrollHeight-t.clientHeight;const t0=performance.now();
    document.getElementById('scrolldown').click();
    const iv=setInterval(()=>{if(t.scrollTop>=max-1){clearInterval(iv);
     res(Math.round(performance.now()-t0))}},8)})`));
  await sleep(400);
  console.log('atBottom:', await ev(`JSON.stringify({
    upHidden:document.getElementById('scrollup').classList.contains('hide'),
    downHidden:document.getElementById('scrolldown').classList.contains('hide')})`));
  // 360px, middle again
  await metrics(360); await sleep(600);
  await ev(`(()=>{const t=document.getElementById('term');
    t.scrollTop=(t.scrollHeight-t.clientHeight)/2})()`);
  await sleep(600);
  console.log('btns360:', await ev(`(()=>{const u=document.getElementById('scrollup'),
    r=u.getBoundingClientRect();
    return JSON.stringify({overflow:document.documentElement.scrollWidth>innerWidth,
     btnRight:innerWidth-r.right,upHidden:u.classList.contains('hide')})})()`));
  await shot('02-chat-btns-360.png');
  // sessions panel
  await metrics(412); await sleep(400);
  await ev(`document.getElementById('sessb').click()`);
  await sleep(1500);
  console.log('sess:', await ev(`JSON.stringify({
    open:document.getElementById('sesspanel').classList.contains('open')})`));
  await shot('03-sessions-412.png');
  chrome.kill();
  console.log('SHOT328 DONE');
}
main().catch(e => { console.error(e); process.exit(1); });
