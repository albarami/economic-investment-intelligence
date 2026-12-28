// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { resetArea } from '../../src/state/area-actions';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { overlayFor } from '../../src/stage/layers/overlay';
import type { LayerFeature } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import {
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
} from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import { basePayload, plain } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';

const annual = 'property_sales';
const monthly = 'residential_unit_sales';
const child = 'prop_resi_units/weekly-residential-units-sales-bulletin';
const rows = [
  [annual, 'INVENTED-use', '2025', 'qar_per_m2', 43, 5],
  [annual, 'INVENTED-use', '2024', 'qar_per_m2', 41, 3],
  [monthly, 'residential_unit', '2025-12', 'qar_per_m2', 53, 13],
  [monthly, 'residential_unit', '2025-11', 'qar', 610, 19],
  [monthly, 'unit_invented', '2025-12', 'qar_per_m2', 57, 17],
] as const;

function twoSeries(input: readonly (typeof rows)[number][] = rows) {
  const seriesKeys = [...new Set(input.map(([series]) => series))];
  const sources = seriesKeys.map((series) => {
    const sourceId = series === annual ? 'prop_sales' : child;
    return makeSource({
      sourceId,
      publisher: `INVENTED publisher ${sourceId}`,
      datasetOrPage: `INVENTED dataset ${sourceId}`,
      termsWords: `INVENTED terms ${sourceId}`,
      ...(series === monthly
        ? {
            licenceBasis: 'provider_terms' as const,
            termsReadOn: '2024-02-06',
            retrievalDate: '2024-04-23',
          }
        : {}),
    });
  });
  const features = input.map<LayerFeature>(([series, use, period], index) => ({
    feature_id: `INVENTED-sale-${index}`,
    series,
    class_group: use,
    ...(series === annual ? { year: period } : { month: period }),
    source_id: series === annual ? 'prop_sales' : child,
    metric_key: 'district_sale',
    fact_id: factId(index),
    deal_count_fact_id: factId(index + input.length),
    name_segments: [plain('INVENTED district')],
    subject: 'statistic',
    provenance: 'public',
    geometry_kind: 'fill',
    ring: [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ],
  }));
  const lineages = seriesKeys.map((series) =>
    makeLineage({
      lineageId: series,
      tableName: series === annual ? 'pub_property_sale' : 'pub_property_resi',
      sourceIds: [series === annual ? 'prop_sales' : child],
    }),
  );
  const releaseId = makeFact().release_id;
  const registry = registryFrom({
    releases: [{ releaseId }],
    sources,
    lineages,
    tables: lineages.map(({ tableName }) => ({ tableName, releaseId })),
    facts: input.flatMap(([series, , period, unit, value, count], index) => [
      makeBinding({
        metricKey: 'district_sale',
        fact: makeFact({
          fact_id: factId(index),
          period,
          unit,
          value,
          lineage_ref: series,
        }),
      }),
      makeBinding({
        metricKey: 'district_sale_count',
        fact: makeFact({
          fact_id: factId(index + input.length),
          period,
          unit: 'count',
          value: count,
          lineage_ref: series,
        }),
      }),
    ]),
  });
  const payload = basePayload({
    layers: [
      {
        ...basePayload().layers[0]!,
        key: 'property_prices',
        source_id: sources[0]!.sourceId,
        features,
      },
    ],
    sources: sources.map(layerSourceRow),
  });
  return { payload, registry, features };
}

afterEach(() => {
  cleanup();
  resetArea();
});

function mount(language: 'en' | 'ar', scene = twoSeries()) {
  const open = vi.fn();
  const view = render(
    <PublicLayers
      payload={scene.payload}
      registry={scene.registry}
      language={language}
      onOpenChain={open}
    />,
  );
  const panel = () =>
    view.container.querySelector('[data-part="feature-panel"]');
  const listed = () =>
    [...view.container.querySelectorAll('button[data-feature]')].map((b) =>
      b.getAttribute('data-feature'),
    );
  return { ...view, panel, open, listed };
}

for (const language of ['en', 'ar'] as const) {
  const ar = language === 'ar';
  const property = ar ? 'مبيعات العقارات' : 'Property sales';
  const residential = ar ? 'مبيعات الوحدات السكنية' : 'Residential unit sales';
  const type = ar ? 'وحدة سكنية' : 'Residential unit';
  const group = ar ? 'سلسلة المبيعات' : 'Sales series';

  it(`T2 shows the scope before property figures only in ${language}`, () => {
    const scene = twoSeries();
    scene.features[1]!.class_group = 'residential';
    const view = mount(language, scene);
    const scope = ar
      ? 'تُحتسب هنا مبيعات الأراضي الفضاء مع مبيعات المباني.'
      : 'Sales of empty land are counted here together with sales of buildings.';
    const beforeFigures = () => {
      const first = view.container.querySelector('[data-fact-chip]')!;
      expect(view.queryByText(scope)).not.toBeNull();
      expect(view.getByText(scope).compareDocumentPosition(first)).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
    };
    beforeFigures();
    fireEvent.click(view.getByRole('button', { name: 'INVENTED-use' }));
    beforeFigures();
    fireEvent.click(view.getByRole('button', { name: 'INVENTED district' }));
    expect(view.panel()).not.toBeNull();
    beforeFigures();
    fireEvent.click(view.getByRole('button', { name: residential }));
    expect(view.queryByText(scope)).toBeNull();
    fireEvent.click(view.getByRole('button', { name: property }));
    beforeFigures();
  });

  function expectSaleChain(
    view: ReturnType<typeof mount>,
    source: string,
    index: number,
  ) {
    const chain = view.container.querySelector('[data-part="layer-chain"]')!;
    const rows = chain.querySelectorAll('[data-part="source"]');
    expect(
      [...rows].map((row) =>
        row.querySelector('[data-record]')?.getAttribute('data-record'),
      ),
    ).toEqual([source]);
    const only = rows[0]!;
    expect(only.closest('[hidden]')).toBeNull();
    const chips = [...only.querySelectorAll('[data-fact-chip="reference"]')];
    const bulletin = source === child;
    const basis = bulletin ? 'provider_terms' : 'dataset';
    expect(
      only
        .querySelector('[data-component="source_credit"]')
        ?.getAttribute('data-licence-basis'),
    ).toBe(basis);
    expect(only.textContent).not.toContain(basis);
    expect(chips.map((chip) => chip.textContent)).toEqual([
      `INVENTED publisher ${source}`,
      `INVENTED terms ${source}`,
      bulletin
        ? ar
          ? '6 فبراير 2024'
          : 'February 6, 2024'
        : ar
          ? '12 يناير 2024'
          : 'January 12, 2024',
      bulletin
        ? ar
          ? '23 أبريل 2024'
          : 'April 23, 2024'
        : ar
          ? '14 مارس 2024'
          : 'March 14, 2024',
    ]);
    for (const chip of chips)
      expect(chip.getAttribute('data-record')).toBe(source);
    expect(chain.querySelector('[data-scope="lineage"]')).toBeNull();
    const button = chain.querySelector('[data-scope="layer"]')!;
    expect(button.hasAttribute('aria-expanded')).toBe(false);
    fireEvent.click(button);
    expect(view.open).toHaveBeenLastCalledWith(factId(index));
  }

  it(`lists only the chosen series credit and opens its price in ${language}`, () => {
    const view = mount(language);
    expectSaleChain(view, 'prop_sales', 0);
    fireEvent.click(view.getByRole('button', { name: residential }));
    expectSaleChain(view, child, 2);
    expect(view.open.mock.calls).toEqual([[factId(0)], [factId(2)]]);
  });

  it(`opens the only bulletin directly with its own credit in ${language}`, () => {
    const view = mount(language, twoSeries([rows[2]]));
    expectSaleChain(view, child, 0);
    expect(view.open.mock.calls).toEqual([[factId(0)]]);
  });

  it(`keeps the map, plate, panel and credit on one series in ${language}`, () => {
    const scene = twoSeries();
    const overlay = overlayFor(scene.payload, null, scene.registry);
    const props = vi.spyOn(overlay, 'setProps');
    const view = mount(language, scene);
    const drawn = () => {
      const layers = props.mock.lastCall?.[0].layers ?? overlay._props.layers;
      return (layers as typeof overlay._props.layers)
        .find((layer) => layer.id === 'property_prices:GeoJsonLayer')
        ?.props.data.features.map((feature) => feature.properties.featureId);
    };
    function check(index: number, title: string, period: string) {
      const [series, , , unit, value, deals] = rows[index]!;
      const source = series === monthly ? child : 'prop_sales';
      expect(drawn()).toEqual([scene.features[index]!.feature_id]);
      expect(view.listed()).toEqual(drawn());
      const credits = view.container.querySelectorAll(
        '[data-credit="property_prices"]',
      );
      expect([...credits].map((c) => c.getAttribute('data-source'))).toEqual([
        source,
      ]);
      const layerChain = view.container.querySelector(
        '[data-scope="layer"][data-layer="property_prices"]',
      )!;
      fireEvent.click(layerChain);
      expect(view.open).toHaveBeenLastCalledWith(factId(index));
      fireEvent.click(view.getByRole('button', { name: 'INVENTED district' }));
      const panel = view.panel()!;
      expect(panel.textContent).toContain(title);
      expect(panel.textContent).toContain('INVENTED district');
      expect(panel.textContent).toContain(`INVENTED terms ${source}`);
      const kind = series === monthly ? 'calendar_month' : 'calendar_year';
      expect(panel.querySelector(`[data-kind="${kind}"]`)?.textContent).toBe(
        period,
      );
      const chip = (id: string) =>
        panel.querySelector(
          `button[data-fact-chip="value"][data-fact-id="${id}"]`,
        )!;
      const price = chip(factId(index));
      const count = chip(factId(index + rows.length));
      expect(price.textContent).toContain(String(value));
      expect(price.textContent).toContain(
        unit === 'qar'
          ? ar
            ? 'ر.ق'
            : 'QAR'
          : ar
            ? 'ريال قطري لكل متر مربع'
            : 'QAR per square metre',
      );
      if (unit === 'qar') expect(price.textContent).not.toMatch(/metre|متر/);
      expect(count.textContent).toContain(String(deals));
      expect(count.textContent).toContain(ar ? 'صفقات' : 'deals');
      fireEvent.click(price);
      fireEvent.click(count);
      expect(view.open.mock.calls.slice(-2)).toEqual([
        [factId(index)],
        [factId(index + rows.length)],
      ]);
      expect(numeralsOutsideChips(view.container)).toEqual([]);
    }
    try {
      expect(view.queryByRole('group', { name: group })).not.toBeNull();
      check(0, property, '2025');
      fireEvent.click(view.getByRole('button', { name: residential }));
      const december = ar ? 'ديسمبر 2025' : 'December 2025';
      const november = ar ? 'نوفمبر 2025' : 'November 2025';
      const period = view.getByRole('button', {
        name: december,
        pressed: true,
      });
      expect(
        period.querySelector('[data-kind="calendar_month"]'),
      ).not.toBeNull();
      check(2, residential, december);
      expect(view.panel()?.textContent).toContain(type);
      fireEvent.click(view.getByRole('button', { name: november }));
      check(3, residential, november);
      fireEvent.click(view.getByRole('button', { name: 'unit_invented' }));
      check(4, residential, december);
      expect(
        view
          .panel()
          ?.querySelector('[data-kind="published_text"] bdi[dir="auto"]')
          ?.textContent,
      ).toBe('unit_invented');
    } finally {
      overlay.onRemove(null as never);
    }
  });

  it(`switches by click, Enter and Space, closes selection and resets in ${language}`, () => {
    const view = mount(language);
    const buttons = view.queryByRole('group', { name: group });
    expect(buttons).not.toBeNull();
    const series = within(buttons!);
    expect(series.getAllByRole('button')).toHaveLength(2);
    for (const [name, key, expected] of [
      [residential, 'click', 'INVENTED-sale-2'],
      [property, 'Enter', 'INVENTED-sale-0'],
      [residential, ' ', 'INVENTED-sale-2'],
    ] as const) {
      fireEvent.click(view.getByRole('button', { name: 'INVENTED district' }));
      expect(view.panel()).not.toBeNull();
      const button = series.getByRole('button', { name, pressed: false });
      button.focus();
      if (key === 'click') fireEvent.click(button);
      else fireEvent.keyDown(button, { key });
      expect(document.activeElement).toBe(button);
      expect(series.getByRole('button', { pressed: true })).toBe(button);
      expect(view.panel()).toBeNull();
      expect(view.listed()).toEqual([expected]);
      if (name === residential)
        fireEvent.click(view.getByRole('button', { name: 'unit_invented' }));
    }
    act(resetArea);
    expect(series.getByRole('button', { pressed: true }).textContent).toBe(
      property,
    );
    expect(view.listed()).toEqual(['INVENTED-sale-0']);
  });
}

it('does not reopen a district hidden by area reset', () => {
  const view = mount('en');
  const button = view.getByRole('button', { name: 'Residential unit sales' });
  fireEvent.click(button);
  fireEvent.click(view.getByRole('button', { name: 'INVENTED district' }));
  expect(view.panel()).not.toBeNull();
  act(resetArea);
  expect(view.panel()).toBeNull();
  fireEvent.click(button);
  expect(view.panel()).toBeNull();
});

it('shows the only series even when it is monthly', () => {
  const scene = twoSeries();
  scene.features.splice(0, 2);
  const view = mount('en', scene);
  expect(view.listed()).toEqual(['INVENTED-sale-2']);
  const series = within(view.getByRole('group', { name: 'Sales series' }));
  expect(series.getAllByRole('button')).toHaveLength(1);
  expect(series.getByRole('button', { pressed: true }).textContent).toBe(
    'Residential unit sales',
  );
});

for (const [name, change] of [
  ['missing series', { series: undefined }],
  ['unknown series', { series: 'invented_series' }],
  ['annual with a month', { month: '2025-12' }],
  ['monthly with a year', { series: monthly }],
] as const) {
  it(`refuses a sale with ${name}`, () => {
    const { payload, features, registry } = twoSeries([rows[0]]);
    expect(acceptPayload(payload, registry).ok).toBe(true);
    expect(acceptPayload(payload).ok).toBe(true);
    Object.assign(features[0]!, change);
    expect(acceptPayload(payload)).toEqual({
      ok: false,
      code: 'sale_fields_missing',
    });
    expect(acceptPayload(payload, registry)).toEqual({
      ok: false,
      code: 'sale_fields_missing',
    });
  });
}

for (const change of [{ month: undefined }, { year: '2025' }]) {
  it(`refuses a monthly sale with ${Object.keys(change)[0]} changed`, () => {
    const { payload, features, registry } = twoSeries([rows[2]]);
    expect(acceptPayload(payload, registry).ok).toBe(true);
    Object.assign(features[0]!, change);
    expect(acceptPayload(payload, registry)).toEqual({
      ok: false,
      code: 'sale_fields_missing',
    });
  });
}

for (const slot of ['fact_id', 'deal_count_fact_id'] as const) {
  it(`refuses a monthly ${slot} bound to the annual table`, () => {
    const { payload, features, registry } = twoSeries([rows[0], rows[2]]);
    expect(acceptPayload(payload, registry).ok).toBe(true);
    features[1]![slot] = features[0]![slot]!;
    expect(acceptPayload(payload, registry)).toEqual({
      ok: false,
      code: 'measure_on_named_feature',
    });
  });
}
