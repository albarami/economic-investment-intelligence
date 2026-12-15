// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import fixture from '../fixtures/company-rank-claims.json';
import {
  catalogue,
  companyRecordRefusal,
  subjectAllows,
  type CompanyRankRecord as RecordBindings,
} from '../../src/brief/catalogue';
import { factKind } from '../../src/brief/subject';
import type { FactRegistry } from '../../src/facts/registry';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  registryFrom,
} from '../fixtures/facts';

const original = [...catalogue.claims];
beforeEach(() => {
  catalogue.claims.push(
    ...fixture.claims.map(
      ({ claim_key, template_en, template_ar, ...row }) => ({
        ...row,
        key: claim_key,
        fields: [
          ['template_en', template_en],
          ['template_ar', template_ar],
        ],
      }),
    ),
  );
});
afterEach(() => {
  cleanup();
  catalogue.claims.splice(0, catalogue.claims.length, ...original);
});

function sample() {
  const metrics = [
    'company_fit_rank',
    'company_rank_best',
    'company_rank_worst',
    'establishment_nationality',
    'rank_criterion_weight',
  ];
  const input = {
    ...completeInput(),
    facts: metrics.map((metric, index) =>
      makeBinding({
        metricKey: metric,
        fact: makeFact({
          fact_id: factId(index),
          unit: index < 3 ? 'rank' : index === 3 ? 'published_text' : 'ratio',
          value: index === 3 ? 'Invented criterion' : 1,
          period: '2024',
          geography: { kind: 'public' },
        }),
      }),
    ),
  };
  const slot = (index: number, name: string) => ({
    name,
    factId: factId(index),
    metric: metrics[index]!,
    provenance: 'public' as const,
  });
  const record: RecordBindings = {
    firm_fit_rank: [slot(0, 'rank')],
    rank_stability: [slot(1, 'best'), slot(2, 'worst')],
    criteria: [{ valueId: factId(3), weightId: factId(4) }],
  };
  for (const slot of [...record.firm_fit_rank, ...record.rank_stability]) {
    expect(factKind(slot.metric), slot.metric).toBe('rank');
  }
  expect(
    subjectAllows('register_company', 'public', input.facts[3]!.metricKey),
  ).toBe(true);
  return { input, record };
}

async function renderRecord(
  record: RecordBindings,
  registry: FactRegistry,
  language: 'en' | 'ar',
) {
  const { CompanyRankRecord } = await vi.importActual<
    typeof import('../../src/views/CompanyRankRecord')
  >('../../src/views/CompanyRankRecord');
  return render(
    <CompanyRankRecord
      record={record}
      registry={registry}
      language={language}
      onOpen={() => {}}
    />,
  );
}

it.each(['en', 'ar'] as const)(
  'renders record templates with chips, criteria and weights in %s',
  async (language) => {
    const { input, record } = sample();
    const registry = registryFrom(input);
    expect(companyRecordRefusal(record, registry)).toBeNull();
    const view = await renderRecord(record, registry, language);
    expect(view.container.querySelectorAll('[data-fact-chip]')).toHaveLength(5);
    expect(
      view.container
        .querySelector('[data-component="register_company_list"]')
        ?.getAttribute('dir'),
    ).toBe(language === 'ar' ? 'rtl' : 'ltr');
    expect(
      view.container.querySelector('[data-template="rank_stability"]')
        ?.textContent,
    ).toContain(language === 'ar' ? 'يتراوح الترتيب' : 'Rank ranges');
  },
);

it.each([
  ['stability', 'COMPANION_MISSING'],
  ['key', 'RECORD_KEYS'],
  ['missing-rank', 'RECORD_KEYS'],
  ['template', 'RECORD_TEMPLATE'],
  ['template-subject', 'RECORD_TEMPLATE'],
  ['template-slots', 'RECORD_TEMPLATE'],
  ['slot-metric', 'RECORD_SLOT'],
  ['slot-provenance', 'RECORD_SLOT'],
  ['rank-missing', 'RECORD_SLOT'],
  ['slots', 'RECORD_SLOT'],
  ['criteria', 'RANK_CRITERIA'],
  ['value', 'RANK_CRITERION_FACT'],
  ['weight', 'RANK_CRITERION_FACT'],
  ['class', 'RANK_CRITERION_PROVENANCE'],
  ['unit', 'RANK_WEIGHT_UNIT'],
  ['weight-metric', 'RANK_WEIGHT_METRIC'],
  ['rank-class', 'SUBJECT_PROVENANCE'],
  ['lineage', 'RANK_CRITERION_FACT'],
] as const)(
  'withdraws the entire record for %s with %s',
  async (plant, code) => {
    const { input, record } = sample();
    if (plant === 'stability') record.rank_stability = [];
    else if (plant === 'key') Object.assign(record, { unexpected: [] });
    else if (plant === 'missing-rank')
      Reflect.deleteProperty(record, 'firm_fit_rank');
    else if (plant === 'template') catalogue.claims.splice(original.length, 1);
    else if (plant === 'template-subject')
      Object.assign(catalogue.claims[original.length] as object, {
        subject: 'area',
      });
    else if (plant === 'template-slots')
      Object.assign(catalogue.claims[original.length] as object, {
        slots: null,
      });
    else if (plant === 'slot-metric') record.firm_fit_rank[0]!.metric = 'other';
    else if (plant === 'slot-provenance')
      record.firm_fit_rank[0]!.provenance = 'synthetic';
    else if (plant === 'rank-missing')
      record.firm_fit_rank = [
        { ...record.firm_fit_rank[0]!, factId: factId(8) },
      ];
    else if (plant === 'slots') record.firm_fit_rank = [];
    else if (plant === 'criteria') record.criteria = [];
    else if (plant === 'value')
      record.criteria = [{ valueId: factId(8), weightId: factId(4) }];
    else if (plant === 'weight')
      record.criteria = [{ valueId: factId(3), weightId: factId(8) }];
    else if (plant === 'weight-metric')
      input.facts[4]!.metricKey = 'forecast_backtest_error';
    else if (plant === 'unit') input.facts[4]!.fact.unit = 'count';
    else if (plant === 'lineage')
      input.facts[3]!.fact.lineage_ref = 'lin_missing';
    else {
      const index = plant === 'rank-class' ? 0 : 3;
      // A resolved chain of the other class isolates the Public-only guard.
      input.facts[index]!.fact.provenance = 'synthetic';
      input.facts[index]!.fact.input_classes = ['synthetic'];
      const existing = registryFrom(input);
      const reg = {
        resolve: (id: string) => {
          if (id !== factId(index)) return existing.resolve(id);
          const ready = registryFrom(sample().input).resolve(id);
          return ready.status === 'ready'
            ? { ...ready, binding: input.facts[index]! }
            : ready;
        },
        directionReferencers: () => [],
      };
      expect(companyRecordRefusal(record, reg)).toBe(code);
      return;
    }
    const registry = registryFrom(input);
    expect(() => companyRecordRefusal(record, registry)).not.toThrow();
    expect(companyRecordRefusal(record, registry)).toBe(code);
    const view = await renderRecord(record, registry, 'en');
    expect(view.container.querySelector('[data-fact-chip]')).toBeNull();
  },
);

it('withdraws a record without a template in the selected language', async () => {
  const { input, record } = sample();
  const claim = catalogue.claims[original.length] as {
    fields: [string, string][];
  };
  claim.fields = claim.fields.filter(([key]) => key !== 'template_ar');
  const registry = registryFrom(input);
  expect(companyRecordRefusal(record, registry)).toBeNull();
  const rendered = renderRecord(record, registry, 'ar');
  await expect(rendered).resolves.toBeDefined();
  const view = await rendered;
  expect(view.container.querySelector('[data-fact-chip]')).toBeNull();
});

it('has no record template before its family is supplied', async () => {
  const { recordTemplate } = await import('../../src/brief/catalogue');
  expect(recordTemplate?.('firm_fit_rank', 'en')).toBe(
    fixture.claims[0]!.template_en,
  );
  catalogue.claims.splice(0, catalogue.claims.length, ...original);
  expect(() => recordTemplate('firm_fit_rank', 'en')).not.toThrow();
  expect(recordTemplate('firm_fit_rank', 'en')).toBeNull();
});

for (const index of [0, 1, 2]) {
  it.each(['synthetic', 'simulated'] as const)(
    `refuses one non-Public rank input at ${index}: %s`,
    (provenance) => {
      const { input, record } = sample();
      const existing = registryFrom(input);
      const registry = {
        resolve: (id: string) => {
          const ready = existing.resolve(id);
          return id === factId(index) && ready.status === 'ready'
            ? {
                ...ready,
                binding: {
                  ...ready.binding,
                  fact: { ...ready.binding.fact, provenance },
                },
              }
            : ready;
        },
        directionReferencers: () => [],
      };
      expect(companyRecordRefusal(record, registry)).toBe('SUBJECT_PROVENANCE');
    },
  );
}

it('refuses generic rank with the Python subject refusal code', () => {
  const { input, record } = sample();
  const claim = catalogue.claims[original.length] as {
    slots: { metric_key: string }[];
  };
  claim.slots = claim.slots.map((slot) => ({ ...slot, metric_key: 'rank' }));
  input.facts[0]!.metricKey = 'rank';
  record.firm_fit_rank[0]!.metric = 'rank';
  expect(companyRecordRefusal(record, registryFrom(input))).toBe(
    'SUBJECT_UNIT',
  );
});

it.each(['period', 'breakdown'] as const)(
  'refuses a single company-rank %s mismatch',
  (field) => {
    const { input, record } = sample();
    expect(companyRecordRefusal(record, registryFrom(input))).toBeNull();
    if (field === 'period') input.facts[0]!.fact.period = '2024-03';
    else Object.assign(input.facts[0]!, { breakdown: 'sex' });
    expect(companyRecordRefusal(record, registryFrom(input))).toBe(
      'RECORD_SLOT',
    );
  },
);

it('refuses an unknown carried period rule', () => {
  const { input, record } = sample();
  expect(companyRecordRefusal(record, registryFrom(input))).toBeNull();
  const claim = catalogue.claims[original.length] as {
    slots: { period_rule: string }[];
  };
  // Replace the slots array so the imported fixture remains unchanged.
  claim.slots = claim.slots.map((slot) => ({
    ...slot,
    period_rule: 'unknown',
  }));
  expect(companyRecordRefusal(record, registryFrom(input))).toBe('RECORD_SLOT');
});

for (const [index, code] of [
  [0, 'RECORD_SLOT'],
  [3, 'RANK_CRITERION_FACT'],
  [4, 'RANK_CRITERION_FACT'],
] as const) {
  it(`checks matching lineage identifiers on company input ${index}`, async () => {
    const { default: cases } =
      await import('../fixtures/lineage-identifiers.json');
    for (const [identifiers, expected] of [
      [cases.valid, null],
      [cases.invalid, code],
    ] as const) {
      for (const lineage of identifiers) {
        const { input, record } = sample();
        input.facts[index]!.fact.lineage_ref = lineage;
        input.lineages.push({
          ...input.lineages[0]!,
          lineageId: lineage,
          factId: factId(index),
        });
        const registry = registryFrom(input);
        // A complete matching row isolates the catalogue grammar from chain gaps.
        expect(registry.resolve(factId(index)).status).toBe('ready');
        expect(companyRecordRefusal(record, registry), lineage).toBe(expected);
      }
    }
  });
}
