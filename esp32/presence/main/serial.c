// Line protocol over USB serial. Out: CSI,... / PRES,... / STATUS,...   In: MODE RAW, MODE RUN, STATUS
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#include "presence.h"

#define PORT UART_NUM_0

static volatile run_mode_t s_mode = MODE_RUN;

run_mode_t serial_mode(void) { return s_mode; }

void serial_line(const char *fmt, ...)
{
    char line[400];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof(line) - 2) n = sizeof(line) - 2;
    line[n++] = '\n';
    uart_write_bytes(PORT, line, n);
}

static void handle(const char *cmd)
{
    if (strcmp(cmd, "MODE RAW") == 0) {
        s_mode = MODE_RAW;
        serial_line("STATUS,mode=raw");
    } else if (strcmp(cmd, "MODE RUN") == 0) {
        s_mode = MODE_RUN;
        serial_line("STATUS,mode=run");
    } else if (strcmp(cmd, "STATUS") == 0) {
        serial_line("STATUS,mode=%s,wifi=%s", s_mode == MODE_RAW ? "raw" : "run",
                    wifi_connected() ? "up" : "down");
    } else if (cmd[0]) {
        serial_line("STATUS,unknown command");
    }
}

static void reader(void *arg)
{
    char buf[64];
    int len = 0;
    for (;;) {
        uint8_t c;
        if (uart_read_bytes(PORT, &c, 1, portMAX_DELAY) != 1) continue;
        if (c == '\r') continue;
        if (c == '\n') {
            buf[len] = 0;
            handle(buf);
            len = 0;
        } else if (len < (int)sizeof(buf) - 1) {
            buf[len++] = (char)c;
        }
    }
}

void serial_init(void)
{
    uart_driver_install(PORT, 1024, 8192, 0, NULL, 0);
    uart_vfs_dev_use_driver(PORT);   // logs and our lines share the driver, so they don't interleave mid-line
    xTaskCreate(reader, "serial_rx", 3072, NULL, 5, NULL);
}
// Cups_Y1106
