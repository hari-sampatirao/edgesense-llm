# EdgeSense-LLM

**Wi-Fi Sensing and an Edge LLM in a Mobile-Robot Safety Loop**

Paper (SSRN preprint): https://doi.org/10.2139/ssrn.7769658
Dataset (Zenodo): https://doi.org/10.5281/zenodo.24669078

A research prototype that asks: can Wi-Fi signals, read by cheap ESP32 boards, tell a small robot that a person is
nearby, and does putting an LLM in the decision loop make the robot safer?

An ESP32 on a robot car (board R) measures Wi-Fi **CSI** (Channel State Information) and **RSSI** from a second
ESP32 placed in the room (board T). The measurements are streamed to an edge server, where a policy (a threshold
rule, a local LLM, or "stop-and-sense") decides `GO` / `SLOW` / `PAUSE` and sends the decision back to the car.
No camera and no cloud round trip.

```
 [board T: transmitter, in the room]  ~~~Wi-Fi~~~>  [board R: CSI receiver on the car]
                                                         │  CSI + RANGE over UDP :5005
                                                         ▼
                                    [edge server: tools/edge_server.py + threshold / LLM / stop-and-sense policy]
                                                         │  decisions over UDP :5006
                                                         ▼
                                    board R → L298N → motors (+ latched local ultrasonic stop at 40 cm)
```

## Main findings
All numbers are real measurements from one home, one person and one robot (see the paper for details and limits).

| | Result |
|---|---|
| Loop latency | CSI capture to decision received: 40–55 ms mean round trip, ~9.5 decisions/s at the robot |
| LLM cost | Qwen2.5-7B on the edge GPU: 0.5–0.9 s per decision, ~16 J of extra GPU energy per decision |
| Fixed boards, motion detection | Tuned threshold: 2.6 % false alarms in a still room vs 11.3 % for the 7B LLM, at similar detection |
| Crossing the link vs walking nearby | Every method near chance with varied positions (rule 58 %, 7B 54–58 %, cloud Gemini 54–58 %): the limit is the signal, not the model |
| Receiver on the moving robot | The robot's own motion hides nearby people; best balanced accuracy 56 % while moving vs 76 % while stopped |
| Live closed-loop trials (30) | **Stop-and-sense** (drive 2 s, stop, sense 1 s) detected **9 of 10** approaching people, 3–5 s after arrival, with no false stops while undisturbed |

## Repository layout
| Path | Contents |
|---|---|
| `ESP32-CSI-Tool/` | ESP-IDF v4.3 firmware (based on ESP32 CSI Tool, MIT); `active_ap` = receiver/robot, `active_sta` = transmitter. See `UPSTREAM.md` |
| `tools/` | Python: edge server and policies (`edge_server.py`, `llm_policy.py`), recording, offline evaluation (`replay_eval.py`, `through_vs_near.py`, `ego_eval.py`), live trials (`live_trial.py`, `live_events.py`), GPU power (`edge_power.py`) |
| `results/` | Frozen configs (written before each test run) and all test results used in the paper |
| `paper/` | Paper draft (`.docx`), the script that builds it (`build_paper.py`) and the figures (`figures/make_figures.py`) |
| `docs/notebook/` | Project notebook: hardware, firmware, commands, experiments, robot car, paper notes, lessons learned |
| `docs/robot_wiring_esp32.md` | Car wiring guide (ESP32 ↔ L298N ↔ HC-SR04) |
| `docs/project_plan.md` | Original research plan |
| `idf-env.ps1` | Loads the ESP-IDF environment in PowerShell |

Raw CSI recordings and live-trial logs are not in git; they are on Zenodo: https://doi.org/10.5281/zenodo.24669078 (unzip into `data/` as `data/sessions/` and `data/trials/` to run the evaluation tools).

## Hardware
Two ESP32 dev boards, a LAFVIN 4WD smart robot car kit (L298N driver, HC-SR04 ultrasonic sensor), and an edge
server with an NVIDIA GPU running vLLM (Qwen2.5-7B-Instruct). Wiring: `docs/robot_wiring_esp32.md`.

## Quick start
1. Firmware: `. .\idf-env.ps1`, then in `ESP32-CSI-Tool/active_ap` (or `active_sta`): `idf.py menuconfig` (set Wi-Fi
   SSIDs/passwords and options under "EdgeSense"), `idf.py build`, `idf.py -p COMx -b 115200 flash`.
2. Edge server: `python3 tools/edge_server.py --bind <edge-ip> --policy threshold` (or `llm`, `stopsense`).
3. A live trial: `python3 tools/live_trial.py --policy stopsense --condition person --run 1`.
4. Details and exact commands: `docs/notebook/03_tools_and_commands.md`.

## Status (2026-11-29)
- All experiments done: offline evaluations (fixed and moving receiver), cloud-LLM baseline, edge power, and 30 live
  closed-loop trials.
- Paper published on SSRN (https://doi.org/10.2139/ssrn.7769658, CC BY); journal version to follow.
- Next: detect the robot's own bumps and wheel spin (motor current or an IMU) and skip the affected sensing stops.

## Citation
```bibtex
@misc{sampatirao2026edgesense,
  author = {Sampatirao, Hari Prasad},
  title  = {{EdgeSense-LLM}: Wi-Fi Sensing and an Edge {LLM} in a Mobile-Robot Safety Loop},
  year   = {2026},
  note   = {SSRN preprint},
  doi    = {10.2139/ssrn.7769658}
}

@dataset{sampatirao2026edgesense_data,
  author    = {Sampatirao, Hari Prasad},
  title     = {{EdgeSense-LLM} dataset: {ESP32} Wi-Fi {CSI} recordings and live robot trials},
  year      = {2026},
  version   = {1.0},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.24669078}
}
```

## License
MIT, see `LICENSE`. `ESP32-CSI-Tool/` is based on Steven M. Hernandez's ESP32 CSI Tool (MIT, see `ESP32-CSI-Tool/LICENSE`).
