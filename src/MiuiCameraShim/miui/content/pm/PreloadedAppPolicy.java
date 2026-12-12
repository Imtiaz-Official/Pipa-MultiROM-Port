package miui.content.pm;

import android.content.Context;
import android.content.pm.IPackageInstallObserver2;

public final class PreloadedAppPolicy {
    public static boolean installPreloadedDataApp(Context ctx, String pkg, IPackageInstallObserver2 obs, int flags) {
        return false;
    }
}
