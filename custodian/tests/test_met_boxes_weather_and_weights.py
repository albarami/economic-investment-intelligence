"""Missing admission checks found with invented manifest faults."""

from dataclasses import replace
from decimal import Decimal
from operator import attrgetter
from pathlib import Path

import pytest
import yaml
from custodian.tests.mobility_fixtures import two_zone_request
from custodian.tests.test_population_weights import KEY, SOURCE, entry

from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import read_parameters


def test_population_weights_require_only_the_declared_public_source(
    tmp_path: Path,
) -> None:
    block = entry()
    path = tmp_path / "calibration.yaml"
    path.write_text(yaml.safe_dump({KEY: block}), encoding="utf-8")
    assert read_parameters(path).source_id == SOURCE

    block["source_ids"].append("SYN-unrelated")
    path.write_text(yaml.safe_dump({KEY: block}), encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^input_reference$"):
        read_parameters(path)


@pytest.mark.parametrize("place", ["first", "middle", "last"])
def test_one_changed_hourly_weight_is_refused_at_each_place(
    tmp_path: Path, place: str
) -> None:
    # The replay compares sorted rows, so the place is a place in that order.
    request = two_zone_request(tmp_path)
    rows = sorted(
        request.calibration.shapes, key=attrgetter("category", "day_type", "hour")
    )
    admit_inputs(
        replace(request, calibration=replace(request.calibration, shapes=tuple(rows)))
    )
    at = {"first": 0, "middle": len(rows) // 2, "last": len(rows) - 1}[place]
    rows[at] = replace(rows[at], weight=rows[at].weight + Decimal(1))
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weights$"):
        admit_inputs(
            replace(
                request, calibration=replace(request.calibration, shapes=tuple(rows))
            )
        )
