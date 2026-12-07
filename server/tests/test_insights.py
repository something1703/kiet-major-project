"""Insights (docs/plan/05 §"Insights"): chart numbers are counts of the records, scoped like the KPIs."""

from test_events import new_event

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
    assert len(board["activity"]) == 30 and sum(day["count"] for day in board["activity"]) > 0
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
