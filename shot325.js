const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const OUT = '/data/muse-workspace/projects/opencode-linux-app/work/shots325/';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function main() {
  const chrome = spawn(CHROME, ['--no-sandbox', '--disable-gpu',
    '--hide-scrollbars', '--remote-debugging-port=19245',
    '--window-size=412,915', 'about:blank'], {stdio: 'ignore'});
  let wsUrl = null;
  for (let i = 0; i < 40 && !wsUrl; i++) {
    try {
      const r = await fetch('http://127.0.0.1:19245/json/list');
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
  await call('Page.navigate', {url: 'http://127.0.0.1:14165/?lang=ku'});
  await sleep(5000);
  console.log('top412:', await ev(
    `JSON.stringify({v325:document.body.textContent.includes('v3.25'),
      hdrH:document.querySelector('.hdr').offsetHeight,
      model:document.getElementById('hdr-model').textContent,
      overflow:document.documentElement.scrollWidth>window.innerWidth,
      provb:!!document.getElementById('provb')})`));
  await shot('01-top-412.png'); await ev(`document.getElementById('modelbtn').click()`); await sleep(2500); console.log('picker:', await ev(`JSON.stringify({open:document.getElementById('modelpanel').classList.contains('open'),rows:document.querySelectorAll('.mrow').length,groups:document.querySelectorAll('.mgroup').length,sel:document.querySelectorAll('.mrow.sel').length})`)); await shot('09-model-picker-412.png'); await ev(`document.getElementById('modelclose').click()`);
  await call('Page.navigate', {url: 'http://127.0.0.1:14165/?providers=1&lang=ku'}); await sleep(3500);
  await sleep(2000);
  console.log('providers:', await ev(
    `JSON.stringify({open:document.getElementById('provpanel').classList.contains('open'),
      cards:document.querySelectorAll('.provcard').length,
      ticks:document.querySelectorAll('.st.ok').length,
      crosses:document.querySelectorAll('.st.bad').length})`));
  await shot('02-providers-412.png');
  await call('Page.navigate', {url: 'http://127.0.0.1:14165/?lang=ku'}); await sleep(3500); await ev(`document.getElementById('sessb').click()`); await sleep(1500); await shot('04-sessions-412.png'); await ev(`document.getElementById('sessclose').click()`);
  await metrics(360);
  await sleep(1200);
  console.log('top360:', await ev(
    `JSON.stringify({overflow:document.documentElement.scrollWidth>window.innerWidth,
      hdrH:document.querySelector('.hdr').offsetHeight})`));
  await shot('03-top-360.png');
  chrome.kill();
  console.log('ALL SHOTS DONE');
}
main().catch(e => { console.error(e); process.exit(1); });
