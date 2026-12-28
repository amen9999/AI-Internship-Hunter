"""Draws the CV and the letter as PDF and Word files, in the chosen design (see design.py)."""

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
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table

from job_hunter.cv_writer import Block, WrittenCV
from job_hunter.design import Design, is_western, missing_characters, pdf_fonts

GREY = "595959"
# Word wants the parts of a paragraph in this order
AFTER_BORDERS = "w:shd w:tabs w:spacing w:ind w:contextualSpacing w:jc w:outlineLvl w:rPr".split()
MARGIN = 1.6
DATES_WIDTH = 4.6
# The text gets a little smaller when that is enough to keep the CV on one page
SCALES = (1.0, 0.96, 0.92, 0.88)


def to_pdf(cv: WrittenCV, name: str, contact: list[str], design: Design | None = None) -> bytes:
    return _pdf_with_scale(cv, name, contact, design or Design())[0]


def _pdf_with_scale(
    cv: WrittenCV, name: str, contact: list[str], design: Design
) -> tuple[bytes, float]:
    text = "\n".join([name, *contact, *(f"{b.label}{b.text}{b.dates}" for b in cv.blocks)])
    # The titles are written in capitals
    fonts = pdf_fonts(design, _clean(text + text.upper()))
    first = None
    for scale in SCALES:
        content, pages = _draw_pdf(cv, name, contact, scale, design, fonts)
        if pages == 1:
            return content, scale
        first = first or content
    return first, 1.0


def _draw_pdf(
    cv: WrittenCV,
    name: str,
    contact: list[str],
    scale: float,
    design: Design,
    fonts: tuple[str, str, str],
) -> tuple[bytes, int]:
    look, ink = design.look(), design.ink()
    side = TA_CENTER if look.centered else TA_LEFT

    def style(size: float, bold=False, italic=False, color="000000", **options) -> ParagraphStyle:
        options = {
            key: value * scale if key.startswith("space") else value
            for key, value in options.items()
        }
        return ParagraphStyle(
            "",
            fontName=fonts[1 if bold else 2 if italic else 0],
            fontSize=size * scale,
            leading=size * 1.32 * scale,
            textColor=HexColor(f"#{color}"),
            **options,
        )

    body = style(9.6, spaceAfter=1.5)
    entry = style(9.8, bold=True)
    dates = style(9.4, italic=True, color=GREY, alignment=TA_RIGHT)
    point = style(9.6, leftIndent=11, bulletIndent=2, spaceAfter=1.5)
    section = style(11, bold=True, color=ink, spaceBefore=9)
    if look.filled_titles:
        section.backColor = HexColor(f"#{_light(ink)}")
        section.borderPadding = (2 * scale, 4, 3 * scale, 4)
        section.leftIndent = section.rightIndent = 4
        section.spaceBefore, section.spaceAfter = 11 * scale, 6 * scale
    small = style(9, color=GREY, alignment=side)
    title = style(17 if look.centered else 20, bold=True, color=ink, alignment=side)
    story = [Paragraph(_xml(name), title)]
    after_name = [Paragraph(_xml(line), small) for line in contact]
    for block in _visible(cv):
        text = _xml(block.text)
        if block.kind == "headline":
            story.append(Paragraph(text, style(11, alignment=side, spaceBefore=2, spaceAfter=2)))
            continue
        story, after_name = story + after_name, []
        if block.kind == "section":
            title = Paragraph(_xml(block.text.upper()), section)
            title.keepWithNext = True
            story.append(title)
            if not look.filled_titles:
                line = HRFlowable(
                    width="100%",
                    thickness=0.7,
                    color=HexColor(f"#{ink}"),
                    spaceBefore=1,
                    spaceAfter=4,
                )
                line.keepWithNext = True
                story.append(line)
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


def to_word(cv: WrittenCV, name: str, contact: list[str], design: Design | None = None) -> bytes:
    design = design or Design()
    look, ink = design.look(), design.ink()
    document = Document()
    scale = _pdf_with_scale(_printable(cv, design), "Name", ["Contact"] * len(contact), design)[1]
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = look.word_font, Pt(9.5 * scale)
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
        run.font.name, run.font.size = look.word_font, Pt(size * scale)
        run.bold, run.italic = bold, italic
        if color:
            run.font.color.rgb = RGBColor.from_string(color)

    add(name, size=17 if look.centered else 20, bold=True, color=ink, center=look.centered)
    waiting = list(contact)
    for block in _visible(cv):
        if block.kind == "headline":
            add(block.text, size=11, center=look.centered)
            continue
        while waiting:
            add(waiting.pop(0), size=9, color=GREY, center=look.centered)
        if block.kind == "section":
            paragraph = add(block.text.upper(), size=11, bold=True, color=ink, style="Heading 1")
            paragraph.paragraph_format.space_before = Pt(8 * scale)
            paragraph.paragraph_format.space_after = Pt(3 * scale)
            if look.filled_titles:
                _fill(paragraph, _light(ink))
            else:
                _line_under(paragraph, ink)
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


def letter_to_pdf(
    text: str, title: str, name: str, contact: list[str], day: date, design: Design | None = None
) -> bytes:
    design = design or Design()
    ink = design.ink()
    normal, bold, _ = pdf_fonts(design, _clean("\n".join([text, title, name, *contact])))

    def style(size: float, font=normal, color="000000", after=0.0) -> ParagraphStyle:
        return ParagraphStyle(
            "",
            fontName=font,
            fontSize=size,
            leading=size * 1.4,
            spaceAfter=after,
            textColor=HexColor(f"#{color}"),
        )

    story = [Paragraph(_xml(name), style(15, bold, ink, 2))]
    story += [Paragraph(_xml(line), style(9, color=GREY)) for line in contact]
    line = HRFlowable(width="100%", thickness=0.7, color=HexColor(f"#{ink}"), spaceBefore=5)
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


def letter_to_word(
    text: str, title: str, name: str, contact: list[str], day: date, design: Design | None = None
) -> bytes:
    design = design or Design()
    document = Document()
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = design.look().word_font, Pt(10.5)
    normal.paragraph_format.space_after = Pt(1.5)
    page = document.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.2)
    page.top_margin = page.bottom_margin = Cm(1.8)

    run = document.add_paragraph().add_run(name)
    run.bold, run.font.size, run.font.color.rgb = True, Pt(15), RGBColor.from_string(design.ink())
    for line in contact:
        run = document.add_paragraph().add_run(line)
        run.font.size, run.font.color.rgb = Pt(9), RGBColor.from_string(GREY)
    _line_under(document.paragraphs[-1], design.ink())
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


def _printable(cv: WrittenCV, design: Design) -> WrittenCV:
    """The same lengths with characters that a PDF has, to measure the page."""

    def clean(text: str) -> str:
        text = _clean(text)
        if is_western(text):
            return text
        missing = missing_characters(design, text + text.upper())
        return text.translate({ord(character): "x" for character in missing})

    fields = ("text", "label", "dates")
    blocks = [b.model_copy(update={f: clean(getattr(b, f)) for f in fields}) for b in cv.blocks]
    return cv.model_copy(update={"blocks": blocks})


def _light(color: str) -> str:
    """The same color, almost white."""
    parts = [int(color[i : i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(255 - (255 - part) * 0.1):02X}" for part in parts)


def _clean(text: str) -> str:
    return text.translate({0x202F: "\u00a0", 0x2011: "-", 0x2010: "-", 0x2009: " "})


def _xml(text: str) -> str:
    return escape(_clean(text))


def _fill(paragraph, color: str) -> None:
    shade = OxmlElement("w:shd")
    for key, value in (("val", "clear"), ("color", "auto"), ("fill", color)):
        shade.set(qn(f"w:{key}"), value)
    paragraph._p.get_or_add_pPr().insert_element_before(shade, *AFTER_BORDERS[1:])


def _line_under(paragraph, color: str) -> None:
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", color)):
        bottom.set(qn(f"w:{key}"), value)
    borders.append(bottom)
    paragraph._p.get_or_add_pPr().insert_element_before(borders, *AFTER_BORDERS)
