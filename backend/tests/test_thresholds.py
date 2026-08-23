"""Pins every official DTM / Milliy Sertifikat figure to its published source.

These are the numbers the product's central claim rests on. If someone changes
one, this file should make them justify it in review — each assertion names the
source it came from, and `app/thresholds.py` carries the URLs.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app import thresholds as th
from app.seed import TEMPLATES


def _template(code: str) -> tuple:
    return next(t for t in TEMPLATES if t[0] == code)


# --------------------------------------------------------------------------
# DTM entrance test — thresholds.py sources [1] and [2]
# --------------------------------------------------------------------------


def test_dtm_blocks_sum_to_the_published_189_point_maximum():
    """Source [1]: 90 questions, 189 points, 180 minutes."""
    mandatory = (
        th.DTM_MANDATORY_SUBJECTS
        * th.DTM_MANDATORY_QUESTIONS_EACH
        * th.DTM_MANDATORY_POINTS_PER_QUESTION
    )
    specialty_1 = th.DTM_SPECIALTY_1_QUESTIONS * th.DTM_SPECIALTY_1_POINTS_PER_QUESTION
    specialty_2 = th.DTM_SPECIALTY_2_QUESTIONS * th.DTM_SPECIALTY_2_POINTS_PER_QUESTION

    assert mandatory == Decimal("33.0")
    assert specialty_1 == Decimal("93.0")
    assert specialty_2 == Decimal("63.0")
    assert mandatory + specialty_1 + specialty_2 == th.DTM_MAX_POINTS == Decimal("189.0")

    total_questions = (
        th.DTM_MANDATORY_SUBJECTS * th.DTM_MANDATORY_QUESTIONS_EACH
        + th.DTM_SPECIALTY_1_QUESTIONS
        + th.DTM_SPECIALTY_2_QUESTIONS
    )
    assert total_questions == 90


def test_published_admission_thresholds():
    """Source [2]: grant 68.0 (36%), contract 56.7 (30%), for 2026/27."""
    assert th.DTM_GRANT_THRESHOLD == Decimal("68.0")
    assert th.DTM_CONTRACT_THRESHOLD == Decimal("56.7")

    grant_pct = th.DTM_GRANT_THRESHOLD / th.DTM_MAX_POINTS * 100
    contract_pct = th.DTM_CONTRACT_THRESHOLD / th.DTM_MAX_POINTS * 100
    assert round(grant_pct) == 36
    assert round(contract_pct, 1) == Decimal("30.0")


def test_mandatory_block_share_is_pro_rata_and_clearly_derived():
    """No official pass mark exists for the mandatory block alone.

    33 × 68.0/189 = 11.87. The number is defensible only as a pro-rata share,
    which is why the blueprint's spec_note says so in as many words.
    """
    assert th.mandatory_block_share(th.DTM_GRANT_THRESHOLD) == Decimal("11.87")
    assert th.mandatory_block_share(th.DTM_CONTRACT_THRESHOLD) == Decimal("9.90")


# --------------------------------------------------------------------------
# Milliy Sertifikat — thresholds.py source [3]
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ("100.0", "A+"),
        ("70.0", "A+"),  # boundary: A+ starts at 70
        ("69.9", "A"),
        ("65.0", "A"),
        ("64.9", "B+"),
        ("60.0", "B+"),
        ("59.9", "B"),
        ("55.0", "B"),
        ("54.9", "C+"),
        ("50.0", "C+"),
        ("49.9", "C"),
        ("46.0", "C"),  # boundary: the lowest score that earns anything
        ("45.9", None),  # below this the fee buys nothing
        ("0.0", None),
    ],
)
def test_certificate_bands_match_the_published_scale(score, expected):
    assert th.certificate_level(Decimal(score)) == expected


def test_no_certificate_below_the_published_minimum():
    """Source [3]: below 46.0 no certificate is issued — the 556,200 UZS is lost.

    This is precisely the outcome the product exists to prevent, so it is the
    pass mark the Milliy Sertifikat blueprint uses.
    """
    assert th.CERTIFICATE_MIN_AWARDED == Decimal("46.0")
    assert th.certificate_level(th.CERTIFICATE_MIN_AWARDED - Decimal("0.1")) is None
    assert th.certificate_level(th.CERTIFICATE_MIN_AWARDED) == "C"


def test_maximum_dtm_points_threshold_is_grade_a():
    """Source [3]: an A+ or A awards maximum DTM points for that subject."""
    assert th.CERTIFICATE_MAX_DTM_POINTS_FROM == Decimal("65.0")
    assert th.certificate_level(th.CERTIFICATE_MAX_DTM_POINTS_FROM) == "A"


# --------------------------------------------------------------------------
# The seeded blueprints must actually use those figures
# --------------------------------------------------------------------------


def test_milliy_blueprint_uses_the_official_100_point_scale():
    code, _kind, _uz, _ru, _duration, pass_points, active, note, blocks = _template(
        "milliy_matematika"
    )
    total = sum(count * points for _subject, count, points in blocks)

    assert total == float(th.CERTIFICATE_MAX_POINTS) == 100.0
    assert pass_points == float(th.CERTIFICATE_MIN_AWARDED) == 46.0
    assert active is True
    # The item split is ours, not UzBMB's, and must stay labelled as such.
    assert "DERIVED" in note and "OFFICIAL" in note


def test_dtm_mandatory_blueprint_matches_the_published_block_format():
    code, _kind, _uz, _ru, _duration, pass_points, active, note, blocks = _template("dtm_majburiy")
    total = sum(count * points for _subject, count, points in blocks)

    assert len(blocks) == th.DTM_MANDATORY_SUBJECTS
    assert all(count == th.DTM_MANDATORY_QUESTIONS_EACH for _s, count, _p in blocks)
    assert all(points == 1.10 for _s, _c, points in blocks)
    assert round(total, 2) == float(th.DTM_MANDATORY_MAX_POINTS) == 33.0
    assert pass_points == float(th.mandatory_block_share(th.DTM_GRANT_THRESHOLD))
    assert active is True
    # A partial paper must never present its pass mark as official.
    assert "DERIVED pass mark" in note


def test_full_dtm_blueprint_reproduces_the_real_exam_and_is_gated_on_content():
    code, _kind, _uz, _ru, duration, pass_points, active, note, blocks = _template("dtm_toliq")
    total = sum(count * points for _subject, count, points in blocks)
    questions = sum(count for _subject, count, _points in blocks)

    assert round(total, 2) == float(th.DTM_MAX_POINTS) == 189.0
    assert questions == 90
    assert duration == 180 * 60
    assert pass_points == float(th.DTM_GRANT_THRESHOLD) == 68.0
    # Inactive until the bank can fill two 30-question specialty blocks; the
    # operator console reports it as blocked rather than hiding the gap.
    assert active is False


def test_no_blueprint_still_carries_a_placeholder_pass_mark():
    """The old 23.10 and 18.00 figures were invented. Nothing may reintroduce one."""
    for code, _kind, _uz, _ru, _duration, pass_points, _active, note, _blocks in TEMPLATES:
        assert pass_points not in (23.10, 18.00), f"{code} still uses a placeholder pass mark"
        assert "PLACEHOLDER" not in note, f"{code} still declares a placeholder"
        assert "thresholds.py" in note, f"{code} does not cite its source"
