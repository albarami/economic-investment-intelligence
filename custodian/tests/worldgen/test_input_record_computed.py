"""Computed provenance on invented anchors, lists and result digests only."""

import json
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from typing import Any

import pytest
from custodian.tests.worldgen import test_input_record as invented
from custodian.tests.worldgen.test_calibration_manifest_gate import anchor
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen import input_record as records
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.computed_part import ComputedEntryRecord
from eii_custodian.worldgen.sealed import canonical, sha256

MARK = "invented-computed-private-marker"
RESULT = (MARK + "-result").encode()
LIST = (MARK + "-reviewed-list").encode()


def source(name: str) -> PublicAnchor:
    original = anchor(name)
    payload = (MARK + "-payload-" + name).encode()
    fields = json.loads(original.receipt)
    fields["sha256"] = sha256(payload)
    return replace(
        original, payload=payload, sha256=sha256(payload), receipt=canonical(fields)
    )


FIRST, SECOND = source("invented_first"), source("invented_second")
ROW = ComputedEntryRecord(
    key=MARK,
    computed_by="invented_shape",
    computed_version="invented.v1",
    unit="dimensionless_share",
    sources=(FIRST, SECOND),
    reviewed_list_sha256=sha256(LIST),
    result_sha256=sha256(RESULT),
)
PUBLIC = (
    ("/public/first.json", FIRST.sha256),
    ("/public/second.json", SECOND.sha256),
    ("/public/reviewed.yaml", sha256(LIST)),
)


def build(**changes: Any) -> records.UnsignedInputRecord:
    args = {"public_files": PUBLIC, "computed_entries": (ROW,)}
    args.update(changes)
    return invented.build(**args)


def document() -> dict[str, Any]:
    return json.loads(records.to_bytes(build()))


def read(item: dict[str, Any], *, keep_identity: bool = False) -> Any:
    if keep_identity:
        return records.from_bytes(canonical(item), roots=invented.ROOTS)
    item = dict(item)
    item.pop("build_identity_sha256", None)
    return records.from_bytes(invented.encode(item), roots=invented.ROOTS)


def test_t1_exact_computed_item() -> None:
    expected = {
        "key": MARK,
        "computed_by": "invented_shape",
        "computed_version": "invented.v1",
        "unit": "dimensionless_share",
        "sources": [
            {
                "source_id": "invented_first",
                "file_key": "invented_first/first",
                "publisher": "Invented publisher",
                "dataset": "Invented dataset",
                "licence": "Invented test licence",
                "retrieved_on": "2026-11-19",
                "sha256": FIRST.sha256,
            },
            {
                "source_id": "invented_second",
                "file_key": "invented_second/first",
                "publisher": "Invented publisher",
                "dataset": "Invented dataset",
                "licence": "Invented test licence",
                "retrieved_on": "2026-11-19",
                "sha256": SECOND.sha256,
            },
        ],
        "reviewed_list_sha256": sha256(LIST),
        "result_sha256": sha256(RESULT),
    }
    assert document()["computed_entries"] == [expected]
    assert records.to_bytes(build()) == invented.encode(
        {
            **invented.parts(),
            "public_files": sorted(PUBLIC),
            "computed_entries": [expected],
        }
    )


def test_t2_absent() -> None:
    assert json.loads(records.to_bytes(invented.build())).get("computed_entries") == (
        records.ABSENT
    )
    assert document()["computed_entries"][0]["reviewed_list_sha256"] == sha256(LIST)
    absent_list = build(
        computed_entries=(replace(ROW, reviewed_list_sha256=records.ABSENT),)
    )
    assert (
        json.loads(records.to_bytes(absent_list))["computed_entries"][0][
            "reviewed_list_sha256"
        ]
        == records.ABSENT
    )


@pytest.mark.parametrize("value", [(), [], None, {}, "", True, (None,)])
def test_t2_empty_or_wrong_handoff(value: Any) -> None:
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=value)


def test_t3_row_container_and_type() -> None:
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=[ROW])
    lookalike = SimpleNamespace(
        **{field: getattr(ROW, field) for field in ROW.__dataclass_fields__}
    )
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=(lookalike,))


def test_t3_anchor_type() -> None:
    class DerivedAnchor(PublicAnchor):
        pass

    derived = DerivedAnchor(
        **{field: getattr(FIRST, field) for field in FIRST.__dataclass_fields__}
    )
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=(replace(ROW, sources=(derived, SECOND)),))


def test_t2_order() -> None:
    later = replace(ROW, key="zz_invented")
    body = records.to_bytes(build(computed_entries=(ROW, later)))
    assert records.to_bytes(build(computed_entries=(later, ROW))) == body
    assert [row["key"] for row in json.loads(body)["computed_entries"]] == [
        MARK,
        "zz_invented",
    ]


@pytest.mark.parametrize("field", ["payload", "receipt"])
@pytest.mark.parametrize("index", [0, 1])
def test_t3_verifies_every_source(field: str, index: int) -> None:
    sources = list(ROW.sources)
    sources[index] = replace(sources[index], **{field: (MARK + "-damaged").encode()})
    with invented.closed_raises(match="^RECORD_BINDING$") as caught:
        build(computed_entries=(replace(ROW, sources=tuple(sources)),))
    invented.assert_closed(caught.value, "RECORD_BINDING")


@pytest.mark.parametrize("index", [0, 1, 2])
def test_t3_public_membership(index: int) -> None:
    files = tuple(row for n, row in enumerate(PUBLIC) if n != index)
    with invented.closed_raises(match="^RECORD_BINDING$"):
        build(public_files=files)


def test_t3_public_absent() -> None:
    with invented.closed_raises(match="^RECORD_BINDING$"):
        build(public_files=records.ABSENT)


def test_t3_other_parts_do_not_prove_public_membership() -> None:
    with invented.closed_raises(match="^RECORD_BINDING$"):
        build(public_files=PUBLIC[1:], group_list=("/world/groups.json", FIRST.sha256))


def test_t3_duplicate_key() -> None:
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=(ROW, ROW))


@pytest.mark.parametrize("sources", [(), [], [FIRST, SECOND], (None,), (FIRST, FIRST)])
def test_t3_sources_shape(sources: Any) -> None:
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=(replace(ROW, sources=sources),))


@pytest.mark.parametrize("field", ["key", "computed_by", "computed_version", "unit"])
@pytest.mark.parametrize("value", ["", "  ", None, True, []])
def test_t3_text_fields(field: str, value: Any) -> None:
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        build(computed_entries=(replace(ROW, **{field: value}),))


@pytest.mark.parametrize("field", ["reviewed_list_sha256", "result_sha256"])
@pytest.mark.parametrize("value", [None, "", "g" * 64, "A" * 64, True, []])
def test_t3_digest_fields(field: str, value: Any) -> None:
    with invented.closed_raises(match="^RECORD_DIGEST$"):
        build(computed_entries=(replace(ROW, **{field: value}),))


def test_t3_absent_result_refused() -> None:
    with invented.closed_raises(match="^RECORD_DIGEST$"):
        build(computed_entries=(replace(ROW, result_sha256=records.ABSENT),))


def test_t4_roundtrip() -> None:
    body = records.to_bytes(build())
    assert records.to_bytes(records.from_bytes(body, roots=invented.ROOTS)) == body


@pytest.mark.parametrize(
    "path",
    [
        ("key",),
        ("computed_by",),
        ("computed_version",),
        ("unit",),
        ("reviewed_list_sha256",),
        ("result_sha256",),
        *(
            ("sources", n, field)
            for n in (0, 1)
            for field in (
                "source_id",
                "file_key",
                "publisher",
                "dataset",
                "licence",
                "retrieved_on",
                "sha256",
            )
        ),
    ],
)
def test_t4_each_field_binds_identity(path: tuple[Any, ...]) -> None:
    item = document()
    selected = item["computed_entries"][0]
    for part in path[:-1]:
        selected = selected[part]
    old = selected[path[-1]]
    if path[-1] in {"reviewed_list_sha256", "result_sha256", "sha256"}:
        changed = ("a" if old[0] != "a" else "b") + old[1:]
    elif path[-1] == "retrieved_on":
        changed = old[:-1] + "8"
    elif path[-1] == "file_key":
        changed = old + "/other"
    else:
        changed = "x" + old[1:]
    selected[path[-1]] = changed
    code = {
        "reviewed_list_sha256": "RECORD_BINDING",
        "sha256": "RECORD_BINDING",
        # The source no longer begins the key of its file.
        "source_id": "RECORD_SHAPE",
    }.get(path[-1], "RECORD_IDENTITY")
    with invented.closed_raises(match=f"^{code}$"):
        read(item, keep_identity=True)


@pytest.mark.parametrize("field", list(ROW.__dataclass_fields__))
@pytest.mark.parametrize("operation", ["extra", "missing"])
def test_t4_item_closed(field: str, operation: str) -> None:
    item = document()
    row = item["computed_entries"][0]
    if operation == "missing":
        del row[field]
    else:
        row["unexpected_" + field] = MARK
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        read(item)


@pytest.mark.parametrize(
    "field",
    [
        "source_id",
        "file_key",
        "publisher",
        "dataset",
        "licence",
        "retrieved_on",
        "sha256",
    ],
)
@pytest.mark.parametrize("operation", ["extra", "missing"])
def test_t4_source_closed(field: str, operation: str) -> None:
    item = document()
    row = item["computed_entries"][0]["sources"][0]
    if operation == "missing":
        del row[field]
    else:
        row["unexpected_" + field] = MARK
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        read(item)


WIRE_FAULTS = (
    (("computed_entries",), [], "RECORD_SHAPE"),
    (("computed_entries",), None, "RECORD_SHAPE"),
    (("computed_entries", 0), None, "RECORD_SHAPE"),
    (("computed_entries", 0, "sources"), [], "RECORD_SHAPE"),
    (("computed_entries", 0, "sources"), None, "RECORD_SHAPE"),
    (("computed_entries", 0, "sources", 0), None, "RECORD_SHAPE"),
    (("computed_entries", 0, "sources", 0, "publisher"), " ", "RECORD_SHAPE"),
    (("computed_entries", 0, "sources", 0, "dataset"), None, "RECORD_SHAPE"),
    (("computed_entries", 0, "sources", 0, "file_key"), "other/x", "RECORD_SHAPE"),
    (
        ("computed_entries", 0, "sources", 0, "retrieved_on"),
        "not-a-date",
        "RECORD_SHAPE",
    ),
    (
        ("computed_entries", 0, "sources", 0, "retrieved_on"),
        "2026" + "1119",
        "RECORD_SHAPE",
    ),
    (("computed_entries", 0, "sources", 0, "sha256"), None, "RECORD_DIGEST"),
    (("public_files",), records.ABSENT, "RECORD_BINDING"),
)


@pytest.mark.parametrize(("path", "value", "code"), WIRE_FAULTS)
def test_t4_wire_faults(path: tuple[Any, ...], value: Any, code: str) -> None:
    item = document()
    selected = item
    for part in path[:-1]:
        selected = selected[part]
    selected[path[-1]] = value
    with invented.closed_raises(match=f"^{code}$"):
        read(item)


@pytest.mark.parametrize(
    "fault", ["key", "source", "source_hash", "list_hash", "order"]
)
def test_t4_wire_relations(fault: str) -> None:
    item = document()
    row = item["computed_entries"][0]
    code = "RECORD_SHAPE"
    if fault == "key":
        item["computed_entries"].append(dict(row))
    elif fault == "source":
        row["sources"].append(dict(row["sources"][0]))
    elif fault == "source_hash":
        row["sources"][0]["sha256"] = invented.D
        code = "RECORD_BINDING"
    elif fault == "list_hash":
        row["reviewed_list_sha256"] = invented.D
        code = "RECORD_BINDING"
    else:
        earlier = dict(row, key="aa_invented")
        item["computed_entries"].append(earlier)
        code = "RECORD_IDENTITY"
    with invented.closed_raises(match=f"^{code}$"):
        read(item)


def test_t4_version() -> None:
    assert records.VERSION == "unsigned-world-input-record.v2"
    item = document()
    item["version"] = "unsigned-world-input-record.v1"
    with invented.closed_raises(match="^RECORD_SHAPE$"):
        read(item)


def test_t4_reader_does_not_claim_payload_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = records.to_bytes(build())

    def unavailable(self: PublicAnchor) -> None:
        raise AssertionError("reader has no anchor payload")

    monkeypatch.setattr(PublicAnchor, "verify", unavailable)
    assert records.to_bytes(records.from_bytes(body, roots=invented.ROOTS)) == body


def test_t5_compare() -> None:
    original = build()
    assert records.compare(original, build()) == "equal"
    changed = build(computed_entries=(replace(ROW, result_sha256=invented.D),))
    assert records.compare(original, changed) == "not equal"
    assert original.build_identity_sha256 != changed.build_identity_sha256


def test_t6_hidden() -> None:
    assert repr(ROW) == "ComputedEntryRecord()"
    assert str(ROW) == "ComputedEntryRecord()"
    with pytest.raises(FrozenInstanceError):
        ROW.unit = "changed"  # type: ignore[misc]
    body = records.to_bytes(build())
    for hidden in (
        FIRST.payload,
        SECOND.payload,
        FIRST.receipt,
        SECOND.receipt,
        RESULT,
        LIST,
    ):
        assert hidden not in body
        assert hidden.decode() not in repr(ROW)
        assert hidden.decode() not in repr(build())
    with invented.closed_raises() as caught:
        build(computed_entries=(ROW, ROW))
    assert MARK not in str(caught.value) + repr(caught.value) + repr(caught.value.args)
    invented.assert_closed(caught.value, "RECORD_SHAPE")


@given(
    st.lists(
        st.text(alphabet="abcdef", min_size=1, max_size=15),
        min_size=1,
        max_size=8,
        unique=True,
    ),
    st.booleans(),
)
def test_t7_generated_order_and_roundtrip(keys: list[str], list_present: bool) -> None:
    rows = tuple(
        replace(
            ROW,
            key=key,
            reviewed_list_sha256=sha256(LIST) if list_present else records.ABSENT,
        )
        for key in keys
    )
    body = records.to_bytes(build(computed_entries=rows))
    assert records.to_bytes(build(computed_entries=tuple(reversed(rows)))) == body
    assert [row["key"] for row in json.loads(body)["computed_entries"]] == sorted(keys)
    assert records.to_bytes(records.from_bytes(body, roots=invented.ROOTS)) == body
