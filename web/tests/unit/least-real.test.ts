import { describe, expect, it } from 'vitest';

import { leastReal } from '../../src/facts/least-real';

/**
 * Every non-empty subset of the three release classes, with and without
 * user_input. Orders vary so the least-real class is not always last.
 */
const LEAST_REAL_TABLE: readonly (readonly [readonly string[], string])[] = [
  [['public'], 'public'],
  [['user_input', 'public'], 'public'],
  [['synthetic'], 'synthetic'],
  [['synthetic', 'user_input'], 'synthetic'],
  [['simulated'], 'simulated'],
  [['user_input', 'simulated'], 'simulated'],
  [['synthetic', 'public'], 'synthetic'],
  [['public', 'user_input', 'synthetic'], 'synthetic'],
  [['public', 'simulated'], 'simulated'],
  [['simulated', 'user_input', 'public'], 'simulated'],
  [['synthetic', 'simulated'], 'simulated'],
  [['user_input', 'simulated', 'synthetic'], 'simulated'],
  [['public', 'synthetic', 'simulated'], 'simulated'],
  [['synthetic', 'public', 'user_input', 'simulated'], 'simulated'],
];

describe('leastReal', () => {
  it('returns the least-real class for every release subset', () => {
    const actual = LEAST_REAL_TABLE.map(([classes]) => {
      const result = leastReal(classes);
      return result.kind === 'class' ? result.value : result.reason;
    });
    expect(actual).toEqual(LEAST_REAL_TABLE.map(([, value]) => value));
  });

  it('refuses an empty class list', () => {
    expect(leastReal([])).toEqual({
      kind: 'refused',
      reason: 'invalid input classes',
    });
  });

  it('refuses an unknown class', () => {
    expect(leastReal(['foreign'])).toEqual({
      kind: 'refused',
      reason: 'invalid input classes',
    });
  });

  it('refuses an unknown class beside a release class', () => {
    expect(leastReal(['public', 'foreign'])).toEqual({
      kind: 'refused',
      reason: 'invalid input classes',
    });
  });

  it('refuses a list that holds only user_input', () => {
    expect(leastReal(['user_input'])).toEqual({
      kind: 'refused',
      reason: 'release input class required',
    });
  });
});
