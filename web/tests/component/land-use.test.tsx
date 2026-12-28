// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import {
  choices,
  districts,
  guideMap,
  guideGaps,
  guideUses,
  partial,
} from '../fixtures/guide-districts';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { mountedStage } from '../unit/drawn-stage';
import * as routes from '../../src/api/public-layer';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import { text } from '../../src/i18n';
import { resetArea, releaseAreaClient } from '../../src/state/area-actions';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { chooseSale } from '../../src/stage/layers/property-sales';
import responses from '../fixtures/public-layer-responses.json';
import land from '../fixtures/land-price-layer.json';
import { routeInput, routeRegistry } from '../fixtures/public-route-registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { overlayFor } from '../../src/stage/layers/overlay';
import { resetUseChoice, chooseUse } from '../../src/stage/layers/land-use';
const body = land as unknown as { facts: Fact[]; payload: LayerPayload };
afterEach(() => {
  cleanup();
  resetUseChoice();
  chooseSale({});
  resetArea();
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
it('shares click, Enter and Space use selection across plate, panel, legend and map', () => {
  const registry = routeRegistry(body);
  const overlay = overlayFor(body.payload, null, registry);
  const props = vi.spyOn(overlay, 'setProps');
  const view = render(
    <PublicLayers
      payload={body.payload}
      registry={registry}
      language="en"
      onOpenChain={() => {}}
    />,
  );
  const layer = body.payload.layers[0]!;
  function check(key: string) {
    const features = layer.features.filter((f) => f.class_group === key);
    expect(
      view.container
        .querySelector(`[data-use="${key}"]`)
        ?.getAttribute('aria-pressed'),
    ).toBe('true');
    const legend = view.container.querySelector(
      '[data-part="land-price-legend"]',
    )!;
    expect(legend.getAttribute('data-group')).toBe(key);
    expect(
      [...legend.querySelectorAll('[data-fact-id]')].map((c) =>
        c.getAttribute('data-fact-id'),
      ),
    ).toEqual(
      layer
        .class_breaks!.find((g) => g.group_key === key)!
        .breaks.map((b) => b.fact_id),
    );
    expect(
      [...view.container.querySelectorAll('button[data-feature]')].map((c) =>
        c.getAttribute('data-feature'),
      ),
    ).toEqual(features.map((f) => f.feature_id));
    if (props.mock.lastCall) {
      const layers = props.mock.lastCall[0].layers as Array<{
        id: string;
        props: {
          data: {
            features: Array<{
              properties: { featureId: string; classId: string };
            }>;
          };
        };
      }>;
      expect(
        layers
          .find((l) => l.id === 'land_prices:GeoJsonLayer')!
          .props.data.features.map((f) => f.properties),
      ).toEqual(
        features.map((f) => ({
          id: f.feature_id,
          featureId: f.feature_id,
          classId: f.class_id,
        })),
      );
    }
  }
  check('invented_commercial');
  const commercial = layer.features.find(
    (f) => f.class_group === 'invented_commercial',
  )!;
  fireEvent.click(
    view.container.querySelector(`[data-feature="${commercial.feature_id}"]`)!,
  );
  expect(
    view.container.querySelector('[data-part="feature-panel"]'),
  ).not.toBeNull();
  for (const [key, event] of [
    ['invented_residential', 'click'],
    ['invented_commercial', 'Enter'],
    ['invented_residential', ' '],
  ]) {
    const button = view.container.querySelector(
      `[data-use="${key}"]`,
    )! as HTMLElement;
    button.focus();
    act(() => {
      if (event === 'click') fireEvent.click(button);
      else fireEvent.keyDown(button, { key: event });
    });
    check(key!);
    if (key === 'invented_residential')
      expect(
        view.container.querySelector('[data-part="feature-panel"]'),
      ).toBeNull();
  }
  const residential = layer.features.find(
    (f) => f.class_group === 'invented_residential',
  )!;
  fireEvent.click(
    view.container.querySelector(`[data-feature="${residential.feature_id}"]`)!,
  );
  const panel = view.container.querySelector('[data-part="feature-panel"]')!;
  expect(
    panel.querySelector(`[data-fact-id="${residential.fact_id}"]`),
  ).not.toBeNull();
  expect(
    panel.querySelector(`[data-fact-id="${commercial.fact_id}"]`),
  ).toBeNull();
  overlay.onRemove(null as never);
});

const gapMessage = {
  en: 'Guide price for another use only',
  ar: 'سعر استرشادي لاستخدام آخر فقط',
};
const gapPanel = '[data-part="not-ranked-panel"]';
const pricedPanel = '[data-part="feature-panel"]';

for (const language of ['en', 'ar'] as const) {
  const label = (use: (typeof guideUses)[number]) =>
    use[language === 'en' ? 1 : 2];
  it(`names the drawn outline once and removes its key and table row when fully priced (${language})`, async () => {
    const view = await guideMap(language);
    const lines = () =>
      view.plate()?.querySelectorAll('[data-excluded="no_single_price_here"]');
    expect(lines()?.length).toBe(1);
    expect(lines()![0]!.textContent).toBe(gapMessage[language]);
    expect(lines()![0]!.querySelector('[aria-hidden="true"]')).not.toBeNull();
    fireEvent.click(
      view.plate()!.querySelector('[data-action="show-as-table"]')!,
    );
    const table = () => view.plate()!.querySelector('table')!;
    expect(table().textContent).toContain(gapMessage[language]);
    fireEvent.click(
      view.container.querySelector('[data-use="ResidentialPrices"]')!,
    );
    expect(lines()?.length, 'no unpriced districts').toBe(0);
    expect(table().textContent).not.toContain(gapMessage[language]);
    expect(table().querySelectorAll('tr')).toHaveLength(2);
    expect(view.container.querySelector('[data-not-ranked]')).toBeNull();
  });

  it.each(['inside', 'edge', 'Enter', ' '])(
    `answers for the pressed district and opens its own price (${language}, %s)`,
    async (way) => {
      const view = await guideMap(language);
      const root = view.container;
      const keyboard = way === 'Enter' || way === ' ';
      const press = () => {
        if (keyboard) {
          const button = root.querySelector<HTMLButtonElement>(
            `[data-not-ranked="${partial}"]`,
          );
          expect(button, 'district keyboard control').not.toBeNull();
          button!.focus();
          fireEvent.keyDown(button!, { key: way });
        } else view.press(way === 'inside' ? 4 : 6);
      };
      for (const use of choices) {
        press();
        const panel = root.querySelector(gapPanel);
        expect(panel?.getAttribute('data-zone'), 'pressed district').toBe(
          partial,
        );
        expect(panel!.textContent).toContain('INVENTED-district-b');
        expect(panel!.textContent).toContain(gapMessage[language]);
        const buttons = [
          ...panel!.querySelectorAll<HTMLButtonElement>('button[data-use]'),
        ];
        expect(buttons.map((b) => b.dataset.use)).toEqual(choices);
        expect(buttons.map((b) => b.textContent)).toEqual(
          guideUses.filter(([key]) => choices.includes(key)).map(label),
        );
        expect(panel!.querySelector('[data-action="open-sales"]')).toBeNull();
        expect(
          panel!.querySelector('[data-action="source-chain"]'),
          'no chain of another district',
        ).toBeNull();
        const button = buttons.find((b) => b.dataset.use === use)!;
        if (keyboard) fireEvent.keyDown(button, { key: way });
        else fireEvent.click(button);
        const wanted = view.layer.features.find(
          (f) => f.feature_id === 'land:' + use + ':b',
        )!;
        const answer = root.querySelector(pricedPanel);
        expect(
          answer
            ?.querySelector('[data-fact-chip="value"]')
            ?.getAttribute('data-fact-id'),
          'chosen district price',
        ).toBe(wanted.fact_id);
        expect(answer!.textContent).toContain('INVENTED-district-b');
        expect(root.querySelector(gapPanel)).toBeNull();
        expect(view.clock.getPayloadLayers().map((l) => l.id)).toEqual([
          'land_prices:GeoJsonLayer',
        ]);
        fireEvent.click(root.querySelector('[data-use="CommercialPrices"]')!);
      }
    },
  );

  it(`names each use on controls, scales, table and answer, keeping the source field (${language})`, async () => {
    const view = await mountedStage(language);
    const scene = districts();
    const layer = scene.layerPayload.layers[0]!;
    // A complete district in isolation also exercises the pre-outline wire format.
    delete layer.not_ranked;
    layer.features = layer.features.filter((f) => f.feature_id.endsWith(':a'));
    await view.change(scene);
    const root = view.container;
    expect(
      [...root.querySelectorAll('[data-part="land-use"] button')].map(
        (b) => b.textContent,
      ),
    ).toEqual(guideUses.map(label));
    fireEvent.click(
      view.plate()!.querySelector('[data-action="show-as-table"]')!,
    );
    for (const use of guideUses) {
      const name = label(use);
      fireEvent.click(root.querySelector(`[data-use="${use[0]}"]`)!);
      const scales = root.querySelectorAll('[data-part="class-legend"]');
      expect(scales).toHaveLength(1);
      expect(view.plate()!.contains(scales[0]!)).toBe(true);
      for (const scale of scales) expect(scale.textContent).toContain(name);
      expect(view.plate()!.querySelector('table')!.textContent).toContain(name);
      fireEvent.click(root.querySelector('button[data-feature]')!);
      expect(root.querySelector(pricedPanel)?.textContent).toContain(name);
      const source = root.querySelector('[data-part="layer-chain"]')!;
      expect(
        layer.class_breaks!.some((group) => group.group_key === use[0]),
      ).toBe(true);
      expect(
        source
          .querySelector('[data-guide-use]')
          ?.getAttribute('data-guide-use'),
      ).toBe(use[0]);
      if (name !== use[0]) expect(source.textContent).toContain(name);
      else
        expect(source.textContent).toContain(
          text(language, 'layers.guide.use'),
        );
      expect(source.textContent).not.toContain(use[0]);
      expect(numeralsOutsideChips(view.plate()!)).toEqual([]);
    }
  });
}

it('a district with no priced use has no substitute price button', async () => {
  const view = await mountedStage();
  await view.change(districts([]));
  const button = view.container.querySelector('[data-not-ranked]');
  expect(button).not.toBeNull();
  fireEvent.click(button!);
  const answer = view.container.querySelector(gapPanel);
  expect(answer?.textContent).toContain('No entry on this map');
  expect(answer!.querySelectorAll('button[data-use]')).toHaveLength(0);
});

function served(key: 'land_prices' | 'property_prices') {
  const answer = structuredClone(responses[key]) as unknown as typeof body;
  const layer = answer.payload.layers[0]!;
  const input = routeInput(answer);
  const counts = new Set(layer.features.map((f) => f.deal_count_fact_id));
  for (const binding of input.facts)
    if (counts.has(binding.fact.fact_id))
      binding.metricKey = 'district_sale_count';
  return {
    status: 'ok' as const,
    payload: answer.payload,
    input,
    registry: createRegistry(input),
  };
}

it.each([
  'held',
  'other district',
  'other release',
  'other price',
  'other count',
  'late',
  'refused',
  'unavailable',
])(
  'offers recorded sales only with matching served evidence (%s)',
  async (kind) => {
    const landAnswer = served('land_prices');
    const sales = served('property_prices');
    const layer = sales.payload.layers[0]!;
    // Only the last period of the second annual use holds B. A has the same shape.
    const target = layer.features[7]!;
    layer.features = [layer.features[0]!, target];
    const count = sales.input.facts.find(
      (b) => b.fact.fact_id === target.deal_count_fact_id,
    )!.fact;
    const price = sales.input.facts.find(
      (b) => b.fact.fact_id === target.fact_id,
    )!.fact;
    if (kind === 'other district') layer.features.pop();
    if (kind === 'other price')
      price.geography.public_code = 'district:INVENTED-district-a';
    if (kind === 'other count')
      count.geography.public_code = 'district:INVENTED-district-a';
    if (kind === 'other release') {
      const foreign = 'dc'.repeat(32);
      for (const entry of sales.input.facts) entry.fact.release_id = foreign;
      for (const entries of [
        sales.input.tables,
        sales.input.releases,
        sales.input.lineages,
      ])
        for (const row of entries) row.releaseId = foreign;
      sales.registry = createRegistry(sales.input);
    }
    if (kind === 'refused') {
      target.deal_count_fact_id = price.fact_id;
      expect(acceptPayload(sales.payload, sales.registry)).toEqual({
        ok: false,
        code: 'measure_on_named_feature',
      });
    } else {
      expect(acceptPayload(sales.payload, sales.registry).ok).toBe(true);
    }
    vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }));
    const pending = Promise.withResolvers<typeof sales>();
    const resolve = vi.spyOn(sales.registry, 'resolve');
    const load = vi
      .spyOn(routes, 'loadPublicLayer')
      .mockImplementation(async (key) => {
        if (key === 'land_prices') return landAnswer;
        if (key === 'property_prices' && kind === 'late')
          return pending.promise;
        if (key === 'property_prices' && kind !== 'unavailable') return sales;
        throw Error('layer_refused');
      });
    const { container } = render(<MountedPublicShell extractUrl={null} />);
    await act(async () => {
      const example = container.querySelector('[data-question="land_prices"]');
      expect(example).not.toBeNull();
      fireEvent.click(example!);
    });
    const press = (selector: string) =>
      container.querySelector<HTMLElement>(selector)?.click();
    await act(async () => press('[data-use="invented_residential"]'));
    await act(async () => press('[data-not-ranked]'));
    expect(
      load.mock.calls.filter(([key]) => key === 'property_prices'),
      'asks only for the served sales layer',
    ).toHaveLength(1);
    if (kind === 'late') {
      await act(async () => press('[data-use="invented_commercial"]'));
      expect(container.querySelector(gapPanel)).toBeNull();
      await act(async () => pending.resolve(sales));
      expect(
        resolve,
        'closed gap discards the late answer before reading its chains',
      ).not.toHaveBeenCalled();
    }
    const buttons = container.querySelectorAll('[data-action="open-sales"]');
    expect(buttons.length).toBe(kind === 'held' ? 1 : 0);
    if (kind === 'held') {
      expect(buttons[0]!.textContent).toBe(
        text('en', 'layers.name.property_prices'),
      );
      await act(async () => {
        fireEvent.click(buttons[0]!);
      });
      expect(container.querySelector('.layer-chooser select')).toHaveProperty(
        'value',
        'property_prices',
      );
      expect(
        container.querySelector('[data-feature]')?.getAttribute('data-feature'),
      ).toBe(target.feature_id);
    }
  },
);

it.each(['Enter', ' '])(
  'a long list reaches the unfilled district through the map centre (%s)',
  async (key) => {
    const scene = districts();
    const layer = scene.layerPayload.layers[0]!;
    const east = layer.not_ranked![0]!;
    layer.not_ranked = [
      east,
      ...Array.from({ length: 100 }, (_, i) => ({
        ...east,
        district_code: 'district:INVENTED-other-' + i,
        feature_id: 'district:INVENTED-other-' + i + ':CommercialPrices',
        available_uses: [],
        use_states: guideGaps([]),
        ring: layer.features[0]!.ring,
      })),
    ];
    const { container } = await guideMap('en', scene);
    expect(container.querySelector('[data-not-ranked]')).toBeNull();
    expect(
      container.querySelector('button[data-feature]'),
      'priced districts keep their named controls',
    ).not.toBeNull();
    const centre = container.querySelector<HTMLButtonElement>(
      '[data-action="press-centre"]',
    );
    expect(centre).not.toBeNull();
    centre!.focus();
    fireEvent.keyDown(centre!, { key });
    expect(container.querySelector(gapPanel)?.getAttribute('data-zone')).toBe(
      partial,
    );
    const button = container.querySelector(
      gapPanel + ' button[data-use="ResidentialPrices"]',
    )!;
    fireEvent.keyDown(button, { key });
    expect(container.querySelector(pricedPanel)?.textContent).toContain(
      'INVENTED-district-b',
    );
  },
);

it('the shared edge answers for the visible outline, and just inside its neighbour answers for the neighbour', async () => {
  const { clock, container } = await guideMap('en');
  const part = clock
    .getPayloadLayers()
    .find((l) => l.id === 'land_prices:not_ranked');
  expect(part, 'missing outline is pickable').toBeDefined();
  const props = part!.props as unknown as {
    onClick: (event: object) => boolean;
    data: { features: object[] };
  };
  function click(x: number) {
    act(() => {
      props.onClick({
        layer: part,
        object: props.data.features[0],
        coordinate: [x, 1],
      });
    });
  }
  click(3);
  expect(container.querySelector(gapPanel)?.getAttribute('data-zone')).toBe(
    partial,
  );
  click(2.9999);
  expect(container.querySelector(pricedPanel)?.textContent).toContain(
    'INVENTED-district-a',
  );
});

it('a use held only by the neighbour cannot open its price', async () => {
  const scene = districts();
  scene.layerPayload.layers[0]!.not_ranked![0]!.available_uses = [
    'ResidentialPriceFlats',
  ];
  scene.layerPayload.layers[0]!.not_ranked![0]!.use_states = guideGaps([
    'ResidentialPriceFlats',
  ]);
  const { container, press } = await guideMap('en', scene);
  press();
  expect(container.querySelector(gapPanel)?.getAttribute('data-zone')).toBe(
    partial,
  );
  expect(container.querySelector(gapPanel + ' [data-use]')).toBeNull();
});

for (const language of ['en', 'ar'] as const) {
  it(`shows only metre breaks and both guide prices in the table in ${language}`, async () => {
    const view = await mountedStage(language);
    await view.change({
      layerPayload: body.payload,
      registry: routeRegistry(body),
    });
    const metre =
      language === 'ar' ? 'ريال قطري لكل متر مربع' : 'QAR per square metre';
    const foot =
      language === 'ar' ? 'ريال قطري لكل قدم مربع' : 'QAR per square foot';
    const scales = view.container.querySelectorAll(
      '[data-part="class-legend"]',
    );
    expect(scales).toHaveLength(1);
    expect(view.plate()!.contains(scales[0]!)).toBe(true);
    for (const scale of scales) {
      const labels = scale.querySelectorAll('.chip-figure');
      expect([...labels].map((c) => c.textContent)).toEqual(
        [22, 32, 54, 86, 226].map((v) => v + metre),
      );
      expect(scale.textContent).not.toContain(foot);
    }
    fireEvent.click(
      view.plate()!.querySelector('[data-action="show-as-table"]')!,
    );
    const table = view.plate()!.querySelector('table')!;
    const rows = table.querySelectorAll('tbody tr');
    expect(rows).toHaveLength(10);
    const chips = rows[0]!.querySelectorAll<HTMLButtonElement>(
      'button[data-fact-chip="value"]',
    );
    expect([...chips].map((chip) => chip.textContent)).toEqual([
      '11' + metre,
      '1' + foot,
    ]);
    const features = body.payload.layers[0]!.features.filter(
      (f) => f.class_group === 'invented_commercial',
    );
    for (const [index, row] of rows.entries()) {
      const feature = features[index]!;
      const prices = [
        ...row.querySelectorAll<HTMLButtonElement>('[data-fact-chip="value"]'),
      ];
      expect(prices.map((chip) => chip.dataset.factId)).toEqual([
        feature.fact_id,
        feature.published_price_fact_id,
      ]);
      for (const chip of prices) {
        fireEvent.click(chip);
        expect(view.chain).toHaveBeenLastCalledWith(chip.dataset.factId);
      }
    }
    expect(numeralsOutsideChips(table)).toEqual([]);
  });
}

it('offers a different use when the requested commercial class is missing', () => {
  chooseUse('CommercialPrices');
  const view = render(
    <PublicLayers
      payload={body.payload}
      registry={routeRegistry(body)}
      language="en"
      onOpenChain={() => {}}
    />,
  );
  expect(
    view.container.querySelector('[data-commercial-missing]')?.textContent,
  ).toBe(
    'Commercial prices are unavailable here. Choose another use to see its guide prices.',
  );
  expect(
    view.container.querySelector('[data-use][aria-pressed="true"]'),
  ).toBeNull();
  fireEvent.click(
    view.container.querySelector('[data-use="invented_residential"]')!,
  );
  expect(view.container.querySelector('[data-commercial-missing]')).toBeNull();
  expect(
    view.container.querySelector(
      '[data-use="invented_residential"][aria-pressed="true"]',
    ),
  ).not.toBeNull();
});
