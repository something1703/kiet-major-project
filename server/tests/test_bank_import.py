"""Project Bank import (Phase 2 step 2): reviewers bring in TBI/CRPC lists and existing department banks."""

import uuid

from sqlalchemy import func, select

from app.imports.bank import similarity
from app.models import BankEntry, SimilarityOverride
from conftest import bearer
from test_imports import commit, preview


def words() -> str:
    return " ".join(uuid.uuid4().hex[:7] for _ in range(4))


def row(
    department, title, *, source="Faculty", suggested="", approved="", justification="", outcomes="Prototype, Publication", sdgs="2, 6"
):
    return [
        department.code,
        "Major",
        title,
        source,
        suggested,
        "Product or prototype",
        "Farmers over-water small plots because nobody measures soil moisture.",
        "IoT",
        "Python, Embedded C",
        outcomes,
        sdgs,
        "",
        "",
        approved,
        justification,
    ]


def test_pg_trgm_similarity_is_matched_in_python(db):
    for a, b in [("Smart irrigation controller", "Smart irrigation controllers"), ("Campus bus tracker", "Leaf disease detection")]:
        assert abs(similarity(a, b) - db.execute(select(func.similarity(a, b))).scalar()) < 0.001


def test_only_reviewers_see_and_use_the_bank_import(client, make):
    department = make.department()
    teacher = make.person("faculty", department)
    coordinator = make.staff("project_coordinator", department)
    assert "bank" not in [kind["name"] for kind in client.get("/api/imports/kinds", headers=bearer(teacher)).json()]
    kinds = [kind["name"] for kind in client.get("/api/imports/kinds", headers=bearer(coordinator)).json()]
    assert kinds == ["bank", "teams"]  # a coordinator imports ideas and teams, not people
    assert client.get("/api/imports/bank/template", headers=bearer(teacher)).status_code == 403


def test_a_list_is_checked_imported_re_imported_and_undone(client, make, db):
    department = make.department()
    other = make.department()
    coordinator = make.staff("project_coordinator", department)
    tbi_title, approved_title = words(), words()
    batch = preview(
        client,
        coordinator,
        "bank",
        [
            row(department, tbi_title, source="TBI", suggested="AgriSense, TBI cohort 2026"),
            row(department, approved_title, approved="Yes", sdgs="Not applicable"),
            row(department, words(), source="CRPC"),  # no "suggested by"
            row(department, words(), outcomes="Fame"),
            row(other, words()),  # not their department
        ],
    )
    problems = {(problem["row"], problem["column"]) for problem in batch["problems"]}
    assert problems == {(4, "external_source"), (5, "outcomes"), (6, "department")}
    clean = preview(
        client,
        coordinator,
        "bank",
        [
            row(department, tbi_title, source="TBI", suggested="AgriSense, TBI cohort 2026"),
            row(department, approved_title, approved="Yes", sdgs="NA"),
        ],
    )
    assert clean["counts"] == {"create": 2, "update": 0, "unchanged": 0}
    saved = commit(client, coordinator, clean)
    entries = {entry.title: entry for entry in db.scalars(select(BankEntry).where(BankEntry.department_id == department.id))}
    assert entries[tbi_title].status == "in_review"
    assert entries[tbi_title].code == f"BANK-{department.code}-0001"
    assert entries[approved_title].status == "approved"
    assert entries[approved_title].reviewed_by == coordinator.id
    assert entries[approved_title].sdg_not_applicable
    # The same list again adds nothing.
    again = preview(client, coordinator, "bank", [row(department, tbi_title, source="TBI", suggested="AgriSense")])
    assert again["counts"] == {"create": 0, "update": 0, "unchanged": 1}
    # Undo removes what nobody has touched.
    undone = client.post(f"/api/imports/{saved['id']}/undo", headers=bearer(coordinator))
    assert undone.status_code == 200, undone.text
    db.expire_all()
    assert db.scalar(select(BankEntry).where(BankEntry.title == tbi_title)) is None


def test_undo_is_refused_once_an_imported_idea_was_reviewed(client, make):
    department = make.department()
    coordinator = make.staff("project_coordinator", department)
    admin = make.staff("dept_admin", department)
    saved = commit(client, coordinator, preview(client, coordinator, "bank", [row(department, words())]))
    entry = client.get("/api/bank", params={"department": department.id}, headers=bearer(admin)).json()["items"][0]
    client.post(f"/api/bank/{entry['id']}/review", json={"decision": "approve"}, headers=bearer(admin))
    refused = client.post(f"/api/imports/{saved['id']}/undo", headers=bearer(coordinator))
    assert refused.status_code == 409
    assert "reviewed or changed" in refused.json()["detail"]


def test_similar_titles_need_a_justification_and_approved_repeats_record_exceptions(client, make, db):
    department = make.department()
    coordinator = make.staff("project_coordinator", department)
    base = f"Hydroponic nutrient dosing controller {uuid.uuid4().hex[:6]}"
    commit(client, coordinator, preview(client, coordinator, "bank", [row(department, base, approved="Yes")]))
    tag = uuid.uuid4().hex[:6]
    reason = "Doses for three crops at once and learns from yield, which the earlier controller did not."
    batch = preview(
        client,
        coordinator,
        "bank",
        [
            row(department, base + "s"),  # like the bank, no justification
            row(department, base + " v2", approved="Yes", justification=reason),
            row(department, f"Sign language glove {tag}"),
            row(department, f"Sign language gloves {tag}"),  # like row 4 of the same file
        ],
    )
    problems = {problem["row"]: problem["message"] for problem in batch["problems"]}
    assert set(problems) == {2, 5}
    assert "row 4" in problems[5]
    fixed = preview(client, coordinator, "bank", [row(department, base + " v2", approved="Yes", justification=reason)])
    commit(client, coordinator, fixed)
    entry = db.scalar(select(BankEntry).where(BankEntry.title == base + " v2"))
    overrides = db.scalars(select(SimilarityOverride).where(SimilarityOverride.bank_entry_id == entry.id)).all()
    assert [(override.reason, override.approved_by) for override in overrides] == [(reason, coordinator.id)]
