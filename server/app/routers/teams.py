"""Teams (Phase 2 steps 4-6): formation, members, mentors, interdisciplinary type, allocation."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.teams import (
    AllocateInput,
    EligibleStudent,
    InterdisciplinaryClaimInput,
    MemberInput,
    MentorInput,
    PreferencesInput,
    PreferencesOut,
    ReasonOnly,
    SectionGridOut,
    Suggestion,
    TeamChangeInput,
    TeamCreateInput,
    TeamDetailOut,
    TeamPage,
)
from ..services import teams

router = APIRouter(prefix="/api/teams", tags=["teams"])
DB = Annotated[Session, Depends(get_db)]


def _out(db: Session, principal, team) -> TeamDetailOut:
    return TeamDetailOut(**teams.detail(db, principal, team))


@router.get("")
def list_teams(
    principal: CurrentPrincipal,
    db: DB,
    programme: str | None = None,
    department: int | None = None,
    run: uuid.UUID | None = None,
    status: str | None = None,
    section: uuid.UUID | None = None,
    unallocated: bool = False,
    mine: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TeamPage:
    items, total = teams.list_teams(
        db,
        principal,
        programme=programme,
        department_id=department,
        run_id=run,
        status=status,
        q=q,
        section_id=section,
        unallocated=unallocated,
        mine=mine,
        limit=limit,
        offset=offset,
    )
    return TeamPage(items=items, total=total)


@router.get("/eligible")
def eligible(
    principal: CurrentPrincipal,
    db: DB,
    run: uuid.UUID,
    q: Annotated[str, Query(min_length=2, max_length=100)],
    include_teamed: bool = False,
) -> list[EligibleStudent]:
    """For forming teams: students of the run's batch year who are not in a team of this programme yet; with include_teamed,
    also those in a team (with its code), to move them."""
    return [EligibleStudent(**row) for row in teams.eligible_students(db, principal, run, q, include_teamed)]


@router.get("/suggestions")
def suggestions(run: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[Suggestion]:
    """Suggested allocation from teams' preferences (first come, best rank with room). Nothing is applied."""
    return [Suggestion(**row) for row in teams.suggest(db, principal, run)]


@router.get("/sections/{section_id}")
def section_grid(section_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> SectionGridOut:
    """Class coordinator "My section": each student's Mini and Major team, mentor and status (Phase 2 step 6)."""
    return SectionGridOut(**teams.section_grid(db, principal, section_id))


@router.post("", status_code=201)
def create(data: TeamCreateInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    team = teams.create(
        db,
        principal,
        run_id=data.programme_run_id,
        members=data.members,
        leader_id=data.leader_id,
        committee_id=data.committee_id,
        size_exception_reason=data.size_exception_reason,
    )
    return _out(db, principal, team)


@router.get("/{team_id}")
def get_team(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.get_visible(db, principal, team_id))


@router.patch("/{team_id}")
def change(team_id: uuid.UUID, data: TeamChangeInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    changes = data.model_dump(exclude_unset=True, exclude={"reason"})
    return _out(db, principal, teams.change(db, principal, team_id, changes, data.reason))


@router.post("/{team_id}/members")
def add_member(team_id: uuid.UUID, data: MemberInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(
        db, principal, teams.add_member(db, principal, team_id, data.person_id, data.reason, data.size_exception_reason, move=data.move)
    )


@router.post("/{team_id}/members/{person_id}/remove")
def remove_member(team_id: uuid.UUID, person_id: uuid.UUID, data: ReasonOnly, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.remove_member(db, principal, team_id, person_id, data.reason))


@router.post("/{team_id}/members/{person_id}/leader")
def set_leader(team_id: uuid.UUID, person_id: uuid.UUID, data: ReasonOnly, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.set_leader(db, principal, team_id, person_id, data.reason))


@router.post("/{team_id}/mentors")
def assign_mentor(team_id: uuid.UUID, data: MentorInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.assign_mentor(db, principal, team_id, data.person_id, data.kind, data.contribution, data.reason))


@router.post("/{team_id}/mentors/{mentor_id}/end")
def end_mentor(team_id: uuid.UUID, mentor_id: uuid.UUID, data: ReasonOnly, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.end_mentor(db, principal, team_id, mentor_id, data.reason))


@router.post("/{team_id}/interdisciplinary")
def claim(team_id: uuid.UUID, data: InterdisciplinaryClaimInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.claim_interdisciplinary(db, principal, team_id, data.type, data.claim))


@router.post("/{team_id}/interdisciplinary/confirm")
def confirm(team_id: uuid.UUID, data: ReasonOnly, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    return _out(db, principal, teams.confirm_interdisciplinary(db, principal, team_id, data.reason))


@router.post("/{team_id}/allocate")
def allocate(team_id: uuid.UUID, data: AllocateInput, principal: CurrentPrincipal, db: DB) -> TeamDetailOut:
    team = teams.allocate(
        db, principal, team_id, data.bank_entry_id, reason=data.reason, justification=data.justification, supervisor_id=data.supervisor_id
    )
    return _out(db, principal, team)


@router.get("/{team_id}/preferences")
def get_preferences(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> PreferencesOut:
    return PreferencesOut(**teams.preferences(db, principal, team_id))


@router.put("/{team_id}/preferences")
def set_preferences(team_id: uuid.UUID, data: PreferencesInput, principal: CurrentPrincipal, db: DB) -> PreferencesOut:
    return PreferencesOut(**teams.set_preferences(db, principal, team_id, data.entries))
