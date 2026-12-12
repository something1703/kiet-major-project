"""Teams, formation, mentors, interdisciplinary type and allocation (Phase 2 steps 4-6)."""

import uuid

import pytest
from sqlalchemy import select

from app.ids import uuid7
from app.models import AuditLog, BankEntry, ProgrammeRun, RoleAssignment
from conftest import bearer


def run_for(make, section, programme="major", **values):
    defaults = {"team_min": 2, "team_max": 4, "team_preferred": 3 if programme == "major" else 2}
    return make._save(
        ProgrammeRun(
            id=uuid7(),
            programme=programme,
            batch_id=section.batch_id,
            name=f"{programme.title()} {uuid.uuid4().hex[:4]}",
            penalty_project_on=True,
            penalty_members_on=False,
            status="active",
            **{**defaults, **values},
        )
    )


@pytest.fixture
def school(make):
    department = make.department()
    section = make.section(department, year=2023)
    run = run_for(make, section)
    coordinator = make.staff("project_coordinator", department)
    students = [make.person("student", department, section) for _ in range(6)]
    return department, section, run, coordinator, students


def form(client, actor, run, people, **extra):
    return client.post(
        "/api/teams", json={"programme_run_id": str(run.id), "members": [str(p.id) for p in people], **extra}, headers=bearer(actor)
    )


def approved_entry(make, department, title=None, **values):
    entry = BankEntry(
        id=uuid7(),
        code=f"BANK-{department.code}-{uuid.uuid4().hex[:4].upper()}",
        programme=values.pop("programme", "major"),
        title=title or " ".join(uuid.uuid4().hex[:7] for _ in range(4)),
        department_id=department.id,
        source="faculty",
        category="research",
        problem_statement="x",
        domain="IoT",
        required_skills=[],
        expert_faculty=[],
        interdisciplinary=False,
        participating_departments=[],
        sdgs=[2],
        sdg_not_applicable=False,
        expected_outcomes=["research.publication"],
        status="approved",
        max_teams=values.pop("max_teams", 1),
        **values,
    )
    return make._save(entry)


def test_teams_are_formed_by_coordinators_with_codes_and_a_leader(client, make, school, db):
    department, _, run, coordinator, students = school
    assert form(client, students[0], run, students[:2]).status_code == 403
    created = form(client, coordinator, run, students[:3], leader_id=str(students[1].id))
    assert created.status_code == 201, created.text
    team = created.json()
    assert team["code"].startswith("MJ") and team["code"].endswith(f"-{department.code}-001")
    assert team["status"] == "forming"
    assert [m["role"] for m in team["member_details"] if m["person_id"] == str(students[1].id)] == ["leader"]
    assert team["contacts_shown"] and team["member_details"][0]["phone"]
    second = form(client, coordinator, run, students[3:5]).json()
    assert second["code"].endswith("-002")
    log = db.scalar(select(AuditLog).where(AuditLog.action == "team.create", AuditLog.entity_id == team["id"]))
    assert log.team_id == uuid.UUID(team["id"])


def test_one_team_per_student_per_programme_and_sizes(client, make, school):
    department, section, run, coordinator, students = school
    form(client, coordinator, run, students[:2])
    again = form(client, coordinator, run, [students[1], students[2]])
    assert again.status_code == 409
    assert again.json()["code"] == "in_another_team"
    too_big = form(client, coordinator, run, [*students[2:6], make.person("student", department, section)])
    assert too_big.status_code == 422
    younger = make.person("student", department, make.section(department, year=2024))
    assert form(client, coordinator, run, [students[2], younger]).status_code == 422
    mini = run_for(make, section, "mini", team_min=2, team_max=3, team_preferred=2)
    three = form(client, coordinator, mini, students[2:5])
    assert three.status_code == 422 and three.json()["code"] == "size_reason"
    assert (
        form(client, coordinator, mini, students[2:5], size_exception_reason="Special case approved by the committee.").status_code == 201
    )
    # The Major team does not stop them from being in a Mini team.
    assert form(client, coordinator, mini, students[:2]).status_code == 201


def test_members_change_with_a_reason_and_the_leader_moves_on(client, make, school, db):
    _, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:3]).json()
    url = f"/api/teams/{team['id']}"
    assert client.post(f"{url}/members", json={"person_id": str(students[3].id)}, headers=bearer(coordinator)).status_code == 422
    added = client.post(
        f"{url}/members", json={"person_id": str(students[3].id), "reason": "Joined after section change."}, headers=bearer(coordinator)
    )
    assert len(added.json()["member_details"]) == 4
    leader = next(m for m in added.json()["member_details"] if m["role"] == "leader")
    removed = client.post(
        f"{url}/members/{leader['person_id']}/remove", json={"reason": "Moved to another programme."}, headers=bearer(coordinator)
    )
    body = removed.json()
    assert len([m for m in body["member_details"] if m["role"] == "leader"]) == 1
    assert [m["name"] for m in body["past_members"]] == [leader["name"]]
    assert body["past_members"][0]["phone"] is None
    assert (
        db.scalar(select(AuditLog.reason).where(AuditLog.action == "team.member.remove", AuditLog.team_id == uuid.UUID(team["id"])))
        == "Moved to another programme."
    )


def test_mentors_get_the_team_role_and_supervisor_changes_need_a_reason(client, make, school, db):
    department, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    url = f"/api/teams/{team['id']}"
    first, second = make.person("faculty", department), make.person("faculty", department)
    assert (
        client.post(f"{url}/mentors", json={"person_id": str(first.id), "kind": "supervisor"}, headers=bearer(coordinator)).status_code
        == 200
    )
    role = db.scalar(select(RoleAssignment).where(RoleAssignment.person_id == first.id, RoleAssignment.scope_type == "team"))
    assert (role.role, role.scope_id) == ("mentor", team["id"])
    # The mentor now sees the team (and its contacts), and nobody else's.
    seen = client.get(url, headers=bearer(first))
    assert seen.status_code == 200 and seen.json()["contacts_shown"]
    other = form(client, coordinator, run, students[2:4]).json()
    assert client.get(f"/api/teams/{other['id']}", headers=bearer(first)).status_code == 404
    silent = client.post(f"{url}/mentors", json={"person_id": str(second.id), "kind": "supervisor"}, headers=bearer(coordinator))
    assert silent.status_code == 422
    swapped = client.post(
        f"{url}/mentors",
        json={"person_id": str(second.id), "kind": "supervisor", "reason": "Dr. moved to research leave."},
        headers=bearer(coordinator),
    )
    assert [m["name"] for m in swapped.json()["mentor_details"]] == [second.name]
    db.expire_all()
    assert db.get(RoleAssignment, role.id).revoked_at is not None
    assert client.get(url, headers=bearer(first)).status_code == 404


def test_students_see_only_their_own_team_and_its_contacts_are_logged_once_a_day(client, make, school, db):
    _, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    form(client, coordinator, run, students[2:4])
    listed = client.get("/api/teams", headers=bearer(students[0])).json()
    assert [t["id"] for t in listed["items"]] == [team["id"]]
    for _ in range(2):
        mine = client.get(f"/api/teams/{team['id']}", headers=bearer(students[0])).json()
        assert mine["contacts_shown"] and not mine["can_edit"]
    views = db.scalars(select(AuditLog).where(AuditLog.action == "contact_viewed", AuditLog.actor_id == students[0].id)).all()
    assert len(views) == 1
    assert client.get(f"/api/teams/{team['id']}", headers=bearer(students[2])).status_code == 404


def test_interdepartmental_teams_are_claimed_then_confirmed(client, make, school):
    department, _, run, coordinator, students = school
    elsewhere = make.department()
    outsider = make.person("student", elsewhere, make.section(elsewhere, year=2023))
    team = form(client, coordinator, run, [students[0], outsider]).json()
    assert team["interdisciplinary_type"] == "inter_dept_students" and not team["interdisciplinary_confirmed"]
    url = f"/api/teams/{team['id']}/interdisciplinary/confirm"
    teacher = make.person("faculty", department)
    assert client.post(url, json={"reason": "Both departments contribute."}, headers=bearer(teacher)).status_code == 404
    confirmed = client.post(url, json={"reason": "Both departments contribute."}, headers=bearer(coordinator))
    assert confirmed.json()["interdisciplinary_confirmed"]
    assert confirmed.json()["interdisciplinary_confirmed_by"] == coordinator.name


def test_a_team_belongs_to_its_leaders_department(client, make, school):
    """C25: the leader is a student of the team's department, whatever the other members' departments."""
    _, _, run, coordinator, students = school
    elsewhere = make.department()
    outsiders = [make.person("student", elsewhere, make.section(elsewhere, year=2023)) for _ in range(3)]
    # Listed first, but not of this department: the first student of the department leads instead.
    team = form(client, coordinator, run, [outsiders[0], students[0]]).json()
    assert next(m for m in team["member_details"] if m["role"] == "leader")["person_id"] == str(students[0].id)
    chosen = form(client, coordinator, run, [outsiders[1], students[1]], leader_id=str(outsiders[1].id))
    assert chosen.status_code == 422 and chosen.json()["code"] == "leader_department"
    nobody = form(client, coordinator, run, [outsiders[1], outsiders[2]])
    assert nobody.status_code == 422 and nobody.json()["code"] == "leader_department"
    url = f"/api/teams/{team['id']}"
    moved = client.post(f"{url}/members/{outsiders[0].id}/leader", json={"reason": "Asked by the team."}, headers=bearer(coordinator))
    assert moved.status_code == 422 and moved.json()["code"] == "leader_department"
    # The department's only student leaves: the outsider leads for now, and the next department student added takes over.
    client.post(f"{url}/members", json={"person_id": str(outsiders[1].id), "reason": "Joined."}, headers=bearer(coordinator))
    left = client.post(f"{url}/members/{students[0].id}/remove", json={"reason": "Left the programme."}, headers=bearer(coordinator)).json()
    assert len([m for m in left["member_details"] if m["role"] == "leader"]) == 1
    back = client.post(f"{url}/members", json={"person_id": str(students[2].id), "reason": "Replacement."}, headers=bearer(coordinator))
    leaders = [m["person_id"] for m in back.json()["member_details"] if m["role"] == "leader"]
    assert leaders == [str(students[2].id)]


def test_allocation_checks_capacity_size_and_earlier_titles(client, make, school, db):
    department, _, run, coordinator, students = school
    small = form(client, coordinator, run, students[:1]).json()
    team = form(client, coordinator, run, students[1:3]).json()
    other = form(client, coordinator, run, students[3:5]).json()
    entry = approved_entry(make, department)
    assert (
        client.post(f"/api/teams/{small['id']}/allocate", json={"bank_entry_id": str(entry.id)}, headers=bearer(coordinator)).json()["code"]
        == "too_small"
    )
    supervisor = make.person("faculty", department)
    allocated = client.post(
        f"/api/teams/{team['id']}/allocate",
        json={"bank_entry_id": str(entry.id), "supervisor_id": str(supervisor.id)},
        headers=bearer(coordinator),
    )
    assert allocated.status_code == 200, allocated.text
    body = allocated.json()
    assert (body["status"], body["title"], body["bank_code"]) == ("active", entry.title, entry.code)
    assert [m["name"] for m in body["mentor_details"]] == [supervisor.name]
    full = client.post(f"/api/teams/{other['id']}/allocate", json={"bank_entry_id": str(entry.id)}, headers=bearer(coordinator))
    assert full.json()["code"] == "full"
    # A later batch taking the same idea repeats a project: a justification is needed.
    later_section = make.section(department, year=2024)
    later_run = run_for(make, later_section)
    later_students = [make.person("student", department, later_section) for _ in range(2)]
    later = form(client, coordinator, later_run, later_students).json()
    repeat = client.post(f"/api/teams/{later['id']}/allocate", json={"bank_entry_id": str(entry.id)}, headers=bearer(coordinator))
    assert repeat.status_code == 409 and repeat.json()["code"] == "similar"
    justified = client.post(
        f"/api/teams/{later['id']}/allocate",
        json={"bank_entry_id": str(entry.id), "justification": "Extends last year's work to a second crop with field trials."},
        headers=bearer(coordinator),
    )
    assert justified.status_code == 200, justified.text
    # Changing an allocated project needs a reason.
    second = approved_entry(make, department)
    assert (
        client.post(f"/api/teams/{team['id']}/allocate", json={"bank_entry_id": str(second.id)}, headers=bearer(coordinator)).status_code
        == 422
    )


def test_the_bank_repeat_check_includes_team_titles(client, make, school):
    department, _, run, coordinator, students = school
    entry = approved_entry(make, department, title=f"Solar powered cold storage for vendors {uuid.uuid4().hex[:5]}")
    team = form(client, coordinator, run, students[:2]).json()
    client.post(f"/api/teams/{team['id']}/allocate", json={"bank_entry_id": str(entry.id)}, headers=bearer(coordinator))
    matches = client.get("/api/bank/similar", params={"title": entry.title + "s"}, headers=bearer(coordinator)).json()
    assert {m["ref"] for m in matches} >= {f"bank:{entry.code}", f"team:{team['code']}"}
    # The entry itself does not match its own team.
    own = client.get("/api/bank/similar", params={"title": entry.title, "exclude": str(entry.id)}, headers=bearer(coordinator)).json()
    assert f"team:{team['code']}" not in {m["ref"] for m in own}


def test_eligible_students_exclude_those_in_teams_and_other_years(client, make, school):
    _, _, run, coordinator, students = school
    form(client, coordinator, run, students[:2])
    found = client.get("/api/teams/eligible", params={"run": str(run.id), "q": "Test"}, headers=bearer(coordinator)).json()
    ids = {row["id"] for row in found}
    assert str(students[0].id) not in ids and str(students[3].id) in ids
    assert client.get("/api/teams/eligible", params={"run": str(run.id), "q": "Test"}, headers=bearer(students[3])).status_code == 403


def test_class_coordinators_see_their_section_grid(client, make, school):
    department, section, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    class_coordinator = make.person("faculty", department)
    make.role(class_coordinator, "class_coordinator", "section", section.id)
    grid = client.get(f"/api/teams/sections/{section.id}", headers=bearer(class_coordinator))
    assert grid.status_code == 200, grid.text
    rows = {row["id"]: row for row in grid.json()["students"]}
    assert rows[str(students[0].id)]["major"]["code"] == team["code"]
    assert rows[str(students[3].id)]["major"] is None
    # They also see their section's teams, but not other sections'.
    assert client.get(f"/api/teams/{team['id']}", headers=bearer(class_coordinator)).status_code == 200
    other = make.section(department, year=2023)
    assert client.get(f"/api/teams/sections/{other.id}", headers=bearer(class_coordinator)).status_code == 403


def test_students_read_the_idea_allocated_to_their_team(client, make, school):
    department, _, run, coordinator, students = school
    team = form(client, coordinator, run, students[:2]).json()
    entry = approved_entry(make, department)
    assert client.get(f"/api/bank/{entry.id}", headers=bearer(students[0])).status_code == 404
    client.post(f"/api/teams/{team['id']}/allocate", json={"bank_entry_id": str(entry.id)}, headers=bearer(coordinator))
    assert client.get(f"/api/bank/{entry.id}", headers=bearer(students[0])).status_code == 200
    assert client.get(f"/api/bank/{entry.id}", headers=bearer(students[3])).status_code == 404


def test_preferences_open_with_the_switch_and_suggestions_respect_capacity(client, make, school):
    from app.models import FeatureFlag

    department, _, run, coordinator, students = school
    first = form(client, coordinator, run, students[:2]).json()
    second = form(client, coordinator, run, students[2:4]).json()
    popular, other = approved_entry(make, department), approved_entry(make, department)
    url = f"/api/teams/{first['id']}/preferences"
    closed = client.put(url, json={"entries": [str(popular.id)]}, headers=bearer(students[0]))
    assert closed.status_code == 409
    flag = make.session.get(FeatureFlag, "bank.student_preferences") or FeatureFlag(key="bank.student_preferences", note="")
    flag.enabled = True
    make._save(flag)
    try:
        assert client.put(url, json={"entries": [str(popular.id)]}, headers=bearer(students[2])).status_code == 404
        assert client.put(url, json={"entries": [str(popular.id), str(other.id)]}, headers=bearer(students[0])).status_code == 200
        client.put(
            f"/api/teams/{second['id']}/preferences", json={"entries": [str(popular.id), str(other.id)]}, headers=bearer(students[2])
        )
        suggested = client.get("/api/teams/suggestions", params={"run": str(run.id)}, headers=bearer(coordinator)).json()
        assert [(s["team_code"], s["code"], s["rank"]) for s in suggested] == [
            (first["code"], popular.code, 1),
            (second["code"], other.code, 2),
        ]
        assert client.get("/api/teams/suggestions", params={"run": str(run.id)}, headers=bearer(students[0])).status_code == 403
    finally:
        flag.enabled = False
        make._save(flag)


def test_a_student_already_in_a_team_is_moved_with_a_reason(client, make, school, db):
    """12 Dec 2026: every student is in a team, so adding one to a team moves them from theirs, when the reader may change
    both teams and the old team keeps a student."""
    _, _, run, coordinator, students = school
    first = form(client, coordinator, run, students[:3]).json()
    second = form(client, coordinator, run, students[3:5]).json()
    lone = form(client, coordinator, run, students[5:6]).json()
    found = client.get(
        "/api/teams/eligible", params={"run": str(run.id), "q": "Test", "include_teamed": "true"}, headers=bearer(coordinator)
    ).json()
    assert {row["id"]: row["team_code"] for row in found}[str(students[0].id)] == first["code"]

    body = {"person_id": str(students[0].id), "reason": "Asked to join the other group."}
    url = f"/api/teams/{second['id']}/members"
    # Without move, it is refused as before.
    assert client.post(url, json=body, headers=bearer(coordinator)).json()["code"] == "in_another_team"
    moved = client.post(url, json={**body, "move": True}, headers=bearer(coordinator))
    assert moved.status_code == 200 and len(moved.json()["member_details"]) == 3
    old = client.get(f"/api/teams/{first['id']}", headers=bearer(coordinator)).json()
    assert len(old["member_details"]) == 2 and [m["name"] for m in old["past_members"]] == [students[0].name]
    reason = db.scalar(select(AuditLog.reason).where(AuditLog.action == "team.member.remove", AuditLog.team_id == uuid.UUID(first["id"])))
    assert reason == f"Moved to {second['code']}: Asked to join the other group."
    # A team is never left empty this way.
    last = client.post(
        url, json={"person_id": str(students[5].id), "reason": "Asked to join the other group.", "move": True}, headers=bearer(coordinator)
    )
    assert last.status_code == 409 and last.json()["code"] == "last_member"
    assert len(client.get(f"/api/teams/{lone['id']}", headers=bearer(coordinator)).json()["member_details"]) == 1


def test_a_student_missing_from_the_sheets_is_added_by_hand(client, make, school, db):
    """12 Dec 2026: a super admin (or the department admin) adds one student, checked as the import checks a row."""
    _, section, run, coordinator, students = school
    admin = make.super_admin()
    body = {
        "name": "NEHA VERMA",
        "roll_no": "2400 2901 999",
        "email": f"neha.{uuid.uuid4().hex[:6]}@kiet.edu",
        "phone": "98765 43210",
        "section_id": str(section.id),
        "reason": "Missing from the student sheet.",
    }
    # Not a coordinator's or a student's to do.
    assert client.post("/api/people/students", json=body, headers=bearer(coordinator)).status_code == 403
    bad = client.post("/api/people/students", json={**body, "email": "neha@gmail.com"}, headers=bearer(admin))
    assert bad.status_code == 422 and "kiet.edu" in bad.json()["detail"]
    made = client.post("/api/people/students", json=body, headers=bearer(admin))
    assert made.status_code == 201, made.json()
    student = made.json()
    assert student["name"] == "Neha Verma" and student["roll_no"] == "240029019" + "99"
    assert client.post("/api/people/students", json=body, headers=bearer(admin)).json()["code"] == "exists"
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "people.create", AuditLog.entity_id == student["id"])).one()
    assert entry.reason == "Missing from the student sheet."
    # The roll number may be left blank until it is known.
    blank = {**body, "name": "Kavya Rao", "email": "kavya.rao@kiet.edu", "roll_no": ""}
    later = client.post("/api/people/students", json=blank, headers=bearer(admin))
    assert later.status_code == 201 and later.json()["roll_no"] is None
    # Then they join a team like anyone else.
    team = form(client, coordinator, run, students[:2]).json()
    join = {"person_id": student["id"], "reason": "Missing from the sheet."}
    added = client.post(f"/api/teams/{team['id']}/members", json=join, headers=bearer(coordinator))
    assert added.status_code == 200
