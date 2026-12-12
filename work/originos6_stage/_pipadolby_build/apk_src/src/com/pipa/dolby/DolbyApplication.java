package com.pipa.dolby;

import android.app.Application;
import android.content.ComponentName;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.AudioPlaybackConfiguration;
import android.os.Handler;
import android.os.Looper;
import android.service.quicksettings.TileService;
import android.util.Log;

import java.lang.reflect.Method;
import java.util.List;

/**
 * Persistent application holder so global session 0 AudioEffect stays attached
 * when the UI is closed, and re-commits ADSP DAP params on playback start or route changes.
 */
public final class DolbyApplication extends Application {
    private static final String TAG = "PipaDolby";
    private static final long RECOMMIT_DELAY_PLAYBACK_MS = 400L;
    private static final long RECOMMIT_DELAY_DEVICE_MS = 200L;
    private static final long RECOMMIT_COOLDOWN_MS = 1200L;

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private AudioManager mAudioManager;
    private Method mGetPlayerStateMethod;
    private boolean mWasPlaybackActive;
    private long mLastRecommitMs;

    private final Runnable mRecommitTask = () -> new Thread(() -> {
        long now = android.os.SystemClock.elapsedRealtime();
        if (now - mLastRecommitMs < RECOMMIT_COOLDOWN_MS) {
            return;
        }
        mLastRecommitMs = now;
        try {
            DolbyEngine.get().recommitIfEnabled(this);
        } catch (Throwable t) {
            Log.w(TAG, "Auto recommit failed", t);
        }
    }, "DolbyRecommit").start();

    private void scheduleRecommit(long delayMs) {
        mHandler.removeCallbacks(mRecommitTask);
        mHandler.postDelayed(mRecommitTask, delayMs);
    }

    private boolean isAnyPlaybackActive(List<AudioPlaybackConfiguration> configs) {
        if (configs != null && !configs.isEmpty()) {
            for (AudioPlaybackConfiguration cfg : configs) {
                try {
                    if (mGetPlayerStateMethod == null) {
                        mGetPlayerStateMethod = AudioPlaybackConfiguration.class.getMethod("getPlayerState");
                    }
                    int st = (Integer) mGetPlayerStateMethod.invoke(cfg);
                    if (st == 2) { // AudioPlaybackConfiguration.PLAYER_STATE_STARTED
                        return true;
                    }
                } catch (Throwable ignored) {
                }
            }
        }
        return mAudioManager != null && mAudioManager.isMusicActive();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        mAudioManager = (AudioManager) getSystemService(AUDIO_SERVICE);

        if (mAudioManager != null) {
            try {
                mAudioManager.registerAudioDeviceCallback(new AudioDeviceCallback() {
                    @Override
                    public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
                        scheduleRecommit(RECOMMIT_DELAY_DEVICE_MS);
                    }

                    @Override
                    public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
                        scheduleRecommit(RECOMMIT_DELAY_DEVICE_MS);
                    }
                }, mHandler);

                mAudioManager.registerAudioPlaybackCallback(new AudioManager.AudioPlaybackCallback() {
                    @Override
                    public void onPlaybackConfigChanged(List<AudioPlaybackConfiguration> configs) {
                        boolean active = isAnyPlaybackActive(configs);
                        if (active && !mWasPlaybackActive) {
                            scheduleRecommit(RECOMMIT_DELAY_PLAYBACK_MS);
                        }
                        mWasPlaybackActive = active;
                    }
                }, mHandler);
            } catch (Throwable t) {
                Log.w(TAG, "Failed registering audio callbacks", t);
            }
        }

        DolbyService.syncWithState(this);

        new Thread(() -> {
            try {
                // At boot, allow DMS HAL & Vivo's ~14s audioserver restart to settle;
                // on post-boot process start, apply immediately without waiting 3s.
                if (android.os.SystemClock.elapsedRealtime() < 45000L) {
                    Thread.sleep(3000);
                }
                DolbyEngine.get().applySavedState(this);
                DolbyEngine.get().ensureQsTileDefault(this);
                if (android.os.SystemClock.elapsedRealtime() < 45000L) {
                    Thread.sleep(15000);
                    DolbyEngine.get().reattachIfNeeded(this);
                }
                Log.i(TAG, "DolbyApplication active: " + DolbyEngine.get().getStatusSummary());
                mHandler.post(() -> {
                    try {
                        TileService.requestListeningState(this, new ComponentName(this, DolbyTileService.class));
                    } catch (Throwable ignored) {
                    }
                });
            } catch (Throwable t) {
                Log.e(TAG, "DolbyApplication init failed", t);
            }
        }, "DolbyInit").start();
    }
}
