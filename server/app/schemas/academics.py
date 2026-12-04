"""Departments and sections."""

import uuid

from . import Output


class DepartmentOut(Output):
    id: int
    code: str
    name: str
    active: bool


class SectionOut(Output):
    id: uuid.UUID
    name: str
    batch: str
    admission_year: int
    department_id: int
    # "IT 2024 · B"
    label: str
