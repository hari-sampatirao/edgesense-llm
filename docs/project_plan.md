# EdgeSense-LLM: Privacy-Preserving Robot Perception via On-Device LLM Reasoning over Wi-Fi CSI

**Status:** Planning / hardware ordered, not yet built
**Last updated:** September 2026

---

## 1. Project Idea

### Core concept
Combine **Wi-Fi Channel State Information (CSI) sensing** with an **edge-deployed LLM** to give a low-cost mobile robot camera-free, privacy-preserving awareness of humans and obstacles around it — including through occlusions where vision fails.

### Why this is novel (as of this research pass)
- CSI-based human sensing is a mature research area (activity recognition, gesture, presence detection).
- LLM + CSI pairing is emerging (e.g., WirelessSenseLLM — zero-shot activity understanding from unsegmented CSI; MobiSys 2025 poster on LLM-powered CSI-based HAR) but is aimed at recognition tasks, not robot decision-making.
- Robotics + CSI exists (e.g., WiROS toolbox) but targets localization/SLAM, not semantic reasoning.
- Almost nothing closes the loop: **CSI sensing → LLM reasoning → robot action**, especially with the LLM running fully on-device/edge (not cloud).
- Running the LLM on a co-located edge server (DGX Spark) rather than a cloud API is itself underexplored in this space — most "edge LLM" robotics work is stuck at 3B–8B parameter models on Jetson-class hardware; a DGX Spark allows much larger quantized models (30B–70B) while still being "edge, not cloud."

### Research questions
1. How do you convert raw/noisy CSI time-series into a compact, LLM-consumable representation (short textual event descriptions, tokens, or embeddings) cheaply enough for real-time robot use?
2. Can a locally-hosted LLM make robot-relevant decisions (yield, reroute, flag anomaly, etc.) from CSI-derived events as accurately as a cloud-scale LLM, and at what latency/accuracy trade-off?
3. Does an LLM-in-the-loop generalize better to unseen/unlabeled CSI patterns (zero-shot reasoning) than a traditional classifier — i.e., does the LLM actually add value over a simpler pipeline?

### Candidate framing / working title
*"EdgeSense-LLM: Privacy-Preserving, Camera-Free Robot Perception via On-Device LLM Reasoning over Wi-Fi CSI"*

### Target venues (realistic first targets)
MDPI *Sensors*, *IEEE Access*, *IEEE IoT Journal*, or a workshop at ICRA/IROS/PerCom/SenSys.
Stretch target if results are strong: full SenSys/MobiSys/RSS paper.

---

## 2. System Architecture

Two-tier edge design (robot can't carry the DGX Spark — it needs wall power):

```
[Robot-side: mobile, battery-powered]
   ESP32 (CSI TX, fixed reference point)
   ESP32 (CSI RX, mounted on robot; also drives motors via L298N)
        |
        |  Wi-Fi (local network, same router as DGX Spark)
        v
[Edge-side: stationary, powerful]
   DGX Spark — runs quantized LLM (candidate range: 7B–70B)
   Receives CSI-derived event data, returns robot decision/action
        |
        v
   Decision sent back to robot ESP32 -> motor commands
```

**Why this still counts as "edge, not cloud":** no internet round-trip, sub-LAN latency, data never leaves the local network. This is also a comparison point worth reporting in the paper: on-robot tiny LLM vs. tethered larger edge LLM vs. cloud LLM baseline.

### Baselines to compare against in evaluation
- (a) Same pipeline with a cloud LLM instead of DGX Spark
- (b) Traditional CNN/Transformer CSI classifier, no LLM
- (c) No-CSI / blind robot baseline

### Metrics to collect
- End-to-end latency (CSI capture → decision → action)
- Power draw (robot-side and edge-side)
- Accuracy/F1 on activity or event detection
- Task success rate on the robot (e.g., reaction time to a human appearing from behind an obstacle)

---

## 3. Known Constraints / Things to Verify Early

- **CSI hardware:** using ESP32 (classic WROOM-32, not S3/C3/C6) with the community ESP32-CSI-Tool firmware — well-documented, widely used in prior research.
- **Qualcomm ath12k router: not used in this build.** Early on we considered it as a CSI source, but no confirmed established open-source CSI extraction tool exists for ath12k (WiFi 7 driver), and it was never confirmed whether its telemetry is true per-subcarrier CSI or coarser stats (RSSI/rate/TX-power). Rather than resolve that uncertainty, the project moved to ESP32 + ESP32-CSI-Tool as the sole CSI capture pipeline, since that's a proven, well-documented approach. The ath12k router remains a *possible future extension* (e.g., a second independent CSI source for cross-validation) but is out of scope for the current build.
- **Network requirement:** DGX Spark and robot's ESP32 must be on the same local network with **client/AP isolation disabled** on the router, or they won't be able to reach each other directly.
- **Ethics/IRB note:** CSI sensing can passively detect human presence/movement without consent or awareness. If experiments involve real people being sensed, check institutional policy — some venues/IRBs treat this as human-subjects research even without cameras or audio.
- **Evaluation rigor matters more than hardware cost:** multiple environments (CSI is environment-sensitive), multiple trials with statistics (not single anecdotal runs), real baselines, an ablation showing what the LLM reasoning step actually contributes, and an honest limitations section.

---

## 4. Bill of Materials (BOM)

**Budget target:** under $100
**Subtotal at last check:** $81.94 (5 items)

| # | Item | Purpose | Notes |
|---|------|---------|-------|
| 1 | Hosyond 3-Pack ESP32-WROOM-32 (CP2102) | CSI capture (1x TX, 1x RX/robot) + spare | Classic ESP32 chip required for ESP32-CSI-Tool compatibility |
| 2 | LAFVIN 2WD Smart Robot Car Kit (R3 board, ultrasonic sensor, L298N motor driver, IR remote) | Chassis, motors, wheels, motor driver | R3/Uno board will be replaced by ESP32 as the "brain"; ultrasonic sensor kept as a free ground-truth distance sensor for evaluation |
| 3 | spoubikis 4-Pack 18650 Li-ion batteries + charger | Robot power | Button-top cells; fits standard 2-cell (7.4V) cell box in LAFVIN kit |
| 4 | ELEGOO 120pcs Dupont Wire kit (M-F, M-M, F-F) | Wiring | Covers all connector combinations for breadboard + board-to-board wiring |
| 5 | ELEGOO 3-Pack 830-point Breadboard | Prototyping | One dedicated to CSI-transmitter ESP32 setup, spares for other subsystems |

**Optional add-on (not yet purchased):** USB power meter (~$10–15) — for reporting real power-draw numbers in the edge-vs-cloud comparison table.

**Not needed / already covered:** motor driver (bundled in LAFVIN kit), Jetson/GPU (DGX Spark covers all LLM inference).

---

## 5. Build Order (once hardware arrives)

1. **Flash and test one ESP32 on the desk first.** Get ESP32-CSI-Tool working with a breadboard before touching the robot. Confirm CSI values respond sensibly to hand movement near the antenna (not just noise/zeros).
2. **Set up the CSI TX/RX pair.** One ESP32 as CSI transmitter (fixed reference point in the room), one as receiver — confirm two-way CSI capture is stable.
3. **Assemble the LAFVIN chassis.** Mechanical build, can happen in parallel with step 1–2.
4. **Wire the second ESP32 to the L298N motor driver**, replacing the R3 board's role (rewire control pins from Uno-style digital pins to ESP32 GPIO).
5. **Verify DGX Spark reachability.** Confirm DGX Spark and robot ESP32 can reach each other on the local network (check client/AP isolation is off).
6. **Build the CSI → LLM bridge.** Turn raw/processed CSI features into a compact representation (text summary, tokens, or embeddings) sent to the DGX Spark.
7. **Stand up the LLM inference pipeline on DGX Spark.** Start with a mid-size quantized model (candidate: something in the 7B–30B range) before scaling up.
8. **Close the loop.** LLM decision → sent back to robot → motor action.
9. **Run baseline comparisons and start collecting evaluation data** (see Section 2 metrics).

---

## 6. Open Questions to Resolve Before/During Build

- [ ] Which quantized model size to start with on the DGX Spark (tradeoff between capability and iteration speed during development)?
- [ ] What representation works best for CSI → LLM input (raw-ish numeric summary vs. natural-language event description vs. learned embedding)?
- [ ] What's the simplest first "task" to validate the closed loop end-to-end (e.g., robot pauses when human detected nearby) before attempting anything more sophisticated (social navigation, anomaly detection, etc.)?

---

## 7. Key Prior Work to Reference / Differentiate From

- **WirelessSenseLLM** (IEEE SECON 2026) — zero-shot human motion understanding from unsegmented Wi-Fi CSI using LLMs. Closest prior work on the CSI+LLM side; does not address robotics or edge deployment.
- **WiROS** — WiFi sensing toolbox for robotics; focused on localization/SLAM, not LLM reasoning.
- **ESP32-CSI-Tool** (Hernandez) — the standard open-source CSI extraction firmware for ESP32; also referenced in "WiFi Sensing on the Edge" (IEEE COMST 2022) covering on-device WiFi sensing signal processing challenges.
- **LLM4CP** — adapts LLMs for wireless channel prediction (different application, same general LLM+wireless direction).
- **ESP32-WiFi-Sensing (thu4n)** — prior student project combining ESP32 CSI capture with Jetson Nano for edge activity recognition using a traditional classifier — useful as a direct comparison point (this project swaps the classifier for an LLM).
