# Decision 0227: An answer in the making no longer holds the other requests

| | |
|---|---|
| Status | Accepted by lead 1 on 2026-12-25 (ruling L-7314), after an independent read by another maker; in force since the public start of the release of that day |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 08](../08_BACKEND.md), requirement BE-12 and the rows of `POST /api/playbooks/{playbook}` and `POST /api/tools/{tool}` |
| Does not amend | Any answer, fact, refusal or source chain; both stores; the session store; the table, the key and the file of the ledger; any page |
| Purpose | Let the server answer the other requests while it makes a guided story or a tool answer |
| Read first | Document 08, requirements BE-12 and BE-69 |

## Context

Document 08, BE-12 says that the event loop never blocks. The routes of the playbooks and of the tools did not follow it: each made its whole answer on the event loop, and every other request of the server waited.

On 24 December 2026 the observer measured this on the real release. `GET /api/release`, which alone takes 0.008 to 0.009 seconds, waited 27.0 seconds while the first area after the start was made, 13.82 seconds during an area of ten minutes by car and 15.87 seconds during a guided story in English. Three stories that began at the same moment ended after 15.92, 35.13 and 51.41 seconds.

The ledger read and decoded all its rows for each check, so each new row made the next answer slower.

## Decision

1. **What runs where.** A worker thread makes the answer: it runs the playbook or the tool with its reads of the store and its route, checks every source chain, and writes the body of a tool's answer. The event loop checks the request before, and afterwards writes the ledger, admits the session and the facts, and keeps the answer of a playbook.
2. **The ledger stays on the event loop.** In the thread a recorder collects the entries of one answer. It refuses what the ledger refuses, because both use the same checks. When every source chain is valid, the event loop writes all the entries in one transaction, in the order in which they were made. The ledger is one connection of one thread with one open transaction. A lock on it for a whole answer would stop every small write again.
3. **The gates and the refusals stay as they are.** Every source chain is valid before the first row is written. The session is admitted inside the transaction, and the facts after its commit. One order changes, because the ledger is written last: when one request has a ledger fault and also a fault of a later call or of a source chain, that other fault is now met first and gives the reason.
4. **Two limits.** At most four playbook answers and at most eight tool answers are made at the same moment. Each place belongs to the tracked work until its worker thread ends, including when its request task is cancelled. The next request waits its turn, holds nothing and is not refused; cancellation while queued starts no work. There are two limits, so that a card never waits behind four stories. They are two constants beside each other in `api/playbooks.py`; there is no setting, and each application has its own.
5. **A cancelled request leaves nothing.** Its thread ends its work, and the result is dropped: no ledger row, no session slot, no admitted fact and no kept story answer. A late failure is retrieved without reaching another request. A completed shared area around a named place may remain available to other requests under [decision 0230](0230-the-server-keeps-the-finished-area-around-a-named-place.md).
6. **The ledger reads only the rows it needs.** Its checks read the rows of one entry or of one answer, in the order in which they were written, with the same comparison and the same refusals. The table, its key and the file do not change, and no index is added, so the ledger file of a running service opens and goes on.

The shared resolver context holds one lock over index lookup, loading and publication; a failed load keeps nothing. At server shutdown, the routers' lifespans wait for their outstanding answer work before the server returns and its caller closes the stores and ledger.

## Consequences

A visitor notices that the page, the map and a small request answer while another visitor's story or area is made. One answer does not become faster. Answers made at the same moment share the processor and the store, so each of them can take longer than alone.

Up to twelve answers can hold memory at the same moment, where one did before. How much that is on the real release was not measured for this record.

A visitor who closes the page does not cancel the request. That answer is made and written, as before.

Other routes still read on the event loop: `GET /api/release`, `GET /api/facts/{fact_id}/lineage`, `POST /api/areas/shapes` and `GET /api/building-heights`. The optional address search calls its provider there. They are not part of this decision.

Another limit, or another place for the ledger, needs a new decision.
