#include "pipa_face_engine.h"
#include "tflite/c/c_api.h"

#include <algorithm>
#include <cmath>
#include <cstring>

struct PipaFaceEngine::Impl {
    TfLiteModel* det_model = nullptr;
    TfLiteInterpreterOptions* det_opts = nullptr;
    TfLiteInterpreter* det_interp = nullptr;

    TfLiteModel* emb_model = nullptr;
    TfLiteInterpreterOptions* emb_opts = nullptr;
    TfLiteInterpreter* emb_interp = nullptr;
};

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline uint8_t clampu8(int v) {
    return v < 0 ? 0 : (v > 255 ? 255 : (uint8_t)v);
}

static void Nv21ToRotatedRgb(const uint8_t* nv21, int raw_w, int raw_h, int rot_deg,
                              std::vector<uint8_t>& out_rgb, int& out_w, int& out_h) {
    const uint8_t* y_plane = nv21;
    const uint8_t* vu_plane = nv21 + raw_w * raw_h;
    if (rot_deg == 90 || rot_deg == 270) {
        out_w = raw_h;
        out_h = raw_w;
    } else {
        out_w = raw_w;
        out_h = raw_h;
    }
    out_rgb.resize((size_t)out_w * out_h * 3);

    for (int dy = 0; dy < out_h; ++dy) {
        for (int dx = 0; dx < out_w; ++dx) {
            int sx, sy;
            if (rot_deg == 90) {
                sx = dy;
                sy = raw_h - 1 - dx;
            } else if (rot_deg == 180) {
                sx = raw_w - 1 - dx;
                sy = raw_h - 1 - dy;
            } else if (rot_deg == 270) {
                sx = raw_w - 1 - dy;
                sy = dx;
            } else {
                sx = dx;
                sy = dy;
            }
            int Y = (int)y_plane[sy * raw_w + sx];
            int vu_idx = (sy >> 1) * raw_w + (sx & ~1);
            int V = (int)vu_plane[vu_idx] - 128;
            int U = (int)vu_plane[vu_idx + 1] - 128;

            // BT.601 YUV to RGB
            int c = Y - 16;
            if (c < 0) c = 0;
            int r = (298 * c + 409 * V + 128) >> 8;
            int g = (298 * c - 100 * U - 208 * V + 128) >> 8;
            int b = (298 * c + 516 * U + 128) >> 8;

            size_t o = ((size_t)dy * out_w + dx) * 3;
            out_rgb[o + 0] = clampu8(r);
            out_rgb[o + 1] = clampu8(g);
            out_rgb[o + 2] = clampu8(b);
        }
    }
}

PipaFaceEngine::PipaFaceEngine()
    : impl_(new Impl()), embed_dim_(192), last_rot_(270), crop_mode_(0) {
    BuildAnchors();
}

PipaFaceEngine::~PipaFaceEngine() {
    Release();
    delete impl_;
    impl_ = nullptr;
}

void PipaFaceEngine::Release() {
    if (!impl_) return;
    if (impl_->det_interp) { TfLiteInterpreterDelete(impl_->det_interp); impl_->det_interp = nullptr; }
    if (impl_->det_opts) { TfLiteInterpreterOptionsDelete(impl_->det_opts); impl_->det_opts = nullptr; }
    if (impl_->det_model) { TfLiteModelDelete(impl_->det_model); impl_->det_model = nullptr; }
    if (impl_->emb_interp) { TfLiteInterpreterDelete(impl_->emb_interp); impl_->emb_interp = nullptr; }
    if (impl_->emb_opts) { TfLiteInterpreterOptionsDelete(impl_->emb_opts); impl_->emb_opts = nullptr; }
    if (impl_->emb_model) { TfLiteModelDelete(impl_->emb_model); impl_->emb_model = nullptr; }
}

bool PipaFaceEngine::Init(const char* detector_model_path, const char* embedder_model_path, int threads) {
    Release();
    impl_->det_model = TfLiteModelCreateFromFile(detector_model_path);
    if (!impl_->det_model) return false;
    impl_->det_opts = TfLiteInterpreterOptionsCreate();
    TfLiteInterpreterOptionsSetNumThreads(impl_->det_opts, threads > 0 ? threads : 2);
    impl_->det_interp = TfLiteInterpreterCreate(impl_->det_model, impl_->det_opts);
    if (!impl_->det_interp) return false;
    if (TfLiteInterpreterAllocateTensors(impl_->det_interp) != kTfLiteOk) return false;

    impl_->emb_model = TfLiteModelCreateFromFile(embedder_model_path);
    if (!impl_->emb_model) return false;
    impl_->emb_opts = TfLiteInterpreterOptionsCreate();
    TfLiteInterpreterOptionsSetNumThreads(impl_->emb_opts, threads > 0 ? threads : 2);
    impl_->emb_interp = TfLiteInterpreterCreate(impl_->emb_model, impl_->emb_opts);
    if (!impl_->emb_interp) return false;
    if (TfLiteInterpreterAllocateTensors(impl_->emb_interp) != kTfLiteOk) return false;

    const TfLiteTensor* emb_out = TfLiteInterpreterGetOutputTensor(impl_->emb_interp, 0);
    if (emb_out && TfLiteTensorNumDims(emb_out) >= 2) {
        embed_dim_ = TfLiteTensorDim(emb_out, TfLiteTensorNumDims(emb_out) - 1);
    }
    return true;
}

void PipaFaceEngine::BuildAnchors() {
    // MediaPipe face_detection_short_range anchor generator:
    // input 128x128, strides [8, 16, 16, 16] grouped by same stride ->
    // 16x16 with 2 anchors/pos (= 512), 8x8 with 6 anchors/pos (= 384). Total = 896.
    anchors_.clear();
    anchors_.reserve(896);
    for (int y = 0; y < 16; ++y) {
        float cy = (y + 0.5f) / 16.0f;
        for (int x = 0; x < 16; ++x) {
            float cx = (x + 0.5f) / 16.0f;
            for (int a = 0; a < 2; ++a) anchors_.push_back({cx, cy});
        }
    }
    for (int y = 0; y < 8; ++y) {
        float cy = (y + 0.5f) / 8.0f;
        for (int x = 0; x < 8; ++x) {
            float cx = (x + 0.5f) / 8.0f;
            for (int a = 0; a < 6; ++a) anchors_.push_back({cx, cy});
        }
    }
}

static float ComputeIoU(const PipaFaceBox& a, const PipaFaceBox& b) {
    float ix1 = std::max(a.x1, b.x1);
    float iy1 = std::max(a.y1, b.y1);
    float ix2 = std::min(a.x2, b.x2);
    float iy2 = std::min(a.y2, b.y2);
    float iw = std::max(0.0f, ix2 - ix1);
    float ih = std::max(0.0f, iy2 - iy1);
    float inter = iw * ih;
    float ua = std::max(0.0f, a.x2 - a.x1) * std::max(0.0f, a.y2 - a.y1);
    float ub = std::max(0.0f, b.x2 - b.x1) * std::max(0.0f, b.y2 - b.y1);
    float denom = ua + ub - inter;
    return denom > 1e-6f ? inter / denom : 0.0f;
}

std::vector<PipaFaceBox> PipaFaceEngine::DetectRgb(const uint8_t* rgb, int w, int h, int rot_deg, float min_score) {
    std::vector<PipaFaceBox> out;
    if (!impl_->det_interp || !rgb || w <= 0 || h <= 0) return out;

    const int IN_SIZE = 128;
    float scale = (float)IN_SIZE / (float)std::max(w, h);
    int scaled_w = (int)std::round(w * scale);
    int scaled_h = (int)std::round(h * scale);
    int pad_x = (IN_SIZE - scaled_w) / 2;
    int pad_y = (IN_SIZE - scaled_h) / 2;

    TfLiteTensor* in_tensor = TfLiteInterpreterGetInputTensor(impl_->det_interp, 0);
    float* in_buf = (float*)TfLiteTensorData(in_tensor);

    // Fill letterboxed buffer with 0 -> -1.0f (black padding)
    for (int y = 0; y < IN_SIZE; ++y) {
        int sy_box = y - pad_y;
        for (int x = 0; x < IN_SIZE; ++x) {
            int sx_box = x - pad_x;
            float* dst = in_buf + (y * IN_SIZE + x) * 3;
            if (sx_box < 0 || sx_box >= scaled_w || sy_box < 0 || sy_box >= scaled_h) {
                dst[0] = -1.0f;
                dst[1] = -1.0f;
                dst[2] = -1.0f;
            } else {
                float fx = clampf((sx_box + 0.5f) / scale - 0.5f, 0.0f, (float)(w - 1));
                float fy = clampf((sy_box + 0.5f) / scale - 0.5f, 0.0f, (float)(h - 1));
                int x0 = (int)fx, y0 = (int)fy;
                int x1 = std::min(x0 + 1, w - 1), y1 = std::min(y0 + 1, h - 1);
                float dx = fx - x0, dy = fy - y0;
                const uint8_t* p00 = rgb + (y0 * w + x0) * 3;
                const uint8_t* p10 = rgb + (y0 * w + x1) * 3;
                const uint8_t* p01 = rgb + (y1 * w + x0) * 3;
                const uint8_t* p11 = rgb + (y1 * w + x1) * 3;
                for (int c = 0; c < 3; ++c) {
                    float val = (1 - dx) * (1 - dy) * p00[c] + dx * (1 - dy) * p10[c] +
                                (1 - dx) * dy * p01[c] + dx * dy * p11[c];
                    dst[c] = (val - 127.5f) / 127.5f;
                }
            }
        }
    }

    if (TfLiteInterpreterInvoke(impl_->det_interp) != kTfLiteOk) return out;

    const TfLiteTensor* reg_t = TfLiteInterpreterGetOutputTensor(impl_->det_interp, 0);
    const TfLiteTensor* cls_t = TfLiteInterpreterGetOutputTensor(impl_->det_interp, 1);
    const float* reg = (const float*)TfLiteTensorData(reg_t);
    const float* cls = (const float*)TfLiteTensorData(cls_t);

    std::vector<PipaFaceBox> cands;
    for (int i = 0; i < (int)anchors_.size(); ++i) {
        float logit = clampf(cls[i], -100.0f, 100.0f);
        float score = 1.0f / (1.0f + std::exp(-logit));
        if (score < min_score) continue;

        const float* r = reg + i * 16;
        // BlazeFace short range reverse_output_order = true -> x, y, w, h
        float cx = r[0] / (float)IN_SIZE + anchors_[i].cx;
        float cy = r[1] / (float)IN_SIZE + anchors_[i].cy;
        float bw = r[2] / (float)IN_SIZE;
        float bh = r[3] / (float)IN_SIZE;

        // Convert normalized 128x128 coords back to source rgb pixels removing letterbox
        auto to_px_x = [&](float norm_x) -> float {
            return (norm_x * IN_SIZE - pad_x) / scale;
        };
        auto to_px_y = [&](float norm_y) -> float {
            return (norm_y * IN_SIZE - pad_y) / scale;
        };

        PipaFaceBox box;
        box.score = score;
        box.x1 = to_px_x(cx - bw * 0.5f);
        box.y1 = to_px_y(cy - bh * 0.5f);
        box.x2 = to_px_x(cx + bw * 0.5f);
        box.y2 = to_px_y(cy + bh * 0.5f);
        for (int k = 0; k < 6; ++k) {
            box.kp_x[k] = to_px_x(r[4 + k * 2] / (float)IN_SIZE + anchors_[i].cx);
            box.kp_y[k] = to_px_y(r[4 + k * 2 + 1] / (float)IN_SIZE + anchors_[i].cy);
        }
        box.rotation_deg = rot_deg;
        cands.push_back(box);
    }

    std::sort(cands.begin(), cands.end(), [](const PipaFaceBox& a, const PipaFaceBox& b) {
        return a.score > b.score;
    });

    std::vector<bool> suppressed(cands.size(), false);
    for (size_t i = 0; i < cands.size(); ++i) {
        if (suppressed[i]) continue;
        // Weighted BlazeFace NMS blend over overlapping candidates (IoU > 0.3)
        float w_sum = cands[i].score;
        PipaFaceBox avg = cands[i];
        avg.x1 *= w_sum; avg.y1 *= w_sum; avg.x2 *= w_sum; avg.y2 *= w_sum;
        for (int k = 0; k < 6; ++k) { avg.kp_x[k] *= w_sum; avg.kp_y[k] *= w_sum; }
        for (size_t j = i + 1; j < cands.size(); ++j) {
            if (!suppressed[j] && ComputeIoU(cands[i], cands[j]) > 0.3f) {
                suppressed[j] = true;
                float sw = cands[j].score;
                w_sum += sw;
                avg.x1 += cands[j].x1 * sw; avg.y1 += cands[j].y1 * sw;
                avg.x2 += cands[j].x2 * sw; avg.y2 += cands[j].y2 * sw;
                for (int k = 0; k < 6; ++k) {
                    avg.kp_x[k] += cands[j].kp_x[k] * sw;
                    avg.kp_y[k] += cands[j].kp_y[k] * sw;
                }
            }
        }
        avg.x1 /= w_sum; avg.y1 /= w_sum; avg.x2 /= w_sum; avg.y2 /= w_sum;
        for (int k = 0; k < 6; ++k) { avg.kp_x[k] /= w_sum; avg.kp_y[k] /= w_sum; }
        out.push_back(avg);
    }
    return out;
}

bool PipaFaceEngine::ComputeEmbedding(const uint8_t* rgb, int w, int h, const PipaFaceBox& box, std::vector<float>& out_emb) {
    if (!impl_->emb_interp) return false;
    const int OUT_W = 112;
    const int OUT_H = 112;

    TfLiteTensor* in_tensor = TfLiteInterpreterGetInputTensor(impl_->emb_interp, 0);
    float* in_buf = (float*)TfLiteTensorData(in_tensor);

    if (crop_mode_ == 1) {
        // Mode 1: Tight bounding-box crop with small margin -> resize to 112x112
        float bw = box.x2 - box.x1;
        float bh = box.y2 - box.y1;
        float cx = (box.x1 + box.x2) * 0.5f;
        float cy = (box.y1 + box.y2) * 0.5f;
        float side = std::max(bw, bh) * 1.15f;
        float sx0 = cx - side * 0.5f;
        float sy0 = cy - side * 0.5f;
        float inv = side / (float)OUT_W;
        for (int y = 0; y < OUT_H; ++y) {
            float fy = clampf(sy0 + (y + 0.5f) * inv, 0.0f, (float)(h - 1));
            int y0 = (int)fy, y1 = std::min(y0 + 1, h - 1);
            float dy = fy - y0;
            for (int x = 0; x < OUT_W; ++x) {
                float fx = clampf(sx0 + (x + 0.5f) * inv, 0.0f, (float)(w - 1));
                int x0 = (int)fx, x1 = std::min(x0 + 1, w - 1);
                float dx = fx - x0;
                const uint8_t* p00 = rgb + (y0 * w + x0) * 3;
                const uint8_t* p10 = rgb + (y0 * w + x1) * 3;
                const uint8_t* p01 = rgb + (y1 * w + x0) * 3;
                const uint8_t* p11 = rgb + (y1 * w + x1) * 3;
                float* dst = in_buf + (y * OUT_W + x) * 3;
                for (int c = 0; c < 3; ++c) {
                    float val = (1 - dx) * (1 - dy) * p00[c] + dx * (1 - dy) * p10[c] +
                                (1 - dx) * dy * p01[c] + dx * dy * p11[c];
                    dst[c] = (val - 127.5f) / 128.0f;
                }
            }
        }
    } else {
        // Mode 0: 4-point similarity (Procrustes) warp using eyes + nose + mouth
        // MediaPipe BlazeFace keypoints:
        // kp0 = right_eye (left side in viewer coordinates), kp1 = left_eye (right side),
        // kp2 = nose_tip, kp3 = mouth_center
        // InsightFace/ArcFace 112x112 canonical targets:
        // left eye on image: (38.2946, 51.6963), right eye on image: (73.5318, 51.5014)
        // nose: (56.0252, 71.7366), mouth center: (56.14, 92.28)
        float src_x[4] = { box.kp_x[0], box.kp_x[1], box.kp_x[2], box.kp_x[3] };
        float src_y[4] = { box.kp_y[0], box.kp_y[1], box.kp_y[2], box.kp_y[3] };
        // Ensure eye0 is leftmost in image x
        if (src_x[0] > src_x[1]) {
            std::swap(src_x[0], src_x[1]);
            std::swap(src_y[0], src_y[1]);
        }
        const float dst_x[4] = { 38.2946f, 73.5318f, 56.0252f, 56.1400f };
        const float dst_y[4] = { 51.6963f, 51.5014f, 71.7366f, 92.2800f };

        // Fit similarity transform from dst(112x112) -> src(img):
        // src = [a, -b; b, a] * dst + [tx; ty]
        float mx_d = 0, my_d = 0, mx_s = 0, my_s = 0;
        for (int i = 0; i < 4; ++i) {
            mx_d += dst_x[i]; my_d += dst_y[i];
            mx_s += src_x[i]; my_s += src_y[i];
        }
        mx_d *= 0.25f; my_d *= 0.25f; mx_s *= 0.25f; my_s *= 0.25f;

        float num_a = 0, num_b = 0, den = 0;
        for (int i = 0; i < 4; ++i) {
            float dx = dst_x[i] - mx_d;
            float dy = dst_y[i] - my_d;
            float sx = src_x[i] - mx_s;
            float sy = src_y[i] - my_s;
            num_a += dx * sx + dy * sy;
            num_b += dx * sy - dy * sx;
            den += dx * dx + dy * dy;
        }
        if (den < 1e-4f) return false;
        float a = num_a / den;
        float b = num_b / den;
        float tx = mx_s - (a * mx_d - b * my_d);
        float ty = my_s - (b * mx_d + a * my_d);

        for (int y = 0; y < OUT_H; ++y) {
            for (int x = 0; x < OUT_W; ++x) {
                float fx = clampf(a * (float)x - b * (float)y + tx, 0.0f, (float)(w - 1));
                float fy = clampf(b * (float)x + a * (float)y + ty, 0.0f, (float)(h - 1));
                int x0 = (int)fx, y0 = (int)fy;
                int x1 = std::min(x0 + 1, w - 1), y1 = std::min(y0 + 1, h - 1);
                float dx = fx - x0, dy = fy - y0;
                const uint8_t* p00 = rgb + (y0 * w + x0) * 3;
                const uint8_t* p10 = rgb + (y0 * w + x1) * 3;
                const uint8_t* p01 = rgb + (y1 * w + x0) * 3;
                const uint8_t* p11 = rgb + (y1 * w + x1) * 3;
                float* dst = in_buf + (y * OUT_W + x) * 3;
                for (int c = 0; c < 3; ++c) {
                    float val = (1 - dx) * (1 - dy) * p00[c] + dx * (1 - dy) * p10[c] +
                                (1 - dx) * dy * p01[c] + dx * dy * p11[c];
                    dst[c] = (val - 127.5f) / 128.0f;
                }
            }
        }
    }

    if (TfLiteInterpreterInvoke(impl_->emb_interp) != kTfLiteOk) return false;

    const TfLiteTensor* emb_t = TfLiteInterpreterGetOutputTensor(impl_->emb_interp, 0);
    const float* raw_emb = (const float*)TfLiteTensorData(emb_t);
    out_emb.resize(embed_dim_);
    double norm_sq = 0.0;
    for (int i = 0; i < embed_dim_; ++i) {
        norm_sq += (double)raw_emb[i] * (double)raw_emb[i];
    }
    float inv_norm = norm_sq > 1e-12 ? (float)(1.0 / std::sqrt(norm_sq)) : 0.0f;
    for (int i = 0; i < embed_dim_; ++i) {
        out_emb[i] = raw_emb[i] * inv_norm;
    }
    return inv_norm > 0.0f;
}

PipaExtractResult PipaFaceEngine::ProcessRgb(const uint8_t* rgb, int w, int h, int rot_label) {
    PipaExtractResult res;
    res.status = PIPA_STATUS_NO_FACE;
    res.num_faces = 0;
    if (!rgb || w <= 0 || h <= 0) {
        res.status = PIPA_STATUS_ERROR;
        return res;
    }
    auto faces = DetectRgb(rgb, w, h, rot_label, 0.65f);
    res.num_faces = (int)faces.size();
    if (faces.empty()) return res;

    // Pick largest highest-confidence face
    const PipaFaceBox& best = faces[0];
    res.box = best;

    if (faces.size() > 1 && faces[1].score > 0.72f &&
        (faces[1].x2 - faces[1].x1) > (best.x2 - best.x1) * 0.55f) {
        res.status = PIPA_STATUS_MULTI_FACE;
        return res;
    }

    float min_side = (float)std::min(w, h);
    float bw = best.x2 - best.x1;
    float bh = best.y2 - best.y1;
    if (bw < min_side * 0.14f || bh < min_side * 0.14f) {
        res.status = PIPA_STATUS_TOO_SMALL;
        return res;
    }
    if (bw > (float)w * 0.92f || bh > (float)h * 0.92f) {
        res.status = PIPA_STATUS_TOO_LARGE;
        return res;
    }
    if (!ComputeEmbedding(rgb, w, h, best, res.embedding)) {
        res.status = PIPA_STATUS_ERROR;
        return res;
    }
    res.status = PIPA_STATUS_OK;
    return res;
}

PipaExtractResult PipaFaceEngine::ProcessNv21(const uint8_t* nv21, int raw_w, int raw_h, int preferred_rot) {
    PipaExtractResult best_res;
    best_res.status = PIPA_STATUS_NO_FACE;
    best_res.num_faces = 0;

    if (!nv21 || raw_w <= 0 || raw_h <= 0) {
        best_res.status = PIPA_STATUS_ERROR;
        return best_res;
    }

    int rots[4];
    int n_rots = 0;
    if (preferred_rot == 0 || preferred_rot == 90 || preferred_rot == 180 || preferred_rot == 270) {
        rots[n_rots++] = preferred_rot;
    } else {
        int order[4] = { last_rot_, 270, 0, 90 };
        bool seen[360] = {};
        for (int r : order) {
            if (!seen[r]) { seen[r] = true; rots[n_rots++] = r; }
        }
        if (!seen[180]) rots[n_rots++] = 180;
    }

    std::vector<uint8_t> rgb;
    for (int i = 0; i < n_rots; ++i) {
        int rw = 0, rh = 0;
        Nv21ToRotatedRgb(nv21, raw_w, raw_h, rots[i], rgb, rw, rh);
        auto res = ProcessRgb(rgb.data(), rw, rh, rots[i]);
        if (res.status == PIPA_STATUS_OK) {
            last_rot_ = rots[i];
            return res;
        }
        if (res.status != PIPA_STATUS_NO_FACE && best_res.status == PIPA_STATUS_NO_FACE) {
            best_res = res;
        }
    }
    return best_res;
}

float PipaFaceEngine::CosineSimilarity(const float* a, const float* b, int dim) {
    double dot = 0.0;
    for (int i = 0; i < dim; ++i) dot += (double)a[i] * (double)b[i];
    return (float)dot;
}
