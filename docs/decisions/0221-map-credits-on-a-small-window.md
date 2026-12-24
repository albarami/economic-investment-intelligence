# Decision 0221: Map credits on a small window

| | |
|---|---|
| Status | Ordered by lead 1, 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 10](../10_FRONTEND.md) FE-139 and [document 04](../04_PUBLIC_DATA_PACK.md) PUB-110 only |
| Does not amend | FE-60, the opening, other map modes, exports, the evidence drawer or the Trust centre |
| Purpose | Leave room to draw an area on a phone while keeping every map credit within one press |
| Read first | Document 10, S3-T10 Public opening implementation and FE-60, document 04, Licences and attribution, and [decision 0207](0207-the-lit-opening.md) item 4 |

## Context

On 24 December 2026 lead 1 saw the credit box cover the whole visible map and the drawing control in both languages in the guided story on a local copy of the real release. At 390 by 844 pixels the plain strip still took about 218 of the 424 visible map pixels in English and 276 in Arabic. A press meant to place a corner landed on the strip.

## Decision

1. This change applies only to the open map in the mounted area views, including the guided story. A large window matches `(min-width: 768px) and (min-height: 501px)`. Every other window is small. If the browser cannot answer, show the large layout.
2. In a small window keep the OpenStreetMap and Protomaps line and the words of the Open Database License (ODbL) visible on the map. When another credit is due, put Map credits beside them in the strip. One press opens the complete list, starting with the same line and licence. Keep the order, wording, links and reference chips. Shorten or omit no credit. Follow the sources present in the release, including its own footprint datasets, and remove each credit with its layer.
3. If a source requires its notice on the map itself, keep that notice in the strip. Each such exception needs its own evidence from the source's terms.

## Consequences

Lead 1 read the following terms on 24 December 2026. The OpenStreetMap guideline at `osmfoundation.org/wiki/Licence/Attribution_Guidelines` says “The attribution format should not require individuals to interact with the map or produced work to see the attribution.” It also says “the user must still be able to find the licence information if they look for it”. The arrangement meets those words because both the credit and the licence remain visible without a press.

For the other sources, lead 1 judges that the full list one press away is reasonable on a phone. The BY 4.0 legal code at `creativecommons.org`, 3(a)(2), allows compliance “in any reasonable manner based on the medium, means, and context”. ODbL 1.0 at `opendatacommons.org`, 4.3, calls for a notice “reasonably calculated to make any Person” exposed to the work aware. Neither text specifies a phone panel. Lead 1's judgement carries no publisher approval and offers no legal advice.

The build's advisor read the buildings part of `docs.overturemaps.org/attribution` in full. Lead 1 read only part of it. The advisor reported ODbL for the theme and separate notices for the sources of the footprints.

A large window keeps every credit in view. The opening under decision 0207 item 4, the satellite and photorealistic modes, exports, the evidence drawer and the Trust centre keep their existing treatment.
