package android.hardware.biometrics.face;
import android.os.*;
public interface IFace extends IInterface {
    SensorProps[] getSensorProps() throws RemoteException;
    ISession createSession(int sensorId, int userId, ISessionCallback cb) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
    abstract class Stub extends Binder implements IFace {
        public Stub() {}
        @Override public IBinder asBinder() { return this; }
    }
}
