#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_system.h"
#include "esp_spi_flash.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "nvs_flash.h"

#include "lwip/err.h"
#include "lwip/sys.h"

#include "../../_components/nvs_component.h"
#include "../../_components/sd_component.h"
#include "../../_components/csi_component.h"
#include "../../_components/time_component.h"
#include "../../_components/input_component.h"
#include "../../_components/sockets_component.h"
#ifdef CONFIG_ROBOT_ENABLE
#include "../../_components/robot_component.h"
#endif

/*
 * The examples use WiFi configuration that you can set via 'idf.py menuconfig'.
 *
 * If you'd rather not, just change the below entries to strings with
 * the config you want - ie #define ESP_WIFI_SSID "mywifissid"
 */
#define ESP_WIFI_SSID      CONFIG_ESP_WIFI_SSID
#define ESP_WIFI_PASS      CONFIG_ESP_WIFI_PASSWORD
#define MAX_STA_CONN       16

#ifdef CONFIG_WIFI_CHANNEL
#define WIFI_CHANNEL CONFIG_WIFI_CHANNEL
#else
#define WIFI_CHANNEL 6
#endif

#ifdef CONFIG_SHOULD_COLLECT_CSI
#define SHOULD_COLLECT_CSI 1
#else
#define SHOULD_COLLECT_CSI 0
#endif

#ifdef CONFIG_SHOULD_COLLECT_ONLY_LLTF
#define SHOULD_COLLECT_ONLY_LLTF 1
#else
#define SHOULD_COLLECT_ONLY_LLTF 0
#endif

#ifdef CONFIG_SEND_CSI_TO_SERIAL
#define SEND_CSI_TO_SERIAL 1
#else
#define SEND_CSI_TO_SERIAL 0
#endif

#ifdef CONFIG_SEND_CSI_TO_SD
#define SEND_CSI_TO_SD 1
#else
#define SEND_CSI_TO_SD 0
#endif

#ifdef CONFIG_HOME_WIFI_ENABLE
#define HOME_WIFI_ENABLE 1
#else
#define HOME_WIFI_ENABLE 0
#endif

#ifdef CONFIG_CSI_UDP_ENABLE
#define CSI_UDP_ENABLE 1
#else
#define CSI_UDP_ENABLE 0
#endif

#ifdef CONFIG_FORCE_HT20
#define FORCE_HT20 1
#else
#define FORCE_HT20 0
#endif

#ifdef CONFIG_CSI_MAC_FILTER
#define CSI_MAC_FILTER CONFIG_CSI_MAC_FILTER
#else
#define CSI_MAC_FILTER ""
#endif

/* FreeRTOS event group to signal when we are connected*/
static EventGroupHandle_t s_wifi_event_group;
static const int HOME_CONNECTED_BIT = BIT0;

static const char *TAG = "Active CSI collection (AP)";

static void wifi_event_handler(void* arg, esp_event_base_t event_base, int32_t event_id, void* event_data) {
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t* event = (wifi_event_ap_staconnected_t*) event_data;
        ESP_LOGI(TAG, "station " MACSTR " join, AID=%d",
                 MAC2STR(event->mac), event->aid);
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t* event = (wifi_event_ap_stadisconnected_t*) event_data;
        ESP_LOGI(TAG, "station " MACSTR " leave, AID=%d",
                 MAC2STR(event->mac), event->aid);
#if HOME_WIFI_ENABLE
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t* event = (wifi_event_sta_disconnected_t*) event_data;
        ESP_LOGW(TAG, "Home Wi-Fi disconnected, reason=%d. Reconnecting", event->reason);
        xEventGroupClearBits(s_wifi_event_group, HOME_CONNECTED_BIT);
        esp_wifi_connect();
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t* event = (ip_event_got_ip_t*) event_data;
        ESP_LOGI(TAG, "Home Wi-Fi connected, IP:" IPSTR, IP2STR(&event->ip_info.ip));
        xEventGroupSetBits(s_wifi_event_group, HOME_CONNECTED_BIT);
#endif
    }
}

#if CSI_UDP_ENABLE
// CSI lines are handed from the Wi-Fi driver's callback to a sender task through a queue,
// so a slow network never blocks CSI capture; if the queue is full the line is dropped and counted.
#define CSI_LINE_MAX 1024
#define CSI_QUEUE_LEN 16

typedef struct {
    uint16_t len;
    char buf[CSI_LINE_MAX];
} csi_msg_t;

static QueueHandle_t csi_queue;
static volatile uint32_t csi_udp_dropped = 0;

// Each datagram is 'EDGE,<seq>,<esp_us>,<CSI line>': seq gaps give packet loss on the edge side, and
// esp_us (capture time on this board's clock) is echoed back in decisions to measure the round trip.
static uint32_t csi_udp_seq = 0;

static void csi_udp_enqueue(const char *line, size_t len) {
    if (!(xEventGroupGetBits(s_wifi_event_group) & HOME_CONNECTED_BIT)) {
        return;
    }
    static csi_msg_t msg;  // callers are serialized by csi_component's mutex
    int hdr = snprintf(msg.buf, CSI_LINE_MAX, "EDGE,%u,%lld,", (unsigned) csi_udp_seq++,
                       (long long) esp_timer_get_time());
    if (len > CSI_LINE_MAX - (size_t) hdr) {
        len = CSI_LINE_MAX - hdr;
    }
    memcpy(msg.buf + hdr, line, len);
    msg.len = hdr + len;
    if (xQueueSend(csi_queue, &msg, 0) != pdTRUE) {
        csi_udp_dropped++;
    }
}

// Latest decision for the motors: 0 = stop, 1 = SLOW, 2 = GO, 3 = BACK (reverse at SLOW speed, used for
// scripted shuttle driving during recordings). Written by decision_rx_task (including the edge-silent
// fail-safe), read by robot_task, which also applies the local obstacle stop.
static volatile int robot_requested = 0;

static int action_to_drive(const char *action) {
    return strcmp(action, "GO") == 0 ? 2 : strcmp(action, "SLOW") == 0 ? 1 :
           strcmp(action, "BACK") == 0 ? 3 : 0;
}

#ifdef CONFIG_ROBOT_ENABLE
// 10 Hz: ultrasonic distance -> local obstacle stop -> motor PWM; distance is also sent to the edge server
// as 'RANGE,<esp_us>,<cm>,<drive>' (cm = -1 when there is no echo) for ground truth.
static void robot_task(void *pvParameters) {
    robot_init();
    robot_drive(0);
    ESP_LOGI(TAG, "Robot ready: GO=%d SLOW=%d (PWM of 255), stop below %d cm",
             CONFIG_ROBOT_PWM_GO, CONFIG_ROBOT_PWM_SLOW, CONFIG_ROBOT_STOP_CM);

    struct sockaddr_in dest = {};
    dest.sin_family = AF_INET;
    dest.sin_port = htons(CONFIG_CSI_UDP_PORT);
    inet_aton(CONFIG_CSI_UDP_TARGET_IP, &dest.sin_addr);
    int sock = socket(AF_INET, SOCK_DGRAM, 0);

    int applied = -1;
    // Latched obstacle stop: one reading below STOP_CM stops the car, and it only drives again after
    // ROBOT_CLEAR_READINGS consecutive readings above STOP_CM + ROBOT_CLEAR_MARGIN_CM. A single spurious long echo
    // (angled wall, multipath) or a no-echo reading never releases the stop (floor test 2026-11-27).
    const int ROBOT_CLEAR_READINGS = 5;
    const float ROBOT_CLEAR_MARGIN_CM = 15.0f;
    bool obstacle = false;
    int clear_count = 0;
    char msg[64];
    for (;;) {
        float cm = robot_distance_cm();
        if (cm >= 0 && cm < CONFIG_ROBOT_STOP_CM) {
            if (!obstacle) {
                ESP_LOGW(TAG, "Obstacle at %.0f cm - local STOP", cm);
            }
            obstacle = true;
            clear_count = 0;
        } else if (obstacle) {
            if (cm >= CONFIG_ROBOT_STOP_CM + ROBOT_CLEAR_MARGIN_CM) {
                clear_count++;
            } else {
                clear_count = 0;   // no echo or still near: keep waiting
            }
            if (clear_count >= ROBOT_CLEAR_READINGS) {
                ESP_LOGI(TAG, "Path clear (%.0f cm)", cm);
                obstacle = false;
                clear_count = 0;
            }
        }
        // The front obstacle stop blocks forward motion only; backing away (BACK) stays allowed.
        int req = robot_requested;
        int drive = (obstacle && req != 3) ? 0 : req;
        if (drive != applied) {
            robot_drive(drive == 2 ? CONFIG_ROBOT_PWM_GO : drive == 1 ? CONFIG_ROBOT_PWM_SLOW :
                        drive == 3 ? -CONFIG_ROBOT_PWM_SLOW : 0);
            ESP_LOGI(TAG, "Motors: %s", drive == 2 ? "GO" : drive == 1 ? "SLOW" : drive == 3 ? "BACK" : "STOP");
            applied = drive;
        }
        if (sock >= 0 && (xEventGroupGetBits(s_wifi_event_group) & HOME_CONNECTED_BIT)) {
            int n = snprintf(msg, sizeof(msg), "RANGE,%lld,%.1f,%d", (long long) esp_timer_get_time(), cm, drive);
            sendto(sock, msg, n, 0, (struct sockaddr *) &dest, sizeof(dest));
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
#endif

// Receives 'DECISION,<seq>,<esp_us>,<action>' from the edge server and measures the round trip
// (CSI capture -> edge decision -> received here), and hands the action to the motors.
static void decision_rx_task(void *pvParameters) {
    xEventGroupWaitBits(s_wifi_event_group, HOME_CONNECTED_BIT, pdFALSE, pdTRUE, portMAX_DELAY);

    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in local = {};
    local.sin_family = AF_INET;
    local.sin_port = htons(CONFIG_CSI_DECISION_PORT);
    local.sin_addr.s_addr = htonl(INADDR_ANY);
    if (sock < 0 || bind(sock, (struct sockaddr *) &local, sizeof(local)) < 0) {
        ESP_LOGE(TAG, "Decision socket setup failed");
        vTaskDelete(NULL);
        return;
    }
    struct timeval tv = {0, 200000};
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    struct in_addr edge = {};
    inet_aton(CONFIG_CSI_UDP_TARGET_IP, &edge);
    ESP_LOGI(TAG, "Listening for decisions on UDP %d (only from %s)", CONFIG_CSI_DECISION_PORT, CONFIG_CSI_UDP_TARGET_IP);

    char buf[128];
    char action[16] = "NONE";
    bool edge_lost = true;
    int64_t last_rx_us = 0;
    unsigned count = 0;
    int64_t rtt_sum = 0, rtt_min = INT64_MAX, rtt_max = 0;
    int64_t last_report_us = esp_timer_get_time();

    for (;;) {
        struct sockaddr_in src = {};
        socklen_t src_len = sizeof(src);
        int n = recvfrom(sock, buf, sizeof(buf) - 1, 0, (struct sockaddr *) &src, &src_len);
        int64_t now = esp_timer_get_time();

        if (n > 0 && src.sin_addr.s_addr == edge.s_addr) {
            buf[n] = '\0';
            unsigned seq;
            long long esp_us;
            char new_action[16];
            if (sscanf(buf, "DECISION,%u,%lld,%15[^,\r\n]", &seq, &esp_us, new_action) == 3) {
                int64_t rtt = now - esp_us;
                count++;
                rtt_sum += rtt;
                rtt_min = rtt < rtt_min ? rtt : rtt_min;
                rtt_max = rtt > rtt_max ? rtt : rtt_max;
                last_rx_us = now;
                if (edge_lost) {
                    ESP_LOGI(TAG, "Edge server responding");
                    edge_lost = false;
                }
                if (strcmp(new_action, action) != 0) {
                    ESP_LOGI(TAG, "Decision: %s (seq=%u, rtt=%lld ms)", new_action, seq, (long long) (rtt / 1000));
                    strlcpy(action, new_action, sizeof(action));
                }
                robot_requested = action_to_drive(action);
            }
        }

        if (!edge_lost && now - last_rx_us > (int64_t) CONFIG_CSI_DECISION_TIMEOUT_MS * 1000) {
            // Fail-safe: no decisions from the edge server -> the motors stop.
            ESP_LOGW(TAG, "Edge server silent for >%d ms - fail-safe STOP", CONFIG_CSI_DECISION_TIMEOUT_MS);
            edge_lost = true;
            strlcpy(action, "NONE", sizeof(action));
            robot_requested = 0;
        }

        if (now - last_report_us >= 5000000) {
            if (count > 0) {
                ESP_LOGI(TAG, "Decisions: %u in 5s, rtt ms avg=%.1f min=%.1f max=%.1f, action=%s", count,
                         rtt_sum / 1000.0 / count, rtt_min / 1000.0, rtt_max / 1000.0, action);
            }
            count = 0;
            rtt_sum = 0;
            rtt_min = INT64_MAX;
            rtt_max = 0;
            last_report_us = now;
        }
    }
}

static void csi_udp_task(void *pvParameters) {
    struct sockaddr_in dest = {};
    dest.sin_family = AF_INET;
    dest.sin_port = htons(CONFIG_CSI_UDP_PORT);
    inet_aton(CONFIG_CSI_UDP_TARGET_IP, &dest.sin_addr);

    static csi_msg_t msg;
    int sock = -1;
    unsigned sent = 0, send_errors = 0;
    TickType_t last_report = xTaskGetTickCount();

    for (;;) {
        if (sock < 0) {
            xEventGroupWaitBits(s_wifi_event_group, HOME_CONNECTED_BIT, pdFALSE, pdTRUE, portMAX_DELAY);
            sock = socket(AF_INET, SOCK_DGRAM, 0);
            if (sock < 0) {
                vTaskDelay(pdMS_TO_TICKS(1000));
                continue;
            }
            ESP_LOGI(TAG, "Streaming CSI over UDP to %s:%d", CONFIG_CSI_UDP_TARGET_IP, CONFIG_CSI_UDP_PORT);
        }

        if (xQueueReceive(csi_queue, &msg, pdMS_TO_TICKS(1000)) == pdTRUE) {
            if (sendto(sock, msg.buf, msg.len, 0, (struct sockaddr *) &dest, sizeof(dest)) < 0) {
                send_errors++;
            } else {
                sent++;
            }
        }

        if (xTaskGetTickCount() - last_report >= pdMS_TO_TICKS(5000)) {
            ESP_LOGI(TAG, "UDP: sent=%u send_errors=%u queue_drops=%u", sent, send_errors, (unsigned) csi_udp_dropped);
            last_report = xTaskGetTickCount();
        }

        if (!(xEventGroupGetBits(s_wifi_event_group) & HOME_CONNECTED_BIT)) {
            close(sock);
            sock = -1;
        }
    }
}
#endif

void wifi_init() {
    s_wifi_event_group = xEventGroupCreate();

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_ap();
#if HOME_WIFI_ENABLE
    esp_netif_create_default_wifi_sta();
#endif

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT,
                                                        ESP_EVENT_ANY_ID,
                                                        &wifi_event_handler,
                                                        NULL,
                                                        NULL));
#if HOME_WIFI_ENABLE
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT,
                                                        IP_EVENT_STA_GOT_IP,
                                                        &wifi_event_handler,
                                                        NULL,
                                                        NULL));
#endif

    wifi_ap_config_t wifi_ap_config = {};
    wifi_ap_config.channel = WIFI_CHANNEL;
    wifi_ap_config.authmode = WIFI_AUTH_WPA_WPA2_PSK;
    wifi_ap_config.max_connection = MAX_STA_CONN;

    wifi_config_t wifi_config = {
            .ap = wifi_ap_config,
    };

    strlcpy((char *) wifi_config.ap.ssid, ESP_WIFI_SSID, sizeof(ESP_WIFI_SSID));
    strlcpy((char *) wifi_config.ap.password, ESP_WIFI_PASS, sizeof(ESP_WIFI_PASS));

    if (strlen(ESP_WIFI_PASS) == 0) {
        wifi_config.ap.authmode = WIFI_AUTH_OPEN;
    }

#if HOME_WIFI_ENABLE
    // AP+STA: the softAP serves the CSI transmitter; the STA joins the home network to reach the edge server.
    // The softAP follows the home router's channel once the STA connects.
    wifi_config_t sta_config = {};
    strlcpy((char *) sta_config.sta.ssid, CONFIG_HOME_WIFI_SSID, sizeof(sta_config.sta.ssid));
    strlcpy((char *) sta_config.sta.password, CONFIG_HOME_WIFI_PASSWORD, sizeof(sta_config.sta.password));

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta_config));
#else
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &wifi_config));
#endif

#if FORCE_HT20
    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_wifi_set_bandwidth(WIFI_IF_AP, WIFI_BW_HT20));
#if HOME_WIFI_ENABLE
    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20));
#endif
#endif

    ESP_ERROR_CHECK(esp_wifi_start());

    esp_wifi_set_ps(WIFI_PS_NONE);

    ESP_LOGI(TAG, "wifi_init finished. AP SSID:%s", ESP_WIFI_SSID);
}

void config_print() {
    printf("\n\n\n\n\n\n\n\n");
    printf("-----------------------\n");
    printf("ESP32 CSI Tool Settings\n");
    printf("-----------------------\n");
    printf("PROJECT_NAME: %s\n", "ACTIVE_AP");
    printf("CONFIG_ESPTOOLPY_MONITOR_BAUD: %d\n", CONFIG_ESPTOOLPY_MONITOR_BAUD);
    printf("CONFIG_ESP_CONSOLE_UART_BAUDRATE: %d\n", CONFIG_ESP_CONSOLE_UART_BAUDRATE);
    printf("IDF_VER: %s\n", IDF_VER);
    printf("-----------------------\n");
    printf("WIFI_CHANNEL: %d\n", WIFI_CHANNEL);
    printf("ESP_WIFI_SSID: %s\n", ESP_WIFI_SSID);
    printf("SHOULD_COLLECT_CSI: %d\n", SHOULD_COLLECT_CSI);
    printf("SHOULD_COLLECT_ONLY_LLTF: %d\n", SHOULD_COLLECT_ONLY_LLTF);
    printf("SEND_CSI_TO_SERIAL: %d\n", SEND_CSI_TO_SERIAL);
    printf("SEND_CSI_TO_SD: %d\n", SEND_CSI_TO_SD);
    printf("CSI_MAC_FILTER: %s\n", CSI_MAC_FILTER);
    printf("FORCE_HT20: %d\n", FORCE_HT20);
    printf("HOME_WIFI_ENABLE: %d\n", HOME_WIFI_ENABLE);
#if HOME_WIFI_ENABLE
    printf("HOME_WIFI_SSID: %s\n", CONFIG_HOME_WIFI_SSID);
#endif
#if CSI_UDP_ENABLE
    printf("CSI_UDP_TARGET: %s:%d\n", CONFIG_CSI_UDP_TARGET_IP, CONFIG_CSI_UDP_PORT);
#endif
    printf("-----------------------\n");
    printf("\n\n\n\n\n\n\n\n");
}

extern "C" void app_main() {
    config_print();
    nvs_init();
    sd_init();
    wifi_init();

#if !(SHOULD_COLLECT_CSI)
    printf("CSI will not be collected. Check `idf.py menuconfig  # > ESP32 CSI Tool Config` to enable CSI");
#endif

#if CSI_UDP_ENABLE
    csi_queue = xQueueCreate(CSI_QUEUE_LEN, sizeof(csi_msg_t));
    csi_line_sink = &csi_udp_enqueue;
    xTaskCreatePinnedToCore(&csi_udp_task, "csi_udp", 4096, NULL, 5, NULL, 1);
    xTaskCreatePinnedToCore(&decision_rx_task, "decision_rx", 4096, NULL, 6, NULL, 1);
#ifdef CONFIG_ROBOT_ENABLE
    xTaskCreatePinnedToCore(&robot_task, "robot", 4096, NULL, 4, NULL, 1);
#endif
#endif

    csi_init((char *) "AP");
}
