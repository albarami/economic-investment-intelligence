"""SYN-85 closed reader and SYN-06 parameter plants, all invented."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from eii_custodian.worldgen.employment.inputs import WorldRefusal

PACKAGE = Path(__file__).resolve().parents[1]
MANIFEST = PACKAGE / "worldgen/calibration_manifest.yaml"
SOURCE = "worldpop_qat_agesex"
KEY = "pop.within_zone_weight_agesex"


def document():
    return {
        "source_id": SOURCE,
        "period": "2025",
        "columns": ["grid_key", "lon", "lat", "weight"],
        "rows": [["wa_0_0", "1", "2", "14"]],
    }


def cache(tmp_path, doc=None, name="population_weights.json"):
    folder = tmp_path / "grids"
    folder.mkdir(exist_ok=True)
    body = (
        json.dumps(doc if doc is not None else document(), sort_keys=True) + "\n"
    ).encode()
    (folder / name).write_bytes(body)
    (folder / "manifest.json").write_text(
        json.dumps(
            {
                "collapsed": {
                    "file": name,
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "source_id": doc.get("source_id", SOURCE)
                    if isinstance(doc, dict)
                    else SOURCE,
                    "period": doc.get("period", "2025")
                    if isinstance(doc, dict)
                    else "2025",
                }
            }
        )
    )
    return tmp_path


def parameters():
    from eii_custodian.worldgen.population_weights import PopulationParameters

    return PopulationParameters(SOURCE, hashlib.sha256(b"SYN-manifest").hexdigest())


def test_reader_returns_weights_and_provenance(tmp_path):
    from decimal import Decimal

    from eii_custodian.worldgen.population_weights import read_weights

    result = read_weights(cache(tmp_path), parameters())
    assert result.rows[0].weight == Decimal("14")
    assert result.provenance.source_id == SOURCE
    assert result.provenance.period == "2025"
    assert result.provenance.manifest_sha256 == parameters().manifest_sha256
    assert (
        result.provenance.sha256
        == hashlib.sha256(
            (tmp_path / "grids/population_weights.json").read_bytes()
        ).hexdigest()
    )


@pytest.mark.parametrize("column", ["age_band", "sex", "gender", "share"])
def test_added_column_refused(tmp_path, column):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["columns"].append(column)
    with pytest.raises(WorldRefusal, match=r"^weight_columns$"):
        read_weights(cache(tmp_path, doc), parameters())


@pytest.mark.parametrize(
    "change,code",
    [
        ({"extra": "SYN"}, "weight_document"),
        ({"source_id": "SYN-other"}, "weight_source"),
        ({"period": "25"}, "weight_period"),
        ({"rows": [["wa_0_0", "1", "2"]]}, "weight_row"),
        ({"rows": [["SYN-cell", "1", "2", "1"]]}, "weight_key"),
    ],
)
def test_document_plants(tmp_path, change, code):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc.update(change)
    with pytest.raises(WorldRefusal, match=r"^" + code + "$"):
        read_weights(cache(tmp_path, doc), parameters())


@pytest.mark.parametrize("value", ["-1", "NaN", "Infinity", 14, "1e2"])
def test_invalid_weight_refused(tmp_path, value):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"][0][-1] = value
    with pytest.raises(WorldRefusal, match=r"^weight_value$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_repeated_cell_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"].append(doc["rows"][0].copy())
    with pytest.raises(WorldRefusal, match=r"^weight_duplicate$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_changed_byte_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/population_weights.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(WorldRefusal, match=r"^weight_hash$"):
        read_weights(tmp_path, parameters())


def test_uncollapsed_file_refused(tmp_path):
    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.grids.build import POPULATION_TABLE, build_grids
    from eii_custodian.worldgen.population_weights import read_weights

    row = _population_row()
    store(tmp_path, row, population_file(tmp_path / "SYN.tif").read_bytes())
    built = build_grids(tmp_path, (row,), {})
    # Materialize the actual uncollapsed table of the fixture build as JSON.
    rows = built.tables[POPULATION_TABLE]
    columns = list(rows[0])
    uncollapsed = {
        "source_id": SOURCE,
        "period": "2025",
        "columns": columns,
        "rows": [[str(row[column]) for column in columns] for row in rows],
    }
    folder = tmp_path / "grids"
    path = folder / "SYN-uncollapsed.json"
    path.write_text(json.dumps(uncollapsed))
    manifest = built.manifest
    manifest["collapsed"] = {
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "source_id": SOURCE,
        "period": "2025",
    }
    (folder / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match=r"^weight_columns$"):
        read_weights(tmp_path, parameters())


@pytest.mark.parametrize(
    "name", ["../outside.json", "sub/file.json", "..", "sub\\file.json"]
)
def test_path_not_plain_refused(tmp_path, name):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/manifest.json"
    doc = json.loads(path.read_bytes())
    doc["collapsed"]["file"] = name
    path.write_text(json.dumps(doc))
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


def test_no_manifest_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    with pytest.raises(WorldRefusal, match=r"^weight_manifest$"):
        read_weights(tmp_path, parameters())


def test_no_collapsed_key_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    (tmp_path / "grids/manifest.json").write_text("{}")
    with pytest.raises(WorldRefusal, match=r"^weight_manifest$"):
        read_weights(tmp_path, parameters())


def test_collapse_then_read_round_trip_gives_14(tmp_path):
    from decimal import Decimal

    from custodian.tests.test_population_collapse import specimen

    from eii_custodian.publicdata.grids.collapse import write_collapsed
    from eii_custodian.worldgen.population_weights import read_weights

    folder = tmp_path / "grids"
    item = write_collapsed(folder, specimen(), True, {})
    (folder / "manifest.json").write_text(json.dumps({"collapsed": item}))
    assert read_weights(tmp_path, parameters()).rows[0].weight == Decimal("14")


def test_the_real_manifest_holds_the_one_pop_entry():
    from eii_custodian.worldgen.population_weights import read_parameters

    assert read_parameters(MANIFEST).source_id == SOURCE
    assert "pop.within_zone_weight_source" not in yaml.safe_load(MANIFEST.read_bytes())


def test_coverage_policy_belongs_to_the_wage_reader(tmp_path):
    from eii_custodian.worldgen.population_weights import read_parameters

    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump({KEY: entry()}))
    expected = read_parameters(path)
    path.write_text(
        yaml.safe_dump(
            {
                KEY: entry(),
                "pop.coverage_exclusions": {"value": "reviewed_injected_policy"},
            }
        )
    )
    assert read_parameters(path) == expected


@pytest.mark.parametrize(
    "unknown", ["pop.coverage_exclusions_extra", "pop.coverage_exclusions.extra"]
)
def test_coverage_policy_lookalikes_are_still_unknown(tmp_path, unknown):
    from eii_custodian.worldgen.population_weights import read_parameters

    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump({KEY: entry(), unknown: {}}))
    with pytest.raises(WorldRefusal, match=r"^unknown_calibration$"):
        read_parameters(path)


def test_the_other_manifest_readers_still_pass():
    from eii_custodian.mobility.inputs import load_schedule
    from eii_custodian.worldgen.employment.inputs import read_parameters

    assert read_parameters(MANIFEST)
    assert load_schedule(MANIFEST)


def entry():
    return {
        "status": "ANCHORED",
        "value": SOURCE,
        "source_ids": [SOURCE],
        "kind": "Public",
    }


@pytest.mark.parametrize(
    "change,code",
    [
        ({"status": "ASSUMED"}, "invalid_calibration"),
        ({"source_ids": []}, "missing_calibration"),
        ({"value": "SYN-other"}, "input_reference"),
        ({"source_ids": ["SYN-other"]}, "input_reference"),
        ({"kind": "PRIVATE"}, "input_reference"),
        ({"value": "EII_REGISTER_FILE"}, "input_reference"),
        ({"age_band": "SYN"}, "invalid_calibration"),
    ],
)
def test_manifest_entry_plants(tmp_path, change, code):
    from eii_custodian.worldgen.population_weights import read_parameters

    block = entry()
    block.update(change)
    path = tmp_path / "calibration.yaml"
    path.write_text(
        yaml.safe_dump({**yaml.safe_load(MANIFEST.read_bytes()), KEY: block})
    )
    with pytest.raises(WorldRefusal, match=r"^" + code + "$"):
        read_parameters(path)


@pytest.mark.parametrize(
    "case,code",
    [
        ("duplicate", "duplicate_calibration"),
        ("absent", "missing_calibration"),
        ("unknown", "unknown_calibration"),
    ],
)
def test_manifest_key_plants(tmp_path, case, code):
    from eii_custodian.worldgen.population_weights import read_parameters

    doc = yaml.safe_load(MANIFEST.read_bytes())
    if case == "absent":
        del doc[KEY]
    if case == "unknown":
        doc["pop.unknown"] = {}
    text = yaml.safe_dump(doc)
    if case == "duplicate":
        text += yaml.safe_dump({KEY: entry()})
    path = tmp_path / "calibration.yaml"
    path.write_text(text)
    with pytest.raises(WorldRefusal, match=r"^" + code + "$"):
        read_parameters(path)


def check_fields(typ):
    from dataclasses import fields

    allowed = {
        "source_id",
        "manifest_sha256",
        "grid_key",
        "lon",
        "lat",
        "weight",
        "period",
        "sha256",
        "rows",
        "provenance",
        "zone",
        "cell",
        "kind",
        "total",
        "left_out_count",
        "left_out_weight",
    }
    for field in fields(typ):
        assert field.name in allowed
        assert not {"sex", "gender", "age"}.intersection(field.name.split("_"))


@pytest.mark.parametrize("name", ["age_band", "share_female"])
def test_output_field_plants(name):
    from dataclasses import make_dataclass

    with pytest.raises(AssertionError):
        check_fields(make_dataclass("Invented", [(name, str)]))


def test_reader_outputs_carry_no_protected_name_part(tmp_path):
    from eii_custodian.worldgen.population_weights import (
        BaseWeight,
        BaseWeights,
        PopulationParameters,
        Provenance,
        Weight,
        Weights,
    )

    for typ in (
        BaseWeight,
        BaseWeights,
        PopulationParameters,
        Provenance,
        Weight,
        Weights,
    ):
        check_fields(typ)
    from custodian.tests.test_population_collapse import specimen

    from eii_custodian.publicdata.grids.collapse import write_collapsed

    write_collapsed(tmp_path, specimen(), True, {})
    written = json.loads((tmp_path / "population_weights.json").read_bytes())
    assert set(written) == {"source_id", "period", "columns", "rows"}
    assert written["columns"] == ["grid_key", "lon", "lat", "weight"]


def test_reader_source_imports_no_uncollapsed_reader(tmp_path):
    from custodian.tests.test_population_grid_uncollapsed_guard import scan_source

    path = PACKAGE / "src/eii_custodian/worldgen/population_weights.py"
    assert scan_source(path.read_text()) == []
    plant = tmp_path / "SYN-reader.py"
    plant.write_text(
        "import eii_custodian.publicdata.grids.population", encoding="utf-8"
    )
    assert scan_source(plant.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "change,code",
    [
        ({"period": 2025}, "weight_period"),
        ({"rows": {}}, "weight_row"),
        ({"rows": ["abcd"]}, "weight_row"),
        ({"rows": [[1, "1", "2", "3"]]}, "weight_key"),
    ],
)
def test_closed_reader_type_plants(tmp_path, change, code):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc.update(change)
    with pytest.raises(WorldRefusal, match="^" + code + "$"):
        read_weights(cache(tmp_path, doc), parameters())


@pytest.mark.parametrize("target", ["manifest", "file"])
def test_cache_symlink_escape(tmp_path, target):
    from eii_custodian.worldgen.population_weights import read_weights

    root = tmp_path / "cache"
    root.mkdir()
    cache(root)
    outside = tmp_path / "SYN-outside.json"
    outside.write_text("{}")
    path = (
        root
        / "grids"
        / ("manifest.json" if target == "manifest" else "population_weights.json")
    )
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(root, parameters())


@pytest.mark.parametrize("value", [None, [], "SYN"])
def test_collapsed_manifest_shape(tmp_path, value):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    (tmp_path / "grids/manifest.json").write_text(json.dumps({"collapsed": value}))
    with pytest.raises(WorldRefusal, match=r"^weight_manifest$"):
        read_weights(tmp_path, parameters())


def test_document_must_be_object(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    with pytest.raises(WorldRefusal, match=r"^weight_document$"):
        read_weights(cache(tmp_path, []), parameters())


def test_document_list_of_keys_is_not_an_object(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    with pytest.raises(WorldRefusal, match=r"^weight_document$"):
        read_weights(cache(tmp_path, list(document())), parameters())


@pytest.mark.parametrize(
    "doc,code", [(None, "invalid_calibration"), ({KEY: "SYN"}, "invalid_calibration")]
)
def test_parameter_shapes(tmp_path, doc, code):
    from eii_custodian.worldgen.population_weights import read_parameters

    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump(doc))
    with pytest.raises(WorldRefusal, match="^" + code + "$"):
        read_parameters(path)


@pytest.mark.parametrize("field", ["range", "sweep", "rule"])
def test_parameter_optional_fields_and_canonical_hash(tmp_path, field):
    from eii_custodian.worldgen.population_weights import read_parameters

    block = {**entry(), field: "SYN"}
    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump({KEY: block, "unrelated": "SYN"}))
    expected = json.dumps({KEY: block}, sort_keys=True, separators=(",", ":")).encode()
    assert read_parameters(path).manifest_sha256 == hashlib.sha256(expected).hexdigest()


@pytest.mark.parametrize("name", [None, 1, "", "."])
def test_invalid_file_name_types(tmp_path, name):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["collapsed"]["file"] = name
    path.write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


def test_manifest_must_be_object(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    (tmp_path / "grids/manifest.json").write_text("[]")
    with pytest.raises(WorldRefusal, match=r"^weight_manifest$"):
        read_weights(tmp_path, parameters())


@pytest.mark.parametrize(
    "name", ["sub/file.json", "../SYN-copy.json", "sub\\file.json"]
)
def test_existing_nonplain_name_still_refused(tmp_path, name):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    folder = tmp_path / "grids"
    body = (folder / "population_weights.json").read_bytes()
    target = folder / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(body)
    path = folder / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["collapsed"]["file"] = name
    path.write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


def test_hashed_invalid_json_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    body = b"{"
    (tmp_path / "grids/population_weights.json").write_bytes(body)
    path = tmp_path / "grids/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["collapsed"]["sha256"] = hashlib.sha256(body).hexdigest()
    path.write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match=r"^weight_document$"):
        read_weights(tmp_path, parameters())


def test_null_parameter_entry(tmp_path):
    from eii_custodian.worldgen.population_weights import read_parameters

    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump({KEY: None}))
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_parameters(path)


@pytest.mark.parametrize("body", [None, b"key: ["])
def test_missing_or_invalid_calibration_file(tmp_path, body):
    from eii_custodian.worldgen.population_weights import read_parameters

    path = tmp_path / "calibration.yaml"
    if body is not None:
        path.write_bytes(body)
    with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
        read_parameters(path)


def test_missing_collapsed_file_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    (tmp_path / "grids/population_weights.json").unlink()
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


def test_zero_weight_reads_and_negative_refuses(tmp_path):
    from decimal import Decimal

    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"][0][-1] = "0"
    assert read_weights(cache(tmp_path, doc), parameters()).rows[0].weight == Decimal(0)
    doc["rows"][0][-1] = "-1"
    with pytest.raises(WorldRefusal, match=r"^weight_value$"):
        read_weights(cache(tmp_path, doc), parameters())


@pytest.mark.parametrize("column", [1, 2])
@pytest.mark.parametrize("value", ["1e2", 1, "NaN", "Infinity"])
def test_coordinate_plain_decimal_required(tmp_path, column, value):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"][0][column] = value
    with pytest.raises(WorldRefusal, match=r"^weight_value$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_column_order_required(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["columns"] = ["grid_key", "lat", "lon", "weight"]
    with pytest.raises(WorldRefusal, match=r"^weight_columns$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_grid_key_suffix_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"][0][0] = "wa_0_0SYN"
    with pytest.raises(WorldRefusal, match=r"^weight_key$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_year_suffix_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["period"] = "2025SYN"
    with pytest.raises(WorldRefusal, match=r"^weight_period$"):
        read_weights(cache(tmp_path, doc), parameters())


def test_zero_rows_read(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    doc = document()
    doc["rows"] = []
    assert read_weights(cache(tmp_path, doc), parameters()).rows == ()


def test_nul_file_name_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["collapsed"]["file"] = "SYN\x00.json"
    path.write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("period", "2024", "weight_period"),
        ("source_id", "SYN-other", "weight_source"),
    ],
)
def test_recorded_provenance_mismatch_refused(tmp_path, field, value, code):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["collapsed"][field] = value
    path.write_text(json.dumps(manifest))
    with pytest.raises(WorldRefusal, match="^" + code + "$"):
        read_weights(tmp_path, parameters())


def test_parameter_hash_is_canonical_across_mapping_order(tmp_path):
    from eii_custodian.worldgen.population_weights import read_parameters

    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    block = entry()
    first.write_text(yaml.safe_dump({KEY: block}, sort_keys=False))
    second.write_text(
        yaml.safe_dump({KEY: dict(reversed(block.items()))}, sort_keys=False)
    )
    expected = hashlib.sha256(
        json.dumps({KEY: block}, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert read_parameters(first).manifest_sha256 == expected
    assert read_parameters(second).manifest_sha256 == expected


@pytest.mark.parametrize("name", ["XX.XX", "XX..XX"])
def test_plain_dotted_file_names_are_read(tmp_path, name):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path, name=name)
    assert read_weights(tmp_path, parameters()).rows[0].grid_key == "wa_0_0"


def test_base_weights_preserve_more_than_default_precision():
    from decimal import Decimal

    from custodian.tests.test_population_weights_frame import frame, weights

    from eii_custodian.worldgen.population_weights import Weight, Weights, base_weights

    source = Weights(
        (
            Weight(
                "wa_0_0",
                Decimal("1"),
                Decimal("2"),
                Decimal("1000000000000000000000000000000"),
            ),
            Weight("wa_0_1", Decimal("1"), Decimal("2"), Decimal("1")),
        ),
        weights().provenance,
    )
    result = base_weights(source, frame())
    assert result.total == Decimal("1000000000000000000000000000001")
    assert result.rows[0].weight == Decimal("1000000000000000000000000000001")


def test_multiple_outside_cells_accumulate_count_and_weight():
    from decimal import Decimal

    from custodian.tests.test_population_weights_frame import frame, weights

    from eii_custodian.worldgen.population_weights import Weight, Weights, base_weights

    source = weights(True)
    source = Weights(
        (*source.rows, Weight("wa_1_1", Decimal("30"), Decimal("30"), Decimal("7"))),
        source.provenance,
    )
    result = base_weights(source, frame())
    assert result.left_out_count == 2
    assert result.left_out_weight == Decimal("11")


def test_base_weights_have_residence_kind():
    from custodian.tests.test_population_weights_frame import frame, weights

    from eii_custodian.worldgen.population_weights import base_weights

    result = base_weights(weights(), frame())
    assert result.rows[0].kind == "residence"


def test_manifest_resolution_failure_refused(tmp_path, monkeypatch):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    resolve = Path.resolve

    def unresolved(path):
        if path.name == "manifest.json":
            raise OSError("SYN-unresolved")
        return resolve(path)

    monkeypatch.setattr(Path, "resolve", unresolved)
    with pytest.raises((OSError, WorldRefusal)) as caught:
        read_weights(tmp_path, parameters())
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "weight_path"


def test_symlink_to_sibling_of_grids_refused(tmp_path):
    from eii_custodian.worldgen.population_weights import read_weights

    cache(tmp_path)
    path = tmp_path / "grids/population_weights.json"
    sibling = path.rename(tmp_path / "SYN-copy.json")
    path.symlink_to(sibling)
    with pytest.raises(WorldRefusal, match=r"^weight_path$"):
        read_weights(tmp_path, parameters())


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("yaml", "missing_calibration"),
        ("sequence", "invalid_calibration"),
        ("absent", "missing_calibration"),
        ("manifest", "weight_manifest"),
        ("entry", "weight_manifest"),
        ("file", "weight_path"),
        ("body", "weight_document"),
    ],
)
def test_reader_errors_never_expose_parser_or_path_details(tmp_path, fault, reason):
    from eii_custodian.worldgen.population_weights import read_parameters, read_weights

    cache(tmp_path)
    folder = tmp_path / "grids"
    manifest = folder / "manifest.json"
    path = folder / "population_weights.json"
    calibration = tmp_path / "calibration.yaml"
    bad_yaml = {"yaml": b"\xff", "sequence": b"[]", "absent": b"{}"}
    if fault in bad_yaml:
        calibration.write_bytes(bad_yaml[fault])
    elif fault == "manifest":
        manifest.write_bytes(b"\xff")
    elif fault == "entry":
        manifest.write_bytes(b"{}")
    elif fault == "file":
        path.unlink()
    else:
        path.write_bytes(b"\xff")
        doc = json.loads(manifest.read_bytes())
        doc["collapsed"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(doc), encoding="utf-8")

    with pytest.raises((OSError, ValueError, KeyError, yaml.YAMLError)) as caught:
        if fault in bad_yaml:
            read_parameters(calibration)
        else:
            read_weights(tmp_path, parameters())
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == reason
