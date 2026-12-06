"""Atlas offline dispatch for the two finished downloads."""

from pathlib import Path

import pytest
from custodian.tests.fixtures.atlas.invented import entry, metadata, stream


@pytest.fixture(autouse=True)
def no_real_opener(monkeypatch: pytest.MonkeyPatch) -> None:
    import eii_custodian.publicdata.fetch.transport as transport

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("Atlas test attempted a real opener")

    monkeypatch.setattr(transport.urllib.request, "build_opener", forbidden)


def test_atlas_complete_archive(tmp_path: Path) -> None:
    fixture_cache = tmp_path / "data" / "public_cache"
    fixture_cache.mkdir(parents=True)
    from custodian.tests.fixtures.atlas.invented import configuration
    from custodian.tests.support.fetch_build import run_build

    from eii_custodian.publicdata.atlas.config import Config
    from eii_custodian.publicdata.atlas.contracts import read_selected

    outcome = run_build(
        [entry()],
        metadata,
        fixture_cache,
        lambda: "2026-11-16T00:00:00Z",
        lambda _: None,
        atlas_stream=stream,
        atlas_config=Config.from_mapping(configuration()),
    )
    assert outcome.failure is None
    release = read_selected(fixture_cache, outcome.manifests["atlas_complexity"])
    assert len(release.country_product_year) == 1
    assert release.country_product_year[0].finished_measure == "-123456.654321"
    assert release.country_product_year[0].country_code == "00Q"
    assert len(release.country_partner_product_year) == 2
    directions = {
        (row.reporter_code, row.partner_code)
        for row in release.country_partner_product_year
    }
    assert directions == {("00Q", "00A"), ("00A", "00Q")}
    assert release.manifest["finished_only"] is True
    assert release.manifest["excluded"] == 2
    assert release.country_product_year[0].year == 2091
    assert release.manifest["receipt"]["retrieved_utc"].startswith("2026-11-16")
    assert len(release.fact_lineage) == 6


def build(
    cache,
    *,
    config=None,
    source=None,
    byte_transport=metadata,
    stream_transport=stream,
):
    from custodian.tests.fixtures.atlas.invented import configuration
    from custodian.tests.support.fetch_build import run_build

    from eii_custodian.publicdata.atlas.config import Config

    return run_build(
        [entry() if source is None else source],
        byte_transport,
        cache,
        lambda: "2026-11-16T00:00:00Z",
        lambda _: None,
        atlas_stream=stream_transport,
        atlas_config=Config.from_mapping(configuration() if config is None else config),
    )


def test_atlas_pending_access_and_secret(tmp_path: Path) -> None:
    from dataclasses import replace

    fixture_cache = tmp_path / "data" / "public_cache"
    fixture_cache.mkdir(parents=True)
    from custodian.tests.support.fetch_build import run_build

    from eii_custodian.publicdata.fetch.registry import load_registry

    pending = replace(
        next(row for row in load_registry() if row.source_id == "atlas_complexity"),
        skip_reason="atlas_metadata_unconfirmed",
    )

    def forbidden(_):
        raise AssertionError("pending source requested")

    result = run_build(
        [pending],
        forbidden,
        fixture_cache,
        lambda: "2026-11-16T00:00:00Z",
        lambda _: None,
    )
    assert any("atlas_metadata_unconfirmed" in line for line in result.lines)
    from custodian.tests.fixtures.atlas.invented import configuration

    config = configuration()
    config["access"] = "paid_tier"
    blocked = build(fixture_cache / "paid", config=config, byte_transport=forbidden)
    assert blocked.failure is not None
    assert blocked.failure.check == "access_obstacle"
    assert blocked.failure.source_id == "atlas_complexity"
    assert blocked.lines[-1] == (
        "FAIL atlas_complexity access_obstacle "
        "expected=validated source observed=NO_DATA"
    )
    marked = build(
        fixture_cache / "body",
        byte_transport=lambda url: type(metadata(url))(
            url, b"registration required invented-secret-token", ()
        ),
    )
    assert marked.failure is not None
    assert marked.failure.check == "access_obstacle"
    assert marked.failure.source_id == "atlas_complexity"
    assert marked.lines[-1] == (
        "FAIL atlas_complexity access_obstacle "
        "expected=validated source observed=NO_DATA"
    )
    assert "invented-secret-token" not in repr(marked)


def test_atlas_retries_without_stale_manifest(tmp_path: Path) -> None:
    fixture_cache = tmp_path / "data" / "public_cache"
    fixture_cache.mkdir(parents=True)
    from contextlib import contextmanager
    from types import SimpleNamespace

    from eii_custodian.publicdata.fetch.transport import ATTEMPT_LIMIT

    calls = []

    def chunks():
        yield b"invented-partial"
        raise OSError("invented-secret-token")

    @contextmanager
    def broken(url):
        calls.append(url)
        yield SimpleNamespace(
            final_url=url, hops=(), declared_length=None, chunks=chunks()
        )

    failed = build(fixture_cache, stream_transport=broken)
    assert failed.failure is not None
    assert failed.failure.check == "network_exhausted"
    assert len(calls) == ATTEMPT_LIMIT
    assert "invented-secret-token" not in repr(failed)


def test_atlas_interrupt_keeps_the_complete_manifest(
    tmp_path: Path, monkeypatch
) -> None:
    fixture_cache = tmp_path / "data" / "public_cache"
    fixture_cache.mkdir(parents=True)
    from eii_custodian.publicdata.atlas import fetch
    from eii_custodian.publicdata.atlas.contracts import read_selected

    first = build(fixture_cache)
    digest = first.manifests["atlas_complexity"]
    manifest = read_selected(fixture_cache, digest).manifest
    directory = fixture_cache / "atlas_complexity"
    expected = [
        directory / f"{item['sha256']}.csv"
        for download in manifest["config"]["downloads"]
        for item in [manifest["files"][download["name"]]]
    ]
    expected.extend(
        directory / f"{manifest['outputs'][table]['sha256']}.jsonl"
        for table in fetch.TABLES
    )
    expected.append(directory / f"{digest}.manifest.json")
    original = fetch._publish
    for boundary in range(1, 15):
        seen = []

        def interrupted(source, destination, receipt, seen=seen, boundary=boundary):
            seen.append(destination)
            if len(seen) == boundary:
                raise OSError("invented-interruption")
            original(source, destination, receipt)

        with monkeypatch.context() as patch:
            patch.setattr(fetch, "_publish", interrupted)
            result = build(fixture_cache)
        assert len(seen) == boundary
        assert seen == expected[:boundary]
        assert len(list((directory / "index").glob("*.json"))) == 14
        assert result.failure is not None
        assert result.failure.check == "write_or_stream_failed"
        assert "invented-interruption" not in repr(result)
        assert len(read_selected(fixture_cache, digest).country_product_year) == 1


def test_atlas_hosts_and_binding(tmp_path: Path, monkeypatch) -> None:
    from custodian.tests.method_pin_config_fixture import stage_tracked_configuration

    stage_tracked_configuration(tmp_path / "bind")

    from custodian.tests.fixtures.atlas.invented import configuration

    import commands.build_public as build_public
    import eii_custodian.publicdata.fetch.transport as transport
    from eii_custodian.publicdata.atlas.config import Config, safe_url

    def forbidden(*args, **kwargs):
        raise AssertionError("opener constructed")

    monkeypatch.setattr(transport.urllib.request, "build_opener", forbidden)
    for address in (
        "https://unlisted.invalid/invented",
        "http://www.data.gov.qa/invented",
        "https://invented-storage.invalid/invented",
    ):
        assert safe_url(address) is False
        with pytest.raises(transport.TransportFault):
            with transport.open_https_stream(address):
                raise AssertionError("unsafe address opened")
    config = Config.from_mapping(configuration())
    observed = []

    def byte(url, *, reviewed_urls, token=""):
        observed.append(reviewed_urls)
        return metadata(url)

    def chunks(url, *, reviewed_urls, storage_host, publisher_bytes):
        observed.append(reviewed_urls)
        assert storage_host == config.first_read_storage_host
        assert publisher_bytes[url] == next(
            item.bytes for item in config.downloads if item.url == url
        )
        return stream(url)

    monkeypatch.setattr(build_public, "load_registry", lambda: (entry(),))
    monkeypatch.setattr(build_public, "load_atlas_config", lambda: config)
    monkeypatch.setattr(build_public, "open_https", byte)
    monkeypatch.setattr(build_public, "open_atlas_storage_stream", chunks)
    assert build_public.run(tmp_path / "bind", {}, [], sleep=lambda _: None) == 1
    assert (
        "snapshot_selection_invalid"
        in (tmp_path / "bind" / "data/public_cache/build-log.json").read_text()
    )
    assert observed == [config.reviewed_urls] * (1 + len(config.downloads))


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("url", "https://dataverse.harvard.edu/invented.csv", "download_url"),
        ("fetch_host", "invented.invalid", "blocked_host"),
        ("period_first", "", "period_bounds"),
        ("columns", (), "release_contract"),
        ("row_count_min", 0, "registry_row_bound"),
    ],
)
def test_activated_atlas_registry_entry_checks(field, value, reason):
    from dataclasses import replace

    from eii_custodian.publicdata.atlas.config import AtlasError, load_config
    from eii_custodian.publicdata.atlas.fetch import _entry_check
    from eii_custodian.publicdata.fetch.registry import load_registry

    source = next(row for row in load_registry() if row.key == "atlas_complexity")
    config = load_config()
    _entry_check(source, config)
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        _entry_check(replace(source, **{field: value}), config)


def test_activated_atlas_restored_skip_refuses_fetch(tmp_path):
    from dataclasses import replace

    from eii_custodian.publicdata.atlas.config import AtlasError, load_config
    from eii_custodian.publicdata.atlas.fetch import fetch_atlas
    from eii_custodian.publicdata.fetch.registry import load_registry

    source = next(row for row in load_registry() if row.key == "atlas_complexity")

    def forbidden(*args):
        raise AssertionError("pending source requested")

    with pytest.raises(AtlasError, match=r"^atlas_metadata_unconfirmed$"):
        fetch_atlas(
            replace(source, skip_reason="atlas_metadata_unconfirmed"),
            load_config(),
            forbidden,
            forbidden,
            tmp_path,
            forbidden,
            forbidden,
        )
    assert not list(tmp_path.iterdir())
