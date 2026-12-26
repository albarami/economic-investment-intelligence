"""Review findings F1 to F4. Expected counts are hand-computed."""

import tomllib
import traceback
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import RULES, gate_record

from eii_custodian.mobility.inputs import (
    admit_gate,
    load_events,
    load_split_rule,
    parse_anchor_payload,
)
from eii_custodian.mobility.models import MobilityRefusal

SENTINEL_RULES_FOLDER = "SENTINEL-RULES-FOLDER-QX7"
SENTINEL_GATE_TEXT = "SENTINEL-GATE-TEXT-QX7"

SENTINEL_TEXT = "SENTINEL-INPUT-TEXT-QX7"
SENTINEL_PATH = "SENTINEL-PATH-QX7"


def test_input_failures_refuse_without_the_specimen(tmp_path: Path) -> None:
    """Read, decode and parse failures are fixed codes. The specimen stays out."""
    yaml_path = tmp_path / SENTINEL_PATH / "manifest.yaml"
    yaml_path.parent.mkdir()
    yaml_path.write_text(f"{SENTINEL_TEXT}: [unterminated\n", encoding="utf-8")
    _assert_closed(
        yaml_path,
        "input_unparsable",
        lambda: load_split_rule(yaml_path),
    )
    event_path = tmp_path / SENTINEL_PATH / "events.json"
    event_path.write_text("{" + SENTINEL_TEXT, encoding="utf-8")
    _assert_closed(event_path, "input_unparsable", lambda: load_events(event_path))
    payload = ("{" + SENTINEL_TEXT + " " + SENTINEL_PATH).encode("utf-8")
    _assert_closed(
        None,
        "lineage_altered",
        lambda: parse_anchor_payload(payload),
        extra=(SENTINEL_TEXT, SENTINEL_PATH),
    )
    blocked = tmp_path / SENTINEL_PATH / "blocked.json"
    blocked.write_text(SENTINEL_TEXT, encoding="utf-8")
    blocked.chmod(0)
    try:
        _assert_closed(blocked, "input_unreadable", lambda: load_events(blocked))
    finally:
        blocked.chmod(0o644)


def test_unreadable_rules_file_hides_the_folder(tmp_path: Path) -> None:
    """An existing rules file that cannot be read refuses as gate_altered."""
    path = tmp_path / SENTINEL_RULES_FOLDER / "rules.toml"
    path.parent.mkdir()
    path.write_text("unreadable = true\n", encoding="utf-8")
    path.chmod(0)
    try:
        with pytest.raises(MobilityRefusal, match="gate_altered") as caught:
            admit_gate(path, {})
        _assert_gate_closed(caught.value, SENTINEL_RULES_FOLDER)
    finally:
        path.chmod(0o644)


def test_extra_gate_key_hides_the_sentinel() -> None:
    """One extra gate-record key refuses as gate_altered. The key stays out."""
    record = gate_record()
    record[SENTINEL_GATE_TEXT] = "extra"
    with pytest.raises(MobilityRefusal, match="gate_altered") as caught:
        admit_gate(RULES, record)
    _assert_gate_closed(caught.value, SENTINEL_GATE_TEXT)


def test_min_panel_devices_matches_its_own_parameter_set() -> None:
    """Each rules row is compared with the minimum of its own set."""
    from eii_custodian.mobility.models import check_panel_minima

    document = tomllib.loads(RULES.read_text(encoding="utf-8"))
    records = document["rules_version"]
    present = [row for row in records if row.get("rule_code") == "min_panel_devices"]
    assert present == []
    check_panel_minima(records)
    check_panel_minima(_panel_records(("A", "20"), ("B", "30")))
    with pytest.raises(MobilityRefusal, match="min_panel_devices"):
        check_panel_minima(_panel_records(("B", "20")))


def _assert_gate_closed(exc: MobilityRefusal, sentinel: str) -> None:
    assert exc.reason == "gate_altered"
    assert exc.__cause__ is None
    assert exc.__suppress_context__ is True
    shown = "\n".join((str(exc), repr(exc), "".join(traceback.format_exception(exc))))
    assert sentinel not in shown


def _assert_closed(
    path: Path | None,
    code: str,
    call: object,
    extra: tuple[str, ...] = (),
) -> None:
    assert callable(call)
    with pytest.raises(MobilityRefusal, match=code) as caught:
        call()
    shown = _displayed(caught.value)
    needles = [SENTINEL_TEXT, SENTINEL_PATH, *extra]
    if path is not None:
        needles.append(str(path))
        needles.append(path.name)
    for needle in needles:
        assert needle not in shown


def _displayed(exc: BaseException) -> str:
    parts = [str(exc), repr(exc), "".join(traceback.format_exception(exc))]
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        parts.append(repr(current))
        cause = current.__cause__
        context = current.__context__ if not current.__suppress_context__ else None
        current = cause if cause is not None else context
    return "\n".join(parts)


def _panel_records(*pairs: tuple[str, str]) -> list[dict[str, object]]:
    text = "\n".join(
        "[[rules_version]]\n"
        f'parameter_set = "{parameter_set}"\n'
        'rule_code = "min_panel_devices"\n'
        f'value = "{value}"\n'
        for parameter_set, value in pairs
    )
    loaded = tomllib.loads(text)
    records = loaded["rules_version"]
    assert isinstance(records, list)
    return records
