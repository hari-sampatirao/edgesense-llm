# 08: Lessons and gotchas

## ESP32 / ESP-IDF
- **Use the IDF venv's Python**, not the system Python 3.14: run `. .\idf-env.ps1` first.
- **Flash at 115200 baud**; 921600 crashed esptool on these boards.
- After editing `Kconfig.projbuild`, run **`idf.py reconfigure`**, otherwise the new `CONFIG_…` symbols are missing.
- `sdkconfig` has Windows line endings: regex replacements with `$` silently fail. Edit line by line.
- **`esptool read_mac` can leave a board stuck in download mode**: reset it afterwards (toggle RTS, or press EN).
- ESP-IDF log macros need a literal format string (no `cond ? "a" : "b"`).
- Wi-Fi passwords: case-sensitive; reason=15 means wrong password. Copying the key from the Windows Wi-Fi profile avoids typos.
- Placement matters more than anything: boards close together → weak response; 12 ft apart → almost nothing.

## Windows PowerShell 5.1
- **Quoting through ssh breaks** (`$`, `"`, `awk`, `grep` …). Put commands in a script file and run
  `cmd /c "ssh -o BatchMode=yes 192.168.1.114 bash -s < script.sh"`.
- `Out-File`/`ConvertTo-Json` write a **BOM** that breaks JSON readers: use
  `[IO.File]::WriteAllText(path, text, (New-Object System.Text.UTF8Encoding $false))`; Python can read with `utf-8-sig`.
- The Wi-Fi profile is "Public", so the Windows firewall blocks inbound UDP: a narrow rule for port 5005 from the LAN was added.

## Experiments
- Walking back to your spot takes **6–10 s**: use explicit `return` phases (not scored), not just a 3 s guard.
- Idle-level learning must happen on a real idle phase (the replay starts at the first scored phase).
- UDP MARKs can be lost on Wi-Fi (all 3 copies): `replay_eval.load_session` rebuilds them from `meta.json` (+0.5 s per phase).
- Evaluate test sets **once** with frozen settings; record the config before looking.
- Detection-delay metric must only count phases entered from GO (otherwise random alerts look like "instant detection").
- Small test sets: 24 blocks → ±4 % per block; don't over-read 1–2 block differences.

## LLMs (vLLM)
- Always use **json_schema structured output**; plain prompts gave invalid JSON (`"action": SLOW`).
- With constrained decoding, some models (14B AWQ) run on with whitespace until `max_tokens` and never close the JSON;
  the action comes first, so `ask_llm` recovers it (marked "[reply cut off; action recovered]").
- A `maxLength` on the reason string cuts reasons mid-word; small Qwen models leak Chinese tokens into reasons.
- Shared server: yield while `vllm:num_requests_running/waiting` > 0 (`wait_until_idle`).
- Running a second vLLM: put the venv's `bin` on PATH (needs `ninja`) and isolate caches under the project folder.

## Robot kit
- Check the **kit version** on the box/manual: V1.2 and V2.2 use different pins (V2.2 code gave "0 cm").
- The 18650 holder has an on/off switch (an earlier note saying it had none was wrong): switch off before inserting cells or rewiring.
- HC-SR04 Echo is 5 V: use a divider (three equal resistors) before an ESP32 pin.

## ATOM Wi-Fi drop (2026-11-26)
- 192.168.1.114 vanished ("Destination host unreachable"); Ethernet was fine. `wlP9s9` was UP but not RUNNING,
  `nmcli device wifi list` was empty and `nmcli device connect wlP9s9` failed ("A 'wireless' setting is required").
- Fix (as root on the ATOM console): `nmcli device wifi rescan ifname wlP9s9`, wait 5 s; the saved profile
  `<home-wifi>` (autoconnect yes) then reconnected by itself (5 GHz ch 64) and got .114 again. If not:
  `nmcli connection up <home-wifi> ifname wlP9s9`.
- Check afterwards that `ip route` still has the Ethernet default (metric 100) above the Wi-Fi one (metric 600).
