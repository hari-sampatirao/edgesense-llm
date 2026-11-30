"""Record a labelled CSI session on the edge server, guiding the person through a fixed protocol.

Starts tools/edge_server.py on the edge server over SSH (threshold policy, raw CSI logging), then walks
through PROTOCOL: at each phase change it beeps, prints the instruction, and sends
'MARK,<idx>,<label>' to the edge server, which writes it into the CSI log on its own clock (so no
clock sync between this PC and the edge server is needed). Afterwards the session is copied to
data/sessions/<id>/ on this PC.

Usage (from the EdgeSense-LLM folder, board A streaming to the edge server):
    python tools/record_session.py --notes "TX-RX 6 ft apart, 2 ft high, tape-measured, living room"
"""
import argparse
import datetime
import json
import os
import socket
import subprocess
import sys
import threading
import time

try:
    import winsound
except ImportError:  # not on Windows
    winsound = None

# 'settle' and 'return' phases cover the person moving between spots; replay_eval excludes them from scoring.
RETURN = ("return", 8, "Walk back to your spot (10 ft+ from the boards).")
PROTOCOL = [
    ("settle", 15, "Go to your spot, at least 10 ft from the boards, and sit/stand still."),
    ("idle", 40, "Stay STILL at your spot."),
    ("cross", 15, "WALK back and forth THROUGH the line between the two boards."),
    RETURN,
    ("idle", 30, "Stay STILL at your spot."),
    ("near", 15, "Walk around NEAR the boards (within ~3 ft) but do NOT cross the line."),
    RETURN,
    ("idle", 30, "Stay STILL at your spot."),
    ("cross", 15, "WALK back and forth THROUGH the line between the two boards."),
    RETURN,
    ("idle", 30, "Stay STILL at your spot."),
    ("still_person", 20, "Stand STILL about 3 ft beside the line (present but not moving)."),
    RETURN,
    ("idle", 25, "Stay STILL at your spot."),
]

# Focused on telling "walking through the line" from "walking near it": 6 short blocks of each, alternating,
# each followed by a return and a short idle.
CROSS = ("cross", 10, "WALK back and forth THROUGH the line between the two boards.")
NEAR = ("near", 10, "Walk around NEAR the boards (within ~3 ft) but do NOT cross the line.")
IDLE_SHORT = ("idle", 10, "Stay STILL at your spot.")
PROTOCOL_THROUGH_VS_NEAR = [
    ("settle", 15, "Go to your spot, at least 10 ft from the boards, and sit/stand still."),
    ("idle", 30, "Stay STILL at your spot."),
] + [step for pair in range(6) for step in (
    (CROSS, RETURN, IDLE_SHORT, NEAR, RETURN, IDLE_SHORT) if pair % 2 == 0 else
    (NEAR, RETURN, IDLE_SHORT, CROSS, RETURN, IDLE_SHORT))] + [
    ("idle", 20, "Stay STILL at your spot."),
]
# v2: same structure, but each block says WHERE to walk, so the 'near' class also covers walking right next to
# a board (which caused deep RSSI dips in earlier test data). Labels stay 'cross' / 'near'.
_V2_BLOCKS = [
    ("cross", 10, "Walk THROUGH the line in the MIDDLE, between the boards, back and forth."),
    ("near", 10, "Walk CLOSE to board A (within ~1 ft) but do NOT cross the line."),
    ("cross", 10, "Walk THROUGH the line close to board A (within ~2 ft of it), back and forth."),
    ("near", 10, "Walk ALONGSIDE the line, about 3 ft away, parallel to it. Do NOT cross."),
    ("cross", 10, "Walk THROUGH the line close to board B (within ~2 ft of it), back and forth."),
    ("near", 10, "Walk CLOSE to board B (within ~1 ft) but do NOT cross the line."),
    ("near", 10, "Walk ALONGSIDE the line, about 3 ft away, parallel to it. Do NOT cross."),
    ("cross", 10, "Walk THROUGH the line close to board B (within ~2 ft of it), back and forth."),
    ("near", 10, "Walk CLOSE to board B (within ~1 ft) but do NOT cross the line."),
    ("cross", 10, "Walk THROUGH the line in the MIDDLE, between the boards, back and forth."),
    ("near", 10, "Walk CLOSE to board A (within ~1 ft) but do NOT cross the line."),
    ("cross", 10, "Walk THROUGH the line close to board A (within ~2 ft of it), back and forth."),
]
PROTOCOL_THROUGH_VS_NEAR_V2 = [
    ("settle", 15, "Go to your spot, at least 10 ft from the boards, and sit/stand still."),
    ("idle", 30, "Stay STILL at your spot."),
] + [step for block in _V2_BLOCKS for step in (block, RETURN, IDLE_SHORT)] + [
    ("idle", 20, "Stay STILL at your spot."),
]
# Ego-motion: the receiver rides on the car. Two factors: car stopped / moving (scripted shuttle, see
# SHUTTLE_SECONDS) x person still far away / walking near the car. Labels '<person>_<car>'; the recorder drives the
# car with FORCE messages, so the edge policy does not move it. 'settle' and 'return' keep the car stopped.
_EGO = {
    "idle_stop": ("idle_stop", 15, "Stay STILL at your spot. Car stays STOPPED."),
    "idle_move": ("idle_move", 20, "Stay STILL at your spot. Car SHUTTLES forward and back."),
    "walk_stop": ("walk_stop", 15, "WALK around the car within ~3 ft, crossing in front of it. Car STOPPED."),
    "walk_move": ("walk_move", 15, "WALK around the car within ~3 ft, crossing in front of it. Car SHUTTLES."),
}
PROTOCOL_EGO_MOTION = [("settle", 15, "Go to your spot, at least 10 ft from the car and board T, and stand still."),
                       _EGO["idle_stop"]] + [step for k in (
    "idle_move", "walk_stop", "idle_move", "walk_move", "idle_stop", "walk_move", "idle_move", "walk_stop",
    "idle_stop", "idle_move", "walk_move", "walk_stop", "idle_stop")
    for step in ((_EGO[k], RETURN) if k.startswith("walk") else (_EGO[k],))]
# Quick geometry check (car parked): is a person crossing the line to board T, or walking around the car, visible?
PROTOCOL_GEOM_CHECK = [
    ("settle", 10, "Go to your spot, at least 10 ft from the car and board T, and stand still."),
    ("idle_stop", 15, "Stay STILL at your spot."),
    ("cross_stop", 12, "WALK back and forth BETWEEN the car and board T (crossing the line)."),
    RETURN,
    ("idle_stop", 12, "Stay STILL at your spot."),
    ("walk_stop", 12, "WALK around the car within ~3 ft, crossing in front of it."),
    RETURN,
    ("idle_stop", 12, "Stay STILL at your spot."),
]
SHUTTLE_SECONDS = 2.5   # forward (SLOW) for this long, then BACK for this long, repeated in '*_move' phases

PROTOCOLS = {"standard": PROTOCOL, "through_vs_near": PROTOCOL_THROUGH_VS_NEAR,
             "through_vs_near_v2": PROTOCOL_THROUGH_VS_NEAR_V2, "ego_motion": PROTOCOL_EGO_MOTION,
             "geom_check": PROTOCOL_GEOM_CHECK}


def beep(freq=1000, ms=300):
    if winsound:
        winsound.Beep(freq, ms)
    else:
        print("\a", end="", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--atom", default="192.168.1.114", help="edge server LAN address (SSH + UDP)")
    ap.add_argument("--port", type=int, default=5005)
    ap.add_argument("--remote-dir", default="~/edgesense")
    ap.add_argument("--name", default="", help="optional suffix for the session id")
    ap.add_argument("--notes", default="", help="placement/room notes saved with the session")
    ap.add_argument("--out", default=os.path.join("data", "sessions"))
    ap.add_argument("--protocol", choices=sorted(PROTOCOLS), default="standard")
    args = ap.parse_args()
    protocol = PROTOCOLS[args.protocol]

    total = sum(d for _, d, _ in protocol)
    print(f"Protocol {args.protocol}: {len(protocol)} phases, {total} s ({total / 60:.1f} min). The laptop beeps at every change:\n"
          "  high beep = activity starts, low beep = back to your spot / stay still, 3 short beeps = countdown.")
    input("Press Enter to start. You then have the 'settle' phase to get to your spot ...")

    sid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + (f"_{args.name}" if args.name else "")
    remote_seconds = 30 + total + 10  # warm-up allowance + protocol + tail; starts only after Enter
    remote_cmd = (f"cd {args.remote_dir} && mkdir -p sessions/{sid} && "
                  f"python3 -u edge_server.py --bind {args.atom} --seconds {remote_seconds} "
                  f"--log sessions/{sid}/csi.csv" + (" --force STOP" if args.protocol in ("ego_motion", "geom_check") else ""))
    print(f"Session {sid}: {total} s protocol ({total / 60:.1f} min). Starting recorder on {args.atom} ...")
    proc = subprocess.Popen(["ssh", "-o", "BatchMode=yes", args.atom, remote_cmd],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    ready = threading.Event()
    status = {"fps": 0.0}

    def pump():
        for line in proc.stdout:
            line = line.rstrip()
            if "fps" in line:
                try:
                    status["fps"] = float(line.split()[0])
                except ValueError:
                    pass
                if status["fps"] > 50:
                    ready.set()
            elif "[mark]" not in line and "->" not in line:
                print(f"  [edge] {line}")
    threading.Thread(target=pump, daemon=True).start()

    if not ready.wait(25):
        print(f"No CSI stream at the edge server (last fps {status['fps']:.0f}). Is board A powered and "
              f"streaming to {args.atom}? Aborting.")
        proc.terminate()
        sys.exit(1)
    print(f"Recorder receiving {status['fps']:.0f} CSI frames/s.\n")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def mark(idx, label):
        for _ in range(3):  # UDP: send a few copies; the replay keeps the first per index
            sock.sendto(f"MARK,{idx},{label}".encode(), (args.atom, args.port))
            time.sleep(0.02)

    def force(action, seconds=0.0):
        """Send a scripted drive command (twice, UDP); with seconds > 0 keep repeating it for that long."""
        end = time.time() + seconds
        while True:
            for _ in range(2):
                sock.sendto(f"FORCE,{action}".encode(), (args.atom, args.port))
                time.sleep(0.01)
            if time.time() >= end:
                break
            time.sleep(0.2)

    ego = args.protocol in ("ego_motion", "geom_check")
    phases = []
    try:
        for idx, (label, dur, instruction) in enumerate(protocol):
            mark(idx, label)
            beep(1200 if label in ("cross", "near", "still_person") or label.startswith(("walk", "cross_")) else 800, 400)
            start = time.time()
            phases.append({"idx": idx, "label": label, "seconds": dur, "instruction": instruction})
            print(f"\n=== Phase {idx + 1}/{len(protocol)}: {label.upper()} ({dur} s) ===\n    {instruction}")
            announced = None
            last_force = 0.0
            while True:
                left = dur - (time.time() - start)
                if left <= 0:
                    break
                if ego and time.time() - last_force >= 0.3:  # UDP: repeat the scripted drive command often
                    moving = label.endswith("_move")
                    leg = int((time.time() - start) / SHUTTLE_SECONDS) % 2
                    force(("SLOW" if leg == 0 else "BACK") if moving else "STOP")
                    last_force = time.time()
                second = int(left) + 1
                if second <= 3 and second != announced and idx + 1 < len(protocol):
                    print(f"    next in {second} s: {protocol[idx + 1][0].upper()}", flush=True)
                    beep(600, 120)
                    announced = second
                time.sleep(min(0.1, left))
        if ego:
            force("STOP", 2.0)
        mark(len(protocol), "end")
        beep(1500, 600)
        print("\nProtocol complete. Waiting for the recorder to finish ...")
    except KeyboardInterrupt:
        if ego:
            force("STOP", 2.0)
        mark(len(phases), "end")
        print("\nInterrupted - the partial session is kept.")

    proc.wait()
    local = os.path.join(args.out, sid)
    os.makedirs(local, exist_ok=True)
    meta = {"session": sid, "protocol": args.protocol, "notes": args.notes, "edge": args.atom, "phases": phases,
            "recorded_at": datetime.datetime.now().isoformat(timespec="seconds")}
    with open(os.path.join(local, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    subprocess.run(["scp", "-q", "-o", "BatchMode=yes", os.path.join(local, "meta.json"),
                    f"{args.atom}:{args.remote_dir.replace('~/', '')}/sessions/{sid}/"], check=False)
    subprocess.run(["scp", "-q", "-o", "BatchMode=yes",
                    f"{args.atom}:{args.remote_dir.replace('~/', '')}/sessions/{sid}/csi.csv", local], check=False)
    size = os.path.getsize(os.path.join(local, "csi.csv")) if os.path.exists(os.path.join(local, "csi.csv")) else 0
    print(f"Saved {local} (csi.csv {size / 1e6:.1f} MB). Replay on the edge server with:\n"
          f"    python3 replay_eval.py sessions/{sid}")


if __name__ == "__main__":
    main()
