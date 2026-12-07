"""Department events and the schedule (docs/plan/06-events-and-schedule.md)."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.ids import uuid7
from app.models import AuditLog, Notification, Panel, PanelSlot, Phase, Room, SubmissionSlot
from app.services import events
from conftest import bearer
from test_teams import form, run_for

SOON = datetime.now(UTC).replace(microsecond=0) + timedelta(days=5)


@pytest.fixture
def school(make):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(4)]
    return department, section, run, coordinator, students


def new_event(client, actor, department, **values):
    body = {"kind": "workshop", "title": "IPR awareness session", "department_id": department.id, "starts_at": SOON.isoformat()}
    return client.post("/api/events", json={**body, **values}, headers=bearer(actor))


def told(db, person, kind):
    db.expire_all()
    return list(db.scalars(select(Notification).where(Notification.person_id == person.id, Notification.kind == kind)))


def ids(response):
    return [item["id"] for item in response.json()]


def test_an_admin_publishes_an_event_and_the_department_is_told(client, make, school, db):
    department, _, run, coordinator, students = school
    elsewhere = make.department()
    outsider = make.person("student", elsewhere, make.section(elsewhere, year=2023))
    stranger = make.person("student", elsewhere, make.section(elsewhere, year=2023))
    # The outsider is in a team led from this department (C25): this department's events concern them too.
    form(client, coordinator, run, [students[0], outsider])
    assert new_event(client, students[0], department).status_code == 403
    assert new_event(client, make.staff("project_coordinator", elsewhere), department).status_code == 403
    created = new_event(client, coordinator, department, description="Bring your project proposal.")
    assert created.status_code == 201, created.text
    event = created.json()
    assert event["status"] == "draft" and event["can_manage"]
    assert event["audience"]["students"] == 5
    # A draft is the managers' only.
    assert client.get(f"/api/events/{event['id']}", headers=bearer(students[1])).status_code == 404
    assert event["id"] not in ids(client.get("/api/events", headers=bearer(students[1])))
    published = client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    assert published.status_code == 200 and published.json()["status"] == "published"
    assert client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator)).status_code == 409
    for person in [*students, outsider]:
        (note,) = told(db, person, "event.published")
        assert note.title == "Workshop: IPR awareness session" and note.link == f"/schedule/?event={event['id']}"
    assert told(db, stranger, "event.published") == []
    assert event["id"] in ids(client.get("/api/events", headers=bearer(outsider)))
    assert event["id"] not in ids(client.get("/api/events", headers=bearer(stranger)))
    assert client.get(f"/api/events/{event['id']}", headers=bearer(stranger)).status_code == 404
    seen = client.get(f"/api/events/{event['id']}", headers=bearer(students[2])).json()
    assert not seen["can_manage"] and "audience" not in seen
    log = db.scalar(select(AuditLog).where(AuditLog.action == "event.publish", AuditLog.entity_id == event["id"]))
    assert log.after["notified"] == 5 and log.department_id == department.id


def test_batch_and_programme_narrow_who_is_told(client, make, school, db):
    department, _, _, coordinator, students = school
    younger_section = make.section(department, year=2024)
    younger = make.person("student", department, younger_section)
    batch = client.get("/api/events/options", headers=bearer(coordinator)).json()["batches"]
    batch_2023 = next(b["id"] for b in batch if b["department_id"] == department.id and b["name"].endswith("2023"))
    event = new_event(client, coordinator, department, batch_id=batch_2023).json()
    assert event["audience"]["students"] == 4
    client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    assert told(db, younger, "event.published") == []
    assert len(told(db, students[3], "event.published")) == 1
    # Programme: only batches running a Mini Project (none in this department) hear about a Mini event.
    mini = new_event(client, coordinator, department, programme="mini").json()
    assert mini["audience"]["students"] == 0
    run_for(make, younger_section, "mini", team_min=2, team_max=3, team_preferred=2)
    again = client.get(f"/api/events/{mini['id']}", headers=bearer(coordinator)).json()
    assert again["audience"]["students"] == 1


def test_changes_after_publishing_need_a_reason_and_tell_everyone_once(client, make, school, db):
    department, _, _, coordinator, students = school
    event = new_event(client, coordinator, department).json()
    url = f"/api/events/{event['id']}"
    # A draft changes freely.
    assert (
        client.patch(url, json={"title": "IPR and prior-art search"}, headers=bearer(coordinator)).json()["title"]
        == "IPR and prior-art search"
    )
    client.post(f"{url}/publish", headers=bearer(coordinator))
    later = (SOON + timedelta(hours=2)).isoformat()
    refused = client.patch(url, json={"starts_at": later}, headers=bearer(coordinator))
    assert refused.status_code == 422 and refused.json()["code"] == "reason_required"
    moved = client.patch(url, json={"starts_at": later, "reason": "The seminar hall is booked that morning."}, headers=bearer(coordinator))
    assert moved.status_code == 200 and moved.json()["version"] == 2
    (note,) = told(db, students[0], "event.changed")
    assert note.title == "Changed: IPR and prior-art search" and "The seminar hall is booked" in note.body
    # Wording only: logged, nobody is told again.
    client.patch(url, json={"description": "Laptops welcome.", "reason": "Added what to bring along."}, headers=bearer(coordinator))
    assert len(told(db, students[0], "event.changed")) == 1
    other = make.section(department, year=2025)
    assert (
        client.patch(url, json={"batch_id": str(other.batch_id), "reason": "Wrong batch chosen."}, headers=bearer(coordinator)).status_code
        == 409
    )
    assert client.post(f"{url}/cancel", json={"reason": "short"}, headers=bearer(coordinator)).status_code == 422
    cancelled = client.post(f"{url}/cancel", json={"reason": "The speaker can't come this week."}, headers=bearer(coordinator))
    assert cancelled.json()["status"] == "cancelled"
    (note,) = told(db, students[1], "event.cancelled")
    assert "The speaker can't come" in note.body
    assert client.patch(url, json={"title": "Again"}, headers=bearer(coordinator)).status_code == 409
    # Cancelled events stay on the students' schedule, marked.
    listed = client.get("/api/events", headers=bearer(students[1])).json()
    assert next(item for item in listed if item["id"] == event["id"])["status"] == "cancelled"
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == event["id"])))
    assert {"event.create", "event.update", "event.publish", "event.cancel"} <= actions


def test_a_draft_cancelled_tells_nobody_and_past_events_are_not_published(client, make, school, db):
    department, _, _, coordinator, students = school
    draft = new_event(client, coordinator, department).json()
    client.post(f"/api/events/{draft['id']}/cancel", json={"reason": "Created by mistake, sorry."}, headers=bearer(coordinator))
    assert told(db, students[0], "event.cancelled") == []
    past = new_event(client, coordinator, department, starts_at=(datetime.now(UTC) - timedelta(hours=1)).isoformat()).json()
    assert client.post(f"/api/events/{past['id']}/publish", headers=bearer(coordinator)).status_code == 409
    bad = new_event(client, coordinator, department, ends_at=(SOON - timedelta(hours=1)).isoformat())
    assert bad.status_code == 422
    assert new_event(client, coordinator, department, link="http://meet.example").status_code == 422


def test_who_may_manage(client, make, school):
    department, _, _, coordinator, _ = school
    dean = make.staff("dean", department)
    admin = make.super_admin()
    teacher = make.person("faculty", department)
    assert new_event(client, dean, department).status_code == 201
    assert new_event(client, teacher, department).status_code == 403
    # University-wide events are a super admin's.
    assert new_event(client, coordinator, department, department_id=None).status_code == 403
    assert new_event(client, admin, department, department_id=None).status_code == 201
    options = client.get("/api/events/options", headers=bearer(coordinator)).json()
    assert [d["id"] for d in options["departments"]] == [department.id] and not options["university"]
    assert client.get("/api/events/options", headers=bearer(teacher)).status_code == 403
    # Staff of the department read its published events; drafts stay hidden from them.
    event = new_event(client, coordinator, department).json()
    assert event["id"] not in ids(client.get("/api/events", headers=bearer(teacher)))
    client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    assert event["id"] in ids(client.get("/api/events", headers=bearer(teacher)))


def presentation_setup(make, run, students_team_id):
    phase = make._save(Phase(id=uuid7(), programme_run_id=run.id, code="major_s5", name="Semester 5 assessment", state="draft"))
    room = make._save(Room(id=uuid7(), building="Block C", name=f"LT-{uuid.uuid4().hex[:4]}"))
    panel = make._save(Panel(id=uuid7(), phase_id=phase.id, room_id=room.id, name="Panel A", starts_at=SOON))
    make._save(PanelSlot(id=uuid7(), panel_id=panel.id, team_id=students_team_id, starts_at=SOON + timedelta(minutes=20), sort=0))
    return phase, room


def test_a_presentation_tells_each_team_its_slot_and_the_agenda_shows_it(client, make, school, db):
    department, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    form(client, coordinator, run, students[2:4])  # a team without a slot yet
    phase, room = presentation_setup(make, run, uuid.UUID(team["id"]))
    make._save(SubmissionSlot(id=uuid7(), phase_id=phase.id, kind="report", title="Synopsis", due_at=SOON - timedelta(days=1)))
    mentor = make.person("faculty", department)
    client.post(f"/api/teams/{team['id']}/mentors", json={"person_id": str(mentor.id), "kind": "supervisor"}, headers=bearer(coordinator))
    event = new_event(
        client, coordinator, department, kind="presentation", title="Synopsis presentations", phase_id=str(phase.id), notify_staff=True
    ).json()
    assert event["programme"] == "major" and event["batch_id"] == str(run.batch_id)
    assert event["audience"] == {"students": 4, "staff": 1}
    client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    (mine,) = told(db, students[0], "event.published")
    assert mine.title == "Your presentation: Synopsis presentations" and f"{room.building} {room.name}" in mine.body
    (theirs,) = told(db, students[2], "event.published")
    assert theirs.title == "Presentation: Synopsis presentations"
    (staff_note,) = told(db, mentor, "event.published")
    assert staff_note.link == f"/staff/event/?id={event['id']}"
    detail = client.get(f"/api/events/{event['id']}", headers=bearer(students[1])).json()
    assert [s["team"] for s in detail["my_slots"]] == [team["code"]]
    agenda = client.get("/api/me/agenda", headers=bearer(students[0])).json()
    kinds = [item["kind"] for item in agenda]
    assert kinds == ["deadline", "event", "slot"], agenda
    assert agenda[0]["title"] == "Submit: Synopsis" and agenda[2]["where"] == f"Panel A, {room.building} {room.name}"
    assert [item["kind"] for item in client.get("/api/me/agenda", headers=bearer(students[2])).json()] == ["deadline", "event"]
    assert client.get("/api/me/agenda", headers=bearer(coordinator)).json() == []


def test_the_day_before_everyone_is_reminded_once(client, make, school, db):
    department, _, _, coordinator, students = school
    today = date.today()
    tomorrow_noon = datetime(today.year, today.month, today.day, 12, tzinfo=events.IST) + timedelta(days=1)
    event = new_event(client, coordinator, department, starts_at=tomorrow_noon.isoformat()).json()
    client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    events.remind(db, today)
    db.commit()
    events.remind(db, today)
    db.commit()
    (note,) = told(db, students[0], "event.reminder")
    assert note.title == "Tomorrow: IPR awareness session"


def test_room_clashes_are_shown_to_managers(client, make, school):
    department, _, _, coordinator, _ = school
    room = make._save(Room(id=uuid7(), building="Block A", name=f"Seminar {uuid.uuid4().hex[:4]}"))
    first = new_event(client, coordinator, department, room_id=str(room.id), ends_at=(SOON + timedelta(hours=2)).isoformat()).json()
    assert first["clashes"] == []
    second = new_event(
        client,
        coordinator,
        department,
        title="Orientation",
        kind="orientation",
        room_id=str(room.id),
        starts_at=(SOON + timedelta(hours=1)).isoformat(),
    ).json()
    assert len(second["clashes"]) == 1 and "IPR awareness session" in second["clashes"][0]
    apart = new_event(client, coordinator, department, room_id=str(room.id), starts_at=(SOON + timedelta(hours=3)).isoformat()).json()
    assert apart["clashes"] == []
