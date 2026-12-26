"""Window arithmetic for licence issues and cancellations."""

import eii_core.calc.market_reads as calc


def test_months_ending_crosses_the_year() -> None:
    fn = getattr(calc, "months_ending", None)
    assert fn is not None
    assert fn("2025-01", 3) == ("2024-11", "2024-12", "2025-01")
    window = fn("2025-05", 24)
    assert window[0] == "2023-06"
    assert window[-1] == "2025-05"
    assert len(window) == 24
    assert "UNDATED" not in window
