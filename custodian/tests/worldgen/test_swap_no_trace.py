"""S4-T14 to S4-T16. Failures at the disk boundary of invented swaps."""

import hashlib
import os
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import employment_swap_fixture as employment
import pytest
import residence_swap_fixture as residence
import wage_swap_fixture as wage
from custodian.tests.worldgen.test_pay_register_keys import _said
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.linkage import publish
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.worldgen.adapters import (
    employment_swap,
    residence_swap,
    staged_output,
    wage_swap,
)
from eii_custodian.worldgen.adapters.residence_swap import SwapRefusal

from .test_residence_address_bytes import ADDRESSES, _needles

SWAPS = {
    "residence": (residence.base_request, residence_swap.inject_residence_swap),
    "wage": (wage.base_request, wage_swap.inject_wage_swap),
    "employment": (employment.base_request, employment_swap.inject_employment_swap),
}
# SHA-256 over sorted relative names, a NUL and each file's binary SHA-256.
ACCEPTED = {
    "employment": "7238d71c100e3d6cb44161e7f40ca533f11a90eb05577a7a93e00b127a0b093f",
    "residence": "3c7bc05620d9f832f1f794eaf94556eb516b9e5fa1f98e6c43dc283bb8eb2b9c",
    "wage": "b3157c16f3b21859598fb687b2198f0cf83a177a1739ef4473f86dd6f2ab1089",
}
TABLES = {
    "residence": ("residence",),
    "employment": ("employment_spell",),
    "wage": ("salary_file", "salary_record"),
}
MANIFEST = "swap/adapter_manifest.json"
ADDRESS = ADDRESSES[0]


@contextmanager
def observed_feed(adapter):
    """Keep the real checker's report and its inputs in memory before cleanup."""
    seen = SimpleNamespace()
    check = adapter.check_feed

    def observe(bundle, *args):
        seen.files = employment.tree_bytes(bundle)
        if adapter is employment_swap:
            seen.rows = employment.read_rows(bundle / "employment_spell.csv")
        seen.report = check(bundle, *args)
        return seen.report

    with patch.object(adapter, "check_feed", observe):
        yield seen


def _tree(root: Path):
    """Include empty directories, hidden names and replacements with equal bytes."""
    return employment.tree_bytes(root), {
        path.relative_to(root): path.lstat().st_ino for path in root.rglob("*")
    }


def _paths(name: str) -> list[str]:
    return [
        *(f"swap/bundle/{table}.csv" for table in TABLES[name]),
        "swap/bundle/coverage.json",
        "swap/bundle/feed_manifest.json",
        *(f"link/{filename}" for filename in publish.OUTPUT_NAMES),
        MANIFEST,
    ]


@contextmanager
def _closed(kind, reason):
    with pytest.raises(Exception, match=f"^{reason}$") as caught:
        yield caught
    assert type(caught.value) is kind
    assert caught.value.args == (reason,)


def _no_address(error: BaseException) -> None:
    message = (_said(error) + repr(vars(error))).encode()
    assert not any(piece in message for piece in _needles(ADDRESS))


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "00",
        "01",
        "+1",
        "-1",
        "-0",
        " 1",
        "1 ",
        "1\n",
        "\u0661",
        "1\u0661",
        "",
        "1.0",
        str(2**63),
        pytest.param("9" * 5000, id="huge"),
        None,
        42,
        True,
    ],
)
def test_t2_cell_form_before_any_write(tmp_path: Path, value) -> None:
    request = residence.base_request(tmp_path)
    row = replace(request.raw_rows[0], region=value)
    before = _tree(tmp_path)
    with patch.object(os, "mkdir", wraps=os.mkdir) as mkdir:
        with _closed(SwapRefusal, "CELL_FORM") as caught:
            residence_swap.inject_residence_swap(replace(request, raw_rows=(row,)))
    assert caught.value.rule_ids == ()
    assert caught.value.__cause__ is caught.value.__context__ is None
    mkdir.assert_not_called()
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("value", ["1", "99", str(2**63 - 1)])
def test_t2_unknown_cell_reaches_catalogue(tmp_path: Path, value: str) -> None:
    request = residence.base_request(tmp_path)
    row = replace(request.raw_rows[0], region=value)
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "FEED_REFUSED") as caught:
        residence_swap.inject_residence_swap(replace(request, raw_rows=(row,)))
    assert "DAT-51" in caught.value.rule_ids
    assert _tree(tmp_path) == before


@given(st.integers(1, 2**63 - 1), st.sampled_from(["0", "+", " ", "\t", "٢"]))
def test_t2_only_plain_spelling_passes_screen(number: int, prefix: str) -> None:
    plain = residence.raw_row(region=str(number))
    housing = residence_swap.HOUSING_BY_PROPERTY[plain.property_type]
    assert residence_swap._compose(plain, housing)["residence_cell"] == str(number)
    disguised = replace(plain, region=prefix + str(number))
    with _closed(SwapRefusal, "CELL_FORM"):
        residence_swap._compose(disguised, housing)


def test_t3_second_date_refused_in_private_bundle(tmp_path: Path) -> None:
    request = residence.base_request(tmp_path)
    before = _tree(tmp_path)
    rows = (*request.raw_rows, residence.raw_row(as_of_date=ADDRESS))
    with observed_feed(residence_swap) as seen:
        with _closed(SwapRefusal, "FEED_REFUSED") as caught:
            residence_swap.inject_residence_swap(replace(request, raw_rows=rows))
    assert b"InventedArch" in seen.files["residence.csv"]
    assert "DAT-08" in caught.value.rule_ids
    _no_address(caught.value)
    assert _tree(tmp_path) == before


def _refusal(request, step):
    if step == "link":
        companions = dict(request.bundles)
        del companions["business_register.v1"]
        return replace(request, bundles=companions), LinkageRefusal, "MISSING_BUNDLE"
    if step == "gender":
        invalid = replace(request.dependencies, gender_status="invented_state")
        return (
            replace(request, dependencies=invalid),
            ValueError,
            "GENDER_STATE_INVALID",
        )
    if step == "coverage":
        changed = wage.change_row(
            request, "salary_records", person_id=residence.other_person()
        )
        return changed, SwapRefusal, "LINKAGE_COVERAGE"
    if isinstance(request, residence.SwapRequest):
        changed = replace(request, raw_rows=(residence.raw_row(region="99"),))
    elif isinstance(request, wage.WageSwapRequest):
        changed = wage.change_row(request, "salary_files", record_count="2")
    else:
        changed = employment.change_row(request, employer_sector="public")
    return changed, SwapRefusal, "FEED_REFUSED"


@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize(
    "name,step",
    [
        *((name, step) for name in SWAPS for step in ("check", "link")),
        ("wage", "coverage"),
        ("employment", "gender"),
    ],
)
def test_t4_t5_refused_stage(tmp_path: Path, name, step, previous) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    if previous:
        inject(request)
    before = _tree(tmp_path)
    changed, kind, reason = _refusal(request, step)
    with _closed(kind, reason):
        inject(changed)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize(
    "name,filename",
    [(name, Path(path).name) for name in SWAPS for path in _paths(name)],
)
def test_t4_t5_partial_write(tmp_path: Path, name, filename, previous) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    if previous:
        inject(request)
    before = _tree(tmp_path)
    opened = Path.open
    failed = []

    def break_write(path, mode="r", *args, **kwargs):
        if (
            path.name.removeprefix(".").removesuffix(".staging") == filename
            and "w" in mode
        ):
            with opened(path, "wb") as handle:
                handle.write(ADDRESS.encode())
            failed.append(path)
            raise OSError(str(path), ADDRESS)
        return opened(path, mode, *args, **kwargs)

    kept = publish._open_kept

    def break_kept(made):
        """The three files of the join are written through the handle that made them."""
        if made.path.name == f".{filename}.staging":
            os.write(made.keeper, ADDRESS.encode())
            failed.append(made.path)
            raise OSError(str(made.path), ADDRESS)
        return kept(made)

    with (
        patch.object(Path, "open", break_write),
        patch.object(publish, "_open_kept", break_kept),
    ):
        with _closed(LinkageRefusal, "IO_FAILURE") as caught:
            inject(request)
    assert len(failed) == 1
    _no_address(caught.value)
    assert str(tmp_path) not in _said(caught.value)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize(
    "name,target", [(name, path) for name in SWAPS for path in _paths(name)]
)
def test_t4_t5_each_placement(tmp_path: Path, name, target, previous) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    if previous:
        inject(request)
    before = _tree(tmp_path)
    place = publish.place_staged
    attempts = []

    def fail_one(source, destination):
        if destination.parent in (
            request.output_dir,
            request.output_dir / "bundle",
            request.link_output,
        ):
            attempts.append(destination)
            if destination == tmp_path / target:
                raise OSError(ADDRESS)
        place(source, destination)

    first = tmp_path / _paths(name)[0]
    # With an old output the first occupied name must stop all later placements.
    collision = previous and tmp_path / target != first
    reason = "OUTPUT_NOT_EMPTY" if collision else "IO_FAILURE"
    with patch.object(publish, "place_staged", fail_one):
        with _closed(LinkageRefusal, reason) as caught:
            inject(replace(request, seed="another-invented-seed"))
    assert attempts and attempts[-1] == (first if collision else tmp_path / target)
    _no_address(caught.value)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("name", SWAPS)
@pytest.mark.parametrize("after", [False, True])
def test_t4_interrupt_at_last_link(tmp_path: Path, name, after) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    before = _tree(tmp_path)
    place = publish.place_staged

    def interrupt(source, destination):
        if destination != tmp_path / MANIFEST or after:
            place(source, destination)
        if destination == tmp_path / MANIFEST:
            raise KeyboardInterrupt("placing")

    with patch.object(publish, "place_staged", interrupt):
        with pytest.raises(KeyboardInterrupt, match=r"^placing$"):
            inject(request)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("where", ["swap", "link", "private", "bundle"])
def test_t4_directory_write_failure(tmp_path: Path, where: str) -> None:
    request = residence.base_request(tmp_path)
    before = _tree(tmp_path)
    mkdir = os.mkdir

    def fail(path, *args, **kwargs):
        target = Path(path)
        if (
            target == tmp_path / where
            or (where == "private" and target.parent == request.link_output)
            or (where == "bundle" and target == request.output_dir / "bundle")
        ):
            raise OSError(str(path), ADDRESS)
        mkdir(path, *args, **kwargs)

    with patch.object(os, "mkdir", fail):
        with _closed(LinkageRefusal, "IO_FAILURE") as caught:
            residence_swap.inject_residence_swap(request)
    _no_address(caught.value)
    assert str(tmp_path) not in _said(caught.value)
    assert _tree(tmp_path) == before


def test_t4_staging_failure_with_nested_parents(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "out"
    links = tmp_path / "elsewhere" / "links"
    before = _tree(tmp_path)

    def stop(folder, linked):
        for scratch, target in ((folder, output), (linked, links)):
            assert scratch.stat().st_mode & 0o777 == 0o700
            assert scratch.stat().st_dev == target.stat().st_dev
        raise KeyboardInterrupt("staging")

    with pytest.raises(KeyboardInterrupt, match=r"^staging$"):
        staged_output.staged_output(output, links, "residence.v1", stop)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("name", SWAPS)
@pytest.mark.parametrize("different", [False, True])
def test_t5_second_good_call(tmp_path: Path, name, different) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    inject(request)
    before = _tree(tmp_path)
    if different:
        request = replace(request, seed="another-invented-seed")
    with _closed(LinkageRefusal, "OUTPUT_NOT_EMPTY"):
        inject(request)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("name", SWAPS)
@pytest.mark.parametrize("entry", ["swap", "swap/bundle", "link", "link/other"])
def test_t5_occupied_directory(tmp_path: Path, name, entry) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    path = tmp_path / entry
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"earlier")
    before = _tree(tmp_path)
    with _closed(LinkageRefusal, "OUTPUT_NOT_EMPTY"):
        inject(request)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("name", SWAPS)
@pytest.mark.parametrize("replace_earlier", [False, True])
def test_t6_late_arrival(tmp_path: Path, name, replace_earlier) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    request.link_output.mkdir()
    before = _tree(tmp_path)
    place = publish.place_staged
    other = tmp_path / (_paths(name)[0] if replace_earlier else MANIFEST)

    def arrive(source, destination):
        if destination == tmp_path / MANIFEST:
            if replace_earlier:
                other.unlink()
            other.write_bytes(b"somebody else")
            if replace_earlier:
                raise OSError(ADDRESS)
        place(source, destination)

    reason = "IO_FAILURE" if replace_earlier else "OUTPUT_NOT_EMPTY"
    with patch.object(publish, "place_staged", arrive):
        with _closed(LinkageRefusal, reason):
            inject(request)
    assert other.is_file() and other.read_bytes() == b"somebody else"
    other.unlink()
    if replace_earlier:
        other.parent.rmdir()
    request.output_dir.rmdir()
    assert _tree(tmp_path) == before


def test_t6_another_writer_linked_the_same_source(tmp_path: Path) -> None:
    """Even an identical inode at an occupied name belongs to the winner."""
    request = residence.base_request(tmp_path)
    before = _tree(tmp_path)
    place = publish.place_staged
    other = tmp_path / MANIFEST
    received = []

    def arrive(source, destination):
        if destination == other:
            os.link(source, other)
            received.append(other.read_bytes())
        place(source, destination)

    with patch.object(publish, "place_staged", arrive):
        with _closed(LinkageRefusal, "OUTPUT_NOT_EMPTY"):
            residence_swap.inject_residence_swap(request)
    assert other.is_file() and [other.read_bytes()] == received
    other.unlink()
    request.output_dir.rmdir()
    assert _tree(tmp_path) == before


def test_t7_failed_removal_is_closed(tmp_path: Path) -> None:
    request = residence.base_request(tmp_path)
    place = publish.place_staged
    unlink = Path.unlink
    stuck = tmp_path / _paths("residence")[0]
    attempted = []

    def interrupt(source, destination):
        if destination == tmp_path / MANIFEST:
            raise LinkageRefusal("OUTPUT_NOT_EMPTY")
        place(source, destination)

    def refuse_one(path, *args, **kwargs):
        if path == stuck:
            attempted.append(path)
            raise PermissionError(str(path), ADDRESS)
        unlink(path, *args, **kwargs)

    with (
        patch.object(publish, "place_staged", interrupt),
        patch.object(Path, "unlink", refuse_one),
    ):
        with _closed(LinkageRefusal, "IO_FAILURE") as caught:
            residence_swap.inject_residence_swap(request)
    assert attempted == [stuck]
    assert _said(caught.value) == "IO_FAILURE\nLinkageRefusal('IO_FAILURE')"
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert list(employment.tree_bytes(request.output_dir)) == ["bundle/residence.csv"]
    assert not request.link_output.exists()


def _fields():
    for adapter, tables in (
        (employment_swap, TABLES["employment"]),
        (wage_swap, TABLES["wage"]),
    ):
        for table in tables:
            for field in header_names(load_schema(adapter.CONTRACT, table)):
                yield table, field


@pytest.mark.parametrize("table,field", tuple(_fields()))
def test_t8_each_text_field(tmp_path: Path, table: str, field: str) -> None:
    if table == "employment_spell":
        request = employment.change_row(
            employment.base_request(tmp_path), **{field: ADDRESS}
        )
        inject = employment_swap.inject_employment_swap
    else:
        request = wage.change_row(
            wage.base_request(tmp_path), table + "s", **{field: ADDRESS}
        )
        inject = wage_swap.inject_wage_swap
    before = _tree(tmp_path)
    if field in {"sif_version", "occupation_text"}:
        rows = employment.read_rows(inject(request).bundle / f"{table}.csv")
        assert ADDRESS in [row[field] for row in rows]
        return
    with _closed(SwapRefusal, "FEED_REFUSED") as caught:
        inject(request)
    if field in {"total_salaries", "net_salary", "basic_salary", "deductions"}:
        # The common check now returns a report that names DAT-08 for the cell.
        assert "DAT-08" in caught.value.rule_ids
    else:
        first = {
            "person_id": "DAT-12",
            "establishment_id": "DAT-12",
            "employer_establishment_id": "DAT-12",
            "file_id": "DAT-12",
            "gender": "DAT-170",
            "nationality_group": "DAT-169",
        }.get(field, "DAT-08")
        assert caught.value.rule_ids[0] == first
    _no_address(caught.value)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("name", SWAPS)
@pytest.mark.parametrize("existing", [False, True])
def test_t9_accepted_bytes_and_order(tmp_path: Path, name: str, existing: bool) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    if existing:
        (request.output_dir / "bundle").mkdir(parents=True)
        request.link_output.mkdir()
    place = publish.place_staged
    placed = []

    def record(source, destination):
        if destination.relative_to(tmp_path).as_posix() in _paths(name):
            private = (
                source.parent.parent
                if source.parent.name == "bundle"
                else source.parent
            )
            assert private.stat().st_mode & 0o777 == 0o700
            assert private.stat().st_dev == destination.parent.stat().st_dev
            placed.append(destination.relative_to(tmp_path).as_posix())
        place(source, destination)

    with patch.object(publish, "place_staged", record):
        result = inject(request)
    assert result.bundle == request.output_dir / "bundle"
    assert result.adapter_manifest == tmp_path / MANIFEST
    assert result.link_output == request.link_output
    files = employment.run_bytes(result)
    stream = b"".join(
        path.encode() + b"\0" + hashlib.sha256(data).digest()
        for path, data in sorted(files.items())
    )
    assert hashlib.sha256(stream).hexdigest() == ACCEPTED[name]
    assert placed == _paths(name)
    assert set(files) == set(placed)
    assert {
        p.relative_to(tmp_path).as_posix()
        for p in tmp_path.rglob("*")
        if p.is_dir() and p.parts[len(tmp_path.parts)] in {"link", "swap"}
    } == {"link", "swap", "swap/bundle"}
