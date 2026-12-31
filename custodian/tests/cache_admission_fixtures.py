"""Hand-made cache objects. No fetched values enter continuous integration."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from eii_custodian.mobility.models import CacheEntry


def dump(value):
    return json.dumps(value, sort_keys=True).encode()


def put(root: Path, name: str, body: bytes) -> CacheEntry:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    return CacheEntry(name, hashlib.sha256(body).hexdigest())


def busyness_cache(
    root: Path,
    *,
    unmatched=False,
    venues=3,
    changed=False,
    categories=("retail",),
    hours=None,
    profiles=None,
):
    """``profiles`` names each venue with its kind and its own 24 hours."""
    from eii_custodian.mobility.cache_admission import BusynessCacheSpec

    rows = []
    indexes_by_venue = ((20, 40, 40), (10, 10, 30), (2, 3, 5))[:venues]
    links = [
        (
            f"fixture-venue-{v}"
            if categories == ("retail",)
            else f"fixture-{category}-{v}",
            category,
            indexes,
        )
        for category in categories
        for v, indexes in enumerate(indexes_by_venue)
    ]
    if profiles is not None:
        links = [(name, *profiles[name]) for name in sorted(profiles)]
    for name, category, indexes in links:
        for day in ("monday", "friday", "saturday"):
            for hour in range(24):
                rows.append(
                    dict(
                        place_id=name,
                        day_of_week=day,
                        hour=hour,
                        busyness_index=indexes[hour % len(indexes)]
                        if hours is None
                        else (
                            hours[(category, day)] if isinstance(hours, dict) else hours
                        )[hour],
                        retrieved_on="2026-01-15",
                        provider_updated_on=None,
                        source_id="busy_besttime",
                    )
                )
    if changed:
        rows[0]["busyness_index"] += 1
    body = b"".join(dump(row) + b"\n" for row in rows)
    projection = put(root, "cache/busy_besttime/projection.jsonl", body)
    source = dict(
        source_id="busy_besttime",
        publisher="Fixture Publisher",
        title_en="Invented weekly busyness",
        licence_id="fixture",
        licence_basis="provider_terms",
        retrieved_utc="2026-01-15T00:00:00Z",
        sha256=projection.sha256,
        bytes=len(body),
        switched_off=False,
    )
    receipt = put(root, "cache/busy_besttime/receipt.json", dump(source))
    manifest = put(
        root,
        "cache/busy_besttime/manifest.json",
        dump(
            dict(
                table="pub_venue_busyness",
                table_sha256=projection.sha256,
                method="besttime_projection_v1",
                source=source,
            )
        ),
    )
    review = "place_id,category_group,reviewer_role,reviewed_on\n" + "".join(
        f"{name},{category},Fixture reviewer,2026-01-15\n"
        for name, category, _ in links
    )
    cross = "place_id,venue_key,reviewer_role,reviewed_on,match\n" + "".join(
        f"{name},fixture-key-{v},Fixture reviewer,2026-01-15,{('no_match' if unmatched and v == 0 else 'matched')}\n"
        for v, (name, _, _) in enumerate(links)
    )
    venue_file = put(root, "repo/review/venues.csv", review.encode())
    crosswalk = put(root, "repo/review/crosswalk.csv", cross.encode())
    registry = put(
        root,
        "repo/review/sources.yaml",
        dump(
            dict(
                sources=[
                    dict(
                        source_id="busy_besttime",
                        publisher=source["publisher"],
                        title_en=source["title_en"],
                        licence_id=source["licence_id"],
                        licence_basis="provider_terms",
                    )
                ]
            )
        ),
    )
    return BusynessCacheSpec(
        projection, receipt, manifest, venue_file, crosswalk, registry
    )


def stale(spec):
    return replace(spec, projection=replace(spec.projection, sha256="0" * 64))


def weather_cache(root: Path, *, plant=None):
    """Invented temperatures over the registered period; all timestamps are local."""
    from datetime import datetime, timedelta

    from eii_custodian.mobility.cache_admission import WeatherCacheSpec
    from eii_custodian.publicdata.fetch.receipts import file_metadata
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot

    key = "weather_openmeteo/2024-2025/point"
    row = dict(
        key=key,
        source_id="weather_openmeteo",
        slug="",
        kind="https_file",
        title_en="Invented hourly temperatures",
        publisher="Fixture Publisher",
        licence_id="CC-BY-4.0",
        licence_basis="provider_terms",
        decision_record="",
        fetch_host="archive-api.open-meteo.com",
        url="https://archive-api.open-meteo.com/v1/archive",
        terms_url="",
        terms_words="invented terms words for a test",
        terms_read_on="2026-11-14",
        landing_url="",
        nightly_live_fetch=False,
        public_splits=[],
        commit_allowed=False,
        release_tables=[],
        caveat_keys=[],
        columns=[],
        row_count_min=None,
        row_count_max=None,
        period_first="2024-01-01T00:00",
        period_last="2025-12-31T23:00",
        period_field="",
        reconciliation="none",
        skip_reason="",
        extension="json",
        point=[25.2854, 51.531],
        variables=["temperature_2m"],
        cache_role="generator_input",
        refetch=dict(value="none", reason="frequency_unconfirmed"),
    )
    registry = put(root, "repo/review/weather.yaml", dump(dict(sources=[row])))
    entry = load_registry(root / registry.name)[0]
    stamps, values = [], []
    stamp = datetime(2024, 1, 1)
    while stamp < datetime(2026, 1, 1):
        stamps.append(stamp.isoformat(timespec="minutes"))
        values.append(
            stamp.hour + (30 if (6, 1) <= (stamp.month, stamp.day) <= (9, 15) else 0)
        )
        stamp += timedelta(hours=1)
    raw = dict(
        latitude=25.3,
        longitude=51.5,
        timezone="Asia/Qatar",
        utc_offset_seconds=10800,
        hourly_units=dict(time="iso8601", temperature_2m="°C"),
        hourly=dict(time=stamps, temperature_2m=values),
    )
    if plant == "absent":
        raw["hourly"]["time"].pop()
    if plant == "units":
        raw["hourly_units"]["temperature_2m"] = "F"
    if plant == "shift":
        raw["utc_offset_seconds"] = 0
    body = dump(raw)
    receipt = dict(
        source_id=entry.source_id,
        key=entry.key,
        publisher=entry.publisher,
        licence_id=entry.licence_id,
        licence_basis=entry.licence_basis,
        file=file_metadata(entry),
        fetch_url=entry.url,
        retrieved_utc="2026-01-15T00:00:00Z",
        switched_off=False,
    )
    snapshot = publish_snapshot(root / "cache" / key, "json", body, receipt)
    selection = put(root, "cache/snapshot_pins.json", dump({key: snapshot.sha256}))

    def listed(path):
        return CacheEntry(
            path.relative_to(root).as_posix(),
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )

    config = put(
        root,
        "repo/review/weather_config.yaml",
        b""""sched.summer_start": {value: "1 June"}
"sched.summer_end": {value: "15 September"}
"weather.heat_threshold": {value: "35", range: "30 to 40", sweep: ["30", "35", "40"]}
"weather.heat_outdoor_reduction": {value: "0.5", range: "0 to 0.8", sweep: ["0", "0.5", "0.8"]}
""",
    )
    return WeatherCacheSpec(
        listed(snapshot.path),
        listed(snapshot.receipt_path),
        listed(root / "cache" / key / "index" / f"{snapshot.sha256}.json"),
        selection,
        registry,
        config,
    )


WEATHER_SANDBOX_PROBE = """
import errno
import json
import socket
import sys
from decimal import Decimal
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "core/src"), str(root / "custodian/src")]
from eii_custodian.mobility.cache_admission import WeatherCacheSpec, read_weather_calibration
from eii_custodian.mobility.models import CacheEntry
spec = WeatherCacheSpec(**{key: CacheEntry(**value) for key, value in json.loads(sys.argv[1]).items()})
cache = Path(sys.argv[2])
result = read_weather_calibration(cache, root / "custodian/src", spec)
assert result.weather.profiles.regular == tuple(Decimal(h) for h in range(24))
assert result.weather.profiles.summer == tuple(Decimal(30 + h) for h in range(24))
print("weather profiles admitted")
try:
    (cache / "write-plant").write_bytes(b"plant")
except OSError as error:
    assert error.errno == errno.EROFS
    print("cache read-only")
else:
    raise AssertionError("cache write escaped")
try:
    Path(sys.argv[3]).read_bytes()
except FileNotFoundError:
    print("outside refused")
else:
    raise AssertionError("outside read escaped")
with socket.socket() as client:
    client.settimeout(1)
    try:
        client.connect(("127.0.0.1", int(sys.argv[4])))
    except ConnectionRefusedError:
        print("network refused")
    else:
        raise AssertionError("network escaped")
"""


def run_weather_sandbox(root: Path, spec):
    """Real build-world profile, original mount roles, invented bytes/source-only copy."""
    import os
    import shutil
    import socket
    import subprocess
    from dataclasses import asdict

    import eii_custodian.publicdata
    import sandbox_launch as launch

    workspace = Path(__file__).resolve().parents[2]
    clone = root / "code"
    for name in ("core/src", "custodian/src", "scripts/sandbox_inside"):
        (clone / name).mkdir(parents=True, exist_ok=True)
    listed = subprocess.check_output(
        [
            "git",
            "ls-files",
            "-c",
            "-o",
            "--exclude-standard",
            "--",
            "core/src",
            "custodian/src",
        ],
        cwd=workspace,
        text=True,
    ).splitlines()
    for name in listed:
        # Tracked package configuration (including the release schema registry)
        # is authored code input, and is needed by the ordinary package imports.
        target = clone / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((workspace / name).read_bytes())
    # The source-only test overlay is outside the checkout packages until integration.
    # Walk Python source only, pruning ignored bytecode directories before descent.
    source = Path(eii_custodian.publicdata.__path__[0])
    for folder, directories, filenames in os.walk(source):
        directories[:] = [
            d for d in directories if not d.startswith(".") and d != "__pycache__"
        ]
        for name in filenames:
            if name.endswith(".py"):
                original = Path(folder) / name
                target = (
                    clone
                    / "custodian/src/eii_custodian/publicdata"
                    / original.relative_to(source)
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(original.read_bytes())
    shutil.copytree(root / "repo/review", clone / "custodian/src/review")
    probe = clone / "scripts/sandbox_inside/mobility_weather_probe.py"
    probe.write_text(WEATHER_SANDBOX_PROBE)
    output = root / "output"
    extensions = root / "extensions"
    output.mkdir()
    extensions.mkdir()
    scenario = root / "scenario.json"
    scenario.write_bytes(b"{}")
    outside = root / "outside.txt"
    outside.write_bytes(b"invented outside sentinel")
    layout = launch.Layout(
        clone.resolve(),
        (root / "cache").resolve(),
        output.resolve(),
        extensions.resolve(),
        scenario=scenario.resolve(),
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        command = launch.python_command(
            str(probe.resolve()),
            json.dumps(asdict(spec)),
            str((root / "cache").resolve()),
            str(outside.resolve()),
            str(port),
        )
        return launch.run_in_sandbox("build-world", layout, command, timeout=60)
