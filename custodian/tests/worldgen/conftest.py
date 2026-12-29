"""Make the existing feed and linkage fixture builders importable."""

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_TESTS = _HERE.parent
for _folder in (_TESTS / "conformance", _TESTS / "linkage", _HERE / "fixtures"):
    _text = str(_folder)
    if _text not in sys.path:
        sys.path.insert(0, _text)
