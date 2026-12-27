"""Draws the CV and the letter as PDF and Word files, with the same simple design.

One column, normal text and usual titles, so that an ATS can read it too.
"""

import re
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table

from job_hunter.cv_writer import Block, WrittenCV
from job_hunter.errors import HunterError

BLUE, GREY = "1F3A6E", "595959"
MARGIN = 1.6
DATES_WIDTH = 4.6
# The text gets a little smaller when that is enough to keep the CV on one page
SCALES = (1.0, 0.96, 0.92, 0.88)


def to_pdf(cv: WrittenCV, name: str, contact: list[str]) -> bytes:
    _check_characters([name, *contact, *(f"{b.label}{b.text}{b.dates}" for b in cv.blocks)])
    return _pdf_with_scale(cv, name, contact)[0]


def _check_characters(texts: list[str]) -> None:
    try:
        # The standard fonts of a PDF only have these characters
        _clean("\n".join(texts)).encode("cp1252")
    except UnicodeEncodeError as error:
        character = error.object[error.start]
        raise HunterError(
            f"The PDF can't show the character {character}. Use the Word file instead."
        ) from error


def _pdf_with_scale(cv: WrittenCV, name: str, contact: list[str]) -> tuple[bytes, float]:
    first = None
    for scale in SCALES:
        content, pages = _draw_pdf(cv, name, contact, scale)
        if pages == 1:
            return content, scale
        first = first or content
    return first, 1.0


def _draw_pdf(cv: WrittenCV, name: str, contact: list[str], scale: float) -> tuple[bytes, int]:
    def style(size: float, bold=False, italic=False, color="000000", **options) -> ParagraphStyle:
        font = {(0, 0): "", (1, 0): "-Bold", (0, 1): "-Oblique"}[(int(bold), int(italic))]
        options = {
            key: value * scale if key.startswith("space") else value
            for key, value in options.items()
        }
        return ParagraphStyle(
            "",
            fontName=f"Helvetica{font}",
            fontSize=size * scale,
            leading=size * 1.32 * scale,
            textColor=HexColor(f"#{color}"),
            **options,
        )

    body = style(9.6, spaceAfter=1.5)
    entry = style(9.8, bold=True)
    dates = style(9.4, italic=True, color=GREY, alignment=TA_RIGHT)
    point = style(9.6, leftIndent=11, bulletIndent=2, spaceAfter=1.5)
    section = style(11, bold=True, color=BLUE, spaceBefore=9)
    small = style(9, color=GREY, alignment=TA_CENTER)
    story = [Paragraph(_xml(name), style(17, bold=True, color=BLUE, alignment=TA_CENTER))]
    after_name = [Paragraph(_xml(line), small) for line in contact]
    for block in _visible(cv):
        text = _xml(block.text)
        if block.kind == "headline":
            story.append(
                Paragraph(text, style(11, alignment=TA_CENTER, spaceBefore=2, spaceAfter=2))
            )
            continue
        story, after_name = story + after_name, []
        if block.kind == "section":
            line = HRFlowable(
                width="100%", thickness=0.7, color=HexColor(f"#{BLUE}"), spaceBefore=1, spaceAfter=4
            )
            title = Paragraph(_xml(block.text.upper()), section)
            title.keepWithNext = line.keepWithNext = True
            story += [title, line]
        elif block.kind == "entry":
            width = (A4[0] / cm - 2 * MARGIN) * cm
            table = Table(
                [[Paragraph(text, entry), Paragraph(_xml(block.dates), dates)]],
                colWidths=[width - DATES_WIDTH * cm, DATES_WIDTH * cm],
                style=[
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 2 * scale),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * scale),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ],
            )
            table.keepWithNext = True
            story.append(table)
        elif block.kind == "point":
            story.append(Paragraph(text, point, bulletText="•"))
        elif block.kind == "skills" and block.label:
            separator = " : " if cv.language == "fr" else ": "
            label = f"<b>{_xml(block.label)}{separator}</b>"
            story.append(Paragraph(label + text, body))
        else:
            story.append(Paragraph(text, body))
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN * cm - 6,
        rightMargin=MARGIN * cm - 6,
        topMargin=1.2 * cm,
        bottomMargin=1.1 * cm,
        title=f"CV {name}",
        author=name,
        lang=cv.language,
    )
    document.build(story + after_name + [Spacer(1, 1)])
    return buffer.getvalue(), document.page


def to_word(cv: WrittenCV, name: str, contact: list[str]) -> bytes:
    document = Document()
    scale = _pdf_with_scale(_printable(cv), "Name", ["Contact"] * len(contact))[1]
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(9.5 * scale)
    normal.paragraph_format.space_after = Pt(1.5 * scale)
    normal.paragraph_format.line_spacing = 1.0
    page = document.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(MARGIN)
    page.top_margin = page.bottom_margin = Cm(1.1)

    def add(text: str, size=9.5, bold=False, italic=False, color=None, style=None, center=False):
        paragraph = document.add_paragraph(style=style)
        if center:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(paragraph, text, size, bold, italic, color)
        return paragraph

    def _run(paragraph, text, size=9.5, bold=False, italic=False, color=None) -> None:
        run = paragraph.add_run(text)
        run.font.name, run.font.size = "Arial", Pt(size * scale)
        run.bold, run.italic = bold, italic
        if color:
            run.font.color.rgb = RGBColor.from_string(color)

    add(name, size=17, bold=True, color=BLUE, center=True)
    waiting = list(contact)
    for block in _visible(cv):
        if block.kind == "headline":
            add(block.text, size=11, center=True)
            continue
        while waiting:
            add(waiting.pop(0), size=9, color=GREY, center=True)
        if block.kind == "section":
            paragraph = add(block.text.upper(), size=11, bold=True, color=BLUE, style="Heading 1")
            paragraph.paragraph_format.space_before = Pt(8 * scale)
            paragraph.paragraph_format.space_after = Pt(3 * scale)
            _line_under(paragraph)
        elif block.kind == "entry":
            paragraph = add(block.text, bold=True)
            paragraph.paragraph_format.space_before = Pt(3 * scale)
            paragraph.paragraph_format.keep_with_next = True
            if block.dates:
                width = page.page_width - page.left_margin - page.right_margin
                paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
                _run(paragraph, f"\t{block.dates}", italic=True, color=GREY)
        elif block.kind == "point":
            paragraph = add(block.text, style="List Bullet")
            paragraph.paragraph_format.space_after = Pt(1.5 * scale)
        elif block.kind == "skills" and block.label:
            paragraph = add(f"{block.label}{' : ' if cv.language == 'fr' else ': '}", bold=True)
            _run(paragraph, block.text)
        else:
            add(block.text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def letter_to_pdf(text: str, title: str, name: str, contact: list[str], day: date) -> bytes:
    _check_characters([text, title, name, *contact])

    def style(size: float, font="Helvetica", color="000000", after=0.0) -> ParagraphStyle:
        return ParagraphStyle(
            "",
            fontName=font,
            fontSize=size,
            leading=size * 1.4,
            spaceAfter=after,
            textColor=HexColor(f"#{color}"),
        )

    bold = "Helvetica-Bold"
    story = [Paragraph(_xml(name), style(15, bold, BLUE, 2))]
    story += [Paragraph(_xml(line), style(9, color=GREY)) for line in contact]
    line = HRFlowable(width="100%", thickness=0.7, color=HexColor(f"#{BLUE}"), spaceBefore=5)
    story += [line, Spacer(1, 14), Paragraph(f"{day:%d/%m/%Y}", style(10.5, after=10))]
    story.append(Paragraph(_xml(title), style(11, bold, after=12)))
    story += [Paragraph(_xml(part), style(10.5, after=9)) for part in _paragraphs(text)]
    story.append(Paragraph(_xml(name), style(10.5)))
    buffer = BytesIO()
    margin = 2.2 * cm
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=title,
        author=name,
    ).build(story)
    return buffer.getvalue()


def letter_to_word(text: str, title: str, name: str, contact: list[str], day: date) -> bytes:
    document = Document()
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(10.5)
    normal.paragraph_format.space_after = Pt(1.5)
    page = document.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.2)
    page.top_margin = page.bottom_margin = Cm(1.8)

    run = document.add_paragraph().add_run(name)
    run.bold, run.font.size, run.font.color.rgb = True, Pt(15), RGBColor.from_string(BLUE)
    for line in contact:
        run = document.add_paragraph().add_run(line)
        run.font.size, run.font.color.rgb = Pt(9), RGBColor.from_string(GREY)
    _line_under(document.paragraphs[-1])
    document.add_paragraph(f"{day:%d/%m/%Y}").paragraph_format.space_before = Pt(12)
    document.add_paragraph().add_run(title).bold = True
    for part in _paragraphs(text):
        document.add_paragraph(part).paragraph_format.space_after = Pt(9)
    document.add_paragraph(name)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _paragraphs(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"\n\s*\n", text.strip())]


def _visible(cv: WrittenCV) -> list[Block]:
    """Without the lines that the user emptied, and the titles that have nothing under them."""
    blocks = [block for block in cv.blocks if block.text.strip()]
    return [
        block
        for block, after in zip(blocks, [*blocks[1:], None], strict=True)
        if block.kind != "section" or (after and after.kind != "section")
    ]


def _printable(cv: WrittenCV) -> WrittenCV:
    """The same lengths with characters that a PDF has, to measure the page."""

    def clean(text: str) -> str:
        return _clean(text).encode("cp1252", "replace").decode("cp1252")

    fields = ("text", "label", "dates")
    blocks = [b.model_copy(update={f: clean(getattr(b, f)) for f in fields}) for b in cv.blocks]
    return cv.model_copy(update={"blocks": blocks})


def _clean(text: str) -> str:
    return text.translate({0x202F: "\u00a0", 0x2011: "-", 0x2010: "-", 0x2009: " "})


def _xml(text: str) -> str:
    return escape(_clean(text))


def _line_under(paragraph) -> None:
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", BLUE)):
        bottom.set(qn(f"w:{key}"), value)
    borders.append(bottom)
    paragraph._p.get_or_add_pPr().append(borders)
