/* Cyber Yousf 3.33: copy-button functional test + screenshots.
   Runs on the Fly build host: serves app/assets/claude-chat.py,
   drives headless Chrome at 412px, stubs the native CyberCopy
   bridge to capture exactly what would land on the clipboard. */
const {spawn} = require('child_process');
const fs = require('fs');
const CHROME = '/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell';
const ROOT = '/data/muse-workspace/projects/opencode-linux-app';
const OUT = ROOT + '/work/shots333/';
fs.mkdirSync(OUT, {recursive: true});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fails = [];
const evidence = {};
function chk(name, cond, extra) {
  console.log((cond ? 'PASS' : 'FAIL'), name, extra || '');
  if (!cond) fails.push(name);
}
async function main() {
  const srv = spawn('python3', ['app/assets/claude-chat.py'],
    {cwd: ROOT, env: {...process.env, CYBER_CHAT_PORT: '14170'},
     stdio: 'ignore'});
  const chrome = spawn(CHROME, ['--no-sandbox', '--disable-gpu',
    '--hide-scrollbars', '--remote-debugging-port=19250',
    '--window-size=412,915', 'about:blank'], {stdio: 'ignore'});
  let wsUrl = null;
  for (let i = 0; i < 40 && !wsUrl; i++) {
    try {
      const r = await fetch('http://127.0.0.1:19250/json/list');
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
      console.log('EVAL ERR',
        JSON.stringify(r.result.exceptionDetails).slice(0, 500));
    return r.result && r.result.result && r.result.result.value;
  };
  const shot = async name => {
    const r = await call('Page.captureScreenshot', {format: 'png'});
    fs.writeFileSync(OUT + name, Buffer.from(r.result.data, 'base64'));
    console.log('shot', name);
  };
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',
    {width: 412, height: 915, deviceScaleFactor: 2, mobile: true,
     hasTouch: true});
  await sleep(2500);

  /* ---- ku: history answer, exact copy, label + feedback ---- */
  await call('Page.navigate', {url: 'http://127.0.0.1:14170/?lang=ku'});
  await sleep(4000);
  const ANSWER = 'سڵاو! ئەمە **وەڵامەکە**یە.\nهێڵی دووەم لەگەڵ `code`.\n\n```\nline1\nline2\n```\nکۆتایی ✓';
  await ev(`(()=>{renderHist([{role:'user',text:'پرسیارەکەم'},
    {role:'assistant',text:${JSON.stringify(ANSWER)}}])})()`);
  await sleep(600);
  await shot('00-copy-ku-412.png');
  let r = await ev(`(()=>{window.__copied=null;
    window.CyberCopy={copy:t=>{window.__copied=t}};
    renderHist([{role:'user',text:'پرسیارەکەم'},
      {role:'assistant',text:${JSON.stringify(ANSWER)}}]);
    const btns=document.querySelectorAll('.copybtn');
    const b=btns[0];
    const out={btns:btns.length,
      label:b?b.textContent.trim():'',
      hasSvg:!!(b&&b.querySelector('svg')),
      underAnswer:!!(b&&b.closest('.copyrow')&&
        b.closest('.copyrow').previousElementSibling&&
        b.closest('.copyrow').previousElementSibling.classList
          .contains('asst')),
      scrollBtns:!!document.getElementById('scrollbtns')};
    if(b)b.click();
    out.copied=window.__copied;
    out.labelAfter=b?b.textContent.trim():'';
    return JSON.stringify(out)})()`);
  let j = JSON.parse(r);
  evidence.kuHistory = j;
  chk('ku history: one copy button', j.btns === 1, JSON.stringify(j.btns));
  chk('ku history: SVG icon', j.hasSvg === true);
  chk('ku history: button under answer', j.underAnswer === true);
  chk('ku label', j.label === 'کۆپیکردنی وەڵام', j.label);
  chk('ku copied text == exact answer only', j.copied === ANSWER);
  chk('ku copied feedback label', j.labelAfter === 'کۆپی کرا ✓',
      j.labelAfter);
  chk('scroll buttons still present', j.scrollBtns === true);
  await sleep(500);
  await shot('01-copy-ku-412.png');
  await sleep(1800);
  r = await ev(`document.querySelector('.copybtn').textContent.trim()`);
  chk('ku label reverts after feedback', r === 'کۆپیکردنی وەڵام', r);

  /* ---- streaming: think + delta + tool + delta ---- */
  const PART1 = 'یەکەم بەش پێش ئامرازەکە.';
  const PART2 = 'وەڵامی کۆتایی:\nهەموو شتێک **تەواو** بوو ✓';
  const THINK = 'SECRET-THINKING-TEXT';
  const TOOLIN = 'SECRET-TOOL-INPUT';
  r = await ev(`(async()=>{window.__copied=null;
    const nd=[{t:'think',text:${JSON.stringify(THINK)}},
      {t:'delta',text:${JSON.stringify(PART1)}},
      {t:'tool',id:'t1',name:'Bash',
       input:JSON.stringify({command:${JSON.stringify(TOOLIN)}})},
      {t:'tool_result',id:'t1',text:'tool output here',is_error:false},
      {t:'delta',text:${JSON.stringify(PART2)}}]
      .map(o=>JSON.stringify(o)).join('\\n')+'\\n';
    const orig=window.fetch;
    window.fetch=(u,o)=>String(u).includes('/send')
      ? Promise.resolve(new Response(nd,
          {headers:{'Content-Type':'application/x-ndjson'}}))
      : orig(u,o);
    chat.innerHTML='';
    inp.value='تاقیکردنەوە';
    await go();
    window.fetch=orig;
    const btns=[...document.querySelectorAll('.copybtn')];
    const out={btns:btns.length,busy:busy,
      thinkShown:document.body.textContent.includes(
        ${JSON.stringify(THINK)})};
    if(btns[1]){btns[1].click();out.copiedLast=window.__copied}
    if(btns[0]){btns[0].click();out.copiedFirst=window.__copied}
    return JSON.stringify(out)})()`);
  j = JSON.parse(r);
  evidence.streaming = j;
  chk('streaming: two segment copy buttons', j.btns === 2,
      JSON.stringify(j.btns));
  chk('streaming: turn finished (not busy)', j.busy === false);
  chk('streaming: last copy == final answer only',
      j.copiedLast === PART2, JSON.stringify(j.copiedLast));
  chk('streaming: first copy == first segment only',
      j.copiedFirst === PART1, JSON.stringify(j.copiedFirst));
  chk('thinking excluded from copies',
      !(j.copiedLast || '').includes(THINK) &&
      !(j.copiedFirst || '').includes(THINK));
  chk('tool input excluded from copies',
      !(j.copiedLast || '').includes(TOOLIN) &&
      !(j.copiedFirst || '').includes(TOOLIN));
  await sleep(500);
  await shot('02-copy-streaming-412.png');

  /* ---- ar + en labels ---- */
  for (const [lang, label, done] of [
      ['ar', 'نسخ الرد', 'تم النسخ ✓'],
      ['en', 'Copy answer', 'Copied ✓']]) {
    await call('Page.navigate',
      {url: 'http://127.0.0.1:14170/?lang=' + lang});
    await sleep(3500);
    r = await ev(`(()=>{window.__copied=null;
      window.CyberCopy={copy:t=>{window.__copied=t}};
      renderHist([{role:'assistant',text:'Answer text'}]);
      const b=document.querySelector('.copybtn');
      const out={label:b?b.textContent.trim():''};
      if(b)b.click();
      out.copied=window.__copied;
      out.labelAfter=b?b.textContent.trim():'';
      return JSON.stringify(out)})()`);
    j = JSON.parse(r);
    evidence[lang] = j;
    chk(lang + ' label', j.label === label, j.label);
    chk(lang + ' copied exact', j.copied === 'Answer text');
    chk(lang + ' copied feedback', j.labelAfter === done, j.labelAfter);
  }

  console.log('EVIDENCE', JSON.stringify(evidence));
  console.log('FAILS:', JSON.stringify(fails));
  chrome.kill(); srv.kill();
  console.log('SHOT333 DONE');
  process.exit(fails.length ? 1 : 0);
}
main().catch(e => { console.error(e); process.exit(1); });
