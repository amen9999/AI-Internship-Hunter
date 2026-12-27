"""Reads a PDF with several columns in the right order: one column after the other."""

import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTContainer, LTTextLine

from job_hunter.text import fold

# Words of the section titles of a CV, in the languages of the countries where the app searches
SECTIONS = {
    "experience": r"experiences?|internships?|employment|stages?|parcours|berufserfahrung"
    r"|experiencias?|esperienz[ae]|werkervaring|doswiadczenie|erhvervserfaring|arbetslivserfarenhet",
    "education": r"education|studies|formations?|etudes|diplomes?|ausbildung|studium|bildung"
    r"|formacion|educacion|istruzione|formazione|opleiding(?:en)?|formacao|wyksztalcenie"
    r"|uddannelse|utbildning|utdanning",
    "skills": r"skills|competences?|technologies|kenntnisse|fahigkeiten|competenze|competencias"
    r"|habilidades|vaardigheden|umiejetnosci|kompetencer|kompetenser",
    "other": r"projects?|projets?|proyectos?|progetti|projekte|languages|langues|sprachen|idiomas"
    r"|lingue|talen|certifications?|certificates|certificats|interests|hobbies|loisirs|contact"
    r"|profile?|profil|summary|about me|a propos",
}
MIN_LINES = 3


class Piece(NamedTuple):
    """A line of text and its place on the page. `y` goes down, from the top."""

    x0: float
    x1: float
    y0: float
    y1: float
    text: str

    @property
    def middle(self) -> float:
        return (self.y0 + self.y1) / 2


def section_kind(line: str) -> str | None:
    """The kind of section that this line is the title of, or None."""
    text = " ".join(re.findall(r"[^\W\d_]+", fold(line)))
    if re.fullmatch(r"\w(?: \w){4,}", text):
        # "S K I L L S"
        text = text.replace(" ", "")
    if not text or len(text.split()) > 4 or re.search(r"\d|[.,;]", line):
        return None
    for kind, words in SECTIONS.items():
        if re.search(rf"\b(?:{words})\b", text):
            return kind
    return None


def read_columns(file: Path) -> tuple[str, int]:
    """The text in the order that a person reads it, and the highest number of columns."""
    return _read_columns(file, file.stat().st_mtime_ns)


# The dashboard asks for the same file at each click
@lru_cache(maxsize=4)
def _read_columns(file: Path, changed: int) -> tuple[str, int]:
    pages, most = [], 1
    for page in extract_pages(file, laparams=LAParams()):
        pieces = [
            Piece(line.x0, line.x1, page.height - line.y1, page.height - line.y0, text)
            for line in _text_lines(page)
            if (text := " ".join(line.get_text().split()))
        ]
        lines, columns = _in_order(pieces)
        pages += lines
        most = max(most, columns)
    return "\n".join(pages), most


def _text_lines(container: LTContainer):
    for item in container:
        if isinstance(item, LTTextLine):
            yield item
        elif isinstance(item, LTContainer):
            yield from _text_lines(item)


def _in_order(pieces: list[Piece]) -> tuple[list[str], int]:
    for title in sorted(pieces, key=lambda piece: piece.x0):
        found = _split(pieces, title.x0 - 1) if section_kind(title.text) else None
        if found:
            above, left, right, below = found
            parts = [_in_order(part) for part in (above, left, right, below)]
            columns = max(parts[0][1], parts[1][1] + parts[2][1], parts[3][1])
            return [line for lines, _ in parts for line in lines], columns
    return _rows(pieces), 1


def _split(pieces: list[Piece], x: float) -> tuple[list[Piece], ...] | None:
    """Cut the page at `x` if there is a column on each side, with its own section title.

    A date on the right of a job is not a column, because it has no section title.
    """
    crossing = sorted(piece.middle for piece in pieces if piece.x0 < x < piece.x1)
    # The columns are between two lines that take the whole width, or the ends of the page
    limits = [float("-inf"), *crossing, float("inf")]
    for top, bottom in zip(limits, limits[1:], strict=False):
        inside = [piece for piece in pieces if top < piece.middle < bottom]
        left = [piece for piece in inside if piece.x1 <= x]
        right = [piece for piece in inside if piece.x0 >= x]
        if all(
            len(side) >= MIN_LINES and any(section_kind(piece.text) for piece in side)
            for side in (left, right)
        ):
            above = [piece for piece in pieces if piece.middle <= top]
            below = [piece for piece in pieces if piece.middle >= bottom]
            return above, left, right, below
    return None


def _rows(pieces: list[Piece]) -> list[str]:
    """Join the pieces that are side by side, such as a job and its dates."""
    rows: list[list[Piece]] = []
    for piece in sorted(pieces, key=lambda piece: piece.middle):
        last = rows[-1][0] if rows else None
        if last and last.y0 < piece.middle < last.y1:
            rows[-1].append(piece)
        else:
            rows.append([piece])
    return [" ".join(piece.text for piece in sorted(row)) for row in rows]
