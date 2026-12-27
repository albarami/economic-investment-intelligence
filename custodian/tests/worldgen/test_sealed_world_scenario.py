"""Synthetic plaintext fixtures only; no sealed owner scenario is read."""

from __future__ import annotations

import json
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
from hypothesis import given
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
    copy["marker"] = "SYN-MARKER-B"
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
    prefix = "SYN-CANARY-" if field == "label" else "SYN-MARKER-"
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
            "SPEC_HISTORY",
            "SPEC_NOT_BEFORE_RUN",
            "SPEC_CHANGED",
            "SCENARIO_SHAPE",
            "SCENARIO_COMMITMENT",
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
    )
    assert admit_committed_scenario(root, specifications, **fields).world == "W0"
    (root / COMMITMENT_PATH).write_bytes(commitments(body) + b" ")
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: late commitment")
    with pytest.raises(SealedWorldError, match=r"^SPEC_NOT_BEFORE_RUN$"):
        freeze_specs(root, git(root, "rev-parse", "HEAD"), (COMMITMENT_PATH,))
