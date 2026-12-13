"""Operator command line: issue and list licence codes.

Run inside backend/ with the virtual environment's python:
    python -m app.modules.plans.licences issue --plan pro --months 1 --note "Dhaka Pixel Studio"
    python -m app.modules.plans.licences list

A code is printed ONCE (only its hash is stored). Give it to the customer;
the workspace owner enters it in Settings → Plan. Each code works once.
"""
import argparse
from typing import Optional, Sequence

from sqlalchemy import select

from app import models  # noqa: F401
from app.db import SessionLocal
from app.modules.plans.models import Licence
from app.modules.plans.service import LicenceError, issue_licence


def main(argv: Optional[Sequence[str]] = None, session_factory=SessionLocal) -> int:
    parser = argparse.ArgumentParser(description="Issue or list AgentAxis licence codes")
    sub = parser.add_subparsers(dest="command", required=True)
    issue = sub.add_parser("issue", help="create licence codes")
    issue.add_argument("--plan", required=True)
    issue.add_argument("--months", type=int, default=1)
    issue.add_argument("--count", type=int, default=1)
    issue.add_argument("--note", default="")
    sub.add_parser("list", help="list issued licences (codes are never shown again)")
    args = parser.parse_args(argv)

    with session_factory() as db:
        if args.command == "issue":
            if not 1 <= args.count <= 100:
                print("--count must be between 1 and 100.")
                return 2
            try:
                codes = [issue_licence(db, args.plan, args.months, args.note)[1] for _ in range(args.count)]
            except LicenceError as exc:
                print(exc)
                return 2
            db.commit()
            print(f"{len(codes)} licence code(s) for {args.plan}, {args.months} month(s) each. "
                  "Copy them now: they are not shown again.")
            for code in codes:
                print("  " + code)
            return 0
        for lic in db.scalars(select(Licence).order_by(Licence.id)):
            state = f"redeemed by workspace {lic.redeemed_org_id}" if lic.redeemed_at else "not used yet"
            print(f"  #{lic.id} …{lic.code_hint}  {lic.plan}, {lic.months} month(s)  {state}  {lic.note}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
