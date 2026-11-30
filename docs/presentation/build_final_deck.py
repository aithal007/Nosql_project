"""Builds the Phase 2 video deck and its rehearsal script from one source.

    python docs/presentation/excalidraw/make_diagrams.py   # diagrams and charts (Excalidraw, 2x PNG)
    python docs/presentation/build_final_deck.py           # this deck + SPEAKER_SCRIPT.md

Writes docs/presentation/LogETL_Final_Deck.pptx (21 slides, speaker notes on every slide) and
docs/presentation/SPEAKER_SCRIPT.md (the same notes, slide by slide, with the recording checklist and the time per
person), so the script can never drift from the deck. Every number is copied from results/RESULTS.md
(report_numbers.tex). Engine logos are in docs/presentation/logos/ (Apache Pig and Hive project sites, Wikimedia
Commons). Script text: paragraphs are separated by blank lines; [square brackets] are actions, not spoken.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIA, LOGO, FIG = HERE / "excalidraw", HERE / "logos", ROOT / "docs/report/figures"
OUT = HERE / "LogETL_Final_Deck.pptx"
SCRIPT_OUT = HERE / "SPEAKER_SCRIPT.md"

BG, INK, MUTED, LINES = "FBFBF9", "1F2933", "5F6B76", "C9D1D9"
CODE_INK = "4A5560"
COL = {"pig": "B03A7A", "mr": "2B6CB0", "hive": "B4741A", "mongo": "2F7D4F", "pg": "6A4C93",
       "shared": "3D5A80", "bad": "B33A3A"}
TINT = {"pig": "F7EBF2", "mr": "EAF0F7", "hive": "F7F1E8", "mongo": "EAF2ED", "pg": "F0EDF4", "shared": "ECEFF3",
        "bad": "F7EBEB"}
CODE_BG = "F1F2EF"
SANS, SEMI, MONO = "Segoe UI", "Segoe UI Semibold", "Consolas"
REPO = "https://github.com/aithal007/Nosql_project"
LOGOS = {"pig": "pig.png", "mr": "hadoop.png", "hive": "hive.png", "mongo": "mongodb_leaf.png", "pg": "postgresql.png"}
NAME = {"pig": "Pig", "mr": "MapReduce", "hive": "Hive", "mongo": "MongoDB"}

OWNER = {"pig": "Parikshith Aithal K V", "mr": "Lakshya Jain", "hive": "Lohith Pasumarthi", "mongo": "Abbareddy Sahasra"}
SPEAKER = {"S1": ("pig", f"S1, Pig owner ({OWNER['pig']})"),
           "S2": ("mr", f"S2, MapReduce owner ({OWNER['mr']})"),
           "S3": ("hive", f"S3, Hive owner ({OWNER['hive']})"),
           "S4": ("mongo", f"S4, MongoDB owner ({OWNER['mongo']})"),
           "all": ("shared", "all four members"),
           "group": ("shared", "group: each pipeline owner speaks for their own engine")}
PERSON = {"S1": "Parikshith", "S2": "Lakshya", "S3": "Lohith", "S4": "Sahasra"}
PEOPLE = ["Parikshith", "Lakshya", "Lohith", "Sahasra"]
TEAM = [("BT2024249", "Parikshith Aithal K V", "pig"), ("BT2024044", "Lakshya Jain", "mr"),
        ("BT2024248", "Lohith Pasumarthi", "hive"), ("BT2024222", "Abbareddy Sahasra", "mongo")]
PSQL = 'psql "host=127.0.0.1 dbname=logetl user=logetl password=logetl" -c'

W, H = Inches(13.333), Inches(7.5)
LX, CW = 0.6, 12.13           # content left edge and width (inches)
TOP, BOTTOM = 1.45, 6.9       # content area
SAFE = 9.85                   # content width beside the camera corner (x >= 10.5 in, y >= 5.4 in stays empty)


def rgb(h):
    return RGBColor.from_string(h)


def strip_style(shape):
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def rect(slide, x, y, w, h, fill=None, line=None, rounded=False, lw=1.0, shape=None):
    shp = slide.shapes.add_shape(shape or (MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE),
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    strip_style(shp)
    if rounded:
        shp.adjustments[0] = 0.08
    if fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(lw)
    else:
        shp.line.fill.background()
    return shp


def hline(slide, x, y, w, color=LINES, lw=1.0):
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(y), Inches(x + w), Inches(y))
    strip_style(ln)
    ln.line.color.rgb = rgb(color)
    ln.line.width = Pt(lw)


def text(slide, x, y, w, h, paras, size=24, color=INK, font=SANS, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         spacing=1.05, space_after=6):
    """paras: list of paragraphs; a paragraph is a string or a list of (text, {color, font, size, bold}) runs."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, 0)
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(space_after)
        runs = [(para, {})] if isinstance(para, str) else para
        for t, st in runs:
            r = p.add_run()
            r.text = t
            r.font.name = st.get("font", font)
            r.font.size = Pt(st.get("size", size))
            r.font.bold = st.get("bold", False)
            r.font.color.rgb = rgb(st.get("color", color))
    return tb


def code(slide, x, y, w, lines, accent, path=None, size=16):
    """Code panel: key tokens in [[...]] are bold in the engine colour, the rest muted. Returns the bottom edge."""
    lh = size / 72 * 1.2
    if path:
        text(slide, x, y, w, 0.32, [path], size=16, color=MUTED, font=MONO)
        y += 0.38
    h = len(lines) * lh + 0.32
    rect(slide, x, y, w, h, fill=CODE_BG, rounded=True)
    rect(slide, x, y + 0.12, 0.07, h - 0.24, fill=accent)
    paras = []
    for ln in lines:
        runs = []
        for part in re.split(r"(\[\[.*?\]\])", ln):
            if part.startswith("[["):
                runs.append((part[2:-2], {"color": accent, "bold": True}))
            elif part:
                runs.append((part, {"color": CODE_INK}))
        paras.append(runs or [(" ", {})])
    text(slide, x + 0.3, y + 0.16, w - 0.45, h - 0.3, paras, size=size, font=MONO, spacing=1.0, space_after=0)
    return y + h


def image(slide, path, x, y, w, h, align="center", valign="middle"):
    iw, ih = Image.open(path).size
    s = min(w / iw, h / ih)
    pw, ph = iw * s, ih * s
    px = {"center": x + (w - pw) / 2, "left": x, "right": x + w - pw}[align]
    py = {"middle": y + (h - ph) / 2, "top": y, "bottom": y + h - ph}[valign]
    slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(pw), Inches(ph))
    return px, py, pw, ph


def logo(slide, key, x, y, w, h, align="center"):
    return image(slide, LOGO / LOGOS[key], x, y, w, h, align=align)


def takeaway(slide, runs, y=6.3, size=26):
    text(slide, LX, y, CW, 0.6, [runs] if isinstance(runs, list) else [[(runs, {})]], size=size)


WPM = 145
CODE_PREFIX = ("psql ", "PGTZ=", "read ", "old=")


def spoken_seconds(script):
    """Speaking time of the words that are said aloud: no [actions], no typed commands."""
    said = [re.sub(r"\[[^\]]*\]", " ", p) for p in paragraphs(script)
            if not p.startswith(CODE_PREFIX)]
    return round(len(" ".join(said).split()) / WPM * 60)


def paragraphs(script):
    """Blank lines separate paragraphs; line breaks inside a paragraph are just wrapping."""
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", script.strip()) if p.strip()]


class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.n = 0
        self.seconds = 0
        self.log = []

    def slide(self, title, who, seconds, script, engine=None, number=True, parts=None, label=None, extra=0):
        """seconds=None: spoken words at WPM, plus `extra` seconds for on-screen actions in the demo."""
        self.n += 1
        if seconds is None:
            seconds = spoken_seconds(script) + extra
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(BG)
        key, default_label = SPEAKER[who]
        parts = parts or {PERSON[who]: seconds}
        assert sum(parts.values()) == seconds, (self.n, parts, seconds)
        label = label or (default_label if len(parts) == 1 else
                          ", ".join(f"{p} {t} s" for p, t in parts.items()))
        if title:
            rect(s, LX, 0.45, 0.42, 0.07, fill=COL[engine or key])
            text(s, LX, 0.6, CW - 2.2, 0.75, [title], size=36, font=SEMI, color=COL[engine] if engine else INK,
                 spacing=1.0)
        if engine:
            logo(s, engine, LX + CW - 2.4, 0.3, 2.4, 0.95, align="right")
        if number:
            text(s, LX, 7.0, 0.5, 0.3, [str(self.n)], size=14, color=MUTED)
            text(s, LX + 0.5, 7.0, 6, 0.3, [f"{OWNER[key]}  ·  {NAME[key]}"], size=14, color=MUTED)
        paras = paragraphs(script)
        s.notes_slide.notes_text_frame.text = "\n".join([f"Speaker: {label}", f"Target: {seconds} s", ""] + paras)
        self.seconds += seconds
        self.log.append({"n": self.n, "title": title or "LogETL (title slide)", "label": label,
                         "seconds": seconds, "parts": parts, "paras": paras})
        return s


def engine_slide(d, key, who, seconds, script, dia, path, lines, line_take):
    """Shared layout of the four engine slides (10, 12, 14, 16): logo in the title row, diagram large, up to 4 code lines, takeaway."""
    s = d.slide(NAME[key], who, seconds, script, engine=key)
    image(s, DIA / dia, LX, TOP, CW, 2.95)
    code(s, LX, 4.45, SAFE, lines, COL[key], path=path)
    takeaway(s, line_take, y=6.4)
    return s


def mmss(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def demo_slide(d, key, who, script, batch, batches, avg, stored, steps, extra):
    """Title card of an engine demo: the steps the viewer will see on the left, the run settings on the right."""
    s = d.slide(f"{NAME[key]} demo", who, None, script, engine=key, extra=extra)
    text(s, LX, 1.6, 6.4, 0.5, ["On screen, in the web UI"], size=24, font=SEMI)
    gap = 0.88 if len(steps) <= 4 else 0.74
    for i, (lab, body) in enumerate(steps):
        y = 2.25 + i * gap
        rect(s, LX, y + 0.04, 0.56, 0.56, fill=COL[key], shape=MSO_SHAPE.OVAL)
        text(s, LX, y + 0.1, 0.56, 0.45, [str(i + 1)], size=22, font=SEMI, color="FFFFFF", align=PP_ALIGN.CENTER)
        text(s, LX + 0.8, y, 2.3, 0.6, [lab], size=26, font=SEMI, color=COL[key])
        text(s, LX + 3.1, y + 0.05, 3.9, 0.6, [body], size=22)
    x, w = 7.7, 2.75
    rect(s, x, 1.6, w, 3.75, fill=TINT[key], line=COL[key], rounded=True, lw=2)
    rows = [("batch size", batch), ("batches", batches), ("average batch", avg), ("stored mean", stored)]
    for i, (lab, val) in enumerate(rows):
        y = 1.8 + i * 0.86
        text(s, x + 0.3, y, w - 0.5, 0.35, [lab], size=18, color=MUTED)
        text(s, x + 0.3, y + 0.33, w - 0.5, 0.5, [val], size=26, font=SEMI)
    text(s, LX, 6.2, SAFE, 0.5, ["Recorded live in the web UI; the wait while it runs is cut out."], size=20,
         color=MUTED)
    return s


CHECKLIST = """## How we record

Each person records only their own parts, alone, and the clips are joined in slide order. Each engine slide is
followed directly by the same person's demo clip.

| clip | slides | who | what |
|---|---|---|---|
| 1 | 1 to 3 | Parikshith | title, team and plan, task, architecture (slides) |
| 2 | 4 to 6 | Lakshya | data, batching, one grammar (slides) |
| 3 | 7 to 9 | Lohith | results in PostgreSQL, is it correct? (slides), then the web UI tour (screen) |
| 4 | 10 and 11 | Sahasra | MongoDB (slide), then the MongoDB demo (screen) |
| 5 | 12 and 13 | Lohith | Hive (slide), then the Hive demo (screen) |
| 6 | 14 and 15 | Lakshya | MapReduce (slide), then the MapReduce demo (screen) |
| 7 | 16 and 17 | Parikshith | Pig (slide), then the Pig demo (screen) |
| 8 | 18 to 21 | Sahasra | experiments, comparison, conclusions (slides) |

- [ ] Same deck file for everyone, in slide show mode, 16:9, recorded at 1920x1080 as MP4.
- [ ] Webcam on for the whole clip, and your name visible (it is in the footer of every slide; in screen recordings,
      use the recorder's name label). The bottom-right corner of every slide is empty for the webcam.
- [ ] Your slide clip starts with your introduction. Your last clip ends with your hand-over line, so the joined video
      flows without anyone else in your clip.
- [ ] Read your notes aloud once before recording; the target time of each slide is under its title below.
- [ ] Quiet room, notifications off.

## The demos (slides 9, 11, 13, 15, 17)

Each owner records their own demo on their own laptop, narrating, with webcam and a name label on. That laptop
needs the stack installed once (`setup/README.md`; 16 GB RAM, 10 GB of it for WSL).

- [ ] In Ubuntu, in the project folder: `bash setup/start_services.sh all`, then `source setup/env.sh`, then
      `./logetl.sh status`: all four engines READY. Then `bash ui/run_ui.sh` and open <http://localhost:8501>,
      zoomed to 125 %.
- [ ] One run at a time. Batch sizes: MongoDB 100,000 (about 4 to 5 min), Hive 1,000,000 (about 7 to 8 min),
      MapReduce 1,000,000 (about 3 to 4 min), Pig 1,000,000 (about 5 min).
- [ ] Press Run on camera, show a few seconds of progress, then cut the wait in editing. While a run is going, do
      not click, scroll or leave the Run page (that stops the run).
- [ ] The runtime on screen will differ a little from the stored numbers. Read what is on screen; the numbers in
      the slides come from the stored runs.
- [ ] Hive demo: a terminal (font 16 pt or more, after `source setup/env.sh`) with the three commands of slide 13
      typed in advance, so only Enter and the run ID are typed on camera.
- [ ] Pig demo: before recording, check that the Compare page, section 4 (it follows the batch size of section 3,
      1,000,000 by default), lists all four engines.
- [ ] Charger plugged in, other apps closed.
"""


def write_script(d):
    out = ["# LogETL Phase 2 video: speaker script", "",
           "Generated by `docs/presentation/build_final_deck.py` from the speaker notes in `LogETL_Final_Deck.pptx`. "
           "Do not edit by hand: change the notes in the builder and run it again.", "",
           f"Total: {d.n} slides, {mmss(d.seconds)} ({d.seconds} s). [Square brackets] are actions, not spoken.", "",
           CHECKLIST, "## Slide by slide", ""]
    for e in d.log:
        out += [f"### {e['n']} · {e['title']}", "", f"**Speaker:** {e['label']}  ·  **Target:** {e['seconds']} s", ""]
        for p in e["paras"]:
            if p.startswith(CODE_PREFIX):
                out += ["```bash", p, "```", ""]
            else:
                out += [p, ""]
    out += ["## Per person", "", "| person | slides | time |", "|---|---|---|"]
    for person in PEOPLE:
        slides = [str(e["n"]) for e in d.log if person in e["parts"]]
        total = sum(e["parts"].get(person, 0) for e in d.log)
        out.append(f"| {person} | {', '.join(slides)} | {mmss(total)} ({total} s) |")
    SCRIPT_OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def build():
    d = Deck()

    # ================================================================== COMMON PART
    # ------------------------------------------------------------------ Parikshith: slides 1 to 3
    # 1 ------------------------------------------------------------------ title, team and plan
    s = d.slide(None, "S1", None, """
[Parikshith's recording, part 1: slides 1 to 3. Webcam on, name visible.]

Hi everyone. We're Groups 4 and 29, and this is our project, LogETL. I'm Parikshith Aithal.

Each of us owns one engine. In Phase 1, Sahasra built MongoDB and Lohith built Hive. In Phase 2, Lakshya built
MapReduce and I built Pig, along with the setup scripts, the run controller and the web UI.

Here's the plan. Slides 2 to 9 cover what all four engines share. I explain the task and the architecture, Lakshya
the data, the batches and the grammar, and Lohith how the results are stored and checked, with a tour of our web UI.
Then each engine gets one slide and a short demo, in the order we built them: MongoDB, Hive, MapReduce and Pig.
Sahasra closes with our experiments and what we learned.
""", number=False)
    rect(s, 0, 0, 0.28, 7.5, fill=COL["shared"])
    for i, k in enumerate(["mongo", "hive", "mr", "pig"]):
        rect(s, 0, i * 1.875, 0.28, 1.875, fill=COL[k])
    text(s, LX + 0.2, 0.75, 7.5, 1.3, ["LogETL"], size=80, font=SEMI, color=COL["shared"])
    text(s, LX + 0.2, 2.15, 8.2, 1.1, ["Multi-pipeline ETL and reporting", "for web server logs"], size=30,
         spacing=1.0, space_after=0)
    text(s, LX + 0.2, 3.4, 8.2, 0.5, ["DAS 839 NoSQL Systems  ·  Phase 2  ·  Groups 4 and 29"], size=22,
         color=MUTED)
    for i, (roll, name, k) in enumerate(TEAM):
        y = 4.35 + i * 0.68
        rect(s, LX + 0.2, y + 0.1, 0.09, 0.42, fill=COL[k])
        text(s, LX + 0.5, y, 4.2, 0.6, [name], size=24, font=SEMI)
        text(s, LX + 4.6, y + 0.03, 1.9, 0.6, [roll], size=22, color=MUTED)
        text(s, LX + 6.5, y, 1.8, 0.6, [NAME[k]], size=24, font=SEMI, color=COL[k])
    rect(s, 9.15, 0.75, 3.6, 4.45, fill="FFFFFF", line=LINES, rounded=True)
    logo(s, "pig", 9.4, 0.95, 1.5, 1.45)
    logo(s, "hive", 11.0, 0.95, 1.5, 1.45)
    logo(s, "mr", 9.4, 2.6, 3.1, 0.7)
    logo(s, "mongo", 9.4, 3.45, 3.1, 0.95)
    text(s, 9.15, 4.5, 3.6, 0.5, ["+ PostgreSQL for results"], size=22, color=COL["pg"], align=PP_ALIGN.CENTER)

    # 2 ------------------------------------------------------------------ task
    s = d.slide("The task", "S1", None, """
Our input is two raw log files from NASA's Kennedy Space Center web server, one for July and one for August 1995.
The user picks one engine, Pig, MapReduce, Hive or MongoDB, and a batch size. That engine then cleans every line and
answers three questions.

The first is about daily traffic: how many requests and bytes for each date and status code. The second is the top
20 most requested pages, with their bytes and how many different hosts asked for them. And the third is about
errors: for every hour of every day, how many requests failed, out of how many, and from how many hosts.

Every result is saved in PostgreSQL.

The rule at the bottom matters most: only the engine changes. Same input, same batches, same queries, so any
difference we measure comes from the engine.
""")
    cards = [("shared", "2", "log files", "July and August 1995"),
             ("pig", "1", "engine", "per run, any of the four"),
             ("hive", "3", "queries", "traffic, top 20, errors"),
             ("pg", "1", "database", "PostgreSQL, then the report")]
    cw4 = (CW - 3 * 0.35) / 4
    for i, (k, num, lab, sub) in enumerate(cards):
        x = LX + i * (cw4 + 0.35)
        rect(s, x, 1.75, cw4, 3.55, fill=TINT[k], line=COL[k], rounded=True, lw=2)
        text(s, x + 0.3, 1.95, cw4 - 0.5, 1.4, [num], size=88, font=SEMI, color=COL[k], spacing=0.9)
        text(s, x + 0.3, 3.35, cw4 - 0.5, 0.6, [lab], size=26, font=SEMI)
        text(s, x + 0.3, 4.05, cw4 - 0.5, 1.2, [sub], size=22, color=MUTED)
        if i < 3:
            text(s, x + cw4 + 0.02, 3.1, 0.35, 0.6, ["→"], size=30, color=MUTED, align=PP_ALIGN.CENTER)
    takeaway(s, [("Only the engine changes between runs.", {"font": SEMI})], y=5.85, size=28)

    # 3 ------------------------------------------------------------------ architecture
    s = d.slide("Architecture", "S1", None, """
Let's follow the data through the tool, from left to right.

The dashed box is our Python tool. First, the batcher reads the two compressed files and cuts them into batches of N
lines. It never looks inside a line, because parsing is the engine's job.

Then the adapter, in the middle, hands each batch to the engine you picked. Pig, MapReduce and Hive run on Hadoop, so
for them the batch becomes a file in HDFS. MongoDB is a database server, so there the batch goes into a collection.
All the cleaning and counting happens inside the engine; Python only moves raw lines in and results out.

The results come back, and the loader checks them and saves all three to PostgreSQL in one transaction.

[point at the note on the left] This note is the key idea: the adapter is the only part that changes between
engines. All four have the same four methods, so switching engines swaps just that one box.

Next, Lakshya explains the data.
""")
    image(s, DIA / "D01_architecture.png", LX, TOP, CW, BOTTOM - TOP)

    # ------------------------------------------------------------------ Lakshya: slides 4 to 6
    # 4 ------------------------------------------------------------------ data
    s = d.slide("The data", "S2", None, """
[Lakshya's recording, part 1: slides 4 to 6. Webcam on, name visible.]

Hi, I'm Lakshya Jain. I built the MapReduce pipeline, plus the batcher and the shared grammar.

The data is two months of requests to NASA's web server, about three and a half million lines, a bit more in July
than in August.

Real logs are messy, so before writing any parser we counted the unusual lines. Almost thirty-four thousand lines
have a dash where the byte count should be. Over twelve hundred have the protocol stuck to a header. A few have a
quote inside the request, and seven even contain an invisible control character.

[point at the red box] And exactly one line is truly broken: the very last line of July, alyssa.p, cut off after
eight characters. We don't throw it away. Every engine counts it as malformed and keeps its text.
""")
    text(s, LX, 1.65, 6.0, 1.2, ["3,461,613"], size=72, font=SEMI, color=COL["shared"])
    text(s, LX, 2.9, 6.0, 0.5, ["log lines, July and August 1995"], size=24, color=MUTED)
    for i, (f, n) in enumerate([("Jul95.gz", "1,891,715"), ("Aug95.gz", "1,569,898")]):
        y = 3.75 + i * 0.62
        text(s, LX, y, 2.6, 0.5, [f], size=22, font=MONO)
        text(s, LX + 2.6, y, 2.4, 0.5, [n], size=24, align=PP_ALIGN.RIGHT)
        hline(s, LX, y + 0.55, 5.0)
    text(s, 7.0, 1.75, 5.7, 0.5, ["irregular lines"], size=24, color=MUTED)
    cases = [("33,904", "bytes field is a dash"), ("1,235", "protocol glued to a header"),
             ("279", "protocol token HTTP/V1.0"), ("32", "a quote inside the request"),
             ("7", "a 0x01 byte in the line")]
    for i, (n, t) in enumerate(cases):
        y = 2.35 + i * 0.6
        text(s, 7.0, y, 1.35, 0.5, [n], size=24, font=SEMI, align=PP_ALIGN.RIGHT)
        text(s, 8.6, y, 4.2, 0.5, [t], size=24)
    rect(s, LX, 5.55, SAFE, 0.9, fill=TINT["bad"], line=COL["bad"], rounded=True, lw=1.5)
    text(s, LX + 0.35, 5.72, SAFE - 0.6, 0.7, [[("1 line cannot be parsed:  ", {"font": SEMI, "color": COL["bad"]}),
                                               ("alyssa.p", {"font": MONO, "color": COL["bad"]}),
                                               ("   kept, never dropped", {"color": INK})]], size=24)

    # 5 ----------------------------------------------------------------- batching
    s = d.slide("Batching", "S2", None, """
Batching works the same way for all four engines. The batcher reads July and then August as one long stream, and
starts a new batch every N lines. With one million lines per batch, we get four batches. The last one is smaller, but
it still counts, so the average batch size is the total divided by four, about 865 thousand.

[point at the red line] July ends inside batch 2, which is fine: the batcher only counts lines.

[point at the lines at the bottom] The subtle part is that the results are cumulative. A page can miss the top 20 in
every single batch and still be in the top 20 overall, and the same host can appear in several batches. So batch
results can't simply be added up. Instead, a result with batch ID b covers batches 1 to b, and the final answer is
the one with the last batch ID.
""")
    image(s, DIA / "D04_batching.png", LX, TOP, CW, BOTTOM - TOP)

    # 6 ----------------------------------------------------------------- grammar
    s = d.slide("One grammar", "S2", None, """
Every batch reaches the engine as raw text, so all four engines must agree on exactly which lines are valid. That's
why we wrote the rule just once, in spec.py.

At the top is the first line of July. A line is valid only if the whole line matches the first pattern, and from its
groups we build our nine fields. On the right, alyssa.p doesn't match, so it's marked malformed: kept, but left out
of the queries.

The second pattern splits the request into its parts. We copy both patterns, character for character, into the Pig,
Java, HiveQL and MongoDB code, and a test fails if even one character is different.

[point at the highlighted marks] These two small marks, at the start and the end, matter more than they look. Java
and MongoDB treat line breaks and control characters slightly differently, and these marks make both read every line
the same way.

That's the input side. Lohith now explains where the results go, and how we know they're right.
""")
    image(s, DIA / "D03_parsing.png", LX, TOP, CW, 2.9)
    code(s, LX, 4.42, SAFE, [
        "LINE_REGEX = (",
        r" r'[[(?s)]]^(\S+) \S+ \S+ \[(\d{2})/'",
        r" r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/'",
        r" r'(\d{4}):(\d{2}):(\d{2}:\d{2}) [+-]\d{4}\] " + '"(.*)"' + r" (\d{3})(?: (\d+|-))?[[\z]]')",
        "REQUEST_REGEX = (",
        r" r'[[(?s)]]^\s*(?:(\S+)(?:\s+(\S+))?(?:.*?\s(HTTP/\d+\.\d+))?)?.*[[\z]]')"],
        COL["shared"], path="logetl/spec.py, copied into all four engines and checked by a test")

    # ------------------------------------------------------------------ Lohith: slides 7 to 9
    # 7 ----------------------------------------------------------------- schema
    s = d.slide("Results in PostgreSQL", "S3", None, """
[Lohith's recording, part 1: slides 7 and 8, then slide 9 and the web UI tour on screen. Webcam on, name visible.]

Hi, I'm Lohith Pasumarthi. I built the Hive pipeline, the PostgreSQL schema and loader, and the tests that check
every engine.

Whichever engine runs, its results land in the same PostgreSQL tables, and that's what the report reads.

In the middle is etl_run, with one row per run: the engine, the status, the batch size, the number of batches, the
average batch size and the runtime. Those are exactly the run statistics the report has to show.

Around it are the details. etl_batch has one row per batch, with its line count and its time. query_execution has
one row per query. malformed_record keeps the raw text of every line that didn't parse. And each query has its own
result table, where every row also records the engine, the run ID, the batch ID and when it was executed.

The loader saves all three query results in one transaction, so either the whole result is stored or nothing is. The
run's timer stops exactly when that transaction commits.

[point at the code at the bottom] These two checks are our safety net, and PostgreSQL enforces them itself. In every
batch, valid plus malformed lines must equal the batch size, and a run can only be marked successful if its totals
add up too. So if an engine ever lost a line, the database would refuse the run.
""")
    image(s, DIA / "D09_schema.png", LX, TOP, CW, 3.45)
    code(s, LX, 5.0, SAFE, [
        "[[CHECK]] (status <> 'SUCCESS' OR",
        "       (valid_records + malformed_records = total_records))",
        "[[CHECK]] (valid_records + malformed_records = batch_size)"],
        COL["pg"], path="sql/schema.sql: etl_run, then etl_batch")

    # 8 ----------------------------------------------------------------- correctness
    s = d.slide("Is it correct?", "S3", None, """
Four engines in four languages need proof that they give the same answers, so we built five layers of checks.

The top three prevent differences: the same batches, the same two patterns, and the same rules, for example that
ties in the top 20 are broken by the path, and that status codes 400 to 599 count as errors.

The bottom two detect differences. Comparing the engines only with each other isn't enough, because two of them could
be wrong in the same way. So we also wrote an oracle: a separate, plain Python version of the rules that no engine
uses. The selftest pushes 39 tricky lines through all four engines and compares each result with the oracle. Verify
does the same for full runs, row by row. All 74 successful full-data runs match the oracle exactly.
""")
    image(s, DIA / "D10_correctness.png", LX, TOP, CW, BOTTOM - TOP)

    # 9 ----------------------------------------------------------------- web UI tour
    s = d.slide("The web UI", "S3", None, """
Now the tool itself. Everything we just described sits behind this web UI.

[Screen recording on Lohith's laptop, webcam and the name label "Lohith Pasumarthi" visible. Browser on the Overview
page.]

The Overview page shows the data at a glance: the log records, the two raw files, the one malformed line, and how
many stored runs equal the oracle.

[Click Run in the sidebar.]

On the Run page you choose exactly one engine and a batch size. On the right it shows what will happen: the batches,
the average batch size and the expected time. Each of us uses this page in our demo.

[Click Results.]

Results shows any stored run: the runtime, the batch statistics and the three queries.

[Click Engines.]

Engines explains each engine, with its measured costs and its real code.

[Click Compare.]

Compare puts all four engines side by side.

[Click System, then "Check the four engines". Cut the wait in editing.]

And System checks the engines. All four are READY.

Now each of us shows our own engine, starting with the first one we built. Over to Sahasra, with MongoDB.
""", extra=10)
    shot = Image.open(FIG / "ui_app_run.png").crop((0, 30, 2250, 800))   # the Run page, without the empty bottom
    buf = io.BytesIO()
    shot.save(buf, "PNG")
    sw = 10.6                     # bottom edge stays above the camera corner
    sh = sw * shot.height / shot.width
    rect(s, LX - 0.02, 1.48, sw + 0.04, sh + 0.04, line=LINES)
    s.shapes.add_picture(buf, Inches(LX), Inches(1.5), Inches(sw), Inches(sh))
    pages = [("Overview", "the data, how a run works"), ("Run", "one engine, one batch size"),
             ("Results", "runtime, batches, Q1 to Q3"), ("Engines", "costs and the real code"),
             ("Compare", "the four side by side"), ("System", "all four engines READY")]
    pw = SAFE / 3
    for i, (lab, body) in enumerate(pages):
        x, y = LX + (i % 3) * pw, 5.32 + (i // 3) * 0.78
        rect(s, x, y + 0.06, 0.09, 0.68, fill=COL["pg"])
        text(s, x + 0.25, y, pw - 0.3, 0.4, [lab], size=20, font=SEMI, color=COL["pg"])
        text(s, x + 0.25, y + 0.38, pw - 0.3, 0.4, [body], size=17)

    # ================================================================== THE FOUR ENGINES
    # 10 ----------------------------------------------------------------- MongoDB
    engine_slide(d, "mongo", "S4", None, """
[Sahasra's recording, part 1: slide 10, then the MongoDB demo. Webcam on, name visible.]

Hi, I'm Abbareddy Sahasra. I built the MongoDB pipeline and ran all of our experiments.

MongoDB is the odd one out: it isn't Hadoop, it's a database server that's already running. First we insert a
batch's raw lines, unchanged, into a staging collection.

Then a single aggregation pipeline parses them, right inside the server. $regexFind applies the same pattern as the
other engines and pulls out all the fields. $cond makes the decision: no match means a malformed document, and a
match becomes our nine fields. $merge saves them, and the staging collection is dropped.

The big difference is at the bottom. The server is already up, so nothing has to start for each batch. That's why an
extra batch costs MongoDB less than a second. Let me show you it running.
""", "D08_mongodb_etl.png", "pipelines/mongodb/etl_parse_batch.json (abridged)", [
        '{"$project": {"m": {"[[$regexFind]]": {"input": "$raw", "regex": LINE_REGEX}}}},',
        '{"[[$replaceWith]]": {"[[$cond]]": [<no match>, <malformed doc>, <9 fields>]}},',
        '{"[[$merge]]": {"into": "__PARSED_COLL__", "on": "_id", ...}}'],
        [("An extra batch adds ", {}), ("0.9 s", {"font": SEMI, "color": COL["mongo"]}), (" on MongoDB", {})])

    # 11 ----------------------------------------------------------------- MongoDB demo
    demo_slide(d, "mongo", "S4", """
[Sahasra's demo: screen recording, webcam and the name label "Abbareddy Sahasra" visible. Browser
on the Run page.]

I'll pick MongoDB with a small batch size, one hundred thousand lines. That means 35 batches of about 99 thousand
lines each.

[Press Run. Show a few seconds of progress, then cut the wait.]

While it runs, the page counts the batches, the records and the malformed lines. Each bar is one batch, and the bars
stay short and even, because MongoDB starts nothing new per batch.

[The run has finished: the green banner. Scroll down a little.]

It's finished, and the banner gives the runtime. This chart compares it with the other engines' stored runs at this
batch size: with 35 batches, Hadoop takes several times longer.

[Scroll to the report, open the Q3 tab.]

And query 3: the worst error hour was 2 a.m. on the 7th of August, with 11.5 percent of requests failing.

That's MongoDB. Next, Lohith with Hive.
""", "100,000", "35", "98,903", "257.6 s",
        [("Choose", "MongoDB and 100,000"), ("Run", "35 batches, even bars"), ("Compare", "with the stored runs"),
         ("Q3", "the worst error hour")], extra=10)

    # 12 ----------------------------------------------------------------- Hive
    engine_slide(d, "hive", "S3", None, """
[Lohith's recording, part 2: slide 12, then the Hive demo. Webcam on, name visible.]

Hi again, I'm Lohith. My engine is Hive, which lets you write SQL and turns each statement into MapReduce jobs on
Hadoop.

Each batch file in HDFS is attached to a table, raw_logs, as a new partition. That's only a metadata step, so no data
is copied.

raw_logs has just one column, the whole line, on purpose. Hive's default reader splits lines at the control
character 0x01, which seven real lines contain, so it would cut them in half and call them malformed. Our reader
keeps each line whole, and the pattern does the splitting.

The ETL is one HiveQL statement that reads the batch once and writes three tables in the same pass: the valid
records, the malformed lines and the batch counts. HiveQL can't return every group of a match at once, so the pattern
appears 13 times, once to test the line and once per field, and our test checks every copy.

The queries are plain SQL. At four batches, Hive runs eight YARN jobs: one per batch for the ETL, one for query 1,
two for query 2 and one for query 3.

[point at the note under the arrow] The cost is startup. Every step starts a new Hive session, with its own JVM and
query plan. At one million lines per batch, that's about 76 seconds of ETL per batch. Let me run it.
""", "D07_hive_etl.png", "pipelines/hive/etl_batch.hql (abridged)", [
        "[[FROM]] (SELECT line, line RLIKE '...' AS ok, regexp_extract(...) ...) src",
        "[[INSERT OVERWRITE TABLE parsed_logs]]    ... SELECT host, ... WHERE ok",
        "[[INSERT OVERWRITE TABLE malformed_logs]] ... SELECT line WHERE NOT ok",
        "[[INSERT OVERWRITE TABLE batch_stats]]    ... SELECT COUNT(*), ..."],
        [("76.0 s", {"font": SEMI, "color": COL["hive"]}), (" of ETL per batch at N = 1,000,000", {})])

    # 13 ----------------------------------------------------------------- Hive demo
    demo_slide(d, "hive", "S3", """
[Lohith's demo: screen recording on his laptop, webcam and the name label "Lohith Pasumarthi" visible. Browser on the
Run page; terminal with the three commands below typed in advance.]

I'll pick Hive with one million lines per batch: four batches, about 865 thousand lines on average, and around seven
minutes expected.

[Press Run. Show a few seconds of progress, then cut the wait.]

The timer runs from the first input read until PostgreSQL commits the results, the same for all four engines.

[The run has finished: the green banner.]

It's finished. The banner gives the run ID and the runtime, and everything below is read back from PostgreSQL. Each
batch took around a minute, mostly Hive starting up.

[Scroll to the report.]

The report shows what the project asks for: the runtime, the batch size, the number of batches and the average batch
size.

[Click the Q1 tab, then the Q2 tab.]

Each query has a tab with a chart and the rows, and the caption names the engine, run ID, batch ID and execution
time. The busiest day was the 13th of July, with about 134 thousand requests, and the top page is a small NASA logo,
requested over 208 thousand times.

[Click the Batches tab.]

The Batches tab lists each batch's line range, valid and malformed counts, and time. Batch 2 holds the one malformed
line.

[Switch to the terminal. Press Enter on the first command and type the run ID, then Enter on the other two.]

read -rp 'Live run ID: ' run_id

psql -X -P pager=off "$LOGETL_PG_DSN" -c "SELECT run_id, pipeline, batch_size, num_batches, avg_batch_size, round(runtime_seconds::numeric, 1) AS runtime_s FROM etl_run WHERE run_id = $run_id;"

And here's the same run, straight from PostgreSQL.

PGTZ="$TZ" psql -X -P pager=off "$LOGETL_PG_DSN" -c "SELECT pipeline, run_id, batch_id, executed_at, rank, resource_path, request_count FROM v_final_q2 WHERE run_id = $run_id ORDER BY rank LIMIT 5;"

And query 2's top five, each row tagged with the engine, the run, the batch and the execution time.

That's Hive. Next, Lakshya with MapReduce.
""", "1,000,000", "4", "865,403", "443.9 s",
        [("Choose", "Hive and 1,000,000"), ("Run", "4 batches, timed"), ("Report", "runtime and batch figures"),
         ("Q1 to Q3", "rows with run and batch ID"), ("psql", "rows straight from psql")], extra=15)

    # 14 ----------------------------------------------------------------- MapReduce
    engine_slide(d, "mr", "S2", None, """
[Lakshya's recording, part 2: slide 14, then the MapReduce demo. Webcam on, name visible.]

Hi again, I'm Lakshya. My engine is MapReduce, where we write everything ourselves, in Java. Parsing is a map-only
job per batch: each mapper checks a line against the pattern and writes it out as valid or malformed.

The tricky part was query 2: counting distinct hosts per page without a huge host list in memory. [point at the
dashed box] So the key is the path, a tab, then the host. Hadoop sorts by the whole key but groups only by the path,
so one reduce call sees all the requests for a page with the hosts already sorted. Each time the host changes, that's
one more distinct host. A second job picks the top 20.

It took 597 lines of Java, by far the most, but it gave us exact control over sorting and grouping, and it was the
fastest Hadoop engine. Let me show you it running.
""", "D06_mapreduce_jobs.png", "TopResourcesJob.java (abridged)", [
        r'key.set(path + "\t" + c[1 + LogRecordParser.HOST]);',
        "job.[[setPartitionerClass]](CompositeKey.GroupPartitioner.class);",
        "job.[[setGroupingComparatorClass]](CompositeKey.GroupComparator.class);",
        "if (![[host.equals(prevHost)]]) { distinct++; prevHost = host; }"],
        [("597 lines of Java", {"font": SEMI, "color": COL["mr"]}), (", the most code of the four", {})])

    # 15 ----------------------------------------------------------------- MapReduce demo
    demo_slide(d, "mr", "S2", """
[Lakshya's demo: screen recording, webcam and the name label "Lakshya Jain" visible. Browser on
the Run page.]

I'll pick MapReduce with one million lines per batch, four batches, like the Hive demo.

[Press Run. Show a few seconds of progress, then cut the wait.]

[The run has finished: the green banner.]

It's finished, much faster than Hive. In our stored runs it took about 206 seconds at this batch size, less than half
of Hive's time.

[Click Engines in the sidebar, choose MapReduce, open the "Q2 · Top resources" code tab.]

This is the real Java code for query 2: the composite key, path plus host, and the reducer counting one more host
whenever the host changes.

[Click Compare. In section 2, choose MapReduce and Hive.]

And here is MapReduce against Hive: faster at every batch size.

That's MapReduce. Next, Parikshith with Pig.
""", "1,000,000", "4", "865,403", "206.0 s",
        [("Choose", "MapReduce and 1,000,000"), ("Run", "4 batches"), ("Engines", "the real Java code"),
         ("Compare", "MapReduce against Hive")], extra=10)

    # 16 ----------------------------------------------------------------- Pig
    engine_slide(d, "pig", "S1", None, """
[Parikshith's recording, part 2: slide 16, then the Pig demo. Webcam on, name visible.]

Hi again, I'm Parikshith. Pig lets you write a short dataflow script, and turns it into MapReduce jobs on Hadoop.

Pig reads each raw line as one string. The first step, REGEX_EXTRACT_ALL, checks the whole line against our shared
pattern. Then SPLIT sends the matching lines one way, and the rest to a malformed folder with their original text, so
nothing just disappears. After that, Pig builds our nine typed fields and stores them in HDFS.

Pig's strength is how short it is: just 74 lines, the least of all four. The catch is that every batch starts new
Hadoop jobs, which costs about 24 and a half seconds per extra batch. Let me show you it running.
""", "D05_pig_etl.png", "pipelines/pig/etl_batch.pig (abridged)", [
        "matched = FOREACH raw GENERATE line, [[REGEX_EXTRACT_ALL]](line, '...') AS f;",
        "[[SPLIT]] matched INTO valid IF f IS NOT NULL, malformed IF f IS NULL;",
        "bad = FOREACH malformed GENERATE line;",
        r"[[STORE]] bad INTO '$OUTPUT/malformed' USING PigStorage('\t');"],
        [("Each extra batch adds ", {}), ("24.5 s", {"font": SEMI, "color": COL["pig"]}),
         (" on Pig", {})])

    # 17 ----------------------------------------------------------------- Pig demo
    demo_slide(d, "pig", "S1", """
[Parikshith's demo: screen recording, webcam and the name label "Parikshith Aithal K V" visible.
Browser on the Run page.]

I'll pick Pig, again with one million lines per batch.

[Press Run. Show a few seconds of progress, then cut the wait.]

[The run has finished: the green banner. Scroll to the report and open the Q2 tab.]

It's finished. Here's query 2 from my run: the top 20 pages, with their bytes and their distinct hosts.

[Click Compare in the sidebar. Section 3 is already at 1,000,000, and section 4 follows it. Scroll down to section 4.]

This is the most important check. Section 4 takes the latest successful run of each engine at this batch size: the
record counts, the batches and all three query results are identical across all four engines.

[Scroll up to section 3.]

Section 3 shows where the time goes. On Hadoop, most of it is the batch ETL, and every query starts MapReduce jobs,
while MongoDB answers queries 1 and 3 in seconds.

That's Pig, and all four engines. Sahasra now shows what our experiments found.
""", "1,000,000", "4", "865,403", "306.1 s",
        [("Choose", "Pig and 1,000,000"), ("Run", "4 batches"), ("Q2", "the top 20 pages"),
         ("Compare", "same rows from all four")], extra=10)

    # ================================================================== RESULTS: Sahasra, slides 18 to 21
    # 18 ----------------------------------------------------------------- runtime chart
    s = d.slide("Runtime vs batch size", "S4", None, """
[Sahasra's recording, part 2: slides 18 to 21. Webcam on, name visible.]

Hi again, I'm Sahasra. For the experiments, we ran every engine at four batch sizes, from one million lines down to
one hundred thousand, three times each: 48 timed runs on the full data, one at a time, on a quiet machine.

On this chart, 4 batches means one million lines per batch, and 35 means one hundred thousand. Lower is better, and
each dot is the average of three runs.

As the batches get smaller, the three Hadoop engines climb steeply, to about three and a half to four times as long
at 35 batches. Hive goes from about 440 seconds to over 1,600. MongoDB stays almost flat, between about
225 and 260 seconds the whole way.

So with many small batches, MongoDB is clearly the fastest. With big batches, MapReduce and MongoDB are so close that
their ranges overlap, so we don't call a winner there.
""")
    image(s, DIA / "C19_runtime_chart.png", LX, TOP - 0.05, CW, 4.55, align="left")
    text(s, LX, 6.0, SAFE, 0.9, [[("48 timed runs: 4 engines × 4 batch sizes × 3 runs", {"font": SEMI})],
                                 [("4 to 35 batches: Hadoop 3.5 to 3.9× as long  ·  ", {}),
                                  ("MongoDB flat", {"font": SEMI, "color": COL["mongo"]})]],
         size=22, space_after=0)

    # 19 ----------------------------------------------------------------- cost per batch
    s = d.slide("Why small batches hurt Hadoop", "S4", None, """
On Hadoop, every batch is a brand-new job. In the top row, a JVM starts, YARN hands out containers, the work runs,
and the output goes to HDFS, and the next batch pays for all of it again. MongoDB, below, is a server that's already
running, so a batch is just an insert and an aggregation.

Fitting the runtime against the number of batches, each extra batch costs about 20 seconds on MapReduce, 25 on Pig
and almost 40 on Hive, but under one second on MongoDB. Even query 1, which returns only 295 rows, takes 32 and a
half seconds on Hive at one million lines per batch, against just over 2 on MongoDB, because Hive starts a whole
MapReduce job for it.
""")
    image(s, DIA / "D11_cost_per_batch.png", LX, TOP - 0.05, CW, 4.2)
    for x, num, c, lab in [(LX, "19.5 to 38.6 s", INK, "per extra batch on Hadoop"),
                           (LX + 5.3, "0.9 s", COL["mongo"], "per extra batch on MongoDB")]:
        text(s, x, 5.7, 4.6, 0.7, [num], size=40, font=SEMI, color=c)
        text(s, x, 6.35, 4.6, 0.45, [lab], size=22, color=MUTED)

    # 20 ----------------------------------------------------------------- comparison
    s = d.slide("Comparison", "S4", None, """
On correctness there's no difference between the engines: all four give exactly the same rows.

Pig was the easiest to write, 74 lines, and its dataflow style suits log cleaning. But every batch starts Hadoop
jobs, so small batches make it slow: over a thousand seconds at 35 batches.

MapReduce was the most work, 597 lines of Java, but it gave full control over sorting and grouping, and it was the
fastest Hadoop engine at every batch size, about 206 seconds at one million.

Hive let us write the queries in plain SQL, in 126 lines, but a new session for every step made it the slowest:
about 444 seconds at one million, and over 1,600 at 35 batches.

And MongoDB, in 96 lines, stores log lines naturally as documents and handled small batches by far the best, staying
between about 225 and 260 seconds.
""")
    cols = ["pig", "mr", "hive", "mongo"]
    data = [("N = 1,000,000", ["306.1 s", "206.0 s", "443.9 s", "232.5 s"]),
            ("N = 100,000", ["1,064.9 s", "803.6 s", "1,618.0 s", "257.6 s"]),
            ("per extra batch", ["24.5 s", "19.5 s", "38.6 s", "0.9 s"]),
            ("lines of code", ["74", "597", "126", "96"])]
    x0, lw_ = LX, 2.3
    cwc = (SAFE - lw_) / 4
    for j, k in enumerate(cols):
        x = x0 + lw_ + j * cwc
        rect(s, x + 0.05, 1.5, cwc - 0.1, 1.1, fill=TINT[k], rounded=True)
        logo(s, k, x + 0.15, 1.57, cwc - 0.3, 0.5)
        text(s, x + 0.05, 2.12, cwc - 0.1, 0.45, [NAME[k]], size=22, font=SEMI, color=COL[k], align=PP_ALIGN.CENTER)
    for i, (lab, vals) in enumerate(data):
        y = 2.78 + i * 0.7
        text(s, x0, y, lw_, 0.6, [lab], size=22, color=MUTED)
        for j, v in enumerate(vals):
            best = (i in (0, 1, 2) and v in ("257.6 s", "0.9 s")) or (i == 3 and v == "74")
            text(s, x0 + lw_ + j * cwc + 0.15, y, cwc - 0.2, 0.6, [v], size=26,
                 font=SEMI if best else SANS, color=COL[cols[j]] if best else INK)
        hline(s, x0, y + 0.64, SAFE)
    text(s, 10.75, 2.75, 1.98, 2.6, ["Same rows from all four.", "MapReduce and MongoDB overlap at 4 and 7 "
                                       "batches."], size=22, color=MUTED, space_after=12)

    # 21 ----------------------------------------------------------------- conclusions
    s = d.slide("Conclusions", "S4", None, """
We take away four things.

First, one tool can drive four very different engines. Only the adapter changes, and keeping everything else the
same is what makes the comparison fair.

Second, correctness came first. One grammar and identical batches mean all 74 verified runs match the oracle, so when
we compare runtimes, we're comparing the same work.

Third, on Hadoop every batch has a price, roughly 20 to 40 seconds for each extra one, against under a second on
MongoDB. So on Hadoop, bigger batches are much cheaper.

And fourth, the best engine depends on the job. For many small batches on one machine, MongoDB was the best. On
Hadoop, MapReduce was the fastest. And Pig needed the least code. We'd love to see how this changes on a real
multi-node cluster.

Everything is in our repository, at the link on the slide. Thanks for watching.
""")
    lines = [("One tool, four engines, only the adapter changes"),
             ("All 74 full-data runs match the oracle"),
             ("Each extra batch adds 19.5 to 38.6 s on Hadoop, 0.9 s on MongoDB"),
             ("MongoDB for small batches · MapReduce on Hadoop · Pig least code")]
    for i, t in enumerate(lines):
        y = 1.7 + i * 1.0
        rect(s, LX, y + 0.08, 0.62, 0.62, fill=COL["shared"], shape=MSO_SHAPE.OVAL)
        text(s, LX, y + 0.13, 0.62, 0.5, [str(i + 1)], size=22, font=SEMI, color="FFFFFF", align=PP_ALIGN.CENTER)
        text(s, LX + 1.0, y + 0.1, 10.8, 0.7, [t], size=25)
    text(s, LX, 6.05, CW, 0.6, [[("github.com/aithal007/Nosql_project", {"font": MONO, "color": COL["shared"]})]],
         size=26)

    d.prs.save(OUT)
    write_script(d)
    print(f"{OUT.name}: {d.n} slides, {d.seconds} s = {mmss(d.seconds)}")
    for person in PEOPLE:
        print(f"  {person}: {mmss(sum(e['parts'].get(person, 0) for e in d.log))}")


if __name__ == "__main__":
    build()
