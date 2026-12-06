"""KPI dashboards (Phase 5 step 1): numbers match the records, drill-downs list the teams, scope is enforced."""

from app.services import kpis
from conftest import bearer
from test_mentoring import build_team
from test_teams import form


def test_kpis_count_teams_and_drill_down(client, make, db):
    setup = build_team(client, make)
    department = setup["department"]
    unallocated = form(
        client, setup["coordinator"], setup["run"], [make.person("student", department, make.section(department, year=2023))]
    ).json()
    dept_admin = make.staff("dept_admin", department)
    board = client.get("/api/kpis", params={"department": department.id}, headers=bearer(dept_admin)).json()
    tiles = {t["key"]: t for t in board["tiles"]}
    assert (tiles["approved_bank"]["numerator"], tiles["approved_bank"]["denominator"]) == (1, 2)
    assert tiles["approved_bank"]["status"] == "below"
    assert tiles["repeated"]["status"] == "met"
    assert tiles["progress"]["numerator"] == 0
    behind = client.get("/api/kpis/approved_bank/teams", params={"department": department.id}, headers=bearer(dept_admin)).json()
    assert [t["code"] for t in behind] == [unallocated["code"]]
    assert board["counts"]["students"] == 4
    # Another department's admin, and students, see nothing; only super admins see the University.
    other = make.staff("dept_admin", make.department())
    assert client.get("/api/kpis", params={"department": department.id}, headers=bearer(other)).status_code == 403
    assert client.get("/api/kpis", headers=bearer(dept_admin)).status_code == 403
    assert client.get("/api/kpis", headers=bearer(make.super_admin())).status_code == 200
    kpis.snapshot(db, {})
    db.commit()
    again = client.get("/api/kpis", params={"department": department.id}, headers=bearer(dept_admin)).json()
    assert {t["key"]: len(t["trend"]) for t in again["tiles"]}["approved_bank"] == 1
