"""Project Bank import (Phase 2 step 2): TBI and CRPC lists, and the bank a department already keeps in Excel.

Reviewers import (bank.review in the department). Rows enter the review queue like a submitted entry (outside sources to
technical review), or as approved when the importer marks them so: they are the reviewers. A title already in the
department's bank is left as it is, so re-importing a list adds only its new rows. A title like an earlier one, in the
bank or higher up in the same file, needs a justification (§15.2); importing it as approved also needs the right to
override the repeat check, and records the exceptions.
"""

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..models import BankEntry, Department, Person
from ..models.bank import CATEGORIES, OUTSIDE_SOURCES, SOURCES
from ..permissions import Principal, Target
from ..services import bank
from . import sheet
from .plan import Change, Plan
from .sheet import CellError, Column, SheetRow

PROGRAMME_WORDS = {"major": "major", "majorproject": "major", "mini": "mini", "miniproject": "mini"}
SOURCE_WORDS = {
    **{source.replace("_", ""): source for source in SOURCES},
    "facultyresearch": "faculty",
    "facultyidea": "faculty",
    "studentproposed": "student",
    "societal": "societal_sdg",
    "sdg": "societal_sdg",
    "industry": "alumni",
    "alumniorindustry": "alumni",
}
CATEGORY_WORDS = {
    **{category.replace("_", ""): category for category in CATEGORIES},
    "industryoralumni": "industry_alumni",
    "innovationandtechnology": "innovation_technology",
    "innovation": "innovation_technology",
    "productorprototype": "product_prototype",
    "product": "product_prototype",
    "prototype": "product_prototype",
}
OUTCOME_WORDS = {
    "publication": "research.publication",
    "novelfindings": "research.novel_findings",
    "method": "research.method_model",
    "model": "research.method_model",
    "anewmethodormodel": "research.method_model",
    "furtherresearch": "research.further_research",
    "patent": "ip.patent",
    "copyright": "ip.copyright",
    "design": "ip.design",
    "designregistration": "ip.design",
    "otherip": "ip.other",
    "prototype": "product.prototype",
    "product": "product.product",
    "workingproduct": "product.product",
    "demonstrator": "product.demonstrator",
    "industryready": "product.industry_ready",
    "industryreadysolution": "product.industry_ready",
    "technologytransfer": "product.technology_transfer",
    "proofofconcept": "entrepreneurship.proof_of_concept",
    "startupprototype": "entrepreneurship.startup_prototype",
    "commercialisation": "entrepreneurship.commercialisation",
    "commercialization": "entrepreneurship.commercialisation",
    "venture": "entrepreneurship.venture",
    "anewventure": "entrepreneurship.venture",
    "startup": "entrepreneurship.venture",
}
YES_NO = {"yes": "yes", "y": "yes", "no": "no", "n": "no"}
JUSTIFICATION_MIN = 30


def _key(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def _list(value: object) -> list[str]:
    raw = sheet.text(value)
    return [part.strip() for part in re.split(r"[,;\n]", raw) if part.strip()] if raw else []


def outcomes(value: object) -> list[str]:
    found: list[str] = []
    for word in _list(value):
        outcome = OUTCOME_WORDS.get(_key(word))
        if outcome is None:
            raise CellError(f"{word!r} is not an expected outcome. Use words like Publication, Patent, Prototype, Proof of concept.")
        if outcome not in found:
            found.append(outcome)
    if not found:
        raise CellError("Enter at least one expected outcome, e.g. Publication, Prototype.")
    return found


def sdgs(value: object) -> tuple[list[int], bool]:
    """(goals, not applicable)."""
    raw = sheet.required(value, "SDGs (or Not applicable)")
    if _key(raw) in ("notapplicable", "na", "none"):
        return [], True
    goals = set()
    for part in _list(raw):
        digits = re.sub(r"^sdg\s*", "", part.lower()).strip()
        if not digits.isdigit() or not 1 <= int(digits) <= 17:
            raise CellError(f"{part!r} is not an SDG. Enter numbers 1 to 17, e.g. 2, 6, or Not applicable.")
        goals.add(int(digits))
    return sorted(goals), False


def max_teams(value: object) -> int:
    raw = sheet.text(value)
    if raw is None:
        return 1
    if not raw.isdigit() or not 1 <= int(raw) <= 50:
        raise CellError(f"{raw!r} is not a number of teams from 1 to 50.")
    return int(raw)


def _limited(value: object, what: str, limit: int, *, required: bool = True) -> str | None:
    text = sheet.required(value, what) if required else sheet.text(value)
    if text is not None and len(text) > limit:
        raise CellError(f"The {what} is longer than {limit} characters.")
    return text


def trigrams(text: str) -> set[str]:
    """pg_trgm's trigrams: lower case, words of letters and digits, each padded with two spaces before and one after."""
    grams: set[str] = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        padded = f"  {word} "
        grams.update(padded[i : i + 3] for i in range(len(padded) - 2))
    return grams


def similarity(a: str, b: str) -> float:
    """pg_trgm's similarity(), for rows of the same file that are not in the database yet."""
    first, second = trigrams(a), trigrams(b)
    return len(first & second) / len(first | second) if first and second else 0.0


def plan_bank(db: Session, principal: Principal, rows: list[SheetRow], plan: Plan) -> None:
    domain = get_settings().kiet_google_domain
    departments = {department.code: department for department in db.scalars(select(Department))}
    threshold = bank.similarity_threshold(db)
    earlier: list[tuple[int, str]] = []
    for row in rows:
        values: dict[str, Any] = {}
        ok = True
        for column, read in {
            "department": lambda v: sheet.code(v["department"]),
            "programme": lambda v: sheet.one_of(v["programme"], "programme", PROGRAMME_WORDS),
            "title": lambda v: _limited(v["title"], "title", 300),
            "source": lambda v: sheet.one_of(v["source"], "source", SOURCE_WORDS),
            "external_source": lambda v: _limited(v["external_source"], "who suggested it", 300, required=False),
            "category": lambda v: sheet.one_of(v["category"], "category", CATEGORY_WORDS),
            "problem_statement": lambda v: _limited(v["problem_statement"], "problem statement", 20000),
            "domain": lambda v: _limited(v["domain"], "domain", 200),
            "skills": lambda v: _list(v["skills"]),
            "outcomes": lambda v: outcomes(v["outcomes"]),
            "sdgs": lambda v: sdgs(v["sdgs"]),
            "experts": lambda v: [sheet.email(item, domain) for item in _list(v["experts"])],
            "max_teams": lambda v: max_teams(v["max_teams"]),
            "approved": lambda v: sheet.one_of(v["approved"], "Yes or No", YES_NO) == "yes" if sheet.text(v["approved"]) else False,
            "justification": lambda v: _limited(v["justification"], "justification", 4000, required=False),
        }.items():
            try:
                values[column] = read(row.values)
            except CellError as error:
                plan.problem(row.number, column, str(error))
                ok = False
        if not ok:
            continue
        department = departments.get(values["department"])
        if department is None or not department.active:
            plan.problem(row.number, "department", f"There is no department {values['department']!r}.")
            continue
        target = Target(department_id=department.id, programme=values["programme"])
        if not permissions.can(principal, "bank.review", target):
            plan.problem(row.number, "department", f"You can't add to {department.code}'s {values['programme'].title()} Project Bank.")
            continue
        if values["source"] in OUTSIDE_SOURCES and not values["external_source"]:
            plan.problem(row.number, "external_source", "Enter who outside KIET suggested it (the TBI start-up, the CRPC partner…).")
            continue
        if len(values["title"]) < 5:
            plan.problem(row.number, "title", "Give a title of at least 5 characters.")
            continue
        experts = list(
            db.execute(select(Person.id, Person.email).where(Person.email.in_(values["experts"]), Person.kind == "faculty", Person.active))
        )
        missing = set(values["experts"]) - {str(row_email) for _, row_email in experts}
        if missing:
            plan.problem(row.number, "experts", f"Not active faculty in the portal: {', '.join(sorted(missing))}.")
            continue
        same = db.scalar(
            select(BankEntry.code).where(BankEntry.department_id == department.id, func.lower(BankEntry.title) == values["title"].lower())
        )
        label = f"{values['title']} ({department.code}, {values['programme'].title()})"
        if same is not None:
            plan.changes.append(Change(row.number, "bank_entry", "unchanged", f"{label}: already in the bank as {same}", {}))
            continue
        matches = bank.similar(db, values["title"])
        in_file = [(number, title) for number, title in earlier if similarity(title, values["title"]) >= threshold]
        justification = values["justification"]
        if (matches or in_file) and (justification is None or len(justification) < JUSTIFICATION_MIN):
            like = ", ".join([match["code"] for match in matches[:3]] + [f"row {number}" for number, _ in in_file[:3]])
            plan.problem(
                row.number,
                "justification",
                f"The title is like {like}. Change it, or write an academic justification of at least {JUSTIFICATION_MIN} characters.",
            )
            continue
        if values["approved"] and matches and not permissions.can(principal, "bank.override_similarity", target):
            plan.problem(
                row.number, "approved", "A similar title is approved by a coordinator, department admin or Dean. Leave Approved blank."
            )
            continue
        earlier.append((row.number, values["title"]))
        goals, not_applicable = values["sdgs"]
        status = "approved" if values["approved"] else ("in_review" if values["source"] in OUTSIDE_SOURCES else "submitted")
        plan.changes.append(
            Change(
                row.number,
                "bank_entry",
                "create",
                label,
                {
                    "programme": values["programme"],
                    "title": values["title"],
                    "department_id": department.id,
                    "source": values["source"],
                    "category": values["category"],
                    "problem_statement": values["problem_statement"],
                    "domain": values["domain"],
                    "required_skills": values["skills"],
                    "expert_faculty": [str(person_id) for person_id, _ in experts],
                    "interdisciplinary": False,
                    "participating_departments": [],
                    "sdgs": goals,
                    "sdg_not_applicable": not_applicable,
                    "expected_outcomes": values["outcomes"],
                    "external_source": values["external_source"],
                    "max_teams": values["max_teams"],
                    "status": status,
                    "similarity_reason": justification if matches or in_file else None,
                    "matches": [{k: match[k] for k in ("ref", "title", "score")} for match in matches] if values["approved"] else [],
                },
                shown={"Status": (None, "Approved" if values["approved"] else "Waiting for review")},
                department_id=department.id,
            )
        )


COLUMNS = [
    Column("department", "Department code", True, "The department whose bank this is, e.g. IT.", "IT"),
    Column("programme", "Programme", True, "Major or Mini.", "Major"),
    Column("title", "Title", True, "The project title. Checked against every earlier project.", "Smart irrigation for small farms"),
    Column(
        "source",
        "Source",
        True,
        "Faculty, TBI, CRPC, Student, Societal, Interdisciplinary, Alumni or Consultancy.",
        "TBI",
    ),
    Column(
        "external_source",
        "Suggested by",
        False,
        "Needed for TBI, CRPC, Alumni and Consultancy: who outside KIET.",
        "AgriSense (TBI start-up)",
    ),
    Column(
        "category",
        "Category",
        True,
        "Research, Consultancy, Industry or alumni, Industry sponsored, Innovation, Entrepreneurship, Product or prototype, "
        "Interdisciplinary or Hackathon.",
        "Product or prototype",
    ),
    Column("problem_statement", "Problem statement", True, "What the team will solve.", "Farmers over-water because…"),
    Column("domain", "Domain", True, "For example IoT, machine learning, power systems.", "IoT"),
    Column("skills", "Skills needed", False, "Separated by commas.", "Python, Embedded C"),
    Column(
        "outcomes",
        "Expected outcomes",
        True,
        "Separated by commas: Publication, Novel findings, Method, Further research, Patent, Copyright, Design, Other IP, "
        "Prototype, Product, Demonstrator, Industry ready, Technology transfer, Proof of concept, Start-up prototype, "
        "Commercialisation, Venture.",
        "Prototype, Publication",
    ),
    Column("sdgs", "SDGs", True, "Goal numbers 1-17 separated by commas, or Not applicable.", "2, 6"),
    Column(
        "experts",
        "Expert faculty emails",
        False,
        "KIET emails of faculty who know the domain, separated by commas.",
        "ravi.sharma@kiet.edu",
    ),
    Column("max_teams", "Teams", False, "How many teams may take it. Blank means 1.", "1"),
    Column("approved", "Approved", False, "Yes if the department has already approved it; blank sends it for review.", "Yes"),
    Column(
        "justification",
        "Justification",
        False,
        f"Only for a title like an earlier project: what is new (at least {JUSTIFICATION_MIN} characters).",
        "",
    ),
]
INSTRUCTIONS = [
    "One row per project idea. A title already in the department's bank is skipped, so you can import an updated list again.",
    "Rows go to the review queue (ideas from TBI, CRPC, alumni and consultancy to technical review) unless Approved is Yes.",
    "KIET does not repeat projects: a title like an earlier one needs a justification, and is shown with the matches.",
]
