"""The Project Bank (Phase 2 step 2): drafts, required fields, outside-source review, the repeat check, reviews, the Mini
Dean step, retiring, and who sees what. Titles are random words, so earlier tests' entries never look similar."""

import uuid

import pytest
from sqlalchemy import select

from app.ids import uuid7
from app.models import AuditLog, Committee, FeatureFlag, ProgrammeRun, SimilarityOverride
from conftest import bearer


def title() -> str:
    return " ".join(uuid.uuid4().hex[:7] for _ in range(4))


def complete(**values) -> dict:
    """Every field submitting needs (Phase 2 step 2: the policy's required fields)."""
    return {
        "title": title(),
        "programme": "major",
        "source": "faculty",
        "category": "research",
        "problem_statement": "Farmers lose a fifth of the harvest to late irrigation decisions.",
        "domain": "IoT",
        "required_skills": ["Python", "python", " Embedded C "],
        "expected_outcomes": ["product.prototype", "research.publication"],
        "sdgs": [2, 6],
        **values,
    }


def last(db, action: str, entity_id) -> AuditLog:
    return db.scalar(select(AuditLog).where(AuditLog.action == action, AuditLog.entity_id == str(entity_id)).order_by(AuditLog.id.desc()))


@pytest.fixture
def dept(make):
    return make.department()


def create(client, person, **values) -> dict:
    response = client.post("/api/bank", json=values or complete(), headers=bearer(person))
    assert response.status_code == 201, response.text
    return response.json()


def test_any_faculty_member_drafts_for_their_own_department_with_a_code_and_tags(client, make, dept, db):
    teacher = make.person("faculty", dept)
    first = create(client, teacher)
    second = create(client, teacher, **complete(interdisciplinary=True, participating_departments=[make.department().id]))
    assert first["code"] == f"BANK-{dept.code}-0001"
    assert second["code"] == f"BANK-{dept.code}-0002"
    assert first["status"] == "draft"
    assert first["required_skills"] == ["Python", "Embedded C"]
    assert first["tags"] == ["faculty_research", "sdg_based"]
    assert "interdisciplinary" in second["tags"]
    assert last(db, "bank.create", first["id"]).department_id == dept.id
    elsewhere = client.post("/api/bank", json={**complete(), "department_id": make.department().id}, headers=bearer(teacher))
    assert elsewhere.status_code == 403


def test_submitting_needs_every_required_field_and_outside_sources_go_to_technical_review(client, make, dept):
    coordinator = make.staff("project_coordinator", dept)
    draft = create(client, coordinator, title=title(), programme="major", source="tbi", category="innovation_technology")
    incomplete = client.post(f"/api/bank/{draft['id']}/submit", json={}, headers=bearer(coordinator))
    assert incomplete.status_code == 422
    assert incomplete.json()["code"] == "incomplete"
    assert "who outside KIET suggested it" in incomplete.json()["detail"]
    fields = complete(external_source="KIET TBI, cohort 2026")
    del fields["title"], fields["programme"], fields["source"], fields["category"]
    assert client.patch(f"/api/bank/{draft['id']}", json=fields, headers=bearer(coordinator)).status_code == 200
    submitted = client.post(f"/api/bank/{draft['id']}/submit", json={}, headers=bearer(coordinator))
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "in_review"
    assert submitted.json()["tags"] == ["sdg_based", "tbi_suggested"]


def test_sdgs_or_not_applicable_but_not_both(client, make, dept):
    teacher = make.person("faculty", dept)
    both = client.post("/api/bank", json=complete(sdg_not_applicable=True), headers=bearer(teacher))
    assert both.status_code == 422
    assert client.post("/api/bank", json=complete(sdgs=[18]), headers=bearer(teacher)).status_code == 422


def test_review_return_edit_and_approve(client, make, dept, db):
    teacher = make.person("faculty", dept)
    coordinator = make.staff("project_coordinator", dept)
    entry = create(client, teacher)
    assert client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(teacher)).json()["status"] == "submitted"
    # The proposer waits; reviewers see it in their queue.
    locked = client.patch(f"/api/bank/{entry['id']}", json={"domain": "Agritech"}, headers=bearer(teacher))
    assert locked.status_code == 409
    queue = client.get("/api/bank", params={"to_review": True}, headers=bearer(coordinator)).json()
    assert entry["id"] in [item["id"] for item in queue["items"]]
    no_remark = client.post(f"/api/bank/{entry['id']}/review", json={"decision": "return"}, headers=bearer(coordinator))
    assert no_remark.status_code == 422
    returned = client.post(
        f"/api/bank/{entry['id']}/review",
        json={"decision": "return", "remark": "Narrow the scope to one crop."},
        headers=bearer(coordinator),
    )
    assert returned.json()["status"] == "returned"
    not_theirs = client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(coordinator))
    assert not_theirs.status_code == 403
    assert not_theirs.json()["code"] == "not_proposer"
    assert returned.json()["review_remark"] == "Narrow the scope to one crop."
    # Back with the proposer: changed freely, sent again, approved.
    assert client.patch(f"/api/bank/{entry['id']}", json={"domain": "Agritech"}, headers=bearer(teacher)).status_code == 200
    assert client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(teacher)).status_code == 200
    approved = client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(coordinator))
    assert approved.json()["status"] == "approved", approved.text
    assert approved.json()["reviewed_by"] == coordinator.name
    entry_log = last(db, "bank.approve", entry["id"])
    assert entry_log.actor_role == "project_coordinator"
    assert entry_log.before == {"status": "submitted"}


def test_nobody_reviews_their_own_entry(client, make, dept):
    coordinator = make.staff("project_coordinator", dept)
    entry = create(client, coordinator)
    client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(coordinator))
    own = client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(coordinator))
    assert own.status_code == 403
    assert own.json()["code"] == "own_entry"


def test_changing_someone_elses_entry_needs_a_reason(client, make, dept, db):
    teacher = make.person("faculty", dept)
    admin = make.staff("dept_admin", dept)
    entry = create(client, teacher)
    client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(teacher))
    silent = client.patch(f"/api/bank/{entry['id']}", json={"max_teams": 2}, headers=bearer(admin))
    assert silent.status_code == 422
    assert silent.json()["code"] == "reason_required"
    changed = client.patch(f"/api/bank/{entry['id']}", json={"max_teams": 2, "reason": "Two sections asked for it."}, headers=bearer(admin))
    assert changed.status_code == 200
    log = last(db, "bank.edit", entry["id"])
    assert (log.before, log.after, log.reason) == ({"max_teams": 1}, {"max_teams": 2}, "Two sections asked for it.")


def test_similar_titles_need_a_justification_and_an_override(client, make, dept, db):
    earlier_department = make.department()
    earlier_coordinator = make.staff("project_coordinator", earlier_department)
    old = create(client, earlier_coordinator, **complete(title="Smart irrigation controller for small farms"))
    assert client.post(f"/api/bank/{old['id']}/submit", json={}, headers=bearer(earlier_coordinator)).status_code == 200
    teacher = make.person("faculty", dept)
    entry = create(client, teacher, **complete(title="Smart irrigation controllers for small farms"))
    matches = client.get("/api/bank/similar", params={"title": entry["title"], "exclude": entry["id"]}, headers=bearer(teacher)).json()
    assert [match["code"] for match in matches] == [old["code"]]
    assert matches[0]["score"] >= 0.6
    refused = client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(teacher))
    assert refused.status_code == 409
    assert refused.json()["code"] == "similar"
    assert old["code"] in refused.json()["detail"]
    justification = "Uses soil-moisture forecasting rather than fixed thresholds; a different research question."
    sent = client.post(f"/api/bank/{entry['id']}/submit", json={"similarity_reason": justification}, headers=bearer(teacher))
    assert sent.status_code == 200
    assert last(db, "bank.submit", entry["id"]).after["similar"] == [f"bank:{old['code']}"]
    # A committee member reviews but does not override the repeat check; a coordinator does.
    committee = Committee(
        id=uuid7(), department_id=dept.id, programme="major", kind="department_project", name=f"DPC {uuid.uuid4().hex[:6]}"
    )
    make._save(committee)
    member = make.person("faculty", dept)
    make.role(member, "committee_member", "committee", committee.id)
    student_like = client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(member))
    assert student_like.status_code == 404  # not student-proposed: outside the committee's scope, so not even shown
    coordinator = make.staff("project_coordinator", dept)
    approved = client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(coordinator))
    assert approved.status_code == 200, approved.text
    overrides = db.scalars(select(SimilarityOverride).where(SimilarityOverride.bank_entry_id == uuid.UUID(entry["id"]))).all()
    assert [(o.matched_ref, o.reason, o.approved_by) for o in overrides] == [(f"bank:{old['code']}", justification, coordinator.id)]
    assert approved.json()["overrides"][0]["approved_by"] == coordinator.name


def test_the_department_project_committee_reviews_student_proposals_but_cannot_override(client, make, dept):
    committee = make._save(
        Committee(id=uuid7(), department_id=dept.id, programme="major", kind="department_project", name=f"DPC {uuid.uuid4().hex[:6]}")
    )
    member = make.person("faculty", dept)
    make.role(member, "committee_member", "committee", committee.id)
    student = make.person("student", dept)
    coordinator = make.staff("project_coordinator", dept)
    base = create(client, coordinator, **complete(title="Campus bus tracking with live arrival estimates"))
    assert client.post(f"/api/bank/{base['id']}/submit", json={}, headers=bearer(coordinator)).status_code == 200
    topic = create(client, student, **complete(title=title(), source="faculty", max_teams=5))
    assert (topic["source"], topic["max_teams"]) == ("student", 1)
    assert client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student)).status_code == 200
    assert (
        client.post(f"/api/bank/{topic['id']}/review", json={"decision": "approve"}, headers=bearer(member)).json()["status"] == "approved"
    )
    similar = create(client, student, **complete(title="Campus bus tracking with live arrival estimate"))
    reason = "We add crowd-sourced delay reports, which the earlier project did not attempt at all."
    client.post(f"/api/bank/{similar['id']}/submit", json={"similarity_reason": reason}, headers=bearer(student))
    refused = client.post(f"/api/bank/{similar['id']}/review", json={"decision": "approve"}, headers=bearer(member))
    assert refused.status_code == 403
    rejected = client.post(
        f"/api/bank/{similar['id']}/review",
        json={"decision": "reject", "remark": "Too close to an approved topic."},
        headers=bearer(member),
    )
    assert rejected.json()["status"] == "rejected"


def test_mini_student_topics_are_recommended_then_approved_by_the_dean(client, make, dept, db):
    committee = make._save(
        Committee(id=uuid7(), department_id=dept.id, programme="mini", kind="steering", name=f"AI {uuid.uuid4().hex[:6]}")
    )
    member = make.person("faculty", dept)
    make.role(member, "committee_member", "committee", committee.id)
    dean = make.staff("dean", dept)
    student = make.person("student", dept)
    topic = create(client, student, **complete(programme="mini", committee_id=str(committee.id)))
    client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student))
    early = client.post(f"/api/bank/{topic['id']}/review", json={"decision": "approve"}, headers=bearer(dean))
    assert early.status_code == 409
    assert early.json()["code"] == "needs_recommendation"
    recommended = client.post(
        f"/api/bank/{topic['id']}/review", json={"decision": "approve", "remark": "Good scope."}, headers=bearer(member)
    )
    assert recommended.json()["status"] == "in_review"
    assert recommended.json()["recommended_by"] == member.name
    assert last(db, "bank.recommend", topic["id"]).actor_role == "committee_member"
    again = client.post(f"/api/bank/{topic['id']}/review", json={"decision": "approve"}, headers=bearer(member))
    assert again.status_code == 403
    assert again.json()["code"] == "dean_step"
    detail = client.get(f"/api/bank/{topic['id']}", headers=bearer(dean)).json()
    assert detail["awaiting_dean"] and detail["can_review"]
    approved = client.post(f"/api/bank/{topic['id']}/review", json={"decision": "approve"}, headers=bearer(dean))
    assert approved.json()["status"] == "approved"
    assert last(db, "bank.approve", topic["id"]).actor_role == "dean"


def test_who_sees_what(client, make, dept):
    teacher = make.person("faculty", dept)
    other_department_teacher = make.person("faculty", make.department())
    coordinator = make.staff("project_coordinator", dept)
    mini_coordinator = make.staff("project_coordinator", dept, programme="mini")
    draft = create(client, teacher)
    pending = create(client, teacher)
    client.post(f"/api/bank/{pending['id']}/submit", json={}, headers=bearer(teacher))
    approved = create(client, teacher)
    client.post(f"/api/bank/{approved['id']}/submit", json={}, headers=bearer(teacher))
    client.post(f"/api/bank/{approved['id']}/review", json={"decision": "approve"}, headers=bearer(coordinator))

    def seen(person) -> set[str]:
        items = client.get("/api/bank", params={"department": dept.id}, headers=bearer(person)).json()["items"]
        return {item["id"] for item in items}

    assert seen(teacher) >= {draft["id"], pending["id"], approved["id"]}
    assert seen(coordinator) >= {pending["id"], approved["id"]} and draft["id"] not in seen(coordinator)
    assert pending["id"] not in seen(mini_coordinator)  # a Mini coordinator does not review Major entries
    assert approved["id"] in seen(other_department_teacher) and pending["id"] not in seen(other_department_teacher)
    assert client.get(f"/api/bank/{draft['id']}", headers=bearer(coordinator)).status_code == 404


def test_students_see_their_programmes_bank_only_while_the_switch_is_on(client, make, dept):
    section = make.section(dept)
    student = make.person("student", dept, section)
    coordinator = make.staff("project_coordinator", dept)
    teacher = make.person("faculty", dept)
    entry = create(client, teacher)
    client.post(f"/api/bank/{entry['id']}/submit", json={}, headers=bearer(teacher))
    client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(coordinator))
    make._save(
        ProgrammeRun(
            id=uuid7(),
            programme="major",
            batch_id=section.batch_id,
            name="Major 2027",
            team_min=3,
            team_max=4,
            penalty_project_on=True,
            penalty_members_on=True,
            status="active",
        )
    )
    url = f"/api/bank/{entry['id']}"
    assert client.get(url, headers=bearer(student)).status_code == 404
    flag = make.session.get(FeatureFlag, "bank.student_preferences") or FeatureFlag(key="bank.student_preferences", note="")
    flag.enabled = True
    make._save(flag)
    try:
        assert client.get(url, headers=bearer(student)).status_code == 200
    finally:
        flag.enabled = False
        make._save(flag)


def test_retiring_needs_an_approved_entry_and_a_reason(client, make, dept, db):
    teacher = make.person("faculty", dept)
    admin = make.staff("dept_admin", dept)
    entry = create(client, teacher)
    url = f"/api/bank/{entry['id']}"
    client.post(f"{url}/submit", json={}, headers=bearer(teacher))
    assert client.post(f"{url}/retire", json={"reason": "No longer offered."}, headers=bearer(admin)).status_code == 409
    client.post(f"{url}/review", json={"decision": "approve"}, headers=bearer(admin))
    assert client.post(f"{url}/retire", json={"reason": "short"}, headers=bearer(admin)).status_code == 422
    retired = client.post(f"{url}/retire", json={"reason": "The lab equipment was moved."}, headers=bearer(admin))
    assert retired.json()["status"] == "retired"
    assert client.patch(url, json={"domain": "x"}, headers=bearer(admin)).status_code == 409
    assert last(db, "bank.retire", entry["id"]).reason == "The lab equipment was moved."


def test_mini_topics_need_a_committee_and_respect_the_deadline(client, make, dept):
    admin = make.super_admin()
    committee = make._save(
        Committee(id=uuid7(), department_id=dept.id, programme="mini", kind="steering", name=f"Web {uuid.uuid4().hex[:6]}")
    )
    student = make.person("student", dept)
    assert [c["id"] for c in client.get("/api/committees", headers=bearer(student)).json()] == [str(committee.id)]
    topic = create(client, student, **complete(programme="mini"))
    no_committee = client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student))
    assert no_committee.status_code == 422
    assert "steering committee" in no_committee.json()["detail"]
    client.patch(f"/api/bank/{topic['id']}", json={"committee_id": str(committee.id)}, headers=bearer(student))
    set_deadline = client.put(
        "/api/settings/values/mini.topic_deadline",
        json={"value": "2020-01-31", "reason": "Semester 5 exams start in February."},
        headers=bearer(admin),
    )
    assert set_deadline.status_code == 204, set_deadline.text
    try:
        late = client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student))
        assert late.status_code == 409
        assert late.json()["code"] == "deadline"
    finally:
        client.put(
            "/api/settings/values/mini.topic_deadline", json={"value": None, "reason": "Cleared after the test run."}, headers=bearer(admin)
        )
    assert client.post(f"/api/bank/{topic['id']}/submit", json={}, headers=bearer(student)).status_code == 200
