"""SYN-08: pure, internal comparison of supplied figures, not a world build.

Figures remain bound to their listed run and parent manifest. No figure is
computed here: only exact, same-unit differences of handed-in figures. This
module opens no file, starts no run and makes no release or quality judgement.
One round per value does not show how far a figure moves with the seed alone, so
the report says that this spread is not known and calls no difference an effect.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from eii_custodian.worldgen.calibration.manifest import Manifest
from eii_custodian.worldgen.calibration.sweep import SweepError, SweepRun, sweep_runs
from eii_custodian.worldgen.employment.inputs import WorldRefusal

FIGURES = (
    ("covered_share", "share"),
    ("resident_median_band", "band"),
    ("worker_median_band", "band"),
    ("suppressed_unit_share", "share"),
    ("lunch_evening_ratio", "ratio"),
    ("visitor_share", "share"),
    ("event_peak_national_day", "people"),
    ("event_peak_match_day", "people"),
    ("weekday_vehicle_trips", "vehicle_trips"),
)
REFUSALS = frozenset(
    {
        "REPORT_SHAPE",
        "REPORT_FIGURES",
        "REPORT_VALUE",
        "REPORT_PARENT",
        "REPORT_RUN",
        "REPORT_DUPLICATE",
        "REPORT_MISSING",
        "REPORT_DEFAULT",
        "REPORT_BANDS",
    }
)


class SweepReportError(WorldRefusal):
    """A closed code only, with no refused value or exception cause."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "REPORT_SHAPE"
        )


@dataclass(frozen=True, slots=True)
class Band:
    """An ordinal place and its report-wide label; places are not distances."""

    place: int
    label: str

    def __post_init__(self) -> None:
        if (
            type(self.place) is not int
            or self.place < 0
            or type(self.label) is not str
            or not self.label.strip()
        ):
            raise SweepReportError("REPORT_VALUE")


@dataclass(frozen=True, slots=True)
class Missing:
    """An individual figure's absence, never a numeric zero."""

    reason: Literal["withheld", "incomplete", "not_comparable"]

    def __post_init__(self) -> None:
        if type(self.reason) is not str or self.reason not in (
            "withheld",
            "incomplete",
            "not_comparable",
        ):
            raise SweepReportError("REPORT_VALUE")


type Figure = Fraction | int | Band | Missing
type Figures = tuple[tuple[str, Figure], ...]
type Difference = Fraction | int | Literal["same", "higher", "lower"] | None


def _valid_figure(unit: str, value: Figure) -> bool:
    if type(value) is Missing:
        return True
    if unit == "band":
        return type(value) is Band
    if unit == "people":
        return type(value) is int and value >= 0
    if type(value) is not Fraction or value < 0:
        return False
    return unit != "share" or value <= 1


def _check_run(run: SweepRun) -> None:
    if (
        type(run) is not SweepRun
        or type(run.key) is not str
        or type(run.place) is not int
        or type(run.is_default) is not bool
        or type(run.sha256) is not str
        or type(run.value) not in (str, int, bool, Decimal)
        or (isinstance(run.value, Decimal) and not run.value.is_finite())
    ):
        raise SweepReportError("REPORT_SHAPE")


@dataclass(frozen=True, slots=True)
class RunResult:
    """One listed run: all ordered figures, or one whole-run absence reason."""

    run: SweepRun
    figures: Figures | None = None
    reason: Literal["refused", "not_made"] | None = None

    def __post_init__(self) -> None:
        _check_run(self.run)
        if (self.figures is None) == (self.reason is None):
            raise SweepReportError("REPORT_SHAPE")
        if self.figures is None:
            if type(self.reason) is not str or self.reason not in (
                "refused",
                "not_made",
            ):
                raise SweepReportError("REPORT_SHAPE")
            return
        if type(self.figures) is not tuple or len(self.figures) != len(FIGURES):
            raise SweepReportError("REPORT_FIGURES")
        for pair, (name, unit) in zip(self.figures, FIGURES, strict=True):
            if (
                type(pair) is not tuple
                or len(pair) != len((name, unit))
                or type(pair[0]) is not str
                or pair[0] != name
            ):
                raise SweepReportError("REPORT_FIGURES")
            if not _valid_figure(unit, pair[1]):
                raise SweepReportError("REPORT_VALUE")


@dataclass(frozen=True, slots=True)
class MissingSide:
    side: Literal["run", "default"]
    reason: str


@dataclass(frozen=True, slots=True)
class Comparison:
    key: str
    value: str | int | bool | Decimal
    default_value: str | int | bool | Decimal
    figure: str
    unit: str
    run_figure: Figure | None
    default_figure: Figure | None
    difference: Difference
    missing: tuple[MissingSide, ...] = ()


@dataclass(frozen=True, slots=True)
class SettingMovement:
    key: str
    text: Literal["figure moved", "no figure moved", "not known", "not compared"]


@dataclass(frozen=True, slots=True)
class RunCounts:
    listed: int
    figures: int
    refused: int
    not_made: int


@dataclass(frozen=True, slots=True)
class SweepReport:
    sha256: str
    runs: tuple[RunResult, ...]
    pinned: tuple[str, ...]
    lines: tuple[Comparison, ...]
    settings: tuple[SettingMovement, ...]
    counts: RunCounts
    complete: bool
    visibility: Literal["internal only"] = field(default="internal only", init=False)
    seed_spread: Literal["not known"] = field(default="not known", init=False)


def _ordered_results(
    manifest: Manifest, results: Sequence[RunResult], runs: tuple[SweepRun, ...]
) -> tuple[RunResult, ...]:
    indexed: dict[tuple[str, int], RunResult] = {}
    expected = {(run.key, run.place): run for run in runs}
    for result in results:
        if type(result) is not RunResult:
            raise SweepReportError("REPORT_SHAPE")
        run = result.run
        if run.sha256 != manifest.sha256:
            raise SweepReportError("REPORT_PARENT")
        key = (run.key, run.place)
        listed = expected.get(key)
        if listed is None or type(run.value) is not type(listed.value) or run != listed:
            raise SweepReportError("REPORT_RUN")
        if key in indexed:
            raise SweepReportError("REPORT_DUPLICATE")
        indexed[key] = result
    if len(indexed) != len(runs):
        raise SweepReportError("REPORT_MISSING")
    return tuple(indexed[(run.key, run.place)] for run in runs)


def _defaults(rows: tuple[RunResult, ...]) -> dict[str, RunResult]:
    defaults = {row.run.key: row for row in rows if row.run.is_default}
    first = next(iter(defaults.values()), None)
    if first is not None and any(
        row.figures != first.figures or row.reason != first.reason
        for row in defaults.values()
    ):
        raise SweepReportError("REPORT_DEFAULT")
    return defaults


def _check_bands(rows: tuple[RunResult, ...]) -> None:
    labels: dict[int, str] = {}
    places: dict[str, int] = {}
    for row in rows:
        for _, value in row.figures or ():
            if type(value) is Band:
                if (
                    labels.get(value.place, value.label) != value.label
                    or places.get(value.label, value.place) != value.place
                ):
                    raise SweepReportError("REPORT_BANDS")
                labels[value.place] = value.label
                places[value.label] = value.place


def _side(
    row: RunResult, index: int, side: Literal["run", "default"]
) -> tuple[Figure | None, tuple[MissingSide, ...]]:
    if row.figures is None:
        return None, (MissingSide(side, str(row.reason)),)
    value = row.figures[index][1]
    if type(value) is Missing:
        return value, (MissingSide(side, value.reason),)
    return value, ()


def _difference(left: Figure | None, right: Figure | None) -> Difference:
    """Run minus default in one unit; an ordinal comparison has no distance."""
    if isinstance(left, Band) and isinstance(right, Band):
        if left.place == right.place:
            return "same"
        return "higher" if left.place > right.place else "lower"
    if isinstance(left, (Fraction, int)) and isinstance(right, (Fraction, int)):
        return left - right
    return None


def _comparisons(row: RunResult, default: RunResult) -> tuple[Comparison, ...]:
    lines = []
    for index, (name, unit) in enumerate(FIGURES):
        left, left_missing = _side(row, index, "run")
        right, right_missing = _side(default, index, "default")
        missing = left_missing + right_missing
        lines.append(
            Comparison(
                row.run.key,
                row.run.value,
                default.run.value,
                name,
                unit,
                left,
                right,
                None if missing else _difference(left, right),
                missing,
            )
        )
    return tuple(lines)


def _movement(key: str, lines: tuple[Comparison, ...]) -> SettingMovement:
    own = tuple(line for line in lines if line.key == key)
    if not own:
        return SettingMovement(key, "not compared")
    if any(line.difference is None for line in own):
        return SettingMovement(key, "not known")
    if any(line.difference not in (0, "same") for line in own):
        return SettingMovement(key, "figure moved")
    return SettingMovement(key, "no figure moved")


def sweep_report(manifest: Manifest, results: Sequence[RunResult]) -> SweepReport:
    """Compare every non-default run with its own setting's agreed default."""
    if type(manifest) is not Manifest or type(results) not in (tuple, list):
        raise SweepReportError("REPORT_SHAPE")
    listed = None
    try:
        listed = sweep_runs(manifest)
    except SweepError:
        pass
    if listed is None:
        raise SweepReportError("REPORT_SHAPE")
    runs, pinned = listed
    rows = _ordered_results(manifest, results, runs)
    defaults = _defaults(rows)
    _check_bands(rows)
    lines = tuple(
        line
        for row in rows
        if not row.run.is_default
        for line in _comparisons(row, defaults[row.run.key])
    )
    counts = RunCounts(
        len(runs),
        sum(row.figures is not None for row in rows),
        sum(row.reason == "refused" for row in rows),
        sum(row.reason == "not_made" for row in rows),
    )
    return SweepReport(
        manifest.sha256,
        rows,
        pinned,
        lines,
        tuple(_movement(key, lines) for key in defaults),
        counts,
        counts.not_made == 0,
    )
