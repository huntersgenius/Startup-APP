"""Unit tests for the pieces the product's correctness rests on."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.i18n import cyrillic_to_latin, fold, normalize_locale, pick
from app.scoring import CONFIDENCE_BAND, decide_verdict, predict_points
from app.security import PhoneFormatError, hash_otp, normalize_phone, verify_otp
from app.models import Verdict


# --------------------------------------------------------------------------
# Script handling
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cyrillic", "expected"),
    [
        ("Ўзбек", "O'zbek"),
        ("тарих", "tarix"),
        ("Ғафур", "G'afur"),
        ("Қўқон", "Qo'qon"),
        ("шакл", "shakl"),
        ("чиройли", "chiroyli"),
        ("ёзgi", "yozgi"),
    ],
)
def test_cyrillic_transliterates_to_latin(cyrillic, expected):
    assert cyrillic_to_latin(cyrillic) == expected


def test_fold_collapses_scripts_and_apostrophes():
    # Every spelling a student might type must reach the same key.
    keys = {
        fold("Oʻzbek tili"),
        fold("O'zbek tili"),
        fold("Ozbek tili"),
        fold("Ўзбек тили"),
        fold("  oʻzbek   TILI "),
    }
    assert keys == {"ozbek tili"}


def test_fold_distinguishes_genuinely_different_words():
    assert fold("matematika") != fold("tarix")


def test_normalize_locale_falls_back_to_uzbek():
    assert normalize_locale("ru-RU,ru;q=0.9") == "ru"
    assert normalize_locale("uz-Cyrl") == "uz"
    assert normalize_locale("en-GB") == "uz"
    assert normalize_locale(None) == "uz"


def test_pick_falls_back_when_translation_missing():
    assert pick("ru", "Ona tili", "Родной язык") == "Родной язык"
    assert pick("ru", "Ona tili", None) == "Ona tili"
    assert pick("uz", "Ona tili", "Родной язык") == "Ona tili"


# --------------------------------------------------------------------------
# Phone normalisation
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    ["+998901234567", "998901234567", "901234567", "+998 90 123 45 67", "(90) 123-45-67"],
)
def test_phone_forms_all_normalise_to_e164(raw):
    assert normalize_phone(raw) == "+998901234567"


@pytest.mark.parametrize("raw", ["", "12345", "9012345678901", "abc"])
def test_bad_phone_rejected(raw):
    with pytest.raises(PhoneFormatError):
        normalize_phone(raw)


def test_otp_hash_is_verifiable_and_phone_bound():
    digest = hash_otp("+998901234567", "123456")
    assert verify_otp("+998901234567", "123456", digest)
    assert not verify_otp("+998901234567", "123457", digest)
    # A code captured for one number must not validate for another.
    assert not verify_otp("+998907654321", "123456", digest)


# --------------------------------------------------------------------------
# Prediction and verdict
# --------------------------------------------------------------------------


def test_prediction_without_history_is_the_current_score():
    assert predict_points(Decimal("22.00"), []) == Decimal("22.00")


def test_prediction_weights_recent_attempts_most():
    # A strong paper after two weak ones should not read as a strong student.
    predicted = predict_points(Decimal("30"), [Decimal("10"), Decimal("10")])
    assert Decimal("20") < predicted < Decimal("24")


def test_prediction_ignores_history_beyond_the_window():
    with_extra = predict_points(Decimal("20"), [Decimal("20"), Decimal("20"), Decimal("0")])
    without_extra = predict_points(Decimal("20"), [Decimal("20"), Decimal("20")])
    assert with_extra == without_extra


def test_scraping_the_pass_mark_is_borderline_not_ready():
    """The core product promise: never say 'ready' to someone on the line."""
    max_points = Decimal("33.00")
    pass_points = Decimal("23.10")
    assert decide_verdict(pass_points, pass_points, max_points) == Verdict.BORDERLINE


def test_verdict_bands():
    max_points = Decimal("33.00")
    pass_points = Decimal("23.10")
    band = max_points * CONFIDENCE_BAND  # 2.64

    assert decide_verdict(pass_points + band, pass_points, max_points) == Verdict.READY
    assert decide_verdict(Decimal("33.00"), pass_points, max_points) == Verdict.READY
    assert decide_verdict(pass_points - band, pass_points, max_points) == Verdict.BORDERLINE
    assert (
        decide_verdict(pass_points - band - Decimal("0.01"), pass_points, max_points)
        == Verdict.NOT_READY
    )
    assert decide_verdict(Decimal("0"), pass_points, max_points) == Verdict.NOT_READY
