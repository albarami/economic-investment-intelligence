"""Invented scale, record parity and writer bounds; no public cache reads."""

import gc
import json
import os
import resource
import subprocess
import sys
import time
import tracemalloc
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
from custodian.tests.test_population_grid import spec
from custodian.tests.test_population_parity import _raster
from custodian.tests.test_population_parity import read_population as reference

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_io import (
    HeldRecord,
    record_encoder,
    write_record,
)
from eii_custodian.publicdata.grids import population as population_module
from eii_custodian.publicdata.grids.population import read_population


def _base_io(directory):
    return _base_module(directory, "assembly_io")


def _digest(value):
    digest = sha256()
    for chunk in record_encoder().iterencode(value):
        digest.update(chunk.encode("utf-8"))
    return digest.hexdigest()


@pytest.mark.parametrize("side", [1, 8, 32])
def test_record_parity_and_held(tmp_path, side):
    path = _raster(
        tmp_path / "qat_f_25_2025_SYN.tif", np.full((side, side), -0.0, dtype="float32")
    )
    expected = {
        "tables": {"pub_pop_agesex_grid": reference(tmp_path, path, spec())},
        "label": "SYN-العربية",
    }
    actual = {
        "tables": {"pub_pop_agesex_grid": read_population(tmp_path, path, spec())},
        "label": "SYN-العربية",
    }
    body = (record_encoder().encode(expected) + "\n").encode("utf-8")
    digest = write_record(tmp_path, "record.json", actual)["record.json"]
    assert (tmp_path / "record.json").read_bytes() == body
    assert digest == sha256(body).hexdigest()
    held = HeldRecord.capture(actual, digest)
    assert held.verify() == held.data
    changed = reference(tmp_path, path, spec())
    changed[0]["people"] = 1
    held.data["tables"]["pub_pop_agesex_grid"] = changed
    with pytest.raises(AssemblyError, match="assembly_draw_held_rows_changed"):
        held.verify()


def test_writer_reread_corruption(tmp_path, monkeypatch):
    import eii_custodian.publicdata.assembly_io as module

    original = module.file_hash

    def corrupt(path):
        path.write_bytes(b"corrupted")
        return original(path)

    monkeypatch.setattr(module, "file_hash", corrupt)
    with pytest.raises(AssemblyError, match="assembly_output_invalid"):
        write_record(tmp_path, "record.json", {"tables": {"SYN": [{"value": "SYN"}]}})
    assert not (tmp_path / "record.json").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == []


@pytest.mark.parametrize("mask", [0o022, 0o077])
def test_writer_file_mode_matches_base(tmp_path, mask):
    base_io = _base_io(tmp_path)
    previous = os.umask(mask)
    try:
        base_io.write_record(tmp_path, "base.json", {"tables": {"SYN": []}})
        write_record(tmp_path, "candidate.json", {"tables": {"SYN": []}})
    finally:
        os.umask(previous)
    assert (tmp_path / "candidate.json").stat().st_mode & 0o777 == (
        tmp_path / "base.json"
    ).stat().st_mode & 0o777


@pytest.mark.parametrize("prior", [0o640, 0o604])
@pytest.mark.parametrize("mask", [0o022, 0o077])
def test_writer_existing_mode_matches_base(tmp_path, prior, mask):
    """The original case (0o640 under 0o022) and the rv5b F1 matrix."""
    base = tmp_path / "base.json"
    candidate = tmp_path / "candidate.json"
    base.write_bytes(b"prior")
    candidate.write_bytes(b"prior")
    base.chmod(prior)
    candidate.chmod(prior)
    base_io = _base_io(tmp_path)
    previous = os.umask(mask)
    try:
        base_io.write_record(tmp_path, "base.json", {"tables": {"SYN": []}})
        write_record(tmp_path, "candidate.json", {"tables": {"SYN": []}})
    finally:
        os.umask(previous)
    base_mode = (tmp_path / "base.json").stat().st_mode & 0o777
    candidate_mode = (tmp_path / "candidate.json").stat().st_mode & 0o777
    assert base_mode == prior, f"{oct(base_mode)} against {oct(prior)}"
    assert candidate_mode == prior, f"{oct(candidate_mode)} against {oct(prior)}"
    assert candidate_mode == base_mode


def test_writer_leaves_umask_unchanged(tmp_path):
    previous = os.umask(0o027)
    try:
        write_record(tmp_path, "record.json", {"tables": {"SYN": []}})
        observed = os.umask(0o027)
        assert observed == 0o027
    finally:
        os.umask(previous)


def _writer_peak(tmp_path, count, base=False):
    value = {"tables": {"SYN": [{"text": "SYN-" + "x" * 96}] * count}}
    base_io = _base_io(tmp_path)
    gc.collect()
    tracemalloc.start()
    if base:
        base_io.write_record(tmp_path, "base.json", value)
    else:
        write_record(tmp_path, "stream.json", value)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def test_writer_extra_peak_bound(tmp_path):
    # Inputs are held before tracing. Eight times as many rows may add at most
    # 256 KiB of writer workspace; encode() must exceed that planted budget.
    small, large = 1024, 8192
    bound = 256 * 1024
    old_small, old_large = (_writer_peak(tmp_path, n, True) for n in (small, large))
    new_small, new_large = (_writer_peak(tmp_path, n) for n in (small, large))
    print(
        json.dumps(
            dict(
                old_small=old_small,
                old_large=old_large,
                new_small=new_small,
                new_large=new_large,
                bound=bound,
            )
        )
    )
    assert old_large - old_small > bound
    assert new_large - new_small < bound


def _measure(directory, option):
    rows = []
    parts = []
    base_io = _base_io(directory)
    if option == "C":
        base_io.record_encoder = record_encoder
    started = time.perf_counter()
    gc.collect()
    tracemalloc.start()
    for name, reviewed_spec in _files():
        path = directory / name
        file_rows = (reference if option == "A" else read_population)(
            directory, path, reviewed_spec
        )
        if isinstance(file_rows, list):
            rows.extend(file_rows)
        else:
            parts.append(file_rows)
    if parts:
        rows = population_module.PopulationTable(parts)
    retained, ingestion_peak = tracemalloc.get_traced_memory()
    ingestion_seconds = time.perf_counter() - started
    table_digest = _digest(rows)
    value = {"tables": {"pub_pop_agesex_grid": rows}}
    if option == "CE":
        digest = write_record(directory, option + ".json", value)[option + ".json"]
    else:
        digest = base_io.write_record(directory, option + ".json", value)[
            option + ".json"
        ]
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(
        json.dumps(
            dict(
                option=option,
                pixels=32 * 32,
                files=40,
                distinct_contents=True,
                peak=peak,
                retained=retained,
                ingestion_peak=ingestion_peak,
                ingestion_seconds=ingestion_seconds,
                ru_maxrss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                seconds=time.perf_counter() - started,
                table_sha256=table_digest,
                record_sha256=digest,
            )
        ),
        flush=True,
    )
    if peak > 16 * 1024 * 1024:
        raise SystemExit(3)


def _files():
    for index in range(40):
        reviewed_spec = replace(
            spec(), sex_code="f" if index % 2 == 0 else "m", age_code=str(index // 2)
        )
        yield (
            f"qat_{reviewed_spec.sex_code}_{reviewed_spec.age_code}_2025_SYN.tif",
            reviewed_spec,
        )


def test_scale_budget(tmp_path):
    # Fixed tracemalloc peak budget includes ingestion, retained rows, table
    # hashing and writing. The base path completes its evidence before the
    # budget verdict, so the failure still supplies an independently matched hash.
    budget = 16 * 1024 * 1024
    source_hashes = set()
    for index, (name, _reviewed_spec) in enumerate(_files()):
        path = _raster(
            tmp_path / name, np.full((32, 32), index + 1.23455, dtype="float32")
        )
        source_hashes.add(sha256(path.read_bytes()).hexdigest())
    assert len(source_hashes) == 40
    measurements = []
    for option in ("A", "C", "CE"):
        command = [
            sys.executable,
            "-c",
            "from pathlib import Path; from custodian.tests.test_grid_rows_memory import _measure; "
            '_measure(Path(__import__("sys").argv[1]), __import__("sys").argv[2])',
            str(tmp_path),
            option,
        ]
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            command,
            cwd=root,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join([str(root / "custodian/src"), str(root)]),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode in (0, 3), result.stderr
        measurement = json.loads(result.stdout)
        measurement["exit"] = result.returncode
        measurements.append(measurement)
    print(json.dumps(dict(budget=budget, measurements=measurements)), flush=True)
    base, columns, streaming = measurements
    assert base["peak"] > budget
    assert base["exit"] == 3
    assert streaming["exit"] == 0
    assert streaming["peak"] < budget
    assert len({row["table_sha256"] for row in measurements}) == 1
    assert len({row["record_sha256"] for row in measurements}) == 1
    assert columns["retained"] < base["retained"]


_PINNED_BASE = {
    "assembly_io": (
        "assembly_io.py",
        "9b6c9278ad9f5539df172d533bb061fa0b8f01e4efee5948868bfadd0ed66e56",
    ),
    "grids.build": (
        "grids/build.py",
        "20f455b9b6f80744f6b564ae835de6e18eabe7a6c50a94557bdd88add33b8a4e",
    ),
    "frame.live": (
        "frame/live.py",
        "0ad8b4d2cf808ac847f9e1a726be6fc2e7d4281a19e7f40ea57e163d600342dc",
    ),
}


def _base_module(directory, suffix):
    import importlib.util

    path = directory / (suffix.replace(".", "_") + ".py")
    pinned_name, pinned_hash = _PINNED_BASE[suffix]
    pinned = Path(__file__).resolve().parent / "pinned_base" / pinned_name
    assert pinned.is_file(), pinned_name
    source = pinned.read_bytes()
    assert sha256(source).hexdigest() == pinned_hash, pinned_name
    path.write_bytes(source)
    package, _, leaf = suffix.rpartition(".")
    name = (
        "eii_custodian.publicdata."
        + (package + "." if package else "")
        + "_base_"
        + leaf
    )
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _mixed_registry(prepared, tmp_path):
    from affine import Affine
    from custodian.tests.fixtures.grids.invented import store
    from custodian.tests.test_grids_build_mutation import _population

    entries = []
    hashes = set()
    for index, (sex, age) in enumerate(
        (("f", "25"), ("m", "25"), ("f", "30"), ("m", "30"))
    ):
        name = f"qat_{sex}_{age}_2025_SYN.tif"
        row = replace(
            _population(),
            key=f"worldpop_qat_agesex/2025/{sex}/{age}",
            sex=sex,
            age_code=age,
            url="https://data.worldpop.org/SYN/" + name,
        )
        path = _raster(
            tmp_path / name,
            np.array(
                [
                    [-0.0, index + 1.23445, -99999],
                    [index + 1.23455, 0.00005, index + 2],
                ],
                dtype="float32",
            ),
            transform=Affine(0.0008, 0.00002, 0, 0.00003, -0.0009, 1),
        )
        body = path.read_bytes()
        hashes.add(sha256(body).hexdigest())
        store(prepared.cache, row, body)
        entries.append(row)
    assert len(hashes) == 4
    # A missing-cache entry produces a nonempty coverage line on both paths.
    entries.append(
        replace(
            entries[0],
            key="worldpop_qat_agesex/2024/f/25",
            year="2024",
            cell_units="density",
        )
    )
    return (*prepared.entries, *entries)


def test_mixed_frame_handoff(tmp_path, monkeypatch):
    from custodian.tests.test_frame_live_survivors import _world
    from custodian.tests.test_grids_build_mutation import (
        test_grids_of_one_year_must_agree_by_name,
    )

    from eii_custodian.publicdata.fetch.snapshots import reviewed_selections
    from eii_custodian.publicdata.frame import live
    from eii_custodian.publicdata.frame.build import inspect_cache
    from eii_custodian.publicdata.grids import build

    prepared = _world(tmp_path)
    registry = _mixed_registry(prepared, tmp_path)
    base_build = _base_module(tmp_path, "grids.build")
    base_build.read_population = reference
    base_live = _base_module(tmp_path, "frame.live")
    base_live.build_grids = base_build.build_grids
    base_io = _base_io(tmp_path)
    results = []
    for label, module, writer in (
        ("base", base_live, base_io.write_record),
        ("new", live, write_record),
    ):
        selected = reviewed_selections(prepared.cache)
        inspected = inspect_cache(prepared.cache, registry, prepared.review, selected)
        frame = module.build_live_frame(
            prepared.cache, registry, prepared.review, None, inspected, selected
        )
        value = dict(tables=frame.tables, report=frame.report, sources=frame.sources)
        digest = writer(tmp_path, label + ".json", value)[label + ".json"]
        held = HeldRecord.capture(value, digest)
        assert held.verify() == held.data
        results.append((frame, digest))
    old, new = results
    assert old[1] == new[1]
    assert (tmp_path / "base.json").read_bytes() == (tmp_path / "new.json").read_bytes()
    assert old[0].report == new[0].report
    assert any("NO_CACHE" in line for line in new[0].report)
    assert old[0].sources == new[0].sources
    evidence = {}
    for name, rows in old[0].tables.items():
        actual = new[0].tables[name]
        assert len(rows) == len(actual)
        assert [tuple(row) for row in rows] == [tuple(row) for row in actual]
        assert list(rows) == list(actual)
        before = (record_encoder().encode(rows) + "\n").encode()
        after = (record_encoder().encode(actual) + "\n").encode()
        assert before == after
        evidence[name] = dict(
            rows=len(rows), sha256=sha256(before).hexdigest(), bytes=len(before)
        )
    print(
        json.dumps(dict(tables=evidence, coverage=new[0].report, record_sha256=new[1])),
        flush=True,
    )
    # Reuse the existing mismatch input and exact refusal assertion on both builds.
    for label, builder in (
        ("base", base_build.build_grids),
        ("new", build.build_grids),
    ):
        folder = tmp_path / (label + "-refusal")
        folder.mkdir()
        with monkeypatch.context() as patch:
            patch.setattr(
                "custodian.tests.test_grids_build_mutation.build_grids", builder
            )
            test_grids_of_one_year_must_agree_by_name(folder)


def test_writer_closes_descriptor_when_fdopen_fails(tmp_path, monkeypatch):
    opened = []
    closed = []
    real_open = os.open
    real_close = os.close

    def recording_open(*args, **kwargs):
        descriptor = real_open(*args, **kwargs)
        path = args[0] if args else kwargs.get("path")
        if str(path).endswith(".partial"):
            opened.append(descriptor)
        return descriptor

    def recording_close(descriptor):
        closed.append(descriptor)
        return real_close(descriptor)

    def failing_fdopen(*_args, **_kwargs):
        raise OSError("SYN fdopen")

    monkeypatch.setattr(os, "open", recording_open)
    monkeypatch.setattr(os, "close", recording_close)
    monkeypatch.setattr(os, "fdopen", failing_fdopen)
    try:
        with pytest.raises(OSError, match="SYN fdopen"):
            write_record(tmp_path, "record.json", {"tables": {"SYN": []}})
        assert len(opened) == 1
        created = opened[0]
        assert closed == [created]
        partials = [
            path.name for path in tmp_path.iterdir() if path.name.endswith(".partial")
        ]
        assert partials == []
        assert not (tmp_path / "record.json").exists()
    finally:
        for descriptor in opened:
            if descriptor not in closed:
                real_close(descriptor)


def test_writer_partial_collisions_refused(tmp_path, monkeypatch):
    import eii_custodian.publicdata.assembly_io as module

    counter = {"reads": 0}

    def fixed_token(_nbytes):
        counter["reads"] += 1
        return "0" * 16

    monkeypatch.setattr(module.secrets, "token_hex", fixed_token)
    partial = tmp_path / ".record.json.0000000000000000.partial"
    partial.write_bytes(b"SYN")
    with pytest.raises(FileExistsError):
        write_record(tmp_path, "record.json", {"tables": {"SYN": []}})
    assert counter["reads"] == 8
    assert partial.read_bytes() == b"SYN"
    assert not (tmp_path / "record.json").exists()


def assert_no_record_locals(error, marker):
    """FRAMEMEM R5: no product frame of the propagated traceback keeps a text,
    byte, path or marker-bearing local, also inside a filled container; the
    test's own frames are skipped."""
    tests = (
        "/custodian/tests/test_grid_rows_memory.py",
        "/custodian/tests/test_method_pin_writer.py",
    )
    trace = error.__traceback__
    seen = 0
    while trace is not None:
        frame = trace.tb_frame
        if not frame.f_code.co_filename.endswith(tests):
            seen += 1
            for name, local_value in frame.f_locals.items():
                where = (frame.f_code.co_name, name)
                assert not list(_texts(local_value)), where
                assert marker not in repr(local_value), where
        trace = trace.tb_next
    assert seen >= 1


def _texts(item):
    """Every text, byte or path value, also inside a filled container."""
    if isinstance(item, (str, bytes, bytearray, os.PathLike)):
        yield item
    elif isinstance(item, dict):
        for key, inner in item.items():
            yield from _texts(key)
            yield from _texts(inner)
    elif isinstance(item, (list, tuple, set, frozenset)):
        for inner in item:
            yield from _texts(inner)


def test_writer_output_mismatch_keeps_no_buffer_in_the_traceback(tmp_path, monkeypatch):
    """S3L2-PKASMIO.rv4 sweep: the reread refusal is raised after the writer's
    buffers, record, name and folder are released."""
    import eii_custodian.publicdata.assembly_io as module

    monkeypatch.setattr(module, "file_hash", lambda _path: "0" * 64)
    with pytest.raises(AssemblyError, match=r"^assembly_output_invalid$") as caught:
        write_record(tmp_path, "record.json", {"tables": {"SYN": ["SYN-MARK"]}})
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert_no_record_locals(caught.value, "SYN-MARK")
    assert [path.name for path in tmp_path.iterdir()] == []


@pytest.mark.parametrize(
    "items",
    [
        ["SYN\ud800"],
        ["x" * 5, "SYN\ud800"],
        ["x" * 16384, "SYN\ud800"],
        ["x" * 40000, "SYN\ud800"],
        ["x" * 16384, "\ud800SYN"],
        ["x" * 16390, "\ud800" + "y" * 20000],
    ],
)
def test_writer_encode_error_position_is_whole_body(tmp_path, items):
    """FRAMEMEM R5: an unpaired surrogate is reported at its position in the
    whole record, with fixed wording and no record text in the error."""
    from eii_custodian.publicdata.assembly_io import RecordEncodeError

    value = {"tables": {"SYN": items}}
    with pytest.raises(UnicodeEncodeError) as whole:
        (record_encoder().encode(value) + "\n").encode("utf-8")
    with pytest.raises(RecordEncodeError) as chunked:
        write_record(tmp_path, "record.json", value)
    error = chunked.value
    assert (error.start, error.end) == (whole.value.start, whole.value.end)
    text = (
        "record character not encodable as UTF-8 at characters "
        f"{whole.value.start} to {whole.value.end}"
    )
    assert error.args == (text,)
    assert str(error) == text
    assert not hasattr(error, "object")
    # No chained exception may carry the record buffer either.
    assert error.__context__ is None
    assert error.__cause__ is None
    assert_no_record_locals(error, "SYN")
    for shown in (str(error), repr(error)):
        assert "SYN" not in shown and "xx" not in shown and "yy" not in shown
    assert isinstance(error, UnicodeError) and not isinstance(error, UnicodeEncodeError)
    assert not (tmp_path / "record.json").exists()
    assert [path.name for path in tmp_path.iterdir()] == []
