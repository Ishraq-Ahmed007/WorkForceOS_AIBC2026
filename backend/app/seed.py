"""Seed and reset the three SAMPLE workspaces (for development and tests).

Usage (run inside backend/, with the virtual environment's python). The
database is backend/agentaxis.db unless DATABASE_URL says otherwise:
    python -m app.seed                               # add any missing sample workspace; never duplicates
    python -m app.seed --sample-password "<pw>"      # ...and let the sample accounts log in with <pw>
    python -m app.seed --reset                       # DRY RUN: shows what would be deleted, changes nothing
    python -m app.seed --reset --yes                 # deletes the sample workspaces' records, then re-seeds them

Sample accounts: elena@nova-software.example (owner) and aisha@nova-software.example
(member) in Nova; tania@padma-creative.example (owner), sadia@ (Manager), rafi@ and nusrat@
(members) in Padma; orbit@orbit-fintech.example (owner) in Orbit. Without
--sample-password they have no usable password, so nobody can log in as them.

Demo organizations, identified by their stable slug (never by display name):
  * nova-software  "Nova Software Inc.": the main demo org, from the industry package YAML
  * padma-creative "Padma Creative Studio": a five-person agency for the "Thursday request" demo.
                   Reset it on the day you present, because its trainer is booked relative to today
  * orbit-fintech  "Orbit Fintech Ltd.": a tiny second org used to prove tenant isolation

WARNING: resetting deletes ALL records that belong to these three organizations,
including projects, tasks, memory and audit history created while
testing. Records of any other organization are never touched. Tables are never
dropped and Alembic's migration history (alembic_version) is never modified.
Reset refuses to run against anything other than SQLite.
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Sequence

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app import models  # noqa: F401
from app.db import Base, SessionLocal
from app.industry.loader import load_industry_package
from app.modules.audit import service as audit
from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.identity.models import Account, AuthSession
from app.modules.identity.passwords import UNUSABLE, hash_password
from app.modules.memory.lessons import LessonInputs, build_lesson
from app.modules.memory.models import MemoryItem
from app.modules.orgs.models import Department, Organization, User
from app.modules.plans.models import Licence, Subscription
from app.modules.workspaces.models import MemberRole
from app.modules.projects.models import Project
from app.modules.tasks.models import Task

NOVA_SLUG = "nova-software"
ORBIT_SLUG = "orbit-fintech"
AGENCY_SLUG = "padma-creative"


class ResetRefused(RuntimeError):
    pass


# --------------------------------------------------------------------- seeding
def sample_account(db: Session, email: str, name: str, password: Optional[str]) -> Account:
    """Reuse the account if it exists (accounts outlive a reset); set the password if one is given."""
    account = db.scalar(select(Account).where(Account.email == email))
    if account is None:
        account = Account(email=email, display_name=name,
                          password_hash=hash_password(password) if password else UNUSABLE)
        db.add(account)
        db.flush()
    elif password:
        account.password_hash = hash_password(password)
    return account


def _add_member(db: Session, org: Organization, roles: dict, *, handle: str, name: str, owner: bool,
                role_names: list[str], employee_id: Optional[int], password: Optional[str]) -> User:
    account = sample_account(db, f"{handle}@{org.slug}.example", name, password)
    user = User(org_id=org.id, account_id=account.id, name=name, is_owner=owner, status="active",
                employee_id=employee_id)
    db.add(user)
    db.flush()
    if not owner:
        chosen = [roles[n] for n in role_names] or [r for r in roles.values() if r.is_default]
        db.add_all([MemberRole(org_id=org.id, user_id=user.id, role_id=r.id) for r in chosen])
    return user


def seed_demo_org(db: Session, package_name: str = "software_company", password: Optional[str] = None) -> Organization:
    from app.modules.workspaces.service import create_default_roles

    pkg = load_industry_package(package_name)
    spec = pkg.demo_organization
    now = datetime.now(timezone.utc)

    org = Organization(slug=spec.slug, name=spec.name, industry_package=pkg.package)
    db.add(org)
    db.flush()  # flush = send INSERTs now so we get org.id, without committing yet
    roles = create_default_roles(db, org.id)
    # the sample workspace runs on the Business plan, so trying things out isn't limited
    db.add(Subscription(org_id=org.id, plan="business", period_end=None, source="sample"))

    skills = {s.name: Skill(org_id=org.id, name=s.name, category=s.category) for s in pkg.skills}
    depts = {name: Department(org_id=org.id, name=name) for name in pkg.departments}
    db.add_all([*skills.values(), *depts.values()])
    db.flush()

    employees: dict[str, Employee] = {}
    for e in spec.employees:
        emp = Employee(org_id=org.id, department_id=depts[e.department].id, name=e.name, title=e.title,
                       availability=e.availability, weekly_capacity_hours=e.weekly_capacity_hours)
        db.add(emp)
        employees[e.key] = emp
    db.flush()

    for e in spec.employees:
        for skill_name, level in e.skills.items():
            db.add(EmployeeSkill(org_id=org.id, employee_id=employees[e.key].id,
                                 skill_id=skills[skill_name].id, level=level))

    users = [_add_member(db, org, roles, handle=u.handle, name=u.name, owner=u.owner, role_names=u.roles,
                         employee_id=employees[u.employee].id if u.employee else None, password=password)
             for u in spec.users]
    manager = next(u for u in users if u.is_owner)

    for p in spec.existing_projects:
        project = Project(org_id=org.id, title=p.title, description=p.description,
                          status="active", created_by_user_id=manager.id)
        db.add(project)
        db.flush()
        for t in p.tasks:
            finished = now - timedelta(days=t.days_ago)
            task = Task(
                org_id=org.id, project_id=project.id, title=t.title,
                required_skills=t.required_skills, estimated_hours=t.estimated_hours,
                priority=t.priority, status=t.status,
                assignee_id=employees[t.assignee].id,
                due_date=now + timedelta(days=7),
                completed_at=finished if t.status == "done" else None,
            )
            db.add(task)
            if t.status == "done" and t.lesson:
                db.flush()
                lesson = build_lesson(LessonInputs(p.title, p.description, t.title, t.required_skills, t.lesson))
                db.add(MemoryItem(org_id=org.id, kind="lesson", title=lesson.title, content=lesson.content,
                                  source_type="task", source_id=task.id, project_id=project.id, created_at=finished))

    audit.record(db, org_id=org.id, action="seed.completed", entity_type="organization", entity_id=org.id,
                 details={"package": pkg.package, "employees": len(employees)})
    db.commit()
    return org


def seed_agency_org(db: Session, password: Optional[str] = None) -> Organization:
    """The proposal's agency: the editor is free by Thursday, the trainer only on Friday."""
    from app.modules.promisedesk.feasibility import working_days_until

    org = seed_demo_org(db, "creative_agency", password)
    trainer = db.scalar(select(Employee).where(Employee.org_id == org.id, Employee.title == "Product Trainer"))
    project = db.scalar(select(Project).where(Project.org_id == org.id, Project.title == "Clinic staff onboarding"))
    now = datetime.now(timezone.utc)
    thursday = now + timedelta(days=(3 - now.weekday()) % 7 or 7)
    # full days until Thursday, minus two hours: too little for a 6-hour session before Friday
    hours = working_days_until(now.date(), thursday.date()) * trainer.weekly_capacity_hours / 5 - 2
    db.add(Task(org_id=org.id, project_id=project.id, title="Run the clinic training sessions",
                required_skills=["Training"], estimated_hours=hours, priority="high", status="in_progress",
                assignee_id=trainer.id, due_date=thursday))
    db.commit()
    return org


def seed_isolation_org(db: Session, password: Optional[str] = None) -> Organization:
    """A small second workspace. Its data must never appear for Nova members."""
    from app.modules.plans.service import start_free_plan
    from app.modules.workspaces.service import create_default_roles

    org = Organization(slug=ORBIT_SLUG, name="Orbit Fintech Ltd.", industry_package="software_company")
    db.add(org)
    db.flush()
    roles = create_default_roles(db, org.id)
    start_free_plan(db, org.id)
    dept = Department(org_id=org.id, name="Engineering")
    skill = Skill(org_id=org.id, name="Python", category="engineering")
    db.add_all([dept, skill])
    db.flush()
    emp1 = Employee(org_id=org.id, department_id=dept.id, name="Orbit Engineer One", title="Engineer")
    emp2 = Employee(org_id=org.id, department_id=dept.id, name="Orbit Engineer Two", title="Engineer")
    db.add_all([emp1, emp2])
    db.flush()
    db.add(EmployeeSkill(org_id=org.id, employee_id=emp1.id, skill_id=skill.id, level=4))
    _add_member(db, org, roles, handle="orbit", name="Orbit Manager", owner=True, role_names=[],
                employee_id=emp1.id, password=password)
    audit.record(db, org_id=org.id, action="seed.completed", entity_type="organization", entity_id=org.id)
    db.commit()
    return org


DEMO_ORGS: dict[str, Callable[..., Organization]] = {
    NOVA_SLUG: seed_demo_org,
    AGENCY_SLUG: seed_agency_org,
    ORBIT_SLUG: seed_isolation_org,
}


def get_demo_orgs(db: Session) -> list[Organization]:
    return list(db.scalars(select(Organization).where(Organization.slug.in_(DEMO_ORGS)).order_by(Organization.id)))


def seed_missing_demo_orgs(db: Session, password: Optional[str] = None) -> list[str]:
    """Seed each sample workspace whose slug is not present yet. Safe to run repeatedly."""
    existing = {o.slug for o in get_demo_orgs(db)}
    return [seed_fn(db, password=password).name for slug, seed_fn in DEMO_ORGS.items() if slug not in existing]


# ----------------------------------------------------------------------- reset
def _org_tables():
    """Every table that belongs to a workspace (has org_id), children first."""
    return [t for t in reversed(Base.metadata.sorted_tables) if "org_id" in t.c]


def count_org_records(db: Session, org_id: int) -> dict[str, int]:
    counts = {t.name: db.scalar(select(func.count()).select_from(t).where(t.c.org_id == org_id)) for t in _org_tables()}
    return {name: n for name, n in counts.items() if n}


def ensure_sqlite(db: Session) -> None:
    dialect = db.get_bind().dialect.name
    if dialect != "sqlite":
        raise ResetRefused(f"Reset is only allowed on SQLite databases (this database is {dialect!r}).")


def reset_demo_orgs(db: Session) -> list[str]:
    """Delete every record of the demo organizations (rows only; never tables)."""
    ensure_sqlite(db)
    removed = []
    for org in get_demo_orgs(db):
        # global rows that merely point at the workspace are unlinked, not deleted
        db.execute(update(AuthSession).where(AuthSession.active_org_id == org.id).values(active_org_id=None))
        db.execute(update(Licence).where(Licence.redeemed_org_id == org.id).values(redeemed_org_id=None))
        for table in _org_tables():
            db.execute(delete(table).where(table.c.org_id == org.id))
        db.execute(delete(Organization.__table__).where(Organization.id == org.id))
        removed.append(org.name)
    db.commit()
    return removed


# ------------------------------------------------------------------------- CLI
def _print_preview(db: Session) -> None:
    orgs = get_demo_orgs(db)
    if not orgs:
        print("  (no demo organizations found; nothing would be deleted)")
    for org in orgs:
        counts = count_org_records(db, org.id)
        print(f"  - {org.name} [slug={org.slug}, id={org.id}]: {sum(counts.values()) + 1} records")
        for name, n in counts.items():
            print(f"      {name}: {n}")


def main(argv: Optional[Sequence[str]] = None, session_factory: sessionmaker = SessionLocal) -> int:
    parser = argparse.ArgumentParser(description="Seed or reset the AgentAxis sample workspaces")
    parser.add_argument("--sample-password", default=None,
                        help="password for the sample accounts (at least 8 characters); without it they can't log in")
    parser.add_argument("--reset", action="store_true", help="delete and re-seed the demo organizations (needs --yes)")
    parser.add_argument("--yes", action="store_true", help="confirm a destructive --reset")
    args = parser.parse_args(argv)

    with session_factory() as db:
        url = db.get_bind().url
        print(f"Database: {url.database if url.get_backend_name() == 'sqlite' else url.render_as_string(hide_password=True)}")

        if args.yes and not args.reset:
            print("--yes only has meaning together with --reset. Nothing was changed.")
            return 2

        if args.reset and not args.yes:
            print("DRY RUN: --reset would permanently delete ALL records of these demo organizations")
            print("(including projects, tasks, memory and audit history created while testing):")
            _print_preview(db)
            print("Other organizations, tables and migration history would NOT be touched.")
            print("Nothing was changed. To proceed, run:  python -m app.seed --reset --yes")
            return 0

        if args.reset:
            try:
                ensure_sqlite(db)
            except ResetRefused as exc:
                print(f"REFUSED: {exc}")
                return 1
            print("WARNING: deleting ALL records of these demo organizations:")
            _print_preview(db)
            removed = reset_demo_orgs(db)
            print(f"Deleted: {', '.join(removed) or 'nothing'}")

        if args.sample_password is not None:
            from app.modules.identity.passwords import check_strength

            try:
                check_strength(args.sample_password)
            except ValueError as exc:
                print(f"--sample-password: {exc}")
                return 2
            for account in db.scalars(select(Account).where(Account.email.like("%.example"))):
                account.password_hash = hash_password(args.sample_password)  # also for existing sample accounts
            db.commit()
        seeded = seed_missing_demo_orgs(db, password=args.sample_password)
        print(f"Seeded: {', '.join(seeded)}" if seeded else "Demo organizations already present; nothing to seed.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
