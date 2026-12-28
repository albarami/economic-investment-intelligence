// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { text } from '../../src/i18n';
import { filterPublicToOutline } from '../../src/stage/layers/area-filter';
import { polygonRows } from '../../src/stage/layers/overlay';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import fixture from '../fixtures/construction-pipeline.json';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { pressFeature } from '../fixtures/press';

const { payload, registry } = fixture as {
  payload: LayerPayload;
  registry: RegistryInput;
};
const outline = {
  type: 'Polygon',
  coordinates: [
    [
      [3, 1],
      [4, 1],
      [4, 2],
      [3, 2],
      [3, 1],
    ],
  ],
} as const;
const code = 'municipality:SYN-aleph';

afterEach(cleanup);

for (const language of ['en', 'ar'] as const) {
  it(`names the permit chip for new buildings in ${language}`, () => {
    const monthly = structuredClone(payload);
    monthly.layers[0]!.month = '2025-03';
    const { container } = render(
      <PublicLayers
        payload={monthly}
        language={language}
        registry={createRegistry(registry)}
        onOpenChain={() => undefined}
      />,
    );
    const chip = container.querySelector(
      '[data-part="permit-type"] [data-fact-chip]',
    );
    expect(chip?.textContent).toBe(
      language === 'en' ? 'Permits for new buildings' : 'رخص المباني الجديدة',
    );
    expect(chip?.textContent).not.toContain(
      language === 'en' ? 'New building permits' : 'رخص بناء جديدة',
    );
  });

  it(`keeps the official permit polygon and labels the drawn estimate in ${language}`, () => {
    const facts = createRegistry(registry);
    const filtered = filterPublicToOutline(payload, outline, null);
    const accepted = acceptPayload(filtered, facts);
    expect(accepted.ok, accepted.ok ? '' : accepted.code).toBe(true);
    if (!accepted.ok) return;
    const layer = accepted.draw.layers[0]!;
    expect(layer.key).toBe('construction_pipeline');
    const [official, drawn] = layer.features;
    expect(official?.geography_code).toBe(code);
    expect(official?.apportioned_from).toBeUndefined();
    const polygons = polygonRows(layer.features);
    expect(polygons[0]?.geometry).toEqual({
      type: 'Polygon',
      coordinates: [
        [
          [3, 1],
          [5, 1],
          [5, 3],
          [3, 3],
          [3, 1],
        ],
      ],
    });
    expect(polygons[1]?.geometry).toEqual(outline);
    expect(drawn?.apportioned_from).toBe(code);
    expect(drawn?.geography_code).toBe(code);
    const { container } = render(
      <PublicLayers
        payload={filtered}
        language={language}
        registry={facts}
        onOpenChain={() => undefined}
      />,
    );
    const panel = container.querySelector('[data-part="apportion"]');
    expect(panel?.getAttribute('data-geography')).toBe(code);
    expect(
      panel?.querySelector('[data-mark="status"] .mark-word')?.textContent,
    ).toBe(text(language, 'drawer.status.inferred'));
    expect(panel?.textContent).toContain(
      text(language, 'layers.apportion.method'),
    );
    expect(panel?.textContent).toContain(
      text(language, 'layers.apportion.geography'),
    );
    expect(
      panel?.querySelector('[data-record="apportion-method"]')?.textContent,
    ).not.toContain(drawn?.method_id);
    expect(drawn?.method_id).toBe('area@C18-v1');
    expect(
      panel?.querySelector('[data-record="apportion-geography"]')?.textContent,
    ).not.toContain(code);
    expect(
      panel?.querySelector('[data-record="apportion-method"]')?.textContent,
    ).toContain(language === 'ar' ? 'نقدّر' : 'estimate');
    const unit = language === 'en' ? 'building permits' : 'رخصة بناء';
    expect(
      container.querySelector('[data-fact-chip="value"] .chip-unit')
        ?.textContent,
    ).toBe(unit);
    expect(numeralsOutsideChips(container)).toEqual([]);
    pressFeature(official!.feature_id);
    expect(container.querySelector('[data-part="apportion"]')).toBeNull();
    const chip = container.querySelector('[data-fact-chip="value"]');
    expect(chip?.getAttribute('data-fact-id')).toBe(official?.fact_id);
    expect(chip?.querySelector('.chip-unit')?.textContent).toBe(unit);
    expect(numeralsOutsideChips(container)).toEqual([]);
  });
}

it('refuses a foreign metric on construction_pipeline', () => {
  const altered = structuredClone(payload);
  const feature = altered.layers[0]!.features[0];
  if (feature) feature.metric_key = 'district_sale';
  expect(acceptPayload(altered)).toEqual({
    ok: false,
    code: 'measure_on_named_feature',
  });
});
