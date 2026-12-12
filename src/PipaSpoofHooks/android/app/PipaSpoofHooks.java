package android.app;

import android.content.ContentResolver;
import android.content.Context;
import android.os.Build;
import android.os.Process;
import android.provider.Settings;
import android.util.Log;
import java.lang.reflect.Field;

public final class PipaSpoofHooks {
    private static final String TAG = "PipaSpoof";
    private static final String PKG_PHOTOS = "com.google.android.apps.photos";
    private static volatile ContentResolver sPhotosResolver;

    private PipaSpoofHooks() {
    }

    public static void onNewApplication(Context context) {
        if (context == null) return;
        try {
            String pkg = context.getPackageName();
            if (pkg == null || pkg.isEmpty()) return;
            ContentResolver cr = context.getContentResolver();
            if (cr == null) return;

            if (PKG_PHOTOS.equals(pkg)) {
                sPhotosResolver = cr;
                if (Settings.Global.getInt(cr, "pipa_spoof_photos", 1) == 1) {
                    applyPixelXlSpoof();
                }
                return;
            }

            if (isSystemProtectedPackage(pkg)) return;

            if (Settings.Global.getInt(cr, "pipa_spoof_soc", 0) == 1) {
                setBuildField("SOC_MANUFACTURER", "QTI");
                setBuildField("SOC_MODEL", "SM8750-AB");
                setBuildField("HARDWARE", "qcom");
                setBuildField("BOARD", "sun");
            }

            int model = Settings.Global.getInt(cr, "pipa_spoof_device", 0);
            if (model == 1) {
                setBuildField("BRAND", "Xiaomi");
                setBuildField("MANUFACTURER", "Xiaomi");
                setBuildField("MODEL", "25032RP42C");
                setBuildField("DEVICE", "yudi");
                setBuildField("PRODUCT", "yudi_global");
                setBuildField("FINGERPRINT", "Xiaomi/yudi_global/yudi:16/BP2A.250605.031.A3/OS3.0.10.0.WOXMIXM:user/release-keys");
            } else if (model == 2) {
                setBuildField("BRAND", "Xiaomi");
                setBuildField("MANUFACTURER", "Xiaomi");
                setBuildField("MODEL", "24129PN74G");
                setBuildField("DEVICE", "xuanyuan");
                setBuildField("PRODUCT", "xuanyuan_global");
                setBuildField("FINGERPRINT", "Xiaomi/xuanyuan_global/xuanyuan:16/BP2A.250605.031.A3/OS3.0.10.0.WOAMIXM:user/release-keys");
            } else if (model == 3) {
                setBuildField("BRAND", "asus");
                setBuildField("MANUFACTURER", "asus");
                setBuildField("MODEL", "ASUS_AI2501");
                setBuildField("DEVICE", "ASUS_AI2501");
                setBuildField("PRODUCT", "WW_AI2501");
                setBuildField("FINGERPRINT", "asus/WW_AI2501/ASUS_AI2501:15/AP3A.240905.015.A2/35.0810.0420.130:user/release-keys");
            } else if (model == 4) {
                setBuildField("BRAND", "nubia");
                setBuildField("MANUFACTURER", "nubia");
                setBuildField("MODEL", "NX789J");
                setBuildField("DEVICE", "NX789J");
                setBuildField("PRODUCT", "NX789J");
                setBuildField("FINGERPRINT", "nubia/NX789J/NX789J:15/AQ3A.240812.002/20250101.000000:user/release-keys");
            }
        } catch (Throwable t) {
            Log.w(TAG, "Hook skipped: " + t.getMessage());
        }
    }

    public static Boolean overrideHasSystemFeature(String name) {
        if (name == null) return null;
        try {
            ContentResolver cr = sPhotosResolver;
            if (cr == null || Settings.Global.getInt(cr, "pipa_spoof_photos", 1) != 1) {
                return null;
            }
            if ("com.google.android.apps.photos.NEXUS_PRELOAD".equals(name)
                    || "com.google.android.feature.PIXEL_EXPERIENCE".equals(name)
                    || "com.google.android.feature.GOOGLE_BUILD".equals(name)
                    || "com.google.android.feature.GOOGLE_EXPERIENCE".equals(name)) {
                return Boolean.TRUE;
            }
            if (name.startsWith("com.google.android.feature.PIXEL_20")) {
                return Boolean.FALSE;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static boolean isSystemProtectedPackage(String pkg) {
        if (Process.myUid() < Process.FIRST_APPLICATION_UID) return true;
        return "android".equals(pkg)
                || pkg.startsWith("com.android.systemui")
                || pkg.startsWith("com.android.settings")
                || pkg.startsWith("com.android.camera")
                || pkg.startsWith("com.miui.")
                || pkg.startsWith("com.xiaomi.")
                || pkg.startsWith("com.zui.")
                || pkg.startsWith("com.lenovo.")
                || pkg.startsWith("com.motorola.")
                || pkg.startsWith("com.dolby.")
                || pkg.startsWith("com.pipa.")
                || pkg.startsWith("com.google.android.gms");
    }

    private static void applyPixelXlSpoof() {
        setBuildField("BRAND", "google");
        setBuildField("MANUFACTURER", "Google");
        setBuildField("PRODUCT", "marlin");
        setBuildField("DEVICE", "marlin");
        setBuildField("MODEL", "Pixel XL");
        setBuildField("HARDWARE", "marlin");
        setBuildField("BOARD", "marlin");
        setBuildField("ID", "NJH47F");
        setBuildField("FINGERPRINT", "google/marlin/marlin:7.1.2/NJH47F/4146041:user/release-keys");
    }

    private static void setBuildField(String name, String value) {
        try {
            Field f = Build.class.getDeclaredField(name);
            f.setAccessible(true);
            f.set(null, value);
        } catch (Throwable ignored) {
        }
    }
}
