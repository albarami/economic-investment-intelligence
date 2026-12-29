# Decision 0249: The health question has a connection of its own

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-25 |
| Owner | The owner |
| Purpose | Keep a visitor's read from delaying the database ping or the comparison of the mounted rows. |
| Amends | Document 13, OPS-30 and OPS-31. |
| Read first | TASKS.md S3-T28; document 13 OPS-30 and OPS-31; [decision 0174](0174-health-reports-an-unverified-release-check.md) item 1; document 17 DHA-119. |

## Context

The serving store serialises reads on one connection. A long read can hold up the health question before the ping or after it, when the probe reads the mounted manifest. A missed deadline does not establish that PostgreSQL refused the ping. Conversely, a successful ping on another connection does not establish that the serving connection is still open.

## Decision

1. **Two connections, no pool.** On PostgreSQL the service opens a second connection to the same release for health alone. Both the ping and the comparison read use it. Visitors use only the first connection. The service closes both on exit, including a failed start. The embedded start does not gain a connection.
2. **The serving connection still counts.** A closed or broken serving connection reported by the driver means `postgres: down`, even when the second connection answers. Reading that state takes no store lock and sends no query.
3. **No answer in time.** A refused or failed ping means `down`. With no answer within the probe budget or an observation at least five seconds old, `postgres` is `unverified` unless a known failure makes it `down`. Both values mean `degraded` and HTTP 503. Neither admits a start or a switch.

## Value and limits

The probe no longer queues behind a visitor on the serving store. Driver state reveals a broken connection only once the driver knows of the failure. There is no pool (DHA-119), retry or reconnection. The four-second budget, the full check on every probe ([decision 0174](0174-health-reports-an-unverified-release-check.md) item 1), the parity values and the HTTP status codes do not change.
