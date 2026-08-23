"""Official DTM and Milliy Sertifikat scoring constants.

Every number here is transcribed from a published source, cited inline. This
module exists so the figures live in one reviewable place rather than being
scattered through seed data — the product tells students whether they are
ready, so a wrong constant here is a wrong answer to the only question the app
exists to answer.

Sources
-------
[1] DTM entrance test structure, 2025/26–2026/27:
    90 questions / 189 points / 180 minutes, composed of
      * 3 mandatory subjects — 10 questions each at 1.1 points  =  33
      * specialty subject 1  — 30 questions at 3.1 points       =  93
      * specialty subject 2  — 30 questions at 2.1 points       =  63
    https://infoedu.uz/abituriyentlar-kirish-imtihonida-quyidagi-blok-fanlardan-ball-toplashlari-mumkin
    https://uzexam.uz/dtm/

[2] Minimum admission thresholds, confirmed unchanged for 2026/27:
      * state grant     68.0 points (36% of 189)
      * contract        56.7 points (30% of 189)
    https://oliygoh.uz/post/2026-yilda-otmga-kirish-uchun-minimal-otish-ballari-qancha

[3] Milliy Sertifikat grading, scored out of 100:
      A+  70.0 and above      A   65.0–69.9     B+  60.0–64.9
      B   55.0–59.9           C+  50.0–54.9     C   46.0–49.9
    Below 46.0 no certificate is issued. An A+ or A certificate awards the
    maximum points for that subject in the DTM entrance test.
    https://oliygoh.uz/post/milliy-sertifikatning-qaysi-darajasi-maksimal-ball-berilishini-anglatadi
    https://uzbmb.uz/post/view/abituriyentlarga-umumta-lim-fanlaridan-milliy-sertifikat-bo-yicha-ball-berish-tartibi

Anything NOT from a published source is marked as derived or placeholder at
the point of use, and surfaced in the operator console via `spec_note`.
"""

from __future__ import annotations

from decimal import Decimal

# --------------------------------------------------------------------------
# DTM entrance test — source [1], [2]
# --------------------------------------------------------------------------

DTM_MAX_POINTS = Decimal("189.0")

DTM_MANDATORY_SUBJECTS = 3
DTM_MANDATORY_QUESTIONS_EACH = 10
DTM_MANDATORY_POINTS_PER_QUESTION = Decimal("1.1")
DTM_MANDATORY_MAX_POINTS = Decimal("33.0")  # 3 × 10 × 1.1

DTM_SPECIALTY_1_QUESTIONS = 30
DTM_SPECIALTY_1_POINTS_PER_QUESTION = Decimal("3.1")  # → 93.0

DTM_SPECIALTY_2_QUESTIONS = 30
DTM_SPECIALTY_2_POINTS_PER_QUESTION = Decimal("2.1")  # → 63.0

DTM_GRANT_THRESHOLD = Decimal("68.0")
DTM_CONTRACT_THRESHOLD = Decimal("56.7")


def mandatory_block_share(threshold: Decimal) -> Decimal:
    """The mandatory block's pro-rata share of a whole-exam threshold.

    DTM publishes thresholds for the full 189-point paper only; there is no
    official pass mark for the 33-point mandatory block on its own. A student
    scoring evenly across the whole exam would need this much of the block to
    land on `threshold` overall, which is the most defensible line to draw for
    a mandatory-block-only mock — and it is explicitly a derived figure, not an
    official one.
    """
    return (DTM_MANDATORY_MAX_POINTS * threshold / DTM_MAX_POINTS).quantize(Decimal("0.01"))


# --------------------------------------------------------------------------
# Milliy Sertifikat — source [3]
# --------------------------------------------------------------------------

CERTIFICATE_MAX_POINTS = Decimal("100.0")

# (label, minimum score inclusive), best first.
CERTIFICATE_BANDS: tuple[tuple[str, Decimal], ...] = (
    ("A+", Decimal("70.0")),
    ("A", Decimal("65.0")),
    ("B+", Decimal("60.0")),
    ("B", Decimal("55.0")),
    ("C+", Decimal("50.0")),
    ("C", Decimal("46.0")),
)

# Below this no certificate is issued at all — the exam fee is simply lost.
CERTIFICATE_MIN_AWARDED = Decimal("46.0")

# An A or better awards maximum DTM points for the subject, so this is the
# threshold most candidates are actually aiming at.
CERTIFICATE_MAX_DTM_POINTS_FROM = Decimal("65.0")


def certificate_level(score: Decimal) -> str | None:
    """The certificate level a score earns, or None if none is awarded."""
    for label, minimum in CERTIFICATE_BANDS:
        if score >= minimum:
            return label
    return None
