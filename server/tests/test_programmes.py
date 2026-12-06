"""Programme runs, penalty rules and committees (Phase 2 step 1)."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.models import AuditLog
from app.services.programmes import semester_of
from conftest import bearer


def test_semesters_follow_the_academic_year():
    assert semester_of(2024, date(2024, 8, 1)) == 1
    assert semester_of(2024, date(2025, 2, 1)) == 2
    assert semester_of(2023, date(2026, 9, 1)) == 7
    assert semester_of(2023, date(2027, 3, 1)) == 8


def test_runs_are_set_up_by_super_admins_and_changed_with_a_reason(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    admin = make.super_admin()
    dept_admin = make.staff("dept_admin", department)
    body = {
        "programme": "major",
        "batch_id": str(section.batch_id),
        "name": "Major Project 2026-27",
        "team_min": 3,
        "team_max": 4,
        "team_preferred": 4,
        "penalty_project_on": True,
        "penalty_members_on": False,
    }
    assert client.post("/api/programme-runs", json=body, headers=bearer(dept_admin)).status_code == 403
    created = client.post("/api/programme-runs", json=body, headers=bearer(admin))
    assert created.status_code == 201, created.text
    assert created.json()["department"] == department.code
    assert client.post("/api/programme-runs", json=body, headers=bearer(admin)).status_code == 409
    bad = client.post("/api/programme-runs", json={**body, "programme": "mini", "team_preferred": 5}, headers=bearer(admin))
    assert bad.status_code == 422
    run_id = created.json()["id"]
    assert client.patch(f"/api/programme-runs/{run_id}", json={"status": "active"}, headers=bearer(admin)).status_code == 422
    changed = client.patch(
        f"/api/programme-runs/{run_id}",
        json={"status": "active", "penalty_members_on": True, "reason": "C7 answered: members too."},
        headers=bearer(admin),
    )
    assert changed.status_code == 200, changed.text
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "programme_run.change", AuditLog.entity_id == run_id))
    assert entry.before == {"status": "planned", "penalty_members_on": False}
    listed = client.get("/api/programme-runs", params={"department": department.id}, headers=bearer(dept_admin)).json()
    assert [run["status"] for run in listed] == ["active"]


def test_penalty_rules_are_seeded_and_edited_with_a_reason(client, make):
    admin = make.super_admin()
    rules = client.get("/api/penalty-rules", headers=bearer(admin)).json()
    project = {rule["semester"]: Decimal(rule["percent"]) for rule in rules if rule["applies_to"] == "project"}
    assert project == {5: Decimal("5.00"), 6: Decimal("10.00"), 7: Decimal("15.00")}
    sem7 = next(rule for rule in rules if rule["applies_to"] == "members" and rule["semester"] == 7)
    teacher = make.person("faculty")
    assert (
        client.patch(
            f"/api/penalty-rules/{sem7['id']}", json={"percent": 12, "reason": "Academic Council minutes 14."}, headers=bearer(teacher)
        ).status_code
        == 403
    )
    changed = client.patch(
        f"/api/penalty-rules/{sem7['id']}", json={"percent": 12, "reason": "Academic Council minutes 14."}, headers=bearer(admin)
    )
    assert changed.status_code == 200
    restored = client.patch(
        f"/api/penalty-rules/{sem7['id']}", json={"percent": "15.00", "reason": "Back to the policy number."}, headers=bearer(admin)
    )
    assert Decimal(restored.json()["percent"]) == Decimal("15.00")


def test_committees_and_their_members(client, make):
    department = make.department()
    dean = make.staff("dean", department)
    coordinator = make.staff("project_coordinator", department)
    body = {"department_id": department.id, "programme": "mini", "kind": "steering", "domain": "AI", "name": f"AI {uuid.uuid4().hex[:5]}"}
    assert client.post("/api/committees", json=body, headers=bearer(coordinator)).status_code == 403
    assert client.post("/api/committees", json={**body, "programme": "major"}, headers=bearer(dean)).status_code == 422
    created = client.post("/api/committees", json=body, headers=bearer(dean))
    assert created.status_code == 201, created.text
    committee_id = created.json()["id"]
    member = make.person("faculty", department)
    given = client.post(
        "/api/roles",
        json={"person_id": str(member.id), "role": "committee_member", "scope_type": "committee", "scope_id": committee_id},
        headers=bearer(dean),
    )
    assert given.status_code == 201, given.text
    shown = client.get(f"/api/committees/{committee_id}", headers=bearer(coordinator)).json()
    assert [m["name"] for m in shown["members"]] == [member.name]
    renamed = client.patch(
        f"/api/committees/{committee_id}", json={"domain": "Machine learning", "reason": "Domain renamed by HOD."}, headers=bearer(dean)
    )
    assert renamed.json()["domain"] == "Machine learning"
    other = make.staff("dean", make.department())
    assert (
        client.patch(
            f"/api/committees/{committee_id}", json={"domain": "X", "reason": "Not my department."}, headers=bearer(other)
        ).status_code
        == 403
    )
