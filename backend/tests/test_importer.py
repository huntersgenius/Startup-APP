"""Bulk question import.

Growing the bank is the project's real workload, and the importer is the door
everything comes through. Its job is to make an ungradeable question
impossible to land — a paper with two right answers, or none, would show up as
a wrong score in front of a paying student.
"""

from __future__ import annotations

import json

import pytest

from app.importer import import_questions, load, validate
from app.models import AnswerOption, Question


def payload(**overrides) -> dict:
    question = {
        "topic": "algebra",
        "difficulty": 2,
        "stem_uz": "Import testi uchun savol: 2 + 2 nechaga teng?",
        "stem_ru": "Вопрос для теста импорта: сколько будет 2 + 2?",
        "explanation_uz": "2 + 2 = 4.",
        "options": [
            {"uz": "3", "correct": False},
            {"uz": "4", "correct": True},
            {"uz": "5", "correct": False},
        ],
    }
    question.update(overrides.pop("question", {}))
    return {"subject": "matematika", "questions": [question], **overrides}


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------


def test_a_well_formed_batch_validates(db):
    errors, importable = validate(db, payload())
    assert errors == []
    assert len(importable) == 1


def test_unknown_subject_is_rejected(db):
    errors, importable = validate(db, payload(subject="astrofizika"))
    assert "unknown subject" in errors[0]
    assert importable == []


def test_unknown_topic_names_the_valid_ones(db):
    errors, _ = validate(db, payload(question={"topic": "trigonometriya"}))
    assert "unknown topic" in errors[0]
    # The message has to be actionable for a teacher, not just a rejection.
    assert "algebra" in errors[0]


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ([{"uz": "a", "correct": True}, {"uz": "b", "correct": True}], "exactly one correct"),
        ([{"uz": "a", "correct": False}, {"uz": "b", "correct": False}], "exactly one correct"),
        ([{"uz": "a", "correct": True}], "between 2 and 6 options"),
    ],
)
def test_an_ungradeable_item_cannot_be_imported(db, options, expected):
    errors, _ = validate(db, payload(question={"options": options}))
    assert any(expected in e for e in errors), errors


def test_blank_option_text_is_rejected(db):
    errors, _ = validate(
        db,
        payload(question={"options": [
            {"uz": "  ", "correct": True},
            {"uz": "b", "correct": False},
        ]}),
    )
    assert any("non-empty" in e for e in errors)


def test_missing_stem_is_rejected(db):
    errors, _ = validate(db, payload(question={"stem_uz": "   "}))
    assert any("stem_uz" in e for e in errors)


@pytest.mark.parametrize("difficulty", [0, 6, "hard", None])
def test_difficulty_must_be_in_range(db, difficulty):
    errors, _ = validate(db, payload(question={"difficulty": difficulty}))
    assert any("difficulty" in e for e in errors)


def test_empty_batch_is_rejected(db):
    errors, _ = validate(db, {"subject": "matematika", "questions": []})
    assert errors


def test_a_stem_already_in_the_bank_is_skipped_not_flagged(db):
    """Re-running the same file must be a no-op, not an error."""
    existing = db.query(Question).first()
    errors, importable = validate(db, payload(question={"stem_uz": existing.stem_uz}))
    assert errors == []
    assert importable == []


def test_duplicate_stems_within_one_file_are_caught(db):
    body = payload()
    body["questions"].append(dict(body["questions"][0]))
    errors, _ = validate(db, body)
    assert any("duplicate stem" in e for e in errors)


def test_duplicate_detection_is_script_and_apostrophe_insensitive(db):
    """`Oʻzbek` and `O'zbek` are the same question; the fold key catches it."""
    body = payload()
    body["questions"][0]["stem_uz"] = "Oʻzbek tilida nechta unli tovush bor?"
    body["questions"].append(
        {**body["questions"][0], "stem_uz": "O'zbek tilida nechta unli tovush bor?"}
    )
    errors, importable = validate(db, body)
    # The first already exists in the seeded ona_tili bank under a different
    # apostrophe; both must collapse to nothing importable.
    assert importable == [] or any("duplicate" in e for e in errors)


# --------------------------------------------------------------------------
# Importing
# --------------------------------------------------------------------------


def test_dry_run_reports_without_writing(db):
    before = db.query(Question).count()
    report = import_questions(db, payload(), commit=False)

    assert report.ok
    assert report.imported == 1
    assert db.query(Question).count() == before


def test_commit_writes_the_question_and_its_options(db):
    body = payload(question={"stem_uz": "Import commit testi: 10 ÷ 2 nechaga teng?"})
    report = import_questions(db, body, commit=True)
    assert report.ok and report.imported == 1

    written = db.query(Question).filter_by(stem_uz=body["questions"][0]["stem_uz"]).one()
    options = db.query(AnswerOption).filter_by(question_id=written.id).order_by(
        AnswerOption.sort_order
    ).all()

    assert [o.label for o in options] == ["A", "B", "C"]
    assert sum(1 for o in options if o.is_correct) == 1
    assert written.stem_fold, "the fold key must be populated or search misses it"
    assert written.difficulty == 2


def test_a_batch_with_any_error_writes_nothing(db):
    """All or nothing — a half-applied import is worse than a rejected one."""
    before = db.query(Question).count()
    body = payload(question={"stem_uz": "Yaroqli savol: 6 × 6 nechaga teng?"})
    body["questions"].append(
        {
            "topic": "algebra",
            "difficulty": 2,
            "stem_uz": "Yaroqsiz savol",
            "options": [{"uz": "a", "correct": True}, {"uz": "b", "correct": True}],
        }
    )

    report = import_questions(db, body, commit=True)

    assert not report.ok
    assert report.imported == 0
    assert db.query(Question).count() == before


def test_reimporting_the_same_file_changes_nothing(db):
    body = payload(question={"stem_uz": "Idempotentlik testi: 9 − 4 nechaga teng?"})
    assert import_questions(db, body, commit=True).imported == 1
    after_first = db.query(Question).count()

    second = import_questions(db, body, commit=True)

    assert second.ok
    assert second.imported == 0
    assert second.skipped_duplicates == 1
    assert db.query(Question).count() == after_first


def test_imported_questions_are_immediately_usable_in_a_paper(client, auth, db):
    """An import that does not reach students is not an import."""
    body = {
        "subject": "matematika",
        "questions": [
            {
                "topic": "algebra",
                "difficulty": 3,
                "stem_uz": f"Yangi import savoli #{n}: {n} × 3 nechaga teng?",
                "options": [
                    {"uz": str(n * 3), "correct": True},
                    {"uz": str(n * 3 + 1), "correct": False},
                    {"uz": str(n * 3 + 2), "correct": False},
                ],
            }
            for n in range(1, 6)
        ],
    }
    assert import_questions(db, body, commit=True).imported == 5

    headers, _ = auth()
    exam = next(e for e in client.get("/exams").json() if e["code"] == "milliy_matematika")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)
    assert paper.status_code == 201


def test_the_shipped_example_file_is_valid(db):
    """The example doubles as the format's documentation, so it must work."""
    from pathlib import Path

    example = Path(__file__).resolve().parent.parent / "content" / "example-matematika.json"
    errors, _ = validate(db, load(example))
    assert errors == []


def test_load_reads_utf8(tmp_path, db):
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")
    assert load(path)["questions"][0]["stem_ru"].startswith("Вопрос")
