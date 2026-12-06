"""Rubrics (Phase 4 step 1): phase templates seeded from the policies, components, criteria, bands, and the
Semester 8 outcome rules.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-06 13:10:09.626998
"""

import json
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_tables

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Mini §2.2 bands; items without published bands get the proportional default (85/65/45 %, C10).
FIXED_BANDS = {
    15: [("excellent", 13, 15), ("good", 10, 12), ("average", 7, 9), ("poor", 0, 6)],
    25: [("excellent", 22, 25), ("good", 19, 21), ("average", 15, 18), ("poor", 0, 14)],
}


def bands(maximum: int) -> list[dict]:
    if maximum in FIXED_BANDS:
        rows = FIXED_BANDS[maximum]
    else:
        top = Decimal(maximum)
        cuts = [top * Decimal("0.85"), top * Decimal("0.65"), top * Decimal("0.45"), Decimal(0)]
        rows, upper = [], top
        for level, low in zip(("excellent", "good", "average", "poor"), cuts, strict=True):
            rows.append((level, low.quantize(Decimal("0.01")), upper))
            upper = (low - Decimal("0.01")).quantize(Decimal("0.01"))
    return [{"level": level, "min": str(low), "max": str(high)} for level, low, high in rows]


def component(name: str, kind: str, criteria: list[tuple[str, int]], with_bands: bool = False) -> dict:
    return {
        "name": name,
        "assessor_kind": kind,
        "criteria": [{"title": title, "max_marks": marks, **({"bands": bands(marks)} if with_bands else {})} for title, marks in criteria],
    }


# Major: the policy fixes the component totals (§10.1, §10.2); the criterion splits are our proposal until C10.
TEMPLATES = [
    (
        "major",
        "major_s5",
        "Semester 5 review",
        [
            component(
                "Presentation",
                "panel",
                [
                    ("Problem and significance", 6),
                    ("Literature and gap", 6),
                    ("Objectives and methodology", 6),
                    ("Feasibility and planning", 6),
                    ("SDG mapping and presentation", 6),
                ],
            ),
            component("Supervisor", "supervisor", [("Synopsis quality", 10), ("Individual contribution", 10)]),
        ],
    ),
    (
        "major",
        "major_s6",
        "Semester 6 review",
        [
            component(
                "Presentation",
                "panel",
                [
                    ("Progress against milestones", 6),
                    ("Technical development", 6),
                    ("Implementation or prototype", 6),
                    ("Experimentation and research", 6),
                    ("Presentation and viva", 6),
                ],
            ),
            component("Supervisor", "supervisor", [("Documentation", 10), ("Individual contribution", 10)]),
        ],
    ),
    (
        "major",
        "major_s7",
        "Semester 7 review",
        [
            component(
                "Presentation",
                "panel",
                [
                    ("Final implementation", 20),
                    ("Technical quality", 15),
                    ("Testing and validation", 15),
                    ("Results", 10),
                    ("Innovation and novelty", 10),
                    ("Presentation and viva", 15),
                    ("Objectives achieved", 5),
                    ("Tangible outcome", 10),
                ],
            ),
            component(
                "Supervisor", "supervisor", [("Individual contribution", 20), ("Documentation", 15), ("Regularity and progress", 15)]
            ),
        ],
    ),
    (
        "major",
        "major_s8",
        "Semester 8 final (Phase II)",
        [
            component("Project report", "panel", [("Project report", 20)]),
            component("Presentation", "panel", [("Project submission presentation", 20)]),
        ],
    ),
    (
        "mini",
        "mini_ca1",
        "Mini Project CA1",
        [
            component(
                "Assessment",
                "panel",
                [
                    ("Problem understanding, relevance and objectives", 15),
                    ("Technology stack and justification", 15),
                    ("System design and solution planning", 15),
                    ("Initial implementation and technical progress", 15),
                    ("Teamwork, contribution, presentation, demonstration and viva", 15),
                ],
                with_bands=True,
            ),
        ],
    ),
    (
        "mini",
        "mini_ca2",
        "Mini Project CA2",
        [
            component(
                "Assessment",
                "panel",
                [
                    ("Final implementation and functionality", 20),
                    ("Testing, integration and quality of output", 10),
                    ("Individual contribution and technical understanding", 10),
                    ("Teamwork and project execution", 5),
                    ("Final presentation, demonstration and viva", 5),
                    ("Project report and documentation", 25),
                ],
                with_bands=True,
            ),
        ],
    ),
]

# policy-rules §1.10: Semester 8 outcomes. Patent only filed scores 0 (C9).
OUTCOME_RULES = [
    (
        "journal",
        "accepted_or_published",
        "SCI, SCIE or Scopus-indexed journal: accepted or published",
        60,
        None,
        False,
        "Acceptance letter or DOI",
    ),
    (
        "conference",
        "published_or_presented",
        "Scopus-indexed conference: published or presented",
        50,
        None,
        False,
        "DOI or proceedings link",
    ),
    (
        "conference",
        "accepted_registered",
        "Scopus-indexed conference: accepted and registered",
        40,
        None,
        False,
        "Acceptance and registration",
    ),
    ("patent", "granted", "Patent: granted", 60, None, False, "Patent number"),
    ("patent", "published", "Patent: published", 40, None, False, "Publication number"),
    ("patent", "filed", "Patent: filed only", 0, None, False, "Application number"),
    ("product", "working", "Working product, deployed or working", None, 60, True, "Deployment URL or demonstration"),
    ("startup", "venture", "Start-up or venture", None, 60, True, "Registration certificate or traction evidence"),
]


def upgrade() -> None:
    op.create_table(
        "outcome_rule",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("marks", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("max_marks", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("judged", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("evidence", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outcome_rule")),
        sa.UniqueConstraint("kind", "status", name="uq_outcome_rule_kind_status"),
    )
    op.create_table(
        "phase_template",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_phase_template_programme")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_phase_template")),
        sa.UniqueConstraint("code", "version", name="uq_phase_template_code_version"),
    )
    op.create_table(
        "component",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("assessor_kind", sa.String(length=10), nullable=False),
        sa.Column("max_marks", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("sort", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("assessor_kind IN ('panel', 'supervisor', 'external')", name=op.f("ck_component_assessor_kind")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_component_phase_id_phase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_component")),
    )
    op.create_index("ix_component_phase", "component", ["phase_id"], unique=False)
    op.create_table(
        "criterion",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("component_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("max_marks", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sort", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("per_student", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["component_id"], ["component.id"], name=op.f("fk_criterion_component_id_component")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_criterion")),
    )
    op.create_index("ix_criterion_component", "criterion", ["component_id"], unique=False)
    op.create_table(
        "band",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("criterion_id", sa.Uuid(), nullable=False),
        sa.Column("level", sa.String(length=10), nullable=False),
        sa.Column("min", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("max", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.CheckConstraint("level IN ('excellent', 'good', 'average', 'poor')", name=op.f("ck_band_level")),
        sa.ForeignKeyConstraint(["criterion_id"], ["criterion.id"], name=op.f("fk_band_criterion_id_criterion")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_band")),
        sa.UniqueConstraint("criterion_id", "level", name="uq_band_criterion_level"),
    )
    grant_tables(("phase_template", "component", "criterion", "band", "outcome_rule"))
    for programme, code, name, components in TEMPLATES:
        op.execute(
            sa.text(
                "INSERT INTO phase_template (id, programme, code, name, version, definition, active) "
                "VALUES (gen_random_uuid(), :programme, :code, :name, 1, CAST(:definition AS jsonb), true)"
            ).bindparams(programme=programme, code=code, name=name, definition=json.dumps({"components": components}))
        )
    for kind, status, label, marks, max_marks, judged, evidence in OUTCOME_RULES:
        op.execute(
            sa.text(
                "INSERT INTO outcome_rule (id, kind, status, label, marks, max_marks, judged, evidence) "
                "VALUES (gen_random_uuid(), :kind, :status, :label, :marks, :max_marks, :judged, :evidence)"
            ).bindparams(kind=kind, status=status, label=label, marks=marks, max_marks=max_marks, judged=judged, evidence=evidence)
        )


def downgrade() -> None:
    op.drop_table("band")
    op.drop_index("ix_criterion_component", table_name="criterion")
    op.drop_table("criterion")
    op.drop_index("ix_component_phase", table_name="component")
    op.drop_table("component")
    op.drop_table("phase_template")
    op.drop_table("outcome_rule")
