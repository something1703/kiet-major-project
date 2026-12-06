"""policy-rules §4: the marks maths, checked against the policy's own tables (no database)."""

from decimal import Decimal as D

import pytest

from app.policy.marks import PhaseOneTotal, best_outcome, criterion_score, phase_result, phase_two_total


def test_one_assessor_gives_the_mark_and_judges_are_averaged_to_two_decimals():
    assert criterion_score([D("12")], 1, D(15)) == D("12.00")
    assert criterion_score([D("10"), D("11"), D("13")], 3, D(15)) == D("11.33")
    assert criterion_score([D("10"), D("11"), D("15")], 3, D(15), "median") == D("11.00")
    assert criterion_score([D("10"), D("11")], 2, D(15), "sum_scaled") == D("10.50")


def test_a_missing_mark_is_never_zero():
    assert criterion_score([D("12")], 2, D(15)) is None
    assert criterion_score([], 1, D(15)) is None


def test_marks_outside_the_maximum_are_refused():
    with pytest.raises(ValueError):
        criterion_score([D("16")], 1, D(15))


def mini_ca1(marks: list[str], required: int = 1):
    criteria = [(f"c{i}", f"Criterion {i}", D(15), required, [D(m)] if m else []) for i, m in enumerate(marks)]
    return phase_result("mini_ca1", [("panel", "Panel", criteria)])


def test_mini_ca1_adds_five_fifteens_to_seventy_five():
    full = mini_ca1(["15", "15", "15", "15", "15"])
    assert full.max_marks == D(75) and full.score == D("75.00") and full.complete
    partial = mini_ca1(["15", "12", "", "10", "9"])
    assert not partial.complete and partial.score is None


def test_absent_students_have_no_result():
    absent = phase_result("mini_ca1", [("panel", "Panel", [("c", "C", D(15), 1, [])])], absent=True)
    assert not absent.complete and absent.score is None


def test_major_semester_7_is_100_plus_50():
    panel = [(f"p{i}", "P", D(m), 2, [D(m), D(m)]) for i, m in enumerate([20, 15, 15, 10, 10, 15, 5, 10])]
    supervisor = [(f"s{i}", "S", D(m), 1, [D(m)]) for i, m in enumerate([20, 15, 15])]
    result = phase_result("major_s7", [("panel", "Presentation", panel), ("sup", "Supervisor", supervisor)])
    assert result.max_marks == D(150) and result.score == D("150.00")


def test_phase_one_penalties_are_percent_of_the_sum_and_never_below_zero():
    total = PhaseOneTotal({"major_s5": D("40"), "major_s6": D("45"), "major_s7": D("120")}, (D("10"),))
    assert total.before_penalties == D("205.00")
    assert total.penalty_marks == (D("20.50"),)
    assert total.total == D("184.50")
    stacked = PhaseOneTotal({"major_s5": D("1"), "major_s6": D("1"), "major_s7": D("1")}, (D("15"), D("10"), D("90")))
    assert stacked.total == D("0")
    assert PhaseOneTotal({"major_s5": D("40"), "major_s6": None, "major_s7": D("1")}).total is None


def test_phase_two_takes_the_best_single_outcome_capped_at_60():
    assert best_outcome([D("40"), D("50")]) == D("50")
    assert best_outcome([D("60"), D("60")]) == D("60")
    assert best_outcome([]) == D("0")
    assert phase_two_total(D("18"), D("17"), [D("40"), D("60")]) == D("95.00")
    assert phase_two_total(None, D("17"), [D("60")]) is None
