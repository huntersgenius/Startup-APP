from __future__ import annotations

from sqlalchemy.orm import Session

from .models import CreditLedger, User


class InsufficientCredits(RuntimeError):
    pass


def adjust(
    db: Session,
    user: User,
    delta: int,
    reason: str,
    ref_type: str | None = None,
    ref_id: int | None = None,
) -> int:
    """Move a user's mock-credit balance and record why.

    The balance on `User` is the fast path; the ledger is the explanation.
    Both are written together so they cannot drift.
    """
    new_balance = user.mock_credits + delta
    if new_balance < 0:
        raise InsufficientCredits(f"balance {user.mock_credits} cannot absorb {delta}")

    user.mock_credits = new_balance
    db.add(
        CreditLedger(
            user_id=user.id,
            delta=delta,
            balance_after=new_balance,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
        )
    )
    return new_balance
