"""Read companies once from the checked register bundle; never a raw register file."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from eii_custodian.conformance.models import CardNumbers
from eii_custodian.publicdata.registers.bundle import Bundle, load_bundle
from eii_custodian.publicdata.registers.contracts import RegisterError
from eii_custodian.worldgen.employment.constants import STOCK_MONTH, STOCK_YEAR
from eii_custodian.worldgen.employment.inputs import WorldRefusal

_COUNT_KEYS = (
    "biz_register",
    "fc_register",
    "without_usable_number",
    "no_point",
    "outside_frame",
    "missing_activity",
    "unmapped_activity",
    "pending_activity",
    "later_issue",
    "no_date",
)
_ROW_PREFIX = "ROW-"


@dataclass(frozen=True, repr=False)
class RegisterCompany:
    source: str
    key: str
    name: str
    activity_text: str | None
    section: str | None
    cell: int | None
    eligible: bool
    legal_key: str
    registration_status: str | None = None
    licence_status: str | None = None
    licence_issue_date: str | None = None
    licence_expiry_date: str | None = None
    establishment_nationality: str | None = None
    registration_issue_date: str | None = None
    cell_gap: Literal["no_point", "outside_frame"] | None = None


@dataclass(frozen=True)
class RegisterInputs:
    rows: tuple[RegisterCompany, ...] = field(repr=False)
    counts: dict[str, int]
    hashes: dict[str, str]
    frame_hash: str
    names: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = field(repr=False)


def read_registers(
    bundle: Path,
    pin: Path,
    cells: frozenset[int],
    activity_map_file: Path,
) -> RegisterInputs:
    """Return one row per bundle company; refusals disclose no input values."""
    loaded = _load(bundle, pin, cells)
    activity_map, map_hash = _activity_map(activity_map_file)
    return _companies(loaded, activity_map, map_hash)


def card_numbers(inputs: RegisterInputs) -> CardNumbers:
    """Keep card identities spelled as read, separated by their register source."""
    return CardNumbers(
        commerce=frozenset(
            row.key for row in inputs.rows if row.source == "biz_register"
        ),
        centre=frozenset(row.key for row in inputs.rows if row.source == "fc_register"),
    )


def _load(bundle: Path, pin: Path, cells: frozenset[int]) -> Bundle:
    try:
        return load_bundle(bundle, pin, cells)
    except RegisterError as error:
        raise WorldRefusal(str(error)) from None
    except (OSError, ValueError, TypeError, KeyError):
        raise WorldRefusal("register_input") from None


def _activity_map(path: Path) -> tuple[dict[str, str | None], str]:
    try:
        body = path.read_bytes()
        parsed = json.loads(body)
    except (OSError, ValueError, TypeError, UnicodeError):
        raise WorldRefusal("register_input") from None
    if not isinstance(parsed, dict) or any(
        not isinstance(key, str) or (value is not None and not isinstance(value, str))
        for key, value in parsed.items()
    ):
        raise WorldRefusal("source_shape")
    folded: dict[str, str | None] = {}
    for key, value in parsed.items():
        word = " ".join(key.casefold().split())
        if word in folded:
            raise WorldRefusal("source_shape")
        folded[word] = value
    return folded, hashlib.sha256(body).hexdigest()


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _optional(value: object) -> str | None:
    text = _text(value)
    return text if text else None


def _activity(row: dict[str, object]) -> str | None:
    category, kind = (
        _text(row.get("business_category")),
        _text(row.get("business_type")),
    )
    if category:
        return category
    if kind:
        return kind
    return None


def _name(row: dict[str, object]) -> str:
    english, arabic = _text(row.get("name_en")), _text(row.get("name_ar"))
    if english:
        return english
    if arabic:
        return arabic
    raise WorldRefusal("missing_name")


def _eligible(row: dict[str, object], counts: dict[str, int]) -> bool:
    issued = row.get("registration_issue_date")
    if not isinstance(issued, str) or not issued:
        counts["no_date"] += 1
        return True
    day = date.fromisoformat(issued)
    if (day.year, day.month) > (STOCK_YEAR, STOCK_MONTH):
        counts["later_issue"] += 1
        return False
    return True


def _cell(
    row: dict[str, object], counts: dict[str, int]
) -> tuple[int | None, Literal["no_point", "outside_frame"] | None]:
    cell = row.get("registered_cell")
    if isinstance(cell, int):
        return cell, None
    if row.get("lon") is not None and row.get("lat") is not None:
        counts["outside_frame"] += 1
        return None, "outside_frame"
    counts["no_point"] += 1
    return None, "no_point"


def _companies(
    loaded: Bundle, activity_map: dict[str, str | None], map_hash: str
) -> RegisterInputs:
    counts = {key: 0 for key in _COUNT_KEYS}
    rows: list[RegisterCompany] = []
    names: dict[str, tuple[list[str], list[str]]] = {}
    seen: set[str] = set()
    try:
        for raw in loaded.tables["pub_register_company"]:
            source = str(raw["source_id"])
            key = str(raw["registration_number"])
            if key in seen:
                raise WorldRefusal("duplicate_key")
            seen.add(key)
            counts[source] = counts.get(source, 0) + 1
            if key.startswith(_ROW_PREFIX):
                counts["without_usable_number"] += 1
            activity = _activity(raw)
            if activity is None:
                counts["missing_activity"] += 1
                section = None
            else:
                word = " ".join(activity.casefold().split())
                section = activity_map.get(word)
                if section is None:
                    reason = (
                        "pending_activity"
                        if word in activity_map
                        else "unmapped_activity"
                    )
                    counts[reason] += 1
            english = raw.get("name_en")
            arabic = raw.get("name_ar")
            latin_list, arabic_list = names.setdefault(source, ([], []))
            latin_list.append(english if isinstance(english, str) else "")
            arabic_list.append(arabic if isinstance(arabic, str) else "")
            cell, cell_gap = _cell(raw, counts)
            rows.append(
                RegisterCompany(
                    source,
                    key,
                    _name(raw),
                    activity,
                    section,
                    cell,
                    _eligible(raw, counts),
                    key,
                    _optional(raw.get("registration_status")),
                    _optional(raw.get("licence_status")),
                    _optional(raw.get("licence_issue_date")),
                    _optional(raw.get("licence_expiry_date")),
                    _optional(raw.get("establishment_nationality")),
                    _optional(raw.get("registration_issue_date")),
                    cell_gap,
                )
            )
    except WorldRefusal:
        raise
    except (KeyError, TypeError, ValueError):
        raise WorldRefusal("register_input") from None
    ordered = tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    frozen_names = {
        source: (tuple(pair[0]), tuple(pair[1])) for source, pair in names.items()
    }
    hashes = {
        "manifest": loaded.manifest_sha256,
        "pin": loaded.pin_sha256,
        "pub_register_company": loaded.table_sha256["pub_register_company"],
        "activity_map": map_hash,
        "frame": str(loaded.manifest["frame_sha256"]),
    }
    return RegisterInputs(ordered, counts, hashes, hashes["frame"], frozen_names)
