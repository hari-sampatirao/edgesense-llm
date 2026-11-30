# EdgeSense-LLM: project notebook

*Last updated: 2026-11-27.* This folder documents everything done so far, so the project can be resumed without
the original chat. Read this file first, then the numbered files as needed.

## What the project is
Camera-free robot perception: Wi-Fi **CSI** (Channel State Information) measured by an ESP32 on a small robot car
is streamed to an **edge server** (Gigabyte AI TOP ATOM), where a policy (a threshold rule or a
**local LLM**) decides what the robot should do (`GO` / `SLOW` / `PAUSE`), and the decision is sent back to the
robot. No cloud round trip. The aim is a research paper (MDPI Sensors, IEEE Access, IoT Journal or a workshop).

```
 [board B: CSI transmitter, fixed in room] ~~~Wi-Fi~~~> [board A: CSI receiver on the robot car]
                                                              │  CSI over home Wi-Fi (UDP 5005)
                                                              ▼
                                         [ATOM edge server: edge_server.py + threshold / LLM]
                                                              │  decisions (UDP 5006)
                                                              ▼
                                               board A → L298N → motors (working since 2026-11-26)
```

## Where things are
| What | Location |
|---|---|
| **Code (firmware + Python tools)** | `%USERPROFILE%\Desktop\EdgeSense-LLM\` (`ESP32-CSI-Tool\`, `tools\`, `idf-env.ps1`) |
| Recorded CSI sessions (193 MB) | `%USERPROFILE%\Desktop\EdgeSense-LLM\data\sessions\` and on the ATOM in `~/edgesense/sessions/` |
| Result files (frozen configs, test results) | `Desktop\EdgeSense-LLM\results\` (copy in `docs\results_snapshot\` here) |
| Robot wiring guide | `Desktop\EdgeSense-LLM\docs\robot_wiring_esp32.md` (copy in `docs\results_snapshot\`) |
| Robot car kit files (V1.2!) | `%USERPROFILE%\Desktop\Hari_AIML_expt\EdgeSense-LLM\proj\` |
| Tools on the edge server | `~/edgesense/` on the ATOM (reached over SSH on the LAN) |
| Original project plan | `EdgeSense-LLM.pdf` (attached in the chat), summarised in `07_paper_notes_and_related_work.md` |

## Status at a glance
| Area | Status |
|---|---|
| ESP-IDF toolchain, CSI firmware | ✅ working (ESP-IDF v4.3.7) |
| TX/RX ESP32 pair (~98 CSI frames/s) | ✅ working |
| CSI over Wi-Fi to the edge, decisions back, round trip ~40–55 ms | ✅ working (PC and ATOM as edge) |
| Labelled recording + offline replay/evaluation pipeline | ✅ working, 11 sessions recorded |
| Motion detection: threshold vs LLM | ✅ evaluated (threshold better; see `04_…`) |
| Through-the-line vs nearby: rule vs LLM 7B/14B/Opus | ✅ evaluated (all near chance with varied positions) |
| Robot car | ✅ rewired from the UNO to ESP32 board A ("R") on 2026-11-26 (motors, power, ultrasonic with 1k/1k/1k divider) |
| ESP32 robot firmware (motors + ultrasonic + fail-safes) | ✅ flashed 2026-11-26; all **wheels-lifted** tests passed (motion → STOP, calm → GO, hand < 25 cm → local stop, edge silent → stop in ~1 s). **Floor test next** |
| CSI **phase** features (idea from the "Beyond Amplitude" paper) | ✅ tested: no benefit on ESP32 (AUC ~0.55 vs 0.89 for RSSI) |

## How to resume (in order)
1. ~~Batteries, Lesson 8 motor test, rewiring to board A, flashing, wheels-lifted tests~~: all done 2026-11-26
   (see `05_robot_car.md` and the progress log in `robot_wiring_esp32.md`).
2. **Floor test** in open space (~10 ft clear), threshold policy, hand near the battery switch, board B powered.
   First check the ATOM's Wi-Fi is up (`08_…`, "ATOM Wi-Fi drop").
3. **LLM policy live** on the car (`edge_server.py --policy llm --no-prev-action`).
4. Tape down loose jumpers on the car.
5. Paper: cloud-LLM comparison through the Claude API (smoke test, then 3 variants × 24 v2 test blocks, ~$2–4).
6. Optional research: RSSI-based policy on new held-out recordings; boards raised to ~3.3 ft.
7. Code is under git since 2026-11-27 (repo `edgesense-llm`, see the repo README).

## Index
- `01_hardware_and_setup.md`: boards, MACs, COM ports, ESP-IDF, network, edge server access
- `02_firmware.md`: firmware features, settings (Kconfig), UDP message formats
- `03_tools_and_commands.md`: every tool with exact commands
- `04_experiments_and_results.md`: sessions, protocols, all results and findings
- `05_robot_car.md`: kit V1.2, pin maps, ESP32 wiring plan, parts on order
- `07_paper_notes_and_related_work.md`: research questions, findings for the paper, references
- `08_lessons_and_gotchas.md`: traps we hit and how to avoid them
- `results_snapshot/`: copies of the result JSON files and the wiring guide
