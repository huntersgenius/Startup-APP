from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import credits, schemas, scoring, security
from ..db import get_db
from ..i18n import pick
from ..models import (
    Attempt,
    AttemptItem,
    AttemptStatus,
    ExamBlock,
    ExamTemplate,
    Question,
    User,
    Verdict,
)
from .catalog import locale_from_header

router = APIRouter(prefix="/attempts", tags=["attempts"])

# Grace allowed on top of the paper's duration before a submission is treated
# as late. Covers clock skew and a slow upload from a weak connection —
# submitting from a village on 3G should not cost a student their paper.
LATE_SUBMIT_GRACE_SECONDS = 120

_VERDICT_TEXT: dict[Verdict, tuple[str, str]] = {
    Verdict.READY: (
        "Siz tayyorsiz. Prognoz ball oʻtish balidan yuqori — imtihonga yozilishingiz mumkin.",
        "Вы готовы. Прогнозируемый балл выше проходного — можно регистрироваться на экзамен.",
    ),
    Verdict.BORDERLINE: (
        "Chegaradasiz. Prognoz ball oʻtish baliga juda yaqin — hozir imtihonga pul toʻlash tavakkalchilik.",
        "Вы на границе. Прогнозируемый балл слишком близок к проходному — платить за экзамен сейчас рискованно.",
    ),
    Verdict.NOT_READY: (
        "Hali tayyor emassiz. Zaif mavzularni mustahkamlab, yana bir sinov testini yeching.",
        "Вы ещё не готовы. Подтяните слабые темы и пройдите ещё один пробный тест.",
    ),
}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _breakdown_out(rows, locale: str) -> list[schemas.BreakdownOut]:
    return [
        schemas.BreakdownOut(
            key=row.key,
            name=pick(locale, row.name_uz, row.name_ru),
            total=row.total,
            correct=row.correct,
            points_earned=float(row.points_earned),
            points_possible=float(row.points_possible),
            percent=float(row.percent),
        )
        for row in rows
    ]


def _load_attempt(db: Session, attempt_id: int, user: User) -> Attempt:
    attempt = db.scalars(
        select(Attempt)
        .options(
            selectinload(Attempt.template).selectinload(ExamTemplate.blocks),
            selectinload(Attempt.items).selectinload(AttemptItem.question).selectinload(Question.options),
            selectinload(Attempt.items).selectinload(AttemptItem.topic),
            selectinload(Attempt.items).selectinload(AttemptItem.block).selectinload(ExamBlock.subject),
        )
        .where(Attempt.id == attempt_id)
    ).first()
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "attempt not found")
    return attempt


def _attempt_out(attempt: Attempt, locale: str) -> schemas.AttemptOut:
    return schemas.AttemptOut(
        id=attempt.id,
        template_id=attempt.template_id,
        template_title=pick(locale, attempt.template.title_uz, attempt.template.title_ru),
        status=attempt.status,
        started_at=_aware(attempt.started_at),
        deadline_at=_aware(attempt.deadline_at),
        duration_seconds=attempt.template.duration_seconds,
        max_points=float(attempt.max_points),
        pass_points=float(attempt.template.pass_points),
        question_count=len(attempt.items),
        items=[
            schemas.AttemptItemOut(
                sort_order=item.sort_order,
                question_id=item.question_id,
                block_id=item.block_id,
                subject_code=item.block.subject.code,
                topic_code=item.topic.code,
                topic_name=pick(locale, item.topic.name_uz, item.topic.name_ru),
                points=float(item.points),
                stem=pick(locale, item.question.stem_uz, item.question.stem_ru),
                options=[
                    schemas.OptionOut(
                        id=opt.id,
                        label=opt.label,
                        text=pick(locale, opt.text_uz, opt.text_ru),
                    )
                    for opt in item.question.options
                ],
            )
            for item in attempt.items
        ],
    )


@router.post("", response_model=schemas.AttemptOut, status_code=status.HTTP_201_CREATED)
def start_attempt(
    payload: schemas.AttemptStart,
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
    locale: str = Depends(locale_from_header),
):
    """Start a paper and hand the whole thing to the client.

    The complete question set is returned in one response precisely so the
    client can go offline for the duration of the exam and sync afterwards.
    """
    template = db.get(ExamTemplate, payload.template_id)
    if template is None or not template.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "exam template not found")

    open_attempt = db.scalars(
        select(Attempt).where(
            Attempt.user_id == user.id,
            Attempt.status == AttemptStatus.IN_PROGRESS.value,
        )
    ).first()
    if open_attempt is not None:
        # Resume rather than burn a second credit. If it has already run out
        # of time, close it first so the student is not stuck.
        if _aware(open_attempt.deadline_at) > datetime.now(timezone.utc):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                {"message": "an attempt is already in progress", "attempt_id": open_attempt.id},
            )
        open_attempt.status = AttemptStatus.EXPIRED.value
        db.flush()

    if user.mock_credits < 1:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            "no mock credits left — buy a pack to continue",
        )

    try:
        paper = scoring.build_paper(db, template, user.id)
    except scoring.NotEnoughQuestions as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    now = datetime.now(timezone.utc)
    attempt = Attempt(
        user_id=user.id,
        template_id=template.id,
        status=AttemptStatus.IN_PROGRESS.value,
        started_at=now,
        deadline_at=now + timedelta(seconds=template.duration_seconds),
        max_points=template.max_points,
    )
    db.add(attempt)
    db.flush()

    for index, (block, question) in enumerate(paper, start=1):
        db.add(
            AttemptItem(
                attempt_id=attempt.id,
                question_id=question.id,
                block_id=block.id,
                topic_id=question.topic_id,
                sort_order=index,
                points=block.points_per_question,
                correct_option_id=scoring.correct_option_id(question),
            )
        )

    credits.adjust(db, user, -1, reason="attempt_start", ref_type="attempt", ref_id=attempt.id)
    db.commit()

    return _attempt_out(_load_attempt(db, attempt.id, user), locale)


@router.get("/{attempt_id}", response_model=schemas.AttemptOut)
def get_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
    locale: str = Depends(locale_from_header),
):
    """Re-fetch a paper — used when the client reinstalls or switches device."""
    return _attempt_out(_load_attempt(db, attempt_id, user), locale)


@router.post("/{attempt_id}/submit", response_model=schemas.AttemptResultOut)
def submit_attempt(
    attempt_id: int,
    payload: schemas.AttemptSubmit,
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
    locale: str = Depends(locale_from_header),
):
    """Submit a whole paper in one request.

    Answers are sent as a batch rather than one-by-one so a student who took
    the exam offline can upload everything on their next connection. Repeating
    a submission with the same key is safe.
    """
    attempt = _load_attempt(db, attempt_id, user)

    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        if attempt.submission_key == payload.submission_key:
            # Same submission arriving twice (retry over a bad connection):
            # hand back the original result instead of re-grading.
            return _result_out(attempt, locale)
        raise HTTPException(status.HTTP_409_CONFLICT, f"attempt already {attempt.status}")

    now = datetime.now(timezone.utc)
    deadline = _aware(attempt.deadline_at)
    late_by = (now - deadline).total_seconds()
    if late_by > LATE_SUBMIT_GRACE_SECONDS:
        # Grade what we were given rather than voiding the paper — but mark it
        # so the student and the operator both know it ran over.
        attempt.status = AttemptStatus.EXPIRED.value
    else:
        attempt.status = AttemptStatus.SUBMITTED.value

    by_order = {item.sort_order: item for item in attempt.items}
    valid_option_ids = {
        opt.id for item in attempt.items for opt in item.question.options
    }

    seen: set[int] = set()
    for answer in payload.answers:
        item = by_order.get(answer.sort_order)
        if item is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"question {answer.sort_order} is not part of this attempt",
            )
        if answer.sort_order in seen:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"duplicate answer for question {answer.sort_order}",
            )
        seen.add(answer.sort_order)
        if answer.selected_option_id is not None:
            if answer.selected_option_id not in valid_option_ids:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    f"option {answer.selected_option_id} does not exist in this attempt",
                )
            # Guard against an option id that exists in the paper but belongs
            # to a different question.
            if answer.selected_option_id not in {o.id for o in item.question.options}:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    f"option {answer.selected_option_id} does not belong to question {answer.sort_order}",
                )
        item.selected_option_id = answer.selected_option_id

    attempt.submitted_at = now
    attempt.submission_key = payload.submission_key
    attempt.client_elapsed_seconds = payload.client_elapsed_seconds

    scoring.grade_attempt(db, attempt)
    db.commit()

    return _result_out(attempt, locale, include_review=True)


def _result_out(
    attempt: Attempt, locale: str, include_review: bool = True
) -> schemas.AttemptResultOut:
    result = scoring.summarize_attempt(attempt)
    verdict_uz, verdict_ru = _VERDICT_TEXT[result.verdict]

    review: list[schemas.ReviewItemOut] = []
    if include_review:
        review = [
            schemas.ReviewItemOut(
                sort_order=item.sort_order,
                stem=pick(locale, item.question.stem_uz, item.question.stem_ru),
                topic_name=pick(locale, item.topic.name_uz, item.topic.name_ru),
                points=float(item.points),
                selected_option_id=item.selected_option_id,
                correct_option_id=item.correct_option_id,
                is_correct=bool(item.is_correct),
                explanation=pick(
                    locale, item.question.explanation_uz or "", item.question.explanation_ru
                )
                or None,
                options=[
                    schemas.OptionOut(
                        id=opt.id, label=opt.label, text=pick(locale, opt.text_uz, opt.text_ru)
                    )
                    for opt in item.question.options
                ],
            )
            for item in attempt.items
        ]

    return schemas.AttemptResultOut(
        attempt_id=attempt.id,
        template_title=pick(locale, attempt.template.title_uz, attempt.template.title_ru),
        status=attempt.status,
        submitted_at=_aware(attempt.submitted_at) if attempt.submitted_at else None,
        raw_points=float(result.raw_points),
        max_points=float(result.max_points),
        percent=float(result.percent),
        pass_points=float(result.pass_points),
        correct_count=result.correct_count,
        question_count=result.question_count,
        answered_count=result.answered_count,
        predicted_points=float(result.predicted_points),
        verdict=result.verdict.value,
        verdict_message=pick(locale, verdict_uz, verdict_ru),
        certificate_level=result.certificate_level,
        predicted_certificate_level=result.predicted_certificate_level,
        by_subject=_breakdown_out(result.by_subject, locale),
        by_topic=_breakdown_out(result.by_topic, locale),
        weakest_topics=_breakdown_out(result.weakest_topics, locale),
        review=review,
    )


@router.get("/{attempt_id}/result", response_model=schemas.AttemptResultOut)
def get_result(
    attempt_id: int,
    review: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
    locale: str = Depends(locale_from_header),
):
    attempt = _load_attempt(db, attempt_id, user)
    if attempt.status == AttemptStatus.IN_PROGRESS.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "attempt has not been submitted yet")
    return _result_out(attempt, locale, include_review=review)


@router.get("", response_model=list[schemas.AttemptSummaryOut])
def list_attempts(
    db: Session = Depends(get_db),
    user: User = Depends(security.get_current_user),
    locale: str = Depends(locale_from_header),
    limit: int = Query(default=50, le=200),
):
    attempts = db.scalars(
        select(Attempt)
        .options(selectinload(Attempt.template))
        .where(Attempt.user_id == user.id)
        .order_by(Attempt.id.desc())
        .limit(limit)
    ).all()
    return [
        schemas.AttemptSummaryOut(
            id=a.id,
            template_id=a.template_id,
            template_title=pick(locale, a.template.title_uz, a.template.title_ru),
            status=a.status,
            started_at=_aware(a.started_at),
            submitted_at=_aware(a.submitted_at) if a.submitted_at else None,
            raw_points=float(a.raw_points) if a.raw_points is not None else None,
            max_points=float(a.max_points),
            percent=float(a.percent) if a.percent is not None else None,
            verdict=a.verdict,
        )
        for a in attempts
    ]
