"""Proposals (Phase 3 step 2; Major Project Policy §8; Mini guidelines "topic and tech stack").

The sections come from the programme's active proposal_template (data, so Annexure I replaces it as a new version, C4).
Any member edits the draft (the page autosaves) and any member submits once every required section is filled. Major:
the supervisor approves, then the department (coordinator or HOD); Mini: the steering committee. Each may return it with
a remark (the team edits a new version) or reject it (a rejection every member sees). Old versions stay for comparison.
"""

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import Person, Proposal, ProposalReview, ProposalTemplate, Team, TeamMentor
from ..permissions import Principal
from . import audit, change_requests, notifications, rejections, teams

EDITABLE = ("draft",)
MAX_SECTION_BYTES = 60_000
# (status the proposal is in) → (the step deciding it, the status an approval moves it to)
MAJOR_STEPS = {"submitted": ("supervisor", "supervisor_approved"), "supervisor_approved": ("department", "approved")}
MINI_STEPS = {"submitted": ("committee", "approved")}
STEP_ROLES = {"supervisor": ("mentor",), "committee": ("committee_member",), "department": ("project_coordinator", "dept_admin")}


def template(db: Session, programme: str) -> ProposalTemplate:
    found = db.scalar(
        select(ProposalTemplate)
        .where(ProposalTemplate.programme == programme, ProposalTemplate.active)
        .order_by(ProposalTemplate.version.desc())
    )
    if found is None:
        raise ApiError("No proposal form is set up for this programme yet. Ask the super admin.", 409)
    return found


def current(db: Session, team_id: uuid.UUID) -> Proposal | None:
    return db.scalar(select(Proposal).where(Proposal.team_id == team_id).order_by(Proposal.version.desc()))


def _words(value: Any) -> int:
    return len(re.findall(r"\w+", value if isinstance(value, str) else json.dumps(value)))


def missing_sections(proposal: Proposal, form: ProposalTemplate) -> list[str]:
    """Required sections that are empty or shorter than their minimum."""
    missing = []
    for section in form.schema["sections"]:
        value = proposal.sections.get(section["key"])
        empty = value in (None, "", [], {}) or (isinstance(value, str) and not value.strip())
        short = isinstance(value, str) and section.get("min_words") and _words(value) < section["min_words"]
        if section.get("required") and (empty or short):
            missing.append(section["title"])
    return missing


def _steps(team: Team) -> dict[str, tuple[str, str]]:
    return MAJOR_STEPS if team.programme == "major" else MINI_STEPS


def _may_review(db: Session, principal: Principal, team: Team, step: str):
    """The grant that lets the principal decide this step: the team's supervisor (not a co-supervisor), its committee,
    or the department's coordinator or HOD; a super admin may decide any step."""
    for target in teams.targets(db, team):
        for grant in permissions.covering_grants(principal, "proposal.review", target):
            if grant.role == "super_admin":
                return grant
            if grant.role in STEP_ROLES[step]:
                if step == "supervisor":
                    supervises = db.scalar(
                        select(
                            exists().where(
                                TeamMentor.team_id == team.id,
                                TeamMentor.person_id == principal.person_id,
                                TeamMentor.kind == "supervisor",
                                TeamMentor.to_at.is_(None),
                            )
                        )
                    )
                    if not supervises:
                        continue
                return grant
    return None


def _reviewers(db: Session, team: Team, step: str) -> list[uuid.UUID]:
    if step == "supervisor":
        return list(
            db.scalars(
                select(TeamMentor.person_id).where(
                    TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None)
                )
            )
        )
    if step == "committee":
        return notifications.holders(db, "committee_member", "committee", team.committee_id) if team.committee_id else []
    return change_requests.step_holders(db, team, "coordinator")


# ---------- Writing ----------


def save(db: Session, principal: Principal, team_id: uuid.UUID, sections: dict[str, Any]) -> Proposal:
    """Saves the draft (the page autosaves every few seconds). A returned or rejected proposal continues as a new
    version; one with the reviewers cannot change."""
    team = teams.get_visible(db, principal, team_id, lock=True)
    grant = teams.require(db, principal, "proposal.write", team)
    form = template(db, team.programme)
    keys = {section["key"] for section in form.schema["sections"]}
    unknown = set(sections) - keys
    if unknown:
        raise ApiError(f"Unknown sections: {', '.join(sorted(unknown))}.", 422)
    for value in sections.values():
        if len(json.dumps(value)) > MAX_SECTION_BYTES:
            raise ApiError("One section is too long. Shorten it, or attach details as a submission.", 422)
    proposal = current(db, team.id)
    if proposal is not None and proposal.status in ("submitted", "supervisor_approved"):
        raise ApiError("The proposal is with the reviewers. You can edit it if they return it.", 409, code="with_reviewers")
    if proposal is not None and proposal.status == "approved":
        raise ApiError("The proposal is approved. A change now goes through a change request.", 409)
    if proposal is None or proposal.status in ("returned", "rejected"):
        previous = proposal.sections if proposal else {}
        proposal = Proposal(
            id=uuid7(),
            team_id=team.id,
            template_id=form.id,
            version=(proposal.version + 1) if proposal else 1,
            sections=dict(previous),
            status="draft",
        )
        db.add(proposal)
    changed = sorted(key for key, value in sections.items() if proposal.sections.get(key) != value)
    proposal.sections = {**proposal.sections, **sections}
    proposal.last_edited_by = principal.person_id
    db.flush()
    if changed:
        audit.record(
            db,
            principal.audit_actor(grant),
            "proposal.save",
            "proposal",
            proposal.id,
            after={"version": proposal.version, "sections": changed},
            team_id=team.id,
            department_id=team.department_id,
        )
    db.commit()
    return proposal


def submit(db: Session, principal: Principal, team_id: uuid.UUID) -> Proposal:
    team = teams.get_visible(db, principal, team_id, lock=True)
    grant = teams.require(db, principal, "proposal.write", team)
    proposal = current(db, team.id)
    if proposal is None or proposal.status != "draft":
        raise ApiError("There is no draft to send. Write the proposal first.", 409)
    missing = missing_sections(proposal, db.get(ProposalTemplate, proposal.template_id))
    if missing:
        raise ApiError("Complete these sections first: " + "; ".join(missing) + ".", 422, code="incomplete")
    proposal.status, proposal.submitted_by, proposal.submitted_at = "submitted", principal.person_id, datetime.now(UTC)
    db.flush()
    step = _steps(team)["submitted"][0]
    notifications.notify(
        db,
        _reviewers(db, team, step),
        kind="proposal.review",
        key=f"proposal.submitted:{proposal.id}",
        title=f"{team.code} sent its proposal (version {proposal.version}) for your review",
        body=team.title,
        staff_link=f"/staff/team/?id={team.id}#proposal",
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "proposal.submit",
        "proposal",
        proposal.id,
        after={"version": proposal.version},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return proposal


def review(db: Session, principal: Principal, proposal_id: uuid.UUID, decision: str, remark: str | None) -> Proposal:
    proposal = db.get(Proposal, proposal_id, with_for_update=True)
    if proposal is None:
        raise ApiError("This proposal was not found.", 404)
    team = teams.get_visible(db, principal, proposal.team_id)
    steps = _steps(team)
    if proposal.status not in steps:
        raise ApiError("This proposal is not waiting for a review.", 409)
    step, approved_status = steps[proposal.status]
    grant = _may_review(db, principal, team, step)
    if grant is None:
        words = {"supervisor": "the supervisor", "committee": "the steering committee", "department": "the coordinator or HOD"}
        raise ApiError(f"This step is for {words[step]}.", 403, code="not_your_step")
    remark = (remark or "").strip() or None
    if decision in ("return", "reject") and (remark is None or len(remark) < 10):
        raise ApiError("Write a remark of at least 10 characters. Every member reads it.", 422)
    before = proposal.status
    members_link = {"student_link": f"/team/?id={team.id}#proposal", "staff_link": f"/staff/team/?id={team.id}#proposal"}
    members = teams._members_of(db, [team.id]).get(team.id, [])
    member_ids = [m["person_id"] for m in members]
    if decision == "approve":
        proposal.status = approved_status
        if approved_status == "approved":
            notifications.notify(
                db,
                member_ids,
                kind="proposal.approved",
                key=f"proposal.approved:{proposal.id}",
                title=f"Your proposal was approved ({team.code})",
                body=remark or "",
                **members_link,
            )
        else:
            notifications.notify(
                db,
                _reviewers(db, team, steps[approved_status][0]),
                kind="proposal.review",
                key=f"proposal.department:{proposal.id}",
                title=f"{team.code}'s proposal awaits the department's approval",
                body=team.title,
                staff_link=members_link["staff_link"],
            )
    elif decision == "return":
        proposal.status = "returned"
        notifications.notify(
            db,
            member_ids,
            kind="proposal.returned",
            key=f"proposal.returned:{proposal.id}",
            title=f"Your proposal was returned ({team.code})",
            body=remark or "",
            **members_link,
        )
    else:
        proposal.status = "rejected"
        rejections.record(
            db,
            principal,
            team,
            target_kind="proposal",
            target_id=proposal.id,
            label=f"Proposal (version {proposal.version})",
            remark=remark or "",
        )
    db.add(ProposalReview(id=uuid7(), proposal_id=proposal.id, step=step, decided_by=principal.person_id, decision=decision, remark=remark))
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        f"proposal.{decision}",
        "proposal",
        proposal.id,
        before={"status": before},
        after={"status": proposal.status, "step": step, "version": proposal.version},
        reason=remark,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return proposal


# ---------- Reading ----------


def view(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    form = template(db, team.programme)
    proposal = current(db, team.id)
    versions = list(db.scalars(select(Proposal).where(Proposal.team_id == team.id).order_by(Proposal.version.desc())))
    reviews = list(
        db.scalars(
            select(ProposalReview).where(ProposalReview.proposal_id.in_([v.id for v in versions])).order_by(ProposalReview.decided_at)
        )
    )
    people = {r.decided_by for r in reviews} | {v.last_edited_by for v in versions} | {v.submitted_by for v in versions}
    names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({p for p in people if p}))).all())
    steps = _steps(team)
    step = steps.get(proposal.status, (None,))[0] if proposal else None
    may_write = teams.granting(db, principal, "proposal.write", team) is not None
    may_review = bool(step) and principal.kind != "student" and _may_review(db, principal, team, step) is not None
    return {
        "team_id": team.id,
        "template": form.schema,
        "template_version": form.version,
        "proposal": _out(proposal, names) if proposal else None,
        "versions": [_out(v, names) for v in versions],
        "reviews": [
            {
                "version": next(v.version for v in versions if v.id == r.proposal_id),
                "step": r.step,
                "decision": r.decision,
                "remark": r.remark,
                "decided_by": names.get(r.decided_by),
                "decided_at": r.decided_at,
            }
            for r in reviews
        ],
        "waiting_for": step,
        "can_edit": may_write and (proposal is None or proposal.status in ("draft", "returned", "rejected")),
        "can_submit": may_write and proposal is not None and proposal.status == "draft",
        "can_review": may_review,
        "missing": missing_sections(proposal, db.get(ProposalTemplate, proposal.template_id))
        if proposal and proposal.status == "draft"
        else [],
    }


def _out(proposal: Proposal, names: dict) -> dict[str, Any]:
    return {
        "id": proposal.id,
        "version": proposal.version,
        "status": proposal.status,
        "sections": proposal.sections,
        "last_edited_by": names.get(proposal.last_edited_by),
        "submitted_by": names.get(proposal.submitted_by),
        "submitted_at": proposal.submitted_at,
        "updated_at": proposal.updated_at,
    }


def queue(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Proposals whose current step is the reader's."""
    if principal.kind == "student":
        return []
    rows = db.execute(
        select(Proposal, Team)
        .join(Team, Team.id == Proposal.team_id)
        .where(Proposal.status.in_(("submitted", "supervisor_approved")), teams.visible_to(principal))
        .order_by(Proposal.submitted_at)
    ).all()
    out = []
    for proposal, team in rows:
        if current(db, team.id).id != proposal.id:
            continue
        step = _steps(team).get(proposal.status, (None,))[0]
        if step and _may_review(db, principal, team, step) is not None:
            out.append(
                {
                    "proposal_id": proposal.id,
                    "team_id": team.id,
                    "team_code": team.code,
                    "title": team.title,
                    "version": proposal.version,
                    "step": step,
                    "submitted_at": proposal.submitted_at,
                }
            )
    return out
