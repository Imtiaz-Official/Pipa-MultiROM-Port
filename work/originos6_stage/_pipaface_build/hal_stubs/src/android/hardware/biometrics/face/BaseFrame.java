package android.hardware.biometrics.face;
public class BaseFrame {
    public byte acquiredInfo;
    public int vendorCode;
    public float pan, tilt, distance;
    public boolean isCancellable;
}
