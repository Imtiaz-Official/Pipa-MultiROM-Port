package android.hardware.biometrics.face;
import android.hardware.biometrics.common.CommonProps;
public class SensorProps {
    public CommonProps commonProps;
    public byte sensorType;
    public boolean halControlsPreview, supportsDetectInteraction;
    public int enrollPreviewWidth, enrollPreviewHeight, previewDisplayId;
    public float enrollPreviewScale, enrollTranslationX, enrollTranslationY;
}
