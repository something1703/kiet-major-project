"""Insights (docs/plan/05 §"Insights"): chart numbers are counts of the records, scoped like the KPIs."""

from decimal import Decimal

from sqlalchemy import func, select
from test_assessment import day, mark_all, remark  # noqa: F401  (day is a fixture)
from test_events import new_event

from app.models import Person
from conftest import bearer
from test_mentoring import build_team
from test_teams import form


def test_insights_count_the_records_in_scope(client, make):
    setup = build_team(client, make)
    department = setup["department"]
    form(client, setup["coordinator"], setup["run"], [make.person("student", department, make.section(department, year=2023))])
    event = new_event(client, setup["coordinator"], department).json()
    assert client.post(f"/api/events/{event['id']}/publish", headers=bearer(setup["coordinator"])).status_code == 200
    admin = make.staff("dept_admin", department)

    board = client.get("/api/insights", params={"department": department.id}, headers=bearer(admin)).json()
    head = board["headline"]
    # Five students: three in the allocated team, one in the new team, one in none.
    assert (head["students"], head["in_team"], head["live_teams"]) == (5, 4, 2)
    assert (head["mentors"], head["without_supervisor"], head["upcoming_events"]) == (1, 1, 1)
    assert sum(row["in_team"] for row in board["placement"]) == 4
    [major] = board["teams_by_status"]
    assert major["label"] == "Major Project" and major["forming"] + major["active"] == 2
    assert {row["status"]: row["count"] for row in board["bank"]}["approved"] == 1
    assert {row["teams"]: row["mentors"] for row in board["mentor_load"]}["1"] == 1
    assert sum(row["count"] for row in board["proposals"]) == 2
    assert sum(row["events"] for row in board["events"]) == 1
    assert len(board["activity"]) == 30 and sum(entry["count"] for entry in board["activity"]) > 0
    assert board["kpis"] is None

    # Only the super admin sees the University, with a row per department and the KPI comparison.
    assert client.get("/api/insights", headers=bearer(admin)).status_code == 403
    university = client.get("/api/insights", headers=bearer(make.super_admin())).json()
    assert department.code in {row["label"] for row in university["teams_by_status"]}
    assert department.code in {row["department"] for row in university["kpis"]}
    # Another department's admin and students see nothing.
    other = make.staff("dept_admin", make.department())
    assert client.get("/api/insights", params={"department": department.id}, headers=bearer(other)).status_code == 403
    assert client.get("/api/insights", params={"department": department.id}, headers=bearer(setup["students"][0])).status_code == 403


def test_the_overview_counts_people_and_marking_in_scope(client, day, make, db):  # noqa: F811
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    department, dept_admin = day["department"], day["dept_admin"]
    assert client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(dept_admin)).status_code == 200
    judge = day["judges"][0]
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    sheet = client.get(sheet_url, headers=bearer(judge)).json()
    mark_all(client, judge, day, sheet, lambda c: Decimal(c["max_marks"]) - 1)
    remark(client, judge, day, sheet["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200

    view = client.get("/api/insights/overview", params={"department": department.id}, headers=bearer(dept_admin)).json()
    people = view["people"]
    students = db.scalar(select(func.count()).select_from(Person).where(Person.department_id == department.id, Person.kind == "student"))
    assert people["students"] == students >= 3 and people["faculty"] >= 4
    roles = {row["role"]: row["people"] for row in people["roles"]}
    assert roles["judge"] == 2 and roles["dept_admin"] == 1 and people["by_department"] == []
    assert view["structure"]["departments"] == 1 and view["structure"]["runs"] == 1
    major = next(row for row in view["programmes"] if row["programme"] == "major")
    assert major["forming"] + major["active"] == 1
    # The open phase: one team, marked and with a submitted sheet; counts only, never a mark.
    [phase] = view["assessment"]
    assert (phase["state"], phase["teams"], phase["marks_started"], phase["sheet_submitted"]) == ("open", 1, 1, 1)
    assert (
        phase["panels"] == 1
        and phase["judges"] == 2
        and phase["marks"] == len(sheet["students"]) * sum(len(c["criteria"]) for c in sheet["components"])
    )
    assert "value" not in phase and "total" not in phase
    assert view["registration"]["pending_accounts"] == 0 and "recent" not in view
    # One working team: its project came from the bank (build_team allocates an approved idea).
    assert view["projects"] == {"from_bank": 1, "own_title": 0, "untitled": 0}
    assert {row["status"]: row["count"] for row in view["bank"]}["approved"] >= 1 and view["bank"][0]["status"] == "draft"

    # Scoped like Insights: the University for the super admin only; nothing for students or other departments.
    assert client.get("/api/insights/overview", headers=bearer(dept_admin)).status_code == 403
    university = client.get("/api/insights/overview", headers=bearer(day["admin"])).json()
    assert department.code in {row["label"] for row in university["people"]["by_department"]}
    assert phase_id in {row["id"] for row in university["assessment"]}
    other = make.staff("dept_admin", make.department())
    assert client.get("/api/insights/overview", params={"department": department.id}, headers=bearer(other)).status_code == 403
    student = day["students"][0]
    assert client.get("/api/insights/overview", params={"department": department.id}, headers=bearer(student)).status_code == 403
