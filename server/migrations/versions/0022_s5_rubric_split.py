"""Semester 5 review rubric, version 2: the department's split of the 50 marks (9 Dec 2026, answers C10 for Sem 5).

Panel 40 = Synopsis 10 · Innovation and novelty 10 · Background study and feasibility 10 · Presentation 10.
Supervisor (guide) 10 = Guide marks 10.

Only adds a template row. Version 1 stays for the record; "Apply rubric" takes the newest active version, and a phase
that already has marks keeps its rubric (it is locked).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-09 11:00:00
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFINITION = {
    "components": [
        {
            "name": "Presentation",
            "assessor_kind": "panel",
            "criteria": [
                {"title": "Synopsis", "max_marks": 10},
                {"title": "Innovation and novelty", "max_marks": 10},
                {"title": "Background study and feasibility", "max_marks": 10},
                {"title": "Presentation", "max_marks": 10},
            ],
        },
        {"name": "Supervisor", "assessor_kind": "supervisor", "criteria": [{"title": "Guide marks", "max_marks": 10}]},
    ]
}


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO phase_template (id, programme, code, name, version, definition, active) "
            "SELECT gen_random_uuid(), 'major', 'major_s5', 'Semester 5 review', 2, CAST(:definition AS jsonb), true "
            "WHERE NOT EXISTS (SELECT 1 FROM phase_template WHERE code = 'major_s5' AND version = 2)"
        ).bindparams(definition=json.dumps(DEFINITION))
    )


def downgrade() -> None:
    op.execute("DELETE FROM phase_template WHERE code = 'major_s5' AND version = 2")
