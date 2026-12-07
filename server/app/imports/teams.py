"""Teams import (Phase 2 steps 4-5): one row per team, with its students' roll numbers, and optionally its project (bank
code), supervisor and committee. Applying a row forms the team, then allocates and assigns exactly as the screens do
(services/teams), so every rule and log entry is the same. A row naming exactly an existing team's students is left as it
is, so a sheet can be imported again after adding rows.
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..errors import ApiError
from ..models import BankEntry, Batch, Committee, Department, Person, ProgrammeRun, Team, TeamMember
from ..permissions import Principal, Target
from ..services import teams as team_service
from . import sheet
from .bank import PROGRAMME_WORDS, _list
from .plan import Change, Plan
from .sheet import CellError, Column, SheetRow


def plan_teams(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    domain = get_settings().kiet_google_domain
    departments = {department.code: department for department in db.scalars(select(Department))}
    in_file: dict[str, int] = {}
    capacity: dict[Any, int] = {}
    for row in rows:
        values: dict[str, Any] = {}
        ok = True
        for column, read in {
            "department": lambda v: sheet.code(v["department"]),
            "programme": lambda v: sheet.one_of(v["programme"], "programme", PROGRAMME_WORDS),
            "year": lambda v: sheet.year(v["year"]),
            "rolls": lambda v: [sheet.identifier(item, "roll number") for item in _list(v["rolls"])],
            "leader": lambda v: sheet.identifier(v["leader"], "roll number") if sheet.text(v["leader"]) else None,
            "bank_code": lambda v: sheet.required(v["bank_code"], "bank code").upper() if sheet.text(v["bank_code"]) else None,
            "supervisor": lambda v: sheet.email(v["supervisor"], domain) if sheet.text(v["supervisor"]) else None,
            "committee": lambda v: sheet.text(v["committee"]),
            "size_reason": lambda v: sheet.text(v["size_reason"]),
        }.items():
            try:
                values[column] = read(row.values)
            except CellError as error:
                plan.problem(row.number, column, str(error))
                ok = False
        if not ok:
            continue
        if not values["rolls"]:
            plan.problem(row.number, "rolls", "List the students' roll numbers, separated by commas.")
            continue
        department = departments.get(values["department"])
        if department is None:
            plan.problem(row.number, "department", f"There is no department {values['department']!r}.")
            continue
        run = db.scalar(
            select(ProgrammeRun)
            .join(Batch, Batch.id == ProgrammeRun.batch_id)
            .where(
                Batch.department_id == department.id, Batch.admission_year == values["year"], ProgrammeRun.programme == values["programme"]
            )
        )
        if run is None or run.status == "closed":
            plan.problem(
                row.number,
                "year",
                f"{department.code} {values['year']} has no open {values['programme'].title()} Project run. A super admin adds it.",
            )
            continue
        if not permissions.can(principal, "teams.edit", Target(department_id=department.id, programme=run.programme)):
            plan.problem(row.number, "department", f"You can't form {department.code}'s teams.")
            continue
        # Roll numbers are compared in capitals, as the sheet reader writes them.
        people = {
            person.roll_no.upper(): person for person in db.scalars(select(Person).where(func.upper(Person.roll_no).in_(values["rolls"])))
        }
        missing = [roll for roll in values["rolls"] if roll not in people]
        if missing:
            plan.problem(row.number, "rolls", f"Not in the portal: {', '.join(missing)}. Import the students first.")
            continue
        repeated = [roll for roll in values["rolls"] if roll in in_file]
        if repeated:
            plan.problem(row.number, "rolls", f"Also in row {in_file[repeated[0]]}: {', '.join(repeated)}.")
            continue
        ids = [people[roll].id for roll in values["rolls"]]
        existing = _same_team(db, ids, run.programme)
        label = f"{department.code} {values['programme'].title()}: {', '.join(people[roll].name for roll in values['rolls'])}"
        if existing is not None:
            plan.changes.append(Change(row.number, "team", "unchanged", f"{label} (already {existing})", {}))
            continue
        try:
            team_service.check_students(db, run, db.get(Batch, run.batch_id), ids)
            team_service.check_size(run, len(ids), values["size_reason"])
        except ApiError as error:
            plan.problem(row.number, "rolls", error.message)
            continue
        if values["leader"] and values["leader"] not in values["rolls"]:
            plan.problem(row.number, "leader", "The leader's roll number must be one of the team's.")
            continue
        try:
            team_service.choose_leader(
                [people[roll] for roll in values["rolls"]], people[values["leader"]].id if values["leader"] else None, department
            )
        except ApiError as error:
            plan.problem(row.number, "leader", error.message)
            continue
        committee_id = None
        if values["committee"]:
            committee_id = db.scalar(
                select(Committee.id).where(
                    Committee.department_id == department.id, Committee.kind == "steering", Committee.name == values["committee"]
                )
            )
            if committee_id is None or run.programme != "mini":
                plan.problem(row.number, "committee", f"{department.code} has no Mini steering committee called {values['committee']!r}.")
                continue
        entry_id = None
        if values["bank_code"]:
            entry = db.scalar(select(BankEntry).where(BankEntry.code == values["bank_code"]))
            problem = _entry_problem(db, entry, values["bank_code"], run, department.id, len(ids), capacity)
            if problem:
                plan.problem(row.number, "bank_code", problem)
                continue
            entry_id = entry.id
            capacity[entry.id] = capacity.get(entry.id, 0) + 1
        supervisor_id = None
        if values["supervisor"]:
            supervisor_id = db.scalar(
                select(Person.id).where(Person.email == values["supervisor"], Person.kind == "faculty", Person.active)
            )
            if supervisor_id is None:
                plan.problem(row.number, "supervisor", f"{values['supervisor']} is not an active faculty member in the portal.")
                continue
        for roll in values["rolls"]:
            in_file[roll] = row.number
        plan.changes.append(
            Change(
                row.number,
                "team",
                "create",
                label,
                {
                    "run_id": str(run.id),
                    "members": [str(person_id) for person_id in ids],
                    "leader_id": str(people[values["leader"]].id) if values["leader"] else None,
                    "committee_id": str(committee_id) if committee_id else None,
                    "size_exception_reason": values["size_reason"],
                    "bank_entry_id": str(entry_id) if entry_id else None,
                    "supervisor_id": str(supervisor_id) if supervisor_id else None,
                },
                shown={"Project": (None, values["bank_code"])} if values["bank_code"] else {},
                department_id=department.id,
            )
        )


def _same_team(db: Session, ids: list, programme: str) -> str | None:
    """The code of a live team whose current students are exactly these, if any."""
    teams = set(
        db.scalars(
            select(TeamMember.team_id).where(TeamMember.person_id.in_(ids), TeamMember.programme == programme, TeamMember.left_at.is_(None))
        )
    )
    for team_id in teams:
        members = set(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None))))
        if members == set(ids):
            return db.scalar(select(Team.code).where(Team.id == team_id))
    return None


def _entry_problem(
    db: Session, entry: BankEntry | None, code: str, run: ProgrammeRun, department_id: int, size: int, capacity: dict
) -> str | None:
    if entry is None or entry.status != "approved":
        return f"{code} is not an approved Project Bank entry."
    if entry.programme != run.programme:
        return f"{code} is a {entry.programme.title()} Project idea."
    if entry.department_id != department_id and department_id not in (entry.participating_departments or []):
        return f"{code} belongs to another department that has not opened it to this one."
    if team_service.capacity_used(db, entry.id, run.id) + capacity.get(entry.id, 0) >= entry.max_teams:
        return f"{code} is taken: {entry.max_teams} team(s) may take it."
    if size < run.team_min:
        return f"The team needs at least {run.team_min} students before it gets a project."
    if team_service.earlier_team_titles(db, entry.title, run.id):
        return f"Earlier teams had a title like {code}'s. Allocate this one on the allocation board, with a justification."
    return None


COLUMNS = [
    Column("department", "Department code", True, "The owning department (its run, code and KPI credit).", "IT"),
    Column("programme", "Programme", True, "Major or Mini.", "Major"),
    Column("year", "Admission year", True, "The students' batch, e.g. 2023.", "2023"),
    Column(
        "rolls",
        "Roll numbers",
        True,
        "The students' roll numbers, separated by commas. Any department, same admission year.",
        "2300290100014, 2300290100021",
    ),
    Column(
        "leader",
        "Leader roll number",
        False,
        "Blank: the first student of the team's department (a team belongs to its leader's department).",
        "2300290100014",
    ),
    Column("bank_code", "Project Bank code", False, "Allocates this approved idea to the team.", "BANK-IT-0012"),
    Column("supervisor", "Supervisor email", False, "The supervisor's KIET email (Major).", "ravi.sharma@kiet.edu"),
    Column("committee", "Committee", False, "Mini: the steering committee's name.", "IT Mini steering committee"),
    Column("size_reason", "Larger team reason", False, "Mini: why the team is larger than the preferred size.", ""),
]
INSTRUCTIONS = [
    "One row per team. Rows naming exactly a team that already exists are skipped, so the sheet can be imported again.",
    "Each student can be in one team per programme. A row with a project code also allocates it; with a supervisor, assigns them.",
]
