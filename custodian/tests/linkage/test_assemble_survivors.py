"""Exercise observable defaults behind the assembly equivalence proofs."""

from dataclasses import replace
from importlib import import_module
from unittest.mock import Mock

import pytest
from linkage_fixtures import E_A, P_STAYER, salary_file, salary_record
from test_assemble_rows import _loaded

from eii_custodian.linkage.assemble import assemble


def test_unlinked_counts_are_all_assigned():
    result = assemble(_loaded())
    assert result.unlinked == {
        "DUPLICATE_MONTH_WAGE": 0,
        "EMPLOYER_ABSENT": 0,
        "MONTH_OUTSIDE_SPELL": 0,
        "RESIDENCE_WITHOUT_JOB": 0,
        "SPELL_WITHOUT_WAGE": 0,
        "WAGE_FILE_ABSENT": 0,
        "WAGE_WITHOUT_SPELL": 0,
    }


def test_paid_and_unpaid_statuses_both_have_domain_marks():
    paid = assemble(_loaded())
    unpaid = assemble(replace(_loaded(), salary_file=(), salary_record=()))
    assert paid.jobs[0].has_wage is True
    assert unpaid.jobs[0].has_wage is False
    assert unpaid.jobs[0].days_exempt is False
    assert "wage_status" in paid.job_marks[0]
    assert "wage_status" in unpaid.job_marks[0]
    assert unpaid.unlinked["SPELL_WITHOUT_WAGE"] == 1


def test_pay_preserves_biweekly_count_at_sum_boundary(monkeypatch):
    module = import_module("eii_custodian.linkage.assemble")
    loaded = replace(
        _loaded(),
        salary_file=(
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-01", "3000.00", "1"),
        ),
        salary_record=(
            salary_record(1, "1", P_STAYER, frequency="B"),
            salary_record(2, "1", P_STAYER, frequency="B"),
        ),
    )
    original = module.sum_month
    combined_counts = []

    def summed(records, created_at):
        result = original(records, created_at)
        combined_counts.append(result[1])
        return result

    monkeypatch.setattr(module, "sum_month", summed)
    built = assemble(loaded)
    assert built.combined_biweekly == 2
    assert combined_counts == [2]


@pytest.mark.parametrize("paid,status", [(True, "linked"), (False, "no_wage")])
def test_marks_receive_actual_wage_status(monkeypatch, paid, status):
    module = import_module("eii_custodian.linkage.assemble")
    marks = Mock(wraps=module.job_marks)
    monkeypatch.setattr(module, "job_marks", marks)
    loaded = _loaded() if paid else replace(_loaded(), salary_file=(), salary_record=())
    assemble(loaded)
    assert marks.call_count == 1
    assert marks.call_args.kwargs["wage_status"] == status
