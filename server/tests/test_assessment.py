"""An assessment day end to end (Phase 4): rubric, panel, marking, submit, revise with a reason, close, publish."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import AuditLog, Job, MarkRevision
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
                if student["attendance"] == "absent":
                    continue
                body = {
                    "phase_id": day["phase"]["id"],
                    "team_id": day["team"]["id"],
                    "criterion_id": criterion["id"],
                    "student_id": student["id"],
                    "value": str(value_for(criterion)),
                }
                assert client.put("/api/marks", json=body, headers=bearer(person)).status_code == 200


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
    assert [c["name"] for c in supervisor_sheet["components"]] == ["Supervisor"]
    mark_all(client, day["supervisor"], day, supervisor_sheet, lambda c: c["max_marks"])
    live = {r["name"]: r for r in client.get(f"/api/phases/{phase_id}/teams/{team_id}/results", headers=bearer(day["coordinator"])).json()}
    present = live[sheet["students"][1]["name"]]
    # Semester 5 (version 2): two judges (9 and 8 of 10) average 8.5 on each of 4 criteria; the guide's full 10.
    assert present["complete"] and Decimal(present["total"]) == Decimal("8.5") * 4 + 10
    assert live[absent["name"]]["absent"] and live[absent["name"]]["total"] is None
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
    assert len(phases) == 1 and Decimal(phases[0]["total"]) == Decimal("44.00")
    assert phases[0]["breakdown"]["components"][0]["remarks"][0]["remark"] == "Clear problem, weak literature."
    # Semesters 6 and 7 are not published yet: no Phase I total.
    assert mine["totals"]["phase_one"]["total"] is None


def test_a_judge_who_mentors_the_team_does_not_mark_it(client, day):
    client.post(f"/api/panels/{day['panel_id']}/judges", json={"person_id": str(day["supervisor"].id)}, headers=bearer(day["coordinator"]))
    sheet = client.get(f"/api/phases/{day['phase']['id']}/teams/{day['team']['id']}/sheet", headers=bearer(day["supervisor"])).json()
    assert [c["name"] for c in sheet["components"]] == ["Supervisor"]
    plan = client.get(f"/api/phases/{day['phase']['id']}/plan", headers=bearer(day["coordinator"])).json()
    assert any("mentors" in conflict for conflict in plan["conflicts"])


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
    sheet = client.get(f"/api/phases/{phase_id}/teams/{team_id}/sheet", headers=bearer(day["supervisor"])).json()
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
        return [j for j in jobs if j.payload["subject"].endswith(f"at {day['phase']['name']}")]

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
