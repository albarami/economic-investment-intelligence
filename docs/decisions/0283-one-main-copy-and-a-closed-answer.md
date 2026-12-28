# Decision 0283: One main copy and a closed answer

| | |
|---|---|
| Status | Proposed, 2026-12-28. It takes effect with the written word of the observer and of the advisor, after an independent read by another maker. It ticks no box and approves neither the gate nor a release |
| Date | 2026-12-28 |
| Owner | Lead 1, who is accountable for every point |
| Scope | Every release of the new design, from the handover of its first public service until a later decision ends this record (item 11) |
| Amends | [Decision 0265](0265-what-the-release-of-the-new-design-carries.md) item 10, for this time: its first point from the minute at which the forwarder closes for the handover, its second and its third point; and the row "The way back" of its table C. [Decision 0205](0205-the-next-release-starts-privately-before-the-public-page-changes.md) item 6, [decision 0082](0082-one-fixed-public-entry-promotion-switches-the-served-release.md) item 3, [decision 0071](0071-after-go-live-operations-and-continuous-promotion.md) item 4 and [decision 0228](0228-closing-the-guarded-forwarder-is-the-stop-of-decision-0205.md) item 3, for the same time: what was served before is kept, and visitors are not sent to it. Decision 0205 item 3, its words that the old page goes on serving after `entry_port_busy`: they hold only until the forwarder has closed |
| Does not amend | The order of the handover in decision 0205 items 1 to 5, apart from the words of its item 3 named above, and in decision 0228 items 1, 2 and 4 to 6. The rule that no visitor is led to the earlier design. The fixed entry on port 8088 and its rules for requests. The checklist, the log and the checks of decision 0071; what is kept of earlier releases; any check on numbers, sources, privacy or security; any code or test |
| Purpose | Put the work on one main copy that runs well by itself, and say what visitors get when it does not |
| Read first | Decision 0265 item 10; decisions 0205 and 0228; document 13, the public entry |

## Context

Decision 0265 item 10 asks for a second running copy of the same release, a tried way to it, and a notice behind both. On 28 December 2026 the owner ordered that no recovery by another copy is prepared or used until the main copy works fully and is stable, and that such recovery comes only after slice S11. Work on the main copy, its tests and the watch over its health go on.

The product has all that one main copy needs. A new live home can be started in private with `./eii up --entry hold`; the same process passes every check and is then opened with `./eii up --entry wait`. The public entry in front of it answers in its own closed form when the copy behind it does not answer.

## Decision

1. **One copy serves.** Visitors reach the main copy, through the fixed entry on port 8088, and no other copy of any release. No program, no start of the computer and no hand step gives them another one: not a second copy of the same release, not an earlier release of the new design, and never the earlier design.
2. **The copy that was checked is the copy that serves.** The process that passes the checks and the paced hour is the one that visitors get. Its process number and start time are compared before and after the handover. A main copy that was started again is checked again before the entry opens to it.
3. **The safe stop has two parts.** *The entry refuses.* When the main copy does not answer, or the route does not hold, and no part of the answer has gone out yet, the entry answers with status 503 and one closed reason (`entry_upstream_unavailable`, `entry_route_unavailable`, `remote_exposure_required`, `remote_host_missing`). It shows no map, no figure and nothing of an earlier answer. When the answer has begun, the entry ends it unfinished and puts nothing in its place. A refusal holds for that one request, not for the next. *Lead 1 closes the forwarder.* This happens at once when any wrong answer is found, also when it stands among refusals or among right answers. The address then gives nothing, and the forwarder stays closed until item 5 is met.
4. **The watch looks and writes.** A program asks the entry and the main copy at short intervals and writes down what it finds. It starts, stops and moves nothing. Being slow is written down and stops nothing.
5. **The way back to the map is a repair and a hand.** Lead 1 opens the main copy again after its cause is known and its checks are green. Until then it is an open incident, with its first and last minute written down.
6. **The handover.** It follows decisions 0205 and 0228. When the forwarder has closed and its address refuses a connection, lead 1 takes the live home that served before down with its own tool, because its entry holds port 8088. Then the waiting entry of the main copy takes the port. The forwarder opens only after that entry has named the checked release on the loopback address. From the minute at which the forwarder closes, the page before is not opened again: when a later step fails, a busy port included, the address stays closed until the main copy is repaired. Until that minute a step that fails leaves the present page in place, as decision 0265 item 10 says.
7. **The staged copy is evidence.** The product asks a running staged copy of the same release at each start of the live one and at each `expose_public`. It has a route of its own that only its private port uses, no forwarder that visitors reach names it, and it is stopped when it is not needed as evidence.
8. **What is shown before the handover,** each result with its time: (a) the handover was rehearsed on stand-ins and spare ports; (b) the main copy was stopped once and started again; (c) with the server behind it ended, the entry answers 503 with its closed reason and no other copy answers: shown with the real entry program and the real rules of the route on spare ports, because the process of item 2 is not ended for a trial; (d) lead 1 has looked at what the computer starts by itself, at the saved commands, at the switch tool and at the settings of the forwarder, and wrote down which copy each one names: none leads the public address to another copy; (e) the forwarder names the entry and not the private port; (f) the way back of item 5 was gone through once from its first to its last step, with its time: on the main copy itself the stop, the asking of the staged copy, the start and the checks, together with (b) and before the paced hour; and with the real entry program on spare ports the server that ends, the closed answer, the closed forwarder, the server that is back and checked, and the opening by hand to the same release. (c) and (f) are shown at the latest before the forwarder opens.

   The spare ports are set in the trial by name; everything else in the entry and its route is the real program. The rehearsal on the real forwarders and the approval of the switch tool that decision 0228 items 4 and 6 ask for stay as they are. These trials show what was seen in them, and not that no later program could ever do otherwise.

   Ruling L-7307 item 1 (e) asks for a proven way back to the release before. This record sets (a) to (f) in its place for the time of this record. That needs the ruling's own word: the written words of the observer and of the advisor on this record name item 1 (e), and lead 1 records them as a ruling. Without that ruling, or with one of (a) to (f) missing, the handover stops.
9. **At the handover and in the first hour** lead 1 checks through the public address which release answers, that a wrong host and a wrong origin are refused, and one whole way of a visitor in each language.
10. **A planned change to a later release is not a recovery.** It follows the complete checklist of decision 0071. When it fails after visitors were given it, items 3 and 5 hold.
11. **The end.** This record does not end by itself, and not by the finish of slice S11. It ends only by a later decision of its own, made after slice S11 is finished and when the main copy is functional and stable. Until then it stays in force. That decision says whether a second copy, a way to it and a notice come, and after which trial.

## Consequences

- A fault can interrupt an individual request. Visitors may receive a short JSON refusal, an interrupted response or no application response. The entry supplies no explanatory page. A page in both languages at the entry is a task of the next update.
- During the handover the address gives nothing for the time between the closing and the opening of the forwarder. That time is measured and written down.
- After a restart of the computer visitors get no map until lead 1 has started the staged copy and the main copy, checked them and opened the address by hand, one after the other. A start by the computer itself can only try a private start, and without a running staged copy the product refuses the live one. This is said to the owner.
- The memory and the time that a second copy takes are free for the main copy, its tests and the next improvements. The tools of a second copy, of the notice and of moving between them stay as they are, unused. Nothing is removed.

## Alternatives

- **Keep the second copy and the notice of decision 0265.** Set aside by the owner's order until the later decision of item 11.
- **Point the forwarder at the private port of the main copy.** Rejected again, as in decision 0205: the entry's rules for hosts, origins and requests would be passed by.
- **Open the page before when the handover fails.** Rejected: visitors would be led back to the earlier design, which the owner's order excludes.

## Change triggers and rollback

An answer from another copy, a forwarder that names another port than that of the entry, or a fault that ends in neither the closed answer nor a closed forwarder stops the handover, or is an incident when it is seen afterwards. The finish of slice S11 changes nothing by itself. This record ends only by the later decision of item 11. Another order of the owner is recorded in such a decision, and that decision alone says whether and when the points of decision 0265 item 10 come back.

## Sources

- The owner's order of 28 December 2026, 06:51 Qatar time, recorded by the advisor; decisions 0071, 0082, 0205, 0228 and 0265; ruling L-7307.
- `scripts/operations/activation.py`, `deploy.py`, `entry.py`, `evidence.py` and `remote.py`; document 13, "The second order" and "Request rules".
