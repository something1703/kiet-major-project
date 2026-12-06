"""Mentoring and monitoring (Phase 3): phases, proposal templates (seeded from §8 until Annexure I), proposals and
reviews, progress sheets, notes, submission slots and submissions, rejections.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06 12:36:11.719414
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_tables

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Major Project Policy §8: the 15 sections, in order (policy-rules §1.7). Annexure I replaces this as a new version (C4).
MAJOR_SECTIONS = [
    ("title", "Project title", "text", "The title as allocated, or the one you propose with this proposal.", 0),
    ("problem_statement", "Problem statement", "text", "What problem, for whom, and why it matters now.", 80),
    ("background", "Background and motivation", "text", "The context and what led you to this problem.", 80),
    ("literature_review", "Literature review", "text", "What others have done: papers, products, patents. Cite them.", 150),
    ("gap", "Research or technical gap", "text", "What is missing in existing work that this project addresses.", 50),
    ("objectives", "Objectives", "text", "Specific, measurable objectives, one per line.", 30),
    ("methodology", "Proposed methodology", "text", "How you will reach each objective: approach, data, experiments, design.", 150),
    ("technologies", "Technologies and tools", "text", "Languages, frameworks, hardware, datasets, with why each.", 20),
    ("plan", "Project plan and milestones", "milestones", "Milestones with target dates; progress is reviewed against them.", 0),
    ("contribution", "Expected contribution", "text", "What will exist at the end that did not before.", 40),
    ("sdg", "SDG mapping", "sdg", "The SDGs served (or Not applicable), and the chain SDG → Problem → Solution → Impact.", 0),
    ("course_outcomes", "Course Outcome mapping", "co", "How the project maps to the programme's Course Outcomes, 1 (low) to 3 (high).", 0),
    (
        "outcome",
        "Expected tangible outcome",
        "outcome",
        "Research, IP, product or technology, or entrepreneurship outcome, with a description.",
        0,
    ),
    ("resources", "Resource requirements", "text", "Lab, equipment, software, data, budget.", 20),
    ("roles", "Roles and responsibilities of group members", "roles", "What each member is responsible for.", 0),
]
MINI_SECTIONS = [
    ("domain", "Domain", "text", "The domain of the problem, matching your steering committee.", 0),
    ("problem_statement", "Problem statement", "text", "What the team will solve and for whom.", 50),
    ("stack", "Tech stack and justification", "text", "The stack you will use and why it fits the problem.", 40),
    ("design_outline", "Design outline", "text", "Modules, data flow and the main screens or components.", 60),
]


def _template(sections: list[tuple[str, str, str, str, int]]) -> str:
    return json.dumps(
        {
            "sections": [
                {"key": key, "title": title, "kind": kind, "guidance": guidance, "min_words": min_words, "required": True}
                for key, title, kind, guidance, min_words in sections
            ]
        }
    )


def upgrade() -> None:
    op.create_table(
        "proposal_template",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_proposal_template_programme")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proposal_template")),
        sa.UniqueConstraint("programme", "version", name="uq_proposal_template_programme_version"),
    )
    op.create_table(
        "phase",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme_run_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.String(length=10), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("aggregation", sa.String(length=12), server_default=sa.text("'average'"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("aggregation IN ('average', 'median', 'sum_scaled')", name=op.f("ck_phase_aggregation")),
        sa.CheckConstraint("code IN ('major_s5', 'major_s6', 'major_s7', 'major_s8', 'mini_ca1', 'mini_ca2')", name=op.f("ck_phase_code")),
        sa.CheckConstraint("state IN ('draft', 'open', 'closed', 'published')", name=op.f("ck_phase_state")),
        sa.ForeignKeyConstraint(["programme_run_id"], ["programme_run.id"], name=op.f("fk_phase_programme_run_id_programme_run")),
        sa.ForeignKeyConstraint(["published_by"], ["person.id"], name=op.f("fk_phase_published_by_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_phase")),
        sa.UniqueConstraint("programme_run_id", "code", name="uq_phase_run_code"),
    )
    op.create_table(
        "submission_slot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("required", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("accepts", sa.String(length=4), server_default=sa.text("'file'"), nullable=False),
        sa.Column("allowed_types", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("late_allowed", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("accepts IN ('file', 'url', 'both')", name=op.f("ck_submission_slot_accepts")),
        sa.CheckConstraint(
            "kind IN ('report', 'presentation', 'code', 'demo_video', 'moodle_link', 'outcome_evidence', 'other')",
            name=op.f("ck_submission_slot_kind"),
        ),
        sa.ForeignKeyConstraint(["created_by"], ["person.id"], name=op.f("fk_submission_slot_created_by_person")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_submission_slot_phase_id_phase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission_slot")),
    )
    op.create_index("ix_submission_slot_phase", "submission_slot", ["phase_id"], unique=False)
    op.create_table(
        "note",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("author", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(length=8), server_default=sa.text("'staff'"), nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("visibility IN ('staff', 'team')", name=op.f("ck_note_visibility")),
        sa.ForeignKeyConstraint(["author"], ["person.id"], name=op.f("fk_note_author_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_note_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_note")),
    )
    op.create_index("ix_note_team", "note", ["team_id"], unique=False)
    op.create_table(
        "progress_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("review_date", sa.Date(), nullable=False),
        sa.Column("present", sa.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("work_reviewed", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("progress", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("guidance", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("targets", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("action_on_previous", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("remarks", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("next_review_date", sa.Date(), nullable=True),
        sa.Column("author", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["author"], ["person.id"], name=op.f("fk_progress_entry_author_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_progress_entry_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_progress_entry")),
    )
    op.create_index("ix_progress_entry_team_date", "progress_entry", ["team_id", "review_date"], unique=False)
    op.create_table(
        "proposal",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("sections", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("last_edited_by", sa.Uuid(), nullable=True),
        sa.Column("submitted_by", sa.Uuid(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'returned', 'supervisor_approved', 'approved', 'rejected')", name=op.f("ck_proposal_status")
        ),
        sa.ForeignKeyConstraint(["last_edited_by"], ["person.id"], name=op.f("fk_proposal_last_edited_by_person")),
        sa.ForeignKeyConstraint(["submitted_by"], ["person.id"], name=op.f("fk_proposal_submitted_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_proposal_team_id_team")),
        sa.ForeignKeyConstraint(["template_id"], ["proposal_template.id"], name=op.f("fk_proposal_template_id_proposal_template")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proposal")),
        sa.UniqueConstraint("team_id", "version", name="uq_proposal_team_version"),
    )
    op.create_table(
        "rejection",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("target_kind", sa.String(length=16), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("target_label", sa.Text(), nullable=False),
        sa.Column("remark", sa.Text(), nullable=False),
        sa.Column("rejected_by", sa.Uuid(), nullable=False),
        sa.Column("rejected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("resubmit_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seen_by", sa.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
        sa.CheckConstraint(
            "target_kind IN ('phase', 'proposal', 'submission', 'change_request', 'outcome')", name=op.f("ck_rejection_target_kind")
        ),
        sa.ForeignKeyConstraint(["rejected_by"], ["person.id"], name=op.f("fk_rejection_rejected_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_rejection_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rejection")),
    )
    op.create_index("ix_rejection_team", "rejection", ["team_id"], unique=False)
    op.create_table(
        "submission",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slot_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("late", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'submitted'"), nullable=False),
        sa.Column("review_remark", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resubmit_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('submitted', 'accepted', 'returned', 'rejected')", name=op.f("ck_submission_status")),
        sa.ForeignKeyConstraint(["file_id"], ["file.id"], name=op.f("fk_submission_file_id_file")),
        sa.ForeignKeyConstraint(["reviewed_by"], ["person.id"], name=op.f("fk_submission_reviewed_by_person")),
        sa.ForeignKeyConstraint(["slot_id"], ["submission_slot.id"], name=op.f("fk_submission_slot_id_submission_slot")),
        sa.ForeignKeyConstraint(["submitted_by"], ["person.id"], name=op.f("fk_submission_submitted_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_submission_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission")),
        sa.UniqueConstraint("slot_id", "team_id", "version", name="uq_submission_slot_team_version"),
    )
    op.create_index("ix_submission_team", "submission", ["team_id"], unique=False)
    op.create_table(
        "proposal_review",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("step", sa.String(length=12), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=8), nullable=False),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("decision IN ('approve', 'return', 'reject')", name=op.f("ck_proposal_review_decision")),
        sa.CheckConstraint("step IN ('supervisor', 'committee', 'department')", name=op.f("ck_proposal_review_step")),
        sa.ForeignKeyConstraint(["decided_by"], ["person.id"], name=op.f("fk_proposal_review_decided_by_person")),
        sa.ForeignKeyConstraint(["proposal_id"], ["proposal.id"], name=op.f("fk_proposal_review_proposal_id_proposal")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proposal_review")),
    )
    op.create_index("ix_proposal_review_proposal", "proposal_review", ["proposal_id"], unique=False)
    grant_tables(
        (
            "phase",
            "proposal_template",
            "proposal",
            "proposal_review",
            "progress_entry",
            "note",
            "submission_slot",
            "submission",
            "rejection",
        )
    )
    for programme, sections in (("major", MAJOR_SECTIONS), ("mini", MINI_SECTIONS)):
        op.execute(
            sa.text(
                "INSERT INTO proposal_template (id, programme, version, schema, active) "
                "VALUES (gen_random_uuid(), :programme, 1, CAST(:schema AS jsonb), true)"
            ).bindparams(programme=programme, schema=_template(sections))
        )
    # Policy numbers for monitoring: a team's progress sheet is overdue after this many weeks without an entry (§1.8).
    op.execute("INSERT INTO app_setting (key, value) VALUES ('progress.overdue_weeks', '2') ON CONFLICT (key) DO NOTHING")


def downgrade() -> None:
    op.execute("DELETE FROM app_setting WHERE key = 'progress.overdue_weeks'")
    op.drop_index("ix_proposal_review_proposal", table_name="proposal_review")
    op.drop_table("proposal_review")
    op.drop_index("ix_submission_team", table_name="submission")
    op.drop_table("submission")
    op.drop_index("ix_rejection_team", table_name="rejection")
    op.drop_table("rejection")
    op.drop_table("proposal")
    op.drop_index("ix_progress_entry_team_date", table_name="progress_entry")
    op.drop_table("progress_entry")
    op.drop_index("ix_note_team", table_name="note")
    op.drop_table("note")
    op.drop_index("ix_submission_slot_phase", table_name="submission_slot")
    op.drop_table("submission_slot")
    op.drop_table("phase")
    op.drop_table("proposal_template")
