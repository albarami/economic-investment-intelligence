"""Invented byte bundles for decision 0220 item 4; no record parsing is needed."""

import hashlib
import json
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from builders import write_bundle
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.feed_hash import FeedHashRefusal, feed_sha256
from eii_custodian.conformance.release_bind import bind_manifest
from eii_custodian.conformance.tally import Tally

CONTRACT = "wages.v1"
MODULE = "eii_custodian.conformance.feed_hash"
TABLE_CASES = [
    (contract, name) for contract, names in CONTRACT_TABLES.items() for name in names
]


def specimen(directory: Path, contract: str = CONTRACT) -> Path:
    """Reuse the bundle writer, then replace its tables with invented opaque bytes."""
    bundle = write_bundle(
        directory, contract, {name: [] for name in CONTRACT_TABLES[contract]}
    )
    for index, name in enumerate(CONTRACT_TABLES[contract]):
        replace_table(bundle, name, (b"one", b"two", b"three", b"four")[index])
    return bundle


def manifest(bundle: Path) -> dict:
    return json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))


def save_manifest(bundle: Path, document: dict) -> None:
    (bundle / "feed_manifest.json").write_text(json.dumps(document), encoding="utf-8")


def replace_table(bundle: Path, name: str, body: bytes) -> None:
    document = manifest(bundle)
    entry = next(item for item in document["tables"] if item["name"] == name)
    (bundle / entry["file"]).write_bytes(body)
    entry["sha256"] = hashlib.sha256(body).hexdigest()
    save_manifest(bundle, document)


def refused(bundle: Path, reason: str, contract: str = CONTRACT) -> FeedHashRefusal:
    with pytest.raises(FeedHashRefusal, match=f"^{reason}$") as captured:
        try:
            feed_sha256(bundle, contract)
        except FeedHashRefusal:
            raise
        except Exception as error:
            pytest.fail(f"Expected {reason}, got an unclosed {type(error).__name__}")
    assert captured.value.reason == reason
    return captured.value


def test_the_example_of_the_record(tmp_path):
    record = (
        Path(__file__).resolve().parents[3]
        / "docs/decisions/0220-the-origin-marker-in-the-first-version-of-each-contract.md"
    )
    text = record.read_text(encoding="utf-8")
    expected = re.search(r"Then `feed_sha256` is `([a-f0-9]{64})`", text).group(1)
    assert feed_sha256(specimen(tmp_path), CONTRACT) == expected


def test_a_byte_in_the_first_wage_file_changes_it(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    replace_table(bundle, "salary_file", b"One")
    assert feed_sha256(bundle, CONTRACT) != before


def test_a_byte_in_the_second_wage_file_changes_it(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    replace_table(bundle, "salary_record", b"Two")
    assert feed_sha256(bundle, CONTRACT) != before


def test_the_coverage_changes_nothing(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    (bundle / "coverage.json").write_bytes(b"invented changed declaration")
    assert feed_sha256(bundle, CONTRACT) == before
    (bundle / "coverage.json").unlink()
    assert feed_sha256(bundle, CONTRACT) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("produced_at", "invented-later-time"),
        ("seed", "invented-other-seed"),
        ("row_count", 7),
    ],
)
def test_the_time_of_production_changes_nothing(tmp_path, field, value):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    document = manifest(bundle)
    if field == "row_count":
        document["tables"][0][field] = value
    else:
        document[field] = value
    save_manifest(bundle, document)
    assert feed_sha256(bundle, CONTRACT) == before


def test_the_order_of_the_entries_changes_nothing(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    document = manifest(bundle)
    document["tables"].reverse()
    save_manifest(bundle, document)
    assert feed_sha256(bundle, CONTRACT) == before


def test_other_file_names_change_nothing(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    document = manifest(bundle)
    for index, entry in enumerate(document["tables"]):
        relative = f"invented-nested/stand-in-{index}.csv"
        new = bundle / relative
        new.parent.mkdir(exist_ok=True)
        (bundle / entry["file"]).rename(new)
        entry["file"] = relative
    save_manifest(bundle, document)
    assert feed_sha256(bundle, CONTRACT) == before


def test_the_location_changes_nothing(tmp_path):
    bundle = specimen(tmp_path / "invented-first")
    before = feed_sha256(bundle, CONTRACT)
    moved = bundle.rename(tmp_path / "invented-second")
    assert feed_sha256(moved, CONTRACT) == before


@pytest.mark.parametrize("contract", CONTRACT_TABLES)
def test_each_contract_gives_a_value(tmp_path, contract):
    value = feed_sha256(specimen(tmp_path, contract), contract)
    assert re.fullmatch(r"[a-f0-9]{64}", value)


@pytest.mark.parametrize("contract,name", TABLE_CASES)
@settings(deadline=None)
@given(body=st.binary(max_size=255))
def test_a_change_in_any_table_changes_it(contract, name, body):
    with TemporaryDirectory(prefix="invented-feed-") as directory:
        bundle = specimen(Path(directory), contract)
        replace_table(bundle, name, body)
        before = feed_sha256(bundle, contract)
        replace_table(bundle, name, body + b"x")
        assert feed_sha256(bundle, contract) != before


def test_an_empty_table_counts(tmp_path):
    bundle = specimen(tmp_path)
    replace_table(bundle, "salary_record", b"")
    before = feed_sha256(bundle, CONTRACT)
    replace_table(bundle, "salary_record", b"two")
    assert before != feed_sha256(bundle, CONTRACT)
    replace_table(bundle, "salary_record", b"")
    document = manifest(bundle)
    document["tables"].pop()
    save_manifest(bundle, document)
    refused(bundle, "MISSING_FILE")


def test_two_tables_do_not_swap(tmp_path):
    bundle = specimen(tmp_path)
    before = feed_sha256(bundle, CONTRACT)
    replace_table(bundle, "salary_file", b"two")
    replace_table(bundle, "salary_record", b"one")
    actual = feed_sha256(bundle, CONTRACT)
    assert actual != before
    # Independent wire-format oracle binds each exchanged body to its table.
    expected = [
        {"name": "salary_file", "sha256": hashlib.sha256(b"two").hexdigest()},
        {"name": "salary_record", "sha256": hashlib.sha256(b"one").hexdigest()},
    ]
    wire = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert actual == hashlib.sha256(wire).hexdigest()


def test_unknown_contract(tmp_path):
    refused(specimen(tmp_path), "UNKNOWN_CONTRACT", "invented.v1")


def test_contract_mismatch(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["contract"] = "employment.v1"
    save_manifest(bundle, document)
    refused(bundle, "CONTRACT_MISMATCH")


@pytest.mark.parametrize("body", [b"{invented", b"[]", b"null", b"\xff"])
def test_manifest_invalid(tmp_path, body):
    bundle = specimen(tmp_path)
    (bundle / "feed_manifest.json").write_bytes(body)
    refused(bundle, "MANIFEST_INVALID")


@pytest.mark.parametrize("value", [None, {}, "invented", [None], [{"name": []}]])
def test_manifest_tables_invalid(tmp_path, value):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"] = value
    save_manifest(bundle, document)
    refused(bundle, "MANIFEST_INVALID")


@pytest.mark.parametrize(
    "field,value",
    [
        ("file", None),
        ("file", ""),
        ("file", "invented\x00file"),
        ("sha256", None),
        ("sha256", []),
        ("name", None),
    ],
)
def test_manifest_entry_invalid(tmp_path, field, value):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"][0][field] = value
    save_manifest(bundle, document)
    refused(bundle, "MANIFEST_INVALID")


def test_missing_manifest(tmp_path):
    bundle = specimen(tmp_path)
    (bundle / "feed_manifest.json").unlink()
    refused(bundle, "MISSING_FILE")


def test_missing_table(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"].pop()
    save_manifest(bundle, document)
    refused(bundle, "MISSING_FILE")


def test_missing_table_file(tmp_path):
    bundle = specimen(tmp_path)
    (bundle / manifest(bundle)["tables"][0]["file"]).unlink()
    refused(bundle, "MISSING_FILE")


def test_table_is_a_directory(tmp_path):
    bundle = specimen(tmp_path)
    path = bundle / manifest(bundle)["tables"][0]["file"]
    path.unlink()
    path.mkdir()
    refused(bundle, "MISSING_FILE")


def test_duplicate_table(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"].append(document["tables"][0])
    save_manifest(bundle, document)
    refused(bundle, "EXTRA_FILE")


def test_extra_table(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"].append({**document["tables"][0], "name": "invented_extra"})
    save_manifest(bundle, document)
    refused(bundle, "EXTRA_FILE")


def test_two_entries_point_at_one_file(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"][1]["file"] = document["tables"][0]["file"]
    document["tables"][1]["sha256"] = document["tables"][0]["sha256"]
    save_manifest(bundle, document)
    refused(bundle, "MANIFEST_INVALID")


def test_two_paths_resolve_to_one_file(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    (bundle / "invented-alias.csv").symlink_to(document["tables"][0]["file"])
    document["tables"][1]["file"] = "invented-alias.csv"
    document["tables"][1]["sha256"] = document["tables"][0]["sha256"]
    save_manifest(bundle, document)
    refused(bundle, "MANIFEST_INVALID")


def test_hash_mismatch(tmp_path):
    bundle = specimen(tmp_path)
    (bundle / manifest(bundle)["tables"][0]["file"]).write_bytes(
        b"invented-unrecorded-change"
    )
    refused(bundle, "HASH_MISMATCH")


@pytest.mark.parametrize(
    "relative", ["../invented-escape.csv", "/invented-absolute.csv"]
)
def test_path_outside_bundle(tmp_path, relative):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    document["tables"][0]["file"] = relative
    save_manifest(bundle, document)
    refused(bundle, "PATH_OUTSIDE_BUNDLE")


def test_table_symlink_outside_bundle(tmp_path):
    bundle = specimen(tmp_path / "invented-bundle")
    outside = tmp_path / "invented-outside.csv"
    outside.write_bytes(b"one")
    path = bundle / manifest(bundle)["tables"][0]["file"]
    path.unlink()
    path.symlink_to(outside)
    refused(bundle, "PATH_OUTSIDE_BUNDLE")


def test_manifest_symlink_outside_bundle(tmp_path):
    bundle = specimen(tmp_path / "invented-bundle")
    path = bundle / "feed_manifest.json"
    outside = path.rename(tmp_path / "invented-manifest.json")
    path.symlink_to(outside)
    refused(bundle, "PATH_OUTSIDE_BUNDLE")


def test_vault_path(tmp_path):
    # Resolve an invented forbidden name only; create/read no vault directory.
    refused(tmp_path / "data" / "vault" / "invented", "VAULT_PATH")


def test_a_refusal_holds_its_reason_only(tmp_path):
    bundle = specimen(tmp_path / "invented-sensitive-path")
    secret_table = "invented_sensitive_table"
    secret_hash = "ab" * 32
    path = bundle / "feed_manifest.json"
    path.write_text(f'{{"{secret_table}":"{secret_hash}" invented', encoding="utf-8")
    error = refused(bundle, "MANIFEST_INVALID")
    assert str(error) == "MANIFEST_INVALID"
    assert error.args == ("MANIFEST_INVALID",)
    assert vars(error) == {"reason": "MANIFEST_INVALID"}
    assert error.__cause__ is None
    assert error.__context__ is None
    for forbidden in (str(bundle), secret_table, secret_hash):
        assert forbidden not in str(error)


def test_the_value_passes_the_release_check(tmp_path):
    from release_builders import contracts, finish_manifest

    bundle = specimen(tmp_path / "invented-feed")
    document = {
        "release_kind": "protected",
        "tables": [],
        "sources": [],
        "artefacts": [],
        "engine_versions": {"duckdb": "2.0.0", "postgis_target": "3", "python": "3.14"},
        "window_period": "2026-01/2026-01",
        "contracts": contracts("2026-01/2026-01"),
    }
    next(item for item in document["contracts"] if item["name"] == CONTRACT)[
        "feed_sha256"
    ] = feed_sha256(bundle, CONTRACT)
    finish_manifest(document)
    tally = Tally()
    bind_manifest(document, "protected", tally)
    assert not tally.entries()


def test_files_are_read_once_in_bounded_parts(tmp_path, monkeypatch):
    bundle = specimen(tmp_path)
    replace_table(bundle, "salary_file", b"invented\n" * (256 * 1024))
    original = Path.open
    seen = {}

    @contextmanager
    def watched(path, *args, **kwargs):
        with original(path, *args, **kwargs) as stream:
            if path.stem not in CONTRACT_TABLES[CONTRACT]:
                yield stream
                return
            seen[path.stem] = seen.get(path.stem, 0) + 1

            class Parts:
                def read(self, size=-1):
                    assert 0 < size <= 1024 * 1024, "table read must be bounded"
                    return stream.read(size)

            yield Parts()

    monkeypatch.setattr(Path, "open", watched)
    value = feed_sha256(bundle, CONTRACT)
    assert re.fullmatch(r"[a-f0-9]{64}", value)
    assert seen == {"salary_file": 1, "salary_record": 1}


@pytest.mark.parametrize(
    "stage,reason", [("manifest", "MANIFEST_INVALID"), ("table", "MISSING_FILE")]
)
def test_io_failures_are_closed(tmp_path, stage, reason):
    bundle = specimen(tmp_path)
    original = Path.read_text

    def unreadable(path, *args, **kwargs):
        if path.name == "feed_manifest.json":
            raise PermissionError("invented-sensitive-path")
        return original(path, *args, **kwargs)

    target = (
        patch.object(Path, "read_text", unreadable)
        if stage == "manifest"
        else patch(
            MODULE + ".sha256_file",
            side_effect=OSError("invented-sensitive-path"),
            create=True,
        )
    )
    with target:
        error = refused(bundle, reason)
    assert error.__context__ is None
    assert error.__cause__ is None


def test_hardlinks_point_at_one_file(tmp_path):
    bundle = specimen(tmp_path)
    document = manifest(bundle)
    first, second = document["tables"]
    path = bundle / second["file"]
    path.unlink()
    path.hardlink_to(bundle / first["file"])
    second["sha256"] = first["sha256"]
    save_manifest(bundle, document)
    refused(bundle, "MANIFEST_INVALID")


@pytest.mark.parametrize("fault", [ValueError, RuntimeError])
def test_resolution_failures_are_closed(tmp_path, fault):
    bundle = specimen(tmp_path)
    with patch(
        MODULE + ".resolve_inside",
        side_effect=fault("invented-sensitive-path"),
        create=True,
    ):
        error = refused(bundle, "MANIFEST_INVALID")
    assert error.__cause__ is None
    assert error.__context__ is None
