"""Imports as the staff screens see them."""

import uuid
from datetime import datetime
from typing import Any, Literal

from . import Output


class ImportColumnOut(Output):
    # The name problems refer to (RowProblemOut.column).
    key: str
    header: str
    required: bool
    help: str
    example: str


class ImportKindOut(Output):
    name: str
    title: str
    columns: list[ImportColumnOut]
    instructions: list[str]


class RowProblemOut(Output):
    row: int
    column: str | None
    message: str


class SampleRowOut(Output):
    row: int
    action: Literal["create", "update", "unchanged"]
    entity: str
    label: str
    # Changed fields in words: {"Section": ["IT 2024 · A", "IT 2024 · B"]}.
    shown: dict[str, list[str | None]]


class ImportOut(Output):
    id: uuid.UUID
    kind: str
    status: Literal["previewed", "committed", "undone", "failed"]
    file_name: str
    created_at: datetime
    committed_at: datetime | None
    undone_at: datetime | None
    rows_total: int
    rows_ok: int
    rows_error: int
    counts: dict[str, int]
    file_problems: list[str]
    problems: list[RowProblemOut]
    problem_count: int
    sample: list[SampleRowOut]


def import_out(batch: Any, file_name: str) -> ImportOut:
    report = batch.errors or {}
    return ImportOut(
        id=batch.id,
        kind=batch.kind,
        status=batch.status,
        file_name=file_name,
        created_at=batch.created_at,
        committed_at=batch.committed_at,
        undone_at=batch.undone_at,
        rows_total=batch.rows_total,
        rows_ok=batch.rows_ok,
        rows_error=batch.rows_error,
        counts=report.get("counts", {}),
        file_problems=report.get("file", []),
        problems=report.get("rows", []),
        problem_count=report.get("problem_count", 0),
        sample=report.get("sample", []),
    )
