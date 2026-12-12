package com.pipa.customisation;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.view.animation.DecelerateInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Method;
import java.util.concurrent.TimeUnit;

public class MainActivity extends Activity {
    private static final String KEY_PHOTOS = "pipa_spoof_photos";
    private static final String KEY_SOC = "pipa_spoof_soc";
    private static final String KEY_DEVICE = "pipa_spoof_device";
    private static final String KEY_SECURE = "pipa_disable_secure";
    private static final String KEY_THERMAL = "pipa_thermal_profile";
    private static final String KEY_BYPASS_CHG = "pipa_bypass_charging";

    private static final String[] MODEL_LABELS = new String[] {
            "Off (Stock Xiaomi Pad 6 • pipa)",
            "Xiaomi Pad 7 Ultra (25032RP42C • yudi)",
            "Xiaomi 15 Ultra (24129PN74G • xuanyuan)",
            "ASUS ROG Phone 9 (ASUS_AI2501 • 120/144fps)",
            "RedMagic 10 Pro (NX789J • Gaming)"
    };

    private static final String[] REFRESH_LABELS = new String[] {
            "Auto Smart VRR (up to 144 Hz)",
            "60 Hz (Battery Saver)",
            "90 Hz (Balanced)",
            "120 Hz (Smooth)",
            "144 Hz (Maximum Fluidity)"
    };
    private static final int[] REFRESH_HZ = new int[] { 144, 60, 90, 120, 144 };

    private static final String[] THERMAL_LABELS = new String[] {
            "Stock Auto (MiThermal Default • 10)",
            "Balanced & Cool (Scenario 0)",
            "Balanced Gaming (MGAME • 19)",
            "Max Performance Boost (Unlock • 25)"
    };
    private static final int[] THERMAL_SCONFIG = new int[] { 10, 0, 19, 25 };

    private boolean isDark;
    private int bgPage, bgCard, textPrimary, textSecondary, accent, accentBg, dividerColor, switchOff, greenText, greenBg;
    private HyperSwitch forceResizeSwitch;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        int nightMode = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        isDark = (nightMode == Configuration.UI_MODE_NIGHT_YES);

        // Authentic HyperOS 3 Day/Night palette
        bgPage        = isDark ? Color.parseColor("#000000") : Color.parseColor("#F7F7F7");
        bgCard        = isDark ? Color.parseColor("#1C1C1E") : Color.parseColor("#FFFFFF");
        textPrimary   = isDark ? Color.parseColor("#F5F5F7") : Color.parseColor("#19191B");
        textSecondary = isDark ? Color.parseColor("#8E8E93") : Color.parseColor("#757A84");
        accent        = Color.parseColor("#0D84FF");
        accentBg      = isDark ? Color.parseColor("#162B45") : Color.parseColor("#EBF4FF");
        dividerColor  = isDark ? Color.parseColor("#2C2C2E") : Color.parseColor("#EFEFF3");
        switchOff     = isDark ? Color.parseColor("#3A3A3C") : Color.parseColor("#DCDCE0");
        greenText     = isDark ? Color.parseColor("#30D158") : Color.parseColor("#1D9A52");
        greenBg       = isDark ? Color.parseColor("#123321") : Color.parseColor("#E8F8EE");

        Window w = getWindow();
        if (w != null) {
            w.setStatusBarColor(bgPage);
            w.setNavigationBarColor(bgPage);
            View decor = w.getDecorView();
            int flags = decor.getSystemUiVisibility();
            if (!isDark) {
                flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            } else {
                flags &= ~(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
            }
            decor.setSystemUiVisibility(flags);
        }

        // Root non-scrolling container: [Top Bar] + [ScrollView]
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(bgPage);

        // Top Bar (fixed cleanly above ScrollView — never clips content!)
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setPadding(dp(12), dp(12), dp(20), dp(10));
        topBar.setBackgroundColor(bgPage);

        BackArrowView backBtn = new BackArrowView(this, textPrimary);
        int btnSize = dp(44);
        LinearLayout.LayoutParams backLp = new LinearLayout.LayoutParams(btnSize, btnSize);
        backBtn.setLayoutParams(backLp);
        backBtn.setBackground(makeCircularRipple());
        backBtn.setContentDescription("Back");
        backBtn.setOnClickListener(v -> finish());
        topBar.addView(backBtn);

        TextView topTitle = new TextView(this);
        topTitle.setText(R.string.settings_menu_title);
        topTitle.setTextColor(textPrimary);
        topTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f);
        topTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        topTitle.setPadding(dp(8), 0, 0, 0);
        topBar.addView(topTitle);

        page.addView(topBar, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        // Scrollable Body
        ScrollView scroll = new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(true);
        scroll.setOverScrollMode(View.OVER_SCROLL_ALWAYS);
        scroll.setClipToPadding(false);

        FrameLayout centerWrap = new FrameLayout(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        int hPad = dp(20);
        content.setPadding(hPad, dp(6), hPad, dp(24));

        // Hero Banner Card
        LinearLayout hero = makeCard();
        hero.setPadding(dp(20), dp(18), dp(20), dp(18));

        String zuiVer = getSysProp("ro.com.zui.version");
        TextView badge = new TextView(this);
        if (!zuiVer.isEmpty()) {
            badge.setText("ZUI " + zuiVer.split("\\.")[0] + " \u2022 XIAOMI PAD 6 (PIPA)");
        } else {
            badge.setText(R.string.header_badge);
        }
        badge.setTextColor(accent);
        badge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
        badge.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        badge.setPadding(dp(10), dp(4), dp(10), dp(4));
        GradientDrawable badgeBg = new GradientDrawable();
        badgeBg.setCornerRadius(dp(99));
        badgeBg.setColor(accentBg);
        badge.setBackground(badgeBg);
        LinearLayout.LayoutParams badgeLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        badgeLp.bottomMargin = dp(10);
        hero.addView(badge, badgeLp);

        TextView heroTitle = new TextView(this);
        heroTitle.setText(R.string.settings_menu_title);
        heroTitle.setTextColor(textPrimary);
        heroTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 24f);
        heroTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        hero.addView(heroTitle);

        TextView heroSub = new TextView(this);
        String osLabel = !zuiVer.isEmpty()
                ? ("ZUI " + zuiVer + " \u2022 Android " + Build.VERSION.RELEASE + " (SDK " + Build.VERSION.SDK_INT + ")")
                : getString(R.string.header_subtitle);
        heroSub.setText(osLabel + " \u2022 SoC: " + Build.SOC_MODEL + " \u2022 Kernel: " + System.getProperty("os.version"));
        heroSub.setTextColor(textSecondary);
        heroSub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        heroSub.setPadding(0, dp(4), 0, 0);
        hero.addView(heroSub);

        TextView heroAuthor = new TextView(this);
        heroAuthor.setText(R.string.header_creator);
        heroAuthor.setTextColor(accent);
        heroAuthor.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        heroAuthor.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        heroAuthor.setPadding(0, dp(6), 0, 0);
        hero.addView(heroAuthor);
        content.addView(hero);

        // Section: Device & App Spoofing
        content.addView(makeSectionHeader(getString(R.string.cat_spoofing)));
        LinearLayout spoofCard = makeCard();

        spoofCard.addView(makeSwitchRow(
                getString(R.string.spoof_photos_title),
                getString(R.string.spoof_photos_summary),
                getGlobalInt(KEY_PHOTOS, 1) == 1,
                checked -> setGlobalInt(KEY_PHOTOS, checked ? 1 : 0)
        ));
        spoofCard.addView(makeDivider());

        spoofCard.addView(makeSwitchRow(
                getString(R.string.spoof_soc_title),
                getString(R.string.spoof_soc_summary),
                getGlobalInt(KEY_SOC, 0) == 1,
                checked -> setGlobalInt(KEY_SOC, checked ? 1 : 0)
        ));
        spoofCard.addView(makeDivider());

        // Modal Flagship Device Selector Row (replaces Spinner cleanly!)
        final int[] curModelIdx = new int[] { clampIdx(getGlobalInt(KEY_DEVICE, 0), MODEL_LABELS.length) };
        LinearLayout modelRow = makeSelectorRow(
                getString(R.string.spoof_device_title),
                MODEL_LABELS,
                curModelIdx,
                selectedIdx -> {
                    setGlobalInt(KEY_DEVICE, selectedIdx);
                    Toast.makeText(MainActivity.this, "Saved. Reopen target app to apply.", Toast.LENGTH_SHORT).show();
                }
        );
        spoofCard.addView(modelRow);

        spoofCard.addView(makeActionFooterButton(getString(R.string.btn_force_stop_photos), v -> restartGooglePhotos()));
        content.addView(spoofCard);

        // Section: Display, Audio & Multitasking
        content.addView(makeSectionHeader(getString(R.string.cat_display)));
        LinearLayout dispCard = makeCard();

        final int[] curHzIdx = new int[] { detectRefreshIndex() };
        dispCard.addView(makeSelectorRow(
                getString(R.string.refresh_rate_title),
                REFRESH_LABELS,
                curHzIdx,
                this::applyRefreshRate
        ));
        dispCard.addView(makeDivider());

        dispCard.addView(makeStatusRow(
                getString(R.string.dolby_title),
                getString(R.string.dolby_summary),
                getString(R.string.status_active),
                true
        ));
        dispCard.addView(makeDivider());

        dispCard.addView(makeStatusRow(
                getString(R.string.freeform_title),
                getString(R.string.freeform_summary),
                getString(R.string.status_active),
                true
        ));
        dispCard.addView(makeDivider());

        dispCard.addView(makeSwitchRow(
                getString(R.string.force_resize_title),
                getString(R.string.force_resize_summary),
                isForceResizableOn(),
                this::toggleForceResizable,
                sw -> forceResizeSwitch = sw
        ));
        dispCard.addView(makeActionFooterButton(getString(R.string.btn_open_dolby), v -> openDolbySettings()));
        content.addView(dispCard);

        // Section: Performance, Thermal & Battery
        content.addView(makeSectionHeader(getString(R.string.cat_perf)));
        LinearLayout perfCard = makeCard();

        perfCard.addView(makeSwitchRow(
                getString(R.string.speed_mode_title),
                getString(R.string.speed_mode_summary),
                getSystemInt("speed_mode_enable", 0) == 1,
                checked -> setSystemInt("speed_mode_enable", checked ? 1 : 0)
        ));
        perfCard.addView(makeDivider());

        final int[] curThermalIdx = new int[] { clampIdx(getGlobalInt(KEY_THERMAL, 0), THERMAL_LABELS.length) };
        perfCard.addView(makeSelectorRow(
                getString(R.string.thermal_profile_title),
                THERMAL_LABELS,
                curThermalIdx,
                this::applyThermalProfile
        ));
        perfCard.addView(makeDivider());

        perfCard.addView(makeSwitchRow(
                getString(R.string.bypass_charge_title),
                getString(R.string.bypass_charge_summary),
                getGlobalInt(KEY_BYPASS_CHG, 0) == 1,
                this::applyBypassCharging
        ));
        content.addView(perfCard);

        // Section: System & Framework Mods
        content.addView(makeSectionHeader(getString(R.string.cat_system)));
        LinearLayout sysCard = makeCard();

        sysCard.addView(makeSwitchRow(
                getString(R.string.disable_secure_title),
                getString(R.string.disable_secure_summary),
                getGlobalInt(KEY_SECURE, 1) == 1,
                checked -> setGlobalInt(KEY_SECURE, checked ? 1 : 0)
        ));
        sysCard.addView(makeDivider());

        sysCard.addView(makeStatusRow(
                getString(R.string.corepatch_title),
                getString(R.string.corepatch_summary),
                getString(R.string.status_active),
                true
        ));
        sysCard.addView(makeDivider());

        sysCard.addView(makeStatusRow(
                getString(R.string.bt_bridge_title),
                getString(R.string.bt_bridge_summary),
                getString(R.string.status_active),
                true
        ));
        sysCard.addView(makeDivider());

        boolean hasSu = hasKernelSuRoot();
        sysCard.addView(makeStatusRow(
                getString(R.string.ksu_bridge_title),
                getString(R.string.ksu_bridge_summary),
                hasSu ? getString(R.string.status_ready) : getString(R.string.status_standby),
                hasSu
        ));

        content.addView(sysCard);

        // Footer note
        TextView note = new TextView(this);
        note.setText(R.string.spoof_note);
        note.setTextColor(textSecondary);
        note.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        note.setPadding(dp(8), dp(6), dp(8), dp(16));
        content.addView(note);

        // Constrain max content width to ~780dp on wide landscape tablet, full width in split-screen/portrait
        int screenDpWidth = Math.round(getResources().getDisplayMetrics().widthPixels / getResources().getDisplayMetrics().density);
        int targetWidth = screenDpWidth > 840 ? dp(780) : LinearLayout.LayoutParams.MATCH_PARENT;
        FrameLayout.LayoutParams contentLp = new FrameLayout.LayoutParams(targetWidth, FrameLayout.LayoutParams.WRAP_CONTENT);
        contentLp.gravity = Gravity.CENTER_HORIZONTAL;
        centerWrap.addView(content, contentLp);

        scroll.addView(centerWrap, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT));

        page.addView(scroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // Edge-to-edge WindowInsets listener so nothing is ever clipped under system bars
        page.setOnApplyWindowInsetsListener((v, insets) -> {
            int top = insets.getSystemWindowInsetTop();
            int bottom = insets.getSystemWindowInsetBottom();
            int left = insets.getSystemWindowInsetLeft();
            int right = insets.getSystemWindowInsetRight();
            topBar.setPadding(dp(12) + left, dp(10) + top, dp(20) + right, dp(8));
            scroll.setPadding(left, 0, right, bottom);
            return insets;
        });

        setContentView(page);
    }

    private int clampIdx(int idx, int len) {
        return (idx >= 0 && idx < len) ? idx : 0;
    }

    private int getGlobalInt(String key, int defVal) {
        try {
            return Settings.Global.getInt(getContentResolver(), key, defVal);
        } catch (Throwable t) {
            return defVal;
        }
    }

    private void setGlobalInt(String key, int val) {
        try {
            Settings.Global.putInt(getContentResolver(), key, val);
        } catch (Throwable t) {
            Toast.makeText(this, "Failed: " + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private int getSystemInt(String key, int defVal) {
        try {
            return Settings.System.getInt(getContentResolver(), key, defVal);
        } catch (Throwable t) {
            return defVal;
        }
    }

    private boolean setSystemInt(String key, int val) {
        try {
            if (Settings.System.canWrite(this)) {
                return Settings.System.putInt(getContentResolver(), key, val);
            }
        } catch (Throwable ignored) {}
        if (runRootCmd("settings put system " + key + " " + val)) {
            return true;
        }
        try {
            Intent intent = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.parse("package:" + getPackageName()));
            startActivity(intent);
            Toast.makeText(this, "Allow Modify system settings for refresh/speed controls", Toast.LENGTH_LONG).show();
        } catch (Throwable t) {
            Toast.makeText(this, "Settings write failed: " + t.getMessage(), Toast.LENGTH_LONG).show();
        }
        return false;
    }

    private int detectRefreshIndex() {
        int smart = getSystemInt("is_smart_fps", 1);
        int hz = getSystemInt("user_refresh_rate", 120);
        if (smart == 1 && hz >= 120) return 0;
        if (hz <= 60) return 1;
        if (hz <= 90) return 2;
        if (hz <= 120) return 3;
        return 4;
    }

    private void applyRefreshRate(int idx) {
        int hz = REFRESH_HZ[idx];
        boolean smart = (idx == 0);
        setSystemInt("is_smart_fps", smart ? 1 : 0);
        setSystemInt("user_refresh_rate", hz);
        setSystemInt("peak_refresh_rate", hz);
        setSystemInt("min_refresh_rate", smart ? 30 : hz);
        Toast.makeText(this, "Refresh rate: " + REFRESH_LABELS[idx], Toast.LENGTH_SHORT).show();
    }

    private void applyThermalProfile(int idx) {
        int sconfig = THERMAL_SCONFIG[idx];
        setGlobalInt(KEY_THERMAL, idx);
        String cmd = "echo " + sconfig + " > /sys/class/thermal/thermal_message/sconfig"
                + "; echo " + (idx >= 2 ? "1" : "0") + " > /sys/class/thermal/thermal_message/balance_mode";
        if (runRootCmd(cmd)) {
            Toast.makeText(this, "Thermal profile active: sconfig=" + sconfig, Toast.LENGTH_SHORT).show();
        } else {
            Toast.makeText(this, "Requires KernelSU root access to write thermal sysfs", Toast.LENGTH_LONG).show();
        }
    }

    private void applyBypassCharging(boolean enable) {
        setGlobalInt(KEY_BYPASS_CHG, enable ? 1 : 0);
        int suspend = enable ? 1 : 0;
        int chgEn = enable ? 0 : 1;
        String cmd = "if [ -w /sys/class/power_supply/battery/input_suspend ]; then echo " + suspend
                + " > /sys/class/power_supply/battery/input_suspend; fi; "
                + "if [ -w /sys/class/power_supply/battery/charging_enabled ]; then echo " + chgEn
                + " > /sys/class/power_supply/battery/charging_enabled; fi";
        if (runRootCmd(cmd)) {
            Toast.makeText(this, enable ? "Bypass charging enabled" : "Normal charging restored", Toast.LENGTH_SHORT).show();
        } else {
            Toast.makeText(this, "Requires KernelSU root access to toggle charging", Toast.LENGTH_LONG).show();
        }
    }

    private boolean hasKernelSuRoot() {
        return runRootCmd("id | grep -q uid=0");
    }

    private boolean runRootCmd(String cmd) {
        Process p = null;
        try {
            p = new ProcessBuilder("su", "-c", cmd).redirectErrorStream(true).start();
            try (BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()))) {
                while (br.readLine() != null) {}
            }
            return p.waitFor(2, TimeUnit.SECONDS) && p.exitValue() == 0;
        } catch (Throwable t) {
            return false;
        } finally {
            if (p != null) p.destroy();
        }
    }

    private String getSysProp(String key) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method get = sp.getMethod("get", String.class, String.class);
            String val = (String) get.invoke(null, key, "");
            return val != null ? val.trim() : "";
        } catch (Throwable t) {
            return "";
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (forceResizeSwitch != null) {
            forceResizeSwitch.setChecked(isForceResizableOn(), false);
        }
    }

    private boolean isForceResizableOn() {
        return getGlobalInt("force_resizable_activities", 0) == 1
                || getGlobalInt("enable_non_resizable_multi_window", 0) == 1;
    }

    private void toggleForceResizable(boolean on) {
        int v = on ? 1 : 0;
        setGlobalInt("force_resizable_activities", v);
        setGlobalInt("enable_non_resizable_multi_window", v);
    }

    private void openDolbySettings() {
        try {
            Intent zui = new Intent("com.zui.settings.ACTION_DOLBY_ATMOS_SETTINGS");
            if (zui.resolveActivity(getPackageManager()) != null) {
                startActivity(zui);
                return;
            }
            Intent mi = new Intent();
            mi.setClassName("com.miui.misound", "com.miui.misound.HeadsetSettingsActivity");
            if (mi.resolveActivity(getPackageManager()) != null) {
                startActivity(mi);
                return;
            }
            startActivity(new Intent(Settings.ACTION_SOUND_SETTINGS));
        } catch (Throwable t) {
            Toast.makeText(this, "Open Settings -> Sound & vibration -> Sound effects", Toast.LENGTH_SHORT).show();
        }
    }

    private void restartGooglePhotos() {
        try {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            Method m = ActivityManager.class.getMethod("forceStopPackage", String.class);
            m.invoke(am, "com.google.android.apps.photos");
            Toast.makeText(this, "Google Photos restarted. Reopen Photos now.", Toast.LENGTH_SHORT).show();
        } catch (Throwable t) {
            Toast.makeText(this, "Force-stop Photos in App Info: " + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private LinearLayout makeActionFooterButton(String label, View.OnClickListener onClick) {
        LinearLayout btnWrap = new LinearLayout(this);
        btnWrap.setPadding(dp(18), dp(6), dp(18), dp(16));
        TextView btn = new TextView(this);
        btn.setText(label);
        btn.setTextColor(accent);
        btn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        btn.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        btn.setGravity(Gravity.CENTER);
        btn.setPadding(dp(16), dp(12), dp(16), dp(12));
        btn.setBackground(makeRoundedRipple(accentBg, dp(14)));
        btn.setClickable(true);
        btn.setFocusable(true);
        btn.setOnClickListener(onClick);
        btnWrap.addView(btn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        return btnWrap;
    }

    private interface ToggleCallback {
        void onToggle(boolean checked);
    }

    private interface IntCallback {
        void onSelect(int index);
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(dp(20));
        bg.setColor(bgCard);
        card.setBackground(bg);
        card.setClipToOutline(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(16);
        card.setLayoutParams(lp);
        return card;
    }

    private TextView makeSectionHeader(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(textSecondary);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        tv.setPadding(dp(14), dp(4), dp(14), dp(8));
        return tv;
    }

    private View makeDivider() {
        View v = new View(this);
        v.setBackgroundColor(dividerColor);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(1) / 2));
        lp.setMargins(dp(18), 0, dp(18), 0);
        v.setLayoutParams(lp);
        return v;
    }

    private LinearLayout makeSwitchRow(String titleStr, String summaryStr, boolean initial, ToggleCallback cb) {
        return makeSwitchRow(titleStr, summaryStr, initial, cb, null);
    }

    private LinearLayout makeSwitchRow(String titleStr, String summaryStr, boolean initial, ToggleCallback cb, SwitchRefCallback refCb) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(18), dp(16), dp(18), dp(16));
        row.setBackground(makeRowRipple());
        row.setClickable(true);
        row.setFocusable(true);

        LinearLayout textCol = new LinearLayout(this);
        textCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.rightMargin = dp(14);
        textCol.setLayoutParams(lp);

        TextView tvTitle = new TextView(this);
        tvTitle.setText(titleStr);
        tvTitle.setTextColor(textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
        tvTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        textCol.addView(tvTitle);

        TextView tvSum = new TextView(this);
        tvSum.setText(summaryStr);
        tvSum.setTextColor(textSecondary);
        tvSum.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        tvSum.setPadding(0, dp(3), 0, 0);
        textCol.addView(tvSum);

        HyperSwitch sw = new HyperSwitch(this, initial);
        sw.setOnCheckedChangeListener(cb);
        if (refCb != null) refCb.onBind(sw);
        row.addView(textCol);
        row.addView(sw, new LinearLayout.LayoutParams(dp(48), dp(28)));
        row.setOnClickListener(v -> sw.toggle());
        return row;
    }

    private interface SwitchRefCallback {
        void onBind(HyperSwitch sw);
    }

    private LinearLayout makeSelectorRow(String titleStr, final String[] labels, final int[] curIdx, final IntCallback cb) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(18), dp(16), dp(18), dp(16));
        row.setBackground(makeRowRipple());
        row.setClickable(true);
        row.setFocusable(true);

        LinearLayout textCol = new LinearLayout(this);
        textCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.rightMargin = dp(12);
        textCol.setLayoutParams(lp);

        TextView tvTitle = new TextView(this);
        tvTitle.setText(titleStr);
        tvTitle.setTextColor(textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
        tvTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        textCol.addView(tvTitle);

        final TextView tvVal = new TextView(this);
        tvVal.setText(labels[curIdx[0]]);
        tvVal.setTextColor(accent);
        tvVal.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        tvVal.setPadding(0, dp(3), 0, 0);
        textCol.addView(tvVal);

        ChevronView chev = new ChevronView(this, textSecondary);
        row.addView(textCol);
        row.addView(chev, new LinearLayout.LayoutParams(dp(16), dp(16)));

        row.setOnClickListener(v -> showHyperChoiceDialog(titleStr, labels, curIdx, tvVal, cb));
        return row;
    }

    private void showHyperChoiceDialog(String titleStr, final String[] labels, final int[] curIdx, final TextView tvVal, final IntCallback cb) {
        final Dialog dlg = new Dialog(this);
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable sheetBg = new GradientDrawable();
        sheetBg.setCornerRadius(dp(26));
        sheetBg.setColor(bgCard);
        sheet.setBackground(sheetBg);
        sheet.setClipToOutline(true);
        sheet.setPadding(0, dp(20), 0, dp(18));

        TextView dlgTitle = new TextView(this);
        dlgTitle.setText(titleStr);
        dlgTitle.setTextColor(textPrimary);
        dlgTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f);
        dlgTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        dlgTitle.setGravity(Gravity.CENTER);
        dlgTitle.setPadding(dp(22), dp(2), dp(22), dp(14));
        sheet.addView(dlgTitle);

        for (int i = 0; i < labels.length; i++) {
            final int idx = i;
            final boolean selected = (idx == curIdx[0]);
            if (i > 0) {
                sheet.addView(makeDivider());
            }
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.HORIZONTAL);
            item.setGravity(Gravity.CENTER_VERTICAL);
            item.setPadding(dp(22), dp(14), dp(22), dp(14));
            if (selected) {
                ColorDrawable selContent = new ColorDrawable(isDark ? Color.argb(40, 13, 132, 255) : Color.argb(18, 13, 132, 255));
                int selRipple = isDark ? Color.argb(35, 13, 132, 255) : Color.argb(24, 13, 132, 255);
                item.setBackground(new RippleDrawable(ColorStateList.valueOf(selRipple), selContent, new ColorDrawable(Color.WHITE)));
            } else {
                item.setBackground(makeRowRipple());
            }
            item.setClickable(true);
            item.setFocusable(true);

            TextView tvOpt = new TextView(this);
            tvOpt.setText(labels[i]);
            tvOpt.setTextColor(selected ? accent : textPrimary);
            tvOpt.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
            tvOpt.setTypeface(Typeface.create("sans-serif-medium", selected ? Typeface.BOLD : Typeface.NORMAL));
            LinearLayout.LayoutParams optLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            optLp.rightMargin = dp(12);
            item.addView(tvOpt, optLp);

            if (selected) {
                CheckMarkView chk = new CheckMarkView(this, accent);
                item.addView(chk, new LinearLayout.LayoutParams(dp(18), dp(18)));
            }

            item.setOnClickListener(v -> {
                curIdx[0] = idx;
                tvVal.setText(labels[idx]);
                cb.onSelect(idx);
                dlg.dismiss();
            });
            sheet.addView(item);
        }

        LinearLayout cancelWrap = new LinearLayout(this);
        cancelWrap.setPadding(dp(20), dp(16), dp(20), 0);
        TextView btnCancel = new TextView(this);
        btnCancel.setText(android.R.string.cancel);
        btnCancel.setTextColor(textPrimary);
        btnCancel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        btnCancel.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        btnCancel.setGravity(Gravity.CENTER);
        btnCancel.setPadding(dp(16), dp(12), dp(16), dp(12));
        int cancelBg = isDark ? Color.parseColor("#2C2C2E") : Color.parseColor("#F0F1F5");
        btnCancel.setBackground(makeRoundedRipple(cancelBg, dp(14)));
        btnCancel.setClickable(true);
        btnCancel.setFocusable(true);
        btnCancel.setOnClickListener(v -> dlg.dismiss());
        cancelWrap.addView(btnCancel, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        sheet.addView(cancelWrap);

        FrameLayout wrapper = new FrameLayout(this);
        int margin = dp(16);
        wrapper.setPadding(margin, margin, margin, margin);
        int screenDp = Math.round(getResources().getDisplayMetrics().widthPixels / getResources().getDisplayMetrics().density);
        int dlgWidth = screenDp > 560 ? dp(460) : FrameLayout.LayoutParams.MATCH_PARENT;
        FrameLayout.LayoutParams slp = new FrameLayout.LayoutParams(dlgWidth, FrameLayout.LayoutParams.WRAP_CONTENT);
        slp.gravity = Gravity.CENTER;
        wrapper.addView(sheet, slp);

        dlg.setContentView(wrapper);
        Window dw = dlg.getWindow();
        if (dw != null) {
            dw.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            dw.setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT);
            dw.setGravity(screenDp > 700 ? Gravity.CENTER : Gravity.BOTTOM);
            dw.setDimAmount(0.45f);
        }
        dlg.show();
    }

    private LinearLayout makeStatusRow(String titleStr, String summaryStr, String badgeStr, boolean active) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(18), dp(16), dp(18), dp(16));

        LinearLayout textCol = new LinearLayout(this);
        textCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.rightMargin = dp(12);
        textCol.setLayoutParams(lp);

        TextView tvTitle = new TextView(this);
        tvTitle.setText(titleStr);
        tvTitle.setTextColor(textPrimary);
        tvTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
        tvTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        textCol.addView(tvTitle);

        TextView tvSum = new TextView(this);
        tvSum.setText(summaryStr);
        tvSum.setTextColor(textSecondary);
        tvSum.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        tvSum.setPadding(0, dp(3), 0, 0);
        textCol.addView(tvSum);

        TextView pill = new TextView(this);
        pill.setText(badgeStr);
        pill.setTextColor(active ? greenText : textSecondary);
        pill.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        pill.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        pill.setPadding(dp(10), dp(4), dp(10), dp(4));
        GradientDrawable pbg = new GradientDrawable();
        pbg.setCornerRadius(dp(99));
        pbg.setColor(active ? greenBg : (isDark ? Color.parseColor("#2C2C2E") : Color.parseColor("#EFEFF3")));
        pill.setBackground(pbg);

        row.addView(textCol);
        row.addView(pill);
        return row;
    }

    private RippleDrawable makeRowRipple() {
        int ripple = isDark ? Color.argb(30, 255, 255, 255) : Color.argb(18, 0, 0, 0);
        return new RippleDrawable(ColorStateList.valueOf(ripple), null, new ColorDrawable(Color.WHITE));
    }

    private RippleDrawable makeRoundedRipple(int baseColor, int radiusPx) {
        GradientDrawable content = new GradientDrawable();
        content.setCornerRadius(radiusPx);
        content.setColor(baseColor);
        GradientDrawable mask = new GradientDrawable();
        mask.setCornerRadius(radiusPx);
        mask.setColor(Color.WHITE);
        int ripple = isDark ? Color.argb(40, 255, 255, 255) : Color.argb(24, 13, 132, 255);
        return new RippleDrawable(ColorStateList.valueOf(ripple), content, mask);
    }

    private RippleDrawable makeCircularRipple() {
        GradientDrawable mask = new GradientDrawable();
        mask.setShape(GradientDrawable.OVAL);
        mask.setColor(Color.WHITE);
        int ripple = isDark ? Color.argb(40, 255, 255, 255) : Color.argb(24, 0, 0, 0);
        return new RippleDrawable(ColorStateList.valueOf(ripple), null, mask);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    // Native MIUIX / HyperOS Capsule Switch
    private final class HyperSwitch extends View {
        private boolean checked;
        private float progress;
        private ToggleCallback listener;
        private final Paint trackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint thumbPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private ValueAnimator anim;

        HyperSwitch(Context ctx, boolean initial) {
            super(ctx);
            this.checked = initial;
            this.progress = initial ? 1f : 0f;
            thumbPaint.setColor(Color.WHITE);
            setClickable(true);
            setFocusable(true);
            setOnClickListener(v -> toggle());
        }

        void setOnCheckedChangeListener(ToggleCallback l) {
            this.listener = l;
        }

        void setChecked(boolean val, boolean notify) {
            if (this.checked == val) return;
            this.checked = val;
            if (anim != null) anim.cancel();
            anim = ValueAnimator.ofFloat(progress, checked ? 1f : 0f);
            anim.setDuration(180);
            anim.setInterpolator(new DecelerateInterpolator());
            anim.addUpdateListener(a -> {
                progress = (Float) a.getAnimatedValue();
                invalidate();
            });
            anim.start();
            if (notify && listener != null) listener.onToggle(checked);
        }

        void toggle() {
            setChecked(!checked, true);
        }

        @Override
        protected void onDraw(Canvas c) {
            float w = getWidth();
            float h = getHeight();
            float r = h / 2f;
            trackPaint.setColor(blendColors(switchOff, accent, progress));
            c.drawRoundRect(0f, 0f, w, h, r, r, trackPaint);

            float thumbPad = h * 0.12f;
            float thumbRadius = (h - 2f * thumbPad) / 2f;
            float minX = thumbPad + thumbRadius;
            float maxX = w - thumbPad - thumbRadius;
            float cx = minX + (maxX - minX) * progress;
            c.drawCircle(cx, h / 2f, thumbRadius, thumbPaint);
        }

        private int blendColors(int c1, int c2, float t) {
            float inv = 1f - t;
            int a = Math.round(Color.alpha(c1) * inv + Color.alpha(c2) * t);
            int r = Math.round(Color.red(c1) * inv + Color.red(c2) * t);
            int g = Math.round(Color.green(c1) * inv + Color.green(c2) * t);
            int b = Math.round(Color.blue(c1) * inv + Color.blue(c2) * t);
            return Color.argb(a, r, g, b);
        }
    }

    private final class BackArrowView extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();

        BackArrowView(Context ctx, int color) {
            super(ctx);
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
            p.setStrokeWidth(dp(2));
        }

        @Override
        protected void onDraw(Canvas c) {
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;
            float s = dp(7);
            path.reset();
            path.moveTo(cx + s, cy);
            path.lineTo(cx - s, cy);
            path.moveTo(cx - s * 0.1f, cy - s * 0.9f);
            path.lineTo(cx - s, cy);
            path.lineTo(cx - s * 0.1f, cy + s * 0.9f);
            c.drawPath(path, p);
        }
    }

    private final class ChevronView extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();

        ChevronView(Context ctx, int color) {
            super(ctx);
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
            p.setStrokeWidth(dp(2));
        }

        @Override
        protected void onDraw(Canvas c) {
            float cx = getWidth() / 2f;
            float cy = getHeight() / 2f;
            float r = dp(4);
            path.reset();
            path.moveTo(cx - r * 0.5f, cy - r);
            path.lineTo(cx + r * 0.5f, cy);
            path.lineTo(cx - r * 0.5f, cy + r);
            c.drawPath(path, p);
        }
    }

    private final class CheckMarkView extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();

        CheckMarkView(Context ctx, int color) {
            super(ctx);
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
            p.setStrokeWidth(dp(2));
        }

        @Override
        protected void onDraw(Canvas c) {
            float w = getWidth();
            float h = getHeight();
            path.reset();
            path.moveTo(w * 0.18f, h * 0.52f);
            path.lineTo(w * 0.42f, h * 0.76f);
            path.lineTo(w * 0.84f, h * 0.26f);
            c.drawPath(path, p);
        }
    }
}
