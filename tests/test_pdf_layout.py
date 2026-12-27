import pytest
from pdf import make_pdf

from job_hunter.cv_reader import read_cv
from job_hunter.pdf_layout import read_columns, section_kind

LEFT = ["SKILLS", "Docker", "Python", "LANGUAGES", "French"]
RIGHT = ["EXPERIENCE", "Web intern", "Built a website", "EDUCATION", "Engineering degree"]


def column(x, top, lines):
    return [(x, top + 15 * number, line) for number, line in enumerate(lines)]


def test_reads_one_column_after_the_other(tmp_path):
    texts = [(200, 40, "Jane Example"), (40, 60, "Cloud student " * 7)]
    # The lines are side by side, and the file has them in a mixed order
    for left, right in zip(column(40, 100, LEFT), column(250, 100, RIGHT), strict=True):
        texts += [left, right]
    text, columns = read_columns(make_pdf(tmp_path / "cv.pdf", texts))
    assert columns == 2
    assert text.split("\n") == ["Jane Example", ("Cloud student " * 7).strip(), *LEFT, *RIGHT]


def test_reads_three_columns(tmp_path):
    third = ["PROJECTS", "Game", "Website"]
    texts = column(40, 100, LEFT) + column(200, 104, RIGHT) + column(400, 100, third)
    text, columns = read_columns(make_pdf(tmp_path / "cv.pdf", texts))
    assert columns == 3
    assert text.split("\n") == [*LEFT, *RIGHT, *third]


def test_dates_on_the_right_are_not_a_column(tmp_path):
    texts = column(40, 100, ["EXPERIENCE", "Web intern", "Shop assistant", "SKILLS", "Docker"])
    texts += [(450, 115, "June 2026"), (450, 130, "May 2025"), (450, 160, "2 years")]
    file = make_pdf(tmp_path / "cv.pdf", texts)
    text, columns = read_columns(file)
    assert columns == 1
    assert "Web intern June 2026" in text
    # The usual reader is used then
    assert "EXPERIENCE" in read_cv(file)


def test_titles_in_the_middle_are_not_a_column(tmp_path):
    texts = []
    for number, title in enumerate(["EXPERIENCE", "EDUCATION", "SKILLS"]):
        top = 100 + 60 * number
        texts += [(270, top, title), *column(40, top + 15, ["Long line of text " * 5] * 2)]
    assert read_columns(make_pdf(tmp_path / "cv.pdf", texts))[1] == 1


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("EXPÉRIENCE PROFESSIONNELLE", "experience"),
        ("Technical skills:", "skills"),
        ("S K I L L S", "skills"),
        ("Berufserfahrung", "experience"),
        ("Formation", "education"),
        ("Experience with Docker, Helm", None),
        ("Projects of 2026", None),
        ("Docker", None),
    ],
)
def test_recognises_section_titles(line, kind):
    assert section_kind(line) == kind
