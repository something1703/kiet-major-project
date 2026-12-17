"""An assessment day end to end (Phase 4): rubric, panel, marking, submit, revise with a reason, close, publish."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditLog, Job, Mark, MarkRevision, Notification
from conftest import bearer
from test_mentoring import build_team


@pytest.fixture
def day(client, make):
    setup = build_team(client, make)
    admin = make.super_admin()
    dept_admin = make.staff("dept_admin", setup["department"])
    run_id = str(setup["run"].id)
    phase = client.post(f"/api/programme-runs/{run_id}/phases", json={"code": "major_s5"}, headers=bearer(admin)).json()
    plan = client.post(f"/api/phases/{phase['id']}/rubric", headers=bearer(admin)).json()
    judges = [make.person("faculty", setup["department"]) for _ in range(2)]
    plan = client.post(f"/api/phases/{phase['id']}/panels", json={"name": "Panel A"}, headers=bearer(setup["coordinator"])).json()
    panel_id = plan["panels"][0]["id"]
    for judge in judges:
        client.post(f"/api/panels/{panel_id}/judges", json={"person_id": str(judge.id)}, headers=bearer(setup["coordinator"]))
    client.put(f"/api/panels/{panel_id}/slots", json={"slots": [{"team_id": setup["team"]["id"]}]}, headers=bearer(setup["coordinator"]))
    return {**setup, "admin": admin, "dept_admin": dept_admin, "phase": phase, "panel_id": panel_id, "judges": judges, "plan": plan}


def mark_all(client, person, day, sheet, value_for):
    for component in sheet["components"]:
        for criterion in component["criteria"]:
            for student in sheet["students"]:
                # Absent students are their guide's to mark, and a part marked only for them is not for present students.
                if (student["attendance"] in ("absent", "leave")) != bool(component.get("absent_only")):
                    continue
                body = {
                    "phase_id": day["phase"]["id"],
                    "team_id": day["team"]["id"],
                    "criterion_id": criterion["id"],
                    "student_id": student["id"],
                    "value": str(value_for(criterion)),
                }
                assert client.put("/api/marks", json=body, headers=bearer(person)).status_code == 200


def own_parts(sheet):
    """The sheet with only the reader's own parts (not those they mark only for absent students, as their guide)."""
    return {**sheet, "components": [c for c in sheet["components"] if not c.get("absent_only")]}


def team_row(client, person, day):
    progress = client.get(f"/api/phases/{day['phase']['id']}/progress", headers=bearer(person)).json()
    return next(t for t in progress["teams"] if t["team_id"] == day["team"]["id"])


def remark(client, person, day, component_id, text_="Clear problem, weak literature."):
    body = {"phase_id": day["phase"]["id"], "team_id": day["team"]["id"], "component_id": component_id, "remark": text_}
    assert client.put("/api/remarks", json=body, headers=bearer(person)).status_code == 204


def test_a_full_assessment_day(client, day, db):
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    # Nothing can be marked before the phase opens.
    judge = day["judges"][0]
    sheet = client.get(sheet_url, headers=bearer(judge)).json()
    assert [c["name"] for c in sheet["components"]] == ["Presentation"]
    first = sheet["components"][0]["criteria"][0]
    early = client.put(
        "/api/marks",
        json={
            "phase_id": phase_id,
            "team_id": team_id,
            "criterion_id": first["id"],
            "student_id": sheet["students"][0]["id"],
            "value": "5",
        },
        headers=bearer(judge),
    )
    assert early.json()["code"] == "phase_not_open"
    assert client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"])).status_code == 200
    # One student is absent: no marks for them, never a zero.
    absent = sheet["students"][2]
    client.put(
        "/api/attendance",
        json={"phase_id": phase_id, "team_id": team_id, "student_id": absent["id"], "status": "absent"},
        headers=bearer(judge),
    )
    sheet = client.get(sheet_url, headers=bearer(judge)).json()
    assert (
        client.put(
            "/api/marks",
            json={"phase_id": phase_id, "team_id": team_id, "criterion_id": first["id"], "student_id": absent["id"], "value": "3"},
            headers=bearer(judge),
        ).json()["code"]
        == "absent"
    )
    too_high = client.put(
        "/api/marks",
        json={
            "phase_id": phase_id,
            "team_id": team_id,
            "criterion_id": first["id"],
            "student_id": sheet["students"][0]["id"],
            "value": "11",
        },
        headers=bearer(judge),
    )
    assert too_high.status_code == 422
    mark_all(client, judge, day, sheet, lambda c: Decimal(c["max_marks"]) - 1)
    submit = f"/api/phases/{phase_id}/teams/{team_id}/submit"
    assert client.post(submit, json={}, headers=bearer(judge)).json()["code"] == "remark_required"
    remark(client, judge, day, sheet["components"][0]["id"])
    assert client.post(submit, json={}, headers=bearer(judge)).status_code == 200
    # After submitting, a change needs a reason and is kept as a revision.
    body = {"phase_id": phase_id, "team_id": team_id, "criterion_id": first["id"], "student_id": sheet["students"][0]["id"], "value": "6"}
    assert client.put("/api/marks", json=body, headers=bearer(judge)).json()["code"] == "reason_required"
    assert client.put("/api/marks", json={**body, "reason": "Misread the slide on methodology."}, headers=bearer(judge)).status_code == 200
    assert db.scalar(select(MarkRevision.reason).order_by(MarkRevision.changed_at.desc())) == "Misread the slide on methodology."
    # Until the second judge and the supervisor mark, results await marks.
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()
    assert not any(r["complete"] for r in live) and all(r["total"] is None for r in live)
    other = day["judges"][1]
    mark_all(client, other, day, client.get(sheet_url, headers=bearer(other)).json(), lambda c: Decimal(c["max_marks"]) - 2)
    supervisor_sheet = client.get(sheet_url, headers=bearer(day["supervisor"])).json()
    # The guide marks the supervisor part, and every part for the absent student only.
    assert [(c["name"], c["absent_only"]) for c in supervisor_sheet["components"]] == [("Presentation", True), ("Supervisor", False)]
    mark_all(client, day["supervisor"], day, supervisor_sheet, lambda c: c["max_marks"])
    live = {r["name"]: r for r in client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()}
    present = live[sheet["students"][1]["name"]]
    # Semester 5 (version 2): two judges (9 and 8 of 10) average 8.5 on each of 4 criteria; the guide's full 10.
    assert present["complete"] and Decimal(present["total"]) == Decimal("8.5") * 4 + 10
    assert live[absent["name"]]["absent"] and live[absent["name"]]["total"] is None
    assert not live[absent["name"]]["complete"]
    # Students see nothing until publishing.
    student = day["students"][0]
    assert client.get("/api/me/results", headers=bearer(student)).json()["phases"] == []
    assert client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(student)).status_code == 403
    client.post(f"/api/phases/{phase_id}/state", json={"action": "close"}, headers=bearer(day["dept_admin"]))
    assert (
        client.post(f"/api/phases/{phase_id}/publish", json={"confirm": "wrong"}, headers=bearer(day["admin"])).json()["code"] == "confirm"
    )
    published = client.post(f"/api/phases/{phase_id}/publish", json={"confirm": day["phase"]["name"]}, headers=bearer(day["admin"])).json()
    assert published == {"students": 3, "awaiting_marks": 1}
    marked = next(p for p in day["students"] if str(p.id) == sheet["students"][1]["id"])
    mine = client.get("/api/me/results", headers=bearer(marked)).json()
    phases = mine["phases"]
    # Students see their remarks only: no mark, total or Phase I sum anywhere in what they get (11 Dec 2026).
    assert len(phases) == 1 and phases[0]["parts"][0]["remarks"][0]["remark"] == "Clear problem, weak literature."
    assert "totals" not in mine and not {"total", "breakdown", "complete"} & set(phases[0])
    # No number of any kind: ids and times are text, and no key names a mark.
    assert not any(key in str(mine) for key in ("'score'", "'max_marks'", "'total'", "'marks'", "'given'"))


def test_a_judge_who_guides_the_team_gives_judge_and_guide_marks_separately(client, day):
    """11 Dec 2026: a judge who also guides the team marks it as a judge (and counts as one) and, apart, as its guide.
    Their guide marks alone do not finish the judging."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide = day["supervisor"]
    client.post(f"/api/panels/{day['panel_id']}/judges", json={"person_id": str(guide.id)}, headers=bearer(day["coordinator"]))
    plan = client.get(f"/api/phases/{phase_id}/plan", headers=bearer(day["coordinator"])).json()
    assert not any("mentors" in conflict for conflict in plan["conflicts"])
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    sheet = client.get(sheet_url, headers=bearer(guide)).json()
    assert [(c["name"], c["absent_only"]) for c in sheet["components"]] == [("Presentation", False), ("Supervisor", False)]

    # The other judges mark everything; the guide gives only the supervisor part and submits.
    for judge in day["judges"]:
        own = client.get(sheet_url, headers=bearer(judge)).json()
        mark_all(client, judge, day, own, lambda c: Decimal(c["max_marks"]) - 1)
        remark(client, judge, day, own["components"][0]["id"])
        assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200
    supervisor_part = {**sheet, "components": [c for c in sheet["components"] if c["assessor_kind"] == "supervisor"]}
    mark_all(client, guide, day, supervisor_part, lambda c: c["max_marks"])
    for component in sheet["components"]:
        remark(client, guide, day, component["id"])
    # Submitting needs the judge marks too: they are the guide's as a judge.
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide)).json()["code"] == "incomplete"
    progress = client.get(f"/api/phases/{phase_id}/progress", headers=bearer(day["coordinator"])).json()
    (row,) = [t for t in progress["teams"] if t["team_id"] == team_id]
    assert row["state"] == "partial" and row["waiting_for"] == [guide.name]
    # Their guide part is in, apart from the judging still to do.
    assert row["guide_state"] == "marking"
    (panel,) = [p for p in client.get("/api/judge/panels", headers=bearer(guide)).json() if p["phase_id"] == phase_id]
    (team,) = panel["teams"]
    assert team["guides"] and not team["submitted"]

    # Now the judge marks: judging is complete, with the guide counted as a judge.
    panel_part = {**sheet, "components": [c for c in sheet["components"] if c["assessor_kind"] != "supervisor"]}
    mark_all(client, guide, day, panel_part, lambda c: Decimal(c["max_marks"]) - 2)
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide)).status_code == 200
    row = team_row(client, day["coordinator"], day)
    assert row["state"] == "complete" and row["waiting_for"] == [] and row["guide_state"] == "submitted"
    assert guide.name in row["submitted_by"]
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()
    presentation = live[0]["components"][0]["criteria"][0]
    assert presentation["required"] == 3 and presentation["given"] == 3


def test_a_guide_marks_their_absent_students_and_judging_completes_without_them(client, day, db):
    """11 Dec 2026: judges do not mark a student absent at the review; their guide gives all of that student's marks.
    Judging is complete once every present student is marked; the absent student is counted apart."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide, students = day["supervisor"], day["students"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(students[0].id), "status": "absent"}
    assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    for judge in day["judges"]:
        own = client.get(sheet_url, headers=bearer(judge)).json()
        assert not own["you_guide"]
        mark_all(client, judge, day, own, lambda c: Decimal(c["max_marks"]) - 1)
        remark(client, judge, day, own["components"][0]["id"])
        assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200
    # A judge cannot mark the absent student.
    criterion = own["components"][0]["criteria"][0]["id"]
    cell = {"phase_id": phase_id, "team_id": team_id, "criterion_id": criterion, "student_id": str(students[0].id), "value": "3"}
    refused = client.put("/api/marks", json=cell, headers=bearer(day["judges"][0]))
    assert refused.status_code == 409 and "guide" in refused.json()["detail"]

    # The guide gives their supervisor marks and submits; judging is complete with one student absent, awaiting the guide.
    sheet = client.get(sheet_url, headers=bearer(guide)).json()
    assert sheet["you_guide"]
    mark_all(client, guide, day, own_parts(sheet), lambda c: c["max_marks"])
    remark(client, guide, day, own_parts(sheet)["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide)).status_code == 200
    # As the guide they may not mark a present student's presentation.
    present_cell = {**cell, "student_id": str(students[1].id)}
    assert client.put("/api/marks", json=present_cell, headers=bearer(guide)).status_code == 403
    progress = client.get(f"/api/phases/{phase_id}/progress", headers=bearer(day["coordinator"])).json()
    (row,) = [t for t in progress["teams"] if t["team_id"] == team_id]
    assert row["state"] == "complete" and row["students"] == 2 and row["absent"] == 1 and row["absent_marked"] == 0
    assert row["guide"] == [guide.name]
    # Judges and the guide apart: the guide (not on the panel) is never listed with the judges.
    assert row["submitted_by"] == sorted(j.name for j in day["judges"]) and row["waiting_for"] == []
    # The guide's own part is in, but the absent student's marks (theirs to give) are not: still marking.
    assert row["guide_state"] == "marking" and 0 < row["guide_marks"][0] < row["guide_marks"][1]
    marks = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(day["admin"])).json()
    roles = {a["name"]: a["role"] for a in marks["assessors"]}
    assert roles == {**{j.name: "judge" for j in day["judges"]}, guide.name: "guide"}
    guide_row = next(t for t in client.get("/api/judge/guide-teams", headers=bearer(guide)).json() if t["team_id"] == team_id)
    assert guide_row["absent"] == 1

    # The guide marks the absent student: no reason needed (it was not part of their submitted marks), all parts.
    for component in sheet["components"]:
        for k in component["criteria"]:
            mark = {**cell, "criterion_id": k["id"], "value": str(Decimal(k["max_marks"]) - 3)}
            assert client.put("/api/marks", json=mark, headers=bearer(guide)).status_code == 200
    live = {r["name"]: r for r in client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()}
    absent = live[students[0].name]
    assert absent["absent"] and absent["complete"] and absent["total"] is not None
    row = team_row(client, day["coordinator"], day)
    assert row["absent_marked"] == 1 and row["guide_state"] == "submitted" and row["guide_marks"][0] == row["guide_marks"][1]
    # Changing one of those marks now is a change to a given mark: it needs a reason.
    changed = client.put("/api/marks", json={**cell, "value": "2"}, headers=bearer(guide))
    assert changed.status_code == 422 and changed.json()["code"] == "reason_required"
    table = client.get(f"/api/phases/{phase_id}/results-table", headers=bearer(day["admin"])).json()
    states = {row[4]: row[table["head"].index("State")] for row in table["rows"]}
    assert states[students[0].name] == "Absent, marked by guide"


def test_a_team_absent_as_a_whole_waits_for_its_guide(client, day):
    """Group 35, 11 Dec 2026: every student absent. The judges have nothing to mark; the team is not complete until the
    guide has given every part for each student, and the guide submits without a team remark (nobody presented)."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide = day["supervisor"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    students = client.get(sheet_url, headers=bearer(day["judges"][0])).json()["students"]
    for student in students:
        body = {"phase_id": phase_id, "team_id": team_id, "student_id": student["id"], "status": "absent"}
        assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204
    for judge in day["judges"]:
        own = client.get(sheet_url, headers=bearer(judge)).json()
        remark(client, judge, day, own["components"][0]["id"])
        assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200
    row = team_row(client, day["coordinator"], day)
    assert row["state"] == "missing" and row["waiting_for"] == [] and row["absent"] == len(students) and row["absent_marked"] == 0
    assert row["guide_state"] == "waiting" and row["guide_marks"][0] == 0 < row["guide_marks"][1]
    # The marks page says who was absent and who gives their marks, before anyone has marked.
    view = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(day["admin"])).json()
    assert view["assessors"] == [] and view["guides"] == [guide.name]
    assert {s["attendance"] for s in view["students"]} == {"absent"}

    # The guide sees the team, marks every part for each student, and submits with no team remark.
    (listed,) = [t for t in client.get("/api/judge/guide-teams", headers=bearer(guide)).json() if t["team_id"] == team_id]
    assert listed["absent"] == len(students)
    sheet = client.get(sheet_url, headers=bearer(guide)).json()
    for component in sheet["components"]:
        for k in component["criteria"]:
            for student in students:
                cell = {"phase_id": phase_id, "team_id": team_id, "criterion_id": k["id"], "student_id": student["id"], "value": "1"}
                assert client.put("/api/marks", json=cell, headers=bearer(guide)).status_code == 200
    row = team_row(client, day["coordinator"], day)
    assert row["state"] == "complete" and row["absent_marked"] == len(students) and row["guide_state"] == "marking"
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide)).status_code == 200
    assert team_row(client, day["coordinator"], day)["guide_state"] == "submitted"

    # A super admin corrects the guide's marks of the absent team, with a reason; nobody else can, and nothing is invented.
    view = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(day["admin"])).json()
    given = view["marks"][0]
    fix = {
        "phase_id": phase_id,
        "team_id": team_id,
        "criterion_id": given["criterion_id"],
        "student_id": given["student_id"],
        "assessor_id": str(guide.id),
        "value": "2",
        "reason": "The guide asked to change this mark.",
    }
    assert client.put("/api/marks/correction", json=fix, headers=bearer(day["coordinator"])).status_code == 403
    assert client.put("/api/marks/correction", json={**fix, "reason": ""}, headers=bearer(day["admin"])).status_code == 422
    done = client.put("/api/marks/correction", json=fix, headers=bearer(day["admin"]))
    assert done.status_code == 200 and float(done.json()["value"]) == 2.0
    after = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(day["admin"])).json()
    changed = next(m for m in after["marks"] if m["id"] == given["id"])
    assert changed["history"] and changed["history"][0]["reason"] == "The guide asked to change this mark."
    # A mark the guide never gave is not entered for them.
    assert (
        client.put("/api/marks/correction", json={**fix, "assessor_id": str(day["judges"][0].id)}, headers=bearer(day["admin"])).status_code
        == 404
    )


def test_a_super_admin_gives_the_marks_of_a_team_absent_as_a_whole_and_the_guide_can_too(client, day):
    """12 Dec 2026: the guide and a super admin may both give or edit the marks of absent students. One mark counts per
    criterion and student: the guide's if there is one, else the super admin's; nobody is averaged in or filled in."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide, admin = day["supervisor"], day["admin"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    students = client.get(sheet_url, headers=bearer(day["judges"][0])).json()["students"]
    for student in students:
        body = {"phase_id": phase_id, "team_id": team_id, "student_id": student["id"], "status": "absent"}
        assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204
    assert team_row(client, day["coordinator"], day)["state"] == "missing"

    def cell(criterion, student, value):
        return {"phase_id": phase_id, "team_id": team_id, "criterion_id": criterion["id"], "student_id": student["id"], "value": value}

    # The guide has given nothing; a super admin gives every mark of every absent student.
    components = client.get(sheet_url, headers=bearer(admin)).json()["components"]
    criteria = [k for component in components for k in component["criteria"]]
    for k in criteria:
        for student in students:
            assert client.put("/api/marks", json=cell(k, student, "1"), headers=bearer(admin)).status_code == 200
    row = team_row(client, day["coordinator"], day)
    assert row["state"] == "complete" and row["absent_marked"] == len(students) and row["guide_state"] == "submitted"
    assert row["guide_marks"][0] == row["guide_marks"][1] > 0
    view = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(admin)).json()
    assert [a["role"] for a in view["assessors"]] == ["admin"]
    # A super admin edits their own mark, and a coordinator cannot give or edit one.
    assert client.put("/api/marks", json=cell(criteria[0], students[0], "2"), headers=bearer(admin)).status_code == 200
    assert client.put("/api/marks", json=cell(criteria[0], students[0], "3"), headers=bearer(day["coordinator"])).status_code == 403

    # The guide gives their own mark for one cell: it counts instead of the super admin's, never averaged with it.
    assert client.put("/api/marks", json=cell(criteria[0], students[0], "4"), headers=bearer(guide)).status_code == 200
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["admin"])).json()
    first = next(r for r in live if r["student_id"] == students[0]["id"])
    scores = [k["score"] for part in first["components"] for k in part["criteria"] if k["id"] == criteria[0]["id"]]
    assert [float(v) for v in scores] == [4.0]
    # The super admin sees the guide's mark on their sheet, and saving over it changes it (with a reason), never a second mark.
    shown = client.get(sheet_url, headers=bearer(admin)).json()["marks"]
    theirs = next(m for m in shown if m["criterion_id"] == criteria[0]["id"] and m["student_id"] == students[0]["id"])
    assert float(theirs["value"]) == 4.0
    over = cell(criteria[0], students[0], "5")
    asked = client.put("/api/marks", json=over, headers=bearer(admin))
    assert asked.status_code == 422 and asked.json()["code"] == "reason_required"
    changed = client.put("/api/marks", json={**over, "reason": "The guide agreed to 5."}, headers=bearer(admin))
    assert changed.status_code == 200 and float(changed.json()["value"]) == 5.0
    view = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(admin)).json()
    on_cell = [m for m in view["marks"] if m["criterion_id"] == criteria[0]["id"] and m["student_id"] == students[0]["id"]]
    guides_mark = next(m for m in on_cell if m["assessor_id"] == str(guide.id))
    assert float(guides_mark["value"]) == 5.0 and guides_mark["history"][0]["reason"] == "The guide agreed to 5."
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["admin"])).json()
    first = next(r for r in live if r["student_id"] == students[0]["id"])
    assert [float(k["score"]) for part in first["components"] for k in part["criteria"] if k["id"] == criteria[0]["id"]] == [5.0]


def test_a_super_admin_stands_in_for_judges_who_gave_no_mark_and_changes_marks_already_given(client, day):
    """12 Dec 2026: for students who presented, a super admin's mark counts where not every judge has marked (once, with the
    judges' marks that exist) and is set aside once they all have; where a mark already counts they change it, with a reason."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    admin, guide = day["admin"], day["supervisor"]
    first, second = day["judges"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    judge_sheet = client.get(sheet_url, headers=bearer(first)).json()
    student = judge_sheet["students"][0]
    panel_a, panel_b = judge_sheet["components"][0]["criteria"][:2]
    supervisor = next(c for c in client.get(sheet_url, headers=bearer(guide)).json()["components"] if c["assessor_kind"] == "supervisor")

    def cell(criterion, value, reason=None):
        body = {"phase_id": phase_id, "team_id": team_id, "criterion_id": criterion["id"], "student_id": student["id"], "value": value}
        return {**body, "reason": reason} if reason else body

    def score(criterion):
        live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(admin)).json()
        row = next(r for r in live if r["student_id"] == student["id"])
        (found,) = [k["score"] for part in row["components"] for k in part["criteria"] if k["id"] == criterion["id"]]
        return None if found is None else float(found)

    # One judge of two has marked: no score yet. The super admin's mark stands in for the other and is averaged in once.
    assert client.put("/api/marks", json=cell(panel_a, "4"), headers=bearer(first)).status_code == 200
    assert score(panel_a) is None
    assert client.put("/api/marks", json=cell(panel_a, "6"), headers=bearer(admin)).status_code == 200
    assert score(panel_a) == 5.0
    # No judge has marked: the super admin's mark alone counts.
    assert client.put("/api/marks", json=cell(panel_b, "3"), headers=bearer(admin)).status_code == 200
    assert score(panel_b) == 3.0
    # The second judge marks after all: the judges' marks count and the super admin's is set aside, never a third mark.
    assert client.put("/api/marks", json=cell(panel_a, "2"), headers=bearer(second)).status_code == 200
    assert score(panel_a) == 3.0
    # Every judge has marked that cell now: the super admin changes a judge's mark on the marks page, not on the sheet.
    shown = client.get(sheet_url, headers=bearer(admin)).json()
    (both,) = [f for f in shown["filled"] if f["criterion_id"] == panel_a["id"] and f["student_id"] == student["id"]]
    assert sorted(float(m["value"]) for m in both["marks"]) == [2.0, 4.0]
    refused = client.put("/api/marks", json=cell(panel_a, "7"), headers=bearer(admin))
    assert refused.status_code == 409 and refused.json()["code"] == "judges_marked"
    view = client.get(f"/api/phases/{phase_id}/teams/{team_id}/all-marks", headers=bearer(admin)).json()
    judges_mark = next(
        m
        for m in view["marks"]
        if m["assessor_id"] == str(first.id) and m["criterion_id"] == panel_a["id"] and m["student_id"] == student["id"]
    )
    fix = {
        "phase_id": phase_id,
        "team_id": team_id,
        "criterion_id": panel_a["id"],
        "student_id": student["id"],
        "assessor_id": str(first.id),
        "value": "8",
        "reason": "The judge asked to change it.",
    }
    assert client.put("/api/marks/correction", json=fix, headers=bearer(admin)).status_code == 200
    assert score(panel_a) == 5.0 and judges_mark["value"] != "8"

    # The guide's part: once the guide has marked, the super admin's save changes the guide's mark, with a reason.
    k = supervisor["criteria"][0]
    assert client.put("/api/marks", json=cell(k, "4"), headers=bearer(guide)).status_code == 200
    asked = client.put("/api/marks", json=cell(k, "5"), headers=bearer(admin))
    assert asked.status_code == 422 and asked.json()["code"] == "reason_required"
    assert client.put("/api/marks", json=cell(k, "5", "The guide agreed to 5."), headers=bearer(admin)).status_code == 200
    assert score(k) == 5.0
    # A coordinator can do none of this.
    assert client.put("/api/marks", json=cell(panel_b, "1"), headers=bearer(day["coordinator"])).status_code == 403


def test_a_guide_who_is_also_a_super_admin_marks_their_own_team_only_as_its_guide(client, day, make, db):
    """12 Dec 2026: the team's own guide is never asked for the judges' part of their students who presented, whatever other
    role they hold (here a super admin), and a mark they gave there never stands in for a judge."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide = day["supervisor"]
    make.role(guide, "super_admin", "university")
    first, second = day["judges"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    absent = day["students"][2]
    body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(absent.id), "status": "absent"}
    assert client.put("/api/attendance", json=body, headers=bearer(first)).status_code == 204

    sheet = client.get(sheet_url, headers=bearer(guide)).json()
    assert sheet["you_guide"] is True
    # The judges' part is theirs only for the absent student; their own part for everyone who presented.
    assert [(c["name"], c["absent_only"]) for c in sheet["components"]] == [("Presentation", True), ("Supervisor", False)]
    present = next(s for s in sheet["students"] if s["attendance"] != "absent")
    panel_k = sheet["components"][0]["criteria"][0]
    cell = {"phase_id": phase_id, "team_id": team_id, "criterion_id": panel_k["id"], "student_id": present["id"], "value": "9"}
    assert client.put("/api/marks", json=cell, headers=bearer(guide)).status_code == 403
    assert client.put("/api/marks", json={**cell, "student_id": str(absent.id)}, headers=bearer(guide)).status_code == 200

    # Their own part and the absent student's marks, then Submit: nothing of the judges' part is asked for.
    mark_all(client, guide, day, sheet, lambda c: c["max_marks"])
    remark(client, guide, day, sheet["components"][1]["id"])
    done = client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide))
    assert done.status_code == 200, done.json()
    # The guide's own marks are logged as the guide's, not a super admin's.
    entry = db.scalars(
        select(AuditLog)
        .where(AuditLog.action == "marks.save", AuditLog.actor_id == guide.id, AuditLog.team_id == uuid.UUID(team_id))
        .order_by(AuditLog.at.desc())
    ).first()
    assert entry.actor_role == "mentor"

    # A judges' mark the guide gave before this rule (kept, never deleted) does not stand in for a judge who has not marked.
    db.add(
        Mark(
            criterion_id=uuid.UUID(panel_k["id"]),
            team_id=uuid.UUID(team_id),
            student_id=uuid.UUID(present["id"]),
            assessor_id=guide.id,
            value=Decimal("10"),
        )
    )
    db.commit()
    judge_cell = {**cell, "value": "4"}
    assert client.put("/api/marks", json=judge_cell, headers=bearer(first)).status_code == 200
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["admin"])).json()
    row = next(r for r in live if r["student_id"] == present["id"])
    (k,) = [k for part in row["components"] for k in part["criteria"] if k["id"] == panel_k["id"]]
    assert k["score"] is None and k["given"] == 1
    assert client.put("/api/marks", json={**judge_cell, "value": "6"}, headers=bearer(second)).status_code == 200
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["admin"])).json()
    row = next(r for r in live if r["student_id"] == present["id"])
    (k,) = [k for part in row["components"] for k in part["criteria"] if k["id"] == panel_k["id"]]
    assert float(k["score"]) == 5.0


def test_a_guide_sees_each_judges_marks_and_remarks_and_their_changes_are_told_to_the_coordinator(client, day, make, db):
    """12 Dec 2026: the team's guide reads every judge's marks and remarks for their team (not correct them), a super admin
    reads the remarks too, and a guide changing a mark after submitting is emailed to the project coordinator."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide, (first, second) = day["supervisor"], day["judges"]
    coordinator = make.person(name="Project Coordinator")
    make.role(coordinator, "project_coordinator", "department", day["team"]["department_id"])
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    judge_sheet = client.get(sheet_url, headers=bearer(first)).json()
    mark_all(client, first, day, judge_sheet, lambda c: 7)
    remark(client, first, day, judge_sheet["components"][0]["id"], "Strong demo, thin testing.")

    url = f"/api/phases/{phase_id}/teams/{team_id}/all-marks"
    seen = client.get(url, headers=bearer(guide))
    assert seen.status_code == 200, seen.json()
    body = seen.json()
    assert body["can_correct"] is False
    assert [r["remark"] for r in body["remarks"]] == ["Strong demo, thin testing."]
    assert {m["assessor_id"] for m in body["marks"]} == {str(first.id)}
    assert client.get(url, headers=bearer(second)).status_code == 403  # a judge does not read the others' marks
    admin_view = client.get(url, headers=bearer(day["admin"])).json()
    assert admin_view["can_correct"] is True and admin_view["remarks"][0]["by"] == first.name
    assert client.get(f"/api/teams/{team_id}/marks", headers=bearer(guide)).json()["can_see_each"] is True

    # The guide marks their part: saving while scoring tells nobody; a change after submitting does.
    sheet = client.get(sheet_url, headers=bearer(guide)).json()
    own = [c for c in sheet["components"] if not c["absent_only"]]
    mark_all(client, guide, day, {**sheet, "components": own}, lambda c: 5)
    remark(client, guide, day, own[0]["id"])
    told = select(Notification).where(Notification.kind == "marks.guide_edit")
    assert db.scalars(told).all() == []
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(guide)).status_code == 200
    student = sheet["students"][0]
    cell = {"phase_id": phase_id, "team_id": team_id, "criterion_id": own[0]["criteria"][0]["id"], "student_id": student["id"]}
    changed = client.put("/api/marks", json={**cell, "value": "8", "reason": "Recounted the logbook."}, headers=bearer(guide))
    assert changed.status_code == 200, changed.json()
    notices = db.scalars(told).all()
    # The department's project coordinators (this one and the fixture's), never the guide or the dean.
    assert {n.person_id for n in notices} == {coordinator.id, day["coordinator"].id}
    notice = notices[0]
    assert "5 -> 8" in notice.body and "Recounted the logbook." in notice.body and day["team"]["code"] in notice.title


def test_a_guide_whose_part_a_super_admin_gave_in_full_is_no_longer_pending(client, day, db):
    """17 Dec 2026 (Group 56): a super admin gave every mark of the guide's part and the guide gave none, so the guide has
    nothing left to do: not waiting in Progress, not in the reminder list, and told so on their own sheet."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    guide, admin = day["supervisor"], day["admin"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    sheet = client.get(sheet_url, headers=bearer(admin)).json()
    guide_part = [c for c in sheet["components"] if c["name"] == "Supervisor"]
    assert guide_part
    before = team_row(client, day["coordinator"], day)
    assert before["guide_state"] == "waiting"
    mark_all(client, admin, day, {**sheet, "components": guide_part}, lambda c: 6)

    row = team_row(client, day["coordinator"], day)
    assert row["guide_state"] == "given_for_guide" and row["guide_given_by"] == [admin.name]
    pending = client.get(f"/api/phases/{phase_id}/pending-marks", headers=bearer(day["coordinator"])).json()
    assert guide.name not in {p["name"] for p in pending["people"]}
    (mine,) = [t for t in client.get("/api/judge/guide-teams", headers=bearer(guide)).json() if t["team_id"] == team_id]
    assert mine["submitted"] is False and mine["given_for_you"] == [admin.name]
    assert client.get(sheet_url, headers=bearer(guide)).json()["given_for_you"] == [admin.name]

    # A guide who gave any mark of their part still submits their own sheet.
    student = sheet["students"][0]["id"]
    cell = {"phase_id": phase_id, "team_id": team_id, "criterion_id": guide_part[0]["criteria"][0]["id"], "student_id": student}
    assert client.put("/api/marks", json={**cell, "value": "7"}, headers=bearer(guide)).status_code == 200
    assert team_row(client, day["coordinator"], day)["guide_state"] == "marking"


def test_the_database_refuses_marks_out_of_range_or_outside_an_open_phase(client, day, db):
    phase_id = day["phase"]["id"]
    sheet = client.get(f"/api/phases/{phase_id}/teams/{day['team']['id']}/sheet", headers=bearer(day["judges"][0])).json()
    criterion = sheet["components"][0]["criteria"][0]["id"]
    insert = text(
        "INSERT INTO mark (id, criterion_id, team_id, student_id, assessor_id, value) VALUES (gen_random_uuid(), :c, :t, :s, :a, :v)"
    )
    values = {"c": criterion, "t": day["team"]["id"], "s": sheet["students"][0]["id"], "a": str(day["judges"][0].id)}
    with pytest.raises(DBAPIError, match="phase_not_open"):
        db.execute(insert, {**values, "v": 3})
    db.rollback()
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    with pytest.raises(DBAPIError, match="mark_out_of_range"):
        db.execute(insert, {**values, "v": 99})
    db.rollback()


def test_a_phase_attempt_can_be_rejected(client, day):
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    rejected = client.post(
        f"/api/phases/{phase_id}/teams/{team_id}/reject",
        json={"reason": "No working demonstration was shown."},
        headers=bearer(day["judges"][0]),
    )
    assert rejected.status_code == 204
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()
    assert live[0]["rejected"] == "No working demonstration was shown."
    assert client.get("/api/me/rejections", headers=bearer(day["students"][1])).json()[0]["label"] == day["phase"]["name"]


def test_there_is_no_presentation_photo_to_upload(client, day):
    """The department dropped the presentation photo (9 Dec 2026): neither the upload nor the listing exists."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    form = {"phase_id": phase_id, "team_id": team_id}
    upload = client.post("/api/snapshots", data=form, files={"photo": ("p.jpg", b"x", "image/jpeg")}, headers=bearer(day["judges"][0]))
    assert upload.status_code in (404, 405)
    assert client.get(f"/api/phases/{phase_id}/teams/{team_id}/snapshots", headers=bearer(day["judges"][0])).status_code in (404, 405)


def test_semester_8_outcomes_count_the_best_one(client, day):
    team_id, students = day["team"]["id"], day["students"]
    rules = {r["label"]: r for r in client.get(f"/api/teams/{team_id}/outcomes", headers=bearer(students[0])).json()["rules"]}
    conference = rules["Scopus-indexed conference: accepted and registered"]["id"]
    product = rules["Working product, deployed or working"]["id"]
    claimed = client.post(
        f"/api/teams/{team_id}/outcomes",
        json={"rule_id": conference, "title": "Paper", "venue_or_number": "ICCCNT 2027"},
        headers=bearer(students[0]),
    ).json()
    client.post(
        f"/api/teams/{team_id}/outcomes",
        json={"rule_id": product, "title": "App", "url": "https://example.org"},
        headers=bearer(students[1]),
    )
    outcomes = client.get(f"/api/teams/{team_id}/outcomes", headers=bearer(day["supervisor"])).json()["outcomes"]
    first, second = outcomes[0]["id"], outcomes[1]["id"]
    assert (
        client.post(
            f"/api/outcomes/{second}/verify", json={"decision": "verify", "marks": "45"}, headers=bearer(day["supervisor"])
        ).status_code
        == 422
    )
    client.post(f"/api/outcomes/{first}/verify", json={"decision": "verify"}, headers=bearer(day["supervisor"]))
    final = client.post(
        f"/api/outcomes/{second}/verify",
        json={"decision": "verify", "marks": "45", "remark": "Deployed to two farms; complete."},
        headers=bearer(day["supervisor"]),
    ).json()
    assert Decimal(final["counted"]) == Decimal("45")
    assert claimed["can_claim"] and not client.get(f"/api/teams/{team_id}/outcomes", headers=bearer(day["supervisor"])).json()["can_claim"]


def test_a_guide_finds_the_teams_to_mark_once_marking_opens(client, day):
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    url = "/api/judge/guide-teams"
    assert client.get(url, headers=bearer(day["supervisor"])).json() == []
    assert client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"])).status_code == 200
    (row,) = client.get(url, headers=bearer(day["supervisor"])).json()
    assert row["team_id"] == team_id and row["phase_id"] == phase_id and not row["submitted"]
    # A judge who does not guide the team gets nothing here; their teams are on the panel list.
    assert client.get(url, headers=bearer(day["judges"][0])).json() == []
    sheet = own_parts(client.get(f"/api/phases/{phase_id}/teams/{team_id}/sheet", headers=bearer(day["supervisor"])).json())
    mark_all(client, day["supervisor"], day, sheet, lambda c: c["max_marks"])
    remark(client, day["supervisor"], day, sheet["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(day["supervisor"])).status_code == 200
    assert client.get(url, headers=bearer(day["supervisor"])).json()[0]["submitted"]


def test_a_guide_and_the_student_see_an_absence_at_once(client, day):
    """9 Dec 2026: guides are alerted to their students marked absent or on leave; each student sees their own attendance."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    students = day["students"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    assert client.get("/api/me/team-absences", headers=bearer(day["supervisor"])).json() == []
    assert client.get("/api/me/attendance", headers=bearer(students[0])).json() == []

    def mark(student, status):
        body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(student.id), "status": status}
        assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204

    mark(students[0], "absent")
    mark(students[1], "leave")
    (alert,) = client.get("/api/me/team-absences", headers=bearer(day["supervisor"])).json()
    assert alert["team_id"] == team_id and alert["phase"] == day["phase"]["name"]
    assert {(s["id"], s["status"]) for s in alert["students"]} == {(str(students[0].id), "absent"), (str(students[1].id), "leave")}
    assert all(s["marked_by"] == day["judges"][0].name and s["marked_at"] for s in alert["students"])

    (own,) = client.get("/api/me/attendance", headers=bearer(students[0])).json()
    assert own["status"] == "absent" and own["current"] and own["team_id"] == team_id
    # Each student sees only their own attendance; a judge who does not guide the team gets no alert.
    assert client.get("/api/me/attendance", headers=bearer(students[1])).json()[0]["status"] == "leave"
    assert client.get("/api/me/team-absences", headers=bearer(day["judges"][1])).json() == []
    assert client.get("/api/me/attendance", headers=bearer(day["supervisor"])).status_code == 403

    # A correction shows at once: present again means no alert and a "present" record.
    mark(students[0], "present")
    (alert,) = client.get("/api/me/team-absences", headers=bearer(day["supervisor"])).json()
    assert [s["id"] for s in alert["students"]] == [str(students[1].id)]
    assert client.get("/api/me/attendance", headers=bearer(students[0])).json()[0]["status"] == "present"


def test_absent_students_their_guide_and_the_dean_are_emailed_once(client, day, make, db):
    """11 Dec 2026: one button emails each absent student, their guide and the dean; pressing it again tells only new ones."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    students, guide = day["students"], day["supervisor"]
    dean = make.staff("dean", day["department"])
    url = f"/api/phases/{phase_id}/absences"
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))

    def mark(student, status):
        body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(student.id), "status": status}
        assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204

    def mails_to(person):
        """Emails about this review's absences (the team's other notices are left out)."""
        jobs = db.scalars(select(Job).where(Job.kind == "email.send", Job.payload["to"].astext == str(person.email))).all()
        name = day["phase"]["name"]
        subjects = (f"at {name}", f"Absence report, {name}")
        return [j for j in jobs if j.payload["subject"].endswith(subjects[0]) or j.payload["subject"].startswith(subjects[1])]

    mark(students[0], "absent")
    mark(students[1], "leave")
    view = client.get(url, headers=bearer(day["coordinator"])).json()
    assert view["deans"] == [dean.name]
    (team,) = view["teams"]
    assert team["code"] == day["team"]["code"] and [g["name"] for g in team["guides"]] == [guide.name]
    assert {(s["name"], s["status"], s["emailed_at"]) for s in team["students"]} == {
        (students[0].name, "absent", None),
        (students[1].name, "leave", None),
    }

    # Only the matrix's roles may send: not the guide, a judge or a student.
    for outsider in (guide, day["judges"][0], students[0]):
        assert client.post(f"{url}/email", json={}, headers=bearer(outsider)).status_code == 403

    sent = client.post(f"{url}/email", json={"note": "Meet the coordinator on Monday."}, headers=bearer(day["admin"])).json()
    assert (sent["students"], sent["guides"], sent["deans"], sent["emails"]) == (1, 1, 1, 3)
    (student_mail,) = mails_to(students[0])
    assert "absent" in student_mail.payload["subject"] and "Meet the coordinator on Monday." in student_mail.payload["text"]
    assert mails_to(students[1]) == []
    (guide_mail,) = mails_to(guide)
    assert students[0].name in guide_mail.payload["text"] and students[1].name not in guide_mail.payload["text"]
    # The guide is asked for the absent student's marks, with a link to the team's marking sheet.
    text_ = guide_mail.payload["text"]
    assert "give their marks" in text_ and f"/staff/score/?phase={phase_id}&team={team_id}" in text_
    (dean_mail,) = mails_to(dean)
    assert students[0].name in dean_mail.payload["text"] and guide.name in dean_mail.payload["text"]
    bell = client.get("/api/notifications", headers=bearer(students[0])).json()
    assert any("absent" in n["title"] for n in bell["items"])
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "attendance.notify", AuditLog.entity_id == phase_id)).one()
    assert entry.after["students"] == [str(students[0].id)]

    # Pressing again tells nobody twice; ticking "on leave" emails only the student on leave.
    again = client.post(f"{url}/email", json={}, headers=bearer(day["admin"]))
    assert again.status_code == 422 and again.json()["code"] == "no_recipients"
    sent = client.post(f"{url}/email", json={"include_leave": True}, headers=bearer(day["dept_admin"])).json()
    assert (sent["students"], sent["guides"], sent["deans"]) == (1, 1, 1)
    assert len(mails_to(students[0])) == 1 and len(mails_to(students[1])) == 1 and len(mails_to(guide)) == 2
    view = client.get(url, headers=bearer(day["admin"])).json()
    assert all(s["emailed_at"] for s in view["teams"][0]["students"]) and len(view["sent"]) == 2
    # Both sends sit in the Messages page's sent list, marked as absence emails.
    listed = client.get("/api/messages", headers=bearer(day["admin"])).json()
    assert [m["kind"] for m in listed if m["kind"] == "absence"] == ["absence", "absence"]


def test_judges_and_guides_with_marks_to_give_are_reminded_and_the_dean_gets_the_list(client, day, make, db):
    """12 Dec 2026: Messages lists everyone who still owes marks at a review; one button emails each of them what they owe,
    and the dean and the sender the whole list. It can be sent again; nobody whose marks are all in is emailed."""
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    judge, other = day["judges"]
    guide, students = day["supervisor"], day["students"]
    dean = make.staff("dean", day["department"])
    url = f"/api/phases/{phase_id}/pending-marks"
    sheet_url = f"/api/phases/{phase_id}/teams/{team_id}/sheet"
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    absent = students[2]
    body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(absent.id), "status": "absent"}
    assert client.put("/api/attendance", json=body, headers=bearer(judge)).status_code == 204

    # The first judge gives every mark and submits; the other judge and the guide have given none.
    mark_all(client, judge, day, client.get(sheet_url, headers=bearer(judge)).json(), lambda c: Decimal(c["max_marks"]) - 1)
    sheet = client.get(sheet_url, headers=bearer(judge)).json()
    remark(client, judge, day, sheet["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200

    view = client.get(url, headers=bearer(dean)).json()
    assert view["deans"] == [dean.name]
    owed = {p["name"]: p for p in view["people"]}
    assert set(owed) == {other.name, guide.name}
    (as_judge,) = owed[other.name]["teams"]
    assert as_judge["as"] == "judge" and absent.name not in {s["name"] for s in as_judge["students"]} and len(as_judge["students"]) == 2
    (as_guide,) = owed[guide.name]["teams"]
    # The guide owes their part for the students who presented and every mark of the absent student.
    assert as_guide["as"] == "guide" and len(as_guide["students"]) == 3
    assert {s["name"]: s["absent"] for s in as_guide["students"]}[absent.name] is True
    assert all(p["reminded_at"] is None for p in view["people"])

    # Only the matrix's roles may send: not a guide, a judge or a student.
    for outsider in (guide, judge, students[0]):
        assert client.post(f"{url}/email", json={}, headers=bearer(outsider)).status_code == 403
        assert client.get(url, headers=bearer(outsider)).status_code == 403

    def mails_to(person):
        jobs = db.scalars(select(Job).where(Job.kind == "email.send", Job.payload["to"].astext == str(person.email))).all()
        return [j for j in jobs if j.payload["subject"].startswith(("Marks still to give", "Marking pending"))]

    sent = client.post(f"{url}/email", json={"note": "Please finish by Monday."}, headers=bearer(day["coordinator"])).json()
    assert (sent["people"], sent["deans"]) == (2, 1)
    assert mails_to(judge) == []
    (guide_mail,) = mails_to(guide)
    text_ = guide_mail.payload["text"]
    assert "As guide" in text_ and absent.name in text_ and day["team"]["code"] in text_ and "Please finish by Monday." in text_
    (judge_mail,) = mails_to(other)
    assert "As judge" in judge_mail.payload["text"] and absent.name not in judge_mail.payload["text"]
    (dean_mail,) = mails_to(dean)
    assert (
        "Marking pending" in dean_mail.payload["subject"]
        and guide.name in dean_mail.payload["text"]
        and other.name in dean_mail.payload["text"]
    )
    # The sender gets the same list.
    (copy,) = mails_to(day["coordinator"])
    assert copy.payload["subject"] == dean_mail.payload["subject"]
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "marking.remind", AuditLog.entity_id == phase_id)).one()
    assert sorted(entry.after["people"]) == sorted([str(other.id), str(guide.id)])

    # Sent again, to the guide alone: a reminder can be repeated, and the list shows when each was last reminded.
    sent = client.post(f"{url}/email", json={"people": [str(guide.id)]}, headers=bearer(day["admin"])).json()
    assert sent["people"] == 1 and len(mails_to(guide)) == 2 and len(mails_to(other)) == 1
    view = client.get(url, headers=bearer(day["admin"])).json()
    assert all(p["reminded_at"] for p in view["people"]) and len(view["sent"]) == 2
    # Someone with nothing to give is never emailed.
    nobody = client.post(f"{url}/email", json={"people": [str(judge.id)]}, headers=bearer(day["admin"]))
    assert nobody.status_code == 422 and nobody.json()["code"] == "no_recipients"
    listed = client.get("/api/messages", headers=bearer(day["admin"])).json()
    assert [m["kind"] for m in listed if m["kind"] == "marking"] == ["marking", "marking"]


def test_the_team_page_lists_marks_for_every_opened_review(client, day):
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    url = f"/api/teams/{team_id}/marks"
    # A review that has not opened is not listed.
    assert client.get(url, headers=bearer(day["admin"])).json()["phases"] == []
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    judge, other = day["judges"]
    sheet = client.get(f"/api/phases/{phase_id}/teams/{team_id}/sheet", headers=bearer(judge)).json()
    mark_all(client, judge, day, sheet, lambda c: Decimal(c["max_marks"]) - 1)
    remark(client, judge, day, sheet["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200
    for reader in (day["admin"], day["dept_admin"], day["coordinator"]):
        view = client.get(url, headers=bearer(reader)).json()
        [phase] = view["phases"]
        assert phase["name"] == day["phase"]["name"] and phase["state"] == "open"
        states = {m["name"]: m["state"] for m in phase["markers"]}
        assert states == {judge.name: "submitted", other.name: "not_started"}
        # The second judge and the supervisor have not marked: every total waits, none is invented.
        assert len(phase["students"]) == len(sheet["students"]) and all(s["total"] is None and not s["complete"] for s in phase["students"])
    # One mark from the second judge: they show as marking, though nothing is submitted yet.
    student = sheet["students"][0]["id"]
    body = {
        "phase_id": phase_id,
        "team_id": team_id,
        "criterion_id": sheet["components"][0]["criteria"][0]["id"],
        "student_id": student,
        "value": "5",
    }
    assert client.put("/api/marks", json=body, headers=bearer(other)).status_code == 200
    states = {m["name"]: m["state"] for m in client.get(url, headers=bearer(day["admin"])).json()["phases"][0]["markers"]}
    assert states[other.name] == "marking"
    assert client.get(url, headers=bearer(day["students"][0])).status_code == 403


def test_the_export_shows_each_judges_marks_and_who_has_not_marked(client, day):
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    judge, other = sorted(day["judges"], key=lambda person: person.name)
    sheet = client.get(f"/api/phases/{phase_id}/teams/{team_id}/sheet", headers=bearer(judge)).json()
    criteria = [k for c in sheet["components"] for k in c["criteria"]]
    mark_all(client, judge, day, sheet, lambda c: Decimal(c["max_marks"]) - 1)
    remark(client, judge, day, sheet["components"][0]["id"])
    assert client.post(f"/api/phases/{phase_id}/teams/{team_id}/submit", json={}, headers=bearer(judge)).status_code == 200
    first = sheet["students"][0]
    body = {"phase_id": phase_id, "team_id": team_id, "criterion_id": criteria[0]["id"], "student_id": first["id"], "value": "5"}
    assert client.put("/api/marks", json=body, headers=bearer(other)).status_code == 200

    plain = client.get(f"/api/phases/{phase_id}/results-table", headers=bearer(day["coordinator"])).json()
    assert plain["judges"] == 0 and "Judge 1" not in plain["head"]
    table = client.get(f"/api/phases/{phase_id}/results-table?judges=true", headers=bearer(day["coordinator"])).json()
    head = table["head"]
    assert table["judges"] == 2 and head[-1] == "Not marked yet by" and "Judge 2" in head
    row = next(r for r in table["rows"] if r[head.index("Name")] == first["name"])
    assert row[head.index("Judge 1")] == judge.name and row[head.index("Judge 2")] == other.name
    # The first judge's own total; the second has marked one criterion, so their total stays blank (never filled in).
    assert Decimal(str(row[head.index("Judge 1") + 1])) == sum(Decimal(k["max_marks"]) - 1 for k in criteria)
    assert row[head.index("Judge 2") + 1] is None
    assert row[-1] == f"{other.name} (1 of {len(criteria)} criteria)"
    assert client.get(f"/api/phases/{phase_id}/results.xlsx?judges=true", headers=bearer(day["coordinator"])).status_code == 200
    # Progress names who still has to submit.
    [team] = client.get(f"/api/phases/{phase_id}/progress", headers=bearer(day["coordinator"])).json()["teams"]
    assert team["submitted_by"] == [judge.name] and team["waiting_for"] == [other.name]


def test_attendance_downloads_as_excel_for_the_department(client, day):
    """11 Dec 2026: every student of the review with present, absent, on leave or not marked; a judge may not download it."""
    from io import BytesIO

    from openpyxl import load_workbook

    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    students = day["students"]
    client.post(f"/api/phases/{phase_id}/state", json={"action": "open"}, headers=bearer(day["dept_admin"]))
    for student, status in ((students[0], "present"), (students[1], "absent")):
        body = {"phase_id": phase_id, "team_id": team_id, "student_id": str(student.id), "status": status}
        assert client.put("/api/attendance", json=body, headers=bearer(day["judges"][0])).status_code == 204
    url = f"/api/phases/{phase_id}/attendance.xlsx"
    assert client.get(url, headers=bearer(day["judges"][0])).status_code == 403
    got = client.get(url, headers=bearer(day["coordinator"]))
    assert got.status_code == 200 and "attachment" in got.headers["content-disposition"]
    book = load_workbook(BytesIO(got.content))
    rows = {row[4]: row for row in book["Everyone"].iter_rows(min_row=5, values_only=True)}
    assert rows[students[0].name][5] == "Present" and rows[students[1].name][5] == "Absent"
    assert rows[students[2].name][5] == "Not marked" and rows[students[1].name][2] == day["supervisor"].name
    away = [row[4] for row in book["Absent and on leave"].iter_rows(min_row=5, values_only=True)]
    assert away == [students[1].name]
