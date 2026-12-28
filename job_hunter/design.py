"""The look of the CV and the letter: a design, a color and the fonts.

Every design has one column, normal text and usual titles, so that an ATS can read it.
"""

from functools import cache
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import BaseModel, ValidationError
from reportlab.pdfbase.pdfmetrics import registerFont, registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont

from job_hunter import config
from job_hunter.errors import HunterError

FONTS_FOLDER = Path(__file__).parent / "fonts"
COLORS = {
    "blue": "1F3A6E",
    "green": "1D5C4A",
    "red": "7A1F2B",
    "black": "1A1A1A",
}


class Style(NamedTuple):
    # The standard fonts of a PDF, and the font for the characters that they don't have
    pdf_fonts: tuple[str, str, str]
    other_font: str
    word_font: str
    centered: bool
    # A light background behind the section titles, instead of a line under them
    filled_titles: bool


STYLES = {
    "simple": Style(
        ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"), "NotoSans", "Arial", True, False
    ),
    "modern": Style(
        ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"), "NotoSans", "Calibri", False, True
    ),
    "classic": Style(
        ("Times-Roman", "Times-Bold", "Times-Italic"),
        "NotoSerif",
        "Times New Roman",
        True,
        False,
    ),
}


class Design(BaseModel):
    style: Literal["simple", "modern", "classic"] = "simple"
    color: Literal["blue", "green", "red", "black"] = "blue"

    def look(self) -> Style:
        return STYLES[self.style]

    def ink(self) -> str:
        return COLORS[self.color]


def load() -> Design:
    try:
        return Design.model_validate_json(config.DESIGN_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return Design()


def save(design: Design) -> None:
    config.DESIGN_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.DESIGN_FILE.write_text(design.model_dump_json(indent=2), encoding="utf-8")


def pdf_fonts(design: Design, text: str) -> tuple[str, str, str]:
    """The normal, bold and italic fonts that have every character of the text."""
    look = design.look()
    if is_western(text):
        return look.pdf_fonts
    names = _register(look.other_font)
    missing = missing_characters(design, text)
    if missing:
        raise HunterError(
            f"The PDF can't show the character {missing[0]}. Use the Word file instead."
        )
    return names


def is_western(text: str) -> bool:
    """The standard fonts of a PDF only have these characters."""
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def missing_characters(design: Design, text: str) -> list[str]:
    known = _characters(design.look().other_font)
    return [character for character in text if ord(character) not in known and character != "\n"]


@cache
def _register(family: str) -> tuple[str, str, str]:
    names = tuple(f"{family}-{style}" for style in ("Regular", "Bold", "Italic"))
    for name in names:
        registerFont(TTFont(name, FONTS_FOLDER / f"{name}.ttf"))
    normal, bold, italic = names
    # So that <b> finds the bold one
    registerFontFamily(normal, normal=normal, bold=bold, italic=italic, boldItalic=bold)
    return names


@cache
def _characters(family: str) -> frozenset[int]:
    return frozenset(TTFont("check", FONTS_FOLDER / f"{family}-Regular.ttf").face.charToGlyph)
