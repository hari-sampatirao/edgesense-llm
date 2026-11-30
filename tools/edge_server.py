"""EdgeSense edge server: CSI in, robot decisions out.

Receives CSI datagrams 'EDGE,<seq>,<esp_us>,CSI_DATA,...' from the robot's ESP32, scores motion,
and sends decisions back to the robot every --decision-interval seconds:

    DECISION,<seq>,<esp_us>,<GO|SLOW|PAUSE>

<seq>/<esp_us> echo the newest CSI frame, so the ESP32 can measure the network round trip on its
own clock. LLM latency is measured here (edge side) and reported separately.

Policies (--policy):
  threshold  PAUSE as soon as motion exceeds --pause-ratio x idle; GO after --clear-hold seconds
             below --clear-ratio x idle. The paper's "no LLM" baseline.
  llm        A local OpenAI-compatible LLM (e.g. vLLM) receives a compact text summary of recent CSI
             motion every --llm-interval seconds and chooses the action. It runs in a background
             thread so the 10 Hz decision heartbeat never stalls; on any LLM error the action
             becomes PAUSE (fail-safe).
The threshold rule always runs, so in llm mode the decision log records both policies on the same CSI.

Datagrams 'MARK,<idx>,<label>' (sent by tools/record_session.py) are written into --log with this
host's receive time, marking the start of each labelled phase of a recording session.

Usage:
    python tools/edge_server.py                                        # threshold baseline
    python tools/edge_server.py --bind 192.168.1.114 --policy llm      # on the edge server
    python tools/edge_server.py --policy llm --llm-reason              # also ask for a short reason
    python tools/edge_server.py --log run01.csv --decision-log dec01.csv
"""
import argparse
import socket
import time

from csi_common import FeatureTracker, MotionScorer, StopSensePolicy, ThresholdPolicy, parse_edge_datagram
from llm_policy import LlmPolicy


def pct(values, q):
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", default="0.0.0.0", help="local address to listen on")
    ap.add_argument("--port", type=int, default=5005, help="UDP port for incoming CSI")
    ap.add_argument("--decision-port", type=int, default=5006, help="robot's UDP port for decisions")
    ap.add_argument("--decision-interval", type=float, default=0.1, help="seconds between decisions")
    ap.add_argument("--policy", choices=("threshold", "llm", "stopsense"), default="threshold")
    ap.add_argument("--pause-ratio", type=float, default=2.0)
    ap.add_argument("--clear-ratio", type=float, default=1.3)
    ap.add_argument("--clear-hold", type=float, default=2.0, help="seconds of calm before GO (threshold)")
    ap.add_argument("--llm-url", default="http://127.0.0.1:8100/v1/chat/completions")
    ap.add_argument("--llm-model", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--llm-interval", type=float, default=1.0, help="seconds between LLM decisions")
    ap.add_argument("--llm-timeout", type=float, default=5.0)
    ap.add_argument("--llm-reason", action="store_true", help="ask for a short reason (more tokens, slower)")
    ap.add_argument("--no-prev-action", action="store_true", help="don't tell the LLM its previous action")
    ap.add_argument("--k", type=float, default=1.41, help="stopsense: RSSI-std ratio for 'person near' (frozen)")
    ap.add_argument("--leg", type=float, default=2.0, help="stopsense: seconds of driving between sensing stops")
    ap.add_argument("--tx-mac", default="EC:94:CB:44:77:18", help="board T's MAC (stopsense RSSI)")
    ap.add_argument("--report", type=float, default=5.0, help="seconds between status lines")
    ap.add_argument("--log", help="append '<recv_time>,<seq>,<esp_us>,<csi line>' rows (and MARK rows) to this file")
    ap.add_argument("--decision-log", help="append one CSV row per decision tick (and per LLM result)")
    ap.add_argument("--force", help="send this action (e.g. STOP) instead of the policy's until a FORCE,AUTO message")
    ap.add_argument("--range-log", help="append every robot RANGE report as '<recv_time>,<esp_us>,<cm>,<drive>,<state>'")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this many seconds (0 = until Ctrl+C)")
    args = ap.parse_args()
    stop_at = time.time() + args.seconds if args.seconds else float("inf")

    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind((args.bind, args.port))
    rx.settimeout(0.02)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    log = open(args.log, "a") if args.log else None
    dlog = open(args.decision_log, "a") if args.decision_log else None
    if dlog and dlog.tell() == 0:
        dlog.write("time,row,score,ratio,threshold_action,llm_action,sent_action,llm_ms,llm_reason\n")
    rlog = open(args.range_log, "a") if args.range_log else None
    if rlog and rlog.tell() == 0:
        rlog.write("time,esp_us,cm,drive,edge_state\n")

    scorer = MotionScorer()
    tracker = FeatureTracker(clear_ratio=args.clear_ratio)
    threshold = ThresholdPolicy(args.pause_ratio, args.clear_ratio, args.clear_hold)
    stopsense = StopSensePolicy(k=args.k, leg=args.leg) if args.policy == "stopsense" else None
    n_events = 0
    llm = LlmPolicy(args.llm_url, args.llm_model, args.llm_interval, args.llm_reason, args.llm_timeout,
                    use_prev=not args.no_prev_action) if args.policy == "llm" else None
    state = printed_state = "GO"
    robot_ip, last_seq, last_esp_us = None, None, None
    next_decision = time.time()
    next_report = time.time() + args.report
    rx_count, seq_min, seq_max, decisions_sent = 0, None, None, 0
    llm_latencies, llm_calls = [], 0
    last, last_reason, last_range = {}, "", ""
    forced = args.force.upper() if args.force else None  # set by 'FORCE,<action>' (scripted driving during recordings); 'FORCE,AUTO' clears it

    print(f"Edge server ({args.policy}) listening on {args.bind}:{args.port}; "
          f"decisions -> robot:{args.decision_port}. Ctrl+C to stop.")
    try:
        while time.time() < stop_at:
            try:
                data, addr = rx.recvfrom(4096)
            except socket.timeout:
                data = None
            now = time.time()

            if data:
                text = data.decode("utf-8", "ignore").strip()
                if text.startswith("MARK,"):
                    if log:
                        log.write(f"{now:.6f},{text}\n")
                        log.flush()
                    print(f"  [mark] {text}")
                elif text.startswith("FORCE,"):
                    action = text.split(",", 1)[1].strip().upper()
                    forced = None if action == "AUTO" else action
                    if log:
                        log.write(f"{now:.6f},{text}\n")
                        log.flush()
                elif text.startswith("RANGE,"):
                    # robot ultrasonic ground truth: RANGE,<esp_us>,<cm or -1>,<drive 0 stop/1 slow/2 go/3 back>
                    last_range = text
                    if stopsense:
                        try:
                            stopsense.add_range(now, float(text.split(",")[2]))
                        except (IndexError, ValueError):
                            pass
                    if rlog:
                        rlog.write(f"{now:.3f},{','.join(text.split(',')[1:4])},{state}\n")
                        rlog.flush()
                    if log:
                        log.write(f"{now:.6f},{text}\n")
                else:
                    parsed = parse_edge_datagram(text)
                    if parsed and parsed[0] is not None and scorer.add(now, parsed[2]):
                        seq, esp_us, line = parsed
                        robot_ip, last_seq, last_esp_us = addr[0], seq, esp_us
                        rx_count += 1
                        seq_min = seq if seq_min is None else min(seq_min, seq)
                        seq_max = seq if seq_max is None else max(seq_max, seq)
                        if log:
                            log.write(f"{now:.6f},{seq},{esp_us},{line}\n")
                        if stopsense:
                            fl = line.split(",", 4)
                            if len(fl) > 3 and fl[2] == args.tx_mac:
                                stopsense.add(now, int(fl[3]))

            if robot_ip and now >= next_decision:
                next_decision = now + args.decision_interval
                s = scorer.score(now)
                last = s
                features = tracker.update(now, s)
                if features:  # threshold rule always runs (baseline, and shadow comparison in llm mode)
                    threshold.update(now, features["ratio"])
                if args.policy == "threshold":
                    state = threshold.state
                elif stopsense:
                    state = stopsense.update(now)
                    for t_ev, kind, ratio in stopsense.events[n_events:]:
                        print(f"  [sense] {kind} {ratio:.2f}" if ratio is not None else f"  [sense] {kind} (no data)")
                        if dlog:
                            rtxt = "" if ratio is None else f"{ratio:.3f}"
                            dlog.write(f"{t_ev:.3f},{kind},,{rtxt},,,,,\n")
                    n_events = len(stopsense.events)
                elif features:
                    llm.update(features)
                    for action, reason, latency_ms, _prompt in llm.pop_fresh():
                        llm_calls += 1
                        if latency_ms is not None:
                            llm_latencies.append(latency_ms)
                        last_reason = reason
                        if dlog:
                            ms = f"{latency_ms:.0f}" if latency_ms is not None else ""
                            reason_csv = reason.replace('"', "'")
                            dlog.write(f"{now:.3f},llm-result,,,,{action},,{ms},\"{reason_csv}\"\n")
                    state = llm.current()

                sent = forced or state
                if dlog and features:
                    llm_action = llm.current() if llm else ""
                    dlog.write(f"{now:.3f},tick,{s['score']:.3f},{s['ratio']:.3f},{threshold.state},"
                               f"{llm_action},{sent},,\n")
                if state != printed_state:
                    extra = f"  llm: {last_reason}" if args.policy == "llm" and last_reason else ""
                    print(f"  -> {state:5s} (score {s['score'] or 0:.2f}, x{s['ratio']:.1f}){extra}")
                    printed_state = state
                tx.sendto(f"DECISION,{last_seq},{last_esp_us},{sent}".encode(), (robot_ip, args.decision_port))
                decisions_sent += 1

            if now >= next_report:
                next_report = now + args.report
                expected = (seq_max - seq_min + 1) if seq_min is not None else 0
                loss = 100.0 * (1 - rx_count / expected) if expected else 0.0
                score = last.get("score")
                score_txt = f"score {score:6.2f} x{last['ratio']:4.1f}" if score is not None else "score   n/a"
                learning = "  (learning idle - keep still)" if score is not None and last.get("baseline") is None else ""
                llm_txt = ""
                if llm:
                    llm_txt = (f"  llm {llm_calls} calls, ms p50 {pct(llm_latencies, 0.5):.0f} "
                               f"p95 {pct(llm_latencies, 0.95):.0f}, errors {llm.errors}")
                    llm_latencies, llm_calls = [], 0
                range_txt = ""
                if last_range:
                    _, _, cm, drive = last_range.split(",")[:4]
                    range_txt = f"  robot {cm} cm, motors {('STOP', 'SLOW', 'GO', 'BACK')[int(drive)]}"
                print(f"{rx_count / args.report:5.0f} fps  loss {loss:4.1f}%  {score_txt}  state {state:5s}"
                      f"  decisions {decisions_sent / args.report:4.1f}/s{llm_txt}{range_txt}{learning}", flush=True)
                rx_count, seq_min, seq_max, decisions_sent = 0, None, None, 0
    except KeyboardInterrupt:
        pass
    finally:
        rx.close()
        tx.close()
        for f in (log, dlog):
            if f:
                f.close()


if __name__ == "__main__":
    main()
