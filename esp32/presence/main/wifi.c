// Joins the home 2.4 GHz Wi-Fi and pings the router ~100 times a second so CSI keeps flowing.
// Reconnects forever with backoff; never restarts the chip.
#include <string.h>
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "ping/ping_sock.h"
#include "presence.h"

#if __has_include("secrets.h")
#include "secrets.h"
#define HAVE_SECRETS 1
#else
#define HAVE_SECRETS 0
#endif

#define PING_INTERVAL_MS 10

static esp_ping_handle_t s_ping;
static esp_timer_handle_t s_retry;
static volatile bool s_up;
static uint32_t s_backoff_ms = 1000;

bool wifi_connected(void) { return s_up; }

static void ping_stop(void)
{
    if (s_ping) {
        esp_ping_stop(s_ping);
        esp_ping_delete_session(s_ping);
        s_ping = NULL;
    }
}

static void ping_start(uint32_t gw)
{
    ping_stop();
    esp_ping_config_t cfg = ESP_PING_DEFAULT_CONFIG();
    cfg.count = ESP_PING_COUNT_INFINITE;
    cfg.interval_ms = PING_INTERVAL_MS;
    cfg.timeout_ms = 1000;
    cfg.data_size = 1;
    cfg.task_stack_size = 3072;
    cfg.target_addr.u_addr.ip4.addr = gw;
    cfg.target_addr.type = ESP_IPADDR_TYPE_V4;
    esp_ping_callbacks_t cbs = {0};
    if (esp_ping_new_session(&cfg, &cbs, &s_ping) == ESP_OK) esp_ping_start(s_ping);
    else serial_line("STATUS,ping could not start");
}

__attribute__((unused)) static void retry_cb(void *arg) { esp_wifi_connect(); }

__attribute__((unused)) static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *d = data;
        bool was_up = s_up;
        s_up = false;
        ping_stop();
        serial_line("STATUS,wifi down (reason %d), retrying in %lu ms", d->reason, (unsigned long)s_backoff_ms);
        if (was_up) s_backoff_ms = 1000;
        esp_timer_start_once(s_retry, (uint64_t)s_backoff_ms * 1000);
        if (s_backoff_ms < 30000) s_backoff_ms *= 2;
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e = data;
        wifi_ap_record_t ap;
        if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) csi_set_router(ap.bssid);
        s_up = true;
        s_backoff_ms = 1000;
        serial_line("STATUS,wifi up ip=" IPSTR " gw=" IPSTR " ch=%d rssi=%d",
                    IP2STR(&e->ip_info.ip), IP2STR(&e->ip_info.gw), ap.primary, ap.rssi);
        ping_start(e->ip_info.gw.addr);
    }
}

bool wifi_start(void)
{
    if (!HAVE_SECRETS) return false;
#if HAVE_SECRETS
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));
    const esp_timer_create_args_t t = {.callback = retry_cb, .name = "wifi_retry"};
    ESP_ERROR_CHECK(esp_timer_create(&t, &s_retry));

    wifi_config_t cfg = {0};
    strncpy((char *)cfg.sta.ssid, WIFI_SSID, sizeof(cfg.sta.ssid));
    strncpy((char *)cfg.sta.password, WIFI_PASS, sizeof(cfg.sta.password));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);   // power save would make the CSI rate uneven
#endif
    return true;
}
// Cups_Y1106
