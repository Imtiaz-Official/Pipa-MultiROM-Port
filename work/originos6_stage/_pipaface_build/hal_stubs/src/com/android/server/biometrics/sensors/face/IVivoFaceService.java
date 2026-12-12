package com.android.server.biometrics.sensors.face;
import java.io.FileDescriptor;
public interface IVivoFaceService {
    FileDescriptor getShareMemoryFd(int size, String opPackageName);
}
