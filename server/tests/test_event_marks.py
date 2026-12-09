"""Taking an event: attendance, marks and their release (docs/plan/06 §7)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from test_events import new_event, told

from app.ids import uuid7
from app.models import AuditLog, Event, EventMark, Phase
from conftest import bearer
from test_teams import form, run_for


@pytest.fixture
def school(make):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(4)]
    return department, section, run, coordinator, students


def started(db, event_id):
    """The event began ten minutes ago (publishing needs a future start, taking it needs a past one)."""
    db.execute(update(Event).where(Event.id == uuid.UUID(event_id)).values(starts_at=datetime.now(UTC) - timedelta(minutes=10)))
    db.commit()


def marked_event(client, make, db, department, coordinator, **values):
    """A published presentation out of 80 (problem 50 + demo 30) with two assessors, already started."""
    criteria = [{"title": "Problem and approach", "max_marks": 50}, {"title": "Demo", "max_marks": 30}]
    event = new_event(
        client, coordinator, department, kind="presentation", title="Mid-term review", max_marks=80, criteria=criteria, **values
    )
    assert event.status_code == 201, event.text
    event = event.json()
    judges = [make.person("faculty", department), make.person("faculty", make.department())]
    for judge in judges:
        added = client.post(f"/api/events/{event['id']}/assessors", json={"person_id": str(judge.id)}, headers=bearer(coordinator))
        assert added.status_code == 200, added.text
    client.post(f"/api/events/{event['id']}/publish", headers=bearer(coordinator))
    return event, judges


def mark(client, judge, event, student, values, **extra):
    ids = {c["title"]: c["id"] for c in event["criteria"]}
    body = {"values": {ids[title]: value for title, value in values.items()}, **extra}
    return client.put(f"/api/events/{event['id']}/marks/{student.id}", json=body, headers=bearer(judge))


def test_the_total_is_the_admins_choice_and_criteria_add_up_to_it(client, make, school, db):
    department, _, run, coordinator, _ = school
    simple = new_event(client, coordinator, department, max_marks=100).json()
    assert simple["max_marks"] == "100.00" and [(c["title"], c["max_marks"]) for c in simple["criteria"]] == [("Marks", "100.00")]
    wrong = new_event(
        client, coordinator, department, max_marks=50, criteria=[{"title": "A", "max_marks": 20}, {"title": "B", "max_marks": 20}]
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "criteria_sum"
    phase = make._save(Phase(id=uuid7(), programme_run_id=run.id, code="major_s6", name="Semester 6 assessment", state="draft"))
    linked = new_event(client, coordinator, department, kind="presentation", phase_id=str(phase.id), max_marks=50)
    assert linked.status_code == 422 and linked.json()["code"] == "phase_rubric"
    unmarked = new_event(client, coordinator, department).json()
    assert unmarked["max_marks"] is None and unmarked["criteria"] == []
    changed = client.put(f"/api/events/{unmarked['id']}/rubric", json={"max_marks": 80}, headers=bearer(coordinator))
    assert changed.json()["max_marks"] == "80.00"


def test_assessors_take_attendance_and_marks_and_students_see_them_once_released(client, make, school, db):
    department, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    event, (judge, guest_judge) = marked_event(client, make, db, department, coordinator)
    url = f"/api/events/{event['id']}"
    sheet = [{"person_id": str(s.id), "status": "present"} for s in students[:2]] + [
        {"person_id": str(students[2].id), "status": "leave"},
        {"person_id": str(students[3].id), "status": "absent"},
    ]
    early = client.post(f"{url}/attendance", json={"entries": sheet}, headers=bearer(judge))
    assert early.status_code == 409 and early.json()["code"] == "not_started"
    started(db, event["id"])
    teacher = make.person("faculty", department)
    assert client.post(f"{url}/attendance", json={"entries": sheet}, headers=bearer(teacher)).status_code == 403
    assert client.post(f"{url}/attendance", json={"entries": sheet}, headers=bearer(students[0])).status_code in (403, 404)
    taken = client.post(f"{url}/attendance", json={"entries": sheet}, headers=bearer(judge))
    assert taken.status_code == 200, taken.text
    assert taken.json()["attendance"] == {"present": 2, "absent": 1, "leave": 1, "unmarked": 0}
    roster = {row["id"]: row for row in taken.json()["students"]}
    assert roster[str(students[0].id)]["team"] == team["code"] and roster[str(students[3].id)]["attendance_by"] == judge.name
    # An absent student has no marks; a mark outside its criterion is refused.
    absent = mark(client, judge, event, students[3], {"Demo": 10})
    assert absent.status_code == 409 and absent.json()["code"] == "absent"
    # A student on leave has no marks either, never a zero.
    on_leave = mark(client, judge, event, students[2], {"Demo": 10})
    assert on_leave.status_code == 409 and "on leave" in on_leave.json()["detail"]
    too_many = mark(client, judge, event, students[0], {"Demo": 31})
    assert too_many.status_code == 422
    assert mark(client, teacher, event, students[0], {"Demo": 20}).status_code == 403
    # Both assessors mark student 0; only the first marks student 1.
    assert (
        mark(client, judge, event, students[0], {"Problem and approach": 40, "Demo": 20}, remark="Clear problem statement.").json()[
            "changed"
        ]
        == 3
    )
    assert mark(client, guest_judge, event, students[0], {"Problem and approach": 45, "Demo": 25}).status_code == 200
    mark(client, judge, event, students[1], {"Problem and approach": 30, "Demo": 15})
    own = client.get(f"{url}/roster", headers=bearer(judge)).json()
    row = next(r for r in own["students"] if r["id"] == str(students[0].id))
    assert own["can_mark"] and not own["sees_all_marks"] and "total" not in row and row["my_remark"] == "Clear problem statement."
    full = client.get(f"{url}/roster", headers=bearer(coordinator)).json()
    rows = {r["id"]: r for r in full["students"]}
    assert rows[str(students[0].id)]["total"] == "65.00" and rows[str(students[0].id)]["state"] == "complete"
    assert rows[str(students[1].id)]["total"] is None and rows[str(students[1].id)]["state"] == "not_marked"
    assert rows[str(students[3].id)]["state"] == "absent" and full["marked"] == 1
    assert rows[str(students[2].id)]["state"] == "leave"
    # Nothing shows to students before release, and only managers release.
    before = client.get(url, headers=bearer(students[0])).json()
    assert before["my_result"] is None and before["my_attendance"] == "present"
    assert client.post(f"{url}/release", headers=bearer(judge)).status_code == 403
    released = client.post(f"{url}/release", headers=bearer(coordinator))
    assert released.status_code == 200 and released.json()["marks_released_at"]
    assert client.post(f"{url}/release", headers=bearer(coordinator)).status_code == 409
    (note,) = told(db, students[0], "event.marks")
    assert note.title == "Marks released: Mid-term review"
    mine = client.get(url, headers=bearer(students[0])).json()["my_result"]
    assert mine["total"] == "65.00" and mine["max_marks"] == "80.00"
    assert [(c["title"], c["score"]) for c in mine["criteria"]] == [("Problem and approach", "42.50"), ("Demo", "22.50")]
    assert mine["remarks"] == [{"by": "Assessor 1", "text": "Clear problem statement."}]
    assert client.get(url, headers=bearer(students[1])).json()["my_result"]["state"] == "not_marked"
    assert client.get(url, headers=bearer(students[3])).json()["my_result"]["state"] == "absent"
    assert client.get(url, headers=bearer(students[2])).json()["my_result"]["state"] == "leave"
    listed = client.get("/api/me/event-marks", headers=bearer(students[0])).json()
    assert [item["title"] for item in listed] == ["Mid-term review"]
    # After release a change needs a reason, which the log keeps.
    late = mark(client, guest_judge, event, students[1], {"Problem and approach": 35, "Demo": 18})
    assert late.status_code == 422 and late.json()["code"] == "reason_required"
    assert (
        mark(
            client, guest_judge, event, students[1], {"Problem and approach": 35, "Demo": 18}, reason="Marked after the session ended."
        ).status_code
        == 200
    )
    entry = db.scalar(
        select(AuditLog).where(AuditLog.action == "event.mark", AuditLog.entity_id == event["id"]).order_by(AuditLog.id.desc())
    )
    assert entry.reason == "Marked after the session ended." and entry.department_id == department.id
    # Marks are never removed: someone marked is not absent, and their assessor stays.
    gone = client.post(
        f"{url}/attendance",
        json={"entries": [{"person_id": str(students[0].id), "status": "absent"}], "reason": "Left before the viva."},
        headers=bearer(coordinator),
    )
    assert gone.status_code == 409 and gone.json()["code"] == "has_marks"
    kept = client.post(f"{url}/assessors/{judge.id}/remove", json={"reason": "Moved to another panel."}, headers=bearer(coordinator))
    assert kept.status_code == 409
    changed = client.put(f"{url}/rubric", json={"max_marks": 100}, headers=bearer(coordinator))
    assert changed.status_code == 409 and changed.json()["code"] == "marks_exist"


def test_assessors_are_told_and_see_the_events_they_take(client, make, school, db):
    department, _, _, coordinator, _ = school
    event, (_, guest_judge) = marked_event(client, make, db, department, coordinator)
    # From another department, they still find the event and its page.
    assert event["id"] in [e["id"] for e in client.get("/api/events", headers=bearer(guest_judge)).json()]
    page = client.get(f"/api/events/{event['id']}", headers=bearer(guest_judge)).json()
    assert page["is_assessor"] and not page["can_manage"]
    late = make.person("faculty", department)
    client.post(f"/api/events/{event['id']}/assessors", json={"person_id": str(late.id)}, headers=bearer(coordinator))
    (note,) = told(db, late, "event.assessor")
    assert note.title == "You take: Mid-term review" and note.link == f"/staff/event/?id={event['id']}"
    student = make.person("student", department)
    refused = client.post(f"/api/events/{event['id']}/assessors", json={"person_id": str(student.id)}, headers=bearer(coordinator))
    assert refused.status_code == 422


def test_the_database_refuses_an_event_mark_outside_its_criterion(client, make, school, db):
    department, _, _, coordinator, students = school
    event, (judge, _) = marked_event(client, make, db, department, coordinator)
    demo = next(c for c in event["criteria"] if c["title"] == "Demo")
    db.add(
        EventMark(
            id=uuid7(),
            event_id=uuid.UUID(event["id"]),
            criterion_id=uuid.UUID(demo["id"]),
            student_id=students[0].id,
            assessor_id=judge.id,
            value=Decimal(31),
        )
    )
    with pytest.raises(DBAPIError, match="event_mark_out_of_range"):
        db.flush()


def test_super_admins_see_every_departments_events(client, make, school, db):
    department, _, _, coordinator, _ = school
    elsewhere = make.department()
    other_coordinator = make.staff("project_coordinator", elsewhere)
    ours, _ = marked_event(client, make, db, department, coordinator)
    theirs = new_event(client, other_coordinator, elsewhere, title="Orientation").json()
    admin = make.super_admin()
    every = {row["id"]: row for row in client.get("/api/events/overview", headers=bearer(admin)).json()}
    assert ours["id"] in every and theirs["id"] in every
    assert every[ours["id"]]["assessors"] == 2 and every[ours["id"]]["students"] == 4 and every[ours["id"]]["max_marks"] == "80.00"
    mine = [row["id"] for row in client.get("/api/events/overview", headers=bearer(coordinator)).json()]
    assert ours["id"] in mine and theirs["id"] not in mine
    assert client.get("/api/events/overview", headers=bearer(make.person("faculty", department))).status_code == 403
    # Super admins also open any department's event page and roster.
    assert client.get(f"/api/events/{theirs['id']}", headers=bearer(admin)).json()["can_manage"]
    assert client.get(f"/api/events/{ours['id']}/roster", headers=bearer(admin)).json()["sees_all_marks"]
