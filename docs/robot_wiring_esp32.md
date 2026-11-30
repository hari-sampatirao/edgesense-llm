# Robot car: moving from the UNO to ESP32 board A

Car: LAFVIN Obstacle Avoidance Smart Car Kit **V1.2**. Board A = ESP32 receiver (MAC ec:94:cb:45:06:40).
Firmware: `ESP32-CSI-Tool/active_ap` with **EdgeSense Robot → ROBOT_ENABLE** switched on (off by default).

## Before you start
- **Batteries out** while rewiring. Unplug the UNO's USB cable.
- Take a photo of the current wiring first, so you can always go back to the kit setup.
- Parts: the existing female-female jumper wires, 1 small breadboard, **2 resistors** for the Echo divider (see below).

## Wiring table

| What | Was on UNO (V1.2) | Goes to ESP32 board A | Notes |
|---|---|---|---|
| L298N **ENA** (left speed) | 5 | **GPIO 25** | PWM |
| L298N **IN1** | 2 | **GPIO 26** | |
| L298N **IN2** | 4 | **GPIO 27** | |
| L298N **ENB** (right speed) | 6 | **GPIO 33** | PWM |
| L298N **IN3** | 7 | **GPIO 16** | labelled RX2 on some boards |
| L298N **IN4** | 8 | **GPIO 17** | labelled TX2 on some boards |
| HC-SR04 **Trig** | A1 | **GPIO 18** | 3.3 V trigger is fine for the HC-SR04 |
| HC-SR04 **Echo** | A0 | **GPIO 19 via divider** | **never connect the 5 V Echo directly** |
| HC-SR04 **VCC** | 5V | L298N **5V** terminal | sensor needs 5 V |
| HC-SR04 **GND** | GND | common GND | |
| ESP32 **VIN** (or 5V) | – | L298N **5V** terminal | powers board A from the batteries |
| ESP32 **GND** | – | L298N **GND** | **common ground is required** |
| Servo (A2) | A2 | not connected | sensor stays facing forward |

Pins avoided on purpose: 0, 2, 5, 12, 15 (boot-mode pins), 6-11 (flash), 1/3 (USB serial), 34-39 (input only).

## Echo voltage divider (5 V → ~3.3 V)

```
HC-SR04 Echo ──[ R1 = 1 kΩ ]──┬── ESP32 GPIO 19
                              │
                         [ R2 = 2 kΩ ]
                              │
                             GND
```
Any pair with R2 ≈ 2 × R1 works (e.g. 10 kΩ + 20 kΩ, or 1 kΩ + two 1 kΩ in series for R2).

**What we're using: three equal 1 kΩ resistors** (Chanzon 1/4 W pack): one as R1, two in series as R2.
5 V × 2 kΩ / 3 kΩ ≈ 3.3 V at GPIO 19. (Any three equal resistors give the same ratio.)

```
HC-SR04 Echo ──[1 kΩ]──┬── ESP32 GPIO 19
                       │
                    [1 kΩ]
                       │
                    [1 kΩ]
                       │
                      GND
```

## Power rules
- The L298N's **5V EN jumper** must be on, so its 5 V terminal is powered from the batteries.
- **Never have the laptop USB and the batteries connected at the same time** unless you know your ESP32
  board has a protection diode on USB 5V. For flashing: remove a battery (or unplug the VIN wire), then plug USB.
- All grounds connected together: batteries −, L298N GND, ESP32 GND, HC-SR04 GND.

## First test sequence
1. Wheels lifted off the table.
2. Flash board A with ROBOT_ENABLE on (USB only, batteries out). Check the boot log shows
   `Robot ready: GO=150 SLOW=110 ... stop below 25 cm`.
3. Unplug USB, insert batteries. The car joins Wi-Fi; motors stay stopped (no decisions yet).
4. Start `edge_server.py` on the edge server. The status line shows `robot <cm> cm, motors ...`.
5. Wave in front of the CSI link → PAUSE → wheels stop; calm → GO → wheels turn.
6. Hand in front of the ultrasonic sensor (closer than ~10 in) → wheels stop regardless of the decision.
7. Stop `edge_server.py` → within 1 s the wheels stop (fail-safe).


## Progress log
- 2026-11-26: robot firmware flashed to board A (boot log OK). Phase 2 (6 motor wires + L298N +5V→VIN, GND→GND)
  wired and checked from photos (a VIN/GND swap was caught and fixed before power-on). Powered from the battery,
  board A joined Wi-Fi (192.168.1.140). Next: guided wheels-lifted test with the edge server, then Phase 3 (ultrasonic).
- 2026-11-26 20:31–20:34: **wheels-lifted closed-loop test PASSED** (threshold policy, ATOM edge_server, board B ~6 ft away).
  CSI ~90–100 fps, mostly 0 % loss; decisions ~9.5/s; RANGE confirmed motors follow (GO → PAUSE/STOP on motion at
  x2–4 the idle score, back to GO when still, 5 cycles). Fail-safe: killing edge_server stopped the wheels within ~1 s.
  Log: ATOM ~/edgesense/live/robot_test_20261126_203138.out (+ _dec.csv).
  Notes: board R dropped offline once when the car was moved (likely a loose power jumper; came back after reseat/reset)
  → secure the VIN/GND jumpers. RANGE rate ~8/s while the ultrasonic is unwired (30 ms echo timeout).
  Background edge_server ignores SIGINT: stop it with `kill -TERM <pid>`.
- 2026-11-26 (evening): **Phase 3 ultrasonic DONE.** Breadboard divider as built: Echo → row 2; 1 kΩ row 2→6; D19 wire
  in row 6; 1 kΩ row 6→12; 1 kΩ row 12→blue − rail; Trig + D18 in row 30; sensor GND + board R GND on the − rail;
  sensor Vcc → L298N +5V screw (shared with the VIN jumper). Bugs found on the way: sensor Vcc still on the UNO shield
  (no echo), D18/D19 wires swapped (no echo). Hand test: 30 cm → 7 cm → 4.6 cm tracked, 1/204 no-echo, ~9 readings/s.
  Wiring tips: use the ELEGOO M-F jumpers (not stripped wire); verify pins by the printed labels, not by counting.
- 2026-11-26 23:03: **combined test PASSED** (log ~/edgesense/live/robot_test_20261126_230339.out): with the edge server
  saying GO, a hand at 21.5 cm made the car's own obstacle stop hold the motors at STOP; hand removed (~80 cm) → GO.
  Motion PAUSE/GO still works. One short CSI dip (4 fps, up to 48 % loss for ~4 s), probably the user's body next to
  board R. **All wheels-lifted tests are done; next is the first floor test.**
