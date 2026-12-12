package com.pipa.dolby;

import android.app.Activity;
import android.content.ComponentName;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.Insets;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Bundle;
import android.service.quicksettings.TileService;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

/**
 * Adaptive OriginOS-styled Dolby Atmos panel for Xiaomi Pad 6 (pipa).
 * Responds seamlessly to Vivo Freeform floating windows, split-screen, and tablet fullscreen.
 */
public final class DolbyActivity extends Activity {

    private static final String[] PROFILE_SUBS = {
        "Adaptive", "Cinema", "Hi-Fi", "Tuned"
    };
    private static final String[] EQ_BAND_LABELS = {
        "32", "64", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"
    };

    private boolean mDark;
    private boolean mTwoPane;
    private boolean mCompact;
    private int mAvailWidthPx;
    private int mAvailHeightPx;
    private Insets mSysInsets = Insets.NONE;

    private ScrollView mScrollView;
    private LinearLayout mOuter;
    private LinearLayout mContainer;

    private Switch mMasterSwitch;
    private View mHeroBanner;
    private TextView mStatusChip;
    private TextView mRouteText;
    private View mStatusDot;
    private TextView mDiagSummary;
    private TextView mDiagDetail;
    private boolean mShowDiagDetail;

    private View mProfileCardView;
    private View mEqCardView;
    private View mEnhancementsCardView;
    private LinearLayout[] mProfileCards = new LinearLayout[4];
    private TextView[] mProfileTitles = new TextView[4];
    private TextView[] mProfileSubs = new TextView[4];

    private EqPreviewView mEqPreview;
    private TextView[] mEqBtns = new TextView[DolbyEngine.EQ_PRESET_NAMES.length];

    private Switch mDialogSwitch;
    private Switch mLevelerSwitch;
    private Switch mVirtSwitch;
    private Switch mBassSwitch;
    private View[] mToggleRows = new View[4];
    private int mToggleRowIdx;
    private boolean mUpdatingUi;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        mDark = isNightMode(getResources().getConfiguration());
        mAvailWidthPx = getResources().getDisplayMetrics().widthPixels;
        mAvailHeightPx = getResources().getDisplayMetrics().heightPixels;
        mTwoPane = mAvailWidthPx >= dp(760);
        mCompact = mAvailWidthPx < dp(560);

        initRootViews();
        setContentView(mScrollView);
        applySystemBars();
        rebuildCards();
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        boolean nextDark = isNightMode(newConfig);
        if (nextDark != mDark) {
            mDark = nextDark;
            mScrollView.setBackgroundColor(bgColor());
            applySystemBars();
            rebuildCards();
            refreshState();
        }
    }

    @Override
    public void onMultiWindowModeChanged(boolean isInMultiWindowMode, Configuration newConfig) {
        super.onMultiWindowModeChanged(isInMultiWindowMode, newConfig);
        applyOuterPadding();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (DolbyEngine.isSavedEnabled(this) && !DolbyEngine.get().getDsEnabled()) {
            DolbyEngine.get().applySavedState(this);
        } else {
            DolbyEngine.get().ensureConnected();
        }
        DolbyService.syncWithState(this);
        refreshState();
    }

    private static boolean isNightMode(Configuration cfg) {
        return (cfg.uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    private void applySystemBars() {
        getWindow().setStatusBarColor(bgColor());
        getWindow().setNavigationBarColor(bgColor());
        WindowInsetsController wic = getWindow().getInsetsController();
        if (wic != null) {
            int lightFlags = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            wic.setSystemBarsAppearance(mDark ? 0 : lightFlags, lightFlags);
        }
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private int bgColor() { return mDark ? Color.parseColor("#0B0E14") : Color.parseColor("#F3F6FB"); }
    private int cardColor() { return mDark ? Color.parseColor("#161B26") : Color.WHITE; }
    private int cardBorder() { return mDark ? Color.parseColor("#1F2937") : Color.parseColor("#E6ECF5"); }
    private int textPrimary() { return mDark ? Color.parseColor("#F8FAFC") : Color.parseColor("#0F172A"); }
    private int textSecondary() { return mDark ? Color.parseColor("#94A3B8") : Color.parseColor("#64748B"); }
    private int accentColor() { return mDark ? Color.parseColor("#60A5FA") : Color.parseColor("#2563EB"); }
    private int accentStrong() { return mDark ? Color.parseColor("#3B82F6") : Color.parseColor("#2563EB"); }
    private int subtleBg() { return mDark ? Color.parseColor("#1F2636") : Color.parseColor("#F1F5FA"); }
    private int dividerColor() { return mDark ? Color.parseColor("#1E2534") : Color.parseColor("#EEF2F6"); }

    private GradientDrawable roundedBox(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(fillColor);
        gd.setCornerRadius(dp(radiusDp));
        if (strokeColor != 0) {
            gd.setStroke(dp(1), strokeColor);
        }
        return gd;
    }

    private RippleDrawable rippleRounded(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable content = roundedBox(fillColor, strokeColor, radiusDp);
        GradientDrawable mask = roundedBox(Color.WHITE, 0, radiusDp);
        int rippleColor = mDark ? Color.parseColor("#26FFFFFF") : Color.parseColor("#18000000");
        return new RippleDrawable(ColorStateList.valueOf(rippleColor), content, mask);
    }

    private void styleSwitch(Switch sw) {
        int[][] states = new int[][]{
            new int[]{android.R.attr.state_checked},
            new int[]{-android.R.attr.state_checked}
        };
        int[] thumbColors = new int[]{
            Color.WHITE,
            mDark ? Color.parseColor("#CBD5E1") : Color.WHITE
        };
        int[] trackColors = new int[]{
            accentStrong(),
            mDark ? Color.parseColor("#334155") : Color.parseColor("#CBD5E1")
        };
        sw.setThumbTintList(new ColorStateList(states, thumbColors));
        sw.setTrackTintList(new ColorStateList(states, trackColors));
    }

    private void initRootViews() {
        mScrollView = new ScrollView(this);
        mScrollView.setBackgroundColor(bgColor());
        mScrollView.setVerticalScrollBarEnabled(false);

        mOuter = new LinearLayout(this);
        mOuter.setOrientation(LinearLayout.VERTICAL);
        mOuter.setGravity(Gravity.CENTER_HORIZONTAL);
        mScrollView.addView(mOuter, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        mContainer = new LinearLayout(this);
        mContainer.setOrientation(LinearLayout.VERTICAL);
        mOuter.addView(mContainer, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        mScrollView.setOnApplyWindowInsetsListener((v, insets) -> {
            mSysInsets = insets.getInsets(
                    WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.captionBar());
            applyOuterPadding();
            return WindowInsets.CONSUMED;
        });

        mScrollView.addOnLayoutChangeListener((v, left, top, right, bottom, ol, ot, or, ob) -> {
            int newW = right - left;
            int newH = bottom - top;
            if (newW <= 0) return;
            if (newW != mAvailWidthPx || newH != mAvailHeightPx) {
                mAvailWidthPx = newW;
                mAvailHeightPx = newH;
                boolean nextTwoPane = newW >= dp(760);
                boolean nextCompact = newW < dp(560);
                boolean modeChanged = (nextTwoPane != mTwoPane) || (nextCompact != mCompact);
                mTwoPane = nextTwoPane;
                mCompact = nextCompact;
                mScrollView.post(() -> {
                    updateContainerWidth();
                    if (modeChanged) {
                        rebuildCards();
                        refreshState();
                    }
                });
            }
        });

        applyOuterPadding();
    }

    private void applyOuterPadding() {
        if (mOuter == null) return;
        boolean multi = isInMultiWindowMode();
        int topBase = multi ? dp(36) : dp(12);
        int topPad = Math.max(mSysInsets.top, topBase) + (mCompact ? dp(4) : dp(10));
        int sideBase = mCompact ? dp(12) : dp(24);
        int leftPad = Math.max(mSysInsets.left, sideBase);
        int rightPad = Math.max(mSysInsets.right, sideBase);
        int botPad = Math.max(mSysInsets.bottom, dp(20)) + dp(8);
        mOuter.setPadding(leftPad, topPad, rightPad, botPad);
        updateContainerWidth();
    }

    private void updateContainerWidth() {
        if (mContainer == null || mOuter == null || mAvailWidthPx <= 0) return;
        int innerAvail = Math.max(dp(240), mAvailWidthPx - mOuter.getPaddingLeft() - mOuter.getPaddingRight());
        int cap = mTwoPane ? dp(1080) : dp(640);
        int targetW = Math.min(innerAvail, cap);
        ViewGroup.LayoutParams lp = mContainer.getLayoutParams();
        if (lp != null && lp.width != targetW) {
            lp.width = targetW;
            mContainer.setLayoutParams(lp);
        }
    }

    private void rebuildCards() {
        mContainer.removeAllViews();
        mToggleRowIdx = 0;
        updateContainerWidth();

        View heroCard = buildHeroCard();
        mProfileCardView = buildProfileCard();
        mEqCardView = buildEqualizerCard();
        mEnhancementsCardView = buildEnhancementsCard();
        View profileCard = mProfileCardView;
        View eqCard = mEqCardView;
        View enhancementsCard = mEnhancementsCardView;
        View footerCard = buildFooterCard();

        if (mTwoPane) {
            LinearLayout columns = new LinearLayout(this);
            columns.setOrientation(LinearLayout.HORIZONTAL);
            columns.setBaselineAligned(false);

            LinearLayout leftCol = new LinearLayout(this);
            leftCol.setOrientation(LinearLayout.VERTICAL);
            leftCol.addView(heroCard, cardLp());
            leftCol.addView(profileCard, cardLp());
            leftCol.addView(footerCard);

            LinearLayout rightCol = new LinearLayout(this);
            rightCol.setOrientation(LinearLayout.VERTICAL);
            rightCol.addView(eqCard, cardLp());
            rightCol.addView(enhancementsCard);

            LinearLayout.LayoutParams leftLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 0.92f);
            leftLp.setMarginEnd(dp(16));
            LinearLayout.LayoutParams rightLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.08f);
            columns.addView(leftCol, leftLp);
            columns.addView(rightCol, rightLp);

            mContainer.addView(columns, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        } else {
            mContainer.addView(heroCard, cardLp());
            mContainer.addView(profileCard, cardLp());
            mContainer.addView(eqCard, cardLp());
            mContainer.addView(enhancementsCard, cardLp());
            mContainer.addView(footerCard);
        }
    }

    private View buildHeroCard() {
        LinearLayout heroCard = new LinearLayout(this);
        heroCard.setOrientation(LinearLayout.VERTICAL);
        heroCard.setBackground(roundedBox(cardColor(), cardBorder(), mCompact ? 20 : 24));
        heroCard.setClipToOutline(true);

        LinearLayout banner = new LinearLayout(this);
        banner.setOrientation(LinearLayout.HORIZONTAL);
        banner.setGravity(Gravity.CENTER_VERTICAL);
        banner.setPadding(dp(mCompact ? 16 : 22), dp(mCompact ? 16 : 22), dp(mCompact ? 16 : 22), dp(mCompact ? 14 : 20));
        mHeroBanner = banner;

        ImageView logoBadge = new ImageView(this);
        int tileIconId = getResources().getIdentifier("ic_dolby_tile", "drawable", getPackageName());
        if (tileIconId != 0) {
            logoBadge.setImageResource(tileIconId);
        }
        logoBadge.setColorFilter(Color.WHITE);
        int badgeSize = dp(mCompact ? 40 : 48);
        int badgePad = dp(mCompact ? 9 : 11);
        logoBadge.setPadding(badgePad, badgePad, badgePad, badgePad);
        logoBadge.setBackground(roundedBox(Color.parseColor("#2BFFFFFF"), 0, 14));
        banner.addView(logoBadge, new LinearLayout.LayoutParams(badgeSize, badgeSize));

        LinearLayout heroText = new LinearLayout(this);
        heroText.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams htlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        htlp.setMarginStart(dp(mCompact ? 12 : 16));
        htlp.setMarginEnd(dp(8));

        TextView title = new TextView(this);
        title.setText("Dolby Atmos");
        title.setTextSize(mCompact ? 19 : 22);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(Color.WHITE);
        title.setSingleLine(true);
        heroText.addView(title);

        mRouteText = new TextView(this);
        mRouteText.setTextSize(mCompact ? 11 : 13);
        mRouteText.setTextColor(Color.parseColor("#DDE8FF"));
        mRouteText.setSingleLine(true);
        mRouteText.setEllipsize(TextUtils.TruncateAt.END);
        heroText.addView(mRouteText);

        banner.addView(heroText, htlp);

        mStatusChip = new TextView(this);
        mStatusChip.setTextSize(mCompact ? 10 : 11);
        mStatusChip.setTypeface(Typeface.DEFAULT_BOLD);
        mStatusChip.setTextColor(Color.WHITE);
        mStatusChip.setSingleLine(true);
        mStatusChip.setPadding(dp(mCompact ? 10 : 12), dp(5), dp(mCompact ? 10 : 12), dp(5));
        mStatusChip.setBackground(roundedBox(Color.parseColor("#33FFFFFF"), 0, 50));
        banner.addView(mStatusChip);

        heroCard.addView(banner);

        LinearLayout masterRow = new LinearLayout(this);
        masterRow.setOrientation(LinearLayout.HORIZONTAL);
        masterRow.setGravity(Gravity.CENTER_VERTICAL);
        masterRow.setPadding(dp(mCompact ? 16 : 22), dp(14), dp(mCompact ? 14 : 20), dp(14));
        masterRow.setClickable(true);

        LinearLayout masterCol = new LinearLayout(this);
        masterCol.setOrientation(LinearLayout.VERTICAL);
        TextView masterLabel = new TextView(this);
        masterLabel.setText("Enable Dolby Atmos");
        masterLabel.setTextSize(mCompact ? 15 : 16);
        masterLabel.setTypeface(Typeface.DEFAULT_BOLD);
        masterLabel.setTextColor(textPrimary());
        masterCol.addView(masterLabel);

        TextView masterSub = new TextView(this);
        masterSub.setText("Spatial sound & dynamic loudness optimization");
        masterSub.setTextSize(12);
        masterSub.setTextColor(textSecondary());
        masterCol.addView(masterSub);
        LinearLayout.LayoutParams mclp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        mclp.setMarginEnd(dp(12));
        masterRow.addView(masterCol, mclp);

        mMasterSwitch = new Switch(this);
        styleSwitch(mMasterSwitch);
        mMasterSwitch.setOnCheckedChangeListener((btn, checked) -> {
            if (mUpdatingUi) return;
            DolbyEngine.get().setEnabledAndRestore(this, checked);
            DolbyService.syncWithState(this);
            refreshState();
            notifyTile();
        });
        masterRow.addView(mMasterSwitch);
        masterRow.setOnClickListener(v -> mMasterSwitch.toggle());

        heroCard.addView(masterRow);
        return heroCard;
    }

    private View buildProfileCard() {
        LinearLayout profileCard = makeCard();
        profileCard.addView(sectionHeader("Sound Profiles", "Tune output character for what you're listening to"));

        // 2x2 grid fits comfortably in both floating windows and tablet side columns
        for (int r = 0; r < 2; r++) {
            LinearLayout profRow = new LinearLayout(this);
            profRow.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (r > 0) rlp.topMargin = dp(8);
            for (int c = 0; c < 2; c++) {
                final int profIdx = r * 2 + c;
                LinearLayout pillCard = new LinearLayout(this);
                pillCard.setOrientation(LinearLayout.VERTICAL);
                pillCard.setGravity(Gravity.CENTER);
                pillCard.setPadding(dp(8), dp(mCompact ? 12 : 14), dp(8), dp(mCompact ? 12 : 14));
                pillCard.setClickable(true);

                TextView pTitle = new TextView(this);
                pTitle.setText(DolbyEngine.PROFILE_NAMES[profIdx]);
                pTitle.setTextSize(14);
                pTitle.setTypeface(Typeface.DEFAULT_BOLD);
                pTitle.setGravity(Gravity.CENTER);
                pillCard.addView(pTitle);

                TextView pSub = new TextView(this);
                pSub.setText(PROFILE_SUBS[profIdx]);
                pSub.setTextSize(11);
                pSub.setGravity(Gravity.CENTER);
                pSub.setPadding(0, dp(2), 0, 0);
                pillCard.addView(pSub);

                pillCard.setOnClickListener(v -> {
                    if (!DolbyEngine.get().getDsEnabled()) {
                        DolbyEngine.get().setEnabledAndRestore(this, true);
                    }
                    DolbyEngine.get().setProfile(this, profIdx);
                    DolbyService.syncWithState(this);
                    refreshState();
                    notifyTile();
                });

                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
                if (c > 0) lp.setMarginStart(dp(8));
                profRow.addView(pillCard, lp);
                mProfileCards[profIdx] = pillCard;
                mProfileTitles[profIdx] = pTitle;
                mProfileSubs[profIdx] = pSub;
            }
            profileCard.addView(profRow, rlp);
        }
        return profileCard;
    }

    private View buildEqualizerCard() {
        LinearLayout eqCard = makeCard();
        eqCard.addView(sectionHeader("Graphic Equalizer", "10-band DAX3 curve expanded to 20 hardware bands"));

        mEqPreview = new EqPreviewView();
        LinearLayout.LayoutParams eqPrevLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(mCompact ? 92 : 104));
        eqPrevLp.bottomMargin = dp(12);
        eqCard.addView(mEqPreview, eqPrevLp);

        int cols = (mAvailWidthPx > 0 && mAvailWidthPx < dp(430)) ? 2 : 3;
        for (int r = 0; r < DolbyEngine.EQ_PRESET_NAMES.length; r += cols) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (r > 0) rlp.topMargin = dp(8);
            for (int c = 0; c < cols; c++) {
                int idx = r + c;
                if (idx >= DolbyEngine.EQ_PRESET_NAMES.length) break;
                final int presetIdx = idx;
                TextView btn = new TextView(this);
                btn.setText(DolbyEngine.EQ_PRESET_NAMES[idx]);
                btn.setTextSize(mCompact ? 12 : 13);
                btn.setTypeface(Typeface.DEFAULT_BOLD);
                btn.setGravity(Gravity.CENTER);
                btn.setSingleLine(true);
                btn.setEllipsize(TextUtils.TruncateAt.END);
                btn.setPadding(dp(6), dp(mCompact ? 10 : 12), dp(6), dp(mCompact ? 10 : 12));
                btn.setClickable(true);
                btn.setOnClickListener(v -> {
                    if (!DolbyEngine.get().getDsEnabled()) {
                        DolbyEngine.get().setEnabled(this, true);
                    }
                    DolbyEngine.get().setEqPreset(this, presetIdx);
                    refreshState();
                    notifyTile();
                });
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
                if (c > 0) lp.setMarginStart(dp(8));
                row.addView(btn, lp);
                mEqBtns[idx] = btn;
            }
            eqCard.addView(row, rlp);
        }
        return eqCard;
    }

    private View buildEnhancementsCard() {
        LinearLayout togglesCard = makeCard();
        togglesCard.addView(sectionHeader("Audio Enhancements", "Fine-tune clarity, stage width & bass response"));

        mDialogSwitch = addToggleRow(togglesCard, "Dialogue Enhancer", "Clarifies speech and vocals", DolbyEngine.PARAM_DIALOG_ENHANCER, true);
        mLevelerSwitch = addToggleRow(togglesCard, "Volume Leveler", "Keeps loudness consistent across apps", DolbyEngine.PARAM_VOLUME_LEVELER, true);
        mVirtSwitch = addToggleRow(togglesCard, "Surround Virtualizer", "Widens quad-speaker & headphone stage", DolbyEngine.PARAM_HEADPHONE_VIRTUALIZER, true);
        mBassSwitch = addToggleRow(togglesCard, "Bass Enhancer", "Boosts low-frequency punch", DolbyEngine.PARAM_BASS_ENABLE, false);
        return togglesCard;
    }

    private View buildFooterCard() {
        LinearLayout footerCard = new LinearLayout(this);
        footerCard.setOrientation(LinearLayout.VERTICAL);
        footerCard.setBackground(rippleRounded(cardColor(), cardBorder(), 16));
        footerCard.setPadding(dp(16), dp(12), dp(16), dp(12));
        footerCard.setClickable(true);

        LinearLayout footerRow = new LinearLayout(this);
        footerRow.setOrientation(LinearLayout.HORIZONTAL);
        footerRow.setGravity(Gravity.CENTER_VERTICAL);

        mStatusDot = new View(this);
        LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dp(8), dp(8));
        dotLp.setMarginEnd(dp(10));
        footerRow.addView(mStatusDot, dotLp);

        mDiagSummary = new TextView(this);
        mDiagSummary.setTextSize(12);
        mDiagSummary.setTypeface(Typeface.DEFAULT_BOLD);
        mDiagSummary.setTextColor(textSecondary());
        mDiagSummary.setSingleLine(true);
        mDiagSummary.setEllipsize(TextUtils.TruncateAt.END);
        footerRow.addView(mDiagSummary, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView tapHint = new TextView(this);
        tapHint.setText("Details");
        tapHint.setTextSize(11);
        tapHint.setTextColor(accentColor());
        tapHint.setPadding(dp(8), 0, 0, 0);
        footerRow.addView(tapHint);

        footerCard.addView(footerRow);

        mDiagDetail = new TextView(this);
        mDiagDetail.setTextSize(11);
        mDiagDetail.setTypeface(Typeface.MONOSPACE);
        mDiagDetail.setTextColor(textSecondary());
        mDiagDetail.setPadding(0, dp(8), 0, 0);
        mDiagDetail.setVisibility(mShowDiagDetail ? View.VISIBLE : View.GONE);
        footerCard.addView(mDiagDetail);

        footerCard.setOnClickListener(v -> {
            mShowDiagDetail = !mShowDiagDetail;
            mDiagDetail.setVisibility(mShowDiagDetail ? View.VISIBLE : View.GONE);
        });
        return footerCard;
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundedBox(cardColor(), cardBorder(), mCompact ? 18 : 20));
        int pH = dp(mCompact ? 16 : 20);
        int pV = dp(mCompact ? 14 : 18);
        card.setPadding(pH, pV, pH, pV);
        return card;
    }

    private LinearLayout.LayoutParams cardLp() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(mCompact ? 12 : 14);
        return lp;
    }

    private LinearLayout sectionHeader(String titleText, String subtitleText) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(mCompact ? 10 : 12);
        col.setLayoutParams(lp);

        TextView tv = new TextView(this);
        tv.setText(titleText);
        tv.setTextSize(15);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setTextColor(textPrimary());
        col.addView(tv);

        TextView sub = new TextView(this);
        sub.setText(subtitleText);
        sub.setTextSize(12);
        sub.setTextColor(textSecondary());
        sub.setPadding(0, dp(2), 0, 0);
        col.addView(sub);
        return col;
    }

    private Switch addToggleRow(LinearLayout parent, String label, String sub, int paramId, boolean addDivider) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(4), dp(10), dp(4), dp(10));
        row.setBackground(rippleRounded(Color.TRANSPARENT, 0, 12));
        row.setClickable(true);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView t1 = new TextView(this);
        t1.setText(label);
        t1.setTextSize(mCompact ? 14 : 15);
        t1.setTypeface(Typeface.DEFAULT_BOLD);
        t1.setTextColor(textPrimary());
        col.addView(t1);

        TextView t2 = new TextView(this);
        t2.setText(sub);
        t2.setTextSize(12);
        t2.setTextColor(textSecondary());
        t2.setPadding(0, dp(1), 0, 0);
        col.addView(t2);

        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        clp.setMarginEnd(dp(12));
        row.addView(col, clp);

        Switch sw = new Switch(this);
        styleSwitch(sw);
        sw.setOnCheckedChangeListener((btn, checked) -> {
            if (mUpdatingUi) return;
            DolbyEngine.get().setToggle(this, paramId, checked);
            refreshState();
        });
        row.addView(sw);
        row.setOnClickListener(v -> {
            if (sw.isEnabled()) {
                sw.toggle();
            }
        });
        parent.addView(row);
        if (mToggleRowIdx < mToggleRows.length) {
            mToggleRows[mToggleRowIdx++] = row;
        }

        if (addDivider) {
            View div = new View(this);
            div.setBackgroundColor(dividerColor());
            LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, dp(1));
            dlp.setMargins(dp(4), dp(2), dp(4), dp(2));
            parent.addView(div, dlp);
        }
        return sw;
    }

    private String detectOutputRoute() {
        try {
            AudioManager am = (AudioManager) getSystemService(AUDIO_SERVICE);
            if (am != null) {
                for (AudioDeviceInfo dev : am.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                    int t = dev.getType();
                    if (t == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP || t == AudioDeviceInfo.TYPE_BLE_HEADSET) {
                        CharSequence name = dev.getProductName();
                        return name != null && name.length() > 0 ? "Bluetooth • " + name : "Bluetooth Audio";
                    }
                    if (t == AudioDeviceInfo.TYPE_USB_HEADSET || t == AudioDeviceInfo.TYPE_USB_DEVICE) {
                        return "USB Audio";
                    }
                    if (t == AudioDeviceInfo.TYPE_WIRED_HEADSET || t == AudioDeviceInfo.TYPE_WIRED_HEADPHONES) {
                        return "Wired Headphones";
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return "Quad Speakers • Xiaomi Pad 6";
    }

    private void refreshState() {
        if (mMasterSwitch == null) return;
        mUpdatingUi = true;
        try {
            DolbyEngine engine = DolbyEngine.get();
            boolean connected = engine.ensureConnected();
            boolean enabled = connected ? engine.getDsEnabled() : DolbyEngine.isSavedEnabled(this);
            int activeProfile = connected ? engine.getProfile() : DolbyEngine.getProfile(this);
            int eqPreset = DolbyEngine.getEqPreset(this);

            mMasterSwitch.setChecked(enabled);
            mRouteText.setText(detectOutputRoute());

            GradientDrawable bannerGd = new GradientDrawable(
                    GradientDrawable.Orientation.TL_BR,
                    enabled
                            ? new int[]{Color.parseColor("#1D4ED8"), Color.parseColor("#4F46E5")}
                            : new int[]{Color.parseColor("#334155"), Color.parseColor("#1E293B")});
            mHeroBanner.setBackground(bannerGd);

            mStatusChip.setText(connected
                    ? (enabled ? ("ACTIVE • " + DolbyEngine.profileName(activeProfile).toUpperCase()) : "OFF")
                    : "UNAVAILABLE");

            for (int i = 0; i < mProfileCards.length; i++) {
                boolean selected = enabled && (i == activeProfile);
                mProfileCards[i].setBackground(rippleRounded(
                        selected ? accentStrong() : subtleBg(),
                        selected ? 0 : cardBorder(),
                        14));
                mProfileTitles[i].setTextColor(selected ? Color.WHITE : textPrimary());
                mProfileSubs[i].setTextColor(selected ? Color.parseColor("#DBEAFE") : textSecondary());
                mProfileCards[i].setEnabled(enabled);
                mProfileCards[i].setClickable(enabled);
                mProfileCards[i].setAlpha(enabled ? 1.0f : 0.48f);
            }

            for (int i = 0; i < mEqBtns.length; i++) {
                boolean selected = enabled && (i == eqPreset);
                mEqBtns[i].setBackground(rippleRounded(
                        selected ? accentStrong() : subtleBg(),
                        selected ? 0 : cardBorder(),
                        12));
                mEqBtns[i].setTextColor(selected ? Color.WHITE : textPrimary());
                mEqBtns[i].setEnabled(enabled);
                mEqBtns[i].setClickable(enabled);
                mEqBtns[i].setAlpha(enabled ? 1.0f : 0.48f);
            }

            mEqPreview.updateBands(
                    enabled ? DolbyEngine.getEqBandsForPreset(eqPreset) : new int[10],
                    enabled);
            mEqPreview.setAlpha(enabled ? 1.0f : 0.55f);

            if (mProfileCardView != null) mProfileCardView.setAlpha(enabled ? 1.0f : 0.72f);
            if (mEqCardView != null) mEqCardView.setAlpha(enabled ? 1.0f : 0.72f);
            if (mEnhancementsCardView != null) mEnhancementsCardView.setAlpha(enabled ? 1.0f : 0.72f);

            mDialogSwitch.setEnabled(enabled);
            mLevelerSwitch.setEnabled(enabled);
            mVirtSwitch.setEnabled(enabled);
            mBassSwitch.setEnabled(enabled);
            for (View r : mToggleRows) {
                if (r != null) {
                    r.setEnabled(enabled);
                    r.setClickable(enabled);
                    r.setAlpha(enabled ? 1.0f : 0.48f);
                }
            }

            mDialogSwitch.setChecked(enabled && DolbyEngine.getToggle(this, DolbyEngine.PARAM_DIALOG_ENHANCER, false));
            mLevelerSwitch.setChecked(enabled && DolbyEngine.getToggle(this, DolbyEngine.PARAM_VOLUME_LEVELER, false));
            mVirtSwitch.setChecked(enabled && DolbyEngine.getToggle(this, DolbyEngine.PARAM_HEADPHONE_VIRTUALIZER, true));
            mBassSwitch.setChecked(enabled && DolbyEngine.getToggle(this, DolbyEngine.PARAM_BASS_ENABLE, false));

            mStatusDot.setBackground(roundedBox(
                    (connected && enabled) ? Color.parseColor("#22C55E") : Color.parseColor("#94A3B8"),
                    0, 50));
            mDiagSummary.setText(connected
                    ? (enabled ? "DAX3 Hardware Engine • Active (Session 0)" : "DAX3 Hardware Engine • Standby")
                    : "DAX3 Hardware Engine • Disconnected");
            mDiagDetail.setText(engine.getStatusSummary());
        } finally {
            mUpdatingUi = false;
        }
    }

    private void notifyTile() {
        try {
            TileService.requestListeningState(this, new ComponentName(this, DolbyTileService.class));
        } catch (Throwable ignored) {
        }
    }

    /**
     * Lightweight visual bar chart preview of the active 10-band EQ curve.
     */
    private final class EqPreviewView extends View {
        private final Paint mBarPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint mTrackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint mLinePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint mLabelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF mRect = new RectF();
        private int[] mBands = new int[10];
        private boolean mActive = true;

        EqPreviewView() {
            super(DolbyActivity.this);
            setBackground(roundedBox(subtleBg(), cardBorder(), 14));
            mTrackPaint.setColor(mDark ? Color.parseColor("#2A3347") : Color.parseColor("#E2E8F0"));
            mLinePaint.setColor(mDark ? Color.parseColor("#475569") : Color.parseColor("#CBD5E1"));
            mLinePaint.setStrokeWidth(dp(1));
            mLabelPaint.setTextSize(dp(mCompact ? 9 : 10));
            mLabelPaint.setTextAlign(Paint.Align.CENTER);
            mLabelPaint.setColor(textSecondary());
        }

        void updateBands(int[] bands, boolean active) {
            mBands = bands;
            mActive = active;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            int w = getWidth();
            int h = getHeight();
            if (w <= 0 || h <= 0) return;

            int padX = dp(mCompact ? 8 : 14);
            int topY = dp(10);
            int bottomLabelH = dp(17);
            int chartH = Math.max(dp(24), h - topY - bottomLabelH - dp(6));
            float midY = topY + chartH * 0.5f;

            canvas.drawLine(padX, midY, w - padX, midY, mLinePaint);

            float colW = (w - padX * 2f) / 10f;
            float barW = Math.min(dp(14), colW * 0.44f);
            float radius = barW * 0.5f;

            if (mActive) {
                mBarPaint.setShader(new LinearGradient(
                        0, topY, 0, topY + chartH,
                        Color.parseColor("#60A5FA"), Color.parseColor("#2563EB"),
                        Shader.TileMode.CLAMP));
            } else {
                mBarPaint.setShader(null);
                mBarPaint.setColor(Color.parseColor("#64748B"));
            }

            for (int i = 0; i < 10; i++) {
                float cx = padX + colW * (i + 0.5f);
                mRect.set(cx - barW * 0.5f, topY, cx + barW * 0.5f, topY + chartH);
                canvas.drawRoundRect(mRect, radius, radius, mTrackPaint);

                int val = i < mBands.length ? mBands[i] : 0;
                float norm = Math.max(-1f, Math.min(1f, val / 96f));
                float yTarget = midY - norm * (chartH * 0.46f);
                float minBar = dp(3);
                float yTop = Math.min(midY, yTarget);
                float yBot = Math.max(midY, yTarget);
                if (yBot - yTop < minBar) {
                    yTop = midY - minBar * 0.5f;
                    yBot = midY + minBar * 0.5f;
                }
                mRect.set(cx - barW * 0.5f, yTop, cx + barW * 0.5f, yBot);
                canvas.drawRoundRect(mRect, radius, radius, mBarPaint);

                canvas.drawText(EQ_BAND_LABELS[i], cx, h - dp(5), mLabelPaint);
            }
        }
    }
}
