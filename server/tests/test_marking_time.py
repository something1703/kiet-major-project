"""Judges' marking time and a super admin's corrections (assessment day, 9 December 2026), and the admin's lock on published
results: every change has a reason and is in the activity log; nobody enters a mark on a judge's behalf."""

# ruff: noqa: F811 - `day` is a fixture shared from test_assessment

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, text
from test_assessment import day, mark_all  # noqa: F401 - the fixture

from app.models import Mark, MarkRevision
from conftest import bearer

REASON = "Panel 1 started twenty minutes late."


def _open(client, day):
    assert (
        client.post(f"/api/phases/{day['phase']['id']}/state", json={"action": "open"}, headers=bearer(day["dept_admin"])).status_code
        == 200
    )


def _first_cell(client, day, judge):
    sheet = client.get(f"/api/phases/{day['phase']['id']}/teams/{day['team']['id']}/sheet", headers=bearer(judge)).json()
    return sheet, {
        "phase_id": day["phase"]["id"],
        "team_id": day["team"]["id"],
        "criterion_id": sheet["components"][0]["criteria"][0]["id"],
        "student_id": sheet["students"][0]["id"],
    }


def _log(db, action, team_id=None):
    """The reasons logged for an action (the log is append-only, so a test looks only at its own team's entries)."""
    query = "SELECT reason FROM audit_log WHERE action = :a AND (CAST(:t AS uuid) IS NULL OR team_id = CAST(:t AS uuid)) ORDER BY id"
    return db.execute(text(query), {"a": action, "t": team_id}).scalars().all()


def test_a_judge_marks_until_the_panel_time_and_extra_time_lets_one_judge_go_on(client, day, db):
    _open(client, day)
    panel = day["panel_id"]
    first, second = day["judges"]
    sheet, cell = _first_cell(client, day, first)
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    # Only planners set the time, always with a reason, never as a time without a zone.
    assert (
        client.put(f"/api/panels/{panel}/marking-time", json={"closes_at": past, "reason": REASON}, headers=bearer(first)).status_code
        == 403
    )
    assert client.put(f"/api/panels/{panel}/marking-time", json={"closes_at": past}, headers=bearer(day["coordinator"])).status_code == 422
    naive = datetime.now().replace(tzinfo=None).isoformat()  # deliberately without a zone
    assert (
        client.put(
            f"/api/panels/{panel}/marking-time", json={"closes_at": naive, "reason": REASON}, headers=bearer(day["coordinator"])
        ).status_code
        == 422
    )
    plan = client.put(
        f"/api/panels/{panel}/marking-time", json={"closes_at": past, "reason": REASON}, headers=bearer(day["coordinator"])
    ).json()
    assert plan["panels"][0]["marks_close_at"] is not None
    # Time is up: no marks, attendance or remarks from either judge.
    late = client.put("/api/marks", json={**cell, "value": "4"}, headers=bearer(first))
    assert late.status_code == 409 and late.json()["code"] == "marking_time_over"
    attendance = {"phase_id": cell["phase_id"], "team_id": cell["team_id"], "student_id": cell["student_id"], "status": "present"}
    assert client.put("/api/attendance", json=attendance, headers=bearer(first)).json()["code"] == "marking_time_over"
    body = {
        "phase_id": cell["phase_id"],
        "team_id": cell["team_id"],
        "component_id": sheet["components"][0]["id"],
        "remark": "Late remark.",
    }
    assert client.put("/api/remarks", json=body, headers=bearer(second)).json()["code"] == "marking_time_over"
    # Thirty more minutes for the second judge only; they are told, and their home shows it.
    until = (datetime.now(UTC) + timedelta(minutes=30)).isoformat()
    plan = client.put(
        f"/api/panels/{panel}/judges/{second.id}/marking-time", json={"until": until, "reason": REASON}, headers=bearer(day["coordinator"])
    ).json()
    assert next(j for j in plan["panels"][0]["judges"] if j["id"] == str(second.id))["marks_until"] is not None
    assert client.put("/api/marks", json={**cell, "value": "4"}, headers=bearer(second)).status_code == 200
    assert client.put("/api/marks", json={**cell, "value": "4"}, headers=bearer(first)).json()["code"] == "marking_time_over"
    home = client.get("/api/judge/panels", headers=bearer(second)).json()
    assert home[0]["marks_until"] is not None
    # Removing the panel's limit lets the first judge mark again.
    client.put(f"/api/panels/{panel}/marking-time", json={"closes_at": None, "reason": REASON}, headers=bearer(day["coordinator"]))
    assert client.put("/api/marks", json={**cell, "value": "5"}, headers=bearer(first)).status_code == 200
    assert _log(db, "panel.marking_time") == [REASON, REASON]
    assert _log(db, "panel.judge_time") == [REASON]


def test_a_super_admin_corrects_a_judges_mark_with_a_reason_and_it_is_kept(client, day, db):
    _open(client, day)
    judge = day["judges"][0]
    _, cell = _first_cell(client, day, judge)
    assert client.put("/api/marks", json={**cell, "value": "5"}, headers=bearer(judge)).status_code == 200
    correction = {**cell, "assessor_id": str(judge.id), "value": "4", "reason": "The judge asked: 4, not 5."}
    # Only a super admin, always with a reason.
    assert client.put("/api/marks/correction", json=correction, headers=bearer(day["coordinator"])).status_code == 403
    assert client.put("/api/marks/correction", json={**correction, "reason": ""}, headers=bearer(day["admin"])).status_code == 422
    assert client.put("/api/marks/correction", json=correction, headers=bearer(day["admin"])).status_code == 200
    mark = db.scalar(select(Mark).where(Mark.assessor_id == judge.id, Mark.student_id == cell["student_id"]))
    db.refresh(mark)
    assert mark.value == Decimal("4.00")
    revision = db.scalar(select(MarkRevision).where(MarkRevision.mark_id == mark.id))
    assert (revision.old_value, revision.new_value, revision.changed_by) == (Decimal("5.00"), Decimal("4.00"), day["admin"].id)
    assert _log(db, "marks.correct", cell["team_id"]) == ["The judge asked: 4, not 5."]
    marks = client.get(f"/api/phases/{cell['phase_id']}/teams/{cell['team_id']}/all-marks", headers=bearer(day["admin"])).json()
    assert marks["marks"][0]["history"][0]["reason"] == "The judge asked: 4, not 5."
    assert client.get(f"/api/phases/{cell['phase_id']}/teams/{cell['team_id']}/all-marks", headers=bearer(judge)).status_code == 403
    # Nobody enters a mark the judge never gave.
    other = {**correction, "assessor_id": str(day["judges"][1].id)}
    assert client.put("/api/marks/correction", json=other, headers=bearer(day["admin"])).status_code == 404
    # A closed phase can still be corrected (the database lets it through for this change only).
    client.post(f"/api/phases/{cell['phase_id']}/state", json={"action": "close"}, headers=bearer(day["dept_admin"]))
    assert client.put("/api/marks/correction", json={**correction, "value": "3"}, headers=bearer(day["admin"])).status_code == 200
    # After publishing a super admin can still correct (logged); students see it when the phase is published again.
    client.post(f"/api/phases/{cell['phase_id']}/publish", json={"confirm": day["phase"]["name"]}, headers=bearer(day["admin"]))
    later = client.put("/api/marks/correction", json={**correction, "value": "2"}, headers=bearer(day["admin"]))
    assert later.status_code == 200 and later.json()["publish_again"] is True
    assert len(_log(db, "marks.correct", cell["team_id"])) == 3


def test_reopening_hides_published_results_from_students_until_the_next_publish(client, day):
    _open(client, day)
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    for judge in day["judges"]:
        sheet = client.get(f"/api/phases/{phase_id}/teams/{team_id}/sheet", headers=bearer(judge)).json()
        mark_all(client, judge, day, sheet, lambda c: Decimal(c["max_marks"]) - 1)
    client.post(f"/api/phases/{phase_id}/state", json={"action": "close"}, headers=bearer(day["dept_admin"]))
    client.post(f"/api/phases/{phase_id}/publish", json={"confirm": day["phase"]["name"]}, headers=bearer(day["admin"]))
    student = day["students"][0]
    assert len(client.get("/api/me/results", headers=bearer(student)).json()["phases"]) == 1
    reopen = {"action": "reopen", "reason": "A judge's marks need a correction."}
    assert client.post(f"/api/phases/{phase_id}/state", json=reopen, headers=bearer(day["admin"])).status_code == 200
    assert client.get("/api/me/results", headers=bearer(student)).json()["phases"] == []
    client.post(f"/api/phases/{phase_id}/state", json={"action": "close"}, headers=bearer(day["dept_admin"]))
    client.post(
        f"/api/phases/{phase_id}/publish", json={"confirm": day["phase"]["name"], "reason": "Corrected."}, headers=bearer(day["admin"])
    )
    assert len(client.get("/api/me/results", headers=bearer(student)).json()["phases"]) == 1


def test_the_results_table_shows_panel_and_attendance_and_never_fills_in_marks(client, day):
    _open(client, day)
    phase_id, team_id = day["phase"]["id"], day["team"]["id"]
    student = day["students"][0]
    judge = day["judges"][0]
    attendance = {"phase_id": phase_id, "team_id": team_id, "student_id": str(student.id), "status": "absent"}
    assert client.put("/api/attendance", json=attendance, headers=bearer(judge)).status_code == 204
    table = client.get(f"/api/phases/{phase_id}/results-table", headers=bearer(day["dept_admin"])).json()
    assert table["head"][:6] == ["Group", "Team", "Panel", "Roll number", "Name", "Attendance"]
    rows = {row[3]: row for row in table["rows"]}
    assert rows[student.roll_no][5] == "Absent" and rows[student.roll_no][-1] == "Absent, awaiting guide's marks"
    code = rows[student.roll_no][1]
    assert rows[student.roll_no][0] == (int(code.rsplit("-", 1)[-1]) if code.rsplit("-", 1)[-1].isdigit() else None)
    others = [row for roll, row in rows.items() if roll != student.roll_no]
    assert others and all(row[5] == "Not marked" and row[-3] is None and row[-1] == "Awaiting marks" for row in others)
    assert all(row[2] != "No panel" for row in table["rows"])
    assert client.get(f"/api/phases/{phase_id}/results-table", headers=bearer(student)).status_code == 403
    # Leave is its own state: no marks, never a zero, and it reads as leave, not absence.
    assert client.put("/api/attendance", json={**attendance, "status": "leave"}, headers=bearer(judge)).status_code == 204
    table = client.get(f"/api/phases/{phase_id}/results-table", headers=bearer(day["dept_admin"])).json()
    row = next(row for row in table["rows"] if row[3] == student.roll_no)
    assert row[5] == "On leave" and row[-1] == "On leave, awaiting guide's marks" and row[-3] is None
    live = client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["dept_admin"])).json()
    mine = next(r for r in live if r["student_id"] == str(student.id))
    assert mine["absent"] and mine["on_leave"] and mine["total"] is None


def test_a_judges_role_reads_as_the_panel_and_phase_not_an_id(client, day):
    roles = client.get("/api/me", headers=bearer(day["judges"][0])).json()["person"]["roles"]
    panel = next(r for r in roles if r["scope_type"] == "panel")
    assert panel["scope_label"] == f"{day['plan']['panels'][0]['name']} · {day['phase']['name']}"
    assert panel["scope_id"] not in panel["scope_label"]


def test_the_department_advises_everyone_marking_and_one_panel_and_judges_see_it(client, day, db):
    _open(client, day)
    phase_id, panel = day["phase"]["id"], day["panel_id"]
    judge = day["judges"][0]
    part = next(c for c in day["plan"]["rubric"] if c["criteria"])
    top = min(float(k["max_marks"]) for k in part["criteria"])
    advice = {
        "note": "Most teams deserve 60 to 80 percent. Explain any mark below 2 in the remark.",
        "ranges": [{"component_id": part["id"], "min": "2", "max": str(top - 1)}],
    }
    url = f"/api/phases/{phase_id}/marking-guidance"
    # Planners and the dean advise; judges do not. A range must make sense and stay within each criterion's maximum.
    assert client.put(url, json=advice, headers=bearer(judge)).status_code == 403
    assert (
        client.put(
            url, json={**advice, "ranges": [{"component_id": part["id"], "min": "4", "max": "3"}]}, headers=bearer(day["coordinator"])
        ).status_code
        == 422
    )
    too_high = {**advice, "ranges": [{"component_id": part["id"], "max": str(top + 1)}]}
    assert client.put(url, json=too_high, headers=bearer(day["coordinator"])).status_code == 422
    plan = client.put(url, json=advice, headers=bearer(day["coordinator"])).json()
    assert plan["phase"]["marking_note"] == advice["note"] and plan["can_guide"] is True
    assert all(Decimal(k["advised_min"]) == 2 for k in next(c for c in plan["rubric"] if c["id"] == part["id"])["criteria"])
    assert client.put(url, json=advice, headers=bearer(day["coordinator"])).status_code == 422  # nothing changed
    # One panel only.
    note = {"note": "Panel 1: the external examiner joins at 3 pm; do not submit before then."}
    assert client.put(f"/api/panels/{panel}/marking-note", json=note, headers=bearer(judge)).status_code == 403
    plan = client.put(f"/api/panels/{panel}/marking-note", json=note, headers=bearer(day["coordinator"])).json()
    assert plan["panels"][0]["marking_note"] == note["note"]
    # The judge sees both on their home and on the sheet, with the advised range per criterion; they were told.
    home = client.get("/api/judge/panels", headers=bearer(judge)).json()[0]
    assert (home["marking_note"], home["panel_note"]) == (advice["note"], note["note"])
    sheet = client.get(f"/api/phases/{phase_id}/teams/{day['team']['id']}/sheet", headers=bearer(judge)).json()
    assert sheet["phase"]["marking_note"] == advice["note"] and sheet["panel_note"] == note["note"]
    advised = next(c for c in sheet["components"] if c["id"] == part["id"])["criteria"][0]
    assert Decimal(advised["advised_min"]) == 2 and Decimal(advised["advised_max"]) == Decimal(str(top - 1))
    # Advice, not a limit: a mark outside the range is still saved.
    cell = {
        "phase_id": phase_id,
        "team_id": day["team"]["id"],
        "criterion_id": advised["id"],
        "student_id": sheet["students"][0]["id"],
        "value": "1",
    }
    assert client.put("/api/marks", json=cell, headers=bearer(judge)).status_code == 200
    kinds = db.execute(text("SELECT kind FROM notification WHERE person_id = :p"), {"p": judge.id}).scalars().all()
    assert {"phase.marking_guidance", "panel.marking_guidance"} <= set(kinds)
    assert len(_log(db, "phase.marking_guidance")) == 1 and len(_log(db, "panel.marking_guidance")) == 1
