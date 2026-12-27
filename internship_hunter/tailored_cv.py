"""Puts the parts of the CV that matter for an offer first. It never changes a word."""

from internship_hunter.matching import has_skill
from internship_hunter.outline import Entry, Lines, Outline, Section

# Jobs and degrees stay in the order of their dates
KEEP_ORDER = ("experience", "education")
BULLETS = "•●▪◦‣∙·*-–—➢✓ \t\u00a0\uf0b7"


def join_lines(lines: Lines, text: list[str]) -> str:
    """One paragraph from lines that a PDF cut, without the bullet character."""
    parts = [line.strip() for line in text[lines.first : lines.last + 1] if line.strip()]
    return " ".join(parts).lstrip(BULLETS)


def reorder(outline: Outline, text: list[str], skills: list[str]) -> Outline:
    """Sort by the number of the offer's skills in each part. Equal parts keep their order."""

    def shared(*groups: Lines) -> int:
        content = "\n".join(join_lines(group, text) for group in groups)
        return sum(has_skill(skill, content) for skill in skills)

    def sort_entry(entry: Entry) -> Entry:
        return Entry(title=entry.title, points=sorted(entry.points, key=lambda p: -shared(p)))

    def sort_section(section: Section) -> Section:
        entries = [sort_entry(entry) for entry in section.entries]
        if section.kind not in KEEP_ORDER:
            entries.sort(key=lambda entry: -shared(entry.title, *entry.points))
        return section.model_copy(update={"entries": entries})

    return outline.model_copy(update={"sections": [sort_section(s) for s in outline.sections]})
