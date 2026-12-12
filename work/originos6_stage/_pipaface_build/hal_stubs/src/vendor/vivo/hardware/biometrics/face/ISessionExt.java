package vendor.vivo.hardware.biometrics.face;
import android.hardware.biometrics.face.ISession;
import android.hardware.common.NativeHandle;
import android.os.*;
public interface ISessionExt extends IInterface {
    void sendCommand(int cmd, int extra, int param, String bundle) throws RemoteException;
    void obtainISession(ISession session, ISessionCallbackExt cb) throws RemoteException;
    void sendhandle(NativeHandle handle) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
    abstract class Stub extends Binder implements ISessionExt {
        public Stub() {}
        @Override public IBinder asBinder() { return this; }
    }
}
