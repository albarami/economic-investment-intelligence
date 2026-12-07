"""Publisher metadata review integrity; all mutations are INVENTED, no network."""

import re
import sys
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from eii_custodian.publicdata.fetch import allowlist, page_records
from eii_custodian.publicdata.fetch.allowlist import approve
from eii_custodian.publicdata.fetch.registry import (
    load_registry,
    read_yaml,
    registry_path,
)

REVIEW = "review/trade_publisher_readings.yaml"
ROOT = Path(__file__).resolve().parents[2]
# Literal host set before P18 (d5ab3131); page readings grant no fetch permission.
PRE_P18 = frozenset(
    {
        "eservices.qfc.qa",
        "www.qfc.qa",
        "www.data.gov.qa",
        "www.data.qa",
        "services7.arcgis.com",
        "data.humdata.org",
        "s3.us-east-1.amazonaws.com",
        "www.geoboundaries.org",
        "github.com",
        "raw.githubusercontent.com",
        "stac.overturemaps.org",
        "overturemaps-us-west-2.s3.us-west-2.amazonaws.com",
        "download.openstreetmap.fr",
        "unstats.un.org",
        "data.worldpop.org",
        "web.archive.org",
        "fdiprojects.invest.qa",
        "www.invest.qa",
        "data.source.coop",
        "ladsweb.modaps.eosdis.nasa.gov",
        "archive-api.open-meteo.com",
        "services.gisqatar.org.qa",
        "monaqasat.mof.gov.qa",
        "ndownloader.figshare.com",
        "44c1cec316ec56bca76dfd65d2882b20.r2.cloudflarestorage.com",
        "download.geoservice.dlr.de",
        "besttime.app",
        "www.qcb.gov.qa",
        "visitqatar.com",
        "www.qncc.qa",
        "manateq.qa",
        "www.edu.gov.qa",
        "myschool.edu.gov.qa",
        "myschools.edu.gov.qa",
    }
)
# S2-T27, OI-484: retained 301 from the bare host qatar-tribune.com to
# www.qatar-tribune.com. Provenance is the allow-list comment in allowlist.py
# and the OI-484 evidence.
R8B_REDIRECT_SOURCE_HOSTS = frozenset({"qatar-tribune.com"})
SOURCES = (
    "un_comtrade",
    "cepii_baci",
    "cepii_gravity",
    "atlas_complexity",
    "wb_wdi",
    "unctad_fdi",
    "imf_weo",
    "ilostat_qat",
)


def readings():
    return read_yaml(registry_path().parent / REVIEW)


def check_source(record):
    """Deciding predicate for the reviewed registry change, never a fetch gate."""
    assert set(record) == {"publisher", "pages", "facts", "pending", "activation"}
    assert record["publisher"]
    assert record["activation"] is False
    assert record["pending"]
    assert record["pages"]
    pages = {page["id"]: page for page in record["pages"]}
    assert len(pages) == len(record["pages"])
    for page in pages.values():
        page_keys = {
            "id",
            "url",
            "read_on",
            "status",
            "complete_body",
            "body_sha256",
            "reading",
            "sentences",
        }
        assert set(page) in (page_keys, page_keys | {"cells"}), "page_keys"
        if "cells" in page:
            assert page["reading"] == "read", "cells_on_unread_page"
        parts = urlsplit(page["url"])
        assert parts.scheme == "https" and parts.hostname
        assert not parts.username and not parts.password and not parts.fragment
        assert date.fromisoformat(page["read_on"]).isoformat() == page["read_on"]
        assert type(page["complete_body"]) is bool
        if page["complete_body"]:
            assert re.fullmatch(r"[a-f0-9]{64}", page["body_sha256"])
        else:
            assert page["body_sha256"] == ""
        if page["reading"] == "read":
            assert page["status"] == 200 and page["complete_body"]
            assert page["sentences"]
        else:
            assert page["reading"] in {
                "http_error",
                "incomplete",
                "app_shell",
                "empty",
                "no_relevant_fact",
            }
            assert page["sentences"] == []
        if "cells" in page:
            cells = page["cells"]
            assert isinstance(cells, list) and cells, "cells_list"
            for cell in cells:
                assert isinstance(cell, dict) and set(cell) == {
                    "row",
                    "column",
                    "mark",
                    "text",
                }, "cell_keys"
                assert isinstance(cell["row"], str) and cell["row"], "cell_row"
                assert isinstance(cell["column"], str) and cell["column"], "cell_column"
                assert isinstance(cell["mark"], str), "cell_mark"
                assert isinstance(cell["text"], str) and (
                    cell["text"] == "" or cell["text"] in page["sentences"]
                ), "cell_text"
                assert cell["mark"] or cell["text"], "cell_empty"
            positions = [(cell["row"], cell["column"]) for cell in cells]
            assert len(positions) == len(set(positions)), "cell_duplicate"
    for fact in record["facts"].values():
        fact_keys = {"confirmed", "value", "page", "sentence"}
        assert set(fact) in (fact_keys, fact_keys | {"cell"}), "fact_keys"
        if "cell" in fact:
            assert isinstance(fact["cell"], dict) and set(fact["cell"]) == {
                "row",
                "column",
            }, "fact_cell_keys"
        assert fact["confirmed"] is True
        assert fact["value"]
        page = pages[fact["page"]]
        assert page["reading"] == "read"
        assert fact["sentence"] in page["sentences"]
        if "cell" in fact:
            assert "cells" in page, "fact_page_cells"
            matches = [
                cell
                for cell in page["cells"]
                if (cell["row"], cell["column"])
                == (fact["cell"]["row"], fact["cell"]["column"])
            ]
            assert len(matches) == 1, "fact_cell_missing"
            assert matches[0]["text"] == fact["sentence"], "fact_cell_sentence"
        if "cells" in page:
            assert "cell" in fact, "fact_cell_required"


def trade_row_has_bound(entry):
    """Decision 0152 option A item 6 keeps Atlas lead counts in its config."""
    if entry.key != "atlas_complexity":
        return entry.row_count_min is not None
    from eii_custodian.publicdata.atlas.config import load_config

    config = load_config()
    return (
        entry.row_count_min is None
        and entry.row_count_max is None
        and config.row_bound_origin == "lead_counted"
        and bool(config.downloads)
        and all(
            len(item.rows) == 2
            and all(type(value) is int for value in item.rows)
            and item.rows[0] == item.rows[1]
            for item in config.downloads
        )
    )


@pytest.mark.parametrize("source", SOURCES)
def test_registry_rows_resolve_to_independent_publisher_readings(source):
    review = readings()
    assert review["review_version"] == "trade-publisher-readings-v1"
    assert set(review["sources"]) == set(SOURCES)
    record = review["sources"][source]
    check_source(record)
    entry = next(item for item in load_registry() if item.key == source)
    assert entry.publisher == record["publisher"]
    assert REVIEW + "#" + source in entry.basis_note
    for page in record["pages"]:
        if page["reading"] == "read":
            assert page["body_sha256"] in entry.basis_note
            assert page["url"] in entry.basis_note
            assert all(sentence in entry.basis_note for sentence in page["sentences"])
    assert entry.skip_reason or trade_row_has_bound(entry)
    assert entry.commit_allowed is False


@pytest.mark.parametrize(
    ("source", "page_id", "url", "body_hash", "access", "licence", "licence_page"),
    [
        (
            "cepii_baci",
            "baci_dataset",
            "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37",
            "0689cf69a963eb0ca6ef05731482b04898bcef215a90127edeb2a78ff4990c60",
            "no registration, no key, no paid tier; free direct download under Etalab 2.0",
            "Etalab 2.0",
            "baci_dataset",
        ),
        (
            "cepii_gravity",
            "gravity",
            "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8",
            "7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6",
            "no registration, no key, no paid tier; free direct download under Etalab 2.0",
            "Etalab 2.0",
            "gravity",
        ),
        (
            "atlas_complexity",
            "atlas",
            "https://atlas.hks.harvard.edu/data-downloads",
            "c880b9e92765c8d5fe42c776da6fe29a2ba6b840ffa5df78e660f60c84fb2b5b",
            "no registration, no key, no paid tier; CC0 1.0 for the Dataverse files; "
            "the guestbook is a form of the web interface only, not met on the anonymous API path",
            "CC0 1.0",
            "atlas_dataverse",
        ),
    ],
)
def test_access_readings_are_dated_and_quote_backed(
    source, page_id, url, body_hash, access, licence, licence_page
):
    record = readings()["sources"][source]
    page = next(item for item in record["pages"] if item["id"] == page_id)
    assert page["url"] == url
    assert page["read_on"] == "2026-11-21"
    assert page["body_sha256"] == body_hash
    assert record["facts"]["visitor_access"] == {
        "confirmed": True,
        "value": access,
        "page": page_id,
        "sentence": page["sentences"][-1],
    }
    assert record["facts"]["licence"]["value"] == licence
    assert record["facts"]["licence"]["page"] == licence_page
    check_source(record)


@pytest.mark.parametrize(
    ("source", "wrong_licence"),
    [
        ("cepii_baci", "CC BY 4.0"),
        ("cepii_gravity", "CC BY 4.0"),
        ("atlas_complexity", "Etalab 2.0"),
    ],
)
def test_access_reading_rejects_a_licence_word_not_on_the_page(source, wrong_licence):
    record = deepcopy(readings()["sources"][source])
    record["facts"]["licence"]["sentence"] = wrong_licence
    with pytest.raises(AssertionError):
        check_source(record)


@pytest.mark.parametrize("plant", ["hash", "sentence", "failed_page", "activation"])
def test_review_rejects_unbacked_confirmation(plant):
    record = deepcopy(readings()["sources"]["un_comtrade"])
    fact = next(iter(record["facts"].values()))
    page = next(item for item in record["pages"] if item["id"] == fact["page"])
    check_source(record)
    if plant == "hash":
        page["body_sha256"] = "invented-not-a-body-hash"
    elif plant == "sentence":
        fact["sentence"] = "INVENTED statement absent from the publisher reading."
    elif plant == "failed_page":
        page.update(status=403, reading="http_error", sentences=[])
    else:
        record["activation"] = True
    with pytest.raises(AssertionError):
        check_source(record)


@pytest.mark.parametrize(
    "host",
    [
        "uncomtrade.org",
        "comtradeplus.un.org",
        "intl-atlas-downloads.s3.amazonaws.com",
        "databank.worldbank.org",
        "datacatalog.worldbank.org",
        "www.worldbank.org",
        "unctadstat.unctad.org",
    ],
)
def test_pub03_refuses_metadata_only_publisher_hosts(host):
    """A read page, including a data index, does not authorize its fetch host."""
    pages = [p for r in readings()["sources"].values() for p in r["pages"]]
    assert any(
        p["reading"] == "read" and urlsplit(p["url"]).hostname == host for p in pages
    )
    assert not approve("https://" + host + "/invented-metadata").ok
    assert not approve("https://" + host + ".invented.invalid/metadata").ok
    assert not approve("http://" + host + "/invented-metadata").ok
    assert not approve("https://" + host + "/metadata?key=invented").ok


P29_LEAD_READ_HOSTS = frozenset({"www.cepii.fr"})
# S2-T26WDI.b3: reviewed publisher host of the WDI release note; not a download host.
WDI_RELEASE_NOTE_HOST = "datatopics.worldbank.org"
# S2-T25, L-1270 and L-3892 item 2: exact confirmed Atlas fetch purpose.
ATLAS_PURPOSE_HOSTS = frozenset({"atlas.hks.harvard.edu", "dataverse.harvard.edu"})


def p18_fetch_hosts():
    """Configured fetch addresses and reviewed redirects, excluding reading-only URLs."""
    from eii_custodian.publicdata.atlas.config import load_config as atlas_config
    from eii_custodian.publicdata.baci.config import load_config as baci_config
    from eii_custodian.publicdata.benchmarks.config import load_policies
    from eii_custodian.publicdata.gravity.config import load_config as gravity_config

    hosts = set()
    for entry in load_registry():
        if entry.key not in SOURCES:
            continue
        # fetch_atlas gates requests on config.confirmed (L-4125 item 3).
        if entry.key != "atlas_complexity" or atlas_config().confirmed:
            if entry.url:
                hosts.add(urlsplit(entry.url).hostname)
            if entry.fetch_host:
                hosts.add(entry.fetch_host)
        policy = entry.comtrade_policy
        if policy is not None and policy.confirmed:
            hosts.update(template.host for template in policy.endpoint_templates)
            hosts.update(policy.allowed_redirect_hosts)
    for config in (baci_config(), gravity_config(), atlas_config()):
        if config.confirmed:
            hosts.update(urlsplit(url).hostname for url in config.reviewed_urls)
    for policy in load_policies().values():
        if policy.confirmed:
            hosts.add(urlsplit(policy.url).hostname)
            hosts.update(urlsplit(url).hostname for url in policy.reviewed_urls)
    return hosts


def p53_fetch_hosts():
    """Exact landmark page/terms frames; no reading-only or inferred redirect host."""
    return {
        urlsplit(url).hostname
        for key, declaration in read_yaml(page_records.REVIEW)["sources"].items()
        if key.startswith("landmark_")
        for url in declaration["reviewed_urls"]
    }


def check_p18_fetch_host_delta():
    read_hosts = {
        urlsplit(page["url"]).hostname
        for record in readings()["sources"].values()
        for page in record["pages"]
        if page["reading"] == "read"
    }
    # L-1270 narrows F3: a read host also needs a configured fetch purpose and
    # reviewed redirects. All P18 fetch policies/URLs remain unconfirmed/empty,
    # except the BACI row: S2-P29 fix 1 admits its host on the lead's
    # publisher-page reading (document 04, BACI pending identity and coverage
    # (S2-T24)), not on a P18 reading.
    fetch_hosts = p18_fetch_hosts()
    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    marker = "S2-T26 export-address lead reading (2026-12-04):"
    assert marker in document, "s2_t26_export_address_reading_missing"
    export_reading = document.split(marker, 1)[1].split("\n\n", 1)[0]
    export_read_hosts = set(re.findall(r"`([a-z0-9.-]+)`", export_reading))
    from eii_custodian.publicdata.atlas.config import load_config as atlas_config

    assert fetch_hosts == P29_LEAD_READ_HOSTS | export_read_hosts | (
        ATLAS_PURPOSE_HOSTS if atlas_config().confirmed else frozenset()
    ), "p18_fetch_hosts"
    # S2-T25 follows the P53 form: a dated lead reading and configured purpose.

    atlas_reading = (
        (ROOT / "docs/04_PUBLIC_DATA_PACK.md")
        .read_text()
        .split("Atlas first-read lead reading (2026-11-29):", 1)[1]
        .split("\n\n", 1)[0]
    )
    atlas_read_hosts = set(re.findall(r"`([a-z0-9.-]+)`", atlas_reading))
    pending = atlas_config()
    if pending.first_read_files:
        fetch_hosts.update(
            urlsplit(item.url).hostname for item in pending.first_read_files
        )
        fetch_hosts.add(pending.first_read_storage_host)
    # S2-T23: the committed first-read source has no reviewed redirect host.
    from eii_custodian.publicdata.comtrade.first_read import load_first_read

    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    marker = "Comtrade first-read lead reading (2026-11-29):"
    assert marker in document, "comtrade_first_read_reading_missing"
    comtrade_reading = document.split(marker, 1)[1].split("\n\n", 1)[0]
    comtrade_read_hosts = set(re.findall(r"`([a-z0-9.-]+)`", comtrade_reading))
    fetch_hosts.add(
        load_first_read(
            ROOT / "custodian/publicdata/comtrade_first_read.yaml"
        ).selectors.host
    )
    # Decision 0093 item 3 preserves the chain. Document 04's dated S2-P53-cit
    # reading explicitly admits these exact page/terms hosts under PUB-03.
    p53_reading = (
        (ROOT / "docs/04_PUBLIC_DATA_PACK.md")
        .read_text()
        .split("### S2-P53-cit terms readings and PUB-03 hosts", 1)[1]
        .split("\n\nPublisher words", 1)[0]
    )
    p53_read_hosts = set(re.findall(r"`([a-z0-9.-]+)`", p53_reading))
    landmark_hosts = p53_fetch_hosts()
    assert landmark_hosts == p53_read_hosts, "p53_reviewed_fetch_hosts"
    from eii_custodian.publicdata.fetch.registry import load_registry

    r8b_reading = document.split("Reviewed reference-page hosts:", 1)[1].split(
        "\n\n", 1
    )[0]
    r8b_hosts = set(re.findall(r"`([a-z0-9.-]+)`", r8b_reading))
    r8b_configured = {
        urlsplit(entry.url).hostname
        for entry in load_registry()
        if entry.source_id
        in (
            "ref_min_wage",
            "ref_wps_report",
            "ref_expansion_method",
            "ref_gov_hours",
            "ref_friday_closure",
            "ref_transit_hours",
            "ref_summer_work",
            "ref_truck_hours",
            "ref_ramadan_public_hours",
            "ref_ramadan_private_hours",
            "ref_ramadan_transit_hours",
            "ref_traffic_index",
        )
        and entry.key != entry.source_id
    }
    assert r8b_hosts == r8b_configured, "r8b_reviewed_fetch_hosts"
    assert R8B_REDIRECT_SOURCE_HOSTS.isdisjoint(r8b_configured), (
        "r8b_redirect_source_configured"
    )
    assert all("www." + host in r8b_configured for host in R8B_REDIRECT_SOURCE_HOSTS), (
        "r8b_redirect_source_target_unconfigured"
    )
    assert R8B_REDIRECT_SOURCE_HOSTS <= allowlist.ALLOWED_HOSTS, (
        "r8b_redirect_source_not_allowed"
    )
    assert PRE_P18 <= allowlist.ALLOWED_HOSTS
    assert (
        allowlist.ALLOWED_HOSTS - PRE_P18
        == (
            (
                (
                    read_hosts
                    | P29_LEAD_READ_HOSTS
                    | export_read_hosts
                    | atlas_read_hosts
                    | comtrade_read_hosts
                )
                & fetch_hosts
            )
            | landmark_hosts
            | r8b_hosts
            | {WDI_RELEASE_NOTE_HOST}
            | R8B_REDIRECT_SOURCE_HOSTS
        )
        - PRE_P18
    ), "pub03_fetch_host_delta"


def test_pub03_fetch_host_delta_matches_readings_and_fetch_configuration():
    check_p18_fetch_host_delta()


def test_pub03_rejects_atlas_hosts_without_configured_first_read(monkeypatch):
    from dataclasses import replace

    from eii_custodian.publicdata.atlas import config

    pending = replace(config.load_config(), first_read_files=())
    monkeypatch.setattr(config, "load_config", lambda: pending)
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


def test_pub03_atlas_host_needs_confirmed_fetch_purpose(monkeypatch):
    from dataclasses import replace

    from eii_custodian.publicdata.atlas import config

    pending = replace(config.load_config(), confirmed=False)
    monkeypatch.setattr(config, "load_config", lambda: pending)
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS - {"atlas.hks.harvard.edu"}
    )
    check_p18_fetch_host_delta()


def test_pub03_atlas_confirmed_purpose_admits_exact_hosts(monkeypatch):
    from dataclasses import replace

    from eii_custodian.publicdata.atlas import config

    confirmed = replace(config.load_config(), confirmed=True)
    monkeypatch.setattr(config, "load_config", lambda: confirmed)
    check_p18_fetch_host_delta()
    unreviewed = replace(
        confirmed,
        reviewed_urls=(
            *confirmed.reviewed_urls,
            "https://syn-unreviewed.invalid/atlas",
        ),
    )
    monkeypatch.setattr(config, "load_config", lambda: unreviewed)
    with pytest.raises(AssertionError, match=r"^p18_fetch_hosts(?:\n|$)"):
        check_p18_fetch_host_delta()
    monkeypatch.setattr(config, "load_config", lambda: confirmed)
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS | {"www.imf.org"}
    )
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


def test_pub03_fetch_host_delta_rejects_planted_extra_host(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS | {"www.imf.org"}
    )
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


def test_pub03_rejects_planted_read_only_host(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS | {"www.worldbank.org"}
    )
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


def test_pub03_redirect_source_rejects_unconfigured_www_target(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        sys.modules[__name__],
        "R8B_REDIRECT_SOURCE_HOSTS",
        frozenset({"example-bare.invalid"}),
    )
    with pytest.raises(
        AssertionError,
        match=r"^r8b_redirect_source_target_unconfigured(?:\n|$)",
    ):
        check_p18_fetch_host_delta()


def test_pub03_redirect_source_rejects_configured_reference_host(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        sys.modules[__name__],
        "R8B_REDIRECT_SOURCE_HOSTS",
        frozenset({"www.ilo.org"}),
    )
    with pytest.raises(
        AssertionError, match=r"^r8b_redirect_source_configured(?:\n|$)"
    ):
        check_p18_fetch_host_delta()


def test_pub03_redirect_source_rejects_host_absent_from_allowlist(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        sys.modules[__name__],
        "R8B_REDIRECT_SOURCE_HOSTS",
        frozenset({"ilo.org"}),
    )
    with pytest.raises(
        AssertionError, match=r"^r8b_redirect_source_not_allowed(?:\n|$)"
    ):
        check_p18_fetch_host_delta()


def test_pub03_rejects_unreviewed_landmark_frame_host(monkeypatch):
    check_p18_fetch_host_delta()
    hosts = p53_fetch_hosts()
    monkeypatch.setattr(
        sys.modules[__name__],
        "p53_fetch_hosts",
        lambda: hosts | {"syn-unlisted-landmark.invalid"},
    )
    with pytest.raises(AssertionError, match=r"^p53_reviewed_fetch_hosts(?:\n|$)"):
        check_p18_fetch_host_delta()


@pytest.mark.parametrize("source", SOURCES)
def test_page_reading_is_independent_of_fetch_permission(monkeypatch, source):
    monkeypatch.setattr(allowlist, "ALLOWED_HOSTS", PRE_P18)
    check_source(readings()["sources"][source])


_BOX4_OPEN = "[ ] free daily/per-call budgets recorded without keys"
_BOX4_TICKED = "[x] free daily/per-call budgets recorded without keys"
_BOX4_UNVERIFIED = "tier binding, reset rule and quota scope remain unverified"
_BOX4_STAYS_OPEN = "criterion 4 stays open"
_BOX4_NARROWING_CITATION = "docs/gate/S2-T23-4-NARROWING.md"
_BOX4_NOT_STATED = "Not stated on the publisher's public page."
_BOX4_PER_CALL = "per-call tier binding"
_BOX4_DAILY_RESET = "daily reset and its time zone"
_BOX4_QUOTA_SCOPE = "quota scope"
_BOX4_RETAINED_HEADING = "Retained reading (the only evidence used)"
_BOX4_FIELDS_HEADING = "The three fields, narrowed"
_BOX4_CITATION_STANDALONE = re.compile(
    r"(?:(?<=^)|(?<=[\s(`]))"
    + re.escape(_BOX4_NARROWING_CITATION)
    + r"(?=$|[\s)`]|[.,;:](?:\s|$))",
    re.MULTILINE,
)
_BOX4_RETRIEVED_LINE = re.compile(r"^- Retrieved: `([^`]*)`", re.MULTILINE)
_BOX4_RETRIEVED_VALUE = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?"
    r"(?:Z|[+-][0-9]{4}|[+-][0-9]{2}:[0-9]{2}))?"
)
_BOX4_BODY_LINE = re.compile(r"^- Body SHA-256: `([^`]*)`", re.MULTILINE)
_BOX4_BODY_VALUE = re.compile(r"[0-9a-f]{64}")
_BOX4_CLOCK = re.compile(
    r"T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.[0-9]+)?"
    r"(?:Z|([+-])([0-9]{2})(?::([0-9]{2})|([0-9]{2})))\Z"
)
_BOX4_DELIMITER_CELL = re.compile(r":?-{3,}:?")
_BOX4_DASH_CELL = re.compile(r":?-+:?")
_INVENTED_RETRIEVED = "2099-01-01T00:00:00+0000"
_INVENTED_BODY_SHA256 = "a" * 64
_BOX4_EXTRA_RECORDED = "Inferred 9 calls."
_BOX4_SHORT_HASH = "b" * 63
_BOX4_ARABIC_INDIC_HOUR = "2099-01-01T\u0662\u0663:\u0665\u0669:\u0665\u0669Z"
_BOX4_FULLWIDTH_OFFSET = "2099-01-01T00:00:00+\uff10\uff13\uff10\uff10"
_BOX4_NON_ASCII_FRACTION = "2099-01-01T00:00:00.\u0665Z"
_BOX4_ARABIC_INDIC_YEAR = "\u0662\u0660\u0669\u0669-01-01"
_BOX4_NO_BREAK_SPACE = "\u00a0"


def _box4_refuse(code: str) -> None:
    raise AssertionError(code)


def _box4_escaped(text: str, pos: int) -> bool:
    """True when a backslash immediately escapes the character at pos."""
    slashes = 0
    cursor = pos - 1
    while cursor >= 0 and text[cursor] == "\\":
        slashes += 1
        cursor -= 1
    return slashes % 2 == 1


def _box4_link_label_end(text: str, open_at: int) -> int | None:
    """Index of the bracket that closes the label opened at open_at."""
    level = 1
    pos = open_at + 1
    while pos < len(text):
        if text[pos] == "\\" and pos + 1 < len(text):
            pos += 2
            continue
        if text[pos] == "`":
            run = re.match(r"`+", text[pos:])
            assert run is not None
            marker = run.group()
            close = re.search(r"(?<!`)" + marker + r"(?!`)", text[pos + len(marker) :])
            if close is not None:
                pos += len(marker) + close.end()
                continue
            pos += len(marker)
            continue
        if text[pos] == "[":
            level += 1
        elif text[pos] == "]":
            level -= 1
            if level == 0:
                return pos
        pos += 1
    return None


def _box4_destination_at(text: str, pos: int) -> tuple[str, int] | None:
    """Return the destination as written and the index after it.

    A backslash escape is kept as written and does not close a parenthesis.
    """
    if pos >= len(text):
        return None
    if text[pos] == "<":
        cursor = pos + 1
        while cursor < len(text):
            if text[cursor] == "\\" and cursor + 1 < len(text):
                cursor += 2
                continue
            if text[cursor] in "<\n":
                return None
            if text[cursor] == ">":
                return text[pos + 1 : cursor], cursor + 1
            cursor += 1
        return None
    level = 0
    cursor = pos
    while cursor < len(text):
        code = ord(text[cursor])
        if code == 0x20 or code < 0x20 or code == 0x7F:
            break
        if text[cursor] == "\\" and cursor + 1 < len(text):
            if text[cursor + 1] == " ":
                break
            cursor += 2
            continue
        if text[cursor] == "(":
            level += 1
            if level > 32:
                return None
        elif text[cursor] == ")":
            if level == 0:
                break
            level -= 1
        cursor += 1
    if cursor == pos or level != 0:
        return None
    return text[pos:cursor], cursor


def _box4_skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos] in " \t\n":
        pos += 1
    return pos


def _box4_title_end(text: str, pos: int) -> int | None:
    """Index after a closed title, or None when this is not one."""
    if pos >= len(text) or text[pos] not in "\"'(":
        return None
    marker = ")" if text[pos] == "(" else text[pos]
    cursor = pos + 1
    while cursor < len(text):
        if text[cursor] == "\\" and cursor + 1 < len(text):
            cursor += 2
            continue
        if text[cursor] == "(" and marker == ")":
            return None
        if text[cursor] == marker:
            return cursor + 1
        cursor += 1
    return None


def _box4_loose_close(text: str, open_paren: int) -> int | None:
    """Index after a closing parenthesis, allowing spaces inside.

    A bracket pair whose destination has a space is not a link. Masking it
    still stops the enclosed path from being read as a standalone citation.
    """
    if open_paren >= len(text) or text[open_paren] != "(":
        return None
    level = 1
    cursor = open_paren + 1
    while cursor < len(text):
        if text[cursor] == "\\" and cursor + 1 < len(text):
            cursor += 2
            continue
        if text[cursor] == "(":
            level += 1
        elif text[cursor] == ")":
            level -= 1
            if level == 0:
                return cursor + 1
        cursor += 1
    return None


def _box4_link_spans(text: str) -> list[tuple[str, str, int, int]]:
    """Closed inline spans: kind, destination as written, start and end."""
    spans: list[tuple[str, str, int, int]] = []
    pos = 0
    while pos < len(text):
        if text[pos] != "[":
            pos += 1
            continue
        start = pos
        kind = "link"
        if pos > 0 and text[pos - 1] == "!" and not _box4_escaped(text, pos - 1):
            start = pos - 1
            kind = "image"
        label_end = _box4_link_label_end(text, pos)
        if label_end is None:
            pos += 1
            continue
        if label_end + 1 >= len(text) or text[label_end + 1] != "(":
            pos += 1
            continue
        cursor = _box4_skip_ws(text, label_end + 2)
        found = _box4_destination_at(text, cursor)
        if found is None:
            pos += 1
            continue
        destination, cursor = found
        after_destination = cursor
        cursor = _box4_skip_ws(text, cursor)
        if cursor != after_destination:
            title_end = _box4_title_end(text, cursor)
            if title_end is not None:
                cursor = _box4_skip_ws(text, title_end)
        if cursor >= len(text) or text[cursor] != ")":
            rejected = _box4_loose_close(text, label_end + 1)
            if rejected is None:
                pos += 1
                continue
            spans.append(("rejected", "", start, rejected))
            pos = rejected
            continue
        spans.append((kind, destination, start, cursor + 1))
        pos = cursor + 1
    return spans


def _box4_mask_spans(text: str) -> str:
    masked = text
    for _kind, _destination, start, end in reversed(_box4_link_spans(text)):
        masked = masked[:start] + " " + masked[end:]
    return masked


def _box4_citation_ok(task: str) -> bool:
    for kind, destination, _start, _end in _box4_link_spans(task):
        if kind == "rejected":
            continue
        if kind == "image":
            continue
        if destination == _BOX4_NARROWING_CITATION:
            return True
    masked = _box4_mask_spans(task)
    return _BOX4_CITATION_STANDALONE.search(masked) is not None


def _box4_heading(line: str) -> tuple[int, str] | None:
    """Return an ATX level and text when the line has zero to three spaces."""
    if len(line) - len(line.lstrip(" ")) > 3:
        return None
    body = line.lstrip(" ")
    marks = 0
    for char in body:
        if char != "#":
            break
        marks += 1
    if marks < 1 or marks > 6:
        return None
    rest = body[marks:]
    if rest == "":
        return marks, ""
    if rest[0] not in " \t":
        return None
    return marks, rest[1:].strip()


def _box4_ends_section(line: str) -> bool:
    found = _box4_heading(line)
    if found is None:
        return False
    level, _text = found
    return level == 1 or level == 2


def _box4_list_item(body: str) -> bool:
    """True when body opens a CommonMark list item."""
    if re.match(r"[-*+](?:[ \t]|$)", body):
        return True
    digits = 0
    while digits < len(body) and body[digits] in "0123456789":
        digits += 1
    if not 1 <= digits <= 9 or digits >= len(body) or body[digits] not in ".)":
        return False
    rest = body[digits + 1 :]
    return rest == "" or rest[0] in " \t"


def _box4_thematic(body: str) -> bool:
    """True when body is a thematic break of one marker."""
    marker = ""
    count = 0
    for char in body:
        if char in " \t":
            continue
        if marker == "":
            marker = char
        if char != marker or marker not in "-*_":
            return False
        count += 1
    return count >= 3


def _box4_setext_paragraph(line: str, *, continuing: bool = False) -> bool:
    """Whether a line starts or continues text above a setext underline."""
    body = line.lstrip(" ")
    if not body.strip(" \t") or body.startswith(">"):
        return False
    if _box4_heading(line) is not None or _box4_thematic(body):
        return False
    if re.match(r"^ {0,3}(`{3,}|~{3,})", line):
        return False
    if _box4_list_item(body):
        # Only an ordered item starting at 1 interrupts a paragraph.
        return (
            continuing
            and re.match(r"[0-9]{1,9}[.)][ \t]+\S", body) is not None
            and re.match(r"1[.)](?:[ \t]|$)", body) is None
        )
    return continuing or len(line) - len(body) <= 3


def _box4_underline_level(line: str) -> int | None:
    """Return 1 for '=' or 2 for '-' when line is only that marker."""
    if len(line) - len(line.lstrip(" ")) > 3:
        return None
    body = line.lstrip(" ")
    if body == "" or body[0] not in "=-":
        return None
    marker = body[0]
    index = 0
    while index < len(body) and body[index] == marker:
        index += 1
    if index == 0 or body[index:].strip(" \t") != "":
        return None
    if marker == "-":
        return 2  # setext level
    return 1


def _box4_setext_level(lines: list[str], index: int) -> int | None:
    """Level when index starts the whole paragraph ending at an underline."""
    if not _box4_setext_paragraph(lines[index]):
        return None
    cursor = index + 1
    while cursor < len(lines):
        level = _box4_underline_level(lines[cursor])
        if level is not None:
            return level
        if not _box4_setext_paragraph(lines[cursor], continuing=True):
            return None
        cursor += 1
    return None


def _box4_html_end(line: str, *, paragraph: bool) -> str | None:
    """HTML block end expression; empty means blank-line termination."""
    body = line.lstrip(" ")
    if len(line) - len(body) > 3:
        return None
    raw = re.match(r"<(script|pre|style|textarea)(?:[ \t>]|$)", body, re.I)
    if raw:
        return r"</" + raw.group(1) + r"[ \t]*>"
    for opener, end in (("<!--", "-->"), ("<?", r"\?>"), ("<![CDATA[", r"\]\]>")):
        if body.startswith(opener):
            return end
    if re.match(r"<![A-Z]", body):
        return ">"
    tags = (
        "address|article|aside|base|basefont|blockquote|body|caption|center|col|"
        "colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|"
        "footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|"
        "li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|"
        "search|section|source|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul"
    )
    if re.match(r"</?(?:" + tags + r")(?:[ \t/>]|$)", body, re.I):
        return ""
    # Type 7 cannot interrupt a paragraph. Refuse ambiguous tag forms by
    # masking the complete block, rather than treating its contents as evidence.
    if not paragraph and re.fullmatch(r"</?[A-Za-z][^<>]*>[ \t]*", body):
        return ""
    return None


def _box4_visible_lines(text: str) -> list[str]:
    """Mask code and HTML, preserving line positions and block boundaries."""
    visible: list[str] = []
    fence: tuple[str, int] | None = None
    html_end: str | None = None
    indented = False
    paragraph = False
    list_context = False
    previous_blank = False
    for line in text.splitlines():
        blank = not line.strip(" \t")
        follows_blank = previous_blank
        previous_blank = blank
        body = line.lstrip(" ")
        indent = len(line) - len(body)
        if fence is not None:
            close = re.fullmatch(r" {0,3}(" + re.escape(fence[0]) + r"+)[ \t]*", line)
            if close and len(close.group(1)) >= fence[1]:
                fence = None
            visible.append("")
            continue
        if html_end is not None:
            if (html_end == "" and blank) or (
                html_end and re.search(html_end, line, re.I)
            ):
                html_end = None
            visible.append("")
            continue
        if indented and (blank or indent >= 4 or line.startswith("\t")):
            visible.append("")
            continue
        indented = False
        item = indent <= 3 and _box4_list_item(body)
        # Deliberately retain the container until a column-zero non-item
        # follows a blank. Hidden block contents cannot open a container.
        if follows_blank and not blank and indent == 0 and not item:
            list_context = False
        list_context = list_context or item
        if list_context and _box4_ends_section(body):
            visible.append(body)
            paragraph = False
            continue
        opening = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if opening and not (opening.group(1)[0] == "`" and "`" in opening.group(2)):
            fence = (opening.group(1)[0], len(opening.group(1)))
            visible.append("")
            paragraph = False
            continue
        # List context is not a paragraph; any HTML start there is ambiguous.
        if list_context and _box4_html_end(line, paragraph=False) is not None:
            _box4_refuse("box4_hash")
        html_end = _box4_html_end(line, paragraph=paragraph)
        if html_end is not None:
            if html_end and re.search(html_end, line, re.I):
                html_end = None
            visible.append("")
            paragraph = False
            continue
        if (
            not (paragraph or list_context)
            and not blank
            and (indent >= 4 or line.startswith("\t"))
        ):
            indented = True
            visible.append("")
            continue
        visible.append(line)
        paragraph = not blank and _box4_setext_paragraph(line, continuing=paragraph)
    return visible


def _box4_heading_lines(lines: list[str]) -> list[str]:
    """Exclude actual tables from setext paragraph candidates."""
    headings = lines.copy()
    index = 0
    while index + 1 < len(lines):
        if _box4_dash_kind(lines[index], lines[index + 1]) != "no":
            _block, end = _box4_take_table(lines, index)
            headings[index:end] = [""] * (end - index)
            index = end
        else:
            index += 1
    return headings


def _box4_section_bounds(text: str, heading: str) -> tuple[int, int, int] | None:
    """Heading line, first content line and the line where the section ends."""
    lines = _box4_heading_lines(_box4_visible_lines(text))
    matches: list[tuple[int, int]] = []
    for index, line in enumerate(lines):
        found = _box4_heading(line)
        if found is not None and found[0] == 2 and found[1] == heading:
            matches.append((index, index + 1))
        elif (
            _box4_setext_level(lines, index) == 2
            and lines[index].strip() == heading
            and index + 1 < len(lines)
            and _box4_underline_level(lines[index + 1]) == 2
        ):
            matches.append((index, index + 2))
    if heading == _BOX4_RETAINED_HEADING and len(matches) > 1:
        _box4_refuse("box4_retained_section")
    if not matches:
        return None
    heading_line, content = matches[0]
    end = len(lines)
    for index in range(content, len(lines)):
        if _box4_ends_section(lines[index]):
            end = index
            break
        if _box4_setext_level(lines, index) in (1, 2):
            end = index
            break
    return heading_line, content, end


def _box4_section(text: str, heading: str) -> str | None:
    bounds = _box4_section_bounds(text, heading)
    if bounds is None:
        return None
    _heading_line, content, end = bounds
    return "\n".join(_box4_visible_lines(text)[content:end])


def _box4_clock_ok(value: str) -> bool:
    """Validate the time and the offset of one whole retrieved value."""
    if "T" not in value:
        return True
    found = _BOX4_CLOCK.fullmatch(value[value.index("T") :])
    if found is None:
        return False
    hour = int(found.group(1))
    minute = int(found.group(2))
    second = int(found.group(3))
    if hour > 23 or minute > 59 or second > 59:
        return False
    if found.group(4) is None:
        return True
    offset_hour_text = found.group(5)
    minute_text = found.group(6)
    if minute_text is None:
        minute_text = found.group(7)
    if offset_hour_text is None or minute_text is None:
        return False
    return int(offset_hour_text) <= 23 and int(minute_text) <= 59


def _box4_date_value_ok(value: str) -> bool:
    found = _BOX4_RETRIEVED_VALUE.fullmatch(value)
    if found is None:
        return False
    try:
        date.fromisoformat(found.group(1))
    except ValueError:
        return False
    return _box4_clock_ok(found.group(0))


def _box4_retrieved_ok(section: str) -> bool:
    found = _BOX4_RETRIEVED_LINE.search(section)
    if found is None:
        return False
    return _box4_date_value_ok(found.group(1))


def _box4_body_hash_ok(section: str) -> bool:
    found = _BOX4_BODY_LINE.search(section)
    if found is None:
        return False
    return _BOX4_BODY_VALUE.fullmatch(found.group(1)) is not None


def _box4_cells(line: str) -> list[str]:
    """Split GFM cells, consuming the backslash that escapes a literal pipe."""
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    cells: list[str] = []
    start = 0
    for pos, char in enumerate(text):
        if char == "|" and (pos == 0 or text[pos - 1] != "\\"):
            cells.append(text[start:pos].strip().replace("\\|", "|"))
            start = pos + 1
    cells.append(text[start:].strip().replace("\\|", "|"))
    return cells


def _box4_table_indent(line: str) -> bool:
    return len(line) - len(line.lstrip(" ")) <= 3 and not line.lstrip(" ").startswith(
        "\t"
    )


def _box4_opens_with_pipe(line: str) -> bool:
    return _box4_table_indent(line) and line.lstrip(" ").startswith("|")


def _box4_dash_kind(header: str, delim: str) -> str:
    """Classify a header and the following line as a GitHub delimiter."""
    if not _box4_table_indent(header) or not _box4_table_indent(delim):
        return "no"
    if "|" not in header:
        return "no"
    header_cells = _box4_cells(header)
    delim_cells = _box4_cells(delim)
    if len(header_cells) == 0 or len(header_cells) != len(delim_cells):
        return "no"
    if not all(_BOX4_DASH_CELL.fullmatch(cell) for cell in delim_cells):
        return "no"
    if any(_BOX4_DELIMITER_CELL.fullmatch(cell) is None for cell in delim_cells):
        return "short"
    return "valid"


def _box4_next_row(line: str) -> bool:
    if not line.strip(" \t") or not _box4_table_indent(line):
        return False
    if _box4_heading(line) is not None:
        return False
    body = line.lstrip(" ")
    if body.startswith(">") or _box4_list_item(body) or _box4_thematic(body):
        return False
    return True


def _box4_take_table(lines: list[str], index: int) -> tuple[list[str], int]:
    block = [lines[index], lines[index + 1]]
    cursor = index + 2
    while cursor < len(lines) and _box4_next_row(lines[cursor]):
        block.append(lines[cursor])
        cursor += 1
    return block, cursor


def _box4_table_lines(section: str) -> list[str]:
    lines = section.splitlines()
    tables: list[list[str]] = []
    index = 0
    while index < len(lines):
        if index + 1 < len(lines):
            kind = _box4_dash_kind(lines[index], lines[index + 1])
            if kind == "short":
                _box4_refuse("box4_fields_table")
            if kind == "valid":
                block, index = _box4_take_table(lines, index)
                tables.append(block)
                continue
            if _box4_opens_with_pipe(lines[index]) and _box4_opens_with_pipe(
                lines[index + 1]
            ):
                block, index = _box4_take_table(lines, index)
                tables.append(block)
                continue
        if _box4_opens_with_pipe(lines[index]):
            _box4_refuse("box4_fields_table")
        index += 1
    if len(tables) > 1:
        _box4_refuse("box4_fields_table")
    if not tables:
        return []
    return tables[0]


def _box4_recorded_rows(section: str) -> list[tuple[str, str]]:
    """Return field and recorded-value cells from the one narrowed table."""
    table = _box4_table_lines(section)
    if len(table) < 2:
        _box4_refuse("box4_fields_table")
    header = _box4_cells(table[0])
    if "Field" not in header or "Recorded value" not in header:
        _box4_refuse("box4_fields_table")
    if header.count("Field") != 1 or header.count("Recorded value") != 1:
        _box4_refuse("box4_fields_table")
    field_index = header.index("Field")
    value_index = header.index("Recorded value")
    width = len(header)
    delimiter = _box4_cells(table[1])
    if len(delimiter) != width or any(
        _BOX4_DELIMITER_CELL.fullmatch(cell) is None for cell in delimiter
    ):
        _box4_refuse("box4_fields_table")
    rows: list[tuple[str, str]] = []
    for line in table[2:]:
        cells = _box4_cells(line)
        if len(cells) != width:
            _box4_refuse("box4_table_row")
        rows.append((cells[field_index], cells[value_index]))
    return rows


def _box4_field_cell(field: str, name: str) -> bool:
    folded = field.casefold()
    if name == _BOX4_QUOTA_SCOPE:
        return (
            folded == name
            or folded.startswith(f"{name} ")
            or folded.startswith(f"{name}(")
        )
    return folded == name


def _box4_recorded_value(rows: list[tuple[str, str]], name: str) -> str | None:
    for field, value in rows:
        if _box4_field_cell(field, name):
            return value
    return None


def _box4_require_field(rows: list[tuple[str, str]], name: str) -> None:
    if _box4_recorded_value(rows, name) != _BOX4_NOT_STATED:
        _box4_refuse("box4_field_row")


def _check_box4(task: str, record: str | None) -> None:
    """Accept an open box with the old wording, or a tick with the narrowing record."""
    open_box = _BOX4_OPEN in task
    ticked_box = _BOX4_TICKED in task
    if open_box and ticked_box:
        _box4_refuse("box4_both_forms")
    if not open_box and not ticked_box:
        _box4_refuse("box4_neither_form")
    if open_box:
        if _BOX4_UNVERIFIED not in task:
            _box4_refuse("box4_open_without_wording")
        if _BOX4_STAYS_OPEN not in task:
            _box4_refuse("box4_open_without_wording")
        return
    if not _box4_citation_ok(task):
        _box4_refuse("box4_ticked_without_citation")
    text = "" if record is None else record
    retained = _box4_section(text, _BOX4_RETAINED_HEADING)
    if retained is None:
        _box4_refuse("box4_retained_section")
        retained = ""
    if not _box4_retrieved_ok(retained):
        _box4_refuse("box4_missing_date")
    if not _box4_body_hash_ok(retained):
        _box4_refuse("box4_hash")
    fields = _box4_section(text, _BOX4_FIELDS_HEADING)
    rows = _box4_recorded_rows("" if fields is None else fields)
    _box4_require_field(rows, _BOX4_PER_CALL)
    _box4_require_field(rows, _BOX4_DAILY_RESET)
    _box4_require_field(rows, _BOX4_QUOTA_SCOPE)
    for _field, value in rows:
        if value != _BOX4_NOT_STATED:
            _box4_refuse("box4_extra_value")


def _box4_open_task(*, unverified: bool, stays_open: bool) -> str:
    lines = [f"- Acceptance criteria: {_BOX4_OPEN}"]
    if unverified:
        lines.append(_BOX4_UNVERIFIED)
    if stays_open:
        lines.append(_BOX4_STAYS_OPEN)
    return "\n".join(lines) + "\n"


def _box4_ticked_task(note: str) -> str:
    return f"- Acceptance criteria: {_BOX4_TICKED}\n{note}\n"


def _box4_standalone_note() -> str:
    return f"See {_BOX4_NARROWING_CITATION}."


def _box4_markdown_note() -> str:
    return f"See [invented narrowing record]({_BOX4_NARROWING_CITATION})."


def _box4_both_task() -> str:
    """Open and ticked together, with a valid citation and both old phrases."""
    return (
        f"- Acceptance criteria: {_BOX4_OPEN}\n"
        f"- Also listed: {_BOX4_TICKED}\n"
        f"{_box4_standalone_note()}\n"
        f"{_BOX4_UNVERIFIED}\n"
        f"{_BOX4_STAYS_OPEN}\n"
    )


def _box4_neither_task() -> str:
    """A valid cited tick with only the acceptance checkbox line removed."""
    cited = _box4_ticked_task(_box4_standalone_note())
    kept = [
        line
        for line in cited.splitlines()
        if _BOX4_OPEN not in line and _BOX4_TICKED not in line
    ]
    return "\n".join(kept) + "\n"


def _box4_field_lines(
    *,
    per_call: bool = True,
    daily_reset: bool = True,
    quota_scope: bool = True,
) -> list[str]:
    lines: list[str] = []
    if per_call:
        lines.append(f"| Per-call tier binding | {_BOX4_NOT_STATED} | invented |")
    if daily_reset:
        lines.append(
            f"| Daily reset and its time zone | {_BOX4_NOT_STATED} | invented |"
        )
    if quota_scope:
        lines.append(
            f"| Quota scope (invented parenthesis) | {_BOX4_NOT_STATED} | invented |"
        )
    return lines


def _box4_table(lines: list[str], *, header: str | None = None) -> list[str]:
    chosen = "| Field | Recorded value | Evidence |" if header is None else header
    return [chosen, "|---|---|---|", *lines]


def _box4_record(
    *,
    retained_heading: bool = True,
    retrieved: str | None = _INVENTED_RETRIEVED,
    retrieved_label: str = "- Retrieved:",
    body_hash: str | None = _INVENTED_BODY_SHA256,
    hash_label: str = "- Body SHA-256:",
    hash_in_retained: bool = True,
    table: list[str] | None = None,
    include_table: bool = True,
) -> str:
    """Build one invented narrowing record. Every default is a valid control."""
    parts: list[str] = []
    if retained_heading:
        parts.append("## Retained reading (the only evidence used)")
    parts.append("- Publisher: invented.")
    if retrieved is not None:
        parts.append(f"{retrieved_label} `{retrieved}`")
    if hash_in_retained and body_hash is not None:
        parts.append(f"{hash_label} `{body_hash}`")
    parts.append("")
    parts.append("## The three fields, narrowed")
    parts.append("Invented field notes.")
    if include_table:
        parts.extend(table if table is not None else _box4_table(_box4_field_lines()))
    if (not hash_in_retained) and body_hash is not None:
        parts.append("")
        parts.append("## Invented other section")
        parts.append(f"{hash_label} `{body_hash}`")
    return "\n".join(parts) + "\n"


def _box4_cited(record: str, *, note: str | None = None) -> tuple[str, str | None]:
    return _box4_ticked_task(note or _box4_standalone_note()), record


def _box4_reordered_table() -> list[str]:
    inferred = _BOX4_EXTRA_RECORDED
    unknown = _BOX4_NOT_STATED
    return _box4_table(
        [
            f"| Per-call tier binding | {unknown} | {inferred} |",
            f"| Daily reset and its time zone | {unknown} | {inferred} |",
            f"| Quota scope (invented parenthesis) | {unknown} | {inferred} |",
        ],
        header="| Field | Evidence | Recorded value |",
    )


def _box4_form_case(case: str) -> tuple[str, str | None] | None:
    if case == "open_control":
        return _box4_open_task(unverified=True, stays_open=True), None
    if case == "open_without_wording":
        return _box4_open_task(unverified=False, stays_open=False), None
    if case == "open_without_unverified_phrase":
        return _box4_open_task(unverified=False, stays_open=True), None
    if case == "open_without_stays_open_phrase":
        return _box4_open_task(unverified=True, stays_open=False), None
    if case == "neither_form":
        return _box4_neither_task(), _box4_record()
    if case == "both_forms":
        return _box4_both_task(), _box4_record()
    return None


def _box4_citation_case(case: str) -> tuple[str, str | None] | None:
    record = _box4_record()
    notes = {
        "ticked_control": _box4_standalone_note(),
        "ticked_markdown_link": _box4_markdown_note(),
        "ticked_without_citation": "See the invented note.",
        "citation_suffix_md_bak": f"See {_BOX4_NARROWING_CITATION}.bak.",
        "citation_trailing_letter": f"See {_BOX4_NARROWING_CITATION}x.",
        "citation_trailing_digit": f"See {_BOX4_NARROWING_CITATION}1.",
        "citation_longer_prefix": f"See prefix/{_BOX4_NARROWING_CITATION}.",
        "citation_link_encoded_suffix": (
            f"[invented]({_BOX4_NARROWING_CITATION}%2Ebak)"
        ),
        "citation_link_literal_suffix": (f"[invented]({_BOX4_NARROWING_CITATION}.bak)"),
        "citation_standalone_encoded_suffix": (f"See {_BOX4_NARROWING_CITATION}%2Ebak"),
        "citation_link_encloses_path": (f"[invented](see {_BOX4_NARROWING_CITATION})"),
        "citation_balanced_parentheses": (f"[invented](x(){_BOX4_NARROWING_CITATION})"),
        "citation_escaped_parenthesis": (f"[invented](x\\){_BOX4_NARROWING_CITATION})"),
        "citation_image": f"![invented]({_BOX4_NARROWING_CITATION})",
        "citation_balanced_then_link": (
            f"[other](x(y)z) [invented]({_BOX4_NARROWING_CITATION})"
        ),
        "citation_link_with_title": (
            f'[invented]({_BOX4_NARROWING_CITATION} "invented title")'
        ),
        "citation_full_stop_nbsp": (
            f"See {_BOX4_NARROWING_CITATION}.{_BOX4_NO_BREAK_SPACE}"
        ),
        "citation_suffix_bak_nbsp": (
            f"See {_BOX4_NARROWING_CITATION}.bak{_BOX4_NO_BREAK_SPACE}"
        ),
    }
    note = notes.get(case)
    if note is None:
        return None
    return _box4_ticked_task(note), record


def _box4_record_case(case: str) -> tuple[str, str | None] | None:
    if case == "ticked_date_only":
        return _box4_cited(_box4_record(retrieved="2099-01-01"))
    if case == "ticked_timestamp_z":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00Z"))
    if case == "ticked_timestamp_colon_offset":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00+00:00"))
    if case == "ticked_timestamp_fractional_negative_offset":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00.5-0300"))
    if case == "ticked_timestamp_negative_colon_offset":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00-00:00"))
    if case == "missing_per_call_row":
        return _box4_cited(
            _box4_record(table=_box4_table(_box4_field_lines(per_call=False)))
        )
    if case == "missing_daily_reset_row":
        return _box4_cited(
            _box4_record(table=_box4_table(_box4_field_lines(daily_reset=False)))
        )
    if case == "missing_quota_scope_row":
        return _box4_cited(
            _box4_record(table=_box4_table(_box4_field_lines(quota_scope=False)))
        )
    if case == "missing_date":
        return _box4_cited(_box4_record(retrieved=None))
    if case == "date_trailing_digit":
        return _box4_cited(_box4_record(retrieved="2099-01-010"))
    if case == "date_bad_offset":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00+99"))
    if case == "date_missing_seconds":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00Z"))
    if case == "date_timestamp_without_offset":
        return _box4_cited(_box4_record(retrieved="2099-01-01T00:00:00"))
    if case == "date_impossible_calendar":
        return _box4_cited(_box4_record(retrieved="2099-02-31"))
    if case == "retrieved_label_retrieved_on":
        return _box4_cited(
            _box4_record(retrieved_label="- Retrieved on:", retrieved="2099-01-01")
        )
    if case == "retrieved_label_not_retrieved":
        return _box4_cited(
            _box4_record(retrieved_label="- NotRetrieved:", retrieved="2099-01-01")
        )
    if case == "retained_section_missing":
        return _box4_cited(_box4_record(retained_heading=False))
    if case == "hash_header_label":
        return _box4_cited(_box4_record(hash_label="- Header SHA-256:"))
    if case == "hash_outside_retained_section":
        return _box4_cited(_box4_record(hash_in_retained=False))
    if case == "hash_63_characters":
        return _box4_cited(_box4_record(body_hash=_BOX4_SHORT_HASH))
    if case == "hash_65_characters":
        return _box4_cited(_box4_record(body_hash="c" * 65))
    if case == "hash_uppercase":
        return _box4_cited(_box4_record(body_hash="A" * 64))
    if case == "table_columns_reordered":
        return _box4_cited(_box4_record(table=_box4_reordered_table()))
    if case == "table_header_like_data_row":
        extra = _box4_table(
            [
                *_box4_field_lines(),
                f"| Field | {_BOX4_EXTRA_RECORDED} | invented |",
            ]
        )
        return _box4_cited(_box4_record(table=extra))
    if case == "table_row_short":
        return _box4_cited(
            _box4_record(table=_box4_table([*_box4_field_lines(), "| short |"]))
        )
    if case == "fields_table_missing":
        return _box4_cited(_box4_record(include_table=False))
    if case == "fields_header_without_names":
        header = "| Topic | Note | Detail |"
        return _box4_cited(
            _box4_record(table=_box4_table(_box4_field_lines(), header=header))
        )
    if case == "extra_value":
        extra = _box4_table(
            [
                *_box4_field_lines(),
                f"| Invented extra field | {_BOX4_EXTRA_RECORDED} | invented |",
            ]
        )
        return _box4_cited(_box4_record(table=extra))
    return None


def _box4_clock_case(case: str) -> tuple[str, str | None] | None:
    stamps = {
        "date_hour_25": "2099-01-01T25:00:00Z",
        "date_minute_60": "2099-01-01T00:60:00Z",
        "date_second_60": "2099-01-01T00:00:60Z",
        "date_offset_plus_99_99": "2099-01-01T00:00:00+99:99",
        "date_offset_plus_2400": "2099-01-01T00:00:00+2400",
        "date_offset_hhmm_minutes_60": "2099-01-01T00:00:00+0060",
        "date_arabic_indic_hour": _BOX4_ARABIC_INDIC_HOUR,
        "date_fullwidth_offset": _BOX4_FULLWIDTH_OFFSET,
        "date_non_ascii_fraction": _BOX4_NON_ASCII_FRACTION,
        "date_arabic_indic_year": _BOX4_ARABIC_INDIC_YEAR,
    }
    stamp = stamps.get(case)
    if stamp is None:
        return None
    return _box4_cited(_box4_record(retrieved=stamp))


def _box4_without_line(record: str, line: str) -> list[str]:
    return [item for item in record.splitlines() if item != line]


def _box4_hash_after(heading_line: str) -> str:
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    lines = _box4_without_line(_box4_record(), hash_line)
    rebuilt: list[str] = []
    fields = f"## {_BOX4_FIELDS_HEADING}"
    for line in lines:
        if line == fields:
            rebuilt.append(heading_line)
            rebuilt.append(hash_line)
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_retrieved_after_h1() -> str:
    retrieved = f"- Retrieved: `{_INVENTED_RETRIEVED}`"
    lines = _box4_without_line(_box4_record(), retrieved)
    rebuilt: list[str] = []
    fields = f"## {_BOX4_FIELDS_HEADING}"
    for line in lines:
        if line == fields:
            rebuilt.append("# Invented other section")
            rebuilt.append(retrieved)
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_table_after_h1() -> str:
    rebuilt: list[str] = []
    inserted = False
    for line in _box4_record().splitlines():
        if not inserted and line.startswith("|"):
            rebuilt.append("# Invented other section")
            inserted = True
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_hash_after_setext(
    underline: str, heading: str = "Invented other section"
) -> str:
    """Place the only body hash after one setext heading."""
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    lines = _box4_without_line(_box4_record(), hash_line)
    rebuilt: list[str] = []
    fields = f"## {_BOX4_FIELDS_HEADING}"
    for line in lines:
        if line == fields:
            rebuilt.append(heading)
            rebuilt.append(underline)
            rebuilt.append(hash_line)
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_retrieved_after_setext_h1() -> str:
    """Place the only retrieved line after one setext level-1 heading."""
    retrieved = f"- Retrieved: `{_INVENTED_RETRIEVED}`"
    lines = _box4_without_line(_box4_record(), retrieved)
    rebuilt: list[str] = []
    fields = f"## {_BOX4_FIELDS_HEADING}"
    for line in lines:
        if line == fields:
            rebuilt.append("Invented other section")
            rebuilt.append("====")
            rebuilt.append(retrieved)
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_table_after_setext_h1() -> str:
    """Place the only fields table after one setext level-1 heading."""
    rebuilt: list[str] = []
    inserted = False
    for line in _box4_record().splitlines():
        if not inserted and line.startswith("|"):
            rebuilt.append("Invented other section")
            rebuilt.append("====")
            inserted = True
        rebuilt.append(line)
    return "\n".join(rebuilt) + "\n"


def _box4_bound_case(case: str) -> tuple[str, str | None] | None:
    if case == "hash_only_after_h1":
        return _box4_cited(_box4_hash_after("# Invented other section"))
    if case == "hash_only_after_indented_h2":
        return _box4_cited(_box4_hash_after(" ## Invented other section"))
    if case == "retrieved_only_after_h1":
        return _box4_cited(_box4_retrieved_after_h1())
    if case == "fields_table_only_after_h1":
        return _box4_cited(_box4_table_after_h1())
    if case == "hash_only_after_setext_h1":
        return _box4_cited(_box4_hash_after_setext("===="))
    if case == "hash_only_after_setext_h2":
        return _box4_cited(_box4_hash_after_setext("----"))
    if case == "retrieved_only_after_setext_h1":
        return _box4_cited(_box4_retrieved_after_setext_h1())
    if case == "fields_table_only_after_setext_h1":
        return _box4_cited(_box4_table_after_setext_h1())
    return None


def _box4_reordered_rows(*recorded: str) -> list[str]:
    names = (
        "Per-call tier binding",
        "Daily reset and its time zone",
        "Quota scope (invented parenthesis)",
    )
    return [
        f"| {name} | invented | {value} |"
        for name, value in zip(names, recorded, strict=True)
    ]


def _box4_table_case(case: str) -> tuple[str, str | None] | None:
    stated = _BOX4_NOT_STATED
    inferred = _BOX4_EXTRA_RECORDED
    if case == "table_duplicate_recorded_header":
        header = "| Field | Recorded value | Recorded value |"
        rows = [
            f"| Per-call tier binding | {stated} | {inferred} |",
            f"| Daily reset and its time zone | {stated} | {inferred} |",
            f"| Quota scope (invented parenthesis) | {stated} | {inferred} |",
        ]
        return _box4_cited(_box4_record(table=_box4_table(rows, header=header)))
    if case == "table_duplicate_field_header":
        header = "| Field | Recorded value | Field |"
        return _box4_cited(
            _box4_record(table=_box4_table(_box4_field_lines(), header=header))
        )
    if case == "table_indented_inferred_row":
        lines = _box4_table(_box4_field_lines())
        lines.append(f" | Field | {inferred} | invented |")
        return _box4_cited(_box4_record(table=lines))
    if case == "table_delimiter_replaced_by_data":
        lines = _box4_table(_box4_field_lines())
        lines[1] = f"| Field | {inferred} | invented |"
        return _box4_cited(_box4_record(table=lines))
    if case == "table_delimiter_wrong_width":
        lines = _box4_table(_box4_field_lines())
        lines[1] = "|---|---|"
        return _box4_cited(_box4_record(table=lines))
    if case == "table_row_two_trailing_pipes":
        lines = _box4_table([*_box4_field_lines(), f"| Extra | {stated} | invented ||"])
        return _box4_cited(_box4_record(table=lines))
    if case == "table_row_long":
        lines = _box4_table(
            [*_box4_field_lines(), f"| Extra | {stated} | invented | more |"]
        )
        return _box4_cited(_box4_record(table=lines))
    if case == "table_second_block":
        lines = _box4_table(_box4_field_lines())
        lines.extend(["", f"| Extra | {stated} | invented |"])
        return _box4_cited(_box4_record(table=lines))
    if case == "table_appended_row_without_leading_pipe":
        lines = _box4_table(_box4_field_lines())
        lines.append(f"Field | {inferred} | invented")
        return _box4_cited(_box4_record(table=lines))
    if case == "table_data_rows_omit_outer_pipes":
        open_rows = [
            f"Per-call tier binding | {stated} | invented",
            f"Daily reset and its time zone | {stated} | invented",
            f"Quota scope (invented parenthesis) | {stated} | invented",
        ]
        return _box4_cited(_box4_record(table=_box4_table(open_rows)))
    if case == "table_second_without_outer_pipes":
        lines = _box4_table(_box4_field_lines())
        lines.extend(
            [
                "",
                "Field | Recorded value | Evidence",
                "---|---|---",
                f"Extra | {stated} | invented",
            ]
        )
        return _box4_cited(_box4_record(table=lines))
    if case == "table_second_one_dash_delimiter":
        lines = _box4_table(_box4_field_lines())
        lines.extend(
            [
                "",
                "Field | Recorded value | Evidence",
                "-|-|-",
                f"Extra | {stated} | invented",
            ]
        )
        return _box4_cited(_box4_record(table=lines))
    if case == "table_pipeless_line_below":
        lines = _box4_table(_box4_field_lines())
        lines.append("invented pipe-less row")
        return _box4_cited(_box4_record(table=lines))
    header = "| Field | Evidence | Recorded value |"
    if case == "table_reordered_accepted":
        rows = _box4_reordered_rows(stated, stated, stated)
        return _box4_cited(_box4_record(table=_box4_table(rows, header=header)))
    single = {
        "table_reordered_per_call_only": 0,
        "table_reordered_daily_reset_only": 1,
        "table_reordered_quota_scope_only": 2,
    }
    index = single.get(case)
    if index is None:
        return None
    values = [stated, stated, stated]
    values[index] = inferred
    rows = _box4_reordered_rows(*values)
    return _box4_cited(_box4_record(table=_box4_table(rows, header=header)))


# FINDINGS ids name the final-byte examples of round b6.
_BOX4_ROUND_HEADINGS = {
    "S1_hash_after_hash_without_space": ("====", "#invented"),
    "S2_hash_after_non_one_list_continuation": (
        "====",
        "Invented other section\n2) invented",
    ),
    "S3_hash_after_seven_hashes": ("----", "####### invented"),
    "M1_hash_after_ten_digits_parenthesis": ("====", "1234567890) invented"),
    "M2_hash_after_ten_digits_period": ("====", "1234567890. invented"),
    "M3_hash_after_multiline_ten_digits": (
        "----",
        "Invented other\n1234567890) invented",
    ),
    "MC1_nine_digit_list_is_not_heading": ("====", "123456789) invented"),
}
_BOX4_ROUND_NOTES = {
    "L1_label_single_code_span_other_destination": "[a `]` b](<x docs/gate/S2-T23-4-NARROWING.md >)",
    "L2_label_double_code_span_other_destination": "[a ``]`` b](<x docs/gate/S2-T23-4-NARROWING.md >)",
    "L3_label_code_contains_apparent_link": "[a `](docs/gate/S2-T23-4-NARROWING.md)` b](other)",
    "LC1_label_code_exact_destination": "See [a `]` b](docs/gate/S2-T23-4-NARROWING.md).",
}


def _box4_round_table(case: str) -> list[str] | None:
    table = _box4_table(_box4_field_lines())
    appended = {
        "T1_two_space_row_without_leading_pipe": "  Field | Inferred 9 calls. | invented",
        "T2_three_space_row_without_leading_pipe": "   Extra | Inferred 9 calls. | invented",
        "T3_escaped_pipe_hides_short_row": "| Invented \\| Not stated on the publisher's public page. | Inferred 9 calls. |",
        "IC4_four_space_line_is_not_row": "    Field | Inferred 9 calls. | invented",
    }
    if case in appended:
        return [*table, appended[case]]
    if case == "T4_second_table_escaped_header_pipe":
        return [
            *table,
            "",
            "Field | Recorded value | Evidence \\| note",
            "---|---|---",
            "Per-call tier binding | Inferred 9 calls. | invented",
        ]
    if case == "C1_escaped_pipe_in_evidence":
        table[2] = table[2].replace("invented |", "invented \\| note |")
        return table
    indents = {
        "IC1_one_space_table": 1,
        "IC2_two_space_table": 2,
        "IC3_three_space_table": 3,
        "I1_four_space_table_after_notes": 4,
        "I2_four_space_table_after_blank": 4,
    }
    if case in indents:
        table = [" " * indents[case] + line for line in table]
        return ["", *table] if case.startswith("I2_") else table
    if case in ("I3_four_space_header_and_rows", "I4_four_space_header_only"):
        table[0] = "    " + table[0]
        if case.startswith("I3_"):
            table[2:] = ["    " + line for line in table[2:]]
        return ["", *table]
    return None


def _box4_round_blocks(case: str) -> str | None:
    record = _box4_record()
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    retrieved = f"- Retrieved: `{_INVENTED_RETRIEVED}`"
    retained = f"## {_BOX4_RETAINED_HEADING}"
    fields = f"## {_BOX4_FIELDS_HEADING}"
    wrappers = {
        "K1_fenced_retained_decoy": ("```", "```"),
        "K2_tilde_retained_decoy": ("~~~", "~~~"),
        "K3_html_retained_decoy": ("<div>", "</div>"),
    }
    if case in wrappers:
        opening, closing = wrappers[case]
        decoy = "\n".join((opening, retained, retrieved, hash_line, closing, "", ""))
        return decoy + _box4_record(body_hash=None)
    wrappers = {
        "K4_fenced_hash": ("```", "```"),
        "K5_html_hash": ("\n<div>", "</div>"),
        "K6_comment_hash": ("\n<!--", "-->"),
    }
    if case in wrappers:
        opening, closing = wrappers[case]
        return record.replace(hash_line, "\n".join((opening, hash_line, closing)))
    if case == "K7_fenced_retrieved":
        return record.replace(retrieved, "\n".join(("```", retrieved, "```")))
    table = "\n".join(_box4_table(_box4_field_lines())) + "\n"
    if case == "K8_fenced_table":
        return record.replace(table, "```\n" + table + "\n```\n")
    if case == "K9_html_table":
        return record.replace(table, "\n<div>\n" + table)
    if case == "K10_fenced_fields_decoy":
        before, after = record.split(fields, 1)
        actual = (fields + after).replace(_BOX4_NOT_STATED, _BOX4_EXTRA_RECORDED, 1)
        return before + "```\n" + fields + after + "\n```\n\n" + actual
    return None


def _box4_round_case(case: str) -> tuple[str, str | None] | None:
    if case in _BOX4_ROUND_HEADINGS:
        underline, heading = _BOX4_ROUND_HEADINGS[case]
        return _box4_cited(_box4_hash_after_setext(underline, heading))
    if case in _BOX4_ROUND_NOTES:
        return _box4_cited(_box4_record(), note=_BOX4_ROUND_NOTES[case])
    table = _box4_round_table(case)
    if table is not None:
        return _box4_cited(_box4_record(table=table))
    record = _box4_round_blocks(case)
    return None if record is None else _box4_cited(record)


# Round b7: sealed list-container, table-pipe and duplicate-heading cases.
_BOX4_LIST_CONTEXT = {
    "N1_type7_after_list_item_hides_heading": "<invented-tag>\n## Invented other\n\n",
    "N2_four_space_heading_after_list_item": "    ## Invented other\n",
    "N3_blank_then_four_space_heading_in_item": "\n    ## Invented other\n",
    "N4_blank_then_five_space_heading_in_item": "\n     ## Invented other\n",
    "N5_continuation_then_four_space_heading": "  invented continuation\n    ## Invented other\n",
    "N6_two_space_type7_after_list_item": "  <invented-tag>\n## Invented other\n\n",
    "N7_blank_then_two_space_type7_in_item": "\n  <invented-tag>\n## Invented other\n\n",
    "N8_ordered_item_then_four_space_heading": "1. invented\n    ## Invented other\n",
    "N9_ordered_item_then_type7": "1. invented\n<invented-tag>\n## Invented other\n\n",
    "N10_blank_then_four_space_h1_in_item": "\n    # Invented other\n",
    "N11_star_item_then_four_space_heading": "* invented\n    ## Invented other\n",
    "NR1_continuation_then_type7_kept_refusal": "  invented continuation\n<invented-tag>\n## Invented other\n\n",
    "NC1_blank_then_column0_type7_control": "\n<invented-tag>\n## Invented other\n\n",
}
_BOX4_PIPE_RUNS = {
    "D1_second_table_double_backslash_header": 2,
    "D2_second_table_four_backslash_header": 4,
    "DK1_second_table_three_backslash_header_kept": 3,
}


def _box4_round7_case(case: str) -> tuple[str, str | None] | None:
    record = _box4_record()
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    retrieved = f"- Retrieved: `{_INVENTED_RETRIEVED}`"
    retained = f"## {_BOX4_RETAINED_HEADING}"
    if case in _BOX4_LIST_CONTEXT:
        return _box4_cited(
            record.replace(hash_line, _BOX4_LIST_CONTEXT[case] + hash_line)
        )
    if case in _BOX4_PIPE_RUNS:
        slashes = "\\" * _BOX4_PIPE_RUNS[case]
        return _box4_cited(
            record + "\nField | Recorded value | Evidence " + slashes + "| note\n"
            "---|---|---\nPer-call tier binding | Inferred 9 calls. | invented\n"
        )
    if case == "D3_row_double_backslash_pipe_hides_short_row":
        return _box4_cited(
            record
            + "| Invented "
            + "\\" * 2
            + "| "
            + _BOX4_NOT_STATED
            + " | Inferred 9 calls. |\n"
        )
    if case == "DC1_evidence_cell_double_backslash_pipe":
        return _box4_cited(
            record.replace("invented |", "invented " + "\\" * 2 + "| note |", 1)
        )
    if case == "R1_nested_retained_heading_first":
        prefix = "\n".join(
            ("- Invented note.", "", "  " + retained, retrieved, hash_line, "", "")
        )
        return _box4_cited(prefix + _box4_record(body_hash=None))
    if case == "R2_two_top_level_retained_first_with_hash":
        return _box4_cited("\n".join((retained, retrieved, hash_line, "", "")) + record)
    if case == "R3_two_top_level_retained_only_second_with_hash":
        return _box4_cited("\n".join((retained, retrieved, "", "")) + record)
    if case == "R4_nested_retained_heading_after_fields":
        suffix = "\n".join(
            ("", "- Invented note.", "", "  " + retained, retrieved, hash_line, "")
        )
        return _box4_cited(record + suffix)
    return None


# Round b8: sealed HTML starts after closed list items and plant controls.
_BOX4_ROUND8_HASH_PREFIXES = {
    "X1_blank_one_space_type7_hides_hash": "\n <invented-tag>\n",
    "X3_ordered_blank_two_space_type7_hides_hash": "1. invented\n\n  <invented-tag>\n",
    "X8_fence_closes_list_then_type7_hides_hash": "```\ninvented\n```\n<invented-tag>\n",
    "X9_thematic_break_then_type7_hides_hash": "___\n<invented-tag>\n",
    "X6_type6_in_item_hides_heading": "  <div>\n## Invented other\n\n",
    "XM1_empty_dash_item_after_closed_list_then_indented_heading": "\nInvented paragraph.\n\n-\n    ## Invented other\n",
}


def _box4_round8_case(case: str) -> tuple[str, str | None] | None:
    record = _box4_record()
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    retrieved = f"- Retrieved: `{_INVENTED_RETRIEVED}`"
    if case in _BOX4_ROUND8_HASH_PREFIXES:
        return _box4_cited(
            record.replace(hash_line, _BOX4_ROUND8_HASH_PREFIXES[case] + hash_line)
        )
    if case == "X4_blank_one_space_type7_hides_date":
        return _box4_cited(record.replace(retrieved, "\n <invented-tag>\n" + retrieved))
    if case == "X7_second_retained_setext_after_fields":
        suffix = "\n".join(
            ("", _BOX4_RETAINED_HEADING, "---", retrieved, hash_line, "")
        )
        return _box4_cited(record + suffix)
    return None


def _box4_invented(case: str) -> tuple[str, str | None]:
    found = _box4_form_case(case)
    if found is None:
        found = _box4_citation_case(case)
    if found is None:
        found = _box4_record_case(case)
    if found is None:
        found = _box4_clock_case(case)
    if found is None:
        found = _box4_bound_case(case)
    if found is None:
        found = _box4_table_case(case)
    if found is None:
        found = _box4_round_case(case)
    if found is None:
        found = _box4_round7_case(case)
    if found is None:
        found = _box4_round8_case(case)
    if found is None:
        raise AssertionError("box4_unknown_case")
    return found


def test_comtrade_box4_is_open_with_old_wording_or_ticked_with_narrowing():
    task = (ROOT / "TASKS.md").read_text().split("### S2-T23 —", 1)[1]
    task = task.split("### ", 1)[0]
    record = None
    if _BOX4_TICKED in task:
        record = (ROOT / "docs/gate/S2-T23-4-NARROWING.md").read_text()
    _check_box4(task, record)


@pytest.mark.parametrize(
    ("case", "code"),
    [
        pytest.param("open_control", None, id="open_control"),
        pytest.param("ticked_control", None, id="ticked_control"),
        pytest.param("ticked_markdown_link", None, id="ticked_markdown_link"),
        pytest.param("ticked_date_only", None, id="ticked_date_only"),
        pytest.param("ticked_timestamp_z", None, id="ticked_timestamp_z"),
        pytest.param(
            "ticked_timestamp_colon_offset",
            None,
            id="ticked_timestamp_colon_offset",
        ),
        pytest.param(
            "ticked_timestamp_fractional_negative_offset",
            None,
            id="ticked_timestamp_fractional_negative_offset",
        ),
        pytest.param(
            "ticked_timestamp_negative_colon_offset",
            None,
            id="ticked_timestamp_negative_colon_offset",
        ),
        pytest.param("both_forms", "box4_both_forms", id="both_forms"),
        pytest.param("neither_form", "box4_neither_form", id="neither_form"),
        pytest.param(
            "open_without_wording",
            "box4_open_without_wording",
            id="open_without_wording",
        ),
        pytest.param(
            "open_without_unverified_phrase",
            "box4_open_without_wording",
            id="open_without_unverified_phrase",
        ),
        pytest.param(
            "open_without_stays_open_phrase",
            "box4_open_without_wording",
            id="open_without_stays_open_phrase",
        ),
        pytest.param(
            "ticked_without_citation",
            "box4_ticked_without_citation",
            id="ticked_without_citation",
        ),
        pytest.param(
            "citation_suffix_md_bak",
            "box4_ticked_without_citation",
            id="citation_suffix_md_bak",
        ),
        pytest.param(
            "citation_trailing_letter",
            "box4_ticked_without_citation",
            id="citation_trailing_letter",
        ),
        pytest.param(
            "citation_trailing_digit",
            "box4_ticked_without_citation",
            id="citation_trailing_digit",
        ),
        pytest.param(
            "citation_longer_prefix",
            "box4_ticked_without_citation",
            id="citation_longer_prefix",
        ),
        pytest.param(
            "citation_link_encoded_suffix",
            "box4_ticked_without_citation",
            id="citation_link_encoded_suffix",
        ),
        pytest.param(
            "citation_link_literal_suffix",
            "box4_ticked_without_citation",
            id="citation_link_literal_suffix",
        ),
        pytest.param(
            "citation_standalone_encoded_suffix",
            "box4_ticked_without_citation",
            id="citation_standalone_encoded_suffix",
        ),
        pytest.param(
            "citation_link_encloses_path",
            "box4_ticked_without_citation",
            id="citation_link_encloses_path",
        ),
        pytest.param(
            "citation_balanced_parentheses",
            "box4_ticked_without_citation",
            id="citation_balanced_parentheses",
        ),
        pytest.param(
            "citation_escaped_parenthesis",
            "box4_ticked_without_citation",
            id="citation_escaped_parenthesis",
        ),
        pytest.param(
            "citation_image",
            "box4_ticked_without_citation",
            id="citation_image",
        ),
        pytest.param(
            "citation_balanced_then_link",
            None,
            id="citation_balanced_then_link",
        ),
        pytest.param(
            "citation_link_with_title",
            None,
            id="citation_link_with_title",
        ),
        pytest.param(
            "citation_full_stop_nbsp",
            None,
            id="citation_full_stop_nbsp",
        ),
        pytest.param(
            "citation_suffix_bak_nbsp",
            "box4_ticked_without_citation",
            id="citation_suffix_bak_nbsp",
        ),
        pytest.param(
            "missing_per_call_row", "box4_field_row", id="missing_per_call_row"
        ),
        pytest.param(
            "missing_daily_reset_row",
            "box4_field_row",
            id="missing_daily_reset_row",
        ),
        pytest.param(
            "missing_quota_scope_row",
            "box4_field_row",
            id="missing_quota_scope_row",
        ),
        pytest.param("missing_date", "box4_missing_date", id="missing_date"),
        pytest.param(
            "date_trailing_digit", "box4_missing_date", id="date_trailing_digit"
        ),
        pytest.param("date_bad_offset", "box4_missing_date", id="date_bad_offset"),
        pytest.param(
            "date_missing_seconds",
            "box4_missing_date",
            id="date_missing_seconds",
        ),
        pytest.param(
            "date_timestamp_without_offset",
            "box4_missing_date",
            id="date_timestamp_without_offset",
        ),
        pytest.param(
            "date_impossible_calendar",
            "box4_missing_date",
            id="date_impossible_calendar",
        ),
        pytest.param("date_hour_25", "box4_missing_date", id="date_hour_25"),
        pytest.param("date_minute_60", "box4_missing_date", id="date_minute_60"),
        pytest.param("date_second_60", "box4_missing_date", id="date_second_60"),
        pytest.param(
            "date_offset_plus_99_99",
            "box4_missing_date",
            id="date_offset_plus_99_99",
        ),
        pytest.param(
            "date_offset_plus_2400",
            "box4_missing_date",
            id="date_offset_plus_2400",
        ),
        pytest.param(
            "date_offset_hhmm_minutes_60",
            "box4_missing_date",
            id="date_offset_hhmm_minutes_60",
        ),
        pytest.param(
            "date_arabic_indic_hour",
            "box4_missing_date",
            id="date_arabic_indic_hour",
        ),
        pytest.param(
            "date_fullwidth_offset",
            "box4_missing_date",
            id="date_fullwidth_offset",
        ),
        pytest.param(
            "date_non_ascii_fraction",
            "box4_missing_date",
            id="date_non_ascii_fraction",
        ),
        pytest.param(
            "date_arabic_indic_year",
            "box4_missing_date",
            id="date_arabic_indic_year",
        ),
        pytest.param(
            "retrieved_label_retrieved_on",
            "box4_missing_date",
            id="retrieved_label_retrieved_on",
        ),
        pytest.param(
            "retrieved_label_not_retrieved",
            "box4_missing_date",
            id="retrieved_label_not_retrieved",
        ),
        pytest.param(
            "retained_section_missing",
            "box4_retained_section",
            id="retained_section_missing",
        ),
        pytest.param("hash_header_label", "box4_hash", id="hash_header_label"),
        pytest.param(
            "hash_outside_retained_section",
            "box4_hash",
            id="hash_outside_retained_section",
        ),
        pytest.param("hash_63_characters", "box4_hash", id="hash_63_characters"),
        pytest.param("hash_65_characters", "box4_hash", id="hash_65_characters"),
        pytest.param("hash_uppercase", "box4_hash", id="hash_uppercase"),
        pytest.param("hash_only_after_h1", "box4_hash", id="hash_only_after_h1"),
        pytest.param(
            "hash_only_after_indented_h2",
            "box4_hash",
            id="hash_only_after_indented_h2",
        ),
        pytest.param(
            "retrieved_only_after_h1",
            "box4_missing_date",
            id="retrieved_only_after_h1",
        ),
        pytest.param(
            "fields_table_only_after_h1",
            "box4_fields_table",
            id="fields_table_only_after_h1",
        ),
        pytest.param(
            "hash_only_after_setext_h1",
            "box4_hash",
            id="hash_only_after_setext_h1",
        ),
        pytest.param(
            "hash_only_after_setext_h2",
            "box4_hash",
            id="hash_only_after_setext_h2",
        ),
        pytest.param(
            "retrieved_only_after_setext_h1",
            "box4_missing_date",
            id="retrieved_only_after_setext_h1",
        ),
        pytest.param(
            "fields_table_only_after_setext_h1",
            "box4_fields_table",
            id="fields_table_only_after_setext_h1",
        ),
        pytest.param(
            "table_columns_reordered",
            "box4_field_row",
            id="table_columns_reordered",
        ),
        pytest.param(
            "table_header_like_data_row",
            "box4_extra_value",
            id="table_header_like_data_row",
        ),
        pytest.param("table_row_short", "box4_table_row", id="table_row_short"),
        pytest.param(
            "table_duplicate_recorded_header",
            "box4_fields_table",
            id="table_duplicate_recorded_header",
        ),
        pytest.param(
            "table_duplicate_field_header",
            "box4_fields_table",
            id="table_duplicate_field_header",
        ),
        pytest.param(
            "table_indented_inferred_row",
            "box4_extra_value",
            id="table_indented_inferred_row",
        ),
        pytest.param(
            "table_delimiter_replaced_by_data",
            "box4_fields_table",
            id="table_delimiter_replaced_by_data",
        ),
        pytest.param(
            "table_delimiter_wrong_width",
            "box4_fields_table",
            id="table_delimiter_wrong_width",
        ),
        pytest.param(
            "table_row_two_trailing_pipes",
            "box4_table_row",
            id="table_row_two_trailing_pipes",
        ),
        pytest.param("table_row_long", "box4_table_row", id="table_row_long"),
        pytest.param(
            "table_second_block",
            "box4_fields_table",
            id="table_second_block",
        ),
        pytest.param(
            "table_appended_row_without_leading_pipe",
            "box4_extra_value",
            id="table_appended_row_without_leading_pipe",
        ),
        pytest.param(
            "table_data_rows_omit_outer_pipes",
            None,
            id="table_data_rows_omit_outer_pipes",
        ),
        pytest.param(
            "table_second_without_outer_pipes",
            "box4_fields_table",
            id="table_second_without_outer_pipes",
        ),
        pytest.param(
            "table_second_one_dash_delimiter",
            "box4_fields_table",
            id="table_second_one_dash_delimiter",
        ),
        pytest.param(
            "table_pipeless_line_below",
            "box4_table_row",
            id="table_pipeless_line_below",
        ),
        pytest.param("table_reordered_accepted", None, id="table_reordered_accepted"),
        pytest.param(
            "table_reordered_per_call_only",
            "box4_field_row",
            id="table_reordered_per_call_only",
        ),
        pytest.param(
            "table_reordered_daily_reset_only",
            "box4_field_row",
            id="table_reordered_daily_reset_only",
        ),
        pytest.param(
            "table_reordered_quota_scope_only",
            "box4_field_row",
            id="table_reordered_quota_scope_only",
        ),
        pytest.param(
            "fields_table_missing",
            "box4_fields_table",
            id="fields_table_missing",
        ),
        pytest.param(
            "fields_header_without_names",
            "box4_fields_table",
            id="fields_header_without_names",
        ),
        pytest.param("extra_value", "box4_extra_value", id="extra_value"),
        pytest.param(
            "S1_hash_after_hash_without_space",
            "box4_hash",
            id="S1_hash_after_hash_without_space",
        ),
        pytest.param(
            "S2_hash_after_non_one_list_continuation",
            "box4_hash",
            id="S2_hash_after_non_one_list_continuation",
        ),
        pytest.param(
            "S3_hash_after_seven_hashes", "box4_hash", id="S3_hash_after_seven_hashes"
        ),
        pytest.param(
            "M1_hash_after_ten_digits_parenthesis",
            "box4_hash",
            id="M1_hash_after_ten_digits_parenthesis",
        ),
        pytest.param(
            "M2_hash_after_ten_digits_period",
            "box4_hash",
            id="M2_hash_after_ten_digits_period",
        ),
        pytest.param(
            "M3_hash_after_multiline_ten_digits",
            "box4_hash",
            id="M3_hash_after_multiline_ten_digits",
        ),
        pytest.param(
            "MC1_nine_digit_list_is_not_heading",
            None,
            id="MC1_nine_digit_list_is_not_heading",
        ),
        pytest.param(
            "L1_label_single_code_span_other_destination",
            "box4_ticked_without_citation",
            id="L1_label_single_code_span_other_destination",
        ),
        pytest.param(
            "L2_label_double_code_span_other_destination",
            "box4_ticked_without_citation",
            id="L2_label_double_code_span_other_destination",
        ),
        pytest.param(
            "L3_label_code_contains_apparent_link",
            "box4_ticked_without_citation",
            id="L3_label_code_contains_apparent_link",
        ),
        pytest.param(
            "LC1_label_code_exact_destination",
            None,
            id="LC1_label_code_exact_destination",
        ),
        pytest.param(
            "T1_two_space_row_without_leading_pipe",
            "box4_extra_value",
            id="T1_two_space_row_without_leading_pipe",
        ),
        pytest.param(
            "T2_three_space_row_without_leading_pipe",
            "box4_extra_value",
            id="T2_three_space_row_without_leading_pipe",
        ),
        pytest.param(
            "T3_escaped_pipe_hides_short_row",
            "box4_table_row",
            id="T3_escaped_pipe_hides_short_row",
        ),
        pytest.param(
            "T4_second_table_escaped_header_pipe",
            "box4_fields_table",
            id="T4_second_table_escaped_header_pipe",
        ),
        pytest.param(
            "C1_escaped_pipe_in_evidence", None, id="C1_escaped_pipe_in_evidence"
        ),
        pytest.param(
            "I1_four_space_table_after_notes",
            "box4_fields_table",
            id="I1_four_space_table_after_notes",
        ),
        pytest.param(
            "I2_four_space_table_after_blank",
            "box4_fields_table",
            id="I2_four_space_table_after_blank",
        ),
        pytest.param(
            "I3_four_space_header_and_rows",
            "box4_fields_table",
            id="I3_four_space_header_and_rows",
        ),
        pytest.param(
            "I4_four_space_header_only",
            "box4_fields_table",
            id="I4_four_space_header_only",
        ),
        pytest.param("IC1_one_space_table", None, id="IC1_one_space_table"),
        pytest.param("IC2_two_space_table", None, id="IC2_two_space_table"),
        pytest.param("IC3_three_space_table", None, id="IC3_three_space_table"),
        pytest.param(
            "IC4_four_space_line_is_not_row", None, id="IC4_four_space_line_is_not_row"
        ),
        pytest.param(
            "K1_fenced_retained_decoy", "box4_hash", id="K1_fenced_retained_decoy"
        ),
        pytest.param(
            "K2_tilde_retained_decoy", "box4_hash", id="K2_tilde_retained_decoy"
        ),
        pytest.param(
            "K3_html_retained_decoy", "box4_hash", id="K3_html_retained_decoy"
        ),
        pytest.param("K4_fenced_hash", "box4_hash", id="K4_fenced_hash"),
        pytest.param("K5_html_hash", "box4_hash", id="K5_html_hash"),
        pytest.param("K6_comment_hash", "box4_hash", id="K6_comment_hash"),
        pytest.param(
            "K7_fenced_retrieved", "box4_missing_date", id="K7_fenced_retrieved"
        ),
        pytest.param("K8_fenced_table", "box4_fields_table", id="K8_fenced_table"),
        pytest.param("K9_html_table", "box4_fields_table", id="K9_html_table"),
        pytest.param(
            "K10_fenced_fields_decoy", "box4_field_row", id="K10_fenced_fields_decoy"
        ),
        pytest.param(
            "N1_type7_after_list_item_hides_heading",
            "box4_hash",
            id="N1_type7_after_list_item_hides_heading",
        ),
        pytest.param(
            "N2_four_space_heading_after_list_item",
            "box4_hash",
            id="N2_four_space_heading_after_list_item",
        ),
        pytest.param(
            "N3_blank_then_four_space_heading_in_item",
            "box4_hash",
            id="N3_blank_then_four_space_heading_in_item",
        ),
        pytest.param(
            "N4_blank_then_five_space_heading_in_item",
            "box4_hash",
            id="N4_blank_then_five_space_heading_in_item",
        ),
        pytest.param(
            "N5_continuation_then_four_space_heading",
            "box4_hash",
            id="N5_continuation_then_four_space_heading",
        ),
        pytest.param(
            "N6_two_space_type7_after_list_item",
            "box4_hash",
            id="N6_two_space_type7_after_list_item",
        ),
        pytest.param(
            "N7_blank_then_two_space_type7_in_item",
            "box4_hash",
            id="N7_blank_then_two_space_type7_in_item",
        ),
        pytest.param(
            "N8_ordered_item_then_four_space_heading",
            "box4_hash",
            id="N8_ordered_item_then_four_space_heading",
        ),
        pytest.param(
            "N9_ordered_item_then_type7", "box4_hash", id="N9_ordered_item_then_type7"
        ),
        pytest.param(
            "N10_blank_then_four_space_h1_in_item",
            "box4_hash",
            id="N10_blank_then_four_space_h1_in_item",
        ),
        pytest.param(
            "N11_star_item_then_four_space_heading",
            "box4_hash",
            id="N11_star_item_then_four_space_heading",
        ),
        pytest.param(
            "NR1_continuation_then_type7_kept_refusal",
            "box4_hash",
            id="NR1_continuation_then_type7_kept_refusal",
        ),
        pytest.param(
            "NC1_blank_then_column0_type7_control",
            None,
            id="NC1_blank_then_column0_type7_control",
        ),
        pytest.param(
            "D1_second_table_double_backslash_header",
            "box4_fields_table",
            id="D1_second_table_double_backslash_header",
        ),
        pytest.param(
            "D2_second_table_four_backslash_header",
            "box4_fields_table",
            id="D2_second_table_four_backslash_header",
        ),
        pytest.param(
            "D3_row_double_backslash_pipe_hides_short_row",
            "box4_table_row",
            id="D3_row_double_backslash_pipe_hides_short_row",
        ),
        pytest.param(
            "DK1_second_table_three_backslash_header_kept",
            "box4_fields_table",
            id="DK1_second_table_three_backslash_header_kept",
        ),
        pytest.param(
            "DC1_evidence_cell_double_backslash_pipe",
            None,
            id="DC1_evidence_cell_double_backslash_pipe",
        ),
        pytest.param(
            "R1_nested_retained_heading_first",
            "box4_retained_section",
            id="R1_nested_retained_heading_first",
        ),
        pytest.param(
            "R2_two_top_level_retained_first_with_hash",
            "box4_retained_section",
            id="R2_two_top_level_retained_first_with_hash",
        ),
        pytest.param(
            "R3_two_top_level_retained_only_second_with_hash",
            "box4_retained_section",
            id="R3_two_top_level_retained_only_second_with_hash",
        ),
        pytest.param(
            "R4_nested_retained_heading_after_fields",
            "box4_retained_section",
            id="R4_nested_retained_heading_after_fields",
        ),
        pytest.param(
            "X1_blank_one_space_type7_hides_hash",
            "box4_hash",
            id="X1_blank_one_space_type7_hides_hash",
        ),
        pytest.param(
            "X3_ordered_blank_two_space_type7_hides_hash",
            "box4_hash",
            id="X3_ordered_blank_two_space_type7_hides_hash",
        ),
        pytest.param(
            "X4_blank_one_space_type7_hides_date",
            "box4_hash",
            id="X4_blank_one_space_type7_hides_date",
        ),
        pytest.param(
            "X8_fence_closes_list_then_type7_hides_hash",
            "box4_hash",
            id="X8_fence_closes_list_then_type7_hides_hash",
        ),
        pytest.param(
            "X9_thematic_break_then_type7_hides_hash",
            "box4_hash",
            id="X9_thematic_break_then_type7_hides_hash",
        ),
        pytest.param(
            "X6_type6_in_item_hides_heading",
            "box4_hash",
            id="X6_type6_in_item_hides_heading",
        ),
        pytest.param(
            "XM1_empty_dash_item_after_closed_list_then_indented_heading",
            "box4_hash",
            id="XM1_empty_dash_item_after_closed_list_then_indented_heading",
        ),
        pytest.param(
            "X7_second_retained_setext_after_fields",
            "box4_retained_section",
            id="X7_second_retained_setext_after_fields",
        ),
    ],
)
def test_box4_guard_on_invented_texts(case: str, code: str | None) -> None:
    """Example-based cases for the box-4 guard."""
    task, record = _box4_invented(case)
    if code is None:
        _check_box4(task, record)
        return
    with pytest.raises(AssertionError) as excinfo:
        _check_box4(task, record)
    assert str(excinfo.value) == code


def test_box4_P7_trailing_pipe_after_two_backslashes() -> None:
    assert _box4_cells("| a | b " + "\\" * 2 + "|") == ["a", "b " + "\\|"]


def test_box4_S4_setext_section_ends_before_whole_paragraph() -> None:
    record = _box4_hash_after_setext("====", "Invented other\nsection")
    task, _record = _box4_cited(record)
    with pytest.raises(AssertionError) as excinfo:
        _check_box4(task, record)
    assert str(excinfo.value) == "box4_hash"
    assert _box4_section(record, _BOX4_RETAINED_HEADING) == (
        f"- Publisher: invented.\n- Retrieved: `{_INVENTED_RETRIEVED}`\n"
    )


def test_box4_generated_code_span_and_cell_invariants() -> None:
    """Bounded generators: label code and escaped evidence cannot change meaning."""
    for width in range(1, 7):
        ticks = "`" * width
        label = f"invented {ticks}](other){ticks} label"
        for destination in (_BOX4_NARROWING_CITATION, "other"):
            task, record = _box4_cited(_box4_record(), note=f"[{label}]({destination})")
            if destination == _BOX4_NARROWING_CITATION:
                _check_box4(task, record)
            else:
                with pytest.raises(AssertionError) as excinfo:
                    _check_box4(task, record)
                assert str(excinfo.value) == "box4_ticked_without_citation"
        for indent in range(4):
            evidence = "invented" + "\\| note" * width
            rows = [
                line.replace("invented |", evidence + " |")
                for line in _box4_field_lines()
            ]
            table = [" " * indent + line for line in _box4_table(rows)]
            _check_box4(*_box4_cited(_box4_record(table=table)))


def test_box4_generated_blocks_hide_evidence_and_end_correctly() -> None:
    """All HTML block families, both fences and indented code hide decoys."""
    wrappers = [
        ("<script>", "</script>"),
        ("<pre>", "</pre>"),
        ("<style>", "</style>"),
        ("<textarea>", "</textarea>"),
        ("<!--", "-->"),
        ("<?invented", "?>"),
        ("<!INVENTED", ">"),
        ("<![CDATA[", "]]>"),
        ("<div>", "</div>"),
        ('<invented-tag data-note="text">', "</invented-tag>"),
        ("```", "```"),
        ("~~~~", "~~~~~"),
    ]
    for opening, closing in wrappers:
        decoy = (
            opening
            + "\n"
            + _box4_record().replace("\n\n", "\n")
            + "\n"
            + closing
            + "\n\n"
        )
        # The decoy cannot supply its headings, date, hash or valid table.
        for record, code in (
            (_box4_record(body_hash=None), "box4_hash"),
            (_box4_record(retrieved=None), "box4_missing_date"),
            (_box4_record(include_table=False), "box4_fields_table"),
        ):
            with pytest.raises(AssertionError) as excinfo:
                _check_box4(*_box4_cited(decoy + record))
            assert str(excinfo.value) == code
        _check_box4(*_box4_cited(decoy + _box4_record()))
    indented = "\n".join("    " + line for line in _box4_record().splitlines())
    with pytest.raises(AssertionError) as excinfo:
        _check_box4(*_box4_cited(indented + "\n\n" + _box4_record(body_hash=None)))
    assert str(excinfo.value) == "box4_hash"


def test_box4_generated_list_context_and_pipe_runs() -> None:
    """Retained containers cannot hide a section end; pipe runs stay cell text."""
    record = _box4_record()
    hash_line = f"- Body SHA-256: `{_INVENTED_BODY_SHA256}`"
    for marker in ("-", "*", "+", "1.", "1)", "123456789."):
        for separator in (" ", "\t", ""):
            item = marker + separator + ("invented" if separator else "")
            for gap in ("", "\n", "  invented continuation\n"):
                for heading in ("    # Invented end", "     ## Invented end"):
                    changed = record.replace(
                        hash_line, item + "\n" + gap + heading + "\n" + hash_line
                    )
                    with pytest.raises(AssertionError) as excinfo:
                        _check_box4(*_box4_cited(changed))
                    assert str(excinfo.value) == "box4_hash"
            # Types 1 through 6 can interrupt a paragraph. Their container
            # boundary is ambiguous to this small guard, so it refuses.
            for opening in (
                "<pre>",
                "<!--",
                "<?invented",
                "<!INVENTED",
                "<![CDATA[",
                "<div>",
            ):
                changed = record.replace(
                    hash_line, item + "\n" + opening + "\n" + hash_line
                )
                with pytest.raises(AssertionError) as excinfo:
                    _check_box4(*_box4_cited(changed))
                assert str(excinfo.value) == "box4_hash"
    for run in range(1, 7):
        for indent in range(4):
            rows = [
                line.replace("invented |", "invented " + "\\" * run + "| note |")
                for line in _box4_field_lines()
            ]
            table = [" " * indent + line for line in _box4_table(rows)]
            _check_box4(*_box4_cited(_box4_record(table=table)))


# Literal publisher bindings from the cell-and-header parse of the masked copy.
_COMTRADE_TABLE_PAGE = {
    "id": "comtrade_subscriptions_table",
    "url": "https://uncomtrade.org/docs/subscriptions/",
    "read_on": "2026-12-07",
    "status": 200,
    "complete_body": True,
    "body_sha256": "b43a313f94d9b2c99d3e15184340910824c7e7f12a767a6bbb62d656f1823403",
    "reading": "read",
    "sentences": [
        "max 100K records per call",
        "max of 250k records per call",
        "Limited to 500 records and 1 single period and product per call",
    ],
    "cells": [
        {"row": "Data API", "column": "Public", "mark": "(error)", "text": ""},
        {
            "row": "Data API",
            "column": "Basic Individual",
            "mark": "(tick)",
            "text": "max 100K records per call",
        },
        {
            "row": "Data API",
            "column": "Premium Individual",
            "mark": "(tick)",
            "text": "max of 250k records per call",
        },
        {
            "row": "Data API",
            "column": "Premium Institutional",
            "mark": "(tick)",
            "text": "max of 250k records per call",
        },
        {
            "row": "Preview data API Quota",
            "column": "Public",
            "mark": "(tick)",
            "text": "Limited to 500 records and 1 single period and product per call",
        },
    ],
}

_COMTRADE_TABLE_FACTS = {
    "data_api_records_per_call_basic_individual": {
        "confirmed": True,
        "value": "100K",
        "page": "comtrade_subscriptions_table",
        "sentence": "max 100K records per call",
        "cell": {"row": "Data API", "column": "Basic Individual"},
    },
    "data_api_records_per_call_premium_individual": {
        "confirmed": True,
        "value": "250k",
        "page": "comtrade_subscriptions_table",
        "sentence": "max of 250k records per call",
        "cell": {"row": "Data API", "column": "Premium Individual"},
    },
    "data_api_records_per_call_premium_institutional": {
        "confirmed": True,
        "value": "250k",
        "page": "comtrade_subscriptions_table",
        "sentence": "max of 250k records per call",
        "cell": {"row": "Data API", "column": "Premium Institutional"},
    },
    "preview_api_per_call_limit_public": {
        "confirmed": True,
        "value": "500",
        "page": "comtrade_subscriptions_table",
        "sentence": "Limited to 500 records and 1 single period and product per call",
        "cell": {"row": "Preview data API Quota", "column": "Public"},
    },
}

_COMTRADE_FIRST_SUBSCRIPTIONS = {
    "id": "comtrade_subscriptions",
    "url": "https://uncomtrade.org/docs/subscriptions/",
    "read_on": "2026-11-20",
    "status": 200,
    "complete_body": True,
    "body_sha256": "65ec76f8be19aeea2cdb465e88bc65373c900785bc97f92717381c12d1a701f3",
    "reading": "read",
    "sentences": [
        "Registration is free, and users can unlock a range of features with a "
        "registered UN Comtrade account. These features include data preview, "
        "data download of 100K records per call, and data API access for up to "
        "500 calls/day.",
        "Limited to 500 records and 1 single period and product per call",
    ],
}

_COMTRADE_FIRST_UNTIERED_FACTS = {
    "per_call_limit_tier_unstated": {
        "confirmed": True,
        "value": "500",
        "page": "comtrade_subscriptions",
        "sentence": "Limited to 500 records and 1 single period and product per call",
    },
    "per_call_scope_tier_unstated": {
        "confirmed": True,
        "value": "one period and one product per call",
        "page": "comtrade_subscriptions",
        "sentence": "Limited to 500 records and 1 single period and product per call",
    },
}


def check_comtrade_account_type_cells(record):
    """Pin the five publisher cells, without attributing an account type to a key."""
    pages = {page["id"]: page for page in record["pages"]}
    assert pages.get("comtrade_subscriptions_table") == _COMTRADE_TABLE_PAGE, (
        "comtrade_table_page"
    )
    for key, expected in _COMTRADE_TABLE_FACTS.items():
        assert record["facts"].get(key) == expected, "comtrade_table_fact"
    assert pages["comtrade_subscriptions"] == _COMTRADE_FIRST_SUBSCRIPTIONS
    for key, expected in _COMTRADE_FIRST_UNTIERED_FACTS.items():
        assert record["facts"][key] == expected
    assert (
        record["facts"]["preview_api_per_call_limit_public"]["sentence"]
        == record["facts"]["per_call_limit_tier_unstated"]["sentence"]
    )


def test_comtrade_account_type_cells_are_bound_by_row_and_column():
    record = readings()["sources"]["un_comtrade"]
    check_source(record)
    check_comtrade_account_type_cells(record)


@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("fact_column_to_other_keyed_type", "comtrade_table_fact"),
        ("fact_column_to_public", "fact_cell_sentence"),
        ("cell_text_changed", "fact_cell_sentence"),
        ("cell_mark_changed", "comtrade_table_page"),
        ("cell_without_mark_or_text", "cell_empty"),
        ("cell_duplicated", "cell_duplicate"),
        ("cell_missing", "fact_cell_missing"),
        ("fact_without_cell", "fact_cell_required"),
        ("cells_on_unread_page", "cells_on_unread_page"),
        ("cell_extra_key", "cell_keys"),
        ("cell_empty_row", "cell_row"),
        ("cell_text_not_a_sentence", "cell_text"),
        ("fact_cell_extra_key", "fact_cell_keys"),
        ("cells_empty", "cells_list"),
        ("cells_wrong_type", "cells_list"),
        ("cell_wrong_type", "cell_keys"),
        ("cell_row_wrong_type", "cell_row"),
        ("cell_empty_column", "cell_column"),
        ("cell_column_wrong_type", "cell_column"),
        ("cell_mark_wrong_type", "cell_mark"),
        ("cell_text_wrong_type", "cell_text"),
        ("fact_cell_wrong_type", "fact_cell_keys"),
        ("fact_page_without_cells", "fact_page_cells"),
        ("page_extra_key", "page_keys"),
        ("fact_extra_key", "fact_keys"),
    ],
    ids=lambda value: "INVENTED-" + value,
)
def test_comtrade_account_type_cell_plants(plant, reason):
    record = deepcopy(readings()["sources"]["un_comtrade"])
    page = next(
        (
            item
            for item in record["pages"]
            if item["id"] == "comtrade_subscriptions_table"
        ),
        None,
    )
    assert page is not None, "missing_table_page"
    cells = page["cells"]
    basic = record["facts"]["data_api_records_per_call_basic_individual"]
    premium = record["facts"]["data_api_records_per_call_premium_individual"]
    if plant == "fact_column_to_other_keyed_type":
        premium["cell"]["column"] = "Premium Institutional"
    elif plant == "fact_column_to_public":
        basic["cell"]["column"] = "Public"
    elif plant == "cell_text_changed":
        cells[1]["text"] = page["sentences"][1]
    elif plant == "cell_mark_changed":
        cells[0]["mark"] = "(tick)"
    elif plant == "cell_without_mark_or_text":
        cells[0]["mark"] = ""
    elif plant == "cell_duplicated":
        cells.append(deepcopy(cells[0]))
    elif plant == "cell_missing":
        del cells[1]
    elif plant == "fact_without_cell":
        del basic["cell"]
    elif plant == "cells_on_unread_page":
        unread = next(item for item in record["pages"] if item["reading"] != "read")
        unread["cells"] = [deepcopy(cells[0])]
    elif plant == "cell_extra_key":
        cells[0]["INVENTED"] = "extra"
    elif plant == "cell_empty_row":
        cells[0]["row"] = ""
    elif plant == "cell_text_not_a_sentence":
        cells[0]["text"] = "INVENTED absent sentence"
    elif plant == "fact_cell_extra_key":
        basic["cell"]["INVENTED"] = "extra"
    elif plant == "cells_empty":
        page["cells"] = []
    elif plant == "cells_wrong_type":
        page["cells"] = "INVENTED"
    elif plant == "cell_wrong_type":
        cells[0] = "INVENTED"
    elif plant == "cell_row_wrong_type":
        cells[0]["row"] = None
    elif plant == "cell_empty_column":
        cells[0]["column"] = ""
    elif plant == "cell_column_wrong_type":
        cells[0]["column"] = None
    elif plant == "cell_mark_wrong_type":
        cells[0]["mark"] = None
    elif plant == "cell_text_wrong_type":
        cells[0]["text"] = None
    elif plant == "fact_cell_wrong_type":
        basic["cell"] = "INVENTED"
    elif plant == "fact_page_without_cells":
        del page["cells"]
    elif plant == "page_extra_key":
        page["INVENTED"] = "extra"
    else:
        assert plant == "fact_extra_key"
        basic["INVENTED"] = "extra"
    if plant in {"fact_column_to_other_keyed_type", "cell_mark_changed"}:
        check_source(record)
        with pytest.raises(AssertionError, match="(?m)^" + reason + "$"):
            check_comtrade_account_type_cells(record)
    else:
        with pytest.raises(AssertionError, match="(?m)^" + reason + "$"):
            check_source(record)


def _comtrade_records_per_call(value):
    """Strict publisher K/k spelling; returns a count of records per call."""
    if not isinstance(value, str) or re.fullmatch(r"[0-9]+[Kk]", value) is None:
        raise ValueError("records_per_call_format")
    return int(value[:-1]) * 1000


def _check_comtrade_requested_maximum(record):
    first_read = read_yaml(registry_path().parent / "comtrade_first_read.yaml")
    cap = first_read["record_cap"]
    for answer in first_read["answers"]:
        query = parse_qs(urlsplit(answer["url"]).query)
        assert query["maxRecords"] == [str(cap)], "requested_record_cap"
    keys = (
        "data_api_records_per_call_basic_individual",
        "data_api_records_per_call_premium_individual",
        "data_api_records_per_call_premium_institutional",
    )
    assert all(key in record["facts"] for key in keys), "missing_keyed_limits"
    limits = [_comtrade_records_per_call(record["facts"][key]["value"]) for key in keys]
    assert all(limit >= cap for limit in limits), "keyed_limit_below_request"
    assert min(limits) == cap, "least_keyed_limit_request"


def test_comtrade_keyed_data_api_limits_cover_the_requested_maximum():
    for value, expected in (("100K", 100000), ("250k", 250000)):
        assert _comtrade_records_per_call(value) == expected
    for value in ("100M", "1e5", "100Kx", "x100K", "100 K", "", None):
        with pytest.raises(ValueError, match=r"^records_per_call_format$"):
            _comtrade_records_per_call(value)
    _check_comtrade_requested_maximum(readings()["sources"]["un_comtrade"])


@pytest.mark.parametrize("key", tuple(_COMTRADE_TABLE_FACTS)[:3])
def test_comtrade_invented_keyed_limit_below_request_is_refused(key):
    record = deepcopy(readings()["sources"]["un_comtrade"])
    assert key in record["facts"], "missing_keyed_limits"
    record["facts"][key]["value"] = "1K"  # INVENTED below the requested maximum.
    with pytest.raises(AssertionError, match=r"(?m)^keyed_limit_below_request$"):
        _check_comtrade_requested_maximum(record)


def test_comtrade_registry_note_carries_the_table_reading():
    record = readings()["sources"]["un_comtrade"]
    page = next(
        (
            item
            for item in record["pages"]
            if item["id"] == "comtrade_subscriptions_table"
        ),
        None,
    )
    assert page is not None, "missing_table_page"
    entry = next(item for item in load_registry() if item.key == "un_comtrade")
    assert page["url"] in entry.basis_note
    assert page["body_sha256"] in entry.basis_note
    assert all(sentence in entry.basis_note for sentence in page["sentences"])
    assert (
        "tier binding, reset rule and quota scope remain unverified" in entry.basis_note
    )
    assert entry.comtrade_policy.confirmed is False


def test_comtrade_partial_budgets_do_not_claim_api_tiers():
    record = readings()["sources"]["un_comtrade"]
    facts = record["facts"]
    assert (
        not {
            "keyed_records_per_call",
            "public_records_per_call",
            "daily_calls",
            "preview_scope",
        }
        & facts.keys()
    )
    assert {
        "registered_download_records_per_call",
        "registered_api_calls_per_day",
        "per_call_limit_tier_unstated",
        "per_call_scope_tier_unstated",
    } <= facts.keys()
    assert facts["registered_download_records_per_call"]["value"] == "100K"
    assert facts["registered_api_calls_per_day"]["value"] == "500"
    assert facts["per_call_limit_tier_unstated"]["value"] == "500"
    assert facts["per_call_scope_tier_unstated"]["value"] == (
        "one period and one product per call"
    )
    assert any(
        "Reset rule and quota scope remain unverified" in pending
        for pending in record["pending"]
    )
    assert not any("tier binding" in pending for pending in record["pending"])
    entry = next(e for e in load_registry() if e.key == "un_comtrade")
    assert entry.comtrade_policy.confirmed is False
    assert "records/keyed call" not in entry.basis_note
    assert (
        "tier binding, reset rule and quota scope remain unverified" in entry.basis_note
    )


@pytest.mark.parametrize("field", ["terms_words", "terms_read_on"])
def test_comtrade_registry_keeps_both_dated_terms_excerpts(field):
    """Bind the registry to the independent two-page record, including its date."""
    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    section = document.split("### S2-T21 part B terms readings", 1)[1]
    row = next(
        line for line in section.splitlines() if line.startswith("| `un_comtrade` |")
    )
    cells = [cell.strip() for cell in row.split("|")]
    assert "terms_pages.tsv#comtrade-license" in cells[5]
    assert "terms_pages.tsv#comtrade-redistribution" in cells[5]
    entry = next(e for e in load_registry() if e.key == "un_comtrade")
    expected = {"terms_words": cells[2], "terms_read_on": cells[3]}
    assert getattr(entry, field) == expected[field]


def test_comtrade_terms_agree_with_deployment_record_and_current_summary():
    entry = next(e for e in load_registry() if e.key == "un_comtrade")
    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    deployment = (ROOT / "docs/17_DEPLOYMENT_HARDENING.md").read_text()
    row = next(
        line for line in deployment.splitlines() if line.startswith("| UN Comtrade, ")
    )
    assert entry.terms_read_on in row
    for clause in (
        "is strictly prohibited without the prior written permission of the United Nations.",
        "Internal use, including the use of UN Comtrade data for the AI model",
    ):
        assert clause in entry.terms_words
        assert clause in row
    assert "no blanket permission or prohibition follows from one excerpt" in row
    summary = document.split("Current registry terms, read 2026-11-20", 1)[1]
    summary = summary.split("### ", 1)[0]
    assert "- `un_comtrade`," not in summary


@pytest.mark.parametrize(
    ("source", "token"), [("wb_wdi", "CC-BY-4.0"), ("unctad_fdi", "cc-by-igo")]
)
def test_benchmark_licence_ids_use_registry_tokens(source, token):
    entries = load_registry()
    entry = next(e for e in entries if e.key == source)
    assert entry.licence_id == token
    assert any(e.key not in SOURCES and e.licence_id == token for e in entries)


def test_partial_readings_do_not_activate_downloads():
    from eii_custodian.publicdata.atlas.config import load_config as atlas_config
    from eii_custodian.publicdata.baci.config import load_config as baci_config
    from eii_custodian.publicdata.benchmarks.config import load_policies
    from eii_custodian.publicdata.gravity.config import load_config as gravity_config

    assert atlas_config().confirmed is True
    assert baci_config().confirmed is True
    assert gravity_config().confirmed
    assert all(not policy.confirmed for policy in load_policies().values())


# Lead access reading 2026-11-21, data-downloads page, quoted exactly.
ATLAS_DATA_DOWNLOAD_SENTENCES = (
    "The Atlas of Economic Complexity is a freely available public resource. "
    "Its data and tools are widely used in research, policy analysis, and "
    "applied projects. We encourage reuse and adaptation, provided that users "
    "cite the Atlas and underlying data sources appropriately.",
    "Each downloadable data file includes specific citation requirements.",
    "Atlas users can query data directly through our GraphQL API.",
)
DATAVERSE_API_LICENCE_VALUE = "CC0 1.0"


def atlas_quoted_terms(
    sentences: tuple[str, ...] = ATLAS_DATA_DOWNLOAD_SENTENCES,
) -> str:
    """Return the data-downloads sentences as one quoted terms excerpt."""
    return " [...] ".join(f'"{sentence}"' for sentence in sentences)


def atlas_terms_cells(document: str) -> tuple[str, str, str]:
    """Return the Atlas quoted terms, basis and evidence cells from document 04."""
    section = document.split("### S2-T21 part B terms readings", 1)[1]
    section = section.split("\n## ", 1)[0]
    row = next(
        line
        for line in section.splitlines()
        if line.startswith("| `atlas_complexity` |")
    )
    cells = [cell.strip() for cell in row.split("|")]
    return cells[2], cells[4], cells[5]


def check_atlas_terms(terms_words: str, quoted_terms: str) -> None:
    """Bind registry terms and the document row to the reading's exact sentences."""
    expected = atlas_quoted_terms()
    assert terms_words == expected
    assert quoted_terms == expected


def test_atlas_terms_bind_the_reading_and_reject_an_altered_word() -> None:
    """Quoted Atlas terms are the data-downloads sentences; an altered word fails."""
    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    quoted, basis, evidence = atlas_terms_cells(document)
    entry = next(item for item in load_registry() if item.key == "atlas_complexity")
    record = readings()["sources"]["atlas_complexity"]
    page = next(item for item in record["pages"] if item["id"] == "atlas")
    check_atlas_terms(entry.terms_words, quoted)
    assert basis == "`dataset`"
    assert f'Dataverse API licence value "{DATAVERSE_API_LICENCE_VALUE}"' in evidence
    assert DATAVERSE_API_LICENCE_VALUE not in entry.terms_words
    assert DATAVERSE_API_LICENCE_VALUE not in quoted
    assert record["facts"]["licence"] == {
        "confirmed": True,
        "value": DATAVERSE_API_LICENCE_VALUE,
        "page": "atlas_dataverse",
        "sentence": DATAVERSE_API_LICENCE_VALUE,
    }
    for sentence in ATLAS_DATA_DOWNLOAD_SENTENCES:
        assert sentence in page["sentences"]
    assert "guestbook is a form of the web interface only" in entry.basis_note
    assert "not met on the anonymous API path" in entry.basis_note
    assert "guestbook" not in entry.terms_words
    assert "guestbook" not in quoted
    planted = entry.terms_words.replace("freely", "openly", 1)
    with pytest.raises(AssertionError):
        check_atlas_terms(planted, quoted.replace("freely", "openly", 1))


def test_comtrade_first_read_source_is_approved():
    decision = approve("https://comtradeapi.un.org/data/v1/get/C/A/HS")
    assert decision.ok, decision.reason


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("http://comtradeapi.un.org/data/v1/get/C/A/HS", "scheme_refused"),
        (
            "https://invented@" + "comtradeapi.un.org/data/v1/get/C/A/HS",
            "url_secret_refused",
        ),
        (
            "https://comtradeapi.un.org/data/v1/get/C/A/HS#invented",
            "url_secret_refused",
        ),
        (
            "https://comtradeapi.un.org.invented.invalid/data/v1/get/C/A/HS",
            "host_refused",
        ),
    ],
)
def test_comtrade_first_read_unsafe_urls_are_refused(url, reason):
    decision = approve(url)
    assert decision.ok is False
    assert decision.reason == reason


@pytest.mark.parametrize("name", sorted(allowlist.CREDENTIAL_QUERY_NAMES))
def test_comtrade_first_read_credential_queries_are_refused(name):
    decision = approve(
        "https://comtradeapi.un.org/data/v1/get/C/A/HS?" + name + "=invented"
    )
    assert decision.ok is False
    assert decision.reason == "query_key_refused"


def test_pub03_rejects_comtrade_host_without_configured_first_read(monkeypatch):
    from dataclasses import replace

    from eii_custodian.publicdata.comtrade import first_read

    check_p18_fetch_host_delta()
    config = first_read.load_first_read(
        ROOT / "custodian/publicdata/comtrade_first_read.yaml"
    )
    planted = replace(
        config,
        selectors=replace(config.selectors, host="syn-unreviewed-source.invalid"),
    )
    monkeypatch.setattr(first_read, "load_first_read", lambda _path: planted)
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


def test_pub03_rejects_missing_comtrade_reading(monkeypatch):
    check_p18_fetch_host_delta()
    original = Path.read_text

    def without_reading(path, *args, **kwargs):
        text = original(path, *args, **kwargs)
        if path == ROOT / "docs/04_PUBLIC_DATA_PACK.md":
            text = re.sub(
                r"Comtrade first-read lead reading \(2026-11-29\):[^\n]*(?:\n(?!\n)[^\n]*)*",
                "",
                text,
            )
        return text

    monkeypatch.setattr(Path, "read_text", without_reading)
    with pytest.raises(AssertionError, match="comtrade_first_read_reading_missing"):
        check_p18_fetch_host_delta()


def test_pub03_rejects_unreviewed_comtrade_redirect(monkeypatch):
    check_p18_fetch_host_delta()
    monkeypatch.setattr(
        allowlist,
        "ALLOWED_HOSTS",
        allowlist.ALLOWED_HOSTS | {"syn-unreviewed-redirect.invalid"},
    )
    with pytest.raises(AssertionError, match=r"^pub03_fetch_host_delta(?:\n|$)"):
        check_p18_fetch_host_delta()


GRAVITY_DOC_URL = (
    "https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf"
)
GRAVITY_DOC_SHA = "98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53"
GRAVITY_PARAPHRASE = "thousands of US " + "dollars"
RULING_ANCHOR = "L-3627 item 2"
FIELD_COMPARISON = ROOT / "docs/gate/S2-T25-6-FIELD-COMPARISON.md"
GRAVITY_DOC_FACTS = (
    (
        "country_id_scheme",
        "associates each country_id with the corresponding ISO3 country codes",
        "associates each country_id with the corresponding ISO3 country codes",
    ),
    (
        "country_id_construction",
        "which combines a country's alphabetic ISO3 code with a number identifying "
        "potential territorial transformations of the country",
        "which combines a country's alphabetic ISO3 code with a number identifying "
        "potential territorial transformations of the country",
    ),
    (
        "distance_unit",
        "in km",
        "population-weighted average distance between the most populated cities of "
        "each country, harmonic mean, in km, bilateral",
    ),
    (
        "distance_rounding",
        "rounded to the nearest km",
        "All final distance measures are rounded to the nearest km.",
    ),
    (
        "gdp_unit",
        "current thousands US$",
        "current thousands US$",
    ),
    (
        "missing_country",
        "when either the destination or the origin country do not exist, variables "
        "are set to missing, and dummy variables allow to easily identify these "
        "observations",
        "when either the destination or the origin country do not exist, variables "
        "are set to missing, and dummy variables allow to easily identify these "
        "observations",
    ),
    (
        "geodist_missing",
        "Some countries are missing from Geodist and therefore have missing "
        "values for the corresponding variables.",
        "Some countries are missing from Geodist and therefore have missing "
        "values for the corresponding variables.",
    ),
)
GRAVITY_FIELD_STATES = (
    ("HS revision", "Inferred"),
    ("Country key (scheme and the Qatar row)", "Observed"),
    ("Units of each released measure", "publisher words; Observed"),
    ("Missing coverage", "publisher words; Observed; no token named"),
)
GRAVITY_ITEM_LETTERS = {
    "HS revision": "a",
    "Country key (scheme and the Qatar row)": "b",
    "Units of each released measure": "c",
    "Missing coverage": "d",
}
GRAVITY_ANCHORS = {
    "HS revision": ("section 8.3",),
    "Country key (scheme and the Qatar row)": (
        "`_o`/`_d`",
        "section 1",
        "section 3",
        "L-3813",
    ),
    "Units of each released measure": (
        "section 4.2",
        "section 4.4.4",
        "variable list",
        "section 6.1",
    ),
    "Missing coverage": (
        "section 1",
        "section 5.3",
        "Appendix A.3",
        "The publisher names no token.",
    ),
}


@dataclass(frozen=True)
class GravityFieldRow:
    """One Gravity row of the section 2 comparison table."""

    field: str
    stated: str
    state: str


def gravity_field_rows(document: str) -> tuple[GravityFieldRow, ...]:
    """Return section 2 rows that start with the Gravity source cell."""
    section = document.split("## 2. Field comparison", 1)[1]
    section = section.split("\n## ", 1)[0]
    rows: list[GravityFieldRow] = []
    for line in section.splitlines():
        if not line.startswith("| Gravity |"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        _empty, source, field, stated, _where, state, _tail = cells
        assert source == "Gravity"
        rows.append(GravityFieldRow(field, stated, state))
    return tuple(rows)


def anchor_present(text: str, anchor: str) -> bool:
    """True when anchor occurs and is not followed by a digit or by dot-digit."""
    start = 0
    while True:
        index = text.find(anchor, start)
        if index < 0:
            return False
        rest = text[index + len(anchor) :]
        if rest[:1].isdigit():
            start = index + 1
            continue
        if rest[:1] == "." and rest[1:2].isdigit():
            start = index + 1
            continue
        return True


def stated_mark_parts(stated: str) -> tuple[tuple[str, str], ...]:
    """Split a stated cell at each mark head, keeping the head with its part."""
    heads = ("Publisher words: ", "Observed: ", "Inferred: ")
    found: list[tuple[int, str]] = []
    for head in heads:
        remainder = stated
        skipped = len("")
        while head in remainder:
            index = remainder.find(head)
            found.append((skipped + index, head.removesuffix(": ")))
            step = index + len(head)
            skipped += step
            remainder = remainder[step:]
    ordered = tuple(sorted(found))
    if not ordered:
        return ()
    one = len(("",))
    ends = (*(index for index, _mark in ordered[one:]), len(stated))
    return tuple(
        (mark, stated[index:end])
        for (index, mark), end in zip(ordered, ends, strict=True)
    )


def claim_map_rows(document: str) -> tuple[tuple[str, str, str], ...]:
    """Return claim, kind and the full line for each claim-map data row."""
    _head, section = document.split("## Claim map", maxsplit=len(("",)))
    section, _tail = section.split("\n## ", maxsplit=len(("",)))
    rows: list[tuple[str, str, str]] = []
    for line in section.splitlines():
        if not line.startswith("| ") or line.startswith("| Claim "):
            continue
        if line.startswith("|---"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        _empty, claim, kind, _evidence, *_rest = cells
        rows.append((claim, kind, line))
    return tuple(rows)


def check_gravity_page_fact_values(record: dict[str, Any]) -> None:
    """Documentation-page values stay inside their sentences."""
    page = next(
        item for item in record["pages"] if item["id"] == "gravity_documentation"
    )
    for fact in record["facts"].values():
        if fact["page"] != "gravity_documentation":
            continue
        assert fact["value"] in fact["sentence"]
        assert fact["sentence"] in page["sentences"]
    for fact in record["facts"].values():
        assert GRAVITY_PARAPHRASE not in fact["value"]
    for bullet in record["pending"]:
        assert GRAVITY_PARAPHRASE not in bullet, (
            "pending text holds the unit paraphrase"
        )


def gravity_documentation_sentences(record: dict[str, Any]) -> tuple[str, ...]:
    """Return the stored sentences of page gravity_documentation."""
    page = next(
        item for item in record["pages"] if item["id"] == "gravity_documentation"
    )
    return tuple(page["sentences"])


def check_stated_quotes(stated: str, sentences: tuple[str, ...]) -> None:
    """Each double-quoted string is inside a stored sentence."""
    for quoted in re.findall(r'"([^"]*)"', stated):
        assert any(quoted in sentence for sentence in sentences), quoted


def test_gravity_documentation_facts_quote_retained_sentences():
    """The documentation page's seven facts quote retained publisher sentences."""
    record = readings()["sources"]["cepii_gravity"]
    pages = [item for item in record["pages"] if item["id"] == "gravity_documentation"]
    assert len(pages) == 1
    page = pages[0]
    assert page["url"] == GRAVITY_DOC_URL
    assert page["read_on"] == "2026-11-29"
    assert page["status"] == 200
    assert page["complete_body"] is True
    assert page["body_sha256"] == GRAVITY_DOC_SHA
    assert page["reading"] == "read"
    for key, value, sentence in GRAVITY_DOC_FACTS:
        assert key in record["facts"]
        fact = record["facts"][key]
        assert fact["confirmed"] is True
        assert fact["page"] == "gravity_documentation"
        assert fact["value"] == value
        assert fact["sentence"] == sentence
        assert fact["value"] in fact["sentence"]
        assert fact["sentence"] in page["sentences"]
    assert not any(
        "Country keys, units, coverage" in item for item in record["pending"]
    )
    assert record["activation"] is False
    check_source(record)


def test_gravity_fact_values_are_sentence_substrings() -> None:
    """Fact values stay inside stored sentences and reject the unit paraphrase."""
    record = readings()["sources"]["cepii_gravity"]
    check_gravity_page_fact_values(record)
    planted = deepcopy(record)
    planted["facts"]["gdp_unit"]["value"] = "current " + GRAVITY_PARAPHRASE
    with pytest.raises(AssertionError):
        check_gravity_page_fact_values(planted)


def test_gravity_field_states_are_the_ruling_marks() -> None:
    """The four Gravity State cells are the marks L-3627 item 2 assigns."""
    rows = gravity_field_rows(FIELD_COMPARISON.read_text())
    assert len(rows) == len(GRAVITY_FIELD_STATES)
    for row, (field, state) in zip(rows, GRAVITY_FIELD_STATES, strict=True):
        assert row.field == field
        assert row.state == state


def test_gravity_stated_cells_carry_ruling_anchors() -> None:
    """Each Gravity stated cell names L-3627 item 2 and its section anchors."""
    rows = gravity_field_rows(FIELD_COMPARISON.read_text())
    for row in rows:
        assert row.field in GRAVITY_ANCHORS
        assert anchor_present(row.stated, RULING_ANCHOR)
        for anchor in GRAVITY_ANCHORS[row.field]:
            assert anchor_present(row.stated, anchor)
    assert anchor_present("section 8.3", "section 8.3")
    assert not anchor_present("section 8.31", "section 8.3")
    assert not anchor_present("section 8.3.1", "section 8.3")
    assert not anchor_present("section 10", "section 1")
    assert not anchor_present("section 1.2", "section 1")
    assert anchor_present("section 1,", "section 1")


def test_gravity_stated_quotes_are_stored_sentences() -> None:
    """Quoted Gravity words are stored sentences; a longer unit word fails."""
    record = readings()["sources"]["cepii_gravity"]
    sentences = gravity_documentation_sentences(record)
    rows = gravity_field_rows(FIELD_COMPARISON.read_text())
    for row in rows:
        check_stated_quotes(row.stated, sentences)
    units = next(
        row.stated for row in rows if row.field == "Units of each released measure"
    )
    planted = units.replace("in km", "in kilometres", 1)
    with pytest.raises(AssertionError):
        check_stated_quotes(planted, sentences)


def test_gravity_pending_bullet_names_inferred_and_observed() -> None:
    """The first Gravity pending bullet records the ruling's marks."""
    record = readings()["sources"]["cepii_gravity"]
    bullet = record["pending"][0]
    assert "section 8.3" in bullet
    assert "Inferred" in bullet
    assert "Observed" in bullet
    assert "names no missing-cell token" in bullet


def test_gravity_marked_parts_name_their_ruling_letter() -> None:
    """Each field-comparison mark-led part names its own L-3627 item 2 letter."""
    rows = gravity_field_rows(FIELD_COMPARISON.read_text())
    lacking: list[str] = []
    country_heads: tuple[str, ...] = ()
    country_stated = ""
    for row in rows:
        letter = GRAVITY_ITEM_LETTERS[row.field]
        citation = f"L-3627 item 2 ({letter})"
        parts = stated_mark_parts(row.stated)
        for mark, text in parts:
            if citation not in text:
                lacking.append(f"{row.field} / {mark}")
        if row.field == "Country key (scheme and the Qatar row)":
            country_heads = tuple(mark for mark, _text in parts)
            country_stated = row.stated
    problems: list[str] = []
    if lacking:
        problems.append("parts lack their letter: " + "; ".join(lacking))
    if country_heads != ("Observed",):
        problems.append("country-key heads are " + ", ".join(country_heads))
    if "L-3813" not in country_stated:
        problems.append("country-key lacks L-3813")
    assert problems == []


def test_gravity_country_key_is_observed_in_prose_and_claim_map() -> None:
    """Scheme and construction claims stay Observed, with no publisher-words mark."""
    document = FIELD_COMPARISON.read_text()
    item = next(
        line
        for line in document.splitlines()
        if line.startswith("2. Gravity, country key.")
    )
    result = next(
        line
        for line in document.splitlines()
        if line.startswith("- Gravity, country key:")
    )
    named = [
        (claim, kind, line)
        for claim, kind, line in claim_map_rows(document)
        if "country_id_scheme" in claim or "country_id_construction" in claim
    ]
    problems: list[str] = []
    for label, text in (("section 3 item 2", item), ("result", result)):
        if "L-3813" not in text:
            problems.append(f"{label} lacks L-3813")
        if "L-3627 item 2 (b)" not in text:
            problems.append(f"{label} lacks L-3627 item 2 (b)")
        if "publisher words" in text.lower():
            problems.append(f"{label} says publisher words")
    expected_prefixes = (
        "Fact country_id_scheme quotes",
        "Fact country_id_construction quotes",
        "Section 3 item 2: fact country_id_scheme quotes",
        "Section 3 item 2, construction half:",
    )
    claims = tuple(claim for claim, _kind, _line in named)
    for prefix in expected_prefixes:
        if not any(claim.startswith(prefix) for claim in claims):
            problems.append("missing claim " + prefix)
    for claim, kind, line in named:
        if kind != "Observed":
            problems.append(f"kind {kind} for {claim}")
        if "L-3813" not in line:
            problems.append(f"no L-3813 in {claim}")
        if "L-3627 item 2 (b)" not in line:
            problems.append(f"no L-3627 item 2 (b) in {claim}")
        if "publisher words" in line.lower():
            problems.append(f"publisher words in {claim}")
    assert problems == []


def test_gravity_pending_text_rejects_the_unit_paraphrase() -> None:
    """Pending text alone refuses the unit paraphrase; facts stay the record's."""
    record = readings()["sources"]["cepii_gravity"]
    control = deepcopy(record)
    check_gravity_page_fact_values(control)
    planted = deepcopy(record)
    first, *rest = planted["pending"]
    planted["pending"] = [first + " current " + GRAVITY_PARAPHRASE, *rest]
    assert planted["facts"] == record["facts"]
    with pytest.raises(AssertionError, match="pending text holds the unit paraphrase"):
        check_gravity_page_fact_values(planted)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "unctad_fdi",
            {
                "id": "unctad_mfe_robots",
                "url": "https://unctadstat-mfe.unctad.org/robots.txt",
                "read_on": "2026-12-03",
                "status": 200,
                "complete_body": False,
                "body_sha256": "",
                "reading": "app_shell",
                "sentences": [],
            },
        ),
        (
            "imf_weo",
            {
                "id": "imf_api_portal_robots",
                "url": "https://portal.api.imf.org/robots.txt",
                "read_on": "2026-12-03",
                "status": 404,
                "complete_body": False,
                "body_sha256": "",
                "reading": "http_error",
                "sentences": [],
            },
        ),
        (
            "imf_weo",
            {
                "id": "imf_api_portal",
                "url": "https://portal.api.imf.org/apis",
                "read_on": "2026-12-03",
                "status": 302,
                "complete_body": False,
                "body_sha256": "",
                "reading": "incomplete",
                "sentences": [],
            },
        ),
    ],
)
def test_unread_host_records_match_lead_receipts(source, expected):
    record = readings()["sources"][source]
    assert [page for page in record["pages"] if page["id"] == expected["id"]] == [
        expected
    ]
    check_source(record)


@pytest.mark.parametrize("host", ["unctadstat-mfe.unctad.org", "portal.api.imf.org"])
@pytest.mark.parametrize(
    ("template", "reason"),
    [
        ("https://{host}/invented-metadata", "host_refused"),
        ("https://{host}.invented.invalid/metadata", "host_refused"),
        ("http://{host}/invented-metadata", "scheme_refused"),
        ("https://{host}/metadata?key=invented", "query_key_refused"),
    ],
)
def test_pub03_refuses_unread_publisher_hosts(host, template, reason):
    decision = approve(template.format(host=host))
    assert decision.ok is False
    assert decision.reason == reason


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "wb_wdi",
            {
                "body_sha256": "7196c4bf58e63a75c4576fef063b0fd96cba99c118f9c112dadc4afbbd2a0476",
                "complete_body": True,
                "id": "wdi_api_source_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    '"lastupdated":"2026-11-11","name":"World Development '
                    'Indicators","code":"WDI"'
                ],
                "status": 200,
                "url": "https://api.worldbank.org/v2/sources/2?format=json",
            },
        ),
        (
            "wb_wdi",
            {
                "body_sha256": "cfffd017de18f737f6fcb25b9a871b27e609b19508f323726ce1d3b0c1c4a6a6",
                "complete_body": True,
                "id": "wdi_api_indicators_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": ['"per_page":"1","total":1498'],
                "status": 200,
                "url": "https://api.worldbank.org/v2/sources/2/indicators?format=json&per_page=1",
            },
        ),
        (
            "wb_wdi",
            {
                "body_sha256": "cf824d96a396cd8c76f5a1dc1c20211ad26104a48e23d6dff9e5cea5794a9fc0",
                "complete_body": True,
                "id": "wdi_api_qatar_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": ['"id":"QAT","iso2Code":"QA","name":"Qatar"'],
                "status": 200,
                "url": "https://api.worldbank.org/v2/country/QAT?format=json",
            },
        ),
        (
            "wb_wdi",
            {
                "body_sha256": "fd5e02ceb61666467ad28cb6559314ee502ed17d848396edd0ae860bf6fb9661",
                "complete_body": True,
                "id": "wdi_api_concepts_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    '"concept":[{"id":"Country","value":"Country"},{"id":"Series","value":"Series"},{"id":"Time","value":"Time"}]'
                ],
                "status": 200,
                "url": "https://api.worldbank.org/v2/sources/2/concepts?format=json",
            },
        ),
        (
            "wb_wdi",
            {
                "body_sha256": "06dfa1dbb32c6538cae394a2388da788edba29d46aa041871411d484a7158c4c",
                "complete_body": True,
                "id": "wdi_catalog_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    "Version : 132 (Latest)",
                    "Metadata last updated on Nov 18, 2026",
                    '"url":"https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip","ext_url":null,"website_url":null,"distribution_description":null,"distribution_format":"zip","distribution_size":"282495540","is_directory":false,"is_large_dataset":null,"file_name":"WDI_CSV_2026_11_11.zip"',
                ],
                "status": 200,
                "url": "https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators",
            },
        ),
        (
            "wb_wdi",
            {
                "body_sha256": "35297ec90cabf699a5e9150edfa5afd16fc561446f047b2720d92d78eb76a939",
                "complete_body": True,
                "id": "wdi_catalog_api_r1204",
                "read_on": "2026-12-04",
                "reading": "http_error",
                "sentences": [],
                "status": 429,
                "url": "https://datacatalogapi.worldbank.org/ddhxext/DatasetView?dataset_unique_id=0037712",
            },
        ),
        (
            "unctad_fdi",
            {
                "body_sha256": "8b495b3ca985ad14604e1a7dd333a7d81afa0c3ac85ee27ca76987523356ab8a",
                "complete_body": True,
                "id": "unctad_fdi_viewer_r1204",
                "read_on": "2026-12-04",
                "reading": "app_shell",
                "sentences": [],
                "status": 200,
                "url": "https://unctadstat.unctad.org/datacentre/dataviewer/US.FdiFlowsStock",
            },
        ),
        (
            "unctad_fdi",
            {
                "body_sha256": "90bdbc9bc615f35e1333184212d468093a728c441264098bba7f531ff9af4c89",
                "complete_body": True,
                "id": "unctad_fdi_reportinfo_r1204",
                "read_on": "2026-12-04",
                "reading": "app_shell",
                "sentences": [],
                "status": 200,
                "url": "https://unctadstat.unctad.org/datacentre/reportInfo/US.FdiFlowsStock",
            },
        ),
        (
            "unctad_fdi",
            {
                "body_sha256": "fff9cd936711f7f24b19e4b1a320af1e35c5aa8c2410eb0d80375a026e06411c",
                "complete_body": True,
                "id": "unctad_config_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": ['STATS_API: "https://unctadstat-api.unctad.org"'],
                "status": 200,
                "url": "https://unctadstat.unctad.org/datacentre/config/config.js",
            },
        ),
        (
            "imf_weo",
            {
                "body_sha256": "ac6ad4419488cf5e9a65468b1570dedb297b81a4e93333c8909286633c5f3760",
                "complete_body": True,
                "id": "weo_data_portal_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    "October 2026 World Economic Outlook.",
                    "Data are available from 1980 to the present, and projections for "
                    "most data series are provided for the next five years.",
                ],
                "status": 200,
                "url": "https://data.imf.org/en/datasets/IMF.RES:WEO",
            },
        ),
        (
            "imf_weo",
            {
                "body_sha256": "",
                "complete_body": False,
                "id": "weo_all_xlsx_r1204",
                "read_on": "2026-12-04",
                "reading": "http_error",
                "sentences": [],
                "status": 403,
                "url": "https://data.imf.org/-/media/iData/External-Storage/Documents/0FA3DC49A04D446E9D69DBEB29979E1C/en/WEOOct2026all.xlsx",
            },
        ),
        (
            "imf_weo",
            {
                "body_sha256": "7e809c268491e6016ee499af04c14d753f6139141137e69d6f4c538f99544242",
                "complete_body": True,
                "id": "imf_terms_r1204",
                "read_on": "2026-12-04",
                "reading": "http_error",
                "sentences": [],
                "status": 403,
                "url": "https://www.imf.org/en/About/copyright-and-terms",
            },
        ),
        (
            "ilostat_qat",
            {
                "body_sha256": "4d951f11bb0e67e41ded90221a8dd7c9be3c304c8c527035bc40ff973f55975d",
                "complete_body": True,
                "id": "ilostat_ref_area_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    '"QAT_A","QAT","Qatar","A","Annual",1986,2030,"30/11/2026 '
                    '07:10:16",102823,102876,200,'
                ],
                "status": 200,
                "url": "https://rplumber.ilo.org/metadata/toc/ref_area?lang=en&format=.csv",
            },
        ),
        (
            "ilostat_qat",
            {
                "body_sha256": "7333df6f0920a9cef495af5685e8ec2eb9043b48b0d63b3e41c72c8f3c14bce7",
                "complete_body": True,
                "id": "ilostat_api_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": ['"title": "ILOSTAT API"', '"version": "1.1.0"'],
                "status": 200,
                "url": "https://rplumber.ilo.org/openapi.json",
            },
        ),
        (
            "ilostat_qat",
            {
                "body_sha256": "2b080e12cbe55eeb03700c0f19676f4079a78ca48bc6c40e58f11dcac2f510ed",
                "complete_body": True,
                "id": "ilo_rights_r1204",
                "read_on": "2026-12-04",
                "reading": "read",
                "sentences": [
                    "As of 3 May 2023, databases and datasets together with the "
                    "accompanying referential metadata are covered by the Creative "
                    "Commons CC BY 4.0 licence."
                ],
                "status": 200,
                "url": "https://www.ilo.org/rights-and-permissions",
            },
        ),
        (
            "ilostat_qat",
            {
                "body_sha256": "09dcdf59ec2d5a111d9d713455ed36187d10ce12c955a8c00089fe4b76b20135",
                "complete_body": True,
                "id": "ilostat_home_r1204",
                "read_on": "2026-12-04",
                "reading": "http_error",
                "sentences": [],
                "status": 403,
                "url": "https://ilostat.ilo.org/",
            },
        ),
    ],
)
def test_s2_t26_new_pages_match_publisher_readings(source, expected):
    record = readings()["sources"][source]
    assert [page for page in record["pages"] if page["id"] == expected["id"]] == [
        expected
    ]
    check_source(record)


@pytest.mark.parametrize(
    ("source", "key", "expected"),
    [
        (
            "wb_wdi",
            "api_dimensions",
            {
                "confirmed": True,
                "page": "wdi_api_concepts_r1204",
                "sentence": '"concept":[{"id":"Country","value":"Country"},{"id":"Series","value":"Series"},{"id":"Time","value":"Time"}]',
                "value": "Country, Series and Time; API concepts, not the native columns of the CSV "
                "file",
            },
        ),
        (
            "wb_wdi",
            "api_indicator_count",
            {
                "confirmed": True,
                "page": "wdi_api_indicators_r1204",
                "sentence": '"per_page":"1","total":1498',
                "value": "1498 indicators in API source 2; not a row count",
            },
        ),
        (
            "wb_wdi",
            "api_last_updated",
            {
                "confirmed": True,
                "page": "wdi_api_source_r1204",
                "sentence": '"lastupdated":"2026-11-11","name":"World Development '
                'Indicators","code":"WDI"',
                "value": "2026-11-11; API source 2 metadata, not a selected file vintage",
            },
        ),
        (
            "wb_wdi",
            "export_file",
            {
                "confirmed": True,
                "page": "wdi_catalog_r1204",
                "sentence": '"url":"https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip","ext_url":null,"website_url":null,"distribution_description":null,"distribution_format":"zip","distribution_size":"282495540","is_directory":false,"is_large_dataset":null,"file_name":"WDI_CSV_2026_11_11.zip"',
                "value": "https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip, "
                "282495540 bytes; the catalog's own distribution record of the CSV file",
            },
        ),
        (
            "wb_wdi",
            "qatar_key",
            {
                "confirmed": True,
                "page": "wdi_api_qatar_r1204",
                "sentence": '"id":"QAT","iso2Code":"QA","name":"Qatar"',
                "value": "QAT",
            },
        ),
        (
            "unctad_fdi",
            "stats_api_host",
            {
                "confirmed": True,
                "page": "unctad_config_r1204",
                "sentence": 'STATS_API: "https://unctadstat-api.unctad.org"',
                "value": "unctadstat-api.unctad.org, named as STATS_API by the data centre's "
                "configuration body; not a stated export address",
            },
        ),
        (
            "imf_weo",
            "coverage_boundary",
            {
                "confirmed": True,
                "page": "weo_data_portal_r1204",
                "sentence": "Data are available from 1980 to the present, and projections for most "
                "data series are provided for the next five years.",
                "value": "data from 1980 to the present; projections for most series for the next "
                "five years",
            },
        ),
        (
            "imf_weo",
            "release",
            {
                "confirmed": True,
                "page": "weo_data_portal_r1204",
                "sentence": "October 2026 World Economic Outlook.",
                "value": "October 2026",
            },
        ),
        (
            "ilostat_qat",
            "api_version",
            {
                "confirmed": True,
                "page": "ilostat_api_r1204",
                "sentence": '"version": "1.1.0"',
                "value": "ILOSTAT API 1.1.0",
            },
        ),
        (
            "ilostat_qat",
            "data_licence",
            {
                "confirmed": True,
                "page": "ilo_rights_r1204",
                "sentence": "As of 3 May 2023, databases and datasets together with the "
                "accompanying referential metadata are covered by the Creative Commons "
                "CC BY 4.0 licence.",
                "value": "Creative Commons CC BY 4.0 for databases and datasets as of 3 May 2023",
            },
        ),
        (
            "ilostat_qat",
            "qatar_annual_records",
            {
                "confirmed": True,
                "page": "ilostat_ref_area_r1204",
                "sentence": '"QAT_A","QAT","Qatar","A","Annual",1986,2030,"30/11/2026 '
                '07:10:16",102823,102876,200,',
                "value": "102823 records (102876 in all) across 200 indicators; table-of-contents "
                "counts, not a selected series",
            },
        ),
        (
            "ilostat_qat",
            "qatar_annual_series",
            {
                "confirmed": True,
                "page": "ilostat_ref_area_r1204",
                "sentence": '"QAT_A","QAT","Qatar","A","Annual",1986,2030,"30/11/2026 '
                '07:10:16",102823,102876,200,',
                "value": "QAT annual, 1986 to 2030, last update 30/11/2026 07:10:16; this reading "
                "does not classify the years after its date",
            },
        ),
    ],
)
def test_s2_t26_new_facts_match_publisher_readings(source, key, expected):
    record = readings()["sources"][source]
    assert record["facts"].get(key) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "wb_wdi",
            "2026-12-04: the export address and byte ceiling are the data catalog's own "
            "distribution record of WDI_CSV_2026_11_11.zip; that address was not requested, so "
            "its redirect behaviour is unread and every redirect stays refused. As a lead "
            "observation only, databank.worldbank.org/data/download/WDI_CSV.zip answered HEAD "
            "with 301 to databankfiles.worldbank.org, which answered HEAD 200 with "
            "content-length 282495540 and last-modified Mon, 16 Nov 2026 01:08:49 GMT; the "
            "catalog's lower-case WDI_csv.zip link answered 404 after the same redirect. Neither "
            "host is admitted.",
        ),
        (
            "wb_wdi",
            "2026-12-04: the catalog API answered HTTP 429 three times. The file was not "
            "downloaded: its native columns, raw row counts and the Qatar series inside it "
            "remain unread.",
        ),
        (
            "unctad_fdi",
            "2026-12-04: the FDI data viewer and report-information addresses returned "
            "script-only pages. "
            "https://unctadstat-api.unctad.org/bulkdownload/US.FdiFlowsStock/US_FdiFlowsStock "
            "answered HEAD with 403 and a one-byte range request with HTTP 200 and the whole "
            "body, 656158 bytes, 7z, SHA-256 "
            "306004458e84c64f25723632e89db2d5d95dd658deaf674932df3e701646ba48, removed unopened. "
            "No retained publisher page states this address, so no URL, byte ceiling or host is "
            "recorded; version, schema, Qatar coverage and row counts remain unread.",
        ),
        (
            "imf_weo",
            "2026-12-04: the all-countries workbook WEOOct2026all.xlsx on data.imf.org answered "
            "HEAD and a range request with HTTP 403, so no byte size is read and no URL, byte "
            "ceiling or host is recorded. The copyright page answered 403; licence words remain "
            "unread. The robots address of api.imf.org answered 502 twice and that host was not "
            "requested further. Schema, Qatar coverage and row counts remain unread.",
        ),
        (
            "ilostat_qat",
            "2026-12-04: ilostat.ilo.org answered 403; the publisher API host rplumber.ilo.org "
            "served its table of contents and API description. The selected Qatar series are not "
            "established, so no URL, byte ceiling or host is recorded.",
        ),
    ],
)
def test_s2_t26_new_pending_lines_match_publisher_readings(source, expected):
    assert expected in readings()["sources"][source]["pending"]


def test_s2_t26_wdi_registry_records_catalog_export_and_keeps_hold():
    from eii_custodian.publicdata.benchmarks.config import load_policies

    entry = next(item for item in load_registry() if item.key == "wb_wdi")
    assert (
        entry.url
        == "https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip"
    )
    assert entry.fetch_host == "datacatalogfiles.worldbank.org"
    assert entry.fetch_host == urlsplit(entry.url).hostname
    assert entry.stream_max_bytes == 282495540
    assert entry.skip_reason == "benchmark_metadata_unconfirmed"
    assert entry.commit_allowed is False
    assert load_policies()["wb_wdi"].confirmed is False


def test_s2_t26_wdi_unconfirmed_refuses_before_any_request(tmp_path):
    from eii_custodian.publicdata.benchmarks.config import load_policies
    from eii_custodian.publicdata.benchmarks.fetch import fetch_benchmark

    def forbidden(*args, **kwargs):
        pytest.fail("unconfirmed benchmark invoked a transport or callback")

    entry = next(item for item in load_registry() if item.key == "wb_wdi")
    with pytest.raises(ValueError, match=r"^wb_wdi benchmark_metadata_unconfirmed$"):
        fetch_benchmark(
            entry,
            load_policies()["wb_wdi"],
            forbidden,
            forbidden,
            tmp_path,
            forbidden,
            forbidden,
        )


def test_s2_t26_wdi_catalog_export_address_is_approved():
    decision = approve(
        "https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip"
    )
    assert decision.ok, decision.reason
    assert decision.host == "datacatalogfiles.worldbank.org"


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        (
            "http://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip",
            "scheme_refused",
        ),
        (
            "https://datacatalogfiles.worldbank.org.invented.invalid/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip",
            "host_refused",
        ),
        (
            "https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip?key=invented",
            "query_key_refused",
        ),
    ],
)
def test_s2_t26_wdi_unsafe_export_addresses_are_refused(url, reason):
    decision = approve(url)
    assert decision.ok is False
    assert decision.reason == reason


def test_s2_t26_ilostat_registry_terms_carry_rights_reading(tmp_path):
    from eii_custodian.publicdata.benchmarks.config import load_policies
    from eii_custodian.publicdata.benchmarks.fetch import fetch_benchmark

    record = readings()["sources"]["ilostat_qat"]
    page = next(item for item in record["pages"] if item["id"] == "ilo_rights_r1204")
    fact = record["facts"]["data_licence"]
    assert page["reading"] == "read"
    assert fact["page"] == page["id"]
    assert fact["sentence"] in page["sentences"]

    entries = load_registry()
    entry = next(item for item in entries if item.key == "ilostat_qat")
    assert (
        entry.terms_url == page["url"] == "https://www.ilo.org/rights-and-permissions"
    )
    assert (
        entry.terms_words
        == fact["sentence"]
        == (
            "As of 3 May 2023, databases and datasets together with the "
            "accompanying referential metadata are covered by the Creative Commons "
            "CC BY 4.0 licence."
        )
    )
    assert entry.terms_read_on == page["read_on"] == "2026-12-04"
    assert entry.licence_id == "CC-BY-4.0"
    assert any(
        e.key not in SOURCES and e.licence_id == entry.licence_id for e in entries
    )
    assert entry.licence_basis == "portal_terms"
    assert entry.decision_record == ""
    assert entry.licence_url == ""
    assert entry.url == ""
    assert entry.fetch_host == ""
    assert entry.stream_max_bytes is None
    assert entry.skip_reason == "benchmark_metadata_unconfirmed"
    assert entry.commit_allowed is False
    assert (
        entry.publisher
        == "International Labour Organization (unverified identity lead)"
        == record["publisher"]
    )
    policy = load_policies()["ilostat_qat"]
    assert policy.confirmed is False
    assert record["activation"] is False

    def forbidden(*args, **kwargs):
        pytest.fail("unconfirmed benchmark invoked a transport or callback")

    with pytest.raises(
        ValueError, match=r"^ilostat_qat benchmark_metadata_unconfirmed$"
    ):
        fetch_benchmark(
            entry,
            policy,
            forbidden,
            forbidden,
            tmp_path,
            forbidden,
            forbidden,
        )


@pytest.mark.parametrize(
    "host",
    [
        "databank.worldbank.org",
        "databankfiles.worldbank.org",
        "datacatalog.worldbank.org",
        "api.worldbank.org",
        "unctadstat-api.unctad.org",
        "data.imf.org",
        "rplumber.ilo.org",
        "sdmx.ilo.org",
        "api.imf.org",
    ],
)
def test_s2_t26_metadata_and_unreviewed_hosts_stay_refused(host):
    decision = approve("https://" + host + "/invented-metadata")
    assert decision.ok is False
    assert decision.reason == "host_refused"


def test_s2_t26_export_reading_names_exactly_one_host():
    document = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
    marker = "S2-T26 export-address lead reading (2026-12-04):"
    assert marker in document, "s2_t26_export_address_reading_missing"
    paragraph = document.split(marker, 1)[1].split("\n\n", 1)[0]
    assert set(re.findall(r"`([a-z0-9.-]+)`", paragraph)) == {
        "datacatalogfiles.worldbank.org"
    }


def test_s2_t26_delta_refuses_missing_export_reading(monkeypatch):
    original = Path.read_text

    def without_reading(path, *args, **kwargs):
        text = original(path, *args, **kwargs)
        if path == ROOT / "docs/04_PUBLIC_DATA_PACK.md":
            text = text.replace("S2-T26 export-address lead reading (2026-12-04):", "")
        return text

    monkeypatch.setattr(Path, "read_text", without_reading)
    with pytest.raises(AssertionError, match="s2_t26_export_address_reading_missing"):
        check_p18_fetch_host_delta()
