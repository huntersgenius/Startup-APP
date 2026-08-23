"""The Alembic migration chain must stay in step with the models.

`create_all` is still what runs on boot for the MVP, which makes it easy for a
model change to land without a matching migration and only explode the first
time someone deploys onto a database that already has data. This test is the
thing that notices.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

BACKEND = Path(__file__).resolve().parent.parent


def _alembic(*args: str, db_url: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "TAYYOR_DATABASE_URL": db_url}
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.fixture()
def migrated_db(tmp_path):
    db_path = tmp_path / "migrations.db"
    url = f"sqlite:///{db_path}"
    result = _alembic("upgrade", "head", db_url=url)
    assert result.returncode == 0, result.stderr
    yield url


def test_migrations_build_the_whole_schema(migrated_db):
    tables = set(inspect(create_engine(migrated_db)).get_table_names())

    assert {
        "users",
        "otp_challenges",
        "subjects",
        "topics",
        "questions",
        "answer_options",
        "exam_templates",
        "exam_blocks",
        "attempts",
        "attempt_items",
        "credit_ledger",
        "packs",
        "orders",
        "provider_transactions",
    } <= tables


def test_no_drift_between_the_models_and_the_migrations(migrated_db):
    """Fails when a model changed without a migration to match.

    The fix is `alembic revision --autogenerate -m "..."`, not deleting this
    test.
    """
    result = _alembic("check", db_url=migrated_db)
    assert result.returncode == 0, (
        "models and migrations have diverged — generate a migration:\n"
        f"{result.stdout}\n{result.stderr}"
    )


def test_the_initial_migration_reverses(migrated_db):
    """A migration you cannot roll back is not a migration."""
    result = _alembic("downgrade", "base", db_url=migrated_db)
    assert result.returncode == 0, result.stderr

    remaining = set(inspect(create_engine(migrated_db)).get_table_names())
    # alembic_version is bookkeeping and is expected to survive.
    assert remaining <= {"alembic_version"}
