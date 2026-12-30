"""Refuse a cancelled-licence table without its true national bulk-month flags.

The spec draft reads a table's columns from the stored rows. A column that the
series stage never wrote was therefore absent from the draft, the approved spec
and the release alike, and no step compared that agreement with document 03.
"""

from __future__ import annotations

from eii_core.calc.public_series import bulk_months
from eii_custodian.release.public_only import TableWrite

TABLE = "pub_licence_cancelled"


def refuse_cancelled_faults(table: TableWrite) -> None:
    """Compare the declared columns, then the flags with the table's own rows."""
    if table.name != TABLE:
        return
    from eii_custodian.conformance.release_tables import REGISTRY
    from eii_custodian.publicdata.series.figures import monthly_cancellations

    declared = {column.name for column in REGISTRY[TABLE].columns}
    if not declared <= {column.name for column in table.columns}:
        raise ValueError("column_mismatch")
    if any(row["bulk_month"] is None for row in table.rows):
        raise ValueError("null_not_allowed")
    months, _undated = monthly_cancellations(
        (None if row["period"] is None else str(row["period"]), row["cancelled_count"])
        for row in table.rows
    )
    flagged = bulk_months(months)
    if any(row["bulk_month"] is not (row["period"] in flagged) for row in table.rows):
        raise ValueError("bulk_month_mismatch")
