# EdgeSense-LLM

Camera-free robot safety using Wi-Fi sensing and an edge LLM.

An ESP32 on a small robot car measures Wi-Fi **CSI** (Channel State Information) from a second ESP32 fixed in the
room. CSI is streamed to an edge server, where a policy (a threshold rule or a local LLM) decides `GO` / `SLOW` /
`PAUSE` and sends the decision back to the car. No camera, no cloud round trip.

```
 [board T: CSI transmitter, fixed]  ~~~Wi-Fi~~~>  [board R: CSI receiver on the car]
                                                       │  CSI + RANGE over UDP :5005
                                                       ▼
                                      [edge server: tools/edge_server.py + threshold / LLM policy]
                                                       │  decisions over UDP :5006
                                                       ▼
                                      board R → L298N → motors (+ local ultrasonic stop < 25 cm)
```

## Repository layout
| Path | Contents |
|---|---|
| `ESP32-CSI-Tool/` | ESP-IDF v4.3 firmware (based on ESP32-CSI-Tool, MIT); `active_ap` = receiver/robot, `active_sta` = transmitter. See `UPSTREAM.md` |
| `tools/` | Python: edge server, LLM policy, recording, offline replay/evaluation, threshold sweep, feature analysis |
| `results/` | Frozen configs and test results used in the paper |
| `docs/robot_wiring_esp32.md` | Car wiring guide (ESP32 ↔ L298N ↔ HC-SR04) with progress log |
| `docs/notebook/` | Project notebook: hardware, firmware, commands, experiments, robot car, paper notes, lessons |
| `docs/project_plan.md` | Original research plan |
| `idf-env.ps1` | Loads the ESP-IDF environment in PowerShell |

Raw CSI recordings (`data/sessions/`, ~193 MB) are not in git.

## Quick start
1. Firmware: `. .\idf-env.ps1`, then in `ESP32-CSI-Tool/active_ap` (or `active_sta`): `idf.py menuconfig` (set Wi-Fi
   SSIDs/passwords and options under "EdgeSense"), `idf.py build`, `idf.py -p COMx -b 115200 flash`.
2. Edge server: `python3 tools/edge_server.py --bind <edge-ip> --policy threshold` (or `--policy llm`).
3. Details and exact commands: `docs/notebook/03_tools_and_commands.md`.

## Status (2026-11-27)
- CSI link ~98 fps, round trip ~40–55 ms; 11 labelled sessions; threshold vs LLM evaluation done.
- Robot car rewired to the ESP32 and all wheels-lifted closed-loop tests passed. Next: floor test, LLM policy live.

## License
MIT, see `LICENSE`. `ESP32-CSI-Tool/` is based on Steven M. Hernandez's ESP32 CSI Tool (MIT, see `ESP32-CSI-Tool/LICENSE`).
