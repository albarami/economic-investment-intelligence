"""Invented Gravity configuration, precision and parser refusal plants."""

from copy import deepcopy
from pathlib import Path

import pytest
from custodian.tests.fixtures.gravity.invented import MEMBERS, archive, configuration


def _parse(tmp_path: Path, members: dict[str, str], raw: dict[str, object]):
    from eii_custodian.publicdata.gravity.config import Config
    from eii_custodian.publicdata.gravity.parse import parse_archive

    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "archive.zip"
    path.write_bytes(archive(members))
    return parse_archive(path, Config.from_mapping(raw), tmp_path / "out")


def test_gravity_closed_configuration_and_confirmed_file() -> None:
    from eii_custodian.publicdata.gravity.config import (
        Config,
        GravityError,
        load_config,
    )

    raw = configuration()
    assert Config.from_mapping(raw).publisher_mapping == "pending"
    pending = load_config()
    assert pending.confirmed is True
    assert pending.access == "visitor"
    assert pending.bound_origin == "source_evidence"
    assert pending.source_version == "202211"
    assert pending.reviewed_urls == (
        "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8",
        "https://www.cepii.fr/DATA_DOWNLOAD/gravity/data/Gravity_csv_V202211.zip",
        "https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf",
    )
    assert pending.page == pending.reviewed_urls[0]
    assert pending.page_sha256 == (
        "7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6"
    )
    assert pending.licence_words == "Licence: Etalab 2.0"
    assert "no registration, no key, no paid tier" in pending.evidence
    assert "2026-11-21" in pending.attribution
    assert pending.year_selection == "native"
    assert pending.archive_bytes == (206_707_748, 206_707_748)
    assert pending.country_widths == (3, 5)
    assert pending.raw_rows == (4_699_296, 4_699_296)
    assert len(pending.members) == 12
    for key in raw:
        broken = deepcopy(raw)
        del broken[key]
        with pytest.raises(GravityError, match="configuration_fields"):
            Config.from_mapping(broken)
    with pytest.raises(GravityError, match="bounds_unconfirmed"):
        Config.from_mapping({**raw, "bound_origin": "pending"})
    with pytest.raises(GravityError, match="publisher_mapping"):
        Config.from_mapping({**raw, "publisher_mapping": "invented"})
    with pytest.raises(GravityError, match="blocked_host"):
        Config.from_mapping(
            {
                **raw,
                "reviewed_urls": ["https://www.data.gov.qa/invented?id=8"],
                "page": "https://www.data.gov.qa/invented?id=8",
            }
        )


def test_gravity_decimal_limits(tmp_path: Path) -> None:
    from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, exact_decimal

    parsed = _parse(tmp_path, dict(MEMBERS), configuration())
    assert parsed["selected"] == 2
    assert parsed["raw"] == 3
    assert parsed["hs_revision"] == "absent"
    assert parsed["hs_detail"] == "recorded marker; no revision inferred"
    for text, total, fraction in (
        ("123456.789", 9, 3),
        ("0.000", 9, 3),
        ("123456789012.3456", 16, 4),
        ("0.0000", 16, 4),
    ):
        assert (
            exact_decimal(
                text, total_digits=total, fractional_digits=fraction, signed=False
            )
            == text
        )
    for text, total, fraction, reason in (
        ("1234567.890", 9, 3, "decimal_total_digits"),
        ("1.1234", 9, 3, "decimal_fractional_digits"),
        ("1234567890123.3456", 16, 4, "decimal_total_digits"),
        ("1.12345", 16, 4, "decimal_fractional_digits"),
    ):
        with pytest.raises(DecimalRefusal, match=reason):
            exact_decimal(
                text, total_digits=total, fractional_digits=fraction, signed=False
            )
    with pytest.raises(DecimalRefusal, match="decimal_format"):
        exact_decimal(1.25, total_digits=9, fractional_digits=3, signed=False)


@pytest.mark.parametrize(
    "old,new,reason",
    [
        ("2091,00A,00B", "2090,00A,00B", "year"),
        ("2091,00A,00B", "2092,00A,00B", "stale_period"),
        ("2091,00A,00B", "2091,00A,00Z", "country_key"),
        ("123456.789", "NA", None),
        ("123456.789", "1234567.890", "decimal_total_digits"),
        ("1,0,0,1", "2,0,0,1", "flag_token"),
        ("..,0.0000", "undeclared,0.0000", "missing_undeclared"),
    ],
)
def test_gravity_row_plants(
    tmp_path: Path, old: str, new: str, reason: str | None
) -> None:
    from eii_custodian.publicdata.gravity.config import GravityError

    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = members["invented-bilateral.csv"].replace(
        old, new, 1
    )
    if reason is None:
        parsed = _parse(tmp_path, members, configuration())
        text = (tmp_path / "out" / "pub_gravity_bilateral.jsonl").read_text()
        assert parsed["selected"] == 2
        assert '"distance": null' in text
        assert "0.0000" in text
        return
    with pytest.raises(GravityError, match=reason):
        _parse(tmp_path, members, configuration())


def test_gravity_narrower_selection_records_excluded_years(tmp_path: Path) -> None:
    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = members["invented-bilateral.csv"].replace(
        "2091,00A,00B,0.000,0,0,0,0,0.0000,0.0000",
        "2090,00Q,00A,1.000,0,0,0,0,0.0000,0.0000\n"
        "2091,00A,00B,0.000,0,0,0,0,0.0000,0.0000",
        1,
    )
    raw = configuration()
    raw["year_selection"] = "narrower"
    raw["raw_rows"] = [4, 4]
    for member in raw["members"]:
        if member["kind"] == "bilateral":
            member["rows"] = [4, 4]
    parsed = _parse(tmp_path, members, raw)
    assert parsed["raw"] == 4
    assert parsed["selected"] == 2
    assert parsed["excluded_coverage"] == [{"year": 2090, "rows": 1}]


def test_gravity_archive_and_bound_plants(tmp_path: Path) -> None:
    from eii_custodian.publicdata.gravity.config import GravityError

    members = dict(MEMBERS)
    with pytest.raises(GravityError, match="member_count"):
        _parse(
            tmp_path / "missing",
            {key: value for key, value in members.items() if "country" not in key},
            configuration(),
        )
    renamed = dict(members)
    renamed["invented-renamed.csv"] = renamed.pop("invented-country.csv")
    with pytest.raises(GravityError, match="inventory"):
        _parse(tmp_path / "renamed", renamed, configuration())
    duplicate = dict(members)
    duplicate["invented-bilateral.csv"] = duplicate["invented-bilateral.csv"].replace(
        "00A,00B", "00Q,00A", 1
    )
    with pytest.raises(GravityError, match="duplicate_trade_key"):
        _parse(tmp_path / "duplicate", duplicate, configuration())
    low = configuration()
    low["raw_rows"] = [4, 4]
    with pytest.raises(GravityError, match="raw_count"):
        _parse(tmp_path / "low", dict(members), low)
    high = configuration()
    high["archive_bytes"] = [1, 2]
    with pytest.raises(GravityError, match="archive_bytes"):
        _parse(tmp_path / "high", dict(members), high)


def test_gravity_does_not_join_baci_countries() -> None:
    from eii_custodian.publicdata.baci.contracts import Country as BaciCountry
    from eii_custodian.publicdata.gravity.contracts import baci_country_is_not_joined

    baci = BaciCountry(
        source_id="cepii_baci",
        source_version="invented",
        country_code="00Q",
        source_name="Invented",
        iso3=None,
    )
    assert baci_country_is_not_joined(baci, "00A", 3) is True


def test_gravity_documented_contract() -> None:
    from dataclasses import fields

    from custodian.tests.repository_root import repository_root

    from eii_custodian.publicdata.gravity.contracts import Bilateral, Country

    root = repository_root(Path(__file__))
    document = (root / "docs/03_DATA_CONTRACTS.md").read_text()
    section = document.split(
        "#### Gravity and Atlas columns and source chain (S2-T25)"
    )[1].split("## 8.")[0]
    assert all(f"`{field.name}`" in section for field in fields(Bilateral))
    assert all(f"`{field.name}`" in section for field in fields(Country))
    assert "total_digits: 5" in section
    assert "total_digits: 14" in section
    sources = "\n".join(
        path.read_text()
        for path in (root / "custodian/src/eii_custodian/publicdata/gravity").glob(
            "*.py"
        )
    )
    assert "eii_product" not in sources


def test_gravity_full_publisher_header(tmp_path):
    raw = configuration()
    raw["members"][1]["header"].append("unused")
    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = (
        "\n".join(
            line + ",unused" for line in members["invented-bilateral.csv"].splitlines()
        )
        + "\n"
    )
    assert _parse(tmp_path, members, raw)["raw"] == 3
    assert "unused" not in (tmp_path / "out/pub_gravity_bilateral.jsonl").read_text()


def test_gravity_inventory_only(tmp_path):
    from hashlib import sha256

    from eii_custodian.publicdata.gravity.config import GravityError

    raw = configuration()
    body = "invented opaque non-CSV body"
    raw["members"].append(
        dict(
            name="invented-label.csv",
            kind="inventory",
            year=None,
            bytes=[len(body), len(body)],
            rows=[7, 7],
            sha256=sha256(body.encode()).hexdigest(),
            header=["label"],
            columns={},
        )
    )
    raw["member_count"] = [3, 3]
    members = {**MEMBERS, "invented-label.csv": body}
    result = _parse(tmp_path / "valid", members, raw)
    assert result["members"][-1]["rows"] == 7
    members["invented-label.csv"] = body[:-1] + "!"
    with pytest.raises(GravityError, match=r"^member_checksum$"):
        _parse(tmp_path / "changed", members, raw)
    members["invented-label.csv"] = body + "!"
    with pytest.raises(GravityError, match=r"^member_bytes$"):
        _parse(tmp_path / "oversized", members, raw)


@pytest.mark.parametrize("code,reason", [("00A.9", None), ("00AB", "dictionary_key")])
def test_gravity_admitted_widths(tmp_path, code, reason):
    from eii_custodian.publicdata.gravity.config import GravityError

    raw = configuration()
    raw.pop("country_width", None)
    raw["country_widths"] = [3, 5]
    members = {name: body.replace("00A", code) for name, body in MEMBERS.items()}
    if reason:
        with pytest.raises(GravityError, match=r"^" + reason + "$"):
            _parse(tmp_path, members, raw)
    else:
        assert _parse(tmp_path, members, raw)["selected"] == 2


@pytest.mark.parametrize(
    "value,expected,reason",
    [
        ("1e+05", "100000", None),
        ("1.5e+02", "150", None),
        ("1.2345e+02", "123.45", None),
        ("1e-02", None, "exponent_negative"),
        ("1e+20", None, "decimal_total_digits"),
        ("1e+" + "9" * 100, None, "decimal_total_digits"),
    ],
)
def test_gravity_nonnegative_expansion(tmp_path, value, expected, reason):
    from eii_custodian.publicdata.gravity.config import GravityError

    raw = configuration()
    raw["measures"][1]["exponent"] = "nonnegative"
    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = members["invented-bilateral.csv"].replace(
        "..,0.0000", value + ",0.0000", 1
    )
    if reason:
        with pytest.raises(GravityError, match=r"^" + reason + "$"):
            _parse(tmp_path, members, raw)
    else:
        result = _parse(tmp_path, members, raw)
        assert result["exponent_expansions"] == dict(
            distance=0, gdp_origin=1, gdp_destination=0
        )
        import json

        rows = [
            json.loads(line)
            for line in (tmp_path / "out/pub_gravity_bilateral.jsonl")
            .read_text()
            .splitlines()
        ]
        assert rows[1]["gdp_origin"] == expected


def test_gravity_exponent_none(tmp_path):
    from eii_custodian.publicdata.gravity.config import GravityError

    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = members["invented-bilateral.csv"].replace(
        "..,0.0000", "1e+05,0.0000", 1
    )
    with pytest.raises(GravityError, match=r"^decimal_format$"):
        _parse(tmp_path, members, configuration())


def test_gravity_empty_missing(tmp_path):
    import json

    from eii_custodian.publicdata.gravity.config import GravityError

    raw = configuration()
    raw["measures"][0]["missing"] = [""]
    raw["flag_missing"] = [""]
    members = dict(MEMBERS)
    members["invented-bilateral.csv"] = members["invented-bilateral.csv"].replace(
        "123456.789,1", ",", 1
    )
    _parse(tmp_path / "valid", members, raw)
    row = json.loads(
        (tmp_path / "valid/out/pub_gravity_bilateral.jsonl").read_text().splitlines()[0]
    )
    assert row["distance"] is None
    assert row["contig"] is None
    measure_undeclared = deepcopy(raw)
    measure_undeclared["measures"][0]["missing"] = ["NA"]
    with pytest.raises(GravityError, match=r"^missing_undeclared$"):
        _parse(tmp_path / "measure-undeclared", members, measure_undeclared)
    flag_undeclared = deepcopy(raw)
    flag_undeclared["flag_missing"] = []
    with pytest.raises(GravityError, match=r"^missing_undeclared$"):
        _parse(tmp_path / "flag-undeclared", members, flag_undeclared)


def test_gravity_committed_measured_counts():
    from eii_custodian.publicdata.gravity.config import load_config

    config = load_config()
    assert config.confirmed
    assert len(config.members) == 12
    assert config.raw_rows == (4_699_296, 4_699_296)
    bilateral = next(member for member in config.members if member.kind == "bilateral")
    assert bilateral.rows == config.raw_rows


def test_gravity_expansion_property():
    from dataclasses import replace
    from decimal import Decimal

    from hypothesis import given
    from hypothesis import strategies as st

    from eii_custodian.publicdata.gravity.config import Config
    from eii_custodian.publicdata.gravity.parse import _expand, _measure

    measure = replace(
        Config.from_mapping(configuration()).measures[1], exponent="nonnegative"
    )

    @given(
        st.integers(min_value=0, max_value=9999),
        st.integers(min_value=0, max_value=999),
        st.integers(min_value=0, max_value=6),
    )
    def check(whole, fraction, power):
        # Same _expand -> _measure arguments as parse_archive's production loop.
        source = f"{whole}.{fraction:03d}e+{power}"
        expanded = _expand(source, measure)
        text, status = _measure(expanded, measure)
        assert status == "present"
        assert "e" not in text.lower()
        assert Decimal(text) == Decimal(source)
        assert _expand(text, measure) == text

    check()


def test_gravity_absent_exponent_defaults_to_none():
    from eii_custodian.publicdata.gravity.config import Config

    raw = configuration()
    for measure in raw["measures"]:
        del measure["exponent"]
    assert all(
        measure.exponent == "none" for measure in Config.from_mapping(raw).measures
    )


@pytest.mark.parametrize("field", ["measure", "flag"])
@pytest.mark.parametrize(
    "token,reason", [(" ", "metadata_missing"), (False, "configuration_type")]
)
def test_gravity_other_missing_tokens_stay_checked(field, token, reason):
    from eii_custodian.publicdata.gravity.config import Config, GravityError

    raw = configuration()
    if field == "measure":
        raw["measures"][0]["missing"] = [token]
    else:
        raw["flag_missing"] = [token]
    with pytest.raises(GravityError, match=r"^" + reason + "$"):
        Config.from_mapping(raw)
