"""Imports end to end (Phase 1 step 7 and its acceptance line): the real template is downloaded, filled in and uploaded."""

import io
import time
import uuid

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from app.models import AuditLog, Person, RoleAssignment, Section
from conftest import bearer


def filled_template(client, actor, kind: str, rows: list[list[object]]) -> bytes:
    response = client.get(f"/api/imports/{kind}/template", headers=bearer(actor))
    assert response.status_code == 200, response.text
    workbook = load_workbook(io.BytesIO(response.content))
    sheet = workbook.worksheets[1]
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def upload(client, actor, kind: str, data: bytes, name: str = "people.xlsx"):
    return client.post(
        f"/api/imports/{kind}/preview",
        files={"file": (name, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=bearer(actor),
    )


def preview(client, actor, kind: str, rows: list[list[object]]) -> dict:
    response = upload(client, actor, kind, filled_template(client, actor, kind, rows))
    assert response.status_code == 201, response.text
    return response.json()


def commit(client, actor, batch: dict) -> dict:
    response = client.post(f"/api/imports/{batch['id']}/commit", headers=bearer(actor))
    assert response.status_code == 200, response.text
    return response.json()


def unique() -> str:
    return uuid.uuid4().hex[:8].upper()


@pytest.fixture
def school(make):
    """A department with one section, and its department admin."""
    department = make.department()
    section = make.section(department, year=2024)
    admin = make.staff("dept_admin", department)
    return department, section, admin


def student_row(department_row, section_row, roll=None, **overrides) -> list[object]:
    """A row of the students template; keyword arguments replace single cells (e.g. section="Z")."""
    roll = roll or f"24{unique()}"
    values = {
        "roll": roll,
        "name": "ADITI SHARMA",
        "email": f"s{roll.lower()}@kiet.edu",
        "phone": "098765-43210",
        "department": department_row.code,
        "year": 2024,
        "section": section_row.name,
    } | overrides
    return list(values.values())


# ---------- Templates ----------


def test_the_template_explains_itself_and_has_only_headers(client, school):
    _, _, admin = school
    response = client.get("/api/imports/students/template", headers=bearer(admin))
    assert response.headers["content-disposition"].endswith('kiet-projects-students-template.xlsx"')
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == ["Instructions", "Students"]
    data = workbook["Students"]
    assert [cell.value for cell in data[1]] == ["Roll number", "Name", "Email", "Phone", "Department code", "Admission year", "Section"]
    assert data.max_row == 1
    guide = " ".join(str(cell.value) for row in workbook["Instructions"].iter_rows() for cell in row if cell.value)
    assert "never duplicates" in guide


def test_students_cannot_import(client, make):
    student = make.person("student", make.department())
    assert client.get("/api/imports/students/template", headers=bearer(student)).status_code == 403


# ---------- Students: preview, commit, re-import, undo ----------


def test_a_student_import_previews_then_commits_with_normalised_values(client, school, db):
    department, section, admin = school
    batch = preview(client, admin, "students", [student_row(department, section), student_row(department, section)])
    assert batch["status"] == "previewed"
    assert batch["counts"] == {"create": 2, "update": 0, "unchanged": 0}
    assert batch["problems"] == []
    # Nothing is saved by a preview.
    roll = None
    for sample in batch["sample"]:
        roll = sample["label"].split("(")[1].rstrip(")")
        assert db.scalar(select(Person).where(Person.roll_no == roll)) is None

    saved = commit(client, admin, batch)
    assert saved["status"] == "committed"
    person = db.scalar(select(Person).where(Person.roll_no == roll))
    assert person.name == "Aditi Sharma"  # typed in capitals
    assert person.phone == "+919876543210"  # "098765-43210"
    assert person.section_id == section.id
    assert person.kind == "student"
    entries = db.scalars(
        select(AuditLog.action).where(AuditLog.action.startswith("import."), AuditLog.entity_id.in_([batch["id"], str(person.id)]))
    )
    assert set(entries) >= {"import.commit", "import.person.create"}


def test_re_importing_updates_never_duplicates_and_undo_restores(client, school, db):
    department, section, admin = school
    rows = [student_row(department, section) for _ in range(3)]
    commit(client, admin, preview(client, admin, "students", rows))
    rows[0][3] = "9123456789"  # a new phone for the first student
    again = preview(client, admin, "students", rows)
    assert again["counts"] == {"create": 0, "update": 1, "unchanged": 2}
    update = next(sample for sample in again["sample"] if sample["action"] == "update")
    assert update["shown"] == {"Phone": ["+919876543210", "+919123456789"]}
    commit(client, admin, again)
    rolls = [row[0] for row in rows]
    assert db.scalar(select(func.count()).select_from(Person).where(Person.roll_no.in_(rolls))) == 3

    response = client.post(f"/api/imports/{again['id']}/undo", headers=bearer(admin))
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "undone"
    assert db.scalar(select(Person.phone).where(Person.roll_no == rolls[0])) == "+919876543210"
    assert client.post(f"/api/imports/{again['id']}/undo", headers=bearer(admin)).status_code == 409


def test_undo_removes_the_people_an_import_added(client, school, db):
    department, section, admin = school
    batch = commit(client, admin, preview(client, admin, "students", [student_row(department, section)]))
    roll = batch["sample"][0]["label"].split("(")[1].rstrip(")")
    assert client.post(f"/api/imports/{batch['id']}/undo", headers=bearer(admin)).status_code == 200
    assert db.scalar(select(Person).where(Person.roll_no == roll)) is None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "import.undo", AuditLog.entity_id == batch["id"])) is not None


def test_undo_is_refused_once_someone_has_used_the_portal(client, school, make):
    department, section, admin = school
    batch = commit(client, admin, preview(client, admin, "students", [student_row(department, section)]))
    roll = batch["sample"][0]["label"].split("(")[1].rstrip(")")
    person = make.session.scalar(select(Person).where(Person.roll_no == roll))
    assert client.get("/api/me", headers=bearer(person)).status_code == 200
    assert client.post("/api/me/consent", headers=bearer(person), json={"version": "draft-1"}).status_code == 204
    response = client.post(f"/api/imports/{batch['id']}/undo", headers=bearer(admin))
    assert response.status_code == 409
    assert "already used the portal" in response.json()["detail"]


# ---------- Problems ----------


def test_every_bad_cell_is_reported_with_its_row(client, school):
    department, section, admin = school
    good = student_row(department, section)
    rows = [
        good,
        student_row(department, section, email="someone@gmail.com"),
        student_row(department, section, phone="12345"),
        student_row(department, section, roll=good[0]),
        student_row(department, section, section="Z"),
        student_row(department, section, year="next year"),
    ]
    batch = preview(client, admin, "students", rows)
    problems = {(problem["row"], problem["column"]) for problem in batch["problems"]}
    assert problems == {(3, "email"), (4, "phone"), (5, "roll_no"), (6, "section"), (7, "year")}
    assert batch["counts"]["create"] == 1
    messages = " ".join(problem["message"] for problem in batch["problems"])
    assert "ending in @kiet.edu" in messages
    assert "already in row 2" in messages
    assert "Import sections first" in messages
    refused = client.post(f"/api/imports/{batch['id']}/commit", headers=bearer(admin))
    assert refused.status_code == 422
    assert refused.json()["code"] == "has_problems"


def test_department_admins_import_only_into_their_department(client, school, make):
    _, _, admin = school
    other = make.department()
    other_section = make.section(other)
    batch = preview(client, admin, "students", [student_row(other, other_section)])
    assert batch["problems"][0]["message"].startswith("You can only import people for your own department")


def test_a_file_that_is_not_a_workbook_or_lacks_columns_is_refused(client, school):
    _, _, admin = school
    not_excel = upload(client, admin, "students", b"roll,name\n1,A\n", "people.csv").json()
    assert not_excel["status"] == "failed"
    assert "isn't an Excel workbook" in not_excel["file_problems"][0]
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.active.append(["Roll number", "Name"])
    workbook.active.append(["1", "A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    missing = upload(client, admin, "students", buffer.getvalue()).json()
    assert "Email" in missing["file_problems"][0]


def test_a_preview_that_went_stale_is_not_applied(client, school, make):
    department, section, admin = school
    row = student_row(department, section)
    batch = preview(client, admin, "students", [row])
    # Meanwhile someone else adds a different person with the same email.
    make.person("student", department, section, email=row[2])
    response = client.post(f"/api/imports/{batch['id']}/commit", headers=bearer(admin))
    assert response.status_code == 409
    assert response.json()["code"] == "stale_preview"


# ---------- Other kinds ----------


def test_sections_departments_faculty_and_roles(client, make, db):
    admin = make.super_admin()
    code = f"Q{unique()[:6]}"
    commit(client, admin, preview(client, admin, "departments", [[code, "Quantum Engineering"]]))
    sections = preview(client, admin, "sections", [[code, 2025, "A"], [code, 2025, "B"]])
    assert sections["counts"]["create"] == 2
    commit(client, admin, sections)
    assert preview(client, admin, "sections", [[code, 2025, "A"]])["counts"] == {"create": 0, "update": 0, "unchanged": 1}

    email = f"f{unique().lower()}@kiet.edu"
    commit(client, admin, preview(client, admin, "faculty", [[f"E{unique()}", "Dr. Meera Rao", email, "", code]]))
    roles = preview(
        client,
        admin,
        "roles",
        [[email, "Project coordinator", code, None, None, "Major"], [email, "Class coordinator", code, 2025, "B", None]],
    )
    assert roles["problems"] == []
    commit(client, admin, roles)
    person_id = db.scalar(select(Person.id).where(Person.email == email))
    held = set(db.scalars(select(RoleAssignment.role).where(RoleAssignment.person_id == person_id, RoleAssignment.revoked_at.is_(None))))
    assert held == {"project_coordinator", "class_coordinator"}
    section_b = db.scalar(
        select(Section).where(Section.name == "B", Section.batch_id.in_(select(Section.batch_id).where(Section.name == "A")))
    )
    assert section_b is not None


def test_only_super_admins_import_departments_and_roles_follow_the_matrix(client, school, make):
    department, _, admin = school
    refused = preview(client, admin, "departments", [["NEW", "New department"]])
    assert refused["file_problems"] == ["Only a super admin can import departments."]
    teacher = make.person("faculty", department)
    roles = preview(client, admin, "roles", [[teacher.email, "Dean", department.code, None, None, None]])
    assert roles["problems"][0]["message"] == "You can't give this role there."


# ---------- Acceptance: 3,000 students ----------


def test_three_thousand_students_preview_in_under_ten_seconds_commit_reimport_and_undo(client, school, db):
    department, section, admin = school
    rows = [student_row(department, section) for _ in range(3000)]
    data = filled_template(client, admin, "students", rows)
    started = time.perf_counter()
    response = upload(client, admin, "students", data)
    elapsed = time.perf_counter() - started
    assert response.status_code == 201, response.text
    assert response.json()["counts"]["create"] == 3000
    assert elapsed < 10, f"preview took {elapsed:.1f} s"

    commit(client, admin, response.json())
    rolls = [row[0] for row in rows]
    assert db.scalar(select(func.count()).select_from(Person).where(Person.roll_no.in_(rolls))) == 3000
    again = upload(client, admin, "students", data).json()
    assert again["counts"] == {"create": 0, "update": 0, "unchanged": 3000}
    assert client.post(f"/api/imports/{response.json()['id']}/undo", headers=bearer(admin)).status_code == 200
    assert db.scalar(select(func.count()).select_from(Person).where(Person.roll_no.in_(rolls))) == 0
