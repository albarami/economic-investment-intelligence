import { expect, it } from 'vitest';
import cases from '../fixtures/period-rules.json';
import { completeInput, factId, registryFrom } from '../fixtures/facts';
import {
  answerAccepted,
  catalogue,
  PERIOD_PATTERNS,
  periodMatches,
} from '../../src/brief/catalogue';

function acceptsPeriod(rule: string, period: string) {
  const input = completeInput();
  input.facts[0]!.fact.period = period;
  const slot = {
    name: 'reading',
    metric_key: 'people',
    unit: 'count',
    geography_role: 'national',
    period_rule: rule,
    allowed_provenance: ['public'],
    breakdown: 'none',
  };
  catalogue.claims.push({ key: 'sample_period', slots: [slot] });
  try {
    return answerAccepted(
      {
        catalogueVersion: catalogue.version,
        accountingPassed: true,
        subject: 'area',
        componentKey: 'foundation_note',
        claimKey: 'sample_period',
        props: [],
        directive: null,
        slots: [
          {
            name: 'reading',
            factId: factId(0),
            provenance: 'public',
            metric: 'people',
          },
        ],
      },
      registryFrom(input),
    );
  } finally {
    catalogue.claims.pop();
  }
}

it('has exactly the Python period rules', () => {
  expect(PERIOD_PATTERNS).toBeDefined();
  expect(Object.keys(PERIOD_PATTERNS).sort()).toEqual(
    Object.keys(cases.valid).sort(),
  );
});
for (const [rule, valid] of Object.entries(cases.valid)) {
  it(`fully matches ${rule} over shared generated cases`, () => {
    expect(acceptsPeriod(rule, valid)).toBe(true);
    expect(acceptsPeriod(rule, valid + '\n')).toBe(false);
    expect(periodMatches(rule, valid)).toBe(true);
    for (const value of [
      ...Object.values(cases.valid).filter((value) => value !== valid),
      ...cases.invalid,
    ]) {
      expect(periodMatches(rule, value), JSON.stringify(value)).toBe(false);
    }
  });
}
it.each(['unknown', 'toString', '__proto__', ''])(
  'refuses unknown period rule %s',
  (rule) => {
    expect(() => acceptsPeriod(rule, '2024')).not.toThrow();
    expect(acceptsPeriod(rule, '2024')).toBe(false);
    expect(periodMatches(rule, '2024')).toBe(false);
  },
);
