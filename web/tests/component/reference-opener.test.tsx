// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';

import { PublicContextCard } from '../../src/cards/PublicContextCard';
import { FactChip } from '../../src/facts/FactChip';
import { createRegistry, type FactRegistry } from '../../src/facts/registry';
import { text, type Language } from '../../src/i18n';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { fakeMap, serve } from '../fixtures/building-stage';
import { factId } from '../fixtures/facts';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { sceneRegistry } from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID, SAMPLE_CREDITS } from '../fixtures/layers';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { CARD_STYLES } from '../question_lab/styles';
import { fixture, mountedStage } from '../unit/drawn-stage';

// The renderer has its own tests. A legend needs only its mount point, and the
// real one would put an unrelated load in front of every legend case.
vi.mock('../../src/stage/layers/overlay', () => ({
  firstLabelLayerId: () => null,
  overlayFor: () => ({ onAdd: vi.fn(), onRemove: vi.fn() }),
}));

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
  layerName?: string,
) {
  const chips = container.querySelectorAll<HTMLElement>(
    `${selector} [data-fact-chip="reference"]${filter}`,
  );
  if (filter) expect(chips).toHaveLength(1);
  const chip = chips[index]!;
  fireEvent.click(chip);
  const drawer = screen.queryByRole('dialog');
  if (layerName) {
    expect(drawer?.dataset.factId).toBe(id);
    expect(drawer?.querySelector('[data-part="chip"]')).toBeNull();
    expect(drawer?.querySelector('[data-part="label"]')?.textContent).toBe(
      layerName,
    );
    expect(
      drawer?.querySelector('[data-part="source"] [data-state="ready"]'),
    ).toBeTruthy();
    expect(container.querySelectorAll('button button')).toHaveLength(0);
  } else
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
        '',
        text(language, 'layers.name.property_prices'),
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

// The period of the two map legends (S3-T09 box 2). Every scene is invented:
// the route fixtures and the firms fixture.
const LEGENDS = {
  active: '.stage > .active-legend',
  panel: '[data-part="night-legend"]',
} as const;
type Legend = keyof typeof LEGENDS;
type Scene = ReturnType<typeof fixture>;

const SCENES = {
  classed: () => fixture('zone_electricity_growth'),
  unclassed: (): Scene => {
    const payload = fcPayload();
    const firms = { ...payload.fc_firms!, breaks: [] };
    return {
      layerPayload: { ...payload, fc_firms: firms },
      registry: fcRegistry(),
    };
  },
  night: () => fixture('night_lights'),
  // The month shown is the period of no fact of the legend.
  otherMonth: () => {
    const scene = fixture('night_lights');
    scene.layerPayload.night!.month = '2026-02';
    return scene;
  },
  // Nothing to class: the legend of the panel holds no fact.
  noClasses: () => {
    const scene = fixture('night_lights');
    const layer = scene.layerPayload.layers[0]!;
    layer.features = [];
    delete layer.class_breaks;
    return scene;
  },
};

const MARCH = { en: 'March 2026', ar: 'مارس 2026' };
const FEBRUARY = { en: 'February 2026', ar: 'فبراير 2026' };
const CLASSED_ID = 'f_f33d33b1c25f10b3dc01e14acccbd507';
const DISTRICT_ID = 'f_efc3d4e5f6a7b8c3d4e5f6a7b8c3d4e5';
const NIGHT_ID = 'f_5a07a4f92879ea910e9821bc3e65ea4b';

/** Each period chip: its kind, its record, the fact whose chain it opens and its text. */
const PERIODS = {
  classed: {
    kind: 'published_text',
    record: CLASSED_ID,
    id: CLASSED_ID,
    shown: { en: '2025', ar: '2025' },
  },
  unclassed: {
    kind: 'published_text',
    record: DISTRICT_ID,
    id: DISTRICT_ID,
    shown: { en: '2024-03', ar: '2024-03' },
  },
  night: {
    kind: 'calendar_month',
    record: '2026-03',
    id: NIGHT_ID,
    shown: MARCH,
  },
};
type Period = keyof typeof PERIODS;

/** The active legend needs a mounted map; the panel stands in the plain shell. */
async function mountLegend(
  legend: Legend,
  language: Language,
  theme: 'dark' | 'light',
  scene: Scene,
) {
  const shell = {
    language,
    theme,
    registry: scene.registry,
    sourceLayers: scene.layerPayload,
  };
  if (legend === 'panel')
    return render(<AnswerShell {...shell} extractUrl={null} />).container;
  serve(null);
  onTestFinished(() => vi.unstubAllGlobals());
  const map = fakeMap();
  const { container } = render(
    <AnswerShell
      {...shell}
      extractUrl="/SYN-map.pmtiles"
      mapStarter={() => map.handle}
      renderBrief={() => null}
    />,
  );
  await waitFor(() =>
    expect(container.querySelector(LEGENDS.active)).not.toBeNull(),
  );
  return container;
}

/** The period is the second part of either legend, after its title or unit. */
function periodChip(container: HTMLElement, legend: Legend) {
  return container.querySelector(LEGENDS[legend])?.children[1] as
    HTMLElement | undefined;
}

function expectPeriodOpens(
  container: HTMLElement,
  legend: Legend,
  period: Period,
  language: Language,
) {
  const { kind, record, id, shown } = PERIODS[period];
  const chip = periodChip(container, legend);
  expect([
    chip?.dataset.factChip,
    chip?.dataset.kind,
    chip?.dataset.record,
    chip?.textContent,
  ]).toEqual(['reference', kind, record, shown[language]]);
  expectChain(
    container,
    `${LEGENDS[legend]} >`,
    id,
    0,
    `[data-kind="${kind}"]`,
  );
  const action = text(language, 'chip.open');
  expect(chip?.getAttribute('aria-label')).toBe(
    language === 'ar'
      ? `${shown[language]}، ${action}`
      : `${shown[language]} ${action}`,
  );
}

/** A period that opens nothing, read after a press and Enter. */
function pressedPlain(container: HTMLElement, legend: Legend) {
  const chip = periodChip(container, legend);
  if (!chip) return null;
  fireEvent.click(chip);
  fireEvent.keyDown(chip, { key: 'Enter' });
  return [
    chip.tagName,
    chip.dataset.kind,
    chip.dataset.factId,
    chip.getAttribute('aria-label'),
    chip.textContent,
  ];
}

const plain = (shown: string) => [
  'SPAN',
  'calendar_month',
  undefined,
  null,
  shown,
];

/**
 * The panel accepts a layer only while its class facts are ready, so a fact
 * that is not ready at the legend stopped being ready after acceptance: `id`
 * resolves truthfully for the reads acceptance makes and as loading after them.
 */
function loadingAfterAcceptance(scene: Scene, id: string): FactRegistry {
  const counted = vi.spyOn(scene.registry, 'resolve');
  acceptPayload(scene.layerPayload, scene.registry);
  let ready = counted.mock.calls.filter(([read]) => read === id).length;
  counted.mockRestore();
  return {
    ...scene.registry,
    resolve(read) {
      if (read !== id) return scene.registry.resolve(read);
      ready -= 1;
      return ready >= 0 ? scene.registry.resolve(read) : { status: 'loading' };
    },
  };
}

/** jsdom keeps each size as the stylesheet writes it, so the press area is compared as written. */
function pressArea(chip: Element) {
  const style = getComputedStyle(chip);
  return [
    'min-block-size',
    'min-inline-size',
    'padding-block',
    'padding-inline',
    'box-sizing',
  ].map((name) => style.getPropertyValue(name));
}

function withStyles() {
  const sheet = document.createElement('style');
  sheet.textContent = CARD_STYLES.join('\n');
  document.head.append(sheet);
  onTestFinished(() => sheet.remove());
}

for (const language of ['en', 'ar'] as const) {
  for (const theme of ['dark', 'light'] as const) {
    it.each(['classed', 'unclassed', 'night'] as const)(
      `opens the chain of the period of the active legend, %s layer, in ${language} ${theme}`,
      async (period) => {
        const scene = SCENES[period]();
        const container = await mountLegend('active', language, theme, scene);
        expectPeriodOpens(container, 'active', period, language);
      },
    );

    it(`opens the chain of the month of the night legend of the panel in ${language} ${theme}`, async () => {
      const scene = SCENES.night();
      const container = await mountLegend('panel', language, theme, scene);
      expectPeriodOpens(container, 'panel', 'night', language);
    });

    it.each(['active', 'panel'] as const)(
      `reads the %s legend the same whether its month opens or stays plain in ${language} ${theme}`,
      async (legend) => {
        const words = async (scene: Scene) => {
          const container = await mountLegend(legend, language, theme, scene);
          const parts = [...container.querySelector(LEGENDS[legend])!.children];
          const read = parts.map((part) => part.textContent);
          cleanup();
          return read.filter((_, index) => index !== 1);
        };
        const unbound = await words(SCENES.otherMonth());
        expect(unbound.length).toBeGreaterThan(3);
        expect(await words(SCENES.night())).toEqual(unbound);
      },
    );
  }

  it.each([
    ['active', 'classed'],
    ['active', 'night'],
    ['panel', 'night'],
  ] as const)(
    `Enter on the period of the %s legend, %s layer, opens its chain once in ${language}`,
    async (legend, period) => {
      const view = await mountedStage(language);
      onTestFinished(() => vi.unstubAllGlobals());
      await view.change(SCENES[period]());
      const chip = periodChip(view.container, legend)!;
      chip.focus();
      const focused = document.activeElement === chip;
      fireEvent.keyDown(chip, { key: 'Enter' });
      expect({ focused, calls: view.chain.mock.calls }).toEqual({
        focused: true,
        calls: [[PERIODS[period].id]],
      });
    },
  );

  it.each(['active', 'panel'] as const)(
    `keeps the month of the %s legend plain when its fact carries another period in ${language}`,
    async (legend) => {
      const scene = SCENES.otherMonth();
      const container = await mountLegend(legend, language, 'dark', scene);
      expect(pressedPlain(container, legend)).toEqual(
        plain(FEBRUARY[language]),
      );
      expect(screen.queryByRole('dialog')).toBeNull();
    },
  );

  it(`keeps the month of the night legend plain while its fact is not ready in ${language}`, () => {
    const scene = SCENES.night();
    const open = vi.fn();
    const { container } = render(
      <PublicLayers
        payload={scene.layerPayload}
        language={language}
        registry={loadingAfterAcceptance(scene, NIGHT_ID)}
        onOpenChain={open}
      />,
    );
    const band = container.querySelector(
      `${LEGENDS.panel} [data-class="band_low"] [data-fact-chip="compact"]`,
    );
    expect([
      band?.getAttribute('data-fact-id'),
      band?.getAttribute('data-state'),
    ]).toEqual([NIGHT_ID, 'loading']);
    expect(pressedPlain(container, 'panel')).toEqual(plain(MARCH[language]));
    expect(open).not.toHaveBeenCalled();
  });

  it(`keeps the month of the night legend plain when the legend holds no fact in ${language}`, async () => {
    const scene = SCENES.noClasses();
    const container = await mountLegend('panel', language, 'dark', scene);
    expect(pressedPlain(container, 'panel')).toEqual(plain(MARCH[language]));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it.each([
    ['active', 'classed'],
    ['active', 'unclassed'],
    ['active', 'night'],
    ['panel', 'night'],
  ] as const)(
    `gives the period of the %s legend, %s layer, the press area of the chips beside it in ${language}`,
    async (legend, period) => {
      withStyles();
      const scene = SCENES[period]();
      const container = await mountLegend(legend, language, 'dark', scene);
      const beside = pressArea(
        container.querySelector(
          `${LEGENDS[legend]} button[data-fact-chip="compact"]`,
        )!,
      );
      expect(beside.slice(0, 2)).toEqual([
        'var(--eii-target-min)',
        'var(--eii-target-min)',
      ]);
      expect(pressArea(periodChip(container, legend)!)).toEqual(beside);
    },
  );
}
