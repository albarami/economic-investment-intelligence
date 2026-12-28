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
import { chooseUse } from '../../src/stage/layers/land-use';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { overlayFor } from '../../src/stage/layers/overlay';
import type { LayerFeature } from '../../src/stage/layers/payload';
import { chooseSale } from '../../src/stage/layers/property-sales';
import { boundaryColor } from '../../src/stage/layers/ramp';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { factId } from '../fixtures/facts';
import { basePayload, plain } from '../fixtures/layers';
import { layerRegistry } from '../fixtures/layer-registry';
import { middleOf } from '../fixtures/middle-of-map';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { mountedStage } from '../unit/drawn-stage';

const first = 'استخدام افتراضي ألف';
const second = 'استخدام افتراضي باء';
const rows = [
  ['INVENTED-a', first, '2025', 43, 5],
  ['INVENTED-b', first, '2024', 41, 3],
  ['INVENTED-c', second, '2025', 44, 6],
  ['INVENTED-d', second, '2024', 42, 4],
] as const;
type SaleRow = readonly [string, string, string, number, number];

function sales(input: readonly SaleRow[] = rows) {
  const features = input.map<LayerFeature>(([id, use, year], index) => ({
    feature_id: id,
    name_segments: [plain('INVENTED district')],
    subject: 'statistic',
    geometry_kind: 'fill',
    ring: [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ],
    provenance: 'public',
    class_group: use,
    series: 'property_sales',
    year,
    metric_key: 'district_sale',
    fact_id: factId(index),
    deal_count_fact_id: factId(index + input.length),
  }));
  const registry = layerRegistry(
    input.flatMap(([, , , price, count], index) => [
      {
        id: factId(index),
        table: 'pub_property_sale',
        metric: 'district_sale',
        unit: 'qar_per_m2',
        value: price,
      },
      {
        id: factId(index + input.length),
        table: 'pub_property_sale',
        metric: 'district_sale_count',
        unit: 'count',
        value: count,
      },
    ]),
    'src_places',
  );
  const payload = basePayload({
    layers: [{ ...basePayload().layers[0]!, key: 'property_prices', features }],
  });
  return { features, registry, payload };
}

afterEach(() => {
  cleanup();
  resetArea();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function plate(language: 'en' | 'ar' = 'en', scene = sales()) {
  const open = vi.fn();
  const view = render(
    <PublicLayers
      language={language}
      registry={scene.registry}
      payload={scene.payload}
      onOpenChain={open}
    />,
  );
  const listed = () =>
    [...view.container.querySelectorAll('button[data-feature]')].map((node) =>
      node.getAttribute('data-feature'),
    );
  return { ...view, open, listed };
}

for (const language of ['en', 'ar'] as const) {
  it.each([true, false])(`T10 disputed sales ${language} %s`, (disputed) => {
    const scene = sales();
    if (disputed)
      Object.assign(scene.payload, {
        withheld: [{ reason_key: 'district_outlines_disagree' }],
      });
    const { container } = plate(language, scene);
    expect(
      container.textContent?.includes(
        language === 'ar'
          ? 'لا تُرسم مبيعات الحي إذا اختلفت حدوده بين خريطتين منشورتين.'
          : 'Sales of a district are not drawn where two published outlines of it disagree.',
      ),
    ).toBe(disputed);
  });
  it(`lists one sale and opens both facts with their own units in ${language}`, () => {
    const { container, listed, open, getByRole } = plate(language);
    expect(listed()).toEqual(['INVENTED-a']);
    const ar = language === 'ar';
    getByRole('group', { name: ar ? 'استخدام العقار' : 'Property use' });
    getByRole('group', { name: ar ? 'سنة البيع' : 'Sale year' });
    fireEvent.click(getByRole('button', { name: 'INVENTED district' }));
    const panel = container.querySelector('[data-part="feature-panel"]')!;
    expect(panel.textContent).toContain('INVENTED district');
    expect(
      panel.querySelector('[data-kind="published_text"] bdi[dir="auto"]')
        ?.textContent,
    ).toBe(first);
    expect(
      panel.querySelector('[data-kind="calendar_year"]')?.textContent,
    ).toBe('2025');
    const price = panel.querySelector(
      `button[data-fact-chip="value"][data-fact-id="${factId(0)}"]`,
    )!;
    expect(price.textContent).toContain('43');
    expect(price.textContent).toContain(
      ar ? 'ريال قطري لكل متر مربع' : 'QAR per square metre',
    );
    const count = panel.querySelector(`[data-fact-id="${factId(4)}"]`);
    expect(count).not.toBeNull();
    expect(count?.textContent).toContain('5');
    expect(count?.textContent).toContain(ar ? 'صفقات' : 'deals');
    expect(panel.textContent).not.toContain(ar ? 'أشخاص' : 'people');
    fireEvent.click(price);
    fireEvent.click(count!);
    expect(open.mock.calls).toEqual([[factId(0)], [factId(4)]]);
    expect(numeralsOutsideChips(container)).toEqual([]);
  });
}

it('draws only the active use and year and redraws locally', () => {
  const scene = sales();
  const overlay = overlayFor(scene.payload, null, scene.registry);
  const props = vi.spyOn(overlay, 'setProps');
  const initial = overlay._props.layers;
  function drawn(layers: typeof initial) {
    return layers
      .find((layer) => layer.id === 'property_prices:GeoJsonLayer')
      ?.props.data.features.map((f) => f.properties.featureId);
  }
  try {
    expect(drawn(initial)).toEqual(['INVENTED-a']);
    const view = plate('en', scene);
    const updated = () =>
      drawn(props.mock.lastCall![0].layers as typeof initial);
    fireEvent.click(view.getByRole('button', { name: second }));
    expect(updated()).toEqual(['INVENTED-c']);
    fireEvent.click(view.getByRole('button', { name: '2024' }));
    expect(updated()).toEqual(['INVENTED-d']);
    act(resetArea);
    expect(updated()).toEqual(['INVENTED-a']);
  } finally {
    overlay.onRemove(null as never);
  }
  props.mockClear();
  act(resetArea);
  expect(props).not.toHaveBeenCalled();
});

it.each([
  ['pointer', 1],
  ['pointer', 101],
  ['Enter', 1],
  ['Enter', 101],
] as const)(
  'the mounted map answers a press with the fact of the chosen year: %s, %i names',
  async (way, districts) => {
    const scene = sales(rows.slice(0, 2));
    // Many districts on one place, each with the two rows of its two years.
    scene.payload.layers[0]!.features = scene.features.flatMap((feature) =>
      Array.from({ length: districts }, (_, index) => ({
        ...feature,
        feature_id: `${feature.feature_id}-${index}`,
      })),
    );
    // As map-boot.ts does it: one overlay stays on the map, and it takes the
    // layers of the overlay of each payload as they are at that moment.
    const { target } = middleOf(0.6, 0.3);
    const mounted = overlayFor(null, null, undefined, true);
    if (!('setPayloadLayers' in mounted)) throw new Error('no mounted overlay');
    const { chain, change, container, getByRole, handle } =
      await mountedStage();
    vi.mocked(handle.mountOverlay).mockImplementation((overlay) =>
      mounted.setPayloadLayers(overlay.getPayloadLayers!()),
    );
    act(() => void mounted.onAdd(target));
    await change({
      layerPayload: scene.payload,
      registry: scene.registry,
      overlayFactory: (payload, registry) =>
        overlayFor(payload, null, registry ?? undefined, true),
    });
    const panel = () => container.querySelector('[data-part="feature-panel"]');
    const press = () => {
      if (way === 'pointer') {
        // The click of deck.gl: the handler of the drawn layer itself.
        const [layer] = mounted.getPayloadLayers();
        const { data, onClick } = layer!.props as unknown as {
          data: { features: object[] };
          onClick: (info: object) => unknown;
        };
        const [object] = data.features;
        const at = { x: 320, y: 240, coordinate: [0.6, 0.3] };
        act(() => void onClick({ ...at, layer, object }));
        return;
      }
      const centre = container.querySelector('[data-action="press-centre"]');
      expect(centre === null, 'a short list has buttons').toBe(districts === 1);
      const key = centre ?? container.querySelector('button[data-feature]')!;
      fireEvent.keyDown(key, { key: 'Enter' });
    };
    const answers = (year: string, fact: string) => {
      press();
      expect(
        panel()?.querySelector('[data-kind="calendar_year"]')?.textContent,
        `the year of the answer in ${year}`,
      ).toBe(year);
      fireEvent.click(panel()!.querySelector('[data-fact-chip="value"]')!);
      expect(chain).toHaveBeenLastCalledWith(fact);
    };
    answers('2025', factId(0));
    fireEvent.click(getByRole('button', { name: '2024' }));
    expect(panel(), 'the answer of the other year is gone').toBeNull();
    answers('2024', factId(1));
    fireEvent.click(getByRole('button', { name: '2025' }));
    answers('2025', factId(0));
    act(() => mounted.onRemove(target));
  },
);

it('hands the map the new rows only while the sales are open', async () => {
  const { change, handle, unmount } = await mountedStage();
  const snapshot = {
    onAdd: vi.fn(),
    onRemove: vi.fn(),
    getPayloadLayers: () => [],
  };
  const overlayFactory = () => snapshot;
  const mount = vi.mocked(handle.mountOverlay);
  const { payload: layerPayload, registry } = sales();
  for (const leave of [() => change({ overlayFactory }), unmount]) {
    await change({ layerPayload, registry, overlayFactory });
    mount.mockClear();
    act(() => chooseSale({ series: 'property_sales', period: '2024' }));
    expect(mount).toHaveBeenCalledExactlyOnceWith(snapshot);
    // The use of the land is no choice of this layer.
    act(() => chooseUse(first));
    expect(mount).toHaveBeenCalledTimes(1);
    await leave();
    mount.mockClear();
    act(() => chooseSale({}));
    expect(mount).not.toHaveBeenCalled();
  }
});

it('fills every district of the first view in the neutral colour', () => {
  const scene = sales();
  const overlay = overlayFor(scene.payload, null, scene.registry);
  try {
    const layer = overlay._props.layers.find(
      (row) => row.id === 'property_prices:GeoJsonLayer',
    )!;
    const [red, green, blue] = boundaryColor();
    expect(layer.props.filled).toBe(true);
    expect(layer.props.data.features).toHaveLength(1);
    for (const feature of layer.props.data.features) {
      expect(layer.props.getFillColor(feature)).toEqual([red, green, blue, 64]);
      expect(layer.props.getLineColor(feature)).toEqual(boundaryColor());
    }
  } finally {
    overlay.onRemove(null as never);
  }
});

it('opens on residential sales until the visitor chooses another use', () => {
  const scene = sales([
    ['INVENTED-a', 'agricultural', '2024', 43, 5],
    ['INVENTED-b', 'commercial', '2026', 41, 3],
    ['INVENTED-c', 'residential', '2026', 44, 6],
    ['INVENTED-d', 'residential', '2024', 42, 4],
  ]);
  const { getByRole, listed } = plate('en', scene);
  const uses = within(getByRole('group', { name: 'Property use' }));
  const pressed = () => uses.getByRole('button', { pressed: true }).textContent;
  expect(uses.getAllByRole('button').map((row) => row.textContent)).toEqual([
    'agricultural',
    'commercial',
    'residential',
  ]);
  expect(pressed()).toBe('residential');
  expect(listed()).toEqual(['INVENTED-c']);
  fireEvent.click(getByRole('button', { name: '2024' }));
  expect(pressed()).toBe('residential');
  expect(listed()).toEqual(['INVENTED-d']);
  fireEvent.click(getByRole('button', { name: 'agricultural' }));
  fireEvent.click(getByRole('button', { name: 'Property sales' }));
  expect(pressed()).toBe('agricultural');
  expect(listed()).toEqual(['INVENTED-a']);
  act(resetArea);
  expect(pressed()).toBe('residential');
  expect(listed()).toEqual(['INVENTED-c']);
});

it('supports click, Enter, Space and reset for both choices and closes hidden panels', () => {
  const { container, getByRole, queryAllByRole, listed } = plate();
  expect(queryAllByRole('group')).toHaveLength(3);
  const series = within(getByRole('group', { name: 'Sales series' }));
  expect(series.getAllByRole('button')).toHaveLength(1);
  expect(series.getByRole('button', { pressed: true }).textContent).toBe(
    'Property sales',
  );
  const uses = within(getByRole('group', { name: 'Property use' }));
  const years = within(getByRole('group', { name: 'Sale year' }));
  const panel = () => container.querySelector('[data-part="feature-panel"]');
  const check = (index: number) => {
    const [id, use, year] = rows[index]!;
    expect(listed()).toEqual([id]);
    expect(uses.getByRole('button', { pressed: true }).textContent).toBe(use);
    expect(years.getByRole('button', { pressed: true }).textContent).toBe(year);
    const button = years.getByRole('button', { name: year });
    expect(button.querySelector('[data-kind="calendar_year"]')).not.toBeNull();
  };
  check(0);
  for (const [name, key, index] of [
    [second, 'click', 2],
    ['2024', 'click', 3],
    [first, 'Enter', 1],
    ['2025', 'Enter', 0],
    [second, ' ', 2],
    ['2024', ' ', 3],
  ] as const) {
    fireEvent.click(getByRole('button', { name: 'INVENTED district' }));
    expect(panel()).not.toBeNull();
    const button = getByRole('button', { name, pressed: false });
    button.focus();
    if (key === 'click') fireEvent.click(button);
    else fireEvent.keyDown(button, { key });
    expect(document.activeElement).toBe(button);
    expect(panel()).toBeNull();
    check(index);
  }
  act(resetArea);
  check(0);
});

it('falls back to the first available year of a newly chosen use', () => {
  const scene = sales();
  scene.features.pop();
  const view = plate('en', scene);
  expect(view.listed()).toEqual(['INVENTED-a']);
  fireEvent.click(view.getByRole('button', { name: '2024' }));
  fireEvent.click(view.getByRole('button', { name: second }));
  expect(view.listed()).toEqual(['INVENTED-c']);
  expect(view.queryByRole('button', { name: '2024' })).toBeNull();
});

for (const field of ['class_group', 'year', 'deal_count_fact_id'] as const) {
  it(`refuses a sale without ${field}`, () => {
    const { features, payload, registry } = sales();
    expect(acceptPayload(payload, registry).ok).toBe(true);
    delete features[0]![field];
    expect(acceptPayload(payload, registry)).toEqual({
      ok: false,
      code: 'sale_fields_missing',
    });
  });
}

it('refuses a price bound as the count', () => {
  const { features, payload, registry } = sales();
  features[0]!.deal_count_fact_id = factId(0);
  expect(acceptPayload(payload, registry)).toEqual({
    ok: false,
    code: 'measure_on_named_feature',
  });
});
