"""S4-T14 mutation witnesses using the existing invented employment fixtures.

The I/O witness checks codec meaning, not codec spelling. It calls through to
the real filesystem so UTF-8 aliases remain equivalent, while locale defaults
and platform newline translation cannot silently replace explicit choices.
"""

import codecs
import json
from dataclasses import replace
from pathlib import Path
from typing import TextIO

import pytest
from employment_swap_fixture import (
    assert_same_bytes,
    base_request,
    change_row,
    tree_bytes,
)

from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.worldgen.adapters import employment_swap
from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap

from .test_employment_swap import recorded
from .test_employment_swap_plants import refused
from .test_swap_no_trace import observed_feed


def test_existing_bundle_is_preserved_with_fresh_link_destination(
    tmp_path: Path,
) -> None:
    """A second destination for linkage isolates bundle-directory reuse."""
    request = base_request(tmp_path)
    first = inject_employment_swap(request)
    before = tree_bytes(first.bundle)
    fresh = replace(request, link_output=tmp_path / "invented-second-link")
    with pytest.raises(LinkageRefusal, match=r"^OUTPUT_NOT_EMPTY$"):
        inject_employment_swap(fresh)
    assert_same_bytes(before, tree_bytes(first.bundle))
    assert not fresh.link_output.exists()
    second = inject_employment_swap(replace(fresh, output_dir=tmp_path / "second"))
    assert_same_bytes(before, tree_bytes(second.bundle))
    assert second.linkage_report.linked_job_months == 2
    assert second.linkage_report.linked_resident_months == 2


def test_feed_manifest_revision_format_and_count(tmp_path: Path) -> None:
    result = inject_employment_swap(base_request(tmp_path))
    manifest = json.loads((result.bundle / "feed_manifest.json").read_bytes())
    assert manifest["contract"] == "employment.v1"
    assert manifest["contract_revision"] == "1"
    assert [
        (table["name"], table["file"], table["format"], table["row_count"])
        for table in manifest["tables"]
    ] == [("employment_spell", "employment_spell.csv", "csv", 2)]


@pytest.mark.parametrize("malformed_gaps", [False, True])
def test_writers_choose_utf8_and_untranslated_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, malformed_gaps: bool
) -> None:
    """Observe the actual I/O boundary, including the refused coverage branch.

    The CSV contract is UTF-8 (document 03, Bundle layout). Explicit newline
    handling preserves CSV bytes on platforms that translate text newlines.
    JSON writers also choose their codec explicitly, avoiding dependence on
    the caller's default-encoding warning mode even for ASCII JSON text.
    """
    request = change_row(base_request(tmp_path), occupation_text="invented café")
    if malformed_gaps:
        request = replace(request, coverage={**request.coverage, "known_gaps": None})
    targets = {
        "coverage.json",
        "employment_spell.csv",
        "feed_manifest.json",
        "adapter_manifest.json",
    }
    paths: dict[str, Path] = {}
    writes: dict[str, tuple[str | None, str | None]] = {}
    real_open = Path.open

    def through(
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> TextIO:
        if path.name in targets and mode == "w":
            paths[path.name] = path
            codec = (
                None if encoding in (None, "locale") else codecs.lookup(encoding).name
            )
            writes[path.name] = (codec, newline)
        return real_open(path, mode, buffering, encoding, errors, newline)

    calls = recorded(monkeypatch)
    monkeypatch.setattr(Path, "open", through)
    if malformed_gaps:
        with observed_feed(employment_swap) as seen:
            refusal = refused(request, "FEED_REFUSED")
        assert not request.output_dir.exists()
        payload = seen.files["employment_spell.csv"]
        assert refusal.rule_ids == ("DAT-170", "DAT-06")
        assert [name for name, _ in calls] == ["_write_coverage", "check_feed"]
        assert not request.link_output.exists()
        assert writes == {
            "coverage.json": ("utf-8", None),
            "employment_spell.csv": ("utf-8", ""),
            "feed_manifest.json": ("utf-8", None),
        }
    else:
        result = inject_employment_swap(request)
        assert result.conformance.verdict == "pass"
        payload = (result.bundle / "employment_spell.csv").read_bytes()
        assert [name for name, _ in calls] == [
            "_write_coverage",
            "check_feed",
            "link",
        ]
        assert writes == {
            "coverage.json": ("utf-8", None),
            "employment_spell.csv": ("utf-8", ""),
            "feed_manifest.json": ("utf-8", None),
            "adapter_manifest.json": ("utf-8", None),
        }
    bundle = calls[1][1][0]
    for name, path in paths.items():
        parent = bundle.parent if name == "adapter_manifest.json" else bundle
        assert path == parent / name
    assert b"invented caf\xc3\xa9" in payload


@pytest.mark.parametrize("reverse", [False, True])
def test_coverage_json_has_exact_nested_key_order(
    tmp_path: Path, reverse: bool
) -> None:
    """Malformed coverage still preserves supplied content in canonical order."""
    request = base_request(tmp_path)
    pairs: list[tuple[str, object]] = [
        ("reference_period", "2026-01/2026-01"),
        ("months", [{"status": "complete", "month": "2026-01"}]),
        ("known_gaps", None),
        ("in_scope", "Invented scope."),
        ("exclusions_none_reason", "Invented absence."),
        ("exclusions", []),
        ("contract", "employment.v1"),
    ]
    coverage = dict(reversed(pairs) if reverse else pairs)
    request = replace(request, coverage=coverage)
    with observed_feed(employment_swap) as seen:
        refusal = refused(request, "FEED_REFUSED")
    assert not request.output_dir.exists()
    assert refusal.rule_ids == ("DAT-170", "DAT-06")
    assert seen.files["coverage.json"] == (
        b'{"contract": "employment.v1", "exclusions": [], '
        b'"exclusions_none_reason": "Invented absence.", '
        b'"generator_name": "worldgen", "generator_version": "va", '
        b'"in_scope": "Invented scope.", "known_gaps": null, '
        b'"months": [{"month": "2026-01", "status": "complete"}], '
        b'"origin": "synthetic", "reference_period": "2026-01/2026-01"}\n'
    )
