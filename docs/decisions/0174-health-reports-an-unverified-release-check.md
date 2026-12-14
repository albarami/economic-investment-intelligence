# Decision 0174: Health reports an unfinished release check as unverified

| | |
|---|---|
| Status | Accepted |
| Date | 2026-12-11 |
| Owner | The owner |
| Purpose | Keep a full release-file check on every health probe, and give an unfinished check its own parity value. |
| Amends | The health parity values of OPS-30 in document 13, and the probe that compared a startup document without hashing the release files again. |
| Read first | TASKS.md S3-T28; document 13 OPS-30 and OPS-31. |

## Context

`GET /health` runs the database ping and the release check on one probe with a fixed budget. Two faults follow from that probe. A release check that does not finish inside the budget was reported with the same parity value as a release check that ran and was refused, so an operations reader cannot tell an unfinished check from a refused one. A later change stopped hashing the release files on the probe and compared only the receipt and the mounted manifest rows with the document read at start, so bytes changed after start still passed the probe.

## Decision

1. **The full check on every probe.** Each probe reads the receipt, hashes every release file, and compares the manifest rows of that fresh check with the mounted manifest rows. Any refusal is a failed check. There is no cache, no hash-once form, and no startup-only form.
2. **The parity value `unverified`.** `parity` is `identical` when the check ran and passed, `failed` when the check ran and was refused, and `unverified` when the check did not finish inside the probe budget or did not run. `status` is `ok` only when `parity` is `identical` and every other field is healthy.
3. **Out of scope.** A faster form waits until an immutable release is separately proven.

## Value and limits

An unfinished check is no longer labelled as a refused release, and a byte changed after start fails the next probe. The probe budget and the limit on how long a database observation may be reused stay as they are. This record does not add a cache of file hashes and does not treat a startup check as enough for a later probe.
