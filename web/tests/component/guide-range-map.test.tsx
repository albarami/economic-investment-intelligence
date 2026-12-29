// @vitest-environment jsdom
import { cleanup, fireEvent, isInaccessible } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { chooseUse, resetUseChoice } from '../../src/stage/layers/land-use';
import { releaseAreaClient, resetArea } from '../../src/state/area-actions';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { fillColor } from '../../src/stage/layers/ramp';
import {
  boundIds,
  homes,
  rangeScene,
  district,
} from '../fixtures/guide-ranges';
import { guideMap, splitDistrict } from '../fixtures/guide-districts';
import { createRegistry } from '../../src/facts/registry';

afterEach(() => {
  delete document.documentElement.dataset.theme;
  cleanup();
  resetUseChoice();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function neighbours() {
  const scene = rangeScene();
  Object.assign(scene.range, { low_position: 'above', high_position: 'above' });
  Object.assign(scene.metre, { low_position: 'below', high_position: 'below' });
  for (const { fact } of scene.input.facts) {
    if (fact.fact_id === scene.metre.low_fact_id) fact.value = 110;
    if (fact.fact_id === scene.metre.high_fact_id) fact.value = 190;
  }
  for (const [index, zone] of scene.layer.not_ranked!.entries()) {
    const x = (index + 1) * 3;
    zone.ring = [
      [x, 0],
      [x + 3, 0],
      [x + 3, 3],
      [x, 3],
      [x, 0],
    ];
  }
  scene.layer.not_ranked = scene.layer.not_ranked!.slice(0, 4);
  return { ...scene, registry: createRegistry(scene.input) };
}

async function show(language: 'en' | 'ar', scene = neighbours()) {
  chooseUse(homes);
  return guideMap(language, scene);
}

it.each(['en', 'ar'] as const)(
  'distinguishes a single, dear and cheap ranges and a gap in %s',
  async (language) => {
    document.documentElement.dataset.theme =
      language === 'en' ? 'light' : 'dark';
    const view = await show(language);
    const parts = view.clock.getPayloadLayers();
    function marks(id: string) {
      return parts.flatMap((part) => {
        const { data, filled, getFillColor } = part.props as {
          data: { features?: { properties: { featureId: string } }[] };
          filled: boolean;
          getFillColor: (row: unknown) => number[];
        };
        const row = data.features?.find(
          (feature) => feature.properties.featureId === id,
        );
        return row && filled ? [getFillColor(row)] : [];
      });
    }
    const price = marks('land:' + homes + ':a');
    const high = marks(district('b') + ':' + homes);
    const low = marks(district('c') + ':' + homes);
    const gap = marks(district('e') + ':' + homes);
    expect(high).not.toEqual(gap);
    expect(low).not.toEqual(gap);
    expect(high).not.toEqual(low);
    expect(high).toHaveLength(2);
    const dark = [8, 22, 35, 255];
    const light = [255, 255, 255, 255];
    expect(high[0]).toEqual(language === 'en' ? dark : light);
    expect(low[0]).toEqual(language === 'en' ? light : dark);
    expect(low).toHaveLength(2);
    expect(price).toHaveLength(1);
    expect(gap).toHaveLength(0);
    const stripe = parts.find((part) => part.id === 'land_prices:range-high');
    expect(stripe?.props.extensions).toHaveLength(1);
    expect(stripe?.props.pickable).toBe(false);
    expect(high[0]).not.toEqual(fillColor('band_mid_low'));
    expect(low[0]).not.toEqual(fillColor('band_low'));
    const key = view.plate()!;
    expect(key).not.toBeNull();
    expect(
      view.container.querySelectorAll('[data-part="class-legend"]'),
    ).toHaveLength(1);
    expect(key.textContent).toContain(
      language === 'en'
        ? 'Above all single prices'
        : 'أعلى من كل الأسعار المفردة',
    );
    expect(key.textContent).toContain(
      language === 'en'
        ? 'Below all single prices'
        : 'أدنى من كل الأسعار المفردة',
    );
    for (const label of language === 'en'
      ? ['Single price', 'Published range', 'Guide price for another use only']
      : ['سعر واحد', 'نطاق سعري منشور', 'سعر استرشادي لاستخدام آخر فقط']) {
      expect(key.textContent?.split(label)).toHaveLength(2);
    }
  },
);

it('keeps a verification failure distinct from an empty outline', async () => {
  const view = await show('en');
  const dots = view.clock
    .getPayloadLayers()
    .find((part) => part.id === 'land_prices:withheld');
  expect(dots?.props.data).toMatchObject({
    features: [{ properties: { featureId: district('d') + ':' + homes } }],
  });
  expect(dots?.props.pickable).toBe(false);
  expect(view.plate()?.textContent).toContain(
    'The guide entry could not be verified.',
  );
});

it.each(['en', 'ar'] as const)(
  'reads both limits at the keyboard in %s',
  async (language) => {
    const view = await show(language);
    const button = view.container.querySelector<HTMLButtonElement>(
      '[data-not-ranked="' + district('b') + ':' + homes + '"]',
    );
    expect(button).not.toBeNull();
    button!.focus();
    fireEvent.keyDown(button!, { key: 'Enter' });
    const panel = view.container.querySelector(
      '[data-part="not-ranked-panel"]',
    );
    expect(
      panel?.querySelector('[role="group"]')?.getAttribute('aria-label'),
    ).toBe(language === 'en' ? 'Published range' : 'نطاق سعري منشور');
    expect(panel?.closest('[aria-live="polite"]')).not.toBeNull();
    expect(
      [...panel!.querySelectorAll('.guide-limit')]
        .filter((end) => !isInaccessible(end))
        .map((end) =>
          [...end.querySelectorAll('[data-fact-id]')].map((chip) =>
            chip.getAttribute('data-fact-id'),
          ),
        ),
    ).toEqual([
      [boundIds[0], boundIds[2]],
      [boundIds[1], boundIds[3]],
    ]);
  },
);

function unscaled() {
  const scene = neighbours();
  const { layer } = scene;
  layer.features = [];
  layer.class_breaks = [{ group_key: homes, breaks: [] }];
  layer.not_ranked = layer.not_ranked!.slice(0, 2);
  layer.source_chain_fact_id = scene.range.low_fact_id;
  for (const zone of layer.not_ranked) {
    zone.available_uses = [];
    Object.assign(zone.use_states![0]!, {
      low_position: 'unscaled',
      high_position: 'unscaled',
    });
  }
  return scene;
}

it('draws both unscaled ranges without inventing a band', async () => {
  const view = await show('en', unscaled());
  expect(view.clock.getPayloadLayers().map((part) => part.id)).toContain(
    'land_prices:range-high',
  );
  const key = view.plate();
  expect(key).not.toBeNull();
  expect(key?.textContent).toContain(
    'This use has ranges only. There is no colour scale.',
  );
  expect(key?.querySelector('[data-class]')).toBeNull();
  expect(key?.textContent).not.toContain('Single price');
  fireEvent.click(key!.querySelector('[data-action="show-as-table"]')!);
  expect(key?.querySelectorAll('.guide-limit')).toHaveLength(4);
});

it.each([
  ['unknown upper', { high_position: 'surprising' }],
  ['unknown lower', { low_position: 'surprising' }],
  ['wrong type', { low_position: ['above'] }],
  ['absent band', { low_position: 'band_high' }],
  ['backwards', { high_position: 'below' }],
  ['unscaled on a scale', { high_position: 'unscaled' }],
] as const)('refuses %s with its own range check', (_, change) => {
  const scene = neighbours();
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  Object.assign(scene.range, change);
  expect(check()).toEqual({ ok: false, code: 'not_ranked_invalid' });
});

it.each(['low_position', 'high_position'])(
  'refuses missing %s alone',
  (name) => {
    const scene = neighbours();
    const check = () => acceptPayload(scene.layerPayload, scene.registry);
    expect(check().ok).toBe(true);
    Reflect.deleteProperty(scene.range, name);
    expect(check()).toEqual({ ok: false, code: 'not_ranked_invalid' });
  },
);

it('refuses an empty scale without a range', () => {
  const scene = unscaled();
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  scene.layer.not_ranked = [];
  expect(check()).toEqual({ ok: false, code: 'class_break_invalid' });
});

it('refuses an empty scale when the only pair belongs to a different use', () => {
  const scene = unscaled();
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  scene.layer.class_breaks![0]!.group_key = 'invented_alternative';
  expect(check()).toEqual({ ok: false, code: 'class_break_invalid' });
});

it('refuses an empty scale when only unverified entries remain', () => {
  const scene = unscaled();
  scene.layer.not_ranked = scene.layer.not_ranked!.slice(0, 1);
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  scene.layer.not_ranked[0]!.use_states = [scene.withheld];
  expect(check()).toEqual({ ok: false, code: 'class_break_invalid' });
});

it('refuses an older unplaced answer on a new empty scale', () => {
  const scene = unscaled();
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  Reflect.deleteProperty(scene.range, 'low_position');
  Reflect.deleteProperty(scene.range, 'high_position');
  expect(check()).toEqual({ ok: false, code: 'not_ranked_invalid' });
});

it('refuses a priced band on an unscaled use', () => {
  const scene = unscaled();
  const check = () => acceptPayload(scene.layerPayload, scene.registry);
  expect(check().ok).toBe(true);
  Object.assign(scene.range, { high_position: 'above' });
  expect(check()).toEqual({ ok: false, code: 'not_ranked_invalid' });
});

it.each(['band_low', 'band_mid_low'] as const)(
  'uses both colours with the lower limit in %s',
  async (low) => {
    const scene = neighbours();
    Object.assign(scene.range, {
      low_position: low,
      high_position: 'band_mid_low',
    });
    const prices = low === 'band_low' ? [323, 538, 30, 50] : [431, 538, 40, 50];
    scene.bounds.forEach((row, index) => {
      row!.fact.value = prices[index]!;
    });
    scene.registry = createRegistry(scene.input);
    const view = await show('en', scene);
    const layers = view.clock
      .getPayloadLayers()
      .filter((part) => part.id.startsWith('land_prices:range-'));
    expect(layers).toHaveLength(2);
    const actual = layers.map((part) => {
      const { data, getFillColor } = part.props as {
        data: { features: unknown[] };
        getFillColor: (row: unknown) => number[];
      };
      return getFillColor(data.features[0]);
    });
    expect(actual).toEqual([fillColor(low), fillColor('band_mid_low')]);
    expect(layers[1]!.props.extensions).toHaveLength(1);
  },
);

it('replaces both endpoint fills on a change of outline within one district', async () => {
  const scene = splitDistrict();
  for (const zone of [scene.first, scene.second])
    Object.assign(zone.use_states[0]!, {
      low_position: 'above',
      high_position: 'above',
    });
  const view = await guideMap('en', scene);
  for (const zone of [scene.first, scene.second]) {
    const choice = view.container.querySelector(
      '[data-use="' + zone.use_states[0]!.use_category + '"]',
    );
    expect(choice).not.toBeNull();
    fireEvent.click(choice!);
    for (const end of ['low', 'high']) {
      const part = view.clock
        .getPayloadLayers()
        .find((item) => item.id === 'land_prices:range-' + end);
      expect(part?.props.data).toMatchObject({
        features: [
          {
            properties: { featureId: zone.feature_id },
            geometry: { coordinates: [zone.ring] },
          },
        ],
      });
    }
  }
});

it('does not describe every price as equal when the only single is beside ranges', async () => {
  const scene = neighbours();
  scene.layer.features = scene.layer.features.filter(
    (row) => row.class_group !== homes || row.class_id === 'band_low',
  );
  const group = scene.layer.class_breaks![1]!;
  group.breaks = group.breaks.slice(0, 1);
  const view = await show('en', scene);
  expect(view.plate()).not.toBeNull();
  expect(view.plate()?.textContent).toContain('All single prices are equal.');
  expect(view.plate()?.textContent).not.toContain(
    'Every value here is the same',
  );
});

it('keeps singles from the older answer and gives its unplaced ranges a neutral stripe', async () => {
  chooseUse(homes);
  const view = await guideMap('en', rangeScene());
  const ids = view.clock.getPayloadLayers().map((part) => part.id);
  expect(ids).toContain('land_prices:GeoJsonLayer');
  expect(ids).toContain('land_prices:range-high');
});
