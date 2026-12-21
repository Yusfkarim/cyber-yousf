import pathlib, shutil, json
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/assets/autoaccept.js','build.sh']:
    shutil.copy(root/p, root/(p+'.bak-2.4'))
m=(root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="15"','android:versionCode="16"').replace('android:versionName="2.4"','android:versionName="2.5"')
(root/'app/AndroidManifest.xml').write_text(m)
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.4.apk','cyber-yusf-2.5.apk'))
extra={
"No providers found":"هیچ دابینکەرێک نەدۆزرایەوە","Search providers":"بەدوای دابینکەردا بگەڕێ","Search models":"بەدوای مۆدێڵدا بگەڕێ",
"Connect":"ببەستە","Connected":"بەستراوە","Disconnect":"پچڕاندن","API key":"کلیلی API","Enter API key":"کلیلی API بنووسە",
"Add provider":"دابینکەر زیاد بکە","Custom provider":"دابینکەری تایبەت","Provider":"دابینکەر","Model":"مۆدێل",
"Select a model":"مۆدێڵێک هەڵبژێرە","Choose model":"مۆدێڵ هەڵبژێرە","All models":"هەموو مۆدێڵەکان","Recent models":"مۆدێڵە دواییەکان",
"Favorite":"دڵخواز","Favorites":"دڵخوازەکان","Add to favorites":"زیاد بکە بۆ دڵخوازەکان","Remove from favorites":"لە دڵخوازەکان لاببە",
"New":"نوێ","Create":"دروست بکە","Create new session":"دانیشتنی نوێ دروست بکە","Open session":"دانیشتن بکەرەوە",
"Delete session":"دانیشتن بسڕەوە","Rename session":"ناوی دانیشتن بگۆڕە","Share session":"دانیشتن هاوبەش بکە",
"Archive":"ئەرشیف","Unarchive":"لە ئەرشیف دەربێنە","Duplicate":"دووبارە دروست بکە","Fork":"لق دروست بکە",
"Undo":"گەڕاندنەوە","Redo":"دووبارەکردنەوە","Revert":"بگەڕێوە","Restore":"گەڕاندنەوە","Checkpoint":"خاڵی پاشەکەوت",
"Thinking":"بیر دەکاتەوە","Thinking...":"بیر دەکاتەوە...","Working":"کار دەکات","Working...":"کار دەکات...",
"Running":"بەڕێوە دەچێت","Completed":"تەواو بوو","Failed":"سەرکەوتوو نەبوو","Cancelled":"هەڵوەشایەوە","Interrupted":"پچڕا",
"Tool":"ئامراز","Tools":"ئامرازەکان","Tool call":"بانگکردنی ئامراز","Read":"خوێندنەوە","Write":"نووسین","Edit file":"فایل دەستکاری بکە",
"Search files":"بەدوای فایلدا بگەڕێ","Find in files":"لە فایلەکاندا بدۆزەرەوە","List files":"لیستی فایلەکان",
"Run command":"فەرمان بەڕێوە ببە","Bash":"باش","Terminal output":"دەرچوونی تێرمیناڵ","Output":"دەرچوو","Input":"تێکردن",
"Diff":"جیاوازی","View diff":"جیاوازی ببینە","Accept":"قبووڵ بکە","Accept all":"هەمووی قبووڵ بکە","Reject all":"هەمووی ڕەت بکەرەوە",
"Added":"زیاد کرا","Removed":"لابران","Modified":"گۆڕدرا","Created":"دروست کرا","Deleted":"سڕایەوە",
"Lines":"دێڕەکان","Line":"دێڕ","Characters":"پیتەکان","Words":"وشەکان","Size":"قەبارە","Modified time":"کاتی گۆڕین",
"Settings saved":"ڕێکخستنەکان پاشەکەوت کران","Save changes":"گۆڕانکارییەکان پاشەکەوت بکە","Discard changes":"گۆڕانکارییەکان فڕێ بدە",
"Unsaved changes":"گۆڕانکاری پاشەکەوت نەکراو","Are you sure?":"دڵنیایت؟","Confirm":"پشتڕاست بکەرەوە","Continue":"بەردەوام بە",
"Go back":"بگەڕێوە","Go forward":"بڕۆ پێشەوە","Home":"ماڵەوە","Menu":"مینوو","More":"زیاتر","Less":"کەمتر",
"Show more":"زیاتر پیشان بدە","Show less":"کەمتر پیشان بدە","Expand":"گەورە بکە","Collapse":"بچووک بکە",
"Pin":"جێگیر بکە","Unpin":"جێگیرکردن لاببە","Sort":"ڕێک بخە","Filter":"پاڵێوەر","Clear":"پاک بکەرەوە","Clear all":"هەمووی پاک بکەرەوە",
"Select all":"هەمووی هەڵبژێرە","Deselect all":"هەڵبژاردنی هەموو لاببە","Selected":"هەڵبژێردراوە","None":"هیچ","All":"هەموو",
"Enable":"چالاک بکە","Disable":"ناچالاک بکە","Turn on":"چالاک بکە","Turn off":"بکوژێنەرەوە",
"Sound":"دەنگ","Volume":"بەرزی دەنگ","Mute":"بێدەنگ بکە","Play":"لێبدە","Pause":"بوەستێنە",
"Notification":"ئاگاداری","Notify me":"ئاگادارم بکەرەوە","When done":"کاتێک تەواو بوو","When error":"کاتێک هەڵە ڕوودەدات",
"Keyboard shortcuts":"کورتەڕێگاکانی کیبۆرد","Shortcut":"کورتەڕێگا","Press a key":"دوگمەیەک دابگرە","Record shortcut":"کورتەڕێگا تۆمار بکە",
"Reset to default":"بگەڕێوە بۆ بنەڕەتی","Reset all":"هەمووی ڕێکبخەرەوە","Restore defaults":"بنەڕەتییەکان بگەڕێنەرەوە",
"Display":"پیشاندان","Window":"پەنجەرە","Sidebar":"لایەنی","Panel":"پانێڵ","Layout":"ڕێکخستنی شێوە",
"Zoom in":"گەورە بکە","Zoom out":"بچووک بکە","Full screen":"شاشەی تەواو","Exit full screen":"لە شاشەی تەواو دەربچۆ",
"Open folder":"فۆڵدەر بکەرەوە","Open file":"فایل بکەرەوە","New file":"فایلی نوێ","New folder":"فۆڵدەری نوێ",
"Rename file":"ناوی فایل بگۆڕە","Delete file":"فایل بسڕەوە","Copy path":"ڕێڕەو لەبەر بگرەوە","Reveal in folder":"لە فۆڵدەر پیشان بدە",
"Directory":"فۆڵدەر","Folder":"فۆڵدەر","Path":"ڕێڕەو","Root":"ڕەگ","Parent":"باوان",
"Server":"سێرڤەر","Add server":"سێرڤەر زیاد بکە","Remove server":"سێرڤەر لاببە","Server URL":"ناونیشانی سێرڤەر",
"Port":"پۆرت","Host":"هۆست","Username":"ناوی بەکارهێنەر","Password":"وشەی نهێنی","Login":"چوونەژوورەوە","Logout":"چوونەدەرەوە",
"Connected to server":"بە سێرڤەر بەستراوە","Disconnected":"پچڕاوە","Reconnect":"دووبارە ببەستە","Connection failed":"پەیوەندی سەرکەوتوو نەبوو",
"Cannot connect to API":"ناتوانێت بە API ببەسترێت","Service temporarily unavailable":"خزمەتگوزارییەکە کاتی بەردەست نییە",
"Rate limit exceeded":"سنووری داواکاری تێپەڕیوە","Unauthorized":"ڕێگەپێدراو نییە","Forbidden":"قەدەغەیە","Not found":"نەدۆزرایەوە",
"Timeout":"کات تەواو بوو","Network error":"هەڵەی تۆڕ","Try again":"دووبارە هەوڵ بدە","Retry now":"ئێستا دووبارە هەوڵ بدە",
"Agent mode":"دۆخی ئەجێنت","Plan mode":"دۆخی پلان","Build mode":"دۆخی دروستکردن","Switch agent":"ئەجێنت بگۆڕە",
"Switch model":"مۆدێڵ بگۆڕە","Model settings":"ڕێکخستنەکانی مۆدێڵ","Temperature":"پلەی گەرمی","Max tokens":"زۆرترین تۆکن",
"Context window":"پەنجەرەی دەق","Reasoning":"بیرکردنەوە","Reasoning effort":"ئاستی بیرکردنەوە","Low":"نزم","Medium":"مامناوەند","High":"بەرز",
"Attach":"هاوپێچ بکە","Attachment":"هاوپێچ","Attachments":"هاوپێچەکان","Remove attachment":"هاوپێچ لاببە",
"Drop files here":"فایلەکان لێرە دابنێ","Paste image":"وێنە دابنێ","Screenshot":"وێنەی شاشە",
"Send message":"پەیام بنێرە","Stop generating":"دروستکردن بوەستێنە","Regenerate":"دووبارە دروست بکە","Edit message":"پەیام دەستکاری بکە",
"Copy message":"پەیام لەبەر بگرەوە","Copy code":"کۆد لەبەر بگرەوە","Code":"کۆد","Preview":"پێشبینین","Raw":"خاو",
"Markdown":"مارکداون","Plain text":"دەقی سادە","Wrap text":"دەق بپێچەرەوە","Line numbers":"ژمارەی دێڕەکان",
"Search in conversation":"لە گفتوگۆدا بگەڕێ","Conversation":"گفتوگۆ","Conversations":"گفتوگۆکان","Clear conversation":"گفتوگۆ پاک بکەرەوە",
"Export conversation":"گفتوگۆ هەناردە بکە","Import conversation":"گفتوگۆ هاوردە بکە",
"Permissions":"مۆڵەتەکان","Permission required":"مۆڵەت پێویستە","Grant permission":"مۆڵەت بدە","Deny permission":"مۆڵەت مەدە",
"Always":"هەمیشە","Once":"جارێک","Never":"هەرگیز","Ask":"بپرسە","Ask every time":"هەموو جارێک بپرسە",
"Auto-accept":"قبووڵکردنی خۆکار","Auto-approve":"پەسەندکردنی خۆکار","Manual":"دەستی","Automatic":"خۆکار",
"General settings":"ڕێکخستنە گشتییەکان","Advanced":"پێشکەوتوو","Advanced settings":"ڕێکخستنە پێشکەوتووەکان",
"Experimental":"تاقیکاری","Beta":"بێتا","Stable":"جێگیر","Latest":"دوایین","Current":"ئێستا",
"About":"دەربارە","About OpenCode":"دەربارەی OpenCode","Documentation":"بەڵگەنامە","Report issue":"کێشە ڕاپۆرت بکە",
"Feedback":"هەڵسەنگاندن","Support":"پشتیوانی","Privacy":"تایبەتمەندی","Terms":"مەرجەکان","License":"مۆڵەتنامە",
"Update available":"نوێکردنەوە بەردەستە","Download update":"نوێکردنەوە دابەزێنە","Install update":"نوێکردنەوە دامەزرێنە",
"Restart required":"ڕیستارت پێویستە","Restart now":"ئێستا ڕیستارت بکە","Later":"دواتر","Remind me later":"دواتر بیرم بخەرەوە",
"Today at":"ئەمڕۆ لە","Yesterday at":"دوێنێ لە","Last week":"هەفتەی ڕابردوو","Last month":"مانگی ڕابردوو",
"Seconds ago":"چرکە پێش ئێستا","Minutes ago":"خولەک پێش ئێستا","Hours ago":"کاتژمێر پێش ئێستا","Days ago":"ڕۆژ پێش ئێستا",
"Just now":"هەر ئێستا","second":"چرکە","seconds":"چرکە","minute":"خولەک","minutes":"خولەک","hour":"کاتژمێر","hours":"کاتژمێر",
"Day":"ڕۆژ","Days":"ڕۆژ","Week":"هەفتە","Month":"مانگ","Year":"ساڵ",
"January":"کانوونی دووەم","February":"شوبات","March":"ئازار","April":"نیسان","May":"ئایار","June":"حوزەیران",
"July":"تەمووز","August":"ئاب","September":"ئەیلوول","October":"تشرینی یەکەم","November":"تشرینی دووەم","December":"کانوونی یەکەم",
"Monday":"دووشەممە","Tuesday":"سێشەممە","Wednesday":"چوارشەممە","Thursday":"پێنجشەممە","Friday":"هەینی","Saturday":"شەممە","Sunday":"یەکشەممە",
"Add":"زیاد بکە","Remove":"لاببە","Create session":"دانیشتن دروست بکە","Close session":"دانیشتن دابخە",
"Session settings":"ڕێکخستنەکانی دانیشتن","Session title":"ناونیشانی دانیشتن","Untitled":"بێ ناونیشان","Untitled session":"دانیشتنی بێ ناونیشان",
"No sessions":"هیچ دانیشتنێک نییە","No results":"هیچ ئەنجامێک نییە","No files":"هیچ فایلێک نییە","Empty":"بەتاڵە",
"Search sessions":"بەدوای دانیشتندا بگەڕێ","Search settings":"بەدوای ڕێکخستندا بگەڕێ","Type to search":"بنووسە بۆ گەڕان",
"Command palette":"لیستی فەرمانەکان","Run":"بەڕێوە ببە","Execute":"جێبەجێ بکە","Kill":"بکوژە","Terminate":"کۆتایی پێ بهێنە",
"Process":"پرۆسە","Background":"پاشبنەما","Foreground":"پێشبنەما","Logs":"لۆگەکان","Log":"لۆگ","Debug":"چاککردنی هەڵە",
"Environment":"ژینگە","Variables":"گۆڕاوەکان","Environment variables":"گۆڕاوەکانی ژینگە","Add variable":"گۆڕاو زیاد بکە",
"Git":"گیت","Branch":"لق","Commit":"کۆمیت","Push":"پاڵ بنێ","Pull":"ڕابکێشە","Merge":"یەکبخە","Conflict":"ناکۆکی",
"Staged":"ئامادەکراو","Unstaged":"ئامادەنەکراو","Untracked":"شوێنپێهەڵنەگیراو","Changes not staged":"گۆڕانکاری ئامادەنەکراو",
"Open terminal":"تێرمیناڵ بکەرەوە","Close terminal":"تێرمیناڵ دابخە","New terminal":"تێرمیناڵی نوێ","Clear terminal":"تێرمیناڵ پاک بکەرەوە",
"Split":"دابەش بکە","Split right":"بە لای ڕاست دابەش بکە","Split down":"بە خوارەوە دابەش بکە",
"Tab":"تاب","Tabs":"تابەکان","Close tab":"تاب دابخە","New tab":"تابی نوێ","Next tab":"تابی دواتر","Previous tab":"تابی پێشوو",
"Editor":"دەستکاریکەر","Open editor":"دەستکاریکەر بکەرەوە","Save file":"فایل پاشەکەوت بکە","Save all":"هەمووی پاشەکەوت بکە",
"Find":"بدۆزەرەوە","Replace":"بگۆڕە","Find and replace":"بدۆزەرەوە و بگۆڕە","Replace all":"هەمووی بگۆڕە",
"Go to line":"بڕۆ بۆ دێڕ","Go to file":"بڕۆ بۆ فایل","Symbol":"هێما","Outline":"پوختە","Problems":"کێشەکان",
"Warnings":"ئاگادارییەکان","Errors":"هەڵەکان","Info":"زانیاری","Hint":"ئاماژە","Suggestion":"پێشنیار","Suggestions":"پێشنیارەکان",
"Accept suggestion":"پێشنیار قبووڵ بکە","Dismiss":"دابخە","Ignore":"گوێی پێ مەدە","Learn more":"زیاتر بزانە",
"Get started":"دەست پێ بکە","Welcome":"بەخێربێیت","Welcome to OpenCode":"بەخێربێیت بۆ OpenCode",
"Choose a folder":"فۆڵدەرێک هەڵبژێرە","Select folder":"فۆڵدەر هەڵبژێرە","Select file":"فایل هەڵبژێرە",
"Recent projects":"پڕۆژە دواییەکان","Open project":"پڕۆژە بکەرەوە","Close project":"پڕۆژە دابخە","Project settings":"ڕێکخستنەکانی پڕۆژە",
"Workspace settings":"ڕێکخستنەکانی شوێنی کار","User settings":"ڕێکخستنەکانی بەکارهێنەر",
"Theme settings":"ڕێکخستنەکانی ڕووکار","Choose theme":"ڕووکار هەڵبژێرە","Custom theme":"ڕووکاری تایبەت",
"Font family":"جۆری فۆنت","Font weight":"ئەستووری فۆنت","Line height":"بەرزی دێڕ","Tab size":"قەبارەی تاب",
"Word wrap":"پێچانی وشە","Minimap":"نەخشەی بچووک","Breadcrumbs":"ڕێڕەوی ناوەڕۆک","Status bar":"شریتی بارودۆخ",
"Activity bar":"شریتی چالاکی","Title bar":"شریتی ناونیشان","Menu bar":"شریتی مینوو","Toolbar":"شریتی ئامراز",
"Show sidebar":"لایەنی پیشان بدە","Hide sidebar":"لایەنی بشارەوە","Show panel":"پانێڵ پیشان بدە","Hide panel":"پانێڵ بشارەوە",
"Show status bar":"شریتی بارودۆخ پیشان بدە","Hide status bar":"شریتی بارودۆخ بشارەوە",
"Language settings":"ڕێکخستنەکانی زمان","Display language":"زمانی پیشاندان","Interface language":"زمانی ڕووکار",
"Right to left":"ڕاست بۆ چەپ","Left to right":"چەپ بۆ ڕاست","Direction":"ئاڕاستە",
"Accessibility":"دەستگەیشتن","Screen reader":"خوێنەری شاشە","High contrast":"جیاوازی بەرز","Reduce motion":"جووڵە کەم بکەرەوە",
"Privacy settings":"ڕێکخستنەکانی تایبەتمەندی","Telemetry":"کۆکردنەوەی زانیاری","Crash reports":"ڕاپۆرتی تێکچوون",
"Share usage data":"زانیاری بەکارهێنان هاوبەش بکە","Anonymous":"نەناسراو",
"Backup":"پاشەکەوتی یەدەگ","Restore backup":"یەدەگ بگەڕێنەرەوە","Export settings":"ڕێکخستنەکان هەناردە بکە","Import settings":"ڕێکخستنەکان هاوردە بکە",
"Sync":"هاوکات بکە","Sync settings":"ڕێکخستنەکان هاوکات بکە","Last synced":"دوایین هاوکاتکردن","Syncing":"هاوکات دەکرێت","Syncing...":"هاوکات دەکرێت...",
"Sign in to sync":"بچۆ ژوورەوە بۆ هاوکاتکردن","Account settings":"ڕێکخستنەکانی هەژمار","Manage account":"هەژمار بەڕێوە ببە",
"Upgrade":"بەرز بکەرەوە","Pro":"پرۆ","Premium":"پریمیەم","Subscription":"بەشداریکردن","Billing":"پارەدان","Plan settings":"ڕێکخستنەکانی پلان",
"Usage":"بەکارهێنان","Usage limit":"سنووری بەکارهێنان","Remaining":"ماوە","Used":"بەکارهاتوو","Total":"کۆی گشتی",
"Reset date":"بەرواری ڕێکخستنەوە","Renewal date":"بەرواری نوێکردنەوە","Expires":"بەسەر دەچێت","Expired":"بەسەرچووە",
"Valid":"دروستە","Invalid":"نادرستە","Invalid API key":"کلیلی API نادرستە","API key required":"کلیلی API پێویستە",
"Test connection":"پەیوەندی تاقی بکەرەوە","Connection successful":"پەیوەندی سەرکەوتوو بوو","Connection test failed":"تاقیکردنەوەی پەیوەندی سەرکەوتوو نەبوو",
"Base URL":"ناونیشانی بنەڕەتی","Endpoint":"خاڵی کۆتایی","Headers":"سەردێڕەکان","Add header":"سەردێڕ زیاد بکە",
"Request":"داواکاری","Response":"وەڵام","Status code":"کۆدی بارودۆخ","Duration":"ماوە","Latency":"دواکەوتن",
"Streaming":"ستریمکردن","Stream":"ستریم","Non-streaming":"بێ ستریم","Tool calling":"بانگکردنی ئامراز",
"Function calling":"بانگکردنی فەنکشن","JSON mode":"دۆخی JSON","Structured output":"دەرچووی ڕێکخراو",
"System prompt":"پڕۆمپتی سیستەم","User prompt":"پڕۆمپتی بەکارهێنەر","Prompt":"پڕۆمپت","Instructions":"ڕێنماییەکان",
"Memory":"بیرگە","Memories":"بیرگەکان","Add memory":"بیرگە زیاد بکە","Clear memory":"بیرگە پاک بکەرەوە",
"Knowledge":"زانیاری","Knowledge base":"بنکەی زانیاری","Documents":"بەڵگەنامەکان","Document":"بەڵگەنامە",
"Upload file":"فایل بار بکە","Upload files":"فایلەکان بار بکە","Download file":"فایل دابەزێنە","File size":"قەبارەی فایل",
"File type":"جۆری فایل","File name":"ناوی فایل","Last modified":"دوایین گۆڕین","Created at":"دروست کراوە لە",
"Owner":"خاوەن","Permissions settings":"ڕێکخستنەکانی مۆڵەت","Read only":"تەنها خوێندنەوە","Read and write":"خوێندنەوە و نووسین",
}
p=root/'app/assets/autoaccept.js'; s=p.read_text()
insert=',\n      '+',\n      '.join(json.dumps(k,ensure_ascii=False)+':'+json.dumps(v,ensure_ascii=False) for k,v in extra.items())+'\n    };'
anchor='    };\n    function skipNode'
assert anchor in s
s=s.replace(anchor, insert+'\n    function skipNode',1)
# translate attributes + phrases
old='''        nodes.forEach(function (node) {
          var t = node.nodeValue, key = t.trim();
          if (key && KU[key] && !skipNode(node)) node.nodeValue = t.replace(key, KU[key]);
        });
        document.querySelectorAll("[placeholder]").forEach(function (el) {
          var p = el.getAttribute("placeholder");
          if (p && KU[p.trim()]) el.setAttribute("placeholder", KU[p.trim()]);
        });'''
new='''        var phrases = Object.keys(KU).sort(function(a,b){return b.length-a.length;});
        nodes.forEach(function (node) {
          var t = node.nodeValue, key = t.trim();
          if (!key || skipNode(node)) return;
          if (KU[key]) { node.nodeValue = t.replace(key, KU[key]); return; }
          if (key.length <= 140) {
            var out = t;
            phrases.forEach(function (ph) {
              if (ph.length >= 4 && out.indexOf(ph) >= 0) out = out.split(ph).join(KU[ph]);
            });
            if (out !== t) node.nodeValue = out;
          }
        });
        document.querySelectorAll("[placeholder],[title],[aria-label]").forEach(function (el) {
          ["placeholder","title","aria-label"].forEach(function (attr) {
            var p = el.getAttribute(attr);
            if (p && KU[p.trim()]) el.setAttribute(attr, KU[p.trim()]);
          });
        });
        document.documentElement.setAttribute("lang", "ckb");'''
assert old in s; s=s.replace(old,new)
s=s.replace('window.__cyberV16','window.__cyberV25').replace('return "cyber-v17-on"','return "cyber-v25-on"')
p.write_text(s)
print('patched 2.5 dictionary',len(extra))
