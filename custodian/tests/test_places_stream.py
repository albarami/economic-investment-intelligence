"""P/R/C: invented-file oracle for the additive validate-first reader."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.fixtures.places.invented import place_row, write_places
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.places import PlacesError, read

BOX = (51.0, 25.0, 52.0, 26.0)


def stream(*args, **kwargs):
    if hasattr(read, "stream_place_file"):
        return read.stream_place_file(*args, **kwargs)
    project = kwargs.pop("project", lambda row: row)
    return (project(row) for row in read.iter_place_file(*args, **kwargs))


@pytest.mark.parametrize("size", [0, 3, 4097])
def test_p_rows_and_projection(tmp_path, size):
    path = tmp_path / "syn.parquet"
    write_places(
        path,
        [
            place_row(place_id=f"SYN-{i}", lon=10 if i % 2 else 51.5)
            for i in range(size)
        ],
    )
    expected = tuple(read.iter_place_file(path, "ar"))
    assert tuple(stream(path, "ar")) == expected
    assert tuple(stream(path, "ar", project=lambda row: (row.lon, row.lat))) == tuple(
        (row.lon, row.lat) for row in expected
    )


@pytest.mark.parametrize(
    "fault", ["first", "late", "missing", "schema", "swap", "priority", "tag"]
)
def test_r_refusal_before_exposure(tmp_path, fault):
    path = tmp_path / "syn.parquet"
    rows = [
        place_row(place_id=f"SYN-{i}") for i in range(2050 if fault == "late" else 2)
    ]
    if fault in {"first", "late", "priority"}:
        rows[-1 if fault == "late" else 0]["id"] = ""
    if fault in {"swap", "priority"}:
        rows[-1] = place_row(lon=25.3, lat=51.5)
    if fault == "swap":
        rows[0] = place_row(lon=25.3, lat=51.5)
    write_places(
        path,
        rows,
        drop=("confidence",) if fault == "missing" else (),
        schema_version="syn-wrong" if fault == "schema" else "2.0.0",
    )
    args = (path, "" if fault == "tag" else "ar", BOX)
    with pytest.raises(PlacesError) as expected:
        tuple(read.iter_place_file(*args))
    seen = []
    with pytest.raises(type(expected.value)) as actual:
        for row in stream(*args):
            seen.append(row)
    assert actual.value.args == expected.value.args
    assert seen == []


@pytest.mark.parametrize("change", ["value", "count", "order"])
def test_c_changed_between_passes(monkeypatch, change):
    assert hasattr(read, "stream_place_file"), (
        "validate-first streaming reader is required"
    )
    rows = [place_row(place_id="SYN-A"), place_row(place_id="SYN-B")]
    raw = [tuple(row[key] for key in read._PLACE_COLUMNS) for row in rows]
    changed = list(raw)
    if change == "value":
        changed[0] = ("SYN-CHANGED", *raw[0][1:])
    elif change == "count":
        changed.pop()
    else:
        changed.reverse()
    calls = 0

    def source(_path, _names):
        nonlocal calls
        calls += 1
        yield from raw if calls == 1 else changed

    monkeypatch.setattr(read, "_source_rows", source)
    with pytest.raises(PlacesError, match=r"^changed_between_passes$"):
        tuple(stream(Path("syn-unused"), "ar"))
    assert calls == 2


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.text(alphabet="SYN abc", max_size=12),
            st.sampled_from([None, -0.1, 0.8, 1.1]),
        ),
        max_size=12,
    )
)
def test_p_generated_oracle(plan):
    """Coverage-only: projected and full readers preserve every decoded field."""
    from unittest.mock import patch

    raw = [
        tuple(
            place_row(
                place_id=f"SYN-{i}",
                names={"primary": name, "common": {"ar": "تجريبي"}},
                confidence=confidence,
            )[key]
            for key in read._PLACE_COLUMNS
        )
        for i, (name, confidence) in enumerate(plan)
    ]
    with patch.object(read, "_source_rows", side_effect=lambda *_: iter(raw)):
        expected = tuple(read.iter_place_file(Path("syn-unused"), "ar"))
        assert tuple(stream(Path("syn-unused"), "ar")) == expected
        assert tuple(
            stream(Path("syn-unused"), "ar", project=lambda row: replace(row, wkb=b""))
        ) == tuple(replace(row, wkb=b"") for row in expected)


def test_r2_duplicate_parity(tmp_path):
    path = tmp_path / "syn.parquet"
    write_places(path, [place_row(place_id=key) for key in ("SYN-A", "SYN-A", "SYN-B")])
    expected = tuple(read.iter_place_file(path, "ar"))
    assert tuple(stream(path, "ar")) == expected
    assert [row.place_id for row in expected] == ["SYN-A", "SYN-A", "SYN-B"]


@pytest.mark.parametrize("fault", ["schema", "missing", "file", "midstream", "decode"])
def test_r2_second_pass_failure(tmp_path, monkeypatch, fault):
    import duckdb

    path = tmp_path / "syn.parquet"
    rows = [place_row(place_id="SYN-A"), place_row(place_id="SYN-B")]
    write_places(path, rows)
    source = read._source_rows
    calls = 0
    original = []
    seen = []
    sentinel = RuntimeError("SYN interrupted source")

    def changing(path, names):
        nonlocal calls
        calls += 1
        try:
            if calls == 2:
                if fault == "file":
                    path.write_bytes(b"SYN not parquet")
                elif fault != "midstream":
                    write_places(
                        path,
                        [place_row(place_id="" if fault == "decode" else "SYN-A")],
                        schema_version="syn-wrong" if fault == "schema" else "2.0.0",
                        drop=("confidence",) if fault == "missing" else (),
                    )
            for raw in source(path, names):
                yield raw
                if calls == 2 and fault == "midstream":
                    raise sentinel
        except Exception as exc:
            original.append(exc)
            raise

    monkeypatch.setattr(read, "_source_rows", changing)
    with pytest.raises(Exception) as actual:
        for row in stream(path, "ar"):
            seen.append(row)
    assert type(actual.value) is PlacesError
    assert actual.value.args == ("changed_between_passes",)
    cause = actual.value.__cause__
    assert isinstance(
        cause,
        duckdb.Error
        if fault == "file"
        else RuntimeError
        if fault == "midstream"
        else PlacesError,
    )
    if fault != "decode":
        assert cause is original[-1]
    else:
        assert cause.args == ("place_id",)
    assert calls == 2
    assert len(seen) == (1 if fault == "midstream" else 0)


@pytest.mark.parametrize("mode", ["project", "consumer"])
def test_r2_caller_exception_propagates(tmp_path, mode):
    path = tmp_path / "syn.parquet"
    write_places(path, [place_row()])
    sentinel = RuntimeError("SYN caller exception")

    def project(row):
        raise sentinel

    iterator = stream(path, "ar", project=project if mode == "project" else None)
    with pytest.raises(RuntimeError) as actual:
        if mode == "consumer":
            next(iterator)
            iterator.throw(sentinel)
        else:
            next(iterator)
    assert actual.value is sentinel
