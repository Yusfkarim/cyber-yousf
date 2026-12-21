const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const OUT = '/data/muse-workspace/projects/opencode-linux-app/work/shots323/';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function main() {
  const chrome = spawn(CHROME, ['--no-sandbox', '--disable-gpu',
    '--hide-scrollbars', '--remote-debugging-port=19243',
    '--window-size=412,915', 'about:blank'], {stdio: 'ignore'});
  let wsUrl = null;
  for (let i = 0; i < 40 && !wsUrl; i++) {
    try {
      const r = await fetch('http://127.0.0.1:19243/json/list');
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
    {width: w, height: 915, deviceScaleFactor: 2, mobile: true,
     hasTouch: true});
  await call('Page.enable');
  await metrics(412);
  // Real Claude chat UI
  await call('Page.navigate', {url: 'http://127.0.0.1:14163/?lang=ku'});
  await sleep(4500);
  console.log('claude ui:', await ev(
    `JSON.stringify({v323:document.body.textContent.includes('v3.23'),
      sessb:!!document.getElementById('sessb')})`));
  await shot('01-claude-chat.png');
  await ev(`document.getElementById('sessb').click()`);
  await sleep(1800);
  console.log('sessions:', await ev(
    `JSON.stringify({open:document.getElementById('sesspanel').classList.contains('open'),
      rows:document.querySelectorAll('.sesscard').length,
      first:(document.querySelector('.sesstitle')||{}).textContent||''})`));
  await shot('02-sessions-claude.png');
  await ev(`document.getElementById('sesstab-oc').click()`);
  await sleep(1800);
  console.log('oc sessions:', await ev(
    `JSON.stringify({rows:document.querySelectorAll('.sesscard').length,
      first:(document.querySelector('.sesstitle')||{}).textContent||''})`));
  await shot('03-sessions-opencode.png');
  // Native layout mocks
  const mocks = [
    ['mock-header-ku.html', '04-header-ku-412.png', 412],
    ['mock-header-ku.html', '05-header-ku-360.png', 360],
    ['mock-header-ar.html', '06-header-ar-412.png', 412],
    ['mock-header-en.html', '07-header-en-412.png', 412],
    ['mock-prompt-claude.html', '08-prompt-claude.png', 412],
    ['mock-prompt-opencode.html', '09-prompt-opencode.png', 412],
    ['mock-access.html', '10-access.png', 412],
  ];
  for (const [file, name, w] of mocks) {
    await metrics(w);
    await call('Page.navigate',
      {url: 'file:///tmp/cyber323shot/' + file});
    await sleep(900);
    console.log(name, await ev(
      `JSON.stringify({sw:document.documentElement.scrollWidth,
        iw:window.innerWidth,
        overflow:document.documentElement.scrollWidth>window.innerWidth})`));
    await shot(name);
  }
  chrome.kill();
  console.log('ALL SHOTS DONE');
}
main().catch(e => { console.error(e); process.exit(1); });
