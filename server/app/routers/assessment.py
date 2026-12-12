"""Assessment (Phase 4): rubric and phase state, rooms and panels, marking, results and publishing."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..downloads import attachment
from ..schemas.assessment import (
    AbsenceEmailInput,
    AttendanceInput,
    CriterionChangeInput,
    JudgeInput,
    JudgeTimeInput,
    MarkCorrectionInput,
    MarkingGuidanceInput,
    MarkingReminderInput,
    MarkInput,
    OutcomeClaimInput,
    OutcomeVerifyInput,
    PanelInput,
    PanelNoteInput,
    PanelTimeInput,
    PhaseStateInput,
    PublishInput,
    ReasonInput,
    RemarkInput,
    RoomInput,
    SlotsInput,
    SubmitSheetInput,
)
from ..services import absence_mail, absences, assessment, marking, outcomes, pending_marks, results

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


@router.put("/phases/{phase_id}/marking-guidance")
def marking_guidance(phase_id: uuid.UUID, data: MarkingGuidanceInput, principal: CurrentPrincipal, db: DB) -> Json:
    """Instructions to everyone marking the phase and advised marks per part (marking.guide); markers are told."""
    assessment.set_guidance(db, principal, phase_id, data.note, [r.model_dump() for r in data.ranges])
    return assessment.plan(db, principal, phase_id)


@router.put("/panels/{panel_id}/marking-note")
def panel_marking_note(panel_id: uuid.UUID, data: PanelNoteInput, principal: CurrentPrincipal, db: DB) -> Json:
    """Instructions for one panel's judges only (marking.guide); its judges are told."""
    panel = assessment.set_panel_note(db, principal, panel_id, data.note)
    return assessment.plan(db, principal, panel.phase_id)


@router.put("/panels/{panel_id}/marking-time")
def panel_marking_time(panel_id: uuid.UUID, data: PanelTimeInput, principal: CurrentPrincipal, db: DB) -> Json:
    """Until when the panel's judges may mark."""
    panel = assessment.set_marking_time(db, principal, panel_id, data.closes_at, data.reason)
    return assessment.plan(db, principal, panel.phase_id)


@router.put("/panels/{panel_id}/judges/{person_id}/marking-time")
def judge_marking_time(panel_id: uuid.UUID, person_id: uuid.UUID, data: JudgeTimeInput, principal: CurrentPrincipal, db: DB) -> Json:
    """More marking time for one judge."""
    panel = assessment.set_judge_time(db, principal, panel_id, person_id, data.until, data.reason)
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


@router.get("/judge/guide-teams")
def guide_teams(principal: CurrentPrincipal, db: DB) -> list[Json]:
    """The reader's teams as supervisor (guide) in phases open for marking."""
    return marking.my_guide_teams(db, principal)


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


@router.get("/phases/{phase_id}/teams/{team_id}/all-marks")
def all_marks(phase_id: uuid.UUID, team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """Every assessor's marks for the team and their history (super admins)."""
    return marking.all_marks(db, principal, phase_id, team_id)


@router.put("/marks/correction")
def correct_mark(data: MarkCorrectionInput, principal: CurrentPrincipal, db: DB) -> Json:
    """A super admin corrects another assessor's mark, with a reason."""
    return marking.correct_mark(
        db,
        principal,
        phase_id=data.phase_id,
        team_id=data.team_id,
        criterion_id=data.criterion_id,
        student_id=data.student_id,
        assessor_id=data.assessor_id,
        value=data.value,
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
def export_results(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB, judges: bool = False) -> Response:
    """The phase's results per student as Excel (marks.view_unpublished): blanks where marks are missing."""
    name, content = results.export_xlsx(db, principal, phase_id, judges)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=attachment(name),
    )


@router.get("/phases/{phase_id}/results-table")
def results_table(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB, judges: bool = False) -> Json:
    """The same rows as results.xlsx, for the PDF download and the on-screen table (marks.view_unpublished)."""
    return results.results_table(db, principal, phase_id, judges)


@router.get("/phases/{phase_id}/progress")
def marking_progress(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return results.progress(db, principal, phase_id)


@router.post("/phases/{phase_id}/publish")
def publish(phase_id: uuid.UUID, data: PublishInput, principal: CurrentPrincipal, db: DB) -> Json:
    return results.publish(db, principal, phase_id, data.confirm, data.reason)


@router.get("/phases/{phase_id}/attendance.xlsx")
def export_attendance(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    """Every student of the review with their attendance, as Excel (attendance.view)."""
    name, content = absences.attendance_xlsx(db, principal, phase_id)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=attachment(name),
    )


@router.get("/phases/{phase_id}/absences")
def phase_absences(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """Students marked absent or on leave at the review, their guides, the dean, and who has been emailed (attendance.notify)."""
    return absence_mail.overview(db, principal, phase_id)


@router.post("/phases/{phase_id}/absences/email")
def email_absences(phase_id: uuid.UUID, data: AbsenceEmailInput, principal: CurrentPrincipal, db: DB) -> Json:
    """Emails the absent students not emailed yet for this review, their guides and the dean."""
    return absence_mail.send(db, principal, phase_id, data.include_leave, data.note)


@router.get("/phases/{phase_id}/pending-marks")
def pending_marks_overview(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """The judges and guides who still have marks to give at the review, what they owe and when they were last reminded."""
    return pending_marks.overview(db, principal, phase_id)


@router.post("/phases/{phase_id}/pending-marks/email")
def email_pending_marks(phase_id: uuid.UUID, data: MarkingReminderInput, principal: CurrentPrincipal, db: DB) -> Json:
    """Emails each chosen judge and guide what they still have to mark, and the dean and the sender the whole list."""
    return pending_marks.send(db, principal, phase_id, data.people, data.note)


@router.get("/me/attendance")
def my_attendance(principal: CurrentPrincipal, db: DB) -> list[Json]:
    """A student's own attendance at each review: present, absent or on leave."""
    return absences.mine(db, principal)


@router.get("/me/team-absences")
def team_absences(principal: CurrentPrincipal, db: DB) -> list[Json]:
    """For a guide: students of their teams marked absent or on leave at a review being marked or awaiting publishing."""
    return absences.my_teams(db, principal)


@router.get("/me/results")
def my_results(principal: CurrentPrincipal, db: DB) -> Json:
    """A student's published results only."""
    return results.mine(db, principal)


# ---------- Rejection, outcomes ----------


@router.post("/phases/{phase_id}/teams/{team_id}/reject", status_code=204)
def reject_phase(phase_id: uuid.UUID, team_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: DB) -> Response:
    """Rejects the team's attempt at the phase; the remark goes to every member (Phase 4 step 6)."""
    outcomes.reject_phase(db, principal, phase_id, team_id, data.reason)
    return Response(status_code=204)


@router.get("/teams/{team_id}/marks")
def team_marks(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    """The team's marks in every review that has opened, before or after publishing (marks.view_unpublished)."""
    return results.for_team(db, principal, team_id)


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
