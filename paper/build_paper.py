"""Builds the EdgeSense-LLM technical paper (Word) for the SSRN preprint.
Run from the EdgeSense-LLM folder:  .venv-claude\\Scripts\\python.exe paper\\build_paper.py
Every number below comes from results/ and docs/notebook/ (no invented values). Text marked [PENDING] is
highlighted in yellow and must be filled from Session 3 (live trials) and the cloud-LLM baseline.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
MEDIA = os.environ.get("EDGESENSE_MEDIA", os.path.expanduser(os.path.join("~", "Desktop", "Hari_AIML_expt",
                                                                           "EdgeSense-LLM", "media")))
OUT = os.path.join(HERE, "EdgeSense-LLM_Technical_Paper_DRAFT.docx")
# --ieee-notice: SSRN revision after submission to IEEE Sensors Journal (IEEE preprint policy requires this notice)
IEEE_NOTICE = "--ieee-notice" in sys.argv
if IEEE_NOTICE:
    OUT = os.path.join(HERE, "EdgeSense-LLM_SSRN_IEEE_notice.docx")

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Inches(1))

st = doc.styles
st["Normal"].font.name = "Times New Roman"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(6)
st["Normal"].paragraph_format.line_spacing = 1.08
for name, size in (("Heading 1", 13), ("Heading 2", 11.5)):
    s = st[name]
    s.font.name, s.font.size, s.font.bold = "Arial", Pt(size), True
    s.font.color.rgb = RGBColor(0x19, 0x19, 0x19)
    s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(12), Pt(4)
    s.paragraph_format.keep_with_next = True
    s.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")


def para(text="", bold=False, italic=False, size=None, align=None, after=None):
    p = doc.add_paragraph()
    if text:
        add_runs(p, text, bold=bold, italic=italic, size=size)
    if align:
        p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def add_runs(p, text, bold=False, italic=False, size=None):
    """Plain text; segments wrapped in [[...]] are PENDING placeholders (yellow highlight)."""
    parts = text.split("[[")
    for i, part in enumerate(parts):
        if i == 0:
            chunks = [(part, False)]
        else:
            pend, _, rest = part.partition("]]")
            chunks = [("[PENDING: " + pend + "]", True), (rest, False)]
        for t, pending in chunks:
            if not t:
                continue
            r = p.add_run(t)
            r.bold, r.italic = bold, italic
            if size:
                r.font.size = Pt(size)
            if pending:
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW


def bullets(items):
    for it in items:
        p = doc.add_paragraph(style="List Bullet")
        add_runs(p, it)
        p.paragraph_format.space_after = Pt(2)


def figure(path, caption, width=6.3):
    if os.path.exists(path):
        doc.add_picture(path, width=Inches(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        para(f"[[figure file missing: {os.path.basename(path)}]]", align=WD_ALIGN_PARAGRAPH.CENTER)
    p = para(align=WD_ALIGN_PARAGRAPH.LEFT, after=10)
    add_runs(p, caption, size=9.5)
    p.runs[0].italic = True


def table(header, rows, caption, widths):
    p = para(after=3)
    add_runs(p, caption, size=9.5)
    p.runs[0].italic = True
    p.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate([header] + rows):
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.width = Inches(widths[j])
            c.text = ""
            add_runs(c.paragraphs[0], str(val), bold=(i == 0), size=9)
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
            if i < len(rows):  # keep the table on one page (with its caption)
                c.paragraphs[0].paragraph_format.keep_with_next = True
            if i == 0:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:fill"), "E8EEF4")
                c._tc.get_or_add_tcPr().append(shd)
    para(after=4)


def h1(t):
    doc.add_heading(t, level=1)


def h2(t):
    doc.add_heading(t, level=2)


# ---------------------------------------------------------------- title block
if IEEE_NOTICE:
    n = para("This work has been submitted to the IEEE for possible publication. Copyright may be transferred without "
             "notice, after which this version may no longer be accessible.", italic=True, size=9.5,
             align=WD_ALIGN_PARAGRAPH.CENTER, after=12)
    bdr = OxmlElement("w:pBdr")
    for side in ("top", "bottom"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:space"), "4"); e.set(qn("w:color"), "666666")
        bdr.append(e)
    n._p.get_or_add_pPr().append(bdr)
para("EdgeSense-LLM: Wi-Fi Sensing and an Edge LLM in a Mobile-Robot Safety Loop", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)
para("Hari Prasad Sampatirao", size=11.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)
para("Walsh College, Troy, Michigan", size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)
para("hsampati@academic.walshcollege.edu", size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)
para("Source code: https://github.com/hari-sampatirao/edgesense-llm", size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=12)

# ---------------------------------------------------------------- abstract
para("Abstract", bold=True, size=11.5, after=2)
para("Wi-Fi sensing detects people from the channel state information (CSI) and signal strength (RSSI) that "
     "ordinary Wi-Fi receivers measure for every packet. It needs no camera, works in the dark, preserves privacy "
     "and runs on very cheap hardware, but the signal is noisy, depends strongly on where the antennas are, and "
     "changes with anything that moves, including the receiver itself. Large language models (LLMs), now small "
     "enough to run on edge servers, promise a flexible reasoning layer that turns sensor summaries into actions "
     "without task-specific training, at the cost of latency, energy and less predictable errors. We study whether "
     "combining the two makes a mobile robot safer. EdgeSense-LLM is an open closed-loop prototype: two ESP32 boards "
     "stream CSI to an edge server, where a threshold rule or a locally hosted 7B LLM returns GO, SLOW or PAUSE to "
     "the robot about ten times per second (40-55 ms network round trip; 0.5-0.9 s and about 16 J of GPU energy per "
     "LLM decision). With fixed antennas, a tuned threshold detected motion as well as the LLM with fewer false "
     "alarms (2.6 % vs 11.3 %), and telling a person crossing the link from one walking nearby was near chance for "
     "every method: the limit was the signal, not the model. With the receiver on the moving robot, receiver height "
     "decided whether a person was visible at all, and the robot's own motion swamped the person: no method, "
     "including local and cloud LLMs given the drive state, clearly beat chance while the robot moved (best 56 %), "
     "whereas RSSI variation detected a person at 76 % balanced accuracy while it was stopped. A stop-and-sense "
     "policy built on this finding detected 9 of 10 approaching persons in 20 live trials, 3-5 s after arrival, "
     "with no false stops while driving undisturbed, but it stopped falsely whenever the robot itself was shaken. "
     "All numbers are from real measurements.", after=6)
para("Keywords: Wi-Fi sensing, channel state information, ESP32, edge AI, large language models, mobile robots, "
     "ego-motion, human presence detection, robot safety", italic=True, size=10, after=10)

# ---------------------------------------------------------------- 1
h1("1.  Introduction")
para("Robots that share homes and workplaces with people need to know when someone is nearby. Cameras solve this "
     "well but raise privacy concerns and fail in the dark; dedicated radar or lidar adds cost. Wi-Fi channel state "
     "information (CSI), the per-subcarrier amplitude and phase that Wi-Fi receivers estimate for every packet, "
     "changes when people move and is available on very cheap hardware such as the ESP32. At the same time, large "
     "language models (LLMs) can now run on compact edge servers, and they are attractive as a flexible reasoning "
     "layer that could turn sensor summaries into actions without task-specific training.")
para("This paper asks a practical question: on commodity hardware, in a real home, does an edge LLM in the loop "
     "make a Wi-Fi-sensing robot safer than a simple rule, and what changes when the sensing receiver rides on the "
     "robot itself? We built the complete loop and measured it end to end. Our contributions are:")
bullets([
    "EdgeSense-LLM, an open closed-loop prototype: ESP32 CSI streaming over UDP to an edge server, a threshold "
    "policy and a structured-output LLM policy, decisions returned to the robot, and three independent safety layers "
    "(edge PAUSE, a latched ultrasonic stop and an edge-silent fail-safe) (Section 3).",
    "A held-out evaluation with fixed antennas showing that a tuned threshold matches the LLM on motion detection "
    "with fewer false alarms, and that distinguishing a crossing from a nearby walk is near chance for every model "
    "size, so the bottleneck is the signal rather than the model (Section 5.2-5.3).",
    "The first measurements, to our knowledge, of ego-motion on a low-cost moving CSI receiver: receiver height "
    "decides detectability, and the robot's own motion swamps a nearby person for every method, including an LLM "
    "given the drive state (Section 5.4).",
    "A stop-and-sense policy derived from these results and evaluated in 30 live closed-loop trials against the "
    "threshold rule, showing that detection works while stopped and that the remaining false stops come from the "
    "robot's own disturbances (Section 5.5).",
])

# ---------------------------------------------------------------- 2
h1("2.  Background and Related Work")
h2("2.1 Wi-Fi CSI sensing")
para("CSI-based sensing of human activity has been studied extensively with research NICs and dedicated tools such as "
     "the Linux 802.11n CSI Tool [1] and Nexmon CSI on Broadcom chips [2]; Ma et al. survey the field [3]. "
     "ESP32-CSI-Tool [4] made CSI available on ESP32 microcontrollers costing a few dollars, with a single antenna and "
     "a noisier receiver than research NICs. We build on ESP32-CSI-Tool.")
h2("2.2 Wi-Fi sensing and robots")
para("RoboFiSense [5] recognises the activities of a robot arm from CSI measured by fixed receivers, and a follow-up "
     "fuses amplitude with sanitised phase [6]; RoboMNIST [7] provides a multimodal multi-robot dataset. These works "
     "sense the robot from the outside. WiROS [8] exposes Wi-Fi RSSI and CSI to ROS so that robots can use them, "
     "for example for localisation. We place the receiver on a low-cost robot and close a safety loop through it.")
h2("2.3 LLMs for sensor reasoning")
para("Recent work applies LLMs to wireless signals, for example zero-shot human-motion understanding from CSI "
     "[9], LLM-based activity recognition from raw Wi-Fi signals with physics guidance in the prompt [10], and channel "
     "prediction with a fine-tuned GPT-2 [11]. These works use LLMs to recognise or predict; ours puts an LLM in a "
     "real-time control loop and compares it with a simple rule. Our LLM policy runs a Qwen2.5-7B-Instruct model [12] "
     "on a vLLM server [13] at the edge, with JSON-schema constrained output.")

# ---------------------------------------------------------------- 3
h1("3.  System Design")
figure(os.path.join(FIG, "fig_architecture.png"), "Figure 1. EdgeSense-LLM architecture. Board T, fixed in the "
       "room, sends Wi-Fi packets to board R on the robot, which measures CSI per packet and streams it, with its "
       "ultrasonic range, over UDP to the edge server; the threshold or LLM policy returns GO, SLOW or PAUSE "
       "about 9.5 times per second. Inside the robot, board R drives the L298N and reads the HC-SR04; the L298N's "
       "5 V regulator powers board R and the sensor from two 18650 cells.")
h2("3.1 Hardware")
para("Board T is an ESP32 DevKit V1 that transmits about 100 small Wi-Fi packets per second. Board R, a second ESP32, "
     "runs a soft access point for board T, measures CSI on every packet and at the same time joins the home Wi-Fi "
     "network to reach the edge server. The robot is a two-wheel kit car (L298N dual H-bridge, two DC motors, an "
     "HC-SR04 ultrasonic sensor at the front, 2 x 18650 cells). Board R drives the L298N directly (ENA 25, IN1 26, "
     "IN2 27, ENB 33, IN3 16, IN4 17) and reads the ultrasonic sensor through a 1 kOhm / 2 kOhm divider on its 5 V "
     "echo line. The edge server is a Gigabyte AI TOP ATOM (NVIDIA GB10) on the same LAN.")
figure(os.path.join(MEDIA, "car_top.jpg"), "Figure 2. The robot car from above: ultrasonic sensor (front), L298N "
       "driver, breadboard with the echo divider, ESP32 board R on the right edge, battery holder (rear). Full wiring "
       "in Appendix A.", width=3.2)
h2("3.2 Firmware")
para("Board R forwards each CSI line with a sequence number and its own microsecond timestamp over UDP (port 5005) "
     "and receives decisions on port 5006. A 10 Hz robot task reads the ultrasonic range, applies the motor command "
     "and reports RANGE,<time>,<cm>,<drive> to the edge server as ground truth. Three safety layers are independent "
     "of the policy: (i) the edge decision itself; (ii) a latched local obstacle stop: one reading below 40 cm stops "
     "the motors, and they restart only after five consecutive readings beyond 55 cm, because single spurious long "
     "echoes from angled walls otherwise released the stop; (iii) an edge-silent fail-safe that stops the motors when "
     "no decision arrives for 1 s.")
h2("3.3 Edge server and policies")
para("The edge server computes a motion score every 0.1 s: the mean per-subcarrier standard deviation of "
     "frame-normalised CSI amplitude over a 1 s window, divided by a learned idle level. The threshold policy pauses "
     "above a ratio k and resumes after a hold time below a clear ratio. The LLM policy sends a short text summary of "
     "the recent ratios to the model about once per second and constrains the answer to a JSON object with an action "
     "field. The stop-and-sense policy (Section 5.5) uses RSSI variation measured only while the robot is stopped.")

# ---------------------------------------------------------------- 4
h1("4.  Methodology")
para("All data were recorded in one home with one person (the author). A recording tool guides the person through a "
     "fixed protocol with audible beeps and inserts MARK messages into the edge server's log, so labels and CSI share "
     "one clock. Phases are 10-40 s; the first seconds of each phase and the transitions are excluded from scoring. "
     "For every task we tuned on development recordings only, froze the configuration, and ran it once on held-out "
     "test recordings. In the moving-receiver study the recorder also scripts the robot (stopped, or shuttling "
     "forward and backward for 2.5 s each) with FORCE messages, so the drive state is known and independent of the "
     "policy. Window features (1 s windows every 0.5 s) are the amplitude motion score and the standard deviation of "
     "RSSI; idle levels are learned per session in a calibration phase that is not scored. We report the percentage "
     "of windows labelled PAUSE per condition and balanced accuracy.")

# ---------------------------------------------------------------- 5
h1("5.  Evaluation")
h2("5.1 Loop latency and throughput")
table(["Measurement", "Result"], [
    ["CSI frame rate (TX/RX pair)", "~98 frames/s; 90-100 while the robot drives"],
    ["CSI over Wi-Fi to the edge (sequence numbers)", "0 % loss in bench tests"],
    ["Decision rate reaching the robot", "~9.5 per second"],
    ["Network round trip (CSI capture to decision received)", "mean 40-55 ms, min ~10 ms, max 83-201 ms"],
    ["LLM decision, Qwen2.5-7B, action only", "p50 536 ms, p95 614 ms"],
    ["LLM decision with a short reason", "~2-2.8 s"],
    ["LLM decision, 5-line ego-motion prompt", "p50 901 ms"],
    ["Edge GPU power: idle / 7B LLM at 1 decision per second", "11.1 W / 26.8 W (+15.7 W, ~16 J per decision)"],
], "Table 1. Loop latency, throughput and edge GPU power (fixed boards ~6 ft apart at 2 ft height unless noted).",
    [3.4, 2.9])
h2("5.2 Static receiver: motion detection")
table(["Held-out test (2 recordings)", "Threshold 1.5x / 1 s", "LLM 7B, rules prompt"], [
    ["False alarms while the room is still", "2.6 %", "11.3 %"],
    ["Motion windows detected", "50.3 %", "54.6 %"],
    ["Walking phases caught at all", "4 of 6", "6 of 6"],
], "Table 2. Motion detection with fixed boards. Both policies were tuned on a separate development recording and "
   "run once on the test recordings.", [2.6, 1.8, 1.9])
para("Prompt design mattered as much as model choice: on development data the same model went from 40.7 % to 10.6-15.4 % "
     "idle false alarms across three prompts, and telling the model its previous action made it oscillate.")
h2("5.3 Static receiver: crossing the link vs walking nearby")
table(["Approach (test, 24 blocks, positions varied)", "Accuracy"], [
    ["Rule: RSSI standard deviation >= 1.75 dB", "58 %"],
    ["Qwen2.5-7B plain / physics hint / few-shot", "54 % / 54 % / 58 %"],
    ["Cloud LLM (Gemini 3.5 Flash-Lite) plain / physics hint / few-shot", "58 % / 54 % / 54 %"],
], "Table 3. Distinguishing a person crossing the transmitter-receiver line from one walking nearby.", [4.3, 2.0])
para("Crossing the line produces deep RSSI dips (8-17 dB) and is recognised when it happens in the middle of the "
     "link, but crossings close to a board look like nearby walking and vice versa. With varied positions every "
     "method is near chance: the information is not in the signal at this geometry. CSI phase, sanitised as in [6], "
     "did not help on the single-antenna ESP32 (window AUC 0.55-0.58 vs 0.89 for RSSI variation). A cloud model given "
     "the same frozen prompts did no better than the 7B model or the rule (median latency 0.7-0.9 s).")
h2("5.4 Moving receiver: geometry and ego-motion")
para("We next mounted board R on the robot, about 4 in above the floor. A short check with the robot parked "
     "(Figure 3) showed that a person walking around it was invisible with board T at 2.5 ft, clearly visible with "
     "board R raised to 2 ft, and visible in RSSI variation with both boards on the floor. The main study used both "
     "boards on the floor: four 5-minute recordings at different robot positions and headings, two for tuning and two "
     "held out.")
figure(os.path.join(FIG, "fig_geometry.png"), "Figure 3. Signal while a person crosses between the robot and board T "
       "(blue) or walks around the robot (orange), relative to the person standing still, for three board placements. "
       "Robot parked.")
figure(os.path.join(FIG, "fig_timeline_f2.png"), "Figure 4. One recording: RSSI variation over time with the person "
       "near the robot (orange) and the robot driving (green). The robot's own motion raises RSSI variation more "
       "than the person does.")
table(["Policy", "idle stop", "idle move", "walk stop", "walk move", "bal. stopped", "bal. moving"], [
    ["Amplitude, one idle level (current live rule)", "77", "100", "82", "100", "52", "50"],
    ["Amplitude, idle level per drive state", "77", "4", "82", "12", "52", "54"],
    ["RSSI std, one idle level", "17", "99", "69", "99", "76", "50"],
    ["RSSI std, idle level per drive state", "17", "46", "69", "49", "76", "51"],
    ["Logistic regression (both ratios + drive state)", "0", "21", "38", "26", "69", "52"],
    ["LLM 7B", "98", "100", "100", "100", "51", "50"],
    ["LLM 7B told the drive state", "91", "59", "93", "73", "51", "57"],
    ["Cloud LLM (Gemini 3.5 Flash-Lite)", "35", "100", "84", "98", "75", "49"],
    ["Cloud LLM told the drive state", "58", "18", "85", "30", "63", "56"],
], "Table 4. Held-out moving-receiver results: % of windows labelled PAUSE per condition, and balanced accuracy (%) "
   "with the robot stopped and moving. Thresholds frozen on the two tuning recordings.",
    [2.35, 0.62, 0.62, 0.62, 0.62, 0.75, 0.72])
figure(os.path.join(FIG, "fig_ego_results.png"), "Figure 5. Held-out balanced accuracy with the robot stopped (blue) "
       "and moving (orange). Only RSSI-based methods and the cloud LLM rise clearly above chance, and only while the robot is "
       "stopped.")
para("Normalising by an idle level learned per drive state removes most false alarms caused by the robot's own "
     "motion (amplitude: 100 % to 4 %), but no feature, classifier or prompt recovers the person while the robot "
     "drives. With the robot stopped, RSSI variation detects the person in 69 % of windows at 17 % false alarms. A "
     "cloud model (Gemini 3.5 Flash-Lite, p50 0.72 s per decision, same prompts) did better than the local 7B model "
     "with the robot stopped (75 %, close to the RSSI rule), and told the drive state it reached the highest "
     "moving-robot score of any method (56 %), still close to chance and at the cost of stopped-robot accuracy "
     "(63 %).")
h2("5.5 Live closed-loop trials: stop-and-sense")
para("Stop-and-sense drives for 2 s, stops, waits 1 s for the platform to settle, measures RSSI variation for 1 s "
     "against an idle level learned during an 8 s stationary calibration, and continues only if the ratio is below "
     "the frozen threshold (1.41); otherwise it pauses and re-checks every second. Each live trial lasts 40 s: the "
     "robot starts about 10 ft from a wall and drives toward it under the policy, with board T on the floor. In "
     "'person' trials a beep at a random time sends the person to walk around the robot within about 3 ft for 8 s. "
     "Round 1 compared the live threshold rule with stop-and-sense (5 empty and 5 person runs each, interleaved). Its "
     "stop-and-sense runs used a wall guard that parked the robot on any single ultrasonic reading below 50 cm, so the "
     "robot barely drove; after fixing the guard (three consecutive readings) we ran round 2 (10 more stop-and-sense "
     "runs, 5 empty and 5 person, interleaved).")
table(["", "Threshold (amplitude)", "Stop-and-sense, round 1", "Stop-and-sense, round 2"], [
    ["Person detected", "5 of 5", "4 of 5", "5 of 5"],
    ["Person arrival to detection", "2.6-5.8 s (one run already paused)", "next sensing stop",
     "2.8-5.2 s (median 5.0)"],
    ["Empty runs: false stops", "0 false pauses after start-up", "28 of 70 checks (40 %)", "8 of 60 checks (13 %)"],
    ["... excluding runs where the robot was disturbed", "-", "16 of 53 (30 %)", "0 of 46 (0 %)"],
    ["Robot reaches the wall (undisturbed empty runs)", "~6-9 s", "rarely (guard parked it)", "19-25 s"],
], "Table 5. Live closed-loop trials (40 s each). A check is one 1 s sensing stop. Disturbed runs: in round 1 the "
   "robot rubbed against the wall (12 of 17 checks positive), in round 2 it got stuck on a rug with its wheels "
   "spinning (8 of 14).", [1.9, 1.5, 1.45, 1.45])
para("Both policies detected nearly every approaching person, but in different ways. The threshold car reached the "
     "wall within about 6-9 s, so the person usually arrived while it was already parked: it was effectively sensing "
     "while stopped. Stop-and-sense detected the person at the next sensing stop, 3-5 s after arrival, and "
     "stayed paused while the person was near, at the cost of reaching the wall about three times later. Its false "
     "stops came mainly from the robot itself: rubbing a wall or spinning its wheels on a rug shook the receiver and "
     "looked like a nearby person, which is the ego-motion problem of Section 5.4 in another form. With the fixed "
     "guard and undisturbed driving it made no false stops in 46 checks. In person runs, further pauses up to about "
     "10 s after the person left were common, while the person walked back to their spot past the robot. The single "
     "8 s calibration also varied between runs (idle level 0.5-1.1 dB), and in round 1 it caused both the missed "
     "person and several false stops. Each condition has only 5 runs per round, so these are indicative counts, not "
     "rates with tight confidence intervals.")

# ---------------------------------------------------------------- 6
h1("6.  Discussion")
h2("6.1 Where the LLM helps, and where it does not")
para("In every task we measured, the deciding factor was the physics of the measurement: receiver height, "
     "placement and whether the receiver was moving. Model size and prompting changed results at the margin, while a "
     "one-line rule on the right feature matched or beat the LLM and decided in microseconds instead of 0.5-0.9 s. "
     "The LLM's practical value in this loop is flexibility and explanation rather than accuracy; when the signal "
     "does not contain the answer, no model can recover it.")
h2("6.2 Design guidance for Wi-Fi sensing on robots")
bullets([
    "Mount the receiver high (about 2 ft) or keep both boards at the same height; a floor-level receiver with a "
    "raised transmitter saw nothing.",
    "Sense while stopped. The robot's own motion dominates CSI; per-state idle levels suppress false alarms but "
    "cannot restore detection.",
    "Prefer RSSI variation over the amplitude motion score near the floor.",
    "Keep safety layers that do not depend on the policy: a latched local obstacle stop and an edge-silent fail-safe.",
])
h2("6.3 Limitations")
bullets([
    "One home, one person (the author), one robot; 2-4 recordings per study, so confidence intervals are wide "
    "(24 test blocks: +/- 1 block is +/- 4 %).",
    "ESP32 single-antenna CSI; results may differ on multi-antenna research NICs.",
    "The 7B LLM ran on a shared server, and the cloud baseline is one small, fast model (Gemini 3.5 Flash-Lite, free "
    "tier, one run per prompt); larger cloud models may score differently.",
    "The ultrasonic sensor misses low obstacles and cannot detect drops such as stairs. Its echoes from a wall about "
    "12 ft away were unreliable on a second day (at times only 25-30 % of readings returned), and the latched stop then could not release, "
    "so three live runs were repeated after the robot did not move; a latch that also releases on a timed clear "
    "reading would avoid this.",
    "Edge power is the GPU power reported by the driver (Table 1), not wall power of the whole server; the "
    "threshold and stop-and-sense rules add no measurable GPU load.",
])

# ---------------------------------------------------------------- 7
h1("7.  Conclusion")
para("EdgeSense-LLM shows that a complete camera-free safety loop can be built from commodity ESP32 boards, a toy "
     "robot and an edge server, with tens of milliseconds of network latency. Our measurements argue for caution "
     "about placing an LLM at the center of such loops: with fixed antennas a tuned rule matched it with fewer false "
     "alarms, and with a moving receiver the robot's own motion hid nearby people from every method. Sensing while "
     "stopped, with the receiver mounted high enough, is what made detection possible. In live trials a "
     "stop-and-sense robot found 9 of 10 approaching people, and its remaining errors came from its own bumps and "
     "wheel spin rather than from the room, so the next step is to detect those disturbances on the robot (from the "
     "motor current or an IMU) and skip the affected sensing stops. Source code, firmware and result files: https://github.com/hari-sampatirao/edgesense-llm.")

para("Data availability: the raw CSI recordings, robot range logs and live-trial decision logs are openly available "
     "on Zenodo (CC BY 4.0): https://doi.org/10.5281/zenodo.24669078.", italic=True, size=10)
para("Data statement: all numbers reported are from real measurements on the described hardware; no data were "
     "fabricated or simulated.", italic=True, size=10)

# ---------------------------------------------------------------- refs
h1("References")
refs = [
    "Halperin, D., Hu, W., Sheth, A., Wetherall, D. (2011). Tool release: gathering 802.11n traces with channel state "
    "information. ACM SIGCOMM Computer Communication Review 41(1).",
    "Gringoli, F., Schulz, M., Link, J., Hollick, M. (2019). Free your CSI: A channel state information extraction "
    "platform for modern Wi-Fi chipsets. WiNTECH '19.",
    "Ma, Y., Zhou, G., Wang, S. (2019). WiFi sensing with channel state information: A survey. ACM Computing "
    "Surveys 52(3).",
    "Hernandez, S. M., Bulut, E. (2020). Lightweight and standalone IoT based WiFi sensing for active repositioning "
    "and mobility. IEEE WoWMoM 2020, Cork, Ireland.",
    "Zandi, R., Behzad, K., Motamedi, E., Salehinejad, H., Siami, M. (2023). RoboFiSense: Attention-based robotic "
    "arm activity recognition with WiFi sensing. arXiv:2312.15345.",
    "Zandi, R., Salehinejad, H., Siami, M. (2026). Beyond amplitude: Channel state information phase-aware deep "
    "fusion for robotic activity recognition. IEEE ICASSP 2026. arXiv:2603.09047.",
    "Behzad, K., Zandi, R., Motamedi, E., Salehinejad, H., Siami, M. (2025). RoboMNIST: A multimodal dataset for "
    "multi-robot activity recognition using WiFi sensing, video, and audio. Scientific Data 12. arXiv:2408.16703.",
    "Hunter, W., Arun, A., Bharadia, D. (2023). WiROS: WiFi sensing toolbox for robotics. ACM/IEEE IPSN 2023 "
    "(demo). arXiv:2305.13418.",
    "Keya, M. A., Pillai, S., Yuan, J., Zeng, K., Jiao, L. (2026). WirelessSenseLLM: Zero-shot human activity "
    "understanding by bridging wireless signals and human language. arXiv:2605.14070.",
    "Zhang, H., Ren, Y., Yuan, H., Zhang, J., Shen, Y. (2025). Wi-Chat: Large language model powered Wi-Fi sensing. "
    "arXiv:2502.12421; workshop version at ACM MobiSys EnvSys '25.",
    "Liu, B., Liu, X., Gao, S., Cheng, X., Yang, L. (2024). LLM4CP: Adapting large language models for channel "
    "prediction. Journal of Communications and Information Networks 9(2), 113-125.",
    "Qwen Team (2024). Qwen2.5 Technical Report. arXiv:2412.15115.",
    "Kwon, W. et al. (2023). Efficient memory management for large language model serving with PagedAttention. "
    "SOSP '23.",
]
for i, r in enumerate(refs, 1):
    p = para(after=2)
    add_runs(p, f"[{i}] {r}", size=9.5)

# ---------------------------------------------------------------- appendix
h1("Appendix A. Robot wiring")
para("The robot is a LAFVIN obstacle-avoidance kit (V1.2) whose Arduino UNO was replaced by ESP32 board R (labelled "
     "'board A' in the build guides). The L298N keeps the kit's wiring to the motors and battery; only its control "
     "inputs and 5 V output move to board R. Step-by-step build guides are in the repository "
     "(docs/robot_wiring_esp32.md).")
figure(os.path.join(FIG, "fig_wiring_motor.png"), "Figure A1. Motors and power. L298N ENA/IN1/IN2 (left motor) to "
       "D25/D26/D27, ENB/IN3/IN4 (right motor) to D33/D16 (RX2)/D17 (TX2); the L298N +5V and GND screws power board "
       "R through VIN and GND.", width=5.6)
figure(os.path.join(FIG, "fig_wiring_sensor.png"), "Figure A2. Ultrasonic sensor. Trig to D18; the 5 V Echo output "
       "reaches D19 through a divider of three 1 kOhm resistors (one in series, two to ground), giving about "
       "5 V x 2/3 = 3.3 V. Sensor VCC comes from the L298N +5V screw. Breadboard rows are illustrative; the built "
       "prototype uses different rows with the same circuit.", width=5.6)

doc.core_properties.author = "Hari Prasad Sampatirao"
doc.core_properties.title = "EdgeSense-LLM: Wi-Fi Sensing and an Edge LLM in a Mobile-Robot Safety Loop"
doc.save(OUT)
print("wrote", OUT)
