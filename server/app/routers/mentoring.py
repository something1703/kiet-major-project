"""Mentoring and monitoring (Phase 3): proposals, progress sheets, notes, phases, slots, submissions, files,
rejections and the team timeline."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..config import Settings, get_settings
from ..db import get_db
from ..errors import ApiError
from ..schemas.mentoring import (
    NoteChangeInput,
    NoteInput,
    NotesOut,
    PhaseInput,
    PhaseOut,
    ProgressChangeInput,
    ProgressInput,
    ProgressSheetOut,
    ProposalInput,
    ProposalQueueItem,
    ProposalReviewInput,
    ProposalView,
    RejectionBanner,
    SlotInput,
    SlotOut,
    SubmissionReviewInput,
    TeamSubmissionsOut,
    TimelineOut,
)
from ..services import files, progress, proposals, rejections, submissions, timeline

router = APIRouter(prefix="/api", tags=["mentoring"])
DB = Annotated[Session, Depends(get_db)]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- Proposals ----------


@router.get("/teams/{team_id}/proposal")
def get_proposal(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ProposalView:
    return ProposalView(**proposals.view(db, principal, team_id))


@router.put("/teams/{team_id}/proposal")
def save_proposal(team_id: uuid.UUID, data: ProposalInput, principal: CurrentPrincipal, db: DB) -> ProposalView:
    """Saves the draft; the page calls it every few seconds while someone types."""
    proposals.save(db, principal, team_id, data.sections)
    return ProposalView(**proposals.view(db, principal, team_id))


@router.post("/teams/{team_id}/proposal/submit")
def submit_proposal(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ProposalView:
    proposals.submit(db, principal, team_id)
    return ProposalView(**proposals.view(db, principal, team_id))


@router.post("/proposals/{proposal_id}/review")
def review_proposal(proposal_id: uuid.UUID, data: ProposalReviewInput, principal: CurrentPrincipal, db: DB) -> ProposalView:
    proposal = proposals.review(db, principal, proposal_id, data.decision, data.remark)
    return ProposalView(**proposals.view(db, principal, proposal.team_id))


@router.get("/proposals/queue")
def proposal_queue(principal: CurrentPrincipal, db: DB) -> list[ProposalQueueItem]:
    return [ProposalQueueItem(**row) for row in proposals.queue(db, principal)]


# ---------- Progress sheet ----------


@router.get("/teams/{team_id}/progress")
def get_progress(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ProgressSheetOut:
    return ProgressSheetOut(**progress.sheet(db, principal, team_id))


@router.post("/teams/{team_id}/progress", status_code=201)
def add_progress(team_id: uuid.UUID, data: ProgressInput, principal: CurrentPrincipal, db: DB) -> ProgressSheetOut:
    progress.add(db, principal, team_id, data.model_dump())
    return ProgressSheetOut(**progress.sheet(db, principal, team_id))


@router.patch("/progress/{entry_id}")
def change_progress(entry_id: uuid.UUID, data: ProgressChangeInput, principal: CurrentPrincipal, db: DB) -> ProgressSheetOut:
    entry = progress.change(db, principal, entry_id, data.model_dump(exclude_unset=True, exclude={"reason"}), data.reason)
    return ProgressSheetOut(**progress.sheet(db, principal, entry.team_id))


@router.get("/teams/{team_id}/progress.xlsx")
def export_progress(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    name, content = progress.export_xlsx(db, principal, team_id)
    return Response(content=content, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- Notes ----------


@router.get("/teams/{team_id}/notes")
def get_notes(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> NotesOut:
    return NotesOut(**progress.notes(db, principal, team_id))


@router.post("/teams/{team_id}/notes", status_code=201)
def add_note(team_id: uuid.UUID, data: NoteInput, principal: CurrentPrincipal, db: DB) -> NotesOut:
    progress.add_note(db, principal, team_id, data.body, data.visibility, data.pinned)
    return NotesOut(**progress.notes(db, principal, team_id))


@router.patch("/notes/{note_id}")
def change_note(note_id: uuid.UUID, data: NoteChangeInput, principal: CurrentPrincipal, db: DB) -> NotesOut:
    note = progress.change_note(db, principal, note_id, body=data.body, pinned=data.pinned, delete_reason=data.delete_reason)
    return NotesOut(**progress.notes(db, principal, note.team_id))


# ---------- Phases and slots ----------


@router.get("/programme-runs/{run_id}/phases")
def get_phases(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[PhaseOut]:
    return [PhaseOut.model_validate(phase) for phase in submissions.phases(db, principal, run_id)]


@router.post("/programme-runs/{run_id}/phases", status_code=201)
def create_phase(run_id: uuid.UUID, data: PhaseInput, principal: CurrentPrincipal, db: DB) -> PhaseOut:
    return PhaseOut.model_validate(submissions.create_phase(db, principal, run_id, data.code, data.name))


@router.get("/phases/{phase_id}/slots")
def get_slots(phase_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> list[SlotOut]:
    return [SlotOut.model_validate(slot) for slot in submissions.slots(db, principal, phase_id)]


@router.post("/phases/{phase_id}/slots", status_code=201)
def create_slot(phase_id: uuid.UUID, data: SlotInput, principal: CurrentPrincipal, db: DB) -> SlotOut:
    return SlotOut.model_validate(submissions.save_slot(db, principal, phase_id, data.model_dump(exclude={"reason"})))


@router.patch("/phases/{phase_id}/slots/{slot_id}")
def change_slot(phase_id: uuid.UUID, slot_id: uuid.UUID, data: SlotInput, principal: CurrentPrincipal, db: DB) -> SlotOut:
    return SlotOut.model_validate(submissions.save_slot(db, principal, phase_id, data.model_dump(exclude={"reason"}), slot_id, data.reason))


# ---------- Submissions and files ----------


@router.get("/teams/{team_id}/submissions")
def team_submissions(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> TeamSubmissionsOut:
    return TeamSubmissionsOut(**submissions.for_team(db, principal, team_id))


@router.post("/slots/{slot_id}/submissions", status_code=201)
def upload(
    slot_id: uuid.UUID,
    principal: CurrentPrincipal,
    db: DB,
    settings: Annotated[Settings, Depends(get_settings)],
    team_id: Annotated[uuid.UUID, Form()],
    url: Annotated[str | None, Form(max_length=2000)] = None,
    note: Annotated[str | None, Form(max_length=2000)] = None,
    file: UploadFile | None = None,
) -> TeamSubmissionsOut:
    """A new version in the slot: a file (multipart), a link, or both. Not async: large files are read in the thread pool."""
    data = None
    if file is not None:
        limit = settings.max_upload_mb * 1024 * 1024
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise ApiError(f"The file is larger than {settings.max_upload_mb} MB.", 413)
    submissions.submit(
        db, principal, slot_id, team_id, filename=file.filename if file else None, data=data, url=url or None, note=note or None
    )
    return TeamSubmissionsOut(**submissions.for_team(db, principal, team_id))


@router.post("/submissions/{submission_id}/review")
def review_submission(submission_id: uuid.UUID, data: SubmissionReviewInput, principal: CurrentPrincipal, db: DB) -> TeamSubmissionsOut:
    submission = submissions.review(db, principal, submission_id, data.decision, data.remark, data.resubmit_until)
    return TeamSubmissionsOut(**submissions.for_team(db, principal, submission.team_id))


@router.get("/files/{file_id}")
def download(file_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    """Permission-checked download; files are never served from disk directly."""
    stored = submissions.download(db, principal, file_id)
    safe_name = stored.name.replace('"', "").replace("\\", "")
    return Response(
        content=files.read(stored), media_type=stored.mime, headers={"Content-Disposition": f'attachment; filename="{safe_name}"'}
    )


# ---------- Rejections and timeline ----------


@router.get("/me/rejections")
def my_rejections(principal: CurrentPrincipal, db: DB) -> list[RejectionBanner]:
    """The red banner: rejections of the reader's teams they have not opened yet."""
    return [RejectionBanner(**row) for row in rejections.banner(db, principal)]


@router.post("/rejections/{rejection_id}/seen", status_code=204)
def seen(rejection_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    rejections.mark_seen(db, principal, rejection_id)
    return Response(status_code=204)


@router.get("/teams/{team_id}/timeline")
def team_timeline(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> TimelineOut:
    return TimelineOut(**timeline.for_team(db, principal, team_id))
