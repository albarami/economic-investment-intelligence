"""The reviewed WDI release-note host. Unreviewed World Bank hosts stay refused."""

import pytest

from eii_custodian.publicdata.fetch.allowlist import approve

PAGE = "https://datatopics.worldbank.org/world-development-indicators/release-note/nov-2026.html"
HOST = "datatopics.worldbank.org"


def test_wdi_release_note_page_is_approved():
    decision = approve(PAGE)
    assert decision.ok is True
    assert decision.reason == ""
    assert decision.host == HOST
    assert decision.scheme == "https"


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://data.worldbank.org/", "host_refused"),
        ("https://datacatalog.worldbank.org/", "host_refused"),
        ("https://www.worldbank.org/", "host_refused"),
        ("https://api.worldbank.org/", "host_refused"),
        ("https://datatopics.worldbank.org.invalid/", "host_refused"),
        ("http://datatopics.worldbank.org/", "scheme_refused"),
    ],
    ids=[
        "host-data-worldbank",
        "host-datacatalog-worldbank",
        "host-www-worldbank",
        "host-api-worldbank",
        "host-lookalike",
        "scheme-http",
    ],
)
def test_unreviewed_world_bank_hosts_are_refused(url, reason):
    decision = approve(url)
    assert decision.ok is False
    assert decision.reason == reason
