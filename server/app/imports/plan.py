"""What an import would do: planned changes per row, and the problems that stop it."""

from dataclasses import dataclass, field
from typing import Any, Literal

Entity = Literal["department", "section", "person", "role", "bank_entry", "team"]
Action = Literal["create", "update", "unchanged"]


@dataclass(frozen=True)
class RowProblem:
    row: int
    column: str | None
    message: str


@dataclass
class Change:
    row: int
    entity: Entity
    action: Action
    # How the row reads on screen, e.g. "Aditi Sharma (2400290100014)".
    label: str
    # create: every value; update: the changed values only.
    values: dict[str, Any]
    # update: the changed values as they are now.
    before: dict[str, Any] = field(default_factory=dict)
    target_id: Any = None
    # Changed fields in words for the preview: {"Section": ["IT 2024 · A", "IT 2024 · B"]}.
    shown: dict[str, tuple[str | None, str | None]] = field(default_factory=dict)
    # The department the row belongs to: scopes the activity-log entry (filled in for new departments when applied).
    department_id: int | None = None


@dataclass
class Plan:
    kind: str
    rows_total: int = 0
    changes: list[Change] = field(default_factory=list)
    problems: list[RowProblem] = field(default_factory=list)
    file_problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.file_problems and not self.problems

    def counts(self) -> dict[str, int]:
        counts = {"create": 0, "update": 0, "unchanged": 0}
        for change in self.changes:
            counts[change.action] += 1
        return counts

    def problem(self, row: int, column: str | None, message: str) -> None:
        self.problems.append(RowProblem(row, column, message))


def diff(current: dict[str, Any], wanted: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(before, after) for the fields whose value would change."""
    changed = [key for key, value in wanted.items() if current.get(key) != value]
    return {key: current.get(key) for key in changed}, {key: wanted[key] for key in changed}
