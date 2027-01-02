"""Invented calibration sets through the real two-step sandbox, never a draw."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import pytest
import sandbox_support as support

import sandbox_launch as launch
import world_inputs as door

ROOT = Path(__file__).resolve().parents[2]
INSIDE = Path("scripts/sandbox_inside")
sys.path.insert(0, str(ROOT / INSIDE))
WORDS = Path("custodian/worldgen/calibration/worker_groups.csv")
ISIC = Path("custodian/worldgen/isic_rev4.toml")
PUBLIC = "/world-public"
PERIOD = "2018"
POPULATION = "fictional_workers"
pytestmark = pytest.mark.sandbox


def csv_bytes(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return out.getvalue().encode()


def dated_words(day: str = "2018-06-01") -> bytes:
    reader = csv.DictReader(io.StringIO((ROOT / WORDS).read_text()))
    assert reader.fieldnames is not None
    rows = [dict(row, reviewed_on=day) for row in reader]
    return csv_bytes(
        reader.fieldnames, [[r[c] for c in reader.fieldnames] for r in rows]
    )


@dataclass
class Case:
    fx: support.Fixture
    private: Path
    raw: dict[str, bytes]
    declaration: dict[str, object]
    seen: list[launch.SandboxResult] = field(default_factory=list)
    before: Callable[[launch.Layout], None] = lambda _layout: None

    def publish(self) -> None:
        entries = self.declaration["further_tables"]
        assert isinstance(entries, list)
        for entry in entries:
            assert isinstance(entry, dict)
            role = entry["role"]
            if role in self.raw:
                entry["sha256"] = hashlib.sha256(self.raw[role]).hexdigest()
                (self.private / entry["file"]).write_bytes(self.raw[role])
        for role in ("companies", "workforce"):
            (self.private / (role + ".csv")).write_bytes(self.raw[role])
        (self.private / "declared_format.json").write_text(json.dumps(self.declaration))

    def command(self, name: str, before: str = "", after: str = "") -> list[str]:
        script = self.fx.root / INSIDE / (name + ".py")
        if not before and not after:
            return launch.python_command(str(script))
        program = (
            "import sys, os\nfrom pathlib import Path\n"
            f"sys.path.insert(0, {str(script.parent)!r})\n"
            f"import {name} as step\n" + before + "\nstep.main()\n" + after
        )
        return launch.python_command("-c", program)

    def run(
        self, *, one: str = "", two: str = "", after: str = ""
    ) -> door.WorldStepsResult:
        """Run both steps; `one` and `two` go before a step, `after` behind each."""
        real = launch.run_in_sandbox
        self.seen.clear()
        chosen = self.fx.layout("build-world")
        held = os.open(chosen.vault, os.O_RDONLY | os.O_DIRECTORY)
        try:
            chosen = replace(chosen, vault_identity=launch.folder_identity(held))
        finally:
            os.close(held)

        def observe(
            name: str,
            layout: launch.Layout,
            command: Sequence[str],
            *,
            timeout: float,
            world_members: Mapping[str, int],
            world_channels: Mapping[str, int],
        ) -> launch.SandboxResult:
            self.before(layout)
            result = real(
                name,
                layout,
                command,
                timeout=timeout,
                world_members=world_members,
                world_channels=world_channels,
            )
            self.seen.append(result)
            return result

        # The door keeps the write folder of the first step in the temporary place.
        # Away from `/tmp`, no mount point of it stands in the scratch of a step.
        place = self.fx.base / "temporary"
        place.mkdir(exist_ok=True)
        try:
            with (
                patch.object(tempfile, "tempdir", str(place)),
                patch.object(launch, "ROOT", self.fx.root),
                patch.object(launch, "run_in_sandbox", observe),
            ):
                return door.run_world_steps(
                    "build-world",
                    {door.SETTING: str(self.private)},
                    chosen,
                    self.command("world_declare", one, after),
                    self.command("world_confirm", two, after),
                    30,
                )
        finally:
            # Check the original observations, before the door can discard them.
            assert all(r.stdout == "" and r.stderr == "" for r in self.seen), (
                "step leaked output"
            )
            assert list(self.fx.layout("build-world").vault.iterdir()) == [], (
                "step wrote a file"
            )


@contextmanager
def invented_case(*, gender: bool = True) -> Iterator[Case]:
    # No system temporary directory or real input/cache is used by this module.
    temporary = ROOT / ".overnight/tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=temporary) as tmp:
        fx = support.make_fixture(tmp)
        for folder in ("core/src", "custodian/src"):
            shutil.copytree(
                ROOT / folder,
                fx.root / folder,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        for name in ("world_declare.py", "world_confirm.py"):
            shutil.copyfile(ROOT / INSIDE / name, fx.root / INSIDE / name)
        for relative in (WORDS, ISIC):
            (fx.root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, fx.root / relative)
        (fx.root / WORDS).write_bytes(dated_words())
        private = fx.base / "invented-private"
        private.mkdir()
        raw = {
            "companies": csv_bytes(
                ("activity", "area", "size_band", "companies"),
                (("A", "national", "s01_09", "1"),),
            ),
            "workforce": csv_bytes(
                (
                    "occupation_group",
                    "activity",
                    "size_band",
                    "employees",
                    "salary_level_qar",
                ),
                (("1", "A", "s01_09", "100", "7"),),
            ),
            "nationality_mix": csv_bytes(
                ("activity", "group", "count"),
                (("A", "qatari", "40"), ("A", "india", "60")),
            ),
            "salary_spread": csv_bytes(("amount",), (("7",),)),
        }
        shapes = {
            "nationality_mix": (
                ("activity", "activity"),
                ("group", "category"),
                ("count", "whole"),
            ),
            "salary_spread": (("amount", "amount"),),
        }
        if gender:
            raw["gender_mix"] = csv_bytes(
                ("category", "count"), (("fictional_gender", "100"),)
            )
            shapes["gender_mix"] = (("category", "category"), ("count", "whole"))
        entries = [
            dict(
                role=role,
                file="fictional_" + role + ".csv",
                columns=[dict(name=n, kind=k) for n, k in shape],
                period=PERIOD,
                population=POPULATION,
            )
            for role, shape in shapes.items()
        ]
        declaration: dict[str, object] = dict(
            min_companies=1,
            min_employees=1,
            salary_rounding_unit="7",
            further_tables=entries,
        )
        case = Case(fx, private, raw, declaration)
        case.publish()
        yield case


def test_declare_entry_point() -> None:
    module = support.load_module("world_declare", ROOT / INSIDE / "world_declare.py")
    with (
        patch.object(module, "__name__", "world_declare"),
        patch("world_channel.declaration", return_value=b"[]"),
        patch("world_channel.answer") as answer,
    ):
        module.main()
    answer.assert_called_once_with(b'{"code":"declared_format_shape"}')


def test_confirm_entry_point() -> None:
    module = support.load_module("world_confirm", ROOT / INSIDE / "world_confirm.py")
    with (
        patch("world_channel.handed_digest", side_effect=ValueError("digest")),
        patch("world_channel.answer") as answer,
    ):
        module.main()
    answer.assert_called_once_with(b"digest")


class NearlyText(str):
    """Equal to a closed code and still not a plain text."""


@pytest.mark.parametrize(
    "words",
    (
        (["digest"],),
        (NearlyText("digest"),),
        ("digest", "invented word"),
        ("invented word",),
        (),
    ),
    ids=("list", "other_text", "two_words", "unknown_word", "no_word"),
)
@pytest.mark.parametrize(
    ("name", "step", "answer"),
    (
        ("world_declare", "declaration_answer", b'{"code":"declared_format_shape"}'),
        ("world_confirm", "confirm", b"step_failed"),
    ),
    ids=("declare", "confirm"),
)
def test_only_one_plain_closed_word_of_an_error_is_answered(
    name: str, step: str, answer: bytes, words: tuple[object, ...]
) -> None:
    module = support.load_module(name, ROOT / INSIDE / f"{name}.py")
    assert "digest" in module.CLOSED_CODES
    error = module.CalibrationError("digest")
    error.args = words
    with (
        patch.object(module, step, side_effect=error),
        patch("world_channel.answer") as sent,
    ):
        module.main()
    sent.assert_called_once_with(answer)


@pytest.mark.parametrize("step", [1, 2])
def test_a_step_is_not_started_on_an_exchanged_folder(step: int) -> None:
    """Another folder stands at the path right before the sandbox opens it."""
    with invented_case() as case:
        asked: list[Path] = []
        refused: list[tuple[str, str, list[Path]]] = []
        opens = launch.open_sources

        def opening(*args: Any, **kwargs: Any) -> dict[Path, int]:
            """The launcher's own answer, and what the other folder holds then."""
            try:
                return opens(*args, **kwargs)
            except launch.SandboxError as error:
                there = list(asked[-1].iterdir())
                refused.append((error.cause, str(error), there))
                raise

        def exchange(layout: launch.Layout) -> None:
            asked.append(layout.vault)
            if len(asked) == step:
                layout.vault.rename(layout.vault.with_name("true"))
                layout.vault.mkdir(mode=0o700)

        case.before = exchange
        ended: launch.SandboxError | None = None
        with patch.object(launch, "open_sources", opening):
            try:
                case.run()
            except launch.SandboxError as error:
                ended = error
        word = "the vault is not the folder that the caller holds"
        assert refused == [("sandbox_enforcement_failed", word, [])]
        assert ended is not None and ended.cause == "sandbox_enforcement_failed"
        assert len(asked) == step
        assert len(case.seen) == step - 1, "the sandbox was started"


def test_good_set() -> None:
    with invented_case() as case:
        assert case.run() == door.WorldStepsResult("passed", True)


def test_undated_words() -> None:
    with invented_case() as case:
        (case.fx.root / WORDS).write_bytes(dated_words(""))
        assert case.run().code == "unmapped_category"


def test_the_signed_words_of_the_repository_pass() -> None:
    with invented_case() as case:
        shutil.copyfile(ROOT / WORDS, case.fx.root / WORDS)
        assert case.run().code == "passed"


@pytest.mark.parametrize("gender", (False, True))
def test_gender_not_drawn(gender: bool) -> None:
    with invented_case(gender=gender) as case:
        if gender:
            (case.private / "fictional_gender_mix.csv").unlink()
        assert case.run() == door.WorldStepsResult("passed", False)


MIX_FAULTS = (
    ("total", "unmapped_category"),
    ("subtotal", "unmapped_category"),
    ("rest", "unmapped_category"),
    ("unknown", "unmapped_category"),
    ("overlap", "unmapped_category"),
    ("no_qatari", "unmapped_category"),
    ("two_qatari", "unmapped_category"),
    ("below", "FIT_OUT_OF_TOLERANCE"),
    ("above", "FIT_OUT_OF_TOLERANCE"),
    ("duplicate", "one_row_per_cell"),
    ("dimension", "unmapped_category"),
    ("row_period", "mismatched_period"),
)


def mix_fault(case: Case, fault: str) -> None:
    rows = [["A", "qatari", "40"], ["A", "india", "60"]]
    columns = ["activity", "group", "count"]
    entries = case.declaration["further_tables"]
    assert isinstance(entries, list)
    mix = entries[0]
    if fault in {"total", "subtotal", "rest", "unknown"}:
        rows[1][1] = {
            "total": "total",
            "subtotal": "subtotal",
            "rest": "other",
            "unknown": "sentinel_unknown",
        }[fault]
    elif fault == "overlap":
        rows = [["A", "qatari", "40"], ["A", "india", "30"], ["A", "indian", "30"]]
    elif fault == "no_qatari":
        rows[0][1] = "egypt"
    elif fault == "two_qatari":
        reader = csv.DictReader(io.StringIO(dated_words().decode()))
        assert reader.fieldnames is not None
        words = [dict(r, qatari="yes") if r["code"] == "india" else r for r in reader]
        (case.fx.root / WORDS).write_bytes(
            csv_bytes(
                reader.fieldnames, [[r[k] for k in reader.fieldnames] for r in words]
            )
        )
    elif fault in {"below", "above"}:
        rows[1][2] = "57" if fault == "below" else "63"
    elif fault == "duplicate":
        rows = [["A", "qatari", "40"], ["A", "india", "30"], ["A", "india", "30"]]
    else:
        name, kind, value = (
            ("size", "size", "whole")
            if fault == "dimension"
            else ("year", "period", "2017")
        )
        columns.append(name)
        mix["columns"].append(dict(name=name, kind=kind))
        rows = [[*row, value] for row in rows]
    case.raw["nationality_mix"] = csv_bytes(columns, rows)
    case.publish()


@pytest.mark.parametrize("fault,code", MIX_FAULTS)
def test_mix_refusals(fault: str, code: str) -> None:
    with invented_case() as case:
        mix_fault(case, fault)
        assert case.run().code == code


@pytest.mark.parametrize("count", ("58", "62"))
def test_exact_tolerance(count: str) -> None:
    with invented_case() as case:
        case.raw["nationality_mix"] = csv_bytes(
            ("activity", "group", "count"),
            (("A", "qatari", "40"), ("A", "india", count)),
        )
        case.publish()
        assert case.run().code == "passed"


@pytest.mark.parametrize("field", ("period", "population"))
def test_missing_metadata(field: str) -> None:
    with invented_case() as case:
        entries = case.declaration["further_tables"]
        assert isinstance(entries, list)
        del entries[0][field]
        case.publish()
        assert case.run().code == "missing_metadata"


@pytest.mark.parametrize(
    "raw,code",
    (
        (b"[]", "declared_format_shape"),
        (b"{}", "declared_format_shape"),
        (b"{", "declared_format_shape"),
    ),
)
def test_first_shape(raw: bytes, code: str) -> None:
    with invented_case() as case:
        (case.private / "declared_format.json").write_bytes(raw)
        assert case.run().code == code
        assert len(case.seen) == 1


def test_missing_digest() -> None:
    with invented_case() as case:
        raw = json.loads((case.private / "declared_format.json").read_bytes())
        del raw["further_tables"][0]["sha256"]
        (case.private / "declared_format.json").write_text(json.dumps(raw))
        assert case.run().code == "missing_sha256"
        assert len(case.seen) == 1


def test_member_digest() -> None:
    with invented_case() as case:
        (case.private / "fictional_nationality_mix.csv").write_bytes(
            case.raw["nationality_mix"] + b"\n"
        )
        assert case.run().code == "digest"


def test_declaration_digest() -> None:
    with invented_case() as case:
        before = (
            'import world_channel\nworld_channel.handed_digest = lambda: "0" * 64\n'
        )
        assert case.run(two=before).code == "digest"


def test_first_cannot_open_a_table() -> None:
    with invented_case() as case:
        before = """
assert sorted(os.listdir("/calibration")) == ["declared_format.json"]
assert not Path("/world-public").exists()
try:
    Path("/calibration/companies.csv").read_bytes()
except FileNotFoundError:
    pass
else:
    raise AssertionError("unmounted member opened")
def audit(event, args):
    if event == "open" and str(args[0]).startswith("/calibration/") and str(args[0]) != "/calibration/declared_format.json":
        raise RuntimeError("forbidden open")
sys.addaudithook(audit)
"""
        assert case.run(one=before).code == "passed"


@pytest.mark.parametrize("fault", ("missing", "extra"))
def test_observed_grant_before_table_open(fault: str) -> None:
    with invented_case() as case:
        before = f"""
real_list = Path.iterdir
def listing(path):
    values = list(real_list(path))
    if str(path) == "/calibration":
        if {fault!r} == "missing":
            return iter(p for p in values if p.name != "companies.csv")
        return iter([*values, path / "extra.csv"])
    return iter(values)
Path.iterdir = listing
def audit(event, args):
    if event == "open" and str(args[0]).startswith("/calibration/") and not str(args[0]).endswith("declared_format.json"):
        raise RuntimeError("table opened before grant")
sys.addaudithook(audit)
"""
        assert case.run(two=before).code == "sandbox_refused"


def test_public_files_are_read_only_and_private_shadow_hidden() -> None:
    with invented_case() as case:
        (case.private / "worker_groups.csv").write_bytes(b"SENTINEL_PRIVATE_WORDS")
        (case.private / "isic_rev4.toml").write_bytes(b"SENTINEL_PRIVATE_CLASS")
        before = """
import errno
assert sorted(os.listdir("/world-public")) == ["isic_rev4.toml", "worker_groups.csv"]
for name in ("worker_groups.csv", "isic_rev4.toml"):
    try:
        Path("/world-public", name).write_bytes(b"no")
    except OSError as error:
        assert error.errno == errno.EROFS
    else:
        raise AssertionError("public mount writable")
    assert not Path("/calibration", name).exists()
"""
        assert case.run(two=before).code == "passed"


@pytest.mark.parametrize("kind", ("unknown_code", "other_class"))
def test_unknown_failure_is_silent(kind: str) -> None:
    with invented_case() as case:
        before = f"""
from eii_custodian.worldgen.calibration.values import CalibrationError
def fail(*args, **kwargs):
    raise {"CalibrationError" if kind == "unknown_code" else "RuntimeError"}("SENTINEL_PRIVATE_CATEGORY fictional_nationality_mix.csv 9876543")
step.confirm_groups = fail
"""
        assert case.run(two=before).code == "step_failed"


def test_second_codes_not_admitted_for_first() -> None:
    with pytest.raises(door.WorldAnswerError, match=door.ANSWER_REFUSED):
        door._parse_step_one(b'{"code":"unmapped_category"}')


GRID = """
import hashlib, json
from eii_custodian.worldgen.population_weights import PopulationParameters, read_weights
grids = Path({cache!r})
found = read_weights(grids, PopulationParameters("worldpop_qat_agesex", "0" * 64))
assert [str(row.weight) for row in found.rows] == ["14"]
assert sorted(os.listdir("/")) == {root!r}
for closed in {closed!r}:
    try:
        os.listdir(closed) if closed.endswith("/") else open(closed).close()
    except OSError:
        continue
    raise AssertionError("a path outside the closed places opened")
"""
ROOT_PLACES = [
    "calibration",
    "dev",
    "home",
    "lib64",
    "scenario",
    "tmp",
    "usr",
    "world-public",
]


def write_grid(cache: Path) -> None:
    folder = cache / "grids"
    folder.mkdir()
    body = json.dumps(
        {
            "source_id": "worldpop_qat_agesex",
            "period": "2025",
            "columns": ["grid_key", "lon", "lat", "weight"],
            "rows": [["wa_0_0", "1", "2", "14"]],
        }
    ).encode()
    (folder / "invented.json").write_bytes(body)
    collapsed = {
        "file": "invented.json",
        "sha256": hashlib.sha256(body).hexdigest(),
        "source_id": "worldpop_qat_agesex",
        "period": "2025",
    }
    (folder / "manifest.json").write_text(json.dumps({"collapsed": collapsed}))


def test_grid_is_read_from_the_cache_and_no_other_place_opens() -> None:
    with invented_case() as case:
        cache = case.fx.layout("build-world").cache
        write_grid(cache)
        outside = case.fx.base / "outside.txt"
        outside.write_text("invented")
        closed = [
            str(case.private) + "/",
            str(outside),
            str(case.fx.root / WORDS),
            str(case.fx.root / "data") + "/releases/",
            "/etc/passwd",
            "/proc/1/environ",
        ]
        before = GRID.format(cache=str(cache), root=ROOT_PLACES, closed=closed)
        assert case.run(two=before).code == "passed"


def test_scratch_stays_empty() -> None:
    with invented_case() as case:
        after = 'assert os.listdir("/tmp") == [], "the step wrote a scratch file"\n'
        assert case.run(after=after).code == "passed"
        assert len(case.seen) == 2


@pytest.mark.parametrize("fault", ("missing", "extra", "extra_real_file"))
def test_observed_public_places(fault: str) -> None:
    with invented_case() as case:
        # The third fault names a file that exists: only the closed list refuses it.
        change = {
            "missing": "[item for item in values if item.name != 'worker_groups.csv']",
            "extra": "[*values, path / 'third.csv']",
            "extra_real_file": "[*values, Path('/calibration/companies.csv')]",
        }[fault]
        before = f"""
real_list = Path.iterdir
def listing(path):
    values = list(real_list(path))
    return iter({change} if str(path) == "/world-public" else values)
Path.iterdir = listing
"""
        assert case.run(two=before).code == "sandbox_refused"


def test_mix_must_be_declared() -> None:
    with invented_case() as case:
        entries = case.declaration["further_tables"]
        assert isinstance(entries, list)
        del entries[0], case.raw["nationality_mix"]
        case.publish()
        assert case.run().code == "missing_further_entry"
