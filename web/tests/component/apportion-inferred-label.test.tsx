// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { text, type Language } from '../../src/i18n';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { factId } from '../fixtures/facts';
import { plain } from '../fixtures/layers';
import { layerRegistry } from '../fixtures/layer-registry';
import { numeralsOutsideChips } from '../fixtures/numerals';

const DRAWN_GEOGRAPHY = 'gx_drawn_aleph';
const PARENT_GEOGRAPHY = 'gx_parent_aleph';
const METHOD_ID = 'method_apportion';
const CHAIN_ID = factId(0);
const FEATURE_ID = 'stat_apportioned';

afterEach(() => {
  cleanup();
});

function payload(): LayerPayload {
  return {
    selected_feature_id: FEATURE_ID,
    gazetteer_points: [],
    layers: [
      {
        key: 'property_prices',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_stat',
        features: [
          {
            feature_id: FEATURE_ID,
            metric_key: 'district_sale',
            series: 'property_sales',
            fact_id: CHAIN_ID,
            class_group: 'INVENTED-use',
            year: '2025',
            deal_count_fact_id: factId(1),
            provenance: 'public',
            subject: 'statistic',
            geometry_kind: 'fill',
            apportioned_from: PARENT_GEOGRAPHY,
            evidence_status: 'inferred',
            method_id: METHOD_ID,
            geography_code: DRAWN_GEOGRAPHY,
            ring: [
              [0, 0],
              [1, 0],
              [1, 1],
              [0, 1],
              [0, 0],
            ],
          },
        ],
      },
    ],
    sources: [
      {
        sourceId: 'src_stat',
        attribution: [plain('Sample statistic credit')],
        retrievalDate: '2024-03-14',
        publisher: [plain('Sample Publisher')],
        datasetOrPage: 'Sample statistic page',
        licenceOrTerms: 'Terms recorded for this sample',
        geographyCode: 'gx_official_aleph',
      },
    ],
  };
}

function registry() {
  return layerRegistry([
    {
      id: CHAIN_ID,
      metric: 'district_sale',
      table: 'pub_property_sale',
      unit: 'qar_per_m2',
    },
    {
      id: factId(1),
      metric: 'district_sale_count',
      table: 'pub_property_sale',
      value: 7,
    },
  ]);
}

for (const language of ['en', 'ar'] as const) {
  it(`shows the visible inferred label with method and geography in ${language}`, () => {
    const view = render(
      <PublicLayers
        payload={payload()}
        language={language}
        registry={registry()}
        onOpenChain={() => undefined}
      />,
    );
    const panel = view.container.querySelector('[data-part="apportion"]');
    expect(panel).not.toBeNull();
    expect(panel?.getAttribute('data-geography')).toBe(DRAWN_GEOGRAPHY);
    expect(
      panel?.querySelector('[data-mark="status"] .mark-word')?.textContent ??
        '',
    ).toBe(inferredWord(language));
    expect(panel?.textContent ?? '').toContain(
      text(language, 'layers.apportion.method'),
    );
    expect(panel?.textContent ?? '').toContain(
      text(language, 'layers.apportion.geography'),
    );
    expect(
      panel?.querySelector('[data-record="apportion-method"]')?.textContent ??
        '',
    ).not.toContain(METHOD_ID);
    expect(payload().layers[0]?.features[0]?.method_id).toBe(METHOD_ID);
    expect(
      panel?.querySelector('[data-record="apportion-geography"]')
        ?.textContent ?? '',
    ).not.toContain(DRAWN_GEOGRAPHY);
    expect(
      panel?.querySelector('[data-record="apportion-geography"]')?.textContent,
    ).toBeTruthy();
    expect(numeralsOutsideChips(panel ?? view.container)).toEqual([]);
  });
}

function inferredWord(language: Language): string {
  return text(language, 'drawer.status.inferred');
}
