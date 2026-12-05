"""Confirmed publisher shape, with invented cells and no acquisition."""

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.atlas.config import AtlasError, Config
from eii_custodian.publicdata.atlas.parse import _rows

ROOT = Path(__file__).resolve().parents[2]
BINDINGS = {
    "country_product_year": {
        "country_iso3_code": "country_code",
        "product_hs92_code": "product_code",
        "year": "year",
        "export_value": "export_value",
        "import_value": "import_value",
    },
    "country_partner_product_year": {
        "country_iso3_code": "reporter_code",
        "partner_iso3_code": "partner_code",
        "product_hs92_code": "product_code",
        "year": "year",
        "export_value": "export_value",
        "import_value": "import_value",
    },
    "country": {"country_iso3_code": "country_code", "country_name": "source_name"},
    "product": {
        "product_hs92_code": "product_code",
        "product_name": "source_description",
    },
}


def confirmed_mapping():
    raw = yaml.safe_load((ROOT / "custodian/publicdata/atlas.yaml").read_text())
    raw["confirmed"] = True
    raw["qatar_key"] = "SYN-country"
    raw["hs_revision"] = "SYN-revision"
    headers = {
        item["name"]: item["observed_header"] for item in raw["first_read_files"]
    }
    for download in raw["downloads"]:
        download["header"] = headers[download["name"]]
        download["columns"] = BINDINGS[download["kind"]].copy()
        download["withheld"] = [
            name for name in download["header"] if name not in download["columns"]
        ]
    return raw


@contextmanager
def confirmed_page_host():
    """Hold the reviewed page host admitted, whatever the allow-list holds."""
    from eii_custodian.publicdata.atlas import config, first_read
    from eii_custodian.publicdata.fetch import allowlist

    host = urlsplit(confirmed_mapping()["page"]).hostname
    assert host is not None
    with pytest.MonkeyPatch.context() as patch:
        for module in (allowlist, config, first_read):
            patch.setattr(module, "ALLOWED_HOSTS", module.ALLOWED_HOSTS | {host})
        yield


def test_t1_confirmed_shape_loads():
    with confirmed_page_host():
        config = Config.from_mapping(confirmed_mapping())
        assert config.confirmed is True
        assert config.qatar_key == "SYN-country"
        assert config.hs_revision == "SYN-revision"


def test_t3_rows_keep_only_bindings_and_stamp_revision(tmp_path):
    with confirmed_page_host():
        config = Config.from_mapping(confirmed_mapping())
        member = config.downloads[0]
        path = tmp_path / "SYN-grain.csv"
        cells = ["SYN-" + name for name in member.header]
        path.write_text(",".join(member.header) + "\n" + ",".join(cells) + "\n")
        expected = {
            target: "SYN-" + source for source, target in member.columns.items()
        }
        expected["hs_revision"] = config.hs_revision
        assert list(_rows(path, member, config)) == [expected]
        assert not set(member.withheld) & set(expected)
        assert not {"SYN-" + name for name in member.withheld} & set(expected.values())
        changed = list(member.header)
        changed[0] = "SYN-unexpected"
        path.write_text(",".join(changed) + "\n" + ",".join(cells) + "\n")
        with pytest.raises(AtlasError, match=r"^header$"):
            list(_rows(path, member, config))


@pytest.mark.parametrize(
    "gap,reason",
    [
        ("download_unbound", "member_schema"),
        ("qatar_key", "metadata_missing"),
        ("hs_revision", "metadata_missing"),
        ("unnamed", "member_schema"),
        ("overlap", "member_schema"),
        ("unconfigured_measure", "member_schema"),
        ("missing_target", "member_schema"),
        ("duplicate_target", "member_schema"),
        ("withheld_duplicate", "member_schema"),
        ("withheld_unknown", "member_schema"),
        ("withheld_type", "configuration_type"),
        ("withheld_empty_name", "metadata_missing"),
        ("withheld_nonstring", "configuration_type"),
        ("header_duplicate", "member_schema"),
        ("observed_header_order", "member_schema"),
        ("absent_withheld", "member_schema"),
    ],
)
def test_t2_isolated_gap_refuses(gap, reason):
    with confirmed_page_host():
        raw = confirmed_mapping()
        member = raw["downloads"][0]
        if gap == "download_unbound":
            member["columns"] = {}
            member["header"] = []
            member["withheld"] = []
        elif gap in {"qatar_key", "hs_revision"}:
            raw[gap] = ""
        elif gap == "unnamed":
            member["withheld"].remove("country_id")
        elif gap == "overlap":
            member["withheld"].append("country_iso3_code")
        elif gap == "unconfigured_measure":
            member["withheld"].remove("global_market_share")
            member["columns"]["global_market_share"] = "global_market_share"
        elif gap == "missing_target":
            del member["columns"]["year"]
            member["withheld"].append("year")
        elif gap == "duplicate_target":
            member["columns"]["year"] = "country_code"
        elif gap == "withheld_duplicate":
            member["withheld"].append(member["withheld"][0])
        elif gap == "withheld_unknown":
            member["withheld"].append("SYN-unknown")
        elif gap == "withheld_type":
            member["withheld"] = "country_id"
        elif gap == "withheld_empty_name":
            member["withheld"][0] = ""
        elif gap == "withheld_nonstring":
            member["withheld"][0] = None
        elif gap == "header_duplicate":
            member["header"] = [*member["header"], member["header"][0]]
        elif gap == "observed_header_order":
            member["header"] = list(reversed(member["header"]))
        elif gap == "absent_withheld":
            del member["withheld"]
        with pytest.raises(AtlasError, match="^" + reason + "$"):
            Config.from_mapping(raw)


def test_t2_absent_withheld_preserves_existing_fixture():
    from custodian.tests.fixtures.atlas.invented import configuration

    raw = configuration()
    assert all("withheld" not in member for member in raw["downloads"])
    config = Config.from_mapping(raw)
    assert all(member.withheld == () for member in config.downloads)
    assert config.confirmed is True


def test_t4_confirmed_shape_satisfies_pub03(monkeypatch):
    with confirmed_page_host():
        from custodian.tests.test_trade_publisher_readings import (
            check_p18_fetch_host_delta,
        )

        from eii_custodian.publicdata.atlas import config

        loaded = Config.from_mapping(confirmed_mapping())
        monkeypatch.setattr(config, "load_config", lambda: loaded)
        check_p18_fetch_host_delta()


@pytest.mark.parametrize(
    "pin",
    [
        "closed_configuration_refuses_rebuild_and_pending",
        "source_measure_pending_still_empty",
        "dictionary_readings_leave_activation_off",
        "country_key_leaves_activation_coverage_and_measure_open",
        "committed_configuration",
        "partial_readings_do_not_activate_downloads",
    ],
)
def test_t5_confirmed_state_twins(pin):
    from eii_custodian.publicdata.atlas.config import load_config

    pending = load_config()
    with confirmed_page_host():
        fixture = Config.from_mapping(confirmed_mapping())
        assert fixture.confirmed is True
        if pin == "closed_configuration_refuses_rebuild_and_pending":
            assert fixture.finished_only is True
            assert fixture.access == pending.access
            assert fixture.source_version == pending.source_version
            assert fixture.raw_rows == pending.raw_rows
            assert fixture.first_read_datasets == pending.first_read_datasets
        elif pin == "source_measure_pending_still_empty":
            assert fixture.measures == pending.measures
            assert fixture.publisher_mapping == "pending"
        elif pin == "dictionary_readings_leave_activation_off":
            assert fixture.hs_revision == "SYN-revision"
            assert all(member.columns for member in fixture.downloads)
        elif pin == "country_key_leaves_activation_coverage_and_measure_open":
            assert fixture.qatar_key == "SYN-country"
            assert all(member.header for member in fixture.downloads)
        elif pin == "committed_configuration":
            assert fixture.first_read_files == pending.first_read_files
            assert fixture.bound_origin == pending.bound_origin
        elif pin == "partial_readings_do_not_activate_downloads":
            assert fixture.byte_bound_origin == pending.byte_bound_origin
            assert fixture.row_bound_origin == pending.row_bound_origin


@pytest.mark.parametrize("index", range(len(BINDINGS)))
@pytest.mark.parametrize("width_change", [-1, 1])
def test_t3_full_header_width_refuses(tmp_path, index, width_change):
    with confirmed_page_host():
        config = Config.from_mapping(confirmed_mapping())
        kind = tuple(BINDINGS)[index]
        member = next(item for item in config.downloads if item.kind == kind)
        fields = ["SYN-" + name for name in member.header]
        fields = fields[:-1] if width_change < 0 else [*fields, "SYN-extra"]
        path = tmp_path / "SYN-width.csv"
        path.write_text(",".join(member.header) + "\n" + ",".join(fields) + "\n")
        with pytest.raises(AtlasError, match=r"^row_schema$"):
            list(_rows(path, member, config))


def test_t3_all_kinds_stamp_only_required_revision(tmp_path):
    with confirmed_page_host():
        config = Config.from_mapping(confirmed_mapping())
        for member in config.downloads:
            path = tmp_path / member.name
            path.write_text(
                ",".join(member.header)
                + "\n"
                + ",".join("SYN-" + name for name in member.header)
                + "\n"
            )
            row = next(_rows(path, member, config))
            if member.kind == "country":
                assert "hs_revision" not in row
            else:
                assert row["hs_revision"] == config.hs_revision
            assert not set(member.withheld) & set(row)
            assert not {"SYN-" + name for name in member.withheld} & set(row.values())


@settings(deadline=None)
@given(st.permutations(tuple(BINDINGS["country_product_year"])))
def test_t3_binding_order_property(names):
    with confirmed_page_host():
        from dataclasses import replace
        from tempfile import TemporaryDirectory

        config = Config.from_mapping(confirmed_mapping())
        member = config.downloads[0]
        reordered = replace(
            member, columns={name: member.columns[name] for name in names}
        )
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "SYN-order.csv"
            path.write_text(
                ",".join(member.header)
                + "\n"
                + ",".join("SYN-" + name for name in member.header)
                + "\n"
            )
            expected = {
                target: "SYN-" + source for source, target in member.columns.items()
            }
            expected["hs_revision"] = config.hs_revision
            assert list(_rows(path, reordered, config)) == [expected]


def test_t5_configuration_takes_the_reading_twin():
    with confirmed_page_host():
        fixture = Config.from_mapping(confirmed_mapping())
        assert fixture.publisher_mapping == "pending"
        assert fixture.qatar_key == "SYN-country"
        assert fixture.qatar_key
        for member in fixture.downloads:
            if member.kind in {"country", "country_product_year"}:
                assert member.columns["country_iso3_code"] == "country_code"
            elif member.kind == "country_partner_product_year":
                assert member.columns["country_iso3_code"] == "reporter_code"
                assert member.columns["partner_iso3_code"] == "partner_code"


def test_t5_pending_downloads_copy_only_reviewed_identities_twin():
    from eii_custodian.publicdata.atlas.config import load_config

    committed = load_config()
    with confirmed_page_host():
        cfg = Config.from_mapping(confirmed_mapping())
        assert hasattr(cfg, "row_bound_origin"), "row and byte origins must be separate"
        assert cfg.byte_bound_origin == "source_evidence"
        assert cfg.row_bound_origin == "lead_counted"
        assert cfg.confirmed is True
        assert cfg.source_version == committed.source_version
        assert cfg.publisher_mapping == "pending"
        first = {
            f.name: f
            for f in cfg.first_read_files
            if f.role in {"grain", "country_dictionary", "product_dictionary"}
        }
        pending = {d.name: d for d in committed.downloads}
        assert {d.name for d in cfg.downloads} == set(first)
        assert len(cfg.downloads) == 7
        for d in cfg.downloads:
            f = first[d.name]
            assert (d.url, d.bytes, d.md5, d.observed_sha256) == (
                f.url,
                f.bytes,
                f.md5,
                f.observed_sha256,
            )
            assert d.rows == pending[d.name].rows
            assert d.rows_counted_on == pending[d.name].rows_counted_on
            assert d.columns
            assert d.header == f.observed_header


def test_confirmed_mapping_without_page_host_refuses():
    from eii_custodian.publicdata.atlas import config, first_read
    from eii_custodian.publicdata.fetch import allowlist

    host = urlsplit(confirmed_mapping()["page"]).hostname
    assert host is not None and host in allowlist.ALLOWED_HOSTS
    assert Config.from_mapping(confirmed_mapping()).confirmed is True
    with pytest.MonkeyPatch.context() as patch:
        for module in (allowlist, config, first_read):
            patch.setattr(module, "ALLOWED_HOSTS", module.ALLOWED_HOSTS - {host})
        with pytest.raises(AtlasError, match=r"^blocked_host$"):
            Config.from_mapping(confirmed_mapping())
