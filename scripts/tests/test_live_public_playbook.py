"""Offline checks of the live companion's command contract."""

from collections.abc import Mapping
from copy import deepcopy

import pytest


def test_live_playbook_companion_exit_contract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import live_public_playbook as live

    bundle = {"steps": ["INVENTED-a", "INVENTED-b"], "facts": []}
    brief = {"catalogue_version": "INVENTED"}

    def runner(environ: Mapping[str, str], diverge: bool) -> int:
        right = deepcopy(bundle)
        if diverge:
            right["steps"].reverse()
        return live.judge(bundle, right, brief, brief, diverge)

    assert live.main([], {}, runner=runner) == 0
    assert live.main(["--diverge"], {}, runner=runner) == 3
    assert live.main(["--invented"], {}, runner=runner) == 2
    assert live.judge(bundle, bundle, brief, brief, True) == 1
    altered = deepcopy(brief)
    altered["catalogue_version"] = "INVENTED-other"
    assert live.judge(bundle, bundle, brief, altered, False) == 1
    assert "PASS public-playbook" in capsys.readouterr().out


def test_live_playbook_proof_exception_refuses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import live_public_playbook as live

    assert live.main([], {}, runner=lambda environ, diverge: 0) == 0
    capsys.readouterr()

    def failed(environ: Mapping[str, str], diverge: bool) -> int:
        raise ValueError("invented_proof_failure")

    assert live.main([], {}, runner=failed) == 1
    assert capsys.readouterr().out == "FAIL public-playbook: proof_failed\n"
