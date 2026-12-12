#include <jni.h>
#include <sys/mman.h>
#include <unistd.h>
#include <android/log.h>
#include <cstring>
#include <vector>
#include "pipa_face_engine.h"

#define LOG_TAG "PipaFaceJNI"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

extern "C" {

JNIEXPORT jlong JNICALL
Java_com_pipa_facehal_FaceEngine_nativeInit(JNIEnv* env, jclass, jstring jDetPath, jstring jEmbPath) {
    const char* det = env->GetStringUTFChars(jDetPath, nullptr);
    const char* emb = env->GetStringUTFChars(jEmbPath, nullptr);
    auto* engine = new PipaFaceEngine();
    engine->SetCropMode(0);
    bool ok = engine->Init(det, emb, 4);
    env->ReleaseStringUTFChars(jDetPath, det);
    env->ReleaseStringUTFChars(jEmbPath, emb);
    if (!ok) {
        LOGE("Failed to initialize PipaFaceEngine models");
        delete engine;
        return 0;
    }
    LOGI("PipaFaceEngine initialized (embed_dim=%d)", engine->EmbeddingDim());
    return reinterpret_cast<jlong>(engine);
}

JNIEXPORT void JNICALL
Java_com_pipa_facehal_FaceEngine_nativeRelease(JNIEnv*, jclass, jlong handle) {
    auto* engine = reinterpret_cast<PipaFaceEngine*>(handle);
    if (engine) {
        delete engine;
    }
}

JNIEXPORT jint JNICALL
Java_com_pipa_facehal_FaceEngine_nativeProcessSharedFd(
        JNIEnv* env, jclass, jlong handle, jint fd, jint memSize,
        jint rawW, jint rawH, jint preferredRot, jfloatArray jOutEmb, jintArray jOutInfo) {
    auto* engine = reinterpret_cast<PipaFaceEngine*>(handle);
    if (!engine || fd < 0 || rawW <= 0 || rawH <= 0) {
        return PIPA_STATUS_ERROR;
    }
    size_t frame_bytes = (size_t)rawW * (size_t)rawH * 3 / 2;
    if ((size_t)memSize < frame_bytes) {
        LOGE("memSize %d < frame_bytes %zu", memSize, frame_bytes);
        return PIPA_STATUS_ERROR;
    }

    void* ptr = mmap(nullptr, (size_t)memSize, PROT_READ, MAP_SHARED, fd, 0);
    if (ptr == MAP_FAILED) {
        LOGE("mmap failed on fd=%d", fd);
        return PIPA_STATUS_ERROR;
    }
    std::vector<uint8_t> nv21(frame_bytes);
    std::memcpy(nv21.data(), ptr, frame_bytes);
    munmap(ptr, (size_t)memSize);

    auto res = engine->ProcessNv21(nv21.data(), rawW, rawH, preferredRot);

    if (jOutInfo) {
        jint info[3] = {
            res.box.rotation_deg,
            res.num_faces,
            (jint)(res.box.score * 1000.0f)
        };
        jsize len = env->GetArrayLength(jOutInfo);
        env->SetIntArrayRegion(jOutInfo, 0, len < 3 ? len : 3, info);
    }

    if (res.status == PIPA_STATUS_OK && jOutEmb) {
        jsize len = env->GetArrayLength(jOutEmb);
        jsize n = (jsize)res.embedding.size();
        if (len >= n) {
            env->SetFloatArrayRegion(jOutEmb, 0, n, res.embedding.data());
        } else {
            return PIPA_STATUS_ERROR;
        }
    }
    return (jint)res.status;
}

JNIEXPORT jfloat JNICALL
Java_com_pipa_facehal_FaceEngine_nativeCosineSimilarity(JNIEnv* env, jclass, jfloatArray jA, jfloatArray jB) {
    if (!jA || !jB) return -1.0f;
    jsize la = env->GetArrayLength(jA);
    jsize lb = env->GetArrayLength(jB);
    if (la <= 0 || la != lb) return -1.0f;
    jfloat* a = env->GetFloatArrayElements(jA, nullptr);
    jfloat* b = env->GetFloatArrayElements(jB, nullptr);
    float sim = PipaFaceEngine::CosineSimilarity(a, b, (int)la);
    env->ReleaseFloatArrayElements(jA, a, JNI_ABORT);
    env->ReleaseFloatArrayElements(jB, b, JNI_ABORT);
    return sim;
}

} // extern "C"
