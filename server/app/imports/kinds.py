"""The Phase 1 import kinds: departments, sections, faculty, students, roles (Phase 1 step 7). Others: imports/registry.py.

Each planner reads the sheet rows, checks every cell and the caller's scope, compares with the database and returns a
Plan. Nothing is written here: services/imports.py applies a plan.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..models import Batch, Department, Person, RoleAssignment, Section
from ..permissions import Principal, Target
from . import sheet
from .plan import Change, Plan, diff
from .sheet import CellError, Column, SheetRow

Planner = Callable[[Session, Principal, list[SheetRow], Plan], None]


@dataclass(frozen=True)
class Kind:
    name: str
    title: str
    sheet: str
    columns: list[Column]
    instructions: list[str]
    plan: Planner
    # The permission an importer needs (somewhere; each row then checks its own department).
    action: str = "people.import"


DEPARTMENT_COLUMN = Column("department", "Department code", True, "The department's code as the portal knows it, e.g. IT or CSE-AI.", "IT")


def _departments(db: Session) -> dict[str, Department]:
    return {department.code: department for department in db.scalars(select(Department))}


def _cells(plan: Plan, row: SheetRow, readers: dict[str, Callable[[dict[str, Any]], Any]]) -> dict[str, Any] | None:
    """Reads every cell of a row; reports each bad cell (not only the first) and returns None if any was bad."""
    values: dict[str, Any] = {}
    ok = True
    for column, read in readers.items():
        try:
            values[column] = read(row.values)
        except CellError as error:
            plan.problem(row.number, column, str(error))
            ok = False
    return values if ok else None


def _in_scope(principal: Principal, department_id: int | None) -> bool:
    return permissions.can(principal, "people.import", Target(department_id=department_id))


def _department_for(plan: Plan, row: SheetRow, code: str, departments: dict[str, Department], principal: Principal) -> Department | None:
    department = departments.get(code)
    if department is None:
        plan.problem(row.number, "department", f"There is no department {code!r}. Check the code, or ask a super admin to add it.")
        return None
    if not _in_scope(principal, department.id):
        plan.problem(row.number, "department", f"You can only import people for your own department, not {code}.")
        return None
    return department


# ---------- Departments ----------


def plan_departments(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    if not permissions.can(principal, "people.import", Target()):
        plan.file_problems.append("Only a super admin can import departments.")
        return
    existing = _departments(db)
    seen: dict[str, int] = {}
    for row in rows:
        values = _cells(
            plan, row, {"code": lambda v: sheet.code(v["code"]), "name": lambda v: sheet.required(v["name"], "department name")}
        )
        if values is None:
            continue
        if values["code"] in seen:
            plan.problem(row.number, "code", f"Department {values['code']} is already in row {seen[values['code']]}.")
            continue
        seen[values["code"]] = row.number
        current = existing.get(values["code"])
        if current is None:
            plan.changes.append(Change(row.number, "department", "create", values["code"], values))
            continue
        before, after = diff({"name": current.name}, {"name": values["name"]})
        shown = {"Name": (before["name"], after["name"])} if after else {}
        plan.changes.append(
            Change(
                row.number, "department", "update" if after else "unchanged", values["code"], after, before, current.id, shown, current.id
            )
        )


# ---------- Sections ----------


def plan_sections(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    departments = _departments(db)
    existing = {
        (department_id, year, name.upper())
        for department_id, year, name in db.execute(
            select(Batch.department_id, Batch.admission_year, Section.name).join(Section, Section.batch_id == Batch.id)
        )
    }
    seen: dict[tuple, int] = {}
    for row in rows:
        values = _cells(
            plan,
            row,
            {
                "department": lambda v: sheet.code(v["department"]),
                "year": lambda v: sheet.year(v["year"]),
                "section": lambda v: sheet.code(v["section"], "section name"),
            },
        )
        if values is None:
            continue
        department = _department_for(plan, row, values["department"], departments, principal)
        if department is None:
            continue
        key = (department.id, values["year"], values["section"])
        label = f"{department.code} {values['year']} · {values['section']}"
        if key in seen:
            plan.problem(row.number, "section", f"{label} is already in row {seen[key]}.")
            continue
        seen[key] = row.number
        action = "unchanged" if key in existing else "create"
        plan.changes.append(
            Change(
                row.number,
                "section",
                action,
                label,
                {"department_id": department.id, "admission_year": values["year"], "name": values["section"]},
                department_id=department.id,
            )
        )


# ---------- People ----------


@dataclass
class _People:
    by_email: dict[str, Person]
    by_number: dict[str, Person]


def _load_people(db: Session, emails: set[str], numbers: set[str], number_column) -> _People:
    found = list(db.scalars(select(Person).where((Person.email.in_(emails)) | (number_column.in_(numbers))))) if emails or numbers else []
    return _People(
        by_email={person.email: person for person in found},
        by_number={getattr(person, number_column.key): person for person in found if getattr(person, number_column.key)},
    )


def _person_fields(person: Person) -> dict[str, Any]:
    return {
        key: getattr(person, key)
        for key in ("roll_no", "employee_no", "name", "email", "phone", "department_id", "batch_id", "section_id", "active")
    }


def _plan_person(
    plan: Plan,
    principal: Principal,
    row: SheetRow,
    *,
    kind: str,
    number_key: str,
    number: str,
    wanted: dict[str, Any],
    people: _People,
    labels: Callable[[str, Any], str | None],
) -> None:
    """Matches the row to an existing person by number, then email; plans a create, an update or nothing."""
    by_number = people.by_number.get(number)
    by_email = people.by_email.get(wanted["email"])
    what = "roll number" if kind == "student" else "employee number"
    if by_number and by_email and by_number.id != by_email.id:
        plan.problem(row.number, "email", f"{wanted['email']} already belongs to someone else ({by_email.name}).")
        return
    if by_number is None and by_email is not None:
        other = getattr(by_email, number_key)
        if other and other != number:
            plan.problem(row.number, "email", f"{wanted['email']} is already used by {what} {other}.")
            return
    existing = by_number or by_email
    label = f"{wanted['name']} ({number})"
    if existing is None:
        values = {"kind": kind, number_key: number, **wanted, "active": True}
        plan.changes.append(Change(row.number, "person", "create", label, values, department_id=wanted["department_id"]))
        return
    if existing.kind != kind:
        plan.problem(row.number, None, f"{existing.email} is already in the portal as {existing.kind}, not {kind}.")
        return
    if existing.department_id is not None and not _in_scope(principal, existing.department_id):
        plan.problem(row.number, None, f"{existing.name} belongs to another department. Ask that department or a super admin.")
        return
    before, after = diff(_person_fields(existing), {number_key: number, **wanted, "active": True})
    shown = {field: (labels(field, before[field]), labels(field, after[field])) for field in after}
    action = "update" if after else "unchanged"
    plan.changes.append(Change(row.number, "person", action, label, after, before, existing.id, shown, wanted["department_id"]))


PERSON_LABELS = {
    "roll_no": "Roll number",
    "employee_no": "Employee number",
    "name": "Name",
    "email": "Email",
    "phone": "Phone",
    "department_id": "Department",
    "batch_id": "Batch",
    "section_id": "Section",
    "active": "Active",
}


def _labeller(
    departments: dict[str, Department], sections: dict[uuid.UUID, str], batches: dict[uuid.UUID, str]
) -> Callable[[str, Any], str | None]:
    by_id = {department.id: department.code for department in departments.values()}

    def label(field: str, value: Any) -> str | None:
        if value is None:
            return None
        if field == "department_id":
            return by_id.get(value, str(value))
        if field == "section_id":
            return sections.get(value, str(value))
        if field == "batch_id":
            return batches.get(value, str(value))
        if field == "active":
            return "Yes" if value else "No"
        return str(value)

    return label


def _shown_keys(change: Change) -> None:
    change.shown = {PERSON_LABELS.get(field, field): values for field, values in change.shown.items()}


def plan_faculty(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    domain = get_settings().kiet_google_domain
    departments = _departments(db)
    parsed: list[tuple[SheetRow, dict[str, Any]]] = []
    for row in rows:
        values = _cells(
            plan,
            row,
            {
                "employee_no": lambda v: sheet.identifier(v["employee_no"], "employee number"),
                "name": lambda v: sheet.person_name(v["name"]),
                "email": lambda v: sheet.email(v["email"], domain),
                "phone": lambda v: sheet.phone(v["phone"]),
                "department": lambda v: sheet.code(v["department"]),
            },
        )
        if values is not None:
            parsed.append((row, values))
    people = _load_people(db, {v["email"] for _, v in parsed}, {v["employee_no"] for _, v in parsed}, Person.employee_no)
    labels = _labeller(departments, {}, {})
    seen_number: dict[str, int] = {}
    seen_email: dict[str, int] = {}
    for row, values in parsed:
        if not _unique(plan, row, values, "employee_no", "employee number", seen_number) or not _unique(
            plan, row, values, "email", "email", seen_email
        ):
            continue
        department = _department_for(plan, row, values["department"], departments, principal)
        if department is None:
            continue
        wanted = {"name": values["name"], "email": values["email"], "phone": values["phone"], "department_id": department.id}
        _plan_person(
            plan,
            principal,
            row,
            kind="faculty",
            number_key="employee_no",
            number=values["employee_no"],
            wanted=wanted,
            people=people,
            labels=labels,
        )
    for change in plan.changes:
        _shown_keys(change)


def _unique(plan: Plan, row: SheetRow, values: dict[str, Any], key: str, what: str, seen: dict[str, int]) -> bool:
    value = values[key]
    if value in seen:
        plan.problem(row.number, key, f"This {what} ({value}) is already in row {seen[value]}.")
        return False
    seen[value] = row.number
    return True


def plan_students(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    domain = get_settings().kiet_google_domain
    departments = _departments(db)
    section_rows = db.execute(
        select(Section.id, Section.name, Batch.id, Batch.department_id, Batch.admission_year, Batch.name).join(
            Batch, Batch.id == Section.batch_id
        )
    ).all()
    sections = {(dept, year, name.upper()): (section_id, batch_id) for section_id, name, batch_id, dept, year, _ in section_rows}
    section_labels = {section_id: f"{batch_name} · {name}" for section_id, name, _, _, _, batch_name in section_rows}
    batch_labels = {batch_id: batch_name for _, _, batch_id, _, _, batch_name in section_rows}
    parsed: list[tuple[SheetRow, dict[str, Any]]] = []
    for row in rows:
        values = _cells(
            plan,
            row,
            {
                "roll_no": lambda v: sheet.identifier(v["roll_no"], "roll number"),
                "name": lambda v: sheet.person_name(v["name"]),
                "email": lambda v: sheet.email(v["email"], domain),
                "phone": lambda v: sheet.phone(v["phone"]),
                "department": lambda v: sheet.code(v["department"]),
                "year": lambda v: sheet.year(v["year"]),
                "section": lambda v: sheet.code(v["section"], "section name"),
            },
        )
        if values is not None:
            parsed.append((row, values))
    people = _load_people(db, {v["email"] for _, v in parsed}, {v["roll_no"] for _, v in parsed}, Person.roll_no)
    labels = _labeller(departments, section_labels, batch_labels)
    seen_roll: dict[str, int] = {}
    seen_email: dict[str, int] = {}
    for row, values in parsed:
        if not _unique(plan, row, values, "roll_no", "roll number", seen_roll) or not _unique(
            plan, row, values, "email", "email", seen_email
        ):
            continue
        department = _department_for(plan, row, values["department"], departments, principal)
        if department is None:
            continue
        found = sections.get((department.id, values["year"], values["section"]))
        if found is None:
            plan.problem(
                row.number,
                "section",
                f"Section {values['section']} of {department.code} {values['year']} doesn't exist yet. Import sections first.",
            )
            continue
        section_id, batch_id = found
        wanted = {
            "name": values["name"],
            "email": values["email"],
            "phone": values["phone"],
            "department_id": department.id,
            "batch_id": batch_id,
            "section_id": section_id,
        }
        _plan_person(
            plan,
            principal,
            row,
            kind="student",
            number_key="roll_no",
            number=values["roll_no"],
            wanted=wanted,
            people=people,
            labels=labels,
        )
    for change in plan.changes:
        _shown_keys(change)


# ---------- Roles ----------

ROLE_WORDS = {
    "superadmin": "super_admin",
    "dean": "dean",
    "departmentadmin": "dept_admin",
    "deptadmin": "dept_admin",
    "projectcoordinator": "project_coordinator",
    "classcoordinator": "class_coordinator",
    "mentor": "mentor",
    "committeemember": "committee_member",
    "judge": "judge",
    "externalexaminer": "external_examiner",
}
# "Both" (or blank) means the role covers both programmes.
PROGRAMME_WORDS = {"mini": "mini", "major": "major", "both": ""}
# Roles given on a team, panel or committee come with those, in later phases.
IMPORTABLE_ROLES = ("super_admin", "dean", "dept_admin", "project_coordinator", "class_coordinator", "judge")


def plan_roles(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    domain = get_settings().kiet_google_domain
    departments = _departments(db)
    by_id = {department.id: department for department in departments.values()}
    sections = {
        (dept, year, name.upper()): section_id
        for section_id, name, dept, year in db.execute(
            select(Section.id, Section.name, Batch.department_id, Batch.admission_year).join(Batch, Batch.id == Section.batch_id)
        )
    }
    parsed: list[tuple[SheetRow, dict[str, Any]]] = []
    for row in rows:
        values = _cells(
            plan,
            row,
            {
                "email": lambda v: sheet.email(v["email"], domain),
                "role": lambda v: sheet.one_of(v["role"], "role", ROLE_WORDS),
                "department": lambda v: sheet.code(v["department"]) if sheet.text(v["department"]) else None,
                "year": lambda v: sheet.year(v["year"]) if sheet.text(v["year"]) else None,
                "section": lambda v: sheet.code(v["section"], "section name") if sheet.text(v["section"]) else None,
                "programme": lambda v: (
                    (sheet.one_of(v["programme"], "programme", PROGRAMME_WORDS) or None) if sheet.text(v["programme"]) else None
                ),
            },
        )
        if values is not None:
            parsed.append((row, values))
    people = (
        {person.email: person for person in db.scalars(select(Person).where(Person.email.in_({v["email"] for _, v in parsed})))}
        if parsed
        else {}
    )
    active = {
        (row.person_id, row.role, row.scope_type, row.scope_id or "", row.programme or "")
        for row in db.scalars(
            select(RoleAssignment).where(RoleAssignment.revoked_at.is_(None), RoleAssignment.person_id.in_([p.id for p in people.values()]))
        )
    }
    seen: dict[tuple, int] = {}
    for row, values in parsed:
        person = people.get(values["email"])
        if person is None:
            plan.problem(row.number, "email", f"{values['email']} is not in the portal yet. Import them as faculty first.")
            continue
        if person.kind == "student":
            plan.problem(row.number, "email", f"{person.name} is a student; students cannot hold staff roles.")
            continue
        role = values["role"]
        if role not in IMPORTABLE_ROLES:
            plan.problem(
                row.number,
                "role",
                f"{role.replace('_', ' ').capitalize()} roles are given on their team, committee or panel, not by import.",
            )
            continue
        scope_type, scope_id, target = "university", None, Target(role=role, programme=values["programme"])
        if role != "super_admin":
            if values["department"] is None:
                plan.problem(row.number, "department", "Enter the department code for this role.")
                continue
            department = departments.get(values["department"])
            if department is None:
                plan.problem(row.number, "department", f"There is no department {values['department']!r}.")
                continue
            scope_type, scope_id = "department", str(department.id)
            target = Target(department_id=department.id, role=role, programme=values["programme"])
            if role == "class_coordinator":
                if values["year"] is None or values["section"] is None:
                    plan.problem(row.number, "section", "A class coordinator needs the admission year and section.")
                    continue
                section_id = sections.get((department.id, values["year"], values["section"]))
                if section_id is None:
                    plan.problem(row.number, "section", f"Section {values['section']} of {department.code} {values['year']} doesn't exist.")
                    continue
                scope_type, scope_id = "section", str(section_id)
                target = Target(department_id=department.id, section_id=str(section_id), role=role, programme=values["programme"])
        if not permissions.can(principal, "roles.assign", target):
            plan.problem(row.number, "role", "You can't give this role there.")
            continue
        key = (person.id, role, scope_type, scope_id or "", values["programme"] or "")
        if key in seen:
            plan.problem(row.number, None, f"The same role is already in row {seen[key]}.")
            continue
        seen[key] = row.number
        where = (
            "University"
            if scope_type == "university"
            else by_id[int(scope_id)].code
            if scope_type == "department"
            else f"{values['department']} {values['year']} · {values['section']}"
        )
        label = f"{person.name}: {role.replace('_', ' ')} · {where}" + (f" ({values['programme']})" if values["programme"] else "")
        action = "unchanged" if key in active else "create"
        plan.changes.append(
            Change(
                row.number,
                "role",
                action,
                label,
                {"person_id": person.id, "role": role, "scope_type": scope_type, "scope_id": scope_id, "programme": values["programme"]},
                department_id=target.department_id,
            )
        )


# ---------- Registry ----------

KINDS: dict[str, Kind] = {
    "departments": Kind(
        "departments",
        "Departments",
        "Departments",
        [
            Column("code", "Code", True, "Short code, used in team codes and every other import, e.g. IT, CSE-AI.", "IT"),
            Column("name", "Name", True, "Full name of the department.", "Information Technology"),
        ],
        ["One row per department. Re-importing a code updates its name."],
        plan_departments,
    ),
    "sections": Kind(
        "sections",
        "Sections",
        "Sections",
        [
            DEPARTMENT_COLUMN,
            Column("year", "Admission year", True, "The year the batch was admitted, e.g. 2024.", "2024"),
            Column("section", "Section", True, "Section name as the timetable shows it, e.g. A.", "A"),
        ],
        ["One row per section. The batch (department and admission year) is created when it does not exist yet."],
        plan_sections,
    ),
    "faculty": Kind(
        "faculty",
        "Faculty",
        "Faculty",
        [
            Column("employee_no", "Employee number", True, "As in KIET's staff records.", "KIET01234"),
            Column("name", "Name", True, "Full name. Names typed in capitals are changed to Title Case.", "Dr. Ravi Sharma"),
            Column(
                "email",
                "Email",
                True,
                "Their KIET Google account (ending in @kiet.edu): the one they sign in with.",
                "ravi.sharma@kiet.edu",
            ),
            Column("phone", "Phone", False, "10-digit mobile number. Shown only to their teams and the staff who run them.", "98765 43210"),
            DEPARTMENT_COLUMN,
        ],
        ["One row per faculty member. Re-importing someone (same employee number or email) updates them, never duplicates."],
        plan_faculty,
    ),
    "students": Kind(
        "students",
        "Students",
        "Students",
        [
            Column("roll_no", "Roll number", True, "University roll number.", "2400290130014"),
            Column("name", "Name", True, "Full name. Names typed in capitals are changed to Title Case.", "Aditi Sharma"),
            Column(
                "email",
                "Email",
                True,
                "Their KIET Google account (ending in @kiet.edu): the one they sign in with.",
                "aditi.2428it014@kiet.edu",
            ),
            Column("phone", "Phone", False, "10-digit mobile number. Shown only to their team and mentor.", "98765 43210"),
            DEPARTMENT_COLUMN,
            Column("year", "Admission year", True, "The year the student was admitted, e.g. 2024.", "2024"),
            Column("section", "Section", True, "Must already exist (import sections first).", "B"),
        ],
        ["One row per student. Re-importing a student (same roll number or email) updates them, never duplicates."],
        plan_students,
    ),
    "roles": Kind(
        "roles",
        "Roles",
        "Roles",
        [
            Column(
                "email", "Email", True, "The staff member's KIET email; they must already be imported as faculty.", "ravi.sharma@kiet.edu"
            ),
            Column(
                "role",
                "Role",
                True,
                "Super admin, Dean, Department admin, Project coordinator, Class coordinator or Judge.",
                "Project coordinator",
            ),
            Column("department", "Department code", False, "Every role except super admin.", "IT"),
            Column("year", "Admission year", False, "Class coordinators only: the section's batch.", "2024"),
            Column("section", "Section", False, "Class coordinators only.", "B"),
            Column("programme", "Programme", False, "Mini, Major, or blank for both.", "Major"),
        ],
        [
            "One row per role. A role someone already has is left as it is.",
            "Mentors, committee members and judges on a panel get their roles with their teams, committees and panels.",
        ],
        plan_roles,
    ),
}
