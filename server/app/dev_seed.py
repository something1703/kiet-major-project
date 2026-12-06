"""
Fake data for local development (Phase 1 step 2): `make seed`, or `python -m app.dev_seed`.

Generated, never copied from production (CLAUDE.md). Names are common Indian names picked at random; emails are
@kiet.edu addresses that do not exist; phone numbers start +910000, which no real Indian mobile number does.
Runs only when ENVIRONMENT=development, and only on a database without departments yet.
"""

import random
import sys
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_sessionmaker
from .ids import uuid7
from .models import (
    AcademicTerm,
    BankEntry,
    BankTag,
    Batch,
    Committee,
    Department,
    Person,
    Phase,
    ProgrammeRun,
    RoleAssignment,
    Section,
    SubmissionSlot,
)
from .services import audit
from .services.bank import tags_for

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("IT", "Information Technology"),
    ("CSE-AI", "Computer Science and Engineering (Artificial Intelligence)"),
    ("ECE", "Electronics and Communication Engineering"),
    ("EN", "Electrical and Electronics Engineering"),
]
ADMISSION_YEARS = (2023, 2024)  # in Semester 7 and Semester 5 during 2026-27 Odd
SECTIONS = ("A", "B")
STUDENTS_PER_SECTION = 15
FACULTY_PER_DEPARTMENT = 8

FIRST = [
    "Aditi",
    "Rahul",
    "Meena",
    "Arjun",
    "Priya",
    "Karan",
    "Sneha",
    "Vikram",
    "Ananya",
    "Rohit",
    "Isha",
    "Aman",
    "Kavya",
    "Nikhil",
    "Pooja",
    "Sahil",
    "Tanvi",
    "Yash",
    "Riya",
    "Harsh",
    "Neha",
    "Dev",
    "Shreya",
    "Kunal",
    "Divya",
    "Ayush",
]
LAST = ["Sharma", "Verma", "Gupta", "Singh", "Yadav", "Agarwal", "Mishra", "Tyagi", "Chauhan", "Saxena", "Jain", "Rastogi"]
DOMAINS = ("Web and mobile applications", "Machine learning", "Internet of Things")

MINI_PROBLEMS = [
    "Lab booking calendar for shared equipment",
    "Lost and found board for the campus",
    "Attendance heat map for class coordinators",
]

# Made-up project ideas for CSE's Project Bank: (title, source, category, domain, SDGs, outcomes, status).
# The first two are deliberately alike, so the repeat check has something to show.
BANK_IDEAS = [
    (
        "Smart irrigation controller for small farms",
        "faculty",
        "product_prototype",
        "Internet of Things",
        [2, 6],
        ["product.prototype"],
        "approved",
    ),
    (
        "Smart irrigation controllers for smallholder farms",
        "student",
        "innovation_technology",
        "Internet of Things",
        [2],
        ["product.prototype"],
        "submitted",
    ),
    (
        "Early warning of crop disease from leaf photographs",
        "faculty",
        "research",
        "Machine learning",
        [2, 15],
        ["research.publication", "research.method_model"],
        "approved",
    ),
    (
        "Campus energy dashboard with anomaly alerts",
        "crpc",
        "industry_sponsored",
        "Web and mobile applications",
        [7, 11],
        ["product.industry_ready"],
        "in_review",
    ),
    (
        "Sign language to speech on a phone",
        "tbi",
        "entrepreneurship",
        "Machine learning",
        [10],
        ["entrepreneurship.proof_of_concept"],
        "approved",
    ),
    (
        "Queue-free canteen ordering for the campus",
        "student",
        "product_prototype",
        "Web and mobile applications",
        [],
        ["product.product"],
        "draft",
    ),
    (
        "Low-cost air quality monitor for classrooms",
        "faculty",
        "research",
        "Internet of Things",
        [3, 11],
        ["research.novel_findings", "ip.design"],
        "returned",
    ),
    (
        "Blood bank stock tracker for district hospitals",
        "alumni",
        "industry_alumni",
        "Web and mobile applications",
        [3],
        ["product.demonstrator"],
        "approved",
    ),
]


def fake_phone(rng: random.Random) -> str:
    return f"+910000{rng.randrange(100000, 999999)}"


def seed(db: Session, rng: random.Random) -> dict[str, int]:
    counts = {"departments": 0, "students": 0, "faculty": 0, "roles": 0}

    def person(kind: str, department: Department, **values) -> Person:
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        handle = name.lower().replace(" ", ".")
        number = values.get("roll_no") or values.get("employee_no")
        row = Person(
            id=uuid7(),
            kind=kind,
            name=name,
            email=f"{handle}.{number}@kiet.edu".lower(),
            phone=fake_phone(rng),
            department_id=department.id,
            **values,
        )
        db.add(row)
        counts["students" if kind == "student" else "faculty"] += 1
        return row

    def role(holder: Person, name: str, scope_type: str, scope_id: object | None, programme: str | None = None) -> None:
        db.add(
            RoleAssignment(
                id=uuid7(),
                person_id=holder.id,
                role=name,
                scope_type=scope_type,
                scope_id=None if scope_id is None else str(scope_id),
                programme=programme,
            )
        )
        counts["roles"] += 1

    def bank_entries(department: Department, faculty: list[Person]) -> None:
        reviewer = faculty[3]
        for number, (title, source, category, domain, sdgs, outcomes, status) in enumerate(BANK_IDEAS, start=1):
            entry = BankEntry(
                id=uuid7(),
                code=f"BANK-{department.code}-{number:04d}",
                programme="major",
                title=title,
                department_id=department.id,
                source=source,
                category=category,
                problem_statement=f"Generated sample idea for {department.name}: {title.lower()}.",
                domain=domain,
                required_skills=["Python", "Teamwork"],
                expert_faculty=[faculty[7].id],
                interdisciplinary=False,
                participating_departments=[],
                sdgs=sdgs,
                sdg_not_applicable=not sdgs,
                expected_outcomes=outcomes,
                status=status,
                proposed_by=faculty[rng.randrange(5, 8)].id,
                external_source="KIET TBI"
                if source == "tbi"
                else "CRPC industry partner"
                if source == "crpc"
                else "Alumni, batch 2019"
                if source == "alumni"
                else None,
                reviewed_by=reviewer.id if status in ("approved", "returned") else None,
                review_remark="Narrow the scope to two classrooms first." if status == "returned" else None,
                max_teams=1,
            )
            db.add(entry)
            db.flush()
            db.add_all(BankTag(bank_entry_id=entry.id, tag=tag) for tag in tags_for(entry))

    def mini_pool(department: Department, committee: Committee, faculty: list[Person]) -> None:
        for number, title in enumerate(MINI_PROBLEMS, start=len(BANK_IDEAS) + 1):
            entry = BankEntry(
                id=uuid7(),
                code=f"BANK-{department.code}-{number:04d}",
                programme="mini",
                title=title,
                department_id=department.id,
                source="faculty",
                category="product_prototype",
                problem_statement=f"Generated sample Mini Project problem: {title.lower()}.",
                domain=committee.domain or "Web and mobile applications",
                required_skills=["JavaScript"],
                expert_faculty=[],
                interdisciplinary=False,
                participating_departments=[],
                sdgs=[4],
                sdg_not_applicable=False,
                expected_outcomes=["product.prototype"],
                committee_id=committee.id,
                status="approved",
                proposed_by=faculty[5].id,
                reviewed_by=faculty[6].id,
                max_teams=2,
            )
            db.add(entry)
            db.flush()
            db.add_all(BankTag(bank_entry_id=entry.id, tag=tag) for tag in tags_for(entry))

    db.add(AcademicTerm(id=uuid7(), name="2026-27 Odd", starts_on=date(2026, 7, 15), ends_on=date(2026, 12, 31), current=True))
    first_super_admin = True
    for code, name in DEPARTMENTS:
        department = Department(code=code, name=name)
        db.add(department)
        db.flush()
        counts["departments"] += 1
        faculty = [
            person("faculty", department, employee_no=f"KIET{department.id:02d}{n:03d}") for n in range(1, FACULTY_PER_DEPARTMENT + 1)
        ]
        db.flush()
        if first_super_admin:
            role(faculty[0], "super_admin", "university", None)
            first_super_admin = False
        role(faculty[1], "dean", "department", department.id)
        role(faculty[2], "dept_admin", "department", department.id)
        role(faculty[3], "project_coordinator", "department", department.id, "major")
        role(faculty[4], "project_coordinator", "department", department.id, "mini")
        committee = Committee(
            id=uuid7(),
            department_id=department.id,
            programme="mini",
            kind="steering",
            domain=rng.choice(DOMAINS),
            name=f"{code} Mini steering committee",
        )
        db.add(committee)
        db.flush()
        role(faculty[5], "committee_member", "committee", committee.id, "mini")
        role(faculty[6], "committee_member", "committee", committee.id, "mini")
        if code == "CSE":
            bank_entries(department, faculty)
            mini_pool(department, committee, faculty)
        coordinators = iter(faculty[6:] + faculty[:6])
        for year in ADMISSION_YEARS:
            batch = Batch(id=uuid7(), department_id=department.id, admission_year=year, name=f"{code} {year}")
            db.add(batch)
            db.flush()
            # 2026-27 Odd: the 2023 batch is in Semester 7 (Major), the 2024 batch in Semester 5 (Mini starts at its end).
            programme = "major" if year == 2023 else "mini"
            db.add(
                ProgrammeRun(
                    id=uuid7(),
                    programme=programme,
                    batch_id=batch.id,
                    name=f"{'Major' if programme == 'major' else 'Mini'} Project 2026-27",
                    team_min=3 if programme == "major" else 2,
                    team_max=4 if programme == "major" else 3,
                    team_preferred=4 if programme == "major" else 2,
                    penalty_project_on=True,
                    penalty_members_on=False,
                    status="active",
                )
            )
            db.flush()
            seeded_run = db.scalar(select(ProgrammeRun).where(ProgrammeRun.batch_id == batch.id))
            phase = Phase(
                id=uuid7(),
                programme_run_id=seeded_run.id,
                code="major_s7" if programme == "major" else "mini_ca1",
                name="Semester 7 review" if programme == "major" else "Mini Project CA1",
                state="open",
            )
            db.add(phase)
            db.flush()
            for kind, title, accepts in (("report", "Synopsis report", "file"), ("code", "Code repository", "url")):
                db.add(
                    SubmissionSlot(
                        id=uuid7(),
                        phase_id=phase.id,
                        kind=kind,
                        title=title,
                        accepts=accepts,
                        allowed_types=["pdf", "docx"] if accepts == "file" else [],
                        due_at=datetime(2027, 1, 15, 17, 0, tzinfo=UTC),
                    )
                )
            for section_name in SECTIONS:
                section = Section(id=uuid7(), batch_id=batch.id, name=section_name)
                db.add(section)
                db.flush()
                role(next(coordinators), "class_coordinator", "section", section.id)
                for n in range(1, STUDENTS_PER_SECTION + 1):
                    roll = f"{year % 100}{department.id:02d}{SECTIONS.index(section_name) + 1}{n:03d}"
                    person("student", department, roll_no=roll, batch_id=batch.id, section_id=section.id)
        db.flush()
    audit.record(db, audit.SYSTEM, "dev.seed", "database", after=counts)
    return counts


def main() -> int:
    settings = get_settings()
    if settings.environment != "development":
        print("The seed only runs when ENVIRONMENT=development.", file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        if db.scalar(select(func.count()).select_from(Department)):
            print("The database already has departments; nothing seeded. Recreate it to seed again (make reset).")
            return 0
        counts = seed(db, random.Random(2026))  # noqa: S311 - fake names, not secrets
        db.commit()
    print("Seeded: " + ", ".join(f"{value} {key}" for key, value in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
