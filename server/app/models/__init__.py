"""Tables, one module per area. Every module is imported here so Alembic and the tests see all tables on Base.metadata."""

from ..db import Base
from .academics import AcademicTerm, Batch, Committee, Department, ProgrammeRun, Section
from .bank import BankEntry, BankTag, SimilarityOverride
from .changes import CHANGE_KINDS, CHANGE_STATUSES, ChangeRequest, ChangeRequestStep, Penalty
from .mentoring import (
    PHASE_CODES,
    PHASE_STATES,
    SLOT_KINDS,
    Note,
    Phase,
    ProgressEntry,
    Proposal,
    ProposalReview,
    ProposalTemplate,
    Rejection,
    Submission,
    SubmissionSlot,
)
from .notifications import Notification
from .people import PERSON_KINDS, ROLES, SCOPE_TYPES, Person, RoleAssignment
from .platform import AppSetting, AuditLog, FeatureFlag, File, ImportBatch, Job, LogAnchor, RateLimit
from .programmes import PENALTY_KINDS, PenaltyRule
from .teams import INTERDISCIPLINARY_TYPES, MENTOR_KINDS, TEAM_STATUSES, BankPreference, Team, TeamMember, TeamMentor

__all__ = [
    "CHANGE_KINDS",
    "CHANGE_STATUSES",
    "INTERDISCIPLINARY_TYPES",
    "MENTOR_KINDS",
    "PENALTY_KINDS",
    "PERSON_KINDS",
    "PHASE_CODES",
    "PHASE_STATES",
    "ROLES",
    "SCOPE_TYPES",
    "SLOT_KINDS",
    "TEAM_STATUSES",
    "AcademicTerm",
    "AppSetting",
    "AuditLog",
    "BankEntry",
    "BankPreference",
    "BankTag",
    "Base",
    "Batch",
    "ChangeRequest",
    "ChangeRequestStep",
    "Committee",
    "Department",
    "FeatureFlag",
    "File",
    "ImportBatch",
    "Job",
    "LogAnchor",
    "Note",
    "Notification",
    "Penalty",
    "PenaltyRule",
    "Person",
    "Phase",
    "ProgrammeRun",
    "ProgressEntry",
    "Proposal",
    "ProposalReview",
    "ProposalTemplate",
    "RateLimit",
    "Rejection",
    "RoleAssignment",
    "Section",
    "SimilarityOverride",
    "Submission",
    "SubmissionSlot",
    "Team",
    "TeamMember",
    "TeamMentor",
]
