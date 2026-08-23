"""Bulk import for the question bank.

The bank is the product's real moat and its real workload, and hand-authoring
one item at a time in `seed.py` does not scale past the 61 items that exist
today. This is the path everything else should come through — a teacher's
spreadsheet exported to JSON, or a batch of AI-drafted items that a human has
signed off.

The design point is that **validation is separate from writing**. `validate()`
is pure and returns every problem it can find; nothing touches the database
until a caller explicitly commits. An import that would produce an
ungradeable paper — two correct answers, a missing topic, a duplicate stem —
must fail loudly at the door rather than surface as a wrong score in front of
a student.

File format (JSON, UTF-8)::

    {
      "subject": "matematika",
      "questions": [
        {
          "topic": "algebra",
          "difficulty": 2,
          "stem_uz": "3x + 7 = 22 tenglamaning ildizi nechaga teng?",
          "stem_ru": "Чему равен корень уравнения 3x + 7 = 22?",
          "explanation_uz": "3x = 15, demak x = 5.",
          "explanation_ru": null,
          "options": [
            {"uz": "3", "ru": null, "correct": false},
            {"uz": "5", "ru": null, "correct": true},
            {"uz": "7", "ru": null, "correct": false},
            {"uz": "15", "ru": null, "correct": false}
          ]
        }
      ]
    }

`stem_ru` and the per-option `ru` may be null — the API falls back to Uzbek.
That is normal for `ona_tili`, which is the Uzbek-language paper.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .i18n import fold
from .models import AnswerOption, Question, Subject, Topic

MIN_OPTIONS = 2
MAX_OPTIONS = 6
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5
OPTION_LABELS = "ABCDEF"


@dataclass
class ImportReport:
    imported: int = 0
    skipped_duplicates: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def __str__(self) -> str:
        lines = [
            f"imported: {self.imported}",
            f"skipped (already in the bank): {self.skipped_duplicates}",
            f"errors: {len(self.errors)}",
        ]
        lines += [f"  - {e}" for e in self.errors]
        return "\n".join(lines)


def load(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate(db: Session, payload: dict[str, Any]) -> tuple[list[str], list[dict]]:
    """Check a payload without writing anything.

    Returns (errors, importable_questions). Questions whose stem already
    exists are dropped from the importable list rather than reported as
    errors, so re-running an import is safe.
    """
    errors: list[str] = []

    subject_code = payload.get("subject")
    if not subject_code:
        return ["'subject' is required"], []

    subject = db.scalars(select(Subject).where(Subject.code == subject_code)).first()
    if subject is None:
        return [f"unknown subject '{subject_code}'"], []

    topics = {
        topic.code: topic
        for topic in db.scalars(select(Topic).where(Topic.subject_id == subject.id)).all()
    }

    rows = payload.get("questions")
    if not isinstance(rows, list) or not rows:
        return ["'questions' must be a non-empty list"], []

    existing_stems = {
        stem_fold
        for (stem_fold,) in db.execute(select(Question.stem_fold)).all()
        if stem_fold
    }
    seen_in_file: dict[str, int] = {}
    importable: list[dict] = []

    for index, row in enumerate(rows, start=1):
        where = f"question {index}"
        problems: list[str] = []

        topic_code = row.get("topic")
        if topic_code not in topics:
            problems.append(
                f"{where}: unknown topic '{topic_code}' for subject '{subject_code}' "
                f"(known: {', '.join(sorted(topics))})"
            )

        stem = (row.get("stem_uz") or "").strip()
        if not stem:
            problems.append(f"{where}: 'stem_uz' is required")

        difficulty = row.get("difficulty", 3)
        if not isinstance(difficulty, int) or not MIN_DIFFICULTY <= difficulty <= MAX_DIFFICULTY:
            problems.append(
                f"{where}: 'difficulty' must be an integer "
                f"{MIN_DIFFICULTY}-{MAX_DIFFICULTY}, got {difficulty!r}"
            )

        options = row.get("options")
        if not isinstance(options, list) or not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
            problems.append(
                f"{where}: needs between {MIN_OPTIONS} and {MAX_OPTIONS} options, "
                f"got {len(options) if isinstance(options, list) else 'none'}"
            )
        else:
            correct = [o for o in options if o.get("correct")]
            if len(correct) != 1:
                # The single most important rule here: grading assumes exactly
                # one key per item, so anything else is an ungradeable paper.
                problems.append(
                    f"{where}: needs exactly one correct option, found {len(correct)}"
                )
            if any(not (o.get("uz") or "").strip() for o in options):
                problems.append(f"{where}: every option needs non-empty 'uz' text")

        if problems:
            errors.extend(problems)
            continue

        key = fold(stem)
        if key in existing_stems:
            continue  # already in the bank; re-running an import is a no-op
        if key in seen_in_file:
            errors.append(
                f"{where}: duplicate stem, already given as question {seen_in_file[key]}"
            )
            continue

        seen_in_file[key] = index
        importable.append({**row, "_topic": topics[topic_code], "_stem_fold": key})

    return errors, importable


def import_questions(
    db: Session, payload: dict[str, Any], *, commit: bool = False
) -> ImportReport:
    """Validate and, when `commit` is set, write the questions.

    Dry-run is the default on purpose: content imports are the one operation
    a non-engineer will run, and a mistake is expensive to unpick.
    """
    errors, importable = validate(db, payload)
    if errors:
        # All or nothing: a partially applied batch is worse than none.
        return ImportReport(errors=errors)

    total = len(payload.get("questions") or [])
    report = ImportReport(
        imported=len(importable),
        skipped_duplicates=total - len(importable),
    )
    if not commit:
        # Dry run: the counts describe what a commit *would* do.
        return report

    report.imported = 0
    for row in importable:
        question = Question(
            topic_id=row["_topic"].id,
            stem_uz=row["stem_uz"].strip(),
            stem_ru=(row.get("stem_ru") or None),
            stem_fold=row["_stem_fold"],
            explanation_uz=(row.get("explanation_uz") or None),
            explanation_ru=(row.get("explanation_ru") or None),
            difficulty=row.get("difficulty", 3),
        )
        db.add(question)
        db.flush()
        for position, option in enumerate(row["options"]):
            db.add(
                AnswerOption(
                    question_id=question.id,
                    label=OPTION_LABELS[position],
                    text_uz=option["uz"].strip(),
                    text_ru=(option.get("ru") or None),
                    is_correct=bool(option.get("correct")),
                    sort_order=position,
                )
            )
        report.imported += 1

    db.commit()
    return report
