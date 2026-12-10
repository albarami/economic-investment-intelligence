# Decision 0163: Same-source unstated fields and month-first scope sums

| | |
|---|---|
| Status | Proposed, 2026-12-08; its formal status is not promoted on the implementation alone (lead ruling L-4625 item 1). Implemented in operation by pull request 297, merged as `3b8cd101282e0c0ed1cc27a1651c3b2375582a84` on head `a9a28e757a58f2a48fff79fb7556d76abacd52cc`, read by S2-T26-SUMRULE.b2.rv2 (Moonshot), APPROVED, as the one counted reader under a one-use tier-2 review exception (lead rulings L-4322 item 1 and L-4324); its independent top-tier read is queued (lead ruling L-4625 item 2). S2-T26 box 5 rests on gate entry E38 of 2026-12-08: run 3, attempt a5, on main `3b8cd101282e0c0ed1cc27a1651c3b2375582a84` (lead ruling L-4503). No earlier owner ruling specific to this numeric method is recorded; route A was started under lead ruling L-4320 item 4 |
| Date | 2026-12-08 |
| Owner | albarami |
| Amends | Document 07, **S2-T26 trade comparison primitive**, its sentence beginning "Annual sums require"; no other decision |
| Purpose | Permit compatible published rows of one source to form calculated annual TOTAL and chapter figures while retaining unstated metadata and complete leaf lineage. |
| Read first | Document 07, **S2-T26 trade comparison primitive**; TASKS.md S2-T26; `core/src/eii_core/calc/trade_reconciliation.py` (`annual_trade_sum`, `scope_trade_sum`, `comparison_figures`, `_scope_figures`) |

## Context

The comparison primitive refuses sums on unknown compatibility fields and forms
annual leaves before scopes. Identical unstated valuation or revision metadata
therefore prevents a source's own sum. Sparse published tariff-line calendars
also prevent a scope even when that scope has published leaves in every month.
This proposal changes same-source aggregation only; cross-source compatibility
still requires known, equal metadata.

## Decision

1. Within one source, version and role, valuation basis or HS revision may carry
   a value in `UNKNOWN` through a sum only when every summed row has the identical
   string. The result keeps that exact string. It remains a mismatch in every
   cross-source comparison, so no gap is computed on it. No other field gains
   this allowance: unknown currency, unit, scale, classification, coverage,
   partner, flow, year or product scope still refuses.
2. When all selected leaves of a source, role, partner, year and flow group are
   monthly, form each scope, TOTAL or chapter, month by month. Sum the leaves
   published in each month to that scope, then sum the twelve monthly scope
   figures to the year. If any month has no published leaf in that scope, withhold
   the annual scope figure and retain `incomplete_calendar`. An absent tariff-line
   row contributes nothing to that month's publisher row set: it is never a
   filled or zero cell, and the method text states this limitation.
3. Any group containing a native annual leaf keeps the existing path unchanged.
   Lineage of a month-first annual scope figure resolves to every selected leaf
   row exactly once.
4. Currencies, units, scales and valuation bases are never converted or combined
   across sources. The S2-T26 box "currencies, valuation, HS revision, periods and
   coverage mismatches never silently combined" keeps its meaning.
5. Amend only document 07's **S2-T26 trade comparison primitive** sentence
   beginning "Annual sums require one native product scope and all calendar
   months" as specified above. This record amends no other decision.

## What this does not do

It does not fill a missing cell, establish an unstated valuation or revision,
change a native reader, or permit a cross-source conversion or blend. It does
not establish a live comparison result or close the S2-T26 comparison box.

## Consequences

A source may form its own annual scope on its published monthly row set even
when individual tariff lines have sparse calendars. A scope without leaves in
every month remains withheld, and unknown metadata remains visible.

## Sources and limits

Document 07 and the calculation anchors named in **Read first** supply the
existing method. S2-T26-SUMRULE.b2 supplies this proposed rule; its implementation
and tests use invented fixtures only. Two readers from makers other than the
builder's must review it before use.
