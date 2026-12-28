# Decision 0288: A newer release may warm beside the serving one, for its own handover only

| | |
|---|---|
| Status | Proposed, 2026-12-28. It takes effect with the written word of the observer and of the advisor, after an independent read by another maker and one rehearsal. It approves no release |
| Date | 2026-12-28 |
| Owner | Lead 1 |
| Scope | Every planned change to a later release while [decision 0283](0283-one-main-copy-and-a-closed-answer.md) is in force |
| Amends | Decision 0283 item 6, for a planned change: the new main copy starts, is checked and waits for the port while the earlier one still serves. The rest of the order stays: the public connection closes, the earlier home is taken down whole, the new entry takes the port, and only then the connection opens |
| Does not amend | Decision 0283 items 1, 2, 3, 5 and 7: one copy serves, the copy that was checked is the one that serves, a fault ends in the closed answer, and the way back is repair and hand. The complete checklist of decision 0071. The memory floors. Any check, test, limit or code |
| Purpose | Bring a repair live without closing the address for the length of a start |
| Read first | Decision 0283 items 1, 6, 7 and 10; decision 0205 items 1 to 5 |

## Context

A planned change that starts the next release only after closing the address keeps it closed for the whole start. Starting it privately beside the serving copy shortens that closure to the time of the handover itself. How long the handover takes is shown by the rehearsal of item 7 and written down; no number is promised here.

## Decision

1. **Private until checked.** The newer release starts in a new live home of its own, on the loopback and held closed. No forwarder, no route that visitors reach and no saved command names it before it has passed its checks.
2. **One map at every moment.** Visitors reach the serving copy until the handover, and after it the new one. At no moment do two copies answer them.
3. **A failure before the change changes nothing.** The new copy is ended, and the serving one goes on untouched. The failure and its cause are written down.
4. **The earlier copy ends inside the change.** Lead 1 closes the public connection and proves it closed. Then the start program takes the earlier home down whole, its entry and its server, proves that the port is free, and lets the new entry take it. Only after that the connection opens again. So no earlier copy runs when visitors return. From the moment its home is down it is no standby and no way back, also when the new one fails: then the address stays closed, and the way back is repair and hand, as decision 0283 item 7 says. Until step 6 has succeeded, the only saved command that may still target the earlier copy is the log-on start whose present target decision 0205 item 5 expressly retains; after step 6 no saved command targets it, and none opens visitors to it or serves as a way back. Before that moment the earlier copy is untouched, and the connection may open to it again.
5. **Nothing heavy beside it.** No build, whole test, load or second start runs beside this start. The memory floors are read before it begins and hold while it runs. When a floor is reached, the new copy is the one that is ended. Lead 1 reads the memory before the start and at every look of item 6 and writes it down. A reading that does not come when it is due counts as a floor that is reached: lead 1 ends the new copy and writes down the gap.
6. **The serving copy is watched meanwhile.** Its answers and its health are written down from before the start until the change. Lead 1 runs this watch. A slow answer is written down and ends nothing. When the serving copy stops answering, or a look does not come when it is due, lead 1 ends the new copy and writes down the gap. This holds until the public connection closes for the change.
7. **One rehearsal first.** Before the first use lead 1 goes through it once with stand-ins and the real entry program on spare ports: a new copy that passes; one that fails before the change; one that stops after the public connection has closed and before the new entry opens, once with the earlier home still up and once with it down; and one that fails after the change. The interrupted cases show that the connection stays closed until it is known which copy stands, that an earlier copy whose home is down serves no visitor again, that the stop and its cause are written down, and that the new copy is repaired, checked and opened by hand. The read of that rehearsal belongs to the evidence of the first use.

## Consequences

- For the length of a start two live copies and the staged copy use the memory of the computer together. If the floors do not allow it, the change is made with the address closed, as decision 0283 has it.
- The visitors of the serving copy can feel the start as slower answers.

## Alternatives

- **Close the address for the length of the start.** Simpler, and stays possible at any time. Not chosen as the rule, because each repair would cost visitors the whole length of a start.
- **Keep the earlier copy running as a way back.** Rejected: decision 0283 excludes recovery by another copy.

## Change triggers and rollback

A visitor who is answered by two copies, a forwarder that names the new copy before its checks, or an earlier copy that still runs when the connection opens after the change stops the use of this record until its cause is repaired. It ends with decision 0283.

## Sources

- Decisions 0071, 0205 and 0283; the observer's conditions of 28 December 2026.
