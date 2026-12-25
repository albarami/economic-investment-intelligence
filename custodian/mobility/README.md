# Movement generator, first half

Task S4-T04, first half. The package `eii_custodian.mobility` holds the closed
aggregate types, the admission of every input, the event-day move and the
one-way splits. It does not simulate a person, a device or a trajectory.

## What stands now

`admit_inputs` checks the slice S1 rules before it reads simulated rows. It
admits the frame, the zone aggregates, the costs, the calibration, the
population age and sex anchor, the nationality margin and the event file.

`relocate` moves residents and visitors into the event cells on National Day
and the match day. Workers stay. People are moved, not added. Ramadan moves
nobody.

`split_cells` returns count and `panel_devices` rows for `age_band`, `gender`
and `nationality_group`. It refuses a share request. A cell without people of
its own is refused. Residents take the groups of their home zone. A visitor
is `international_visitors` only.

## What the second half brings

The presence cube, the panel draw and the hourly tables come with the second
half. Until then this package does not build hourly presence from stocks.

## Limits

Event areas are the cells in `custodian/mobility/events.json`. That file
stores no venue name, capacity or purpose. Numeric event entries are caller
inputs, not manifest values. Values that section 3.1 marks fixed at slice S1
are not written.
