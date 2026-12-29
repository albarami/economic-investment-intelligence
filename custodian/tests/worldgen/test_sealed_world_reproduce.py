"""Fresh CPU fixture processes; no fixture can stand in for a producer."""

import os
import subprocess
import sys

import pytest

from eii_custodian.worldgen.reproduce import compare_builds, require_empty_destinations
from eii_custodian.worldgen.sealed import SealedWorldError

PROGRAM = """
import json, sys
from pathlib import Path
from eii_custodian.worldgen.employment.streams import stream
target = Path(sys.argv[1])
target.mkdir()
noise = stream(sys.argv[2], "unrelated")
for _ in range(int(sys.argv[3])):
    noise.random()
rows = sorted(stream(sys.argv[2], "fixture-stage").sample(range(100), 10))
(target / "feed.json").write_text(json.dumps(rows, separators=(",", ":")) + "\\n")
(target / "report.json").write_text('{"status":"invented"}\\n')
"""


def clean_process(destination, seed="SYN-SEED-A", noise="0"):
    environment = {k: os.environ[k] for k in ("PATH",) if k in os.environ}
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH="custodian/src:core/src")
    result = subprocess.run(
        [sys.executable, "-c", PROGRAM, str(destination), seed, noise],
        capture_output=True,
        env=environment,
    )
    assert result.returncode == 0, result.stderr.decode()


def test_two_clean_cpu_processes_and_full_inventory(tmp_path):
    left, right = tmp_path / "left", tmp_path / "right"
    require_empty_destinations(left, right)
    clean_process(left)
    clean_process(right, noise="100")
    hashes = compare_builds(left, right, tmp_path / "evidence")
    assert {r.name for r in hashes} == {"feed.json", "report.json"}
    assert (tmp_path / "evidence/first.sha256").read_bytes() == (
        tmp_path / "evidence/second.sha256"
    ).read_bytes()
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$"):
        require_empty_destinations(left, right)


@pytest.mark.parametrize(
    "mutation", ["extra", "missing", "report", "seed", "order", "symlink"]
)
def test_every_byte_and_member_counts(tmp_path, mutation):
    left, right = tmp_path / "left", tmp_path / "right"
    clean_process(left)
    clean_process(right, seed="SYN-SEED-B" if mutation == "seed" else "SYN-SEED-A")
    if mutation == "extra":
        (right / "extra").write_text("extra")
    elif mutation == "missing":
        (right / "report.json").unlink()
    elif mutation == "report":
        (right / "report.json").write_text("changed")
    elif mutation == "order":
        (right / "feed.json").write_bytes((right / "feed.json").read_bytes()[::-1])
    elif mutation == "symlink":
        (right / "leak").symlink_to(left / "feed.json")
    code = (
        "REPRO_INVENTORY"
        if mutation in {"extra", "missing", "symlink"}
        else "REPRO_BYTES"
    )
    with pytest.raises(SealedWorldError, match=rf"^{code}$"):
        compare_builds(left, right, tmp_path / "evidence")


@pytest.mark.parametrize(
    "source",
    [
        b"import time; time.time()",
        b"from time import time as clock; clock()",
        b"import random; random.Random()",
        b"from random import Random; Random(None)",
        b"import random; random.Random(*())",
        b"import os; os.getpid()",
        b"import numpy as np; np.random.default_rng()",
        b"import numpy as np; np.random.default_rng(None)",
        b"import numpy as np; np.random.default_rng(*())",
        b"import numpy; numpy.random.SeedSequence()",
        b"from numpy.random import SeedSequence as sequence; sequence(None)",
    ],
)
def test_ambient_randomness_clock_and_process_id_plants(source):
    from eii_custodian.worldgen.reproduce import audit_generator_source

    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$"):
        audit_generator_source(source)


@pytest.mark.parametrize(
    "source",
    [
        b"import random; random.Random(seed)",
        b"import numpy; numpy.random.SeedSequence(seed)",
        b"import numpy as np; np.random.default_rng(seed)",
        b"from numpy.random import SeedSequence as sequence; sequence(0)",
        b"from numpy.random import default_rng as generator; generator(seed)",
        b"import numpy as np; seq = np.random.SeedSequence(seed); np.random.default_rng(seq)",
    ],
)
def test_seeded_stream_is_allowed(source):
    from eii_custodian.worldgen.reproduce import audit_generator_source

    assert audit_generator_source(source)
