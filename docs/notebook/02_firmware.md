# 02: Firmware (ESP32-CSI-Tool, modified)

Base: https://github.com/StevenMHernandez/ESP32-CSI-Tool (ESP-IDF v4.3). Location:
`Desktop\EdgeSense-LLM\ESP32-CSI-Tool\`. Both projects have an `sdkconfig.defaults` with the README's required
settings: CSI enabled, 1000 Hz FreeRTOS tick, 921600 baud console/monitor.

## Board B: `active_sta` (transmitter)
- Joins board A's network `edgesense-csi` (channel 2) and sends ~100 UDP packets/s (`PACKET_RATE` 100).
- CSI printing is **off** on the transmitter.
- Addition: the disconnect **reason code** is logged (15/204 = wrong password, 201 = network not found, 2 = auth expired).
- Note: the upstream code sends to the fixed address `192.168.4.1` (board A's softAP).

## Board A: `active_ap` (receiver; most of the EdgeSense work)
| Feature | Details |
|---|---|
| AP + STA at once | softAP `edgesense-csi` for board B **and** station on home Wi-Fi `<home-wifi>` |
| 20 MHz | `FORCE_HT20` on both interfaces (no 40 MHz overlap with the home router) |
| Transmitter filter | `CSI_MAC_FILTER = EC:94:CB:44:77:18`: only board B's frames produce CSI lines |
| CSI over UDP | each CSI line goes through a queue to a sender task, then to `CSI_UDP_TARGET_IP:5005` (ATOM `192.168.1.114`; the PC `192.168.1.103` was used earlier). Queue drops are counted. |
| Decisions back | listens on UDP **5006**, accepts only from `CSI_UDP_TARGET_IP` |
| Round trip | logs decisions/5 s with RTT avg/min/max (capture → edge → back, all on board A's clock) |
| Fail-safe | no decision for `CSI_DECISION_TIMEOUT_MS` (1000 ms) → "edge silent – fail-safe STOP" |
| Passwords in log | boot log no longer prints Wi-Fi passwords |
| **Robot** (`ROBOT_ENABLE`, **off by default**) | motors from decisions; ultrasonic local stop; sends RANGE messages (see below and `05_…`) |

Shared code changed: `_components/csi_component.h` (MAC filter, `csi_line_sink` hook) and new
`_components/robot_component.h` (L298N PWM via LEDC at 1 kHz, 8-bit duty; HC-SR04 read).

## Kconfig settings (menuconfig, or edit `sdkconfig`, then run `idf.py reconfigure`)
| Menu | Setting | Value now |
|---|---|---|
| ESP32 CSI Tool Config | `WIFI_CHANNEL` | 2 |
| | `ESP_WIFI_SSID` / `PASSWORD` | `edgesense-csi` / (random, in sdkconfig) |
| | `CSI_MAC_FILTER` | `EC:94:CB:44:77:18` |
| | `FORCE_HT20` | y |
| EdgeSense Home Wi-Fi Bridge | `HOME_WIFI_ENABLE`, `HOME_WIFI_SSID` | y, `<home-wifi>` (password copied from the Windows profile) |
| | `CSI_UDP_ENABLE`, `CSI_UDP_TARGET_IP`, `CSI_UDP_PORT` | y, `192.168.1.114`, 5005 |
| | `CSI_DECISION_PORT`, `CSI_DECISION_TIMEOUT_MS` | 5006, 1000 |
| EdgeSense Robot | `ROBOT_ENABLE` | **n** (turn on after rewiring) |
| | pins ENA/IN1/IN2/ENB/IN3/IN4/TRIG/ECHO | 25/26/27/33/16/17/18/19 |
| | `ROBOT_PWM_GO` / `ROBOT_PWM_SLOW` / `ROBOT_STOP_CM` | 150 / 110 / 25 |

## UDP message formats
| Direction | Format | Notes |
|---|---|---|
| board A → edge :5005 | `EDGE,<seq>,<esp_us>,CSI_DATA,AP,<mac>,<rssi>,…,[<128 int8 values>]` | seq gaps = packet loss; `esp_us` = capture time on board A |
| PC → edge :5005 | `MARK,<idx>,<label>` | phase markers from `record_session.py` (sent 3×) |
| board A → edge :5005 | `RANGE,<esp_us>,<cm or -1>,<drive 0/1/2>` | robot ultrasonic ground truth, 10 Hz (robot firmware) |
| edge → board A :5006 | `DECISION,<seq>,<esp_us>,<GO\|SLOW\|PAUSE>` | echoes the newest CSI frame for the RTT measurement |

CSI line fields (from upstream): `type,role,mac,rssi,rate,sig_mode,mcs,bandwidth,smoothing,not_sounding,aggregation,
stbc,fec_coding,sgi,noise_floor,ampdu_cnt,channel,secondary_channel,local_timestamp,ant,sig_len,rx_state,
real_time_set,real_timestamp,len,CSI_DATA`.
The data array is pairs of (imaginary, real) int8 per subcarrier; the first 4 bytes are invalid, and (0,0) pairs are null subcarriers.

## Build and flash
```powershell
cd %USERPROFILE%\Desktop\EdgeSense-LLM
. .\idf-env.ps1
cd ESP32-CSI-Tool\active_ap
idf.py reconfigure        # after any Kconfig change
idf.py build
idf.py -p COM3 -b 115200 flash      # check the MAC first; batteries out if on the robot
```
