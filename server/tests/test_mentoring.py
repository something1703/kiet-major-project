"""Mentoring and monitoring (Phase 3): proposals, progress sheets, notes, submissions and files, rejections, timeline."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.ids import uuid7
from app.models import Phase, ProgressEntry, SubmissionSlot
from conftest import bearer
from test_teams import approved_entry, form, run_for

LONG = " ".join(["word"] * 160)


@pytest.fixture
def team(client, make):
    return build_team(client, make)


def build_team(client, make):
    """An allocated Major team of three, with a supervisor, a coordinator and a fourth student outside it."""
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(4)]
    supervisor = make.person("faculty", department)
    created = form(client, coordinator, run, students[:3]).json()
    entry = approved_entry(make, department)
    client.post(
        f"/api/teams/{created['id']}/allocate",
        json={"bank_entry_id": str(entry.id), "supervisor_id": str(supervisor.id)},
        headers=bearer(coordinator),
    )
    return {
        "run": run,
        "coordinator": coordinator,
        "students": students,
        "supervisor": supervisor,
        "team": created,
        "department": department,
    }


def full_proposal(students) -> dict:
    sections = {
        key: LONG
        for key in (
            "title",
            "problem_statement",
            "background",
            "literature_review",
            "gap",
            "objectives",
            "methodology",
            "technologies",
            "contribution",
            "resources",
        )
    }
    sections.update(
        plan=[{"milestone": "Literature survey", "target": "2026-12-20"}],
        sdg={"goals": [2], "chain": {"sdg": "Zero hunger", "problem": "x", "solution": "y", "impact": "z"}},
        course_outcomes=[{"co": "CO1", "strength": 3}],
        outcome={"kind": "research", "description": "A paper"},
        roles=[{"person_id": str(s.id), "role": "Backend"} for s in students[:3]],
    )
    return sections


def test_a_proposal_is_written_returned_resubmitted_and_approved_in_two_steps(client, team):
    t, students = team["team"], team["students"]
    url = f"/api/teams/{t['id']}/proposal"
    view = client.get(url, headers=bearer(students[0])).json()
    assert len(view["template"]["sections"]) == 15 and view["can_edit"]
    # Any member writes; a stranger cannot.
    assert client.put(url, json={"sections": {"title": "Ours"}}, headers=bearer(students[3])).status_code == 404
    saved = client.put(url, json={"sections": {"title": "Wheat rust detection"}}, headers=bearer(students[1])).json()
    assert saved["proposal"]["version"] == 1 and saved["missing"]
    assert client.post(f"{url}/submit", headers=bearer(students[0])).json()["code"] == "incomplete"
    client.put(url, json={"sections": full_proposal(students)}, headers=bearer(students[0]))
    sent = client.post(f"{url}/submit", headers=bearer(students[2])).json()
    assert sent["proposal"]["status"] == "submitted"
    assert client.put(url, json={"sections": {"title": "x"}}, headers=bearer(students[0])).json()["code"] == "with_reviewers"
    proposal_id = sent["proposal"]["id"]
    review = f"/api/proposals/{proposal_id}/review"
    assert client.post(review, json={"decision": "approve"}, headers=bearer(team["coordinator"])).json()["code"] == "not_your_step"
    returned = client.post(
        review, json={"decision": "return", "remark": "Narrow the objectives to two."}, headers=bearer(team["supervisor"])
    ).json()
    assert returned["proposal"]["status"] == "returned"
    second = client.put(url, json={"sections": {"objectives": LONG + " two"}}, headers=bearer(students[0])).json()
    assert second["proposal"]["version"] == 2 and second["proposal"]["sections"]["methodology"] == LONG
    second_id = client.post(f"{url}/submit", headers=bearer(students[0])).json()["proposal"]["id"]
    review = f"/api/proposals/{second_id}/review"
    assert (
        client.post(review, json={"decision": "approve"}, headers=bearer(team["supervisor"])).json()["proposal"]["status"]
        == "supervisor_approved"
    )
    queue = client.get("/api/proposals/queue", headers=bearer(team["coordinator"])).json()
    assert [item["proposal_id"] for item in queue] == [second_id]
    approved = client.post(review, json={"decision": "approve"}, headers=bearer(team["coordinator"])).json()
    assert approved["proposal"]["status"] == "approved"
    assert [v["version"] for v in approved["versions"]] == [2, 1]


def test_a_rejected_proposal_shows_every_member_a_banner_until_opened(client, team):
    t, students = team["team"], team["students"]
    client.put(f"/api/teams/{t['id']}/proposal", json={"sections": full_proposal(students)}, headers=bearer(students[0]))
    proposal_id = client.post(f"/api/teams/{t['id']}/proposal/submit", headers=bearer(students[0])).json()["proposal"]["id"]
    client.post(
        f"/api/proposals/{proposal_id}/review",
        json={"decision": "reject", "remark": "This repeats last year's project."},
        headers=bearer(team["supervisor"]),
    )
    for student in students[:3]:
        banner = client.get("/api/me/rejections", headers=bearer(student)).json()
        assert [b["label"] for b in banner] == ["Proposal (version 1)"]
    first = client.get("/api/me/rejections", headers=bearer(students[0])).json()[0]
    assert client.post(f"/api/rejections/{first['id']}/seen", headers=bearer(students[3])).status_code == 404
    assert client.post(f"/api/rejections/{first['id']}/seen", headers=bearer(students[0])).status_code == 204
    assert client.get("/api/me/rejections", headers=bearer(students[0])).json() == []
    assert len(client.get("/api/me/rejections", headers=bearer(students[1])).json()) == 1
    timeline = client.get(f"/api/teams/{t['id']}/timeline", headers=bearer(students[1])).json()
    assert timeline["rejections"][0]["remark"] == "This repeats last year's project."


def test_only_the_mentor_writes_the_progress_sheet_and_old_entries_need_a_reason(client, team, db):
    t, students = team["team"], team["students"]
    url = f"/api/teams/{t['id']}/progress"
    entry = {
        "review_date": str(date.today()),
        "present": [str(students[0].id)],
        "work_reviewed": "Dataset cleaning",
        "targets": "Train a baseline",
    }
    assert client.post(url, json=entry, headers=bearer(students[0])).status_code == 403
    assert client.post(url, json=entry, headers=bearer(team["coordinator"])).status_code == 403
    sheet = client.post(url, json=entry, headers=bearer(team["supervisor"])).json()
    assert sheet["previous_targets"] == "Train a baseline" and not sheet["overdue"]
    student_view = client.get(url, headers=bearer(students[1])).json()
    assert not student_view["can_write"] and len(student_view["entries"]) == 1
    entry_id = sheet["entries"][0]["id"]
    db.execute(update(ProgressEntry).where(ProgressEntry.id == entry_id).values(created_at=datetime.now(UTC) - timedelta(days=2)))
    db.commit()
    late = client.patch(f"/api/progress/{entry_id}", json={"remarks": "Good pace."}, headers=bearer(team["supervisor"]))
    assert late.json()["code"] == "reason_required"
    assert (
        client.patch(
            f"/api/progress/{entry_id}",
            json={"remarks": "Good pace.", "reason": "Added after the meeting notes."},
            headers=bearer(team["supervisor"]),
        ).status_code
        == 200
    )
    export = client.get(f"{url}.xlsx", headers=bearer(team["supervisor"]))
    assert export.status_code == 200 and export.content[:2] == b"PK"


def test_staff_notes_are_hidden_from_students(client, team):
    t, students = team["team"], team["students"]
    url = f"/api/teams/{t['id']}/notes"
    client.post(url, json={"body": "Weak on literature; push them.", "visibility": "staff"}, headers=bearer(team["supervisor"]))
    client.post(url, json={"body": "Meet on Friday at 3 pm.", "visibility": "team", "pinned": True}, headers=bearer(team["supervisor"]))
    assert client.post(url, json={"body": "Hello"}, headers=bearer(students[0])).status_code == 403
    student_notes = client.get(url, headers=bearer(students[0])).json()["notes"]
    assert [n["body"] for n in student_notes] == ["Meet on Friday at 3 pm."]
    staff_notes = client.get(url, headers=bearer(team["supervisor"])).json()["notes"]
    assert len(staff_notes) == 2 and staff_notes[0]["pinned"]
    deleted = client.patch(
        f"/api/notes/{staff_notes[1]['id']}", json={"delete_reason": "Written on the wrong team."}, headers=bearer(team["supervisor"])
    )
    assert len(deleted.json()["notes"]) == 1


def slot_for(make, run, **values):
    phase = make.session.scalar(select(Phase).where(Phase.programme_run_id == run.id, Phase.code == "major_s7"))
    if phase is None:
        phase = make._save(Phase(id=uuid7(), programme_run_id=run.id, code="major_s7", name="Semester 7 review"))
    return make._save(
        SubmissionSlot(id=uuid7(), phase_id=phase.id, kind=values.pop("kind", "report"), title=values.pop("title", "Report"), **values)
    )


PDF = b"%PDF-1.4\n% test\n"


def upload(client, person, slot, team_id, content=PDF, name="report.pdf", **form):
    return client.post(
        f"/api/slots/{slot.id}/submissions",
        data={"team_id": team_id, **form},
        files={"file": (name, content, "application/pdf")},
        headers=bearer(person),
    )


def test_uploads_are_checked_versioned_marked_late_and_downloaded_only_by_the_team(client, make, team):
    t, students = team["team"], team["students"]
    slot = slot_for(make, team["run"], due_at=datetime.now(UTC) - timedelta(hours=1), allowed_types=["pdf"])
    fake = upload(client, students[0], slot, t["id"], content=b"MZ\x90\x00 not a pdf")
    assert fake.status_code == 422 and fake.json()["code"] == "type"
    assert upload(client, students[0], slot, t["id"], name="report.exe").json()["code"] == "type"
    first = upload(client, students[0], slot, t["id"])
    assert first.status_code == 201, first.text
    version = first.json()["phases"][0]["slots"][0]["versions"][0]
    assert version["late"] and version["file_name"] == "report.pdf"
    second = upload(client, students[1], slot, t["id"]).json()["phases"][0]["slots"][0]["versions"]
    assert [v["version"] for v in second] == [2, 1]
    file_url = f"/api/files/{version['file_id']}"
    assert client.get(file_url, headers=bearer(students[2])).content == PDF
    assert client.get(file_url, headers=bearer(students[3])).status_code == 404
    assert client.get(file_url, headers=bearer(team["supervisor"])).status_code == 200
    # Any name downloads: the header carries an ASCII stand-in and the real name (RFC 5987).
    named = upload(client, students[0], slot, t["id"], name="रिपोर्ट “final”.pdf").json()["phases"][0]["slots"][0]["versions"][0]
    download = client.get(f"/api/files/{named['file_id']}", headers=bearer(students[0]))
    assert download.status_code == 200
    assert "filename*=UTF-8''%E0%A4%B0" in download.headers["content-disposition"]
    # Closed slots refuse late work.
    closed = slot_for(
        make, team["run"], title="Slides", kind="presentation", due_at=datetime.now(UTC) - timedelta(hours=1), late_allowed=False
    )
    assert upload(client, students[0], closed, t["id"]).json()["code"] == "closed"


def test_mentors_return_and_reject_submissions(client, make, team):
    t, students = team["team"], team["students"]
    slot = slot_for(make, team["run"], kind="code", title="Code", accepts="url")
    bad = client.post(
        f"/api/slots/{slot.id}/submissions", data={"team_id": t["id"], "url": "https://example.com/code"}, headers=bearer(students[0])
    )
    assert bad.status_code == 422
    sent = client.post(
        f"/api/slots/{slot.id}/submissions", data={"team_id": t["id"], "url": "https://github.com/kiet/wheat"}, headers=bearer(students[0])
    )
    submission_id = sent.json()["phases"][0]["slots"][0]["versions"][0]["id"]
    assert (
        client.post(f"/api/submissions/{submission_id}/review", json={"decision": "accept"}, headers=bearer(students[1])).status_code == 403
    )
    rejected = client.post(
        f"/api/submissions/{submission_id}/review",
        json={"decision": "reject", "remark": "The repository is private and empty."},
        headers=bearer(team["supervisor"]),
    )
    assert rejected.json()["phases"][0]["slots"][0]["versions"][0]["status"] == "rejected"
    assert client.get("/api/me/rejections", headers=bearer(students[2])).json()[0]["label"] == "Code (version 1)"


def test_students_see_a_filtered_timeline(client, team):
    t, students = team["team"], team["students"]
    client.post(f"/api/teams/{t['id']}/notes", json={"body": "Private thought", "visibility": "staff"}, headers=bearer(team["supervisor"]))
    events = client.get(f"/api/teams/{t['id']}/timeline", headers=bearer(students[0])).json()["events"]
    actions = {e["action"] for e in events}
    assert "team.allocate" in actions and not any(a.startswith("note.") or a == "contact_viewed" for a in actions)
    staff_actions = {
        e["action"] for e in client.get(f"/api/teams/{t['id']}/timeline", headers=bearer(team["coordinator"])).json()["events"]
    }
    assert "note.add" in staff_actions


def test_the_staff_home_counts_what_waits(client, make, team):
    t, students = team["team"], team["students"]
    slot = slot_for(make, team["run"], title="Synopsis")
    upload(client, students[0], slot, t["id"])
    items = {item["key"]: item for item in client.get("/api/me/waiting", headers=bearer(team["supervisor"])).json()}
    assert items["submissions"]["count"] == 1
    assert items["progress"]["count"] == 1  # no review yet
    assert client.get("/api/me/waiting", headers=bearer(students[0])).json() == []


def test_a_synopsis_takes_pdf_or_word_and_tells_the_guide_coordinators_and_team(client, make, team, db):
    from app.models import Notification

    t, students = team["team"], team["students"]
    slot = slot_for(make, team["run"], kind="synopsis", title="Synopsis")
    listed = client.get(f"/api/teams/{t['id']}/submissions", headers=bearer(students[0])).json()
    (shown,) = [s for p in listed["phases"] for s in p["slots"] if s["id"] == str(slot.id)]
    assert shown["kind"] == "synopsis" and shown["allowed_types"] == ["pdf", "doc", "docx"]
    # Photos of pages are refused; a real Word 97-2003 file is taken.
    assert upload(client, students[0], slot, t["id"], content=b"\xff\xd8\xff\xe0 photo", name="synopsis.jpg").json()["code"] == "type"
    assert upload(client, students[0], slot, t["id"], content=b"PK\x03\x04 not a doc", name="synopsis.doc").json()["code"] == "type"
    doc = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
    assert upload(client, students[0], slot, t["id"], content=doc, name="synopsis.doc").status_code == 201
    db.expire_all()

    def mine(person):
        return select(Notification).where(Notification.person_id == person.id, Notification.kind == "submission.synopsis")

    def titles(person):
        return [n.title for n in db.scalars(mine(person))]

    assert titles(team["supervisor"]) == [titles(team["coordinator"])[0]] and "uploaded its synopsis" in titles(team["supervisor"])[0]
    assert titles(students[1]) == ["Your team's synopsis was uploaded"] and titles(students[0]) == [] and titles(students[3]) == []
    # The guide's notice is emailed too.
    assert all(n.email_job_id is not None for n in db.scalars(mine(team["supervisor"])))
    # A second version says "changed".
    assert upload(client, students[1], slot, t["id"]).status_code == 201
    db.expire_all()
    assert any("changed its synopsis" in title for title in titles(team["supervisor"]))
