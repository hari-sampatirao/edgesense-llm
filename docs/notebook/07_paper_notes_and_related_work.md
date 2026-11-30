# 07: Paper notes and related work

## From the original plan (EdgeSense-LLM.pdf)
**Research questions**
1. How to turn raw, noisy CSI into a compact, LLM-consumable representation cheaply enough for real-time use?
2. Can a locally hosted LLM make robot-relevant decisions as accurately as a cloud LLM, and at what latency/accuracy trade-off?
3. Does an LLM-in-the-loop generalise better to unseen CSI patterns than a traditional classifier, i.e. does the LLM add value?

**Baselines in the plan:** (a) cloud LLM, (b) CNN/Transformer CSI classifier without LLM, (c) no-CSI/blind robot.
**Metrics:** end-to-end latency, power draw (robot and edge), accuracy/F1, robot task success.
**Venues:** MDPI Sensors, IEEE Access, IEEE IoT Journal, ICRA/IROS/PerCom/SenSys workshops.

## Findings so far (candidate paper content)
1. **Closed loop works on cheap hardware:** ESP32 pair at ~98 CSI frames/s, CSI over home Wi-Fi to an edge box,
   decisions back; network round trip ~40–55 ms average, ~10 ms best.
2. **The LLM dominates latency:** a 7B model needs ~0.5–0.6 s action-only and ~2–2.8 s with an explanation
   (~55 ms/token on GB10 at 7B). 14B (4-bit) ~1.8 s with a reason.
3. **Prompt design matters enormously** (RQ1): the same model on the same data goes from 41 % to 11 % idle false
   alarms. Feeding back the previous action makes it flip-flop. Structured output (JSON schema) is mandatory.
4. **A tuned threshold matches or beats the 7B LLM** for motion detection, with fewer false alarms and zero latency.
5. **Physics-meaningful features matter more than model size:** RSSI dips/variation separate "through the line"
   from "nearby" and detect motion more robustly; the amplitude-normalised motion score discards this.
6. **Sensing limits:** detection collapses at 12 ft vs 6 ft (2 ft height); a still person is invisible; crossing
   near a board looks like walking nearby. **With varied positions every model (7B, 14B, Claude Opus) and the
   rule are near chance**: the bottleneck is the signal, not the LLM. This is an important negative result.
7. **Phase does not help on ESP32:** sanitised phase (Beyond-Amplitude recipe) gives window AUC ~0.5–0.6 vs 0.89
   for RSSI variation; single-antenna ESP32 phase is too noisy without cross-antenna differencing.
8. Methodology: labelled protocol recordings, offline replay with real LLM latency applied, dev/test split, frozen
   configs before test, blind evaluation of the cloud model.

Caveat: the Claude Opus result is a **preview** (sub-agents, not the API; no temperature control or latency). For
the paper, run `claude-opus-5-5` via the API with the same frozen prompts (needs an Anthropic API key).

## Related work
| Work | What | Relevance |
|---|---|---|
| **RoboFiSense** (Zandi et al., arXiv 2312.15345; IEEE) | public CSI dataset of a Franka Emika arm, 8 activities × 3 speeds; Raspberry Pi + Nexmon, 232 subcarriers, 30 Hz; ViT model | Wi-Fi sensing **of** robots; cite and contrast (we sense **from** a robot, with an LLM in a closed loop). Data not reusable (different hardware/task). |
| **Beyond Amplitude** (Zandi, Salehinejad, Siami, 2026, arXiv 2603.09047) | amplitude + **sanitised phase** (temporal unwrap + per-packet linear detrend) fused by a gated two-stream BiLSTM on RoboFiSense; phase helps; sanitisation costs ~48× compute | **Method idea for us:** we currently ignore phase. Test phase features on our recordings (planned next). |
| **RoboMNIST** (arXiv 2408.16703; Nature Scientific Data 2025) | multimodal multi-robot activity dataset (Wi-Fi, video, audio) | related work |
| WirelessSenseLLM (IEEE SECON 2026) | zero-shot human motion understanding from CSI with LLMs | closest CSI+LLM work; no robotics/edge |
| WiROS | Wi-Fi sensing toolbox for robotics (localisation/SLAM) | robotics + CSI, no LLM |
| ESP32-CSI-Tool (Hernandez) | the firmware used here | cite |
| ESP32-WiFi-Sensing (thu4n) | ESP32 CSI + Jetson, classic classifier | comparison point |
| LLM4CP | LLMs for channel prediction | LLM + wireless, different task |

Links: https://arxiv.org/pdf/2312.15345, https://github.com/SiamiLab/RoboFiSense, https://arxiv.org/html/2603.09047,
https://arxiv.org/html/2408.16703, https://www.nature.com/articles/s41597-025-04636-2
