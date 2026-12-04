"""Publisher metadata review integrity; all mutations are INVENTED, no network."""

import re
import sys
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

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
        assert set(page) == {
            "id",
            "url",
            "read_on",
            "status",
            "complete_body",
            "body_sha256",
            "reading",
            "sentences",
        }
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
    for fact in record["facts"].values():
        assert set(fact) == {"confirmed", "value", "page", "sentence"}
        assert fact["confirmed"] is True
        assert fact["value"]
        page = pages[fact["page"]]
        assert page["reading"] == "read"
        assert fact["sentence"] in page["sentences"]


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
    assert entry.skip_reason or entry.row_count_min is not None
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
        "atlas.hks.harvard.edu",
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
    assert fetch_hosts == P29_LEAD_READ_HOSTS | export_read_hosts
    # S2-T25 follows the P53 form: a dated lead reading and configured purpose.
    from eii_custodian.publicdata.atlas.config import load_config as atlas_config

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


def test_comtrade_partial_budgets_leave_acceptance_open():
    task = (ROOT / "TASKS.md").read_text().split("### S2-T23 —", 1)[1]
    task = task.split("### ", 1)[0]
    assert "[ ] free daily/per-call budgets recorded without keys" in task
    assert "tier binding, reset rule and quota scope remain unverified" in task
    assert "criterion 4 stays open" in task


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
    assert any("tier binding" in pending for pending in record["pending"])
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

    assert not atlas_config().confirmed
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
