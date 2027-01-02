"""Invented admission cases; no passing case authorises publication."""

import ast
import contextlib
import csv
import io
import json
import sys
from decimal import Decimal
from functools import partial
from importlib.util import resolve_name
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from linkage_fixtures import link_work

from eii_custodian.privacy.admission import (
    REASONS,
    AdmissionRefusal,
    Contribution,
    refuse_single_group_difference,
    require_registered_cells,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "custodian/src/eii_custodian"


def contribution(person="SYN-P-ALPHA", group="SYN-G-ALPHA", net="8000", basic="6000"):
    return Contribution(person, group, Decimal(net), Decimal(basic))


def refuses(reason, function, *args):
    with pytest.raises(Exception, match=f"^{reason}$") as caught:
        function(*args)
    error = caught.value
    assert isinstance(error, AdmissionRefusal)
    assert error.reason == reason
    assert error.args == (reason,)
    assert str(error) == reason
    assert repr(error) == f"AdmissionRefusal('{reason}')"
    assert vars(error) == {"reason": reason}
    assert error.__cause__ is None
    assert error.__context__ is None


def test_all_months_all_rows_and_no_mutation():
    months = [[{"registered_cell": "42"}, {"registered_cell": "43"}]] * 2
    before = repr(months)
    assert require_registered_cells(months) is None
    assert repr(months) == before


@pytest.mark.parametrize("month", [0, 1])
@pytest.mark.parametrize("staff", [False, True])
@pytest.mark.parametrize("cause", ["no_point", "point_without_cell"])
def test_unplaced_in_any_month_with_or_without_staff(month, staff, cause):
    # Both upstream causes have exactly the same feed representation.
    months = [[{"registered_cell": "42"}], [{"registered_cell": "43"}]]
    months[month].append({"registered_cell": "", "has_staff": staff})
    refuses("unplaced_rule_required", require_registered_cells, months)


def feed_values():
    """Every value that the contract closes, and one of each kind that it leaves open."""
    path = ROOT / "contracts/business_register.v1/establishment.schema.json"
    for column, rule in json.loads(path.read_text())["properties"].items():
        if column == "registered_cell":
            continue
        closed = [
            v for part in (rule, *rule.get("anyOf", ())) for v in part.get("enum", ())
        ]
        for value in ("", *(closed or ["2026-01-31"])):
            yield column, value


@pytest.mark.parametrize(("column", "value"), list(feed_values()))
def test_no_other_column_excuses_an_unplaced_company(column, value):
    row = {"registered_cell": "", column: value}
    refuses("unplaced_rule_required", require_registered_cells, [[row]])
    assert require_registered_cells([[{**row, "registered_cell": "42"}]]) is None


@pytest.mark.parametrize("cell", ["", " ", "\t\n", None])
def test_blank_is_not_a_cell(cell):
    refuses(
        "unplaced_rule_required",
        require_registered_cells,
        [[{"registered_cell": cell}]],
    )


@pytest.mark.parametrize(
    "months",
    [
        [],
        (),
        None,
        "month",
        {},
        [None],
        [[]],
        ["rows"],
        [[None]],
        [[{"registered_cell": "42"}], []],
        [[], [{"registered_cell": "42"}]],
        [[{}]],
        [[{"registered_cell": 42}]],
        [[{"registered_cell": False}]],
        [[{"registered_cell": []}]],
    ],
)
def test_invalid_source(months):
    refuses("unplaced_source", require_registered_cells, months)


def test_identical_contributions_cancel_once_without_mutation():
    row = contribution()
    left, right = [row, row], [row, row]
    assert refuse_single_group_difference(left, right) is None
    assert left == right == [row, row]
    assert refuse_single_group_difference([], []) is None


def test_equal_pay_different_people_do_not_cancel():
    refuses(
        "unplaced_disclosure",
        refuse_single_group_difference,
        [contribution()],
        [contribution(person="SYN-P-BETA")],
    )


@pytest.mark.parametrize("side", ["left", "right"])
def test_each_side_is_judged(side):
    # The opposite residual has two groups, so it cannot trigger this refusal.
    single = [contribution()]
    multiple = [
        contribution("SYN-P-BETA", "SYN-G-BETA"),
        contribution("SYN-P-GAMMA", "SYN-G-GAMMA"),
    ]
    left, right = (single, multiple) if side == "left" else (multiple, single)
    refuses("unplaced_disclosure", refuse_single_group_difference, left, right)


@pytest.mark.parametrize("pay", [("0", "6000"), ("8000", "0"), ("0", "0")])
def test_a_job_without_pay_is_still_a_job(pay):
    row = contribution(net=pay[0], basic=pay[1])
    refuses("unplaced_disclosure", refuse_single_group_difference, [row], [])
    refuses("unplaced_disclosure", refuse_single_group_difference, [], [row])


def test_duplicate_is_removed_once_only():
    row = contribution()
    refuses("unplaced_disclosure", refuse_single_group_difference, [row, row], [row])


@pytest.mark.parametrize("changed", ["group", "net", "basic", "net_sign", "basic_sign"])
def test_each_identity_field_matters(changed):
    other = {
        "group": contribution(group="SYN-G-BETA"),
        "net": contribution(net="8001"),
        "basic": contribution(basic="6001"),
        "net_sign": contribution(net="-8000"),
        "basic_sign": contribution(basic="-6000"),
    }[changed]
    refuses(
        "unplaced_disclosure", refuse_single_group_difference, [contribution()], [other]
    )


def example(two_groups=False):
    # Two invented areas, ninety jobs apiece, with three employer groups.
    workplaces = [
        contribution(f"SYN-P-AREA-{area}-{index}", f"SYN-G-{index % 3}", net, basic)
        for area, net, basic in (("ALPHA", "1500", "1000"), ("BETA", "6500", "5000"))
        for index in range(90)
    ]
    homes = workplaces + [
        contribution(
            f"SYN-P-HOME-{index}", f"SYN-G-UNPLACED-{index % 2 if two_groups else 0}"
        )
        for index in range(20)
    ]
    return homes, workplaces


def test_decision_example_refuses_even_when_each_family_adds_up():
    homes, workplaces = example()
    # Jobs; riyals net/month; riyals basic/month. Expected sums written by hand.
    assert (
        len(workplaces),
        sum(row.net_salary for row in workplaces),
        sum(row.basic_salary for row in workplaces),
    ) == (180, Decimal("720000"), Decimal("540000"))
    assert (
        len(homes),
        sum(row.net_salary for row in homes),
        sum(row.basic_salary for row in homes),
    ) == (200, Decimal("880000"), Decimal("660000"))
    assert (
        len(homes) - len(workplaces),
        sum(row.net_salary for row in homes)
        - sum(row.net_salary for row in workplaces),
        sum(row.basic_salary for row in homes)
        - sum(row.basic_salary for row in workplaces),
    ) == (20, Decimal("160000"), Decimal("120000"))
    refuses("unplaced_disclosure", refuse_single_group_difference, homes, workplaces)


def test_two_residual_groups_pass_is_no_permission_to_release():
    homes, workplaces = example(two_groups=True)
    assert refuse_single_group_difference(homes, workplaces) is None


def test_check_limits_are_explicit():
    text = refuse_single_group_difference.__doc__
    assert "Passing permits no release" in text
    for limit in (
        "two residual groups",
        "dominance",
        "thresholds",
        "insider",
        "S5-T03",
    ):
        assert limit in text
    readme = (SOURCE / "privacy/README.md").read_text()
    assert "Passing these checks permits no release" in readme
    assert "S5-T03" in readme


@pytest.mark.parametrize(
    "rows",
    [
        None,
        "pay",
        {},
        [None],
        [contribution(person="")],
        [contribution(group="")],
        [contribution(net="NaN")],
        [contribution(basic="Infinity")],
        [Contribution("SYN-P-A", "SYN-G-A", "8000", Decimal("6000"))],
    ],
)
def test_invalid_contribution_source(rows):
    refuses("unplaced_source", refuse_single_group_difference, rows, [])
    refuses("unplaced_source", refuse_single_group_difference, [], rows)


def test_closed_refusal_holds_no_values_or_exception_context():
    assert REASONS == {
        "unplaced_rule_required",
        "unplaced_source",
        "unplaced_disclosure",
    }
    for reason in REASONS:
        assert str(AdmissionRefusal(reason)) == reason
    with pytest.raises(ValueError, match=r"^admission reason outside closed set$"):
        AdmissionRefusal("SYN-P-PRIVATE 8000")
    try:
        raise ValueError("SYN-P-PRIVATE 8000")
    except ValueError:
        refuses(
            "unplaced_disclosure", refuse_single_group_difference, [contribution()], []
        )
        refuses("unplaced_source", require_registered_cells, [])
        refuses(
            "unplaced_rule_required",
            require_registered_cells,
            [[{"registered_cell": ""}]],
        )


def imported_modules(tree, module):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, module.rpartition(".")[0])
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names)
    return names


def missing_admission(source, module="eii_custodian.candidate"):
    names = imported_modules(ast.parse(source), module)
    linked_names = any(
        name in source for name in ("linked_job_month", "linked_resident_month")
    )
    linkage_import = any(
        name == "eii_custodian.linkage" or name.startswith("eii_custodian.linkage.")
        for name in names
    )
    admitted = any(
        name == "eii_custodian.privacy.admission"
        or name.startswith("eii_custodian.privacy.admission.")
        for name in names
    )
    return (linked_names or linkage_import) and not admitted


@pytest.mark.parametrize(
    "source",
    [
        "table = 'linked_job_month'",
        "table = 'linked_resident_month.csv'",
        "import eii_custodian.linkage",
        "from eii_custodian.linkage import link",
        "from eii_custodian import linkage",
        "from .linkage import link",
    ],
)
def test_guard_sees_names_and_imports_separately(source):
    assert missing_admission(source) is True
    assert (
        missing_admission("from eii_custodian.privacy import admission\n" + source)
        is False
    )
    assert (
        missing_admission("# from eii_custodian.privacy import admission\n" + source)
        is True
    )


def test_linked_consumers_must_import_admission():
    failures = []
    for path in sorted(SOURCE.rglob("*.py")):
        relative = path.relative_to(SOURCE)
        if relative.parts[0] in {"linkage", "worldgen"}:
            continue
        module = "eii_custodian." + ".".join(relative.with_suffix("").parts)
        if missing_admission(path.read_text(encoding="utf-8"), module):
            failures.append(relative.as_posix())
    assert failures == []


@given(st.lists(st.booleans(), min_size=1, max_size=24))
def test_generated_months_any_unplaced_refuses(placed):
    months = [[{"registered_cell": "42" if present else ""}] for present in placed]
    if all(placed):
        assert require_registered_cells(months) is None
    else:
        refuses("unplaced_rule_required", require_registered_cells, months)


@given(
    st.lists(
        st.sampled_from([contribution(), contribution("SYN-P-BETA", "SYN-G-BETA")]),
        max_size=20,
    )
)
def test_common_multiset_does_not_change_one_group_residual(common):
    for left, right in (
        ([*common, contribution("SYN-P-RESIDUAL")], common),
        (common, [*common, contribution("SYN-P-RESIDUAL")]),
    ):
        refuses("unplaced_disclosure", refuse_single_group_difference, left, right)


def test_link_keeps_unplaced_jobs_and_homes_before_admission(tmp_path, monkeypatch):
    for folder in ("conformance", "linkage"):
        monkeypatch.syspath_prepend(str(ROOT / "custodian/tests" / folder))
    from linkage_fixtures import (
        CELL_A,
        E_A,
        INVENTED_LINK_KEY,
        P_STAYER,
        WORKER_NATIONALITIES,
        register_rows,
        residence,
        salary_file,
        salary_record,
        shown_months,
        spell,
        write_feeds,
    )

    from eii_custodian.linkage import link

    legal, sites, activities = register_rows(("2026-01",))
    sites[0]["registered_cell"] = ""
    sites[0]["address_status"] = "unresolved"
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
        period="2026-01/2026-01",
    )
    report = link(
        bundles,
        shown_months(("2026-01",)),
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    with (tmp_path / "out/linked_job_month.csv").open() as handle:
        jobs = list(csv.DictReader(handle))
    with (tmp_path / "out/linked_resident_month.csv").open() as handle:
        homes = list(csv.DictReader(handle))
    assert report.linked_job_months == report.linked_resident_months == 1
    assert jobs[0]["registered_cell"] == ""
    assert jobs[0]["net_salary"] == homes[0]["net_salary"] == "3000.00"
    assert jobs[0]["basic_salary"] == "2500.00"
    assert homes[0]["residence_cell"] == CELL_A
    refuses("unplaced_rule_required", require_registered_cells, [sites])


def stop_if_called(*args):
    pytest.fail("protected admission must not run on the Public-only path")


def test_public_only_entry_does_not_call_protected_admission(tmp_path, monkeypatch):
    from eii_custodian.privacy import admission
    from eii_custodian.release import assembly
    from sandbox_inside.public_release import main

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(admission, "require_registered_cells", stop_if_called)
    monkeypatch.setattr(admission, "refuse_single_group_difference", stop_if_called)
    monkeypatch.setattr(
        assembly,
        "read_assembly",
        lambda _: {"scalars": {"release_kind": "public_only"}},
    )
    calls = []
    monkeypatch.setattr(
        assembly, "build", lambda cache, stage: calls.append((cache, stage))
    )
    assert main([str(ROOT), str(tmp_path / "cache"), str(tmp_path / "stage")]) == 0
    assert calls == [(tmp_path / "cache", tmp_path / "stage")]


def test_protected_build_release_remains_refusing_placeholder(
    tmp_path, monkeypatch, capsys
):
    from commands import build_release as command
    from eii_custodian.release import assembly
    from operations.build import build_release
    from sandbox_inside.public_release import main

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(
        assembly,
        "read_assembly",
        lambda _: {"scalars": {"release_kind": "protected_window"}},
    )
    monkeypatch.setattr(
        assembly, "build", lambda *_: pytest.fail("protected builder is still absent")
    )

    def sandbox(profile, layout, argv):
        assert profile == "build-release"
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            code = main([str(ROOT), str(layout.cache), str(layout.staging)])
        return SimpleNamespace(returncode=code, stderr=error.getvalue())

    monkeypatch.setattr(
        command,
        "build_release",
        partial(
            build_release,
            sandbox=sandbox,
            validate=lambda _: pytest.fail("no release to validate"),
        ),
    )
    assert command.run(tmp_path, {}, ()) == 1
    assert "protected_release_not_built" in capsys.readouterr().err
    assert not (tmp_path / "data/releases").exists()
