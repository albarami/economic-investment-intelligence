"""Invented captures only: pinned projection to archived award register inputs."""

import json
from dataclasses import replace

import pytest
from custodian.tests.test_register_tables import _stage
from custodian.tests.test_registers import commerce, inputs
from custodian.tests.test_registers import frame as register_frame
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.award_checks import match_register
from eii_custodian.publicdata.fetch.awards import read_registers
from eii_custodian.publicdata.fetch.snapshots import SnapshotError, read_snapshot
from eii_custodian.publicdata.registers.bundle import BUNDLE, PIN, load_bundle
from eii_custodian.publicdata.registers.contracts import RegisterError
from eii_custodian.publicdata.registers.handoff import (
    KEY,
    SOURCES,
    handoff_rows,
    main,
    publish_handoff,
)
from eii_custodian.publicdata.registers.provenance import digest

frame = register_frame


@pytest.fixture
def bundle(tmp_path, frame):
    _stage(tmp_path, tmp_path / "stage", frame)
    return load_bundle(tmp_path / BUNDLE, tmp_path / PIN, frame.cells)


def swap_rows(bundle, rows):
    return replace(
        bundle, tables={**bundle.tables, "pub_register_company": tuple(rows)}
    )


def test_h1_each_source_roundtrip(tmp_path, bundle):
    selections = publish_handoff(tmp_path, bundle)
    for source, selection in zip(SOURCES, selections, strict=True):
        expected = handoff_rows(bundle, source)
        rows, lineage = read_registers(tmp_path, [selection])
        assert rows == [
            {"registration": row["registration_number"], "name": row["name"]}
            for row in expected
        ]
        receipt = next(
            entry["receipt"]
            for entry in bundle.receipts
            if entry["use"] == "current" and entry["receipt"]["source_id"] == source
        )
        assert len(expected) == sum(
            row["source_id"] == source for row in bundle.tables["pub_register_company"]
        )
        assert lineage == [
            {
                "key": KEY.format(source=source),
                "identity": selection["identity"],
                "sha256": selection["identity"],
                "retrieved_utc": receipt["retrieved_utc"],
            }
        ]


def test_h4_blank_english_uses_other_stored_name(tmp_path, frame):
    card = commerce(name_en="")
    _stage(tmp_path, tmp_path / "stage", frame, biz_files=inputs(rows=[card]))
    bundle = load_bundle(tmp_path / BUNDLE, tmp_path / PIN, frame.cells)
    rows, _ = read_registers(tmp_path, publish_handoff(tmp_path, bundle))
    row = next(
        row for row in rows if row["registration"] == card["registration_number"]
    )
    assert row["name"] == card["name_ar"]
    profile = {"registration": "registration", "company": "name"}
    award = {"registration": row["registration"], "name": "  " + row["name"].upper()}
    report = match_register([award], profile, rows)
    assert report["matched"] == 1
    award["registration"] = "SYN-unmatched"
    assert (
        match_register([award], profile, rows)["rows"][0]["reason"]
        == "registration_unmatched"
    )


def test_h7_missing_chosen_name_refuses(bundle):
    row = {**bundle.tables["pub_register_company"][0], "name_en": " ", "name_ar": " "}
    with pytest.raises(RegisterError, match=r"^handoff_name_missing$"):
        handoff_rows(swap_rows(bundle, [row]), row["source_id"])


def test_h2_combined_roundtrip(tmp_path, bundle):
    selections = publish_handoff(tmp_path, bundle)
    rows, lineage = read_registers(tmp_path, selections)
    expected = [
        {"registration": row["registration_number"], "name": row["name"]}
        for source in SOURCES
        for row in handoff_rows(bundle, source)
    ]
    assert rows == expected
    assert [item["key"] for item in lineage] == [
        KEY.format(source=source) for source in SOURCES
    ]


def test_h3_equal_bytes_keep_identity(tmp_path, bundle):
    assert publish_handoff(tmp_path, bundle) == publish_handoff(tmp_path, bundle)


def test_h5_english_preferred(tmp_path, bundle):
    rows, _ = read_registers(tmp_path, publish_handoff(tmp_path, bundle))
    card = next(row for row in bundle.tables["pub_register_company"] if row["name_ar"])
    handed = next(
        row for row in rows if row["registration"] == card["registration_number"]
    )
    assert handed["name"] == card["name_en"]
    report = match_register(
        [{"registration": handed["registration"], "name": card["name_ar"]}],
        {"registration": "registration", "company": "name"},
        rows,
    )
    assert report["matched"] == 0
    assert report["unmatched"] == 1
    assert report["rows"][0]["reason"] == "name_mismatch"


def test_h6_blank_names_refuse_at_parse(frame):
    from eii_custodian.publicdata.registers.parse import parse

    with pytest.raises(RegisterError, match=r"^required_text$"):
        parse("biz_register", inputs(rows=[commerce(name_en="", name_ar="")]), frame)


@pytest.mark.parametrize("registration", ["", " ", None, 0])
def test_h8_blank_registration_refuses(bundle, registration):
    row = {
        **bundle.tables["pub_register_company"][0],
        "registration_number": registration,
    }
    with pytest.raises(RegisterError, match=r"^handoff_registration_missing$"):
        handoff_rows(swap_rows(bundle, [row]), row["source_id"])


@pytest.mark.parametrize("count", [0, 2])
def test_h9_exactly_one_current_receipt(tmp_path, bundle, count):
    current = next(
        entry
        for entry in bundle.receipts
        if entry["use"] == "current" and entry["receipt"]["source_id"] == SOURCES[0]
    )
    others = tuple(entry for entry in bundle.receipts if entry is not current)
    changed = replace(bundle, receipts=others + (current,) * count)
    with pytest.raises(RegisterError, match=r"^handoff_receipt_missing$"):
        publish_handoff(tmp_path, changed)


@pytest.mark.parametrize("kind", ["missing", "symlink", "file"])
def test_h10_invalid_cache(tmp_path, bundle, kind):
    cache = tmp_path / "cache"
    if kind == "symlink":
        cache.symlink_to(tmp_path, target_is_directory=True)
    elif kind == "file":
        cache.write_text("")
    with pytest.raises(RegisterError, match=r"^handoff_cache_invalid$"):
        publish_handoff(cache, bundle)


def arguments(tmp_path, frame):
    body = json.dumps(sorted(frame.cells)).encode()
    cells = tmp_path / "cells.json"
    cells.write_bytes(body)
    cache = tmp_path / "archive"
    cache.mkdir()
    return [
        "--bundle",
        str(tmp_path / BUNDLE),
        "--pin",
        str(tmp_path / PIN),
        "--frame-cells",
        str(cells),
        "--frame-sha256",
        digest(body),
        "--cache",
        str(cache),
    ]


def test_h11_wrong_frame_hash(tmp_path, frame, bundle, capsys):
    args = arguments(tmp_path, frame)
    args[args.index("--frame-sha256") + 1] = "0" * 64
    assert main(args) == 1
    assert capsys.readouterr() == ("", "frame_hash_mismatch\n")
    assert not list((tmp_path / "archive").iterdir())


def test_h12_cli_selections_only(tmp_path, frame, bundle, capsys):
    args = arguments(tmp_path, frame)
    assert main(args) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert len(captured.out.splitlines()) == 1
    selections = json.loads(captured.out)
    assert len(selections) == len(SOURCES)
    assert selections == publish_handoff(tmp_path / "archive", bundle)
    for card in bundle.tables["pub_register_company"]:
        for field in ("name_en", "name_ar", "registration_number"):
            if card[field]:
                assert card[field] not in captured.out


def test_h13_receipt_sidecars(tmp_path, bundle):
    selections = publish_handoff(tmp_path, bundle)
    for source, selection in zip(SOURCES, selections, strict=True):
        entry = next(
            entry
            for entry in bundle.receipts
            if entry["use"] == "current" and entry["receipt"]["source_id"] == source
        )
        snapshot = read_snapshot(tmp_path / selection["key"], selection["identity"])
        for field in (
            "source_id",
            "publisher",
            "dataset",
            "licence_id",
            "licence_basis",
            "retrieved_utc",
        ):
            assert snapshot.sidecar[field] == entry["receipt"][field]
        assert snapshot.sidecar["projection_manifest_sha256"] == bundle.manifest_sha256
        assert snapshot.sidecar["receipt_sha256"] == entry["receipt_sha256"]
        assert (
            snapshot.body
            == json.dumps(
                handoff_rows(bundle, source),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        )


def test_h14_duplicate_registration_stays_ambiguous(tmp_path, bundle):
    card = bundle.tables["pub_register_company"][0]
    changed = swap_rows(bundle, [card, {**card}])
    rows, _ = read_registers(tmp_path, publish_handoff(tmp_path, changed))
    assert len(rows) == 2
    assert rows[0] == rows[1]
    report = match_register(
        [{"registration": card["registration_number"], "name": card["name_en"]}],
        {"registration": "registration", "company": "name"},
        rows,
    )
    assert report["matched"] == 0
    assert report["unmatched"] == 1
    assert report["rows"][0]["reason"] == "registration_ambiguous"


@pytest.mark.parametrize("value", [None, 0, "", " \t"])
def test_missing_name_types(bundle, value):
    row = {
        **bundle.tables["pub_register_company"][0],
        "name_en": value,
        "name_ar": value,
    }
    with pytest.raises(RegisterError, match=r"^handoff_name_missing$"):
        handoff_rows(swap_rows(bundle, [row]), row["source_id"])


@pytest.mark.parametrize("cells", [{}, [True], [0, 0]])
def test_cli_frame_schema(tmp_path, frame, bundle, capsys, cells):
    args = arguments(tmp_path, frame)
    body = json.dumps(cells).encode()
    (tmp_path / "cells.json").write_bytes(body)
    args[args.index("--frame-sha256") + 1] = digest(body)
    assert main(args) == 1
    assert capsys.readouterr() == ("", "frame_schema\n")
    assert not list((tmp_path / "archive").iterdir())


def test_cli_parse_error(capsys):
    assert main([]) == 1
    assert capsys.readouterr() == ("", "register_arguments\n")


def test_cli_unexpected_failure(tmp_path, frame, bundle, capsys):
    args = arguments(tmp_path, frame)
    body = b"{"
    (tmp_path / "cells.json").write_bytes(body)
    args[args.index("--frame-sha256") + 1] = digest(body)
    assert main(args) == 1
    assert capsys.readouterr() == ("", "register_verification_failed\n")
    assert not list((tmp_path / "archive").iterdir())


def test_cli_snapshot_failure(tmp_path, frame, bundle, capsys, monkeypatch):
    def fail(*args):
        raise SnapshotError("snapshot_write_failed")

    monkeypatch.setattr(
        "eii_custodian.publicdata.registers.handoff.publish_snapshot", fail
    )
    assert main(arguments(tmp_path, frame)) == 1
    assert capsys.readouterr() == ("", "snapshot_write_failed\n")


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
@given(st.lists(st.sampled_from([None, "", " \t", commerce()["name_en"]]), max_size=12))
def test_generated_name_choices_preserve_cards(bundle, names):
    card = bundle.tables["pub_register_company"][0]
    cards = [
        {**card, "name_en": name, "name_ar": commerce()["name_ar"]} for name in names
    ]
    rows = handoff_rows(swap_rows(bundle, cards), card["source_id"])
    assert len(rows) == len(names)
    assert rows == [
        {
            "registration_number": card["registration_number"],
            "name": name
            if isinstance(name, str) and name.strip()
            else commerce()["name_ar"],
        }
        for name in names
    ]
