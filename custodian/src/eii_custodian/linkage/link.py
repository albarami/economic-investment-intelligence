"""Link the four source feeds into the two tokenised tables."""

from collections.abc import Mapping
from pathlib import Path

from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.parts import link_in_parts


def link(
    bundles: Mapping[str, Path],
    register_months: tuple[RegisterMonth, ...],
    link_key: bytes,
    output: Path,
    nationality_groups: NationalityList,
    *,
    work_parent: Path,
) -> LinkageReport:
    """Link four bundle folders and write the two tables plus the count report."""
    return link_in_parts(
        bundles,
        register_months,
        link_key,
        output,
        nationality_groups,
        work_parent=work_parent,
    )
