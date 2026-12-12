#include "pipa_face_engine.h"
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <vector>

static std::vector<uint8_t> ReadFile(const char* p) {
    FILE* f = fopen(p, "rb");
    if (!f) return {};
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    std::vector<uint8_t> buf((size_t)sz);
    fread(buf.data(), 1, (size_t)sz, f);
    fclose(f);
    return buf;
}

int main(int argc, char** argv) {
    if (argc < 5) {
        printf("Usage: pipa_face_test <det.tflite> <emb.tflite> <crop_mode 0|1> <img1.rgb w h> [img2.rgb w h ...]\n");
        return 1;
    }
    PipaFaceEngine engine;
    if (!engine.Init(argv[1], argv[2], 4)) {
        printf("Engine init failed!\n");
        return 2;
    }
    engine.SetCropMode(atoi(argv[3]));

    struct Sample { std::string name; std::vector<float> emb; };
    std::vector<Sample> samples;

    for (int i = 4; i + 2 < argc; i += 3) {
        const char* path = argv[i];
        int w = atoi(argv[i + 1]);
        int h = atoi(argv[i + 2]);
        auto rgb = ReadFile(path);
        if (rgb.size() != (size_t)w * h * 3) {
            printf("Skip %s (size %zu != %d)\n", path, rgb.size(), w * h * 3);
            continue;
        }
        auto t0 = std::chrono::steady_clock::now();
        auto res = engine.ProcessRgb(rgb.data(), w, h, 0);
        auto t1 = std::chrono::steady_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        printf("[%s] status=%d faces=%d score=%.3f box=(%.1f,%.1f)-(%.1f,%.1f) eye0=(%.1f,%.1f) eye1=(%.1f,%.1f) %.1fms\n",
               path, (int)res.status, res.num_faces, res.box.score,
               res.box.x1, res.box.y1, res.box.x2, res.box.y2,
               res.box.kp_x[0], res.box.kp_y[0], res.box.kp_x[1], res.box.kp_y[1], ms);
        if (res.status == PIPA_STATUS_OK) {
            samples.push_back({path, res.embedding});
        }
    }

    for (size_t i = 0; i < samples.size(); ++i) {
        for (size_t j = i + 1; j < samples.size(); ++j) {
            float sim = PipaFaceEngine::CosineSimilarity(samples[i].emb.data(), samples[j].emb.data(), (int)samples[i].emb.size());
            printf("SIM(%s, %s) = %.4f\n", samples[i].name.c_str(), samples[j].name.c_str(), sim);
        }
    }
    return 0;
}
