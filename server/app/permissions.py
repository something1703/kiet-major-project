"""Every permission check goes through here (CLAUDE.md). The specification is docs/plan/roles-and-permissions.md;
tests/test_permissions.py reads that matrix and checks these rules against it, so the two cannot drift apart.

    can(principal, action, target)      -> bool
    require(principal, action, target)  -> the Grant that allows it, or a 403
    scope_filter(principal, action, ...) -> a SQL condition limiting a list to what the principal may see

A principal holds role grants, each with a scope (university, department, section, committee, panel, team) and maybe a
programme. A rule says, per action and role, whether the role acts EVERYWHERE (✔ in the matrix) or within its own
SCOPE (S). A target describes what the action touches, reduced to what scopes compare.
"""

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from sqlalchemy import ColumnElement, and_, false, or_, true

from .errors import ApiError
from .services import audit


class Reach(Enum):
    EVERYWHERE = "everywhere"
    SCOPE = "scope"
    # For a kind of person rather than a role ("faculty", "student"): their own department only.
    OWN_DEPARTMENT = "own_department"
    # For a kind of person: only what is their own, e.g. a student's own team. The service that knows (team membership)
    # says so in Target.own.
    OWN = "own"


EVERYWHERE, SCOPE, OWN_DEPARTMENT, OWN = Reach.EVERYWHERE, Reach.SCOPE, Reach.OWN_DEPARTMENT, Reach.OWN
# Rule keys that are kinds of person, not roles: they apply through person.kind, without a role assignment.
KINDS = ("faculty", "student")


@dataclass(frozen=True)
class Grant:
    id: uuid.UUID | None
    role: str
    scope_type: str
    scope_id: str | None
    programme: str | None = None


@dataclass(frozen=True)
class Principal:
    """Who is acting. Students hold no grants: being a student comes from person.kind."""

    person_id: uuid.UUID
    name: str
    kind: str
    department_id: int | None = None
    grants: tuple[Grant, ...] = ()
    # "View as" (Phase 5): every write is refused.
    read_only: bool = False

    def roles(self) -> set[str]:
        return {grant.role for grant in self.grants}

    def audit_actor(self, grant: Grant | None = None) -> audit.Actor:
        return audit.Actor(person_id=self.person_id, label=self.name, role=grant.role if grant else self.kind)


@dataclass(frozen=True)
class Target:
    """What an action touches. Unset fields never match a scope."""

    department_id: int | None = None
    section_id: str | None = None
    committee_ids: frozenset[str] = field(default_factory=frozenset)
    panel_ids: frozenset[str] = field(default_factory=frozenset)
    team_ids: frozenset[str] = field(default_factory=frozenset)
    programme: str | None = None
    # roles.assign: the role being granted or revoked.
    role: str | None = None
    # The principal belongs to the target (a student of the team): what the OWN reach allows.
    own: bool = False


ANYTHING = Target()

# Action → role → reach. Phase 1 actions; later phases add theirs (and a row in the matrix, and the test picks them up).
RULES: dict[str, dict[str, Reach]] = {
    "people.view": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "people.contacts": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    # A student's details (name, roll number, phone; email by a super admin): their guide or a super admin (11 Dec 2026).
    "people.edit": {"super_admin": EVERYWHERE, "mentor": SCOPE},
    "people.import": {"super_admin": EVERYWHERE, "dept_admin": SCOPE},
    "roles.assign": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "settings.edit": {"super_admin": EVERYWHERE},
    # Programme runs, penalty percentages (and phases and rubrics from Phase 3): policy numbers, a super admin's.
    "settings.rubrics": {"super_admin": EVERYWHERE},
    # A programme run's penalty switches (policy-rules §1.6 "Super admin switch").
    "penalties.switch": {"super_admin": EVERYWHERE},
    # Mini steering committees and the Department Project Committee; members are given as committee_member roles.
    "committees.edit": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE},
    # Project Bank (Phase 2). Any faculty member may propose an idea for their own department, and a student may draft a
    # student-proposed entry for theirs (the service makes it source "student"); departments review.
    "bank.create": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "faculty": OWN_DEPARTMENT,
        "student": OWN_DEPARTMENT,
    },
    # Committee members review through their committee: a Mini steering committee its pool, the Department Project
    # Committee the student-proposed Major entries (§6.6). The service puts those committees into the target.
    "bank.review": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE, "committee_member": SCOPE},
    "bank.override_similarity": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Teams (Phase 2 step 4). Class coordinators see their sections' teams, mentors and committee members their own.
    "teams.view": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "teams.edit": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # The project title: the team's guide (and a super admin) only, with a reason (11 Dec 2026).
    "teams.title": {"super_admin": EVERYWHERE, "mentor": SCOPE},
    "teams.allocate": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "teams.assign_mentor": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "teams.confirm_interdisciplinary": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Change requests (Phase 2 step 7; Major §7.3). Students raise them for their own team; each step is decided by the
    # role the chain names (services/change_requests), the department applies the approved change.
    "change_request.raise": {"student": OWN},
    # Ranking Project Bank ideas for allocation: a team's own students, while the department allows it.
    "teams.preferences": {"student": OWN},
    "change_request.decide": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "change_request.apply": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Waiving or exempting a penalty: the competent authority (a Dean by default, C8) or a super admin, with a reason.
    "penalties.waive": {"super_admin": EVERYWHERE, "dean": SCOPE},
    # Mentoring and monitoring (Phase 3). Mentors and committee members act on their own teams (team and committee scopes);
    # the department step of a proposal is the coordinator's or HOD's.
    "proposal.write": {"student": OWN},
    "proposal.review": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "progress.write": {"super_admin": EVERYWHERE, "mentor": SCOPE, "committee_member": SCOPE},
    "progress.read": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "student": OWN,
    },
    "notes.staff": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "notes.shared": {
        **{"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE, "mentor": SCOPE, "committee_member": SCOPE},
        "student": OWN,
    },
    "submission.upload": {"super_admin": EVERYWHERE, "student": OWN},
    "submission.review": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "submission.slots": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "phase.open_close": {"super_admin": EVERYWHERE, "dept_admin": SCOPE},
    # Assessment (Phase 4). Judges act on the teams of their panels (panel scope), external examiners on their assigned
    # teams, supervisors on their own teams; services/marking adds the phase-open gate (the database enforces it too).
    "assessment.plan": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Instructions and advised mark ranges for the people marking a phase (advice, never a limit).
    "marking.guide": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "phase.publish": {"super_admin": EVERYWHERE},
    "attendance.mark": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "judge": SCOPE,
        "external_examiner": SCOPE,
    },
    # Who was marked absent or on leave at a review (9 Dec 2026): a guide for their own teams, the department, and the
    # student for themselves. Attendance only, never marks.
    "attendance.view": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "student": OWN,
    },
    # Email the students marked absent at a review, their guides and the dean (11 Dec 2026).
    "attendance.notify": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Email the judges and guides who still have marks to give, with the list to the dean (12 Dec 2026).
    "marking.remind": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "marks.panel": {"super_admin": EVERYWHERE, "judge": SCOPE, "external_examiner": SCOPE},
    "marks.supervisor": {"super_admin": EVERYWHERE, "mentor": SCOPE, "committee_member": SCOPE},
    # The guide gives every mark of a student absent at the review (11 Dec 2026); judges do not mark them.
    "marks.absent": {"super_admin": EVERYWHERE, "mentor": SCOPE, "committee_member": SCOPE},
    "marks.revise_own": {"super_admin": EVERYWHERE, "mentor": SCOPE, "committee_member": SCOPE, "judge": SCOPE, "external_examiner": SCOPE},
    "marks.revise_other": {"super_admin": EVERYWHERE},
    # Each judge's marks and remarks for a team, with their history (12 Dec 2026): the people who run the projects, and the
    # team's guide, who sees what the panel gave their students. Correcting one stays marks.revise_other.
    "marks.view_each": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
    "marks.view_unpublished": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "judge": SCOPE,
        "external_examiner": SCOPE,
    },
    "results.view": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "student": OWN,
    },
    # Rejecting a team's attempt at a phase (Phase 4 step 6), with a remark every member sees.
    # KPI dashboards (Phase 5): the University, a department, or a class coordinator's section.
    # Feedback (Phase 5 step 2): everyone gives it; super admins read it.
    "feedback.submit": {
        "super_admin": EVERYWHERE,
        "dean": EVERYWHERE,
        "dept_admin": EVERYWHERE,
        "project_coordinator": EVERYWHERE,
        "class_coordinator": EVERYWHERE,
        "mentor": EVERYWHERE,
        "committee_member": EVERYWHERE,
        "judge": EVERYWHERE,
        "external_examiner": EVERYWHERE,
        "faculty": EVERYWHERE,
        "student": EVERYWHERE,
    },
    "feedback.view": {"super_admin": EVERYWHERE},
    # Events and the schedule (docs/plan/06): a department's presentations, reviews, workshops; University-wide ones are a
    # super admin's. Who sees an event is decided by its audience (services/events), not by a role.
    "events.manage": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Taking an event (docs/plan/06 §7): the staff named on it as assessors (any faculty or external examiner, not a role:
    # services/event_marks puts "is an assessor of this event" into Target.own) mark attendance and give marks; the
    # department's managers also take attendance, see the marks and release them to students.
    "events.attendance": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "faculty": OWN,
        "external": OWN,
    },
    "events.mark": {"faculty": OWN, "external": OWN},
    "events.marks_view": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "events.release": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    # Registration and messages (docs/plan/07).
    "registration.windows": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "registration.decide": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE, "class_coordinator": SCOPE},
    "registration.track": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
    },
    "team_request.create": {"student": OWN},
    "team_request.decide": {"super_admin": EVERYWHERE, "dept_admin": SCOPE, "project_coordinator": SCOPE},
    "messages.send": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "class_coordinator": SCOPE,
        # A guide messages the teams they guide (their grant's scope is the team), 11 Dec 2026.
        "mentor": SCOPE,
    },
    "kpi.view": {"super_admin": EVERYWHERE, "dean": SCOPE, "dept_admin": SCOPE, "project_coordinator": SCOPE, "class_coordinator": SCOPE},
    "reject.create": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
        "judge": SCOPE,
    },
    # Semester 8: the team claims its outcomes.
    "outcome.claim": {"student": OWN},
    "outcome.verify": {
        "super_admin": EVERYWHERE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "external_examiner": SCOPE,
    },
    "log.view": {
        "super_admin": EVERYWHERE,
        "dean": SCOPE,
        "dept_admin": SCOPE,
        "project_coordinator": SCOPE,
        "mentor": SCOPE,
        "committee_member": SCOPE,
    },
}

# Which roles each role may grant (roles.assign). Super admins may grant any role.
GRANTABLE: dict[str, frozenset[str]] = {
    "dean": frozenset({"judge", "committee_member"}),
    "dept_admin": frozenset({"project_coordinator", "class_coordinator", "mentor", "committee_member", "judge", "external_examiner"}),
    "project_coordinator": frozenset({"mentor", "judge"}),
}

# Actions that only read. A read-only principal ("view as") may do nothing else.
READ_ACTIONS = frozenset({"people.view", "people.contacts", "log.view", "teams.view", "progress.read", "attendance.view"})

# Refusals of these are recorded in the activity log as "denied" (architecture §3); other refusals are noise.
SENSITIVE_PREFIXES = ("settings.", "roles.", "devconsole.", "marks.")


def covers(grant: Grant, target: Target) -> bool:
    """Whether the grant's scope (and programme, if it names one) contains the target."""
    if grant.programme and target.programme and grant.programme != target.programme:
        return False
    match grant.scope_type:
        case "university":
            return True
        case "department":
            return target.department_id is not None and str(target.department_id) == grant.scope_id
        case "section":
            return target.section_id is not None and target.section_id == grant.scope_id
        case "committee":
            return grant.scope_id in target.committee_ids
        case "panel":
            return grant.scope_id in target.panel_ids
        case "team":
            return grant.scope_id in target.team_ids
    return False


def granting(principal: Principal, action: str, target: Target = ANYTHING) -> Grant | None:
    """The grant that allows the action on the target, or None. Prefers the widest reach (for the log's actor role)."""
    rule = RULES.get(action)
    if rule is None:
        raise ValueError(f"Unknown action {action!r}: add it to RULES and to docs/plan/roles-and-permissions.md.")
    if principal.read_only and action not in READ_ACTIONS:
        return None
    allowed: list[tuple[int, Grant]] = []
    if (
        rule.get(principal.kind) is OWN_DEPARTMENT
        and principal.department_id is not None
        and target.department_id == principal.department_id
    ):
        allowed.append((2, Grant(None, principal.kind, "department", str(principal.department_id))))
    if rule.get(principal.kind) is OWN and target.own:
        allowed.append((2, Grant(None, principal.kind, "own", None)))
    if rule.get(principal.kind) is EVERYWHERE:
        allowed.append((2, Grant(None, principal.kind, "university", None)))
    for grant in principal.grants:
        reach = rule.get(grant.role)
        if reach is None:
            continue
        if action == "roles.assign" and grant.role != "super_admin" and target.role not in GRANTABLE.get(grant.role, frozenset()):
            continue
        if reach is EVERYWHERE:
            allowed.append((0, grant))
        elif covers(grant, target):
            allowed.append((1, grant))
    return min(allowed, key=lambda pair: pair[0])[1] if allowed else None


def covering_grants(principal: Principal, action: str, target: Target = ANYTHING) -> list[Grant]:
    """Every role grant that allows the action on the target (not the kind's own-department reach). For two-step decisions
    that depend on which role decides, e.g. a Mini student topic: the committee recommends, the Dean approves."""
    rule = RULES[action]
    if principal.read_only and action not in READ_ACTIONS:
        return []
    return [grant for grant in principal.grants if grant.role in rule and (rule[grant.role] is EVERYWHERE or covers(grant, target))]


def can(principal: Principal, action: str, target: Target = ANYTHING) -> bool:
    return granting(principal, action, target) is not None


def require(principal: Principal, action: str, target: Target = ANYTHING, *, entity: str | None = None) -> Grant:
    grant = granting(principal, action, target)
    if grant is not None:
        return grant
    if action.startswith(SENSITIVE_PREFIXES):
        log_denied(principal, action, target, entity)
    message = "This view is read-only." if principal.read_only else "You don't have access to this."
    raise ApiError(message, 403, code="forbidden")


def has_any(principal: Principal, action: str) -> bool:
    """Whether any of the principal's roles may do the action somewhere: the gate for lists, which scope_filter narrows."""
    rule = RULES[action]
    if principal.read_only and action not in READ_ACTIONS:
        return False
    if rule.get(principal.kind) is OWN_DEPARTMENT and principal.department_id is not None:
        return True
    if rule.get(principal.kind) in (OWN, EVERYWHERE):
        return True
    return any(grant.role in rule for grant in principal.grants)


def require_any(principal: Principal, action: str) -> None:
    if not has_any(principal, action):
        raise ApiError("You don't have access to this.", 403, code="forbidden")


def log_denied(principal: Principal, action: str, target: Target, entity: str | None) -> None:
    """Recorded in its own transaction: the request itself fails and rolls back."""
    from .db import get_sessionmaker  # here, not at the top: permissions must stay importable without a database

    # Callers name what was refused as "<type>:<id>" or a bare id; the id column keeps the id, the entry keeps both.
    entity_id = entity.rsplit(":", 1)[-1][:40] if entity else None
    with get_sessionmaker()() as session:
        audit.record(
            session,
            principal.audit_actor(),
            "denied",
            "permission",
            entity_id,
            after={"action": action, "entity": entity, "department_id": target.department_id, "role": target.role},
            department_id=target.department_id,
        )
        session.commit()


def scope_filter(
    principal: Principal,
    action: str,
    *,
    department: Any = None,
    section: Any = None,
    programme: Any = None,
    extra: dict[str, Any] | None = None,
) -> ColumnElement[bool]:
    """A WHERE condition for lists: rows the principal may see for this action. Pass the columns that carry the scope,
    e.g. scope_filter(p, "people.view", department=Person.department_id, section=Person.section_id). `extra` maps other
    scope types ("team", "committee") to a function of the scope id that returns a condition. With `programme`, a grant
    limited to one programme (Major or Mini) covers only rows of that programme, as covers() does."""
    rule = RULES[action]
    if principal.read_only and action not in READ_ACTIONS:
        return false()
    conditions: list[ColumnElement[bool]] = []
    if rule.get(principal.kind) is OWN_DEPARTMENT and principal.department_id is not None and department is not None:
        conditions.append(department == principal.department_id)
    for grant in principal.grants:
        reach = rule.get(grant.role)
        if reach is None:
            continue
        if reach is EVERYWHERE:
            return true()
        condition: ColumnElement[bool] | None = None
        if grant.scope_type == "department" and department is not None and grant.scope_id is not None:
            condition = department == int(grant.scope_id)
        elif grant.scope_type == "section" and section is not None and grant.scope_id is not None:
            condition = section == uuid.UUID(grant.scope_id)
        elif extra and grant.scope_type in extra and grant.scope_id is not None:
            condition = extra[grant.scope_type](grant.scope_id)
        if condition is not None:
            conditions.append(and_(condition, programme == grant.programme) if grant.programme and programme is not None else condition)
    return or_(*conditions) if conditions else false()
