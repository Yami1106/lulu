// On-device inference with TensorFlow Lite Micro (int8). Preprocessing must match
// ml/presence/common.py: per-window (x - mean) / (std + 1e-3) over all amplitudes.
#include <math.h>
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/schema/schema_generated.h"
#include "model_data.h"
#include "presence.h"

namespace {
constexpr int kArenaSize = 80 * 1024;
alignas(16) uint8_t g_arena[kArenaSize];
tflite::MicroInterpreter *g_interp = nullptr;
TfLiteTensor *g_in = nullptr;
TfLiteTensor *g_out = nullptr;
}  // namespace

extern "C" bool model_init(void)
{
    if (g_model_len == 0) return false;
    const tflite::Model *model = tflite::GetModel(g_model);
    if (model->version() != TFLITE_SCHEMA_VERSION) {
        serial_line("STATUS,model schema %lu not supported", (unsigned long)model->version());
        return false;
    }
    static tflite::MicroMutableOpResolver<18> ops;
    ops.AddConv2D(); ops.AddDepthwiseConv2D(); ops.AddFullyConnected(); ops.AddReshape();
    ops.AddSoftmax(); ops.AddLogistic(); ops.AddMean(); ops.AddAveragePool2D(); ops.AddMaxPool2D();
    ops.AddQuantize(); ops.AddDequantize(); ops.AddExpandDims(); ops.AddSqueeze(); ops.AddAdd();
    ops.AddMul(); ops.AddPad(); ops.AddRelu(); ops.AddTranspose();
    static tflite::MicroInterpreter interp(model, ops, g_arena, kArenaSize);
    if (interp.AllocateTensors() != kTfLiteOk) {
        serial_line("STATUS,model does not fit in %d KB arena", kArenaSize / 1024);
        return false;
    }
    g_interp = &interp;
    g_in = interp.input(0);
    g_out = interp.output(0);
    if (g_in->type != kTfLiteInt8 || g_in->bytes != WINDOW * N_SUB) {
        serial_line("STATUS,model input must be int8 [%d x %d]", WINDOW, N_SUB);
        g_interp = nullptr;
        return false;
    }
    serial_line("STATUS,model loaded (%u bytes, arena used %u)", g_model_len, (unsigned)interp.arena_used_bytes());
    return true;
}

extern "C" bool model_run(const uint8_t win[WINDOW][N_SUB], float *p_present)
{
    if (!g_interp) return false;
    double sum = 0, sq = 0;
    for (int t = 0; t < WINDOW; t++)
        for (int k = 0; k < N_SUB; k++) { double v = win[t][k]; sum += v; sq += v * v; }
    const double n = WINDOW * N_SUB, mean = sum / n;
    const double sd = sqrt(fmax(sq / n - mean * mean, 0.0)) + 1e-3;
    const float scale = g_in->params.scale;
    const int zp = g_in->params.zero_point;
    int8_t *dst = g_in->data.int8;
    for (int t = 0; t < WINDOW; t++)
        for (int k = 0; k < N_SUB; k++) {
            int q = (int)lroundf((float)((win[t][k] - mean) / sd) / scale) + zp;
            *dst++ = (int8_t)(q < -128 ? -128 : q > 127 ? 127 : q);
        }
    if (g_interp->Invoke() != kTfLiteOk) return false;
    const float os = g_out->params.scale;
    const int oz = g_out->params.zero_point;
    // One output = P(present); two outputs = softmax over [away, present].
    const bool q8 = g_out->type == kTfLiteInt8;
    const int idx = (g_out->bytes / (q8 ? 1 : sizeof(float))) >= 2 ? 1 : 0;
    float p = q8 ? (g_out->data.int8[idx] - oz) * os : g_out->data.f[idx];
    *p_present = p < 0 ? 0 : p > 1 ? 1 : p;
    return true;
}
// Cups_Y1106
