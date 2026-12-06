"""
permissions.py against its specification, the matrix in docs/plan/roles-and-permissions.md (Phase 1 step 5).

The matrix is read from the Markdown file itself. For every action the code implements and every role column:
    ✔        allowed in scope and out of scope
    S ...    allowed in scope only
    blank    refused everywhere
Any other cell ("own team", "invite", ...) is a rule about teams or invitations, tested where those arrive.
"""

import re
import uuid
from pathlib import Path

import pytest

from app import permissions
from app.permissions import GRANTABLE, RULES, Grant, Principal, Target

MATRIX = Path(__file__).resolve().parents[2] / "docs" / "plan" / "roles-and-permissions.md"

COLUMN_ROLES = {
    "Super admin": ("super_admin",),
    "Dean": ("dean",),
    "Dept admin": ("dept_admin",),
    "Proj. coord.": ("project_coordinator",),
    "Class coord.": ("class_coordinator",),
    "Mentor / committee": ("mentor", "committee_member"),
    "Judge": ("judge",),
    "External": ("external_examiner",),
    "Student": ("student",),
}

# Where each role's grant sits in these tests: in scope means inside it, out of scope means a sibling of it.
GRANT_SCOPE = {
    "super_admin": ("university", None),
    "dean": ("department", "1"),
    "dept_admin": ("department", "1"),
    "project_coordinator": ("department", "1"),
    "class_coordinator": ("section", "S1"),
    "mentor": ("team", "T1"),
    "committee_member": ("committee", "C1"),
    "judge": ("panel", "P1"),
    "external_examiner": ("team", "T1"),
}


def read_matrix() -> dict[str, dict[str, str]]:
    """{action key: {column name: cell}} from the "## 2. Matrix" table."""
    text = MATRIX.read_text(encoding="utf-8")
    section = text.split("## 2. Matrix", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("|")]
    header = [cell.strip() for cell in rows[0].strip("|").split("|")]
    matrix: dict[str, dict[str, str]] = {}
    for line in rows[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        row = dict(zip(header, cells, strict=False))
        key = row.get("Key", "").strip("`")
        if key:
            matrix[key] = row
    return matrix


MATRIX_ROWS = read_matrix()


def principal(role: str, programme: str | None = None) -> Principal:
    if role == "student":
        return Principal(person_id=uuid.uuid4(), name="Student", kind="student")
    scope_type, scope_id = GRANT_SCOPE[role]
    return Principal(
        person_id=uuid.uuid4(), name=role, kind="faculty", grants=(Grant(uuid.uuid4(), role, scope_type, scope_id, programme),)
    )


def grantable_role_for(role: str) -> str:
    return sorted(GRANTABLE[role])[0] if role in GRANTABLE else "mentor"


def target(inside: bool, role_being_granted: str) -> Target:
    n = "1" if inside else "2"
    return Target(
        department_id=int(n),
        section_id=f"S{n}",
        committee_ids=frozenset({f"C{n}"}),
        panel_ids=frozenset({f"P{n}"}),
        team_ids=frozenset({f"T{n}"}),
        role=role_being_granted,
    )


def expectation(cell: str) -> tuple[bool, bool] | None:
    """(allowed in scope, allowed out of scope), or None for a special rule."""
    if cell == "":
        return False, False
    if cell.startswith("✔"):
        return True, True
    if re.match(r"^S\b", cell):
        return True, False
    return None


CASES = [
    pytest.param(action, column, role, id=f"{action}-{role}")
    for action in sorted(RULES)
    for column, roles in COLUMN_ROLES.items()
    for role in roles
]


def test_every_implemented_action_is_in_the_matrix():
    missing = sorted(set(RULES) - set(MATRIX_ROWS))
    assert not missing, f"Add these actions to docs/plan/roles-and-permissions.md: {missing}"


@pytest.mark.parametrize(("action", "column", "role"), CASES)
def test_rules_match_the_matrix(action, column, role):
    cell = MATRIX_ROWS[action][column]
    expected = expectation(cell)
    if expected is None:
        pytest.skip(f"special rule {cell!r}: tested with its own feature")
    granted = grantable_role_for(role)
    actor = principal(role)
    assert permissions.can(actor, action, target(True, granted)) is expected[0], f"in scope, matrix says {cell!r}"
    assert permissions.can(actor, action, target(False, granted)) is expected[1], f"out of scope, matrix says {cell!r}"


@pytest.mark.parametrize(
    ("role", "may_grant", "may_not_grant"),
    [
        ("dean", ["judge", "committee_member"], ["mentor", "dept_admin", "dean", "super_admin"]),
        ("dept_admin", ["project_coordinator", "class_coordinator", "mentor", "judge"], ["dean", "super_admin"]),
        ("project_coordinator", ["mentor", "judge"], ["class_coordinator", "committee_member", "dept_admin"]),
        ("super_admin", ["super_admin", "dean", "mentor"], []),
    ],
)
def test_each_role_grants_only_the_roles_the_matrix_names(role, may_grant, may_not_grant):
    actor = principal(role)
    for granted in may_grant:
        assert permissions.can(actor, "roles.assign", target(True, granted)), granted
    for granted in may_not_grant:
        assert not permissions.can(actor, "roles.assign", target(True, granted)), granted


def test_a_programme_limited_role_acts_only_in_its_programme():
    major_only = principal("project_coordinator", programme="major")
    inside = target(True, "mentor")
    assert permissions.can(major_only, "people.view", inside)
    assert permissions.can(major_only, "roles.assign", Target(department_id=1, programme="major", role="mentor"))
    assert not permissions.can(major_only, "roles.assign", Target(department_id=1, programme="mini", role="mentor"))


def test_read_only_view_allows_reads_and_refuses_every_write():
    viewer = Principal(
        person_id=uuid.uuid4(), name="View as", kind="faculty", grants=(Grant(None, "super_admin", "university", None),), read_only=True
    )
    assert permissions.can(viewer, "people.view")
    assert permissions.can(viewer, "log.view")
    assert not permissions.can(viewer, "roles.assign", target(True, "mentor"))
    assert not permissions.can(viewer, "settings.edit")


def test_the_widest_grant_is_reported_for_the_log():
    person_id = uuid.uuid4()
    both = Principal(
        person_id=person_id,
        name="Both",
        kind="faculty",
        grants=(Grant(uuid.uuid4(), "dept_admin", "department", "1"), Grant(uuid.uuid4(), "super_admin", "university", None)),
    )
    assert permissions.granting(both, "people.view", target(True, "mentor")).role == "super_admin"


def test_unknown_actions_are_a_programming_error():
    with pytest.raises(ValueError, match="Unknown action"):
        permissions.can(principal("super_admin"), "people.teleport")


def test_require_refuses_with_403():
    with pytest.raises(permissions.ApiError) as error:
        permissions.require(principal("class_coordinator"), "people.import", target(True, "mentor"))
    assert error.value.status == 403


def test_any_faculty_member_proposes_ideas_for_their_own_department_only():
    teacher = Principal(person_id=uuid.uuid4(), name="Teacher", kind="faculty", department_id=1)
    assert permissions.can(teacher, "bank.create", Target(department_id=1))
    assert not permissions.can(teacher, "bank.create", Target(department_id=2))
    assert not permissions.can(teacher, "bank.review", Target(department_id=1))
    assert permissions.granting(teacher, "bank.create", Target(department_id=1)).role == "faculty"
