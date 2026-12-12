package com.pipa.dolby;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.SystemClock;
import android.util.Log;

/**
 * Keeps the global session 0 AudioEffect (DAP_offload) attached and active
 * even when DolbyActivity is closed or swiped away from Recents.
 */
public final class DolbyService extends Service {
    private static final String TAG = "PipaDolby";
    private static final String CHANNEL_ID = "pipa_dolby_active";
    private static final int NOTIF_ID = 1001;
    private static final int RESTART_REQ_CODE = 1002;

    private BroadcastReceiver mScreenReceiver;

    public static void syncWithState(Context ctx) {
        if (ctx == null) {
            return;
        }
        Context app = ctx.getApplicationContext();
        Intent svc = new Intent(app, DolbyService.class);
        if (DolbyEngine.isSavedEnabled(app)) {
            try {
                app.startForegroundService(svc);
            } catch (Throwable t) {
                Log.w(TAG, "startForegroundService skipped: " + t.getMessage());
            }
        } else {
            try {
                app.stopService(svc);
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        ensureChannel();
        registerScreenReceiver();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!DolbyEngine.isSavedEnabled(this)) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }

        promoteToForeground();

        final Context appCtx = getApplicationContext();
        new Thread(() -> {
            try {
                DolbyEngine.get().reattachIfNeeded(appCtx);
            } catch (Throwable t) {
                Log.w(TAG, "DolbyService reattach failed", t);
            }
        }, "DolbyServiceSync").start();

        return START_STICKY;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        super.onTaskRemoved(rootIntent);
        if (!DolbyEngine.isSavedEnabled(this)) {
            return;
        }
        // Backup alarm revival in case Vivo Speedup/Recents cleaner force-stops the process.
        try {
            AlarmManager am = (AlarmManager) getSystemService(ALARM_SERVICE);
            if (am != null) {
                Intent restart = new Intent(getApplicationContext(), DolbyService.class);
                PendingIntent pi = PendingIntent.getForegroundService(
                        getApplicationContext(),
                        RESTART_REQ_CODE,
                        restart,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                am.setAndAllowWhileIdle(
                        AlarmManager.ELAPSED_REALTIME_WAKEUP,
                        SystemClock.elapsedRealtime() + 350L,
                        pi);
            }
        } catch (Throwable t) {
            Log.w(TAG, "onTaskRemoved restart alarm skipped: " + t.getMessage());
        }
    }

    @Override
    public void onDestroy() {
        unregisterScreenReceiver();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void ensureChannel() {
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm == null) {
                return;
            }
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "Dolby Atmos Background Engine",
                    NotificationManager.IMPORTANCE_MIN);
            ch.setDescription("Keeps Dolby Atmos DAX3 active after closing the app window");
            ch.setShowBadge(false);
            ch.enableVibration(false);
            ch.setSound(null, null);
            nm.createNotificationChannel(ch);
        } catch (Throwable t) {
            Log.w(TAG, "ensureChannel failed: " + t.getMessage());
        }
    }

    private void promoteToForeground() {
        try {
            int iconId = getResources().getIdentifier("ic_dolby_tile", "drawable", getPackageName());
            if (iconId == 0) {
                iconId = android.R.drawable.ic_media_play;
            }
            int prof = DolbyEngine.getProfile(this);
            Intent openIntent = new Intent(this, DolbyActivity.class);
            PendingIntent pi = PendingIntent.getActivity(
                    this, 0, openIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

            Notification notif = new Notification.Builder(this, CHANNEL_ID)
                    .setSmallIcon(iconId)
                    .setContentTitle("Dolby Atmos")
                    .setContentText("Active • " + DolbyEngine.profileName(prof))
                    .setContentIntent(pi)
                    .setOngoing(true)
                    .setOnlyAlertOnce(true)
                    .setShowWhen(false)
                    .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
                    .build();

            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } catch (Throwable t) {
            Log.w(TAG, "promoteToForeground failed: " + t.getMessage());
        }
    }

    private void registerScreenReceiver() {
        if (mScreenReceiver != null) {
            return;
        }
        mScreenReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                if (!DolbyEngine.isSavedEnabled(context)) {
                    return;
                }
                new Thread(() -> {
                    try {
                        DolbyEngine.get().recommitIfEnabled(context.getApplicationContext());
                    } catch (Throwable ignored) {
                    }
                }, "DolbyScreenRecommit").start();
            }
        };
        try {
            IntentFilter filter = new IntentFilter();
            filter.addAction(Intent.ACTION_SCREEN_ON);
            filter.addAction(Intent.ACTION_USER_PRESENT);
            registerReceiver(mScreenReceiver, filter);
        } catch (Throwable t) {
            Log.w(TAG, "registerScreenReceiver failed", t);
            mScreenReceiver = null;
        }
    }

    private void unregisterScreenReceiver() {
        if (mScreenReceiver != null) {
            try {
                unregisterReceiver(mScreenReceiver);
            } catch (Throwable ignored) {
            }
            mScreenReceiver = null;
        }
    }
}
