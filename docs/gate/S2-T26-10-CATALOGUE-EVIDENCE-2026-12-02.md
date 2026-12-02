# S2-T26 box 10 · Retained catalogue evidence

Decision 0064 item 22 requires the lead to confirm each source’s export address and byte bound from publisher metadata and to establish that the live build reads the source. S7-T25 uses the resulting benchmarks.

| Source | What the retained records establish | What they leave open |
|---|---|---|
| Comtrade | Saved responses matched their receipt hashes and sizes. Returned row counts were below the requested per-call record cap. | The per-call limit measures records. The calculated size of a hypothetical full response does not establish a publisher byte bound. Live activation requires separate evidence. |
| World Development Indicators | The catalogue matrix marks the combined size-or-count field as answered. Its source URL field was empty and the download lookup returned a rate-limit response. | Selected bulk export address and publisher byte bound. |
| UNCTAD FDI | The metadata lookups returned missing-resource responses. | Selected bulk export address and publisher byte bound. |
| IMF World Economic Outlook | The publisher’s entire-dataset card and its page metadata identify the same workbook. Neither states its byte size. | Publisher byte bound. The observed address alone does not establish a live build read. |
| ILOSTAT Qatar | The table of contents gives per-indicator record counts. | Selected labour-series bulk export address and publisher byte bound. |

### Collection controls

The retained receipt check found that the saved catalogue response bodies for each source fit its configured allowance. The collector checks robots permission for the requested path before entering its exchange loop. Inside the loop it checks the publisher host and forbidden URLs, then sends the request. On a redirect it assigns the next URL and continues that loop. On an HTTP error without a redirect it reads at most the remaining allowance and sets the truncation flag to false. These observations support an observed storage limit. They do not establish robots permission for every redirect destination or completeness of an error response at the allowance boundary.

### Independent review question

Which statements above follow from the supplied catalogue extracts, recorded receipt checks and collector control flow? Identify any overstatement and cite the precise field or branch that disproves it. Assess export address, publisher byte bound and actual live-build read separately for each source. State which missing evidence would allow the lead to close the criterion. Limit the read to the supplied evidence.
