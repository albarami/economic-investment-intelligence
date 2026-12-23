"""Deterministic native-trace grading, independently fixture-tested.

No traces are manufactured by the runner. Actual native capture and its prior
budget/identity proof remain external prerequisites. This reader cannot approve
hardware, an owner decision, or a held-out boundary from a JSON assertion.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

from evals.question_lab.locks import compare_limits, digest
from evals.question_lab.oracles import percentile

_Series = dict[str, list[float]]


def _samples_for(entries: list[_Series], metric: str) -> list[float]:
    return [value for entry in entries for value in entry.get(metric, [])]


def _limit_breaches(entries: list[_Series], limits_ms: Mapping[str, Any]) -> list[str]:
    """Count exceedances in valid measured lists without producing statistics."""
    problems = []
    for metric, limit in limits_ms.items():
        samples = _samples_for(entries, metric)
        rank = math.ceil(len(samples) * 0.95)
        bound = limit["p95"]
        strict = limit.get("p95_strict", False)
        over = sum(value >= bound if strict else value > bound for value in samples)
        if over > len(samples) - rank:
            problems.append(f"timing:{metric}_p95")
        if "worst" in limit and any(value > limit["worst"] for value in samples):
            problems.append(f"timing:{metric}_worst")
    return problems


def timing_report(
    evidence: Mapping[str, Any], raw_budget: bytes
) -> tuple[dict[str, Any], list[str]]:
    budgets = json.loads(raw_budget)
    problems = []
    if budgets.get("ratification") != "ratified":
        problems.append("timing:ratification")
    if evidence.get("budget_sha256") != digest(raw_budget):
        problems.append("timing:budget_identity")
    if evidence.get("budget_locked_before_start") is not True:
        problems.append("timing:prior_lock")
    devices: dict[str, list[_Series]] = defaultdict(list)
    groups: dict[tuple[str, str, str], list[_Series]] = defaultdict(list)
    warmups: Counter[str] = Counter()
    evidence_samples: Counter[str] = Counter()
    seen = set()
    measured = 0
    row_samples_invalid = False
    for row in evidence.get("traces", []):
        device = row.get("device")
        declared = budgets.get("native_" + str(device))
        if (
            device not in {"stage", "phone"}
            or not isinstance(declared, str)
            or not declared
            or row.get("hardware") != declared
        ):
            problems.append("timing:device")
        if row.get("native") is not True or row.get("software_renderer") is not False:
            problems.append("timing:non_native")
        if not row.get("gpu") or not row.get("browser"):
            problems.append("timing:environment")
        if (
            row.get("data_ready") is not True
            or row.get("writer") != "template"
            or row.get("accounting_before_brief") is not True
        ):
            problems.append("timing:accounting")
        if row.get("request_id") in seen:
            problems.append("timing:duplicate_request")
        seen.add(row.get("request_id"))
        shift = row.get("layout_shift")
        if (
            type(shift) not in (float, int)
            or not math.isfinite(shift)
            or shift < 0
            or shift > budgets["layout_shift_max"]
        ):
            problems.append("timing:layout_shift")
        phase, language, temperature = (
            row.get("phase"),
            row.get("language"),
            row.get("temperature"),
        )
        valid_group = language in {"en", "ar"} and temperature in {"cold", "warm"}
        if not valid_group:
            problems.append("timing:group")
        valid: _Series = {}
        metrics = row.get("metrics_ms")
        if not isinstance(metrics, dict):
            row_samples_invalid = True
            metrics = {}
        for metric in budgets["limits_ms"]:
            if metric not in metrics:
                problems.append(f"timing:missing_{metric}")
                if phase == "measured":
                    row_samples_invalid = True
                continue
            values = metrics[metric]
            if (
                not isinstance(values, list)
                or not values
                or any(
                    type(value) not in (int, float)
                    or value < 0
                    or (type(value) is int and abs(value) > sys.float_info.max)
                    or not math.isfinite(value)
                    for value in values
                )
            ):
                row_samples_invalid = True
            else:
                valid[metric] = values
        if phase == "warmup":
            warmups[str(device)] += 1
            if devices[str(device)]:
                problems.append("timing:warmup_order")
        elif phase == "measured":
            measured += 1
            devices[str(device)].append(valid)
            if valid_group:
                groups[(str(device), str(language), str(temperature))].append(valid)
            # The count check uses the submitted length, even for an invalid list.
            bundle = metrics.get("evidence_bundle")
            if isinstance(bundle, list):
                evidence_samples[str(device)] += len(bundle)
        else:
            problems.append("timing:phase")

    summaries = []
    if row_samples_invalid:
        problems.append("timing:invalid_samples")
    for device in ("stage", "phone"):
        requests = devices[device]
        if warmups[device] != 20:
            problems.append("timing:warmup_count")
        if len(requests) < 200 or evidence_samples[device] < 200:
            problems.append("timing:evidence_sample_count")
        if row_samples_invalid:
            problems.extend(_limit_breaches(requests, budgets["limits_ms"]))
            continue
        samples = {
            metric: _samples_for(requests, metric) for metric in budgets["limits_ms"]
        }
        try:
            _, failures = compare_limits(samples, raw_budget)
            problems.extend(failures)
        except (ValueError, TypeError):
            problems.append("timing:invalid_samples")
    for (device, language, temperature), entries in sorted(groups.items()):
        if row_samples_invalid:
            problems.extend(_limit_breaches(entries, budgets["limits_ms"]))
            continue
        metrics = {}
        for metric, limits in budgets["limits_ms"].items():
            group_samples = _samples_for(entries, metric)
            try:
                stats = percentile(group_samples)
                metrics[metric] = stats
                if stats["p95"] > limits["p95"] or (
                    limits.get("p95_strict") and stats["p95"] == limits["p95"]
                ):
                    problems.append(f"timing:{metric}_p95")
                if "worst" in limits and stats["worst"] > limits["worst"]:
                    problems.append(f"timing:{metric}_worst")
            except (ValueError, TypeError):
                problems.append("timing:invalid_samples")
        summaries.append(
            {
                "device": device,
                "language": language,
                "temperature": temperature,
                "requests": len(entries),
                "metrics": metrics,
            }
        )
    return {
        "measured_requests": measured,
        "warmups": sum(warmups.values()),
        "groups": summaries,
    }, sorted(set(problems))
