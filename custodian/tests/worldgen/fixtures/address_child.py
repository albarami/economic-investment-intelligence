"""The one child of the address proof: it runs one check and ends with one number.

Tokens, coordinates, files of a build and reports of an inner run stay in here. What
the child prints goes to two files that nobody reads out; the test gets the number.
"""

from __future__ import annotations

import atexit
import gc
import os
import sys
import warnings
from collections.abc import Callable
from pathlib import Path
from traceback import TracebackException

import address_checks as checks
import address_ways as ways
from address_codes import Code

CHECKS: dict[str, Callable[..., None]] = {
    "t1": checks.t1_matching,
    "t2_borders": checks.t2_borders,
    "t2_large_table": checks.t2_large_table,
    "t3": checks.t3_planted,
    "t4": checks.t4_unplaced,
    "t5": checks.t5_search,
    "t6": checks.t6_blind_parent,
    "t7": ways.t7_ways_out,
    # Asked for by the inner run of T7 alone.
    "pair": ways.plant_pair,
    "way": ways.take_way,
}


def main(argv: list[str]) -> int:
    warnings.simplefilter("always")
    try:
        CHECKS[argv[1]](Path(argv[2]), *argv[3:])
        code = Code.HELD
    except checks.Refusal as refusal:
        code = refusal.code if type(refusal.code) is Code else Code.UNEXPECTED
    except BaseException as error:
        code = Code.UNEXPECTED
        TracebackException.from_exception(error, capture_locals=True).print()
    # A warning, a stray error or a print of a check that held left a text by now.
    # An error in these lines ends the child with 1, which is no code.
    atexit._run_exitfuncs()
    gc.collect()
    sys.stdout.flush()
    sys.stderr.flush()
    if code is Code.HELD and any(os.fstat(number).st_size for number in (1, 2)):
        code = Code.PRINTED
    return code.value


if __name__ == "__main__":
    sys.exit(main(sys.argv))
