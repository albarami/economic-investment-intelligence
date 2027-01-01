# Decision 0336: The calendar sentence in slice four and its display in slice six

| | |
|---|---|
| Status | Proposed, 2027-01-01. It takes effect when a maker other than its writer has read it |
| Date | 2027-01-01 |
| Owner | Lead 1 |
| Decided by | The main advisor agreed to the split on 2026-12-31; this record gives it its words |
| Amends | [TASKS.md](../../TASKS.md): the last box of S4-T08 in the amendment of 2026-12-25, and one new box of S6-T08 |
| Does not amend | [Decision 0255](0255-how-a-page-of-an-event-calendar-is-kept-with-its-date.md) item 6; the event calendar in use; any screen; any tick |
| Purpose | Keep in slice S4 what slice S4 can prove, and give the display to the task that draws it |
| Read first | S4-T08 and S6-T08 in [TASKS.md](../../TASKS.md) |

## Context

The last box of S4-T08 ends with "or the task runs on the first calendar alone and the screen says so". The movement program runs on the first calendar alone, and the closed catalogue holds a sentence that says so, in English and in Arabic. The screen that shows dated events and traffic belongs to S6-T08. So the box could not close before slice S6, although nothing of slice S4 is missing in it.

## Decision

1. **The box of S4-T08** now ends: "or the task runs on the first calendar alone and the closed catalogue holds the sentence that says so, in English and in Arabic."
2. **S6-T08 gets one open box:** each traffic and event view shows the catalogue sentence that names the event calendar used, in the language of the page, and a test of the rendered view fails without it.
3. **Nothing is dropped.** The two boxes together ask for what the one box asked. Neither is ticked by this record.

## Consequences

- `product/tests/test_event_calendar_sentence.py` holds both halves of item 1: the two texts, and that the movement program names no other calendar.
- A second calendar in use turns that test red. Then the sentence changes first.

## Sources

- [TASKS.md](../../TASKS.md), S4-T08 and S6-T08.
- [Decision 0255](0255-how-a-page-of-an-event-calendar-is-kept-with-its-date.md) item 6.
