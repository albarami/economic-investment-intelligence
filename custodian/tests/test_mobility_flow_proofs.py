"""Invented generated flows: full hourly coverage and a closed input boundary."""

import ast
import csv
import importlib
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from custodian.tests.mobility_fixtures import GROUPS, feed_support
from custodian.tests.repository_root import repository_root
from custodian.tests.test_mobility_joined import _request

from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import write_feed

# Written independently of the generator's RELEASED and event-source tables.
REQUIRED_PAIRS = (
    ("weekday", "false"),
    ("weekday", "true"),
    ("friday", "false"),
    ("friday", "true"),
    ("saturday", "false"),
    ("saturday", "true"),
    ("national_day", "false"),
    ("match_day", "false"),
    ("ramadan_day", "false"),
)


def _bundle(directory: Path):
    request = _request(directory, "SYN-flow-proof-fixed", "A")
    support = feed_support(directory)
    build = build_presence(request)
    bundle = directory / "bundle"
    report = write_feed(build, bundle, request.metadata, *support, GROUPS)
    assert report.verdict == "pass"
    return bundle


def test_generated_bundle_has_positive_flows_in_every_hour_of_all_nine_pairs(
    tmp_path: Path,
) -> None:
    bundle = _bundle(tmp_path)
    with (bundle / "od_hourly.csv").open(encoding="utf-8", newline="") as stream:
        rows = tuple(csv.DictReader(stream))
    assert {(row["day_type"], row["summer"]) for row in rows} == set(REQUIRED_PAIRS)
    for day, summer in REQUIRED_PAIRS:
        hours = {
            int(row["hour"])
            for row in rows
            if (row["day_type"], row["summer"]) == (day, summer)
            and Decimal(row["expanded_trips"]) > 0
        }
        assert hours == set(range(24)), (day, summer, hours)


def _audited_bundle(directory: Path) -> None:
    """Install the audit hook after fixture construction, before any build read."""
    importlib.import_module("eii_custodian.mobility.home_zone")
    importlib.import_module("eii_custodian.mobility.published_rules")
    importlib.import_module("eii_custodian.mobility.presence_settings")
    importlib.import_module("eii_custodian.mobility.trips")
    request = _request(directory, "SYN-flow-proof-fixed", "A")
    support = feed_support(directory)
    # This invented table is deliberately NOT handed to the build.
    (directory / "unhanded.json").write_text("{}", encoding="utf-8")
    root = repository_root(Path(__file__))
    contracts = {
        root / "contracts/mobility.v1" / f"{name}.schema.json"
        for name in (
            "presence_hourly",
            "od_hourly",
            "presence_split_hourly",
            "od_split_hourly",
        )
    }
    handed = {request.events_path, request.rules_path, request.manifest_path, *support}
    allowed = {path.resolve() for path in handed | contracts}
    filenames = {
        "coverage.json",
        "feed_manifest.json",
        "presence_hourly.csv",
        "od_hourly.csv",
        "presence_split_hourly.csv",
        "od_split_hourly.csv",
    }
    output_dirs = {directory / "bundle", directory / ".bundle.writing"}
    opened: set[Path] = set()

    def audit(event: str, args: tuple[object, ...]) -> None:
        if event != "open" or isinstance(args[0], int):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        assert path in allowed or (
            path.parent in output_dirs and path.name in filenames
        ), f"unexpected_data_file:{path.name}"
        opened.add(path)

    sys.addaudithook(audit)
    build = build_presence(request)
    report = write_feed(build, directory / "bundle", request.metadata, *support, GROUPS)
    assert report.verdict == "pass"
    assert allowed <= opened


def test_generated_build_and_bundle_open_only_declared_data_files(
    tmp_path: Path,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; "
            "from custodian.tests.test_mobility_flow_proofs import _audited_bundle; "
            "import sys; _audited_bundle(Path(sys.argv[1]))",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _custodian_imports(source: str, module: str) -> set[str]:
    imports = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports.update(
                item.name
                for item in node.names
                if item.name.startswith("eii_custodian")
            )
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            if node.level:
                name = ".".join([*module.split(".")[: -node.level], name]).rstrip(".")
            if name.startswith("eii_custodian"):
                imports.add(name)
        elif isinstance(node, ast.Call):
            called = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if called in {"import_module", "__import__"}:
                named = node.args[0] if node.args else None
                if not isinstance(named, ast.Constant) or len(node.args) > 1:
                    imports.add("a module without a fixed name")
                elif str(named.value).startswith("eii_custodian"):
                    imports.add(str(named.value))
    return imports


def test_a_module_loaded_by_name_counts_as_an_import() -> None:
    """The guard also sees what is loaded at run time, and no name may be open."""
    seen = _custodian_imports(
        'import_module("eii_custodian.one")\n'
        'importlib.import_module("eii_custodian.two")\n'
        '__import__("eii_custodian.three")\n'
        'import_module("rasterio.warp")\n',
        "eii_custodian.mobility.invented",
    )
    assert seen == {"eii_custodian.one", "eii_custodian.two", "eii_custodian.three"}
    for call in (
        "import_module(name)",
        'import_module("eii_custodian" + name)',
        'import_module(".vault", "eii_custodian")',
        "import_module(name=name)",
    ):
        assert _custodian_imports(call, "eii_custodian.mobility.invented") == {
            "a module without a fixed name"
        }


# Review every addition here: these modules do not read a protected release or vault.
CUSTODIAN_IMPORTS = {
    "eii_custodian.assignment_spike.assign",
    "eii_custodian.assignment_spike.delay",
    "eii_custodian.assignment_spike.inputs",
    "eii_custodian.assignment_spike.params",
    "eii_custodian.conformance.constants",
    "eii_custodian.conformance.feed",
    "eii_custodian.conformance.identifiers",
    "eii_custodian.conformance.locate",
    "eii_custodian.conformance.marker",
    "eii_custodian.conformance.nationality",
    "eii_custodian.conformance.schema_check",
    "eii_custodian.mobility.cache_admission",
    "eii_custodian.mobility.cell_weights",
    "eii_custodian.mobility.cube",
    "eii_custodian.mobility.dated",
    # Opens no file; it reads a payload that is handed in (decision 0343).
    "eii_custodian.mobility.declarations",
    "eii_custodian.mobility.door",
    "eii_custodian.mobility.events",
    "eii_custodian.mobility.finalize",
    "eii_custodian.mobility.hourly",
    "eii_custodian.mobility.feed",
    "eii_custodian.mobility.home_zone",
    "eii_custodian.mobility.inputs",
    "eii_custodian.mobility.models",
    "eii_custodian.mobility.panel",
    "eii_custodian.mobility.place_counts",
    "eii_custodian.mobility.presence_settings",
    "eii_custodian.mobility.published_rules",
    "eii_custodian.mobility.splits",
    "eii_custodian.mobility.traffic",
    "eii_custodian.mobility.trips",
    "eii_custodian.mobility.visitor_places",
    "eii_custodian.mobility.visitors",
    "eii_custodian.privacy.rules_config",
    "eii_custodian.publicdata.additions.common",
    "eii_custodian.publicdata.busyness.review",
    "eii_custodian.publicdata.dated_events",
    "eii_custodian.publicdata.fetch.page_identity",
    "eii_custodian.publicdata.fetch.page_records",
    "eii_custodian.publicdata.fetch.receipts",
    "eii_custodian.publicdata.fetch.registry",
    "eii_custodian.publicdata.grids.build",
    "eii_custodian.publicdata.grids.weather",
    # The error class of the public places; the package file imports nothing.
    "eii_custodian.publicdata.places",
    "eii_custodian.publicdata.places.area_files",
    # Reads the reviewed public tables. place_groups.py hands it bytes and no cache
    # path, so nothing is opened from here (decision 0345).
    "eii_custodian.publicdata.places.review",
    "eii_custodian.worldgen.calibration.manifest",
}


def test_mobility_imports_only_the_reviewed_modules_without_protected_io() -> None:
    package = repository_root(Path(__file__)) / "custodian/src/eii_custodian/mobility"
    actual = set()
    for path in sorted(package.rglob("*.py")):
        actual.update(
            _custodian_imports(
                path.read_text(encoding="utf-8"),
                "eii_custodian.mobility."
                + ".".join(path.relative_to(package).with_suffix("").parts),
            )
        )
    assert actual == CUSTODIAN_IMPORTS
