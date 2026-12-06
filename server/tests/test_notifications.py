"""Notifications (Phase 2 step 8): who hears about what, once, and only their own bell."""

import uuid

from sqlalchemy import select

from app.ids import uuid7
from app.models import Committee, Job, Notification
from conftest import bearer
from test_bank import complete
from test_teams import approved_entry, form, run_for


def test_team_events_reach_students_and_mentors_once_with_an_email(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(2)]
    supervisor = make.person("faculty", department)
    team = form(client, coordinator, run, students).json()
    entry = approved_entry(make, department)
    client.post(
        f"/api/teams/{team['id']}/allocate",
        json={"bank_entry_id": str(entry.id), "supervisor_id": str(supervisor.id)},
        headers=bearer(coordinator),
    )
    bell = client.get("/api/notifications", headers=bearer(students[0])).json()
    titles = [item["title"] for item in bell["items"]]
    assert f"You are in team {team['code']}" in titles
    assert f"Your project: {entry.title}" in titles
    assert bell["unread"] == len(titles)
    assert bell["items"][0]["link"] == f"/team/?id={team['id']}"
    mentor_bell = client.get("/api/notifications", headers=bearer(supervisor)).json()
    assert any(item["link"] == f"/staff/team/?id={team['id']}" for item in mentor_bell["items"])
    # The coordinator who made the changes is not notified of their own work.
    assert client.get("/api/notifications/unread", headers=bearer(coordinator)).json() == {"unread": 0}
    emails = db.scalars(select(Job).where(Job.kind == "email.send", Job.payload["to"].astext == str(students[0].email))).all()
    assert len(emails) == len(titles)


def test_reading_marks_only_your_own(client, make, db):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(2)]
    form(client, coordinator, run, students)
    first = client.get("/api/notifications", headers=bearer(students[0])).json()["items"][0]
    assert client.post(f"/api/notifications/{first['id']}/read", headers=bearer(students[1])).status_code == 404
    assert client.post(f"/api/notifications/{first['id']}/read", headers=bearer(students[0])).json() == {"unread": 0}
    assert client.get("/api/notifications/unread", headers=bearer(students[1])).json() == {"unread": 1}
    client.post("/api/notifications/read-all", headers=bearer(students[1]))
    assert db.scalar(select(Notification).where(Notification.person_id == students[1].id, Notification.read_at.is_(None))) is None


def test_a_recommended_mini_topic_tells_the_dean(client, make):
    department = make.department()
    committee = make._save(
        Committee(id=uuid7(), department_id=department.id, programme="mini", kind="steering", name=f"C {uuid.uuid4().hex[:5]}")
    )
    member = make.person("faculty", department)
    make.role(member, "committee_member", "committee", committee.id)
    dean = make.staff("dean", department)
    student = make.person("student", department)
    topic = client.post("/api/bank", json=complete(programme="mini", committee_id=str(committee.id)), headers=bearer(student)).json()
    client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student))
    client.post(f"/api/bank/{topic['id']}/review", json={"decision": "approve"}, headers=bearer(member))
    dean_bell = client.get("/api/notifications", headers=bearer(dean)).json()["items"]
    assert [item["kind"] for item in dean_bell] == ["bank.dean_step"]
    student_bell = client.get("/api/notifications", headers=bearer(student)).json()["items"]
    assert student_bell[0]["title"] == f"{topic['code']} was recommended to the Dean"
    assert student_bell[0]["link"] == f"/bank/entry/?id={topic['id']}"
