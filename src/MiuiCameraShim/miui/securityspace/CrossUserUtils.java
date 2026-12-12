package miui.securityspace;

import android.content.Context;
import android.content.pm.PackageManager;

public final class CrossUserUtils {
    public static boolean checkUidPermission(Context ctx, String perm) {
        if (ctx == null || perm == null) return false;
        return ctx.checkCallingOrSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }
}
