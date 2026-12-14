import { readFileSync } from 'node:fs';
import path from 'node:path';
import { expect, it } from 'vitest';
import { catalogue } from '../../src/brief/catalogue';
import {
  DEFERRED_FAMILIES,
  deferralProblems,
  deferredCatalogueKeys,
  DEFERRED_ENTRIES_FILE,
} from './deferred';

const decision = readFileSync(
  path.resolve('../docs/decisions/0169-besttime-card-after-go-live.md'),
  'utf8',
);
const entries = JSON.parse(
  readFileSync(path.resolve('..', DEFERRED_ENTRIES_FILE), 'utf8'),
) as Record<string, string>;

it('S3-T21 the deferred list holds exactly the C37 family that decision 0169 defers, and none of it ships', () => {
  expect([...DEFERRED_FAMILIES.keys()]).toEqual(['venue_busyness']);
  expect(deferredCatalogueKeys(entries)).toEqual([
    'claim:venue_busyness',
    'component:venue_busyness',
    'fragment:venue_busyness',
  ]);
  expect(
    deferralProblems(catalogue, DEFERRED_FAMILIES, entries, decision),
  ).toEqual([]);
});

it('S3-T21 plant: a deferred C37 entry back in the shipped catalogue fails the guard', () => {
  const shipped = {
    ...catalogue,
    fragments: [
      ...catalogue.fragments,
      {
        key: 'venue_busyness',
        kind: 'headline',
        fields: [
          ['template_en', 'INVENTED headline'],
          ['template_ar', 'INVENTED headline'],
        ],
      },
    ],
  } as typeof catalogue;
  expect(
    deferralProblems(shipped, DEFERRED_FAMILIES, entries, decision),
  ).toContain('deferred-shipped');
});

it('S3-T21 plant: a family decision 0169 does not defer on the list fails the guard', () => {
  const widened = new Map([
    ...DEFERRED_FAMILIES,
    ['population_age_sex', { card: 'C38', item: 2 }],
  ]);
  expect(deferralProblems(catalogue, widened, entries, decision)).toContain(
    'not-deferred-by-0169',
  );
  const otherItem = new Map([['venue_busyness', { card: 'C37', item: 1 }]]);
  expect(deferralProblems(catalogue, otherItem, entries, decision)).toContain(
    'not-deferred-by-0169',
  );
  const extra = {
    ...entries,
    'fragments.yaml':
      entries['fragments.yaml'] + '  - fragment_key: night_lights\n',
  };
  expect(
    deferralProblems(catalogue, DEFERRED_FAMILIES, extra, decision),
  ).toContain('not-deferred-by-0169');
});
