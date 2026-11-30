"""Live CSI motion check for the ESP32-CSI-Tool bench test.

Reads CSI_DATA lines from the ESP32 over serial (or UDP) and prints, once per second:
  - frames/sec received
  - a motion score (mean per-subcarrier amplitude std-dev over the last second)
Wave a hand near the antenna: the score should jump well above its idle baseline.

Also echoes Wi-Fi status lines (connected / disconnect reason) but never the
config lines that contain the Wi-Fi password.

Usage (close `idf.py monitor` first; only one program can hold the port):
    python tools/csi_motion.py --port COM3
    python tools/csi_motion.py --port COM3 --log bench.csv   # also save raw CSI lines
    python tools/csi_motion.py --udp 5005                    # CSI streamed over Wi-Fi by the receiver
"""
import argparse
import socket
import time

import serial

from csi_common import MotionScorer, parse_edge_datagram

STATUS_KEYS = ("Got ip", "reason=", "initial wifi connection", "sending frames", "state:",
               "Home Wi-Fi", "Streaming CSI", "UDP:", "Decision")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM3")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--window", type=float, default=1.0, help="seconds per motion score")
    ap.add_argument("--no-reset", action="store_true", help="don't reboot the board on connect")
    ap.add_argument("--log", help="append raw CSI_DATA lines to this file")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this many seconds (0 = run until Ctrl+C)")
    ap.add_argument("--udp", type=int, help="receive CSI lines on this UDP port instead of serial")
    ap.add_argument("--bind", default="0.0.0.0", help="local address for --udp (use the LAN IP on multi-homed hosts)")
    args = ap.parse_args()
    stop_at = time.time() + args.seconds if args.seconds else float("inf")

    if args.udp:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((args.bind, args.udp))
        sock.settimeout(0.2)
        source = f"UDP {args.bind}:{args.udp}"

        def read_line():
            try:
                return sock.recv(4096).decode("utf-8", "ignore").strip()
            except socket.timeout:
                return ""
        close_source = sock.close
    else:
        ser = serial.Serial()
        ser.port, ser.baudrate, ser.timeout = args.port, args.baud, 0.2
        ser.dtr = ser.rts = False  # don't hold the ESP32 in reset/bootloader
        ser.open()
        if not args.no_reset:
            ser.rts = True   # pull EN low -> reboot so we see the Wi-Fi connection messages
            time.sleep(0.1)
            ser.rts = False
        source = f"{args.port} @ {args.baud}"

        def read_line():
            return ser.readline().decode("utf-8", "ignore").strip()
        close_source = ser.close

    log = open(args.log, "a") if args.log else None
    scorer = MotionScorer(window=args.window)
    last_report = time.time()

    print(f"Listening on {source}. Ctrl+C to stop.")
    try:
        while time.time() < stop_at:
            parsed = parse_edge_datagram(read_line())
            now = time.time()
            line = parsed[2] if parsed else ""
            if scorer.add(now, line):
                if log:
                    log.write(line + "\n")
            elif line and "password" not in line.lower() and any(k in line for k in STATUS_KEYS):
                print(f"  [status] {line}")

            if now - last_report >= args.window:
                last_report = now
                s = scorer.score(now)
                if s["score"] is None:
                    print(f"{s['total'] / args.window:5.0f} fps   (not enough CSI frames from one source)")
                    continue
                bar = "#" * min(60, int(s["score"] * 2))
                if s["baseline"] is None:
                    flag = "  (learning idle level - keep still)"
                else:
                    flag = "  <-- MOTION" if s["ratio"] > 2.0 else ""
                print(f"{s['total'] / args.window:5.0f} fps  score {s['score']:6.2f}  x{s['ratio']:4.1f}  {bar}{flag}"
                      f"   ({s['n']} from {s['key'][0]} len {s['key'][1]})")
    except KeyboardInterrupt:
        pass
    finally:
        close_source()
        if log:
            log.close()


if __name__ == "__main__":
    main()
