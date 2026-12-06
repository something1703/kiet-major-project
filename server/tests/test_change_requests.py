"""Change requests and penalties (Phase 2 step 7; Major §7.3)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Penalty, Team
from app.services.programmes import semester_of
from conftest import bearer
from test_teams import approved_entry, form, run_for

POLICY = {5: Decimal("5.00"), 6: Decimal("10.00"), 7: Decimal("15.00")}


def expected_penalty() -> Decimal | None:
    """The seeded rule for the 2023 batch's semester today (none outside Semesters 5-7)."""
    return POLICY.get(semester_of(2023, date.today()))


@pytest.fixture
def setup(client, make):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    dean = make.staff("dean", department)
    students = [make.person("student", department, section) for _ in range(5)]
    supervisor = make.person("faculty", department)
    team = form(client, coordinator, run, students[:3]).json()
    entry = approved_entry(make, department)
    client.post(
        f"/api/teams/{team['id']}/allocate",
        json={"bank_entry_id": str(entry.id), "supervisor_id": str(supervisor.id)},
        headers=bearer(coordinator),
    )
    return {
        "department": department,
        "run": run,
        "coordinator": coordinator,
        "dean": dean,
        "students": students,
        "supervisor": supervisor,
        "team": team,
    }


REASON = "The industry partner withdrew the dataset, so the original scope cannot be completed."


def raise_title(client, student, team, title="Crop disease detection on low-cost phones"):
    return client.post(
        f"/api/teams/{team['id']}/change-requests",
        json={"kind": "title", "payload": {"title": title}, "reason": REASON},
        headers=bearer(student),
    )


def test_the_four_step_chain_fixes_and_applies_the_penalty(client, setup, db):
    s = setup
    student, team = s["students"][0], s["team"]
    changes = client.get(f"/api/teams/{team['id']}/changes", headers=bearer(student)).json()
    assert changes["can_raise"]
    assert (
        Decimal(changes["penalty_preview"]["title"]["percent"]) if changes["penalty_preview"]["title"]["percent"] else None
    ) == expected_penalty()
    raised = raise_title(client, student, team)
    assert raised.status_code == 201, raised.text
    request = raised.json()
    assert [step["role"] for step in request["steps"]] == ["Supervisor", "Project coordinator or HOD", "Dean"]
    url = f"/api/change-requests/{request['id']}"
    # Out of turn: the coordinator cannot decide the supervisor's step.
    early = client.post(f"{url}/decide", json={"decision": "recommend"}, headers=bearer(s["coordinator"]))
    assert early.status_code == 403 and early.json()["code"] == "not_your_step"
    assert client.post(f"{url}/decide", json={"decision": "approve"}, headers=bearer(s["supervisor"])).status_code == 422
    assert client.post(f"{url}/decide", json={"decision": "recommend"}, headers=bearer(s["supervisor"])).status_code == 200
    assert (
        client.post(f"{url}/decide", json={"decision": "recommend", "remark": "Agreed."}, headers=bearer(s["coordinator"])).status_code
        == 200
    )
    waiting = client.get("/api/change-requests/waiting", headers=bearer(s["dean"])).json()
    assert [r["id"] for r in waiting] == [request["id"]] and waiting[0]["decisions"] == ["approve", "reject"]
    approved = client.post(f"{url}/decide", json={"decision": "approve"}, headers=bearer(s["dean"])).json()
    assert approved["status"] == "approved"
    assert (Decimal(approved["penalty_percent"]) if approved["penalty_percent"] else None) == expected_penalty()
    # Students cannot apply; the coordinator does.
    assert client.post(f"{url}/apply", headers=bearer(student)).status_code == 403
    applied = client.post(f"{url}/apply", headers=bearer(s["coordinator"]))
    assert applied.status_code == 200, applied.text
    db.expire_all()
    assert db.get(Team, team["id"]).title == "Crop disease detection on low-cost phones"
    penalties = db.scalars(select(Penalty).where(Penalty.team_id == team["id"])).all()
    assert [p.percent for p in penalties] == ([expected_penalty()] if expected_penalty() else [])
    bell = client.get("/api/notifications", headers=bearer(s["students"][1])).json()["items"]
    assert bell[0]["title"] == f"The approved change for {team['code']} is now in place"


def test_rejections_need_a_remark_and_one_open_request_per_kind(client, setup):
    s = setup
    team = s["team"]
    request = raise_title(client, s["students"][0], team).json()
    again = raise_title(client, s["students"][1], team, title="Another new title for the same team")
    assert again.status_code == 409
    url = f"/api/change-requests/{request['id']}/decide"
    assert client.post(url, json={"decision": "reject"}, headers=bearer(s["supervisor"])).status_code == 422
    rejected = client.post(url, json={"decision": "reject", "remark": "Finish the current scope first."}, headers=bearer(s["supervisor"]))
    assert rejected.json()["status"] == "rejected"
    assert raise_title(client, s["students"][1], team, title="Another new title for the same team").status_code == 201


def test_only_the_teams_students_raise_and_only_the_supervisor_recommends(client, make, setup):
    s = setup
    outsider = s["students"][4]
    assert raise_title(client, outsider, s["team"]).status_code == 404
    assert raise_title(client, s["coordinator"], s["team"]).status_code == 403
    co = make.person("faculty", s["department"])
    client.post(
        f"/api/teams/{s['team']['id']}/mentors", json={"person_id": str(co.id), "kind": "co_supervisor"}, headers=bearer(s["coordinator"])
    )
    request = raise_title(client, s["students"][0], s["team"]).json()
    refused = client.post(f"/api/change-requests/{request['id']}/decide", json={"decision": "recommend"}, headers=bearer(co))
    assert refused.status_code == 403


def test_the_final_approver_may_exempt_and_a_penalty_may_be_waived(client, setup, db):
    s = setup
    request = raise_title(client, s["students"][0], s["team"]).json()
    url = f"/api/change-requests/{request['id']}"
    client.post(f"{url}/decide", json={"decision": "recommend"}, headers=bearer(s["supervisor"]))
    assert client.post(f"{url}/decide", json={"decision": "recommend", "exempt": True}, headers=bearer(s["coordinator"])).status_code == 422
    client.post(f"{url}/decide", json={"decision": "recommend"}, headers=bearer(s["coordinator"]))
    exempted = client.post(
        f"{url}/decide",
        json={"decision": "approve", "exempt": True, "exemption_reason": "The partner's withdrawal was beyond their control."},
        headers=bearer(s["dean"]),
    ).json()
    assert exempted["exempted"] and exempted["penalty_percent"] is None
    client.post(f"{url}/apply", headers=bearer(s["coordinator"]))
    assert db.scalar(select(Penalty).where(Penalty.team_id == s["team"]["id"])) is None


def test_member_changes_swap_students(client, setup):
    s = setup
    team, students = s["team"], s["students"]
    leaving = students[2]
    body = {"kind": "members", "payload": {"remove": [str(leaving.id)], "add_rolls": [students[3].roll_no]}, "reason": REASON}
    request = client.post(f"/api/teams/{team['id']}/change-requests", json=body, headers=bearer(students[0])).json()
    assert request["payload"]["add_names"] == [students[3].name]
    url = f"/api/change-requests/{request['id']}"
    for decider, decision in ((s["supervisor"], "recommend"), (s["coordinator"], "recommend"), (s["dean"], "approve")):
        assert client.post(f"{url}/decide", json={"decision": decision}, headers=bearer(decider)).status_code == 200
    assert client.post(f"{url}/apply", headers=bearer(s["coordinator"])).status_code == 200
    members = {m["name"] for m in client.get(f"/api/teams/{team['id']}", headers=bearer(s["coordinator"])).json()["member_details"]}
    assert students[3].name in members and leaving.name not in members


def test_a_project_change_may_name_the_idea_by_its_code(client, make, setup):
    s = setup
    other = approved_entry(make, s["department"])
    body = {"kind": "project", "payload": {"bank_code": other.code.lower()}, "reason": REASON}
    raised = client.post(f"/api/teams/{s['team']['id']}/change-requests", json=body, headers=bearer(s["students"][0]))
    assert raised.status_code == 201, raised.text
    assert raised.json()["payload"]["code"] == other.code
