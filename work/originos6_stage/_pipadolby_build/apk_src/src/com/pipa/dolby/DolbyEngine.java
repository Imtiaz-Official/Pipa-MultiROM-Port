package com.pipa.dolby;

import android.content.ContentResolver;
import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioManager;
import android.media.audiofx.AudioEffect;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.Log;

import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.UUID;

/**
 * Direct interface to pipa's vendor Dolby DAX3 AudioEffect (libhwdap.so)
 * running on global output mix (session 0).
 */
public final class DolbyEngine {
    private static final String TAG = "PipaDolby";

    public static final UUID EFFECT_TYPE_DAP =
            UUID.fromString("ec7178ec-e5e1-4432-a3f4-4657e6795210");
    public static final UUID EFFECT_UUID_DAP =
            UUID.fromString("9d4921da-8225-4f29-aefa-39537a04bcaa");

    private static final int PARAM_GROUP = 5;
    private static final int CMD_DS_ENABLE = 0;
    private static final int CMD_PROFILE_PARAM = 16777216;
    private static final int CMD_NUM_PROFILES = 50331648;
    private static final int CMD_SAVE_PARAMS = 150994944;
    private static final int CMD_PROFILE = 167772160;

    public static final int PROFILE_DYNAMIC = 0;
    public static final int PROFILE_MOVIE = 1;
    public static final int PROFILE_MUSIC = 2;
    public static final int PROFILE_CUSTOM = 3;

    public static final int PARAM_HEADPHONE_VIRTUALIZER = 101;
    public static final int PARAM_VOLUME_LEVELER = 103;
    public static final int PARAM_IEQ_PRESET = 104;
    public static final int PARAM_DIALOG_ENHANCER = 105;
    public static final int PARAM_GEQ_ENABLE = 106;
    public static final int PARAM_GEQ_BAND_GAINS = 110;
    public static final int PARAM_BASS_ENABLE = 111;

    private static final String PREF_NAME = "pipa_dolby_prefs";
    private static final String KEY_ENABLED = "enabled";
    private static final String KEY_PROFILE = "profile";
    private static final String KEY_DIALOG = "dialog_enhancer";
    private static final String KEY_LEVELER = "volume_leveler";
    private static final String KEY_VIRTUALIZER = "virtualizer";
    private static final String KEY_BASS = "bass_boost";
    private static final String KEY_EQ_PRESET = "eq_preset";
    private static final String KEY_QS_ADDED = "qs_added_v1";
    private static final String QS_TILE_SPEC = "custom(com.pipa.dolby/.DolbyTileService)";

    public static final String[] PROFILE_NAMES = {"Dynamic", "Movie", "Music", "Custom"};
    public static final String[] EQ_PRESET_NAMES = {"Flat", "Balanced", "Warm", "Detailed", "Bass Boost", "Vocal"};

    // 10-band curves (in 1/16 dB steps used by DAX3, e.g. 48 = +3.0 dB, -32 = -2.0 dB),
    // expanded to 20 DAX GEQ bands before sending.
    private static final int[][] EQ_PRESET_10BANDS = {
        {  0,   0,   0,   0,   0,   0,   0,   0,   0,   0}, // Flat
        { 32,  16,   0, -16,   0,  16,  32,  32,  16,  16}, // Balanced
        { 48,  32,  16,   0, -16, -16, -16,   0,   0,  16}, // Warm
        {-16,   0,   0,  16,  32,  48,  64,  64,  48,  32}, // Detailed
        { 80,  64,  48,  16,   0,   0,   0,  16,  16,  16}, // Bass Boost
        {-32, -16,   0,  32,  64,  64,  48,  16,   0, -16}, // Vocal
    };

    private static volatile DolbyEngine sInstance;

    private AudioEffect mEffect;
    private Method mSetParam;
    private Method mGetParam;
    private Method mSetParamInt;
    private int mNumProfiles = 4;
    private String mLastError = "none";

    private DolbyEngine() {
        try {
            mSetParam = AudioEffect.class.getMethod("setParameter", int.class, byte[].class);
            mGetParam = AudioEffect.class.getMethod("getParameter", int.class, byte[].class);
            mSetParamInt = AudioEffect.class.getMethod("setParameter", int.class, int.class);
        } catch (Throwable t) {
            Log.e(TAG, "AudioEffect reflection init failed", t);
            mLastError = t.toString();
        }
    }

    public static DolbyEngine get() {
        if (sInstance == null) {
            synchronized (DolbyEngine.class) {
                if (sInstance == null) {
                    sInstance = new DolbyEngine();
                }
            }
        }
        return sInstance;
    }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.createDeviceProtectedStorageContext()
                .getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE);
    }

    public synchronized boolean ensureConnected() {
        if (mEffect != null) {
            try {
                if (mEffect.hasControl()) {
                    return true;
                }
            } catch (IllegalStateException ignored) {
            }
            try {
                mEffect.release();
            } catch (Throwable ignored) {
            }
            mEffect = null;
        }
        try {
            Constructor<AudioEffect> ctor = AudioEffect.class.getDeclaredConstructor(
                    UUID.class, UUID.class, int.class, int.class);
            ctor.setAccessible(true);
            mEffect = ctor.newInstance(EFFECT_TYPE_DAP, EFFECT_UUID_DAP, 0, 0);
            int np = queryInt(CMD_NUM_PROFILES);
            if (np > 0 && np <= 16) {
                mNumProfiles = np;
            }
            mLastError = "ok (profiles=" + mNumProfiles + ", hasControl=" + mEffect.hasControl() + ")";
            Log.i(TAG, "Connected DAP on session 0: " + mLastError);
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "Failed to attach DAP effect on session 0", t);
            mLastError = t.getClass().getSimpleName() + ": " + t.getMessage();
            mEffect = null;
            return false;
        }
    }

    public synchronized void release() {
        if (mEffect != null) {
            try {
                mEffect.release();
            } catch (Throwable ignored) {
            }
            mEffect = null;
        }
    }

    public synchronized String getStatusSummary() {
        boolean connected = ensureConnected();
        boolean on = connected && getDsEnabled();
        int prof = connected ? getProfile() : -1;
        return "connected=" + connected
                + " enabled=" + on
                + " profile=" + prof + " (" + profileName(prof) + ")"
                + " numProfiles=" + mNumProfiles
                + " detail=" + mLastError;
    }

    public static String profileName(int id) {
        if (id >= 0 && id < PROFILE_NAMES.length) {
            return PROFILE_NAMES[id];
        }
        if (id == 8) {
            return "Voice";
        }
        return "Profile " + id;
    }

    private static int writeIntLE(int v, byte[] dst, int off) {
        dst[off] = (byte) (v & 0xff);
        dst[off + 1] = (byte) ((v >>> 8) & 0xff);
        dst[off + 2] = (byte) ((v >>> 16) & 0xff);
        dst[off + 3] = (byte) ((v >>> 24) & 0xff);
        return 4;
    }

    private static int readIntLE(byte[] src, int off) {
        return (src[off] & 0xff)
                | ((src[off + 1] & 0xff) << 8)
                | ((src[off + 2] & 0xff) << 16)
                | ((src[off + 3] & 0xff) << 24);
    }

    private int queryInt(int cmd) {
        if (mEffect == null || mGetParam == null) {
            return -1;
        }
        try {
            byte[] buf = new byte[12];
            writeIntLE(cmd, buf, 0);
            int rc = (Integer) mGetParam.invoke(mEffect, cmd + PARAM_GROUP, buf);
            if (rc < 0) {
                Log.w(TAG, "getParameter(" + cmd + ") rc=" + rc);
                return -1;
            }
            return readIntLE(buf, 0);
        } catch (Throwable t) {
            Log.e(TAG, "queryInt(" + cmd + ") failed", t);
            return -1;
        }
    }

    private boolean sendCmdInt(int cmd, int value) {
        if (!ensureConnected() || mSetParam == null) {
            return false;
        }
        try {
            byte[] buf = new byte[12];
            int p = 0;
            p += writeIntLE(cmd, buf, p);
            p += writeIntLE(1, buf, p);
            writeIntLE(value, buf, p);
            int rc = (Integer) mSetParam.invoke(mEffect, PARAM_GROUP, buf);
            if (rc < 0) {
                Log.w(TAG, "setParameter(" + cmd + "=" + value + ") rc=" + rc);
                mLastError = "setParam rc=" + rc;
                return false;
            }
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "sendCmdInt failed", t);
            mLastError = t.toString();
            return false;
        }
    }

    private boolean sendProfileParam(int profile, int paramId, int[] values) {
        if (!ensureConnected() || mSetParam == null) {
            return false;
        }
        if (profile < 0 || profile >= mNumProfiles) {
            return false;
        }
        try {
            byte[] buf = new byte[(values.length + 4) * 4];
            int p = 0;
            p += writeIntLE(CMD_PROFILE_PARAM, buf, p);
            p += writeIntLE(values.length + 1, buf, p);
            p += writeIntLE(profile, buf, p);
            p += writeIntLE(paramId, buf, p);
            for (int v : values) {
                p += writeIntLE(v, buf, p);
            }
            int rc = (Integer) mSetParam.invoke(mEffect, PARAM_GROUP, buf);
            if (rc < 0) {
                Log.w(TAG, "sendProfileParam(p=" + profile + ", id=" + paramId + ") rc=" + rc);
                mLastError = "profParam rc=" + rc;
                return false;
            }
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "sendProfileParam failed", t);
            mLastError = t.toString();
            return false;
        }
    }

    private void saveHalParams() {
        if (mEffect != null && mSetParamInt != null) {
            try {
                mSetParamInt.invoke(mEffect, PARAM_GROUP, CMD_SAVE_PARAMS);
            } catch (Throwable ignored) {
            }
        }
    }

    public synchronized boolean getDsEnabled() {
        if (!ensureConnected()) {
            return false;
        }
        try {
            return queryInt(CMD_DS_ENABLE) > 0 && mEffect.getEnabled();
        } catch (Throwable t) {
            return false;
        }
    }

    public synchronized int getProfile() {
        if (!ensureConnected()) {
            return PROFILE_DYNAMIC;
        }
        int p = queryInt(CMD_PROFILE);
        return p >= 0 ? p : PROFILE_DYNAMIC;
    }

    public synchronized boolean setEnabled(Context ctx, boolean enable) {
        prefs(ctx).edit().putBoolean(KEY_ENABLED, enable).apply();
        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        if (am != null) {
            try {
                am.setParameters("dolby_mode=" + enable);
            } catch (Throwable t) {
                Log.w(TAG, "setParameters dolby_mode failed", t);
            }
        }
        if (!ensureConnected()) {
            return false;
        }
        boolean ok = sendCmdInt(CMD_DS_ENABLE, enable ? 1 : 0);
        if (!enable) {
            int prof = getProfile(ctx);
            sendProfileParam(prof, PARAM_DIALOG_ENHANCER, new int[]{0});
            sendProfileParam(prof, PARAM_VOLUME_LEVELER, new int[]{0});
            sendProfileParam(prof, PARAM_HEADPHONE_VIRTUALIZER, new int[]{0});
            sendProfileParam(prof, PARAM_BASS_ENABLE, new int[]{0});
            sendProfileParam(prof, PARAM_GEQ_ENABLE, new int[]{0});
        }
        try {
            mEffect.setEnabled(enable);
        } catch (Throwable t) {
            Log.w(TAG, "AudioEffect.setEnabled(" + enable + ") failed", t);
            mLastError = t.toString();
            ok = false;
        }
        saveHalParams();
        return ok;
    }

    public synchronized boolean setProfile(Context ctx, int profile) {
        int clamped = Math.max(0, Math.min(profile, Math.max(0, mNumProfiles - 1)));
        prefs(ctx).edit().putInt(KEY_PROFILE, clamped).apply();
        boolean ok = sendCmdInt(CMD_PROFILE, clamped);
        saveHalParams();
        return ok;
    }

    public synchronized boolean setToggle(Context ctx, int paramId, boolean on) {
        String key = keyForParam(paramId);
        if (key != null) {
            prefs(ctx).edit().putBoolean(key, on).apply();
        }
        int profile = getProfile(ctx);
        boolean ok = sendProfileParam(profile, paramId, new int[]{on ? 1 : 0});
        saveHalParams();
        return ok;
    }

    public synchronized boolean setEqPreset(Context ctx, int presetIndex) {
        int idx = Math.max(0, Math.min(presetIndex, EQ_PRESET_10BANDS.length - 1));
        prefs(ctx).edit().putInt(KEY_EQ_PRESET, idx).apply();
        int profile = getProfile(ctx);
        boolean geqOn = (idx != 0);
        boolean ok1 = sendProfileParam(profile, PARAM_GEQ_ENABLE, new int[]{geqOn ? 1 : 0});
        int[] src10 = EQ_PRESET_10BANDS[idx];
        int[] bands20 = new int[20];
        for (int i = 0; i < 10; i++) {
            bands20[i * 2] = src10[i];
            bands20[i * 2 + 1] = src10[i];
        }
        boolean ok2 = sendProfileParam(profile, PARAM_GEQ_BAND_GAINS, bands20);
        saveHalParams();
        return ok1 && ok2;
    }

    public synchronized void reattachIfNeeded(Context ctx) {
        boolean need = (mEffect == null);
        if (!need) {
            try {
                if (!mEffect.hasControl()) {
                    need = true;
                } else if (isSavedEnabled(ctx) && !mEffect.getEnabled()) {
                    need = true;
                }
            } catch (Throwable t) {
                need = true;
            }
        }
        if (need) {
            release();
            applySavedState(ctx);
        }
        ensureQsTileDefault(ctx);
    }

    /**
     * Force-recommits enabled DAX3 state to ADSP when playback resumes from standby
     * or when audio output routing changes (bypasses EffectQdspDap::setEnabled caching).
     */
    public synchronized void recommitIfEnabled(Context ctx) {
        if (!isSavedEnabled(ctx)) {
            return;
        }
        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        if (am != null) {
            try {
                am.setParameters("dolby_mode=true");
            } catch (Throwable ignored) {
            }
        }
        if (!ensureConnected()) {
            return;
        }
        // Bypass EffectQdspDap::setEnabled no-op guard so QdspDriver::setEnabled(true)
        // re-pushes DAX3 calibration to newly opened ADSP COPP after standby/route changes.
        try {
            mEffect.setEnabled(false);
        } catch (Throwable ignored) {
        }
        applySavedState(ctx);
    }

    public void ensureQsTileDefault(Context ctx) {
        SharedPreferences sp = prefs(ctx);
        if (sp.getBoolean(KEY_QS_ADDED, false)) {
            return;
        }
        try {
            ContentResolver cr = ctx.getContentResolver();
            String cur = Settings.Secure.getString(cr, "sysui_qs_tiles");
            if (TextUtils.isEmpty(cur) || "default".equals(cur)) {
                return;
            }
            if (!cur.contains(QS_TILE_SPEC)) {
                Settings.Secure.putString(cr, "sysui_qs_tiles", cur + "," + QS_TILE_SPEC);
                Log.i(TAG, "Added " + QS_TILE_SPEC + " to sysui_qs_tiles");
            }
            sp.edit().putBoolean(KEY_QS_ADDED, true).apply();
        } catch (Throwable t) {
            Log.w(TAG, "ensureQsTileDefault skipped: " + t.getMessage());
        }
    }

    public synchronized void setEnabledAndRestore(Context ctx, boolean enable) {
        prefs(ctx).edit().putBoolean(KEY_ENABLED, enable).apply();
        if (enable) {
            applySavedState(ctx);
        } else {
            setEnabled(ctx, false);
        }
    }

    public synchronized void applySavedState(Context ctx) {
        SharedPreferences sp = prefs(ctx);
        boolean on = sp.getBoolean(KEY_ENABLED, true);
        int prof = sp.getInt(KEY_PROFILE, PROFILE_DYNAMIC);
        boolean dlg = sp.getBoolean(KEY_DIALOG, false);
        boolean lvl = sp.getBoolean(KEY_LEVELER, false);
        boolean virt = sp.getBoolean(KEY_VIRTUALIZER, true);
        boolean bass = sp.getBoolean(KEY_BASS, false);
        int eq = sp.getInt(KEY_EQ_PRESET, 0);

        setEnabled(ctx, on);
        if (on) {
            setProfile(ctx, prof);
            sendProfileParam(prof, PARAM_DIALOG_ENHANCER, new int[]{dlg ? 1 : 0});
            sendProfileParam(prof, PARAM_VOLUME_LEVELER, new int[]{lvl ? 1 : 0});
            sendProfileParam(prof, PARAM_HEADPHONE_VIRTUALIZER, new int[]{virt ? 1 : 0});
            sendProfileParam(prof, PARAM_BASS_ENABLE, new int[]{bass ? 1 : 0});
            if (eq != 0) {
                setEqPreset(ctx, eq);
            } else {
                sendProfileParam(prof, PARAM_GEQ_ENABLE, new int[]{0});
                sendProfileParam(prof, PARAM_GEQ_BAND_GAINS, new int[20]);
            }
            saveHalParams();
        }
    }

    public static boolean isSavedEnabled(Context ctx) {
        return prefs(ctx).getBoolean(KEY_ENABLED, true);
    }

    public static int getProfile(Context ctx) {
        return prefs(ctx).getInt(KEY_PROFILE, PROFILE_DYNAMIC);
    }

    public static boolean getToggle(Context ctx, int paramId, boolean defVal) {
        String key = keyForParam(paramId);
        return key != null ? prefs(ctx).getBoolean(key, defVal) : defVal;
    }

    public static int[] getEqBandsForPreset(int idx) {
        int clamped = Math.max(0, Math.min(idx, EQ_PRESET_10BANDS.length - 1));
        return EQ_PRESET_10BANDS[clamped].clone();
    }

    public static int getEqPreset(Context ctx) {
        return prefs(ctx).getInt(KEY_EQ_PRESET, 0);
    }

    private static String keyForParam(int paramId) {
        switch (paramId) {
            case PARAM_DIALOG_ENHANCER:
                return KEY_DIALOG;
            case PARAM_VOLUME_LEVELER:
                return KEY_LEVELER;
            case PARAM_HEADPHONE_VIRTUALIZER:
                return KEY_VIRTUALIZER;
            case PARAM_BASS_ENABLE:
                return KEY_BASS;
            default:
                return null;
        }
    }
}
