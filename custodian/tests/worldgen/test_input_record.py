"""Unsigned records on invented bytes only; no cache or real input is read."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen import input_record as record_module
from eii_custodian.worldgen.calibration.groups import ConfirmedGroups
from eii_custodian.worldgen.scenario import AdmittedScenario
from eii_custodian.worldgen.sealed import REFUSALS, SealedWorldError, refuse

ROOTS = frozenset({"calibration", "public", "scenario", "world"})
NEW_CODES = frozenset(
    {
        "RECORD_SHAPE",
        "RECORD_DIGEST",
        "RECORD_COMMIT",
        "RECORD_SEED",
        "RECORD_SCALE",
        "RECORD_BINDING",
        "RECORD_PLACE",
        "RECORD_COMMAND",
        "RECORD_PLACE_TWICE",
        "RECORD_IDENTITY",
        "RECORD_OPENED_EXTRA",
        "RECORD_OPENED_MISSING",
        "RECORD_OPENED_CHANGED",
    }
)
OLD_CODES = frozenset(
    {
        "WORLD_INPUT",
        "WORLD_NAME_INVENTORY",
        "SPEC_HISTORY",
        "SPEC_NOT_BEFORE_RUN",
        "SPEC_CHANGED",
        "SCENARIO_SHAPE",
        "SCENARIO_COMMITMENT",
        "SCENARIO_CACHE",
        "SCENARIO_EXCLUDED_CELL",
        "SCENARIO_EGRESS",
    }
)
A, B, C, D, E, F = (letter * 64 for letter in "abcdef")
PLAIN = hashlib.sha256(b"{}").hexdigest()
SEED = "invented-seed-secret"
COMMIT = "d" * 40
SCENARIO = AdmittedScenario("W0", SEED, "sealed-world.v1", PLAIN, C, b"{}", ())
GROUPS = ConfirmedGroups(
    ("secret_group",), "secret_group", ("secret_activity",), F, A, E
)

# The complete wire form is written by hand, independently of the module's encoder.
INPUT_BYTES = (
    '{"calibration_manifest":["/world/manifest.json","' + B + '"],'
    '"calibration_set":{"companies":["/calibration/companies.csv","' + B + '"],'
    '"declaration":["/calibration/declared_format.json","' + F + '"],'
    '"gender_mix":"absent",'
    '"nationality_mix":["/calibration/nationality_mix.csv","' + A + '"],'
    '"salary_spread":"absent",'
    '"workforce":["/calibration/workforce.csv","' + C + '"]},'
    '"code_commit":"' + COMMIT + '",'
    '"command":["bwrap","--ro-bind","/calibration","/calibration","--chdir","/"],'
    '"computed_entries":"absent",'
    '"group_list":["/world/groups.json","' + B + '"],'
    '"groups":{"declaration_sha256":"' + F + '","mix_sha256":"' + A + '",'
    '"status":"passed","words_sha256":"' + E + '"},'
    '"public_files":[["/public/words.csv","' + E + '"],["/public/z.csv","' + A + '"]],'
    '"scale":"1/2",'
    '"scenario_commitment":["/scenario/commitment.json","' + C + '"],'
    '"scenario_plaintext":["/scenario/world.json","' + PLAIN + '"],'
    '"seed":"' + SEED + '","version":"unsigned-world-input-record.v2"}'
).encode()
IDENTITY = hashlib.sha256(INPUT_BYTES).hexdigest()
EXACT_BYTES = (
    b'{"build_identity_sha256":"' + IDENTITY.encode() + b'",' + INPUT_BYTES[1:]
)


def parts() -> dict[str, Any]:
    return json.loads(INPUT_BYTES)


def encode(document: dict[str, Any], identity: str | None = None) -> bytes:
    def dump(value: object) -> bytes:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode()

    document = dict(document)
    document["build_identity_sha256"] = (
        identity or hashlib.sha256(dump(document)).hexdigest()
    )
    return dump(document)


def build(**changes: Any) -> record_module.UnsignedInputRecord:
    args: dict[str, Any] = {
        "command": tuple(parts()["command"]),
        "public_files": tuple(tuple(row) for row in parts()["public_files"]),
        "computed_entries": record_module.ABSENT,
        "calibration_manifest": ("/world/manifest.json", B),
        "scenario": SCENARIO,
        "scenario_places": ("/scenario/world.json", "/scenario/commitment.json"),
        "code_commit": COMMIT,
        "seed": SEED,
        "calibration_set": tuple(
            (role, tuple(value) if isinstance(value, list) else value)
            for role, value in parts()["calibration_set"].items()
        ),
        "groups": GROUPS,
        "group_list": ("/world/groups.json", B),
        "scale": Fraction(1, 2),
        "roots": ROOTS,
    }
    args.update(changes)
    return record_module.build_identity(**args)


def read(document: dict[str, Any]) -> record_module.UnsignedInputRecord:
    return record_module.from_bytes(encode(document), roots=ROOTS)


def opened() -> tuple[tuple[str, str], ...]:
    document = parts()
    files = list(document["public_files"])
    files += [
        document[key]
        for key in (
            "calibration_manifest",
            "scenario_plaintext",
            "scenario_commitment",
            "group_list",
        )
    ]
    files += [row for row in document["calibration_set"].values() if row != "absent"]
    return tuple(tuple(row) for row in files)


@contextmanager
def closed_raises(*, match: str | None = None) -> Iterator[Any]:
    """Assert unexpected native exceptions as contract defects too."""
    with pytest.raises(Exception) as caught:
        yield caught
    assert isinstance(caught.value, SealedWorldError)
    if match is not None:
        assert re.fullmatch(match, str(caught.value)) is not None


def assert_closed(error: BaseException, code: str) -> None:
    assert isinstance(error, SealedWorldError)
    seen: set[int] = set()
    pending = [error]
    while pending:
        current = pending.pop()
        assert id(current) not in seen
        seen.add(id(current))
        shown = str(current) + repr(current) + repr(current.args)
        for token in (
            A,
            B,
            C,
            D,
            E,
            F,
            PLAIN,
            SEED,
            COMMIT,
            "secret_group",
            "secret_activity",
            "/",
            "bwrap",
            "nationality_mix",
            "outside",
        ):
            assert token not in shown
        assert current.args == (code,)
        for linked in (current.__cause__, current.__context__):
            if linked is not None:
                pending.append(linked)
    assert error.__cause__ is None
    assert error.__context__ is None


def test_t1_exact_bytes_and_back() -> None:
    record = build()
    assert record_module.to_bytes(record) == EXACT_BYTES
    restored = record_module.from_bytes(EXACT_BYTES, roots=ROOTS)
    assert record_module.to_bytes(restored) == EXACT_BYTES
    assert restored.build_identity_sha256 == IDENTITY
    with pytest.raises(FrozenInstanceError):
        record._body = b"changed"


@pytest.mark.parametrize(
    "code", [*sorted(NEW_CODES | OLD_CODES), "unrecognised-secret"]
)
def test_t2_refusal_codes(code: str) -> None:
    expected = code if code in NEW_CODES | OLD_CODES else "WORLD_INPUT"
    with closed_raises() as caught:
        refuse(code)
    assert caught.value.args == (expected,)
    assert_closed(caught.value, expected)


def test_t2_closed_set() -> None:
    assert REFUSALS == NEW_CODES | OLD_CODES


# Each case changes one input, leaving the other parts valid.
BAD_CASES = (
    ("unknown", "RECORD_SHAPE"),
    ("missing", "RECORD_SHAPE"),
    ("type", "RECORD_SHAPE"),
    ("digest", "RECORD_DIGEST"),
    ("commit", "RECORD_COMMIT"),
    ("seed", "RECORD_SEED"),
    ("scale", "RECORD_SCALE"),
    ("binding_mix", "RECORD_BINDING"),
    ("binding_declaration", "RECORD_BINDING"),
    ("place", "RECORD_PLACE"),
    ("place_twice", "RECORD_PLACE_TWICE"),
    ("command", "RECORD_COMMAND"),
    ("identity", "RECORD_IDENTITY"),
    ("extra", "RECORD_OPENED_EXTRA"),
    ("missing_open", "RECORD_OPENED_MISSING"),
    ("changed", "RECORD_OPENED_CHANGED"),
    ("role", "RECORD_SHAPE"),
    ("role_missing", "RECORD_SHAPE"),
)


def fault(case: str) -> None:
    document = parts()
    if case in {"extra", "missing_open", "changed"}:
        entries = opened()
        if case == "extra":
            entries += (("/public/outside.csv", D),)
        elif case == "missing_open":
            entries = entries[1:]
        else:
            entries = ((entries[0][0], D), *entries[1:])
        record_module.check_opened(build(), entries)
        return
    if case == "unknown":
        document["unknown"] = "outside-secret"
    elif case == "missing":
        del document["seed"]
    elif case == "type":
        document["command"] = "outside-secret"
    elif case == "digest":
        document["public_files"][0][1] = "not-a-digest-secret"
    elif case == "commit":
        document["code_commit"] = "not-a-commit-secret"
    elif case == "seed":
        document["seed"] = ""
    elif case == "scale":
        document["scale"] = "0"
    elif case == "binding_mix":
        document["groups"]["mix_sha256"] = D
    elif case == "binding_declaration":
        document["groups"]["declaration_sha256"] = D
    elif case == "place":
        document["public_files"][0][0] = "/outside/secret.csv"
    elif case == "place_twice":
        document["public_files"].append(document["public_files"][0])
    elif case == "command":
        document["command"].append("/outside/secret.csv")
    elif case == "identity":
        record_module.from_bytes(encode(document, D), roots=ROOTS)
        return
    elif case == "role":
        document["calibration_set"]["unknown"] = "absent"
    elif case == "role_missing":
        del document["calibration_set"]["gender_mix"]
    else:
        raise AssertionError("unknown test case")
    read(document)


@pytest.mark.parametrize(("case", "code"), BAD_CASES)
def test_t2_refusals(case: str, code: str) -> None:
    with closed_raises() as caught:
        fault(case)
    assert caught.value.args == (code,)


@pytest.mark.parametrize(
    "place",
    [
        "/outside/secret.csv",
        "/public",
        "/",
        "public/a.csv",
        "/public/../a",
        "/public/a//b",
        "/public/.env",
        "/public/a\\b",
        "/public/a:b",
        "/public/a\nb",
        "/.",
    ],
)
def test_t2_places(place: str) -> None:
    document = parts()
    document["public_files"][0][0] = place
    with closed_raises(match=r"^RECORD_PLACE$"):
        read(document)


@pytest.mark.parametrize(
    "word",
    [
        "/outside/a",
        "x/public/a",
        "--file=/public/a",
        "public/a",
        "/public/../a",
        "//public/a",
        "/public/a\\b",
        "/.",
    ],
)
def test_t2_command(word: str) -> None:
    with closed_raises(match=r"^RECORD_COMMAND$"):
        build(command=(word,))


@pytest.mark.parametrize("word", ["bwrap", "--chdir", "/", "/public", "/public/a.csv"])
def test_t2_command_countercase(word: str) -> None:
    assert record_module.to_bytes(build(command=(word,)))


@pytest.mark.parametrize(
    "value", [None, True, 0, 0.5, "", "a", "0/1", "-1/2", "2", "2/4"]
)
def test_t2_scale(value: object) -> None:
    document = parts()
    document["scale"] = value
    with closed_raises(match=r"^RECORD_SCALE$"):
        read(document)


@pytest.mark.parametrize("value", [None, True, "", "g" * 64, "A" * 64])
def test_t2_digest(value: object) -> None:
    document = parts()
    document["group_list"][1] = value
    with closed_raises(match=r"^RECORD_DIGEST$"):
        read(document)


def test_t2_duplicate_role() -> None:
    rows = tuple(
        (key, tuple(value) if isinstance(value, list) else value)
        for key, value in parts()["calibration_set"].items()
    )
    with closed_raises(match=r"^RECORD_SHAPE$"):
        build(calibration_set=(*rows, rows[0]))


@pytest.mark.parametrize(
    "case", ["order", "space", "twice", "version", "utf8", "array", "empty", "nan"]
)
def test_t3_one_form(case: str) -> None:
    body = EXACT_BYTES
    if case == "order":
        body = json.dumps(
            dict(reversed(list(json.loads(body).items()))), separators=(",", ":")
        ).encode()
    elif case == "space":
        body += b"\n"
    elif case == "twice":
        body = body[:-1] + b',"seed":"' + SEED.encode() + b'"}'
    elif case == "version":
        body = body.replace(
            b"unsigned-world-input-record.v2", b"unsigned-world-input-record.v3"
        )
    elif case == "utf8":
        body = b"\xff"
    elif case == "array":
        body = b"[]"
    elif case == "empty":
        body = b""
    elif case == "nan":
        body = body.replace(b'"scale":"1/2"', b'"scale":NaN')
    with pytest.raises(
        SealedWorldError,
        match=rf"^{'RECORD_SCALE' if case == 'nan' else 'RECORD_SHAPE'}$",
    ):
        record_module.from_bytes(body, roots=ROOTS)


def test_t4_opened_exact() -> None:
    assert record_module.check_opened(build(), tuple(reversed(opened()))) is None


@pytest.mark.parametrize(("case", "code"), BAD_CASES[13:16])
def test_t4_opened_refusals(case: str, code: str) -> None:
    with closed_raises(match=f"^{code}$"):
        fault(case)


def test_t5_identity_changes() -> None:
    original = build()
    assert record_module.compare(original, build()) == "equal"
    changes = (
        {"public_files": (("/public/words.csv", E), ("/public/z.csv", D))},
        {"seed": "another-invented-seed"},
        {"scale": Fraction(1, 3)},
        {"command": ("different-command",)},
    )
    for change in changes:
        other = build(**change)
        assert other.build_identity_sha256 != original.build_identity_sha256
        assert record_module.compare(original, other) == "not equal"


def test_t5_foreign_identity() -> None:
    with closed_raises(match=r"^RECORD_IDENTITY$"):
        record_module.from_bytes(encode(parts(), D), roots=ROOTS)


@pytest.mark.parametrize(("case", "code"), BAD_CASES)
def test_t6_refusals_hidden(case: str, code: str) -> None:
    with closed_raises() as caught:
        fault(case)
    assert_closed(caught.value, code)


def test_t6_record_hidden() -> None:
    record = build()
    assert repr(record) == "UnsignedInputRecord()"
    assert str(record) == "UnsignedInputRecord()"


def test_t7_absence_explicit_and_required() -> None:
    document = parts()
    for key in (
        "calibration_manifest",
        "scenario_plaintext",
        "scenario_commitment",
        "groups",
        "group_list",
    ):
        document[key] = "absent"
    document["public_files"] = "absent"
    document["calibration_set"] = {
        role: "absent" for role in document["calibration_set"]
    }
    record = read(document)
    assert json.loads(record_module.to_bytes(record)) == json.loads(encode(document))
    assert record_module.to_bytes(
        build(
            public_files="absent",
            scenario="absent",
            scenario_places="absent",
            groups="absent",
            group_list="absent",
            calibration_manifest="absent",
            calibration_set=tuple(document["calibration_set"].items()),
        )
    ) == record_module.to_bytes(record)
    for key in document:
        missing = dict(document)
        del missing[key]
        with closed_raises(match=r"^RECORD_SHAPE$"):
            read(missing)


@given(
    st.text(alphabet="abcdef-", min_size=1, max_size=40),
    st.fractions(min_value=Fraction(1, 100), max_value=Fraction(1)),
    st.permutations(tuple(parts()["calibration_set"].items())),
    st.permutations(tuple(tuple(row) for row in parts()["public_files"])),
)
def test_t8_roundtrip_and_order(
    seed: str,
    scale: Fraction,
    roles: list[tuple[str, Any]],
    files: list[tuple[str, str]],
) -> None:
    roles_tuple = tuple(
        (key, tuple(value) if isinstance(value, list) else value)
        for key, value in roles
    )
    record = build(
        seed=seed, scale=scale, calibration_set=roles_tuple, public_files=tuple(files)
    )
    body = record_module.to_bytes(record)
    assert record_module.to_bytes(record_module.from_bytes(body, roots=ROOTS)) == body
    assert (
        record_module.to_bytes(
            build(
                seed=seed,
                scale=scale,
                calibration_set=tuple(reversed(roles_tuple)),
                public_files=tuple(reversed(files)),
            )
        )
        == body
    )


def test_t9_write_once(tmp_path: Path) -> None:
    record = build()
    destination = record_module.write_build_identity(tmp_path, record)
    assert destination.parent == tmp_path
    assert destination.read_bytes() == EXACT_BYTES
    with closed_raises() as caught:
        record_module.write_build_identity(tmp_path, build(seed="another-seed"))
    assert_closed(caught.value, "WORLD_INPUT")
    assert destination.read_bytes() == EXACT_BYTES


# Wrong-type, empty and malformed branches, one input changed per case.
GUARD_CASES = (
    (("command",), [], "RECORD_SHAPE"),
    (("command",), [True], "RECORD_SHAPE"),
    (("public_files",), {}, "RECORD_SHAPE"),
    (("public_files",), [], "RECORD_SHAPE"),
    (("public_files",), ["absent"], "RECORD_SHAPE"),
    (("public_files", 0), ["/public/a.csv"], "RECORD_SHAPE"),
    (("public_files", 0), None, "RECORD_SHAPE"),
    (("public_files", 0, 0), None, "RECORD_PLACE"),
    (("calibration_set",), [], "RECORD_SHAPE"),
    (("calibration_set", "declaration"), "absent", "RECORD_BINDING"),
    (("calibration_set", "nationality_mix"), "absent", "RECORD_BINDING"),
    (("groups",), [], "RECORD_SHAPE"),
    (("groups",), {}, "RECORD_SHAPE"),
    (("groups", "status"), "failed", "RECORD_SHAPE"),
    (("groups", "words_sha256"), "bad-digest-secret", "RECORD_DIGEST"),
    (("code_commit",), None, "RECORD_COMMIT"),
    (("code_commit",), "D" * 40, "RECORD_COMMIT"),
    (("seed",), None, "RECORD_SEED"),
    (("seed",), "  ", "RECORD_SEED"),
    (("build_identity_sha256",), "bad-digest-secret", "RECORD_DIGEST"),
)


@pytest.mark.parametrize(("path", "value", "code"), GUARD_CASES)
def test_t2_guard_cases(path: tuple[str | int, ...], value: object, code: str) -> None:
    document = json.loads(EXACT_BYTES)
    selected = document
    for key in path[:-1]:
        selected = selected[key]
    selected[path[-1]] = value
    body = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    with closed_raises() as caught:
        record_module.from_bytes(body, roots=ROOTS)
    assert_closed(caught.value, code)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"command": []}, "RECORD_SHAPE"),
        ({"command": ["bwrap"]}, "RECORD_SHAPE"),
        ({"public_files": [("/public/a.csv", A)]}, "RECORD_SHAPE"),
        (
            {
                "calibration_set": [
                    (key, tuple(value) if isinstance(value, list) else value)
                    for key, value in parts()["calibration_set"].items()
                ]
            },
            "RECORD_SHAPE",
        ),
        ({"public_files": []}, "RECORD_SHAPE"),
        ({"calibration_set": []}, "RECORD_SHAPE"),
        ({"calibration_set": (("declaration",),)}, "RECORD_SHAPE"),
        ({"calibration_set": ((True, "absent"),)}, "RECORD_SHAPE"),
        ({"scale": "1/2"}, "RECORD_SCALE"),
        ({"scenario": None}, "RECORD_SHAPE"),
        ({"scenario_places": ("/scenario/only.json",)}, "RECORD_SHAPE"),
        ({"scenario_places": "absent"}, "RECORD_SHAPE"),
        (
            {
                "scenario": AdmittedScenario(
                    "W0", SEED, "sealed-world.v1", A, C, b"{}", ()
                )
            },
            "RECORD_DIGEST",
        ),
        ({"groups": None}, "RECORD_SHAPE"),
        ({"seed": object()}, "RECORD_SHAPE"),
    ],
)
def test_t2_builder_guards(changes: dict[str, Any], code: str) -> None:
    with closed_raises() as caught:
        build(**changes)
    assert_closed(caught.value, code)


@pytest.mark.parametrize(
    ("roots", "code"),
    [
        ([], "RECORD_SHAPE"),
        (frozenset(), "RECORD_SHAPE"),
        (frozenset({None}), "RECORD_PLACE"),
        (ROOTS | {"public/nested"}, "RECORD_PLACE"),
        (frozenset({"."}), "RECORD_PLACE"),
    ],
)
def test_t2_roots(roots: Any, code: str) -> None:
    with closed_raises() as caught:
        record_module.from_bytes(EXACT_BYTES, roots=roots)
    assert_closed(caught.value, code)


@pytest.mark.parametrize("value", [None, "secret-body", bytearray(EXACT_BYTES)])
def test_t3_body_type(value: Any) -> None:
    with closed_raises() as caught:
        record_module.from_bytes(value, roots=ROOTS)
    assert_closed(caught.value, "RECORD_SHAPE")


@pytest.mark.parametrize(
    ("entries", "code"),
    [
        (None, "RECORD_SHAPE"),
        ((None,), "RECORD_SHAPE"),
        (((True, A),), "RECORD_SHAPE"),
        ((("/public/words.csv", "secret-bad-digest"),), "RECORD_DIGEST"),
        ((*opened(), opened()[0]), "RECORD_PLACE_TWICE"),
    ],
)
def test_t4_opened_shape(entries: Any, code: str) -> None:
    with closed_raises() as caught:
        record_module.check_opened(build(), entries)
    assert_closed(caught.value, code)


def test_t6_wrong_record_and_folder() -> None:
    for operation in (
        lambda: record_module.to_bytes(None),
        lambda: record_module.compare(build(), None),
        lambda: record_module.write_build_identity("outside-secret", build()),
    ):
        with closed_raises() as caught:
            operation()
        assert_closed(caught.value, "RECORD_SHAPE")


@given(st.binary(max_size=500))
def test_t8_arbitrary_bytes_closed(body: bytes) -> None:
    with closed_raises() as caught:
        record_module.from_bytes(body, roots=ROOTS)
    assert_closed(caught.value, "RECORD_SHAPE")


def test_t2_unrepresentable_fraction_closed() -> None:
    # Keep Python's integer-text safety bound; a conversion fault is closed too.
    with closed_raises() as caught:
        build(scale=Fraction(1, 10**5000))
    assert_closed(caught.value, "RECORD_SCALE")
