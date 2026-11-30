"""Live closed-loop trials on the robot car: one policy, one condition, one run.

The car starts ~10 ft from a wall and drives toward it under the chosen edge policy. In 'person' trials the laptop
beeps at a random moment (high beep): the person walks to the car and walks around it within ~3 ft until the low
beep, then goes back to their spot. Phase changes are logged as MARK rows (ground truth) in the run's CSI log.

Usage (from the EdgeSense-LLM folder, battery on, car at the start):
    python tools/live_trial.py --policy stopsense --condition person --run 1
    python tools/live_trial.py --policy threshold --condition empty --run 1
Afterwards on the edge server:  python3 trial_eval.py trials/
"""
import argparse
import random
import socket
import subprocess
import sys
import threading
import time

try:
    import winsound
except ImportError:
    winsound = None


def beep(freq, ms):
    if winsound:
        winsound.Beep(freq, ms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--atom", default="192.168.1.114")
    ap.add_argument("--policy", choices=("threshold", "stopsense", "llm"), required=True)
    ap.add_argument("--condition", choices=("empty", "person"), required=True)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--seconds", type=float, default=40.0)
    ap.add_argument("--person-seconds", type=float, default=8.0)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    tid = f"{time.strftime('%Y%m%d_%H%M%S')}_{args.policy}_{args.condition}_{args.run:02d}"
    policy_args = {"threshold": "--policy threshold",
                   "stopsense": "--policy stopsense",
                   "llm": "--policy llm --no-prev-action"}[args.policy]
    remote = (f"cd ~/edgesense && mkdir -p trials/{tid} && python3 -u edge_server.py --bind {args.atom} "
              f"{policy_args} --seconds {args.seconds + 4:.0f} --report 2 --log trials/{tid}/csi.csv "
              f"--decision-log trials/{tid}/dec.csv --range-log trials/{tid}/range.csv")
    print(f"Trial {tid}: starting edge server ...")
    proc = subprocess.Popen(["ssh", "-o", "BatchMode=yes", args.atom, remote],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ready = threading.Event()

    def pump():
        for line in proc.stdout:
            line = line.rstrip()
            if "fps" in line and not line.strip().startswith("0 fps"):
                ready.set()
            print(f"  [edge] {line}")
    threading.Thread(target=pump, daemon=True).start()
    if not ready.wait(20):
        print("No CSI at the edge server; is the battery on?")
        proc.terminate()
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def mark(idx, label):
        for _ in range(3):
            sock.sendto(f"MARK,{idx},{label}".encode(), (args.atom, 5005))
            time.sleep(0.02)

    t0 = time.time()
    mark(0, "start")
    beep(800, 400)
    if args.condition == "person":
        rng = random.Random(args.seed)
        t_in = rng.uniform(12.0, 20.0)   # after stopsense's 8 s calibration and a few drive legs
        while time.time() - t0 < t_in:
            time.sleep(0.05)
        mark(1, "person")
        beep(1400, 500)
        print(f"  >>> {time.time() - t0:.1f}s PERSON: walk to the car and around it (~3 ft) until the low beep")
        while time.time() - t0 < t_in + args.person_seconds:
            time.sleep(0.05)
        mark(2, "clear")
        beep(700, 500)
        print(f"  >>> {time.time() - t0:.1f}s go back to your spot")
    while time.time() - t0 < args.seconds:
        time.sleep(0.1)
    mark(9, "end")
    beep(1500, 700)
    proc.wait()
    print(f"Trial {tid} done.")


if __name__ == "__main__":
    main()
