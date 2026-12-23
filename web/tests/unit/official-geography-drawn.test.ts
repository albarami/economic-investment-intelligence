import { expect, it } from 'vitest';

import type { AreaOutline } from '../../src/api/areas';
import { filterPublicToOutline } from '../../src/stage/layers/area-filter';
import type {
  AttributionSource,
  LayerFeature,
  LayerPayload,
} from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { factId } from '../fixtures/facts';
import { plain } from '../fixtures/layers';
import { layerRegistry } from '../fixtures/layer-registry';

const OFFICIAL_GEOGRAPHY = 'gx_official_aleph';
const DRAWN_GEOGRAPHY = 'gx_drawn_aleph';
const PARENT_GEOGRAPHY = 'gx_parent_aleph';
const METHOD_ID = 'method_apportion';
const CHAIN_ID = factId(0);
const STAT_SOURCE = 'src_stat';
const RING = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
  [0, 0],
] as const;

const outlines: readonly { type: AreaOutline['type']; outline: AreaOutline }[] =
  [
    {
      type: 'Polygon',
      outline: { type: 'Polygon', coordinates: [RING] },
    },
    {
      type: 'Circle',
      outline: { type: 'Circle', coordinates: [0.2, 0.2], radius_m: 250 },
    },
  ];

function registry() {
  return layerRegistry([
    {
      id: CHAIN_ID,
      metric: 'district_sale',
      table: 'pub_property_sale',
      unit: 'qar_per_m2',
      sourceIds: [STAT_SOURCE],
    },
    {
      id: factId(1),
      metric: 'district_sale_count',
      table: 'pub_property_sale',
      value: 7,
    },
  ]);
}

function credit(sourceId: string, geographyCode?: string): AttributionSource {
  return {
    sourceId,
    attribution: [plain('Sample statistic credit')],
    retrievalDate: '2024-03-14',
    publisher: [plain('Sample Publisher')],
    datasetOrPage: 'Sample statistic page',
    licenceOrTerms: 'Terms recorded for this sample',
    ...(geographyCode === undefined ? {} : { geographyCode }),
  };
}

function point(
  featureId: string,
  position?: readonly [number, number],
): LayerFeature {
  return {
    feature_id: featureId,
    metric_key: 'place_listing',
    provenance: 'public',
    subject: 'place',
    geometry_kind: 'point',
    position,
  };
}

function statistic(
  featureId: string,
  geographyCode: string,
  apportionedFrom?: string,
  evidenceStatus?: 'inferred' | 'observed',
): LayerFeature {
  return {
    feature_id: featureId,
    metric_key: 'district_sale',
    series: 'property_sales',
    fact_id: CHAIN_ID,
    class_group: 'INVENTED-use',
    year: '2025',
    deal_count_fact_id: factId(1),
    provenance: 'public',
    subject: 'statistic',
    geometry_kind: 'fill',
    source_id: STAT_SOURCE,
    geography_code: geographyCode,
    ring: RING,
    ...(apportionedFrom === undefined
      ? {}
      : {
          apportioned_from: apportionedFrom,
          evidence_status: evidenceStatus,
          method_id: METHOD_ID,
        }),
  };
}

function payload(features: readonly LayerFeature[]): LayerPayload {
  return {
    layers: [
      {
        key: 'public_places',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: [
          point('inside', [0.2, 0.2]),
          point('outside', [2, 2]),
          point('unplaced'),
        ],
      },
      {
        key: 'property_prices',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: STAT_SOURCE,
        features: [...features],
      },
    ],
    sources: [credit('src_places'), credit(STAT_SOURCE, OFFICIAL_GEOGRAPHY)],
    gazetteer_points: [],
  };
}

function drawn(body: LayerPayload, outline: AreaOutline) {
  const filtered = filterPublicToOutline(body, outline, {
    public_places: ['inside'],
  });
  return {
    filtered,
    accepted: acceptPayload(filtered, registry()),
  };
}

for (const entry of outlines) {
  it(`draws a public statistic on its official geography under ${entry.type}`, () => {
    const body = payload([
      statistic('stat_official', OFFICIAL_GEOGRAPHY),
      statistic(
        'stat_apportioned',
        DRAWN_GEOGRAPHY,
        PARENT_GEOGRAPHY,
        'inferred',
      ),
    ]);
    const source = body.sources.find((row) => row.sourceId === STAT_SOURCE);
    const { accepted } = drawn(body, entry.outline);
    expect(entry.outline.type).toBe(entry.type);
    expect(accepted.ok).toBe(true);
    if (!accepted.ok) return;
    const points = accepted.draw.layers.find(
      (layer) => layer.key === 'public_places',
    );
    const prices = accepted.draw.layers.find(
      (layer) => layer.key === 'property_prices',
    );
    const official = prices?.features.find(
      (feature) => feature.feature_id === 'stat_official',
    );
    expect(points?.features.map((feature) => feature.feature_id)).toEqual([
      'inside',
    ]);
    expect(official?.subject).toBe('statistic');
    expect(official?.ring).toEqual([...RING]);
    expect(official?.geography_code).toBe(source?.geographyCode);
    expect(official?.geography_code).toBe(OFFICIAL_GEOGRAPHY);
    expect(official?.apportioned_from).toBeUndefined();
  });

  it(`keeps an apportioned value on the drawn shape under ${entry.type}`, () => {
    const body = payload([
      statistic(
        'stat_apportioned',
        DRAWN_GEOGRAPHY,
        PARENT_GEOGRAPHY,
        'inferred',
      ),
    ]);
    const { accepted } = drawn(body, entry.outline);
    expect(entry.outline.type).toBe(entry.type);
    expect(accepted.ok).toBe(true);
    if (!accepted.ok) return;
    const feature = accepted.draw.layers
      .find((layer) => layer.key === 'property_prices')
      ?.features.find((row) => row.feature_id === 'stat_apportioned');
    expect(feature?.apportioned_from).toBe(PARENT_GEOGRAPHY);
    expect(feature?.method_id).toBe(METHOD_ID);
    expect(feature?.geography_code).toBe(DRAWN_GEOGRAPHY);
    expect(feature?.evidence_status).toBe('inferred');
  });
}

it('refuses an apportioned feature without the inferred status', () => {
  const body = payload([
    statistic('stat_unlabelled', DRAWN_GEOGRAPHY, PARENT_GEOGRAPHY, 'observed'),
  ]);
  const { accepted } = drawn(body, outlines[0]!.outline);
  expect(accepted).toEqual({ ok: false, code: 'apportioned_unlabelled' });
});
