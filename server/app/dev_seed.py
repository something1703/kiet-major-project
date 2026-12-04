"""
Fake data for local development (Phase 1 step 2): `make seed`, or `python -m app.dev_seed`.

Generated, never copied from production (CLAUDE.md). Names are common Indian names picked at random; emails are
@kiet.edu addresses that do not exist; phone numbers start +910000, which no real Indian mobile number does.
Runs only when ENVIRONMENT=development, and only on a database without departments yet.
"""

import random
import sys
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_sessionmaker
from .ids import uuid7
from .models import AcademicTerm, Batch, Committee, Department, Person, RoleAssignment, Section
from .services import audit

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
        coordinators = iter(faculty[6:] + faculty[:6])
        for year in ADMISSION_YEARS:
            batch = Batch(id=uuid7(), department_id=department.id, admission_year=year, name=f"{code} {year}")
            db.add(batch)
            db.flush()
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
