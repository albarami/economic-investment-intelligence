"""One canary-marker form: PRV-102, the schema, the reader and the scan."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import (
    CANARY_LABEL,
    CANARY_MARKER,
    CANARY_PAY,
    EXCLUDED_CELLS,
    FRAME_CELLS,
    SCHEMA_PATH,
    canonical,
    commitments,
    digest,
    leak_tokens,
    scenario,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import scenario as scenario_module
from eii_custodian.worldgen.history import FrozenSpecs, SpecFile
from eii_custodian.worldgen.scenario import (
    AdmittedScenario,
    admit_scenario,
    scan_egress,
)
from eii_custodian.worldgen.sealed import SealedWorldError

ROOT = repository_root(Path(__file__))
PRV102_FORM = "CANARY-[0-9A-HJKMNP-TV-Z]{10}"
FORM_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
VALID_MARKER = "CANARY-012345678A"
OTHER_WORLD_MARKER = "CANARY-ABCDEFGHJK"
TEN_DIGIT_MARKER = "CANARY-" + ("1" * 10)
OTHER_SCRIPT_MARKER = "CANARY-" + "".join(chr(0x0660 + n) for n in range(10))
OLD_MARKER = "SYN-MARKER-A"
DIGIT_RUN = re.compile(r"(?<!\d)(?:\d{8}|\d{11})(?!\d)")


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
    assert str(error) == code
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    shown = _shown(error)
    for token in leak_tokens():
        assert token not in shown
    for token in (VALID_MARKER, OTHER_WORLD_MARKER, TEN_DIGIT_MARKER, CANARY_PAY):
        assert token not in shown


def _canary(document: dict[str, object]) -> dict[str, object]:
    plants = document["plants"]
    assert isinstance(plants, list)
    plant = plants[-1]
    assert isinstance(plant, dict)
    return plant


def _with_marker(marker: str) -> dict[str, object]:
    document = scenario()
    _canary(document)["marker"] = marker
    return document


def _form_constant() -> object:
    return getattr(scenario_module, "CANARY_MARKER_PATTERN", None)


def _scan_form() -> object:
    return getattr(scenario_module, "scan_canary_form", None)


def test_constant_holds_prv102_form_and_names_it() -> None:
    source = (ROOT / "custodian/src/eii_custodian/worldgen/scenario.py").read_text(
        encoding="utf-8"
    )
    constant = _form_constant()
    assert constant == PRV102_FORM
    assert "PRV-102" in source
    assert PRV102_FORM in source
    assert "sealed-world.v1" in source
    assert "no scenario exists yet" in source


def test_schema_constant_and_documents_hold_one_form() -> None:
    schema = json.loads((ROOT / SCHEMA_PATH).read_text(encoding="utf-8"))
    marker_pattern = schema["properties"]["plants"]["items"]["properties"]["marker"][
        "pattern"
    ]
    constant = _form_constant()
    doc06 = (ROOT / "docs/06_PRIVACY_AND_DISCLOSURE_CONTROL.md").read_text(
        encoding="utf-8"
    )
    doc03 = (ROOT / "docs/03_DATA_CONTRACTS.md").read_text(encoding="utf-8")
    sentence = re.search(
        r"\| PRV-102 \| Canary markers are strings that match `([^`]+)`",
        doc06,
    )
    assert sentence is not None
    form = sentence.group(1)
    assert form == PRV102_FORM
    assert marker_pattern == constant == form
    assert form in doc06
    # The brief orders a read of document 03 for this form.
    assert doc03.startswith("# 03")
    _ = doc03.find(form)


def test_label_keeps_its_form() -> None:
    schema = json.loads((ROOT / SCHEMA_PATH).read_text(encoding="utf-8"))
    label_pattern = schema["properties"]["plants"]["items"]["properties"]["label"][
        "pattern"
    ]
    assert label_pattern == "SYN-CANARY-[A-Z0-9_-]+"
    admitted = admit()
    assert admitted.world == "W0"
    assert CANARY_LABEL.startswith("SYN-CANARY-")
    assert re.fullmatch(PRV102_FORM, CANARY_LABEL) is None


def test_valid_form_marker_is_admitted() -> None:
    admitted = admit(_with_marker(VALID_MARKER))
    assert admitted.world == "W0"


@pytest.mark.parametrize(
    "marker",
    [
        OLD_MARKER,
        "canary-012345678a",
        "CANARY-012345678I",
        "CANARY-012345678L",
        "CANARY-012345678O",
        "CANARY-012345678U",
        "CANARY-012345678",
        "CANARY-0123456789A",
        "CANARY-012345678A\n",
        "CANARY-012345678A ",
        "CANARY-012345678A\u0660",
        "XCANARY-012345678A",
        "CANARY-012345678AX",
        OTHER_SCRIPT_MARKER,
    ],
)
def test_reader_refuses_every_other_marker_form(marker: str) -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(marker))
    assert_closed(caught.value, "SCENARIO_SHAPE")
    shown = _shown(caught.value)
    assert marker not in shown
    assert CANARY_LABEL not in shown
    assert CANARY_PAY not in shown


def test_reader_asks_the_constant_when_the_schema_is_looser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(scenario_module, "document_errors", lambda *a, **k: ())
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(OLD_MARKER))
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_reader_full_match_refuses_a_tail_when_the_schema_is_looser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(scenario_module, "document_errors", lambda *a, **k: ())
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(VALID_MARKER + "X"))
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_label_never_has_the_marker_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(scenario_module, "document_errors", lambda *a, **k: ())
    document = scenario()
    _canary(document)["label"] = VALID_MARKER
    _canary(document)["marker"] = VALID_MARKER
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_ten_digit_marker_is_allowed_by_the_form() -> None:
    assert re.fullmatch(PRV102_FORM, TEN_DIGIT_MARKER) is not None
    assert DIGIT_RUN.search(TEN_DIGIT_MARKER) is None
    admitted = admit(_with_marker(TEN_DIGIT_MARKER))
    assert admitted.world == "W0"


@pytest.mark.parametrize("width", [8, 11])
def test_digit_run_in_label_still_refuses(width: int) -> None:
    document = scenario()
    _canary(document)["label"] = "SYN-CANARY-" + ("1" * width)
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(document)
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize("width", [8, 11])
def test_digit_run_marker_is_already_outside_the_form(width: int) -> None:
    marker = "CANARY-" + ("1" * width)
    assert re.fullmatch(PRV102_FORM, marker) is None
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(marker))
    assert_closed(caught.value, "SCENARIO_SHAPE")


def test_form_valid_marker_with_eight_digit_run_still_refuses() -> None:
    marker = "CANARY-" + ("1" * 8) + "AB"
    assert re.fullmatch(PRV102_FORM, marker) is not None
    assert DIGIT_RUN.search(marker) is not None
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(marker))
    assert_closed(caught.value, "SCENARIO_SHAPE")


@pytest.mark.parametrize("place", ["alone", "start", "middle", "end"])
def test_scan_finds_the_admitted_marker_at_each_place(place: str) -> None:
    admitted = admit()
    token = CANARY_MARKER.encode()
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
    assert CANARY_MARKER not in _shown(caught.value)


def test_new_function_finds_any_form_marker_in_the_middle() -> None:
    scan_form = _scan_form()
    assert callable(scan_form)
    payload = b"head-" + OTHER_WORLD_MARKER.encode() + b"-tail"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as caught:
        scan_form(payload)  # type: ignore[operator]
    assert_closed(caught.value, "SCENARIO_EGRESS")
    assert OTHER_WORLD_MARKER not in _shown(caught.value)


def test_new_function_passes_bytes_with_no_form_marker() -> None:
    scan_form = _scan_form()
    assert callable(scan_form)
    scan_form(b"safe invented output")  # type: ignore[operator]


def test_scan_refuses_a_marker_of_another_world() -> None:
    admitted = admit()
    payload = b"head-" + OTHER_WORLD_MARKER.encode() + b"-tail"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as caught:
        scan_egress(admitted, (payload,))
    assert_closed(caught.value, "SCENARIO_EGRESS")
    assert OTHER_WORLD_MARKER not in _shown(caught.value)


def test_scan_egress_asks_the_new_function(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bytes] = []

    def watch(payload: bytes) -> None:
        asked.append(payload)

    monkeypatch.setattr(scenario_module, "scan_canary_form", watch, raising=False)
    admitted = admit()
    scan_egress(admitted, (b"safe invented output",))
    assert asked == [b"safe invented output"]


def test_refusal_never_repeats_marker_label_or_pay() -> None:
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$") as caught:
        admit(_with_marker(OLD_MARKER))
    shown = _shown(caught.value)
    assert OLD_MARKER not in shown
    assert CANARY_LABEL not in shown
    assert CANARY_PAY not in shown
    admitted = admit()
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$") as leaked:
        scan_egress(admitted, (CANARY_MARKER.encode(),))
    leaked_shown = _shown(leaked.value)
    assert CANARY_MARKER not in leaked_shown
    assert CANARY_LABEL not in leaked_shown
    assert CANARY_PAY not in leaked_shown


@settings(deadline=None)
@given(st.text(alphabet=FORM_ALPHABET, min_size=10, max_size=10))
def test_generated_form_markers_are_admitted_unless_a_digit_run(body: str) -> None:
    marker = "CANARY-" + body
    assert re.fullmatch(PRV102_FORM, marker) is not None
    if DIGIT_RUN.search(marker) is not None:
        with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$"):
            admit(_with_marker(marker))
        return
    admitted = admit(_with_marker(marker))
    assert admitted.world == "W0"


@settings(deadline=None)
@given(st.text(min_size=0, max_size=24))
@example(OLD_MARKER)
@example("CANARY-012345678I")
@example(VALID_MARKER + "X")
def test_generated_strings_outside_the_form_are_refused(text: str) -> None:
    if re.fullmatch(PRV102_FORM, text) is not None:
        return
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_SHAPE$"):
        admit(_with_marker(text))


@given(st.integers(min_value=0, max_value=12))
def test_new_function_finds_a_form_marker_at_any_offset(offset: int) -> None:
    scan_form = _scan_form()
    assert callable(scan_form)
    payload = (b"x" * offset) + OTHER_WORLD_MARKER.encode() + b"y"
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EGRESS$"):
        scan_form(payload)  # type: ignore[operator]
