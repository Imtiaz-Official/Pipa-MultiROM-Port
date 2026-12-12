#include <jni.h>
#include <sys/mman.h>

JNIEXPORT jint JNICALL
Java_com_pipa_facehal_FaceEngine_nativeReadSharedFd(
        JNIEnv* env, jclass cls, jint fd, jint memSize, jbyteArray jOutBuf, jint copyLen) {
    (void)cls;
    if (fd < 0 || memSize <= 0 || copyLen <= 0 || !jOutBuf) return -1;
    if (memSize < copyLen) return -2;
    jsize arrLen = (*env)->GetArrayLength(env, jOutBuf);
    if (arrLen < copyLen) return -3;

    void* ptr = mmap(NULL, (size_t)memSize, PROT_READ, MAP_SHARED, fd, 0);
    if (ptr == MAP_FAILED) return -4;

    (*env)->SetByteArrayRegion(env, jOutBuf, 0, copyLen, (const jbyte*)ptr);
    munmap(ptr, (size_t)memSize);
    return 0;
}
