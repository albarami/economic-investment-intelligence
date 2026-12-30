"""Behaviour tests of private run evidence, using invented feed bundles only."""

import copy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from feed_builders import mobility_feed, residence_feed, residence_row, write_bundle
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.worldgen import run_record as rr
from eii_custodian.worldgen.reproduce import audit_generator_source
from eii_custodian.worldgen.sealed import canonical, sha256

DIGEST = "ab" * 32


@pytest.fixture(autouse=True)
def fresh_step(monkeypatch):
    monkeypatch.setattr(rr, "_step_used", False)


def document():
    return {
        "version": 1,
        "input_record_sha256": DIGEST,
        "steps": [
            {
                "contract": contract,
                "elapsed_ns": 19,
                "highest_memory_bytes": 2048,
                "tables": [
                    {"name": name, "rows": index, "bytes": index + 5}
                    for index, name in enumerate(names)
                ],
            }
            for contract, names in CONTRACT_TABLES.items()
        ],
    }


def manifest(bundle):
    return json.loads((bundle / "feed_manifest.json").read_bytes())


def save_manifest(bundle, value):
    (bundle / "feed_manifest.json").write_bytes(canonical(value))


def refused(call, code):
    with pytest.raises(rr.RunRecordError, match=f"^{code}$") as caught:
        try:
            call()
        except rr.RunRecordError:
            raise
        except Exception as error:
            pytest.fail("unclosed error: " + type(error).__name__)
    error = caught.value
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    return error


@pytest.mark.parametrize("suffix", ["csv", "parquet"])
def test_rows_and_bytes_in_multiple_batches(tmp_path, monkeypatch, suffix):
    bundle = residence_feed(
        tmp_path / "invented",
        [residence_row()] * 5,
        file_override={"residence": f"residence.{suffix}"},
    )
    seen = []
    original = rr.csv_batches if suffix == "csv" else rr.ParquetReader.batches

    def watch(*args):
        for part in original(*args):
            if isinstance(part, list):
                seen.append(len(part))
            yield part

    if suffix == "csv":
        monkeypatch.setattr(rr, "csv_batches", watch)
    else:
        monkeypatch.setattr(rr.ParquetReader, "batches", watch)
    result = rr.measure_bundle(bundle, "residence.v1", batch_size=2)
    assert [(v.name, v.rows, v.bytes) for v in result] == [
        ("residence", 5, (bundle / f"residence.{suffix}").stat().st_size)
    ]
    assert seen == [2, 2, 1]


def test_each_mobility_table_has_its_own_figures(tmp_path):
    bundle = mobility_feed(tmp_path)
    result = rr.measure_bundle(bundle, "mobility.v1", batch_size=1)
    assert [v.name for v in result] == list(CONTRACT_TABLES["mobility.v1"])
    assert [v.rows for v in result] == [3, 1, 3, 3]
    declared = manifest(bundle)["tables"]
    assert [v.bytes for v in result] == [
        (bundle / item["file"]).stat().st_size for item in declared
    ]


def test_rows_are_counted_not_trusted(tmp_path):
    bundle = residence_feed(tmp_path, [residence_row()])
    value = manifest(bundle)
    value["tables"][0]["row_count"] += 1
    save_manifest(bundle, value)
    error = refused(
        lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=1),
        "RUN_ROW_COUNT",
    )
    assert str(error) == "RUN_ROW_COUNT"
    assert repr(error) == "RunRecordError('RUN_ROW_COUNT')"
    assert vars(error) == {}


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing", "RUN_FEED_MISSING_FILE"),
        ("extra", "RUN_FEED_EXTRA_FILE"),
        ("duplicate", "RUN_FEED_EXTRA_FILE"),
        ("hash", "RUN_FEED_HASH_MISMATCH"),
        ("link", "RUN_FEED_LINK"),
        ("manifest_link", "RUN_FEED_LINK"),
        ("parent_link", "RUN_FEED_LINK"),
        ("contract", "RUN_FEED_CONTRACT_MISMATCH"),
        ("outside", "RUN_FEED_PATH_OUTSIDE_BUNDLE"),
        ("malformed", "RUN_FEED_MANIFEST_INVALID"),
    ],
)
def test_bundle_refusals(tmp_path, fault, code):
    bundle = mobility_feed(tmp_path / "invented")
    value = manifest(bundle)
    if fault == "missing":
        value["tables"].pop()
    elif fault in {"extra", "duplicate"}:
        item = copy.deepcopy(value["tables"][0])
        if fault == "extra":
            item["name"] = "invented_extra"
        value["tables"].append(item)
    elif fault == "hash":
        value["tables"][0]["sha256"] = "00" * 32
    elif fault in {"link", "parent_link"}:
        entry = value["tables"][0]
        source = bundle / entry["file"]
        if fault == "link":
            moved = source.rename(bundle / "invented-held.csv")
            source.symlink_to(moved.name)
        else:
            nested = bundle / "invented-nested"
            nested.mkdir()
            source.rename(nested / source.name)
            (bundle / "invented-alias").symlink_to(nested.name)
            entry["file"] = f"invented-alias/{source.name}"
    elif fault == "contract":
        value["contract"] = "residence.v1"
    elif fault == "outside":
        value["tables"][0]["file"] = "../invented.csv"
    elif fault == "malformed":
        value["tables"] = None
    save_manifest(bundle, value)
    if fault == "manifest_link":
        source = bundle / "feed_manifest.json"
        moved = source.rename(bundle / "invented-manifest.json")
        source.symlink_to(moved.name)
    refused(lambda: rr.measure_bundle(bundle, "mobility.v1", batch_size=1), code)


@pytest.mark.parametrize(
    "value,code",
    [
        (True, "RUN_BOOLEAN"),
        (1.5, "RUN_INTEGER"),
        (-1, "RUN_NEGATIVE"),
        (None, "RUN_INTEGER"),
    ],
)
def test_bad_manifest_row_count(tmp_path, value, code):
    bundle = residence_feed(tmp_path, [residence_row()])
    data = manifest(bundle)
    data["tables"][0]["row_count"] = value
    save_manifest(bundle, data)
    refused(lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=1), code)


@pytest.mark.parametrize("size", [0, -1, True, 1.5])
def test_bad_batch_size(tmp_path, size):
    bundle = residence_feed(tmp_path, [residence_row()])
    refused(
        lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=size),
        "RUN_BATCH_SIZE",
    )


def test_unknown_feed_contract(tmp_path):
    refused(
        lambda: rr.measure_bundle(tmp_path, "invented.v1", batch_size=1),
        "RUN_FEED_UNKNOWN_CONTRACT",
    )


def test_reader_error_is_closed(tmp_path):
    bundle = residence_feed(tmp_path, [residence_row()])
    path = bundle / "residence.csv"
    path.write_bytes(b'one,two\n"unterminated')
    data = manifest(bundle)
    data["tables"][0]["sha256"] = sha256(path.read_bytes())
    save_manifest(bundle, data)
    refused(lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=1), "RUN_READ")


def test_unsupported_table_format(tmp_path):
    bundle = residence_feed(tmp_path, [residence_row()])
    data = manifest(bundle)
    (bundle / "residence.csv").rename(bundle / "residence.bin")
    data["tables"][0]["file"] = "residence.bin"
    save_manifest(bundle, data)
    refused(
        lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=1), "RUN_FORMAT"
    )


def test_linux_memory_unit_and_other_fields():
    assert rr.memory_bytes("Name:\tinvented\nVmHWM:\t17 kB\nVmRSS:\t2 kB\n") == 17408
    assert rr.memory_bytes("VmHWM: 0 kB\n") == 0


@pytest.mark.parametrize(
    "state,code",
    [
        (None, "RUN_STATUS"),
        ("VmRSS: 17 kB\n", "RUN_MEMORY_MISSING"),
        ("prefixVmHWM: 17 kB\n", "RUN_MEMORY_MISSING"),
        ("VmHWMextra: 17 kB\n", "RUN_MEMORY_MISSING"),
        ("VmHWM: 17 kB\nVmHWM: 19 kB\n", "RUN_MEMORY_DUPLICATE"),
        ("VmHWM: 17 MB\n", "RUN_MEMORY_UNIT"),
        ("VmHWM: 17 kBytes\n", "RUN_MEMORY_UNIT"),
        ("VmHWM: 1.5 kB\n", "RUN_MEMORY_INTEGER"),
        ("VmHWM: -1 kB\n", "RUN_MEMORY_INTEGER"),
        ("VmHWM: \u0661\u0667 kB\n", "RUN_MEMORY_INTEGER"),
        ("VmHWM: 17 kB extra\n", "RUN_MEMORY_FORMAT"),
    ],
)
def test_memory_refusals(state, code):
    refused(lambda: rr.memory_bytes(state), code)


def test_true_child_memory_has_the_declared_scope():
    block = 16 * 1024 * 1024
    code = "import pathlib,sys; held=bytearray(int(sys.argv[1])); print(pathlib.Path('/proc/self/status').read_text())"
    values = []
    for size in (block, block * 4):
        child = subprocess.run(
            [sys.executable, "-c", code, str(size)],
            check=True,
            capture_output=True,
            text=True,
        )
        values.append(rr.memory_bytes(child.stdout))
    assert values[0] >= block
    assert values[1] >= block * 4
    assert values[0] < values[1]


def step(tmp_path, ticks=(100, 119), builder=None, state=None):
    clock = iter(ticks)
    return rr.run_step(
        "residence.v1",
        builder or (lambda: residence_feed(tmp_path, [residence_row()])),
        clock_ns=lambda: next(clock),
        status_text=state or (lambda: "VmHWM: 17 kB\n"),
        batch_size=1,
    )


def test_step_measures_nanoseconds_and_process_high_water(tmp_path):
    result = step(tmp_path)
    assert result.contract == "residence.v1"
    assert result.elapsed_ns == 19
    assert result.highest_memory_bytes == 17408
    assert result.tables[0].rows == 1


def test_second_step_in_process_refuses(tmp_path):
    step(tmp_path / "first")
    refused(lambda: step(tmp_path / "second"), "RUN_PROCESS_USED")
    assert not (tmp_path / "second").exists()


def test_backward_clock_refuses(tmp_path):
    refused(lambda: step(tmp_path, ticks=(119, 100)), "RUN_CLOCK_BACKWARD")


@pytest.mark.parametrize(
    "ticks,code",
    [
        ((True, 119), "RUN_BOOLEAN"),
        ((1.5, 119), "RUN_INTEGER"),
        ((-1, 119), "RUN_NEGATIVE"),
        ((100, True), "RUN_BOOLEAN"),
        ((100, 1.5), "RUN_INTEGER"),
        ((100, -1), "RUN_NEGATIVE"),
    ],
)
def test_invalid_clock_readings(tmp_path, ticks, code):
    refused(lambda: step(tmp_path, ticks=ticks), code)


def test_failed_step_keeps_no_figures_and_same_exception(tmp_path):
    marker = RuntimeError("invented failure")
    calls = []

    def fail():
        raise marker

    def state():
        calls.append("status")
        return "VmHWM: 17 kB\n"

    with pytest.raises(RuntimeError) as caught:
        step(tmp_path, builder=fail, state=state)
    assert caught.value is marker
    assert calls == []
    assert not tmp_path.joinpath("feed_manifest.json").exists()
    refused(lambda: step(tmp_path), "RUN_PROCESS_USED")


def test_record_roundtrip_and_write_once(tmp_path):
    data = document()
    read = rr.read_record(canonical(data))
    made = rr.make_record(DIGEST, read.steps)
    assert made == read
    assert made.body == canonical(data)
    path = tmp_path / "invented-record.json"
    rr.write_record(path, made)
    assert path.read_bytes() == made.body
    assert rr.read_record(path.read_bytes()) == read
    refused(lambda: rr.write_record(path, made), "RUN_WRITE")
    assert path.read_bytes() == made.body


def test_present_record_is_never_overwritten(tmp_path):
    value = rr.read_record(canonical(document()))
    path = tmp_path / "invented-record.json"
    path.write_bytes(b"invented previous evidence")
    refused(lambda: rr.write_record(path, value), "RUN_WRITE")
    assert path.read_bytes() == b"invented previous evidence"


def test_record_destination_link_refuses(tmp_path):
    value = rr.read_record(canonical(document()))
    held = tmp_path / "invented-held.json"
    held.write_bytes(b"invented held evidence")
    path = tmp_path / "invented-record.json"
    path.symlink_to(held.name)
    refused(lambda: rr.write_record(path, value), "RUN_WRITE")
    assert held.read_bytes() == b"invented held evidence"


@pytest.mark.parametrize("location", ["root", "step", "table"])
@pytest.mark.parametrize(
    "fault,code", [("extra", "RUN_KEYS_EXTRA"), ("missing", "RUN_KEYS_MISSING")]
)
def test_record_closed_keys(location, fault, code):
    data = document()
    target = data if location == "root" else data["steps"][0]
    if location == "table":
        target = target["tables"][0]
    if fault == "extra":
        target["invented_extra"] = 0
    else:
        target.pop(next(iter(target)))
    refused(lambda: rr.read_record(canonical(data)), code)


@pytest.mark.parametrize("location", ["root", "step", "table"])
def test_duplicate_json_key_refuses(location):
    body = canonical(document())
    key = {"root": b'"version":', "step": b'"elapsed_ns":', "table": b'"rows":'}[
        location
    ]
    body = body.replace(key, key + b"0," + key, 1)
    refused(lambda: rr.read_record(body), "RUN_DUPLICATE_KEY")


@pytest.mark.parametrize(
    "field", ["version", "elapsed_ns", "highest_memory_bytes", "rows", "bytes"]
)
@pytest.mark.parametrize(
    "value,code",
    [
        (True, "RUN_BOOLEAN"),
        (1.5, "RUN_INTEGER"),
        (-1, "RUN_NEGATIVE"),
        ("19", "RUN_INTEGER"),
        (None, "RUN_INTEGER"),
    ],
)
def test_record_numeric_refusals(field, value, code):
    data = document()
    target = data if field == "version" else data["steps"][0]
    if field in {"rows", "bytes"}:
        target = target["tables"][0]
    target[field] = value
    refused(lambda: rr.read_record(canonical(data)), code)


@pytest.mark.parametrize("part", ["steps", "tables"])
@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing", "MISSING"),
        ("unknown", "UNKNOWN"),
        ("duplicate", "DUPLICATE"),
        ("order", "ORDER"),
        ("type", "SHAPE"),
    ],
)
def test_record_membership_and_order(part, fault, code):
    data = document()
    target = data["steps"] if part == "steps" else data["steps"][0]["tables"]
    name = "contract" if part == "steps" else "name"
    prefix = "CONTRACT" if part == "steps" else "TABLE"
    if fault == "missing":
        target.pop()
    elif fault == "unknown":
        target[0][name] = "invented_unknown"
    elif fault == "duplicate":
        target.append(copy.deepcopy(target[0]))
    elif fault == "order":
        target.reverse()
    elif part == "steps":
        data["steps"] = None
    else:
        data["steps"][0]["tables"] = None
    refused(
        lambda: rr.read_record(canonical(data)),
        "RUN_" + (code if fault == "type" else prefix + "_" + code),
    )


@pytest.mark.parametrize(
    "body,code",
    [
        (b"not json", "RUN_JSON"),
        (b"\xff", "RUN_JSON"),
        (b"[]", "RUN_SHAPE"),
        ("{}", "RUN_SHAPE"),
    ],
)
def test_record_invalid_json(body, code):
    refused(lambda: rr.read_record(body), code)


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("version", 2, "RUN_VERSION"),
        ("input_record_sha256", "invented", "RUN_DIGEST"),
        ("input_record_sha256", True, "RUN_DIGEST"),
    ],
)
def test_record_version_and_binding(field, value, code):
    data = document()
    data[field] = value
    refused(lambda: rr.read_record(canonical(data)), code)


def test_noncanonical_record_normalizes():
    assert rr.read_record(json.dumps(document()).encode()).body == canonical(document())


def test_figures_and_binding_are_hidden_from_reprs_and_output(capsys):
    value = rr.read_record(canonical(document()))
    for item in (value, *value.steps, *(t for s in value.steps for t in s.tables)):
        shown = repr(item)
        assert shown == "<private run evidence>"
        for sensitive in (DIGEST, "2048", "19", "business_register.v1", "legal_entity"):
            assert sensitive not in shown
    assert capsys.readouterr() == ("", "")
    assert str(rr.RunRecordError("invented private detail")) == "RUN_SHAPE"


@settings(deadline=None)
@given(st.lists(st.integers(min_value=0, max_value=2**64), min_size=32, max_size=32))
def test_drawn_records_write_read_byte_for_byte(numbers):
    data = document()
    values = iter(numbers)
    for entry in data["steps"]:
        entry["elapsed_ns"] = next(values)
        entry["highest_memory_bytes"] = next(values)
        for table in entry["tables"]:
            table["rows"] = next(values)
            table["bytes"] = next(values)
    with TemporaryDirectory(prefix="invented-run-") as folder:
        value = rr.read_record(canonical(data))
        path = Path(folder) / "record.json"
        rr.write_record(path, value)
        assert rr.read_record(path.read_bytes()) == value
        assert path.read_bytes() == canonical(data)


def test_source_passes_generator_audit():
    assert rr.memory_bytes("VmHWM: 1 kB\n") == 1024
    source = Path(rr.__file__).read_bytes()
    assert audit_generator_source(source) == sha256(source)


def test_empty_verified_feed_keeps_zero_rows(tmp_path):
    bundle = write_bundle(tmp_path, "residence.v1", {"residence": []})
    result = rr.measure_bundle(bundle, "residence.v1", batch_size=1)
    assert result[0].rows == 0
    assert (
        result[0].bytes
        == (bundle / manifest(bundle)["tables"][0]["file"]).stat().st_size
    )


def test_reordered_manifest_still_has_contract_order(tmp_path):
    bundle = mobility_feed(tmp_path)
    data = manifest(bundle)
    data["tables"].reverse()
    save_manifest(bundle, data)
    result = rr.measure_bundle(bundle, "mobility.v1", batch_size=1)
    assert tuple(item.name for item in result) == CONTRACT_TABLES["mobility.v1"]


def test_forged_record_fields_cannot_disagree_with_body(tmp_path):
    value = rr.read_record(canonical(document()))
    forged = rr.RunRecord("cd" * 32, value.steps, value.body)
    refused(lambda: rr.write_record(tmp_path / "invented.json", forged), "RUN_SHAPE")
    assert not (tmp_path / "invented.json").exists()


def test_overlong_memory_integer_is_closed():
    refused(
        lambda: rr.memory_bytes("VmHWM: " + "9" * 5000 + " kB\n"), "RUN_MEMORY_INTEGER"
    )


def test_json_recursion_fault_is_closed(monkeypatch):
    def failed(*args, **kwargs):
        raise RecursionError("invented private parser detail")

    monkeypatch.setattr(rr.json, "loads", failed)
    refused(lambda: rr.read_record(canonical(document())), "RUN_JSON")


@pytest.mark.parametrize("part", ["steps", "tables"])
@pytest.mark.parametrize("entry", [None, [], 1])
def test_record_member_shape(part, entry):
    data = document()
    target = data["steps"] if part == "steps" else data["steps"][0]["tables"]
    target[0] = entry
    refused(lambda: rr.read_record(canonical(data)), "RUN_SHAPE")


@pytest.mark.parametrize("part", ["steps", "tables"])
@pytest.mark.parametrize("value", [None, [], True])
def test_record_member_name_type(part, value):
    data = document()
    target = data["steps"] if part == "steps" else data["steps"][0]["tables"]
    target[0]["contract" if part == "steps" else "name"] = value
    refused(
        lambda: rr.read_record(canonical(data)),
        "RUN_CONTRACT_UNKNOWN" if part == "steps" else "RUN_TABLE_UNKNOWN",
    )


def test_unrecognised_upstream_error_is_closed(tmp_path, monkeypatch):
    from eii_custodian.conformance.feed_hash import FeedHashRefusal

    def fail(*args):
        raise FeedHashRefusal("invented private detail")

    monkeypatch.setattr(rr, "verified_tables", fail)
    refused(
        lambda: rr.measure_bundle(tmp_path, "residence.v1", batch_size=1), "RUN_READ"
    )


def test_table_stat_failure_is_closed(tmp_path, monkeypatch):
    bundle = residence_feed(tmp_path, [residence_row()])
    verified = rr.verified_tables(bundle, "residence.v1")
    monkeypatch.setattr(rr, "verified_tables", lambda *args: verified)
    original = Path.stat

    def fail(path, *args, **kwargs):
        if path == verified[0].path:
            raise OSError("invented private location")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fail)
    refused(lambda: rr.measure_bundle(bundle, "residence.v1", batch_size=1), "RUN_READ")


def test_output_io_failure_is_closed(tmp_path, monkeypatch):
    value = rr.read_record(canonical(document()))
    destination = tmp_path / "invented-record.json"
    original = Path.open

    def fail(path, *args, **kwargs):
        if path == destination:
            raise PermissionError("invented private location")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    refused(lambda: rr.write_record(destination, value), "RUN_WRITE")


@pytest.mark.parametrize(
    "relative", ["/invented-forbidden.csv", "../invented-forbidden.csv"]
)
def test_link_metadata_stays_inside_bundle(tmp_path, monkeypatch, relative):
    from eii_custodian.conformance import feed_hash

    bundle = mobility_feed(tmp_path / "invented")
    data = manifest(bundle)
    data["tables"][0]["file"] = relative
    save_manifest(bundle, data)
    original = feed_hash._no_links

    def guarded(path):
        assert path.is_relative_to(bundle) and ".." not in path.parts, (
            "link metadata outside bundle"
        )
        return original(path)

    monkeypatch.setattr(feed_hash, "_no_links", guarded)
    refused(
        lambda: rr.measure_bundle(bundle, "mobility.v1", batch_size=1),
        "RUN_FEED_PATH_OUTSIDE_BUNDLE",
    )


@pytest.mark.parametrize("contract", CONTRACT_TABLES)
def test_each_contract_measures_all_its_verified_tables(tmp_path, contract):
    expected = {name: index + 1 for index, name in enumerate(CONTRACT_TABLES[contract])}
    bundle = write_bundle(
        tmp_path, contract, {name: [{}] * count for name, count in expected.items()}
    )
    measured = rr.measure_bundle(bundle, contract, batch_size=1)
    assert tuple(item.name for item in measured) == CONTRACT_TABLES[contract]
    assert {item.name: item.rows for item in measured} == expected
    sizes = {
        entry["name"]: (bundle / entry["file"]).stat().st_size
        for entry in manifest(bundle)["tables"]
    }
    assert {item.name: item.bytes for item in measured} == sizes
