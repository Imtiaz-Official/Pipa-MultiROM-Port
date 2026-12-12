package android.hardware.biometrics.common;
import android.os.*;
public interface ICancellationSignal extends IInterface {
    void cancel() throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
    abstract class Stub extends Binder implements ICancellationSignal {
        public Stub() {}
        @Override public IBinder asBinder() { return this; }
    }
}
