package com.pipa.facehal;

public final class FaceEngine {
    static {
        System.loadLibrary("pipaface_shm");
    }

    private FaceEngine() {}

    public static native int nativeReadSharedFd(int fd, int memSize, byte[] outBuf, int copyLen);
}
