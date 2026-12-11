"""Ordinary registry selection, tracked pack, and isolated completeness plants.

No cache, receipt or network input; L-4604 item 2 and L-4615 item 2.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import receipt

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.assembly_sources import FAMILY_COUNTS
from eii_custodian.publicdata.fetch.registry import load_registry

SHOWCASE = ("showcase_visit_qatar", "showcase_place_vendome")
BACKUP = "satellite_cdse_backup"


def without_showcase(text: str, sources=SHOWCASE) -> str:
    """Remove only the selected source rows inside the identity section."""
    heading = "### 2.1 Identity, fetch and licence"
    before, section = text.split(heading, 1)
    block, after = section.split("### 2.2 ", 1)
    block = "\n".join(
        line
        for line in block.split("\n")
        if not any(line.startswith(f"| `{source}` |") for source in sources)
    )
    return before + heading + block + "### 2.2 " + after


@pytest.fixture
def audit(tmp_path: Path, monkeypatch):
    root = repository_root(Path(__file__))
    registry = load_registry(root / "custodian/publicdata/sources.yaml")
    ordinary = tuple(
        e for e in registry if e.kind not in {"company_web", "cdse_backup"}
    )
    state = replace(context(tmp_path, ordinary), root=root)
    args = {}
    check = c.check

    def capture(**kwargs):
        args.update(kwargs)
        return check(**kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(c, "check", capture)
        record = gather_audit(state)["completeness"]
    text = (root / "docs/04_PUBLIC_DATA_PACK.md").read_text(encoding="utf-8")
    return registry, state, record, args, text


def completeness_failures(record):
    return [
        row
        for row in record
        if row["state"] == "failed" and row["reason"].startswith("source_completeness:")
    ]


def test_ordinary_selection_has_complete_source_inventory(audit):
    _, state, record, _, _ = audit
    assert completeness_failures(record) == []
    assert state.receipts == state.selected == state.source_tables == {}
    assert all(e.kind not in {"company_web", "cdse_backup"} for e in state.entries)


def test_backup_uses_exact_registry_absence_and_company_web_is_unchanged(audit):
    registry, _, record, _, _ = audit
    backup = next(e for e in registry if e.source_id == BACKUP)
    assert (backup.skip_reason, backup.caveat_keys) == (
        "provider_contract_pending",
        ("cdse_provider_contract_pending",),
    )
    assert [r for r in record if r["id"] == BACKUP] == [
        {
            "id": BACKUP,
            "state": "NO_DATA",
            "reason": backup.skip_reason,
            "caveat": backup.caveat_keys[0],
        }
    ]
    assert [r for r in record if r["id"] == "company_web"] == [
        {
            "id": "company_web",
            "state": "NO_DATA",
            "reason": "company_web_not_selected",
            "caveat": "company_web_lead_shell_only",
        }
    ]


@pytest.mark.parametrize("source", SHOWCASE)
def test_showcase_declared_once_and_missing_receipt_stays_failed(audit, source):
    _, state, record, _, text = audit
    assert source in c.pack_sources(text, FAMILY_COUNTS).sources
    block = c.section(text, "### 2.1 Identity, fetch and licence")
    assert sum(line.startswith(f"| `{source}` |") for line in block.splitlines()) == 1
    entries = [e for e in state.entries if e.source_id == source]
    assert len(entries) == 1
    assert [r for r in record if r["id"] == entries[0].key] == [
        {
            "id": entries[0].key,
            "state": "failed",
            "reason": "source_receipt_missing: missing or invalid receipt",
        }
    ]


def test_no_receipt_run_has_only_closed_absences(audit):
    registry, state, record, _, _ = audit
    skipped = {e.key for e in registry if e.skip_reason}
    closed = {
        "busy_besttime": ("besttime_keys_absent", "relative_busyness_not_people"),
        "tenders_pub": ("own_run_pending", "tender_fetch_own_run"),
    }
    for key, (reason, caveat) in closed.items():
        assert [r for r in record if r["id"] == key] == [
            {"id": key, "state": "NO_DATA", "reason": reason, "caveat": caveat}
        ]
    allowed = skipped | {"company_web", BACKUP} | closed.keys()
    actual = {r["id"] for r in record if r["state"] == "NO_DATA"}
    assert actual <= allowed
    assert {"company_web", BACKUP, *closed} <= actual
    for entry in state.entries:
        if entry.key not in actual:
            assert {
                "id": entry.key,
                "state": "failed",
                "reason": "source_receipt_missing: missing or invalid receipt",
            } in record


@pytest.mark.parametrize(
    "change,reason",
    [
        ("extra", "source_completeness: extra registry source"),
        ("drop_pack", "source_completeness: extra registry source"),
        ("missing", "source_completeness: missing registry source"),
        ("unexplained", "source_absence_reason_missing"),
        ("duplicate", "source_completeness: duplicate key"),
    ],
)
def test_isolated_inventory_violations_still_refuse(audit, change, reason):
    registry, _, _, args, text = audit
    backup = next(e for e in registry if e.source_id == BACKUP)
    showcase = next(e for e in registry if e.source_id == SHOWCASE[0])
    key = showcase.key
    if change == "extra":
        invented = replace(showcase, key="SYN-unlisted", source_id="SYN_unlisted")
        args["entries"] = (*args["entries"], invented)
        key = invented.key
    elif change == "drop_pack":
        args["pack"] = c.pack_sources(
            without_showcase(text, (SHOWCASE[0],)), FAMILY_COUNTS
        )
    elif change == "missing":
        args["entries"] = tuple(e for e in args["entries"] if e.key != backup.key)
        key = backup.source_id
    elif change == "unexplained":
        args["absences"] = {
            k: v for k, v in args["absences"].items() if k != backup.key
        }
        key = backup.key
    else:
        args["entries"] = (*args["entries"], showcase)
    assert {"id": key, "state": "failed", "reason": reason} in c.check(**args)


def test_duplicate_pack_source_refuses(audit):
    _, _, _, _, text = audit
    block = c.section(text, "### 2.1 Identity, fetch and licence")
    rows = [
        line for line in block.splitlines() if line.startswith(f"| `{SHOWCASE[0]}` |")
    ]
    assert len(rows) == 1
    row = rows[0]
    duplicated = text.replace(row + "\n", row + "\n" + row + "\n", 1)
    with pytest.raises(ValueError, match=r"^pack_source_duplicate$"):
        c.pack_sources(duplicated, FAMILY_COUNTS)


def test_base_selection_reproduces_exactly_four_failures(audit):
    _, _, _, args, text = audit
    args["entries"] = tuple(e for e in args["entries"] if e.kind != "cdse_backup")
    args["absences"] = {k: v for k, v in args["absences"].items() if k != BACKUP}
    args["pack"] = c.pack_sources(without_showcase(text), FAMILY_COUNTS)
    showcase_keys = [
        e.key for source in SHOWCASE for e in args["entries"] if e.source_id == source
    ]
    assert completeness_failures(c.check(**args)) == [
        {
            "id": BACKUP,
            "state": "failed",
            "reason": "source_completeness: missing registry source",
        },
        {
            "id": BACKUP,
            "state": "failed",
            "reason": "source_completeness: duplicate or missing row",
        },
        *[
            {
                "id": key,
                "state": "failed",
                "reason": "source_completeness: extra registry source",
            }
            for key in showcase_keys
        ],
    ]


@pytest.mark.parametrize("evidence", ["selected", "receipts", "existing_entry"])
def test_backup_add_back_never_overrides_evidence_or_duplicates(tmp_path, evidence):
    registry = load_registry()
    backup = next(e for e in registry if e.source_id == BACKUP)
    ordinary = tuple(
        e for e in registry if e.kind not in {"company_web", "cdse_backup"}
    )
    entries = (*ordinary, backup) if evidence == "existing_entry" else ordinary
    state = context(tmp_path, entries)
    if evidence == "selected":
        state.selected[backup.key] = "a" * 64
    elif evidence == "receipts":
        state.receipts[backup.key] = receipt(backup)
    snapshot = (
        state.entries,
        state.selected.copy(),
        state.receipts.copy(),
        state.source_tables.copy(),
    )
    record = gather_audit(state)["completeness"]
    reason = (
        "provider_contract_pending"
        if evidence == "existing_entry"
        else "source_absence_reason_missing"
    )
    assert [r["reason"] for r in record if r["id"] == backup.key] == [reason]
    assert (
        state.entries,
        state.selected,
        state.receipts,
        state.source_tables,
    ) == snapshot


def test_added_backup_absence_reads_registry_values_at_runtime(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch import registry as registry_module

    registry = load_registry()
    modified = tuple(
        replace(
            e, skip_reason="SYN-recorded-reason", caveat_keys=("SYN-recorded-caveat",)
        )
        if e.source_id == BACKUP
        else e
        for e in registry
    )
    monkeypatch.setattr(registry_module, "load_registry", lambda: modified)
    ordinary = tuple(
        e for e in registry if e.kind not in {"company_web", "cdse_backup"}
    )
    record = gather_audit(context(tmp_path, ordinary))["completeness"]
    assert [r for r in record if r["id"] == BACKUP] == [
        {
            "id": BACKUP,
            "state": "NO_DATA",
            "reason": "SYN-recorded-reason",
            "caveat": "SYN-recorded-caveat",
        }
    ]


def audit_with_modified_backup(tmp_path, monkeypatch, change):
    """Alter one metadata input while keeping the real ordinary selection."""
    from eii_custodian.publicdata.fetch import registry as registry_module

    registry = load_registry()
    backup = next(e for e in registry if e.source_id == BACKUP)
    modified = tuple(change(e) if e.key == backup.key else e for e in registry)
    monkeypatch.setattr(registry_module, "load_registry", lambda: modified)
    ordinary = tuple(
        e for e in registry if e.kind not in {"company_web", "cdse_backup"}
    )
    state = context(tmp_path, ordinary)
    snapshot = (
        state.entries,
        state.selected.copy(),
        state.receipts.copy(),
        state.source_tables.copy(),
    )
    record = gather_audit(state)["completeness"]
    assert (
        state.entries,
        state.selected,
        state.receipts,
        state.source_tables,
    ) == snapshot
    return record


def test_excluded_row_is_selected_by_recorded_reason_not_name(tmp_path, monkeypatch):
    record = audit_with_modified_backup(
        tmp_path,
        monkeypatch,
        lambda e: replace(e, refetch=replace(e.refetch, reason="SYN-other-reason")),
    )
    assert {
        "id": BACKUP,
        "state": "failed",
        "reason": "source_completeness: missing registry source",
    } in record
    assert not any(r["id"] == BACKUP and r["state"] == "NO_DATA" for r in record)


@pytest.mark.parametrize(
    "field,value",
    [
        ("nightly_live_fetch", True),
        ("commit_allowed", True),
        ("release_tables", ("SYN-release-table",)),
    ],
)
def test_excluded_row_with_active_capability_is_not_admitted(
    tmp_path, monkeypatch, field, value
):
    record = audit_with_modified_backup(
        tmp_path, monkeypatch, lambda e: replace(e, **{field: value})
    )
    assert {
        "id": BACKUP,
        "state": "failed",
        "reason": "source_completeness: missing registry source",
    } in record
    assert not any(r["id"] == BACKUP and r["state"] == "NO_DATA" for r in record)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("skip_reason", "", "source_receipt_missing: missing or invalid receipt"),
        ("caveat_keys", (), "source_absence_reason_missing"),
    ],
)
def test_excluded_absence_requires_both_registry_values(
    tmp_path, monkeypatch, field, value, reason
):
    captured = {}
    check = c.check

    def capture(**kwargs):
        captured.update(kwargs)
        return check(**kwargs)

    monkeypatch.setattr(c, "check", capture)
    try:
        record = audit_with_modified_backup(
            tmp_path, monkeypatch, lambda e: replace(e, **{field: value})
        )
    except IndexError:
        pytest.fail(
            "excluded_absence_requires_caveat: absent metadata must be withheld"
        )
    assert BACKUP not in captured["absences"]
    assert {"id": BACKUP, "state": "failed", "reason": reason} in record
