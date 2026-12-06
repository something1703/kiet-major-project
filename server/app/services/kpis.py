"""KPIs (Phase 5 step 1; Major Project Policy §12; policy-rules §1.11), computed from the records themselves.

Each KPI is a count of teams meeting it over the teams it applies to (live and completed teams of the department), with
the policy's target; "repeated projects" counts teams with an approved repeat exception (target 0). A KPI's drill-down
lists the teams that do not meet it. A nightly job stores each value per department (kpi_snapshot) for trend lines.
"""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    BankEntry,
    Department,
    KpiSnapshot,
    Outcome,
    OutcomeRule,
    Phase,
    ProgressEntry,
    Proposal,
    SimilarityOverride,
    Submission,
    SubmissionSlot,
    Team,
    TeamMember,
)
from ..permissions import Principal, Target
from .progress import overdue_weeks

COUNTED = ("forming", "active", "completed")
KPIS: dict[str, tuple[str, float, str]] = {
    # key: (label, target as a fraction, how it reads)
    "approved_bank": ("Projects from the approved bank", 1.0, "at_least"),
    "repeated": ("Repeated projects", 0.0, "at_most"),
    "interdisciplinary": ("Interdisciplinary projects", 0.30, "at_least"),
    "progress": ("Progress sheets up to date", 1.0, "at_least"),
    "outcome_defined": ("Defined tangible outcome", 1.0, "at_least"),
    "sdg_mapped": ("SDG mapped (or not applicable)", 1.0, "at_least"),
    "documentation": ("Final documentation submitted", 1.0, "at_least"),
}


def _teams(department_id: int | None) -> Select:
    query = select(Team.id).where(Team.status.in_(COUNTED))
    if department_id is not None:
        query = query.where(Team.department_id == department_id)
    return query


def _latest_proposal():
    latest = select(Proposal.team_id, func.max(Proposal.version).label("v")).group_by(Proposal.team_id).subquery()
    return select(Proposal).join(latest, (latest.c.team_id == Proposal.team_id) & (latest.c.v == Proposal.version)).subquery()


def meeting(db: Session, key: str, department_id: int | None) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    """(teams it applies to, teams meeting it)."""
    applies = set(db.scalars(_teams(department_id)))
    if key == "approved_bank":
        meets = set(
            db.scalars(
                select(Team.id)
                .join(BankEntry, BankEntry.id == Team.bank_entry_id)
                .where(Team.id.in_(applies), BankEntry.status.in_(("approved", "retired")))
            )
        )
    elif key == "repeated":
        meets = set(db.scalars(select(SimilarityOverride.team_id).where(SimilarityOverride.team_id.in_(applies))))
    elif key == "interdisciplinary":
        meets = set(db.scalars(select(Team.id).where(Team.id.in_(applies), Team.interdisciplinary_confirmed_at.is_not(None))))
    elif key == "progress":
        applies = set(db.scalars(_teams(department_id).where(Team.status == "active")))
        since = date.today() - timedelta(weeks=overdue_weeks(db))
        meets = set(db.scalars(select(ProgressEntry.team_id).where(ProgressEntry.team_id.in_(applies), ProgressEntry.review_date >= since)))
    elif key in ("outcome_defined", "sdg_mapped"):
        proposal = _latest_proposal()
        rows = db.execute(
            select(proposal.c.team_id, proposal.c.sections).where(proposal.c.team_id.in_(applies), proposal.c.status == "approved")
        ).all()
        if key == "outcome_defined":
            meets = {team for team, sections in rows if (sections.get("outcome") or {}).get("kind")}
        else:
            meets = {
                team
                for team, sections in rows
                if (sections.get("sdg") or {}).get("goals") or (sections.get("sdg") or {}).get("not_applicable")
            }
    elif key == "documentation":
        # Teams with every required slot of their Semester 7 and 8 phases submitted.
        required = db.execute(
            select(SubmissionSlot.id, Phase.programme_run_id)
            .join(Phase, Phase.id == SubmissionSlot.phase_id)
            .where(Phase.code.in_(("major_s7", "major_s8")), SubmissionSlot.required)
        ).all()
        by_run: dict[uuid.UUID, set[uuid.UUID]] = {}
        for slot_id, run_id in required:
            by_run.setdefault(run_id, set()).add(slot_id)
        runs = dict(db.execute(select(Team.id, Team.programme_run_id).where(Team.id.in_(applies))).all())
        applies = {team for team, run in runs.items() if run in by_run}
        done = db.execute(
            select(Submission.team_id, Submission.slot_id).where(Submission.team_id.in_(applies), Submission.status != "rejected")
        ).all()
        have: dict[uuid.UUID, set[uuid.UUID]] = {}
        for team, slot in done:
            have.setdefault(team, set()).add(slot)
        meets = {team for team in applies if by_run[runs[team]] <= have.get(team, set())}
    else:
        raise ApiError("Unknown KPI.", 404)
    return applies, meets & applies


def counts(db: Session, department_id: int | None) -> dict[str, int]:
    """Engagement counts the policy lists beside the KPIs."""
    teams = _teams(department_id)
    entries = select(Team.bank_entry_id).where(Team.id.in_(teams))
    verified = (
        select(OutcomeRule.kind)
        .join(Outcome, Outcome.rule_id == OutcomeRule.id)
        .where(Outcome.team_id.in_(teams), Outcome.state == "verified")
    )
    kinds = list(db.scalars(verified))
    return {
        "industry_sponsored": db.scalar(
            select(func.count()).select_from(BankEntry).where(BankEntry.id.in_(entries), BankEntry.category == "industry_sponsored")
        )
        or 0,
        "industry_mentors": db.scalar(
            select(func.count()).select_from(BankEntry).where(BankEntry.id.in_(entries), BankEntry.industry_mentor.is_not(None))
        )
        or 0,
        "publications": sum(1 for k in kinds if k in ("journal", "conference")),
        "ipr": sum(1 for k in kinds if k == "patent"),
        "products": sum(1 for k in kinds if k == "product"),
        "startups": sum(1 for k in kinds if k == "startup"),
        "students": db.scalar(
            select(func.count(func.distinct(TeamMember.person_id))).where(TeamMember.team_id.in_(teams), TeamMember.left_at.is_(None))
        )
        or 0,
    }


def _scope(db: Session, principal: Principal, department_id: int | None) -> int | None:
    if department_id is None:
        permissions.require(principal, "kpi.view", Target(), entity="kpi")
        return None
    if db.get(Department, department_id) is None:
        raise ApiError("This department was not found.", 404)
    permissions.require(principal, "kpi.view", Target(department_id=department_id), entity="kpi")
    return department_id


def dashboard(db: Session, principal: Principal, department_id: int | None) -> dict[str, Any]:
    department_id = _scope(db, principal, department_id)
    tiles = []
    for key, (label, target, direction) in KPIS.items():
        applies, meets = meeting(db, key, department_id)
        value = len(meets) / len(applies) if applies else None
        ok = len(meets) == 0 if key == "repeated" else value is not None and value >= target
        trend = list(
            db.execute(
                select(KpiSnapshot.taken_on, func.sum(KpiSnapshot.numerator), func.sum(KpiSnapshot.denominator))
                .where(KpiSnapshot.key == key, *(() if department_id is None else (KpiSnapshot.department_id == department_id,)))
                .group_by(KpiSnapshot.taken_on)
                .order_by(KpiSnapshot.taken_on.desc())
                .limit(30)
            ).all()
        )
        tiles.append(
            {
                "key": key,
                "label": label,
                "numerator": len(meets),
                "denominator": len(applies),
                "value": value,
                "target": target,
                "direction": direction,
                "status": "none" if not applies else "met" if ok else "below",
                "trend": [{"date": d, "value": (n / t) if t else None} for d, n, t in reversed(trend)],
            }
        )
    return {"department_id": department_id, "tiles": tiles, "counts": counts(db, department_id)}


def drill(db: Session, principal: Principal, key: str, department_id: int | None) -> list[dict[str, Any]]:
    """The teams behind a tile: those not meeting it (for "repeated", those that are repeats)."""
    department_id = _scope(db, principal, department_id)
    applies, meets = meeting(db, key, department_id)
    ids = meets if key == "repeated" else applies - meets
    rows = db.execute(
        select(Team.id, Team.code, Team.title, Department.code)
        .join(Department, Department.id == Team.department_id)
        .where(Team.id.in_(ids))
        .order_by(Team.code)
    ).all()
    return [{"team_id": r[0], "code": r[1], "title": r[2], "department": r[3]} for r in rows]


def snapshot(db: Session, payload: dict[str, Any]) -> None:
    """Nightly job: today's value of every KPI per department."""
    day = date.fromisoformat(payload["date"]) if payload.get("date") else date.today()
    for department_id in db.scalars(select(Department.id).where(Department.active)):
        for key in KPIS:
            applies, meets = meeting(db, key, department_id)
            exists_already = db.scalar(
                select(exists().where(KpiSnapshot.taken_on == day, KpiSnapshot.department_id == department_id, KpiSnapshot.key == key))
            )
            if not exists_already:
                db.add(
                    KpiSnapshot(
                        id=uuid7(), taken_on=day, department_id=department_id, key=key, numerator=len(meets), denominator=len(applies)
                    )
                )
    db.flush()
