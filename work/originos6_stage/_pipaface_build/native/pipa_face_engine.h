#ifndef PIPA_FACE_ENGINE_H
#define PIPA_FACE_ENGINE_H

#include <stdint.h>
#include <stddef.h>
#include <vector>
#include <string>

struct PipaFaceBox {
    float score;
    float x1, y1, x2, y2;     // In rotated frame pixels [0..W, 0..H]
    float kp_x[6];            // 0:right_eye, 1:left_eye, 2:nose, 3:mouth, 4:r_ear, 5:l_ear
    float kp_y[6];
    int rotation_deg;         // 0, 90, 180, 270 applied to raw 640x480 NV21
};

enum PipaDetectStatus {
    PIPA_STATUS_OK = 0,
    PIPA_STATUS_NO_FACE = 1,
    PIPA_STATUS_TOO_SMALL = 2,
    PIPA_STATUS_TOO_LARGE = 3,
    PIPA_STATUS_OFF_CENTER = 4,
    PIPA_STATUS_MULTI_FACE = 5,
    PIPA_STATUS_ERROR = -1,
};

struct PipaExtractResult {
    PipaDetectStatus status;
    PipaFaceBox box;
    int num_faces;
    std::vector<float> embedding; // L2-normalized 192-d vector when status == OK
};

class PipaFaceEngine {
public:
    PipaFaceEngine();
    ~PipaFaceEngine();

    bool Init(const char* detector_model_path, const char* embedder_model_path, int threads = 4);
    void Release();

    // nv21 length must be raw_w * raw_h * 3 / 2 (e.g. 640 * 480 * 3 / 2 = 460800)
    // preferred_rot in {0, 90, 180, 270}, -1 to try [270, 0, 90, 180]
    PipaExtractResult ProcessNv21(const uint8_t* nv21, int raw_w, int raw_h, int preferred_rot = -1);

    // Same for already RGB24 upright buffer (for unit tests)
    PipaExtractResult ProcessRgb(const uint8_t* rgb, int w, int h, int rot_label = 0);

    static float CosineSimilarity(const float* a, const float* b, int dim);
    int EmbeddingDim() const { return embed_dim_; }
    int LastGoodRotation() const { return last_rot_; }

    // Set crop mode: 0 = 5-pt/2-pt ArcFace similarity alignment, 1 = loose bbox crop (112x112)
    void SetCropMode(int mode) { crop_mode_ = mode; }

private:
    struct Anchor { float cx; float cy; };
    struct Impl;
    Impl* impl_;
    std::vector<Anchor> anchors_;
    int embed_dim_;
    int last_rot_;
    int crop_mode_;

    void BuildAnchors();
    std::vector<PipaFaceBox> DetectRgb(const uint8_t* rgb, int w, int h, int rot_deg, float min_score);
    bool ComputeEmbedding(const uint8_t* rgb, int w, int h, const PipaFaceBox& box, std::vector<float>& out_emb);
};

#endif // PIPA_FACE_ENGINE_H
