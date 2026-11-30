# 04: Experiments and results

All numbers below are from recorded sessions replayed offline unless marked "live". Result files are in
`Desktop\EdgeSense-LLM\results\` (copies in `results_snapshot\`).

## A. Bring-up milestones (live)
| Milestone | Result |
|---|---|
| Single ESP32 (`active_sta`) on the home router | CSI only from router **beacons**, ~10 frames/s; hand wave visible (idle ~2.5, wave 6–13) |
| TX/RX ESP32 pair | **~98 CSI frames/s**; motion score up to 5× idle with boards ~1.5–2 m apart |
| Boards close together (on the PC) | weak response (≤1.5–1.9×): **placement matters a lot** |
| CSI over Wi-Fi to the PC | ~93–97 frames/s, **0 % loss** (sequence numbers) |
| Closed loop, PC as edge | decisions ~9.2/s, all received; **RTT avg 41–55 ms**, min ~10 ms, max 120–196 ms |
| Closed loop, ATOM as edge | RTT avg 43–52 ms, min 10–12 ms, max 83–201 ms; 98 fps; 0 % loss |
| LLM in the loop (Qwen2.5-7B, ATOM) | decision latency **~0.5–0.6 s action-only**, ~1.4 s (later 2–2.8 s) with a reason; structured JSON output required |

## B. Sessions
| Session | Protocol | Placement | Role | Notes |
|---|---|---|---|---|
| 20260923_195405 | standard (old, no settle/return) | ~5–6.5 ft | pilot1 | excluded |
| 20260930_200115 | standard | **12 ft**, 2 ft high | distance experiment | almost no motion signal |
| 20260930_205453 | standard | 6 ft, 2 ft | **dev** (detection) | |
| 20260930_210626 | standard | 6 ft, 2 ft | test 1 (detection) | ~19 % UDP loss; anomalous weak signal |
| 20260930_211354 | standard | 6 ft, 2 ft | test 2 (detection) | 1.8 % loss |
| 20261001_061812 | through_vs_near | 6 ft, 2 ft | dev (tvn), later train | |
| 20261001_062750 | through_vs_near | 6 ft, 2 ft | test (tvn), later train | |
| 20261001_063714 | through_vs_near | 6 ft, 2 ft | test (tvn), later train | |
| 20261001_161106 | through_vs_near_v2 | 6 ft, 2 ft | dev v2 (train) | |
| 20261001_161951 | through_vs_near_v2 | 6 ft, 2 ft | test v2 | |
| 20261001_162845 | through_vs_near_v2 | 6 ft, 2 ft | test v2 | 7 % loss; MARK 12 lost, rebuilt |

## C. Distance effect (same 2 ft height): median motion ratio per phase
| Phase | ~5–6.5 ft (pilot) | **6 ft** | **12 ft** |
|---|---|---|---|
| idle | 0.97 | 0.97 | 0.96 |
| walk through the line | 1.88 | **1.88** (max 4.7) | **1.17** (max 1.5) |
| walk nearby | 2.11 | 1.69 | 0.97 |
| stand still nearby | (contaminated) | 0.99 | 0.93 |
**Finding:** doubling the distance (6 → 12 ft) nearly removes the signal; **a person standing still is not detected**.

## D. Task 1: motion detection (GO/SLOW/PAUSE), threshold vs LLM
Method: tune on dev (20260930_205453) only, freeze (`frozen_config_2026-09-30.json`), run once on tests 210626 + 211354.

Dev, threshold sweep: best **pause at 1.5× idle, clear hold 1 s**: idle false alarm 8.6 %, motion 98.7 %, delay 2.3 s.
(The old default 2.0×/2 s: 10.0 % / 92.3 % / 4.1 s.) False alarms never fell below ~6 %: real movement in some "idle" stretches.

Dev, LLM prompt variants (Qwen2.5-7B, no previous action, action-only):
| Prompt | idle false alarm | motion detected (PAUSE) | delay |
|---|---|---|---|
| v1 | 40.7 % | 96.3 % (56.3 %) | 0.2 s* |
| v2_binary (GO/PAUSE only) | 10.6 % | 53.3 % | 3.4 s |
| **v3_rules** (10 s history + back-to-GO rule) | 15.4 % | 92.8 % (48.5 %) | 2.8 s |
\* misleading: v1 says SLOW at random, so it is often already alerting when motion starts.
Including the LLM's **previous action in the prompt made it worse** (it flip-flops).

Test (frozen, run once):
| | threshold 1.5×/1 s | LLM v3_rules |
|---|---|---|
| idle false alarm | **2.6 %** | 11.3 % |
| motion detected | 50.3 % | 54.6 % |
| walking phases caught at all | 4 of 6 | 6 of 6 |
| LLM latency | – | p50 536 ms, p95 614 ms |
Post-hoc: test 1 (210626) had almost no motion signal (ratio ~1.05; also 19 % loss). On the clean test 2, threshold ≈ LLM on detection; the LLM has ~2.4× more false alarms.

## E. Task 2: walking THROUGH the TX–RX line vs walking NEARBY
Unit: one block = middle ~6 s of each 10 s activity phase. Code: `tools/through_vs_near.py`.

**Key physics finding (dev):** crossing the line blocks the direct path, so there are **deep RSSI dips** (8–17 dB) vs
≤5 dB walking nearby. The amplitude-normalised motion score **cannot** separate them; RSSI can.
RSSI variation is also a **more robust motion detector** than the motion score (window AUC 0.90 vs 0.69 on the
anomalous test 1).

v1 protocol (no position variation), test = 24 blocks:
| Approach | accuracy | through | nearby |
|---|---|---|---|
| rule: RSSI dip ≥ 6.5 dB | 17/24 (71 %) | 12/12 | 5/12 |
| 7B plain / physics hint / few-shot (12 ex.) | 42 % / 54 % / **75 %** | | |
| 14B (AWQ) plain / physics / few-shot | 63 % / 63 % / 75 % | | |

v2 protocol (positions varied on purpose), train 48 blocks, test 24 blocks:
| Approach | accuracy | through | nearby |
|---|---|---|---|
| rule: RSSI std ≥ 1.75 (train 41/48) | 14/24 (58 %) | 8/12 | 6/12 |
| 7B plain / physics / few-shot (48 ex.) | 54 % / 54 % / 58 % | | |
| **Claude Opus (blind preview, sub-agents)** plain / physics / few-shot | **50 % / 54 % / 54 %** | | |
| **Gemini 3.5 Flash-Lite (API, 2026-11-29)** plain / physics / few-shot | **58 % / 54 % / 54 %** | 8/12, 7/12, 7/12 | 6/12, 6/12, 6/12 |
By kind of walk: **crossing in the middle is recognised (4/4)**; crossing close to a board looks like walking
nearby (and vice versa) at 2 ft board height.

**Conclusion:** with varied positions every method, from a one-line rule to a frontier LLM, is near chance. **The
limit is the information in the signal, not the model.** Larger models help zero-shot (7B 42 % → 14B 63 % on v1)
but do not beat few-shot or the rule. A cloud API run (Gemini 3.5 Flash-Lite, same frozen prompts, results/test_results_tvn_v2_gemini_2026-11-29.json) confirms this; a first pass hit free-tier 429/503 errors and was rerun with back-off (errors default to NEARBY and would inflate scores). The earlier 71–75 % was optimistic (positions not varied).

## F. CSI phase features (2026-10-03; tool `tools/phase_features.py`)
Recipe after "Beyond Amplitude": 52 data subcarriers (-26..26) in frequency order; per frame, unwrap across
subcarriers and remove the least-squares line; then temporal variation over 1 s windows.
Explored on train/dev sessions only (205453, 061812, 062750, 063714, 161106). Window AUC, pooled:
| Feature | idle–through | idle–nearby | nearby–through |
|---|---|---|---|
| **RSSI std** | **0.89** | **0.82** | **0.69** |
| amplitude std (motion score) | 0.78 | 0.70 | 0.63 |
| sanitised phase std | 0.55 | 0.48 | 0.57 |
| phase change per frame | 0.57 | 0.44 | 0.64 |
| phase change p90 | 0.58 | 0.46 | 0.62 |
**Finding:** on single-antenna ESP32 CSI, sanitised phase adds essentially nothing (AUC ~0.5–0.6; best single
sessions ~0.7–0.8). Likely cause: no second antenna for cross-antenna phase differences, and a noisier receiver than
Nexmon. Not run on test sessions (no benefit on training data, so the test data stays unused).
RSSI std is the most robust feature, including across sessions (pooled 0.89 vs amplitude 0.78).

## G. Notes for interpreting
- Sample sizes are small (24 blocks per test): ±1 block ≈ ±4 %; 18/24 has a 95 % CI of roughly 53–90 %.
- Test sets are "used" once evaluated; further tuning needs new held-out recordings.
- Earlier 14B runs named `tvn_test14b_*` / `tvn_v2_14b_*` on the ATOM are **invalid** (cut-off JSON counted as NEARBY).
  Valid 14B runs: `tvn_v3_14b_*`.

## H. Ego-motion study (2026-11-27): person detection with the receiver ON the moving car
Tools: `record_session.py --protocol ego_motion` (car scripted with FORCE: stopped, or shuttling SLOW forward /
BACK 2.5 s), `ego_eval.py` (1 s windows, step 0.5 s, 2 s guard; calibration = first idle_stop + first idle_move
phase per session, not scored). Person: still ≥ 10 ft away, or walking around the car within ~3 ft.

**Geometry check (car parked, 12 s phases; ratio of motion score / RSSI std to still):**
| Setup | crossing car–T | walking around car |
|---|---|---|
| R on floor (~4 in), T at ~2.5 ft | amp ×1.2 | amp ×1.0 (nothing) |
| R raised to ~2 ft, T at ~2.5 ft | amp ×1.7, RSSI ×2.1 | amp ×1.8, RSSI ×2.2 |
| both on the floor | amp ×1.2, RSSI ×3.0 | amp ×1.4, RSSI ×2.8 |
Recording `ego1_dev` (R on floor, T raised): every method at chance even in-sample (excluded from the main study).

**Main study, both boards on the floor:** F1 (dev, ~5 ft), F2 (train, ~7 ft), F3 (test, ~6 ft, car turned 90°),
F4 (test, ~8 ft). Self-motion raises RSSI std ×4–5 and the motion score ×1–2.5 while shuttling.
Frozen on F1+F2 (`results/ego_frozen_config_2026-11-27.json`), run once on F3+F4
(`results/ego_test_results_2026-11-27.json`). % PAUSE and balanced accuracy (stopped / moving):
| Policy | idle stop | idle move | walk stop | walk move | bal. stopped | bal. moving |
|---|---|---|---|---|---|---|
| amplitude, single idle level (today's live rule) | 77 | 100 | 82 | 100 | 52 | 50 |
| amplitude, per-drive-state idle level | 77 | 4 | 82 | 12 | 52 | 54 |
| RSSI std, single idle level | 17 | 99 | 69 | 99 | **76** | 50 |
| **RSSI std, per-drive-state idle level** (k 1.41 / 1.08) | 17 | 46 | 69 | 49 | **76** | 51 |
| logistic regression (both ratios + drive state) | 0 | 21 | 38 | 26 | 69 | 52 |
| LLM 7B, no drive state | 98 | 100 | 100 | 100 | 51 | 50 |
| LLM 7B, told the drive state + per-state ratios | 91 | 59 | 93 | 73 | 51 | 57 |
LLM latency p50 901 ms (longer prompt), 0 errors.

**Findings:** (1) while the car drives, no method detects the person (≈ chance): self-motion dominates;
per-drive-state idle levels remove most self-motion false alarms but cannot recover detection. (2) With the car
stopped, RSSI variation detects a person nearby (balanced 76 %, 69 % detection at 17 % false alarms); amplitude
does not at floor level. (3) Receiver height matters more than any model choice. (4) The LLM adds nothing here and
pauses almost always. ⇒ Design: **stop-and-sense** (drive short legs, stop ~2 s, sense RSSI, continue or wait),
implemented as `edge_server.py --policy stopsense` (k = 1.41 frozen) for the live trials.

## I. Live closed-loop trials, Session 3 (2026-11-27 evening)
Tools: `live_trial.py` (40 s runs, car starts ~10 ft from a wall, board T on the floor; 'person' runs: high beep at
a random 12–20 s, person walks around the car within ~3 ft for 8 s), `trial_eval.py`, event metrics in
`results/live_trials_events_2026-11-27.json`. 5 runs × {threshold, stopsense} × {empty, person}, interleaved.
| | Threshold (amplitude, live rule) | Stop-and-sense (RSSI, k 1.41) |
|---|---|---|
| Person detected | 5/5 (reaction 2.6 / 2.7 / 4.6 / 5.8 s; once already paused falsely) | 4/5 (at the next sensing stop) |
| Empty: false alarms | 0 false pauses after start-up (1 during start-up) | 16/53 sensing stops (30 %) excl. run 10; run 10: 12/17 (car rubbing the wall) |
Caveats: (1) the threshold car reached the wall in ~6–9 s, so the person mostly arrived while it was parked;
(2) stop-and-sense runs 2/3/5/8/10 had no wall guard (run 10 pushed against the wall); runs 11–20 had a guard that
parked the car on any single reading < 50 cm, so it barely drove → progress comparison invalid. Guard fixed
(3 consecutive readings). Calibration (one 8 s level) varied 0.64–1.08 and drove both misses and false alarms.
Round 2 with the fixed guard: section J.

## J. Live trials round 2: stop-and-sense with the fixed wall guard (2026-11-28 morning)
Same setup as I (board T on the floor, car ~10 ft from the wall, 40 s runs). Runs 06–15 (5 empty, 5 person; 11–15 after a
short break, path moved off the rug). Event metrics:
`tools/live_events.py` → `results/live_trials_round2_events_2026-11-28.json`.
| Run | Cond. | Result |
|---|---|---|
| 06 | empty | 0/12 false stops; reached the wall at 20 s |
| 07 | person | detected 5.1 s after the high beep; paused until ~6 s after the low beep (walk back) |
| 08 | empty | 0/11 false stops; wall at 25 s, stopped 8 in (21 cm) away |
| 09 | person | detected 5.0 s after the high beep; 1 false stop before (person still walking to their spot) |
| 10 | empty | 8/14: car **stuck on the rug**, wheels spinning at GO → shaking receiver looks like a person |
| 11 | person | detected 3.1 s after the high beep; no false stop before |
| 12 | empty | 0/11 false stops |
| 13 | person | detected 2.8 s after; a weak 4 s stop ~12 s after the low beep (counted false) |
| 14 | empty | 0/12 false stops |
| 15 | person | detected 5.2 s after (first check after arrival 1.30, just under k) |
Totals: persons **5/5** (detection 2.8–5.2 s, median 5.0; all stop-and-sense: 9/10); empty false stops 8/60,
**0/46 excluding the stuck run**; undisturbed runs reach the wall in 19–25 s (threshold ~6–9 s).
Board T dropped off twice (before run 13 it needed the wall-socket switch cycled, a USB replug was not enough).
Gemini llm_ego rerun done: stopped 63.4 %, moving 56.0 % (1 error/677, p50 719 ms) →
`results/ego_test_results_gemini_ego_2026-11-28.json`. Paper Section 5.5, Tables 4–5 and abstract filled.
Problems on the day:
- **Ultrasonic far echoes weak**: at ~12 ft (378 cm) only 25–30 % of readings echoed (yesterday ~100 %).
- **Latched stop + dropouts = car stuck.** Readings < 40 cm (hand test, end of the previous run at the wall) latch
  the stop; release needs 5 consecutive ≥ 55 cm readings, which dropouts prevent. Three runs repeated (06 ×2, 08); two more attempts (08, 13) were aborted after 20 s because board T had dropped off after a power-cycle (no CSI). All 5 are kept in the dataset, marked not counted.
  Workaround: hold a book 2–3 ft in front of the sensor for ~2 s after repositioning. Power-cycling the car also
  clears it, but then **board T does not rejoin board R's AP** until T is replugged.
- Firmware idea (not done): release the latch after N s of no-echo when the edge is GO, or treat steady far readings
  as clear.

## K. Edge GPU power (2026-11-28)
`tools/edge_power.py` on the edge server (nvidia-smi every 0.5 s, read-only; vLLM /metrics to drop samples when
others use the shared server: none dropped). Idle 11.1 W (240 samples); 7B LLM at 1 decision/s with the live prompt
26.8 W (180 decisions, p50 542 ms, 0 errors) → +15.7 W, ~16 J per decision. GPU only, not wall power.
→ `results/edge_power_2026-11-28.json`, paper Table 1.
