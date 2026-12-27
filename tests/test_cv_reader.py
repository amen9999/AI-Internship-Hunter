import pytest
from docx import Document
from docx.oxml import parse_xml

from internship_hunter.cv_reader import find_cv, read_cv
from internship_hunter.errors import HunterError

TEXT_BOX = """
<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
     xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
     xmlns:v="urn:schemas-microsoft-com:vml">
  <w:r><mc:AlternateContent>
    <mc:Choice Requires="wps"><w:txbxContent><w:p><w:r><w:t>Terraform</w:t></w:r></w:p>
    </w:txbxContent></mc:Choice>
    <mc:Fallback><w:pict><v:textbox><w:txbxContent><w:p><w:r><w:t>Terraform</w:t></w:r></w:p>
    </w:txbxContent></v:textbox></w:pict></mc:Fallback>
  </mc:AlternateContent></w:r>
</w:p>
"""


def test_reads_every_part_of_a_word_cv(tmp_path):
    document = Document()
    document.add_paragraph("Cloud student")
    table = document.add_table(1, 2)
    table.cell(0, 0).text = "Kubernetes"
    table.cell(0, 1).add_table(1, 1).cell(0, 0).text = "Docker"
    document.element.body.insert(0, parse_xml(TEXT_BOX))
    document.sections[0].header.paragraphs[0].text = "Contact"
    document.save(tmp_path / "original_cv.docx")

    lines = read_cv(find_cv(tmp_path)).split("\n")
    assert sorted(lines) == ["Cloud student", "Contact", "Docker", "Kubernetes", "Terraform"]


def test_explains_what_is_wrong_with_the_cv(tmp_path):
    with pytest.raises(HunterError, match="No CV found"):
        find_cv(tmp_path / "missing")

    file = tmp_path / "original_cv.pdf"
    file.write_text("not a PDF")
    with pytest.raises(HunterError, match="could not be read"):
        read_cv(file)

    Document().save(tmp_path / "original_cv.docx")
    with pytest.raises(HunterError, match="Several CVs"):
        find_cv(tmp_path)
    with pytest.raises(HunterError, match="no text"):
        read_cv(tmp_path / "original_cv.docx")
