"""Shared CSI parsing and motion scoring for the EdgeSense tools."""
import collections
import math


def csi_amplitudes(line):
    """Return per-subcarrier amplitudes from a CSI_DATA line, skipping null subcarriers."""
    raw = line[line.index("[") + 1: line.rindex("]")].split()
    vals = [int(v) for v in raw]
    # First 4 bytes are not valid subcarrier data on the ESP32; LLTF has null guard/DC subcarriers (0,0)
    amps = []
    for i in range(4, len(vals) - 1, 2):
        im, re = vals[i], vals[i + 1]
        if im == 0 and re == 0:
            continue
        amps.append(math.hypot(im, re))
    # Normalize by the frame's mean so per-frame receiver gain (AGC) changes don't read as motion
    mean = sum(amps) / len(amps) if amps else 0
    return [a / mean for a in amps] if mean else []


def parse_edge_datagram(text):
    """Split a UDP datagram 'EDGE,<seq>,<esp_us>,CSI_DATA,...' into (seq, esp_us, csi_line).

    Returns (None, None, text) for plain CSI lines (e.g. from serial), or None if unparseable.
    """
    text = text.strip()
    if text.startswith("EDGE,"):
        parts = text.split(",", 3)
        if len(parts) < 4:
            return None
        try:
            return int(parts[1]), int(parts[2]), parts[3]
        except ValueError:
            return None
    return None, None, text


class MotionScorer:
    """Motion score = mean per-subcarrier std-dev of normalized amplitude over a sliding window.

    Frames of different types (beacon vs data, by length) arrive at different gains, so mixing them
    looks like motion: one window is kept per (sender MAC, frame length) and the busiest one is scored.
    The idle level is the median of recent clearly-idle scores (updated at most once per window).
    """

    def __init__(self, window=1.0, min_frames=8, idle_ratio=1.3, idle_history=30):
        self.window = window
        self.min_frames = min_frames  # too few frames give a meaningless std-dev
        self.idle_ratio = idle_ratio
        self.windows = collections.defaultdict(collections.deque)  # (mac, sig_len) -> deque of (t, amps)
        self.idle_scores = collections.deque(maxlen=idle_history)
        self.baseline_key = None
        self.last_idle_update = 0.0

    def add(self, now, line):
        """Add a CSI_DATA line received at time `now`. Returns True if it was a usable CSI frame."""
        if not (line.startswith("CSI_DATA") and "[" in line and line.endswith("]")):
            return False
        try:
            amps = csi_amplitudes(line)
        except ValueError:
            return False
        if not amps:
            return False
        fields = line.split(",")
        self.windows[(fields[2], fields[20])].append((now, amps))  # fields[20] = sig_len
        return True

    def score(self, now):
        """Score the last `window` seconds. Returns a dict; 'score' is None if there are too few frames."""
        for w in self.windows.values():
            while w and now - w[0][0] > self.window:
                w.popleft()
        total = sum(len(w) for w in self.windows.values())
        key, window = max(self.windows.items(), key=lambda kv: len(kv[1]), default=(None, ()))
        frames = [a for _, a in window]
        n = len(frames)
        result = {"total": total, "fps": total / self.window, "n": n, "key": key,
                  "score": None, "baseline": None, "ratio": 1.0}
        if n < self.min_frames:
            return result

        if key != self.baseline_key:  # different frame type = different CSI shape; relearn idle level
            self.idle_scores.clear()
            self.baseline_key = key
        width = min(len(a) for a in frames)
        stds = []
        for k in range(width):
            col = [a[k] for a in frames]
            mean = sum(col) / n
            stds.append(math.sqrt(sum((x - mean) ** 2 for x in col) / n))
        score = 100 * sum(stds) / len(stds)  # % variation of normalized amplitude

        baseline = sorted(self.idle_scores)[len(self.idle_scores) // 2] if len(self.idle_scores) >= 3 else None
        ratio = score / baseline if baseline else 1.0
        # Only clearly-idle seconds update the idle level; near-motion ones would inflate it
        if now - self.last_idle_update >= self.window and (baseline is None or ratio < self.idle_ratio):
            self.idle_scores.append(score)
            self.last_idle_update = now

        result.update(score=score, baseline=baseline, ratio=ratio)
        return result


class FeatureTracker:
    """Per-second motion history and the derived features the policies decide on."""

    def __init__(self, clear_ratio=1.3):
        self.clear_ratio = clear_ratio
        self.ratio_hist = collections.deque(maxlen=10)  # one ratio sample per second
        self.last_hist = None
        self.last_calm = None

    def update(self, now, s):
        """`s` is a MotionScorer.score() result. Returns a features dict, or None until the idle level is known."""
        if s["baseline"] is None:
            return None
        if self.last_calm is None or s["ratio"] < self.clear_ratio:
            self.last_calm = now
        if self.last_hist is None or now - self.last_hist >= 1.0:
            self.ratio_hist.append(s["ratio"])
            self.last_hist = now
        return {
            "score": s["score"],
            "ratio": s["ratio"],
            "ratio_hist": list(self.ratio_hist)[-5:],
            "ratio_hist_10": list(self.ratio_hist),
            "peak_10s": max(self.ratio_hist),
            "since_calm": now - self.last_calm,
            "fps": s["fps"],
        }


class ThresholdPolicy:
    """No-LLM baseline: PAUSE above pause_ratio x idle; back to GO after clear_hold seconds below clear_ratio."""

    def __init__(self, pause_ratio=2.0, clear_ratio=1.3, clear_hold=2.0):
        self.pause_ratio, self.clear_ratio, self.clear_hold = pause_ratio, clear_ratio, clear_hold
        self.state = "GO"
        self.clear_since = None

    def update(self, now, ratio):
        if ratio > self.pause_ratio:
            self.clear_since = None
            self.state = "PAUSE"
        elif self.state == "PAUSE":
            if ratio < self.clear_ratio:
                self.clear_since = self.clear_since or now
                if now - self.clear_since >= self.clear_hold:
                    self.state, self.clear_since = "GO", None
            else:
                self.clear_since = None
        return self.state


class StopSensePolicy:
    """Stop-and-sense for a moving receiver: the car's own motion swamps the CSI while it drives (ego-motion study,
    2026-11-27), so it only senses while stopped. Cycle: DRIVE (GO for `leg` s) -> SETTLE (STOP, `settle` s) ->
    SENSE (STOP, RSSI std over `sense` s). If std / idle level > `k`, a person is assumed near: stay stopped
    (PAUSE) and sense again until a window is below `k`. The idle level is learned during `cal` s stopped at start.
    """

    def __init__(self, k=1.41, leg=2.0, settle=1.0, sense=1.0, cal=8.0):
        self.k, self.leg, self.settle, self.sense, self.cal = k, leg, settle, sense, cal
        self.rssi = collections.deque()          # (t, rssi) of board T's frames
        self.idle = None
        self.cal_stds = []
        self.phase, self.phase_start, self.started = "CAL", None, None
        self.last_ratio = None
        self.events = []                          # (t, kind, ratio) for logging
        self.near_wall_until = 0.0                # wall guard: no drive legs once a wall is confirmed
        self.close_run = 0

    def add_range(self, now, cm, wall_cm=50.0):
        """Robot ultrasonic reading. Near a wall the car would only push against it (and junk echoes can release
        the firmware's latched stop), which disturbs sensing; so once a wall is seen, stay parked and keep sensing."""
        # Require 3 consecutive close readings: single spurious echoes (floor, a passing leg) parked the car
        # early in the first live trials (2026-11-27, runs 11-20).
        self.close_run = self.close_run + 1 if 0 <= cm < wall_cm else 0
        if self.close_run >= 3:
            self.near_wall_until = float("inf")

    def add(self, now, rssi):
        self.rssi.append((now, rssi))
        while self.rssi and now - self.rssi[0][0] > 5.0:
            self.rssi.popleft()

    def _std(self, now, span):
        vals = [r for t, r in self.rssi if now - t <= span]
        if len(vals) < 20:
            return None
        m = sum(vals) / len(vals)
        return max(math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals)), 0.1)

    def _go(self, phase, now):
        self.phase, self.phase_start = phase, now

    def update(self, now):
        """Returns the action to send now: GO or STOP/PAUSE."""
        if self.started is None:
            self.started, self.phase_start = now, now
        el = now - self.phase_start
        if self.phase == "CAL":
            if el >= 1.0 and (not self.cal_stds or now - self.cal_stds[-1][0] >= 1.0):
                s = self._std(now, 1.0)
                if s:
                    self.cal_stds.append((now, s))
            if el >= self.cal and len(self.cal_stds) >= 3:
                vals = sorted(s for _, s in self.cal_stds)
                self.idle = vals[len(vals) // 2]
                self.events.append((now, "calibrated", self.idle))
                self._go("DRIVE", now)
            return "STOP"
        if self.phase == "DRIVE":
            if now < self.near_wall_until:   # parked at the wall: skip the leg, sense again
                self._go("SETTLE", now)
                return "STOP"
            if el >= self.leg:
                self._go("SETTLE", now)
                return "STOP"
            return "GO"
        if self.phase == "SETTLE":
            if el >= self.settle:
                self._go("SENSE", now)
            return "STOP"
        if self.phase in ("SENSE", "PAUSE"):
            if el >= self.sense:
                s = self._std(now, self.sense)
                ratio = s / self.idle if s else None
                self.last_ratio = ratio
                person = ratio is None or ratio > self.k   # no data: stay safe
                self.events.append((now, "person" if person else "clear", ratio))
                if person:
                    self._go("PAUSE", now)
                    return "PAUSE"
                self._go("DRIVE", now)
                return "GO"
            return "PAUSE" if self.phase == "PAUSE" else "STOP"
        return "STOP"
