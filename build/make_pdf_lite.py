#!/usr/bin/env python3
"""Build the full-day lesson PDF without a browser: pdf/FAANG-Prep-Day-NN.pdf

Usage:  python3 build/make_pdf_lite.py 21 22      # only these days
        python3 build/make_pdf_lite.py             # every day that has a lesson file

Use this where build/make_pdf.py can't run (no Playwright/Chromium). It reads the
lesson JSON directly and lays out the same parts the site shows: a cover page,
then each of the five tracks with every hint, solution and answer expanded.
Needs: reportlab and pypdf (pip), and the DejaVu fonts (fonts-dejavu).
"""
import html, json, pathlib, re, sys, textwrap
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "pdf"
TRACKS = [("dsa", "Coding patterns", "#0f7a55"), ("java", "Core Java & LLD", "#0e7490"),
          ("design", "System design", "#6d28d9"), ("ai", "AI skills", "#c2410c"),
          ("cloud", "Spring & Cloud", "#be123c")]
FD = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("Sans", FD + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Sans-B", FD + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Serif-B", FD + "DejaVuSerif-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Mono", FD + "DejaVuSansMono.ttf"))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans", boldItalic="Sans-B")

FW = A4[0] - 24 * mm - 12  # usable frame width
INK, INK2, LINE = colors.HexColor("#1c1917"), colors.HexColor("#57534e"), colors.HexColor("#d6d3d1")


def tint(hexc, a):
    c = colors.HexColor(hexc)
    return colors.Color(1 - (1 - c.red) * a, 1 - (1 - c.green) * a, 1 - (1 - c.blue) * a)


def S(name, **kw):
    base = dict(fontName="Sans", fontSize=9.6, leading=13.6, textColor=INK, alignment=TA_LEFT, spaceAfter=4)
    base.update(kw)
    return ParagraphStyle(name, **base)


BODY = S("body")
SMALL = S("small", fontSize=8.6, leading=12, textColor=INK2)
H2 = S("h2", fontName="Serif-B", fontSize=13, leading=17, spaceBefore=8, spaceAfter=4)
H3 = S("h3", fontName="Serif-B", fontSize=11.5, leading=15, spaceBefore=6, spaceAfter=3)
LBL = S("lbl", fontName="Sans-B", fontSize=8.8, leading=12, spaceAfter=1)
CELL = S("cell", fontSize=8.6, leading=11.6, spaceAfter=0)
CELLH = S("cellh", fontName="Sans-B", fontSize=8.6, leading=11.6, spaceAfter=0, textColor=colors.white)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=7.6, leading=9.6, textColor=INK, backColor=colors.HexColor("#f5f5f4"),
                      borderColor=colors.HexColor("#d6d3d1"), borderWidth=0.6, borderPadding=5, leftIndent=5, rightIndent=5,
                      spaceBefore=5, spaceAfter=5)


def md(t):
    """Lesson text supports **bold** and `code` only."""
    t = html.escape(str(t or ""), quote=False)
    t = re.sub(r"`([^`]+)`", r'<font name="Mono" size="8.4">\1</font>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return t


def P(t, st=BODY):
    return Paragraph(md(t), st)


def box(flows, bg, border=None, pad=7, width=None):
    t = Table([[flows]], colWidths=[width or (FW)])
    style = [("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), pad),
             ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), pad),
             ("BOTTOMPADDING", (0, 0), (-1, -1), pad)]
    if border:
        style.append(("BOX", (0, 0), (-1, -1), 0.8, border))
    t.setStyle(TableStyle(style))
    return t


def grid(head, rows, col, widths=None):
    W = FW
    n = max(len(head), 1)
    data = [[Paragraph(md(h), CELLH) for h in head]] + [[Paragraph(md(c), CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths or [W / n] * n, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(col)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 5),
          ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for i in range(2, len(data), 2):
        st.append(("BACKGROUND", (0, i), (-1, i), tint(col, 0.08)))
    t.setStyle(TableStyle(st))
    return t


def wrap_code(c, width=104):
    """Preformatted text doesn't wrap, so break long lines, keeping their indent."""
    out = []
    for line in str(c or "").expandtabs(4).split("\n"):
        ind = len(line) - len(line.lstrip(" "))
        out += textwrap.wrap(line.lstrip(" "), width, initial_indent=" " * ind, subsequent_indent=" " * min(ind + 4, 40),
                             break_on_hyphens=False, break_long_words=True) or [""]
    return "\n".join(out)


def code(c):
    return Preformatted(wrap_code(c, 100), CODE)  # splits across pages, unlike a table cell


def block(b, col):
    t = b.get("type")
    if t == "p":
        return [P(b["text"])]
    if t in ("steps", "list"):
        out = []
        for i, it in enumerate(b.get("items", [])):
            mark = f"{i + 1}." if t == "steps" else "•"
            out.append(Paragraph(f"{mark}&nbsp;&nbsp;{md(it)}", S("li", leftIndent=14, firstLineIndent=-10, spaceAfter=2)))
        return out + [Spacer(1, 3)]
    if t == "table":
        return [grid(b.get("head", []), b.get("rows", []), col), Spacer(1, 6)]
    if t == "code":
        return [code(b.get("code")), Spacer(1, 6)]
    if t == "flow":
        rows = []
        items = b.get("items", [])
        for i, it in enumerate(items):
            txt = f"<b>{md(it.get('label'))}</b>" + (f"<br/><font color='#57534e'>{md(it.get('note'))}</font>" if it.get("note") else "")
            rows.append([Paragraph(txt, CELL)])
            if i < len(items) - 1:
                rows.append([Paragraph("↓", S("arr", alignment=1, spaceAfter=0, textColor=colors.HexColor(col)))])
        tb = Table(rows, colWidths=[A4[0] - 60 * mm])
        st = [("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for i in range(0, len(rows), 2):
            st += [("BOX", (0, i), (0, i), 0.8, colors.HexColor(col)), ("BACKGROUND", (0, i), (0, i), tint(col, 0.06))]
        tb.setStyle(TableStyle(st))
        return [tb, Spacer(1, 6)]
    if t == "callout":
        tone = b.get("tone", "tip")
        c = {"tip": col, "warn": "#b45309", "work": "#1d4ed8"}.get(tone, col)
        return [box([Paragraph(f"<b>{md(b.get('title'))}</b>", S("ct", spaceAfter=2)), P(b.get("text"))], tint(c, 0.08), colors.HexColor(c)), Spacer(1, 6)]
    if t == "compare":
        items = b.get("items", [])
        W = (FW) / max(len(items), 1)
        cells = [[[Paragraph(f"<b>{md(it.get('title'))}</b>", S("cpt", spaceAfter=3))] +
                  [Paragraph("•&nbsp;" + md(p), S("cpp", fontSize=8.8, leading=12, spaceAfter=2)) for p in it.get("points", [])]
                  for it in items]]
        tb = Table(cells, colWidths=[W] * len(items))
        tb.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
        return [tb, Spacer(1, 6)]
    return []


def qa(q, a, col):
    return [KeepTogether([Paragraph(f"<b>Q.</b> {md(q)}", S("q", spaceAfter=2)),
                          box([P(a)], tint(col, 0.06), pad=6), Spacer(1, 5)])]


def track(les, t, name, col, n):
    T = les["tracks"][t]
    W = FW
    out = []
    meta = f"{name} · Day {n} · {les.get('date', '')} · {T.get('minutes', '')} min · {T.get('level', '')}"
    out.append(box([Paragraph(html.escape(meta), S("bm", fontName="Sans-B", fontSize=8.8, textColor=colors.white, spaceAfter=3)),
                    Paragraph(md(T.get("title")), S("bt", fontName="Serif-B", fontSize=15, leading=19, textColor=colors.white, spaceAfter=0))],
                   colors.HexColor(col), pad=10))
    out.append(Spacer(1, 8))
    out.append(box([Paragraph("<b>Why this matters</b>", S("wl", spaceAfter=2)), P(T.get("why"))], tint(col, 0.08)))
    out.append(Spacer(1, 6))
    ia = T.get("interview_angle", {})
    rows = [[Paragraph(f"<b>{k}</b>", CELL), Paragraph(md(ia.get(v, "")), CELL)] for k, v in
            [("Where", "asked_at"), ("How it's asked", "how_it_comes_up"), ("A strong answer", "strong_answer"), ("Common mistakes", "pitfalls")]]
    head = [[Paragraph("<b>How this comes up in interviews</b>", S("ih", textColor=colors.white, spaceAfter=0)), ""]]
    tb = Table(head + rows, colWidths=[32 * mm, W - 32 * mm])
    tb.setStyle(TableStyle([("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(col)),
                            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(col)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    out += [tb, Spacer(1, 6)]
    bl = Table([[[Paragraph("<b>Builds on</b>", LBL), P(T.get("builds_on"), CELL)], [Paragraph("<b>Leads to</b>", LBL), P(T.get("next"), CELL)]]],
               colWidths=[W / 2, W / 2])
    bl.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 0.6, LINE), ("BOX", (1, 0), (1, 0), 0.6, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    out += [bl, Spacer(1, 6)]
    for i, s in enumerate(T.get("subtopics", [])):
        out.append(CondPageBreak(60 * mm))
        out.append(Paragraph(f'<font color="{col}">{i + 1}</font>&nbsp;&nbsp;{md(s.get("title"))}', H2))
        out.append(box([Paragraph(f"<b>{md(s.get('in_one_line'))}</b>", S("o1", spaceAfter=0))], tint(col, 0.08), pad=6))
        out.append(Spacer(1, 5))
        for b in s.get("blocks", []):
            out += block(b, col)
    if t == "dsa" and T.get("problems"):
        out += [CondPageBreak(50 * mm), Paragraph("Practice problems", H2),
                P("Start the timer, work for up to 25 minutes, then read the hints. The full solution follows each problem.")]
        for p in T["problems"]:
            out.append(CondPageBreak(50 * mm))
            out.append(Paragraph(f'{md(p.get("num"))}. {md(p.get("title"))} <font size="8.6" color="#57534e">· {md(p.get("difficulty"))} · {html.escape(p.get("url", ""))}</font>', H3))
            out += [P(p.get("statement")), Paragraph(f"<b>Example:</b> {md(p.get('example'))}", BODY)]
            out.append(Paragraph("<b>How to think about it</b>", LBL))
            out += block({"type": "steps", "items": p.get("how_to_think", [])}, col)
            out.append(Paragraph("<b>Hints</b>", LBL))
            out += block({"type": "steps", "items": p.get("hints", [])}, col)
            sol = p.get("solution", {})
            out.append(Paragraph("<b>Solution</b>", LBL))
            out += block({"type": "steps", "items": sol.get("approach", [])}, col)
            out += [code(sol.get("code")), Paragraph(f"<b>Time:</b> {md(sol.get('time'))} &nbsp;&nbsp; <b>Space:</b> {md(sol.get('space'))}", BODY)]
            if p.get("alternatives"):
                out.append(grid(["Approach", "Time", "Space", "Note"],
                                [[a.get("name", ""), a.get("time", ""), a.get("space", ""), a.get("note", "")] for a in p["alternatives"]], col,
                                [W * .34, W * .2, W * .14, W * .32]))
                out.append(Spacer(1, 5))
            for f in p.get("followups", []):
                out += qa(f.get("q"), f.get("a"), col)
    if t == "ai" and T.get("prompt"):
        out += [Paragraph("Prompt for your Interview Coach chat", H3), code(T["prompt"]), Spacer(1, 4)]
    if T.get("interview_qa"):
        out += [CondPageBreak(40 * mm), Paragraph("Interview questions", H2)]
        for q in T["interview_qa"]:
            out += qa(q.get("q"), q.get("a"), col)
    if T.get("takeaways"):
        out += [Paragraph("Takeaways", H3)] + block({"type": "list", "items": T["takeaways"]}, col)
    if T.get("resources"):
        out.append(Paragraph("Resources", H3))
        for r in T["resources"]:
            out.append(Paragraph(f'•&nbsp;&nbsp;{md(r.get("title"))}: <link href="{html.escape(r.get("url", ""))}" color="{col}">{html.escape(r.get("url", ""))}</link>', SMALL))
    return out


def cover(les, n):
    out = [Spacer(1, 30 * mm), Paragraph(f"FAANG PREP · DAY {n} OF 60 · {html.escape(les.get('date', ''))}", S("ck", fontName="Sans-B", fontSize=9.5, textColor=INK2)),
           Paragraph(md(les.get("headline")), S("ch", fontName="Serif-B", fontSize=24, leading=30, spaceAfter=10)),
           Paragraph(md(les.get("intro")), S("ci", fontSize=11, leading=16, textColor=colors.HexColor("#333333"))), Spacer(1, 10)]
    for t, name, c in TRACKS:
        T = les["tracks"][t]
        cell = [Paragraph(f"<b>{name}</b>", S("cn", fontSize=8.8, textColor=INK2, spaceAfter=1)),
                Paragraph(md(T.get("title")), S("ctt", fontName="Sans-B", fontSize=12, leading=15, spaceAfter=1)),
                Paragraph(f"{T.get('minutes', '')} min · {html.escape(str(T.get('level', '')))}", S("cm", fontSize=8.6, textColor=INK2, spaceAfter=0))]
        tb = Table([["", cell]], colWidths=[2.2 * mm, A4[0] - 40 * mm])
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), colors.HexColor(c)), ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#f5f5f4")),
                                ("LEFTPADDING", (1, 0), (1, 0), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
        out += [tb, Spacer(1, 6)]
    if les.get("connections"):
        out += [Spacer(1, 4), Paragraph("How today's tracks connect", H3)] + block({"type": "list", "items": les["connections"]}, "#44403c")
    if les.get("checklist"):
        out += [Paragraph("Today's checklist", H3)] + [Paragraph("☐&nbsp;&nbsp;" + md(c), S("ck2", spaceAfter=2)) for c in les["checklist"]]
    return out


def build(days):
    OUT.mkdir(exist_ok=True)
    for n in days:
        f = ROOT / "data" / "lessons" / f"day-{n:02d}.json"
        if not f.exists():
            print(f"Day {n}: no lesson file, skipped"); continue
        les = json.loads(f.read_text())
        story = cover(les, n)
        for t, name, c in TRACKS:
            story += [PageBreak()] + track(les, t, name, c, n)
        out = OUT / f"FAANG-Prep-Day-{n:02d}.pdf"

        def foot(cv, doc):
            cv.saveState(); cv.setFont("Sans", 7.5); cv.setFillColor(INK2)
            cv.drawString(12 * mm, 8 * mm, f"FAANG Prep · Day {n}"); cv.drawRightString(A4[0] - 12 * mm, 8 * mm, str(doc.page))
            cv.restoreState()
        doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                                title=f"FAANG Prep — Day {n}: {les.get('headline', '')}", author="FAANG Prep")
        doc.build(story, onFirstPage=foot, onLaterPages=foot)
        print(f"Day {n}: {out.relative_to(ROOT)} ({doc.page} pages)")


if __name__ == "__main__":
    args = [int(a) for a in sys.argv[1:]]
    if not args:
        args = sorted(int(x.stem[4:]) for x in (ROOT / "data" / "lessons").glob("day-*.json"))
    build(args)
