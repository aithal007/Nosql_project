"""Draws the eleven deck diagrams as Excalidraw scenes (D01..D11) in one style.

    python docs/presentation/excalidraw/make_diagrams.py

Writes Dnn_name.excalidraw and a 2x Dnn_name.png next to this file. The PNG export runs Excalidraw itself in a
headless browser (render.cjs; needs Node, `npm i puppeteer-core` and Edge or Chrome). Content follows the report
figures (docs/report/report.tex) and the code; numbers come from results/RESULTS.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BG = "#FBFBF9"
INK, MUTED, LINES = "#1F2933", "#5F6B76", "#C9D1D9"
C = {"shared": "#3D5A80", "pig": "#B03A7A", "mr": "#2B6CB0", "hive": "#B4741A", "mongo": "#2F7D4F",
     "pg": "#6A4C93", "bad": "#B33A3A", "muted": MUTED, "ink": INK}
FILL = {"shared": "#ECEFF3", "pig": "#F7EBF2", "mr": "#EAF0F7", "hive": "#F7F1E8", "mongo": "#EAF2ED",
        "pg": "#F0EDF4", "bad": "#F7EBEB", "muted": "#F2F4F6", "white": "#FFFFFF", "ink": "#F2F4F6"}
# mid tints: the colour of hachure / cross-hatch strokes inside engine boxes
HATCH = {"pig": "#DDA9C6", "mr": "#A9C4E3", "hive": "#E3C69C", "mongo": "#A8D0B6", "pg": "#C9BADD",
         "shared": "#B7C4D6", "bad": "#E3AFAF"}
HAND, MONO = 5, 3          # Excalifont (hand-written) and Cascadia (code)
SANS = HAND                # older diagram functions still say SANS
ROUGH = 1                  # "artist"
SEED = [1000]


def _seed():
    SEED[0] += 7
    return SEED[0]


class Scene:
    def __init__(self):
        self.els: list[dict] = []
        self.n = 0

    def _id(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def rect(self, x, y, w, h, c="shared", fill=None, style="solid", dashed=False, sw=2, round_=True):
        """fill: None = light tint of c, "none" = transparent, else a FILL key or colour.
        style: solid | hachure | cross-hatch (hatch strokes use the mid tint of c)."""
        if fill == "none":
            bg = "transparent"
        elif style in ("hachure", "cross-hatch"):
            bg = HATCH.get(fill or c, fill or HATCH["shared"])
        else:
            bg = FILL.get(fill or c, fill or "transparent")
        self.els.append({"type": "rectangle", "id": self._id("r"), "x": x, "y": y, "width": w, "height": h,
                         "strokeColor": C.get(c, c), "backgroundColor": bg, "fillStyle": style,
                         "strokeWidth": sw, "roughness": ROUGH, "seed": _seed(),
                         "strokeStyle": "dashed" if dashed else "solid",
                         "roundness": {"type": 3} if round_ else None})

    def text(self, t, x=None, y=None, size=30, color=INK, font=HAND, cx=None, cy=None, align="left", right=None):
        cd = {k: v for k, v in (("cx", cx), ("cy", cy), ("right", right)) if v is not None}
        e = {"type": "text", "id": self._id("t"), "x": x if x is not None else (cx or right or 0),
             "y": y if y is not None else (cy or 0), "text": t, "fontSize": size, "fontFamily": font,
             "strokeColor": C.get(color, color), "textAlign": align, "roughness": ROUGH}
        if cd:
            e["customData"] = cd
        self.els.append(e)

    def box(self, x, y, w, h, title, sub=None, c="shared", ts=36, ss=30, fill=None, style="solid", tfont=HAND,
            sfont=HAND, dashed=False, tcolor=None, sw=2):
        self.rect(x, y, w, h, c, fill, style=style, dashed=dashed, sw=sw)
        cx = x + w / 2
        if sub:
            nsub = sub.count("\n") + 1
            gap = 4
            total = ts * 1.25 + gap + ss * 1.25 * nsub
            top = y + (h - total) / 2
            self.text(title, cx=cx, cy=top + ts * 1.25 / 2, size=ts, color=tcolor or INK, font=tfont, align="center")
            self.text(sub, cx=cx, cy=top + ts * 1.25 + gap + ss * 1.25 * nsub / 2, size=ss, color=MUTED,
                      font=sfont, align="center")
        else:
            self.text(title, cx=cx, cy=y + h / 2, size=ts, color=tcolor or INK, font=tfont, align="center")

    def arrow(self, pts, c=MUTED, dashed=False, head=True, sw=2, start_head=False, curved=False):
        x0, y0 = pts[0]
        rel = [[px - x0, py - y0] for px, py in pts]
        xs, ys = [p[0] for p in rel], [p[1] for p in rel]
        self.els.append({"type": "arrow", "id": self._id("a"), "x": x0, "y": y0, "points": rel,
                         "width": max(xs) - min(xs), "height": max(ys) - min(ys),
                         "strokeColor": C.get(c, c), "strokeWidth": sw, "roughness": ROUGH, "seed": _seed(),
                         "strokeStyle": "dashed" if dashed else "solid",
                         "roundness": {"type": 2} if curved else None,
                         "startArrowhead": "arrow" if start_head else None,
                         "endArrowhead": "arrow" if head else None})

    def line(self, pts, c=MUTED, dashed=False, sw=2):
        self.arrow(pts, c, dashed, head=False, sw=sw)

    def note(self, t, x, y, to, via, c=INK, size=30):
        """A hand-written annotation at (x, y) with a curved arrow from `via[0]` through `via[1]` to `to`."""
        self.text(t, x=x, y=y, size=size, color=c)
        self.arrow([via[0], via[1], to], c=c, curved=True)


# Sizing rule (v2): every diagram is laid out so that on its slide the scene shows at about 110 px per inch or
# less. Then 28 px reads as 18 pt and more. Titles 36 to 40 px, labels and annotations 30 px.
T, S = 36, 30


# ---------------------------------------------------------------- D01 architecture
def d01():
    s = Scene()
    PX, PW, BH = 330, 400, 96
    ys = [80, 206, 332]
    s.rect(PX - 30, 50, PW + 50, 400, "shared", "none", dashed=True)
    s.text("LogETL  (Python)", x=PX - 30, y=0, size=36, color="shared")
    s.box(PX, ys[0], PW, BH, "Batcher", "cuts N lines", ts=T, ss=S)
    s.box(PX, ys[1], PW, BH, "Adapter", "same 4 methods", "shared", ts=T, ss=S, sw=4)
    s.box(PX, ys[2], PW, BH, "Loader", "one transaction", ts=T, ss=S)
    for a, b in zip(ys, ys[1:]):
        s.arrow([(PX + PW / 2, a + BH), (PX + PW / 2, b)])
    s.box(0, ys[0], 230, BH, "Jul95.gz", "Aug95.gz", "muted", ts=30, ss=30, tfont=MONO, sfont=MONO)
    s.arrow([(230, ys[0] + BH / 2), (PX, ys[0] + BH / 2)])
    EX, EW = 980, 380
    s.rect(EX, 110, EW, 300, "ink", "none", sw=3)
    s.text("selected engine", cx=EX + EW / 2, y=122, size=36, color=INK, align="center")
    for i, (k, name) in enumerate([("pig", "Pig"), ("mr", "MapReduce"), ("hive", "Hive"), ("mongo", "MongoDB")]):
        s.box(EX + 40, 178 + i * 56, EW - 80, 48, name, None, k, ts=32, style="hachure", tcolor=C[k])
    s.arrow([(PX + PW, ys[1] + 26), (EX, ys[1] + 26)], c=INK)
    s.text("raw batch", x=PX + PW + 36, y=ys[1] - 18, size=30, color=INK)
    s.arrow([(EX, ys[1] + 70), (PX + PW, ys[1] + 70)], c=INK)
    s.text("result rows", x=PX + PW + 36, y=ys[1] + 80, size=30, color=INK)
    PY = 490
    s.box(PX, PY, PW, 90, "PostgreSQL", None, "pg", ts=T, tcolor=C["pg"])
    s.box(0, PY, 230, 90, "Report", None, "muted", ts=T)
    s.arrow([(PX + PW / 2, 450), (PX + PW / 2, PY)])
    s.arrow([(PX, PY + 45), (230, PY + 45)])
    s.note("the only part\nthat changes\nper engine", 0, 236, to=(PX - 4, ys[1] + 60),
           via=((140, 372), (250, 360)), c="shared")
    return s


# ---------------------------------------------------------------- D11 cost per batch
def d11():
    s = Scene()
    X0 = 230
    s.text("Hadoop", x=0, y=36, size=36, color="mr")
    segs = [("JVM", 120, "muted", "solid"), ("YARN", 130, "mr", "hachure"), ("work", 130, "shared", "solid"),
            ("write", 120, "muted", "solid")]
    x = X0
    for b in (1, 2):
        x0 = x
        for t, w, c, st in segs:
            s.box(x, 20, w, 90, t, None, c, ts=30, style=st)
            x += w
        s.text(f"batch {b}", cx=(x0 + x) / 2, y=122, size=30, color=MUTED, align="center")
        x += 40
    b2 = X0 + 500 + 40                       # left edge of batch 2
    s.note("start-up again, for every batch", b2 + 150, -70, to=(b2 + 125, 16),
           via=((b2 + 140, -40), (b2 + 125, -20)), c="mr")
    y2 = 200
    s.text("MongoDB", x=0, y=y2 + 36, size=36, color="mongo")
    s.rect(X0 - 10, y2, 1020, 110, "mongo", "none", dashed=True)
    for i in range(4):
        bx = X0 + 20 + i * 250
        s.box(bx, y2 + 20, 115, 70, "insert", None, "mongo", ts=30)
        s.box(bx + 115, y2 + 20, 85, 70, "agg", None, "mongo", ts=30, style="hachure")
    s.text("one server, already running", x=X0, y=y2 + 128, size=30, color="mongo")
    return s


# ---------------------------------------------------------------- D02 one run
def d02():
    s = Scene()
    W, H = 250, 110
    r1, r2 = 120, 400
    xs = [340, 650, 960]
    s.box(0, r1, W, H, "prepare", "not timed", "muted", ts=T, ss=S)
    s.box(xs[0], r1, W, H, "Extract", "batch b in", ts=T, ss=S)
    s.box(xs[1], r1, W, H, "Transform", "in the engine", ts=T, ss=S)
    s.box(xs[2], r1, W, H, "Count", "etl_batch", ts=T, ss=S, sfont=MONO)
    s.box(xs[0], r2, W, H, "Query", "Q1, Q2, Q3", ts=T, ss=S)
    s.box(xs[1], r2, W, H, "Load", "one COMMIT", "pg", ts=T, ss=S, tcolor=C["pg"])
    s.box(1000, r2, 190, H, "report", "not timed", "muted", ts=T, ss=S)
    for a, b in [(W, xs[0]), (xs[0] + W, xs[1]), (xs[1] + W, xs[2])]:
        s.arrow([(a, r1 + H / 2), (b, r1 + H / 2)])
    s.arrow([(xs[0] + W, r2 + H / 2), (xs[1], r2 + H / 2)])
    s.arrow([(xs[1] + W, r2 + H / 2), (1000, r2 + H / 2)])
    s.arrow([(xs[2] + W / 2, r1), (xs[2] + W / 2, r1 - 50), (xs[0] + W / 2, r1 - 50), (xs[0] + W / 2, r1)],
            c="shared")
    s.text("next batch", cx=xs[1] + W / 2, y=r1 - 100, size=S, color="shared", align="center")
    s.arrow([(xs[2] + W / 2, r1 + H), (xs[2] + W / 2, 320), (xs[0] + W / 2, 320), (xs[0] + W / 2, r2)])
    s.text("after the last batch", x=xs[1] - 40, y=328, size=S, color=MUTED)
    s.line([(295, r1 - 30), (295, r1 + H + 30)], c="shared", sw=4)
    s.text("t0", cx=295, y=r1 + H + 34, size=40, color="shared", align="center")
    s.text("first read", cx=295, y=r1 + H + 84, size=S, color="shared", align="center")
    s.line([(955, r2 - 30), (955, r2 + H + 30)], c="shared", sw=4)
    s.text("t1", cx=955, y=r2 + H + 34, size=40, color="shared", align="center")
    s.text("COMMIT", cx=955, y=r2 + H + 84, size=S, color="shared", align="center")
    s.note("everything between\nt0 and t1 is timed", 0, 440, to=(xs[0] - 6, r2 + 30), via=((150, 400), (260, 390)),
           c="shared")
    return s


# ---------------------------------------------------------------- D03 parsing
def d03():
    s = Scene()
    cw = 18.0                      # Cascadia advance at 30 px
    rows = [[("199.72.81.55", "host", "shared"), ("- -", "(ignored)", "muted"),
             ("[01/Jul/1995:00:00:01 -0400]", "timestamp · date · hour", "shared")],
            [('"GET /history/apollo/ HTTP/1.0"', "method · path · protocol", "shared"),
             ("200", "status", "shared"), ("6245", "bytes", "shared")]]
    s.text("the first line of July", x=0, y=-46, size=S, color="mongo")
    for r, toks in enumerate(rows):
        x, y = 0, r * 170
        for t, lab, c in toks:
            w = len(t) * cw + 28
            s.rect(x, y, w, 62, c, "white" if c == "muted" else c)
            s.text(t, cx=x + w / 2, cy=y + 31, size=30, font=MONO, color=INK if c != "muted" else MUTED,
                   align="center")
            s.text(lab, cx=x + w / 2, y=y + 74, size=S, color=C[c] if c != "muted" else MUTED, align="center")
            x += w + 14
    s.text("→ valid, 9 fields", x=830, cy=201, size=S, color="mongo")
    X = 1110
    s.text("the last line of July", x=X, y=-46, size=S, color="bad")
    s.rect(X, 0, 200, 62, "bad", "bad", style="hachure")
    s.text("alyssa.p", cx=X + 100, cy=31, size=30, font=MONO, color="bad", align="center")
    s.text("no match\n→ malformed,\ncounted and kept", x=X, y=84, size=S, color="bad")
    return s


# ---------------------------------------------------------------- D04 batching
def d04():
    s = Scene()
    X0, WB = 220, 1180
    U = WB / 3461.613
    y, H = 110, 120
    starts, lens = [0, 1000, 2000, 3000], [1000, 1000, 1000, 461.613]
    labels = ["1,000,000", "1,000,000", "1,000,000", "461,613"]
    for i, (st, ln, lb) in enumerate(zip(starts, lens, labels), 1):
        s.rect(X0 + st * U + 4, y, ln * U - 8, H, "shared")
        s.text(f"batch {i}", cx=X0 + st * U + ln * U / 2, cy=y + 40, size=36, color="shared", align="center")
        s.text(lb, cx=X0 + st * U + ln * U / 2, cy=y + 86, size=S, color=MUTED, align="center")
    bx = X0 + 1891.715 * U
    s.line([(bx, y - 20), (bx, y + H + 20)], c="bad", dashed=True, sw=3)
    s.text("July ends at line 1,891,715 (alyssa.p)", cx=bx, y=y - 100, size=S, color="bad", align="center")
    s.text("August starts at 1,891,716", cx=bx, y=y - 60, size=S, color="bad", align="center")
    s.text("Jul95.gz", x=X0, y=y - 60, size=S, color=MUTED, font=MONO)
    s.text("Aug95.gz", right=X0 + WB, y=y - 60, size=S, color=MUTED, font=MONO)
    s.arrow([(X0, y + H + 44), (X0 + WB, y + H + 44)], c=MUTED, start_head=True)
    s.text("3,461,613 lines  →  4 batches,  average 865,403.25", cx=X0 + WB / 2, y=y + H + 60, size=34, color=INK,
           align="center")
    ry = y + H + 150
    s.text("a result with batch_id = b covers batches 1 to b", x=X0, y=ry, size=S, color="shared")
    for k in range(1, 5):
        yy = ry + 30 + k * 46
        end = starts[k - 1] + lens[k - 1]
        s.line([(X0 + 4, yy), (X0 + end * U * 0.72 - 4, yy)], c="shared", sw=6)
        s.text(f"batch_id = {k}", right=X0 - 20, cy=yy, size=S, color=MUTED)
    return s


# ---------------------------------------------------------------- D05 Pig ETL
def d05():
    s = Scene()
    P = C["pig"]
    y, H = 70, 110
    s.box(0, y, 200, H, "LOAD", "one string", "pig", ts=T, ss=S, tcolor=P)
    s.box(250, y, 400, H, "REGEX_EXTRACT_ALL", "once per line", "pig", ts=30, ss=S, tfont=MONO, tcolor=P,
          style="hachure")
    s.box(700, y, 200, H, "SPLIT", "NULL?", "pig", ts=T, ss=S, tcolor=P)
    s.box(1040, 0, 220, 100, "FLATTEN", "9 fields", "pig", ts=T, ss=S, tcolor=P)
    s.box(1300, 0, 160, 100, "STORE", "parsed/", "pig", ts=T, ss=S, sfont=MONO, tcolor=P)
    s.box(1040, 160, 420, 100, "STORE malformed/", "raw line kept", "bad", ts=T, ss=S, tcolor=C["bad"],
          style="hachure")
    s.arrow([(200, y + H / 2), (250, y + H / 2)])
    s.arrow([(650, y + H / 2), (700, y + H / 2)])
    s.line([(900, y + H / 2), (960, y + H / 2)])
    s.arrow([(960, y + H / 2), (960, 50), (1040, 50)])
    s.arrow([(960, y + H / 2), (960, 210), (1040, 210)])
    s.text("valid", x=972, y=6, size=S, color="mongo")
    s.text("NULL", x=972, y=218, size=S, color="bad")
    s.arrow([(1260, 50), (1300, 50)])
    s.note("no match gives\na NULL tuple", 330, 240, to=(780, y + H + 4), via=((560, 262), (720, 250)), c="pig")
    return s


# ---------------------------------------------------------------- D06 MapReduce
def d06():
    s = Scene()
    M = C["mr"]
    s.box(0, 0, 330, 90, "ParseBatchJob", "one per batch", "mr", ts=T, ss=S, tcolor=M)
    s.box(420, 0, 330, 90, "Q2a", "distinct hosts", "mr", ts=T, ss=S, tcolor=M, style="hachure")
    s.box(840, 0, 330, 90, "Q2b", "top 20, 1 reducer", "mr", ts=T, ss=S, tcolor=M)
    s.arrow([(330, 45), (420, 45)])
    s.arrow([(750, 45), (840, 45)])
    s.line([(420, 90), (40, 140)], c="mr", dashed=True)
    s.line([(750, 90), (1430, 140)], c="mr", dashed=True)
    s.rect(0, 140, 1430, 170, "mr", "none", dashed=True)
    s.text("/a TAB h1\n/a TAB h2\n/b TAB h3", x=30, y=168, size=30, font=MONO, color=INK)
    s.arrow([(250, 225), (330, 225)])
    s.text("sorted by the whole key,\ngrouped by path only", x=345, y=186, size=S, color=INK)
    s.arrow([(760, 225), (830, 225)])
    s.text("/a: 2 hosts\n/b: 1 host", x=845, y=186, size=S, color=M)
    s.text("count host changes,\nno set in memory", x=1120, y=186, size=S, color=M)
    s.arrow([(1105, 225), (1050, 225)], c="mr")
    return s


# ---------------------------------------------------------------- D07 Hive ETL
def d07():
    s = Scene()
    Hc = C["hive"]
    s.box(0, 50, 200, 110, "HDFS", "raw batch", "muted", ts=T, ss=S)
    s.box(370, 40, 270, 130, "raw_logs", "one column", "hive", ts=34, ss=S, tfont=MONO, tcolor=Hc)
    s.box(700, 40, 300, 130, "etl_batch.hql", "one scan", "hive", ts=32, ss=S, tfont=MONO, tcolor=Hc,
          style="hachure")
    for i, (t, bad) in enumerate([("parsed_logs", False), ("malformed_logs", True), ("batch_stats", False)]):
        s.box(1080, i * 74, 300, 62, t, None, "bad" if bad else "hive", ts=30, tfont=MONO,
              tcolor=C["bad"] if bad else INK)
    s.arrow([(200, 105), (370, 105)])
    s.text("ADD\nPARTITION", cx=285, y=-36, size=S, color=MUTED, align="center")
    s.arrow([(640, 105), (700, 105)])
    s.line([(1000, 105), (1040, 105)])
    s.line([(1040, 31), (1040, 179)])
    for i in range(3):
        s.arrow([(1040, i * 74 + 31), (1080, i * 74 + 31)])
    s.text("ORC tables", cx=1230, y=226, size=S, color=MUTED, align="center")
    s.note("a new Hive session and YARN job per batch", 150, 228, to=(820, 176),
           via=((800, 246), (830, 214)), c="hive")
    return s


# ---------------------------------------------------------------- D08 MongoDB ETL
def d08():
    s = Scene()
    s.rect(0, 40, 460, 150, "mongo", "white")
    s.text("staging", x=22, y=54, size=34, color="mongo")
    s.text('{ raw: "199.72.81.55\n  - - [01/Jul/..." }', x=22, y=104, size=30, font=MONO, color=INK)
    X = 540
    s.rect(X, 0, 340, 260, "mongo", "none")
    s.text("etl_parse_batch", cx=X + 170, y=12, size=32, color="mongo", align="center")
    for i, t in enumerate(["$regexFind", "$cond", "$merge"]):
        s.box(X + 40, 64 + i * 64, 260, 52, t, None, "mongo", ts=30, tfont=MONO, style="hachure")
    s.rect(960, 0, 480, 260, "mongo", "white")
    s.text("parsed", x=982, y=12, size=34, color="mongo")
    s.text('{ is_valid: true,\n  host: "199.72.81.55" }', x=982, y=62, size=30, font=MONO, color=INK)
    s.text('{ is_valid: false,\n  raw: "alyssa.p" }', x=982, y=160, size=30, font=MONO, color="bad")
    s.arrow([(460, 115), (X, 115)])
    s.text("insert_many", cx=230, y=200, size=S, color=MUTED, align="center", font=MONO)
    s.arrow([(X + 340, 130), (960, 130)])
    s.text("inside the server, nothing starts per batch", cx=X + 170, y=276, size=S, color="mongo",
           align="center")
    return s


# ---------------------------------------------------------------- D09 schema
def d09():
    s = Scene()
    s.rect(460, 60, 480, 290, "pg", "pg", sw=3)
    s.text("etl_run", x=486, y=76, size=38, color="pg", font=MONO)
    s.text("one row per run", x=486, y=130, size=S, color=MUTED)
    s.text("pipeline · status\nbatch_size · num_batches\navg_batch_size\nruntime_seconds", x=486, y=180, size=S,
           color=INK)
    s.rect(0, 0, 380, 130, "shared", "white")
    s.text("etl_batch", x=22, y=14, size=34, color="shared", font=MONO)
    s.text("one row per batch", x=22, y=70, size=S, color=INK)
    s.rect(0, 250, 380, 120, "shared", "white")
    s.text("query_execution", x=22, y=264, size=32, color="shared", font=MONO)
    s.text("one row per query", x=22, y=318, size=S, color=INK)
    s.rect(1020, 0, 440, 110, "shared", "white")
    s.text("malformed_record", x=1042, y=14, size=32, color="shared", font=MONO)
    s.text("raw text kept", x=1042, y=62, size=S, color=INK)
    s.rect(1020, 160, 440, 210, "mongo", "white")
    s.text("q1 · q2 · q3 tables", x=1042, y=176, size=34, color="mongo")
    s.text("+ pipeline, run_id,\nbatch_id, executed_at", x=1042, y=240, size=S, color=INK)
    s.line([(380, 65), (460, 120)])
    s.line([(380, 310), (460, 300)])
    s.line([(940, 110), (1020, 55)])
    s.line([(940, 265), (1020, 265)])
    s.note("valid + malformed must\nequal the lines read", 0, 150, to=(384, 112), via=((372, 172), (386, 142)),
           c="bad")
    return s


# ---------------------------------------------------------------- D10 correctness
def d10():
    s = Scene()
    layers = [("same input", "one batcher, identical batches"),
              ("same grammar", "two regexes, checked by a test"),
              ("same rules", "ties by path, errors 400 to 599"),
              ("selftest", "39 tricky lines vs. the oracle"),
              ("full verify", "every stored run vs. the oracle")]
    R = 1180
    for i, (t, d) in enumerate(layers):
        x, y = 0, i * 92
        c = "shared" if i < 3 else "mongo"
        s.rect(x, y, R - i * 50, 76, c, c, style="hachure" if i >= 3 else "solid")
        s.text(f"{i + 1}  {t}", x=x + 22, cy=y + 38, size=34, color=c)
        s.text(d, x=x + 380, cy=y + 38, size=S, color=INK)
    s.line([(R + 26, 4), (R + 26, 260)], c="shared", sw=3)
    s.text("prevent", x=R + 46, cy=132, size=S, color="shared")
    s.line([(R - 124, 280), (R - 124, 444)], c="mongo", sw=3)
    s.text("detect", x=R - 104, cy=362, size=S, color="mongo")
    s.text("all 74 full-data runs = the oracle", x=0, y=486, size=44, color="mongo")
    return s


# ---------------------------------------------------------------- charts (data from the stored runs)
ROOT = HERE.parents[2]
ENG = [("hive", "Hive", "hive"), ("pig", "Pig", "pig"), ("mapreduce", "MapReduce", "mr"),
       ("mongodb", "MongoDB", "mongo")]


def _summary():
    import csv
    rows = list(csv.DictReader(open(ROOT / "results/experiments/summary.csv", encoding="utf-8")))
    return {(r["pipeline"], int(r["batches"])): r for r in rows}


def _dot(s, x, y, c, r=9):
    s.els.append({"type": "ellipse", "id": s._id("e"), "x": x - r, "y": y - r, "width": 2 * r, "height": 2 * r,
                  "strokeColor": C[c], "backgroundColor": C[c], "fillStyle": "solid", "strokeWidth": 2,
                  "roughness": ROUGH, "seed": _seed()})


def c19():
    s, d = Scene(), _summary()
    X0, X1, Y0, Y1 = 160, 1000, 40, 420          # plot box; y grows downwards
    bx = {4: 0, 7: 3, 14: 10, 35: 31}

    def px(b):
        return X0 + 20 + bx[b] / 31 * (X1 - X0 - 40)

    def py(v):
        return Y1 - v / 2000 * (Y1 - Y0)
    s.line([(X0, Y0 - 10), (X0, Y1), (X1 + 20, Y1)], c=INK)
    for v in (0, 500, 1000, 1500, 2000):
        s.text(f"{v:,}", right=X0 - 14, cy=py(v), size=S, color=MUTED)
        if v:
            s.line([(X0, py(v)), (X1 + 20, py(v))], c=LINES, sw=1)
    s.text("runtime (s)", x=X0 - 150, y=Y0 - 64, size=S, color=MUTED)
    for b in (4, 7, 14, 35):
        s.text(str(b), cx=px(b), y=Y1 + 12, size=S, color=INK, align="center")
    s.text("number of batches", cx=(X0 + X1) / 2, y=Y1 + 56, size=S, color=MUTED, align="center")
    for key, name, c in ENG:
        pts = [(px(b), py(float(d[(key, b)]["runtime_mean"]))) for b in (4, 7, 14, 35)]
        s.line(pts, c=c, sw=3)
        for b, (x, y) in zip((4, 7, 14, 35), pts):
            lo, hi = py(float(d[(key, b)]["runtime_min"])), py(float(d[(key, b)]["runtime_max"]))
            s.line([(x, lo), (x, hi)], c=c, sw=2)
            s.line([(x - 9, lo), (x + 9, lo)], c=c, sw=2)
            s.line([(x - 9, hi), (x + 9, hi)], c=c, sw=2)
            _dot(s, x, y, c)
        m35 = float(d[(key, 35)]["runtime_mean"])
        s.text(f"{name}  {m35:,.1f} s", x=X1 + 40, cy=pts[-1][1], size=S, color=c)
    s.note("MapReduce and MongoDB\noverlap at 4 and 7 batches", X0 + 60, Y0 - 10, to=(px(4) + 4, py(262)),
           via=((X0 + 70, Y0 + 90), (px(4) + 20, Y0 + 200)), c=INK)
    return s


def c20():
    s, d = Scene(), _summary()
    NAMEW, PW, GAP = 190, 470, 70
    scale = PW / 1700
    s.text("4 batches", x=NAMEW, y=0, size=34, color=INK)
    s.text("35 batches", x=NAMEW + PW + GAP + 40, y=0, size=34, color=INK)
    for i, (key, name, c) in enumerate(ENG):
        y = 70 + i * 100
        s.text(name, right=NAMEW - 20, cy=y + 32, size=S, color=c)
        for p, b in enumerate((4, 35)):
            r = d[(key, b)]
            etl, q, tot = float(r["etl_s"]), float(r["queries_s"]), float(r["runtime_mean"])
            x = NAMEW + p * (PW + GAP + 40)
            s.rect(x, y, etl * scale, 64, c, c, round_=False)
            s.rect(x + etl * scale, y, q * scale, 64, c, c, style="cross-hatch", round_=False)
            s.text(f"{tot:,.1f} s", x=x + tot * scale + 14, cy=y + 32, size=S, color=INK)
    s.text("solid = ETL, hatched = Q1 to Q3", x=NAMEW, y=480, size=S, color=MUTED)
    return s


def c21():
    import csv
    from collections import defaultdict
    from datetime import date, timedelta
    per = defaultdict(int)
    for r in csv.DictReader(open(ROOT / "results/sample_outputs/mongodb_q1.csv", encoding="utf-8")):
        per[r["log_date"]] += int(r["request_count"])
    days, dd = [], date(1995, 7, 1)
    while dd <= date(1995, 8, 31):
        days.append(dd)
        dd += timedelta(days=1)
    s = Scene()
    X0, X1, Y0, Y1 = 150, 1380, 30, 380
    step = (X1 - X0) / len(days)

    def py(v):
        return Y1 - v / 140000 * (Y1 - Y0)
    s.line([(X0, Y1), (X1, Y1)], c=INK)
    for v in (0, 50000, 100000):
        s.text(f"{v:,}", right=X0 - 14, cy=py(v), size=S, color=MUTED)
        if v:
            s.line([(X0, py(v)), (X1, py(v))], c=LINES, sw=1)
    peak = max(range(len(days)), key=lambda i: per.get(days[i].isoformat(), 0))
    for i, day in enumerate(days):
        v = per.get(day.isoformat(), 0)
        if not v:
            continue
        k = "mongo" if i == peak else "shared"
        s.els.append({"type": "rectangle", "id": s._id("b"), "x": X0 + i * step + 3, "y": py(v),
                      "width": step - 6, "height": Y1 - py(v), "strokeColor": C[k] if i == peak else HATCH["shared"],
                      "backgroundColor": C[k] if i == peak else HATCH["shared"], "fillStyle": "solid",
                      "strokeWidth": 1, "roughness": ROUGH, "seed": _seed(), "roundness": None})
    for i, day in enumerate(days):
        if day.day in (1, 15):
            s.text(day.strftime("%d %b").lstrip("0"), cx=X0 + i * step + step / 2, y=Y1 + 10, size=S, color=INK,
                   align="center")
    pv = per[days[peak].isoformat()]
    s.note(f"13 Jul, {pv:,} requests", X0 + (peak + 3) * step, py(pv) - 34,
           to=(X0 + peak * step + step / 2 + 6, py(pv) + 6),
           via=((X0 + (peak + 3) * step - 6, py(pv) - 6), (X0 + (peak + 1.5) * step, py(pv))), c="mongo")
    gap = days.index(date(1995, 7, 29))
    s.text("no data\n29 to 31 Jul,\n2 Aug", cx=X0 + (gap + 1.5) * step + 40, y=py(118000), size=S, color=MUTED,
           align="center")
    s.text("requests per day", x=0, y=-40, size=S, color=MUTED)
    return s


DIAGRAMS = {"D01_architecture": d01, "D02_one_run": d02, "D03_parsing": d03, "D04_batching": d04,
            "D05_pig_etl": d05, "D06_mapreduce_jobs": d06, "D07_hive_etl": d07, "D08_mongodb_etl": d08,
            "D09_schema": d09, "D10_correctness": d10, "D11_cost_per_batch": d11, "C19_runtime_chart": c19, "C20_time_split_chart": c20, "C21_traffic_chart": c21}


def main(only: list[str]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for name, fn in DIAGRAMS.items():
            if only and not any(name.startswith(o) for o in only):
                continue
            scene = {"background": BG, "padding": 28, "elements": fn().els}
            Path(tmp, name + ".skel.json").write_text(json.dumps(scene), encoding="utf-8")
        env = dict(os.environ)
        subprocess.run(["node", str(HERE / "render.cjs"), tmp, str(HERE)], check=True, env=env)


if __name__ == "__main__":
    main(sys.argv[1:])
