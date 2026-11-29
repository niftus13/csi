// CSI node: TX(soft-AP) 또는 RX(CSI 수집). 역할은 Kconfig "Node role". DESIGN.md §5, §6.
#include <string.h>
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_mac.h"
#include "nvs_flash.h"

#if CONFIG_CSI_ROLE_RX
#include "esp_timer.h"
#include "lwip/sockets.h"
#include "ping/ping_sock.h"
#endif

static const char *TAG = "csi_node";

static void wifi_common_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
}

#if CONFIG_CSI_ROLE_TX
// ---------------- TX: FW-TX-01~05 ----------------
static void tx_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *e = data;
        ESP_LOGI(TAG, "join " MACSTR " aid=%d", MAC2STR(e->mac), e->aid);
    } else if (id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *e = data;
        ESP_LOGI(TAG, "leave " MACSTR, MAC2STR(e->mac));
    }
}

static void run_tx(void)
{
    // 기본 soft-AP netif: 192.168.4.1 + DHCP 서버. 업링크·NAT 없음 (FW-TX-05 폐쇄망)
    esp_netif_create_default_wifi_ap();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, tx_event, NULL));

    wifi_config_t ap = {
        .ap = {
            .ssid = CONFIG_CSI_AP_SSID,
            .ssid_len = strlen(CONFIG_CSI_AP_SSID),
            .password = CONFIG_CSI_AP_PASSWORD,
            .channel = CONFIG_CSI_WIFI_CHANNEL,
            .authmode = WIFI_AUTH_WPA2_PSK,
            .max_connection = 8,           // FW-TX-04
        },
    };
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
    ESP_ERROR_CHECK(esp_wifi_start());

    esp_err_t err = esp_wifi_set_bandwidth(WIFI_IF_AP, WIFI_BW_HT20);   // FW-TX-02
    if (err != ESP_OK) ESP_LOGW(TAG, "HT20 set failed: %s", esp_err_to_name(err));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));                     // FW-TX-03

    ESP_LOGI(TAG, "TX soft-AP \"%s\" ch %d HT20 up", CONFIG_CSI_AP_SSID, CONFIG_CSI_WIFI_CHANNEL);
}
#endif

#if CONFIG_CSI_ROLE_RX
// ---------------- RX: FW-RX-01~07 ----------------
#define CSI_LEN 128   // LLTF만: 64 서브캐리어 × [허수, 실수]
#define CSI_QUEUE_LEN 32

typedef struct {
    uint32_t seq;
    int8_t rssi;
    uint8_t channel;
    uint32_t ts_us;
    int8_t buf[CSI_LEN];
} csi_item_t;

static QueueHandle_t s_csi_q;
static uint8_t s_ap_mac[6];
static uint8_t s_my_mac[6];
static uint32_t s_seq;   // Wi-Fi 태스크에서만 증가
static volatile bool s_ap_mac_ok;
static volatile uint32_t s_q_drops;
static esp_timer_handle_t s_reboot_timer;

// Wi-Fi 태스크에서 불린다. 복사 후 큐에 넣기만 하고, 가득 차면 버린다 (FW-RX-04)
static void csi_cb(void *ctx, wifi_csi_info_t *info)
{
    if (!s_ap_mac_ok || !info || !info->buf || info->len != CSI_LEN) return;
    if (memcmp(info->mac, s_ap_mac, 6) != 0) return;   // FW-RX-03
    // 나에게 온 유니캐스트(ping 응답)만. AP가 중계하는 브로드캐스트·멀티캐스트는 버린다
    if (memcmp(info->dmac, s_my_mac, 6) != 0) return;
    csi_item_t it = {
        .seq = s_seq++,   // 큐 넘침도 PC에서 seq 손실로 보이게 여기서 매긴다
        .rssi = info->rx_ctrl.rssi,
        .channel = info->rx_ctrl.channel,
        .ts_us = info->rx_ctrl.timestamp,
    };
    memcpy(it.buf, info->buf, CSI_LEN);
    if (xQueueSend(s_csi_q, &it, 0) != pdTRUE) s_q_drops++;
}

// DESIGN.md §6.1 형식으로 한 줄씩 UDP 전송 (FW-RX-05)
static void sender_task(void *arg)
{
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        ESP_LOGE(TAG, "socket failed");
        esp_restart();
    }
    struct sockaddr_in pc = {
        .sin_family = AF_INET,
        .sin_port = htons(CONFIG_CSI_PC_PORT),
    };
    inet_pton(AF_INET, CONFIG_CSI_PC_IP, &pc.sin_addr);

    static char line[64 + CSI_LEN * 5];
    csi_item_t it;
    for (;;) {
        if (xQueueReceive(s_csi_q, &it, portMAX_DELAY) != pdTRUE) continue;
        int n = snprintf(line, sizeof line, "CSI,%d,%lu,%lu,%d,%u,%d,",
                         CONFIG_CSI_RX_ID, (unsigned long)it.seq, (unsigned long)it.ts_us,
                         it.rssi, it.channel, CSI_LEN);
        for (int i = 0; i < CSI_LEN && n < (int)sizeof line; i++) {
            n += snprintf(line + n, sizeof line - n, i ? " %d" : "%d", it.buf[i]);
        }
        sendto(sock, line, n, 0, (struct sockaddr *)&pc, sizeof pc);
    }
}

static void start_ping(esp_ip4_addr_t gw)
{
    esp_ping_config_t pc = ESP_PING_DEFAULT_CONFIG();
    pc.target_addr.type = IPADDR_TYPE_V4;
    pc.target_addr.u_addr.ip4.addr = gw.addr;
    pc.count = ESP_PING_COUNT_INFINITE;
    pc.interval_ms = 1000 / CONFIG_CSI_PING_HZ;
    // esp_ping은 응답이나 타임아웃까지 기다린 뒤 다음 ping을 보낸다. 길면 응답 하나 잃을 때 샘플이 크게 빈다
    pc.timeout_ms = 2 * pc.interval_ms;
    pc.data_size = 8;
    esp_ping_handle_t h;
    ESP_ERROR_CHECK(esp_ping_new_session(&pc, NULL, &h));    // 콜백 없음: 응답 프레임의 CSI만 씀
    ESP_ERROR_CHECK(esp_ping_start(h));
    ESP_LOGI(TAG, "ping " IPSTR " every %lu ms", IP2STR(&gw), (unsigned long)pc.interval_ms);
}

static void start_csi(void)
{
    wifi_csi_config_t cc = {
        .lltf_en = true,
        .htltf_en = false,
        .stbc_htltf2_en = false,
        .ltf_merge_en = false,
        .channel_filter_en = false,   // 서브캐리어 평활 없이 원본
        .manu_scale = false,
        .shift = 0,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&cc));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(csi_cb, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}

static void reboot_cb(void *arg) { esp_restart(); }

static void rx_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        // FW-RX-06: 상태를 깨끗이 다시 만들기 위해 1 s 뒤 재부팅
        ESP_LOGW(TAG, "disconnected, reboot in 1 s");
        if (!esp_timer_is_active(s_reboot_timer)) esp_timer_start_once(s_reboot_timer, 1000 * 1000);
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e = data;
        ESP_LOGI(TAG, "got ip " IPSTR, IP2STR(&e->ip_info.ip));
        wifi_ap_record_t ap;
        if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
            memcpy(s_ap_mac, ap.bssid, 6);
            ESP_ERROR_CHECK(esp_wifi_get_mac(WIFI_IF_STA, s_my_mac));
            s_ap_mac_ok = true;
        }
        start_csi();
        start_ping(e->ip_info.gw);   // FW-RX-02: 게이트웨이 = TX
    }
}

static void run_rx(void)
{
    s_csi_q = xQueueCreate(CSI_QUEUE_LEN, sizeof(csi_item_t));
    const esp_timer_create_args_t ta = { .callback = reboot_cb, .name = "reboot" };
    ESP_ERROR_CHECK(esp_timer_create(&ta, &s_reboot_timer));

    esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, rx_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, rx_event, NULL));

    wifi_config_t sta = {
        .sta = {
            .ssid = CONFIG_CSI_AP_SSID,
            .password = CONFIG_CSI_AP_PASSWORD,
            .channel = CONFIG_CSI_WIFI_CHANNEL,     // FW-RX-01: 이 채널만 스캔
            .scan_method = WIFI_FAST_SCAN,
            .threshold.authmode = WIFI_AUTH_WPA2_PSK,
        },
    };
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_err_t err = esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20);
    if (err != ESP_OK) ESP_LOGW(TAG, "HT20 set failed: %s", esp_err_to_name(err));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));    // FW-RX-07

    xTaskCreate(sender_task, "csi_send", 4096, NULL, 5, NULL);
    ESP_LOGI(TAG, "RX id %d -> %s:%d, ping %d Hz", CONFIG_CSI_RX_ID, CONFIG_CSI_PC_IP,
             CONFIG_CSI_PC_PORT, CONFIG_CSI_PING_HZ);

    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(10000));
        if (s_q_drops) ESP_LOGW(TAG, "queue drops: %lu", (unsigned long)s_q_drops);
    }
}
#endif

void app_main(void)
{
    wifi_common_init();
#if CONFIG_CSI_ROLE_TX
    run_tx();
#else
    run_rx();
#endif
}
