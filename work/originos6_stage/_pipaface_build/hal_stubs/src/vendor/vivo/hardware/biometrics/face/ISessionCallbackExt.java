package vendor.vivo.hardware.biometrics.face;
import android.os.*;
public interface ISessionCallbackExt extends IInterface {
    void onFaceAlgorithmResult(int command, int result, int extras, String bundle) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
}
