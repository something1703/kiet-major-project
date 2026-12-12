"""The Project Bank (Phase 2 step 2; Major Project Policy §6, §6.10, §15.2; Mini guidelines §3-4).

An entry's life: draft → submitted (outside sources: in_review, §6 "technically reviewed by the department") → approved,
returned or rejected. A returned entry is edited and submitted again; an approved one is retired when it is no longer
offered, and stays for history and for the repeat check.

Mini student topics take two steps: whoever reviews first (the committee, a coordinator) recommends, then the Dean
approves. A super admin may do both.

No repeats (§15.2): a title as similar as the setting `bank.similarity_threshold` to any earlier entry needs the
proposer's academic justification to be submitted, and someone with bank.override_similarity to approve it; approval
records each match in similarity_override.

Who sees what (roles-and-permissions §3): approved and retired entries are visible to all staff; other entries to their
proposer and, once submitted, to those who may review them. Students see their own proposals, and approved entries of
their programme in their department while the switch `bank.student_preferences` is on.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import ColumnElement, Integer, and_, cast, delete, exists, false, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import AppSetting, BankEntry, BankTag, Committee, Department, Person, ProgrammeRun, SimilarityOverride, Team, TeamMember
from ..models.bank import OUTSIDE_SOURCES
from ..permissions import Principal, Target
from ..schemas.bank import BankCreateInput, BankFields
from . import audit, notifications
from . import settings as app_settings

THRESHOLD_KEY = "bank.similarity_threshold"
REVIEWABLE = ("submitted", "in_review")
PROPOSER_EDITS = ("draft", "returned")
PUBLIC_TO_STAFF = ("approved", "retired")
FINAL_APPROVERS = ("dean", "super_admin")

FIELDS = (
    "title",
    "programme",
    "source",
    "category",
    "problem_statement",
    "domain",
    "required_skills",
    "expert_faculty",
    "industry_mentor",
    "interdisciplinary",
    "participating_departments",
    "sdgs",
    "sdg_not_applicable",
    "expected_outcomes",
    "committee_id",
    "external_source",
    "max_teams",
)
NULLABLE = frozenset({"industry_mentor", "committee_id", "external_source"})
LABELS = {
    "problem_statement": "the problem statement",
    "domain": "the domain",
    "expected_outcomes": "at least one expected outcome",
    "sdgs": "the SDGs it serves (or Not applicable)",
    "external_source": "who outside KIET suggested it",
    "participating_departments": "the participating departments",
    "committee_id": "the steering committee it goes to",
}

# §6.10 "Project Bank Identification", derived from what the entry says rather than typed in.
SOURCE_TAGS = {
    "faculty": "faculty_research",
    "consultancy": "consultancy",
    "alumni": "industry_alumni",
    "tbi": "tbi_suggested",
    "crpc": "crpc_industry_suggested",
    "student": "student_proposed",
    "interdisciplinary": "interdisciplinary",
    "societal_sdg": "sdg_based",
}
CATEGORY_TAGS = {"research": "faculty_research", "consultancy": "consultancy", "industry_alumni": "industry_alumni"}


def tags_for(entry: BankEntry) -> list[str]:
    tags = {SOURCE_TAGS[entry.source]}
    if entry.category in CATEGORY_TAGS:
        tags.add(CATEGORY_TAGS[entry.category])
    if entry.interdisciplinary or entry.category == "interdisciplinary":
        tags.add("interdisciplinary")
    if entry.sdgs:
        tags.add("sdg_based")
    return sorted(tags)


def is_mini_student_topic(entry: BankEntry) -> bool:
    return entry.programme == "mini" and entry.source == "student"


# ---------- Scope and visibility ----------


def target(db: Session, entry: BankEntry) -> Target:
    """The entry as a permission target. Committees in it: the Mini pool's steering committee, and for student-proposed
    Major entries the department's Department Project Committee (§6.6)."""
    committees = {str(entry.committee_id)} if entry.committee_id else set()
    if entry.source == "student" and entry.programme == "major":
        committees |= {
            str(committee_id)
            for committee_id in db.scalars(
                select(Committee.id).where(
                    Committee.department_id == entry.department_id, Committee.programme == "major", Committee.kind == "department_project"
                )
            )
        }
    return Target(department_id=entry.department_id, programme=entry.programme, committee_ids=frozenset(committees))


def _committee_condition(scope_id: str) -> ColumnElement[bool]:
    committee_id = uuid.UUID(scope_id)
    project_committee = exists().where(
        Committee.id == committee_id,
        Committee.kind == "department_project",
        Committee.programme == "major",
        Committee.department_id == BankEntry.department_id,
    )
    return or_(
        BankEntry.committee_id == committee_id, and_(BankEntry.source == "student", BankEntry.programme == "major", project_committee)
    )


def reviewable_by(principal: Principal) -> ColumnElement[bool]:
    """Entries the principal may review, as a WHERE condition (the same scope as permissions.can on target())."""
    return permissions.scope_filter(
        principal,
        "bank.review",
        department=BankEntry.department_id,
        programme=BankEntry.programme,
        extra={"committee": _committee_condition},
    )


def _student_programmes(db: Session, principal: Principal) -> list[str]:
    batch_id = db.scalar(select(Person.batch_id).where(Person.id == principal.person_id))
    if batch_id is None:
        return []
    return list(db.scalars(select(ProgrammeRun.programme).where(ProgrammeRun.batch_id == batch_id, ProgrammeRun.status == "active")))


def visible_to(db: Session, principal: Principal) -> ColumnElement[bool]:
    mine = BankEntry.proposed_by == principal.person_id
    if principal.kind == "student":
        # Their own proposals, and the project allocated to a team they are in.
        own_team = exists().where(
            Team.bank_entry_id == BankEntry.id,
            TeamMember.team_id == Team.id,
            TeamMember.person_id == principal.person_id,
            TeamMember.left_at.is_(None),
        )
        conditions = [mine, own_team]
        programmes = _student_programmes(db, principal) if app_settings.flag_enabled(db, "bank.student_preferences") else []
        if programmes and principal.department_id is not None:
            conditions.append(
                and_(
                    BankEntry.status == "approved",
                    BankEntry.department_id == principal.department_id,
                    BankEntry.programme.in_(programmes),
                )
            )
        return or_(*conditions)
    if principal.kind != "faculty":
        return or_(mine, false())
    return or_(mine, BankEntry.status.in_(PUBLIC_TO_STAFF), and_(BankEntry.status != "draft", reviewable_by(principal)))


def get_visible(db: Session, principal: Principal, entry_id: uuid.UUID, *, lock: bool = False) -> BankEntry:
    query = select(BankEntry).where(BankEntry.id == entry_id, visible_to(db, principal))
    entry = db.scalar(query.with_for_update(of=BankEntry) if lock else query)
    if entry is None:
        raise ApiError("This Project Bank entry was not found.", 404)
    return entry


# ---------- Similarity (§15.2) ----------


def similarity_threshold(db: Session) -> float:
    setting = db.get(AppSetting, THRESHOLD_KEY)
    if setting is None or not isinstance(setting.value, int | float):
        raise ApiError(f"The similarity threshold is not set (setting {THRESHOLD_KEY}). Ask a super admin to set it.", 500)
    return float(setting.value)


def similar(db: Session, title: str, *, exclude: uuid.UUID | None = None, limit: int = 10) -> list[dict[str, Any]]:
    """Earlier entries (not drafts) whose title is at least as similar as the threshold, most similar first. Team titles of
    earlier batches join this when teams arrive (Phase 2 step 4)."""
    threshold = similarity_threshold(db)
    # `%` uses the trigram index; its threshold is set for this transaction only.
    db.execute(select(func.set_config("pg_trgm.similarity_threshold", str(threshold), True)))
    score = func.similarity(BankEntry.title, title)
    query = (
        select(BankEntry.code, BankEntry.title, BankEntry.status, Department.code.label("department"), score.label("score"))
        .join(Department, Department.id == BankEntry.department_id)
        .where(BankEntry.title.op("%")(title), BankEntry.status != "draft")
        .order_by(score.desc(), BankEntry.code)
        .limit(limit)
    )
    if exclude is not None:
        query = query.where(BankEntry.id != exclude)
    teams = _team_titles(db, title, exclude)
    found = [
        {
            "ref": f"bank:{row.code}",
            "code": row.code,
            "title": row.title,
            "department": row.department,
            "status": row.status,
            "score": round(row.score, 3),
        }
        for row in db.execute(query)
    ]
    return sorted(found + teams, key=lambda match: -match["score"])[:limit]


def _team_titles(db: Session, title: str, exclude: uuid.UUID | None) -> list[dict[str, Any]]:
    """Titles teams have worked on (policy-rules §1.2: every earlier bank entry and team title), except the teams that
    took the entry being checked: their title is that entry's own."""
    score = func.similarity(Team.title, title)
    query = (
        select(Team.code, Team.title, Department.code.label("department"), score.label("score"))
        .join(Department, Department.id == Team.department_id)
        .where(Team.title.op("%")(title), Team.status != "withdrawn")
        .order_by(score.desc())
        .limit(10)
    )
    if exclude is not None:
        query = query.where(Team.bank_entry_id.is_distinct_from(exclude))
    return [
        {
            "ref": f"team:{row.code}",
            "code": row.code,
            "title": row.title,
            "department": row.department,
            "status": "team",
            "score": round(row.score, 3),
        }
        for row in db.execute(query)
    ]


# ---------- Writing ----------


def snapshot(entry: BankEntry) -> dict[str, Any]:
    return {field: (list(value) if isinstance(value, list) else value) for field in FIELDS for value in [getattr(entry, field)]}


def _apply(db: Session, principal: Principal, entry: BankEntry, data: BankFields) -> None:
    values = data.model_dump(exclude_unset=True, exclude={"reason", "department_id"})
    if principal.kind == "student":
        # Students propose their own topics (§6 source 5); the department decides how many teams may take one.
        values.pop("max_teams", None)
        values["source"] = "student"
    for field, value in values.items():
        if value is None and field not in NULLABLE:
            raise ApiError(f"{field.replace('_', ' ').capitalize()} can't be empty.", 422)
        if field == "external_source" and value == "":
            value = None
        setattr(entry, field, value)
    if entry.sdgs and entry.sdg_not_applicable:
        raise ApiError("Choose the SDGs it serves, or Not applicable, not both.", 422)
    _check_references(db, entry)


def _check_references(db: Session, entry: BankEntry) -> None:
    if entry.expert_faculty:
        found = set(db.scalars(select(Person.id).where(Person.id.in_(entry.expert_faculty), Person.kind == "faculty", Person.active)))
        if found != set(entry.expert_faculty):
            raise ApiError("Expert faculty must be active faculty members of KIET.", 422)
    if entry.participating_departments:
        if entry.department_id in entry.participating_departments:
            raise ApiError("Participating departments are the other departments taking part, not this one.", 422)
        found = set(db.scalars(select(Department.id).where(Department.id.in_(entry.participating_departments), Department.active)))
        if found != set(entry.participating_departments):
            raise ApiError("One of the participating departments was not found.", 422)
        entry.participating_departments = sorted(set(entry.participating_departments))
    if entry.committee_id is not None:
        committee = db.get(Committee, entry.committee_id)
        if committee is None or committee.department_id != entry.department_id or committee.kind != "steering":
            raise ApiError("Choose one of this department's steering committees.", 422)
        if committee.programme != entry.programme:
            raise ApiError("A steering committee's pool is for Mini Projects only.", 422)


def _set_tags(db: Session, entry: BankEntry) -> None:
    db.execute(delete(BankTag).where(BankTag.bank_entry_id == entry.id))
    db.add_all(BankTag(bank_entry_id=entry.id, tag=tag) for tag in tags_for(entry))


def next_code(db: Session, department: Department) -> str:
    """BANK-<department>-<nnnn>, numbered per department. The department row is locked, so two proposers saving at once
    get different numbers."""
    db.execute(select(Department.id).where(Department.id == department.id).with_for_update())
    last = db.scalar(
        select(func.max(cast(func.split_part(BankEntry.code, "-", -1), Integer))).where(BankEntry.department_id == department.id)
    )
    return f"BANK-{department.code}-{(last or 0) + 1:04d}"


def create(db: Session, principal: Principal, data: BankCreateInput) -> BankEntry:
    department_id = data.department_id or principal.department_id
    department = db.get(Department, department_id) if department_id is not None else None
    if department is None or not department.active:
        raise ApiError("Choose the department this project belongs to.", 422)
    committees = frozenset({str(data.committee_id)}) if data.committee_id else frozenset()
    grant = permissions.require(
        principal,
        "bank.create",
        Target(department_id=department.id, programme=data.programme, committee_ids=committees),
        entity="bank_entry",
    )
    entry = BankEntry(
        id=uuid7(),
        department_id=department.id,
        status="draft",
        proposed_by=principal.person_id,
        problem_statement="",
        domain="",
        required_skills=[],
        expert_faculty=[],
        interdisciplinary=False,
        participating_departments=[],
        sdgs=[],
        sdg_not_applicable=False,
        expected_outcomes=[],
        max_teams=1,
    )
    _apply(db, principal, entry, data)
    entry.code = next_code(db, department)
    db.add(entry)
    db.flush()
    _set_tags(db, entry)
    audit.record(
        db,
        principal.audit_actor(grant),
        "bank.create",
        "bank_entry",
        entry.id,
        after={"code": entry.code, **snapshot(entry)},
        department_id=entry.department_id,
    )
    db.commit()
    return entry


def edit_needs_reason(principal: Principal, entry: BankEntry) -> bool:
    """The proposer shapes their own draft or returned entry freely; anyone else's change, or a change after review has
    started, is explained in the log (CLAUDE.md: changes after the first save need a reason)."""
    return not (entry.proposed_by == principal.person_id and entry.status in PROPOSER_EDITS)


def _edit_grant(db: Session, principal: Principal, entry: BankEntry) -> permissions.Grant:
    if entry.status in ("rejected", "retired"):
        raise ApiError(f"A {entry.status} entry is kept as it is. Propose a new entry instead.", 409)
    scope = target(db, entry)
    if entry.proposed_by == principal.person_id and entry.status in PROPOSER_EDITS:
        return permissions.require(principal, "bank.create", scope, entity=f"bank_entry:{entry.id}")
    grant = permissions.granting(principal, "bank.review", scope)
    if grant is None:
        if entry.proposed_by == principal.person_id:
            raise ApiError("This entry is with the reviewers. You can change it if they return it to you.", 409)
        permissions.require(principal, "bank.review", scope, entity=f"bank_entry:{entry.id}")
    assert grant is not None
    return grant


def edit(db: Session, principal: Principal, entry_id: uuid.UUID, data: BankFields, reason: str | None) -> BankEntry:
    entry = get_visible(db, principal, entry_id, lock=True)
    grant = _edit_grant(db, principal, entry)
    if edit_needs_reason(principal, entry) and not reason:
        raise ApiError("Give a reason for this change (at least 10 characters).", 422, code="reason_required")
    before = snapshot(entry)
    _apply(db, principal, entry, data)
    changed_before, changed_after = audit.changed_fields(before, snapshot(entry))
    if not changed_after:
        raise ApiError("Nothing to change.", 422)
    db.flush()
    _set_tags(db, entry)
    audit.record(
        db,
        principal.audit_actor(grant),
        "bank.edit",
        "bank_entry",
        entry.id,
        before=changed_before,
        after=changed_after,
        reason=reason,
        department_id=entry.department_id,
    )
    db.commit()
    return entry


def missing_fields(entry: BankEntry) -> list[str]:
    """What a submitted entry must have (Phase 2 step 2: the policy's required fields)."""
    missing = []
    if not entry.problem_statement.strip():
        missing.append("problem_statement")
    if not entry.domain.strip():
        missing.append("domain")
    if not entry.expected_outcomes:
        missing.append("expected_outcomes")
    if not entry.sdgs and not entry.sdg_not_applicable:
        missing.append("sdgs")
    if entry.source in OUTSIDE_SOURCES and not entry.external_source:
        missing.append("external_source")
    if entry.interdisciplinary and not entry.participating_departments:
        missing.append("participating_departments")
    if entry.programme == "mini" and entry.committee_id is None:
        missing.append("committee_id")
    return missing


def _check_topic_deadline(db: Session) -> None:
    """Mini guidelines: student topics reach the committee before the Semester 5 end-semester exams (a setting)."""
    deadline = app_settings.value(db, "mini.topic_deadline")
    if deadline and date.today() > date.fromisoformat(deadline):
        shown = date.fromisoformat(deadline).strftime("%-d %B %Y")
        raise ApiError(
            f"Mini Project topics had to be sent by {shown}. Ask your committee about a pool problem instead.", 409, code="deadline"
        )


def submit(db: Session, principal: Principal, entry_id: uuid.UUID, similarity_reason: str | None) -> BankEntry:
    entry = get_visible(db, principal, entry_id, lock=True)
    if entry.status not in PROPOSER_EDITS:
        raise ApiError("Only a draft or a returned entry can be sent for review.", 409)
    if entry.proposed_by != principal.person_id:
        # Sending is the proposer's decision, and the justification for a similar title is theirs to give (§15.2).
        raise ApiError("Only the person who proposed it sends it for review.", 403, code="not_proposer")
    grant = _edit_grant(db, principal, entry)
    if is_mini_student_topic(entry):
        _check_topic_deadline(db)
    missing = missing_fields(entry)
    if missing:
        raise ApiError("Fill in " + ", ".join(LABELS[field] for field in missing) + ", then send it for review.", 422, code="incomplete")
    matches = similar(db, entry.title, exclude=entry.id)
    reason = similarity_reason or entry.similarity_reason
    if matches and not reason:
        titles = "; ".join(f"{match['code']} ({round(match['score'] * 100)}%)" for match in matches[:3])
        raise ApiError(
            f"This title is close to earlier projects: {titles}. Change the title, or give an academic justification to send it anyway.",
            409,
            code="similar",
        )
    before = {"status": entry.status}
    entry.status = "in_review" if entry.source in OUTSIDE_SOURCES else "submitted"
    entry.similarity_reason = reason if matches else None
    entry.recommended_by = None
    entry.recommended_at = None
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "bank.submit",
        "bank_entry",
        entry.id,
        before=before,
        after={"status": entry.status, "similar": [match["ref"] for match in matches]},
        reason=entry.similarity_reason,
        department_id=entry.department_id,
    )
    db.commit()
    return entry


def review(db: Session, principal: Principal, entry_id: uuid.UUID, decision: str, remark: str | None) -> BankEntry:
    entry = get_visible(db, principal, entry_id, lock=True)
    scope = target(db, entry)
    grant = permissions.require(principal, "bank.review", scope, entity=f"bank_entry:{entry.id}")
    if entry.status not in REVIEWABLE:
        raise ApiError("This entry is not waiting for a review.", 409)
    if entry.proposed_by == principal.person_id and grant.role != "super_admin":
        raise ApiError("Someone else reviews an entry you proposed.", 403, code="own_entry")
    remark = (remark or "").strip() or None
    if decision != "approve" and (remark is None or len(remark) < 10):
        raise ApiError("Write a remark of at least 10 characters. The proposer reads it.", 422)
    before = {"status": entry.status}
    action = f"bank.{decision}"
    now = datetime.now(UTC)
    if decision == "approve":
        action, grant = _approve(db, principal, entry, scope, now, grant)
    else:
        entry.status = "returned" if decision == "return" else "rejected"
        entry.recommended_by = None if decision == "return" else entry.recommended_by
        entry.recommended_at = None if decision == "return" else entry.recommended_at
    entry.review_remark = remark
    entry.reviewed_by = principal.person_id
    entry.reviewed_at = now
    db.flush()
    _notify_review(db, principal, entry, action, remark)
    audit.record(
        db,
        principal.audit_actor(grant),
        action,
        "bank_entry",
        entry.id,
        before=before,
        after={"status": entry.status, "remark": remark},
        reason=remark,
        department_id=entry.department_id,
    )
    db.commit()
    return entry


def _notify_review(db: Session, principal: Principal, entry: BankEntry, action: str, remark: str | None) -> None:
    """The proposer hears every decision; for a recommended Mini topic, the department's Deans hear it is their turn."""
    words = {
        "bank.approve": "was approved",
        "bank.return": "was returned to you",
        "bank.reject": "was rejected",
        "bank.recommend": "was recommended to the Dean",
    }
    key = f"{action}:{entry.id}:{entry.reviewed_at.isoformat() if entry.reviewed_at else ''}"
    notifications.notify(
        db,
        [entry.proposed_by],
        kind=action,
        key=key,
        title=f"{entry.code} {words[action]}",
        body=f"{entry.title}" + (f"\n\nRemark: {remark}" if remark else ""),
        student_link=f"/bank/entry/?id={entry.id}",
        staff_link=f"/staff/bank/entry/?id={entry.id}",
        skip=principal.person_id,
    )
    if action == "bank.recommend":
        notifications.notify(
            db,
            notifications.holders(db, "dean", "department", entry.department_id),
            kind="bank.dean_step",
            key=f"bank.dean_step:{entry.id}:{entry.recommended_at.isoformat() if entry.recommended_at else ''}",
            title=f"A student topic needs your approval: {entry.code}",
            body=entry.title,
            staff_link=f"/staff/bank/entry/?id={entry.id}",
            skip=principal.person_id,
        )


def _approve(
    db: Session, principal: Principal, entry: BankEntry, scope: Target, now: datetime, grant: permissions.Grant
) -> tuple[str, permissions.Grant]:
    """Approves, or for a Mini student topic records the recommendation. Returns the log action and the deciding role."""
    grants = permissions.covering_grants(principal, "bank.review", scope)
    final = next((grant for grant in grants if grant.role in FINAL_APPROVERS), None)
    if is_mini_student_topic(entry):
        is_super_admin = final is not None and final.role == "super_admin"
        if entry.recommended_by is None and not is_super_admin:
            recommender = next((g for g in grants if g.role not in FINAL_APPROVERS), None)
            if recommender is None:
                raise ApiError("The committee recommends a student topic before the Dean approves it.", 409, code="needs_recommendation")
            entry.recommended_by = principal.person_id
            entry.recommended_at = now
            entry.status = "in_review"
            return "bank.recommend", recommender
        if final is None:
            raise ApiError("The Dean approves this topic now; the committee has already recommended it.", 403, code="dean_step")
        if entry.recommended_by == principal.person_id and not is_super_admin:
            raise ApiError("You recommended this topic, so another person approves it.", 403, code="dean_step")
    _record_similarity_overrides(db, principal, entry, scope)
    entry.status = "approved"
    return "bank.approve", final if is_mini_student_topic(entry) and final is not None else grant


def _record_similarity_overrides(db: Session, principal: Principal, entry: BankEntry, scope: Target) -> None:
    matches = similar(db, entry.title, exclude=entry.id)
    if not matches:
        return
    permissions.require(principal, "bank.override_similarity", scope, entity=f"bank_entry:{entry.id}")
    if not entry.similarity_reason:
        raise ApiError(
            "This title is close to earlier projects and has no academic justification. Return it to the proposer to add one.",
            409,
            code="similar",
        )
    db.execute(
        insert(SimilarityOverride)
        .values(
            [
                {
                    "id": uuid7(),
                    "bank_entry_id": entry.id,
                    "matched_title": match["title"],
                    "matched_ref": match["ref"],
                    "score": match["score"],
                    "reason": entry.similarity_reason,
                    "approved_by": principal.person_id,
                }
                for match in matches
            ]
        )
        .on_conflict_do_nothing(constraint="uq_similarity_override_entry_match")
    )


def retire(db: Session, principal: Principal, entry_id: uuid.UUID, reason: str) -> BankEntry:
    entry = get_visible(db, principal, entry_id, lock=True)
    grant = permissions.require(principal, "bank.review", target(db, entry), entity=f"bank_entry:{entry.id}")
    if entry.status != "approved":
        raise ApiError("Only an approved entry can be retired.", 409)
    entry.status = "retired"
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "bank.retire",
        "bank_entry",
        entry.id,
        before={"status": "approved"},
        after={"status": "retired"},
        reason=reason,
        department_id=entry.department_id,
    )
    db.commit()
    return entry


# ---------- Reading ----------


def faculty_choices(db: Session, principal: Principal, q: str) -> list[dict[str, Any]]:
    """Active faculty by name or employee number, for the expert-faculty field: names, departments and staff numbers only
    (the number tells apart two people of the same name), no contacts, so anyone who may propose an entry may search."""
    if not permissions.has_any(principal, "bank.create"):
        permissions.require_any(principal, "bank.review")
    pattern = f"%{_escape_like(q.strip())}%"
    rows = db.execute(
        select(Person.id, Person.name, Department.code, Person.employee_no)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(
            Person.kind == "faculty",
            Person.active,
            or_(Person.name.ilike(pattern, escape="\\"), Person.employee_no.ilike(pattern, escape="\\")),
        )
        .order_by(Person.name, Person.id)
        .limit(20)
    )
    return [{"id": row.id, "name": row.name, "department": row.code, "employee_no": row.employee_no} for row in rows]


def list_entries(
    db: Session,
    principal: Principal,
    *,
    programme: str | None = None,
    department_id: int | None = None,
    status: str | None = None,
    source: str | None = None,
    category: str | None = None,
    domain: str | None = None,
    sdg: int | None = None,
    tag: str | None = None,
    interdisciplinary: bool | None = None,
    q: str | None = None,
    mine: bool = False,
    to_review: bool = False,
    committee_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    conditions: list[ColumnElement[bool]] = [visible_to(db, principal)]
    if programme:
        conditions.append(BankEntry.programme == programme)
    if department_id is not None:
        conditions.append(BankEntry.department_id == department_id)
    if status:
        conditions.append(BankEntry.status == status)
    if source:
        conditions.append(BankEntry.source == source)
    if category:
        conditions.append(BankEntry.category == category)
    if domain:
        conditions.append(BankEntry.domain.ilike(f"%{_escape_like(domain)}%", escape="\\"))
    if sdg is not None:
        conditions.append(BankEntry.sdgs.any(sdg))
    if tag:
        conditions.append(exists().where(BankTag.bank_entry_id == BankEntry.id, BankTag.tag == tag))
    if interdisciplinary is not None:
        conditions.append(BankEntry.interdisciplinary.is_(interdisciplinary))
    if q:
        pattern = f"%{_escape_like(q)}%"
        conditions.append(
            or_(
                BankEntry.title.ilike(pattern, escape="\\"),
                BankEntry.code.ilike(pattern, escape="\\"),
                BankEntry.domain.ilike(pattern, escape="\\"),
            )
        )
    if mine:
        conditions.append(BankEntry.proposed_by == principal.person_id)
    if committee_id is not None:
        conditions.append(BankEntry.committee_id == committee_id)
    if to_review:
        conditions.append(
            and_(BankEntry.status.in_(REVIEWABLE), reviewable_by(principal), BankEntry.proposed_by.is_distinct_from(principal.person_id))
        )
    total = db.scalar(select(func.count()).select_from(BankEntry).where(*conditions)) or 0
    entries = list(
        db.scalars(select(BankEntry).where(*conditions).order_by(BankEntry.updated_at.desc(), BankEntry.id).limit(limit).offset(offset))
    )
    return summaries(db, entries), total


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _names(db: Session, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    ids = {person_id for person_id in ids if person_id is not None}
    return dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(ids))).all()) if ids else {}


def summaries(db: Session, entries: list[BankEntry]) -> list[dict[str, Any]]:
    if not entries:
        return []
    departments = dict(db.execute(select(Department.id, Department.code)).all())
    names = _names(db, {entry.proposed_by for entry in entries})
    taken = dict(
        db.execute(
            select(Team.bank_entry_id, func.count())
            .where(Team.bank_entry_id.in_([entry.id for entry in entries]), Team.status.in_(("forming", "active")))
            .group_by(Team.bank_entry_id)
        ).all()
    )
    tags: dict[uuid.UUID, list[str]] = {}
    for entry_id, tag in db.execute(
        select(BankTag.bank_entry_id, BankTag.tag).where(BankTag.bank_entry_id.in_([entry.id for entry in entries])).order_by(BankTag.tag)
    ):
        tags.setdefault(entry_id, []).append(tag)
    return [
        {
            "id": entry.id,
            "code": entry.code,
            "programme": entry.programme,
            "title": entry.title,
            "department_id": entry.department_id,
            "department": departments.get(entry.department_id, ""),
            "source": entry.source,
            "category": entry.category,
            "domain": entry.domain,
            "status": entry.status,
            "interdisciplinary": entry.interdisciplinary,
            "sdgs": list(entry.sdgs),
            "tags": tags.get(entry.id, []),
            "max_teams": entry.max_teams,
            "taken": taken.get(entry.id, 0),
            "proposed_by": names.get(entry.proposed_by) if entry.proposed_by else None,
            "updated_at": entry.updated_at,
        }
        for entry in entries
    ]


def detail(db: Session, principal: Principal, entry: BankEntry) -> dict[str, Any]:
    scope = target(db, entry)
    overrides = list(
        db.scalars(select(SimilarityOverride).where(SimilarityOverride.bank_entry_id == entry.id).order_by(SimilarityOverride.score.desc()))
    )
    names = _names(db, {entry.recommended_by, entry.reviewed_by, *entry.expert_faculty, *(override.approved_by for override in overrides)})
    committee = db.get(Committee, entry.committee_id) if entry.committee_id else None
    mine = entry.proposed_by == principal.person_id
    grants = permissions.covering_grants(principal, "bank.review", scope)
    may_review = bool(grants) and (not mine or any(grant.role == "super_admin" for grant in grants))
    awaiting_dean = is_mini_student_topic(entry) and entry.status in REVIEWABLE and entry.recommended_by is not None
    may_edit = entry.status not in ("rejected", "retired") and (
        (mine and entry.status in PROPOSER_EDITS and permissions.can(principal, "bank.create", scope)) or bool(grants)
    )
    return {
        **summaries(db, [entry])[0],
        "problem_statement": entry.problem_statement,
        "required_skills": list(entry.required_skills),
        "expert_faculty": [{"id": person_id, "name": names.get(person_id, "")} for person_id in entry.expert_faculty],
        "industry_mentor": entry.industry_mentor,
        "participating_departments": list(entry.participating_departments),
        "sdg_not_applicable": entry.sdg_not_applicable,
        "expected_outcomes": list(entry.expected_outcomes),
        "committee_id": entry.committee_id,
        "committee": committee.name if committee else None,
        "external_source": entry.external_source,
        "proposed_by_id": entry.proposed_by,
        "recommended_by": names.get(entry.recommended_by) if entry.recommended_by else None,
        "recommended_at": entry.recommended_at,
        "review_remark": entry.review_remark,
        "reviewed_by": names.get(entry.reviewed_by) if entry.reviewed_by else None,
        "reviewed_at": entry.reviewed_at,
        "similarity_reason": entry.similarity_reason,
        "created_at": entry.created_at,
        "overrides": [
            {
                "matched_ref": override.matched_ref,
                "matched_title": override.matched_title,
                "score": float(override.score),
                "reason": override.reason,
                "approved_by": names.get(override.approved_by, ""),
                "created_at": override.created_at,
            }
            for override in overrides
        ],
        "can_edit": may_edit,
        "can_submit": entry.status in PROPOSER_EDITS and mine and permissions.can(principal, "bank.create", scope),
        "can_review": entry.status in REVIEWABLE and may_review,
        "can_retire": entry.status == "approved" and bool(grants),
        "can_override_similarity": permissions.can(principal, "bank.override_similarity", scope),
        "awaiting_dean": awaiting_dean,
    }
