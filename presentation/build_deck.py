"""Builds the Mock 2 deck on top of the college template (DY Template2.pptx).

Numbers come from the evaluation run files in ../paper/data; nothing is typed in by hand except text.
Run from presentation/:  python build_deck.py
"""

import copy
import json
import pathlib

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "paper" / "data"

MAROON = RGBColor(0x9F, 0x1C, 0x33)
INK = RGBColor(0x2B, 0x2B, 0x2B)
MUTE = RGBColor(0x6B, 0x6B, 0x6B)
TINT = RGBColor(0xF7, 0xEC, 0xEF)
LINE = RGBColor(0xDD, 0xCF, 0xD3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GOLD = RGBColor(0xC9, 0x96, 0x2B)
GREEN = RGBColor(0x2E, 0x7D, 0x4F)
GREEN_T = RGBColor(0xDD, 0xF0, 0xE4)
AMBER_T = RGBColor(0xFB, 0xEE, 0xC9)
RED_T = RGBColor(0xF6, 0xD9, 0xDE)
GRAY_BAR = RGBColor(0xA8, 0xA8, 0xA8)
FONT = "Calibri"

# ------------------------------------------------------------------ real numbers
TOTAL = {"citation-integrity": 6, "citation-cascade-trace": 9, "cite-misuse": 9, "paper-search": 11, "hallucination-trap": 5,
         "scoop-collision": 6, "reviewer-response": 5, "camera-ready-revision": 11, "paper-review": 1, "contribution-triviality": 5}


def load(run):
    return {(r["agent"], r["task"]): r for r in json.load(open(DATA / f"{run}.json"))}


RUNS = {r: load(r) for r in ("full2", "full3", "full4", "full5")}


def tally(run, agent):
    tasks = tests = 0
    for t, n in TOTAL.items():
        r = RUNS[run][(agent, t)]
        p = 0 if r.get("error") else r["passed"]
        tests += p
        tasks += p == n
    return tasks, tests


R_TASKS = [tally(r, "rezno")[0] for r in RUNS]
R_TESTS = [tally(r, "rezno")[1] for r in RUNS]
BARE = tally("full5", "bare")
assert R_TASKS == [3, 5, 4, 6] and R_TESTS == [40, 46, 47, 55] and BARE == (5, 43), (R_TASKS, R_TESTS, BARE)
PS = []  # paper-search checks passed (of 11), in the order the fixes were made
for run in ("full2", "full3", "full4"):
    r = RUNS[run][("rezno", "paper-search")]
    PS.append(None if r.get("error") else r["passed"])
for run in ("ps_tune2", "ps_tune3", "ps_digest1", "ps_digest2", "ps_digest3"):
    PS.append(json.load(open(DATA / f"{run}.json"))[0]["passed"])
PS.append(RUNS["full5"][("rezno", "paper-search")]["passed"])
assert PS == [None, 0, 3, 5, 4, 9, 7, 9, 11], PS

# ------------------------------------------------------------------ helpers
prs = Presentation(str(HERE / "template.pptx"))
CONTENT_LAYOUT = prs.slides[1].slide_layout
SLDNUM = copy.deepcopy([s for s in prs.slides[2].shapes if s.is_placeholder and s.placeholder_format.type == 13][0]._element)
THANKS = prs.slides[3]
TITLE_SLIDE = prs.slides[0]
from pptx.opc.packuri import PackURI  # noqa: E402

THANKS.part.partname = PackURI('/ppt/slides/slide99.xml')


def drop_slide(slide):
    lst = prs.slides._sldIdLst
    for sid in list(lst):
        if prs.part.related_part(sid.rId) is slide.part:
            prs.part.drop_rel(sid.rId)
            lst.remove(sid)


def tf_set(tf, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, space_after=4, line=None):
    """paras: list of str | (str, dict) | list of runs [(text, dict)...]; dict keys: size,color,bold,italic,bullet"""
    tf.word_wrap = True
    first = True
    for p_spec in paras:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        opts = {}
        if isinstance(p_spec, tuple):
            runs, opts = [(p_spec[0], {})], p_spec[1]
        elif isinstance(p_spec, str):
            runs = [(p_spec, {})]
        else:
            runs = p_spec
        p.alignment = opts.get("align", align)
        p.space_after = Pt(opts.get("space_after", space_after))
        if line:
            p.line_spacing = line
        if opts.get("bullet"):
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(0.22))))
            pPr.set("indent", str(-int(Inches(0.22))))
            for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
                for el in pPr.findall(qn(tag)):
                    pPr.remove(el)
            bc = etree.SubElement(pPr, qn("a:buClr"))
            clr = etree.SubElement(bc, qn("a:srgbClr"))
            clr.set("val", "9F1C33")
            bu = etree.SubElement(pPr, qn("a:buChar"))
            bu.set("char", "•")
        for text, ro in runs:
            r = p.add_run()
            r.text = text
            f = r.font
            f.name = FONT
            f.size = Pt(ro.get("size", opts.get("size", size)))
            f.bold = ro.get("bold", opts.get("bold", bold))
            f.italic = ro.get("italic", opts.get("italic", False))
            f.color.rgb = ro.get("color", opts.get("color", color))


def textbox(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, **kw):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    tf_set(tf, paras, **kw)
    return tb


def rect(slide, x, y, w, h, fill=TINT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    s.shadow.inherit = False
    return s


def card(slide, x, y, w, h, title=None, body=None, fill=TINT, title_color=MAROON, size=15, title_size=17, pad=0.16, line=None):
    rect(slide, x, y, w, h, fill=fill, line=line)
    paras = []
    if title:
        paras.append((title, {"bold": True, "color": title_color, "size": title_size, "space_after": 5}))
    for b in body or []:
        paras.append(b)
    textbox(slide, x + pad, y + pad * 0.85, w - 2 * pad, h - 1.7 * pad, paras, size=size)


def circle_num(slide, x, y, d, text, fill=MAROON, color=WHITE, size=16):
    s = rect(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf_set(tf, [text], size=size, color=color, bold=True, align=PP_ALIGN.CENTER, space_after=0)
    return s


def arrow(slide, x1, y1, x2, y2, color=MAROON, width=2.0):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def new_slide(title, notes=""):
    s = prs.slides.add_slide(CONTENT_LAYOUT)
    for ph in list(s.placeholders):
        if ph.placeholder_format.type != 1:  # keep title only
            ph._element.getparent().remove(ph._element)
    s.shapes.title.text_frame.text = title
    s.shapes._spTree.append(copy.deepcopy(SLDNUM))
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def table(slide, x, y, w, col_w, rows, header=True, size=13, row_h=0.4, fills=None, bold_first_col=False, head_size=None):
    n_r, n_c = len(rows), len(rows[0])
    gs = slide.shapes.add_table(n_r, n_c, Inches(x), Inches(y), Inches(w), Inches(row_h * n_r))
    tbl = gs.table
    tblPr = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tblPr.set(a, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is not None:
        sid.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # No Style, Table Grid
    for i, cw in enumerate(col_w):
        tbl.columns[i].width = Inches(cw)
    for r in range(n_r):
        tbl.rows[r].height = Inches(row_h)
        for c in range(n_c):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            is_head = header and r == 0
            txt = rows[r][c]
            tf_set(
                cell.text_frame,
                [txt],
                size=(head_size or size) if is_head else size,
                color=WHITE if is_head else INK,
                bold=is_head or (bold_first_col and c == 0),
                space_after=0,
            )
            cell.fill.solid()
            if is_head:
                cell.fill.fore_color.rgb = MAROON
            elif fills and fills.get((r, c)) is not None:
                cell.fill.fore_color.rgb = fills[(r, c)]
            else:
                cell.fill.fore_color.rgb = WHITE if r % 2 else TINT
            # thin borders
            tcPr = cell._tc.get_or_add_tcPr()
            for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
                ln = etree.SubElement(tcPr, qn(tag))
                ln.set("w", "6350")
                sf = etree.SubElement(ln, qn("a:solidFill"))
                cl = etree.SubElement(sf, qn("a:srgbClr"))
                cl.set("val", "DDCFD3")
            # schema order: borders must come before fill -> move fill after
            fill_el = tcPr.find(qn("a:solidFill"))
            if fill_el is not None:
                tcPr.remove(fill_el)
                tcPr.append(fill_el)
    return tbl


def style_chart(chart, size=12):
    chart.font.size = Pt(size)
    chart.font.name = FONT
    chart.font.color.rgb = INK
    chart.has_legend = False
    chart.has_title = False


def bar_chart(slide, x, y, w, h, cats, vals, colors, max_v, labels=None, size=12):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("Series", vals)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    style_chart(ch, size)
    plot = ch.plots[0]
    plot.gap_width = 55
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size = Pt(size + 2)
    dl.font.bold = True
    dl.number_format = "0"
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    ser = plot.series[0]
    for i, c in enumerate(colors):
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = c
    if labels:
        for i, t in labels.items():
            tfp = ser.points[i].data_label.text_frame
            tfp.text = t
            tfp.paragraphs[0].runs[0].font.size = Pt(size)
            tfp.paragraphs[0].runs[0].font.bold = True
            tfp.paragraphs[0].runs[0].font.color.rgb = MAROON
            ser.points[i].data_label.position = XL_LABEL_POSITION.OUTSIDE_END
    va = ch.value_axis
    va.maximum_scale = max_v
    va.minimum_scale = 0
    va.visible = False
    va.has_major_gridlines = False
    ca = ch.category_axis
    ca.format.line.color.rgb = LINE
    ca.tick_labels.font.size = Pt(size)
    return ch


# ================================================================== slide 1: title
s1 = TITLE_SLIDE
keep = []
for sh in list(s1.shapes):
    if sh.name in ("Picture 3",) or sh.name.startswith("Rectangle") or sh.name.startswith("Group"):
        keep.append(sh)
    else:
        sh._element.getparent().remove(sh._element)
cx, cw = 1.2, 7.6
W_ = RGBColor(0xFF, 0xFF, 0xFF)
textbox(s1, cx, 2.82, cw, 0.4, [("Ramrao Adik Institute of Technology", {"bold": True, "size": 24, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 3.22, cw, 0.3, [("Department of Computer Science and Engineering", {"bold": True, "size": 17, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 3.6, cw, 0.3, [("BE MAJOR Project  |  Mock 2 Presentation", {"bold": True, "italic": True, "size": 17, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 3.92, cw, 0.25, [("On", {"italic": True, "size": 14, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 4.16, cw, 0.8, [("“Rezno AI: A Tool-Using Research Agent for Grounded Literature Synthesis”", {"bold": True, "italic": True, "size": 22, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 5.02, cw, 0.25, [("By", {"bold": True, "size": 14, "color": W_})], align=PP_ALIGN.CENTER)
team = [("Roll No.", "Name"), ("23AM1159", "Shrikant Lala"), ("23AM1006", "Saksham Shukla"), ("23AM1044", "Viraj Shirodkar")]
for i, (a, b) in enumerate(team):
    yy = 5.3 + i * 0.27
    textbox(s1, 2.3, yy, 2.2, 0.28, [(a, {"bold": i == 0, "size": 14, "color": W_})], align=PP_ALIGN.CENTER)
    textbox(s1, 4.8, yy, 2.9, 0.28, [(b, {"bold": i == 0, "size": 14, "color": W_})], align=PP_ALIGN.CENTER)
textbox(s1, cx, 6.46, cw, 0.3, [[("Guided by: ", {"bold": True}), ("Dr. Nilima Dongre", {})]], size=15, color=W_, align=PP_ALIGN.CENTER)
textbox(s1, cx, 6.88, cw, 0.3, [("19 December 2026", {"size": 13, "color": RGBColor(0xF0, 0xD5, 0xDA)})], align=PP_ALIGN.CENTER)
s1.notes_slide.notes_text_frame.text = (
    "Introduce the team and our guide. Mock 2 looks at design, implementation, testing and results, so this talk follows exactly those pointers. "
    "One-line version of the project: Rezno is an AI research assistant that finds real papers, checks what it says against them, and admits when it cannot find something."
)

# ================================================================== slide 2: index
drop_slide(prs.slides[1])
drop_slide(prs.slides[1])  # original slides 2 and 3 (now at index 1)

s = new_slide(
    "Index",
    "This is the plan. It follows the five pointers of Mock 2: design, implementation, testing and results, societal and ethical aspects, and the demonstration with teamwork.",
)
items = [
    ("1", "The problem and our idea"),
    ("2", "What is new since Mock 1"),
    ("3", "Detailed design and analysis"),
    ("4", "Implementation and tools"),
    ("5", "Testing, validation and results"),
    ("6", "Societal, safety, ethical and sustainability aspects"),
    ("7", "Live demonstration"),
    ("8", "Teamwork and individual contribution"),
]
for i, (n, t) in enumerate(items):
    col, row = divmod(i, 4)
    x = 0.6 + col * 4.55
    y = 1.65 + row * 1.12
    rect(s, x, y, 4.3, 0.92, fill=TINT)
    circle_num(s, x + 0.17, y + 0.2, 0.52, n, size=18)
    textbox(s, x + 0.85, y + 0.08, 3.35, 0.76, [t], size=17, anchor=MSO_ANCHOR.MIDDLE, bold=True)

# ================================================================== slide 3: problem
s = new_slide(
    "The problem: doing a literature review is slow",
    "Anyone who writes a project report or paper has to read what others did before. There are millions of papers. Three things go wrong: it is slow, AI chatbots can make things up, and the notes end up scattered.",
)
cards = [
    ("1", "Too many papers", "Millions of papers are published. Finding the right five takes hours of searching on several websites."),
    ("2", "Hard to trust the answer", "AI chatbots can sound sure and still invent a paper, a number or a quote that does not exist."),
    ("3", "Hard to keep track", "Titles, links, notes and citations end up in different tabs and files, so work gets lost or repeated."),
]
for i, (n, t, b) in enumerate(cards):
    x = 0.6 + i * 3.0
    rect(s, x, 1.75, 2.8, 3.4, fill=TINT)
    circle_num(s, x + 0.2, 1.97, 0.6, n, size=22)
    textbox(s, x + 0.2, 2.75, 2.4, 0.7, [(t, {"bold": True, "size": 19, "color": MAROON})])
    textbox(s, x + 0.2, 3.5, 2.4, 1.6, [b], size=16)
rect(s, 0.6, 5.4, 8.8, 0.8, fill=MAROON)
textbox(s, 0.85, 5.4, 8.3, 0.8, [[("Our question: ", {"bold": True}), ("can an AI assistant help with research and still be checked by the reader?", {})]], size=18, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)

# ================================================================== slide 4: idea
s = new_slide(
    "Our idea: Rezno, a research assistant you can check",
    "Rezno is like a careful research intern. You ask a question in plain English. It searches three paper databases, reads, checks every quote against the paper, and gives an answer with numbered sources. If it cannot find something it says NOT FOUND instead of guessing.",
)
steps = [("Ask", "a question in plain words"), ("Search", "three paper databases"), ("Read", "abstracts and details"), ("Check", "quotes against the paper"), ("Answer", "with numbered sources")]
bx = 0.6
for i, (a, b) in enumerate(steps):
    x = bx + i * 1.8
    shp = rect(s, x, 1.7, 1.5, 1.55, fill=MAROON if i in (0, 4) else TINT)
    col = WHITE if i in (0, 4) else INK
    textbox(s, x + 0.08, 1.85, 1.34, 1.3, [(a, {"bold": True, "size": 20, "color": col if i in (0, 4) else MAROON}), (b, {"size": 14, "color": col})], align=PP_ALIGN.CENTER)
    if i < 4:
        arrow(s, x + 1.53, 2.47, x + 1.78, 2.47, width=2.5)
promises = [
    ("It shows its work", "Every step the agent takes appears as a card on screen, so you can see what it did."),
    ("It does not make things up", "Quotes are checked against the paper. If something cannot be found, it says NOT FOUND."),
    ("It asks before using the web", "Searching the open web needs your approval first, every time."),
]
for i, (t, b) in enumerate(promises):
    x = 0.6 + i * 3.0
    card(s, x, 3.65, 2.8, 2.5, t, [b], size=16, title_size=18)

# ================================================================== slide 5: since mock 1
s = new_slide(
    "What is new in Mock 2",
    "Since Mock 1 we turned the fixed step-by-step system into an agent that decides its own next step, added safety limits, merged three paper sources, and measured everything on a public benchmark.",
)
rows = [
    ("Area", "What is new", "Why it matters"),
    ("Brain", "An agent that picks its own next step from 8 tools", "Easy questions stay fast; hard ones get more searches"),
    ("Sources", "arXiv + Semantic Scholar + OpenAlex, merged", "More papers; one failing source does not stop the answer"),
    ("Safety", "Step limit, tool budgets, approval before web", "No runaway runs; you control web access"),
    ("Testing", "Public benchmark: 10 tasks, 68 automatic checks", "Numbers instead of opinions"),
    ("Interface", "Live step cards, paper table, detail drawer, phone layout", "You can see and check every step"),
]
table(s, 0.6, 1.6, 8.8, [1.5, 3.7, 3.6], rows, size=14, row_h=0.72, head_size=15, bold_first_col=True)
textbox(s, 0.6, 5.95, 6.6, 0.4, [("Result of these changes: 3 → 6 of 10 benchmark tasks passed.", {"bold": True, "color": MAROON, "size": 16})])

# ================================================================== slide 6: architecture
s = new_slide(
    "Design: the big picture",
    "Four parts. You use a web page. A Python server runs the agent, which is the brain. The agent uses eight tools. The tools talk to paper databases and, with your approval, the web. Saved chats and paper tables live in one small database file.",
)
cols = [
    (0.55, 1.85, "You", ["Chat box", "Paper table", "Step cards", "Approve web search"]),
    (2.85, 2.2, "Rezno server", ["The agent (the brain): an AI model that decides the next step", "Memory: saved chats and tables"]),
    (5.5, 1.85, "8 tools", ["Search papers", "Read a paper", "Check quotes", "Citation map", "Web (ask first)"]),
    (7.8, 1.7, "Sources", ["arXiv", "Semantic Scholar", "OpenAlex", "Tavily (web)"]),
]
for i, (x, w, t, bl) in enumerate(cols):
    rect(s, x, 1.65, w, 3.1, fill=TINT)
    rect(s, x, 1.65, w, 0.55, fill=MAROON, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    textbox(s, x, 1.65, w, 0.55, [(t, {"bold": True, "size": 17, "color": WHITE})], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    paras = [(b, {"bullet": True, "size": 14, "space_after": 6}) for b in bl]
    textbox(s, x + 0.14, 2.38, w - 0.26, 2.3, paras)
    if i < 3:
        gap_x = x + w
        nxt = cols[i + 1][0]
        arrow(s, gap_x + 0.02, 3.2, nxt - 0.02, 3.2, width=2.25)
rect(s, 0.55, 5.0, 8.95, 1.15, fill=MAROON)
textbox(s, 0.8, 5.0, 8.5, 1.15, [("Memory in one small file", {"bold": True, "size": 17, "color": WHITE}), ("Saved chats and paper tables live in a single SQLite file, so a conversation can be continued later. The browser only remembers a thread id.", {"size": 14.5, "color": WHITE})], anchor=MSO_ANCHOR.MIDDLE)

# ================================================================== slide 7: one question
s = new_slide(
    "Design: what happens when you ask a question",
    "The agent works in a loop. It thinks about what to do next, uses a tool, reads the result, and thinks again. When it has enough, it writes the answer. We added safety rails around this loop because early versions got stuck.",
)
nodes = {
    "ask": (0.55, 1.75, 1.5, 0.8, "You ask", MAROON, WHITE),
    "think": (3.0, 1.75, 2.1, 0.8, "AI thinks:\nwhat is next?", TINT, INK),
    "answer": (5.7, 1.75, 1.8, 0.8, "Answer with\nsources", MAROON, WHITE),
    "tool": (3.0, 3.05, 2.1, 0.8, "Use a tool", TINT, INK),
    "read": (3.0, 4.35, 2.1, 0.8, "Read the result", TINT, INK),
}
for k, (x, y, w, h, t, f, c) in nodes.items():
    rect(s, x, y, w, h, fill=f)
    textbox(s, x, y, w, h, [(l, {"size": 16, "bold": True, "color": c}) for l in t.split("\n")], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, space_after=0)
arrow(s, 2.05, 2.0, 3.0, 2.0)
arrow(s, 5.1, 2.15, 5.7, 2.15)
textbox(s, 5.1, 1.82, 0.6, 0.3, [("done", {"size": 12, "color": MUTE})], align=PP_ALIGN.CENTER)
arrow(s, 4.05, 2.55, 4.05, 3.05)
textbox(s, 4.2, 2.62, 0.9, 0.3, [("not yet", {"size": 12, "color": MUTE})])
arrow(s, 4.05, 3.85, 4.05, 4.35)
for (x1, y1, x2, y2) in [(3.0, 4.75, 2.5, 4.75), (2.5, 4.75, 2.5, 2.4)]:
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = MAROON
    c.line.width = Pt(2)
arrow(s, 2.5, 2.4, 3.0, 2.4)
textbox(s, 0.55, 3.4, 1.85, 1.0, [("then think again", {"size": 12, "color": MUTE})], align=PP_ALIGN.RIGHT)
rect(s, 5.7, 3.05, 3.8, 3.2, fill=TINT)
textbox(s, 5.9, 3.17, 3.4, 0.4, [("Safety rails around the loop", {"bold": True, "size": 17, "color": MAROON})])
rails = [
    "At most 24 steps per question",
    "At most 8 searches and 6 web calls",
    "The same search is never repeated",
    "Web needs your approval",
    "If stuck, it answers from what it found",
]
textbox(s, 5.9, 3.65, 3.45, 2.5, [(r, {"bullet": True, "size": 14.5, "space_after": 5}) for r in rails])
textbox(s, 0.55, 5.45, 4.9, 0.9, [
    ("Why a loop? ", {"bold": True, "size": 15, "color": MAROON}),
    ("A simple question needs no tools. A hard one may need several searches. The agent decides, so easy questions stay fast.", {"size": 14}),
])

# ================================================================== slide 8: alternatives
s = new_slide(
    "Design: options we compared and why we chose",
    "Each row is a design decision. We tried the alternative, measured it where we could, and kept the better one. The numbers come from our benchmark runs.",
)
rows = [
    ("Question", "We compared", "We chose", "Why"),
    ("How to handle a question", "Fixed pipeline vs agent loop", "Agent loop", "Picks tools per question; easy ones stay fast"),
    ("Where to search", "One source vs three", "Three, merged", "More coverage; one failing source does not stop the answer"),
    ("How to word a search", "Quoted phrases vs plain words", "Plain words", "Quotes lost 2 of 5 target papers from the top 20"),
    ("Old results in memory", "Delete vs keep a short summary", "Short summary", "Paper-search went from 3 to 7–11 of 11 checks"),
    ("Stopping a runaway tool", "Ask the AI vs remove the tool", "Remove the tool", "The AI ignored “budget reached” 15 times"),
]
table(s, 0.6, 1.6, 8.8, [2.0, 2.4, 1.6, 2.8], rows, size=14, row_h=0.74, head_size=15, bold_first_col=True)

# ================================================================== slide 9: traceability
s = new_slide(
    "Design: every requirement has a feature",
    "This slide shows traceability. Each need we started with is matched to a design feature and to a way we checked it.",
)
rows = [
    ("What we need", "Feature that delivers it", "How we checked"),
    ("Answers must be trustworthy", "Quote check; “NOT FOUND” rule", "No invented paper ids after the rule"),
    ("Cover many papers", "3 sources, merged and ranked", "40 results per source; top-20 table"),
    ("Never hang or crash", "Step limit, budgets, final-answer fallback", "Error runs: 2 in run 1, 0 afterwards"),
    ("Protect privacy and cost", "Approval before web; keys on server only", "Approval card in the interface"),
    ("Remember the conversation", "Saved threads in SQLite", "Threads saved in a database file; follow-ups reuse them"),
]
table(s, 0.6, 1.6, 8.8, [2.5, 3.3, 3.0], rows, size=14, row_h=0.74, head_size=15, bold_first_col=True)

# ================================================================== slide 10: tools
s = new_slide(
    "Implementation: tools and technology we used",
    "We used a modern, common stack. React for the interface, Python FastAPI for the server, LangGraph for the agent loop, a Gemini model for language, SQLite for memory, and public scholarly data sources.",
)
techs = [
    ("Interface", "React, TypeScript, Vite. Table, step cards and drawer from the beUI component library."),
    ("Server", "Python and FastAPI. Streams live progress to the screen as the agent works."),
    ("Agent brain", "LangGraph loop with a small, fast Gemini model."),
    ("Paper sources", "arXiv, Semantic Scholar and OpenAlex, merged and ranked by meaning."),
    ("Web tools", "Tavily for search, reading a page and crawling a site, only with approval."),
    ("Memory", "SQLite database file: saved chats and paper tables."),
]
for i, (t, b) in enumerate(techs):
    col, row = divmod(i, 2)
    x = 0.6 + col * 3.0
    y = 1.65 + row * 2.0
    card(s, x, y, 2.8, 1.85, t, [b], size=14.5, title_size=17)
rect(s, 0.6, 5.7, 8.8, 0.6, fill=MAROON)
textbox(s, 0.6, 5.7, 8.8, 0.6, [[("8 tools  ·  about 2,800 lines of Python  ·  about 2,700 lines of interface code", {"bold": True})]], size=16, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

# ================================================================== slide 11: screenshot
s = new_slide(
    "Implementation: all modules working together",
    "This is the real application. The answer on the left cites numbered sources. The three chips show how many papers each database returned. The table on the right lists the top 20 merged papers with a relevance score.",
)
from PIL import Image  # noqa: E402

full = Image.open(HERE / "ui_answer.png")
full.crop((0, 200, 2880, 1722)).save(HERE / "ui_slide.png")
img = HERE / "ui_slide.png"
iw, ih = Image.open(img).size
pw = 8.2
ph = pw * ih / iw
px0, py0 = 0.9, 1.45
s.shapes.add_picture(str(img), Inches(px0), Inches(py0), Inches(pw), Inches(ph))
rect(s, px0, py0, pw, ph, fill=None, line=LINE, shape=MSO_SHAPE.RECTANGLE)
for n, (fx, fy) in enumerate([(0.30, 0.25), (0.60, 0.066), (0.60, 0.288)], 1):
    circle_num(s, px0 + fx * pw - 0.17, py0 + fy * ph - 0.17, 0.34, str(n), size=14)
leg = [
    ("Answer with sources", "Numbered citations point to real papers."),
    ("Three databases", "arXiv 40, Semantic Scholar 31, OpenAlex 33 papers found."),
    ("Paper table", "Top 20 by relevance; export to BibTeX."),
]
ly = py0 + ph + 0.12
for i, (t, b_) in enumerate(leg):
    x = 0.55 + i * 2.25
    circle_num(s, x, ly + 0.02, 0.3, str(i + 1), size=12)
    textbox(s, x + 0.38, ly, 1.8, 0.9, [(t, {"bold": True, "size": 13, "color": MAROON, "space_after": 1}), (b_, {"size": 12})])

# ================================================================== slide 12: test plan
s = new_slide(
    "Testing: plan and levels",
    "We tested at four levels: small parts, parts working together, the whole system on a public benchmark, and the interface.",
)
rows = [
    ("Level", "What we checked", "How"),
    ("Unit", "Retry and wait times for rate limits, caching, search wording, memory digest", "Small offline checks"),
    ("Integration", "Agent + tools + three sources + web approval", "Real runs through the live server"),
    ("System", "10 research-intern tasks, 68 automatic checks", "AARRI-Bench; plain AI as control"),
    ("Interface", "Type safety, production build, phone and tablet layouts", "Type-check, build, browser tests"),
]
table(s, 0.6, 1.6, 8.8, [1.5, 4.6, 2.7], rows, size=14, row_h=0.8, head_size=15, bold_first_col=True)
textbox(s, 0.6, 5.75, 8.8, 0.5, [("AARRI-Bench (Act As a Real Research Intern) is a public test suite where every task is graded by its own automatic test file.", {"size": 14, "color": MUTE})])

# ================================================================== slide 13: results 1
s = new_slide(
    "Results: from 3 to 6 tasks passed",
    "We ran the same ten tasks four times while fixing problems. Run 1 was worse than the plain AI. By run 4 Rezno passes 6 of 10 tasks and 55 of 68 checks. The plain AI stays at 5 tasks and 43 checks.",
)
cats = ["Run 1", "Run 2", "Run 3", "Run 4", "AI alone"]
textbox(s, 0.6, 1.5, 4.2, 0.6, [("Tasks passed (of 10)", {"bold": True, "size": 17, "color": MAROON})])
textbox(s, 5.0, 1.5, 4.4, 0.6, [("Checks passed (of 68)", {"bold": True, "size": 17, "color": MAROON})])
colors = [RGBColor(0xD9, 0xA6, 0xB0)] * 3 + [MAROON, GRAY_BAR]
bar_chart(s, 0.5, 1.95, 4.3, 3.5, cats, R_TASKS + [BARE[0]], colors, 7.5)
bar_chart(s, 4.9, 1.95, 4.6, 3.5, cats, R_TESTS + [BARE[1]], colors, 64)
rect(s, 0.6, 5.55, 8.8, 0.75, fill=TINT)
textbox(s, 0.8, 5.55, 8.4, 0.75, [[("Be honest about it: ", {"bold": True, "color": MAROON}), ("one run per bar, so a gap of one or two tasks is within noise.", {})]], size=15, anchor=MSO_ANCHOR.MIDDLE)

# ================================================================== slide 14: paper search story
s = new_slide(
    "Results: the agent that forgot what it found",
    "This is our most interesting finding. On the find-five-papers task, the search tools found all five papers, but the agent deleted its own search results to save space, so it answered NOT FOUND. We replaced deletion with a short summary and the score jumped.",
)
cats = ["Run 1", "Run 2", "Run 3", "Fix A", "Fix A2", "Memory 1", "Memory 2", "Memory 3", "Run 4"]
vals = [0 if v is None else v for v in PS]
cols_ = [RGBColor(0xC9, 0x6A, 0x78)] * 3 + [RGBColor(0xD9, 0xA6, 0xB0)] * 2 + [MAROON] * 4
ch = bar_chart(s, 0.4, 1.95, 5.6, 3.7, cats, vals, cols_, 13.5, labels={i: ("no answer" if i == 0 else str(v)) for i, v in enumerate(vals)}, size=11)
textbox(s, 0.6, 1.5, 5.3, 0.4, [("Find 5 papers: checks passed (of 11)", {"bold": True, "size": 16, "color": MAROON})])
card(s, 6.2, 1.55, 3.3, 3.45, "In plain words", [
    ("The tools found all 5 papers.", {"bullet": True, "size": 14.5, "space_after": 6}),
    ("But old search results were wiped from the agent’s memory before it wrote the answer.", {"bullet": True, "size": 14.5, "space_after": 6}),
    ("So it said NOT FOUND for papers it had seen.", {"bullet": True, "size": 14.5, "space_after": 6}),
    ("Fix: keep a short summary of each old search.", {"bullet": True, "size": 14.5, "bold": True, "color": MAROON}),
], size=14.5, title_size=17)
rect(s, 6.2, 5.15, 3.3, 1.1, fill=MAROON)
textbox(s, 6.35, 5.15, 3.0, 1.1, [("7–11 of 11", {"bold": True, "size": 26, "color": WHITE}), ("with the fix, up from 0–3", {"size": 14, "color": WHITE})], anchor=MSO_ANCHOR.MIDDLE, space_after=0)
textbox(s, 0.6, 5.75, 5.3, 0.5, [("Plain AI without tools scores 0 of 11. Fix A = safer limits. Memory = short summaries.", {"size": 12, "color": MUTE})])

# ================================================================== slide 15: per task
s = new_slide(
    "Results: task by task",
    "Green means all checks passed, amber means some, red means none. Rezno wins clearly only on the paper-search task, which needs real search. On the other nine tasks it ties the plain AI. Two tasks fail for both because of output format, not research quality.",
)
names = [
    ("citation-integrity", "Is a citation accurate?"),
    ("citation-cascade-trace", "Where does a claim chain break?"),
    ("cite-misuse", "Accept or decline suggested citations"),
    ("paper-search", "Find 5 papers from vague notes"),
    ("hallucination-trap", "Refuse to describe a fake concept"),
    ("scoop-collision", "Advise on overlapping work"),
    ("reviewer-response", "Write a reply to reviewers"),
    ("camera-ready-revision", "Revise a paper from reviews"),
    ("paper-review", "Review a paper with planted errors"),
    ("contribution-triviality", "Judge if a contribution is new"),
]
rows = [("Task", "AI alone", "Rezno")]
fills = {}
for i, (k, label) in enumerate(names, 1):
    b = RUNS["full5"][("bare", k)]["passed"]
    r = RUNS["full5"][("rezno", k)]["passed"]
    n = TOTAL[k]
    rows.append((label, f"{b}/{n}", f"{r}/{n}"))
    for c, v in ((1, b), (2, r)):
        fills[(i, c)] = GREEN_T if v == n else (RED_T if v == 0 else AMBER_T)
rows.append(("Total", f"{BARE[1]}/68", f"{R_TESTS[3]}/68"))
fills[(11, 1)] = fills[(11, 2)] = TINT
tbl = table(s, 0.6, 1.5, 8.8, [5.2, 1.8, 1.8], rows, size=13, row_h=0.355, head_size=14, fills=fills)
for r in range(1, 12):
    for c in (1, 2):
        tbl.cell(r, c).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
tbl.cell(0, 1).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
tbl.cell(0, 2).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
for c in (0, 1, 2):
    for run in tbl.cell(11, c).text_frame.paragraphs[0].runs:
        run.font.bold = True
textbox(s, 0.6, 5.85, 8.6, 0.45, [("Both agents refused the fake concept correctly but wrote no report file, so the checker scored 0.", {"size": 13, "color": MUTE})])

# ================================================================== slide 16: limitations
s = new_slide(
    "Errors and limitations",
    "We want to be upfront about what these results do and do not show. Ten of 82 tasks, mostly single runs, a small model, a local test runner, and we tuned on the same tasks we report. The published best score on the full benchmark is 68.3 percent, but our numbers are not comparable to that.",
)
card(s, 0.6, 1.55, 4.3, 2.35, "What still fails", [
    ("Strict output formats (two tasks): the agent writes a long answer when exactly two lines are required.", {"bullet": True, "size": 15, "space_after": 5}),
    ("Some answers are only partly right (8/11, 6/9).", {"bullet": True, "size": 15, "space_after": 5}),
], size=15, title_size=17)
card(s, 5.1, 1.55, 4.3, 2.35, "Why the score may mislead", [
    ("Only 10 of 82 tasks, one run each.", {"bullet": True, "size": 15, "space_after": 5}),
    ("We improved the agent using the same tasks.", {"bullet": True, "size": 15, "space_after": 5}),
    ("Paper-search: results range 7 to 11 of 11.", {"bullet": True, "size": 15, "space_after": 5}),
], size=15, title_size=17)
card(s, 0.6, 4.1, 4.3, 2.15, "How the test was run", [
    ("Docker could not start on our machine, so we used our own local test runner.", {"bullet": True, "size": 15, "space_after": 5}),
    ("Not comparable to the public leaderboard.", {"bullet": True, "size": 15}),
], size=15, title_size=17)
card(s, 5.1, 4.1, 4.3, 2.15, "Next steps", [
    ("Test on the other 72 tasks.", {"bullet": True, "size": 15, "space_after": 5}),
    ("Add a final “did I follow the format?” check.", {"bullet": True, "size": 15, "space_after": 5}),
    ("Repeat runs and report error ranges.", {"bullet": True, "size": 15}),
], size=15, title_size=17)

# ================================================================== slide 17: societal
s = new_slide(
    "Societal, safety, ethical and sustainability aspects",
    "Four lenses. Society: it makes research easier for students and small labs. Safety: the user approves web access and limits stop runaway behaviour. Ethics: no made-up citations, credit to data sources, and honest limits. Sustainability: a small model, caching and limits mean fewer wasted computations.",
)
quad = [
    ("Society", ["Helps students and small labs review literature faster", "Uses open, free scholarly databases"]),
    ("Safety", ["Web access only after you approve", "API keys stay on the server", "Step and tool limits stop runaway loops"]),
    ("Ethics", ["Quotes are checked; it says NOT FOUND instead of guessing", "Semantic Scholar is credited on screen", "Limits are reported openly"]),
    ("Sustainability", ["Small, fast model instead of a huge one", "One-hour cache avoids repeat calls", "Search budgets cut needless compute"]),
]
for i, (t, bl) in enumerate(quad):
    row, col = divmod(i, 2)
    x = 0.6 + col * 4.5
    y = 1.55 + row * 2.4
    card(s, x, y, 4.3, 2.25, t, [(b, {"bullet": True, "size": 16.5, "space_after": 6}) for b in bl], size=16.5, title_size=19)

# ================================================================== slide 18: standards + SDG
s = new_slide(
    "Standards followed and SDG linkage",
    "We used these standards as guidance, not as certificates. The IEEE format is used for our research paper. The testing and software-quality standards shaped our test plan. The AI risk standard shaped human approval and honest reporting. For the UN goals, education and open knowledge are the clearest links.",
)
rows = [
    ("Standard", "How it guided the project"),
    ("IEEE conference format (IEEEtran)", "Our research paper on this project follows it"),
    ("ISO/IEC/IEEE 29119 (software testing)", "Test levels: unit, integration, system"),
    ("ISO/IEC 25010 (software quality)", "Reliability, security, usability and performance checks"),
    ("ISO/IEC 23894 (AI risk management)", "Human approval, usage limits, honest reporting of limits"),
]
table(s, 0.6, 1.55, 8.8, [3.9, 4.9], rows, size=14, row_h=0.62, head_size=15, bold_first_col=True)
sdg = [("SDG 4", "Quality Education"), ("SDG 9", "Industry, Innovation and Infrastructure"), ("SDG 10", "Reduced Inequalities")]
for i, (a, b) in enumerate(sdg):
    x = 0.6 + i * 3.0
    rect(s, x, 4.95, 2.8, 1.3, fill=TINT)
    textbox(s, x + 0.15, 5.03, 2.5, 0.4, [(a, {"bold": True, "size": 20, "color": MAROON})])
    textbox(s, x + 0.15, 5.5, 2.5, 0.7, [b], size=14)

# ================================================================== slide 19: demo
s = new_slide(
    "Live demonstration",
    "Run the demo in this order. Use the example questions below. If the network is slow, slide 11 shows the same screen as a screenshot. Keep the backend and the web page running before you start.",
)
demo = [
    ("Ask a research question", "Type: training-free open-vocabulary segmentation with CLIP. Watch the step cards appear."),
    ("Read the answer", "Point at the numbered sources and the three database chips."),
    ("Open the paper table", "Sort by relevance, open one paper’s details, export BibTeX."),
    ("Check the evidence", "Open the “Analyzed papers” card to show which claims are verified."),
    ("Show the safety gate", "Switch on web search in settings and ask a news question. The approval card appears before any web search."),
]
for i, (t, b) in enumerate(demo):
    y = 1.55 + i * 0.93
    rect(s, 0.6, y, 8.8, 0.8, fill=TINT)
    circle_num(s, 0.75, y + 0.14, 0.52, str(i + 1), size=17)
    textbox(s, 1.5, y + 0.07, 2.6, 0.66, [(t, {"bold": True, "size": 15, "color": MAROON})], anchor=MSO_ANCHOR.MIDDLE)
    textbox(s, 4.1, y + 0.07, 5.2, 0.66, [b], size=13.5, anchor=MSO_ANCHOR.MIDDLE)

# ================================================================== slide 20: milestones
s = new_slide(
    "Teamwork: milestones and repository",
    "These dates come from our Git history. The project started in June. The first working version was in early August. In November the backend was made modular and tests were added. In December we moved to the agent loop and ran the benchmark.",
)
ms = [
    ("21 Jun", "Project set up"),
    ("8 Aug", "First working version: sessions and a step-by-step pipeline"),
    ("9 Aug", "Stable web app, run history, web-search fallback"),
    ("17–19 Nov", "Modular backend, API app and automated tests"),
    ("15 Dec", "Interface moved to a standard React stack"),
    ("18 Dec", "Agent loop, Semantic Scholar, benchmark setup"),
    ("19 Dec", "Benchmark fixes, report and research paper"),
]
for i, (d, t) in enumerate(ms):
    y = 1.55 + i * 0.66
    circle_num(s, 0.65, y + 0.06, 0.34, "", size=10)
    if i < len(ms) - 1:
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.82), Inches(y + 0.4), Inches(0.82), Inches(y + 0.72))
        c.line.color.rgb = LINE
        c.line.width = Pt(2)
    textbox(s, 1.2, y + 0.02, 1.2, 0.46, [(d, {"bold": True, "size": 15, "color": MAROON})], anchor=MSO_ANCHOR.MIDDLE)
    textbox(s, 2.4, y + 0.02, 3.5, 0.5, [t], size=13.5, anchor=MSO_ANCHOR.MIDDLE)
card(s, 6.2, 1.55, 3.3, 4.65, "How we coordinated", [
    ("One shared Git repository", {"bullet": True, "size": 14.5, "space_after": 5}),
    ("34 commits on this branch", {"bullet": True, "size": 14.5, "space_after": 5}),
    ("Pull-request review for the Nov refactor", {"bullet": True, "size": 14.5, "space_after": 5}),
    ("Written docs: README, project and decision notes", {"bullet": True, "size": 14.5, "space_after": 5}),
    ("Evaluation report with every run saved", {"bullet": True, "size": 14.5}),
], size=14.5, title_size=17)

# ================================================================== slide 21: contributions
s = new_slide(
    "Individual contributions",
    "Each team member explains their own part here. Shrikant and Saksham: the entries are taken from the Git history. Viraj: add your part before the presentation.",
)
rows = [
    ("Member", "Roll No.", "Contribution"),
    ("Shrikant Lala", "23AM1159", "Agent loop and tools, Semantic Scholar and Tavily integration, React interface, benchmark evaluation, research paper"),
    ("Saksham Shukla", "23AM1006", "Modular backend engine, API application, automated tests and project documentation (Nov 2026)"),
    ("Viraj Shirodkar", "23AM1044", "Add your contribution here"),
]
tbl = table(s, 0.6, 1.6, 8.8, [2.0, 1.4, 5.4], rows, size=14.5, row_h=1.0, head_size=15.5, bold_first_col=True)
tbl.rows[0].height = Inches(0.5)
for run in tbl.cell(3, 2).text_frame.paragraphs[0].runs:
    run.font.italic = True
    run.font.color.rgb = MUTE
textbox(s, 0.6, 5.55, 8.8, 0.7, [("Every member presents their own part and answers questions about it.", {"size": 15, "color": MAROON, "bold": True})])

# ================================================================== slide 22: conclusion
s = new_slide(
    "Conclusion and future work",
    "To close: we built an assistant that finds papers, shows its work and admits when it does not know. The most important lesson was that it forgot its own evidence, and a small fix to its memory made the biggest difference. Next we want to test on more tasks and repeat runs.",
)
card(s, 0.6, 1.55, 4.3, 4.7, "What we achieved", [
    ("A working research agent with 8 tools and 3 paper sources", {"bullet": True, "size": 17, "space_after": 7}),
    ("Safe by design: approval, limits, no guessing", {"bullet": True, "size": 17, "space_after": 7}),
    ("Tested on a public benchmark: 3 → 6 of 10 tasks, 40 → 55 of 68 checks", {"bullet": True, "size": 17, "space_after": 7}),
    ("A key lesson: do not delete evidence, summarise it", {"bullet": True, "size": 17}),
], size=17, title_size=20)
card(s, 5.1, 1.55, 4.3, 4.7, "What comes next", [
    ("Test on the remaining 72 benchmark tasks", {"bullet": True, "size": 17, "space_after": 7}),
    ("Repeat runs to report error ranges", {"bullet": True, "size": 17, "space_after": 7}),
    ("Follow exact output formats more reliably", {"bullet": True, "size": 17, "space_after": 7}),
    ("Check quotes against full papers, not only abstracts", {"bullet": True, "size": 17, "space_after": 7}),
    ("Try it with real students and collect feedback", {"bullet": True, "size": 17}),
], size=17, title_size=20)

# ================================================================== thank you: move to the end
lst = prs.slides._sldIdLst
ids = list(lst)
thanks_id = [sid for sid in ids if prs.part.related_part(sid.rId) is THANKS.part][0]
lst.remove(thanks_id)
lst.append(thanks_id)
for sh in THANKS.shapes:
    if sh.is_placeholder and sh.has_text_frame and "Thank" in sh.text_frame.text:
        pass
THANKS.notes_slide.notes_text_frame.text = "Thank the panel and invite questions. Every team member answers questions about their own part."
textbox(THANKS, 1.5, 5.6, 7.0, 0.5, [("Questions?", {"size": 24, "color": WHITE, "bold": True})], align=PP_ALIGN.CENTER)

out = HERE / "Rezno_Mock2_Deck.pptx"
prs.save(str(out))
print("saved", out, "slides:", len(prs.slides))
