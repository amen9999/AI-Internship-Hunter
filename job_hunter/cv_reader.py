"""Reads the text of a CV in PDF or Word format."""

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from pypdf import PdfReader

from job_hunter.errors import HunterError
from job_hunter.pdf_layout import read_columns

FILE_NAME = "original_cv"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def find_cv(folder: Path) -> Path:
    files = []
    if folder.is_dir():
        files = [
            file
            for file in folder.iterdir()
            if file.stem.lower() == FILE_NAME and file.suffix.lower() in (".pdf", ".docx")
        ]
    if not files:
        raise HunterError(
            f"No CV found. Put it in {folder} and name it {FILE_NAME}.pdf or {FILE_NAME}.docx."
        )
    if len(files) > 1:
        raise HunterError(f"Several CVs found in {folder}. Keep only one.")
    return files[0]


def read_cv(file: Path) -> str:
    try:
        text = read_pdf(file) if file.suffix.lower() == ".pdf" else read_docx(file)
    except Exception as error:
        raise HunterError(f"{file.name} could not be read: {error}") from error
    if not text.strip():
        raise HunterError(f"{file.name} contains no text. A scanned CV can't be read.")
    return text


def read_pdf(file: Path) -> str:
    text, columns = read_columns(file)
    if columns > 1:
        return text
    return "\n".join(page.extract_text() or "" for page in PdfReader(file).pages)


def read_docx(file: Path) -> str:
    """Read the paragraphs, tables, text boxes, headers and footers."""
    document = Document(str(file))
    parts = [document.element.body]
    for section in document.sections:
        for part in (section.header, section.footer):
            if not part.is_linked_to_previous:
                parts.append(part._element)
    lines = [_paragraph_text(p) for part in parts for p in part.iter(qn("w:p"))]
    return "\n".join(line for line in lines if line.strip())


def _paragraph_text(paragraph) -> str:
    pieces = []
    for node in paragraph.iter(qn("w:t"), qn("w:tab"), qn("w:br")):
        # A text box is stored inside a paragraph and has its own paragraphs,
        # and Word keeps a second copy of it in a "fallback" for old versions
        if next(node.iterancestors(qn("w:p"))) is not paragraph:
            continue
        if next(node.iterancestors(MC_FALLBACK), None) is not None:
            continue
        if node.tag == qn("w:t"):
            pieces.append(node.text or "")
        elif node.getparent().tag == qn("w:r"):
            pieces.append("\t" if node.tag == qn("w:tab") else "\n")
    return "".join(pieces)
