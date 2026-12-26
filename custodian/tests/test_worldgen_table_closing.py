from collections.abc import Callable
from pathlib import Path

import pytest
from custodian.tests.test_calibration import handed
from custodian.tests.test_worldgen_table_survivors import table_folder as table_fixture

from eii_custodian.worldgen.calibration import table as t

table_folder = table_fixture


@pytest.mark.parametrize("function", [t.check_table, t.load_table])
def test_public_functions_use_one_exact_classification_refusal(
    table_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    function: Callable[..., object],
) -> None:
    original = t._require_classification
    calls: list[t.IsicReference | None] = []

    def recording(value: t.IsicReference | None) -> t.IsicReference:
        calls.append(value)
        return original(value)

    monkeypatch.setattr(t, "_require_classification", recording)
    companies, workforce, declared = handed(table_folder)
    with pytest.raises(t.CalibrationError) as caught:
        function(companies, workforce, declared, None)
    assert str(caught.value) == "missing_classification"
    assert calls == [None]
