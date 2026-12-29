// @vitest-environment jsdom
/**
 * S3-T12 box 12: the commerce register's establishment points. Invented rows
 * only. Each plant puts a wage, a labour or residence detail, a Simulated
 * figure or a Synthetic figure other than the permitted employee count on a
 * point, a label or a card, and each is refused.
 */
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { layerEntry } from '../../src/stage/layers/registry';
import type {
  CompanyCardRow,
  LayerFeature,
  LayerPayload,
} from '../../src/stage/layers/payload';
import { CompanyCard } from '../../src/views/CompanyCard';
import { text, type StringKey } from '../../src/i18n';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
} from '../fixtures/facts';
import { layerRegistry, layerSourceRow } from '../fixtures/layer-registry';
import { basePayload, plain } from '../fixtures/layers';
import { pressFeature } from '../fixtures/press';
import type { Provenance } from '../../src/facts/registry';

afterEach(() => {
  cleanup();
});

const POINT = factId(0);
const FEATURE_ID = 'company_points:invented0aleph00';

function registry(provenance: Provenance = 'public') {
  return layerRegistry([
    {
      id: POINT,
      metric: 'register_company_point',
      table: 'pub_register_company',
      provenance,
      unit: 'calendar_date',
      sourceIds: ['src_register'],
    },
  ]);
}

function point(overrides: Partial<LayerFeature> = {}): LayerFeature {
  return {
    feature_id: FEATURE_ID,
    metric_key: 'register_company_point',
    provenance: 'public',
    fact_id: POINT,
    subject: 'business',
    geometry_kind: 'point',
    source_id: 'src_register',
    position: [51.5, 25.3],
    ...overrides,
  };
}

function card(overrides: Partial<CompanyCardRow> = {}): CompanyCardRow {
  return {
    feature_id: FEATURE_ID,
    row_id: 'company-invented0aleph00',
    fields: [
      {
        key: 'establishment_nationality',
        segments: [plain('Invented nationality')],
      },
    ],
    employee_count: {
      state: 'absent',
      reason_key: 'protected_not_in_public_release',
    },
    ...overrides,
  };
}

function payload(
  feature: LayerFeature = point(),
  cards: readonly unknown[] = [card()],
): LayerPayload {
  return basePayload({
    layers: [
      {
        key: 'company_points',
        visible: true,
        source_chain_fact_id: POINT,
        source_id: 'src_register',
        features: [feature],
      },
    ],
    company_cards: cards as readonly CompanyCardRow[],
    sources: [
      {
        sourceId: 'src_register',
        attribution: [plain('Sample register credit')],
        retrievalDate: '2024-03-14',
        publisher: [plain('Sample Publisher')],
        datasetOrPage: 'Sample register page',
        licenceOrTerms: 'Terms recorded for this sample',
      },
    ],
  });
}

describe('company_points layer', () => {
  it('is implemented as a non-hero points layer over pub_register_company', () => {
    const entry = layerEntry('company_points');
    expect(entry?.implemented).toBe(true);
    expect(entry?.hero).toBe(false);
    expect(entry?.table).toBe('pub_register_company');
    expect(entry?.layerTypes).toEqual(['ScatterplotLayer']);
    expect(entry?.metricKeys).toEqual(['register_company_point']);
  });

  it('accepts a clean point and draws it as a scatterplot point', () => {
    const result = acceptPayload(payload(), registry());
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    const layer = result.draw.layers.find((l) => l.key === 'company_points');
    expect(layer?.layerType).toBe('ScatterplotLayer');
    expect(layer?.marks).toEqual([FEATURE_ID]);
    expect(layer?.labels).toEqual([]);
  });

  for (const language of ['en', 'ar'] as const) {
    it(`a tap opens the company card with the count absent and its reason (${language})`, () => {
      const view = render(
        <PublicLayers
          payload={payload()}
          language={language}
          registry={registry()}
          onOpenChain={() => undefined}
        />,
      );
      expect(view.container.querySelector('[data-part="company-card"]')).toBe(
        null,
      );
      // The point has no published name, so no button: a press chooses it.
      expect(
        view.container.querySelector(`[data-feature="${FEATURE_ID}"]`),
      ).toBeNull();
      pressFeature(FEATURE_ID);
      const shown = view.container.querySelector('[data-part="company-card"]');
      expect(shown).toBeTruthy();
      expect(shown?.textContent).toContain('Invented nationality');
      const count = shown?.querySelector('[data-field="employee_count"]');
      expect(count?.getAttribute('data-state')).toBe('absent');
      expect(count?.getAttribute('data-reason')).toBe(
        'protected_not_in_public_release',
      );
      // Never a zero, and no numeral outside the Fact chip family.
      expect(count?.textContent ?? '').not.toMatch(/[0-9٠-٩۰-۹]/u);
      expect((count?.textContent ?? '').trim().length).toBeGreaterThan(0);
    });
  }
});

const PLANTS: Record<string, () => ReturnType<typeof acceptPayload>> = {
  wage_on_card: () =>
    acceptPayload(
      payload(point(), [
        card({
          fields: [{ key: 'wage', segments: [plain('Invented wage')] }],
        }),
      ]),
      registry(),
    ),
  wage_bill_word_on_point: () =>
    acceptPayload(
      payload(point({ words: { wage_bill: 'Invented bill' } })),
      registry(),
    ),
  wage_metric_on_point: () =>
    acceptPayload(payload(point({ metric_key: 'wage' })), registry()),
  occupation_on_card: () =>
    acceptPayload(
      payload(point(), [
        card({
          fields: [
            { key: 'occupation', segments: [plain('Invented occupation')] },
          ],
        }),
      ]),
      registry(),
    ),
  residence_label_on_point: () =>
    acceptPayload(
      payload(point({ label_key: 'residence_municipality' })),
      registry(),
    ),
  simulated_point: () =>
    acceptPayload(payload(point({ provenance: 'simulated' })), registry()),
  simulated_fact_bound: () => acceptPayload(payload(), registry('simulated')),
  synthetic_fact_other_than_employee_count: () =>
    acceptPayload(payload(), registry('synthetic')),
  synthetic_point: () =>
    acceptPayload(payload(point({ provenance: 'synthetic' })), registry()),
  employee_count_figure_on_card: () =>
    acceptPayload(
      payload(point(), [
        {
          ...card(),
          employee_count: { state: 'released', value: 7 },
        },
      ]),
      registry(),
    ),
  zero_beside_absent_count: () =>
    acceptPayload(
      payload(point(), [
        {
          ...card(),
          employee_count: {
            state: 'absent',
            reason_key: 'protected_not_in_public_release',
            value: 0,
          },
        },
      ]),
      registry(),
    ),
  attached_detail_on_card: () =>
    acceptPayload(
      payload(point(), [{ ...card(), attached: 'Invented attached' }]),
      registry(),
    ),
};

describe('company_points plants', () => {
  for (const [name, run] of Object.entries(PLANTS)) {
    it(`refuses ${name}`, () => {
      const result = run();
      expect(result.ok).toBe(false);
    });
  }
});

// Review round 2. F1: the card is closed at every nesting level.
const NATIONALITY = {
  key: 'establishment_nationality',
  segments: [plain('Invented nationality')],
};

function cardWith(overrides: Record<string, unknown>): unknown {
  return { ...card(), ...overrides };
}

function fieldWith(overrides: Record<string, unknown>): unknown {
  return cardWith({ fields: [{ ...NATIONALITY, ...overrides }] });
}

function segmentWith(overrides: Record<string, unknown>): unknown {
  return fieldWith({
    segments: [{ ...plain('Invented nationality'), ...overrides }],
  });
}

const NESTED_PLANTS: Record<string, unknown> = {
  nested_wage_key_in_field: fieldWith({ wage: 'Invented wage' }),
  nested_unknown_key_in_field: fieldWith({ note: 'Invented note' }),
  nested_wage_key_in_segment: segmentWith({ wage: 'Invented wage' }),
  nested_unknown_key_in_segment: segmentWith({ note: 'Invented note' }),
  nested_object_as_segment_text: segmentWith({
    text: { wage: 'Invented wage' },
  }),
  nested_object_as_segment_kind: segmentWith({
    kind: { wage: 'Invented wage' },
  }),
  nested_object_as_row_id: cardWith({ row_id: { wage: 'Invented wage' } }),
  nested_object_as_feature_id: cardWith({
    feature_id: { wage: 'Invented wage' },
  }),
  text_beside_segments: fieldWith({ text: 'Invented text' }),
  text_instead_of_segments: cardWith({
    fields: [{ key: 'establishment_nationality', text: 'Invented text' }],
  }),
  segments_not_a_list: fieldWith({ segments: { wage: 'Invented wage' } }),
  field_without_segments: fieldWith({ segments: [] }),
  fields_not_a_list: cardWith({
    fields: { key: 'establishment_nationality', wage: 'Invented wage' },
  }),
  field_not_an_object: cardWith({ fields: ['wage'] }),
  unknown_segment_kind: segmentWith({ kind: 'wage' }),
};

describe('company_points nested plants', () => {
  for (const [name, planted] of Object.entries(NESTED_PLANTS)) {
    it(`refuses ${name}`, () => {
      const result = acceptPayload(payload(point(), [planted]), registry());
      expect(result.ok).toBe(false);
      if (result.ok) return;
      expect(result.code).toBe('wage_or_synthetic_id');
    });
  }
});

// The same closure on the point: every value a string, the position a pair.
const POINT_PLANTS: Record<string, Record<string, unknown>> = {
  nested_object_as_point_source: { source_id: { wage: 'Invented wage' } },
  nested_object_as_point_identifier: {
    feature_id: { wage: 'Invented wage' },
  },
  nested_object_in_point_position: {
    position: [51.5, 25.3, { wage: 'Invented wage' }],
  },
  nested_object_as_point_position: { position: { wage: 'Invented wage' } },
};

describe('company_points nested point plants', () => {
  for (const [name, planted] of Object.entries(POINT_PLANTS)) {
    it(`refuses ${name}`, () => {
      const feature = { ...point(), ...planted } as unknown as LayerFeature;
      const result = acceptPayload(payload(feature), registry());
      expect(result.ok).toBe(false);
      if (result.ok) return;
      expect(result.code).toBe('wage_or_synthetic_id');
    });
  }
});

describe('company_points card shape', () => {
  it('refuses a card list that is not a list', () => {
    const planted = payload();
    (planted as unknown as { company_cards: unknown }).company_cards = {
      wage: 'Invented wage',
    };
    const result = acceptPayload(planted, registry());
    expect(result.ok).toBe(false);
  });

  it('refuses a numeral in a plain segment of a card field', () => {
    const result = acceptPayload(
      payload(point(), [segmentWith({ text: 'Invented 7' })]),
      registry(),
    );
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.code).toBe('numeral_in_plain_segment');
  });
});

// F2: a card reference binds a fact of the registry (rules 7 and 23).
const FIELD_FACT = factId(1);
const ABSENT_FACT = factId(5);
const FIELD_TEXT = 'Invented 7';

function referenceCard(
  recordId: string,
  value: string = FIELD_TEXT,
  referenceKind: string = 'published_text',
): unknown {
  return fieldWith({
    segments: [{ kind: 'reference', referenceKind, value, recordId }],
  });
}

function fieldRegistry(
  spec: Partial<{
    metric: string;
    table: string;
    provenance: Provenance;
    unit: string;
    value: string;
  }> = {},
) {
  return layerRegistry([
    {
      id: POINT,
      metric: 'register_company_point',
      table: 'pub_register_company',
      unit: 'calendar_date',
      sourceIds: ['src_register'],
    },
    {
      id: FIELD_FACT,
      metric: spec.metric ?? 'register_company_point',
      table: spec.table ?? 'pub_register_company',
      provenance: spec.provenance ?? 'public',
      unit: spec.unit ?? 'published_text',
      // The fixture types a count; a published text is a string value.
      value: (spec.value ?? FIELD_TEXT) as unknown as number,
    },
  ]);
}

describe('company_points card references', () => {
  it('accepts a reference bound to a Public fact of the register table', () => {
    const result = acceptPayload(
      payload(point(), [referenceCard(FIELD_FACT)]),
      fieldRegistry(),
    );
    expect(result.ok).toBe(true);
  });

  const UNBOUND: Record<string, () => ReturnType<typeof acceptPayload>> = {
    absent_fact_id: () =>
      acceptPayload(
        payload(point(), [referenceCard(ABSENT_FACT)]),
        fieldRegistry(),
      ),
    feature_id_as_record: () =>
      acceptPayload(
        payload(point(), [referenceCard(FEATURE_ID)]),
        fieldRegistry(),
      ),
    no_registry: () =>
      acceptPayload(payload(point(), [referenceCard(FIELD_FACT)])),
    fact_of_another_table: () =>
      acceptPayload(
        payload(point(), [referenceCard(FIELD_FACT)]),
        fieldRegistry({ table: 'pub_place' }),
      ),
    fact_of_another_metric: () =>
      acceptPayload(
        payload(point(), [referenceCard(FIELD_FACT)]),
        fieldRegistry({ metric: 'wage' }),
      ),
    synthetic_fact: () =>
      acceptPayload(
        payload(point(), [referenceCard(FIELD_FACT)]),
        fieldRegistry({ provenance: 'synthetic' }),
      ),
    value_differs_from_its_fact: () =>
      acceptPayload(
        payload(point(), [referenceCard(FIELD_FACT, 'Invented 8')]),
        fieldRegistry(),
      ),
    kind_differs_from_its_fact: () =>
      acceptPayload(
        payload(point(), [referenceCard(FIELD_FACT, FIELD_TEXT)]),
        fieldRegistry({ unit: 'count' }),
      ),
  };
  for (const [name, run] of Object.entries(UNBOUND)) {
    it(`refuses a card reference: ${name}`, () => {
      expect(run().ok).toBe(false);
    });
  }

  it('names the missing chain when the fact id is absent', () => {
    const result = UNBOUND.absent_fact_id!();
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.code).toBe('incomplete_source_chain');
  });
});

// Round 4: a point's fact_id resolves through the fact registry to the
// register table and the layer's own metric, as a card reference does.
describe('company_points point fact', () => {
  const POINT_FACT: Record<string, () => ReturnType<typeof acceptPayload>> = {
    absent_fact_id: () =>
      acceptPayload(payload(point({ fact_id: ABSENT_FACT })), registry()),
    fact_of_another_table: () =>
      acceptPayload(
        payload(),
        layerRegistry([
          {
            id: POINT,
            metric: 'register_company_point',
            table: 'pub_place',
            unit: 'calendar_date',
          },
        ]),
      ),
    fact_of_another_metric: () =>
      acceptPayload(
        payload(),
        layerRegistry([
          {
            id: POINT,
            metric: 'landmark_name',
            table: 'pub_register_company',
            unit: 'calendar_date',
          },
        ]),
      ),
    no_fact_id: () => {
      const bare = point();
      delete bare.fact_id;
      return acceptPayload(payload(bare), registry());
    },
    empty_fact_id: () =>
      acceptPayload(payload(point({ fact_id: '' })), registry()),
    no_registry: () => acceptPayload(payload()),
  };
  for (const [name, run] of Object.entries(POINT_FACT)) {
    it(`refuses a point: ${name}`, () => {
      expect(run().ok).toBe(false);
    });
  }

  it('names the missing chain when the point fact is absent', () => {
    const result = POINT_FACT.absent_fact_id!();
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.code).toBe('incomplete_source_chain');
  });

  for (const name of ['fact_of_another_table', 'fact_of_another_metric']) {
    it(`names the measure on a named feature: ${name}`, () => {
      const result = POINT_FACT[name]!();
      expect(result.ok).toBe(false);
      if (result.ok) return;
      expect(result.code).toBe('measure_on_named_feature');
    });
  }
});

describe('company_points overlay', () => {
  it('draws every establishment point at one size and one neutral colour', async () => {
    const { overlayFor, COMPANY_POINT_RADIUS_PX } =
      await import('../../src/stage/layers/overlay');
    const { boundaryColor } = await import('../../src/stage/layers/ramp');
    const overlay = overlayFor(payload(), null, registry()) as unknown as {
      _props: {
        layers: {
          id: string;
          props: {
            getRadius: unknown;
            radiusUnits: string;
            getFillColor: () => unknown;
          };
        }[];
      };
    };
    const layer = overlay._props.layers.find(
      (item) => item.id === 'company_points:ScatterplotLayer',
    );
    expect(layer?.props.getRadius).toBe(COMPANY_POINT_RADIUS_PX);
    expect(layer?.props.radiusUnits).toBe('pixels');
    expect(layer?.props.getFillColor()).toEqual(boundaryColor());
  });
});

describe('specific commerce guards', () => {
  it.each([
    ['wage_bill_word_on_point', 'wage_or_synthetic_id'],
    ['occupation_on_card', 'wage_or_synthetic_id'],
    ['residence_label_on_point', 'wage_or_synthetic_id'],
    ['simulated_point', 'not_public'],
    ['simulated_fact_bound', 'not_public'],
    ['employee_count_figure_on_card', 'wage_or_synthetic_id'],
    ['zero_beside_absent_count', 'wage_or_synthetic_id'],
    ['attached_detail_on_card', 'wage_or_synthetic_id'],
  ] as const)('specific reason for %s', (name, code) => {
    expect(PLANTS[name]!()).toEqual({ ok: false, code });
  });

  function renderPoints(language: 'en' | 'ar', data = payload()) {
    return render(
      <PublicLayers
        language={language}
        payload={data}
        registry={registry()}
        onOpenChain={() => undefined}
      />,
    ).container;
  }

  it.each(['en', 'ar'] as const)(
    'shows the published source credit in %s',
    (language) => {
      const credit = renderPoints(language).querySelector(
        '[data-credit="company_points"]',
      );
      expect(credit?.getAttribute('data-source')).toBe('src_register');
      expect(credit?.getAttribute('data-retrieved')).toBe('2024-03-14');
      expect(credit?.textContent).toContain('Sample register credit');
      expect(
        credit?.querySelector('[data-credit-field="source-publisher"]')
          ?.textContent,
      ).toBe('Sample Publisher');
    },
  );

  it('missing match withholds the card', () => {
    const data = payload(point(), [card({ feature_id: 'different' })]);
    const view = renderPoints('en', data);
    pressFeature(FEATURE_ID);
    const panel = view.querySelector('[data-part="feature-panel"]');
    expect(panel?.getAttribute('data-layer')).toBe('company_points');
    expect(view.querySelector('[data-part="company-card"]')).toBeNull();
  });

  it('separates the two field lists', () => {
    const company = card();
    const row = {
      ...company,
      fields: [
        ...company.fields,
        { key: 'trade_name', segments: [plain('Tower only')] },
      ],
    };
    const view = render(
      <CompanyCard
        language="en"
        row={row}
        employeeCount={row.employee_count}
      />,
    );
    const field = (key: string) =>
      view.container.querySelector(`[data-field="${key}"]`);
    expect(field('trade_name')).toBeNull();
    expect(field('establishment_nationality')?.textContent).toContain(
      'Invented nationality',
    );
    view.rerender(<CompanyCard language="en" row={row} />);
    expect(field('trade_name')?.textContent).toBe('Tower only');
    expect(field('establishment_nationality')).toBeNull();
    expect(field('employee_count')).toBeNull();
  });

  it('keeps tower cards free of a commerce count', () => {
    const row = card();
    const { container } = render(<CompanyCard language="en" row={row} />);
    const shown = container.querySelector('[data-part="company-card"]');
    expect(shown?.getAttribute('data-row')).toBe(row.row_id);
    expect(shown?.querySelector('[data-field="employee_count"]')).toBeNull();
  });
});

// Non-null fields in release order for the two validator-checked examples
// from invented_register_cards. Both have null branches. Keep cells as text.
const ESTABLISHMENT = {
  name_ar: 'INVENTED-منشأة',
  name_en: 'INVENTED-Company 7',
  establishment_type: 'INVENTED-establishment_type',
  establishment_subtype: 'INVENTED-establishment_subtype',
  legal_form: 'INVENTED-legal_form',
  business_type: 'INVENTED-business_type',
  business_category: 'INVENTED-business_category',
  classification: 'INVENTED-classification',
  registration_status: 'INVENTED-registration_status',
  registration_issue_date: '2024-01-02',
  registration_expiry_date: '2027-01-03',
  licence_status: 'INVENTED-licence_status',
  licence_issue_date: '2024-02-04',
  licence_expiry_date: '2027-02-05',
  municipality: 'INVENTED-municipality',
  zone: '03',
  lon: '1.5',
  lat: '1.5',
  registration_number: '0/000',
  tax_registered: 'yes',
  tax_registration_number: 'INVENTED-tax-6',
  tax_classification_year: '2025',
  tax_type: 'INVENTED-tax_type',
  capital_qar: '0',
  establishment_nationality: 'INVENTED-establishment_nationality',
  street_number: '04',
  building_number: 'INVENTED-5',
  establishment_type_ar: 'INVENTED-establishment_type_ar',
  establishment_subtype_ar: 'INVENTED-establishment_subtype_ar',
  legal_form_ar: 'INVENTED-legal_form_ar',
  classification_ar: 'INVENTED-classification_ar',
  registration_status_ar: 'INVENTED-registration_status_ar',
  licence_status_ar: 'INVENTED-licence_status_ar',
  municipality_ar: 'INVENTED-municipality_ar',
  district_en: 'INVENTED-district_en',
  district_ar: 'INVENTED-district_ar',
  block_en: '06',
  block_ar: '07',
  establishment_nationality_ar: 'INVENTED-establishment_nationality_ar',
  registered_cell: '619058741356527615',
  source_id: 'biz_register',
};
const CENTRE = {
  name_ar: 'INVENTED-مركز',
  name_en: 'INVENTED-Centre',
  licence_status: 'INVENTED-status',
  lon: '2.0',
  lat: '2.0',
  registration_number: '00000',
  registered_address: 'INVENTED-Tower 9',
  event: 'INVENTED-notice',
  notice_expiration_date: '2026-05-06',
  registered_cell: '619059012610555903',
  source_id: 'fc_register/file',
};

function publishedCard(
  row: typeof ESTABLISHMENT | typeof CENTRE,
  registrationRow = card().row_id,
) {
  const tableName = 'pub_register_company';
  const sourceId = row.source_id;
  const rowId = card().row_id;
  const facts = [
    makeBinding({
      fact: makeFact({
        fact_id: POINT,
        unit: 'calendar_date',
        value: '2024-03-14',
      }),
      metricKey: point().metric_key,
    }),
  ];
  const fields = Object.entries(row).map(([key, value], index) => {
    if (!/\d/u.test(value)) return { key, segments: [plain(value)] };
    const recordId =
      'f_' + 'a'.repeat(30) + index.toString(16).padStart(2, '0');
    const referenceKind = 'published_text';
    const owner = key === 'registration_number' ? registrationRow : rowId;
    facts.push(
      makeBinding({
        metricKey: point().metric_key,
        fact: makeFact({
          fact_id: recordId,
          value,
          unit: referenceKind,
          reliability: 'not_applicable',
          geography: { kind: 'public', public_code: `feature:${owner}:${key}` },
        }),
      }),
    );
    return {
      key,
      segments: [{ kind: 'reference', referenceKind, value, recordId }],
    };
  });
  const data = payload(point({ source_id: sourceId }), [cardWith({ fields })]);
  data.layers[0]!.source_id = sourceId;
  const source = makeSource({
    sourceId,
    datasetOrPage: data.sources[0]!.datasetOrPage,
  });
  data.sources[0] = {
    ...layerSourceRow(source),
    attribution: data.sources[0]!.attribution,
  };
  const input = completeInput();
  const bound = registryFrom({
    ...input,
    facts,
    tables: [{ releaseId: makeFact().release_id, tableName }],
    lineages: [makeLineage({ tableName, sourceIds: [sourceId] })],
    sources: [source],
  });
  return { data, bound };
}

describe('published company card', () => {
  for (const language of ['en', 'ar'] as const) {
    const identity = 'ROW-abcdefghijklmnopabcd';
    it.each([
      [ESTABLISHMENT.registration_number, false],
      [identity, true],
      ['ROW-abc', false],
      [identity + 'a', false],
      [identity.slice(0, -1) + 'q', false],
      ['x' + identity, false],
    ] as const)(
      `labels the full registration value %s in ${language}`,
      (value, isRow) => {
        const { data, bound } = publishedCard({
          ...ESTABLISHMENT,
          registration_number: value,
        });
        const { container } = render(
          <PublicLayers
            payload={data}
            language={language}
            registry={bound}
            onOpenChain={() => undefined}
          />,
        );
        pressFeature(FEATURE_ID);
        const field = container.querySelector(
          '[data-field="registration_number"]',
        );
        const numberLabel =
          language === 'ar' ? 'رقم التسجيل' : 'Registration number';
        const rowLabel =
          language === 'ar'
            ? 'معرّف الصف في السجل (رقم التسجيل غير متاح)'
            : 'Register row ID (registration number unavailable)';
        const label = field?.querySelector('[data-label]')?.textContent?.trim();
        expect(label).toBe(isRow ? rowLabel : numberLabel);
        expect(label).not.toBe(isRow ? numberLabel : rowLabel);
        expect(field?.textContent).toBe(`${label} ${value}`);
      },
    );

    for (const row of [ESTABLISHMENT, CENTRE]) {
      it(`renders every held field of ${row.source_id} in ${language}`, () => {
        const { data, bound } = publishedCard(row);
        expect(acceptPayload(data, bound).ok).toBe(true);
        const opened: string[] = [];
        const { container } = render(
          <PublicLayers
            payload={data}
            language={language}
            registry={bound}
            onOpenChain={(id) => opened.push(id)}
          />,
        );
        expect(container.textContent).not.toContain(row.registration_number);
        pressFeature(FEATURE_ID);
        const shown = container.querySelector('[data-part="company-card"]')!;
        const fields = [...shown.querySelectorAll('[data-field]')];
        expect(fields.map((field) => field.getAttribute('data-field'))).toEqual(
          [...Object.keys(row), 'employee_count'],
        );
        for (const [key, value] of Object.entries(row)) {
          const field = shown.querySelector(`[data-field="${key}"]`)!;
          const labelKey =
            key === 'establishment_nationality'
              ? 'layers.company.nationality'
              : (`layers.company.${key}` as StringKey);
          const label = text(language, labelKey);
          expect(label).toMatch(
            language === 'ar' ? /\p{Script=Arabic}/u : /[A-Za-z]/u,
          );
          expect(field.querySelector('[data-label]')?.textContent?.trim()).toBe(
            label,
          );
          expect(field.textContent).toBe(`${label} ${value}`);
          if (!/\d/u.test(value)) continue;
          const chip = field.querySelector('[data-fact-chip="value"]')!;
          expect(chip.textContent).toBe(value);
          fireEvent.click(chip);
          expect(opened.at(-1)).toBe(chip.getAttribute('data-fact-id'));
        }
        const outside = container.cloneNode(true) as Element;
        outside.querySelector('[data-field="registration_number"]')!.remove();
        expect(outside.textContent).not.toContain(row.registration_number);
        shown
          .querySelectorAll('[data-fact-chip]')
          .forEach((chip) => chip.remove());
        expect(shown.textContent).not.toMatch(/\p{Nd}/u);
        expect(fields.at(-1)?.textContent).toBe(
          text(language, 'layers.company.employees_absent'),
        );
      });
    }
  }

  it.each([
    'person_name',
    'person_name_ar',
    'person_name_en',
    'owner_name',
    'owner_name_ar',
    'owner_name_en',
  ])('excludes person key %s from payload and direct card', (key) => {
    const field = { key, segments: [plain('INVENTED-private')] };
    expect(
      acceptPayload(payload(point(), [fieldWith(field)]), registry()),
    ).toEqual({
      ok: false,
      code: 'wage_or_synthetic_id',
    });
    const row = { ...card(), fields: [...card().fields, field] };
    const { container } = render(
      <CompanyCard
        language="en"
        row={row}
        employeeCount={row.employee_count}
      />,
    );
    expect(container.textContent).toContain('Invented nationality');
    expect(container.textContent).not.toContain('INVENTED-private');
  });

  it.each([
    ['card', cardWith({ unlisted: 'INVENTED' })],
    ['field', fieldWith({ unlisted: 'INVENTED' })],
  ])('refuses an unlisted property on the %s', (_target, planted) => {
    expect(acceptPayload(payload(point(), [planted]), registry())).toEqual({
      ok: false,
      code: 'wage_or_synthetic_id',
    });
  });

  it('rejects registration bound to another company', () => {
    const { data, bound } = publishedCard(CENTRE);
    expect(acceptPayload(data, bound).ok).toBe(true);
    const other = publishedCard(CENTRE, 'company-invented-other');
    expect(acceptPayload(data, other.bound)).toEqual({
      ok: false,
      code: 'measure_on_named_feature',
    });
  });
});

it('refuses a card moved onto a different point', () => {
  const { data, bound } = publishedCard(CENTRE);
  expect(acceptPayload(data, bound).ok).toBe(true);
  data.company_cards![0]!.feature_id = 'company_points:other';
  expect(acceptPayload(data, bound)).toEqual({
    ok: false,
    code: 'measure_on_named_feature',
  });
});

it('displays only segmented commerce values even when invoked directly', () => {
  const row = {
    ...card(),
    fields: [{ key: 'establishment_nationality', text: 'INVENTED 7' }],
  };
  const { container } = render(
    <CompanyCard language="en" row={row} employeeCount={row.employee_count} />,
  );
  expect(container.textContent).not.toContain('INVENTED 7');
});

it('refuses a registration reference reused as another field', () => {
  const { data, bound } = publishedCard(CENTRE);
  expect(acceptPayload(data, bound).ok).toBe(true);
  const field = data.company_cards![0]!.fields.find(
    (item) => item.key === 'registration_number',
  )!;
  field.key = 'zone';
  expect(acceptPayload(data, bound)).toEqual({
    ok: false,
    code: 'measure_on_named_feature',
  });
});

it('withholds a direct commerce field with a digit in a plain segment', () => {
  const row = card({
    fields: [
      { key: 'establishment_nationality', segments: [plain('INVENTED ٧')] },
    ],
  });
  const { container } = render(
    <CompanyCard language="ar" row={row} employeeCount={row.employee_count} />,
  );
  expect(container.textContent).not.toContain('INVENTED ٧');
});
