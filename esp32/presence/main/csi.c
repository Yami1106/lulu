// CSI from the router's frames: amplitudes of the 52 useful LLTF subcarriers + RSSI.
#include <math.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "presence.h"

static QueueHandle_t s_q;
static uint8_t s_router[6];
static volatile bool s_have_router;

void csi_set_router(const uint8_t mac[6])
{
    memcpy(s_router, mac, 6);
    s_have_router = true;
}

// LLTF buffer: 64 subcarriers as (imag, real) int8 pairs, index 0..31 = subcarriers 0..31,
// index 32..63 = subcarriers -32..-1. Guard bands and DC carry nothing.
static inline uint8_t amp_at(const int8_t *b, int idx)
{
    float im = b[2 * idx], re = b[2 * idx + 1];
    float a = sqrtf(im * im + re * re);
    return a > 255.f ? 255 : (uint8_t)(a + 0.5f);
}

static void on_csi(void *ctx, wifi_csi_info_t *info)
{
    if (!info || !info->buf || !s_have_router || info->len < 128) return;
    if (memcmp(info->mac, s_router, 6) != 0) return;

    csi_frame_t f;
    f.ms = (uint32_t)(esp_timer_get_time() / 1000);
    f.rssi = info->rx_ctrl.rssi;
    int n = 0;
    for (int i = 38; i < 64; i++) f.amp[n++] = amp_at(info->buf, i);   // -26..-1
    for (int i = 1; i <= 26; i++) f.amp[n++] = amp_at(info->buf, i);   // 1..26
    if (info->first_word_invalid) f.amp[26] = f.amp[27];               // subcarrier 1 sits in the invalid word
    xQueueSend(s_q, &f, 0);   // drop the frame if the consumer is behind
}

void csi_start(void)
{
    s_q = xQueueCreate(64, sizeof(csi_frame_t));
    wifi_csi_config_t cfg = {
        .lltf_en = true,
        .htltf_en = false,
        .stbc_htltf2_en = false,
        .ltf_merge_en = true,
        .channel_filter_en = false,   // keep subcarriers independent
        .manu_scale = true,           // fixed scaling, so amplitudes are comparable over time
        .shift = 1,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(on_csi, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}

bool csi_next(csi_frame_t *out, uint32_t timeout_ms)
{
    return s_q && xQueueReceive(s_q, out, pdMS_TO_TICKS(timeout_ms)) == pdTRUE;
}
// Cups_Y1106
