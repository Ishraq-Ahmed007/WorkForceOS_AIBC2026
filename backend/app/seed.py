"""Seed and reset the two DEMO organizations.

Usage (run inside backend/, with the virtual environment's python). The
database is always backend/workforceos.db, whatever folder you start from:
    python -m app.seed                  # add any missing demo org; never duplicates
    python -m app.seed --reset          # DRY RUN: shows what would be deleted, changes nothing
    python -m app.seed --reset --yes    # deletes the demo orgs' records, then re-seeds them

Demo organizations, identified by their stable slug (never by display name):
  * nova-software  "Nova Software Inc.": the main demo org, from the industry package YAML
  * orbit-fintech  "Orbit Fintech Ltd.": a tiny second org used to prove tenant isolation

WARNING: resetting deletes ALL records that belong to these two organizations,
including projects, tasks, evaluations, memory and audit history created while
testing. Records of any other organization are never touched. Tables are never
dropped and Alembic's migration history (alembic_version) is never modified.
Reset refuses to run against anything other than SQLite.
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app import models  # noqa: F401
from app.db import Base, SessionLocal
from app.industry.loader import load_industry_package
from app.modules.agents.models import AIAgent
from app.modules.audit import service as audit
from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.orgs.models import Department, Organization, User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task

NOVA_SLUG = "nova-software"
ORBIT_SLUG = "orbit-fintech"


class ResetRefused(RuntimeError):
    pass


# --------------------------------------------------------------------- seeding
def seed_demo_org(db: Session, package_name: str = "software_company") -> Organization:
    pkg = load_industry_package(package_name)
    spec = pkg.demo_organization
    now = datetime.now(timezone.utc)

    org = Organization(slug=spec.slug, name=spec.name, industry_package=pkg.package)
    db.add(org)
    db.flush()  # flush = send INSERTs now so we get org.id, without committing yet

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

    for a in spec.agents:
        db.add(AIAgent(org_id=org.id, name=a.name, description=a.description,
                       capabilities=a.capabilities, allowed_tools=a.allowed_tools))

    users = []
    for u in spec.users:
        user = User(org_id=org.id, demo_key=u.demo_key, name=u.name, role=u.role,
                    employee_id=employees[u.employee].id if u.employee else None)
        db.add(user)
        users.append(user)
    db.flush()
    manager = next(u for u in users if u.role == "manager")

    for p in spec.existing_projects:
        project = Project(org_id=org.id, title=p.title, goal_text=p.goal_text,
                          pipeline_stage="execute", created_by_user_id=manager.id)
        db.add(project)
        db.flush()
        for t in p.tasks:
            db.add(Task(
                org_id=org.id, project_id=project.id, title=t.title,
                required_skills=t.required_skills, estimated_hours=t.estimated_hours,
                priority=t.priority, status=t.status,
                assignee_type="human", assignee_id=employees[t.assignee].id,
                due_date=now + timedelta(days=7),
                completed_at=now if t.status == "done" else None,
            ))

    audit.record(db, org_id=org.id, action="seed.completed", entity_type="organization", entity_id=org.id,
                 details={"package": pkg.package, "employees": len(employees), "agents": len(spec.agents)})
    db.commit()
    return org


def seed_isolation_org(db: Session) -> Organization:
    """A small second tenant. Its data must never appear for Nova users."""
    org = Organization(slug=ORBIT_SLUG, name="Orbit Fintech Ltd.", industry_package="software_company")
    db.add(org)
    db.flush()
    dept = Department(org_id=org.id, name="Engineering")
    skill = Skill(org_id=org.id, name="Python", category="engineering")
    db.add_all([dept, skill])
    db.flush()
    emp1 = Employee(org_id=org.id, department_id=dept.id, name="Orbit Engineer One", title="Engineer")
    emp2 = Employee(org_id=org.id, department_id=dept.id, name="Orbit Engineer Two", title="Engineer")
    db.add_all([emp1, emp2])
    db.flush()
    db.add(EmployeeSkill(org_id=org.id, employee_id=emp1.id, skill_id=skill.id, level=4))
    db.add(AIAgent(org_id=org.id, name="Orbit Ledger Agent", description="Isolation test agent",
                   capabilities=["Python"], allowed_tools=["read_task_context"]))
    db.add(User(org_id=org.id, demo_key="orbit-manager", name="Orbit Manager", role="manager", employee_id=emp1.id))
    audit.record(db, org_id=org.id, action="seed.completed", entity_type="organization", entity_id=org.id)
    db.commit()
    return org


DEMO_ORGS: dict[str, Callable[[Session], Organization]] = {
    NOVA_SLUG: seed_demo_org,
    ORBIT_SLUG: seed_isolation_org,
}


def get_demo_orgs(db: Session) -> list[Organization]:
    return list(db.scalars(select(Organization).where(Organization.slug.in_(DEMO_ORGS)).order_by(Organization.id)))


def seed_missing_demo_orgs(db: Session) -> list[str]:
    """Seed each demo org whose slug is not present yet. Safe to run repeatedly."""
    existing = {o.slug for o in get_demo_orgs(db)}
    return [seed_fn(db).name for slug, seed_fn in DEMO_ORGS.items() if slug not in existing]


# ----------------------------------------------------------------------- reset
def _org_tables():
    """Every model table except organizations, children first (all have org_id)."""
    return [t for t in reversed(Base.metadata.sorted_tables) if t.name != "organizations"]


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
    parser = argparse.ArgumentParser(description="Seed or reset the WorkforceOS demo organizations")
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
            print("(including projects, tasks, evaluations, memory and audit history created while testing):")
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

        seeded = seed_missing_demo_orgs(db)
        print(f"Seeded: {', '.join(seeded)}" if seeded else "Demo organizations already present; nothing to seed.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
