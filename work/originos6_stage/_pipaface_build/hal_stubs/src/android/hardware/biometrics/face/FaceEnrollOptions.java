package android.hardware.biometrics.face;
import android.hardware.biometrics.common.OperationContext;
import android.hardware.common.NativeHandle;
import android.hardware.keymaster.HardwareAuthToken;
public class FaceEnrollOptions {
    public HardwareAuthToken hardwareAuthToken;
    public byte enrollmentType;
    public byte[] features;
    public NativeHandle nativeHandlePreview;
    public OperationContext context;
}
