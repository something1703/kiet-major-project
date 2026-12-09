"""How marks are calculated (policy-rules §4). Pure functions on numbers already stored: nothing here reads the database,
invents a mark, or fills a gap. A missing mark makes a result incomplete ("awaiting marks"); it is never treated as zero.

    criterion score = one assessor's mark, or several judges' marks aggregated (average | median | sum_scaled), 2 decimals
    component score = sum of its criterion scores
    phase score     = sum of its component scores
    Phase I total   = max(0, Semester 5 + 6 + 7 phase scores - penalties); each penalty = percent x that sum (C7, C21)
    Phase II total  = report + presentation + outcome, the outcome capped at 60 (C9: the highest single outcome counts)
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

TWO = Decimal("0.01")
AGGREGATIONS = ("average", "median", "sum_scaled")


def r2(value: Decimal) -> Decimal:
    """Rounded to 2 decimals, half up (as people round on paper)."""
    return value.quantize(TWO, rounding=ROUND_HALF_UP)


def criterion_score(marks: Sequence[Decimal], required: int, max_marks: Decimal, aggregation: str = "average") -> Decimal | None:
    """None until `required` assessors have marked: an incomplete criterion has no score.

    sum_scaled adds every judge's mark and scales the sum back to the criterion's maximum, which equals the average for
    equal maxima; it is offered because some departments think of it that way.
    """
    if aggregation not in AGGREGATIONS:
        raise ValueError(f"Unknown aggregation {aggregation!r}")
    if required < 1 or len(marks) < required:
        return None
    if any(mark < 0 or mark > max_marks for mark in marks):
        raise ValueError("A mark is outside 0 to the criterion's maximum.")
    if len(marks) == 1:
        return r2(Decimal(marks[0]))
    if aggregation == "median":
        return r2(Decimal(median(marks)))
    if aggregation == "sum_scaled":
        return r2(sum(marks, Decimal(0)) * max_marks / (max_marks * len(marks)))
    return r2(sum(marks, Decimal(0)) / len(marks))


# Attendance that means "no marks": an absent student and one on leave both have no marks, never a zero.
NO_MARKS = ("absent", "leave")
ATTENDANCE_WORDS = {"present": "present", "absent": "absent", "leave": "on leave", "unmarked": "not marked"}


@dataclass(frozen=True)
class CriterionResult:
    criterion_id: str
    title: str
    max_marks: Decimal
    marks: tuple[Decimal, ...]
    required: int
    score: Decimal | None


@dataclass(frozen=True)
class ComponentResult:
    component_id: str
    name: str
    max_marks: Decimal
    criteria: tuple[CriterionResult, ...]

    @property
    def complete(self) -> bool:
        return all(criterion.score is not None for criterion in self.criteria)

    @property
    def score(self) -> Decimal | None:
        return r2(sum((c.score for c in self.criteria if c.score is not None), Decimal(0))) if self.complete else None


@dataclass(frozen=True)
class PhaseResult:
    phase_code: str
    max_marks: Decimal
    components: tuple[ComponentResult, ...]
    absent: bool = False

    @property
    def complete(self) -> bool:
        return not self.absent and all(component.complete for component in self.components)

    @property
    def score(self) -> Decimal | None:
        """The phase total, or None while any criterion awaits marks (never a partial total shown as final)."""
        if not self.complete:
            return None
        return r2(sum((component.score for component in self.components if component.score is not None), Decimal(0)))


def phase_result(
    phase_code: str,
    components: Iterable[tuple[str, str, Sequence[tuple[str, str, Decimal, int, Sequence[Decimal]]]]],
    aggregation: str = "average",
    absent: bool = False,
) -> PhaseResult:
    """components: (id, name, [(criterion id, title, max marks, required assessors, marks given)])."""
    built = []
    for component_id, name, criteria in components:
        results = tuple(
            CriterionResult(
                cid,
                title,
                Decimal(maximum),
                tuple(Decimal(m) for m in marks),
                required,
                criterion_score(list(map(Decimal, marks)), required, Decimal(maximum), aggregation),
            )
            for cid, title, maximum, required, marks in criteria
        )
        built.append(ComponentResult(component_id, name, sum((c.max_marks for c in results), Decimal(0)), results))
    return PhaseResult(phase_code, sum((c.max_marks for c in built), Decimal(0)), tuple(built), absent)


@dataclass(frozen=True)
class PhaseOneTotal:
    phase_scores: dict[str, Decimal | None]
    penalties: tuple[Decimal, ...] = field(default_factory=tuple)

    @property
    def complete(self) -> bool:
        return all(score is not None for score in self.phase_scores.values())

    @property
    def before_penalties(self) -> Decimal | None:
        return r2(sum((s for s in self.phase_scores.values() if s is not None), Decimal(0))) if self.complete else None

    @property
    def penalty_marks(self) -> tuple[Decimal, ...]:
        """Each penalty as marks: percent of the Phase I sum (C7, C21), 2 decimals; several add up."""
        base = self.before_penalties
        return tuple(r2(base * percent / 100) for percent in self.penalties) if base is not None else ()

    @property
    def total(self) -> Decimal | None:
        base = self.before_penalties
        if base is None:
            return None
        return max(Decimal(0), r2(base - sum(self.penalty_marks, Decimal(0))))


OUTCOME_CAP = Decimal(60)


def best_outcome(outcome_marks: Iterable[Decimal]) -> Decimal:
    """C9: the highest single verified outcome counts, capped at 60; none verified scores 0."""
    return min(OUTCOME_CAP, max((Decimal(m) for m in outcome_marks), default=Decimal(0)))


def phase_two_total(report: Decimal | None, presentation: Decimal | None, outcome_marks: Iterable[Decimal]) -> Decimal | None:
    if report is None or presentation is None:
        return None
    return r2(Decimal(report) + Decimal(presentation) + best_outcome(outcome_marks))
