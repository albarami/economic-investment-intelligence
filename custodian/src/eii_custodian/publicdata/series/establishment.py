"""sec_hr_size rows for the establishment-size table the additions stage owns.

The two published size labels are not one token of the reviewed size-class
domain in additions_industry.yaml (s1, s2 and s3 each state the same bounds
in different words). The tokens below are the stand-in the lead records.
"""

from collections.abc import Sequence

# Reviewed domain tokens that state the same bound, none of them this wording:
# "Establishments with 10 Employees and More", "10 Employees and more",
# "Establishments with 10+ Employee", and the three less-than-10 labels.
_SIZE_CLASS = {
    "Establishments with less than 10 Employees": "under_10",
    "Establishments with 10 Employees or more": "10_or_more",
}
_MEASURES = (
    ("employees", "number_of_employees"),
    ("establishments", "number_of_establishments"),
)


def sec_hr_size_establishment_rows(
    rows: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    """Two copied counts per source row. No compensation is published here."""
    output: list[dict[str, object]] = []
    for row in rows:
        label = row["size_of_establishment"]
        if not isinstance(label, str) or label not in _SIZE_CLASS:
            raise ValueError("size_class_unmapped")
        size = _SIZE_CLASS[label]
        activity = str(row["activity_code"])
        period = str(row["year"])
        for indicator, field in _MEASURES:
            output.append(
                {
                    "table_code": "sec_hr_size",
                    "activity_key": activity,
                    "size_class": size,
                    "period": period,
                    "indicator": indicator,
                    "value": row[field],
                    "unit": "count",
                }
            )
    return output
