"""Paper generation, grading and the readiness verdict.

This module is the product. Everything else is plumbing around it.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import thresholds as th
from .models import (
    Attempt,
    AttemptItem,
    AttemptStatus,
    ExamBlock,
    ExamKind,
    ExamTemplate,
    Question,
    Topic,
    Verdict,
)

# How much better than the pass mark a prediction must be before we are
# willing to tell a student they are ready. Expressed as a fraction of the
# paper's maximum score.
CONFIDENCE_BAND = Decimal("0.08")

# Most-recent-first weights for blending a student's recent attempts into one
# prediction. A single strong paper should not, on its own, promise a pass.
PREDICTION_WEIGHTS = (Decimal("0.60"), Decimal("0.25"), Decimal("0.15"))

# How many previous attempts are consulted when avoiding question repeats.
REPEAT_LOOKBACK_ATTEMPTS = 3


class NotEnoughQuestions(RuntimeError):
    def __init__(self, subject_code: str, wanted: int, available: int):
        self.subject_code = subject_code
        self.wanted = wanted
        self.available = available
        super().__init__(
            f"subject '{subject_code}' needs {wanted} questions but only {available} are active"
        )


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------
# Paper generation
# --------------------------------------------------------------------------


def _recently_seen_question_ids(db: Session, user_id: int, template_id: int) -> set[int]:
    recent = db.scalars(
        select(Attempt.id)
        .where(Attempt.user_id == user_id, Attempt.template_id == template_id)
        .order_by(Attempt.id.desc())
        .limit(REPEAT_LOOKBACK_ATTEMPTS)
    ).all()
    if not recent:
        return set()
    return set(
        db.scalars(select(AttemptItem.question_id).where(AttemptItem.attempt_id.in_(recent))).all()
    )


def _select_block_questions(
    pool: list[Question], wanted: int, avoid: set[int], rng: random.Random
) -> list[Question]:
    """Pick `wanted` questions with topic coverage and a difficulty spread.

    Questions the student has seen in their recent attempts are held back and
    only used if the bank is too thin to fill the paper without them.
    """
    fresh = [q for q in pool if q.id not in avoid]
    stale = [q for q in pool if q.id in avoid]

    def draft(candidates: list[Question], need: int) -> list[Question]:
        if need <= 0 or not candidates:
            return []
        by_topic: dict[int, list[Question]] = defaultdict(list)
        for q in candidates:
            by_topic[q.topic_id].append(q)
        for questions in by_topic.values():
            # Shuffle first, then order by difficulty so that round-robin draws
            # easy-to-hard within each topic rather than always the same items.
            rng.shuffle(questions)
            questions.sort(key=lambda q: q.difficulty)

        picked: list[Question] = []
        topic_ids = sorted(by_topic)
        rng.shuffle(topic_ids)
        cursor = 0
        while len(picked) < need:
            progressed = False
            for topic_id in topic_ids:
                bucket = by_topic[topic_id]
                if cursor < len(bucket):
                    picked.append(bucket[cursor])
                    progressed = True
                    if len(picked) == need:
                        break
            if not progressed:
                break
            cursor += 1
        return picked

    chosen = draft(fresh, wanted)
    if len(chosen) < wanted:
        chosen += draft(stale, wanted - len(chosen))
    rng.shuffle(chosen)
    return chosen


def build_paper(
    db: Session,
    template: ExamTemplate,
    user_id: int,
    rng: random.Random | None = None,
) -> list[tuple[ExamBlock, Question]]:
    """Materialise one paper as an ordered list of (block, question) pairs."""
    rng = rng or random.Random()
    avoid = _recently_seen_question_ids(db, user_id, template.id)
    paper: list[tuple[ExamBlock, Question]] = []

    for block in sorted(template.blocks, key=lambda b: b.sort_order):
        pool = list(
            db.scalars(
                select(Question)
                .join(Topic, Question.topic_id == Topic.id)
                .options(selectinload(Question.options))
                .where(Topic.subject_id == block.subject_id, Question.is_active.is_(True))
            ).all()
        )
        if len(pool) < block.question_count:
            raise NotEnoughQuestions(block.subject.code, block.question_count, len(pool))
        for question in _select_block_questions(pool, block.question_count, avoid, rng):
            paper.append((block, question))

    return paper


def correct_option_id(question: Question) -> int:
    for option in question.options:
        if option.is_correct:
            return option.id
    raise ValueError(f"question {question.id} has no correct option")


# --------------------------------------------------------------------------
# Grading
# --------------------------------------------------------------------------


@dataclass
class BreakdownRow:
    key: str
    name_uz: str
    name_ru: str | None
    total: int
    correct: int
    points_earned: Decimal
    points_possible: Decimal

    @property
    def percent(self) -> Decimal:
        if self.points_possible == 0:
            return Decimal("0.00")
        return _q(self.points_earned / self.points_possible * 100)


@dataclass
class GradeResult:
    raw_points: Decimal
    max_points: Decimal
    percent: Decimal
    correct_count: int
    question_count: int
    answered_count: int
    predicted_points: Decimal
    verdict: Verdict
    pass_points: Decimal
    # Milliy Sertifikat only: the official level this score earns (A+ … C), or
    # None when the score is below 46.0 and no certificate is issued. This is
    # what candidates actually care about — an A or better awards maximum DTM
    # points for the subject.
    certificate_level: str | None = None
    predicted_certificate_level: str | None = None
    by_subject: list[BreakdownRow] = field(default_factory=list)
    by_topic: list[BreakdownRow] = field(default_factory=list)

    @property
    def weakest_topics(self) -> list[BreakdownRow]:
        """The topics to drill next, weakest first.

        Only topics the student actually got wrong are worth surfacing.
        """
        wrong = [row for row in self.by_topic if row.correct < row.total]
        return sorted(wrong, key=lambda r: (r.percent, -r.total))[:3]


def grade_items(items: list[AttemptItem]) -> None:
    """Mark each item in place. An unanswered question scores zero, never negative."""
    for item in items:
        if item.selected_option_id is None:
            item.is_correct = False
        else:
            item.is_correct = item.selected_option_id == item.correct_option_id


def _breakdown(items: list[AttemptItem]) -> tuple[list[BreakdownRow], list[BreakdownRow]]:
    subjects: dict[int, BreakdownRow] = {}
    topics: dict[int, BreakdownRow] = {}

    for item in items:
        points = Decimal(str(item.points))
        subject = item.block.subject
        srow = subjects.get(subject.id)
        if srow is None:
            srow = subjects[subject.id] = BreakdownRow(
                key=subject.code,
                name_uz=subject.name_uz,
                name_ru=subject.name_ru,
                total=0,
                correct=0,
                points_earned=Decimal("0"),
                points_possible=Decimal("0"),
            )
        trow = topics.get(item.topic_id)
        if trow is None:
            trow = topics[item.topic_id] = BreakdownRow(
                key=f"{subject.code}.{item.topic.code}",
                name_uz=item.topic.name_uz,
                name_ru=item.topic.name_ru,
                total=0,
                correct=0,
                points_earned=Decimal("0"),
                points_possible=Decimal("0"),
            )
        for row in (srow, trow):
            row.total += 1
            row.points_possible += points
            if item.is_correct:
                row.correct += 1
                row.points_earned += points

    return list(subjects.values()), list(topics.values())


def predict_points(current: Decimal, history: list[Decimal]) -> Decimal:
    """Blend this paper with the student's recent papers into one prediction.

    Weighted most-recent-first. With no history the prediction is simply this
    paper's score.
    """
    series = [current, *history][: len(PREDICTION_WEIGHTS)]
    weights = PREDICTION_WEIGHTS[: len(series)]
    total_weight = sum(weights)
    blended = sum(score * weight for score, weight in zip(series, weights)) / total_weight
    return _q(blended)


def decide_verdict(predicted: Decimal, pass_points: Decimal, max_points: Decimal) -> Verdict:
    """Ready needs a margin above the pass mark, not merely reaching it.

    A mock is an estimate; telling a student they are ready when they scraped
    the line is the one failure mode that actually costs them ~556,000 soʻm.
    """
    band = _q(max_points * CONFIDENCE_BAND)
    if predicted >= pass_points + band:
        return Verdict.READY
    if predicted >= pass_points - band:
        return Verdict.BORDERLINE
    return Verdict.NOT_READY


def summarize_attempt(attempt: Attempt) -> GradeResult:
    """Rebuild a result view from what was already persisted.

    Grading happens exactly once, at submit time. Re-reading a result must not
    re-derive the verdict: the prediction blends *prior* attempts, so
    recomputing an old attempt later would fold in papers taken after it and
    silently rewrite history.
    """
    items = attempt.items
    raw = Decimal(str(attempt.raw_points or 0))
    max_points = Decimal(str(attempt.max_points or 0))
    percent = Decimal(str(attempt.percent or 0))
    predicted = Decimal(str(attempt.predicted_points if attempt.predicted_points is not None else raw))
    pass_points = Decimal(str(attempt.template.pass_points))
    verdict = (
        Verdict(attempt.verdict)
        if attempt.verdict
        else decide_verdict(predicted, pass_points, max_points)
    )

    # Certificate levels are defined on the official 100-point scale, so they
    # only mean anything for a Milliy Sertifikat paper.
    is_certificate = attempt.template.kind == ExamKind.MILLIY_SERTIFIKAT.value
    by_subject, by_topic = _breakdown(items)
    return GradeResult(
        raw_points=_q(raw),
        max_points=_q(max_points),
        percent=_q(percent),
        correct_count=sum(1 for i in items if i.is_correct),
        question_count=len(items),
        answered_count=sum(1 for i in items if i.selected_option_id is not None),
        predicted_points=_q(predicted),
        verdict=verdict,
        pass_points=_q(pass_points),
        certificate_level=th.certificate_level(raw) if is_certificate else None,
        predicted_certificate_level=th.certificate_level(predicted) if is_certificate else None,
        by_subject=sorted(by_subject, key=lambda r: r.key),
        by_topic=sorted(by_topic, key=lambda r: r.key),
    )


def grade_attempt(db: Session, attempt: Attempt) -> GradeResult:
    """Grade a freshly submitted attempt and persist the outcome onto it.

    Call once, at submit time. Use `summarize_attempt` for every later read.
    """
    items = attempt.items
    grade_items(items)

    raw = sum((Decimal(str(i.points)) for i in items if i.is_correct), Decimal("0"))
    max_points = sum((Decimal(str(i.points)) for i in items), Decimal("0"))
    percent = _q(raw / max_points * 100) if max_points else Decimal("0.00")

    history = [
        Decimal(str(points))
        for points in db.scalars(
            select(Attempt.raw_points)
            .where(
                Attempt.user_id == attempt.user_id,
                Attempt.template_id == attempt.template_id,
                Attempt.id != attempt.id,
                Attempt.status == AttemptStatus.SUBMITTED.value,
                Attempt.raw_points.is_not(None),
            )
            .order_by(Attempt.id.desc())
            .limit(len(PREDICTION_WEIGHTS) - 1)
        ).all()
    ]

    pass_points = Decimal(str(attempt.template.pass_points))
    predicted = predict_points(raw, history)
    verdict = decide_verdict(predicted, pass_points, max_points)

    attempt.raw_points = raw
    attempt.max_points = max_points
    attempt.percent = percent
    attempt.predicted_points = predicted
    attempt.verdict = verdict.value

    return summarize_attempt(attempt)
