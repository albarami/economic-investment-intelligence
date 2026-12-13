/**
 * Public context families deferred from the shipped catalogue. The lab's
 * parity check follows the shipped catalogue, so a deferred family is left
 * out of it only while it is named here, cites the decision item that defers
 * it, and none of its catalogue entries ships (L-5282).
 *
 * The deferred entries themselves are not copied: they are read from the
 * product tests' existing deferral record, the C37 fixture catalogue of the
 * S3-T14 re-cut (decision 0169 item 2).
 */
import type { catalogue as shippedCatalogue } from '../../src/brief/catalogue';

type Catalogue = typeof shippedCatalogue;

/** The product tests' record of the C37 entries left out of the release. */
export const DEFERRED_ENTRIES_FILE =
  'product/tests/fixtures/public_context_c37.json';

/** Family -> the card it renders and the item of decision 0169 deferring it. */
export const DEFERRED_FAMILIES: ReadonlyMap<
  string,
  { card: string; item: number }
> = new Map([['venue_busyness', { card: 'C37', item: 2 }]]);

const ENTRY_KEY = /^\s*- (claim|component|fragment)_key: (\S+)\s*$/gm;

/** Every `kind:key` the deferral record holds, sorted. */
export function deferredCatalogueKeys(
  entries: Record<string, string>,
): string[] {
  const keys: string[] = [];
  for (const text of Object.values(entries))
    for (const match of text.matchAll(ENTRY_KEY))
      keys.push(`${match[1]}:${match[2]}`);
  return keys.sort();
}

function decisionItem(decision: string, item: number): string | null {
  const line = decision
    .split('\n')
    .find((text) => text.startsWith(`${item}. `));
  return line ?? null;
}

/**
 * Closed problems: `deferred-shipped` when a deferred entry is in the shipped
 * catalogue; `not-deferred-by-0169` when the list or the record holds
 * anything decision 0169 does not defer.
 */
export function deferralProblems(
  shipped: Catalogue,
  families: ReadonlyMap<string, { card: string; item: number }>,
  entries: Record<string, string>,
  decision: string,
): string[] {
  const problems = new Set<string>();
  if (!decision.startsWith('# Decision 0169:'))
    problems.add('not-deferred-by-0169');
  for (const [family, { card, item }] of families) {
    const text = decisionItem(decision, item);
    if (
      text === null ||
      !text.includes(`no ${card} card`) ||
      !DEFERRED_ENTRIES_FILE.endsWith(`_${card.toLowerCase()}.json`) ||
      family.length === 0
    )
      problems.add('not-deferred-by-0169');
  }
  const keys = deferredCatalogueKeys(entries);
  if (keys.length === 0) problems.add('not-deferred-by-0169');
  for (const key of keys)
    if (!families.has(key.slice(key.indexOf(':') + 1)))
      problems.add('not-deferred-by-0169');
  for (const family of families.keys())
    if (!keys.some((key) => key.endsWith(`:${family}`)))
      problems.add('not-deferred-by-0169');
  const shippedKeys = new Set([
    ...shipped.claims.map((entry) => `claim:${entry.key}`),
    ...shipped.components.map((entry) => `component:${entry.key}`),
    ...shipped.fragments.map((entry) => `fragment:${entry.key}`),
  ]);
  for (const key of keys)
    if (shippedKeys.has(key)) problems.add('deferred-shipped');
  return [...problems].sort();
}
