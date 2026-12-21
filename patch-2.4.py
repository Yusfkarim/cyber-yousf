import pathlib, shutil
root=pathlib.Path('/data/muse-workspace/projects/opencode-linux-app')
for p in ['app/AndroidManifest.xml','app/src/com/yusf/opencodelinux/MainActivity.java','build.sh']:
    shutil.copy(root/p, root/(p+'.bak-2.3'))
m=(root/'app/AndroidManifest.xml').read_text().replace('android:versionCode="14"','android:versionCode="15"').replace('android:versionName="2.3"','android:versionName="2.4"')
(root/'app/AndroidManifest.xml').write_text(m)
(root/'build.sh').write_text((root/'build.sh').read_text().replace('cyber-yusf-2.3.apk','cyber-yusf-2.4.apk'))
p=root/'app/src/com/yusf/opencodelinux/MainActivity.java'; s=p.read_text()
colors={
'C_BG = Color.rgb(9, 12, 10)':'C_BG = Color.rgb(14, 8, 3)',
'C_CARD = Color.rgb(18, 23, 20)':'C_CARD = Color.rgb(38, 22, 8)',
'C_INPUT = Color.rgb(13, 17, 15)':'C_INPUT = Color.rgb(26, 15, 5)',
'C_SECONDARY = Color.rgb(28, 36, 31)':'C_SECONDARY = Color.rgb(56, 32, 10)',
'C_BORDER = Color.rgb(38, 48, 42)':'C_BORDER = Color.rgb(150, 84, 18)',
'C_GREEN = Color.rgb(46, 204, 113)':'C_GREEN = Color.rgb(255, 138, 0)',
'C_ACCENT = Color.rgb(110, 231, 160)':'C_ACCENT = Color.rgb(255, 193, 7)',
'C_TEXT = Color.rgb(240, 246, 241)':'C_TEXT = Color.rgb(255, 244, 224)',
'C_MUTED = Color.rgb(160, 175, 166)':'C_MUTED = Color.rgb(216, 178, 128)',
'C_ON_GREEN = Color.rgb(6, 20, 12)':'C_ON_GREEN = Color.rgb(42, 20, 0)',
}
for a,b in colors.items():
    assert a in s,a; s=s.replace(a,b)
# 3D gradient roundedBg
old='''    private GradientDrawable roundedBg(int fill, int stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (stroke != 0) g.setStroke(Math.max(1, dp(1)), stroke);
        return g;
    }'''
new='''    private int shade(int color, float f) {
        return Color.rgb(Math.min(255, Math.round(Color.red(color) * f)),
                Math.min(255, Math.round(Color.green(color) * f)),
                Math.min(255, Math.round(Color.blue(color) * f)));
    }

    private GradientDrawable roundedBg(int fill, int stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{shade(fill, 1.45f), fill, shade(fill, 0.62f)});
        g.setCornerRadius(dp(radiusDp));
        g.setStroke(Math.max(1, dp(1)), stroke != 0 ? stroke : shade(fill, 1.7f));
        return g;
    }'''
assert old in s; s=s.replace(old,new)
# smaller header
s=s.replace('header.setPadding(dp(16), dp(14), dp(16), dp(2));','header.setPadding(dp(14), dp(6), dp(14), dp(0));')
s=s.replace('appTitle.setTextSize(21);','appTitle.setTextSize(16);')
s=s.replace('liveDot.setTextSize(13);','liveDot.setTextSize(10);')
s=s.replace('0, dp(44), 1f','0, dp(36), 1f')
s=s.replace('barLp.setMargins(dp(12), dp(8), dp(12), dp(2));','barLp.setMargins(dp(10), dp(4), dp(10), dp(0));')
s=s.replace('bar.setPadding(dp(6), dp(6), dp(6), dp(6));','bar.setPadding(dp(5), dp(5), dp(5), dp(5)); bar.setElevation(dp(8));')
s=s.replace('statusView.setTextSize(12.5f);','statusView.setTextSize(11);')
s=s.replace('statusView.setPadding(dp(16), dp(2), dp(16), dp(8));','statusView.setPadding(dp(12), dp(1), dp(12), dp(4));')
# elevation on buttons
s=s.replace('''        b.setOnClickListener(l);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, dp(36), 1f);''','''        b.setOnClickListener(l);
        b.setElevation(dp(6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, dp(36), 1f);''')
s=s.replace('''        b.setOnClickListener(l);
        return b;
    }

    private Button styledButton''','''        b.setOnClickListener(l);
        b.setElevation(dp(7));
        return b;
    }

    private Button styledButton''')
# root gradient background via rounded? set solid warm + header title gold
s=s.replace('appTitle.setTextColor(C_TEXT);','appTitle.setTextColor(C_ACCENT);')
p.write_text(s)
print('patched 2.4 orange golden 3d')
