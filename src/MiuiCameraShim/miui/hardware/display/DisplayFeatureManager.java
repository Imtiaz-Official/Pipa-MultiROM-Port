package miui.hardware.display;

public final class DisplayFeatureManager {
    private static final DisplayFeatureManager INSTANCE = new DisplayFeatureManager();

    public static DisplayFeatureManager getInstance() {
        return INSTANCE;
    }

    public void setScreenEffect(int mode, int value) {
    }
}
