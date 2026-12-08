"""Invented scale harness; run with python -m custodian.tests.trade_reconciliation_scale_bench.

Wall time is the median of three uninstrumented calls. Peak bytes come from a
separate tracemalloc call. Key comparisons come from a separate counting-tuple
call: equality operations on source_id (binding/exclusion lookup or source-role
key) and partner (group key), including short-circuit comparisons. No time gate.
"""

import argparse
import json
import statistics
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

import pytest
from core.tests.test_trade_all_pairs_index import SOURCES, invented_figures
from custodian.tests.test_trade_materialize_index import (
    install_readers,
    invented_inputs,
)

from eii_core.calc import trade_reconciliation as core
from eii_custodian.publicdata import trade_reconciliation as custodian


class CountingKey(str):
    def __new__(cls, value, counter):
        result = super().__new__(cls, value)
        result.counter = counter
        return result

    def __eq__(self, other):
        self.counter[0] += 1
        return super().__eq__(other)

    __hash__ = str.__hash__

    def __deepcopy__(self, memo):
        return str(self)


class CountingSequence(tuple):
    """Tuple-compatible wrapper; each comparison key reports its equality calls."""

    def __new__(cls, rows, counter, fields):
        return super().__new__(
            cls,
            (
                replace(
                    row,
                    **{
                        field: CountingKey(getattr(row, field), counter)
                        for field in fields
                    },
                )
                for row in rows
            ),
        )


def measure(call, counted, counter):
    times = []
    for _ in range(3):
        start = time.perf_counter()
        result = call()
        times.append(time.perf_counter() - start)
        del result
    tracemalloc.start()
    result = call()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del result
    counter[0] = 0
    counted()
    return {
        "median_seconds": statistics.median(times),
        "peak_bytes": peak,
        "key_comparisons": counter[0],
    }


def materialize(count):
    selected, native, baci = invented_inputs(count)
    counter = [0]
    counted = replace(
        selected,
        bindings=CountingSequence(selected.bindings, counter, ("source_id",)),
        exclusions=CountingSequence(selected.exclusions, counter, ("source_id",)),
    )
    with pytest.MonkeyPatch.context() as patch:
        install_readers(patch, native, baci)
        return measure(
            lambda: custodian._materialize(Path(".overnight/tmp"), selected, object()),
            lambda: custodian._materialize(Path(".overnight/tmp"), counted, object()),
            counter,
        )


def all_pairs(count):
    figures = invented_figures(count)
    counter = [0]
    counted = core._ComparisonFigures(
        CountingSequence(figures, counter, ("source_id", "partner")),
        dict(figures.gap_reasons),
    )
    partners = tuple(f"invented-partner-{i}" for i in range((count + 31) // 32))

    def call(rows):
        return core.all_pairs(
            rows,
            SOURCES,
            partners,
            (2020, 2021),
            ("import", "export"),
            ("invented-scope-0", "invented-scope-1"),
        )

    return measure(lambda: call(figures), lambda: call(counted), counter)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 4000, 16000])
    args = parser.parse_args()
    previous = {}
    for count in args.sizes:
        for name, run in (("_materialize", materialize), ("all_pairs", all_pairs)):
            result = {"function": name, "bound_rows": count, **run(count)}
            if name in previous:
                prior = previous[name]
                result["growth"] = {
                    key: result[key] / prior[key]
                    for key in ("median_seconds", "peak_bytes", "key_comparisons")
                }
            print(json.dumps(result, sort_keys=True), flush=True)
            previous[name] = result


if __name__ == "__main__":
    main()
