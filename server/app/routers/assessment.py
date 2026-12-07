"""Assessment (Phase 4): rubric and phase state, rooms and panels, marking, results and publishing."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Response, UploadFile
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..downloads import attachment
from ..errors import ApiError
from ..schemas.assessment import (
    AttendanceInput,
    CriterionChangeInput,
    JudgeInput,
    MarkInput,
    OutcomeClaimInput,
    OutcomeVerifyInput,
    PanelInput,
    PhaseStateInput,
    PublishInput,
    ReasonInput,
    RemarkInput,
    RoomInput,
    SlotsInput,
    SubmitSheetInput,
)
from ..services import assessment, geocam, marking, outcomes, results

router = APIRouter(prefix="/api", tags=["assessment"])
DB = Annotated[Session, Depends(get_db)]
Json = dict[str, Any]


# ---------- Rubric and phase state ----------


@router.post("/phases/{phase_id}/rubric")
def apply_rubric(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    assessment.apply_template(db, principal, phase_id)
    return assessment.plan(db, principal, phase_id)


@router.patch("/criteria/{criterion_id}")
def change_criterion(criterion_id: uuid.UUID, data: CriterionChangeInput, principal: CurrentPrincipal, db: DB) -> Response:
    assessment.change_criterion(db, principal, criterion_id, data.title, data.max_marks, data.reason)
    return Response(status_code=204)


@router.post("/phases/{phase_id}/state")
def phase_state(phase_id: uuid.UUID, data: PhaseStateInput, principal: CurrentPrincipal, db: DB) -> Json:
    assessment.transition(db, principal, phase_id, data.action, data.reason)
    return assessment.plan(db, principal, phase_id)


@router.get("/phases/{phase_id}/plan")
def phase_plan(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """The rubric, panels with judges and team slots, and conflicts found."""
    return assessment.plan(db, principal, phase_id)


# ---------- Rooms, panels, slots ----------


@router.get("/rooms")
def rooms(principal: CurrentPrincipal, db: DB) -> list[Json]:
    return [{"id": r.id, "building": r.building, "name": r.name, "capacity": r.capacity} for r in assessment.rooms(db, principal)]


@router.post("/rooms", status_code=201)
def create_room(data: RoomInput, principal: CurrentPrincipal, db: DB) -> Json:
    room = assessment.create_room(db, principal, data.building, data.name, data.capacity, data.geofence_id)
    return {"id": room.id, "building": room.building, "name": room.name, "capacity": room.capacity}


@router.post("/phases/{phase_id}/panels", status_code=201)
def create_panel(phase_id: uuid.UUID, data: PanelInput, principal: CurrentPrincipal, db: DB) -> Json:
    assessment.create_panel(db, principal, phase_id, data.name, data.room_id, data.starts_at)
    return assessment.plan(db, principal, phase_id)


@router.post("/panels/{panel_id}/judges")
def add_judge(panel_id: uuid.UUID, data: JudgeInput, principal: CurrentPrincipal, db: DB) -> Json:
    panel = assessment.add_judge(db, principal, panel_id, data.person_id, data.is_chair)
    return assessment.plan(db, principal, panel.phase_id)


@router.post("/panels/{panel_id}/judges/{person_id}/remove")
def remove_judge(panel_id: uuid.UUID, person_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: DB) -> Json:
    panel = assessment.remove_judge(db, principal, panel_id, person_id, data.reason)
    return assessment.plan(db, principal, panel.phase_id)


@router.put("/panels/{panel_id}/slots")
def set_slots(panel_id: uuid.UUID, data: SlotsInput, principal: CurrentPrincipal, db: DB) -> Json:
    panel = assessment.set_slots(db, principal, panel_id, [slot.model_dump() for slot in data.slots])
    return assessment.plan(db, principal, panel.phase_id)


@router.post("/phases/{phase_id}/auto-fill")
def auto_fill(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    added = assessment.auto_fill(db, principal, phase_id)
    return {"added": added, "plan": assessment.plan(db, principal, phase_id)}


# ---------- Marking ----------


@router.get("/judge/panels")
def judge_panels(principal: CurrentPrincipal, db: DB) -> list[Json]:
    return marking.my_panels(db, principal)


@router.get("/phases/{phase_id}/teams/{team_id}/sheet")
def team_sheet(phase_id: uuid.UUID, team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """The reader's marking sheet for a team: their components only, every student, their own marks and remarks."""
    return marking.sheet(db, principal, phase_id, team_id)


@router.put("/marks")
def put_mark(data: MarkInput, principal: CurrentPrincipal, db: DB) -> Json:
    """One cell, saved as it is typed. A stale version (another tab) is refused with the current value."""
    return marking.put_mark(
        db,
        principal,
        phase_id=data.phase_id,
        team_id=data.team_id,
        criterion_id=data.criterion_id,
        student_id=data.student_id,
        value=data.value,
        version=data.version,
        reason=data.reason,
    )


@router.put("/attendance", status_code=204)
def put_attendance(data: AttendanceInput, principal: CurrentPrincipal, db: DB) -> Response:
    marking.put_attendance(db, principal, data.phase_id, data.team_id, data.student_id, data.status)
    return Response(status_code=204)


@router.put("/remarks", status_code=204)
def put_remark(data: RemarkInput, principal: CurrentPrincipal, db: DB) -> Response:
    marking.put_remark(db, principal, data.phase_id, data.team_id, data.component_id, data.student_id, data.remark)
    return Response(status_code=204)


@router.post("/phases/{phase_id}/teams/{team_id}/submit")
def submit_sheet(phase_id: uuid.UUID, team_id: uuid.UUID, data: SubmitSheetInput, principal: CurrentPrincipal, db: DB) -> Json:
    return marking.submit_sheet(db, principal, phase_id, team_id, data.demo_shown)


# ---------- Results ----------


@router.get("/phases/{phase_id}/teams/{team_id}/results")
def live_results(phase_id: uuid.UUID, team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[Json]:
    """Live, unpublished results for staff who may see them (marks.view_unpublished)."""
    return results.live(db, principal, phase_id, team_id)


@router.get("/phases/{phase_id}/results.xlsx")
def export_results(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    """The phase's results per student as Excel (marks.view_unpublished): blanks where marks are missing."""
    name, content = results.export_xlsx(db, principal, phase_id)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=attachment(name),
    )


@router.get("/phases/{phase_id}/progress")
def marking_progress(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return results.progress(db, principal, phase_id)


@router.post("/phases/{phase_id}/publish")
def publish(phase_id: uuid.UUID, data: PublishInput, principal: CurrentPrincipal, db: DB) -> Json:
    return results.publish(db, principal, phase_id, data.confirm, data.reason)


@router.get("/me/results")
def my_results(principal: CurrentPrincipal, db: DB) -> Json:
    """A student's published results only."""
    return results.mine(db, principal)


# ---------- Rejection, geocam, outcomes ----------


@router.post("/phases/{phase_id}/teams/{team_id}/reject", status_code=204)
def reject_phase(phase_id: uuid.UUID, team_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: DB) -> Response:
    """Rejects the team's attempt at the phase; the remark goes to every member (Phase 4 step 6)."""
    outcomes.reject_phase(db, principal, phase_id, team_id, data.reason)
    return Response(status_code=204)


@router.post("/snapshots", status_code=201)
def snapshot(
    principal: CurrentPrincipal,
    db: DB,
    phase_id: Annotated[uuid.UUID, Form()],
    team_id: Annotated[uuid.UUID, Form()],
    photo: UploadFile,
    lat: Annotated[float | None, Form(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Form(ge=-180, le=180)] = None,
    accuracy_m: Annotated[float | None, Form(ge=0)] = None,
    client_time: Annotated[datetime | None, Form()] = None,
) -> Json:
    data = photo.file.read(geocam.MAX_BYTES + 1)
    if len(data) > geocam.MAX_BYTES:
        raise ApiError("The photo must be under 10 MB.", 413)
    shot = geocam.capture(
        db, principal, phase_id=phase_id, team_id=team_id, data=data, lat=lat, lng=lng, accuracy_m=accuracy_m, client_time=client_time
    )
    return {"id": shot.id, "flags": shot.flags, "distance_m": shot.distance_m, "inside": shot.inside}


@router.get("/phases/{phase_id}/teams/{team_id}/snapshots")
def snapshots(phase_id: uuid.UUID, team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[Json]:
    return geocam.for_team(db, principal, phase_id, team_id)


@router.get("/teams/{team_id}/outcomes")
def team_outcomes(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return outcomes.for_team(db, principal, team_id)


@router.post("/teams/{team_id}/outcomes", status_code=201)
def claim_outcome(team_id: uuid.UUID, data: OutcomeClaimInput, principal: CurrentPrincipal, db: DB) -> Json:
    outcomes.claim(db, principal, team_id, data.rule_id, data.title, data.venue_or_number, data.url)
    return outcomes.for_team(db, principal, team_id)


@router.post("/outcomes/{outcome_id}/verify")
def verify_outcome(outcome_id: uuid.UUID, data: OutcomeVerifyInput, principal: CurrentPrincipal, db: DB) -> Json:
    outcome = outcomes.verify(db, principal, outcome_id, data.decision, data.marks, data.remark)
    return outcomes.for_team(db, principal, outcome.team_id)
