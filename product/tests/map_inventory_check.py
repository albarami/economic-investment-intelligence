"""Invented staged map-asset inventory comparisons."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, cast

from product.tests import map_assets
from product.tests.map_inventory import (
    ARABIC_READY,
    BASEMAP_PATH,
    BASEMAP_URL,
    BUNDLE_FONT,
    FIRST_FRAME,
    RETAINED_FIELDS,
    InventedControl,
    InventoryResult,
    Observation,
    expected_paths,
    fixture_spans,
    glyph_served,
    sha256_bytes,
    sha256_file,
)

from eii_product.api.frontend import FONT_STACKS, _font_path
from eii_product.api.map_assets import (
    BASEMAP,
    basemap_entry,
    font_entries,
    map_asset_paths,
)
from eii_product.config import ConfigError
from eii_product.store.release_check import CheckedRelease


def _fail(
    label: str,
    subject: str,
    *,
    refusal: str | None = None,
    **extra: Any,
) -> InventoryResult:
    return InventoryResult(
        ready=False,
        failed_label=label,
        failed_subject=subject,
        refusal=refusal,
        **extra,
    )


def _artefact_rows(checked: CheckedRelease) -> list[dict[str, str]]:
    return cast(list[dict[str, str]], checked.document.get("artefacts", []))


def _checked_map_paths(checked: CheckedRelease) -> list[str]:
    paths = [row["path"] for row in _artefact_rows(checked)]
    glyphs = [
        path
        for path in paths
        if len(PurePosixPath(path).parts) == 4
        and PurePosixPath(path).parts[:2] == ("artefacts", "fonts")
        and path.endswith(".pbf")
    ]
    selected = [path for path in paths if path == BASEMAP]
    return [*selected, *glyphs]


def _obs_by_path(control: InventedControl) -> dict[str, Observation]:
    return {row.relative_path: row for row in control.observations}


def _sheet_row(
    release_id: str,
    path: str,
    served_name: str,
    checked_sha256: str,
    summary_sha256: str,
    mounted_sha256: str,
    served_sha256: str,
    expected_media_type: str,
    observed_media_type: str,
) -> dict[str, str]:
    return {
        "release_id": release_id,
        "path": path,
        "served_name": served_name,
        "checked_sha256": checked_sha256,
        "summary_sha256": summary_sha256,
        "mounted_sha256": mounted_sha256,
        "served_sha256": served_sha256,
        "expected_media_type": expected_media_type,
        "observed_media_type": observed_media_type,
    }


def _check_identity(control: InventedControl) -> InventoryResult | None:
    checked_id = str(control.checked.document["release_id"])
    if checked_id != control.intended_id:
        return _fail("installed_release", checked_id)
    if control.summary.get("release_id") != checked_id:
        return _fail("summary_identity", str(control.summary.get("release_id")))
    for member in control.summary.get("artefacts", []):
        if member.get("releaseId") != checked_id:
            return _fail("member_identity", str(member.get("path")))
    return None


def _check_mount_and_basemap(control: InventedControl) -> InventoryResult | None:
    derived_tile = control.checked.folder / "artefacts/tiles"
    derived_font = control.checked.folder / "artefacts/fonts"
    if control.bound_tile_dir.resolve() != derived_tile.resolve() or (
        control.bound_font_dir is not None
        and control.bound_font_dir.resolve() != derived_font.resolve()
    ):
        return _fail("mount_root", str(derived_tile))
    paths = [row["path"] for row in _artefact_rows(control.checked)]
    if BASEMAP not in paths:
        try:
            basemap_entry(control.checked)
        except ConfigError as error:
            planted = next(
                (path for path in paths if path.endswith(".pmtiles")),
                BASEMAP_PATH,
            )
            return _fail(
                "basemap_selector",
                planted,
                refusal=str(error),
                basemap_row=None,
            )
        return _fail("basemap_selector", BASEMAP_PATH, refusal="basemap_missing")
    try:
        map_asset_paths(control.checked)
        basemap_entry(control.checked)
    except ConfigError as error:
        return _fail("basemap_cardinality", BASEMAP_PATH, refusal=str(error))
    if control.summary.get("basemap_url") != BASEMAP_URL:
        return _fail("url_binding", BASEMAP_URL, basemap_row=None)
    return None


def _check_fonts(control: InventedControl) -> InventoryResult | list[str]:
    derived_font = control.checked.folder / "artefacts/fonts"
    try:
        listed_fonts = font_entries(control.checked)
    except ConfigError as error:
        derived_missing = map_asset_paths(control.checked)
        return _fail(
            "stack_presence",
            "artefacts/fonts",
            refusal=str(error),
            font_dir=derived_missing.font_dir,
            stack_ready=False,
        )
    if not derived_font.is_dir():
        return _fail(
            "stack_presence",
            "artefacts/fonts",
            refusal="fonts_missing",
            font_dir=None,
            stack_ready=False,
        )
    for path in listed_fonts:
        parts = PurePosixPath(path).parts
        stack, span = parts[2], parts[3]
        if stack not in FONT_STACKS:
            try:
                _font_path(derived_font, stack, span)
            except ValueError as error:
                return _fail(
                    "stack_admission", path, refusal=str(error), stack_ready=False
                )
            return _fail("stack_admission", path, refusal="font_stack_refused")
        try:
            _font_path(derived_font, stack, span)
        except ValueError as error:
            reason = str(error)
            if reason == "font_span_refused":
                return _fail("span_admission", path, refusal=reason, stack_ready=False)
            if reason == "font_stack_refused":
                return _fail("stack_admission", path, refusal=reason, stack_ready=False)
    seen: dict[str, int] = {}
    for path in listed_fonts:
        seen[path] = seen.get(path, 0) + 1
        if seen[path] > 1:
            return _fail("range_uniqueness", path)
    listed_stacks = {PurePosixPath(path).parts[2] for path in listed_fonts}
    if listed_stacks != set(FONT_STACKS):
        extra = next(iter(sorted(listed_stacks - set(FONT_STACKS))), listed_fonts[0])
        return _fail("stack_admission", extra, refusal="font_stack_refused")
    return listed_fonts


def _check_summary_and_bytes(
    control: InventedControl, listed_fonts: list[str]
) -> InventoryResult | tuple[dict[str, str], dict[str, str], dict[str, Observation]]:
    del listed_fonts
    checked_paths = set(_checked_map_paths(control.checked))
    summary_paths = {
        str(member["path"])
        for member in control.summary.get("artefacts", [])
        if str(member["path"]).startswith("artefacts/tiles/")
        or str(member["path"]).startswith("artefacts/fonts/")
    }
    missing = frozenset(checked_paths - summary_paths)
    unexpected = frozenset(summary_paths - checked_paths)
    if missing or unexpected:
        subject = next(iter(sorted(missing or unexpected)))
        return _fail(
            "summary_path",
            subject,
            missing_paths=missing,
            unexpected_paths=unexpected,
        )
    checked_hash = {
        row["path"]: row["sha256"] for row in _artefact_rows(control.checked)
    }
    summary_hash = {
        str(member["path"]): str(member["sha256"])
        for member in control.summary.get("artefacts", [])
    }
    for path in sorted(checked_paths):
        if summary_hash.get(path) != checked_hash.get(path):
            return _fail("summary_hash", path)
    observed = _obs_by_path(control)
    digest_fail = _check_mounted_and_served(
        control, checked_paths, checked_hash, observed
    )
    if digest_fail is not None:
        return digest_fail
    return checked_hash, summary_hash, observed


def _check_mounted_and_served(
    control: InventedControl,
    checked_paths: set[str],
    checked_hash: dict[str, str],
    observed: dict[str, Observation],
) -> InventoryResult | None:
    for path in sorted(checked_paths):
        mounted = control.checked.folder / path
        if not mounted.is_file():
            if path != BASEMAP:
                return _fail("missing_glyph_readiness", path, stack_ready=False)
            return _fail("mounted_bytes", path)
        if sha256_file(mounted) != checked_hash[path]:
            return _fail("mounted_bytes", path)
    for path in sorted(checked_paths):
        row = observed.get(path)
        if row is None:
            if path != BASEMAP:
                return _fail(
                    "range_reconciliation",
                    path,
                    listed_minus_observed=frozenset({path}),
                    stack_ready=False,
                )
            return _fail("full_response", path)
        if path != BASEMAP and row.status != 200:
            return _fail("missing_glyph_readiness", path, stack_ready=False)
        if row.status != 200 or row.redirected:
            return _fail("full_response", path)
        served_digest = sha256_bytes(row.body)
        mounted_digest = sha256_file(control.checked.folder / path)
        if served_digest != checked_hash[path] or served_digest != mounted_digest:
            return _fail("served_bytes", path)
        expected_type = (
            map_assets.ARCHIVE_MIME if path == BASEMAP else map_assets.GLYPH_MIME
        )
        if row.media_type != expected_type:
            return _fail("media_type", path, stack_ready=path == BASEMAP)
    return None


def _check_coverage(
    control: InventedControl, listed_fonts: list[str]
) -> InventoryResult | None:
    listed_names = frozenset(
        f"{PurePosixPath(path).parts[2]}/{PurePosixPath(path).parts[3]}"
        for path in listed_fonts
    )
    unverified = frozenset(
        language for language in ("en", "ar") if control.demand.get(language) is None
    )
    if unverified:
        language = next(iter(sorted(unverified)))
        return _fail("unknown_coverage", language, unverified_languages=unverified)
    required_minus: dict[str, frozenset[str]] = {}
    for language in ("en", "ar"):
        required = control.demand[language]
        if required is None or not required:
            return _fail(
                "unknown_coverage",
                language,
                unverified_languages=frozenset({language}),
            )
        required_minus[language] = frozenset(required - listed_names)
    for language in ("en", "ar"):
        if required_minus[language]:
            return _fail(
                "language_coverage",
                language,
                required_minus_listed=required_minus,
            )
    observed_glyph_paths = frozenset(
        row.relative_path
        for row in control.observations
        if row.relative_path != BASEMAP_PATH
    )
    listed_set = frozenset(listed_fonts)
    listed_minus_observed = listed_set - observed_glyph_paths
    if listed_minus_observed:
        subject = next(iter(sorted(listed_minus_observed)))
        return _fail(
            "range_reconciliation",
            subject,
            listed_minus_observed=frozenset(listed_minus_observed),
            stack_ready=False,
        )
    observed_minus_listed = observed_glyph_paths - listed_set
    if observed_minus_listed:
        subject = next(iter(sorted(observed_minus_listed)))
        return _fail(
            "unlisted_success",
            subject,
            observed_minus_listed=frozenset(observed_minus_listed),
            stack_ready=False,
        )
    return None


def _check_handlers_bundle_events(control: InventedControl) -> InventoryResult | None:
    expected_dispatch = {BASEMAP_URL, *[glyph_served(span) for span in fixture_spans()]}
    expected_minus_dispatched = frozenset(expected_dispatch - control.dispatched)
    if expected_minus_dispatched:
        subject = next(iter(sorted(expected_minus_dispatched)))
        return _fail(
            "handler_attribution",
            subject,
            expected_minus_dispatched=expected_minus_dispatched,
        )
    bundle_path = control.web_dir / "assets" / BUNDLE_FONT
    if (
        control.bundle.status != 200
        or not bundle_path.is_file()
        or control.bundle.media_type != "font/woff2"
    ):
        if control.bundle.media_type != "font/woff2" and control.bundle.status == 200:
            return _fail("media_type", f"assets/{BUNDLE_FONT}", arabic_ready=False)
        return _fail("bundle_availability", f"assets/{BUNDLE_FONT}", arabic_ready=False)
    try:
        ready_at = control.events.index(ARABIC_READY)
        frame_at = control.events.index(FIRST_FRAME)
    except ValueError:
        return _fail(
            "arabic_readiness",
            ARABIC_READY,
            first_frame_ready=False,
            arabic_ready=False,
        )
    if ready_at > frame_at:
        return _fail(
            "arabic_readiness",
            ARABIC_READY,
            first_frame_ready=False,
            arabic_ready=False,
        )
    return None


def check_inventory(control: InventedControl) -> InventoryResult:
    """Compare one invented mount and return readiness plus the first failure."""
    failed = _check_identity(control)
    if failed is not None:
        return failed
    failed = _check_mount_and_basemap(control)
    if failed is not None:
        return failed
    fonts = _check_fonts(control)
    if isinstance(fonts, InventoryResult):
        return fonts
    hashed = _check_summary_and_bytes(control, fonts)
    if isinstance(hashed, InventoryResult):
        return hashed
    checked_hash, summary_hash, observed = hashed
    failed = _check_coverage(control, fonts)
    if failed is not None:
        return failed
    failed = _check_handlers_bundle_events(control)
    if failed is not None:
        return failed
    sheet = _build_sheet(control, checked_hash, summary_hash, observed)
    rows = control.output_rows if control.output_rows is not None else sheet
    extra: set[str] = set()
    for row in rows:
        extra.update(set(row) - RETAINED_FIELDS)
    if extra:
        return _fail(
            "evidence_boundary",
            next(iter(sorted(extra))),
            extra_fields=frozenset(extra),
            sheet_rows=tuple(rows),
        )
    expected_dispatch = {BASEMAP_URL, *[glyph_served(span) for span in fixture_spans()]}
    font_dir = control.checked.folder / "artefacts/fonts"
    return InventoryResult(
        ready=True,
        sheet_rows=tuple(sheet),
        expected_paths=expected_paths(),
        dispatched_names=tuple(sorted(expected_dispatch)),
        font_dir=font_dir,
        basemap_row=next(row for row in sheet if row["path"] == BASEMAP_PATH),
        stack_ready=True,
        arabic_ready=True,
        first_frame_ready=True,
        required_minus_listed={"en": frozenset(), "ar": frozenset()},
    )


def _build_sheet(
    control: InventedControl,
    checked_hash: dict[str, str],
    summary_hash: dict[str, str],
    observed: dict[str, Observation],
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    release_id = control.intended_id
    for path in expected_paths():
        row = observed[path]
        expected_type = (
            map_assets.ARCHIVE_MIME if path == BASEMAP else map_assets.GLYPH_MIME
        )
        rows.append(
            _sheet_row(
                release_id,
                path,
                row.served_name,
                checked_hash[path],
                summary_hash[path],
                sha256_file(control.checked.folder / path),
                sha256_bytes(row.body),
                expected_type,
                row.media_type,
            )
        )
    bundle_file = control.web_dir / "assets" / BUNDLE_FONT
    bundle_digest = sha256_file(bundle_file)
    rows.append(
        _sheet_row(
            release_id,
            f"assets/{BUNDLE_FONT}",
            control.bundle.served_name,
            bundle_digest,
            bundle_digest,
            bundle_digest,
            sha256_bytes(control.bundle.body),
            "font/woff2",
            control.bundle.media_type,
        )
    )
    return rows
