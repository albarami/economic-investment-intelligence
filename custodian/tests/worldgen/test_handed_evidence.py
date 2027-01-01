"""The one boundary of the handed evidence, both sides of it (S4-T11)."""

from dataclasses import replace
from types import MappingProxyType

import pytest
from custodian.tests.worldgen.test_family_declarations import (
    _complete,
    _complete_run,
    _fidelity,
    _figure,
    _match,
    _only,
    _pay_run,
    _size_evidence,
    _size_figure,
)

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.further import FurtherTable
from eii_custodian.worldgen.calibration.selection import PrivateCheck, Selection
from eii_custodian.worldgen.calibration.values import ColumnDecl
from eii_custodian.worldgen.family_declarations import FAMILIES
from eii_custodian.worldgen.fit_inputs import fit_inputs
from eii_custodian.worldgen.handed_evidence import (
    _copied,
    declared_further,
    figure_families,
    finer_nationality,
    further_families,
    settled,
)

REFUSED = pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$")
NATIONALITY_FIGURES = [
    (consumer, source, measure)
    for consumer, source in (
        ("nationality_share", "comp_nat_act"),
        ("employment.stock._groups", "nationality_mix"),
    )
    for measure in ("nationality_share", "employees")
]


class _Text(str):
    """A text that is not the plain type."""


class _List(list):
    """A list that is not the plain type."""


class _OnceInside(dict):
    """A mapping that gives its members to the first reader alone."""

    def __init__(self, members):
        super().__init__()
        self.members = iter(members)

    def __iter__(self):
        return self.members


class _SecondAnswer(dict):
    """A mapping that answers the second reader with another word."""

    asked = 0

    def items(self):
        self.asked += 1
        return [("basis", "basic" if self.asked == 1 else "mean")]


def _run(**changes):
    held = _complete_run()
    held["selection"] = replace(held["selection"], **changes)
    return held


def _door(tmp_path, inputs, code, *declared):
    held = {name: _complete()[name] for name in declared}
    inputs = replace(inputs, **held)
    with pytest.raises(fit.CalibrationFitError, match=rf"^{code}$"):
        _fidelity(tmp_path, lambda _undeclared: inputs, **held)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["repo"]


def test_a_stored_document_may_hold_plain_lists_and_nothing_else():
    document = {"streams": ["one", "two"], "checks": []}
    assert settled(document, object) is document
    for rows in ([iter(())], [_Text("one")], [["one"]], _List(["one"])):
        with REFUSED:
            settled({"streams": rows}, object)
    with REFUSED:
        settled(["one"], object)
    with REFUSED:
        settled({("one",): "two"}, object)


def test_a_view_is_read_once_and_only_the_copy_is_used():
    hidden = _SecondAnswer()
    once = settled({"row": MappingProxyType(hidden)}, object)["row"]
    assert type(once) is MappingProxyType
    assert [dict(once.items()), dict(once.items())] == [{"basis": "basic"}] * 2
    assert hidden.asked == 1


def test_a_view_that_stands_twice_is_read_once():
    hidden = _SecondAnswer()
    view = MappingProxyType(hidden)
    twice = settled({"first": view, "last": view}, object)
    assert [dict(twice["first"]), dict(twice["last"])] == [{"basis": "basic"}] * 2
    assert hidden.asked == 1


def test_a_list_that_stands_twice_is_read_once():
    rows = []

    class _Clearing(dict):
        """A mapping that empties the list it stands in when it is read."""

        def items(self):
            rows.clear()
            return [("basis", "mean")]

    rows += [MappingProxyType(_Clearing())]
    twice = settled({"first": rows, "last": rows}, object)
    assert twice["first"] is twice["last"]
    assert [dict(row) for row in twice["last"]] == [{"basis": "mean"}]


@pytest.mark.parametrize(
    "wrong", [{"basis": ["mean"]}, {"basis": 1}, {1: "mean"}, MappingProxyType({})]
)
def test_a_declared_dictionary_holds_its_declared_keys_and_members(wrong):
    assert settled({"basis": "mean"}, dict[str, str]) == {"basis": "mean"}
    with REFUSED:
        settled(wrong, dict[str, str])


def test_a_value_that_holds_itself_ends_in_a_refusal():
    document = {"name": "one"}
    document["again"] = [document]
    with REFUSED:
        settled(document, object)
    document["again"] = document
    with REFUSED:
        settled(document, object)


def test_a_cycle_is_named_before_the_depth_of_the_program_ends_it():
    document = {"name": "one"}
    document["again"] = document
    with REFUSED:
        _copied(document, {})


def test_a_document_that_stands_twice_is_no_cycle():
    shared = {"name": "one"}
    twice = {"first": shared, "rows": [shared, shared], "last": (shared, shared)}
    assert settled(twice, object) is twice


@pytest.mark.parametrize("field", ["value", "group", "chains", "chain"])
def test_each_field_holds_the_type_that_its_record_declares(field):
    wrong = replace(_match()[0], **{field: ["one"]})
    with REFUSED:
        settled(wrong, type(wrong))
    settled(_match()[0], type(wrong))


@pytest.mark.parametrize(
    ("value", "form"),
    [
        (True, int),
        (("one",), tuple[int, ...]),
        ((1,), tuple[int, int]),
        ((1, 2, 3), tuple[int, int]),
        ({1}, frozenset[int]),
        (frozenset({"one"}), frozenset[int]),
        (1, str | None),
    ],
)
def test_a_value_of_nearly_the_declared_type_is_refused(value, form):
    with REFUSED:
        settled(value, form)


def test_the_assembler_settles_the_tables_and_the_names_of_the_families():
    held = _complete_run()
    salary = held["further"].salary
    listed = replace(held["further"], salary=replace(salary, rows=list(salary.rows)))
    with REFUSED:
        fit_inputs(**{**held, "further": listed}, undeclared=FAMILIES)
    with REFUSED:
        fit_inputs(**held, undeclared=set(FAMILIES))


@pytest.mark.parametrize("form", [iter, list, _OnceInside, "view"])
@pytest.mark.parametrize("name", ["anchors", "checks"])
def test_a_selection_that_is_no_tuple_never_enters_the_assembler(form, name):
    held = _complete_run()["selection"]
    members = getattr(held, name)
    if form == "view":
        given = MappingProxyType(_OnceInside(members))
    else:
        given = form(members)
    with REFUSED:
        fit_inputs(**_run(**{name: given}), undeclared=FAMILIES)


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
@pytest.mark.parametrize("side", ["private", "both"])
def test_a_forbidden_subdivision_never_goes_with_the_values_left_out(identity, side):
    figure = _figure(*identity)
    finer = replace(figure, group="finer", origin="private_missing_detail")
    # Two sides of one fine group that no public anchor holds, or one of them.
    public = replace(finer, origin="public") if side == "both" else figure
    checks = (PrivateCheck(public, finer),)
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        fit_inputs(**_run(checks=checks), undeclared=FAMILIES)


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
def test_the_private_side_alone_can_be_a_forbidden_subdivision(identity):
    finer = _figure(*identity, group="finer", origin="private_missing_detail")
    checks = (PrivateCheck(_match()[0], finer),)
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        fit_inputs(**_run(checks=checks), undeclared=FAMILIES)


def _census(**changes):
    known = dict(class_label="", group="", activity="")
    return _figure("census", "est_census", "establishments", **{**known, **changes})


def test_a_figure_is_known_by_its_whole_identity():
    assert figure_families(_census()) == frozenset()
    assert figure_families(_size_figure()) == {"SIZE"}
    assert figure_families(_match()[0]) == {"MEANS"}
    for identity in NATIONALITY_FIGURES:
        assert figure_families(_figure(*identity)) == {"NATIONALITY"}


RELABELLED = {
    "a wage with the source of a size": lambda: _figure(
        "size", "sec_hr_size", "monthly_average_wage"
    ),
    "a total of an unknown consumer": lambda: replace(_census(), consumer="unlisted"),
    "a size under the census": lambda: replace(_size_figure(), consumer="census"),
    "a size with the source of the census": lambda: _figure(
        "census", "est_census", "establishments"
    ),
    "a census of one group": lambda: _census(group="invented_group"),
    "a census of one class": lambda: _census(class_label="invented_class"),
    "a census beside the chain of a size": lambda: replace(
        _census(), chain=_size_figure().chain
    ),
    "a census without a chain": lambda: replace(_census(), chain=None),
    "employees of a nationality as a size": lambda: replace(
        _figure(*NATIONALITY_FIGURES[1]), consumer="size"
    ),
    "a size as employees of a nationality": lambda: replace(
        _figure("size", "sec_hr_size", "employees"), consumer="nationality_share"
    ),
}


@pytest.mark.parametrize("name", RELABELLED)
def test_a_figure_under_another_name_counts_as_every_family(tmp_path, name):
    figure = RELABELLED[name]()
    assert figure_families(figure) == FAMILIES
    selection = Selection((figure,), (), "not_drawn")
    _door(tmp_path, _only(selection=selection), "FIT_SPEC_MISSING")


@pytest.mark.parametrize("family", ["SIZE", "MEANS"])
def test_a_check_is_left_out_by_either_of_its_sides(family):
    hidden = {"SIZE": _size_figure(), "MEANS": _match()[1]}[family]
    public, private = (
        lambda figure: replace(figure, origin="public"),
        lambda figure: replace(figure, origin="private_missing_detail"),
    )
    total = _census()
    checks = (
        PrivateCheck(public(total), private(hidden)),
        PrivateCheck(public(hidden), private(total)),
    )
    stays = PrivateCheck(public(total), private(total))
    held = _run(checks=(*checks, stays))
    whole = fit_inputs(**held).pay.selection
    rest = fit_inputs(**held, undeclared=frozenset({family})).pay.selection
    assert whole.checks == (*checks, stays)
    assert rest.checks == (stays,)


def _table(role, *columns, rows):
    decl = tuple(ColumnDecl(name, kind) for name, kind in columns)
    return FurtherTable(role, role + ".csv", "a" * 64, decl, rows, "2025-12", "all")


def _gender(status="drawn", weight="share"):
    whole = _complete_run()["further"]
    amounts = {"share": ("0.4", "0.6"), "whole": ("4", "6")}[weight]
    table = _table(
        "gender_mix",
        ("occ", "occupation_group"),
        ("act", "activity"),
        ("cat", "category"),
        ("weight", weight),
        rows=tuple(
            {"occ": "1", "act": "A", "cat": category, "weight": amount}
            for category, amount in zip(("mean", "other"), amounts, strict=True)
        ),
    )
    return replace(whole, gender=replace(whole.gender, status=status, table=table))


def _moved(name):
    """The nationality table empty in its place, and full in another one."""
    whole = _gender()
    full, empty = whole.nationality, replace(whole.nationality, rows=())
    assert full.rows
    if name == "salary":
        return replace(whole, nationality=empty, salary=full)
    if name == "gender":
        return replace(
            whole, nationality=empty, gender=replace(whole.gender, table=full)
        )
    if name == "gender renamed":
        renamed = replace(full, role="gender_mix")
        return replace(
            whole, nationality=empty, gender=replace(whole.gender, table=renamed)
        )
    renamed = replace(full, role="salary_spread")
    return replace(whole, nationality=empty, salary=renamed)


@pytest.mark.parametrize("name", ["salary", "gender", "renamed", "gender renamed"])
def test_a_table_in_the_place_of_another_is_refused_on_every_path(tmp_path, name):
    moved = _moved(name)
    with REFUSED:
        fit_inputs(further=moved, undeclared=FAMILIES)
    for path, inputs in (
        ("outer", fit.FitInputs(further=moved)),
        ("beside", _only(further=moved)),
    ):
        (tmp_path / path).mkdir()
        _door(tmp_path / path, inputs, "FIT_INPUT")


@pytest.mark.parametrize("weight", ["whole", "share"])
@pytest.mark.parametrize("period", [False, True])
def test_a_gender_table_of_counts_or_of_shares_enters_on_every_path(
    tmp_path, weight, period
):
    drawn = _gender(weight=weight)
    if period:
        table = drawn.gender.table
        dated = replace(
            table,
            columns=(*table.columns, ColumnDecl("when", "period")),
            rows=tuple({**row, "when": "2025-12"} for row in table.rows),
        )
        drawn = replace(drawn, gender=replace(drawn.gender, table=dated))
    given = fit_inputs(further=drawn, undeclared=FAMILIES).further
    assert given.gender == drawn.gender
    without = declared_further(drawn, FAMILIES)
    for path, inputs in (
        ("outer", fit.FitInputs(further=without)),
        ("beside", _only(further=without)),
    ):
        (tmp_path / path).mkdir()
        _fidelity(tmp_path / path, lambda _undeclared, inputs=inputs: inputs)


@pytest.mark.parametrize("kinds", [(), ("whole", "share"), ("share", "share")])
def test_a_gender_table_holds_one_weight(kinds):
    drawn = _gender()
    table = drawn.gender.table
    names = [f"weight_{number}" for number, _kind in enumerate(kinds)]
    other = replace(
        table,
        columns=(
            *table.columns[:3],
            *(ColumnDecl(name, kind) for name, kind in zip(names, kinds, strict=True)),
        ),
        rows=tuple(
            {
                **{k: v for k, v in row.items() if k != "weight"},
                **dict.fromkeys(names, "1"),
            }
            for row in table.rows
        ),
    )
    with REFUSED:
        further_families(replace(drawn, gender=replace(drawn.gender, table=other)))


def test_a_gender_table_holds_no_percentile():
    drawn = _gender()
    table = drawn.gender.table
    wider = replace(
        table,
        columns=(*table.columns, ColumnDecl("pct", "percentile")),
        rows=tuple({**row, "pct": "50"} for row in table.rows),
    )
    with REFUSED:
        further_families(replace(drawn, gender=replace(drawn.gender, table=wider)))


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
def test_an_altered_size_figure_opens_no_subdivision_on_the_direct_way(
    tmp_path, identity
):
    figure = _figure(*identity, group="other", origin="public")
    check = PrivateCheck(figure, replace(figure, origin="private_missing_detail"))
    altered = replace(
        _size_figure(), group="other", origin="public", measure="nationality_share"
    )
    inputs = _only(selection=Selection((altered,), (), "not_drawn", checks=(check,)))
    _door(tmp_path, inputs, "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION", *_complete())


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES[2:])
def test_a_private_figure_called_public_opens_no_subdivision_on_the_direct_way(
    tmp_path, identity
):
    """The figure keeps its private source and chain; its origin alone is changed."""
    private = _figure(*identity, group="other", origin="private_missing_detail")
    called = replace(private, origin="public")
    assert called.source_id == called.chain.source_id == "nationality_mix"
    selection = Selection(
        (called,), (), "not_drawn", checks=(PrivateCheck(called, private),)
    )
    code = "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"
    _door(tmp_path, _only(selection=selection), code, *_complete())


def _finer(identity):
    figure = _figure(*identity, group="qatari", origin="public")
    return figure, replace(figure, group="finer", origin="private_missing_detail")


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
@pytest.mark.parametrize("place", ["pay", "size", "match"])
def test_a_forbidden_subdivision_handed_in_directly_is_refused(
    tmp_path, identity, place
):
    public, finer = _finer(identity)
    checks = Selection((), (), "not_drawn", checks=(PrivateCheck(public, finer),))
    if place == "pay":
        inputs = _only(selection=checks)
    elif place == "size":
        inputs = fit.FitInputs(public_size=replace(_size_evidence(), selection=checks))
    else:
        inputs = fit.FitInputs(
            matches=((public, finer, "NATIONALITY", fit.SourcePolicy()),)
        )
    _door(tmp_path, inputs, "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION", *_complete())


@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
def test_only_a_public_figure_of_a_nationality_makes_its_group_public(identity):
    """An invented group beside the two groups that are always public."""
    figure = _figure(*identity, group="other", origin="public")
    pair = (figure, replace(figure, origin="private_missing_detail"))
    size = replace(_size_figure(), group="other", origin="public")
    assert finer_nationality([pair], [])
    assert finer_nationality([pair], [pair[1]])
    assert finer_nationality([pair], [size])
    source, measure = size.chain.source_id, identity[2]
    assert source == size.source_id != identity[1]
    # One altered word of a size figure makes it no figure of a nationality.
    assert finer_nationality([pair], [replace(size, measure=measure)])
    assert finer_nationality([pair], [replace(size, consumer=identity[0])])
    basic = tuple(replace(side, group="qatari") for side in pair)
    assert not finer_nationality([basic], [figure])


@pytest.mark.parametrize("origin", ["public", "private_missing_detail"])
@pytest.mark.parametrize("identity", NATIONALITY_FIGURES)
def test_of_all_figures_of_a_nationality_two_open_their_group(identity, origin):
    anchor = _figure(*identity, group="other", origin=origin)
    opens = origin == "public" and identity[1] == "comp_nat_act"
    for asked in NATIONALITY_FIGURES:
        figure = _figure(*asked, group="other", origin="public")
        pair = (figure, replace(figure, origin="private_missing_detail"))
        assert finer_nationality([pair], [anchor]) is not opens


class _BadOnce(_SecondAnswer):
    """A mapping whose first answer alone holds a cell that is no text."""

    def items(self):
        self.asked += 1
        return [("basis", ["mean"] if self.asked == 1 else "mean")]


def test_the_copy_is_checked_and_not_the_value_that_was_handed_in():
    table = _complete_run()["further"].salary
    given = replace(table, rows=(MappingProxyType(_BadOnce()),))
    with REFUSED:
        settled(given, FurtherTable)


def _salary(change):
    whole = _complete_run()["further"]
    return replace(whole, salary=change(whole.salary))


def test_a_cell_that_is_no_text_is_refused():
    def listed(table):
        return replace(
            table, rows=tuple({**row, "basis": [row["basis"]]} for row in table.rows)
        )

    with REFUSED:
        fit_inputs(further=_salary(listed), undeclared=FAMILIES)


MALFORMED = {
    "the name of another table": lambda t: replace(t, role="nationality_mix"),
    "no measure column": lambda t: replace(
        t,
        columns=tuple(c for c in t.columns if c.kind != "measure"),
        rows=tuple({k: v for k, v in r.items() if k != "basis"} for r in t.rows),
    ),
    "two measure columns": lambda t: replace(
        t,
        columns=(*t.columns, ColumnDecl("second", "measure")),
        rows=tuple({**r, "second": "net"} for r in t.rows),
    ),
    "one column twice": lambda t: replace(t, columns=(*t.columns, t.columns[0])),
    "a cell without a column": lambda t: replace(
        t, rows=tuple({**r, "undeclared": "mean"} for r in t.rows)
    ),
    "a category column": lambda t: replace(
        t,
        columns=(*t.columns, ColumnDecl("grp", "category")),
        rows=tuple({**r, "grp": "one"} for r in t.rows),
    ),
}


@pytest.mark.parametrize("name", MALFORMED)
def test_a_salary_table_of_another_shape_is_refused(name):
    with REFUSED:
        further_families(_salary(MALFORMED[name]))


def test_only_the_column_of_the_measure_says_that_a_row_is_a_mean():
    def named_mean(table):
        rows = [{**row, "size": "mean"} for row in table.rows]
        assert {row["basis"] for row in rows} == {"basic", "net", "mean"}
        return replace(table, rows=tuple(rows))

    whole = _salary(named_mean)
    assert further_families(whole) == {"NATIONALITY", "MEANS"}
    rest = declared_further(whole, frozenset({"MEANS"}))
    kept = tuple(row for row in whole.salary.rows if row["basis"] != "mean")
    assert rest.salary.rows == kept != ()
    assert further_families(rest) == {"NATIONALITY"}


def test_a_category_named_mean_is_no_pay():
    drawn = _gender()
    assert further_families(declared_further(drawn, FAMILIES)) == frozenset()


def test_a_drawn_gender_table_stays_when_the_three_families_are_left_out():
    drawn = _gender()
    assert declared_further(drawn, FAMILIES).gender == drawn.gender


def test_the_views_of_the_stock_arrive_as_copies_of_their_own():
    evidence = _pay_run(*FAMILIES).pay
    held = settled(evidence, fit.PayEvidence)
    assert held == evidence
    assert {type(row) for row in held.stock.stock} == {MappingProxyType}
    assert all(
        new is not old
        for new, old in zip(held.stock.stock, evidence.stock.stock, strict=True)
    )
