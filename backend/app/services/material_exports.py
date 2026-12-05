from io import BytesIO
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def _content_lines(content: str) -> list[str]:
    return content.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _is_heading(line: str) -> bool:
    letters = [character for character in line if character.isalpha()]
    return bool(letters) and len(line) <= 72 and line == line.upper()


def create_docx(*, material_type: str, title: str, company: str, content: str) -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    document.core_properties.title = f"{material_type.replace('_', ' ').title()} for {title}"

    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = heading.add_run(material_type.replace("_", " ").title())
    run.bold = True
    run.font.name = "Aptos Display"
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(83, 73, 177)

    subheading = document.add_paragraph()
    subheading.paragraph_format.space_after = Pt(16)
    run = subheading.add_run(f"{title} | {company}")
    run.font.name = "Aptos"
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(105, 106, 120)

    for line in _content_lines(content):
        clean = line.strip()
        if not clean:
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(3)
            continue
        if _is_heading(clean):
            paragraph = document.add_paragraph(style="Heading 2")
            paragraph.paragraph_format.space_before = Pt(10)
            paragraph.paragraph_format.space_after = Pt(4)
            run = paragraph.add_run(clean)
            run.font.name = "Aptos Display"
            run.font.color.rgb = RGBColor(61, 62, 77)
        else:
            paragraph = document.add_paragraph(clean)
            paragraph.paragraph_format.space_after = Pt(5)
            for run in paragraph.runs:
                run.font.name = "Aptos"
                run.font.size = Pt(10.5)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _draw_footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#e8e6ef"))
    canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#858694"))
    canvas.drawString(18 * mm, 9 * mm, "Reviewed material - ApplyPilot")
    canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, str(document.page))
    canvas.restoreState()


def create_pdf(*, material_type: str, title: str, company: str, content: str) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=19 * mm,
        leftMargin=19 * mm,
        topMargin=20 * mm,
        bottomMargin=21 * mm,
        title=f"{material_type.replace('_', ' ').title()} for {title}",
        author="ApplyPilot",
    )
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        "MaterialHeader",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#5349b1"),
        alignment=TA_LEFT,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "MaterialSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#696a78"),
        spaceAfter=15,
    )
    body_style = ParagraphStyle(
        "MaterialBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#303141"),
        spaceAfter=6,
        splitLongWords=True,
    )
    section_style = ParagraphStyle(
        "MaterialSection",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#3d3e4d"),
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    )
    story = [
        Paragraph(escape(material_type.replace("_", " ").title()), header_style),
        Paragraph(f"{escape(title)} | {escape(company)}", subtitle_style),
    ]
    for line in _content_lines(content):
        clean = line.strip()
        if not clean:
            story.append(Spacer(1, 5))
        else:
            style = section_style if _is_heading(clean) else body_style
            story.append(Paragraph(escape(clean), style))
    document.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return output.getvalue()


def export_filename(material_type: str, title: str, company: str, extension: str) -> str:
    label = re.sub(r"[^A-Za-z0-9]+", "_", f"{material_type}_{title}_{company}").strip("_")[:100]
    return f"{label or 'application_material'}.{extension}"
