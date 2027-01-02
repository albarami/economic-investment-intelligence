"""Fidelity boundaries on invented declarations, candidates and Git histories."""

import json
from dataclasses import fields, is_dataclass, replace
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.mobility_fixtures import chain
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration_fit import cell, declaration
from custodian.tests.test_calibration_fit_gender import admitted, binding
from custodian.tests.test_calibration_fit_guards import CHECKS, public_anchor
from custodian.tests.test_mobility_declarations import context
from custodian.tests.test_mobility_year_declarations import (
    municipal_input as municipal_input,
)
from custodian.tests.worldgen.sealed_world_helpers import canonical, digest
from custodian.tests.worldgen.test_sealed_world_fidelity import history
from custodian.tests.worldgen.test_sealed_world_manifest import anchor
from custodian.tests.worldgen.test_sealed_world_scorecard import evidence
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cache_admission import (
    HourlyShapeWeatherDeclaration,
    WeatherSource,
)
from eii_custodian.mobility.declarations import declare_movement_gender_split
from eii_custodian.mobility.year_declarations import (
    HealthPresenceDeclaration,
    MunicipalShareDeclaration,
    VisitorMonthDeclaration,
    declare_municipal_shares,
)
from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.manifest import ManifestError, PublicAnchor
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.values import CalibrationError
from eii_custodian.worldgen.family_declarations import FAMILIES
from eii_custodian.worldgen.handed_evidence import declared_further
from eii_custodian.worldgen.residence.check_declarations import (
    HOME_CHECK_IDS,
    declare_home_checks,
)
from eii_custodian.worldgen.sealed import SealedWorldError
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks

MOUNTS = frozenset({"invented"})
ROLE = "test"
GRANT = SandboxGrant(MOUNTS, ROLE)


def _run(root, frozen, candidate, destination, grant=GRANT):
    return fidelity.evaluate_fidelity(
        root,
        frozen,
        lambda _undeclared: candidate(),
        destination,
        grant=grant,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )


def _rules():
    pack = repository_root(Path(__file__)) / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
    section = pack.read_text().split("\n## 9. ", 1)[1].split("\n## 10. ", 1)[0]
    table = section.split("| Check | Target | Rule |\n", 1)[1].split("\n\n", 1)[0]
    rows = {}
    for line in table.splitlines()[1:]:
        check, _, rule = (field.strip() for field in line.strip("|").split("|"))
        assert check not in rows
        rows[check] = rule.split(";", 1)[0]
    return rows


def test_exact_checks_match_section_nine():
    rules = _rules()
    assert set(rules) == {f"F{i}" for i in range(1, 22)}
    # F12 requires identical order, F14 zero violations. Neither allows a band.
    exact = {k for k, v in rules.items() if v in {"exact", "identical order", "zero"}}
    assert fidelity.EXACT_CHECKS == exact, {
        "missing": sorted(exact - fidelity.EXACT_CHECKS),
        "extra": sorted(fidelity.EXACT_CHECKS - exact),
    }


@pytest.mark.parametrize("check", CHECKS)
def test_failed_row_stops_only_for_exact_checks(check):
    # Exercise the stop separately even for rows the fit must currently withhold.
    entry = next(e for e in fit.load_roster() if e.check_id == check)
    row = fit.FitCheckRow(check, entry.tolerance_ref, False)
    summary = fit.FitSummary((row,), ())
    if check in fidelity.EXACT_CHECKS:
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"):
            fidelity._require_exact_checks(summary)
        fidelity._require_exact_checks(
            replace(summary, checks=(replace(row, passed=True),))
        )
    else:
        fidelity._require_exact_checks(summary)
        assert summary.checks == (row,) and row.passed is False


def _wrong(entry):
    check = entry.check_id
    observed, target = (F(1),), (F(0),)
    if check == "F15":
        rank = fit.RankEvidence(
            (F(1), F(2)), (F(2), F(1)), F(1), entry, True, source=public_anchor().chain
        )
        return fit.FitInputs(residence_rank=rank, home_checks=declare_home_checks())
    if check == "F12":
        target = tuple(map(F, range(1, 10)))
        observed = target[::-1]
    elif check in {"F11", "F13", "H3"}:
        observed, target = (F(2),), (F(1),)
    elif check in {"H1", "H2"}:
        observed, target = (F(1), F(2)), (F(2), F(1))
    inputs = fit.FitInputs(
        fixed=(fit.FixedEvidence(check, observed, target, 1000, declaration=entry),)
    )
    if check in {"F9", "F10", "F11", "F12", "F13"}:
        return replace(inputs, pay_checks=declare_pay_checks())
    if check in HOME_CHECK_IDS:
        return replace(inputs, home_checks=declare_home_checks())
    return inputs


@pytest.mark.parametrize(
    "check", [k for k in CHECKS if k.startswith(("F", "H")) or k == "X1"]
)
def test_wrong_candidate_writes_failure_or_existing_gap(tmp_path, check):
    root = tmp_path / "repo"
    _, head = history(root)
    declared = (
        declare_pay_checks() if check in {"F9", "F10", "F11", "F12", "F13"} else None
    )
    homes = declare_home_checks() if check in HOME_CHECK_IDS else None
    frozen = fidelity.prepare_fidelity(
        root, head, (), pay_checks=declared, home_checks=homes
    )
    entry = next(e for e in frozen.plan.roster if e.check_id == check)
    output = tmp_path / "fit.json"

    def run():
        return _run(root, frozen, lambda: _wrong(entry), output)

    # A handed target proves nothing for these: F1, F2 and F16 need their
    # own evidence, and F3, F4, F5 and F20 have no evidence of their own yet.
    handed = {"F1", "F2", "F3", "F4", "F5", "F16", "F20"}
    if check in handed | {"F19", "F21", "X1"}:
        assert fit.FitGapRow(check, entry.gap) in run().gaps
        outcome = f"{check}: gap ({entry.gap})"
    else:
        if check in fidelity.EXACT_CHECKS:
            with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"):
                run()
        else:
            assert run().checks == (fit.FitCheckRow(check, entry.tolerance_ref, False),)
        outcome = f"{check}: fail ({entry.tolerance_ref})"
    doc = json.loads(output.read_bytes())
    assert json.loads(output.with_suffix(".fidelity.json").read_bytes())["fit"] == doc
    if check in handed or check in fit.WITHHELD:
        assert {"check_id": check, "gap_reason": entry.gap} in doc["gaps"]
    else:
        assert doc["checks"] == [
            {"check_id": check, "tolerance_ref": entry.tolerance_ref, "passed": False}
        ]
    assert outcome in output.with_suffix(".proof.txt").read_text().splitlines()


def test_drawn_private_values_leave_identical_outputs(tmp_path, capsys, caplog):
    root = tmp_path / "repo"
    _, head = history(root)

    def project(number):
        label = f"invented/private-cell-{number}"
        family = fit.ShareFamily(
            "NATIONALITY",
            declaration(numerator=label),
            (cell(n=number, target=F(number, number + 1)),),
        )
        declared = declare_pay_checks()
        frozen = fidelity.prepare_fidelity(
            root, head, (), (family,), pay_checks=declared
        )
        entries = {e.check_id: e for e in frozen.plan.roster}

        def candidate():
            # F16 stays a gap and F9 fails; neither may show the number.
            withheld = fit.FixedEvidence(
                "F16",
                (F(number),),
                (F(number + 1),),
                number,
                declaration=entries["F16"],
            )
            failing = fit.FixedEvidence(
                "F9", (F(number),), (F(0),), number, declaration=entries["F9"]
            )
            return fit.FitInputs(fixed=(withheld, failing), pay_checks=declared)

        with TemporaryDirectory(dir=tmp_path) as folder:
            output = Path(folder) / "fit.json"
            with pytest.raises(
                fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"
            ) as err:
                _run(root, frozen, candidate, output)
            assert err.value.args == ("FIT_EXACT_MISMATCH",)
            assert err.value.__cause__ is err.value.__context__ is None
            assert capsys.readouterr() == ("", "")
            assert not caplog.records
            return (
                str(err.value),
                repr(err.value),
                output.read_bytes(),
                output.with_suffix(".fidelity.json").read_bytes(),
                output.with_suffix(".proof.txt").read_bytes(),
            )

    baseline = project(12345)

    @settings(deadline=None)
    @given(st.integers(min_value=100000, max_value=999999))
    def check(number):
        # Equal bytes for disjoint inputs cover any spelling of the values.
        assert project(number) == baseline
        for cls in vars(fidelity).values():
            if is_dataclass(cls) and cls.__module__ == fidelity.__name__:
                item = cls(**{field.name: F(number, 37) for field in fields(cls)})
                assert str(item) == repr(item) == object.__repr__(item)
        assert fidelity.FidelityError(str(number)).args == ("H4_INPUT",)

    check()


def _written(kind, **numbers):
    """Any declaration will do here: the seal reads what is written, not its sense."""
    words = {f.name: "syn" for f in fields(kind)}
    return kind(**{**words, "digests": ("a" * 64,), **numbers})


def _declarations(further):
    weather = WeatherSource(
        "syn", "syn", "syn", "2025-01-01", "c" * 64, "syn", "weather_openmeteo"
    )
    hourly = HourlyShapeWeatherDeclaration(
        "busy_besttime",
        "syn",
        "syn",
        "syn",
        "2025-01-01",
        "a" * 64,
        "b" * 64,
        (("syn", "weekday", True),),
        weather,
    )
    return dict(
        shares=(fit.ShareFamily("NATIONALITY", declaration(), (cell(),)),),
        movement=(declare_movement_gender_split(chain(), context()),),
        hourly_shape_weather=hourly,
        employment_gender=binding(further),
        weather_snapshot_sha256=weather.sha256,
        visitor_months=_written(VisitorMonthDeclaration, years=(1, 2, 3), year=4),
        health_presence=_written(HealthPresenceDeclaration, zone_count=1),
        visitor_municipal_shares=_written(
            MunicipalShareDeclaration, municipality_count=1
        ),
    )


@pytest.mark.parametrize("when", ["before", "during"])
@pytest.mark.parametrize(
    "change",
    [
        "spec",
        "shares",
        "movement",
        "hourly",
        "gender",
        "weather",
        "roster",
        "visitors",
        "health",
        "municipal",
    ],
)
def test_seal_before_and_after_candidate(tmp_path, when, change):
    root = tmp_path / "repo"
    _, head = history(root)
    further = admitted(root)
    frozen = fidelity.prepare_fidelity(root, head, (), **_declarations(further))
    plan = frozen.plan
    assert plan.weather_snapshot_sha256 == "c" * 64
    changes = {
        "shares": (plan.shares[0].declaration, "eligibility", "late"),
        "movement": (plan.movement[0].context, "period", "late"),
        "hourly": (plan.hourly_shape_weather, "method", "late"),
        "gender": (plan.employment_gender, "period", "late"),
        "weather": (plan, "weather_snapshot_sha256", "d" * 64),
        "roster": (plan, "roster", plan.roster[::-1]),
        "visitors": (plan.visitor_months, "method", "late"),
        "health": (plan.health_presence, "population", "late"),
        "municipal": (plan.visitor_municipal_shares, "denominator", "late"),
    }

    def alter():
        if change == "spec":
            (root / fidelity.SPEC_PATHS[0]).write_text("late")
        else:
            object.__setattr__(*changes[change])

    calls = []

    def candidate():
        calls.append("candidate")
        if when == "during":
            alter()
        movement = plan.movement[0]
        # The plan declares none of the three families: their rows stay behind.
        rest = declared_further(further, FAMILIES)
        return fit.FitInputs(
            movement=((movement, movement.expected()),),
            hourly_shape_weather=plan.hourly_shape_weather,
            public_cache_identity=plan.hourly_shape_weather.public_cache_identity,
            further=rest,
            visitor_months=plan.visitor_months,
            health_presence=plan.health_presence,
            visitor_municipal_shares=plan.visitor_municipal_shares,
        )

    if when == "before":
        alter()
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        _run(root, frozen, candidate, tmp_path / "out.json")
    assert calls == ([] if when == "before" else ["candidate"])
    assert list(tmp_path.iterdir()) == [root]


@pytest.mark.parametrize("when", ["before", "during"])
def test_grant_checked_before_reading_candidate_and_its_results(tmp_path, when):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())
    grant = SandboxGrant(MOUNTS, ROLE)
    calls = []

    def candidate():
        calls.append("candidate")
        object.__setattr__(grant, "role", "different")
        return fit.FitInputs()

    if when == "before":
        grant = replace(grant, role="different")
    error = CalibrationError if when == "before" else fit.CalibrationFitError
    with pytest.raises(
        (CalibrationError, fit.CalibrationFitError), match=r"^sandbox_refused$"
    ) as caught:
        _run(root, frozen, candidate, tmp_path / "out.json", grant)
    assert calls == ([] if when == "before" else ["candidate"])
    assert type(caught.value) is error
    assert list(tmp_path.iterdir()) == [root]


@pytest.mark.parametrize("bad", [{1: "invented"}, 0.25])
def test_declaration_hash_refuses_unbound_types(bad):
    plan = fit.prepare_fit(fit.load_roster())
    with pytest.raises(SealedWorldError, match=r"^SPEC_HISTORY$"):
        fidelity._declaration_hash(replace(plan, weather_snapshot_sha256=bad))


@pytest.mark.parametrize("suffix", [".fidelity.json", ".proof.txt"])
def test_partial_writes_never_return_a_summary(tmp_path, suffix):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())
    output = tmp_path / "fit.json"
    output.write_bytes(b"previous")
    taken = output.with_suffix(suffix)
    taken.write_bytes(b"occupied")
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$"):
        _run(root, frozen, fit.FitInputs, output)
    assert taken.read_bytes() == b"occupied"
    doc = json.loads(output.read_bytes())
    assert doc["gaps"]
    if suffix == ".fidelity.json":
        assert not output.with_suffix(".proof.txt").exists()
    else:
        assert (
            json.loads(output.with_suffix(".fidelity.json").read_bytes())["fit"] == doc
        )


def test_closed_fidelity_refusals():
    codes = {
        "H4_INPUT",
        "H4_ASSIGNMENT_MISSING",
        "H4_CONVERSION_MISSING",
        "SCORECARD_ROLE",
        "SCORECARD_CIRCULAR_SOURCE",
        "SCORECARD_REQUIRED_CHECK_MISSING",
    }
    assert fidelity.REFUSALS == codes
    for code in codes:
        assert fidelity.FidelityError(code).args == (code,)
    for unknown in ("WORLD_INPUT", "SCORECARD_UNKNOWN", object()):
        assert fidelity.FidelityError(unknown).args == ("H4_INPUT",)


def test_wrong_evidence_type_refuses():
    class Substitute(fidelity.H4Evidence):
        pass

    with pytest.raises(fidelity.FidelityError, match=r"^H4_INPUT$"):
        fidelity.h4_comparison(Substitute(**vars(evidence())))


@pytest.mark.parametrize(
    "changes",
    [
        {"source": None},
        {"fast_distance": F(0)},
        {"slow_distance": F(11)},
        {"published_ratio": F(2)},
        {"duration_minutes": 15},
        {"road_classes": ("primary", "motorway", "primary")},
        {"source_id": "S35"},
        {"source_sha256": "d" * 64},
        {"source": anchor("S35")},
    ],
)
def test_h4_requires_declared_inputs(changes):
    with pytest.raises(fidelity.FidelityError, match=r"^H4_INPUT$"):
        fidelity.h4_comparison(replace(evidence(), **changes))


@pytest.mark.parametrize("stage", ["comparison", "scorecard"])
@pytest.mark.parametrize("payload", [b"changed", b""])
def test_public_source_requires_bytes(stage, payload):
    item = evidence()
    row = fidelity.h4_comparison(item)
    source = replace(item.source, payload=payload)
    if not payload:
        # A matching digest and receipt alone cannot supply missing bytes.
        source = replace(
            source,
            sha256=digest(payload),
            receipt=canonical(
                {**json.loads(source.receipt), "sha256": digest(payload)}
            ),
        )
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        if stage == "comparison":
            fidelity.h4_comparison(
                replace(item, source=source, source_sha256=source.sha256)
            )
        else:
            fidelity.scorecard(
                (replace(row, source=source, source_sha256=source.sha256),)
            )


def test_h4_requires_its_own_source_even_after_comparison():
    row = fidelity.h4_comparison(evidence())
    other = anchor("S35")
    with pytest.raises(fidelity.FidelityError, match=r"^SCORECARD_ROLE$"):
        fidelity.scorecard((replace(row, source_id=other.source_id, source=other),))


@pytest.mark.parametrize(
    "changes",
    [
        {"check_id": "H5"},
        {"role": "hold_out", "counts_toward_claim": True},
        {"passed": 1},
        {"result": F(61, 100)},
        {"target": F(0)},
        {"tolerance_ref": "other"},
        {"role": "hold_out"},
    ],
)
def test_scorecard_rejects_forged_rows(changes):
    row = fidelity.h4_comparison(evidence())
    with pytest.raises(fidelity.FidelityError, match=r"^SCORECARD_ROLE$"):
        fidelity.scorecard((replace(row, **changes),))


def test_scorecard_rejects_duplicate_and_reused_sources():
    row = fidelity.h4_comparison(evidence())
    with pytest.raises(fidelity.FidelityError, match=r"^SCORECARD_ROLE$"):
        fidelity.scorecard((row, row))
    calibration = replace(row, check_id="F20", role="calibration")
    cross = replace(row, check_id="X1", role="cross_check")
    for check in (cross, row):
        with pytest.raises(
            fidelity.FidelityError, match=r"^SCORECARD_CIRCULAR_SOURCE$"
        ):
            fidelity.scorecard((check, calibration))


def test_only_plausibility_can_publish_numbers_and_review_stays_open(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())
    summary = _run(root, frozen, fit.FitInputs, tmp_path / "fit.json")
    row = fidelity.h4_comparison(evidence())
    dest = tmp_path / "with-h4.json"
    fidelity.write_fidelity_report(dest, summary, row)
    doc = json.loads(dest.read_bytes())
    sections = doc["scorecard"]
    assert sections.pop("plausibility") == [
        {
            "check_id": "H4",
            "tolerance_ref": "document05.section16.H4",
            "passed": True,
            "counts_toward_claim": False,
            "target": "1/2",
            "result": "3/5",
            "source": json.loads(row.source.receipt),
        }
    ]
    assert '"target"' not in json.dumps(doc) and '"result"' not in json.dumps(doc)
    assert [r["check_id"] for r in sections["hold_out"]] == ["H1", "H2", "H3", "H5"]
    assert sections["hold_out"][-1] == {
        "check_id": "H5",
        "gap_reason": "H5_REVIEW_NOT_RECORDED",
    }
    with pytest.raises(TypeError, match="unexpected keyword argument 'h5'"):
        fidelity.fidelity_document(summary, h5=True)
    with pytest.raises(
        fidelity.FidelityError, match=r"^SCORECARD_REQUIRED_CHECK_MISSING$"
    ) as exc:
        fidelity.require_fidelity_acceptance(summary)
    assert str(exc.value.__cause__) == "FIT_REQUIRED_CHECK_MISSING"


def test_incomplete_specification_set_cannot_release_candidate(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",))
    partial = replace(
        frozen.specifications,
        files=tuple(f for f in frozen.specifications.files if f.name == "spec.yaml"),
    )
    calls = []
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        _run(
            root,
            replace(frozen, specifications=partial),
            lambda: calls.append("candidate") or fit.FitInputs(),
            tmp_path / "out.json",
        )
    assert not calls and list(tmp_path.iterdir()) == [root]


def test_callback_error_exposes_no_private_context(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())

    def candidate():
        raise ValueError("invented/private-cell")

    with pytest.raises(ValueError, match=r"^FIT_INPUT$") as caught:
        _run(root, frozen, candidate, tmp_path / "out.json")
    assert type(caught.value) is fit.CalibrationFitError
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert list(tmp_path.iterdir()) == [root]


def test_source_type_refuses_even_with_valid_bytes():
    class Substitute(PublicAnchor):
        pass

    item = evidence()
    with pytest.raises(fidelity.FidelityError, match=r"^H4_INPUT$"):
        fidelity.h4_comparison(replace(item, source=Substitute(**vars(item.source))))


def test_weather_pin_alone_changes_the_seal(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, (), weather_snapshot_sha256="a" * 64)

    def candidate():
        object.__setattr__(frozen.plan, "weather_snapshot_sha256", "b" * 64)
        return fit.FitInputs()

    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        _run(root, frozen, candidate, tmp_path / "out.json")
    assert list(tmp_path.iterdir()) == [root]


@pytest.mark.parametrize("fixed", [False, True])
def test_municipal_declaration_stays_a_gap_in_every_report(
    tmp_path, municipal_input, fixed
):
    root = tmp_path / "repo"
    _, head = history(root)
    declaration = declare_municipal_shares(*municipal_input, "2024")
    frozen = fidelity.prepare_fidelity(
        root, head, (), visitor_municipal_shares=declaration
    )
    entry = next(row for row in frozen.plan.roster if row.check_id == "F20")
    handed = (
        (fit.FixedEvidence("F20", (F(1),), (F(1),), declaration=entry),)
        if fixed
        else ()
    )
    output = tmp_path / "fit.json"
    summary = _run(
        root,
        frozen,
        lambda: fit.FitInputs(visitor_municipal_shares=declaration, fixed=handed),
        output,
    )
    assert [row for row in summary.gaps if row.check_id == "F20"] == [
        fit.FitGapRow("F20", "MISSING_INPUT")
    ]
    document = json.loads(output.read_bytes())
    scorecard = json.loads(output.with_suffix(".fidelity.json").read_bytes())
    assert scorecard["fit"] == document
    expected = {"check_id": "F20", "gap_reason": "MISSING_INPUT"}
    assert expected in document["gaps"]
    assert "F20" not in {row["check_id"] for row in document["checks"]}
    assert [
        row for row in scorecard["scorecard"]["calibration"] if row["check_id"] == "F20"
    ] == [expected]
    assert "F20: gap (MISSING_INPUT)" in output.with_suffix(".proof.txt").read_text()


@pytest.mark.parametrize("when", ["before", "during"])
def test_municipal_seal_refuses_change_with_valid_candidate(
    tmp_path, municipal_input, when
):
    root = tmp_path / "repo"
    _, head = history(root)
    declaration = declare_municipal_shares(*municipal_input, "2024")
    frozen = fidelity.prepare_fidelity(
        root, head, (), visitor_municipal_shares=declaration
    )
    calls = []

    def alter():
        object.__setattr__(declaration, "denominator", "late")

    def candidate():
        calls.append("candidate")
        if when == "during":
            alter()
        return fit.FitInputs(visitor_municipal_shares=declaration)

    if when == "before":
        alter()
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        _run(root, frozen, candidate, tmp_path / "out.json")
    assert calls == ([] if when == "before" else ["candidate"])
    assert list(tmp_path.iterdir()) == [root]


def test_written_scorecard_records_road_count_coverage_without_numbers(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())
    output = tmp_path / "fit.json"
    _run(root, frozen, fit.FitInputs, output)
    sections = json.loads(output.with_suffix(".fidelity.json").read_bytes())[
        "scorecard"
    ]
    assert "not_measured" in sections
    assert sections["not_measured"] == [
        {
            "check_id": "ROAD_COUNT",
            "gap_reason": "NO_PUBLIC_ROAD_COUNT_HELD",
            "counts_toward_claim": False,
        }
    ]
