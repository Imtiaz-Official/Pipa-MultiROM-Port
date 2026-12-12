package com.pipa.dolby;

import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.service.quicksettings.TileService;
import android.util.Log;

/**
 * Restores persisted Dolby Atmos state once audioserver & DMS HAL are ready after boot.
 */
public final class BootReceiver extends BroadcastReceiver {
    private static final String TAG = "PipaDolby";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent != null ? intent.getAction() : null;
        if (!Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(action)
                && !Intent.ACTION_BOOT_COMPLETED.equals(action)) {
            return;
        }
        final PendingResult pr = goAsync();
        final Context appCtx = context.getApplicationContext();
        new Thread(() -> {
            try {
                // Allow vendor.dolby.hardware.dms@2.0-service + audioserver to settle
                Thread.sleep(1500);
                DolbyEngine.get().applySavedState(appCtx);
                DolbyService.syncWithState(appCtx);
                Log.i(TAG, "Restored Dolby state on " + action + ": " + DolbyEngine.get().getStatusSummary());
                new Handler(Looper.getMainLooper()).post(() -> {
                    try {
                        TileService.requestListeningState(appCtx, new ComponentName(appCtx, DolbyTileService.class));
                    } catch (Throwable ignored) {
                    }
                });
            } catch (Throwable t) {
                Log.e(TAG, "Boot restore failed", t);
            } finally {
                pr.finish();
            }
        }, "DolbyBootRestore").start();
    }
}
