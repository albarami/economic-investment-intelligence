"""Make the conformance bundle builders importable to these tests."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFORMANCE = ROOT.parent / "conformance"
for folder in (CONFORMANCE, ROOT):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
