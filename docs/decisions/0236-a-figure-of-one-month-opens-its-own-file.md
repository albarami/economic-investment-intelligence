# Decision 0236: A figure of one month opens its own file

| | |
|---|---|
| Status | Proposed, 2026-12-25. It takes effect when lead 1 accepts it and this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | [Document 03](../03_DATA_CONTRACTS.md), "Mounted Public transport (S3-T24)", the lineage projection, and [document 10](../10_FRONTEND.md) FE-137, each for the figures of `pub_night_lights` only |
| Does not amend | [Document 07](../07_ECONOMIC_METHODS.md) card C36 and MTH-109, the check of the whole chain, the rule of the family parent, the population card, the rule by which a satellite pixel counts in one cell, the terms of any source |
| Purpose | Let a visitor who checks a night-lights figure see the one file it came from, and not take a spot without a value for a dark place |
| Read first | Document 07, card C36; document 03, "Mounted Public transport (S3-T24)"; document 10, FE-137 |

## Context

On the live release, as lead 1 read it, "Method and source" of the night-lights key opens the value of one month and lists the files of all the months of the release. Card C36 says that the value of one month rests on the source of that month. A visitor who checks the figure cannot see which file it came from.

By the same reading, more than half of the small cells of the map have no value, because the satellite sees more coarsely than the grid. The page draws nothing there, which is right, and says nothing about it, which misleads.

## Decision

1. The source chain of a figure of `pub_night_lights`, opened from a card, a story answer, the layer or its key, names the file of the figure's own month, with its own hash and date. The credits of the layer name the same file for the month drawn, and no other month. Only the files of the same family for another month are left out: `ntl_blackmarble/` and one segment. Every other contributor of the table stays, in its order, but may not stand as the named source of a row. A release whose rows carry the bare word `ntl_blackmarble` keeps that word. The file is read from the chain and from the row; no key is built from the month.
2. The whole chain is checked first, as before: every file of the table, its credit, the comparison with the rows of the release and the rule of the family parent. The complete credits of the first layer read stay in the process, outside the outgoing keys, and reach the mounted comparison even when a later read is clean. For every file of the table, including other months and other contributors, the mount compares all three credit fields with the verified registry and checks for a displaced child over that complete list before admitting any Fact. A night layer with features and no complete first-read list refuses. A broken or lost file of another month refuses the figure with the same status, code and message as before.
3. A figure whose own month stands neither as a file of the family nor under the bare word has no source. It is refused with the closed reason `source_missing`. No other month stands in for it, and a row of the layer that names the file of another month or another contributor is not drawn. Its named source must be its own cited monthly file or the cited bare family word.
4. The population card keeps all its files. Its figures are loaded together, and that is a question of its own.
5. The night-lights key says, directly after its caveat, in both forms of the key and in both languages: "A blank spot has no published value here. That does not mean it is dark." In Arabic: "البقعة الفارغة ليست لها قيمة منشورة هنا، ولا يعني ذلك أنها مظلمة." The sentence shows whenever the key shows, names no rule and no code, and holds no number. A row without a value gives no cell, no figure and no class; a published zero is a value and is drawn.

## Consequences

Values, identifiers, periods, units, classes and every other layer and card stay as they were. A page that holds a card of one month and the layer of another opens each figure with its own file, because each answer is loaded by its own call with one month in it. The new Arabic text waits for the signature of a native reader. The rule by which a satellite pixel counts in one cell is unchanged and waits for a decision of its own.
