"""Synthetic plaintext fixtures only; no sealed owner scenario is read."""

from __future__ import annotations

import json
from inspect import Parameter, signature
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import (
    CANARY_LABEL,
    CANARY_MARKER,
    CANARY_PAY,
    COMMITMENT_PATH,
    EXCLUDED_CELLS,
    FRAME_CELLS,
    SCHEMA_PATH,
    canonical,
    commitments,
    digest,
    git,
    history,
    leak_tokens,
    scenario,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.history import FrozenSpecs, SpecFile
from eii_custodian.worldgen.scenario import (
    VERSION,
    AdmittedScenario,
    admit_committed_scenario,
    admit_scenario,
    scan_egress,
)
from eii_custodian.worldgen.sealed import REFUSALS, SealedWorldError

ROOT = repository_root(Path(__file__))


def admit(
    document: dict[str, object] | None = None, **changes: object
) -> AdmittedScenario:
    specifications = FrozenSpecs(
        "a" * 40,
        (
            SpecFile(
                SCHEMA_PATH, digest((ROOT / SCHEMA_PATH).read_bytes()), "b" * 40, ()
            ),
        ),
    )
    body = canonical(document or scenario())
    args: dict[str, object] = dict(
        body=body,
        commitment_body=commitments(body),
        world="W0",
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
        public_cache_sha256="a" * 64,
    )
    args.update(changes)
    return admit_scenario(ROOT, specifications, **args)  # type: ignore[arg-type]


def _shown(error: BaseException) -> str:
    parts = [str(error), repr(error), str(getattr(error, "args", ()))]
    cause = error.__cause__
    context = error.__context__
    if cause is not None:
        parts.extend([str(cause), repr(cause), str(getattr(cause, "args", ()))])
    if context is not None:
        parts.extend([str(context), repr(context), str(getattr(context, "args", ()))])
    return "\n".join(parts)


def assert_closed(error: BaseException, code: str) -> None:
    assert isinstance(error, SealedWorldError)
    assert isinstance(error, WorldRefusal)
    assert str(error) == code
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    shown = _shown(error)
    for token in leak_tokens():
        assert token not in shown


def test_sealed_world_error_is_a_world_refusal() -> None:
    error = SealedWorldError("SCENARIO_SHAPE")
    assert isinstance(error, WorldRefusal)
    assert str(error) == "SCENARIO_SHAPE"


def test_right_plaintext_and_commitment_pass() -> None:
    admitted = admit()
    assert admitted.world == "W0"
    assert admitted.schema_version == VERSION
    assert admitted.plaintext_sha256 == digest(canonical(scenario()))
    shown = f"{admitted!s}\n{admitted!r}"
    for token in leak_tokens():
        assert token not in shown


def test_scenario_requires_public_cache_hash() -> None:
    document = scenario()
    document.pop("public_cache_sha256", None)
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize("function", [admit_scenario, admit_committed_scenario])
def test_admission_requires_a_named_public_cache_hash(function: object) -> None:
    parameter = signature(function).parameters.get("public_cache_sha256")  # type: ignore[arg-type]
    assert parameter is not None
    assert parameter.kind is Parameter.KEYWORD_ONLY
    assert parameter.default is Parameter.empty


def test_scenario_names_one_matching_public_cache() -> None:
    document = scenario()
    document["public_cache_sha256"] = "a" * 64
    assert admit(document).plaintext_sha256 == digest(canonical(document))


@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "a" * 64 + "\n",
        None,
        True,
        7,
        [],
        {},
    ],
)
def test_scenario_cache_hash_shape_is_checked_before_comparison(value: object) -> None:
    document = scenario()
    document["public_cache_sha256"] = value
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_scenario_refuses_another_public_cache() -> None:
    document = scenario()
    document["public_cache_sha256"] = "b" * 64
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_CACHE")


def test_scenario_refuses_a_cache_hash_that_differs_in_any_one_digit() -> None:
    document = scenario()
    for place in range(64):
        other = "a" * place + "b" + "a" * (63 - place)
        with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$") as caught:
            admit(document, public_cache_sha256=other)
        assert_closed(caught.value, "SCENARIO_CACHE")


@settings(deadline=None)
@given(st.text(alphabet="0123456789abcdef", min_size=64, max_size=64))
def test_scenario_cache_binding_accepts_exactly_the_named_hash(cache_hash: str) -> None:
    document = scenario()
    document["public_cache_sha256"] = cache_hash
    assert admit(document, public_cache_sha256=cache_hash).plaintext_sha256 == digest(
        canonical(document)
    )
    other = ("b" if cache_hash[0] == "a" else "a") + cache_hash[1:]
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$") as caught:
        admit(document, public_cache_sha256=other)
    assert_closed(caught.value, "SCENARIO_CACHE")


class _HashText(str):
    """Text subclasses are outside the closed hash argument's type."""


@pytest.mark.parametrize("committed", [False, True])
@pytest.mark.parametrize(
    "cache_hash",
    [
        "a" * 64,
        "b" * 64,
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "a" * 64 + "\n",
        None,
        True,
        7,
        [],
        {},
        _HashText("a" * 64),
    ],
    ids=[
        "matching",
        "different",
        "empty",
        "short",
        "long",
        "uppercase",
        "non_hex",
        "newline",
        "null",
        "boolean",
        "integer",
        "list",
        "object",
        "text_subclass",
    ],
)
def test_both_admissions_validate_the_admitted_cache_hash(
    tmp_path: Path, committed: bool, cache_hash: object
) -> None:
    from eii_custodian.worldgen.history import freeze_specs

    root = tmp_path / "repo"
    body = canonical(scenario())
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    specifications = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    function = admit_committed_scenario if committed else admit_scenario
    args = dict(
        body=body,
        commitment_body=commitments(body),
        world="W0",
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
        public_cache_sha256=cache_hash,
    )
    if type(cache_hash) is str and cache_hash == "a" * 64:
        assert function(root, specifications, **args).plaintext_sha256 == digest(body)  # type: ignore[arg-type]
    else:
        with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$") as caught:
            function(root, specifications, **args)  # type: ignore[arg-type]
        assert_closed(caught.value, "SCENARIO_CACHE")


def test_commitment_is_checked_before_scenario_shape_and_cache() -> None:
    document = scenario()
    document["public_cache_sha256"] = None
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(document, commitment_body=commitments(canonical(scenario())))
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_plant_shape_is_checked_before_cache_comparison() -> None:
    document = scenario()
    document["public_cache_sha256"] = "b" * 64
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["magnitude_band"] = ["2", "1"]
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize(
    "plant",
    [
        {"place_key": "invented-public"},
        {"cell": "syn-cell-b"},
        {"cell": "not-in-frame"},
        {"layer": "public"},
        {"company_name": "Invented forbidden name"},
        {"direction": "advice"},
    ],
)
def test_plant_exclusions_and_closed_fields(plant: dict[str, str]) -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    first = plants[0]
    assert isinstance(first, dict)
    first.update(plant)
    with pytest.raises(SealedWorldError):
        admit(document)


def test_changed_plaintext_commitment_and_canary_egress() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$"):
        admit(body=canonical(scenario()) + b" ")
    admitted = admit()
    scan_egress(admitted, (b"safe output",))
    for text in (CANARY_LABEL.encode(), CANARY_MARKER.encode(), CANARY_PAY.encode()):
        with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$"):
            scan_egress(admitted, (text,))
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$"):
        admit(commitment_body=b"{}")


@pytest.mark.parametrize(
    "mutation",
    [
        "null_overlap",
        "one_null",
        "no_canary",
        "no_truth",
        "duplicate_label",
        "predicate",
        "seed_digits",
    ],
)
def test_scenario_has_typed_truth_trap_null_and_canary_contract(mutation: str) -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    if mutation == "null_overlap":
        plants[2]["cell"] = "syn-cell-a"
    elif mutation == "one_null":
        plants.pop(2)
    elif mutation == "no_canary":
        document["plants"] = plants[:-1]
    elif mutation == "no_truth":
        document["plants"] = plants[1:]
    elif mutation == "duplicate_label":
        plants.append(dict(plants[-1]))
    elif mutation == "predicate":
        plants[-1]["predicate"] = "invented_predicate"
    elif mutation == "seed_digits":
        plants[-1]["label"] = "SYN-CANARY-" + "1" * 8
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$"):
        admit(document)


def test_scenario_uses_the_frozen_repository_schema(tmp_path: Path) -> None:
    body = canonical(scenario())
    root = tmp_path / "repo"
    schema = SCHEMA_PATH
    _, head = history(
        root,
        {
            COMMITMENT_PATH: commitments(body),
            schema: canonical({"required": ["invented_required_field"]}),
        },
    )
    from eii_custodian.worldgen.history import freeze_specs

    frozen = freeze_specs(root, head, (COMMITMENT_PATH, schema))
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$"):
        admit_committed_scenario(
            root,
            frozen,
            body=body,
            commitment_body=commitments(body),
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        )


def test_schema_changed_after_history_verification_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.worldgen import scenario as module
    from eii_custodian.worldgen.history import freeze_specs

    body = canonical(scenario())
    root = tmp_path / "repo"
    _, head = history(root, {module.COMMITMENT_PATH: commitments(body)})
    frozen = freeze_specs(root, head, (module.COMMITMENT_PATH, SCHEMA_PATH))
    original = module.verify_specs

    def change_after_verify(root: Path, specifications: FrozenSpecs) -> None:
        original(root, specifications)
        (root / SCHEMA_PATH).write_bytes((root / SCHEMA_PATH).read_bytes() + b"\n")

    monkeypatch.setattr(module, "verify_specs", change_after_verify)
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        module.admit_committed_scenario(
            root,
            frozen,
            body=body,
            commitment_body=commitments(body),
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        )


def test_one_changed_byte_refuses() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(body=canonical(scenario()) + b" ")
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_another_worlds_file_refuses() -> None:
    document = scenario()
    document["world"] = "W1"
    document["seed"] = "SYN-SEED-B"
    body = canonical(document)
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(document, body=body, commitment_body=commitments(canonical(scenario())))
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_wrong_seed_refuses() -> None:
    document = scenario()
    document["seed"] = "SYN-SEED-Z"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_missing_world_refuses() -> None:
    body = canonical(scenario())
    commitment = json.loads(commitments(body))
    commitment["worlds"] = commitment["worlds"][:2]
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(commitment_body=canonical(commitment))
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_two_worlds_with_one_hash_refuse() -> None:
    body = canonical(scenario())
    commitment = json.loads(commitments(body))
    commitment["worlds"][1]["plaintext_sha256"] = commitment["worlds"][0][
        "plaintext_sha256"
    ]
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(commitment_body=canonical(commitment))
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_commitment_file_that_is_not_the_frozen_one_refuses(tmp_path: Path) -> None:
    from eii_custodian.worldgen.history import freeze_specs

    body = canonical(scenario())
    root = tmp_path / "repo"
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    frozen = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    other = commitments(body) + b" "
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit_committed_scenario(
            root,
            frozen,
            body=body,
            commitment_body=other,
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        )
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


@pytest.mark.parametrize("kind", ["truth", "trap", "null", "canary"])
def test_each_plant_kind_is_present(kind: str) -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    assert any(isinstance(plant, dict) and plant["kind"] == kind for plant in plants)
    admitted = admit(document)
    assert admitted.world == "W0"


def test_cell_outside_the_frame_refuses() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-z"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_plant_in_a_closed_area_refuses() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-b"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EXCLUDED_CELL$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_EXCLUDED_CELL")


def test_effect_in_an_area_where_nothing_may_happen_refuses() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-c"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_repeated_label_refuses() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    copy = dict(plants[-1])
    copy["marker"] = "CANARY-012345678B"
    plants.append(copy)
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_repeated_marker_refuses() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    copy = dict(plants[-1])
    copy["label"] = "SYN-CANARY-B"
    plants.append(copy)
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize("width", [8, 11])
@pytest.mark.parametrize("field", ["label", "marker"])
def test_digit_run_in_label_or_marker_refuses(width: int, field: str) -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    prefix = "SYN-CANARY-" if field == "label" else "CANARY-"
    plants[-1][field] = prefix + "1" * width
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize(
    "token",
    [CANARY_LABEL.encode(), CANARY_MARKER.encode(), CANARY_PAY.encode()],
)
@pytest.mark.parametrize("place", ["alone", "start", "middle", "end"])
def test_scan_finds_each_token_at_each_place(token: bytes, place: str) -> None:
    admitted = admit()
    if place == "alone":
        payload = token
    elif place == "start":
        payload = token + b"-tail"
    elif place == "middle":
        payload = b"head-" + token + b"-tail"
    else:
        payload = b"head-" + token
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as caught:
        scan_egress(admitted, (payload,))
    assert_closed(caught.value, "SCENARIO_EGRESS")


def test_scan_clean_text_passes() -> None:
    scan_egress(admit(), (b"safe invented output",))


def test_scan_refuses_a_value_that_is_no_bytes() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as caught:
        scan_egress(admit(), ("not-bytes",))  # type: ignore[arg-type]
    assert_closed(caught.value, "SCENARIO_EGRESS")


@settings(deadline=None)
@given(
    st.integers(min_value=0, max_value=12), st.sampled_from(["label", "marker", "pay"])
)
def test_scan_finds_a_token_at_any_offset(offset: int, which: str) -> None:
    admitted = admit()
    token = {
        "label": CANARY_LABEL.encode(),
        "marker": CANARY_MARKER.encode(),
        "pay": CANARY_PAY.encode(),
    }[which]
    payload = (b"x" * offset) + token + b"y"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$"):
        scan_egress(admitted, (payload,))


def test_code_world_input_from_a_bad_relative_path() -> None:
    from eii_custodian.worldgen.sealed import relative_path

    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$") as caught:
        relative_path("../outside")
    assert_closed(caught.value, "WORLD_INPUT")


def test_code_scenario_shape_from_invalid_json() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(body=b"{")
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_code_scenario_commitment_from_empty_object() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_COMMITMENT$") as caught:
        admit(commitment_body=b"{}")
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_code_scenario_excluded_cell() -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-b"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EXCLUDED_CELL$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_EXCLUDED_CELL")


def test_code_scenario_egress() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as caught:
        scan_egress(admit(), (CANARY_LABEL.encode(),))
    assert_closed(caught.value, "SCENARIO_EGRESS")


def test_closed_set_holds_only_codes_these_modules_raise() -> None:
    assert REFUSALS == frozenset(
        {
            "WORLD_INPUT",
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


def test_commitment_must_be_frozen_in_prior_git_history(tmp_path: Path) -> None:
    from eii_custodian.worldgen.history import freeze_specs

    body = canonical(scenario())
    root = tmp_path / "repo"
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    specifications = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    fields = dict(
        body=body,
        commitment_body=commitments(body),
        world="W0",
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
        public_cache_sha256="a" * 64,
    )
    assert admit_committed_scenario(root, specifications, **fields).world == "W0"
    (root / COMMITMENT_PATH).write_bytes(commitments(body) + b" ")
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: late commitment")
    with pytest.raises(SealedWorldError, match=r"^SPEC_NOT_BEFORE_RUN$"):
        freeze_specs(root, git(root, "rev-parse", "HEAD"), (COMMITMENT_PATH,))


def _closed_call(call: object, code: str) -> None:
    try:
        call()  # type: ignore[operator]
    except Exception as error:
        assert_closed(error, code)
    else:
        pytest.fail("expected " + code)


@pytest.mark.parametrize("code", ["SCENARIO_SHAPE", "SCENARIO_COMMITMENT"])
def test_deep_json_is_closed(code: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from eii_custodian.worldgen.sealed import json_object

    # The accelerated scanner in this slot accepts this depth. Exercise the
    # standard-library recursive scanner too, without changing the limit.
    monkeypatch.setattr(json.scanner, "make_scanner", json.scanner.py_make_scanner)
    depth = sys.getrecursionlimit() + 100
    body = b'{"nested":' + b"[" * depth + b"0" + b"]" * depth + b"}"
    _closed_call(lambda: json_object(body, code), code)


@pytest.mark.parametrize("value", [None, 7, object(), [], {}])
@pytest.mark.parametrize("argument", ["body", "code"])
def test_json_wrong_types_are_closed(argument: str, value: object) -> None:
    from eii_custodian.worldgen.sealed import json_object

    args: dict[str, object] = dict(body=b"{", code="SCENARIO_SHAPE")
    args[argument] = value
    _closed_call(
        lambda: json_object(**args),
        "WORLD_INPUT" if argument == "code" else "SCENARIO_SHAPE",
    )  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [None, 7, object(), [], {}])
@pytest.mark.parametrize("argument", ["scenario", "payloads", "tokens"])
def test_scan_wrong_types_are_closed(argument: str, value: object) -> None:
    admitted = admit()
    if argument == "tokens":
        admitted = AdmittedScenario(
            "W0", "synthetic", VERSION, "a" * 64, "b" * 64, b"{}", value
        )  # type: ignore[arg-type]
    args = {"scenario": admitted, "payloads": (b"safe",)}
    if argument != "tokens":
        args[argument] = value  # type: ignore[assignment]
    if argument == "payloads" and value in ([], {}):
        scan_egress(admitted, value)  # type: ignore[arg-type]
    else:
        _closed_call(lambda: scan_egress(**args), "SCENARIO_EGRESS")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "error_type", [ValueError, RuntimeError, TypeError, RecursionError]
)
def test_iterator_errors_are_closed(error_type: type[Exception]) -> None:
    def payloads() -> object:
        yield b"safe"
        raise error_type(CANARY_LABEL)

    _closed_call(lambda: scan_egress(admit(), payloads()), "SCENARIO_EGRESS")  # type: ignore[arg-type]


@pytest.mark.parametrize("error_type", [KeyboardInterrupt, SystemExit])
def test_scan_process_control_passes(error_type: type[BaseException]) -> None:
    def payloads() -> object:
        raise error_type()
        yield b"safe"

    with pytest.raises(error_type):
        scan_egress(admit(), payloads())  # type: ignore[arg-type]


@pytest.mark.parametrize("committed", [False, True])
@pytest.mark.parametrize(
    "argument",
    [
        "root",
        "specifications",
        "body",
        "commitment_body",
        "world",
        "frame_cells",
        "excluded_cells",
    ],
)
@pytest.mark.parametrize("value", [None, 7, object(), [], {}])
def test_admission_wrong_types_are_closed(
    tmp_path: Path, committed: bool, argument: str, value: object
) -> None:
    from eii_custodian.worldgen.history import freeze_specs

    root = tmp_path / "repo"
    body = canonical(scenario())
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    specifications = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    args: dict[str, object] = dict(
        root=root,
        specifications=specifications,
        body=body,
        commitment_body=commitments(body),
        world="W0",
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
        public_cache_sha256="a" * 64,
    )
    args[argument] = value
    code = "SCENARIO_SHAPE"
    if committed and argument in {"root", "specifications"}:
        code = "SPEC_HISTORY"
    elif (argument == "commitment_body" and not committed) or argument == "world":
        code = "SCENARIO_COMMITMENT"
    function = admit_committed_scenario if committed else admit_scenario
    _closed_call(lambda: function(**args), code)  # type: ignore[arg-type]


@pytest.mark.parametrize("committed", [False, True])
def test_admission_damaged_frozen_fields_are_closed(
    tmp_path: Path, committed: bool
) -> None:
    from eii_custodian.worldgen.history import freeze_specs

    root = tmp_path / "repo"
    body = canonical(scenario())
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    valid = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    broken = FrozenSpecs(valid.run_commit, None)  # type: ignore[arg-type]
    function = admit_committed_scenario if committed else admit_scenario
    _closed_call(
        lambda: function(
            root,
            broken,
            body=body,
            commitment_body=commitments(body),
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        ),
        "SPEC_HISTORY" if committed else "SCENARIO_SHAPE",
    )


def test_plant_check_order_is_unchanged(tmp_path: Path) -> None:
    document = scenario()
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-b"
    plants[0]["extra"] = "invented"
    schema = tmp_path / SCHEMA_PATH
    schema.parent.mkdir(parents=True)
    schema.write_bytes(b"{}")
    frozen = FrozenSpecs(
        "a" * 40, (SpecFile(SCHEMA_PATH, digest(b"{}"), "b" * 40, ()),)
    )
    body = canonical(document)
    _closed_call(
        lambda: admit_scenario(
            tmp_path,
            frozen,
            body=body,
            commitment_body=commitments(body),
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        ),
        "SCENARIO_SHAPE",
    )


@given(
    st.recursive(
        st.none() | st.integers() | st.text(),
        lambda child: st.lists(child, max_size=3),
        max_leaves=15,
    )
)
def test_json_non_objects_always_have_a_closed_refusal(value: object) -> None:
    from eii_custodian.worldgen.sealed import json_object

    _closed_call(
        lambda: json_object(canonical(value), "SCENARIO_SHAPE"), "SCENARIO_SHAPE"
    )


@pytest.mark.parametrize("target", ["freeze", "verify", "json", "admit", "committed"])
@pytest.mark.parametrize("exception", [KeyboardInterrupt, SystemExit, RuntimeError])
def test_outer_boundaries_handle_only_exceptions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    exception: type[BaseException],
) -> None:
    from eii_custodian.worldgen import history as history_module
    from eii_custodian.worldgen import scenario as scenario_module
    from eii_custodian.worldgen import sealed as sealed_module

    def fail(*args: object, **kwargs: object) -> object:
        raise exception(CANARY_LABEL)

    specs = FrozenSpecs("a" * 40, (SpecFile(SCHEMA_PATH, "b" * 64, "c" * 40, ()),))
    root = tmp_path / "repo"
    body = canonical(scenario())
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    if target in {"freeze", "verify"}:
        monkeypatch.setattr(history_module, "_git", fail)
    elif target == "json":
        monkeypatch.setattr(sealed_module.json, "loads", fail)
    elif target == "admit":
        monkeypatch.setattr(scenario_module, "json_object", fail)
    else:
        monkeypatch.setattr(scenario_module, "verify_specs", fail)
    calls = {
        "freeze": lambda: history_module.freeze_specs(root, head, (SCHEMA_PATH,)),
        "verify": lambda: history_module.verify_specs(root, specs),
        "json": lambda: sealed_module.json_object(b"{}", "SCENARIO_SHAPE"),
        "admit": lambda: admit(),
        "committed": lambda: admit_committed_scenario(
            root,
            specs,
            body=body,
            commitment_body=commitments(body),
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        ),
    }
    call = calls[target]
    code = "SPEC_HISTORY" if target in {"freeze", "verify"} else "SCENARIO_SHAPE"
    if exception is RuntimeError:
        _closed_call(call, code)
    else:
        with pytest.raises(exception):
            call()


@pytest.mark.parametrize("field", ["body", "commitment_body"])
@pytest.mark.parametrize("committed", [False, True])
def test_deep_json_admission_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, committed: bool
) -> None:
    import sys

    from eii_custodian.worldgen.history import freeze_specs

    root = tmp_path / "repo"
    body = canonical(scenario())
    deep = (
        b'{"nested":'
        + b"[" * (sys.getrecursionlimit() + 100)
        + b"0"
        + b"]" * (sys.getrecursionlimit() + 100)
        + b"}"
    )
    chosen_body = deep if field == "body" else body
    commitment = deep if field == "commitment_body" else commitments(chosen_body)
    _, head = history(root, {COMMITMENT_PATH: commitment})
    specs = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    monkeypatch.setattr(json.scanner, "make_scanner", json.scanner.py_make_scanner)
    function = admit_committed_scenario if committed else admit_scenario
    _closed_call(
        lambda: function(
            root,
            specs,
            body=chosen_body,
            commitment_body=commitment,
            world="W0",
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256="a" * 64,
        ),
        "SCENARIO_SHAPE" if field == "body" else "SCENARIO_COMMITMENT",
    )


@pytest.mark.parametrize("arguments", [(), (CANARY_LABEL,), ([],)])
def test_damaged_refusal_from_an_iterator_is_closed(
    arguments: tuple[object, ...],
) -> None:
    def payloads() -> object:
        error = SealedWorldError("SCENARIO_EGRESS")
        error.args = arguments
        raise error
        yield b"safe"

    _closed_call(lambda: scan_egress(admit(), payloads()), "SCENARIO_EGRESS")  # type: ignore[arg-type]


@pytest.mark.parametrize("code", [None, 7, object(), [], {}, "invented-code"])
def test_refusal_constructor_closes_wrong_codes(code: object) -> None:
    def fail() -> None:
        raise SealedWorldError(code)  # type: ignore[arg-type]

    _closed_call(fail, "WORLD_INPUT")
