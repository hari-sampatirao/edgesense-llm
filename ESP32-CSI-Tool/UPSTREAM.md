# Upstream

This folder is based on [ESP32-CSI-Tool](https://github.com/StevenMHernandez/ESP32-CSI-Tool) by Steven M. Hernandez
(MIT License, see `LICENSE`), at upstream commit `cce5b1a`.

EdgeSense-LLM changes:
- `_components/csi_component.h`: CSI streaming over UDP to the edge server.
- `_components/robot_component.h` (new): L298N motor control and HC-SR04 ranging.
- `active_ap/main/main.cc`, `active_ap/main/Kconfig.projbuild`: AP + home-Wi-Fi station mode, UDP CSI/decision
  link, robot task (GO/SLOW/PAUSE, local obstacle stop below 25 cm, 1 s edge-silent fail-safe, RANGE telemetry).
- `active_sta/main/main.cc`: small fixes for the transmitter board.
- `*/sdkconfig.defaults` (new): 921600 baud, CSI enabled, 1 kHz tick.

Wi-Fi SSIDs and passwords are set with `idf.py menuconfig` and live in `sdkconfig`, which git ignores.
