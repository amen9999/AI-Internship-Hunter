"""Remembers the offers in a small SQLite database, so each one is read by Gemini only once."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date, datetime
from pathlib import Path

from pydantic import AliasChoices, BaseModel, Field

from job_hunter.deadlines import start_has_passed
from job_hunter.offers import Offer, completeness, same_offer

STATUSES = {
    "new": "New",
    "interested": "Interested",
    "applied": "Applied",
    "ignored": "Not for me",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY,
    offer TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    assessment TEXT,
    cv_id TEXT,
    page TEXT,
    checked TEXT
);
CREATE TABLE IF NOT EXISTS pauses (source TEXT PRIMARY KEY, until TEXT NOT NULL);
"""


class Assessment(BaseModel):
    """What Gemini found in one offer, after the checks in matching.py."""

    # False for another kind of job, or a page that is not one offer. Older versions of the app
    # saved it under the other name
    is_wanted: bool = Field(validation_alias=AliasChoices("is_wanted", "is_internship"))
    score: int
    reason: str
    missing_skills: list[str] = Field(default_factory=list)
    # The skills that the offer asks for, in its own words
    asked_skills: list[str] = Field(default_factory=list)
    deadline: date | None = None
    # "2027-02", or only "2027"
    start: str | None = None


class SavedOffer(BaseModel):
    id: int
    offer: Offer
    status: str = "new"
    first_seen: date
    last_seen: date
    assessment: Assessment | None = None
    # The CV and the search that the score was made for
    scored_for: str | None = None
    # What page.py found: open, closed or unknown
    page: str | None = None
    checked: date | None = None

    def is_closed(self, today: date | None = None) -> bool:
        today = today or date.today()
        if self.page == "closed":
            return True
        if not self.assessment:
            return False
        deadline, start = self.assessment.deadline, self.assessment.start
        return bool((deadline and deadline < today) or (start and start_has_passed(start, today)))

    def is_rejected(self) -> bool:
        return self.assessment is not None and not self.assessment.is_wanted


class Store:
    def __init__(self, file: Path):
        file.parent.mkdir(parents=True, exist_ok=True)
        self.file = file
        with self._connect() as database:
            database.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.file, timeout=30)) as database:
            database.row_factory = sqlite3.Row
            with database:
                yield database

    def all(self) -> list[SavedOffer]:
        with self._connect() as database:
            return [_read(row) for row in database.execute("SELECT * FROM offers ORDER BY id")]

    def add(self, offers: list[Offer], today: date | None = None) -> int:
        """Save the offers and return how many are new. A known offer keeps its status."""
        day = (today or date.today()).isoformat()
        known = [(saved.id, saved.offer) for saved in self.all()]
        added = 0
        with self._connect() as database:
            for offer in sorted(offers, key=completeness, reverse=True):
                position = next((i for i, (_, o) in enumerate(known) if same_offer(o, offer)), None)
                if position is None:
                    row = database.execute(
                        "INSERT INTO offers (offer, first_seen, last_seen) VALUES (?, ?, ?)",
                        (offer.model_dump_json(), day, day),
                    )
                    known.append((row.lastrowid, offer))
                    added += 1
                    continue
                number, old = known[position]
                best = max(old, offer, key=completeness)
                known[position] = (number, best)
                database.execute(
                    "UPDATE offers SET offer = ?, last_seen = ? WHERE id = ?",
                    (best.model_dump_json(), day, number),
                )
        return added

    def save_assessment(
        self, number: int, assessment: Assessment, scored_for: str, offer: Offer
    ) -> None:
        with self._connect() as database:
            database.execute(
                "UPDATE offers SET assessment = ?, cv_id = ?, offer = ? WHERE id = ?",
                (assessment.model_dump_json(), scored_for, offer.model_dump_json(), number),
            )

    def save_page(self, number: int, page: str, offer: Offer, today: date | None = None) -> None:
        with self._connect() as database:
            database.execute(
                "UPDATE offers SET page = ?, checked = ?, offer = ? WHERE id = ?",
                (page, (today or date.today()).isoformat(), offer.model_dump_json(), number),
            )

    def set_status(self, number: int, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f"Unknown status: {status}")
        with self._connect() as database:
            database.execute("UPDATE offers SET status = ? WHERE id = ?", (status, number))

    def pause(self, source: str, until: datetime) -> None:
        with self._connect() as database:
            database.execute(
                "INSERT OR REPLACE INTO pauses VALUES (?, ?)", (source, until.isoformat())
            )

    def paused_until(self, source: str) -> datetime | None:
        with self._connect() as database:
            row = database.execute(
                "SELECT until FROM pauses WHERE source = ?", (source,)
            ).fetchone()
        return datetime.fromisoformat(row["until"]) if row else None


def _read(row: sqlite3.Row) -> SavedOffer:
    assessment = row["assessment"]
    return SavedOffer(
        id=row["id"],
        offer=Offer.model_validate_json(row["offer"]),
        status=row["status"],
        first_seen=row["first_seen"],
        last_seen=row["last_seen"],
        assessment=Assessment.model_validate_json(assessment) if assessment else None,
        scored_for=row["cv_id"],
        page=row["page"],
        checked=row["checked"],
    )
