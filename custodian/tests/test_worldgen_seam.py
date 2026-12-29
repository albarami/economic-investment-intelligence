"""Identifiers, named streams and the seeded bytes of this library."""

import pytest
from custodian.tests.test_worldgen_stock import stock_record

from eii_custodian.conformance.identifiers import classify
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream


def test_identifier_forms_and_continuation():
    for kind in ("E", "L", "G", "P"):
        sequence = IdentifierSequence("SYN-seed", kind)
        values = [sequence.next() for _ in range(130)]
        assert len(set(values)) == len(values)
        assert all(classify(kind, value) is None for value in values)
        state = sequence.state()
        resumed = IdentifierSequence("SYN-seed", kind, state)
        assert resumed.next() == sequence.next()
        assert values == [IdentifierSequence("SYN-seed", kind).next(), *values[1:]]


def test_stream_independence():
    left = stream("SYN-seed", "allocation")
    expected = [left.randrange(1000) for _ in range(20)]
    stream("SYN-seed", "future").randrange(1000)
    right = stream("SYN-seed", "allocation")
    assert expected == [right.randrange(1000) for _ in range(20)]
    assert expected != [
        stream("SYN-other", "allocation").randrange(1000) for _ in range(20)
    ]


def test_unknown_identifier_kind_is_refused():
    with pytest.raises(WorldRefusal) as caught:
        IdentifierSequence("SYN-seed", "X")
    assert str(caught.value) == "identifier_kind"


def test_invalid_continuation_and_exhaustion():
    seq = IdentifierSequence("SYN-seed", "E")
    state = seq.state()
    for key, value in [
        ("counter", -1),
        ("counter", True),
        ("kind", "P"),
        ("version", "other"),
        ("seed_hash", "bad"),
    ]:
        with pytest.raises(WorldRefusal) as caught:
            IdentifierSequence("SYN-seed", "E", {**state, key: value})
        assert str(caught.value) == "invalid_continuation"
    final = {**state, "counter": seq.domain}
    with pytest.raises(ValueError, match="depleted_domain"):
        IdentifierSequence("SYN-seed", "E", final).next()


def test_required_stream_names_are_distinct():
    from eii_custodian.worldgen.employment.streams import RNG_STREAMS

    names = (
        "establishment_ids",
        "legal_ids",
        "person_ids",
        "dormancy",
        "allocation",
        "nationality",
        "gender",
    )
    assert RNG_STREAMS == names
    draws = [
        tuple(stream("SYN-seed", name).getrandbits(128) for _ in range(3))
        for name in names
    ]
    assert len(set(draws)) == len(names)


def test_stock_seam_reproducible_and_tamper(tmp_path):
    from dataclasses import replace

    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.stock import (
        build_december_stock,
        read_december_stock,
    )

    args = stock_inputs(tmp_path)
    first = tmp_path / "one"
    second = tmp_path / "two"
    result = build_december_stock(
        *args, seed="SYN-seed", destination=first, input_record=stock_record(args[1])
    )
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in result.stock
    }
    reversed_args = (replace(args[0], rows=tuple(reversed(args[0].rows))), *args[1:])
    build_december_stock(
        *reversed_args,
        seed="SYN-seed",
        destination=second,
        input_record=stock_record(reversed_args[1]),
    )
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }
    # Hand-worked: the shared fixture places 7 workers.
    record = stock_record(args[1])
    assert (
        len(read_december_stock(first, register_keys, input_record=record).stock) == 7
    )
    path = first / "december_stock.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="seam_hash"):
        read_december_stock(first, register_keys, input_record=record)


@pytest.mark.parametrize(
    "plant", ["extra_file", "extra_salary_column", "sidecar", "order", "extra_sidecar"]
)
def test_seam_closedness(tmp_path, plant):
    import csv
    import hashlib
    import io
    import json

    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.stock import (
        build_december_stock,
        read_december_stock,
    )

    out = tmp_path / "out"
    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=out,
        input_record=stock_record(stock_inputs(tmp_path)[1]),
    )
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in result.stock
    }
    manifest_path = out / "december.json"
    manifest = json.loads(manifest_path.read_text())
    if plant == "extra_file":
        (out / "one_more.csv").write_text("forbidden")
    elif plant == "sidecar":
        manifest_path.write_bytes(manifest_path.read_bytes() + b"!")
    elif plant == "extra_sidecar":
        manifest["unknown"] = "SYN-value"
        manifest.pop("sha256")
        canonical = json.dumps(
            manifest, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        ).encode()
        manifest["sha256"] = hashlib.sha256(canonical).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
    else:
        path = out / "december_salary_targets.csv"
        rows = list(csv.reader(path.read_text().splitlines()))
        if plant == "order":
            rows = [rows[0], *reversed(rows[1:])]
        else:
            rows = [[*row, "SYN-extra"] for row in rows]
        handle = io.StringIO()
        csv.writer(handle, lineterminator="\n").writerows(rows)
        path.write_text(handle.getvalue())
        manifest["tables"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.pop("sha256")
        manifest["sha256"] = hashlib.sha256(
            json.dumps(
                manifest, sort_keys=True, ensure_ascii=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        read_december_stock(
            out, register_keys, input_record=stock_record(stock_inputs(tmp_path)[1])
        )


def test_seam_deeply_immutable(tmp_path):
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.stock import build_december_stock

    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(stock_inputs(tmp_path)[1]),
    )
    with pytest.raises(TypeError):
        result.stock[0]["person_id"] = "changed"
    with pytest.raises(TypeError):
        result.sidecar["continuation"]["P"]["counter"] = 0


def test_seeded_bytes_of_identifiers_and_streams():
    """Hold the first and second identifier of each kind, and each stream's first draw."""
    seed = "SYN-seed"
    expected_ids = {
        "E": ("SYN-E-7MQE8B", "SYN-E-XVEP5D"),
        "L": ("SYN-L-KX3R3R", "SYN-L-3PQ883"),
        "G": ("SYN-G-AFZY8Q", "SYN-G-P3120D"),
        "P": ("SYN-P-7WVJ2T3C", "SYN-P-P25WN42Q"),
    }
    for kind, (first, second) in expected_ids.items():
        sequence = IdentifierSequence(seed, kind)
        assert sequence.next() == first
        assert sequence.next() == second
    expected_draws = {
        "establishment_ids": 761183,
        "legal_ids": 388037,
        "person_ids": 607551,
        "dormancy": 207739,
        "allocation": 930259,
        "nationality": 287721,
    }
    for name, draw in expected_draws.items():
        assert stream(seed, name).randrange(1_000_000) == draw
