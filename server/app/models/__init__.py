"""Tables, one module per area. Every module is imported here so Alembic and the tests see all tables on Base.metadata."""

from ..db import Base
from .academics import AcademicTerm, Batch, Committee, Department, ProgrammeRun, Section
from .bank import BankEntry, BankTag, SimilarityOverride
from .people import PERSON_KINDS, ROLES, SCOPE_TYPES, Person, RoleAssignment
from .platform import AppSetting, AuditLog, FeatureFlag, File, ImportBatch, Job, LogAnchor, RateLimit

__all__ = [
    "PERSON_KINDS",
    "ROLES",
    "SCOPE_TYPES",
    "AcademicTerm",
    "AppSetting",
    "AuditLog",
    "BankEntry",
    "BankTag",
    "Base",
    "Batch",
    "Committee",
    "Department",
    "FeatureFlag",
    "File",
    "ImportBatch",
    "Job",
    "LogAnchor",
    "Person",
    "ProgrammeRun",
    "RateLimit",
    "RoleAssignment",
    "Section",
    "SimilarityOverride",
]
