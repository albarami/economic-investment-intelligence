// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { PublicContextCard } from '../../src/cards/PublicContextCard';
import { FactChip } from '../../src/facts/FactChip';
import { createRegistry } from '../../src/facts/registry';
import { text, type Language } from '../../src/i18n';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { factId } from '../fixtures/facts';
import { sceneRegistry } from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID, SAMPLE_CREDITS } from '../fixtures/layers';
import { contextInput, contextPayloads } from '../fixtures/public-context';

afterEach(cleanup);

const reference = {
  variant: 'reference',
  kind: 'calendar_year',
  value: '2024',
  recordId: 'fixture-year',
} as const;

function expectChain(
  container: HTMLElement,
  selector: string,
  id: string,
  index = 0,
  filter = '',
) {
  const chips = container.querySelectorAll<HTMLElement>(
    `${selector} [data-fact-chip="reference"]${filter}`,
  );
  if (filter) expect(chips).toHaveLength(1);
  const chip = chips[index]!;
  fireEvent.click(chip);
  const drawer = screen.queryByRole('dialog');
  expect({
    drawerFactId: drawer?.dataset.factId,
    readyFactId: drawer?.querySelector<HTMLElement>(
      '[data-part="chip"] [data-state="ready"]',
    )?.dataset.factId,
    nestedButtons: container.querySelectorAll('button button').length,
  }).toEqual({ drawerFactId: id, readyFactId: id, nestedButtons: 0 });
  expect(chip.matches('button[type="button"]')).toBe(true);
  expect(chip.dataset.factId).toBe(id);
}

const saleId = factId(5);
const layerId = factId(6);

function projectLayer() {
  const payload = basePayload({
    credits: SAMPLE_CREDITS,
    count_facts: [{ fact_id: CHAIN_ID, year: '2024' }],
  });
  const layer = payload.layers[0]!;
  layer.key = 'fdi_projects';
  layer.source_chain_fact_id = factId(2);
  layer.features = [
    {
      ...layer.features[0]!,
      feature_id: 'fixture-project',
      metric_key: 'fdi_capex',
      subject: 'fdi_project',
      fact_id: factId(2),
      jobs_fact_id: factId(3),
      year: '2024',
      caveat_keys: ['fdi_estimates'],
    },
  ];
  return payload;
}

function saleLayer(
  hasSaleFact: boolean,
  series: 'property_sales' | 'residential_unit_sales' = 'property_sales',
) {
  const payload = basePayload({ selected_feature_id: 'fixture-sale' });
  const layer = payload.layers[0]!;
  layer.key = 'property_prices';
  layer.source_chain_fact_id = layerId;
  layer.features = [
    {
      feature_id: 'fixture-sale',
      metric_key: 'district_sale',
      provenance: 'public',
      subject: 'statistic',
      geometry_kind: 'fill',
      fact_id: hasSaleFact ? saleId : undefined,
      series,
      ...(series === 'property_sales'
        ? { class_group: 'INVENTED-use', year: '2024' }
        : { class_group: 'residential_unit', month: '2024-03' }),
      deal_count_fact_id: factId(7),
      apportioned_from: 'fixture-parent',
      evidence_status: 'inferred',
      method_id: 'method_apportion',
      geography_code: 'fixture-area',
    },
  ];
  // The first visible price supplies the layer chain. Select a different row.
  layer.features.unshift({
    ...layer.features[0]!,
    feature_id: 'fixture-first-sale',
    fact_id: layerId,
    deal_count_fact_id: factId(8),
  });
  payload.sources[0]!.sourceRelease = {
    referenceKind: 'calendar_year',
    value: '2024',
    recordId: 'fixture-release',
  };
  return payload;
}

function mountLayers(
  language: Language,
  payload: ReturnType<typeof basePayload>,
) {
  const table =
    payload.layers[0]!.features[0]!.series === 'residential_unit_sales'
      ? 'pub_property_resi'
      : 'pub_property_sale';
  const registry = sceneRegistry(
    'src_places',
    ...[saleId, layerId].map((id) => ({
      id,
      metric: 'district_sale',
      table,
      unit: 'qar_per_m2',
    })),
    ...[factId(7), factId(8)].map((id) => ({
      id,
      metric: 'district_sale_count',
      table,
    })),
  );
  return render(
    <AnswerShell
      language={language}
      theme="light"
      extractUrl={null}
      registry={registry}
      sourceLayers={payload}
    />,
  );
}

for (const language of ['en', 'ar'] as const) {
  it(`only a valid bound reference is a named button in ${language}`, () => {
    const props = { ...reference, language };
    const binding = { factId: factId(0), onOpen: vi.fn() };
    const { container } = render(
      <>
        <FactChip {...props} {...binding} />
        <FactChip {...props} />
        <FactChip {...props} {...binding} value="bad-year" />
      </>,
    );
    const action = text(language, 'chip.open');
    const name = language === 'ar' ? `2024، ${action}` : `2024 ${action}`;
    const chips = container.querySelectorAll<HTMLElement>(
      '[data-fact-chip="reference"]',
    );
    fireEvent.keyDown(chips[0]!, { key: 'Tab' });
    fireEvent.click(chips[2]!);
    fireEvent.keyDown(chips[2]!, { key: 'Enter' });
    expect({
      states: Array.from(chips, (chip) => [
        chip.tagName,
        chip.dataset.state,
        chip.dataset.factId,
      ]),
      buttons: screen
        .queryAllByRole('button', { name })
        .map((button) => [
          button.getAttribute('type'),
          button.dataset.record,
          button.querySelector('bdi[dir="auto"]')?.textContent,
        ]),
      inactiveCalls: binding.onOpen.mock.calls,
    }).toEqual({
      states: [
        ['BUTTON', 'ready', binding.factId],
        ['SPAN', 'ready', undefined],
        ['SPAN', 'error', undefined],
      ],
      buttons: [['button', reference.recordId, reference.value]],
      inactiveCalls: [],
    });
  });

  it.each(['click', 'Enter'])(
    `opens the bound fact exactly once by %s in ${language}`,
    (action) => {
      const onOpen = vi.fn();
      const { container } = render(
        <FactChip
          {...reference}
          language={language}
          factId={factId(0)}
          onOpen={onOpen}
        />,
      );
      const chip = container.querySelector<HTMLElement>(
        '[data-fact-chip="reference"]',
      )!;
      chip.focus();
      if (action === 'click') fireEvent.click(chip);
      else fireEvent.keyDown(chip, { key: 'Enter' });
      expect(onOpen.mock.calls).toEqual([[factId(0)]]);
    },
  );

  it.each([
    ['month', 0, 0],
    ['hour', 1, 0],
    ['retrieval date', 1, 1],
    ['provider update', 1, 2],
    ['year', 2, 0],
    ['age band', 2, 0],
  ] as const)(
    `opens the card fact from its %s in ${language}`,
    (field, card, index) => {
      const input = contextInput();
      const payload = { ...contextPayloads[card]! };
      if (payload.state !== 'ready') throw new Error('ready card required');
      if (payload.family === 'venue_busyness') {
        payload.providerUpdatedOn = '2025-12-30';
        input.lineages[card]!.providerUpdatedOn = payload.providerUpdatedOn;
      }
      const registry = createRegistry(input);
      const { container } = render(
        <AnswerShell
          language={language}
          theme="light"
          extractUrl={null}
          registry={registry}
          renderBrief={(open) => (
            <PublicContextCard
              language={language}
              payload={payload}
              registry={registry}
              onOpen={open}
            />
          )}
        />,
      );
      expectChain(
        container,
        field === 'year' ? '.context-caption' : '[data-context-level="answer"]',
        payload.factId,
        index,
        field === 'year' ? '[data-kind="calendar_year"]' : '',
      );
      if (field === 'month') {
        const month = screen
          .getByRole('dialog')
          .querySelector('[data-part="chip"] [data-kind="calendar_month"]');
        expect(month?.tagName).toBe('SPAN');
      }
    },
  );

  it.each([
    ['count year', '[data-count-fact]', CHAIN_ID],
    [
      'card field year',
      '[data-project-card] [data-field="capex_value"]',
      factId(2),
    ],
    ['list field year', '[data-project] [data-field="jobs"]', factId(3)],
  ] as const)(`opens the %s chain in ${language}`, (_, selector, id) => {
    const { container } = mountLayers(language, projectLayer());
    expectChain(container, selector, id);
  });

  it.each(['retrieval', 'release'])(
    `opens the layer chain from its %s in ${language}`,
    (field) => {
      const { container } = mountLayers(language, saleLayer(true));
      expectChain(
        container,
        '[data-credit="property_prices"]',
        layerId,
        field === 'retrieval' ? 0 : 1,
      );
    },
  );

  for (const [series, period] of [
    ['property_sales', 'calendar_year'],
    ['residential_unit_sales', 'calendar_month'],
  ] as const) {
    it(`keeps both ${series} filter chips plain in ${language}`, () => {
      const { container } = mountLayers(language, saleLayer(true, series));
      const chips = container.querySelectorAll<HTMLElement>(
        '[data-part="property-sales"] button [data-fact-chip="reference"]',
      );
      const kinds = [...chips].map((chip) => [chip.dataset.kind, chip.tagName]);
      expect(kinds).toEqual([
        ['published_text', 'SPAN'],
        [period, 'SPAN'],
      ]);
      expect(container.querySelector('button button')).toBeNull();
    });

    for (const [target, id] of [
      ['price', saleId],
      ['layer', layerId],
    ] as const) {
      it.each(['published_text', period])(
        `opens the ${target} chain from ${series} %s in ${language}`,
        (kind) => {
          const { container } = mountLayers(
            language,
            saleLayer(target === 'price', series),
          );
          expectChain(
            container,
            '[data-part="feature-panel"]',
            id,
            0,
            `[data-record="fixture-sale"][data-kind="${kind}"]`,
          );
        },
      );
    }
  }

  for (const [target, id] of [
    ['feature', saleId],
    ['layer', layerId],
  ] as const) {
    it.each(['method', 'geography'])(
      `opens the ${target} chain from apportionment %s in ${language}`,
      (field) => {
        const { container } = mountLayers(
          language,
          saleLayer(target === 'feature'),
        );
        expectChain(
          container,
          '[data-part="apportion"]',
          id,
          field === 'method' ? 0 : 1,
        );
      },
    );
  }
}
