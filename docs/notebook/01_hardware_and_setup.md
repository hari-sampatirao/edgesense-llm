# 01: Hardware and setup

## ESP32 boards (3× Hosyond ESP32-WROOM-32, CP2102 USB chip)
| Board | MAC | Role | Firmware | Notes |
|---|---|---|---|---|
| **A** | `ec:94:cb:45:06:40` (softAP `…:41`) | **CSI receiver**, will ride on the robot | `active_ap` (modified); **robot firmware (ROBOT_ENABLE=y) flashed 2026-11-26** | COM3 or COM4 (was COM4 on 2026-11-26); **tape label "R"** |
| **B** | `ec:94:cb:44:77:18` | **CSI transmitter**, fixed in the room | `active_sta` | Usually COM4 when both are plugged in |
| C | (not read yet) | spare | – | |

- **All three report the same USB serial number**, so Windows may give whichever board is plugged in "COM3".
  Always check which board is on a port by MAC: `esptool.py -p COM3 read_mac`. **Reset the board afterwards** (read_mac
  can leave it stuck in download mode; see `08_…`).
- One of the original micro-USB cables is **charge-only** (no data); it is fine for powering board B.
- Placement used in the recordings: boards **6 ft (1.83 m) apart, 2 ft (0.61 m) high**, antennas facing each other.
  A 12 ft session showed almost no motion signal (see `04_…`).

## ESP-IDF toolchain (Windows)
| Item | Value |
|---|---|
| ESP-IDF | **v4.3.7** at `C:\esp\esp-idf` (the version ESP32-CSI-Tool needs) |
| Tools | `%USERPROFILE%\.espressif` |
| Python env | `%USERPROFILE%\.espressif\python_env\idf4.3_py3.9_env` (Python 3.9) |
| git | not on PATH; the copy bundled with GitHub Desktop is used |
| Activate in a terminal | from `Desktop\EdgeSense-LLM`: **`. .\idf-env.ps1`** (sets the venv, git, IDF_PATH) |
| VS Code | ESP-IDF extension 2.2.0 installed; workspace `.vscode\settings.json` points at the paths above |

- Flash at **115200 baud** (`idf.py -p COM3 -b 115200 flash`); 921600 crashed esptool on these boards.
- Serial monitor / CSI output runs at **921600 baud** (set in `sdkconfig.defaults`).
- Arduino IDE is also installed (ESP32 + AVR boards). The robot kit's UNO uses a **CH340** chip (COM5); its driver
  is in the kit folder.

## Network
| Item | Value |
|---|---|
| Home Wi-Fi | `<home-wifi>` (home router, WPA2, 2.4 GHz channel 2) |
| Dev PC | `192.168.1.103` (Windows, Wi-Fi profile "Public") |
| Board A on home Wi-Fi | `192.168.1.140` (DHCP) |
| ESP32 private network | SSID **`edgesense-csi`**, channel 2, 20 MHz (HT20); board B connects to board A's softAP. The random password is in both `sdkconfig` files (not written here). |
| PC firewall rule | "EdgeSense CSI UDP 5005": inbound UDP 5005 from 192.168.1.0/24 only |

## Edge server (Gigabyte AI TOP ATOM, NVIDIA GB10, 121 GB unified memory)
| Item | Value |
|---|---|
| LAN address | **`192.168.1.114`** (Wi-Fi, DHCP-reserved). Use this, not the hostname. |
| Access from the PC | SSH over the LAN with a key (login details kept out of the repo) |
| EdgeSense folder | `~/edgesense/` (tools, sessions, results) |
| ufw rule for EdgeSense | `5005/udp` allowed from `192.168.1.0/24` only |
| LLM used | a shared **vLLM 0.26** serving **Qwen/Qwen2.5-7B-Instruct** at `127.0.0.1:8100` (no API key). Used read-only, one request at a time, **yielding** while other requests are in flight (vLLM `/metrics`). |

### How a temporary larger model was run (for reference)
Qwen2.5-14B-Instruct-AWQ, downloaded into `~/edgesense/hf_cache`, served with the existing venv:
```
env PATH=$HOME/vllm-venv/bin:$PATH HF_HOME=$HOME/edgesense/hf_cache XDG_CACHE_HOME=$HOME/edgesense/cache14b \
    VLLM_CACHE_ROOT=... TRITON_CACHE_DIR=... TORCH_EXTENSIONS_DIR=... FLASHINFER_WORKSPACE_BASE=... \
    ~/vllm-venv/bin/vllm serve Qwen/Qwen2.5-14B-Instruct-AWQ --host 127.0.0.1 --port 8200 \
    --gpu-memory-utilization 0.13 --max-model-len 4096 --max-num-seqs 2 --enforce-eager
```
- The venv's `bin` must be on PATH (vLLM needs `ninja`), and the caches go under `~/edgesense` so other caches
  are not touched and cleanup is one `rm -rf`.
- It used ~9.4 GB weights + 5 GB KV cache, was ready after ~170 s, and was stopped and deleted afterwards (memory back
  to 33 GB available).
