# Movement generator, first half

Task S4-T04, first half. The package `eii_custodian.mobility` holds the closed
aggregate types, the admission of every input, the event-day move and the
one-way splits. It does not simulate a person, a device or a trajectory.

## What stands now

`admit_inputs` checks the slice S1 rules before it reads simulated rows. It
admits the frame, the zone aggregates, the costs, the calibration, the
population age and sex anchor, the nationality margin and the event file.

`door.py` checks each handed value before anything is added, compared or
looked up. A row, a mapping or a text has exactly its declared type, so no
subclass can carry a field of a person. A number has an end and fits the
column of the feed: a count lies below 10^12 and a whole number below 2^63. A
key stands once, in a row as in a file. The settings file holds plain
mappings and lists with text keys, and is checked before a value is built. A
refusal is one closed code. It names no value, zone or path, and it carries
no earlier error. Each home zone needs a cost to every home zone and to
every zone that holds an event cell.

`relocate` moves residents and visitors into the event cells on National Day
and the match day. Workers stay. People are moved, not added. Ramadan moves
nobody. It returns the moved rows and leaves the handed rows as they are. Each
half-hour and activity holds exactly the people that it held before: people
move in whole steps of 10^-12 of a person, counted as integers. A row gives
only steps that it holds, and its part below one step stays in it. What a
division leaves goes to the last rows with room.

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
