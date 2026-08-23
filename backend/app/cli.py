"""Operator CLI.

    python -m app.cli import-questions content/matematika.json          # dry run
    python -m app.cli import-questions content/matematika.json --commit
    python -m app.cli bank                                              # coverage report
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import func, select

from .db import Base, SessionLocal, engine
from .importer import import_questions, load
from .models import ExamTemplate, Question, Subject, Topic


def _cmd_import(args: argparse.Namespace) -> int:
    payload = load(args.path)
    with SessionLocal() as db:
        report = import_questions(db, payload, commit=args.commit)

    print(report)
    if not report.ok:
        print("\nnothing was written.", file=sys.stderr)
        return 1
    if not args.commit:
        print("\ndry run — re-run with --commit to write these to the bank.")
    return 0


def _cmd_bank(_args: argparse.Namespace) -> int:
    """Question counts per subject, and which blueprints they can serve."""
    with SessionLocal() as db:
        rows = db.execute(
            select(Subject.code, Subject.name_uz, func.count(Question.id))
            .join(Topic, Topic.subject_id == Subject.id)
            .outerjoin(Question, (Question.topic_id == Topic.id) & (Question.is_active.is_(True)))
            .group_by(Subject.code, Subject.name_uz, Subject.sort_order)
            .order_by(Subject.sort_order)
        ).all()
        available = {code: count for code, _name, count in rows}

        print("question bank")
        for code, name, count in rows:
            print(f"  {code:<14} {count:>4}  {name}")

        print("\nblueprints")
        for template in db.scalars(select(ExamTemplate).order_by(ExamTemplate.id)).all():
            # A blueprint may draw on the same subject from more than one
            # block, so the requirement is the sum, not the largest block.
            needed: dict[str, int] = {}
            for block in template.blocks:
                needed[block.subject.code] = needed.get(block.subject.code, 0) + block.question_count

            shortfalls = [
                f"{code} needs {count}, has {available.get(code, 0)}"
                for code, count in needed.items()
                if available.get(code, 0) < count
            ]
            state = "OK" if not shortfalls else "BLOCKED"
            flag = "" if template.is_active else "  (inactive)"
            print(f"  [{state:^7}] {template.code}{flag}")
            for shortfall in shortfalls:
                print(f"            {shortfall}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description="Tayyor operator tools")
    sub = parser.add_subparsers(dest="command", required=True)

    importer = sub.add_parser("import-questions", help="bulk-import questions from a JSON file")
    importer.add_argument("path")
    importer.add_argument(
        "--commit",
        action="store_true",
        help="actually write; without this the import is validated and discarded",
    )
    importer.set_defaults(func=_cmd_import)

    bank = sub.add_parser("bank", help="show question-bank coverage per subject and blueprint")
    bank.set_defaults(func=_cmd_bank)

    args = parser.parse_args(argv)
    Base.metadata.create_all(bind=engine)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
