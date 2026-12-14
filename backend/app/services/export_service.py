"""Module 18: Question paper / answer key / report export to DOCX and PDF.

The whole college layout is defined in this one file, so the format can be adjusted easily.
All builders take plain dictionaries (see `paper_data` in routers/papers.py).
"""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

OPTION_LABELS = "abcdefgh"


def section_heading(sec: dict) -> tuple[str, str]:
    count, attempt, marks = int(sec["count"]), int(sec.get("attempt") or sec["count"]), int(sec["marks"])
    instr = sec.get("instruction") or ("Answer all questions" if attempt == count
                                       else f"Answer any {attempt} out of {count} questions")
    return instr, f"{attempt} × {marks} = {attempt * marks}"


def _question_lines(q: dict) -> list[str]:
    lines = [q["text"]]
    if q.get("options"):
        lines += [f"({OPTION_LABELS[i]}) {opt}" for i, opt in enumerate(q["options"])]
    return lines


# =============================================================== DOCX
def _docx_header(doc, data: dict, title_suffix: str = ""):
    for text, size, bold in ((data["college_name"].upper(), 14, True), (data["college_address"], 10, False),
                             (data["department_name"].upper(), 11, True)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        r.bold, r.font.size = bold, Pt(size)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{data['exam_name'].upper()}{title_suffix}")
    r.bold, r.font.size = True, Pt(12)

    info = doc.add_table(rows=3, cols=2)
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    cells = [
        (f"Subject Code: {data['subject_code']}", f"Set: {data['set_label']}"),
        (f"Subject: {data['subject_name']}", f"Semester: {data.get('semester') or '-'}"),
        (f"Duration: {data['duration_minutes']} minutes", f"Maximum Marks: {data['total_marks']}"),
    ]
    for row, (a, b) in zip(info.rows, cells):
        row.cells[0].text, row.cells[1].text = a, b
        row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if data.get("exam_date"):
        doc.add_paragraph(f"Date: {data['exam_date']}")


def _docx_footer(doc, data: dict):
    section = doc.sections[0]
    footer = section.footer
    p = footer.paragraphs[0]
    if data.get("qr_png"):
        p.add_run().add_picture(io.BytesIO(data["qr_png"]), width=Cm(2.2))
    txt = f"   Version {data.get('version', 1)}"
    if data.get("approved_by"):
        txt += f" | Approved by {data['approved_by']} on {data.get('approved_at', '')}"
    if data.get("verify_url"):
        txt += f" | Verify: {data['verify_url']}"
    r = p.add_run(txt)
    r.font.size = Pt(7)


def build_paper_docx(data: dict) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2)
    sec.top_margin, sec.bottom_margin = Cm(1.5), Cm(1.5)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(11)

    _docx_header(doc, data)
    if data.get("instructions"):
        p = doc.add_paragraph()
        r = p.add_run("Instructions: ")
        r.bold = True
        p.add_run(data["instructions"])

    for s in data["sections"]:
        instr, formula = section_heading(s)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(s["name"].upper())
        r.bold = True
        p = doc.add_paragraph()
        p.add_run(f"({instr})").italic = True
        p.add_run(f"\t\t{formula}").bold = True

        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        hdr = table.rows[0].cells
        for cell, label in zip(hdr, ("Q.No", "Question", "Marks", "CO", "BL")):
            cell.text = ""
            cell.paragraphs[0].add_run(label).bold = True
        for q in s["questions"]:
            row = table.add_row().cells
            row[0].text = str(q["no"])
            row[1].text = "\n".join(_question_lines(q))
            row[2].text = str(q["marks"])
            row[3].text = q.get("co_code") or "-"
            row[4].text = (q.get("bloom_level") or "-")[:2].upper()
        for row in table.rows:
            for idx, width in enumerate((Cm(1.3), Cm(11.7), Cm(1.4), Cm(1.3), Cm(1.2))):
                row.cells[idx].width = width
        doc.add_paragraph()

    p = doc.add_paragraph("* * * * *")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph("BL - Bloom's Level: RE Remember, UN Understand, AP Apply, AN Analyze, EV Evaluate, CR Create")
    p.runs[0].font.size = Pt(8)
    _docx_footer(doc, data)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_answer_key_docx(data: dict) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(11)
    _docx_header(doc, data, " – ANSWER KEY & MARKING SCHEME")
    p = doc.add_paragraph("CONFIDENTIAL – For examiners only")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].bold = True
    for s in data["sections"]:
        doc.add_heading(s["name"], level=2)
        for q in s["questions"]:
            p = doc.add_paragraph()
            p.add_run(f"Q{q['no']}. ").bold = True
            p.add_run(" ".join(_question_lines(q)) + f"  [{q['marks']} marks, {q.get('co_code') or '-'}]")
            key = q.get("answer_key")
            if not key:
                doc.add_paragraph("Answer key not available.")
                continue
            p = doc.add_paragraph()
            p.add_run("Model answer: ").bold = True
            p.add_run(key["model_answer"])
            t = doc.add_table(rows=1, cols=2)
            t.style = "Table Grid"
            t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Marking point", "Marks"
            for mp in key["marking_points"]:
                row = t.add_row().cells
                row[0].text, row[1].text = mp["point"], f"{mp['marks']:g}"
            doc.add_paragraph()
    _docx_footer(doc, data)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# =============================================================== PDF
_styles = getSampleStyleSheet()
S_CENTER_B = ParagraphStyle("cb", parent=_styles["Normal"], alignment=TA_CENTER, fontName="Times-Bold",
                            fontSize=13, leading=16)
S_CENTER = ParagraphStyle("c", parent=_styles["Normal"], alignment=TA_CENTER, fontName="Times-Roman",
                          fontSize=10, leading=12)
S_NORMAL = ParagraphStyle("n", parent=_styles["Normal"], fontName="Times-Roman", fontSize=10.5, leading=13)
S_BOLD = ParagraphStyle("b", parent=S_NORMAL, fontName="Times-Bold")
S_RIGHT = ParagraphStyle("r", parent=S_NORMAL, alignment=TA_RIGHT, fontName="Times-Bold")
S_SMALL = ParagraphStyle("s", parent=S_NORMAL, fontSize=7.5, leading=9)


def _p(text, style=S_NORMAL) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _pdf_header(data: dict, title_suffix: str = "") -> list:
    story = [
        _p(data["college_name"].upper(), S_CENTER_B),
        _p(data["college_address"], S_CENTER),
        _p(data["department_name"].upper(), ParagraphStyle("d", parent=S_CENTER, fontName="Times-Bold")),
        Spacer(1, 4),
        _p(f"{data['exam_name'].upper()}{title_suffix}", ParagraphStyle("e", parent=S_CENTER_B, fontSize=11.5)),
        Spacer(1, 4),
    ]
    info = Table([
        [_p(f"Subject Code: {data['subject_code']}"), _p(f"Set: {data['set_label']}", S_RIGHT)],
        [_p(f"Subject: {data['subject_name']}"), _p(f"Semester: {data.get('semester') or '-'}", S_RIGHT)],
        [_p(f"Duration: {data['duration_minutes']} minutes"), _p(f"Maximum Marks: {data['total_marks']}", S_RIGHT)],
    ], colWidths=[11 * cm, 6 * cm])
    info.setStyle(TableStyle([("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    story += [info, Spacer(1, 6)]
    if data.get("exam_date"):
        story.append(_p(f"Date: {data['exam_date']}"))
    return story


def _pdf_footer_fn(data: dict):
    def draw(canvas, doc):
        canvas.saveState()
        y = 1.0 * cm
        x = 2 * cm
        if data.get("qr_png"):
            from reportlab.lib.utils import ImageReader
            canvas.drawImage(ImageReader(io.BytesIO(data["qr_png"])), x, y - 0.3 * cm, 1.8 * cm, 1.8 * cm)
            x += 2.1 * cm
        canvas.setFont("Times-Roman", 7.5)
        txt = f"Version {data.get('version', 1)}"
        if data.get("approved_by"):
            txt += f"  |  Approved by {data['approved_by']} on {data.get('approved_at', '')}"
        canvas.drawString(x, y + 0.6 * cm, txt)
        if data.get("verify_url"):
            canvas.drawString(x, y + 0.2 * cm, f"Verify authenticity: {data['verify_url']}")
        canvas.drawRightString(A4[0] - 2 * cm, y + 0.2 * cm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def _pdf_doc(buf):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                             topMargin=1.5 * cm, bottomMargin=2.6 * cm)


def build_paper_pdf(data: dict) -> bytes:
    buf = io.BytesIO()
    story = _pdf_header(data)
    if data.get("instructions"):
        story += [_p(f"Instructions: {data['instructions']}"), Spacer(1, 6)]
    for s in data["sections"]:
        instr, formula = section_heading(s)
        story += [_p(s["name"].upper(), ParagraphStyle("sh", parent=S_CENTER_B, fontSize=11.5)),
                  Table([[_p(f"({instr})"), _p(formula, S_RIGHT)]], colWidths=[12 * cm, 5 * cm])]
        rows = [[_p("Q.No", S_BOLD), _p("Question", S_BOLD), _p("Marks", S_BOLD), _p("CO", S_BOLD),
                 _p("BL", S_BOLD)]]
        for q in s["questions"]:
            rows.append([_p(q["no"]), _p("\n".join(_question_lines(q))), _p(q["marks"]),
                         _p(q.get("co_code") or "-"), _p((q.get("bloom_level") or "-")[:2].upper())])
        t = Table(rows, colWidths=[1.5 * cm, 11.0 * cm, 1.7 * cm, 1.4 * cm, 1.2 * cm], repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1e8dc")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [t, Spacer(1, 10)]
    story += [_p("* * * * *", S_CENTER),
              _p("BL - Bloom's Level: RE Remember, UN Understand, AP Apply, AN Analyze, EV Evaluate, CR Create",
                 S_SMALL)]
    doc = _pdf_doc(buf)
    footer = _pdf_footer_fn(data)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build_answer_key_pdf(data: dict) -> bytes:
    buf = io.BytesIO()
    story = _pdf_header(data, " – ANSWER KEY & MARKING SCHEME")
    story.append(_p("CONFIDENTIAL – For examiners only", ParagraphStyle("cf", parent=S_CENTER, fontName="Times-Bold",
                                                                        textColor=colors.HexColor("#b91c1c"))))
    for s in data["sections"]:
        story += [Spacer(1, 6), _p(s["name"].upper(), S_BOLD)]
        for q in s["questions"]:
            block = [_p(f"Q{q['no']}. " + " ".join(_question_lines(q)) +
                        f"  [{q['marks']} marks, {q.get('co_code') or '-'}]", S_BOLD)]
            key = q.get("answer_key")
            if key:
                block.append(_p(f"Model answer: {key['model_answer']}"))
                rows = [[_p("Marking point", S_BOLD), _p("Marks", S_BOLD)]] + \
                       [[_p(mp["point"]), _p(f"{mp['marks']:g}")] for mp in key["marking_points"]]
                t = Table(rows, colWidths=[14.5 * cm, 2 * cm])
                t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f6eee4"))]))
                block.append(t)
            else:
                block.append(_p("Answer key not available."))
            story += [KeepTogether(block), Spacer(1, 6)]
    doc = _pdf_doc(buf)
    footer = _pdf_footer_fn(data)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build_report_pdf(title: str, subtitle_lines: list[str], tables: list[dict], college: dict,
                     chart_png: bytes | None = None, notes: list[str] | None = None) -> bytes:
    """Generic academic report. tables: [{"heading", "columns": [...], "rows": [[...]]}]"""
    buf = io.BytesIO()
    story = [_p(college["college_name"].upper(), S_CENTER_B), _p(college["college_address"], S_CENTER),
             _p(college["department_name"].upper(), ParagraphStyle("d2", parent=S_CENTER, fontName="Times-Bold")),
             Spacer(1, 6), _p(title.upper(), ParagraphStyle("t", parent=S_CENTER_B, fontSize=12)), Spacer(1, 4)]
    story += [_p(line, S_CENTER) for line in subtitle_lines]
    story.append(Spacer(1, 8))
    if chart_png:
        story += [Image(io.BytesIO(chart_png), width=16 * cm, height=7 * cm), Spacer(1, 8)]
    for t in tables:
        story.append(_p(t["heading"], S_BOLD))
        story.append(Spacer(1, 3))
        rows = [[_p(c, S_BOLD) for c in t["columns"]]] + [[_p(v) for v in r] for r in t["rows"]]
        width = 17 * cm / max(1, len(t["columns"]))
        tbl = Table(rows, colWidths=t.get("col_widths") or [width] * len(t["columns"]), repeatRows=1)
        tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1e8dc")),
                                 ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [tbl, Spacer(1, 10)]
    for n in notes or []:
        story.append(_p(n, S_SMALL))
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    doc.build(story)
    return buf.getvalue()


def bar_chart_png(labels: list[str], values: list[float], title: str, ylabel: str,
                  threshold: float | None = None) -> bytes | None:
    """Optional chart image for PDF reports (requires matplotlib; skipped if missing)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    # Same chart theme as the app: one blue, thin rounded-look bars, solid hairline grid, grey dashed target.
    ink, ink2, grid, axis = "#2a2224", "#6b5f61", "#ece7e3", "#c9c1bc"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=150)
    width = min(0.38, 0.16 * max(1, 12 / max(1, len(values))))
    ax.bar(labels, values, color="#257de0", width=width, zorder=3)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True, color=grid, linewidth=0.8)
    ax.tick_params(axis="both", length=0, colors=ink2, labelsize=8)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(axis)
    if threshold is not None:
        ax.axhline(threshold, color=ink2, linestyle=(0, (6, 4)), linewidth=1.2, zorder=4)
        ax.annotate(f"Target\n{threshold:g}", xy=(1.0, threshold), xycoords=("axes fraction", "data"), xytext=(6, 0),
                    textcoords="offset points", ha="left", va="center", fontsize=7.5, color=ink2)
    ax.set_title(title, fontsize=10, color=ink, loc="left", fontweight="bold", pad=10)
    ax.set_ylabel(ylabel, fontsize=8, color=ink2)
    top = max([*values, threshold or 0, 1])
    ax.set_ylim(0, top * 1.15)
    for i, v in enumerate(values):
        ax.text(i, v + top * 0.02, f"{v:g}", ha="center", va="bottom", fontsize=7.5, color=ink2)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
