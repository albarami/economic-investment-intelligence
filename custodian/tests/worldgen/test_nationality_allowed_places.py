"""S4-T02 (DAT-141, SYN-13): the closed places of a nationality.

Document 03 sections 6.1, 6.2 and 6.5 admit the worker group, the published
establishment nationality and the two one-way movement splits. These tests use
only invented records and groups; they show no production group vocabulary.
The closed list of modules covers the code that makes or joins synthetic records,
and the release and privacy code, which names none. It shows which modules name a
nationality, not what they do with it. Public tables and the checks of a feed name
one too; the schema scan of DAT-141 holds those places.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from custodian.tests.conformance.builders import (
    ESTABLISHMENT,
    GROUPS,
    employment_row,
    write_bundle,
)
from custodian.tests.test_dat141_schema_scan import (
    _copy_contracts,
    _denied_category,
    _plant_property,
)
from custodian.tests.worldgen.fixtures.employment_swap_fixture import read_header
from custodian.tests.worldgen.test_gender_allowed_places import ROOT, SOURCE, SPLIT
from custodian.tests.worldgen.test_month_spells import GROUPS as WORLD_GROUPS
from custodian.tests.worldgen.test_person_identifiers import column
from custodian.tests.worldgen.test_person_identifiers import window as window
from custodian.tests.worldgen.test_window_linkage import Window

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.linkage import LinkageRefusal, guard
from eii_custodian.linkage.schemas import JOB_TABLE, RESIDENT_TABLE, linked_header

IN_CONTRACTS = {
    ("employment.v1/employment_spell.schema.json", "properties/nationality_group"),
    (
        "business_register.v1/establishment.schema.json",
        "properties/establishment_nationality",
    ),
    ("mobility.v1/od_split_hourly.schema.json", f"{SPLIT}/nationality_group"),
    ("mobility.v1/presence_split_hourly.schema.json", f"{SPLIT}/nationality_group"),
}
# A note beside each module helps the reader; no test proves the note, only that the
# module names a nationality. Document 03 DAT-141 governs the placements, document 05 the
# draw/calibration and DAT-01/DAT-04 the linked jobs.
GENERATED = {
    "worldgen/adapters/employment_swap.py": "hands the group list to job checking/linkage",
    "worldgen/adapters/residence_swap.py": "hands the group list to linkage, not homes",
    "worldgen/adapters/wage_swap.py": "hands the group list to linkage, not pay",
    "worldgen/calibration/declared.py": "declares the nationality-mix input role",
    "worldgen/calibration/fit.py": "checks fit and refuses unsupported subdivisions",
    "worldgen/calibration/further.py": "reads the handed nationality mix",
    "worldgen/calibration/group_words.py": "builds reviewed group words and the rest entry",
    "worldgen/calibration/groups.py": "confirms worker groups before a draw",
    "worldgen/calibration/private_detail.py": "fills missing private mix detail",
    "worldgen/calibration/public_shares.py": "selects published aggregate Qatari shares",
    "worldgen/calibration/selection.py": "routes public-first nationality selection",
    "worldgen/calibration/shares.py": "validates and encodes the handed group list",
    "worldgen/calibration/values.py": "validates handed group keys and weights",
    "worldgen/declared_shares.py": "declares the pre-draw nationality shares",
    "worldgen/employment/feed.py": "writes the worker group and checks the feed",
    "worldgen/employment/month_producer.py": "checks stock against the handed groups",
    "worldgen/employment/spells.py": "carries or draws groups for monthly spells",
    "worldgen/employment/stock.py": "draws December worker groups",
    "worldgen/employment/streams.py": "reserves the independent group-draw stream",
    "worldgen/family_declarations.py": "declares the nationality draw as the stock runs it",
    "worldgen/fidelity.py": "hands the declared draw to the fit, reports its refusal",
    "worldgen/fit_inputs.py": "binds the mix digest, refuses finer nationality rows",
    "worldgen/handed_evidence.py": "says which handed figures speak of a nationality",
    "worldgen/input_record.py": "binds the handed mix in the vault input record",
    "worldgen/invented_fit.py": "hands the declared draw and the group shares to the fit",
    "worldgen/invented_movement.py": "hands the zone counts by group to the movement",
    "worldgen/run_steps.py": "hands the group list to the feed checks",
    "worldgen/register/months.py": "keeps the register nationality through months",
    "worldgen/register/reader.py": "reads the published establishment nationality",
    "worldgen/register/snapshot.py": "maps the register nationality or leaves it null",
    "worldgen/register/words.py": "checks reviewed establishment-nationality words",
    "worldgen/start_conditions.py": "requires the reviewed register nationality words",
    "worldgen/wages/feed.py": "passes the group list to wage conformance only",
    "worldgen/zone_stock.py": "reports a missing movement nationality margin",
    "linkage/assemble.py": "carries the spell group into the assembled job",
    "linkage/dedup.py": "holds the chosen job group during deduplication",
    "linkage/domains.py": "checks group membership and excludes international visitors",
    "linkage/guard.py": "validates job groups without identifier exemptions",
    "linkage/link.py": "hands the group list to the parts walk",
    "linkage/parts.py": "writes nationality_group on the linked job only",
    "linkage/rows_on_disk.py": "keeps the spell group column in the private work rows",
    "linkage/schemas.py": "permits the exact linked-job group column only",
    "linkage/spells.py": "keeps the winning spell group with deterministic ties",
    "mobility/declarations.py": "declares the movement split from the same zones",
    "mobility/feed.py": "hands the group list to the movement feed checks",
    "mobility/finalize.py": "carries the group counts into the finished split",
    "mobility/inputs.py": "holds the counts by group and zone",
    "mobility/models.py": "types the group counts, with no person row",
    "mobility/splits.py": "makes the one-way split by group",
    "mobility/swap.py": "hands the group list to the movement feed checks",
    "mobility/world_request.py": "carries the zone counts by group into one request",
}


def nationality_places(value: object, at: str = "") -> Iterator[str]:
    """Locate nationality keys and listed values, including citizenship aliases."""
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{at}/{key}".lstrip("/")
            if _denied_category(str(key)) == "nationality":
                yield here
            yield from nationality_places(item, here)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                if _denied_category(item) == "nationality" and not at.endswith(
                    "required"
                ):
                    yield f"{at}/{item}"
            else:
                yield from nationality_places(item, at)
    elif isinstance(value, str) and _denied_category(value) == "nationality":
        yield f"{at}={value}"


def in_contracts(root: Path) -> set[tuple[str, str]]:
    return {
        (str(path.relative_to(root)), place)
        for path in root.rglob("*.json")
        for place in nationality_places(json.loads(path.read_text("utf-8")))
    }


def test_the_contracts_hold_a_nationality_in_four_places() -> None:
    assert in_contracts(ROOT / "contracts") == IN_CONTRACTS


@pytest.mark.parametrize(
    "relative",
    [
        "residence.v1/residence.schema.json",
        "wages.v1/salary_record.schema.json",
        "employment.v1/employment_spell.schema.json",
        "business_register.v1/legal_entity.schema.json",
    ],
)
def test_a_further_citizenship_place_is_seen(tmp_path: Path, relative: str) -> None:
    contracts = _copy_contracts(tmp_path)
    assert in_contracts(contracts) == IN_CONTRACTS
    _plant_property(contracts / relative, "other_citizenship_code")
    assert in_contracts(contracts) == IN_CONTRACTS | {
        (relative, "properties/other_citizenship_code")
    }


@pytest.mark.parametrize("keyword", ["const", "default"])
def test_a_nationality_named_by_a_value_is_seen(tmp_path: Path, keyword: str) -> None:
    contracts = _copy_contracts(tmp_path)
    path = contracts / "wages.v1/salary_record.schema.json"
    document = json.loads(path.read_text("utf-8"))
    document["properties"]["payment_type"][keyword] = "citizenship"
    path.write_text(json.dumps(document), "utf-8")
    assert in_contracts(contracts) == IN_CONTRACTS | {
        (
            "wages.v1/salary_record.schema.json",
            f"properties/payment_type/{keyword}=citizenship",
        )
    }


def test_the_written_records_hold_only_the_two_nationality_fields(
    window: Window,
) -> None:
    headers = {
        str(path.relative_to(window.root)): read_header(path)
        for bundle in window.bundles.values()
        for path in bundle.glob("*.csv")
    }
    assert set(headers) == {
        "feed/employment_spell.csv",
        "homes/residence.csv",
        "pay/salary_file.csv",
        "pay/salary_record.csv",
        "register/register/legal_entity.csv",
        "register/register/establishment.csv",
        "register/register/establishment_activity.csv",
    }
    found = {
        (path, name)
        for path, header in headers.items()
        for name in header
        if _denied_category(name) == "nationality"
    }
    assert found == {
        ("feed/employment_spell.csv", "nationality_group"),
        ("register/register/establishment.csv", "establishment_nationality"),
    }
    assert set(window.verdicts.values()) == {"pass"}


def test_every_written_worker_group_is_one_that_was_handed(window: Window) -> None:
    written = column(window.root / "feed", "nationality_group")
    assert set(written) == {"employment_spell.csv"}
    values = written["employment_spell.csv"]
    assert values
    assert values <= set(WORLD_GROUPS.keys)
    assert "international_visitors" not in values


def test_international_visitors_on_a_worker_has_its_named_refusal(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "not-there.csv"
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth("2026-01", establishment_ids=frozenset({ESTABLISHMENT})),
        )
    )
    for folder, group in (("worker", GROUPS[0]), ("visitor", "international_visitors")):
        bundle = write_bundle(
            tmp_path / folder,
            "employment.v1",
            {"employment_spell": [employment_row(nationality_group=group)]},
        )
        report = check_feed(
            bundle, "employment.v1", missing, missing, None, dependencies, GROUPS
        )
        if folder == "worker":
            assert report.verdict == "pass", report.text()
        else:
            assert "INTERNATIONAL_VISITORS_ON_WORKER" in {
                entry.reason for entry in report.entries
            }


@pytest.mark.parametrize(
    ("table", "further"),
    [
        (JOB_TABLE, "citizenship"),
        (RESIDENT_TABLE, "citizenship"),
        (RESIDENT_TABLE, "nationality_group"),
    ],
)
def test_a_linked_table_holds_the_worker_group_on_the_job_alone(
    table: str, further: str
) -> None:
    """Document 03: the group belongs to the job (section 6.2), not to a home."""
    headers = {name: linked_header(name) for name in (JOB_TABLE, RESIDENT_TABLE)}
    assert {
        (name, field)
        for name, header in headers.items()
        for field in header
        if _denied_category(field) == "nationality"
    } == {(JOB_TABLE, "nationality_group")}

    def check() -> None:
        guard(
            headers[JOB_TABLE],
            [],
            headers[RESIDENT_TABLE],
            [],
            frozenset(),
            frozenset(),
            GROUPS,
        )

    check()
    headers[table] = (*headers[table], further)
    with pytest.raises(LinkageRefusal) as caught:
        check()
    assert caught.value.reason == "FORBIDDEN_ATTRIBUTE"


def naming(*folders: str) -> set[str]:
    return {
        str(path.relative_to(SOURCE))
        for folder in folders
        for path in (SOURCE / folder).rglob("*")
        if path.suffix in (".py", ".toml", ".json", ".sql")
        and any(
            _denied_category(word) == "nationality"
            for word in re.findall(r"[A-Za-z_]+", path.read_text("utf-8"))
        )
    }


def test_the_modules_that_make_or_join_records_and_name_one_are_a_closed_list() -> None:
    assert naming("worldgen", "linkage", "mobility") == set(GENERATED)


def test_nothing_that_builds_a_release_names_a_nationality() -> None:
    for folder in ("release", "privacy"):
        assert list((SOURCE / folder).rglob("*.py")), folder
    assert naming("release", "privacy") == set()
