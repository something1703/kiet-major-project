"""Semester 8 outcomes (Phase 4 step 8; policy-rules §1.10) and rejecting a phase attempt (Phase 4 step 6).

The team claims each outcome with its evidence; a mentor or coordinator verifies it (marks from outcome_rule, or the
assessor's judgement 0 to 60 for a product or start-up, with a remark) or returns it. The highest single verified outcome
counts, capped at 60 (C9).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import Outcome, OutcomeRule, Person
from ..permissions import Principal
from ..policy import marks as policy
from . import audit, marking, notifications, rejections, teams
from .marking import marking_target


def rules(db: Session) -> list[OutcomeRule]:
    return list(db.scalars(select(OutcomeRule).order_by(OutcomeRule.kind, OutcomeRule.marks.desc().nulls_last())))


def for_team(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    rows = db.execute(
        select(Outcome, OutcomeRule)
        .join(OutcomeRule, OutcomeRule.id == Outcome.rule_id)
        .where(Outcome.team_id == team.id)
        .order_by(Outcome.created_at)
    ).all()
    names = dict(
        db.execute(
            select(Person.id, Person.name).where(
                Person.id.in_({o.claimed_by for o, _ in rows} | {o.verified_by for o, _ in rows if o.verified_by})
            )
        ).all()
    )
    verified = [o.marks for o, _ in rows if o.state == "verified" and o.marks is not None]
    return {
        "outcomes": [
            {
                "id": o.id,
                "rule": r.label,
                "judged": r.judged,
                "title": o.title,
                "venue_or_number": o.venue_or_number,
                "url": o.url,
                "state": o.state,
                "marks": o.marks,
                "remark": o.remark,
                "claimed_by": names.get(o.claimed_by),
                "verified_by": names.get(o.verified_by) if o.verified_by else None,
                "verified_at": o.verified_at,
            }
            for o, r in rows
        ],
        "counted": policy.best_outcome(verified),
        "can_claim": principal.kind == "student" and teams.granting(db, principal, "outcome.claim", team) is not None,
        "can_verify": principal.kind != "student" and teams.granting(db, principal, "outcome.verify", team) is not None,
        "rules": [
            {"id": r.id, "label": r.label, "judged": r.judged, "marks": r.marks, "max_marks": r.max_marks, "evidence": r.evidence}
            for r in rules(db)
        ],
    }


def claim(
    db: Session, principal: Principal, team_id: uuid.UUID, rule_id: uuid.UUID, title: str, venue_or_number: str | None, url: str | None
) -> Outcome:
    team = teams.get_visible(db, principal, team_id, lock=True)
    grant = teams.require(db, principal, "outcome.claim", team)
    if team.programme != "major":
        raise ApiError("Outcomes are claimed for the Major Project (Semester 8).", 409)
    rule = db.get(OutcomeRule, rule_id)
    if rule is None:
        raise ApiError("Choose what kind of outcome it is.", 422)
    if not venue_or_number and not url:
        raise ApiError(f"Give the evidence: {rule.evidence}.", 422)
    outcome = Outcome(
        id=uuid7(), team_id=team.id, rule_id=rule.id, title=title, venue_or_number=venue_or_number, url=url, claimed_by=principal.person_id
    )
    db.add(outcome)
    db.flush()
    mentors = [m["person_id"] for m in teams._mentors_of(db, [team.id]).get(team.id, [])]
    notifications.notify(
        db,
        mentors,
        kind="outcome.claim",
        key=f"outcome.claim:{outcome.id}",
        title=f"{team.code} claims an outcome to verify",
        body=f"{rule.label}: {title}",
        staff_link=f"/staff/team/?id={team.id}#outcomes",
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "outcome.claim",
        "outcome",
        outcome.id,
        after={"rule": rule.label, "title": title},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return outcome


def verify(db: Session, principal: Principal, outcome_id: uuid.UUID, decision: str, marks: Decimal | None, remark: str | None) -> Outcome:
    outcome = db.get(Outcome, outcome_id, with_for_update=True)
    if outcome is None:
        raise ApiError("This outcome was not found.", 404)
    team = teams.get_visible(db, principal, outcome.team_id)
    grant = teams.require(db, principal, "outcome.verify", team)
    rule = db.get(OutcomeRule, outcome.rule_id)
    remark = (remark or "").strip() or None
    if decision == "return":
        if not remark or len(remark) < 10:
            raise ApiError("Say what evidence is missing (at least 10 characters).", 422)
        outcome.state, outcome.marks = "returned", None
    else:
        if rule.judged:
            if marks is None or not 0 <= marks <= (rule.max_marks or Decimal(60)):
                raise ApiError(f"Give the marks from 0 to {rule.max_marks}, by your judgement.", 422)
            if not remark:
                raise ApiError("Explain the marks you give (quality, completeness, deployment).", 422)
            outcome.marks = marks
        else:
            outcome.marks = rule.marks
        outcome.state = "verified"
    outcome.remark, outcome.verified_by, outcome.verified_at = remark, principal.person_id, datetime.now(UTC)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        f"outcome.{decision}",
        "outcome",
        outcome.id,
        after={"state": outcome.state, "marks": outcome.marks},
        reason=remark,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return outcome


def reject_phase(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID, remark: str) -> None:
    """Rejects the team's attempt at a phase (no working demo, plagiarism suspected...). Every member sees the remark;
    the coordinator may give the team a new slot, whose marks replace these (the old ones stay in history)."""
    phase, team = marking.load(db, phase_id, team_id)
    grant = permissions.require(principal, "reject.create", marking_target(db, phase, team), entity=str(team.id))
    rejection = rejections.record(db, principal, team, target_kind="phase", target_id=phase.id, label=phase.name, remark=remark)
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.reject",
        "rejection",
        rejection.id,
        after={"phase": phase.code},
        reason=remark,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
