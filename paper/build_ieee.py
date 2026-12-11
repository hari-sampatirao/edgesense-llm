"""Builds the IEEE Sensors Journal version of the EdgeSense-LLM paper (two-column Word, IEEE style).
Run from the EdgeSense-LLM folder:  .venv-claude\\Scripts\\python.exe paper\\build_ieee.py
Same results as the SSRN preprint (paper/build_paper.py, doi:10.2139/ssrn.7769658); every number comes from
results/ (no invented values). Text in [[...]] is highlighted yellow and must be settled before submission.
Figures: .venv-claude\\Scripts\\python.exe paper\\figures\\make_figures.py --col
         .venv-claude\\Scripts\\python.exe paper\\figures\\make_ieee_extras.py   (setup figure, graphical abstract)
After building on the JSEN template, open the .docx in Word and upgrade it out of Word-2003 compatibility mode
(PowerShell COM: $doc.SetCompatibilityMode(14 or 15); Save). The template is an old .doc, and the journal portal's
"Build Reviewer PDF" hung on the compatibility-mode file with native equations.
Citations are written {key} or {key1,key2} and numbered in order of first appearance (IEEE rule).
Equations are LaTeX, converted to native Word equations via MathML (needs latex2mathml and Office's MML2OMML.XSL).
"""
import copy
import glob
import os
import re

import latex2mathml.converter
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
OUT = os.environ.get("IEEE_OUT", os.path.join(HERE, "EdgeSense-LLM_IEEE_Sensors_DRAFT.docx"))
TITLE = "EdgeSense-LLM: Wi-Fi Sensing and an Edge LLM in a Mobile-Robot Safety Loop"
COLW = 3.5  # IEEE column width (in)
_xsl = sorted(glob.glob(r"C:\Program Files*\Microsoft Office\**\MML2OMML.XSL", recursive=True))
MML2OMML = etree.XSLT(etree.parse(os.environ.get("MML2OMML", _xsl[-1] if _xsl else "MML2OMML.XSL")))

# ------------------------------------------------------------------------ references (IEEE style), by key
REFS = {
    "youssef": "M. Youssef, M. Mah, and A. Agrawala, “Challenges: Device-free passive localization for wireless "
               "environments,” in Proc. ACM MobiCom, 2007, pp. 222–229.",
    "yang_csi": "Z. Yang, Z. Zhou, and Y. Liu, “From RSSI to CSI: Indoor localization via channel response,” ACM "
                "Comput. Surv., vol. 46, no. 2, Art. no. 25, 2013.",
    "halperin": "D. Halperin, W. Hu, A. Sheth, and D. Wetherall, “Tool release: Gathering 802.11n traces with channel "
                "state information,” ACM SIGCOMM Comput. Commun. Rev., vol. 41, no. 1, 2011.",
    "nexmon": "F. Gringoli, M. Schulz, J. Link, and M. Hollick, “Free your CSI: A channel state information "
              "extraction platform for modern Wi-Fi chipsets,” in Proc. ACM WiNTECH, 2019.",
    "eeyes": "Y. Wang, J. Liu, Y. Chen, M. Gruteser, J. Yang, and H. Liu, “E-eyes: Device-free location-oriented "
             "activity identification using fine-grained WiFi signatures,” in Proc. ACM MobiCom, 2014, pp. 617–628.",
    "carm": "W. Wang, A. X. Liu, M. Shahzad, K. Ling, and S. Lu, “Understanding and modeling of WiFi signal based "
            "human activity recognition,” in Proc. ACM MobiCom, 2015, pp. 65–76.",
    "deman": "C. Wu, Z. Yang, Z. Zhou, X. Liu, Y. Liu, and J. Cao, “Non-invasive detection of moving and stationary "
             "human with WiFi,” IEEE J. Sel. Areas Commun., vol. 33, no. 11, pp. 2329–2342, 2015.",
    "widar": "Y. Zhang et al., “Widar3.0: Zero-effort cross-domain gesture recognition with Wi-Fi,” IEEE Trans. "
             "Pattern Anal. Mach. Intell., vol. 44, no. 11, pp. 8671–8688, 2022.",
    "ma_survey": "Y. Ma, G. Zhou, and S. Wang, “WiFi sensing with channel state information: A survey,” ACM Comput. "
                 "Surv., vol. 52, no. 3, 2019.",
    "bf": "R. Du et al., “An overview on IEEE 802.11bf: WLAN sensing,” IEEE Commun. Surveys Tuts., 2024, "
          "doi: 10.1109/COMST.2024.3408899.",
    "hernandez": "S. M. Hernandez and E. Bulut, “Lightweight and standalone IoT based WiFi sensing for active "
                 "repositioning and mobility,” in Proc. IEEE WoWMoM, Cork, Ireland, 2020.",
    "wiesp": "M. Atif, S. Muralidharan, H. Ko, and B. Yoo, “Wi-ESP—A tool for CSI-based device-free Wi-Fi sensing "
             "(DFWS),” J. Comput. Des. Eng., vol. 7, 2020, doi: 10.1093/jcde/qwaa048.",
    "armenta": "J. A. Armenta-Garcia, F. F. Gonzalez-Navarro, J. Caro-Gutierrez, and C. I. Garcia-Reyes, “Tools and "
               "methods for achieving Wi-Fi sensing in embedded devices,” Sensors, vol. 25, no. 19, Art. no. 6220, "
               "2025.",
    "leigh": "A. Leigh, J. Pineau, N. Olmedo, and H. Zhang, “Person tracking and following with 2D laser scanners,” "
             "in Proc. IEEE ICRA, 2015, pp. 726–733.",
    "iso15066": "Robots and Robotic Devices—Collaborative Robots, ISO/TS 15066:2016, International Organization for "
                "Standardization, 2016.",
    "wsr": "N. Jadhav, W. Wang, D. Zhang, O. Khatib, S. Kumar, and S. Gil, “A wireless signal-based sensing framework "
           "for robotics,” Int. J. Robot. Res., vol. 41, no. 11–12, 2022, doi: 10.1177/02783649221097989.",
    "wiros": "W. Hunter, A. Arun, and D. Bharadia, “WiROS: WiFi sensing toolbox for robotics,” in Proc. ACM/IEEE IPSN "
             "(demo), 2023, arXiv:2305.13418.",
    "robofi": "R. Zandi, K. Behzad, E. Motamedi, H. Salehinejad, and M. Siami, “RoboFiSense: Attention-based robotic "
              "arm activity recognition with WiFi sensing,” arXiv:2312.15345, 2023.",
    "beyondamp": "R. Zandi, H. Salehinejad, and M. Siami, “Beyond amplitude: Channel state information phase-aware "
                 "deep fusion for robotic activity recognition,” in Proc. IEEE ICASSP, 2026, arXiv:2603.09047.",
    "robomnist": "K. Behzad, R. Zandi, E. Motamedi, H. Salehinejad, and M. Siami, “RoboMNIST: A multimodal dataset "
                 "for multi-robot activity recognition using WiFi sensing, video, and audio,” Sci. Data, vol. 12, 2025.",
    "chen_fall": "Y. Chen, Y. Kang, Z. Zhao, Y. Hong, L. Meng, and M. Q.-H. Meng, “Collaborative fall detection and "
                 "response using Wi-Fi sensing and mobile companion robot,” arXiv:2407.12537, 2024.",
    "saycan": "M. Ahn et al., “Do as I can, not as I say: Grounding language in robotic affordances,” in Proc. CoRL, "
              "PMLR, vol. 205, 2022.",
    "cap": "J. Liang et al., “Code as policies: Language model programs for embodied control,” in Proc. IEEE ICRA, "
           "2023, pp. 9493–9500.",
    "robopair": "A. Robey, Z. Ravichandran, V. Kumar, H. Hassani, and G. J. Pappas, “Jailbreaking LLM-controlled "
                "robots,” arXiv:2410.13691, 2024.",
    "penetrative": "H. Xu, L. Han, Q. Yang, M. Li, and M. Srivastava, “Penetrative AI: Making LLMs comprehend the "
                   "physical world,” in Findings Assoc. Comput. Linguistics: ACL 2024, pp. 7324–7341.",
    "hargpt": "S. Ji, X. Zheng, and C. Wu, “HARGPT: Are LLMs zero-shot human activity recognizers?” "
              "arXiv:2403.02727, 2024.",
    "wsllm": "M. A. Keya, S. Pillai, J. Yuan, K. Zeng, and L. Jiao, “WirelessSenseLLM: Zero-shot human activity "
             "understanding by bridging wireless signals and human language,” arXiv:2605.14070, 2026.",
    "wichat": "H. Zhang, Y. Ren, H. Yuan, J. Zhang, and Y. Shen, “Wi-Chat: Large language model powered Wi-Fi "
              "sensing,” arXiv:2502.12421, 2025.",
    "llm4cp": "B. Liu, X. Liu, S. Gao, X. Cheng, and L. Yang, “LLM4CP: Adapting large language models for channel "
              "prediction,” J. Commun. Inf. Netw., vol. 9, no. 2, pp. 113–125, 2024.",
    "shi_edge": "W. Shi, J. Cao, Q. Zhang, Y. Li, and L. Xu, “Edge computing: Vision and challenges,” IEEE Internet "
                "Things J., vol. 3, no. 5, pp. 637–646, 2016.",
    "qwen": "Qwen Team, “Qwen2.5 technical report,” arXiv:2412.15115, 2024.",
    "vllm": "W. Kwon et al., “Efficient memory management for large language model serving with PagedAttention,” in "
            "Proc. ACM SOSP, 2023.",
    "wilson": "E. B. Wilson, “Probable inference, the law of succession, and statistical inference,” J. Amer. Statist. "
              "Assoc., vol. 22, no. 158, pp. 209–212, 1927.",
    "dataset": "H. P. Sampatirao, “EdgeSense-LLM dataset: ESP32 Wi-Fi CSI recordings and live robot trials,” Zenodo, "
               "v1.0, 2026, doi: 10.5281/zenodo.24669078.",
    "preprint": "H. P. Sampatirao, “EdgeSense-LLM: Wi-Fi sensing and an edge LLM in a mobile-robot safety loop,” "
                "SSRN preprint, 2026, doi: 10.2139/ssrn.7769658.",
}
_order = []


def cite(text):
    """Replace {key} / {key1,key2} with IEEE numbers [n] / [n], [m], numbered by first appearance."""
    def num(m):
        out = []
        for k in m.group(1).split(","):
            k = k.strip()
            if k not in REFS:
                raise KeyError(f"unknown reference {k}")
            if k not in _order:
                _order.append(k)
            out.append(f"[{_order.index(k) + 1}]")
        return ", ".join(out)
    return re.sub(r"\{([a-z0-9_]+(?:\s*,\s*[a-z0-9_]+)*)\}", num, text)


# The journal's own Word template ("Colorized Format JSEN", from template-selector.ieee.org, saved as .docx) is the
# base: its page setup, styles, first-page header/footer, abstract box and unnumbered footnote are kept, and its
# sample body is replaced. The template is IEEE's file and stays out of the repository (paper/ieee_submission/).
TEMPLATE = os.environ.get("JSEN_TEMPLATE", os.path.join(HERE, "ieee_submission", "jsen_template.docx"))
doc = Document(TEMPLATE)
_body = doc.element.body
_kids = list(_body.iterchildren())
TITLE_P, AUTHORS_P, ABSTRACT_TBL, SEC1_END = _kids[0], _kids[1], _kids[2], _kids[4]
_fn_run = next(r for r in _kids[6].iter(qn("w:r")) if r.find(qn("w:footnoteReference")) is not None)
for el in _kids[5:]:
    if el.tag != qn("w:sectPr"):
        _body.remove(el)
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"


def _clear_runs(p):
    for el in list(p):
        if el.tag != qn("w:pPr"):
            p.remove(el)


def _run(p, text, italic=False, color=None):
    r = etree.SubElement(p, qn("w:r"))
    rpr = etree.SubElement(r, qn("w:rPr"))
    if italic:
        etree.SubElement(rpr, qn("w:i"))
    if color:
        etree.SubElement(rpr, qn("w:color")).set(qn("w:val"), color)
    t = etree.SubElement(r, qn("w:t"))
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return r


def omath(latex):
    """LaTeX -> native Word math element (m:oMath)."""
    omml = MML2OMML(etree.fromstring(latex2mathml.converter.convert(latex))).getroot()
    om = etree.fromstring(etree.tostring(omml))
    # MathML gives a sum operator with an empty body followed by the summand; move the summand into the body
    for nary in om.iter(qn("m:nary")):
        body = nary.find(qn("m:e"))
        if body is not None and len(body) == 0:
            for sib in list(nary.itersiblings()):
                body.append(sib)
    return om


def add_runs(p, text, bold=False, italic=False, size=None, small_caps=False):
    """Plain text with {citations} and $inline math$; segments in [[...]] are PENDING items (yellow)."""
    for n, seg in enumerate(text.split("$")):
        if n % 2:
            p._p.append(omath(seg))
            continue
        parts = cite(seg).split("[[")
        for i, part in enumerate(parts):
            chunks = [(part, False)] if i == 0 else (lambda a, b: [(a, True), (b, False)])(*part.split("]]", 1))
            for t, pending in chunks:
                if not t:
                    continue
                r = p.add_run(t)
                r.bold, r.italic = bold, italic
                r.font.small_caps = small_caps
                if size:
                    r.font.size = Pt(size)
                if pending:
                    r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return p


def para(text="", align=None, indent=True, size=None, bold=False, italic=False,
         before=None, after=None, keep=False, style=None):
    """Body paragraph in the template's styles: PARA_Indent (first-line indent) or PARA (no indent)."""
    p = doc.add_paragraph(style=style or ("PARA_Indent" if indent else "PARA"))
    add_runs(p, text, bold=bold, italic=italic, size=size)
    if align is not None:
        p.alignment = align
    f = p.paragraph_format
    if before is not None:
        f.space_before = Pt(before)
    if after is not None:
        f.space_after = Pt(after)
    if keep:
        f.keep_with_next = True
    return p


_eq = {"n": 0}


def equation(latex):
    """Numbered display equation: a borderless 1x2 table, display math centred left, (n) at the right."""
    _eq["n"] += 1
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, w in zip(t.rows[0].cells, (COLW - 0.45, 0.45)):
        c.width = Inches(w)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    left, right = (c.paragraphs[0] for c in t.rows[0].cells)
    left.alignment = WD_ALIGN_PARAGRAPH.CENTER
    mp = etree.SubElement(left._p, qn("m:oMathPara"))
    mp.append(omath(latex))
    right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    right.add_run(f"({_eq['n']})")
    for q in (left, right):
        q.paragraph_format.space_before = q.paragraph_format.space_after = Pt(2)
    return _eq["n"]


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
_h = {"n": 0, "m": 0}


def h1(t, numbered=True, style=None):
    """Template heading: 'Heading 1' numbers itself (I., II., ...); unnumbered heads use 'Reference Head'."""
    p = doc.add_paragraph(style=style or ("Heading 1" if numbered else "Reference Head"))
    add_runs(p, t)
    if numbered:
        _h["n"] += 1
        _h["m"] = 0
    return p


def h2(t):
    """Template subheading: 'Heading 2' numbers itself (A., B., ...)."""
    _h["m"] += 1
    add_runs(doc.add_paragraph(style="Heading 2"), t)


def dropcap_para(text):
    """First paragraph of the paper as in the template: two-line drop cap, rest of the first word in small caps."""
    cap = copy.deepcopy(_kids[7])  # the template's drop-cap frame paragraph
    cap.find(qn("w:r")).find(qn("w:t")).text = text[0]
    _body.find(qn("w:sectPr")).addprevious(cap)
    first, rest = text[1:].split(" ", 1)
    p = doc.add_paragraph(style="PARA")
    p.add_run(first.upper()).font.small_caps = True
    add_runs(p, " " + rest)
    return p


_fig = {"n": 0}


def figure(name, caption, width=COLW):
    _fig["n"] += 1
    path = os.path.join(FIG, name)
    doc.add_picture(path, width=Inches(width))
    pic = doc.paragraphs[-1]
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.space_before = Pt(6)
    pic.paragraph_format.keep_with_next = True
    pic.paragraph_format.first_line_indent = Inches(0)
    p = para(style="Figure Caption", after=8)
    add_runs(p, f"Fig. {_fig['n']}. ")
    add_runs(p, caption)
    return pic, p


def wide_float(fig):
    """Put a page-wide figure (picture + caption) in a floating 1x1 table at the top of the page, as IEEE places
    figures that span both columns; it is anchored to the next paragraph."""
    t = doc.add_table(rows=1, cols=1)
    cell = t.rows[0].cells[0]
    cell.width = Inches(7.2)
    cell._tc.remove(cell.paragraphs[0]._p)
    for p in fig:
        cell._tc.append(p._p)
    tblPr = t._tbl.tblPr
    pp = OxmlElement("w:tblpPr")
    for k, v in (("leftFromText", "0"), ("rightFromText", "0"), ("topFromText", "0"), ("bottomFromText", "240"),
                 ("vertAnchor", "margin"), ("horzAnchor", "margin"), ("tblpXSpec", "center"), ("tblpYSpec", "top")):
        pp.set(qn("w:" + k), v)
    sty = tblPr.find(qn("w:tblStyle"))
    tblPr.insert(0 if sty is None else 1, pp)  # schema order: tblStyle, tblpPr, tblOverlap, ...
    ov = OxmlElement("w:tblOverlap")
    ov.set(qn("w:val"), "never")
    pp.addnext(ov)
    # exactly the text width (12240 - 2 x 936 twips), no cell margins, so no text squeezes in beside it
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW")
        tblPr.append(tw)
    tw.set(qn("w:w"), "10368")
    tw.set(qn("w:type"), "dxa")
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        m = OxmlElement("w:" + side)
        m.set(qn("w:w"), "0")
        m.set(qn("w:type"), "dxa")
        mar.append(m)
    look = tblPr.find(qn("w:tblLook"))
    for el in (lay, mar):
        if look is not None:
            look.addprevious(el)
        else:
            tblPr.append(el)
    t._tbl.tblGrid.find(qn("w:gridCol")).set(qn("w:w"), "10368")


_tab = {"n": 0}


def table(header, rows, caption, widths, size=7.5):
    _tab["n"] += 1
    for line, small in ((f"TABLE {ROMAN[_tab['n'] - 1]}", False), (caption, True)):
        para(line, style="Table Title", keep=True, before=0 if small else 6, after=3 if small else 0)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate([header] + rows):
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.width = Inches(widths[j])
            c.text = ""
            cp = c.paragraphs[0]
            add_runs(cp, str(val), bold=(i == 0), size=size)
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.keep_with_next = i < len(rows)
        trPr = t.rows[i]._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))  # a row never breaks across pages
    para(indent=False, after=6)


# ======================================================================== title block (template frames, one column)
_clear_runs(TITLE_P)
_run(TITLE_P, TITLE)
_clear_runs(AUTHORS_P)
_afr = AUTHORS_P.find(qn("w:pPr")).find(qn("w:framePr"))  # same frame as the title, so the name sits centred below it
for _a in list(_afr.attrib):
    del _afr.attrib[_a]
_afr.set(qn("w:w"), "10080")
_afr.set(qn("w:wrap"), "notBeside")
_run(AUTHORS_P, "Hari Prasad Sampatirao")
for bm in _kids[3].findall(qn("w:bookmarkStart")):
    _kids[3].remove(bm)

# Abstract box: the template's shaded cell holds the abstract, the floating graphical abstract, and the index terms
_cell_ps = ABSTRACT_TBL.findall(qn("w:tr"))[1].find(qn("w:tc")).findall(qn("w:p"))
_abs_p, _idx_p = _cell_ps[0], _cell_ps[-1]
_abs_runs = _abs_p.findall(qn("w:r"))
for el in list(_abs_p):
    if el.tag not in (qn("w:pPr"),) and el not in _abs_runs[:3]:
        _abs_p.remove(el)
ABSTRACT = ("Wi-Fi channel state information (CSI) and received signal strength (RSSI) can reveal nearby people without cameras on very cheap receivers, but the signal depends strongly on antenna placement and on anything that moves, including the receiver itself. We study this sensing problem on a mobile robot and test whether an edge large language model (LLM) improves the resulting safety decisions. In the EdgeSense-LLM prototype, two ESP32 boards stream CSI to an edge server, where a threshold rule or a locally hosted 7B LLM returns GO, SLOW or PAUSE to the robot about ten times per second (40–55 ms network round trip; 0.5–0.9 s and about 16 J of GPU energy per LLM decision). With fixed boards, a tuned threshold detected motion as well as the LLM with fewer false alarms (2.6% vs 11.3%), and telling a person crossing the link from one walking nearby was near chance for every method. With the receiver on the robot, receiver height decided whether a person was visible at all, and the robot's own motion masked the person for every method, including local and cloud LLMs told the drive state (best 56% balanced accuracy while moving, against 76% for RSSI variation while stopped). A stop-and-sense policy built on these results detected 9 of 10 approaching persons in 20 live trials (95% CI 60–98%), 3–5 s after arrival, without false stops while driving undisturbed.")
_run(_abs_p, ABSTRACT)
GA = os.path.join(FIG, "graphical_abstract.png")
_ga_rid, _ga_img = doc.part.get_or_add_image(GA)
_shape = next(_abs_p.iter("{urn:schemas-microsoft-com:vml}shape"))
_shape.find("{urn:schemas-microsoft-com:vml}imagedata").set(qn("r:id"), _ga_rid)
_ga_w = 219.95
_shape.set("style", re.sub(r"height:[0-9.]+pt", f"height:{_ga_w * _ga_img.px_height / _ga_img.px_width:.2f}pt",
                           _shape.get("style")))
_idx_runs = _idx_p.findall(qn("w:r"))
for el in list(_idx_p):
    if el.tag != qn("w:pPr") and el not in _idx_runs[:2]:
        _idx_p.remove(el)
_run(_idx_p, "Channel state information (CSI), device-free sensing, edge computing, ESP32, large language models (LLMs), mobile robots, received signal strength (RSSI), Wi-Fi sensing.")

# Unnumbered first-page footnote (template's footnote 1): submission date, funding, affiliation
_fn_part = next(r.target_part for r in doc.part.rels.values() if r.reltype.endswith("/footnotes"))
_fn = etree.fromstring(_fn_part.blob)
_note = next(f for f in _fn.findall(qn("w:footnote")) if f.get(qn("w:id")) == "1")
_fn_ps = _note.findall(qn("w:p"))
for q in _fn_ps[1:]:
    _note.remove(q)
_keep = [r for r in _fn_ps[0].findall(qn("w:r")) if r.find(qn("w:footnoteRef")) is not None
         or r.find(qn("w:sym")) is not None][:1]
for el in list(_fn_ps[0]):
    if el.tag != qn("w:pPr") and el not in _keep:
        _fn_ps[0].remove(el)
_run(_fn_ps[0], "Manuscript submitted for review on December 10, 2026. This research received no external funding.")
_p2 = etree.fromstring(etree.tostring(_fn_ps[0]))
_clear_runs(_p2)
_run(_p2, "H. P. Sampatirao is with Walsh College, Troy, MI 48083 USA (e-mail: hsampati@academic.walshcollege.edu).")
_note.append(_p2)
_fn_part._blob = etree.tostring(_fn, xml_declaration=True, encoding="UTF-8", standalone=True)

_f1 = figure("fig_architecture.png", "EdgeSense-LLM architecture. Board T, fixed in the room, sends Wi-Fi packets to board "
       "R on the robot, which measures CSI per packet and streams it with its ultrasonic range over UDP to the edge "
       "server; the threshold or LLM policy returns GO, SLOW or PAUSE about 9.5 times per second. Board R drives the "
       "L298N and reads the HC-SR04; the L298N's 5 V regulator powers board R and the sensor from two 18650 cells.",
       width=6.4)
# Fig. 1 spans both columns: a floating table at the top of a page, anchored before Section III-B (wide_float)

# ======================================================================== I
_hp = h1("Introduction")
_hp._p.insert(1, _fn_run)
dropcap_para("Robots that share homes and workplaces with people need to know when someone is nearby. Cameras do this well "
     "but raise privacy concerns and fail in the dark, and radar or lidar add cost. Wi-Fi channel state information "
     "(CSI), the per-subcarrier amplitude and phase that a receiver estimates for every packet, changes when people "
     "move and is available on receivers that cost a few dollars, such as the ESP32. Most CSI sensing work keeps the "
     "transmitter and receiver fixed; on a robot the receiver moves, and its own motion changes the channel. At the "
     "same time, large language models (LLMs) now run on compact edge servers and are attractive as a flexible "
     "reasoning layer that turns sensor summaries into actions without task-specific training.")
para("We ask two questions on commodity hardware in a real home: what does a low-cost CSI receiver on a moving robot "
     "actually sense, and does an edge LLM in the loop make the robot's decisions safer than a simple rule? We built "
     "the complete loop and measured it end to end. Our contributions are:")
for i, it in enumerate([
    "EdgeSense-LLM, an open closed-loop prototype: ESP32 CSI streamed over UDP to an edge server, threshold and "
    "structured-output LLM policies, and three safety layers that do not depend on the policy (Section III).",
    "A held-out evaluation with fixed boards: a tuned threshold matches the LLM on motion detection with fewer false "
    "alarms, and separating a crossing from a nearby walk is near chance for every model, so the limit is the signal, "
    "not the model (Sections V-B, V-C).",
    "Measurements of ego-motion on a low-cost moving CSI receiver: receiver height decides detectability, and the "
    "robot's own motion masks a nearby person for every method, including LLMs told the drive state (Section V-D).",
    "A stop-and-sense policy derived from these results and tested in 30 live closed-loop trials (Section V-E).",
], 1):
    para(f"{i}) {it}", indent=True)
para("All code, firmware, result files and recordings are openly available (see Data Availability).")

# ======================================================================== II
h1("Related Work")
h2("Device-Free Wi-Fi Sensing")
para("Device-free sensing began with RSSI changes caused by people who carry no device {youssef}. CSI resolves the "
     "channel per subcarrier and is far more informative than RSSI {yang_csi}; research tools exposed it on Intel "
     "{halperin} and Broadcom {nexmon} chipsets. With CSI, systems identify in-home activities {eeyes}, model how "
     "body speed shapes the signal {carm}, detect both moving and stationary people {deman}, and recognise gestures "
     "across environments {widar}; Ma et al. survey the field {ma_survey}, and IEEE 802.11bf now standardises WLAN "
     "sensing {bf}. ESP32-CSI-Tool {hernandez} and Wi-ESP {wiesp} brought CSI to ESP32 microcontrollers, and recent "
     "work studies learning methods on such embedded receivers {armenta}. The ESP32 has a single antenna and a noisier "
     "receiver than research cards. Almost all of these systems keep the transmitter and receiver fixed.")
h2("Wi-Fi Sensing and Robots")
para("Mobile robots usually detect people with cameras or lidar, for example by tracking legs in 2D laser scans "
     "{leigh}, and safety requirements for robots working near people are standardised {iso15066}. Wi-Fi enters "
     "robotics in several ways. WSR uses the robot's own motion to synthesise an antenna array and estimate the "
     "bearing of other robots {wsr}, and WiROS exposes Wi-Fi RSSI and CSI to ROS {wiros}. RoboFiSense {robofi}, a "
     "phase-aware follow-up {beyondamp} and the RoboMNIST dataset {robomnist} recognise what a robot arm is doing "
     "from fixed receivers, and a companion robot has been sent to people whose falls a fixed Wi-Fi system detected "
     "{chen_fall}. In these works the robot is sensed, or the sensing happens in fixed infrastructure. We place the "
     "receiver on a low-cost robot, measure what it senses about nearby people while the robot itself moves, and close "
     "a safety loop through it.")
h2("LLMs for Robots and Sensor Data")
para("LLMs plan robot tasks when grounded in robot skills {saycan} and write robot control code {cap}; LLM-controlled "
     "robots can also be manipulated into unsafe actions {robopair}, which motivates safety layers that do not depend on "
     "the model. LLMs have been asked to interpret raw sensor data {penetrative}, to recognise activities from IMU "
     "data without training {hargpt}, to understand human motion from wireless signals {wsllm}, to recognise "
     "activities from Wi-Fi signals with physics guidance in the prompt {wichat}, and to predict channels after "
     "fine-tuning {llm4cp}. These works use LLMs to recognise or predict; we put an LLM in a real-time control loop on "
     "the edge {shi_edge} and compare it with a simple rule. Our LLM policy runs Qwen2.5-7B-Instruct {qwen} on a vLLM "
     "server {vllm} with JSON-schema constrained output.")

# ======================================================================== III
h1("System Design")
h2("Hardware")
para("Board T, an ESP32 DevKit V1, transmits about 100 small Wi-Fi packets per second. Board R, a second ESP32, runs "
     "a soft access point for board T, measures CSI on every packet (2.4 GHz channel 2, 20 MHz, about 98 frames/s) "
     "and at the same time joins the home Wi-Fi network to reach the edge server. The robot (Fig. 2a) is a two-wheel "
     "kit car (L298N dual H-bridge, two DC motors, an HC-SR04 ultrasonic sensor at the front, two 18650 cells); board "
     "R replaces the kit's microcontroller, drives the L298N directly and reads the ultrasonic echo through a 1 kΩ / "
     "2 kΩ divider. The edge server is a compact NVIDIA GB10 workstation on the same LAN. Wiring guides are in "
     "the repository.")
figure("fig_setup_col.png", "(a) The robot: ultrasonic sensor at the front, L298N driver, breadboard with the echo "
       "divider, board R at the right edge, 18650 cells at the rear. (b) Test geometry of the moving-receiver "
       "recordings and live trials, top view, not to scale. Board T lay on the floor; its distance to the robot was "
       "varied between recordings.", width=3.1)
wide_float(_f1)
h2("Firmware and Safety Layers")
para("Board R forwards each CSI line with a sequence number and its microsecond timestamp over UDP (port 5005) and "
     "receives decisions on port 5006. A 10 Hz robot task reads the ultrasonic range, applies the motor command and "
     "reports range and drive state to the edge server as ground truth. Three safety layers are independent of the "
     "policy: the edge decision itself; a latched local obstacle stop (one reading below 40 cm stops the motors, which "
     "restart only after five consecutive readings beyond 55 cm, because single spurious long echoes from angled walls "
     "otherwise released the stop); and an edge-silent fail-safe that stops the motors when no decision arrives for 1 s.")
h2("Edge Features and Policies")
para("Let $H_{n,k}$ be the complex CSI of frame $n$ on subcarrier $k$, over the $K$ subcarriers that are not null. Because "
     "the ESP32 changes its receiver gain from frame to frame, each frame is normalised by its mean amplitude:")
equation(r"a_{n,k}=\frac{|H_{n,k}|}{\frac{1}{K}\sum_{j=1}^{K}|H_{n,j}|}.")
para("Over a window $W$ of 1 s, using only frames of the most frequent type (beacon and data frames arrive at different "
     "gains), the motion score is the mean per-subcarrier standard deviation in percent,", indent=False)
equation(r"M=\frac{100}{K}\sum_{k=1}^{K}\sigma_{n\in W}\left(a_{n,k}\right),")
para("and the RSSI feature is the standard deviation of the received signal strength $r_n$ of board T's frames, in dB, "
     "with a floor that avoids dividing by zero:", indent=False)
equation(r"S=\mathrm{max}\left(\sigma_{n\in W}\left(r_n\right),\,0.1\right).")
para("Each feature is divided by an idle level ($M_0$ or $S_0$), the median of the feature over windows in which nothing moved "
     "(during live operation, the recent windows below the clear ratio; in the offline studies, an unscored "
     "calibration phase):", indent=False)
equation(r"\rho_M=\frac{M}{M_0}")
para("and likewise $\\rho_S=S/S_0$. Every 0.1 s the threshold policy updates its decision $d_t$ from the motion ratio: it switches to PAUSE when "
     "$\\rho_{M}>k_p$ and returns to GO once $\\rho_{M}<k_c$ has held for $T_h$; otherwise it keeps $d_{t-1}$. "
     "We use $k_p=1.5$, $k_c=1.3$ and $T_h=1$ s, tuned on development data. The LLM policy sends a short text "
     "summary of the recent ratios to the model about once per second and constrains the answer to a JSON object with "
     "an action field. The stop-and-sense policy (Section V-E) uses the RSSI feature measured only while the robot is "
     "stopped and reports a person when", indent=False)
equation(r"\frac{S_{\mathrm{sense}}}{S_{\mathrm{cal}}}>k,")
para("with $k=1.41$, where $S_{\\mathrm{sense}}$ is measured over one 1 s sensing stop and $S_{\\mathrm{cal}}$ is the median over an "
     "8 s stationary calibration at start-up.", indent=False)

# ======================================================================== IV
h1("Methodology")
para("All data were recorded in one home with one person (the author). A recording tool guides the person through a "
     "fixed protocol with audible beeps and inserts phase marks into the edge server's log, so labels and CSI share "
     "one clock. Phases last 10–40 s; the first seconds of each phase and the transitions are not scored. For "
     "every task we tuned on development recordings only, froze the configuration, and ran it once on held-out test "
     "recordings. In the moving-receiver study the recorder also scripts the robot (stopped, or shuttling forward and "
     "backward for 2.5 s each), so the drive state is known and independent of the policy. Window features (1 s "
     "windows every 0.5 s) are the amplitude motion score (2) and the RSSI feature (3); idle levels are learned per "
     "session in an unscored calibration phase. We report the share of windows labelled PAUSE per condition and "
     "balanced accuracy, the mean of the detection rate and the true-negative rate.")
para("Overlapping windows within one phase are strongly correlated, so window rates are reported as descriptive "
     "values without intervals. For counts of separate units (test blocks, trials and sensing checks) we give 95% "
     "Wilson score intervals {wilson} for $x$ successes in $n$ units, with $\\hat{p}=x/n$ and $z=1.96$:")
equation(r"\frac{\hat{p}+\frac{z^2}{2n}\pm z\sqrt{\frac{\hat{p}(1-\hat{p})}{n}+\frac{z^2}{4n^2}}}{1+\frac{z^2}{n}}.")
para("Sensing checks within one live run are not fully independent, so intervals for checks are optimistic.",
     indent=False)

# ======================================================================== V
h1("Results")
h2("Loop Latency, Throughput and Power")
table(["Measurement", "Result"], [
    ["CSI frame rate (TX/RX pair)", "~98 frames/s; 90–100 while driving"],
    ["CSI over Wi-Fi to the edge", "0% loss in bench tests"],
    ["Decision rate at the robot", "~9.5 per second"],
    ["Network round trip (CSI capture to decision)", "mean 40–55 ms, min ~10, max 83–201 ms"],
    ["LLM decision, Qwen2.5-7B, action only", "p50 536 ms, p95 614 ms"],
    ["LLM decision with a short reason", "~2–2.8 s"],
    ["LLM decision, 5-line ego-motion prompt", "p50 901 ms"],
    ["Edge GPU power, idle / LLM at 1 decision/s", "11.1 W / 26.8 W (+15.7 W, ~16 J per decision)"],
], "Loop latency, throughput and edge GPU power", [1.75, 1.75])
para("The network adds tens of milliseconds; an LLM decision adds half a second or more and about 16 J of GPU energy, "
     "while the threshold and stop-and-sense rules add no measurable GPU load.")
h2("Fixed Boards: Motion Detection")
table(["Held-out test (2 recordings)", "Threshold 1.5× / 1 s", "LLM 7B, rules prompt"], [
    ["False alarms, room still", "2.6%", "11.3%"],
    ["Motion windows detected", "50.3%", "54.6%"],
    ["Walking phases caught", "4 of 6", "6 of 6"],
], "Motion detection with fixed boards (6 ft apart, 2 ft high)", [1.5, 1.0, 1.0])
para("Both policies were tuned on a separate development recording and run once on the test recordings. Prompt "
     "design mattered as much as model choice: on development data the same model went from 40.7% to 10.6–15.4% "
     "idle false alarms across three prompts, and telling the model its previous action made it oscillate.")
h2("Fixed Boards: Crossing the Link or Walking Nearby")
table(["Approach (24 test blocks, positions varied)", "Accuracy"], [
    ["Rule: RSSI std ≥ 1.75 dB", "58%"],
    ["Qwen2.5-7B plain / physics hint / few-shot", "54% / 54% / 58%"],
    ["Gemini 3.5 Flash-Lite (cloud), same prompts", "58% / 54% / 54%"],
], "Crossing the transmitter–receiver line versus walking nearby", [2.5, 1.0])
para("Crossing the line produces deep RSSI dips (8–17 dB) and is recognised when it happens in the middle of the "
     "link, but crossings close to a board look like nearby walking and vice versa. With varied positions every method "
     "is near chance: the best score, 14 of 24 blocks (58%), has a 95% interval of 39–76%, which includes 50%. The "
     "information is not in the signal at this geometry. CSI phase, sanitised as in {beyondamp}, did not help on the "
     "single-antenna ESP32 (window AUC 0.55–0.58 against 0.89 for RSSI variation), and a cloud model with the same "
     "frozen prompts did no better than the 7B model or the rule.")
h2("Moving Receiver: Geometry and Ego-Motion")
para("We next mounted board R on the robot, about 4 in above the floor. A check with the robot parked (Fig. 3) showed "
     "that a person walking around it was invisible with board T at 2.5 ft, clearly visible with board R raised "
     "to 2 ft, and visible in RSSI variation with both boards on the floor. The main study used both boards on the "
     "floor (Fig. 2b): four 5-minute recordings at different robot positions and headings, two for tuning and two "
     "held out.")
figure("fig_geometry_col.png", "Signal while a person crosses between the robot and board T or walks around the "
       "robot, relative to the person standing still, for three board placements (robot parked).")
figure("fig_timeline_f2_col.png", "One recording: RSSI variation over time with the person near the robot and the "
       "robot driving. The robot's own motion raises RSSI variation more than the person does; shaded spans mark the "
       "person walking.")
table(["Policy", "idle stop", "idle move", "walk stop", "walk move", "bal. stop", "bal. move"], [
    ["Amplitude, one idle level", "77", "100", "82", "100", "52", "50"],
    ["Amplitude, idle per drive state", "77", "4", "82", "12", "52", "54"],
    ["RSSI std, one idle level", "17", "99", "69", "99", "76", "50"],
    ["RSSI std, idle per drive state", "17", "46", "69", "49", "76", "51"],
    ["Logistic regression", "0", "21", "38", "26", "69", "52"],
    ["LLM 7B", "98", "100", "100", "100", "51", "50"],
    ["LLM 7B told the drive state", "91", "59", "93", "73", "51", "57"],
    ["Gemini (cloud)", "35", "100", "84", "98", "75", "49"],
    ["Gemini told the drive state", "58", "18", "85", "30", "63", "56"],
], "Held-out moving-receiver results: windows labelled PAUSE (%) per condition and balanced accuracy (%) with the "
   "robot stopped and moving", [1.28, 0.37, 0.37, 0.37, 0.37, 0.37, 0.37], size=7)
figure("fig_ego_results_col.png", "Held-out balanced accuracy with the robot stopped and moving. Only RSSI-based "
       "methods and the cloud LLM rise clearly above chance, and only while the robot is stopped.")
para("Normalising by an idle level learned per drive state removes most false alarms caused by the robot's own "
     "motion (amplitude: 100% to 4%), but no feature, classifier or prompt recovers the person while the robot drives "
     "(Table IV, Fig. 5). With the robot stopped, RSSI variation detects the person in 69% of windows at 17% false "
     "alarms. The cloud model (p50 0.72 s per decision, same prompts) did better than the local 7B model with the robot "
     "stopped (75%, close to the RSSI rule), and told the drive state it reached the highest moving-robot score of any "
     "method (56%), still close to chance and at the cost of stopped-robot accuracy (63%).")
h2("Live Closed-Loop Trials: Stop-and-Sense")
para("Stop-and-sense drives for 2 s, stops, waits 1 s for the platform to settle, applies (5) to 1 s of RSSI, and "
     "continues only if the ratio is below the frozen threshold; otherwise it pauses and re-checks every second. Each "
     "trial lasts 40 s: the robot starts about 10 ft from a wall and drives toward it, with board T on the floor "
     "(Fig. 2b). In person trials a beep at a random time sends the person to walk around the robot within about "
     "3 ft for 8 s. Round 1 compared the threshold rule with stop-and-sense (5 empty and 5 person runs each, "
     "interleaved); its stop-and-sense runs used a wall guard that parked the robot on any single ultrasonic reading "
     "below 50 cm, so the robot barely drove. After fixing the guard (three consecutive readings) round 2 added 10 "
     "stop-and-sense runs (5 empty, 5 person).")
table(["", "Threshold", "Stop-and-sense, round 1", "Stop-and-sense, round 2"], [
    ["Person detected", "5 of 5", "4 of 5", "5 of 5"],
    ["Arrival to detection", "2.6–5.8 s", "next sensing stop", "2.8–5.2 s (median 5.0)"],
    ["Empty runs: false stops", "0 after start-up", "28 of 70 checks (40%)", "8 of 60 checks (13%)"],
    ["... robot undisturbed", "–", "16 of 53 (30%)", "0 of 46 (0%)"],
    ["Reaches the wall", "~6–9 s", "rarely", "19–25 s"],
], "Live closed-loop trials (40 s each; a check is one 1 s sensing stop)", [0.95, 0.75, 0.9, 0.9], size=7)
para("Both policies detected nearly every approaching person, in different ways. The threshold robot reached the wall "
     "within about 6–9 s, so the person usually arrived while it was already parked: it was effectively sensing "
     "while stopped. Stop-and-sense detected the person at the next sensing stop, 3–5 s after arrival, and stayed "
     "paused while the person was near, at the cost of reaching the wall about three times later. Over both rounds it "
     "detected 9 of 10 persons (95% interval 60–98%). Its false stops came from the robot itself: rubbing against the "
     "wall in round 1 (12 of 17 checks positive) and spinning its wheels on a rug in round 2 (8 of 14) shook the "
     "receiver and looked like a nearby person, the ego-motion problem of Section V-D in another form. Undisturbed, it "
     "made no false stops in 46 checks (95% interval 0–8%), against 8 of 60 (7–24%) over all of round 2 and 28 of 70 "
     "(29–52%) in round 1. Pauses up to about 10 s after the person left were common while the person walked back "
     "past the robot, and the single 8 s calibration varied between runs (idle level 0.5–1.1 dB). With 5 runs per "
     "condition and round, these intervals stay wide.")

# ======================================================================== VI
h1("Discussion")
h2("What Limits Detection")
para("In every task the deciding factor was the physics of the measurement: receiver height, placement and whether "
     "the receiver was moving. Model size and prompting changed results at the margin, while a one-line rule on the "
     "right feature matched or beat the LLM and decided in microseconds instead of 0.5–0.9 s. The LLM's practical "
     "value in this loop is flexibility and explanation rather than accuracy; when the signal does not contain the "
     "answer, no model recovers it. For Wi-Fi sensing on robots this suggests: mount the receiver about 2 ft high or "
     "keep both boards at the same height; sense while stopped; prefer RSSI variation to the amplitude score near the "
     "floor; and keep safety layers that do not depend on the policy.")
h2("Limitations")
para("One home, one person (the author) and one robot, with 2–4 recordings per study, so confidence intervals are "
     "wide (24 test blocks: ±1 block is ±4%; 10 person trials: 60–98% for 9 detections). The ESP32 has a single "
     "antenna; results may differ on multi-antenna research cards. The 7B LLM ran on a shared server, and the cloud "
     "baseline is one small, fast model with one run per prompt. The ultrasonic sensor misses low obstacles and drops; "
     "on a second day its echoes from a wall about 12 ft away were unreliable (at times only 25–30% returned), the "
     "latched stop could not release, and three live runs were repeated after the robot did not move. Edge power is "
     "the GPU power reported by the driver, not wall power.")

# ======================================================================== VII
h1("Conclusion")
para("A complete camera-free safety loop can be built from commodity ESP32 boards, a toy robot and an edge server, "
     "with tens of milliseconds of network latency. Our measurements argue for caution about placing an LLM at its "
     "center: with fixed boards a tuned rule matched it with fewer false alarms, and with a moving receiver the robot's "
     "own motion hid nearby people from every method. Sensing while stopped, with a suitable receiver height, made "
     "detection possible: a stop-and-sense robot found 9 of 10 approaching people in live trials, and its remaining "
     "errors came from its own bumps and wheel spin. The next step is to detect those disturbances on the robot, from "
     "motor current or an IMU, and skip the affected sensing stops.")

h1("Data Availability", numbered=False)
para("The CSI recordings, robot range logs and live-trial decision logs are openly available on Zenodo (CC BY 4.0) "
     "{dataset}; code, firmware, frozen configurations and result files are at "
     "github.com/hari-sampatirao/edgesense-llm. All reported numbers are from real measurements; no data were "
     "fabricated or simulated. A preprint of this work is available on SSRN {preprint}.")
h1("Acknowledgment", numbered=False)
para("AI-use disclosure: Claude (Anthropic), an AI assistant, was used to draft portions of the manuscript text in "
     "all sections, used in the analysis code behind the results in Section V, the firmware changes described in "
     "Section III, and the scripts that plot Figs. 2–5 and the graphical abstract from the measured data. The author "
     "designed the study, carried out all experiments, verified all results, and takes full responsibility for the "
     "content.")

# ======================================================================== references, in order of first citation
h1("References", numbered=False)
unused = [k for k in REFS if k not in _order]
if unused:
    raise SystemExit(f"references never cited: {unused}")
for k in _order:
    add_runs(doc.add_paragraph(style="References"), REFS[k])  # the style numbers them [1], [2], ...

# ======================================================================== author biography (template format, no photo)
BIO = (" is with Walsh College, Troy, MI, USA. His research interests include Wi-Fi sensing, edge AI, large "
       "language models and robotics.")
p = para(style="Figure Caption", before=12)
r = p.add_run("Hari Prasad Sampatirao")
r.bold, r.font.name = True, "Helvetica"
r.font.color.rgb = RGBColor(0x00, 0x43, 0x93)
add_runs(p, BIO)
for r in p.runs[1:]:
    r.font.name = "Helvetica"


# ======================================================================== running heads (the template's are static text)
def _page_field(p):
    for typ, txt in (("begin", None), (None, " PAGE "), ("separate", None), (None, "1"), ("end", None)):
        r = etree.SubElement(p, qn("w:r"))
        if typ:
            etree.SubElement(r, qn("w:fldChar")).set(qn("w:fldCharType"), typ)
        elif txt == " PAGE ":
            t = etree.SubElement(r, qn("w:instrText"))
            t.text = txt
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        else:
            etree.SubElement(r, qn("w:t")).text = txt


def _running_head(hdr, model_xml, odd):
    """Copy the template's running-head paragraph (style, green rule, tab stop) and set our text + a PAGE field."""
    model = etree.fromstring(model_xml).find(qn("w:p"))
    for el in list(hdr._element):
        hdr._element.remove(el)
    p = copy.deepcopy(model)
    _clear_runs(p)
    if odd:
        _run(p, "Sampatirao: " + TITLE)
        etree.SubElement(etree.SubElement(p, qn("w:r")), qn("w:tab"))
        _page_field(p)
    else:
        _page_field(p)
        etree.SubElement(etree.SubElement(p, qn("w:r")), qn("w:tab"))
        _run(p, "IEEE SENSORS JOURNAL, VOL. XX, NO. XX, MONTH X, XXXX")
    hdr._element.append(p)


_hdr_xml = {r.target_part.partname.split("/")[-1]: r.target_part.blob for r in doc.part.rels.values()
            if r.reltype.endswith("/header")}
doc.settings.odd_and_even_pages_header_footer = True
_last = doc.sections[-1]
_running_head(_last.header, _hdr_xml["header3.xml"], odd=True)
_last.even_page_header.is_linked_to_previous = False
_running_head(_last.even_page_header, _hdr_xml["header2.xml"], odd=False)
_last.even_page_footer.is_linked_to_previous = False
for p in _last.even_page_footer.paragraphs:
    for r in p.runs:
        r.text = ""

# Drop template leftovers (sample photos, OLE object, unused headers/footers, links) that nothing references any
# more; they made the file ~2 MB and slowed the journal portal's Word-to-PDF conversion.
_xml = etree.tostring(doc.element).decode()
_DROP = ("/image", "/header", "/footer", "/oleObject", "/hyperlink", "/package")
for _rid, _rel in list(doc.part.rels.items()):
    if _rel.reltype.endswith(_DROP) and f'"{_rid}"' not in _xml:
        del doc.part.rels[_rid]

# The template's header logo is a 640 KB photo for a 1.3 in wide mark; re-save it at 600 px.
from io import BytesIO
from PIL import Image
for _rel in doc.sections[0].header.part.rels.values():
    _ip = _rel.target_part if _rel.reltype.endswith("/image") else None
    if _ip is not None and len(_ip.blob) > 200_000:
        _im = Image.open(BytesIO(_ip.blob)).convert("RGB")
        _im.thumbnail((600, 600))
        _buf = BytesIO()
        _im.save(_buf, "JPEG", quality=90)
        _ip._blob = _buf.getvalue()

doc.core_properties.author = "Hari Prasad Sampatirao"
doc.core_properties.title = TITLE
doc.save(OUT)
print("wrote", OUT, "|", len(_order), "references,", _eq["n"], "equations,", _fig["n"], "figures,", _tab["n"], "tables")
