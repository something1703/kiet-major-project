"""Teams import (Phase 2 steps 4-5): forming, allocating and assigning from one sheet, re-import and undo."""

import uuid

from sqlalchemy import select

from app.models import RoleAssignment, Team
from conftest import bearer
from test_imports import commit, preview
from test_teams import approved_entry, run_for


def test_teams_are_formed_allocated_and_undone_from_a_sheet(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(5)]
    entry = approved_entry(make, department)
    supervisor = make.person("faculty", department)
    rolls = [student.roll_no for student in students]
    rows = [
        [department.code, "Major", "2023", f"{rolls[0]}, {rolls[1]}", rolls[1], entry.code, str(supervisor.email), "", ""],
        [department.code, "Major", "2023", f"{rolls[2]}, {rolls[3]}", "", "", "", "", ""],
        [department.code, "Major", "2023", f"{rolls[3]}, {rolls[4]}", "", "", "", "", ""],  # roll 3 twice
        [department.code, "Major", "2023", "NOSUCHROLL", "", "", "", "", ""],
    ]
    batch = preview(client, coordinator, "teams", rows)
    assert {(p["row"], p["column"]) for p in batch["problems"]} == {(4, "rolls"), (5, "rolls")}
    saved = commit(client, coordinator, preview(client, coordinator, "teams", rows[:2]))
    teams = list(db.scalars(select(Team).where(Team.department_id == department.id).order_by(Team.code)))
    assert [team.status for team in teams] == ["active", "forming"]
    assert teams[0].bank_entry_id == entry.id
    detail = client.get(f"/api/teams/{teams[0].id}", headers=bearer(coordinator)).json()
    assert [m["name"] for m in detail["member_details"] if m["role"] == "leader"] == [students[1].name]
    assert [m["name"] for m in detail["mentor_details"]] == [supervisor.name]
    assert preview(client, coordinator, "teams", rows[:2])["counts"] == {"create": 0, "update": 0, "unchanged": 2}
    undone = client.post(f"/api/imports/{saved['id']}/undo", headers=bearer(coordinator))
    assert undone.status_code == 200, undone.text
    db.expire_all()
    assert db.scalar(select(Team).where(Team.department_id == department.id)) is None
    assert db.scalar(select(RoleAssignment).where(RoleAssignment.person_id == supervisor.id)) is None


def test_undo_is_refused_once_a_team_changed(client, make):
    department = make.department()
    section = make.section(department, year=2023)
    run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(3)]
    saved = commit(
        client,
        coordinator,
        preview(
            client,
            coordinator,
            "teams",
            [[department.code, "Major", "2023", f"{students[0].roll_no}, {students[1].roll_no}", "", "", "", "", ""]],
        ),
    )
    team = client.get("/api/teams", params={"department": department.id}, headers=bearer(coordinator)).json()["items"][0]
    client.post(
        f"/api/teams/{team['id']}/members",
        json={"person_id": str(students[2].id), "reason": "Joined after the import."},
        headers=bearer(coordinator),
    )
    refused = client.post(f"/api/imports/{saved['id']}/undo", headers=bearer(coordinator))
    assert refused.status_code == 409
    assert uuid.UUID(team["id"])
