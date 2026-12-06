"""The Project Bank (data-model.md §3; Major Project Policy §6, §6.10, §15.2; Mini guidelines §3-4)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

# §6.10 "Project Source".
SOURCES = ("faculty", "tbi", "crpc", "student", "societal_sdg", "interdisciplinary", "alumni", "consultancy")
# §6: entries from these sources are technically reviewed by the department before they can be approved.
OUTSIDE_SOURCES = ("tbi", "crpc", "alumni", "consultancy")
# §6 categories (1-9).
CATEGORIES = (
    "research",
    "consultancy",
    "industry_alumni",
    "industry_sponsored",
    "innovation_technology",
    "entrepreneurship",
    "product_prototype",
    "interdisciplinary",
    "hackathon",
)
# §6.10 "Project Bank Identification" tags (several per entry).
TAGS = (
    "faculty_research",
    "consultancy",
    "industry_alumni",
    "tbi_suggested",
    "crpc_industry_suggested",
    "student_proposed",
    "interdisciplinary",
    "sdg_based",
)
# §6.9 tangible outcomes, as "<kind>.<outcome>".
OUTCOMES = (
    "research.publication",
    "research.novel_findings",
    "research.method_model",
    "research.further_research",
    "ip.patent",
    "ip.copyright",
    "ip.design",
    "ip.other",
    "product.prototype",
    "product.product",
    "product.demonstrator",
    "product.industry_ready",
    "product.technology_transfer",
    "entrepreneurship.proof_of_concept",
    "entrepreneurship.startup_prototype",
    "entrepreneurship.commercialisation",
    "entrepreneurship.venture",
)
STATUSES = ("draft", "submitted", "in_review", "returned", "approved", "rejected", "retired")


class BankEntry(Base):
    __tablename__ = "bank_entry"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        one_of("source", SOURCES),
        one_of("category", CATEGORIES),
        one_of("status", STATUSES),
        Index("ix_bank_entry_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}),
        Index("ix_bank_entry_department_status", "department_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # BANK-<department code>-<nnnn>, given when the entry is created.
    code: Mapped[str] = mapped_column(String(32), unique=True)
    programme: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(Text)
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    source: Mapped[str] = mapped_column(String(24))
    category: Mapped[str] = mapped_column(String(32))
    problem_statement: Mapped[str] = mapped_column(Text, server_default=text("''"))
    domain: Mapped[str] = mapped_column(Text, server_default=text("''"))
    required_skills: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    # Person ids of the domain expert faculty (§6.10); no foreign key on array elements, checked by the service.
    expert_faculty: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    # {name, organisation, email, phone}: recorded only, no login (C12).
    industry_mentor: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    interdisciplinary: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    participating_departments: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), server_default=text("'{}'"))
    sdgs: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), server_default=text("'{}'"))
    sdg_not_applicable: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    expected_outcomes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    # Mini: the steering committee whose pool this is.
    committee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("committee.id"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'draft'"))
    proposed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    # Who outside KIET suggested it (TBI, CRPC, an alumnus...), in words.
    external_source: Mapped[str | None] = mapped_column(Text)
    # Mini student topics: recommended by the committee, then approved by the Dean.
    recommended_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    recommended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_remark: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The proposer's academic justification for going ahead despite similar titles (§15.2); the reviewer who approves
    # accepts it, which creates the similarity_override rows.
    similarity_reason: Mapped[str | None] = mapped_column(Text)
    max_teams: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class BankTag(Base):
    __tablename__ = "bank_tag"
    __table_args__ = (one_of("tag", TAGS),)

    bank_entry_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("bank_entry.id"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(32), primary_key=True)


class SimilarityOverride(Base):
    """A "no repeats" exception (§15.2): a similar title went ahead with a written academic justification."""

    __tablename__ = "similarity_override"
    __table_args__ = (UniqueConstraint("bank_entry_id", "matched_ref", name="uq_similarity_override_entry_match"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    bank_entry_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("bank_entry.id"))
    # A team title that went ahead despite an earlier one (allocation); the foreign key came with the team table (0004).
    team_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("team.id"))
    matched_title: Mapped[str] = mapped_column(Text)
    # "bank:<code>" or "team:<code>".
    matched_ref: Mapped[str] = mapped_column(String(64))
    score: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
