import re,shutil
ROOT="/data/muse-workspace/projects/opencode-linux-app"
MAIN=ROOT+"/app/src/com/yusf/opencodelinux/MainActivity.java"
shutil.copy2(MAIN,MAIN+".bak-2.2-jarvisui")
src=open(MAIN,encoding="utf-8").read()
def esc(s): return "".join(c if ord(c)<128 else "\\u%04x"%ord(c) for c in s)
# subtitle remove Jarvis
old='accessSub.setText("MAC  \\u2022  \\u06a9\\u0644\\u06cc\\u0644\\u06d5\\u06a9\\u0627\\u0646\\u06cc Jarvis  \\u2022  \\u0645\\u06c6\\u06b5\\u06d5\\u062a\\u06d5\\u06a9\\u0627\\u0646");'
assert old in src, "subtitle"
src=src.replace(old, esc('accessSub.setText("MAC  \\u2022  مۆڵەتەکان");'))
# remove Jarvis card block
pat=r"        // ---- Jarvis keys card.*?        refreshJarvisKeysUi\(\);\n\n"
src2,n=re.subn(pat,"",src,count=1,flags=re.S)
assert n==1, "jarvis card %d"%n
src=src2
# header: title row + pill container
old_bar='''        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(C_BG);
        bar.setPadding(dp(8), dp(10), dp(8), dp(4));'''
new_bar=esc('''        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(14), dp(16), dp(2));
        TextView appTitle = new TextView(this);
        appTitle.setText("Cyber Yusf");
        appTitle.setTextColor(C_TEXT);
        appTitle.setTextSize(21);
        appTitle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        appTitle.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(appTitle);
        TextView liveDot = new TextView(this);
        liveDot.setText("\\u25cf");
        liveDot.setTextColor(C_GREEN);
        liveDot.setTextSize(13);
        header.addView(liveDot);
        root.addView(header);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackground(roundedBg(C_CARD, C_BORDER, 20));
        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        barLp.setMargins(dp(12), dp(8), dp(12), dp(2));
        bar.setLayoutParams(barLp);
        bar.setPadding(dp(6), dp(6), dp(6), dp(6));''')
assert old_bar in src,"bar"
src=src.replace(old_bar,new_bar)
open(MAIN,"w",encoding="utf-8").write(src)
print("patched ok, jarvisCard refs:",src.count("jarvisCard"))
