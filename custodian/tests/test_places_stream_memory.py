"""M behaviour: bounded Python allocations at invented scales only."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from custodian.tests.fixtures.places.invented import place_row, write_places
from custodian.tests.test_places_read_memory import expand

CHILD = r"""
import json, sys, tracemalloc
from pathlib import Path
from eii_custodian.publicdata.places import read
path, report = map(Path, sys.argv[1:])
reader = getattr(read, "stream_place_file", read.iter_place_file)
# Warm imports and geometry machinery outside the measured interval.
next(iter(reader(path, "ar")))
tracemalloc.start()
count = sum(1 for _ in reader(path, "ar"))
peak = tracemalloc.get_traced_memory()[1]
report.write_text(json.dumps(dict(count=count, peak=peak)))
"""
N = 4096
GROWTH_BOUND_BYTES = 4_000_000


def test_m_stream_peak_is_bounded(tmp_path):
    results = []
    for size in (N, 4 * N):
        path = tmp_path / f"syn-{size}.parquet"
        write_places(
            path,
            [
                place_row(place_id="SYN-IN"),
                place_row(place_id="SYN-OUT", lon=10, lat=20),
            ],
        )
        expand(path, size)
        report = tmp_path / f"syn-{size}.json"
        subprocess.run(
            [sys.executable, "-c", CHILD, str(path), str(report)],
            env=os.environ.copy(),
            capture_output=True,
            check=True,
        )
        result = json.loads(report.read_text())
        assert result["count"] == size
        results.append(result)
    print(json.dumps({"N": N, "bound_bytes": GROWTH_BOUND_BYTES, "results": results}))
    assert results[1]["peak"] - results[0]["peak"] < GROWTH_BOUND_BYTES
