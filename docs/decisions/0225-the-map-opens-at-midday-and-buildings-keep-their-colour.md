# Decision 0225: The map opens at midday and buildings keep their colour

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 11](../11_DESIGN_DIRECTION.md), the two values of `--eii-map-building`, and DES-207 for the zoom from which sunlight and shadows fall on raised buildings; [document 10](../10_FRONTEND.md), the clock control of S3-T16, for the hour at which the clock stands when the page opens and after Reset, and for the light on a building |
| Does not amend | Which buildings cast a shadow and their cap ([decision 0048](0048-the-shadow-clock-serves-every-area.md)), the heights and their sources, the words of the two language files, any credit, any other token, DES-16, the camera, the layer registry, the satellite and photorealistic views |
| Purpose | Show every building in its own colour at every hour of the clock, and open the page in daylight |
| Read first | Document 11, DES-53, DES-57 and DES-207; document 10, FE-143 and the clock control of S3-T16 |

## Context

On 24 December 2026 lead 1 looked at the buildings of the real release on a local copy. Every building was a solid black block, in both themes. Four causes were in the code and two more came out of a trial:

- The clock started at midnight and Reset returned to it, so the page opened with the sun below the horizon.
- The light of the clock was the sun alone. A face that the sun did not reach received no light at all, and the shadow of the library is black at 200 of 255.
- The raised buildings were filled with the boundary colour, not with `--eii-map-building` at 0.9 opacity as DES-57 says.
- Buildings were raised at every zoom, where DES-57 keeps them flat below zoom 14.
- The shadow pass of the sun darkened the data layers too, so a zone under a shadow no longer had the colour of its key.
- Every building of the country was handed to the renderer again on each move of the map.

The night layer and its key are shown only while the sun is down. A page that opens at midday therefore needs a rule for that layer.

## Decision

1. **A building takes its own token.** Raised buildings and the flat footprints of the basemap are filled with `--eii-map-building` at 0.9 opacity. No colour value stands in the code of a layer. Without the token on the page a raised building takes the dark value of document 11 and a flat footprint keeps the colour of the basemap flavour. The light of items 3 and 4 falls on raised buildings; a flat footprint has the token alone.
2. **The two values of the token.** Dark `#828A96` (before `#364252`), light `#545350` (before `#D3CFC7`). No channel is above 235 (DES-16). The dark value is light enough for a roof to be seen on the land and over the two darkest colours of the five-class ramp; the light value is dark enough for a roof to keep 3:1 against the light land at midday, when it is brightest.
3. **The light on a building has three values.** An even light of intensity 1, of which a face keeps three quarters, so that no face is black. A weak light from straight above of intensity 0.5, which casts no shadow and parts a roof from its walls at night and at dusk. A shadow of the sun that is black at 0.25, so that a shaded face keeps three quarters of its lit colour. A building does not shine: the sun adds at most 0.45 of the colour to a face turned to it.
4. **The sun below the horizon.** It casts no shadow and lights no building. The even light and the light from above stay at every hour.
5. **Only a building casts or takes the shadow.** No other layer is drawn into the shadow of the sun and none takes it. A data layer keeps the colour of its key at every hour, with buildings and shadows on. The light of every other layer is unchanged.
6. **Flat below zoom 14.** Below zoom 14 the basemap shows the footprints flat and no raised building is handed to the renderer; a move there builds no building layer. From zoom 14 the buildings are raised, each time the zoom crosses. The note keeps "Heights are estimates." at every zoom; the sentences on shadows are shown only where shadows are, so not while the sun stands below the horizon of the centre of the view.
7. **Only the buildings in view are raised,** with shadows on or off. A building whose top reaches into a tilted view from beyond its edge counts as in view, by its own height at the widest pitch of the map. A move that changes the buildings in view hands over the new ones, also when the shadows are off and when the casting buildings are the same.
8. **The page opens at midday.** The clock stands at midday of its day when the page opens, and Reset returns it there: input, slider, light and sky together.
9. **The night layer.** While the visitor has set no hour, choosing "Night-time radiance" puts the clock at midnight, where that layer and its key are shown; choosing another layer, or none, puts it back at midday. An hour that the visitor set stays through every choice of a layer until Reset, also a Reset while the map restarts. Text in the field that is no hour is not an hour that the visitor set: the clock keeps the hour it has. The clock still moves light and sky only: no figure, stored hour, payload or request changes with it.

## Consequences

On an invented street in software rendering, at 1440 by 900 and at 390 by 844, the measured bounds hold at midnight, midday and dusk in both themes: every channel of a roof, of the wall turned to the sun, of the wall turned away and of a shaded face is at least half the channel of the token; a roof against the land is at least 3:1; a wall against its roof at least 1.2:1; a flat footprint against the land at least 1.5:1. The smallest values measured were 3.64:1 for a roof against the land (light theme, midday) and 1.24:1 for a wall against its roof (light theme, dusk, the wall turned to the sun).

In the light theme a building is now a dark grey on the light land, where it was a light grey before; the bound of 3:1 against that land is met with little room, 3.64 at the least. In the dark theme a roof at midday is a light blue-grey, never white.

A street name over a flat footprint keeps its halo in the colour of the land, so its contrast against its halo is unchanged. Against the fill of the footprint itself, without the halo, it is lower than before in both themes, because the footprint is now seen against the land.

With twenty thousand invented buildings and a tenth of them in view, the first picture after the heights arrive no longer waits for every building: below zoom 14 none is built, and from zoom 14 only those in view.

The real release, a real phone and a native graphics card are not shown by this record. A change of one of the three values of the light, or of the token, needs the measured bounds again.
