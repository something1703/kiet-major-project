"""People, roles and the activity log through the API, as each kind of staff sees them (Phase 1 steps 5, 6, 8)."""

from sqlalchemy import func, select

from app.models import AuditLog, RoleAssignment
from conftest import bearer


def ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


# ---------- Who sees whom ----------


def test_department_staff_see_only_their_department(client, make):
    mine, other = make.department(), make.department()
    admin = make.staff("dept_admin", mine)
    colleague, outsider = make.person("faculty", mine), make.person("faculty", other)
    visible = ids(client.get("/api/people", params={"limit": 100}, headers=bearer(admin)))
    assert str(colleague.id) in visible
    assert str(outsider.id) not in visible


def test_a_class_coordinator_sees_only_their_section(client, make):
    department = make.department()
    mine, other = make.section(department), make.section(department)
    coordinator = make.person("faculty", department)
    make.role(coordinator, "class_coordinator", "section", mine.id)
    in_section = make.person("student", department, mine)
    next_door = make.person("student", department, other)
    visible = ids(client.get("/api/people", params={"limit": 100}, headers=bearer(coordinator)))
    assert visible == {str(in_section.id)}
    assert str(next_door.id) not in visible


def test_super_admin_sees_everyone_and_filters_work(client, make):
    department = make.department()
    student = make.person("student", department, name="Unusualname Kapoor")
    admin = make.super_admin()
    found = ids(client.get("/api/people", params={"q": "unusualname", "department": department.id}, headers=bearer(admin)))
    assert found == {str(student.id)}


def test_students_cannot_list_people(client, make):
    student = make.person("student", make.department())
    response = client.get("/api/people", headers=bearer(student))
    assert response.status_code == 403
    assert response.json()["detail"] == "You don't have access to this."


def test_out_of_scope_person_is_refused(client, make):
    admin = make.staff("dept_admin", make.department())
    outsider = make.person("faculty", make.department())
    assert client.get(f"/api/people/{outsider.id}", headers=bearer(admin)).status_code == 403


# ---------- Contact details ----------


def test_contacts_are_shown_in_scope_and_each_view_is_logged_once_a_day(client, make, db):
    department = make.department()
    coordinator = make.staff("project_coordinator", department, "major")
    student = make.person("student", department)
    for _ in range(3):
        body = client.get(f"/api/people/{student.id}", headers=bearer(coordinator)).json()
        assert body["email"] == student.email
        assert body["phone"] == student.phone
    views = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action == "contact_viewed", AuditLog.entity_id == str(student.id), AuditLog.actor_id == coordinator.id)
    )
    assert views == 1


# ---------- Roles ----------


def assign(client, actor, person, role, scope_type, scope_id, programme=None):
    body = {"person_id": str(person.id), "role": role, "scope_type": scope_type, "scope_id": scope_id, "programme": programme}
    return client.post("/api/roles", json=body, headers=bearer(actor))


def test_a_department_admin_assigns_roles_in_their_department_and_it_is_logged(client, make, db):
    department = make.department()
    admin = make.staff("dept_admin", department)
    teacher = make.person("faculty", department)
    response = assign(client, admin, teacher, "project_coordinator", "department", str(department.id), "mini")
    assert response.status_code == 201, response.text
    assert response.json()["scope_label"] == department.code
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "roles.assign", AuditLog.entity_id == response.json()["id"]))
    assert entry.actor_id == admin.id
    assert entry.actor_role == "dept_admin"
    assert entry.department_id == department.id
    assert entry.after["role"] == "project_coordinator"
    # The same role again is a clear conflict, not a server error.
    again = assign(client, admin, teacher, "project_coordinator", "department", str(department.id), "mini")
    assert again.status_code == 409


def test_roles_outside_the_scope_or_above_the_actor_are_refused_and_logged(client, make, db):
    mine, other = make.department(), make.department()
    admin = make.staff("dept_admin", mine)
    teacher = make.person("faculty", mine)
    assert assign(client, admin, teacher, "mentor", "department", str(other.id)).status_code == 403
    assert assign(client, admin, teacher, "dean", "department", str(mine.id)).status_code == 403
    assert assign(client, admin, teacher, "super_admin", "university", None).status_code == 403
    denied = db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "denied", AuditLog.actor_id == admin.id))
    assert denied == 3


def test_a_class_coordinator_role_is_given_on_a_section(client, make):
    department = make.department()
    section = make.section(department)
    admin = make.staff("dept_admin", department)
    teacher = make.person("faculty", department)
    response = assign(client, admin, teacher, "class_coordinator", "section", str(section.id))
    assert response.status_code == 201, response.text
    assert response.json()["scope_label"].endswith(f"· {section.name}")


def test_students_cannot_hold_staff_roles(client, make):
    department = make.department()
    student = make.person("student", department)
    response = assign(client, make.super_admin(), student, "judge", "department", str(department.id))
    assert response.status_code == 422


def test_scopes_that_do_not_exist_are_refused(client, make):
    admin = make.super_admin()
    teacher = make.person("faculty")
    assert assign(client, admin, teacher, "dean", "department", "32000").status_code == 422
    assert assign(client, admin, teacher, "class_coordinator", "section", "not-a-uuid").status_code == 422


def test_revoking_needs_a_reason_keeps_the_row_and_is_logged(client, make, db):
    department = make.department()
    admin = make.staff("dept_admin", department)
    teacher = make.person("faculty", department)
    role_id = assign(client, admin, teacher, "judge", "department", str(department.id)).json()["id"]
    short = client.post(f"/api/roles/{role_id}/revoke", json={"reason": "no"}, headers=bearer(admin))
    assert short.status_code == 422
    response = client.post(f"/api/roles/{role_id}/revoke", json={"reason": "Not judging this semester."}, headers=bearer(admin))
    assert response.status_code == 200, response.text
    row = db.get(RoleAssignment, response.json()["id"])
    assert row.revoked_at is not None
    assert row.revoke_reason == "Not judging this semester."
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "roles.revoke", AuditLog.entity_id == role_id))
    assert entry.reason == "Not judging this semester."
    assert client.post(f"/api/roles/{role_id}/revoke", json={"reason": "Again, by mistake."}, headers=bearer(admin)).status_code == 404


def test_a_super_admin_cannot_remove_their_own_super_admin_role(client, make):
    admin = make.super_admin()
    own = make.session.scalar(select(RoleAssignment).where(RoleAssignment.person_id == admin.id))
    response = client.post(f"/api/roles/{own.id}/revoke", json={"reason": "Trying to leave the post."}, headers=bearer(admin))
    assert response.status_code == 422


# ---------- The activity log ----------


def test_department_staff_read_their_department_log_only(client, make):
    mine, other = make.department(), make.department()
    admin, other_admin = make.staff("dept_admin", mine), make.staff("dept_admin", other)
    assign(client, admin, make.person("faculty", mine), "judge", "department", str(mine.id))
    assign(client, other_admin, make.person("faculty", other), "judge", "department", str(other.id))
    entries = client.get("/api/log", params={"action": "roles", "limit": 200}, headers=bearer(admin)).json()["items"]
    departments = {entry["department_id"] for entry in entries}
    assert mine.id in departments
    assert other.id not in departments
    assert all(entry["ip"] is None for entry in entries)


def test_super_admins_read_everything_including_addresses(client, make):
    admin = make.super_admin()
    body = client.get("/api/log", params={"limit": 5}, headers=bearer(admin)).json()
    assert body["total"] > 0
    assert "ip" in body["items"][0]


def test_people_without_log_access_are_refused(client, make):
    department = make.department()
    coordinator = make.person("faculty", department)
    make.role(coordinator, "class_coordinator", "section", make.section(department).id)
    assert client.get("/api/log", headers=bearer(coordinator)).status_code == 403


# ---------- Departments and sections (for filters and role scopes) ----------


def test_staff_list_departments_and_sections_students_do_not(client, make):
    department = make.department()
    section = make.section(department, year=2025)
    teacher = make.person("faculty", department)
    codes = {row["code"] for row in client.get("/api/departments", headers=bearer(teacher)).json()}
    assert department.code in codes
    sections = client.get("/api/sections", params={"department": department.id}, headers=bearer(teacher)).json()
    assert sections == [
        {
            "id": str(section.id),
            "name": section.name,
            "batch": f"{department.code} 2025",
            "admission_year": 2025,
            "department_id": department.id,
            "label": f"{department.code} 2025 · {section.name}",
        }
    ]
    student = make.person("student", department, section)
    assert client.get("/api/departments", headers=bearer(student)).status_code == 403


def test_the_log_about_a_person_includes_their_role_changes(client, make):
    department = make.department()
    admin = make.staff("dept_admin", department)
    teacher = make.person("faculty", department)
    role_id = assign(client, admin, teacher, "judge", "department", str(department.id)).json()["id"]
    client.post(f"/api/roles/{role_id}/revoke", json={"reason": "Only for this test run."}, headers=bearer(admin))
    entries = client.get("/api/log", params={"person": str(teacher.id)}, headers=bearer(admin)).json()["items"]
    assert [entry["action"] for entry in entries] == ["roles.revoke", "roles.assign"]
