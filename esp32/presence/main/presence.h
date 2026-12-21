// Shared declarations for Lulu's presence firmware.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define N_SUB      52    // useful LLTF subcarriers: -26..-1 then 1..26
#define WINDOW     150   // frames per model window (~1.5 s at 100 Hz); must match ml/presence/common.py

typedef struct {
    uint32_t ms;          // ms since boot
    int8_t   rssi;
    uint8_t  amp[N_SUB];  // amplitude per subcarrier, clamped to 0..255
} csi_frame_t;

typedef enum { MODE_RUN = 0, MODE_RAW = 1 } run_mode_t;

// serial.c: one line per message on UART0 (921600 baud)
void serial_init(void);
void serial_line(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
run_mode_t serial_mode(void);

// wifi.c: station + ~100 Hz ping to the router
bool wifi_start(void);        // false if there are no Wi-Fi secrets compiled in
bool wifi_connected(void);

// csi.c: CSI callback -> queue of frames (only frames sent by the router)
void csi_start(void);
void csi_set_router(const uint8_t mac[6]);
bool csi_next(csi_frame_t *out, uint32_t timeout_ms);

// model.cc: TensorFlow Lite Micro inference
bool model_init(void);        // false if no model is compiled in
bool model_run(const uint8_t win[WINDOW][N_SUB], float *p_present);

#ifdef __cplusplus
}
#endif
// Cups_Y1106
