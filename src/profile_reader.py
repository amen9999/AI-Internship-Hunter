from pathlib import Path
from pypdf import PdfReader
from docx import Document

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CV_FOLDER = PROJECT_ROOT / "cv"


def extract_pdf(file_path: Path) -> str:
    reader = PdfReader(str(file_path))
    pages = []

    for page in reader.pages:
        pages.append(page.extract_text() or "")

    return "\n".join(pages)


def extract_docx(file_path: Path) -> str:
    document = Document(file_path)

    paragraphs = [
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]

    return "\n".join(paragraphs)


def extract_cv() -> str:
    supported_files = [
        file for file in CV_FOLDER.iterdir()
        if file.suffix.lower() in [".pdf", ".docx"]
        and file.name.lower().startswith("original_cv")
    ]

    if not supported_files:
        raise FileNotFoundError(
            "No original_cv.pdf or original_cv.docx found in the cv folder."
        )

    if len(supported_files) > 1:
        raise ValueError("Multiple original CV files found. Keep only one.")

    file_path = supported_files[0]

    if file_path.suffix.lower() == ".pdf":
        text = extract_pdf(file_path)
    else:
        text = extract_docx(file_path)

    if not text.strip():
        raise ValueError("No text could be extracted from your CV.")

    return text


if __name__ == "__main__":
    cv_text = extract_cv()

    output_folder = PROJECT_ROOT / "data"
    output_folder.mkdir(exist_ok=True)

    output_file = output_folder / "extracted_cv.txt"
    output_file.write_text(cv_text, encoding="utf-8")

    print("CV extraction successful!")
    print(f"Characters extracted: {len(cv_text)}")
    print(f"Saved to: {output_file}")

    print("\nCV preview:")
    print("-" * 50)
    print(cv_text[:1000])
