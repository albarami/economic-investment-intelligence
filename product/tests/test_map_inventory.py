"""Invented map-asset inventory controls: complete sheet and 26 red plants."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
from product.tests import map_assets
from product.tests.map_inventory import (
    ABSENT_BASEMAP,
    ARABIC_READY,
    BASEMAP_PATH,
    BASEMAP_URL,
    BUNDLE_FONT,
    FIRST_FRAME,
    INTENDED_ID,
    MISSING_SPAN,
    OTHER_ID,
    OTHER_STACK,
    PADDED_SPAN,
    RETAINED_FIELDS,
    UNLISTED_SPAN,
    InventedControl,
    Observation,
    build_control,
    expected_paths,
    fixture_spans,
    glyph_rel,
    glyph_served,
    media_type_of,
    sha256_bytes,
    sha256_file,
    wrap_map_handlers,
)
from product.tests.map_inventory_check import check_inventory
from product.tests.public_http_support import Client

from eii_product.api.app import create_app
from eii_product.api.frontend import FONT_SPAN, FONT_STACKS, _font_path
from eii_product.api.map_assets import basemap_entry, font_entries, map_asset_paths
from eii_product.config import ConfigError
from eii_product.store.release_check import CheckedRelease


def _fail(result, label: str, subject: str) -> None:
    assert result.ready is False
    assert result.failed_label == label
    assert result.failed_subject == subject


def _glyph_obs(control: InventedControl, span: str) -> Observation:
    served = glyph_served(span)
    return next(row for row in control.observations if row.served_name == served)


def _replace_obs(control: InventedControl, span: str, **changes: object) -> None:
    served = glyph_served(span)
    updated = []
    for row in control.observations:
        if row.served_name == served:
            payload = row.__dict__.copy()
            payload.update(changes)
            updated.append(Observation(**payload))
        else:
            updated.append(row)
    control.observations = updated


def test_complete_invented_control(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    result = check_inventory(control)
    assert result.ready is True
    assert result.failed_label is None
    assert result.expected_paths == expected_paths()
    assert result.dispatched_names == tuple(
        sorted(
            [BASEMAP_URL, *[glyph_served(span) for span in fixture_spans()]],
        )
    )
    assert {row["path"] for row in result.sheet_rows} == set(expected_paths()) | {
        f"assets/{BUNDLE_FONT}"
    }
    for row in result.sheet_rows:
        assert set(row) == RETAINED_FIELDS
        assert row["release_id"] == INTENDED_ID
        assert row["checked_sha256"] == row["summary_sha256"]
        assert row["checked_sha256"] == row["mounted_sha256"]
        assert row["checked_sha256"] == row["served_sha256"]
    archive = control.checked.folder / BASEMAP_PATH
    assert sha256_file(archive) == next(
        row["checked_sha256"]
        for row in result.sheet_rows
        if row["path"] == BASEMAP_PATH
    )


def test_installed_release(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    artefacts = list(control.checked.document["artefacts"])  # type: ignore[arg-type]
    control.checked = CheckedRelease(
        control.checked.folder,
        {
            "release_id": OTHER_ID,
            "release_kind": "public_only",
            "artefacts": artefacts,
        },
        {},
    )
    control.summary["release_id"] = OTHER_ID
    for member in control.summary["artefacts"]:
        member["releaseId"] = OTHER_ID
    result = check_inventory(control)
    _fail(result, "installed_release", OTHER_ID)
    assert control.intended_id == INTENDED_ID
    assert control.checked.document["release_id"] != control.intended_id


def test_summary_identity(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    control.summary["release_id"] = OTHER_ID
    result = check_inventory(control)
    _fail(result, "summary_identity", OTHER_ID)
    assert all(
        member["releaseId"] == INTENDED_ID for member in control.summary["artefacts"]
    )


def test_member_identity(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    planted = glyph_rel(fixture_spans()[0])
    for member in control.summary["artefacts"]:
        if member["path"] == planted:
            member["releaseId"] = OTHER_ID
    result = check_inventory(control)
    _fail(result, "member_identity", planted)


def test_mount_root(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    other = tmp_path / "other-root"
    other_tiles = other / "tiles"
    other_fonts = other / "fonts"
    map_assets.write_assets(other_tiles, other_fonts)
    dispatched: set[str] = set()
    app = create_app(
        other_tiles,
        web_dir=control.web_dir,
        font_dir=other_fonts,
        basemap_name=map_assets.ARCHIVE_NAME,
        fc_setting_reader=lambda: None,
    )
    wrap_map_handlers(app, dispatched)
    control.bound_tile_dir = other_tiles
    control.bound_font_dir = other_fonts
    control.app = app
    control.dispatched = dispatched
    client = Client(app)
    rebuilt = []
    for row in control.observations:
        encoded = row.served_name.replace(" ", "%20")
        response = client.get(encoded)
        rebuilt.append(
            Observation(
                served_name=row.served_name,
                relative_path=row.relative_path,
                status=response.status_code,
                media_type=media_type_of(response.headers.get("content-type", "")),
                body=response.content,
                redirected="location" in {k.lower() for k in response.headers},
            )
        )
    control.observations = rebuilt
    result = check_inventory(control)
    derived = map_asset_paths(control.checked)
    _fail(result, "mount_root", str(derived.tile_dir))
    assert control.bound_tile_dir != derived.tile_dir


def test_basemap_selector(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    artefacts = []
    for entry in control.checked.document["artefacts"]:  # type: ignore[union-attr]
        row = dict(entry)
        if row["path"] == BASEMAP_PATH:
            row["path"] = ABSENT_BASEMAP
        artefacts.append(row)
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    with pytest.raises(ConfigError, match=r"^basemap_missing$"):
        basemap_entry(control.checked)
    result = check_inventory(control)
    _fail(result, "basemap_selector", ABSENT_BASEMAP)
    assert result.refusal == "basemap_missing"
    assert result.basemap_row is None


def test_basemap_cardinality(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    artefacts = list(control.checked.document["artefacts"])  # type: ignore[arg-type]
    basemap = next(row for row in artefacts if row["path"] == BASEMAP_PATH)
    artefacts.append(dict(basemap))
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    with pytest.raises(ConfigError, match=r"^basemap_missing$"):
        map_asset_paths(control.checked)
    result = check_inventory(control)
    _fail(result, "basemap_cardinality", BASEMAP_PATH)
    assert result.refusal == "basemap_missing"


def test_url_binding(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    control.summary["basemap_url"] = None
    result = check_inventory(control)
    _fail(result, "url_binding", BASEMAP_URL)
    assert result.basemap_row is None


def test_stack_presence(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    artefacts = [
        row
        for row in control.checked.document["artefacts"]  # type: ignore[union-attr]
        if row["path"] == BASEMAP_PATH
    ]
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    with pytest.raises(ConfigError, match=r"^fonts_missing$"):
        font_entries(control.checked)
    paths = map_asset_paths(control.checked)
    assert paths.font_dir is None
    result = check_inventory(control)
    _fail(result, "stack_presence", "artefacts/fonts")
    assert result.refusal == "fonts_missing"
    assert result.font_dir is None
    assert result.stack_ready is False


def test_stack_admission(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    planted = glyph_rel("0-255.pbf", OTHER_STACK)
    artefacts = list(control.checked.document["artefacts"])  # type: ignore[arg-type]
    artefacts.append({"path": planted, "sha256": "0" * 64})
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    selected = font_entries(control.checked)
    assert planted in selected
    assert OTHER_STACK not in FONT_STACKS
    with pytest.raises(ValueError, match=r"^font_stack_refused$"):
        _font_path(control.bound_font_dir, OTHER_STACK, "0-255.pbf")
    result = check_inventory(control)
    _fail(result, "stack_admission", planted)
    assert result.refusal == "font_stack_refused"


def test_span_admission(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    planted = glyph_rel(PADDED_SPAN)
    artefacts = list(control.checked.document["artefacts"])  # type: ignore[arg-type]
    artefacts.append({"path": planted, "sha256": "0" * 64})
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    selected = font_entries(control.checked)
    assert planted in selected
    assert FONT_SPAN.fullmatch(PADDED_SPAN) is None
    with pytest.raises(ValueError, match=r"^font_span_refused$"):
        _font_path(control.bound_font_dir, map_assets.FONT_STACK, PADDED_SPAN)
    result = check_inventory(control)
    _fail(result, "span_admission", planted)
    assert result.refusal == "font_span_refused"


def test_range_uniqueness(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    artefacts = list(control.checked.document["artefacts"])  # type: ignore[arg-type]
    planted = glyph_rel(fixture_spans()[0])
    duplicate = next(row for row in artefacts if row["path"] == planted)
    artefacts.insert(0, dict(duplicate))
    control.checked = CheckedRelease(
        control.checked.folder,
        {**control.checked.document, "artefacts": artefacts},
        {},
    )
    result = check_inventory(control)
    _fail(result, "range_uniqueness", planted)


@pytest.mark.parametrize("kind", ["basemap", "glyph"])
def test_summary_path(tmp_path: Path, kind: str) -> None:
    control = build_control(tmp_path)
    if kind == "basemap":
        original = BASEMAP_PATH
        substituted = ABSENT_BASEMAP
    else:
        original = glyph_rel(fixture_spans()[0])
        substituted = glyph_rel(UNLISTED_SPAN)
    for member in control.summary["artefacts"]:
        if member["path"] == original:
            member["path"] = substituted
    result = check_inventory(control)
    _fail(result, "summary_path", original)
    assert result.missing_paths == frozenset({original})
    assert result.unexpected_paths == frozenset({substituted})


@pytest.mark.parametrize("kind", ["basemap", "glyph"])
def test_summary_hash(tmp_path: Path, kind: str) -> None:
    control = build_control(tmp_path)
    target = BASEMAP_PATH if kind == "basemap" else glyph_rel(fixture_spans()[0])
    other = glyph_rel(fixture_spans()[1])
    other_hash = next(
        row["sha256"]
        for row in control.checked.document["artefacts"]  # type: ignore[union-attr]
        if row["path"] == other
    )
    for member in control.summary["artefacts"]:
        if member["path"] == target:
            member["sha256"] = other_hash
    result = check_inventory(control)
    _fail(result, "summary_hash", target)


@pytest.mark.parametrize("kind", ["basemap", "glyph"])
def test_mounted_bytes(tmp_path: Path, kind: str) -> None:
    control = build_control(tmp_path)
    if kind == "basemap":
        path = control.checked.folder / BASEMAP_PATH
        served = BASEMAP_URL
        relative = BASEMAP_PATH
    else:
        span = fixture_spans()[0]
        path = control.checked.folder / glyph_rel(span)
        served = glyph_served(span)
        relative = glyph_rel(span)
    payload = bytearray(path.read_bytes())
    payload[0] ^= 0xFF
    path.write_bytes(payload)
    client = Client(control.app)
    response = client.get(served.replace(" ", "%20"))
    replacement = Observation(
        served_name=served,
        relative_path=relative,
        status=response.status_code,
        media_type=media_type_of(response.headers.get("content-type", "")),
        body=response.content,
        redirected=False,
    )
    control.observations = [
        replacement if row.served_name == served else row
        for row in control.observations
    ]
    result = check_inventory(control)
    _fail(result, "mounted_bytes", relative)
    assert sha256_file(path) == sha256_bytes(response.content)
    checked_hash = next(
        row["sha256"]
        for row in control.checked.document["artefacts"]  # type: ignore[union-attr]
        if row["path"] == relative
    )
    assert sha256_file(path) != checked_hash


@pytest.mark.parametrize("kind", ["basemap", "glyph"])
def test_served_bytes(tmp_path: Path, kind: str) -> None:
    control = build_control(tmp_path)
    if kind == "basemap":
        served = BASEMAP_URL
        relative = BASEMAP_PATH
        row = next(item for item in control.observations if item.served_name == served)
    else:
        span = fixture_spans()[0]
        served = glyph_served(span)
        relative = glyph_rel(span)
        row = _glyph_obs(control, span)
    flipped = bytearray(row.body)
    flipped[0] ^= 0xFF
    changed = Observation(
        served_name=row.served_name,
        relative_path=row.relative_path,
        status=row.status,
        media_type=row.media_type,
        body=bytes(flipped),
        redirected=row.redirected,
    )
    control.observations = [
        changed if item.served_name == served else item for item in control.observations
    ]
    result = check_inventory(control)
    _fail(result, "served_bytes", relative)
    mounted = sha256_file(control.checked.folder / relative)
    checked_hash = next(
        item["sha256"]
        for item in control.checked.document["artefacts"]  # type: ignore[union-attr]
        if item["path"] == relative
    )
    assert mounted == checked_hash
    assert sha256_bytes(changed.body) != mounted
    assert len(changed.body) == len(row.body)
    assert changed.status == row.status
    assert changed.media_type == row.media_type


def test_full_response(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    response = Client(control.app).get(BASEMAP_URL, headers={"Range": "bytes=0-0"})
    assert response.status_code == 206
    replacement = Observation(
        served_name=BASEMAP_URL,
        relative_path=BASEMAP_PATH,
        status=response.status_code,
        media_type=media_type_of(response.headers.get("content-type", "")),
        body=response.content,
        redirected=False,
    )
    control.observations = [
        replacement if row.served_name == BASEMAP_URL else row
        for row in control.observations
    ]
    result = check_inventory(control)
    _fail(result, "full_response", BASEMAP_PATH)
    assert replacement.status == 206


@pytest.mark.parametrize("kind", ["basemap", "glyph", "bundle"])
def test_media_type(tmp_path: Path, kind: str) -> None:
    control = build_control(tmp_path)
    if kind == "basemap":
        relative = BASEMAP_PATH
        row = next(
            item for item in control.observations if item.served_name == BASEMAP_URL
        )
        changed = Observation(
            served_name=row.served_name,
            relative_path=row.relative_path,
            status=row.status,
            media_type=map_assets.GLYPH_MIME,
            body=row.body,
            redirected=row.redirected,
        )
        control.observations = [
            changed if item.served_name == BASEMAP_URL else item
            for item in control.observations
        ]
    elif kind == "glyph":
        span = fixture_spans()[0]
        relative = glyph_rel(span)
        row = _glyph_obs(control, span)
        _replace_obs(control, span, media_type=map_assets.ARCHIVE_MIME)
    else:
        relative = f"assets/{BUNDLE_FONT}"
        control.bundle = Observation(
            served_name=control.bundle.served_name,
            relative_path=control.bundle.relative_path,
            status=control.bundle.status,
            media_type=map_assets.GLYPH_MIME,
            body=control.bundle.body,
            redirected=control.bundle.redirected,
        )
    result = check_inventory(control)
    _fail(result, "media_type", relative)
    if kind == "glyph":
        assert result.stack_ready is False
    if kind == "bundle":
        assert result.arabic_ready is False


def test_missing_glyph_readiness(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    target = control.checked.folder / glyph_rel(MISSING_SPAN)
    target.unlink()
    response = Client(control.app).get(glyph_served(MISSING_SPAN).replace(" ", "%20"))
    assert response.status_code == 404
    replacement = Observation(
        served_name=glyph_served(MISSING_SPAN),
        relative_path=glyph_rel(MISSING_SPAN),
        status=response.status_code,
        media_type=media_type_of(response.headers.get("content-type", "")),
        body=response.content,
        redirected=False,
    )
    control.observations = [
        replacement if row.relative_path == glyph_rel(MISSING_SPAN) else row
        for row in control.observations
    ]
    result = check_inventory(control)
    _fail(result, "missing_glyph_readiness", glyph_rel(MISSING_SPAN))
    assert result.stack_ready is False


@pytest.mark.parametrize("language", ["en", "ar"])
def test_language_coverage(tmp_path: Path, language: str) -> None:
    control = build_control(tmp_path)
    added = f"{map_assets.FONT_STACK}/{UNLISTED_SPAN}"
    current = control.demand[language]
    assert current is not None
    control.demand[language] = frozenset({*current, added})
    result = check_inventory(control)
    _fail(result, "language_coverage", language)
    other = "ar" if language == "en" else "en"
    assert result.required_minus_listed[language] == frozenset({added})
    assert result.required_minus_listed[other] == frozenset()


@pytest.mark.parametrize("language", ["en", "ar"])
def test_unknown_coverage(tmp_path: Path, language: str) -> None:
    control = build_control(tmp_path)
    control.demand[language] = None
    result = check_inventory(control)
    _fail(result, "unknown_coverage", language)
    assert result.unverified_languages == frozenset({language})


def test_range_reconciliation(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    omitted = glyph_served(fixture_spans()[0])
    control.observations = [
        row for row in control.observations if row.served_name != omitted
    ]
    result = check_inventory(control)
    _fail(result, "range_reconciliation", glyph_rel(fixture_spans()[0]))
    assert result.listed_minus_observed == frozenset({glyph_rel(fixture_spans()[0])})
    assert result.stack_ready is False


def test_unlisted_success(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    extra_path = (
        control.checked.folder
        / "artefacts/fonts"
        / map_assets.FONT_STACK
        / UNLISTED_SPAN
    )
    extra_path.write_bytes(map_assets.glyph_pbf(map_assets.FONT_STACK, 768, 1023))
    response = Client(control.app).get(glyph_served(UNLISTED_SPAN).replace(" ", "%20"))
    assert response.status_code == 200
    control.observations.append(
        Observation(
            served_name=glyph_served(UNLISTED_SPAN),
            relative_path=glyph_rel(UNLISTED_SPAN),
            status=response.status_code,
            media_type=media_type_of(response.headers.get("content-type", "")),
            body=response.content,
            redirected=False,
        )
    )
    result = check_inventory(control)
    _fail(result, "unlisted_success", glyph_rel(UNLISTED_SPAN))
    assert result.observed_minus_listed == frozenset({glyph_rel(UNLISTED_SPAN)})
    assert result.stack_ready is False


def test_handler_attribution(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    span = fixture_spans()[0]
    served = glyph_served(span)
    original = _glyph_obs(control, span)
    control.dispatched.discard(served)
    control.observations = [
        Observation(
            served_name=original.served_name,
            relative_path=original.relative_path,
            status=original.status,
            media_type=original.media_type,
            body=original.body,
            redirected=original.redirected,
        )
        if row.served_name == served
        else row
        for row in control.observations
    ]
    result = check_inventory(control)
    _fail(result, "handler_attribution", served)
    assert result.expected_minus_dispatched == frozenset({served})
    assert original.status == 200


def test_bundle_availability(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    (control.web_dir / "assets" / BUNDLE_FONT).unlink()
    response = Client(control.app).get(f"/assets/{BUNDLE_FONT}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    control.bundle = Observation(
        served_name=f"/assets/{BUNDLE_FONT}",
        relative_path=f"assets/{BUNDLE_FONT}",
        status=response.status_code,
        media_type=media_type_of(response.headers.get("content-type", "")),
        body=response.content,
        redirected=False,
    )
    result = check_inventory(control)
    _fail(result, "bundle_availability", f"assets/{BUNDLE_FONT}")
    assert result.arabic_ready is False
    glyph = _glyph_obs(control, fixture_spans()[0])
    assert glyph.status == 200


def test_arabic_readiness(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    control.events = [FIRST_FRAME, ARABIC_READY]
    result = check_inventory(control)
    _fail(result, "arabic_readiness", ARABIC_READY)
    assert result.first_frame_ready is False
    assert all(row.status == 200 for row in control.observations)


def test_evidence_boundary(tmp_path: Path) -> None:
    control = build_control(tmp_path)
    baseline = check_inventory(control)
    rows = [copy.deepcopy(row) for row in baseline.sheet_rows]
    assert rows
    rows[0]["body"] = "INVENTED-body"
    control.output_rows = rows
    result = check_inventory(control)
    _fail(result, "evidence_boundary", "body")
    assert result.extra_fields == frozenset({"body"})
