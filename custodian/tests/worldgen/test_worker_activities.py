"""The proposed job schedules of document 05, Dimensions and Daily schedules."""

import re
import traceback
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    ZONE_A,
    ZONE_B,
    two_zone_request,
)
from custodian.tests.repository_root import repository_root
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.cube import build_presence, discretionary_budget
from eii_custodian.mobility.door import read_yaml
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import WORKER_ACTIVITIES, LabourPlacement
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.residence.parameters import GROUPS
from eii_custodian.worldgen.worker_activities import read_worker_activities

WORLD = repository_root(Path(__file__)) / "custodian/worldgen"
TABLE = WORLD / "worker_activities.yaml"
ISIC = load_isic(WORLD / "isic_rev4.toml")
EXCLUDED = {
    "age",
    "ages",
    "gender",
    "genders",
    "nationality",
    "nationalities",
    "origin",
    "origins",
    "sex",
    "sexes",
}


def _body() -> bytes:
    assert TABLE.is_file()
    return TABLE.read_bytes()


def _proposed(body: bytes, *, alternative: bool = False) -> dict[tuple[str, str], str]:
    return read_worker_activities(
        body, sha256(body).hexdigest(), ISIC, status="PROPOSED", alternative=alternative
    )


def test_t2_complete_table() -> None:
    body = _body()
    mapping = _proposed(body)
    # The model's YAML reader checks each key once, before constructing a dict.
    document = read_yaml(body.decode())
    assert document["status"] == "PROPOSED"
    pairs = [(g, s) for g, rows in document["groups"].items() for s in rows]
    assert sorted(pairs) == sorted(product(GROUPS, ISIC.sections))
    assert type(mapping) is dict
    assert mapping.keys() == set(pairs)


def _excluded_words(text: str) -> set[str]:
    return EXCLUDED.intersection(re.findall(r"[a-z]+", text.casefold()))


def test_t2_open_assumptions_only() -> None:
    body = _body()
    _proposed(body)
    text = body.decode()
    assert not _excluded_words(text)
    for word in EXCLUDED:
        assert _excluded_words(f"_{word.upper()}-") == {word}
        assert not _excluded_words(f"x{word} {word}x")
    # Only the quoted occupation codes can contain digits, including in comments.
    numeric_lines = {
        line for line in text.splitlines() if any(c.isnumeric() for c in line)
    }
    assert numeric_lines == {f'  "{g}":' for g in GROUPS if g.isnumeric()}
    assert not set("&*") & set(text)
    for rows in read_yaml(text)["groups"].values():
        for row in rows.values():
            reason = row["reason"]
            assert re.fullmatch(r"ASSUMPTION [^.!?\n]+\.", reason)
            assert not _excluded_words(reason)
            assert not any(c.isnumeric() for c in reason)


def test_t3_hand_read_jobs() -> None:
    actual = _proposed(_body())
    expected = {
        ("1", "K"): "office_worker",  # manager in a finance office
        ("7", "F"): "outdoor_worker",  # builder
        ("6", "A"): "outdoor_worker",  # farm worker
        ("5", "I"): "shift_worker",  # cook
        ("5", "G"): "shift_worker",  # shop assistant
        ("8", "H"): "shift_worker",  # driver
        ("5", "N"): "shift_worker",  # guard
        ("unmapped", "F"): "outdoor_worker",  # unknown construction role
        ("2", "P"): "office_worker",  # teacher
        ("3", "Q"): "shift_worker",  # clinical technician
    }
    assert {pair: actual[pair] for pair in expected} == expected


# Controlled input independent of the proposal. Change just one token or row.
ROW = "{kind: office_worker, reason: ASSUMPTION SYN ink stays on the desk.}"
FIRST = f"    A: {ROW}\n"


def _invented(missing: tuple[str, str] | None = None) -> bytes:
    lines = ["status: PROPOSED", "groups:"]
    for group in GROUPS:
        lines.append(f'  "{group}":')
        lines.extend(
            f"    {section}: {ROW}"
            for section in ISIC.sections
            if (group, section) != missing
        )
    return ("\n".join(lines) + "\n").encode()


def _refused(body, code, digest=None, *, isic=ISIC, **options) -> None:
    if digest is None:
        digest = sha256(body).hexdigest()
    with pytest.raises(WorldRefusal) as caught:
        read_worker_activities(body, digest, isic, **options)
    error = caught.value
    assert type(error) is WorldRefusal
    assert error.args == (code,)
    assert str(error) == code
    assert repr(error) == f"WorldRefusal({code!r})"
    assert error.__cause__ is error.__context__ is None
    assert "SYN ink" not in "".join(traceback.format_exception(error))


@pytest.mark.parametrize(
    ("good", "bad", "code"),
    [
        pytest.param(FIRST, "", "activity_missing", id="missing"),
        pytest.param(
            FIRST,
            FIRST.replace("office_worker", "shift_worker") + FIRST,
            "activity_duplicate",
            id="double-pair",
        ),
        ("status:", "status: PROPOSED\nstatus:", "activity_duplicate"),
        ('"1":', '"1": {}\n  "1":', "activity_duplicate"),
        pytest.param(
            FIRST, FIRST + f"    Z: {ROW}\n", "activity_section", id="extra-section"
        ),
        pytest.param(
            "groups:",
            f'groups:\n  "unknown":\n{FIRST}',
            "activity_group",
            id="extra-group",
        ),
        ("kind:", "kind: shift_worker, kind:", "activity_duplicate"),
        ('"1":', '"unknown":', "activity_group"),
        ("    A:", "    Z:", "activity_section"),
        ("office_worker", "visitor", "activity_kind"),
        ("kind:", "other: student, kind:", "activity_kind"),
        ("kind:", "other: office_worker, kind:", "activity_same"),
        ("kind:", "extra: text, kind:", "activity_field"),
        ("groups:", "extra: text\ngroups:", "activity_field"),
        pytest.param(
            "ASSUMPTION SYN ink stays on the desk.", "''", "activity_reason", id="empty"
        ),
        ("ASSUMPTION SYN ink stays on the desk.", "'   '", "activity_reason"),
        (", reason: ASSUMPTION SYN ink stays on the desk.", "", "activity_reason"),
        ("ASSUMPTION SYN ink stays on the desk.", "[]", "activity_reason"),
        ("kind: office_worker, ", "", "activity_kind"),
        ("office_worker", "[]", "activity_kind"),
        ("kind:", "other: null, kind:", "activity_kind"),
        ("PROPOSED", "PUBLISHED", "activity_status"),
        ("status: PROPOSED\n", "", "activity_status"),
        ('"1":', "1:", "activity_key"),
        (ROW, "[]", "activity_mapping"),
        ("kind:", "<<: {}, kind:", "activity_key"),
        (ROW, "[SYN ink", "activity_yaml"),
    ],
)
def test_t4_refusals(good: str, bad: str, code: str) -> None:
    body = _invented()
    changed = body.replace(good.encode(), bad.encode(), 1)
    assert body != changed
    _refused(changed, code, status="PROPOSED")


@given(st.sampled_from(GROUPS), st.sampled_from(ISIC.sections))
def test_t4_missing_any_pair(group: str, section: str) -> None:
    _refused(_invented((group, section)), "activity_missing", status="PROPOSED")


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b"", "activity_mapping"),
        (b"SYN ink\xff", "activity_yaml"),
        (b"[" * 10000 + b"SYN ink" + b"]" * 10000, "activity_yaml"),
        (b"!!set {groups: null}", "activity_mapping"),
    ],
)
def test_t4_unreadable(body: bytes, code: str) -> None:
    _refused(body, code, status="PROPOSED")


@pytest.mark.parametrize("reference", [None, replace(ISIC, sections=())])
def test_t4_reference(reference) -> None:
    _refused(_invented(), "activity_reference", status="PROPOSED", isic=reference)


def test_t4_written_reasons() -> None:
    body = _body()
    _proposed(body)
    for rows in read_yaml(body.decode())["groups"].values():
        assert all(row["reason"].strip() for row in rows.values())


def test_t5_status() -> None:
    body = _body()
    _refused(body, "activity_status")
    _refused(body, "activity_status", status="ACCEPTED", alternative=True)
    proposed = _invented()
    accepted = proposed.replace(b"PROPOSED", b"ACCEPTED")
    assert read_worker_activities(
        accepted, sha256(accepted).hexdigest(), ISIC
    ) == _proposed(proposed)
    _refused(accepted, "activity_status", status="PROPOSED")


def test_t5_unknown_status_cannot_authorise_itself() -> None:
    _refused(
        _invented().replace(b"PROPOSED", b"SYN ink"),
        "activity_status",
        status="SYN ink",
    )


def test_t5_reading_is_explicit() -> None:
    _refused(_invented(), "activity_reading", status="PROPOSED", alternative="false")


def test_t5_digest() -> None:
    body = _body()
    changed = body[:-1] + b" "
    assert read_yaml(body.decode()) == read_yaml(changed.decode())
    _refused(changed, "activity_digest", sha256(body).hexdigest(), status="PROPOSED")


class _Text(str):
    """A value-equal substitute for a plain input."""


def test_t5_plain_status() -> None:
    _refused(_invented(), "activity_status", status=_Text("PROPOSED"))


def test_t5_digest_type() -> None:
    body = _invented()
    _refused(body, "activity_digest", sha256(body).digest(), status="PROPOSED")
    _refused(
        body, "activity_digest", _Text(sha256(body).hexdigest()), status="PROPOSED"
    )


def test_t5_only_bytes() -> None:
    _refused(bytearray(_invented()), "activity_digest", status="PROPOSED")


def test_t6_exact_changes() -> None:
    body = _body()
    primary = _proposed(body)
    second = _proposed(body, alternative=True)
    groups = read_yaml(body.decode())["groups"]
    rows = {
        (g, s): row for g, sections in groups.items() for s, row in sections.items()
    }
    main = {pair: row["kind"] for pair, row in rows.items()}
    changes = {pair: row["other"] for pair, row in rows.items() if "other" in row}
    assert primary == main
    assert second == main | changes
    assert {key for key in main if primary[key] != second[key]} == changes.keys()
    assert changes.keys() < main.keys() and changes


def test_t7_model_kinds_and_schedules(tmp_path: Path) -> None:
    body = _body()
    kinds = _proposed(body)
    assert set(kinds.values()) == WORKER_ACTIVITIES
    assert set(_proposed(body, alternative=True).values()) <= WORKER_ACTIVITIES
    pairs = (("1", "K"), ("5", "G"), ("7", "F"))
    labour = tuple(
        LabourPlacement(ZONE_A, ZONE_B, kinds[pair], Decimal(1)) for pair in pairs
    )
    assert tuple(p.activity for p in labour) == (
        "office_worker",
        "shift_worker",
        "outdoor_worker",
    )
    request = two_zone_request(tmp_path)
    stocks = tuple(
        replace(row, family_office=Decimal(0), jobs_office=Decimal(0))
        for row in request.stocks
    )
    request = replace(request, stocks=stocks, labour=labour)
    # Free-time trips fall on every half hour at home; without them only the
    # working pattern decides where a worker is.
    still = replace(
        request.calibration,
        trip_rate_office=Decimal(0),
        trip_rate_shift=Decimal(0),
        trip_rate_outdoor=Decimal(0),
    )
    result = build_presence(replace(request, calibration=still))

    # These directions in the review notes hold for the fixture's assumed rates.
    inputs = admit_inputs(request)
    office, shift, outdoor = (
        discretionary_budget(
            p.activity, "weekday", "regular", p.count, inputs, apply_national=False
        )
        / p.count
        for p in labour
    )
    assert office > shift > outdoor

    # At noon the job is in B and home is in A. Each worker takes just one place.
    for day, season, cells in (
        ("weekday", "regular", (CELL_B, CELL_B, CELL_B)),
        ("saturday", "regular", (CELL_A, CELL_B, CELL_B)),
        ("weekday", "summer", (CELL_B, CELL_B, CELL_A)),
    ):
        present = {
            (row.activity, row.cell): row.people
            for row in result.half_hours
            if (row.day_type, row.season, row.slot) == (day, season, 24)
            and row.activity in WORKER_ACTIVITIES
            and row.people
        }
        assert present == {
            (p.activity, cell): p.count for p, cell in zip(labour, cells, strict=True)
        }
