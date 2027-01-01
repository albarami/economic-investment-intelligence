"""S4-T14/15/16. Fresh CPU processes on generated and handed invented feeds."""

import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from employment_swap_fixture import tree_bytes
from import_boundary_judge import judge_tree

from eii_custodian.worldgen.reproduce import compare_builds

ROOT = repository_root(Path(__file__))
HERE = Path(__file__).resolve().parent
# Top-level modules and native driver/runtime names (without lib or .so).
ACCELERATORS = tuple(
    (
        "torch cupy cupyx cupy_backends cudf cuml rmm jax jaxlib tensorflow numba "
        "pyopencl opencl cuda pycuda cuda_python cuda_bindings nvidia pynvml nvml "
        "nvidia-ml nvcuda cudart cublas cublaslt cudnn cufft curand cusolver "
        "cusparse nvrtc nccl tensorrt triton hip amdhip64 rocm vulkan libcuda libcudart"
    ).split()
)
GENERATED = (
    "employment-drawn",
    "employment-not_drawn",
    "wages-generated",
    "residence-generated",
)
CASES = (*GENERATED, "employment-handed", "wages-handed", "residence-handed")
TABLES = {
    "employment": ("employment_spell.csv",),
    "wages": ("salary_file.csv", "salary_record.csv"),
    "residence": ("residence.csv",),
}
AFFINITY = hasattr(os, "sched_getaffinity") and hasattr(os, "sched_setaffinity")
CPUS = sorted(os.sched_getaffinity(0)) if AFFINITY else []
CPU_CASE = f"one-vs-{len(CPUS)}-cpus" if AFFINITY else "no-affinity-control"


def _inventory(case: str) -> set[str]:
    feed = case.partition("-")[0]
    names = (*TABLES[feed], "feed_manifest.json", "coverage.json")
    files = {
        "link/linked_job_month.csv",
        "link/linked_resident_month.csv",
        "link/linkage_report.json",
    }
    if case not in GENERATED:
        return (
            files
            | {"swap/adapter_manifest.json"}
            | {f"swap/bundle/{name}" for name in names}
        )
    # The writers retain the checked staging directory after sealing the feed.
    files.update(f"{folder}/{name}" for folder in ("scratch", "feed") for name in names)
    if feed == "employment":
        files.update(
            {
                "stock/december.json",
                "stock/december_stock.csv",
                "stock/december_salary_targets.csv",
            }
        )
    return files


@dataclass(frozen=True)
class Run:
    output: Path
    modules: list[str]
    libraries: list[str]
    calls: list[list[str]]


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    """Share observations across tests. Every (case, condition) has its own child."""
    paths = (
        ROOT,
        ROOT / "custodian/src",
        ROOT / "core/src",
        HERE / "fixtures",
        HERE.parent / "conformance",
        HERE.parent / "linkage",
    )

    @cache
    def run(case: str, condition: str) -> Run:
        work = tmp_path_factory.mktemp(case + "-" + condition)
        second = condition == "second"
        seed = "SYN-other" if condition == "changed" else "SYN-seed"
        env = {
            "PYTHONPATH": os.pathsep.join(map(str, paths)),
            "PYTHONHASHSEED": "2" if second else "1",
            "CUDA_VISIBLE_DEVICES": "0" if condition == "visible" else "",
            "TMPDIR": str(work),
        }
        cpus = CPUS if second else CPUS[:1]
        child = subprocess.run(
            [
                sys.executable,
                "-B",
                "-P",
                str(HERE / "cpu_feed.py"),
                case,
                str(work),
                seed,
                json.dumps(cpus),
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        assert child.returncode == 0, child.stderr
        report = json.loads(child.stdout)
        assert report.pop("cpus") == cpus
        output = work / "output"
        assert set(tree_bytes(output)) == _inventory(case)
        return Run(output, **report)

    return run


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case}-{CPU_CASE}")
def test_t1_two_processes_same_bytes(build, case, tmp_path):
    first = build(case, "first")
    second = build(case, "second")
    compare_builds(first.output, second.output, tmp_path / "hashes")


@pytest.mark.parametrize("case", GENERATED)
def test_t2_seed_changes_generated_tables(build, case):
    first = build(case, "first")
    changed = build(case, "changed")
    # A different seed label in a manifest alone would prove nothing.
    tables = [Path("feed") / name for name in TABLES[case.partition("-")[0]]]
    if case.startswith("employment-"):
        tables.append(Path("stock/december_stock.csv"))
    unchanged = [
        str(table)
        for table in tables
        if (first.output / table).read_bytes() == (changed.output / table).read_bytes()
    ]
    assert unchanged == []


def _runs(build):
    for case in CASES:
        conditions = ["first", "second", "visible"]
        if case in GENERATED:
            conditions.append("changed")
        for condition in conditions:
            yield case, condition, build(case, condition)


def test_t3_no_accelerator_loaded(build):
    for case, condition, run in _runs(build):
        assert "eii_custodian.conformance.feed" in run.modules
        roots = {name.partition(".")[0] for name in run.modules}
        roots.update(
            name.lower().removeprefix("lib").partition(".")[0] for name in run.libraries
        )
        found = roots.intersection(ACCELERATORS)
        assert not found, (case, condition, found)


def test_t4_no_accelerator_imports():
    for source in (ROOT / "custodian/src", ROOT / "core/src"):
        paths = sorted(source.rglob("*.py"))
        assert paths
        for path in paths:
            parts = path.relative_to(source).parts
            tree = ast.parse(path.read_bytes(), filename=str(path))
            hits = judge_tree(tree, parts[0], parts[:-1], ACCELERATORS)
            forbidden = [hit for hit in hits if hit.kind == "forbidden-import"]
            assert not forbidden, (path.relative_to(ROOT), forbidden)


def _accelerator_texts(source: str) -> list[int]:
    """Lines whose text names an accelerator: a probe by name needs no import."""
    tree = ast.parse(source)
    spoken = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in spoken:
            continue
        text = node.value.decode("latin-1") if type(node.value) is bytes else node.value
        if isinstance(text, str) and any(
            word in ACCELERATORS or word.startswith(("cuda", "nvidia"))
            for part in re.findall(r"[a-z0-9]+", text.lower())
            for word in (part, part.removeprefix("lib"))
        ):
            lines.append(node.lineno)
    return lines


def test_no_program_asks_for_an_accelerator_by_name():
    for source in (ROOT / "custodian/src", ROOT / "core/src"):
        paths = sorted(source.rglob("*.py"))
        assert paths
        for path in paths:
            found = _accelerator_texts(path.read_text(encoding="utf-8"))
            assert not found, (path.relative_to(ROOT), found)


@pytest.mark.parametrize(
    "line",
    [
        'util.find_spec("torch")',
        'import_module("cupy.cuda")',
        'os.environ["CUDA_VISIBLE_DEVICES"]',
        'Path("/dev/nvidia0").exists()',
        'ctypes.CDLL(f"libcuda.so.{version}")',
        'shutil.which(b"nvidia-smi")',
    ],
)
def test_a_probe_by_name_is_seen(line):
    assert _accelerator_texts(line) == [1]


@pytest.mark.parametrize(
    "shape", ["{}", "{}.device", "lib{}.so", "/usr/lib/LIB{}.so.1"]
)
def test_every_listed_name_is_seen_in_its_usual_spellings(shape):
    missed = [
        name
        for name in ACCELERATORS
        if _accelerator_texts(repr(shape.format(name)) + ".strip()") != [1]
    ]
    assert not missed


def test_a_docstring_and_a_like_word_are_no_probe():
    assert _accelerator_texts('"""No torch, no cuda."""\na = "relations"') == []


def test_t5_same_check_and_linkage(build):
    for case, condition, run in _runs(build):
        contract = case.partition("-")[0] + ".v1"
        checked, linked = "scratch", "feed"
        if case not in GENERATED:
            # Both stages of a hand-over see one private bundle, gone at the end.
            checked = linked = run.calls[0][2]
            assert re.fullmatch(r"swap/[^/]+/bundle", checked), (case, condition)
            assert not (run.output / checked).parent.exists(), (case, condition)
        assert run.calls == [
            ["check_feed", contract, checked],
            ["link", contract, linked],
        ], (case, condition)


def test_t6_device_visibility_preserves_bytes(build, tmp_path):
    for case in CASES:
        first = build(case, "first")
        visible = build(case, "visible")
        compare_builds(first.output, visible.output, tmp_path / case)
