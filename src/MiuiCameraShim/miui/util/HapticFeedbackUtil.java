package miui.util;

import android.content.Context;
import android.net.Uri;
import android.os.VibrationAttributes;

public class HapticFeedbackUtil {
    public HapticFeedbackUtil(Context context, boolean once) {
    }

    public static boolean isSupportLinearMotorVibrate() {
        return false;
    }

    public static boolean isSupportLinearMotorVibrate(int id) {
        return false;
    }

    public boolean isSupportExtHapticFeedback(int id) {
        return false;
    }

    public boolean performExtHapticFeedback(int id) {
        return false;
    }

    public boolean performExtHapticFeedback(int id, double gain, String reason) {
        return false;
    }

    public boolean performExtHapticFeedback(int id, int flag) {
        return false;
    }

    public boolean performExtHapticFeedback(int id, int flag, boolean always) {
        return false;
    }

    public boolean performExtHapticFeedback(int id, boolean always) {
        return false;
    }

    public boolean performExtHapticFeedback(Uri uri) {
        return false;
    }

    public boolean performExtHapticFeedback(Uri uri, boolean always) {
        return false;
    }

    public boolean performExtHapticFeedback(VibrationAttributes attrs, int id) {
        return false;
    }

    public boolean performExtHapticFeedback(VibrationAttributes attrs, int id, boolean always) {
        return false;
    }

    public boolean performHapticFeedback(int id, double gain, String reason) {
        return false;
    }

    public boolean performHapticFeedback(int id, boolean always) {
        return false;
    }

    public boolean performHapticFeedback(int id, boolean always, int effect) {
        return false;
    }

    public boolean performHapticFeedback(VibrationAttributes attrs, int id, double gain, String reason) {
        return false;
    }

    public boolean performHapticFeedback(VibrationAttributes attrs, int id, boolean always) {
        return false;
    }

    public boolean performHapticFeedback(VibrationAttributes attrs, int id, boolean always, int effect) {
        return false;
    }

    public void release() {
    }

    public void stop() {
    }
}
