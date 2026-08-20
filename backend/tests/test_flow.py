"""End-to-end tests for the core loop: auth → paper → submit → verdict → paywall."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import Attempt, AttemptItem, CreditLedger, Question


def _exam(client, code: str) -> dict:
    exams = client.get("/exams").json()
    match = next(e for e in exams if e["code"] == code)
    return match


def _answer_all(items: list[dict], db, correct: bool) -> list[dict]:
    """Build a submission answering every question correctly or incorrectly."""
    answers = []
    for item in items:
        question = db.get(Question, item["question_id"])
        right = next(o.id for o in question.options if o.is_correct)
        if correct:
            chosen = right
        else:
            chosen = next((o.id for o in question.options if not o.is_correct), None)
        answers.append({"sort_order": item["sort_order"], "selected_option_id": chosen})
    return answers


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------


def test_signup_grants_exactly_one_free_mock(client, auth):
    _, user = auth()
    assert user["mock_credits"] == 1


def test_login_is_idempotent_and_does_not_re_grant_credits(client, auth, new_phone):
    phone = new_phone()
    headers, user = auth(phone)
    # Spend the free credit, then log in again.
    exam = _exam(client, "dtm_majburiy")
    client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)

    headers2, user2 = auth(phone)
    assert user2["id"] == user["id"]
    assert user2["mock_credits"] == 0, "re-login must not top up credits"


def test_wrong_otp_is_rejected_then_correct_one_works(client, new_phone):
    phone = new_phone()
    code = client.post("/auth/request-otp", json={"phone": phone}).json()["debug_code"]

    bad = client.post("/auth/verify-otp", json={"phone": phone, "code": "000000"})
    assert bad.status_code == 400

    good = client.post("/auth/verify-otp", json={"phone": phone, "code": code})
    assert good.status_code == 200


def test_otp_cannot_be_replayed(client, new_phone):
    phone = new_phone()
    code = client.post("/auth/request-otp", json={"phone": phone}).json()["debug_code"]
    assert client.post("/auth/verify-otp", json={"phone": phone, "code": code}).status_code == 200
    replay = client.post("/auth/verify-otp", json={"phone": phone, "code": code})
    assert replay.status_code == 400


def test_protected_route_requires_a_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


# --------------------------------------------------------------------------
# Catalog
# --------------------------------------------------------------------------


def test_exam_blueprint_matches_the_published_dtm_format(client):
    exam = _exam(client, "dtm_majburiy")
    assert exam["question_count"] == 30
    assert exam["max_points"] == 33.0
    assert len(exam["blocks"]) == 3
    assert all(b["points_per_question"] == 1.1 for b in exam["blocks"])
    assert {b["subject"]["code"] for b in exam["blocks"]} == {"ona_tili", "matematika", "tarix"}


def test_catalog_is_translated_by_accept_language(client):
    uz = client.get("/subjects").json()
    ru = client.get("/subjects", headers={"Accept-Language": "ru"}).json()
    by_code_uz = {s["code"]: s["name"] for s in uz}
    by_code_ru = {s["code"]: s["name"] for s in ru}
    assert by_code_uz["tarix"] == "Oʻzbekiston tarixi"
    assert by_code_ru["tarix"] == "История Узбекистана"


def test_subject_search_works_in_either_script(client):
    latin = client.get("/subjects", params={"q": "Oʻzbekiston"}).json()
    cyrillic = client.get("/subjects", params={"q": "Ўзбекистон"}).json()
    plain = client.get("/subjects", params={"q": "ozbekiston"}).json()
    assert [s["code"] for s in latin] == ["tarix"]
    assert [s["code"] for s in cyrillic] == ["tarix"]
    assert [s["code"] for s in plain] == ["tarix"]


# --------------------------------------------------------------------------
# The core loop
# --------------------------------------------------------------------------


def test_paper_is_served_whole_and_without_the_answer_key(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    started = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)
    assert started.status_code == 201, started.text
    paper = started.json()

    assert len(paper["items"]) == 30
    assert [i["sort_order"] for i in paper["items"]] == list(range(1, 31))

    # Offline use means the whole paper travels to the device — so nothing in
    # the payload may reveal which option is correct.
    serialized = started.text
    assert "is_correct" not in serialized
    assert "correct_option_id" not in serialized
    for item in paper["items"]:
        assert len(item["options"]) == 4
        assert {o["label"] for o in item["options"]} == {"A", "B", "C", "D"}


def test_paper_covers_every_block_in_the_blueprint(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    counts: dict[str, int] = {}
    for item in paper["items"]:
        counts[item["subject_code"]] = counts.get(item["subject_code"], 0) + 1
    assert counts == {"ona_tili": 10, "matematika": 10, "tarix": 10}


def test_starting_a_paper_spends_a_credit_and_records_why(client, auth, db):
    headers, user = auth()
    exam = _exam(client, "dtm_majburiy")
    client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)

    assert client.get("/auth/me", headers=headers).json()["mock_credits"] == 0
    entries = db.scalars(
        select(CreditLedger).where(CreditLedger.user_id == user["id"]).order_by(CreditLedger.id)
    ).all()
    assert [(e.delta, e.reason) for e in entries] == [(1, "signup_grant"), (-1, "attempt_start")]
    assert entries[-1].balance_after == 0


def test_all_correct_scores_full_marks_and_reads_ready(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    result = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, True)},
        headers=headers,
    )
    assert result.status_code == 200, result.text
    body = result.json()

    assert body["correct_count"] == 30
    assert body["raw_points"] == 33.0
    assert body["percent"] == 100.0
    assert body["verdict"] == "ready"
    assert body["status"] == "submitted"


def test_all_wrong_scores_zero_and_reads_not_ready(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    body = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, False)},
        headers=headers,
    ).json()

    assert body["raw_points"] == 0.0
    assert body["verdict"] == "not_ready"
    assert body["weakest_topics"], "a zero-score paper must name topics to drill"


def test_unanswered_questions_score_zero_not_negative(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    # Answer the first ten correctly, leave the rest blank.
    answers = _answer_all(paper["items"][:10], db, True)
    answers += [{"sort_order": i["sort_order"], "selected_option_id": None} for i in paper["items"][10:]]

    body = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": answers},
        headers=headers,
    ).json()

    assert body["answered_count"] == 10
    assert body["correct_count"] == 10
    assert body["raw_points"] == 11.0  # 10 × 1.1
    assert body["question_count"] == 30


def test_breakdown_points_reconcile_with_the_total(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    answers = _answer_all(paper["items"][:17], db, True) + _answer_all(paper["items"][17:], db, False)

    body = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": answers},
        headers=headers,
    ).json()

    assert round(sum(r["points_earned"] for r in body["by_subject"]), 2) == body["raw_points"]
    assert round(sum(r["points_possible"] for r in body["by_topic"]), 2) == body["max_points"]
    assert sum(r["total"] for r in body["by_subject"]) == 30


def test_review_reveals_the_answer_key_only_after_submitting(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    # Before submission the result is not available at all.
    early = client.get(f"/attempts/{paper['id']}/result", headers=headers)
    assert early.status_code == 409

    body = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, False)},
        headers=headers,
    ).json()
    assert len(body["review"]) == 30
    assert all(r["correct_option_id"] for r in body["review"])
    assert all(r["is_correct"] is False for r in body["review"])


# --------------------------------------------------------------------------
# Offline tolerance
# --------------------------------------------------------------------------


def test_resubmitting_the_same_key_returns_the_original_result(client, auth, db):
    """A retry from a flaky connection must not re-grade or double-charge."""
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    payload = {
        "submission_key": uuid.uuid4().hex,
        "answers": _answer_all(paper["items"], db, True),
        "client_elapsed_seconds": 1400,
    }

    first = client.post(f"/attempts/{paper['id']}/submit", json=payload, headers=headers).json()
    second = client.post(f"/attempts/{paper['id']}/submit", json=payload, headers=headers)

    assert second.status_code == 200
    assert second.json()["raw_points"] == first["raw_points"]
    assert second.json()["verdict"] == first["verdict"]


def test_a_different_key_cannot_overwrite_a_submitted_paper(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, False)},
        headers=headers,
    )
    retry = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, True)},
        headers=headers,
    )
    assert retry.status_code == 409


def test_paper_can_be_refetched_for_a_reinstalled_client(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    again = client.get(f"/attempts/{paper['id']}", headers=headers).json()
    assert [i["question_id"] for i in again["items"]] == [i["question_id"] for i in paper["items"]]


def test_late_submission_is_graded_but_marked_expired(client, auth, db):
    from datetime import datetime, timedelta, timezone

    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    # Push the deadline well past the grace window.
    attempt = db.get(Attempt, paper["id"])
    attempt.deadline_at = datetime.now(timezone.utc) - timedelta(hours=2)
    db.commit()

    body = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, True)},
        headers=headers,
    ).json()

    # The work still counts — it is simply flagged as over time.
    assert body["status"] == "expired"
    assert body["raw_points"] == 33.0


# --------------------------------------------------------------------------
# Validation and isolation
# --------------------------------------------------------------------------


def test_answer_for_a_question_outside_the_paper_is_rejected(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    bad = client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": [{"sort_order": 999, "selected_option_id": None}]},
        headers=headers,
    )
    assert bad.status_code == 422


def test_option_belonging_to_a_different_question_is_rejected(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    foreign_option = paper["items"][1]["options"][0]["id"]
    bad = client.post(
        f"/attempts/{paper['id']}/submit",
        json={
            "submission_key": uuid.uuid4().hex,
            "answers": [{"sort_order": 1, "selected_option_id": foreign_option}],
        },
        headers=headers,
    )
    assert bad.status_code == 422


def test_one_user_cannot_read_another_users_attempt(client, auth):
    headers_a, _ = auth()
    headers_b, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers_a).json()

    assert client.get(f"/attempts/{paper['id']}", headers=headers_b).status_code == 404
    assert client.get(f"/attempts/{paper['id']}/result", headers=headers_b).status_code == 404


def test_second_concurrent_attempt_is_refused(client, auth):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)

    # Give the user credits so the refusal is about concurrency, not payment.
    checkout = client.post("/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers).json()
    client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers)

    second = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)
    assert second.status_code == 409


def test_repeat_papers_avoid_recently_seen_questions(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "milliy_matematika")

    checkout = client.post("/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers).json()
    client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers)

    first = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    client.post(
        f"/attempts/{first['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(first["items"], db, True)},
        headers=headers,
    )
    second = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()

    # The maths bank holds 32 questions and the paper needs 30, so a perfect
    # rotation is impossible — but the two papers must not be identical.
    assert {i["question_id"] for i in first["items"]} != {i["question_id"] for i in second["items"]}


# --------------------------------------------------------------------------
# Paywall
# --------------------------------------------------------------------------


def test_running_out_of_credits_returns_402(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, True)},
        headers=headers,
    )

    blocked = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers)
    assert blocked.status_code == 402


def test_packs_are_priced_per_mock(client):
    packs = client.get("/packs").json()
    assert packs
    for pack in packs:
        assert pack["price_per_mock_uzs"] == round(pack["price_uzs"] / pack["mock_credits"])
    # Bulk must be cheaper per mock than the smallest pack, or the ladder is
    # pointless.
    by_code = {p["code"]: p for p in packs}
    assert by_code["pack12"]["price_per_mock_uzs"] < by_code["try3"]["price_per_mock_uzs"]


def test_a_pack_stays_a_rounding_error_against_the_real_exam_fee(client):
    """The whole pitch: spend ~3% to find out if the other 97% is wasted."""
    exam_fee_uzs = 556_200
    packs = client.get("/packs").json()
    five = next(p for p in packs if p["code"] == "pack5")
    assert five["price_uzs"] / exam_fee_uzs < 0.05


def test_purchase_credits_the_account_once_settled(client, auth):
    headers, _ = auth()
    packs = client.get("/packs").json()
    pack = next(p for p in packs if p["code"] == "pack5")

    checkout = client.post(
        "/checkout", json={"pack_id": pack["id"], "provider": "mock"}, headers=headers
    ).json()
    assert checkout["state"] == "pending"
    assert client.get("/auth/me", headers=headers).json()["mock_credits"] == 1

    settled = client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers).json()
    assert settled["mock_credits"] == 1 + pack["mock_credits"]


def test_settling_twice_does_not_double_credit(client, auth):
    headers, _ = auth()
    checkout = client.post("/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers).json()
    first = client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers).json()
    second = client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers).json()
    assert first["mock_credits"] == second["mock_credits"]


def test_cannot_settle_someone_elses_order(client, auth):
    headers_a, _ = auth()
    headers_b, _ = auth()
    checkout = client.post("/checkout", json={"pack_id": 1, "provider": "mock"}, headers=headers_a).json()
    assert client.post(f"/checkout/{checkout['order_id']}/settle-mock", headers=headers_b).status_code == 404


def test_checkout_returns_a_provider_url_for_payme_and_click(client, auth):
    headers, _ = auth()
    for provider in ("payme", "click"):
        checkout = client.post(
            "/checkout", json={"pack_id": 1, "provider": provider}, headers=headers
        ).json()
        assert checkout["checkout_url"], f"{provider} must return somewhere to pay"


# --------------------------------------------------------------------------
# History and admin
# --------------------------------------------------------------------------


def test_history_lists_attempts_newest_first(client, auth, db):
    headers, _ = auth()
    exam = _exam(client, "dtm_majburiy")
    paper = client.post("/attempts", json={"template_id": exam["id"]}, headers=headers).json()
    client.post(
        f"/attempts/{paper['id']}/submit",
        json={"submission_key": uuid.uuid4().hex, "answers": _answer_all(paper["items"], db, True)},
        headers=headers,
    )

    history = client.get("/attempts", headers=headers).json()
    assert len(history) == 1
    assert history[0]["verdict"] == "ready"
    assert history[0]["percent"] == 100.0


def test_admin_console_requires_a_token(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin", headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_admin_console_renders_and_reports_blueprint_health(client):
    page = client.get("/admin", headers={"X-Admin-Token": "dev-admin-token"})
    assert page.status_code == 200
    assert "Tayyor" in page.text
    assert "Blueprint health" in page.text

    stats = client.get("/admin/stats", headers={"X-Admin-Token": "dev-admin-token"}).json()
    assert stats["stats"]["questions"] == 61
    by_code = {s["code"]: s["total"] for s in stats["bank"]}
    assert by_code == {"ona_tili": 15, "matematika": 32, "tarix": 14}


def test_health_endpoint(client):
    assert client.get("/health").json()["status"] == "ok"
