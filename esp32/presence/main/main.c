// Lulu presence sensor: Wi-Fi CSI -> RAW lines (data collection) or on-device model -> PRES lines.
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include "presence.h"

#define FW_VERSION      "0.1"
#define PRED_EVERY_MS   500
#define STATUS_EVERY_MS 30000

static uint8_t s_ring[WINDOW][N_SUB];
static uint8_t s_win[WINDOW][N_SUB];

static void emit_raw(const csi_frame_t *f)
{
    char line[400];
    int n = snprintf(line, sizeof(line), "CSI,%lu,%d", (unsigned long)f->ms, f->rssi);
    for (int i = 0; i < N_SUB && n < (int)sizeof(line) - 8; i++) n += snprintf(line + n, sizeof(line) - n, ",%u", f->amp[i]);
    serial_line("%s", line);
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }
    serial_init();
    serial_line("STATUS,ready fw=%s", FW_VERSION);

    bool have_model = model_init();
    if (!have_model) serial_line("STATUS,no model (collect data with MODE RAW)");

    bool have_wifi = wifi_start();
    if (have_wifi) csi_start();

    int head = 0, count = 0;
    uint32_t frames = 0;
    int64_t last_pred = 0, last_status = esp_timer_get_time();
    csi_frame_t f;

    for (;;) {
        int64_t now = esp_timer_get_time();
        if (now - last_status > (int64_t)STATUS_EVERY_MS * 1000) {
            float fps = frames * 1000.f / STATUS_EVERY_MS;
            if (!have_wifi) serial_line("STATUS,no wifi secrets (run esp32/presence/make_secrets.sh and reflash)");
            else serial_line("STATUS,wifi=%s fps=%.0f mode=%s model=%s", wifi_connected() ? "up" : "down", fps,
                             serial_mode() == MODE_RAW ? "raw" : "run", have_model ? "yes" : "no");
            frames = 0;
            last_status = now;
        }
        if (!have_wifi) { vTaskDelay(pdMS_TO_TICKS(1000)); continue; }
        if (!csi_next(&f, 1000)) continue;
        frames++;

        if (serial_mode() == MODE_RAW) { emit_raw(&f); count = 0; continue; }

        memcpy(s_ring[head], f.amp, N_SUB);
        head = (head + 1) % WINDOW;
        if (count < WINDOW) count++;
        if (!have_model || count < WINDOW || now - last_pred < (int64_t)PRED_EVERY_MS * 1000) continue;

        for (int i = 0; i < WINDOW; i++) memcpy(s_win[i], s_ring[(head + i) % WINDOW], N_SUB);   // oldest first
        float p;
        if (model_run(s_win, &p)) serial_line("PRES,%lu,%.3f", (unsigned long)f.ms, p);
        last_pred = now;
    }
}
// Cups_Y1106
