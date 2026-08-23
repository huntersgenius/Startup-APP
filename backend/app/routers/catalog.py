from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import schemas
from ..db import get_db
from ..i18n import fold, normalize_locale, pick
from ..models import ExamBlock, ExamTemplate, Subject

router = APIRouter(tags=["catalog"])


def locale_from_header(accept_language: str | None = Header(default=None)) -> str:
    return normalize_locale(accept_language)


def _subject_out(subject: Subject, locale: str) -> schemas.SubjectOut:
    return schemas.SubjectOut(
        id=subject.id,
        code=subject.code,
        name=pick(locale, subject.name_uz, subject.name_ru),
    )


def _template_out(template: ExamTemplate, locale: str) -> schemas.ExamTemplateOut:
    return schemas.ExamTemplateOut(
        id=template.id,
        code=template.code,
        kind=template.kind,
        title=pick(locale, template.title_uz, template.title_ru),
        duration_seconds=template.duration_seconds,
        question_count=template.question_count,
        max_points=template.max_points,
        pass_points=float(template.pass_points),
        spec_note=template.spec_note,
        blocks=[
            schemas.BlockOut(
                id=block.id,
                subject=_subject_out(block.subject, locale),
                question_count=block.question_count,
                points_per_question=float(block.points_per_question),
            )
            for block in template.blocks
        ],
    )


@router.get("/subjects", response_model=list[schemas.SubjectOut])
def list_subjects(
    q: str | None = Query(default=None, description="Search in Latin or Cyrillic Uzbek, or Russian"),
    db: Session = Depends(get_db),
    locale: str = Depends(locale_from_header),
):
    stmt = select(Subject).order_by(Subject.sort_order, Subject.id)
    subjects = list(db.scalars(stmt).all())
    if q:
        # Match on the script-independent fold key so "Ona tili", "Она тили"
        # and "ona tili" all hit.
        key = fold(q)
        subjects = [s for s in subjects if key in s.name_fold or key in fold(s.name_ru or "")]
    return [_subject_out(s, locale) for s in subjects]


@router.get("/exams", response_model=list[schemas.ExamTemplateOut])
def list_exams(
    db: Session = Depends(get_db),
    locale: str = Depends(locale_from_header),
):
    templates = db.scalars(
        select(ExamTemplate)
        .options(selectinload(ExamTemplate.blocks).selectinload(ExamBlock.subject))
        .where(ExamTemplate.is_active.is_(True))
        .order_by(ExamTemplate.id)
    ).all()
    return [_template_out(t, locale) for t in templates]


@router.get("/exams/{template_id}", response_model=schemas.ExamTemplateOut)
def get_exam(
    template_id: int,
    db: Session = Depends(get_db),
    locale: str = Depends(locale_from_header),
):
    template = db.get(ExamTemplate, template_id)
    if template is None or not template.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "exam template not found")
    return _template_out(template, locale)
