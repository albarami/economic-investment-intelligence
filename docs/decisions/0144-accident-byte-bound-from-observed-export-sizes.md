# Decision 0144: Accident byte bound from observed export sizes

| | |
|---|---|
| Status | Accepted by the owner, 2026-12-01, option A ("Accept decision 0144 option A (use each year's observed, hashed export size as the accident byte bound)", relayed by the advisor at 04:28 Qatar); option B is not taken; the different-maker review of this record and of the change it governs runs on the pull request that carries both; proposed 2026-11-30 |
| Date | 2026-11-30 |
| Owner | The owner |
| Amends | Option A: the wording of the TASKS.md S2-T28 box that begins "Amendment (decision 0064 item 22)", only its phrase "from the publisher's metadata". Option B: decision 0098 item 5, only its sentence on S2-T28#22. |
| Purpose | Settle the basis of the accident table's byte bound, because the publisher declares no byte size and the box asks for one from its metadata. |
| Read first | TASKS.md S2-T28, the decision 0064 item 22 box and the 2026-11-16 amendment on the `accident` row; decision 0098 item 5; document 04 section 2, the accident paragraph; `custodian/src/eii_custodian/publicdata/fetch/partitions.py`, `partition_spans` and `bounded_partition_reader` |

## Context

The S2-T28 box of decision 0064 item 22 asks the lead to confirm the byte bound
of the accident table "from the publisher's metadata", with no bound invented,
and for the live build to read it. The earlier S2-T28 amendment on the
`accident` row already says the spans come from the lead's live reading, with
no invented bound and no copied reader.

What the publisher's metadata holds, as read on 2026-11-17:

- The catalogue response declares `records_count`, modified dates and an
  update frequency. It declares no byte size.
- The year exports carry no `Content-Length`, `ETag` or `Last-Modified` header.
- Each year export's record count equals the publisher's aggregate year plan,
  and the plan sums to `records_count`.

The lead read each of the six year exports twice, about 2.5 minutes apart.
Every year was byte-identical across the two runs, and each download size
equalled the file's byte count. The six sizes are therefore observed by the
lead and hashed. They are not declared by the publisher.

So no reading can meet the box's words "from the publisher's metadata" for
bytes. A choice of basis is a material amendment (project rule 46), and the
choice is the owner's.

## Options

1. **Option A (recommended): observed hashed export sizes.** Each year's
   accepted span is its observed export size, minimum equal to maximum, from
   the two byte-identical reads. The review file and document 04 label the
   sizes as the lead's observation, with retrieval date and SHA-256. The
   publisher's metadata cross-checks them: each year's record count equals
   the year plan, and the plan sums to `records_count`. A republished export of
   any other size refuses with `metadata_bytes`; an unlisted year refuses with
   `partition_byte_bound_unconfirmed`. The box's phrase becomes "from the
   lead's observed, hashed export sizes, cross-checked by the publisher's
   metadata record counts". The box stays on the S2 path. The registry row
   keeps `partition_byte_bound_unconfirmed` until S2-T29 box 11 activates the
   live read (decision 0098 item 5).
2. **Option B: carry the bound with the live read.** The bound moves with the
   live-read constituent of S2-T28#22 to S2-T29#11 in the S3 background lane.
   The review file keeps its placeholder until then, and the box records the
   bound as pending.

## Recommendation

Option A. Nothing is invented. A span with minimum equal to maximum is the
strictest bound available, and the metadata record counts give it an
independent cross-check. The box's value stays on the S2 path (owner rule on
narrowing: no value is reduced without the owner). Option B delays a bound
that is already measured and hashed.

## Consequences

- Option A: the candidate change that records the six spans, a new test file
  and the document 04 sentences gets two readers of other makers. The box is
  ticked only after both approve and the owner accepts this record.
- Option B: that candidate change is not merged. Decision 0098 item 5 names
  the bound beside the live read.
- Either way, no code, refusal, test or tolerance changes in this
  documents-only record.

## Sources and limits

- TASKS.md S2-T28, the decision 0064 item 22 box and the `accident` row
  amendment of 2026-11-16.
- Decision 0098 item 5, **Qualify shared boxes and ordering honestly**.
- Document 04 section 2, the accident paragraph.
- `custodian/src/eii_custodian/publicdata/fetch/partitions.py`:
  `partition_spans` requires `0 < min <= max`; `bounded_partition_reader`
  refuses a body outside its span with `metadata_bytes`.

This record proposes a basis. It does not claim that the publisher declares a
byte size, and it does not tick any box.
