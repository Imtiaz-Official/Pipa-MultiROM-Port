from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(r"c:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa")
BUILD = ROOT / "work" / "originos6_stage" / "_pipaface_build"
STUBS_SRC = BUILD / "hal_stubs" / "src"
HAL_SRC = BUILD / "hal_src" / "src"
SDK = Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"
BT = SDK / "build-tools" / "36.1.0"
ANDROID_JAR = SDK / "platforms" / "android-36" / "android.jar"
SMALI_OUT = ROOT / "work" / "originos6_stage" / "_smali" / "services" / "smali_classes3"

STUB_FILES = {
    "android/util/Slog.java": """
package android.util;
public final class Slog {
    public static int d(String t, String m) { return 0; }
    public static int i(String t, String m) { return 0; }
    public static int w(String t, String m) { return 0; }
    public static int w(String t, String m, Throwable tr) { return 0; }
    public static int e(String t, String m) { return 0; }
    public static int e(String t, String m, Throwable tr) { return 0; }
}
""",
    "android/os/Environment.java": """
package android.os;
import java.io.File;
public class Environment {
    public static File getDataSystemDeDirectory(int userId) { return null; }
}
""",
    "android/os/UserHandle.java": """
package android.os;
public final class UserHandle {
    public static final UserHandle SYSTEM = new UserHandle();
}
""",
    "android/content/Context.java": """
package android.content;
import android.os.UserHandle;
public abstract class Context {
    public static final int BIND_AUTO_CREATE = 1;
    public static final int BIND_IMPORTANT = 64;
    public abstract Context getApplicationContext();
    public abstract boolean bindServiceAsUser(Intent service, ServiceConnection conn, int flags, UserHandle user);
}
""",
    "android/hardware/common/NativeHandle.java": """
package android.hardware.common;
public class NativeHandle {}
""",
    "android/hardware/keymaster/HardwareAuthToken.java": """
package android.hardware.keymaster;
public class HardwareAuthToken {}
""",
    "android/hardware/biometrics/common/ComponentInfo.java": """
package android.hardware.biometrics.common;
public class ComponentInfo {
    public String componentId, hardwareVersion, firmwareVersion, serialNumber, softwareVersion;
}
""",
    "android/hardware/biometrics/common/CommonProps.java": """
package android.hardware.biometrics.common;
public class CommonProps {
    public int sensorId;
    public byte sensorStrength;
    public int maxEnrollmentsPerUser;
    public ComponentInfo[] componentInfo;
}
""",
    "android/hardware/biometrics/common/OperationContext.java": """
package android.hardware.biometrics.common;
public class OperationContext {}
""",
    "android/hardware/biometrics/common/ICancellationSignal.java": """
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
""",
    "android/hardware/biometrics/face/BaseFrame.java": """
package android.hardware.biometrics.face;
public class BaseFrame {
    public byte acquiredInfo;
    public int vendorCode;
    public float pan, tilt, distance;
    public boolean isCancellable;
}
""",
    "android/hardware/biometrics/face/EnrollmentFrame.java": """
package android.hardware.biometrics.face;
public class EnrollmentFrame {
    public BaseFrame data;
    public byte stage;
}
""",
    "android/hardware/biometrics/face/AuthenticationFrame.java": """
package android.hardware.biometrics.face;
public class AuthenticationFrame {
    public BaseFrame data;
}
""",
    "android/hardware/biometrics/face/EnrollmentStageConfig.java": """
package android.hardware.biometrics.face;
public class EnrollmentStageConfig {}
""",
    "android/hardware/biometrics/face/FaceEnrollOptions.java": """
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
""",
    "android/hardware/biometrics/face/SensorProps.java": """
package android.hardware.biometrics.face;
import android.hardware.biometrics.common.CommonProps;
public class SensorProps {
    public CommonProps commonProps;
    public byte sensorType;
    public boolean halControlsPreview, supportsDetectInteraction;
    public int enrollPreviewWidth, enrollPreviewHeight, previewDisplayId;
    public float enrollPreviewScale, enrollTranslationX, enrollTranslationY;
}
""",
    "android/hardware/biometrics/face/ISessionCallback.java": """
package android.hardware.biometrics.face;
import android.hardware.keymaster.HardwareAuthToken;
import android.os.*;
public interface ISessionCallback extends IInterface {
    void onChallengeGenerated(long challenge) throws RemoteException;
    void onChallengeRevoked(long challenge) throws RemoteException;
    void onAcquired(int acquiredInfo, int vendorCode) throws RemoteException;
    void onError(byte error, int vendorCode) throws RemoteException;
    void onEnrollmentProgress(int enrollmentId, int remaining) throws RemoteException;
    void onAuthenticationSucceeded(int enrollmentId, HardwareAuthToken hat) throws RemoteException;
    void onAuthenticationFailed() throws RemoteException;
    void onLockoutTimed(long durationMillis) throws RemoteException;
    void onLockoutPermanent() throws RemoteException;
    void onLockoutCleared() throws RemoteException;
    void onInteractionDetected() throws RemoteException;
    void onEnrollmentsEnumerated(int[] enrollmentIds) throws RemoteException;
    void onFeaturesRetrieved(byte[] features) throws RemoteException;
    void onFeatureSet(byte feature) throws RemoteException;
    void onEnrollmentsRemoved(int[] enrollmentIds) throws RemoteException;
    void onAuthenticatorIdRetrieved(long authenticatorId) throws RemoteException;
    void onAuthenticatorIdInvalidated(long newAuthenticatorId) throws RemoteException;
    void onSessionClosed() throws RemoteException;
    void onAuthenticationFrame(AuthenticationFrame frame) throws RemoteException;
    void onEnrollmentFrame(EnrollmentFrame frame) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
}
""",
    "android/hardware/biometrics/face/ISession.java": """
package android.hardware.biometrics.face;
import android.hardware.biometrics.common.*;
import android.hardware.common.NativeHandle;
import android.hardware.keymaster.HardwareAuthToken;
import android.os.*;
public interface ISession extends IInterface {
    void generateChallenge() throws RemoteException;
    void revokeChallenge(long challenge) throws RemoteException;
    EnrollmentStageConfig[] getEnrollmentConfig(byte enrollmentType) throws RemoteException;
    ICancellationSignal enroll(HardwareAuthToken hat, byte enrollmentType, byte[] features, NativeHandle previewSurface) throws RemoteException;
    ICancellationSignal authenticate(long operationId) throws RemoteException;
    ICancellationSignal detectInteraction() throws RemoteException;
    void enumerateEnrollments() throws RemoteException;
    void removeEnrollments(int[] enrollmentIds) throws RemoteException;
    void getFeatures() throws RemoteException;
    void setFeature(HardwareAuthToken hat, byte feature, boolean enabled) throws RemoteException;
    void getAuthenticatorId() throws RemoteException;
    void invalidateAuthenticatorId() throws RemoteException;
    void resetLockout(HardwareAuthToken hat) throws RemoteException;
    void close() throws RemoteException;
    ICancellationSignal authenticateWithContext(long operationId, OperationContext context) throws RemoteException;
    ICancellationSignal enrollWithContext(HardwareAuthToken hat, byte enrollmentType, byte[] features, NativeHandle previewSurface, OperationContext context) throws RemoteException;
    ICancellationSignal detectInteractionWithContext(OperationContext context) throws RemoteException;
    void onContextChanged(OperationContext context) throws RemoteException;
    ICancellationSignal enrollWithOptions(FaceEnrollOptions options) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
    abstract class Stub extends Binder implements ISession {
        public Stub() {}
        @Override public IBinder asBinder() { return this; }
    }
}
""",
    "android/hardware/biometrics/face/IFace.java": """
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
""",
    "vendor/vivo/hardware/biometrics/face/ISessionCallbackExt.java": """
package vendor.vivo.hardware.biometrics.face;
import android.os.*;
public interface ISessionCallbackExt extends IInterface {
    void onFaceAlgorithmResult(int command, int result, int extras, String bundle) throws RemoteException;
    int getInterfaceVersion() throws RemoteException;
    String getInterfaceHash() throws RemoteException;
}
""",
    "vendor/vivo/hardware/biometrics/face/ISessionExt.java": """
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
""",
    "com/android/server/biometrics/HardwareAuthTokenUtils.java": """
package com.android.server.biometrics;
import android.hardware.keymaster.HardwareAuthToken;
public class HardwareAuthTokenUtils {
    public static HardwareAuthToken toHardwareAuthToken(byte[] array) { return null; }
}
""",
    "com/android/server/biometrics/sensors/face/IVivoFaceService.java": """
package com.android.server.biometrics.sensors.face;
import java.io.FileDescriptor;
public interface IVivoFaceService {
    FileDescriptor getShareMemoryFd(int size, String opPackageName);
}
""",
}


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(x) for x in cmd))
    subprocess.run([str(x) for x in cmd], check=True)


def main() -> None:
    if STUBS_SRC.exists():
        shutil.rmtree(STUBS_SRC)
    for rel, code in STUB_FILES.items():
        p = STUBS_SRC / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code.lstrip(), encoding="utf-8", newline="\n")

    obj = BUILD / "hal_obj"
    if obj.exists():
        shutil.rmtree(obj)
    stub_cls = obj / "stub_cls"
    hal_cls = obj / "hal_cls"
    dex_dir = obj / "dex"
    stub_cls.mkdir(parents=True)
    hal_cls.mkdir(parents=True)
    dex_dir.mkdir(parents=True)

    javac_exe = Path(shutil.which("javac") or "javac")
    stub_java = sorted(str(p) for p in STUBS_SRC.rglob("*.java"))
    run([javac_exe, "--release", "17", "-cp", ANDROID_JAR, "-d", stub_cls, *stub_java])

    hal_java = sorted(str(p) for p in HAL_SRC.rglob("*.java"))
    run([javac_exe, "--release", "17", "-cp", f"{stub_cls}{os.pathsep}{ANDROID_JAR}", "-d", hal_cls, *hal_java])

    hal_class_files = sorted(str(p) for p in hal_cls.rglob("*.class"))
    run([
        BT / "d8.bat",
        "--release",
        "--min-api", "31",
        "--classpath", str(stub_cls),
        "--lib", str(ANDROID_JAR),
        "--output", str(dex_dir),
        *hal_class_files,
    ])

    # Package classes.dex into a dummy apk/jar so apktool baksmalis it cleanly into smali
    dummy_jar = obj / "hal_dex.jar"
    import zipfile
    with zipfile.ZipFile(dummy_jar, "w") as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_STORED)

    bak_out = obj / "bak_out"
    run([ROOT / "tools" / "bin" / "apktool.cmd", "d", "-f", "-o", str(bak_out), str(dummy_jar)])

    dst_pkg = SMALI_OUT / "com" / "pipa" / "face"
    if dst_pkg.exists():
        shutil.rmtree(dst_pkg)
    src_pkg = bak_out / "smali" / "com" / "pipa" / "face"
    shutil.copytree(src_pkg, dst_pkg)
    copied = sorted(p.name for p in dst_pkg.glob("*.smali"))
    print("Generated HAL smali files in services/smali_classes3/com/pipa/face:", copied)


if __name__ == "__main__":
    main()
