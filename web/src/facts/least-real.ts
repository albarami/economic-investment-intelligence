/**
 * Least-real class from a fact's own input classes.
 * Public is more real than synthetic, which is more real than simulated.
 * User input is ignored. An empty list, an unknown class, or only user
 * input is a refusal value.
 */
export type ReleaseClass = 'public' | 'synthetic' | 'simulated';

export type LeastRealReason =
  'invalid input classes' | 'release input class required';

export type LeastRealResult =
  | { readonly kind: 'class'; readonly value: ReleaseClass }
  | { readonly kind: 'refused'; readonly reason: LeastRealReason };

const REALNESS = ['public', 'synthetic', 'simulated'] as const;

const ADMITTED = new Set<string>([...REALNESS, 'user_input']);

function rank(item: string): number {
  return REALNESS.indexOf(item as ReleaseClass);
}

/** Least-real release class. Ignores user_input. Refuses an unusable list. */
export function leastReal(inputClasses: readonly string[]): LeastRealResult {
  if (inputClasses.length === 0) {
    return { kind: 'refused', reason: 'invalid input classes' };
  }
  for (const item of inputClasses) {
    if (!ADMITTED.has(item)) {
      return { kind: 'refused', reason: 'invalid input classes' };
    }
  }
  let least: ReleaseClass | undefined;
  for (const item of inputClasses) {
    const place = rank(item);
    const next = place < 0 ? undefined : REALNESS[place];
    if (next === undefined) continue;
    if (least === undefined || place > rank(least)) least = next;
  }
  if (least === undefined) {
    return { kind: 'refused', reason: 'release input class required' };
  }
  return { kind: 'class', value: least };
}
