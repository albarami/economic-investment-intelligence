// @vitest-environment jsdom
import { act, cleanup } from '@testing-library/react';
import {
  choices,
  districts,
  guideMap,
  guideUses,
  partial,
} from '../fixtures/guide-districts';
import { CARD_STYLES } from '../question_lab/styles';
import { contrastRatio } from '../support/contrast';
import { readFileSync } from 'node:fs';
import { afterEach, expect, it, vi } from 'vitest';
import land from '../fixtures/land-price-layer.json';
import { routeRegistry } from '../fixtures/public-route-registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { overlayFor } from '../../src/stage/layers/overlay';
import {
  activeUse,
  chooseUse,
  forUse,
  landGroupKeys,
  readUseChoice,
  resetUseChoice,
} from '../../src/stage/layers/land-use';
const body = land as unknown as { facts: Fact[]; payload: LayerPayload };
const registry = routeRegistry(body);
const accepted = acceptPayload(body.payload, registry);
if (!accepted.ok) throw Error(accepted.code);
const layers = accepted.draw.layers;
afterEach(resetUseChoice);
it('uses held keys only, preserves group order and other layer identities', () => {
  expect(readUseChoice()).toEqual({ kind: 'initial' });
  expect(landGroupKeys(layers)).toEqual([
    'invented_commercial',
    'invented_residential',
  ]);
  expect(activeUse(landGroupKeys(layers), { kind: 'initial' })).toBe(
    'invented_commercial',
  );
  expect(
    activeUse(landGroupKeys(layers), {
      kind: 'chosen',
      key: 'invented_residential',
    }),
  ).toBe('invented_residential');
  expect(
    activeUse(landGroupKeys(layers), { kind: 'chosen', key: 'absent' }),
  ).toBe('invented_commercial');
  expect(activeUse([], { kind: 'initial' })).toBeNull();
  expect(landGroupKeys([])).toEqual([]);
  const other = { ...layers[0]!, key: 'zoning' };
  const selected = forUse([...layers, other], 'invented_residential');
  expect(selected[1]).toBe(other);
  expect(selected[0]!.features).toEqual(
    layers[0]!.features.filter((f) => f.class_group === 'invented_residential'),
  );
  expect(selected[0]!.classBreaks).toEqual([layers[0]!.classBreaks[1]]);
});
for (const clock of [false, true])
  it(`propagates use into overlay and later clock changes (${clock})`, () => {
    const overlay = overlayFor(body.payload, null, registry, clock);
    const props = vi.spyOn(overlay, 'setProps');
    const initial = overlay._props.layers as Array<{
      id: string;
      props: { data: { features: unknown[] } };
    }>;
    expect(
      initial.find((l) => l.id === 'land_prices:GeoJsonLayer')!.props.data
        .features,
    ).toHaveLength(10);
    chooseUse('invented_residential');
    function rows() {
      return (props.mock.lastCall![0].layers as typeof initial).find(
        (l) => l.id === 'land_prices:GeoJsonLayer',
      )!.props.data.features;
    }
    const expected = forUse(layers, 'invented_residential')[0]!.features;
    const assertRows = () =>
      expect(rows()).toEqual(
        expected.map((f) =>
          expect.objectContaining({
            properties: expect.objectContaining({
              featureId: f.feature_id,
              classId: f.class_id,
            }),
          }),
        ),
      );
    assertRows();
    if ('applySun' in overlay) {
      overlay.applySun([0, 0, 1], { setLight: vi.fn(), setSky: vi.fn() });
      assertRows();
      overlay.setClock(0);
      assertRows();
      overlay.applySun([0, 0, -1], { setLight: vi.fn(), setSky: vi.fn() });
      assertRows();
    }
    overlay.onRemove(null as never);
    props.mockClear();
    chooseUse('invented_commercial');
    expect(props).not.toHaveBeenCalled();
  });
it('keeps numeric values and facts outside the selected-use store', () => {
  const source = readFileSync('src/stage/layers/land-use.ts', 'utf8');
  for (const pattern of [
    /facts\//,
    /Number\(/,
    /parseFloat/,
    /Math\./,
    /<=/,
    />=/,
    /fact_id/,
    /\bvalue\b/,
  ])
    expect(source).not.toMatch(pattern);
});

const gap = {
  feature_id: 'district:INVENTED-district-b',
  name_segments: [{ kind: 'plain', text: 'INVENTED-district-b' }],
  reason_key: 'no_single_price_here',
  available_uses: ['invented_commercial'],
  ring: body.payload.layers[0]!.features[2]!.ring,
} as const;

function withGaps(...rows: unknown[]) {
  const layer = { ...body.payload.layers[0], not_ranked: rows };
  return acceptPayload({
    ...body.payload,
    layers: [layer as LayerPayload['layers'][number]],
  });
}

it('accepts a guide gap, including a district without any use', () => {
  expect(withGaps(gap).ok).toBe(true);
  expect(withGaps({ ...gap, available_uses: [] }).ok).toBe(true);
});

it.each([
  ['wrong reason', { ...gap, reason_key: 'missing_input' }],
  ['unknown use', { ...gap, available_uses: ['invented_other'] }],
  [
    'repeated use',
    { ...gap, available_uses: [...gap.available_uses, ...gap.available_uses] },
  ],
  ['empty string instead of a list', { ...gap, available_uses: '' }],
  ['malformed uses', { ...gap, available_uses: 'invented_commercial' }],
  [
    'complete district',
    { ...gap, available_uses: ['invented_commercial', 'invented_residential'] },
  ],
  ['extra field', { ...gap, other: true }],
])('refuses a guide gap with %s', (_, row) => {
  expect(withGaps(row)).toEqual({ ok: false, code: 'not_ranked_invalid' });
});
it('refuses a doubled guide district', () => {
  expect(withGaps(gap, gap)).toEqual({ ok: false, code: 'not_ranked_invalid' });
});

it('keeps the guide reason out of the electricity vocabulary', async () => {
  const hero = (await import('../fixtures/hero-layer.json')).default;
  const payload = structuredClone(hero.payload) as unknown as LayerPayload;
  payload.layers[0]!.not_ranked![0]!.reason_key = 'no_single_price_here';
  expect(acceptPayload(payload)).toEqual({
    ok: false,
    code: 'not_ranked_invalid',
  });
});

it.each(['dark', 'light'])(
  'mounted guide partitions the fills and outlines after every choice in %s',
  async (theme) => {
    const sheet = document.createElement('style');
    sheet.textContent = CARD_STYLES.join('\n');
    document.head.append(sheet);
    document.documentElement.dataset.theme = theme;
    const tokens = getComputedStyle(document.documentElement);
    const hex = (name: string) =>
      tokens.getPropertyValue('--eii-' + name).trim();
    const rgba = (name: string) => [
      ...hex(name)
        .slice(1)
        .match(/../g)!
        .map((pair) => Number.parseInt(pair, 16)),
      255,
    ];
    try {
      expect(
        contrastRatio(hex('line-strong'), hex('map-land')),
      ).toBeGreaterThanOrEqual(3);
      expect(
        contrastRatio(hex('seq-1'), hex('map-land')),
      ).toBeGreaterThanOrEqual(1.3);
      const { clock } = await guideMap('en');
      for (const [use] of [...guideUses, guideUses[0]]) {
        act(() => chooseUse(use));
        const parts = clock.getPayloadLayers();
        const priced = choices.includes(use);
        const outlines = parts.filter(
          (part) => part.id === 'land_prices:not_ranked',
        );
        expect(outlines.length, use).toBe(priced ? 0 : 1);
        type Paint = {
          filled: boolean;
          stroked: boolean;
          data: { features: { properties: { featureId: string } }[] };
          getLineColor: () => number[];
          getFillColor: (row: object) => number[];
          getLineWidth: number;
          lineWidthUnits: string;
        };
        const ids = (p: Paint) =>
          p.data.features.map((f) => f.properties.featureId);
        if (!priced) {
          const outline = outlines[0]!.props as unknown as Paint;
          expect(ids(outline)).toEqual([partial]);
          expect(outline.filled, 'unpriced ground').toBe(false);
          expect(outline.stroked).toBe(true);
          expect(outline.getLineColor()).toEqual(rgba('line-strong'));
        }
        const fills = parts.filter((part) => part.props.filled);
        expect(fills.map((p) => p.id)).toEqual(['land_prices:GeoJsonLayer']);
        const fill = fills[0]!.props as unknown as Paint;
        expect(ids(fill)).toEqual(
          (priced ? ['a', 'b'] : ['a']).map((k) => 'land:' + use + ':' + k),
        );
        expect(fill.getFillColor(fill.data.features[0]!)).toEqual(
          rgba('seq-1'),
        );
        expect(fill.getLineColor()).toEqual(rgba('map-land'));
        expect(fill).toMatchObject({
          stroked: true,
          getLineWidth: 1,
          lineWidthUnits: 'pixels',
        });
      }
    } finally {
      cleanup();
      sheet.remove();
      delete document.documentElement.dataset.theme;
    }
  },
);

it('admits every proper subset of the uses, including the empty set', () => {
  for (let mask = 0; mask < 2 ** guideUses.length - 1; mask++) {
    const available = guideUses
      .filter((_, i) => (mask & (1 << i)) !== 0)
      .map(([use]) => use);
    const scene = districts(available);
    expect(
      acceptPayload(scene.layerPayload, scene.registry).ok,
      available.join(','),
    ).toBe(true);
  }
});
