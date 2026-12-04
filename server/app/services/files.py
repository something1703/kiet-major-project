"""Uploaded files (architecture §6): content on disk under FILES_DIR, addressed by SHA-256; metadata in `file`.

The path depends only on the content (<FILES_DIR>/<first two hex digits>/<sha256>), so the same bytes uploaded twice
are stored once and a file row always finds its content. Writes go to a temporary name and are renamed into place, so a
crash never leaves a half-written file. Nothing is served from disk directly: downloads go through a permission check.
"""

import hashlib
import os
import tempfile
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import ApiError
from ..ids import uuid7
from ..models import File


def content_path(sha256: str) -> Path:
    return Path(get_settings().files_dir) / sha256[:2] / sha256


def store(db: Session, uploaded_by: uuid.UUID, name: str, mime: str, data: bytes) -> File:
    """Saves the bytes (once per distinct content) and adds a file row to the caller's transaction."""
    sha256 = hashlib.sha256(data).hexdigest()
    path = content_path(sha256)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".upload-")
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    row = File(id=uuid7(), sha256=sha256, name=name[:255] or "upload", mime=mime[:128], size_bytes=len(data), uploaded_by=uploaded_by)
    db.add(row)
    db.flush()
    return row


def read(row: File) -> bytes:
    path = content_path(row.sha256)
    try:
        data = path.read_bytes()
    except FileNotFoundError as exc:
        raise ApiError("The uploaded file is missing from the server. Please upload it again.", 410) from exc
    if hashlib.sha256(data).hexdigest() != row.sha256:
        raise ApiError("The uploaded file was damaged on the server. Please upload it again.", 410)
    return data
