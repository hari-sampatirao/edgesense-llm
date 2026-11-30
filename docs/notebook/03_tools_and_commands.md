# 03: Tools and commands

Python tools are in `Desktop\EdgeSense-LLM\tools\` and are copied to `~/edgesense/` on the ATOM
(`scp tools\*.py 192.168.1.114:edgesense/`). The ATOM runs system `python3` (has numpy); nothing extra installed.

| File | Runs on | Purpose |
|---|---|---|
| `csi_common.py` | both | CSI parsing, `MotionScorer` (motion ratio vs learned idle), `FeatureTracker`, `ThresholdPolicy` |
| `llm_policy.py` | ATOM | prompts (`PROMPTS`: v1, v2_binary, v3_rules), `ask_llm` (json_schema output, recovers a cut-off reply), `wait_until_idle` (yield to other users), live `LlmPolicy` thread |
| `csi_motion.py` | PC | live motion bar from serial (`--port COM3`) or UDP (`--udp 5005`) |
| `edge_server.py` | ATOM/PC | live closed loop: CSI in, decisions out (threshold or `--policy llm`); logs CSI/MARK/RANGE |
| `record_session.py` | PC | guided, labelled recording (beeps + MARKs); protocols `standard`, `through_vs_near`, `through_vs_near_v2` |
| `replay_eval.py` | ATOM | offline replay of sessions through threshold/LLM; per-phase metrics; repairs lost MARKs from `meta.json` |
| `threshold_sweep.py` | ATOM | grid over pause ratio × clear hold |
| `through_vs_near.py` | ATOM | through-vs-nearby task: `features`, `baseline` (rule), `llm --variant plain/physics/fewshot` |
| `phase_features.py` | ATOM | sanitised-phase vs amplitude vs RSSI window AUCs: `python3 phase_features.py sessions/<id> …` |

## Everyday commands
**PC terminal (PowerShell), from `Desktop\EdgeSense-LLM`:**
```powershell
. .\idf-env.ps1                                     # activate ESP-IDF + its Python (has pyserial)
python tools\csi_motion.py --port COM3 --no-reset   # board A on USB: live motion bar
python tools\csi_motion.py --udp 5005               # CSI arriving over Wi-Fi at the PC
python tools\record_session.py --protocol through_vs_near_v2 --notes "TX-RX 6 ft apart, 2 ft high, tape-measured"
```
**ATOM (`ssh 192.168.1.114`, then `cd ~/edgesense`):**
```bash
python3 edge_server.py --bind 192.168.1.114                    # threshold baseline, live
python3 edge_server.py --bind 192.168.1.114 --policy llm --no-prev-action --decision-log dec.csv
python3 replay_eval.py sessions/<id> --pause-ratio 1.5 --clear-hold 1                      # threshold only
python3 replay_eval.py sessions/<id> --llm --no-prev-action --prompt v3_rules --out t.csv  # + LLM (real calls)
python3 threshold_sweep.py sessions/<dev_id>
python3 through_vs_near.py features sessions/<id>
python3 through_vs_near.py baseline --train <sessions…> --eval <sessions…>
python3 through_vs_near.py llm --variant fewshot --examples <train sessions…> --eval <test sessions…> --log x.jsonl
```
Other models: `--llm-url http://127.0.0.1:8200/v1/chat/completions --llm-model <name>` (any OpenAI-compatible server).

## Protocols (record_session.py)
| Protocol | Phases | Length |
|---|---|---|
| `standard` | settle, idle, cross, return, idle, near, return, idle, cross, return, idle, still_person, return, idle | 274 s |
| `through_vs_near` | settle, idle, then 6 × (cross/near 10 s + return 8 s + idle 10 s), idle | 401 s |
| `through_vs_near_v2` | like above, but each block says where: cross middle / near board A / near board B; near: close to A / close to B / alongside at 3 ft | 401 s |

Beeps: high = activity starts, low = go back / stay still, 3 short = countdown. Stay ≥ 10 ft away during idle.
`settle` and `return` phases are not scored.

## Running long jobs on the ATOM from the PC (avoids PowerShell quoting problems)
Write a bash script to a file, then:
```powershell
cmd /c "ssh -o BatchMode=yes 192.168.1.114 bash -s < C:\path\to\script.sh"
```
For jobs longer than ~10 min: `nohup ./script.sh > log.txt 2>&1 &` on the ATOM, then poll the log.
