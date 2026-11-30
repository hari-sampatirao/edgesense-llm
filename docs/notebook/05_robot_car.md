# 05: Robot car

## Kit
**LAFVIN Obstacle Avoidance Smart Car Kit V1.2** (not V2.2!). Files (manual PDF, code, CH340 driver):
`%USERPROFILE%\Desktop\Hari_AIML_expt\EdgeSense-LLM\proj\`.
⚠️ The "LAFVIN 2WD Smart Robot Car Kit V2.2" download in `~\Downloads` uses **different pins**; don't use it.

Assembled 2026-10-02: single-plate chassis, 2 DC motors + wheels, caster, L298N motor driver, UNO + Sensor Shield
v5, HC-SR04 ultrasonic on an SG90 servo, IR receiver, 2×18650 holder (it **does have an on/off switch**).

## UNO pin map (from the V1.2 code, Lessons 6/8/10)
| Function | UNO pin |
|---|---|
| Ultrasonic Trig / Echo | **A1 / A0** |
| Servo | A2 |
| Left motor ENA (PWM) / IN1 / IN2 | 5 / 2 / 4 |
| Right motor ENB (PWM) / IN3 / IN4 | 6 / 7 / 8 |
| Forward | IN1 H, IN2 L, IN3 H, IN4 L |

## Tests done
- UNO upload works (Arduino IDE, board "Arduino Uno", port **COM5** CH340).
- **Ultrasonic test (V1.2 Lesson 6) works on USB power**: read 23 cm, changes with hand distance. (Running V2.2
  code earlier gave 0 cm because it reads pins 12/13.)
- **Motor test (V1.2 Lesson 8, Nov 26): passed.** On the floor the car drives forward toward the ultrasonic sensor, spins left/right and drives backward, so the kit's forward pattern (IN1 H, IN2 L, IN3 H, IN4 L) is correct; no wire swaps needed.

## Parts ordered (2026-10-03)
| Item | Arrives |
|---|---|
| Chanzon 1 kΩ 1/4 W resistors (100 pcs, metal film, 1 %) | ✅ received Oct 5 |
| spoubikis 3200 mAh 18650 button-top, 2-pack + charger | ✅ received (by Nov 26) |
Recommended but not (yet) ordered: digital multimeter, 2×18650 holder **with switch**, USB power meter (paper's
power metric), mini breadboard, small USB power bank for board B.

## ESP32 board A on the car: plan (full guide: `results_snapshot/robot_wiring_esp32.md`)
| Wire | UNO pin | ESP32 GPIO |
|---|---|---|
| ENA / IN1 / IN2 | 5 / 2 / 4 | **25 / 26 / 27** |
| ENB / IN3 / IN4 | 6 / 7 / 8 | **33 / 16 / 17** |
| Ultrasonic Trig | A1 | **18** |
| Ultrasonic Echo | A0 | **19 through a divider**: Echo –[1k]– GPIO19 –[1k]–[1k]– GND (≈3.3 V) |
| Ultrasonic VCC / GND | 5V / GND | L298N 5V / common GND |
| ESP32 VIN / GND | – | L298N **5V** / GND (5V EN jumper on) |
- Board A rides on the car and is powered by the batteries; **no USB while driving**.
- **Never connect laptop USB and batteries at the same time**; for flashing, take a battery out.
- Board B stays fixed in the room at 2 ft height, on its USB charger.
- Breadboard only needed for the 3 resistors; jumper wires can go straight onto board A's pins.
- Height question: on the car, board A sits ~4–6 in high vs 2 ft in the recordings. Consider a ~12 in mast, or treat
  it as a new condition.

## Status 2026-11-26: rewired to board A and tested (wheels lifted)
Wired as planned above (exact as-built wire colours and breadboard rows: progress log in
`robot_wiring_esp32.md`). The UNO is no longer used. Tests passed:
- Motors spin on battery; board A answers on home Wi-Fi at 192.168.1.140.
- Closed loop with `edge_server.py --policy threshold`: hand waving → PAUSE (motors STOP), calm → GO; CSI ~90–100
  fps, 9.5 decisions/s. Stopping the server → motors stop within ~1 s.
- Ultrasonic: 134 cm baseline, hand 30 → 4.6 cm; 1 no-echo in 204 readings.
- Combined: state GO + hand at 21.5 cm → local STOP; hand removed → GO.
- Logs on the ATOM: `~/edgesense/live/robot_test_20261126_203138.out`, `..._20261126_230339.out`.
Two wiring mistakes found during testing: sensor Vcc left on the UNO shield, and the D18/D19 wires swapped.

## Robot firmware behaviour (tested 2026-11-26)
- `GO` → forward PWM 150/255; `SLOW` → 110; `PAUSE` → stop.
- **Local obstacle stop**: ultrasonic < 25 cm (~10 in) → stop regardless of the edge decision.
- **Edge-silent fail-safe**: no decision for 1 s → stop.
- Sends `RANGE,<esp_us>,<cm>,<drive>` at 10 Hz to the edge server (ground truth); `edge_server.py` logs it and shows
  `robot <cm> cm, motors …`.

## Next: floor test, then the LLM policy live (steps below were completed 2026-11-26)

## Resume steps when the batteries arrive (done)
1. Charge both cells fully. Insert with the switch off and the wheels lifted.
2. UNO + V1.2 **Lesson 8** (`proj\Code\Lesson 8 L298N Motor Driver`): forward, backward, rotate left, rotate right,
   stop, 2 s each. Note what each wheel does.
3. Batteries out. Rewire to board A per the guide, including the 1k/1k/1k Echo divider.
4. Set `ROBOT_ENABLE=y`, `idf.py reconfigure`, build, flash board A (USB, batteries out); boot log should show
   `Robot ready: GO=150 SLOW=110 … stop below 25 cm`.
5. USB out, batteries in (wheels lifted), start `edge_server.py` on the ATOM, then walk through the guided test steps
   (motion → PAUSE, calm → GO, hand in front of the sensor → stop, stop the server → stop within 1 s).

## Floor test 2026-11-27 (threshold policy)
- **Run 1** (5 min, `floor_test_20261127_084926`): CSI 85–100 fps with ~0 % loss while driving. Local ultrasonic stop
  worked every time (stopped at 17–19 cm reported). Edge decisions: 35 PAUSE / 34 GO in 5 min, i.e. stop-and-go every
  few seconds. Cause: the receiver is on the moving car, so the car's own motion (and the user moving nearby) changes
  CSI like a person moving. **Key finding for the paper: the threshold rule cannot separate self-motion from people.**
- **Run 2** (`floor_run2_20261127_085958`, user standing still): edge stayed GO (no PAUSE), but the car drove onto the
  rug edge, veered, and hit the **exercise bike's low base bar** (~2–3 in high). The HC-SR04 beam passed over the bar
  and measured the post behind it. **Limitation: ultrasonic can't see low obstacles; no cliff/stairs detection.**
- Board R did not lose power; the user switched the battery off after the hit.
- Changes prepared: stop distance 25 → 40 cm, PWM GO 150 → 120, SLOW 110 → 100 (built, to be flashed);
  `edge_server.py --range-log` logs every RANGE report (deployed on the ATOM, backup `edge_server.py.bak_20261127`).
- Next runs: bare floor only, ~10 ft diagonal from a corner toward a tall wall, away from the stairs doorway and the
  bike, user standing still ≥ 5 ft to the side.
- **Run 3** (`floor_run3_20261127_162858`, stop 40 cm, GO 120): car approached a wall **at an angle** and touched it.
  Range log showed the cause: the old stop released on any single reading ≥ STOP_CM, and angled-wall echoes gave
  spurious long readings (e.g. 104 cm) or no echo (10 % of 883 readings), so it crept on to 2 cm.
- **Fix: latched obstacle stop** (`main.cc` robot_task): one reading < 40 cm stops; release only after 5 consecutive
  readings ≥ 55 cm; no-echo never releases. Flashed 2026-11-27.
- **Run 4** (`floor_run4_20261127_163638`): stop latched at boot (something near the laptop) and every reading was
  no-echo, so the car stayed stopped until a hand in front gave clear readings. Then threshold stop-and-go again.
- **Run 5** (`floor_run5_20261127_164027`, `--pause-ratio 1000` = edge PAUSE disabled, edge fail-safe still active):
  head-on: 157 → 84 cm driving, **stopped at 36.7 cm and stayed**; angled (~30°): **stopped at ~30–40 cm and stayed**,
  spurious single readings ignored. CSI loss up to 30 % briefly while driving fast, recovered when stopped.
- Limitations for the paper: ultrasonic misses low obstacles and drops; very steep angles may never echo; a stop
  latched with only no-echo readings needs a clear reading to release.

## LLM policy live on the car, 2026-11-27 (`--policy llm --no-prev-action`, Qwen2.5-7B, ~0.54 s per call, 0 errors)
Runs `floor_llm1/2/3_*` (threshold rule computed in shadow on the same CSI). Car stopped at the wall every time
(35–40 cm, latched local stop). The user walked across in front of the car in llm3.

| Run | min | decision changes/min (threshold / LLM) | PAUSE % (thr / LLM) | LLM SLOW % | PAUSE agreement |
|---|---|---|---|---|---|
| llm1 | 1.4 | 0.7 / 13.6 | 46 / 41 | 23 | 93 % |
| llm2 | 1.1 | 6.4 / 21.8 | 54 / 40 | 44 | 80 % |
| llm3 | 0.3 | 7.0 / 24.6 | 16 / 11 | 58 | 84 % |

Findings: the LLM pauses a bit less than the threshold rule but **switches decisions 2–20× more often** (no hysteresis,
no previous action) and leans on SLOW; it does **not** separate the car's own motion from a person either. Ideas:
tell the policy the robot's own drive state (ego-motion context), add smoothing/hysteresis or the previous action,
learn separate idle baselines for "moving" vs "stopped".
- **Video run** (`floor_video2_20261127_170407`, threshold): the idle level was learned **while the car was already
  driving** (score ~29 vs ~4 when stopped), so the car drove ~9 ft to the wall with **no self-motion PAUSE**, then the
  latched stop held it at the wall (closest reading 17 cm). The user's walk-past was detected (PAUSE ×2.2) only
  after the car had stopped. Supports the idea of separate idle baselines for moving and stopped. Filmed by the user.
