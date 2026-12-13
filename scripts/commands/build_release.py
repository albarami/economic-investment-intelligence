"""Thin Public-only sandbox build command; protected builds stay unimplemented."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from operations.build import build_release
from operations.common import Refusal

from . import exits, table


def run(root: Path, environ: Mapping[str, str], args: Sequence[str]) -> int:
    if args:
        table.write_usage()
        return 2
    if any(
        environ.get(key)
        for key in ("EII_PARAMETER_SET", "EII_WINDOW_KEY", "EII_WORLD_SEED")
    ):
        return exits.finish(4, "build-release", "public_only_parameter_selection")
    try:
        build_release(root)
    except Refusal as error:
        return exits.finish(error.code, "build-release", error.reason)
    except Exception:
        return exits.finish(4, "build-release", "assembly_build_refused")
    print("PASS build-release: public_only export retained; build vault removed")
    return 0
