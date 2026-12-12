"""Fixture catalogues for Public context cards deferred from the live release."""

import json
from pathlib import Path

import pytest

from eii_product.assistant.catalogue.load import catalogue_directory
from eii_product.assistant.catalogue.schema import FILE_NAMES


@pytest.fixture
def public_context_catalogue(tmp_path: Path) -> Path:
    """Exercise C37's unchanged contract without shipping its catalogue entries."""
    entries = json.loads(
        (Path(__file__).parent / "fixtures/public_context_c37.json").read_text()
    )
    folder = tmp_path / "public_context_catalogue"
    folder.mkdir()
    for name in FILE_NAMES:
        text = (catalogue_directory() / name).read_text()
        if name in entries:
            key = {
                "claims.yaml": "claim",
                "components.yaml": "component",
                "fragments.yaml": "fragment",
            }[name]
            marker = f"  - {key}_key: population_age_sex\n"
            assert text.count(marker) == 1
            text = text.replace(marker, entries[name] + marker)
        (folder / name).write_text(text)
    return folder
