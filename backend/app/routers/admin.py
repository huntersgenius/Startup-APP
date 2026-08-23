from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import (
    Attempt,
    AttemptStatus,
    ExamTemplate,
    Order,
    OrderState,
    Question,
    Subject,
    Topic,
    User,
)
from ..security import require_admin

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _stats(db: Session) -> dict:
    submitted = AttemptStatus.SUBMITTED.value
    verdict_rows = db.execute(
        select(Attempt.verdict, func.count())
        .where(Attempt.status == submitted)
        .group_by(Attempt.verdict)
    ).all()

    return {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "questions": db.scalar(
            select(func.count()).select_from(Question).where(Question.is_active.is_(True))
        )
        or 0,
        "attempts_total": db.scalar(select(func.count()).select_from(Attempt)) or 0,
        "attempts_submitted": db.scalar(
            select(func.count()).select_from(Attempt).where(Attempt.status == submitted)
        )
        or 0,
        "avg_percent": db.scalar(
            select(func.avg(Attempt.percent)).where(Attempt.status == submitted)
        ),
        "verdicts": {verdict or "—": count for verdict, count in verdict_rows},
        "orders_paid": db.scalar(
            select(func.count()).select_from(Order).where(Order.state == OrderState.PAID.value)
        )
        or 0,
        "revenue_uzs": db.scalar(
            select(func.coalesce(func.sum(Order.amount_uzs), 0)).where(
                Order.state == OrderState.PAID.value
            )
        )
        or 0,
    }


def _bank_coverage(db: Session) -> list[dict]:
    """Question counts per subject and topic.

    This is the number that actually gates the product: a blueprint cannot be
    served if its subject bank is thinner than the paper it describes.
    """
    rows = db.execute(
        select(Subject.code, Subject.name_uz, Topic.name_uz, func.count(Question.id))
        .join(Topic, Topic.subject_id == Subject.id)
        .outerjoin(Question, (Question.topic_id == Topic.id) & (Question.is_active.is_(True)))
        .group_by(Subject.code, Subject.name_uz, Topic.name_uz, Topic.sort_order)
        .order_by(Subject.sort_order, Topic.sort_order)
    ).all()

    grouped: dict[str, dict] = {}
    for subject_code, subject_name, topic_name, count in rows:
        entry = grouped.setdefault(
            subject_code, {"code": subject_code, "name": subject_name, "total": 0, "topics": []}
        )
        entry["total"] += count
        entry["topics"].append({"name": topic_name, "count": count})
    return list(grouped.values())


def _blueprint_health(db: Session, coverage: list[dict]) -> list[dict]:
    by_code = {c["code"]: c["total"] for c in coverage}
    out = []
    for template in db.scalars(
        select(ExamTemplate).options(selectinload(ExamTemplate.blocks)).order_by(ExamTemplate.id)
    ).all():
        blocks = []
        servable = True
        for block in template.blocks:
            available = by_code.get(block.subject.code, 0)
            ok = available >= block.question_count
            servable = servable and ok
            blocks.append(
                {
                    "subject": block.subject.name_uz,
                    "needed": block.question_count,
                    "available": available,
                    "ok": ok,
                }
            )
        out.append(
            {
                "code": template.code,
                "title": template.title_uz,
                "servable": servable,
                "max_points": template.max_points,
                "pass_points": float(template.pass_points),
                "spec_note": template.spec_note,
                "blocks": blocks,
            }
        )
    return out


@router.get("/stats")
def stats_json(db: Session = Depends(get_db)):
    return {"stats": _stats(db), "bank": _bank_coverage(db)}


@router.get("", response_class=HTMLResponse)
def console(request: Request, db: Session = Depends(get_db)):
    coverage = _bank_coverage(db)
    recent = db.scalars(
        select(Attempt)
        .options(selectinload(Attempt.user), selectinload(Attempt.template))
        .order_by(Attempt.id.desc())
        .limit(25)
    ).all()

    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "stats": _stats(db),
            "coverage": coverage,
            "blueprints": _blueprint_health(db, coverage),
            "attempts": recent,
        },
    )
