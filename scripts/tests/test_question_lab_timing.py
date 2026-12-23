"""Invented timing traces exercise the native-evidence reader, not devices."""

from __future__ import annotations

import copy
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

# Match the offline eval tests under the runner's safe-path Python.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.question_lab import timing
from evals.question_lab.locks import compare_limits
from evals.question_lab.oracles import percentile
from evals.question_lab.timing import timing_report

ROOT = Path(__file__).resolve().parents[2]


def fixture() -> tuple[dict[str, Any], bytes]:
    budgets = json.loads((ROOT / "evals/question_lab/budgets.v1.json").read_text())
    budgets.update(
        ratification="ratified",
        native_stage="INVENTED-stage",
        native_phone="INVENTED-phone",
    )
    raw = json.dumps(budgets).encode()
    traces = []
    for device in ("stage", "phone"):
        for index in range(220):
            traces.append(
                {
                    "device": device,
                    "hardware": budgets["native_" + device],
                    "gpu": "INVENTED-native-gpu",
                    "browser": "INVENTED-browser-build",
                    "native": True,
                    "software_renderer": False,
                    "language": "en" if index % 2 else "ar",
                    "temperature": "warm",
                    "phase": "warmup" if index < 20 else "measured",
                    "request_id": f"INVENTED-request-{device}-{index}",
                    "pin": [index / 1000, index / 1000],
                    "data_ready": True,
                    "writer": "template",
                    "accounting_before_brief": True,
                    "layout_shift": 0.01,
                    "metrics_ms": {key: [10.0] for key in budgets["limits_ms"]},
                }
            )
    return {
        "budget_sha256": hashlib.sha256(raw).hexdigest(),
        "budget_locked_before_start": True,
        "traces": traces,
    }, raw


def test_timing_groups_keep_all_measured_samples_and_native_metadata() -> None:
    evidence, raw = fixture()
    report, problems = timing_report(evidence, raw)
    assert problems == []
    assert report["measured_requests"] == 400
    assert report["warmups"] == 40
    assert len(report["groups"]) == 4
    for group in report["groups"]:
        assert group["metrics"]["map"] == {
            "count": 100,
            "p50": 10.0,
            "p95": 10.0,
            "worst": 10.0,
        }


@pytest.mark.parametrize(
    "plant,diagnostic",
    [
        ("software", "timing:non_native"),
        ("device", "timing:device"),
        ("lock", "timing:prior_lock"),
        ("hash", "timing:budget_identity"),
        ("warmup_failure", "timing:accounting"),
        ("short", "timing:evidence_sample_count"),
        ("late_warmup", "timing:warmup_order"),
        ("shift", "timing:layout_shift"),
        ("bound", "timing:map_p95"),
        ("worst", "timing:map_worst"),
        ("missing", "timing:missing_chip"),
        ("duplicate", "timing:duplicate_request"),
    ],
)
def test_native_protocol_plants_fail_intended_guard(
    plant: str, diagnostic: str
) -> None:
    evidence, raw = fixture()
    evidence = copy.deepcopy(evidence)
    row = evidence["traces"][30]
    if plant == "software":
        row["software_renderer"] = True
    elif plant == "device":
        row["hardware"] = "INVENTED-other"
    elif plant == "lock":
        evidence["budget_locked_before_start"] = False
    elif plant == "hash":
        evidence["budget_sha256"] = "bc" * 32
    elif plant == "warmup_failure":
        evidence["traces"][0]["accounting_before_brief"] = False
    elif plant == "short":
        evidence["traces"].pop(30)
    elif plant == "late_warmup":
        row["phase"] = "warmup"
    elif plant == "shift":
        row["layout_shift"] = 0.11
    elif plant == "bound":
        for item in evidence["traces"]:
            item["metrics_ms"]["map"] = [500.0]
    elif plant == "worst":
        row["metrics_ms"]["map"] = [1001.0]
    elif plant == "missing":
        del row["metrics_ms"]["chip"]
    else:
        evidence["traces"].append(row)
    assert diagnostic in timing_report(evidence, raw)[1]


def test_unratified_budget_and_null_hardware_cannot_qualify() -> None:
    evidence, _ = fixture()
    raw = (ROOT / "evals/question_lab/budgets.v1.json").read_bytes()
    evidence["budget_sha256"] = hashlib.sha256(raw).hexdigest()
    for row in evidence["traces"]:
        row["hardware"] = None
    problems = timing_report(evidence, raw)[1]
    assert "timing:device" in problems
    assert "timing:ratification" in problems


@pytest.mark.parametrize("field", ["language", "phase", "temperature"])
def test_missing_trace_group_field_is_a_named_refusal(field: str) -> None:
    evidence, raw = fixture()
    del evidence["traces"][30][field]
    report, problems = timing_report(evidence, raw)
    assert ("timing:phase" if field == "phase" else "timing:group") in problems
    assert sum(group["requests"] for group in report["groups"]) == 399


@pytest.mark.parametrize("samples", [10.0, None, "INVENTED-invalid", {"sample": 10.0}])
def test_non_list_metric_samples_are_a_named_refusal(samples: Any) -> None:
    evidence, raw = fixture()
    evidence["traces"][30]["metrics_ms"]["map"] = samples
    assert "timing:invalid_samples" in timing_report(evidence, raw)[1]


def test_empty_measured_chip_list_is_invalid_before_pooling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, raw = fixture()
    evidence["traces"][30]["metrics_ms"]["chip"] = []
    calls = {"compare_limits": 0, "percentile": 0}
    real_compare = compare_limits
    real_percentile = percentile

    def compare_spy(*args: Any, **kwargs: Any) -> Any:
        calls["compare_limits"] += 1
        return real_compare(*args, **kwargs)

    def percentile_spy(*args: Any, **kwargs: Any) -> Any:
        calls["percentile"] += 1
        return real_percentile(*args, **kwargs)

    monkeypatch.setattr(timing, "compare_limits", compare_spy)
    monkeypatch.setattr(timing, "percentile", percentile_spy)
    assert timing_report(evidence, raw)[1] == ["timing:invalid_samples"]
    assert calls == {"compare_limits": 0, "percentile": 0}
    assert evidence["traces"][30]["metrics_ms"]["chip"] == []


def test_boolean_warmup_chip_is_invalid_before_pooling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, raw = fixture()
    evidence["traces"][0]["metrics_ms"]["chip"] = [True]
    calls = {"compare_limits": 0, "percentile": 0}
    real_compare = compare_limits
    real_percentile = percentile

    def compare_spy(*args: Any, **kwargs: Any) -> Any:
        calls["compare_limits"] += 1
        return real_compare(*args, **kwargs)

    def percentile_spy(*args: Any, **kwargs: Any) -> Any:
        calls["percentile"] += 1
        return real_percentile(*args, **kwargs)

    monkeypatch.setattr(timing, "compare_limits", compare_spy)
    monkeypatch.setattr(timing, "percentile", percentile_spy)
    assert timing_report(evidence, raw)[1] == ["timing:invalid_samples"]
    assert calls == {"compare_limits": 0, "percentile": 0}
    assert evidence["traces"][0]["metrics_ms"]["chip"] == [True]


@pytest.mark.parametrize("field", ["gpu", "browser"])
def test_missing_native_environment_field_is_a_named_refusal(field: str) -> None:
    evidence, raw = fixture()
    del evidence["traces"][30][field]
    assert "timing:environment" in timing_report(evidence, raw)[1]


def test_empty_measured_evidence_bundle_keeps_count_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, raw = fixture()
    evidence["traces"][30]["metrics_ms"]["evidence_bundle"] = []
    calls = {"compare_limits": 0, "percentile": 0}
    real_compare = compare_limits
    real_percentile = percentile

    def compare_spy(*args: Any, **kwargs: Any) -> Any:
        calls["compare_limits"] += 1
        return real_compare(*args, **kwargs)

    def percentile_spy(*args: Any, **kwargs: Any) -> Any:
        calls["percentile"] += 1
        return real_percentile(*args, **kwargs)

    monkeypatch.setattr(timing, "compare_limits", compare_spy)
    monkeypatch.setattr(timing, "percentile", percentile_spy)
    assert timing_report(evidence, raw)[1] == [
        "timing:evidence_sample_count",
        "timing:invalid_samples",
    ]
    assert calls == {"compare_limits": 0, "percentile": 0}
    assert evidence["traces"][30]["metrics_ms"]["evidence_bundle"] == []


@pytest.mark.parametrize("sample", [-(10**400), 10**400], ids=["negative", "positive"])
def test_out_of_range_warmup_chip_integer_is_invalid_before_pooling(
    sample: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence, raw = fixture()
    evidence["traces"][0]["metrics_ms"]["chip"] = [sample]
    calls = {"compare_limits": 0, "percentile": 0}
    real_compare = compare_limits
    real_percentile = percentile

    def compare_spy(*args: Any, **kwargs: Any) -> Any:
        calls["compare_limits"] += 1
        return real_compare(*args, **kwargs)

    def percentile_spy(*args: Any, **kwargs: Any) -> Any:
        calls["percentile"] += 1
        return real_percentile(*args, **kwargs)

    monkeypatch.setattr(timing, "compare_limits", compare_spy)
    monkeypatch.setattr(timing, "percentile", percentile_spy)
    try:
        outcome = timing_report(evidence, raw)[1]
    except Exception as error:
        outcome = [type(error).__name__]
    assert outcome == ["timing:invalid_samples"]
    assert calls == {"compare_limits": 0, "percentile": 0}
    assert evidence["traces"][0]["metrics_ms"]["chip"] == [sample]


@pytest.mark.parametrize(
    "fault,value",
    [
        ("bundle", []),
        ("scalar", 10.0),
        ("null", None),
        ("text", "10"),
        ("object", {"sample": 10.0}),
        ("container", []),
        ("missing", None),
    ],
    ids=["bundle", "scalar", "null", "text", "object", "container", "missing"],
)
def test_invalid_metric_withholds_statistics(fault: str, value: Any) -> None:
    evidence, raw = fixture()
    row = evidence["traces"][30]
    expected = ["timing:invalid_samples"]
    if fault == "bundle":
        row["metrics_ms"].update(evidence_bundle=value, map=[1001.0])
        expected.extend(["timing:evidence_sample_count", "timing:map_worst"])
    elif fault == "container":
        expected.extend(f"timing:missing_{key}" for key in row["metrics_ms"])
        expected.append("timing:evidence_sample_count")
        row["metrics_ms"] = value
    elif fault == "missing":
        del row["metrics_ms"]["chip"]
        expected.append("timing:missing_chip")
    else:
        row["metrics_ms"]["map"] = value

    with (
        patch.object(timing, "compare_limits", wraps=compare_limits) as compare,
        patch.object(timing, "percentile", wraps=percentile) as summarize,
    ):
        report, problems = timing_report(evidence, raw)
    assert problems == sorted(expected)
    assert report == {"measured_requests": 400, "warmups": 40, "groups": []}
    compare.assert_not_called()
    summarize.assert_not_called()


def test_malformed_warmup_container_withholds_statistics() -> None:
    evidence, raw = fixture()
    evidence["traces"][0]["metrics_ms"] = []
    report, problems = timing_report(evidence, raw)
    assert "timing:invalid_samples" in problems
    assert report == {"measured_requests": 400, "warmups": 40, "groups": []}


@pytest.mark.parametrize("over,breach", [(5, True), (4, False)])
def test_valid_lists_use_nearest_rank(over: int, breach: bool) -> None:
    evidence, raw = fixture()
    # The whole invalid list drops out, leaving 99 measured Arabic samples.
    evidence["traces"][30]["metrics_ms"]["chip"] = [3001, False]
    for row in evidence["traces"][32 : 32 + 2 * over : 2]:
        row["metrics_ms"]["chip"] = [2001]
    report, problems = timing_report(evidence, raw)
    expected = ["timing:invalid_samples"]
    if breach:
        expected.append("timing:chip_p95")
    assert problems == sorted(expected)
    assert report["groups"] == []


def test_strict_p95_counts_equality_after_bad_warmup() -> None:
    evidence, raw = fixture()
    evidence["traces"][0]["metrics_ms"]["chip"] = []
    for row in evidence["traces"]:
        row["metrics_ms"]["map"] = [500]
    assert timing_report(evidence, raw)[1] == [
        "timing:invalid_samples",
        "timing:map_p95",
    ]


def test_group_breach_survives_invalid_samples() -> None:
    evidence, raw = fixture()
    evidence["traces"][30]["metrics_ms"]["chip"] = []
    # Six exceedances in 100 Arabic requests, only six in 200 on stage.
    for row in evidence["traces"][20:32:2]:
        row["metrics_ms"]["brief"] = [6001]
    assert timing_report(evidence, raw)[1] == [
        "timing:brief_p95",
        "timing:invalid_samples",
    ]


def test_device_checks_measured_lists_even_without_a_group() -> None:
    evidence, raw = fixture()
    evidence["traces"][0]["metrics_ms"]["chip"] = [3001]
    row = evidence["traces"][30]
    del row["language"]
    row["metrics_ms"].update(map=[1001], brief=[])
    assert timing_report(evidence, raw)[1] == [
        "timing:group",
        "timing:invalid_samples",
        "timing:map_worst",
    ]


def test_threshold_counts_agree_with_percentile() -> None:
    rng = random.Random(721)
    evidence, raw = fixture()
    row = evidence["traces"][30]
    evidence["traces"] = [row]
    row["metrics_ms"]["brief"] = [8001, -1]
    for metric in ("map", "chip"):
        limits = json.loads(raw)["limits_ms"][metric]
        p95, worst = limits["p95"], limits["worst"]
        for size in range(1, 201):
            samples = rng.choices(
                [0, p95 - 1, p95, p95 + 1, worst, worst + 1],
                weights=[45, 48, 3, 2, 1, 1],
                k=size,
            )
            row["metrics_ms"][metric] = samples
            stats = percentile(samples)
            expected = set()
            if stats["p95"] > p95 or (metric == "map" and stats["p95"] == p95):
                expected.add(f"timing:{metric}_p95")
            if stats["worst"] > worst:
                expected.add(f"timing:{metric}_worst")
            report, problems = timing_report(evidence, raw)
            assert {p for p in problems if p.endswith(("_p95", "_worst"))} == expected
            assert "timing:invalid_samples" in problems
            assert report["groups"] == []
        row["metrics_ms"][metric] = [10]
