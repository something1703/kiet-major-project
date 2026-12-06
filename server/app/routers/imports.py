"""Imports (Phase 1 step 7): templates, upload and preview, commit, undo."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import CurrentPrincipal
from ..config import Settings, get_settings
from ..db import get_db
from ..errors import ApiError
from ..imports.registry import KINDS
from ..imports.templates import build_template
from ..models import File
from ..schemas.imports import ImportColumnOut, ImportKindOut, ImportOut, import_out
from ..services import imports

router = APIRouter(prefix="/api/imports", tags=["imports"])


def _out(db: Session, batch) -> ImportOut:
    stored = db.get(File, batch.file_id)
    return import_out(batch, stored.name if stored else "")


@router.get("/kinds")
def kinds(principal: CurrentPrincipal) -> list[ImportKindOut]:
    """What the caller may import, with each column explained (the import screen shows this)."""
    return [
        ImportKindOut(
            name=kind.name,
            title=kind.title,
            columns=[
                ImportColumnOut(key=c.key, header=c.header, required=c.required, help=c.help, example=c.example) for c in kind.columns
            ],
            instructions=kind.instructions,
        )
        for kind in KINDS.values()
        if permissions.has_any(principal, kind.action)
    ]


@router.get("/{kind}/template")
def template(kind: str, principal: CurrentPrincipal) -> Response:
    """The Excel template, built from the same columns the importer reads."""
    found = imports.kind_or_404(kind)
    imports.require_import(principal, found)
    return Response(
        content=build_template(found),
        media_type=imports.XLSX,
        headers={"Content-Disposition": f'attachment; filename="kiet-projects-{found.name}-template.xlsx"'},
    )


def _read_upload(file: UploadFile, settings: Settings) -> bytes:
    """Reads at most one byte past the limit, so an oversized upload is refused without being held whole."""
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(f"The file is larger than {settings.max_upload_mb} MB. Split it into smaller files.", 413)
    if not data:
        raise ApiError("The file is empty.", 422)
    return data


@router.post("/{kind}/preview", status_code=201)
def preview(
    kind: str,
    file: UploadFile,
    principal: CurrentPrincipal,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ImportOut:
    """Stores the file and shows what it would change, row by row. Nothing else is saved until commit. A plain (not async)
    endpoint on purpose: planning thousands of rows runs in the thread pool instead of blocking other requests."""
    data = _read_upload(file, settings)
    return _out(db, imports.preview(db, principal, kind, file.filename or f"{kind}.xlsx", data))


@router.get("")
def recent(
    principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)], limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[ImportOut]:
    return [_out(db, batch) for batch in imports.list_batches(db, principal, limit)]


@router.get("/{batch_id}")
def one(batch_id: uuid.UUID, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> ImportOut:
    return _out(db, imports.get_batch(db, principal, batch_id))


@router.post("/{batch_id}/commit")
def commit(batch_id: uuid.UUID, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> ImportOut:
    """Applies the import, checked again against the database as it is now."""
    return _out(db, imports.commit(db, principal, batch_id))


@router.post("/{batch_id}/undo")
def undo(batch_id: uuid.UUID, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> ImportOut:
    """Reverses a saved import while nothing uses its records yet; all or nothing."""
    return _out(db, imports.undo(db, principal, batch_id))
