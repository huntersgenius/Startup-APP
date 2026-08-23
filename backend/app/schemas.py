from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------


class OtpRequest(BaseModel):
    phone: str = Field(examples=["+998901234567", "901234567"])


class OtpRequestOut(BaseModel):
    phone: str
    expires_in: int
    # Only populated outside production, so the mobile client and tests can
    # complete the loop without an SMS gateway.
    debug_code: str | None = None


class OtpVerify(BaseModel):
    phone: str
    code: str
    display_name: str | None = None
    locale: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserOut(ORMModel):
    id: int
    phone: str
    display_name: str | None
    locale: str
    grade: int | None
    region: str | None
    mock_credits: int


class UserUpdate(BaseModel):
    display_name: str | None = None
    locale: str | None = None
    grade: int | None = None
    region: str | None = None


# --------------------------------------------------------------------------
# Catalog
# --------------------------------------------------------------------------


class SubjectOut(BaseModel):
    id: int
    code: str
    name: str


class BlockOut(BaseModel):
    id: int
    subject: SubjectOut
    question_count: int
    points_per_question: float


class ExamTemplateOut(BaseModel):
    id: int
    code: str
    kind: str
    title: str
    duration_seconds: int
    question_count: int
    max_points: float
    pass_points: float
    spec_note: str | None
    blocks: list[BlockOut]


# --------------------------------------------------------------------------
# Attempts
# --------------------------------------------------------------------------


class AttemptStart(BaseModel):
    template_id: int


class OptionOut(BaseModel):
    id: int
    label: str
    text: str


class AttemptItemOut(BaseModel):
    """A question as handed to the client.

    Deliberately omits which option is correct: the paper is downloaded whole
    for offline use, so the answer key must not travel with it.
    """

    sort_order: int
    question_id: int
    block_id: int
    subject_code: str
    topic_code: str
    topic_name: str
    points: float
    stem: str
    options: list[OptionOut]


class AttemptOut(BaseModel):
    id: int
    template_id: int
    template_title: str
    status: str
    started_at: datetime
    deadline_at: datetime
    duration_seconds: int
    max_points: float
    pass_points: float
    question_count: int
    items: list[AttemptItemOut]


class AnswerIn(BaseModel):
    sort_order: int
    # null means "left blank" — an explicit skip, not a missing record.
    selected_option_id: int | None = None


class AttemptSubmit(BaseModel):
    # Client-generated idempotency key. Resubmitting the same key returns the
    # original result rather than re-grading, which is what makes submitting
    # from a flaky connection safe to retry.
    submission_key: str = Field(min_length=8, max_length=64)
    answers: list[AnswerIn]
    client_elapsed_seconds: int | None = None


class BreakdownOut(BaseModel):
    key: str
    name: str
    total: int
    correct: int
    points_earned: float
    points_possible: float
    percent: float


class ReviewItemOut(BaseModel):
    sort_order: int
    stem: str
    topic_name: str
    points: float
    selected_option_id: int | None
    correct_option_id: int
    is_correct: bool
    explanation: str | None
    options: list[OptionOut]


class AttemptResultOut(BaseModel):
    attempt_id: int
    template_title: str
    status: str
    submitted_at: datetime | None
    raw_points: float
    max_points: float
    percent: float
    pass_points: float
    correct_count: int
    question_count: int
    answered_count: int
    predicted_points: float
    verdict: str
    verdict_message: str
    # Milliy Sertifikat only; null for DTM papers and for a score below 46.0,
    # where no certificate is awarded at all.
    certificate_level: str | None = None
    predicted_certificate_level: str | None = None
    by_subject: list[BreakdownOut]
    by_topic: list[BreakdownOut]
    weakest_topics: list[BreakdownOut]
    review: list[ReviewItemOut] = []


class AttemptSummaryOut(BaseModel):
    id: int
    template_id: int
    template_title: str
    status: str
    started_at: datetime
    submitted_at: datetime | None
    raw_points: float | None
    max_points: float
    percent: float | None
    verdict: str | None


# --------------------------------------------------------------------------
# Billing
# --------------------------------------------------------------------------


class PackOut(BaseModel):
    id: int
    code: str
    title: str
    mock_credits: int
    price_uzs: int
    price_per_mock_uzs: int


class CheckoutIn(BaseModel):
    pack_id: int
    provider: str = Field(pattern="^(payme|click|mock)$")


class CheckoutOut(BaseModel):
    order_id: int
    provider: str
    amount_uzs: int
    # Where to send the user. For the mock provider this is null and the order
    # is settled through the dev-only settle endpoint instead.
    checkout_url: str | None
    state: str
