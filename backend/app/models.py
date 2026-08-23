from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --------------------------------------------------------------------------
# Identity
# --------------------------------------------------------------------------


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # E.164, always +998XXXXXXXXX. Phone is the identity here: email is
    # effectively unused by this audience.
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(120))
    locale: Mapped[str] = mapped_column(String(8), default="uz")
    grade: Mapped[int | None] = mapped_column(Integer)
    region: Mapped[str | None] = mapped_column(String(64))
    mock_credits: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    attempts: Mapped[list[Attempt]] = relationship(back_populates="user")


class OtpChallenge(Base, TimestampMixin):
    __tablename__ = "otp_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------
# Content
# --------------------------------------------------------------------------


class Subject(Base, TimestampMixin):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    name_uz: Mapped[str] = mapped_column(String(120))
    name_ru: Mapped[str | None] = mapped_column(String(120))
    # Script-independent search key (see app/i18n.py).
    name_fold: Mapped[str] = mapped_column(String(160), index=True, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    topics: Mapped[list[Topic]] = relationship(back_populates="subject", cascade="all, delete-orphan")


class Topic(Base, TimestampMixin):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("subject_id", "code", name="uq_topic_subject_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64))
    name_uz: Mapped[str] = mapped_column(String(160))
    name_ru: Mapped[str | None] = mapped_column(String(160))
    name_fold: Mapped[str] = mapped_column(String(200), index=True, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    subject: Mapped[Subject] = relationship(back_populates="topics")
    questions: Mapped[list[Question]] = relationship(back_populates="topic", cascade="all, delete-orphan")


class Question(Base, TimestampMixin):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    stem_uz: Mapped[str] = mapped_column(Text)
    stem_ru: Mapped[str | None] = mapped_column(Text)
    stem_fold: Mapped[str] = mapped_column(Text, default="")
    explanation_uz: Mapped[str | None] = mapped_column(Text)
    explanation_ru: Mapped[str | None] = mapped_column(Text)
    # 1 (easiest) .. 5 (hardest). Used to spread a mock across the range
    # instead of accidentally serving an all-easy paper.
    difficulty: Mapped[int] = mapped_column(Integer, default=3)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    topic: Mapped[Topic] = relationship(back_populates="questions")
    options: Mapped[list[AnswerOption]] = relationship(
        back_populates="question", cascade="all, delete-orphan", order_by="AnswerOption.sort_order"
    )


Index("ix_questions_topic_active", Question.topic_id, Question.is_active)


class AnswerOption(Base):
    __tablename__ = "answer_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(2))  # A / B / C / D
    text_uz: Mapped[str] = mapped_column(Text)
    text_ru: Mapped[str | None] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    question: Mapped[Question] = relationship(back_populates="options")


# --------------------------------------------------------------------------
# Exam blueprints
# --------------------------------------------------------------------------


class ExamKind(str, enum.Enum):
    MILLIY_SERTIFIKAT = "milliy_sertifikat"
    # The 33-point mandatory block on its own — a partial paper.
    DTM_MANDATORY = "dtm_mandatory"
    # The whole 189-point entrance test, mandatory block plus both specialty
    # blocks.
    DTM_FULL = "dtm_full"


class ExamTemplate(Base, TimestampMixin):
    """A blueprint for generating a mock paper.

    Structure is data, not code: the number of blocks, questions per block and
    points per question are all seeded rows, so a change to the official exam
    format is a content edit rather than a deploy.
    """

    __tablename__ = "exam_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(32))
    title_uz: Mapped[str] = mapped_column(String(200))
    title_ru: Mapped[str | None] = mapped_column(String(200))
    duration_seconds: Mapped[int] = mapped_column(Integer)
    # Score at or above which a candidate is considered to have cleared the
    # bar this mock is calibrated against.
    pass_points: Mapped[float] = mapped_column(Numeric(7, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Free-text provenance so an admin can see where the blueprint came from
    # and whether it is confirmed against an official spec.
    spec_note: Mapped[str | None] = mapped_column(Text)

    blocks: Mapped[list[ExamBlock]] = relationship(
        back_populates="template", cascade="all, delete-orphan", order_by="ExamBlock.sort_order"
    )

    @property
    def max_points(self) -> float:
        return float(sum(b.question_count * float(b.points_per_question) for b in self.blocks))

    @property
    def question_count(self) -> int:
        return sum(b.question_count for b in self.blocks)


class ExamBlock(Base):
    """One subject section within a paper.

    A Milliy Sertifikat paper has a single block; the DTM mandatory paper has
    three (native language, mathematics, history of Uzbekistan).
    """

    __tablename__ = "exam_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("exam_templates.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"))
    question_count: Mapped[int] = mapped_column(Integer)
    points_per_question: Mapped[float] = mapped_column(Numeric(5, 2))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    template: Mapped[ExamTemplate] = relationship(back_populates="blocks")
    subject: Mapped[Subject] = relationship()


# --------------------------------------------------------------------------
# Attempts
# --------------------------------------------------------------------------


class AttemptStatus(str, enum.Enum):
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    EXPIRED = "expired"


class Verdict(str, enum.Enum):
    READY = "ready"
    BORDERLINE = "borderline"
    NOT_READY = "not_ready"


class Attempt(Base, TimestampMixin):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("exam_templates.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=AttemptStatus.IN_PROGRESS.value, index=True)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Wall-clock the client reports having spent; recorded for analytics but
    # never trusted for grading.
    client_elapsed_seconds: Mapped[int | None] = mapped_column(Integer)
    # Set on first successful submit. A repeated submit carrying the same key
    # returns the original result instead of re-grading.
    submission_key: Mapped[str | None] = mapped_column(String(64))

    raw_points: Mapped[float | None] = mapped_column(Numeric(7, 2))
    max_points: Mapped[float] = mapped_column(Numeric(7, 2))
    percent: Mapped[float | None] = mapped_column(Numeric(5, 2))
    verdict: Mapped[str | None] = mapped_column(String(20))
    # Blended prediction across recent attempts on the same blueprint; this is
    # what the readiness verdict is actually derived from.
    predicted_points: Mapped[float | None] = mapped_column(Numeric(7, 2))

    user: Mapped[User] = relationship(back_populates="attempts")
    template: Mapped[ExamTemplate] = relationship()
    items: Mapped[list[AttemptItem]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", order_by="AttemptItem.sort_order"
    )


class AttemptItem(Base):
    """A question as served in one attempt.

    The paper is snapshotted at start time — including which option is correct
    — so grading is stable even if the question bank is edited mid-attempt,
    and so the whole paper can be handed to the client for offline use.
    """

    __tablename__ = "attempt_items"
    __table_args__ = (UniqueConstraint("attempt_id", "sort_order", name="uq_attempt_item_order"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"))
    block_id: Mapped[int] = mapped_column(ForeignKey("exam_blocks.id", ondelete="RESTRICT"))
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="RESTRICT"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer)
    points: Mapped[float] = mapped_column(Numeric(5, 2))
    correct_option_id: Mapped[int] = mapped_column(Integer)

    selected_option_id: Mapped[int | None] = mapped_column(Integer)
    is_correct: Mapped[bool | None] = mapped_column(Boolean)

    attempt: Mapped[Attempt] = relationship(back_populates="items")
    question: Mapped[Question] = relationship()
    block: Mapped[ExamBlock] = relationship()
    topic: Mapped[Topic] = relationship()


# --------------------------------------------------------------------------
# Credits & billing
# --------------------------------------------------------------------------


class CreditLedger(Base, TimestampMixin):
    """Append-only record of every credit movement.

    `User.mock_credits` is the running balance; this table is why we can
    explain it.
    """

    __tablename__ = "credit_ledger"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    delta: Mapped[int] = mapped_column(Integer)
    balance_after: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(48))
    ref_type: Mapped[str | None] = mapped_column(String(32))
    ref_id: Mapped[int | None] = mapped_column(Integer)


class Pack(Base, TimestampMixin):
    __tablename__ = "packs"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    title_uz: Mapped[str] = mapped_column(String(120))
    title_ru: Mapped[str | None] = mapped_column(String(120))
    mock_credits: Mapped[int] = mapped_column(Integer)
    price_uzs: Mapped[int] = mapped_column(Integer)  # whole soʻm, never tiyin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class OrderState(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"


class Order(Base, TimestampMixin):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pack_id: Mapped[int] = mapped_column(ForeignKey("packs.id", ondelete="RESTRICT"))
    amount_uzs: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16), default=OrderState.PENDING.value, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    pack: Mapped[Pack] = relationship()
    transactions: Mapped[list[ProviderTransaction]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class ProviderTransaction(Base, TimestampMixin):
    """A payment-provider-side transaction bound to one order.

    Payme in particular is a state machine driven entirely by the provider's
    callbacks, so its state is tracked separately from the order's.
    """

    __tablename__ = "provider_transactions"
    __table_args__ = (
        UniqueConstraint("provider", "provider_txn_id", name="uq_provider_txn"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    provider_txn_id: Mapped[str] = mapped_column(String(96), index=True)
    # Payme transaction states: 1 created, 2 performed, -1 cancelled before
    # perform, -2 cancelled after perform.
    state: Mapped[int] = mapped_column(Integer, default=1)
    amount_uzs: Mapped[int] = mapped_column(Integer)
    # Epoch milliseconds: too wide for a 32-bit Postgres INTEGER.
    create_time_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    perform_time_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    cancel_time_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    reason: Mapped[int | None] = mapped_column(Integer)

    order: Mapped[Order] = relationship(back_populates="transactions")
