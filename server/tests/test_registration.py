"""Registration (docs/plan/07): account requests, windows, team requests, tracking, messages; plus the results export and
panel clashes added with them."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select
from test_assessment import day  # noqa: F401  (fixture)
from test_events import told

from app.auth import GoogleIdentity
from app.emails import rich
from app.errors import ApiError
from app.ids import uuid7
from app.models import AuditLog, Committee, Job, Person, Team, TeamMember
from app.services import registration
from conftest import bearer
from test_teams import form as form_team
from test_teams import run_for

NOW = datetime.now(UTC)


def token_for(email, name="Asha Verma"):
    return {"Authorization": f"Bearer {registration.issue_token(GoogleIdentity(email=email, name=name, sub=''))['token']}"}


def open_window(client, actor, run, kind, days=7):
    body = {
        "opens_at": (NOW - timedelta(hours=1)).isoformat(),
        "closes_at": (NOW + timedelta(days=days)).isoformat(),
        "note": "Semester start",
    }
    response = client.put(f"/api/registration/windows/{run.id}/{kind}", json=body, headers=bearer(actor))
    assert response.status_code == 200, response.text
    return response


def form(department, section, **values):
    return {
        "name": "Asha Verma",
        "roll_no": "2300290100777",
        "phone": "98765 43210",
        "department_id": department.id,
        "batch_id": str(section.batch_id),
        "section_id": str(section.id),
        **values,
    }


def test_a_student_registers_and_staff_approve(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    admin = make.staff("dept_admin", department)
    email = f"asha.{datetime.now().microsecond}@kiet.edu"
    me = token_for(email)

    # Closed until the department opens it.
    assert client.put("/api/registration/me", json=form(department, section), headers=me).json()["code"] == "registration_closed"
    assert client.get("/api/registration/me", headers=me).json()["open"] == [] or all(
        b["batch_id"] != str(section.batch_id) for b in client.get("/api/registration/me", headers=me).json()["open"]
    )
    open_window(client, admin, run, "account")
    status = client.get("/api/registration/me", headers=me).json()
    assert any(b["batch_id"] == str(section.batch_id) for b in status["open"])

    # A roll number that already has an account is refused; a good request waits for approval.
    taken = make.person("student", department, section)
    assert (
        client.put("/api/registration/me", json=form(department, section, roll_no=taken.roll_no), headers=me).json()["code"] == "roll_taken"
    )
    sent = client.put("/api/registration/me", json=form(department, section), headers=me).json()
    assert sent["registration"]["status"] == "pending" and sent["registration"]["phone"] == "+919876543210"
    assert db.scalar(select(Person).where(Person.email == email)) is None
    # A bad token is refused; staff of another department see nothing and cannot decide.
    assert client.get("/api/registration/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    other = make.staff("dept_admin", make.department())
    assert client.get("/api/registrations", headers=bearer(other)).json() == []
    request_id = sent["registration"]["id"]
    assert (
        client.post("/api/registrations/decide", json={"ids": [request_id], "decision": "approve"}, headers=bearer(other)).status_code
        == 403
    )

    # Rejecting needs a reason; the student corrects and sends again; approving creates the person, who can sign in.
    short = client.post(
        "/api/registrations/decide", json={"ids": [request_id], "decision": "reject", "reason": "no"}, headers=bearer(admin)
    )
    assert short.json()["code"] == "reason_required"
    pending = client.get("/api/registrations", headers=bearer(admin)).json()
    assert [r["email"] for r in pending] == [email]
    waiting = {w["key"]: w["count"] for w in client.get("/api/me/waiting", headers=bearer(admin)).json()}
    assert waiting.get("registrations") == 1
    rejected = {"ids": [request_id], "decision": "reject", "reason": "Your section is B, not the one you chose."}
    assert client.post("/api/registrations/decide", json=rejected, headers=bearer(admin)).status_code == 200
    again = client.put("/api/registration/me", json=form(department, section, name="Asha  Verma"), headers=me).json()
    assert again["registration"]["status"] == "pending" and again["registration"]["name"] == "Asha Verma"
    assert (
        client.post("/api/registrations/decide", json={"ids": [request_id], "decision": "approve"}, headers=bearer(admin)).status_code
        == 200
    )
    db.expire_all()
    person = db.scalar(select(Person).where(Person.email == email))
    assert person.kind == "student" and person.roll_no == "2300290100777" and person.section_id == section.id
    assert client.get("/api/me", headers=bearer(person)).status_code == 200
    assert db.scalar(select(Job).where(Job.kind == "email.send", Job.payload["to"].astext == email).limit(1)) is not None
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(request_id))))
    assert {"registration.submit", "registration.reject", "registration.approve"} <= actions
    # Approved: the form is closed to them, and starting again says they have an account.
    assert client.put("/api/registration/me", json=form(department, section), headers=me).json()["code"] == "already_registered"
    with pytest.raises(ApiError) as refused:
        registration.start(db, GoogleIdentity(email=email, name="", sub=""))
    assert refused.value.code == "already_registered"


def test_a_class_coordinator_decides_only_their_section(client, make):
    department = make.department()
    mine, theirs = make.section(department, year=2023), make.section(department, year=2023)
    run = run_for(make, mine)
    open_window(client, make.staff("dept_admin", department), run, "account")
    coordinator = make.person("faculty", department)
    make.role(coordinator, "class_coordinator", "section", mine.id)
    ids = []
    for section, roll in ((mine, "R0001AAA"), (theirs, "R0002BBB")):
        email = f"s{roll.lower()}{datetime.now().microsecond}@kiet.edu"
        ids.append(
            client.put("/api/registration/me", json=form(department, section, roll_no=roll), headers=token_for(email)).json()[
                "registration"
            ]["id"]
        )
    assert [r["id"] for r in client.get("/api/registrations", headers=bearer(coordinator)).json()] == [ids[0]]
    assert (
        client.post("/api/registrations/decide", json={"ids": ids, "decision": "approve"}, headers=bearer(coordinator)).status_code == 403
    )
    assert (
        client.post("/api/registrations/decide", json={"ids": [ids[0]], "decision": "approve"}, headers=bearer(coordinator)).status_code
        == 200
    )


def test_students_ask_for_a_team_and_the_coordinator_approves(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section, team_min=3, team_max=3)
    coordinator = make.staff("project_coordinator", department)
    leader, ana, ben, cal = (make.person("student", department, section) for _ in range(4))
    rolls = [ana.roll_no, ben.roll_no]

    closed = client.post("/api/team-requests", json={"run_id": str(run.id), "members": rolls}, headers=bearer(leader))
    assert closed.json()["code"] == "registration_closed"
    open_window(client, coordinator, run, "team")
    # A leader from another department cannot lead this department's team (C25).
    elsewhere = make.department()
    outsider = make.person("student", elsewhere, make.section(elsewhere, year=2023))
    assert (
        client.post("/api/team-requests", json={"run_id": str(run.id), "members": rolls}, headers=bearer(outsider)).json()["code"]
        == "leader_department"
    )
    created = client.post(
        "/api/team-requests", json={"run_id": str(run.id), "members": rolls, "title": "Crop disease detector"}, headers=bearer(leader)
    )
    assert created.status_code == 201, created.text
    request = created.json()
    assert [m["status"] for m in request["members"] if not m["is_leader"]] == ["invited", "invited"]
    assert told(db, ana, "team_request.invited")
    # Sending before everyone accepts is refused; a decline must be removed first.
    assert client.post(f"/api/team-requests/{request['id']}/submit", headers=bearer(leader)).json()["code"] == "waiting"
    client.post(f"/api/team-requests/{request['id']}/respond", json={"accept": True}, headers=bearer(ana))
    client.post(f"/api/team-requests/{request['id']}/respond", json={"accept": False}, headers=bearer(ben))
    assert client.post(f"/api/team-requests/{request['id']}/submit", headers=bearer(leader)).json()["code"] == "declined"
    # Ana has accepted this one, so she cannot lead or accept another in the run.
    assert (
        client.post("/api/team-requests", json={"run_id": str(run.id), "members": [cal.roll_no]}, headers=bearer(ana)).json()["code"]
        == "in_another_request"
    )
    changed = client.put(
        f"/api/team-requests/{request['id']}",
        json={"members": [ana.roll_no, cal.roll_no], "title": "Crop disease detector"},
        headers=bearer(leader),
    ).json()
    assert {m["name"]: m["status"] for m in changed["members"]} == {leader.name: "accepted", ana.name: "accepted", cal.name: "invited"}
    client.post(f"/api/team-requests/{request['id']}/respond", json={"accept": True}, headers=bearer(cal))
    assert client.post(f"/api/team-requests/{request['id']}/submit", headers=bearer(leader)).json()["status"] == "submitted"
    assert told(db, coordinator, "team_request.submitted")
    assert [r["id"] for r in client.get("/api/team-requests", headers=bearer(coordinator)).json()] == [request["id"]]

    # Students cannot approve; the coordinator does, and the team is formed with the leader leading.
    assert client.post(f"/api/team-requests/{request['id']}/approve", json={}, headers=bearer(leader)).status_code == 403
    approved = client.post(f"/api/team-requests/{request['id']}/approve", json={}, headers=bearer(coordinator)).json()
    assert approved["status"] == "approved" and approved["team_code"]
    db.expire_all()
    team = db.get(Team, approved["team_id"])
    assert team.title == "Crop disease detector" and team.department_id == department.id
    members = {m.person_id: m.role for m in db.scalars(select(TeamMember).where(TeamMember.team_id == team.id))}
    assert members == {leader.id: "leader", ana.id: "member", cal.id: "member"}
    assert told(db, cal, "team.formed")

    # Tracking: three in a team, Ben without one; the export lists everyone.
    board = client.get(f"/api/registration/tracking/{run.id}", headers=bearer(coordinator)).json()
    assert (board["counts"]["in_team"], board["counts"]["no_team"]) == (3, 1)
    sheet = load_workbook(
        BytesIO(client.get(f"/api/registration/tracking/{run.id}/students.xlsx", headers=bearer(coordinator)).content)
    ).active
    assert {row[1] for row in sheet.iter_rows(min_row=4, values_only=True)} == {p.name for p in (leader, ana, ben, cal)}

    # A message to the run's students without a team reaches Ben alone; another department's admin cannot send it.
    audience = {"kind": "run_no_team", "run_id": str(run.id)}
    assert client.post("/api/messages/preview", json=audience, headers=bearer(coordinator)).json()["recipients"] == 1
    other = make.staff("dept_admin", elsewhere)
    body = {"audience": audience, "title": "Register your team", "body": "Team registration closes on Friday."}
    assert client.post("/api/messages", json=body, headers=bearer(other)).status_code == 403
    sent = client.post("/api/messages", json=body, headers=bearer(coordinator))
    assert sent.status_code == 201 and sent.json()["recipients"] == 1
    assert told(db, ben, "message") and not told(db, ana, "message")
    listed = client.get("/api/messages", headers=bearer(coordinator)).json()[0]
    assert listed["title"] == "Register your team" and listed["kind"] == "message"


def test_a_rejected_or_withdrawn_request_frees_its_members(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section, team_min=2, team_max=3)
    coordinator = make.staff("project_coordinator", department)
    leader, mate = make.person("student", department, section), make.person("student", department, section)
    open_window(client, coordinator, run, "team")
    request = client.post("/api/team-requests", json={"run_id": str(run.id), "members": [mate.roll_no]}, headers=bearer(leader)).json()
    client.post(f"/api/team-requests/{request['id']}/respond", json={"accept": True}, headers=bearer(mate))
    client.post(f"/api/team-requests/{request['id']}/submit", headers=bearer(leader))
    assert (
        client.post(f"/api/team-requests/{request['id']}/reject", json={"reason": "Too short"}, headers=bearer(coordinator)).status_code
        == 422
    )
    rejected = client.post(
        f"/api/team-requests/{request['id']}/reject",
        json={"reason": "Pick a teammate from your own batch list."},
        headers=bearer(coordinator),
    )
    assert rejected.json()["status"] == "rejected" and told(db, mate, "team_request.rejected")
    # Free again: the mate leads a new request, and withdraws it.
    again = client.post("/api/team-requests", json={"run_id": str(run.id), "members": [leader.roll_no]}, headers=bearer(mate)).json()
    assert client.post(f"/api/team-requests/{again['id']}/withdraw", headers=bearer(mate)).json()["status"] == "withdrawn"
    mine = client.get("/api/team-requests/mine", headers=bearer(mate)).json()
    assert {r["status"] for r in mine["requests"]} == {"rejected", "withdrawn"} and mine["runs"][0]["open"] is True


def test_approving_a_mini_team_can_set_its_steering_committee(client, make, db):
    department, elsewhere = make.department(), make.department()
    section = make.section(department, year=2024)
    run = run_for(make, section, programme="mini", team_min=2, team_max=3)
    coordinator = make.staff("project_coordinator", department)
    leader, mate = make.person("student", department, section), make.person("student", department, section)
    ours, theirs = (
        make._save(Committee(id=uuid7(), department_id=d.id, programme="mini", kind="steering", name=f"Steering {d.code}"))
        for d in (department, elsewhere)
    )
    open_window(client, coordinator, run, "team")
    request = client.post("/api/team-requests", json={"run_id": str(run.id), "members": [mate.roll_no]}, headers=bearer(leader)).json()
    client.post(f"/api/team-requests/{request['id']}/respond", json={"accept": True}, headers=bearer(mate))
    client.post(f"/api/team-requests/{request['id']}/submit", headers=bearer(leader))
    # Only one of the team's department's Mini steering committees; another department's is refused and nothing changes.
    refused = client.post(f"/api/team-requests/{request['id']}/approve", json={"committee_id": str(theirs.id)}, headers=bearer(coordinator))
    assert refused.status_code == 422
    assert client.get("/api/team-requests", headers=bearer(coordinator)).json()[0]["status"] == "submitted"
    approved = client.post(f"/api/team-requests/{request['id']}/approve", json={"committee_id": str(ours.id)}, headers=bearer(coordinator))
    assert approved.status_code == 200, approved.text
    db.expire_all()
    assert db.get(Team, approved.json()["team_id"]).committee_id == ours.id

    # A message to chosen teams reaches their members; another department's admin cannot send to them.
    audience = {"kind": "teams", "team_ids": [approved.json()["team_id"]]}
    preview = client.post("/api/messages/preview", json=audience, headers=bearer(coordinator)).json()
    assert preview["recipients"] == 2 and preview["label"] == f"Teams {approved.json()['team_code']}"
    assert client.post("/api/messages/preview", json=audience, headers=bearer(make.staff("dept_admin", elsewhere))).status_code == 403


def test_closing_a_window_stops_registration(client, make):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    admin = make.staff("dept_admin", department)
    open_window(client, admin, run, "account")
    assert client.post(f"/api/registration/windows/{run.id}/account/close", headers=bearer(admin)).status_code == 200
    me = token_for(f"late{datetime.now().microsecond}@kiet.edu")
    assert client.put("/api/registration/me", json=form(department, section), headers=me).json()["code"] == "registration_closed"
    row = next(w for w in client.get("/api/registration/windows", headers=bearer(admin)).json() if w["run_id"] == str(run.id))
    assert row["account"]["state"] == "closed" and row["can_edit"] is True
    student = make.person("student", department, section)
    assert client.get("/api/registration/windows", headers=bearer(student)).status_code == 403


def test_results_export_and_panel_clashes(client, day, db):  # noqa: F811
    phase_id = day["phase"]["id"]
    sheet = load_workbook(BytesIO(client.get(f"/api/phases/{phase_id}/results.xlsx", headers=bearer(day["dept_admin"])).content)).active
    rows = [row for row in sheet.iter_rows(min_row=5, values_only=True) if row[0]]
    assert len(rows) == 3 and {row[-1] for row in rows} == {"Awaiting marks"} and all(row[-3] is None for row in rows)
    student = day["students"][0]
    assert client.get(f"/api/phases/{phase_id}/results.xlsx", headers=bearer(student)).status_code == 403
    # Two panels at once in one room, sharing a judge: both clashes are reported.
    coordinator = day["coordinator"]
    room = client.post(
        "/api/rooms", json={"building": "CS block", "name": f"Lab {datetime.now().microsecond}"}, headers=bearer(day["admin"])
    ).json()
    at = (NOW + timedelta(days=3)).replace(microsecond=0).isoformat()
    for name in ("Panel B", "Panel C"):
        plan = client.post(
            f"/api/phases/{phase_id}/panels", json={"name": name, "room_id": room["id"], "starts_at": at}, headers=bearer(coordinator)
        ).json()
        panel = next(p for p in plan["panels"] if p["name"] == name)
        client.post(f"/api/panels/{panel['id']}/judges", json={"person_id": str(day["judges"][0].id)}, headers=bearer(coordinator))
    clashes = client.get(f"/api/phases/{phase_id}/plan", headers=bearer(coordinator)).json()["clashes"]
    assert any("CS block" in c for c in clashes) and any(day["judges"][0].name in c for c in clashes)


def test_message_marks_are_formatting_and_nothing_else():
    html = rich.to_html(
        "Meet on **Friday** at *10 am*.\n- Bring the report\n- Bring the slides\n1. First\n2. Second\n"
        "See [the schedule](/schedule/) or [this](javascript:alert(1)) <script>x</script>",
        "https://portal.example",
    )
    assert "<strong>Friday</strong>" in html and "<em>10 am</em>" in html
    assert html.count("<li") == 4 and "<ul" in html and "<ol" in html
    assert "href='https://portal.example/schedule/'" in html
    # Only web, mail and portal links; typed HTML stays text.
    assert "href='javascript" not in html and "<script>" not in html and "&lt;script&gt;" in html
    text = rich.to_text("A **bold** [link](/team/)\n- one\n- two", "https://portal.example")
    assert text == ["A bold link (https://portal.example/team/)", "• one\n• two"]


def test_a_guide_messages_their_teams_sees_the_email_first_and_replies_reach_them(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(4)]
    ours = form_team(client, coordinator, run, students[:2]).json()
    theirs = form_team(client, coordinator, run, students[2:]).json()
    guide = make.person("faculty", department)
    assigned = client.post(
        f"/api/teams/{ours['id']}/mentors", json={"person_id": str(guide.id), "kind": "supervisor"}, headers=bearer(coordinator)
    )
    assert assigned.status_code == 200, assigned.text

    mine = {"kind": "teams", "team_ids": [ours["id"]]}
    draft = {"title": "Review on Friday", "body": "Meet on **Friday**.\n- Bring the report\n<b>x</b>", "link": "/team/"}
    # Only the teams they guide: not another team, not the department.
    assert (
        client.post(
            "/api/messages/email-preview", json={**draft, "audience": {"kind": "teams", "team_ids": [theirs["id"]]}}, headers=bearer(guide)
        ).status_code
        == 403
    )
    assert (
        client.post("/api/messages/preview", json={"kind": "department", "department_id": department.id}, headers=bearer(guide)).status_code
        == 403
    )
    assert client.post("/api/messages/email-preview", json=draft, headers=bearer(students[0])).status_code == 403

    # The preview is the email itself: formatting, the first recipient's greeting, and replies to the guide.
    preview = client.post("/api/messages/email-preview", json={**draft, "audience": mine}, headers=bearer(guide))
    assert preview.status_code == 200, preview.text
    shown = preview.json()
    assert shown["recipients"] == 2 and shown["reply_to"] == guide.email
    assert "<strong>Friday</strong>" in shown["html"] and "<li" in shown["html"] and "&lt;b&gt;x&lt;/b&gt;" in shown["html"]
    assert f"Reply to this email to reach {guide.name}." in shown["html"] and "do not reply" not in shown["html"]
    assert shown["greeting_name"] == sorted(s.name for s in students[:2])[0]
    assert client.post("/api/messages/email-preview", json={**draft, "title": "Hi"}, headers=bearer(guide)).status_code == 422

    # A test goes to the guide alone and is logged, but is not a message in the history.
    before = db.scalar(select(func.count()).select_from(Job))
    tested = client.post("/api/messages/test", json=draft, headers=bearer(guide))
    assert tested.status_code == 200 and tested.json()["to"] == guide.email
    db.expire_all()
    test_job = db.scalars(select(Job).order_by(Job.id.desc()).limit(1)).one()
    assert db.scalar(select(func.count()).select_from(Job)) == before + 1
    assert test_job.payload["to"] == guide.email and test_job.payload["subject"] == "[Test] Review on Friday"
    assert db.scalars(select(AuditLog).where(AuditLog.action == "message.test", AuditLog.actor_id == guide.id)).first()
    assert client.get("/api/messages", headers=bearer(guide)).json() == []

    # Sent: both members get it, each email carries the guide as Reply-To, and the log names the guide's role.
    sent = client.post("/api/messages", json={**draft, "audience": mine}, headers=bearer(guide))
    assert sent.status_code == 201 and sent.json()["recipients"] == 2
    assert told(db, students[0], "message") and not told(db, students[2], "message")
    mails = [j for j in db.scalars(select(Job).where(Job.kind == "email.send")) if j.payload["subject"] == "Review on Friday"]
    assert len(mails) == 2 and all(guide.email in j.payload["reply_to"] and "<strong>Friday</strong>" in j.payload["html"] for j in mails)
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "message.send", AuditLog.actor_id == guide.id)).one()
    assert entry.actor_role == "mentor"
    assert [m["title"] for m in client.get("/api/messages", headers=bearer(guide)).json()] == ["Review on Friday"]
