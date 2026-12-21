import pathlib, shutil
P = pathlib.Path("/data/muse-workspace/projects/opencode-linux-app")
chat = P / "app/assets/claude-chat.py"
s = chat.read_text(encoding="utf-8")

def rep(old, new):
    global s
    assert old in s, "missing: " + old[:80]
    s = s.replace(old, new, 1)

rep('print("claude-chat 3.18 on', 'print("claude-chat 3.19 on')

# compact slash button in Ctrl/arrows row + compact scrollable overlay CSS
rep("#ctl #ctrlb{width:60px;border-radius:999px;font-size:13px;font-weight:700}",
    "#ctl #ctrlb{width:60px;border-radius:999px;font-size:13px;font-weight:700}\n"
    "#ctl #slashb{color:#e8a184;border-color:rgba(217,119,87,.45);font-weight:700}\n"
    "#slashmenu{position:fixed;left:12px;right:12px;bottom:118px;z-index:25;display:none;\n"
    " max-height:46vh;overflow-y:auto;-webkit-overflow-scrolling:touch;touch-action:pan-y;\n"
    " background:#141414;border:1px solid #333;border-radius:14px;padding:6px;\n"
    " box-shadow:0 10px 34px rgba(0,0,0,.6)}\n"
    "#slashmenu.open{display:block}\n"
    ".slashitem{display:flex;align-items:baseline;gap:10px;width:100%;text-align:left;\n"
    " background:transparent;border:0;border-bottom:1px solid #222;border-radius:8px;\n"
    " padding:9px 10px;cursor:pointer;font-family:inherit}\n"
    ".slashitem:active{background:#2a1c16}\n"
    ".slashitem .cmd{flex:none;direction:ltr;color:#e8a184;font-size:15.5px;font-weight:700}\n"
    ".slashitem .desc{color:#9a9a9a;font-size:13.5px;line-height:1.5}")

rep('<button id="rightb" title="right">\u2192</button></div>',
    '<button id="rightb" title="right">\u2192</button>'
    '<button id="slashb" title="Commands /">/</button></div>\n'
    '<div id="slashmenu"></div>')

# menu JS + local handling for /help /clear /model, others insert/run
rep("let ctrlOn=false;const ctrlb=document.getElementById('ctrlb');",
    """const SLASH=[['/help','Show commands',1],['/clear','New conversation',1],
['/model','Choose model',1],['/compact','Compact conversation'],
['/cost','Token cost and usage'],['/status','Session status'],
['/context','Context usage'],['/usage','Plan usage limits'],
['/init','Create CLAUDE.md'],['/memory','Edit memory files'],
['/config','Settings'],['/permissions','Tool permissions'],
['/agents','Subagents'],['/mcp','MCP servers'],['/hooks','Hooks'],
['/todos','Todo list'],['/review','Review code changes'],
['/doctor','Check installation'],['/resume','Resume a conversation'],
['/rewind','Rewind conversation'],['/export','Export conversation'],
['/add-dir','Add a working directory',2],['/ide','IDE integration'],
['/vim','Vim mode'],['/output-style','Output style'],
['/statusline','Status line'],['/terminal-setup','Terminal keys'],
['/bug','Report a bug'],['/release-notes','Release notes'],
['/login','Sign in'],['/logout','Sign out'],['/upgrade','Upgrade plan'],
['/privacy-settings','Privacy settings'],['/install-github-app','GitHub app']];
const slashmenu=document.getElementById('slashmenu');
SLASH.forEach(c=>{const b=document.createElement('button');
 b.className='slashitem';
 b.innerHTML='<span class="cmd">'+esc(c[0])+'</span><span class="desc">'+
  esc(c[1])+'</span>';
 b.onclick=()=>{slashmenu.classList.remove('open');
  if(c[2]===2){inp.value=c[0]+' ';inp.dispatchEvent(new Event('input'));
   inp.focus();return}
  inp.value=c[0];go()};
 slashmenu.appendChild(b)});
document.getElementById('slashb').onclick=e=>{e.stopPropagation();
 slashmenu.classList.toggle('open');slashmenu.scrollTop=0};
document.addEventListener('click',e=>{
 if(!slashmenu.contains(e.target))slashmenu.classList.remove('open')});
let ctrlOn=false;const ctrlb=document.getElementById('ctrlb');""")

rep("""async function go(){const text=inp.value.trim();if(!text||busy)return;
 setBusy(true);""",
    """async function go(){const text=inp.value.trim();if(!text||busy)return;
 if(text==='/help'){inp.value='';inp.style.height='auto';
  line('sys','\\u273b',SLASH.map(c=>c[0]+' \\u2014 '+c[1]).join('\\n'));
  return}
 if(text==='/clear'){inp.value='';inp.style.height='auto';
  document.getElementById('newb').click();return}
 if(text==='/model'){inp.value='';inp.style.height='auto';
  term.scrollTo({top:0,behavior:'smooth'});
  document.getElementById('modelsel').focus();return}
 setBusy(true);""")

assert "slashmenu" in s and "slashb" in s and "stopbar" not in s
shutil.copy(chat, str(chat) + ".bak-3.19-premenu")
chat.write_text(s, encoding="utf-8")
print("menu patch ok", len(s.encode()))
