import { expect, it } from 'vitest';
import { areaScene } from '../fixtures/area-source-layers';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry } from '../fixtures/public-route-registry';
import type { AreaOutline } from '../../src/api/areas';
import { filterPublicToOutline } from '../../src/stage/layers/area-filter';
import type {
  LayerPayload,
  LayerRequest,
} from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
const outlines: AreaOutline[] = [
  {
    type: 'Polygon',
    coordinates: [
      [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
        [0, 0],
      ],
    ],
  },
  { type: 'Circle', coordinates: [0.2, 0.2], radius_m: 250 },
];
for (const key of ['land_prices', 'zone_electricity_growth', 'zoning'] as const)
  for (const outline of outlines)
    it(`preserves ${key} source geography under ${outline.type}`, () => {
      const body = areaScene(key);
      expect(acceptPayload(body.payload, routeRegistry(body)).ok).toBe(true);
      const original = captureLayer(body.payload.layers[1]!);
      const result = filterPublicToOutline(body.payload, outline, {
        public_places: ['inside'],
      });
      expect(result.layers[1]).toBe(body.payload.layers[1]);
      expect(result.layers[1]).toBe(original.layer);
      expect(result.layers[1]?.features).toBe(original.features);
      expect(result.layers[1]).toStrictEqual(original.snapshot);
      expect(result.layers[1]!.features.length).toBeGreaterThan(0);
      expect(result.layers[0]!.features.map((f) => f.feature_id)).toEqual([
        'inside',
      ]);
      expect(acceptPayload(result, routeRegistry(body)).ok).toBe(true);
    });

const FIXTURES = responses as unknown as Record<
  string,
  { payload: { layers: LayerRequest[] } }
>;

const PROTECTION_RING = [
  [51.5, 25.3],
  [51.6, 25.3],
  [51.6, 25.4],
  [51.5, 25.3],
] as const;

const CATCHMENT_RING = [
  [51.4, 25.2],
  [51.5, 25.2],
  [51.5, 25.3],
  [51.4, 25.2],
] as const;

function fixtureLayer(key: string): LayerRequest {
  const layer = FIXTURES[key]?.payload.layers[0];
  if (!layer) throw new Error(`missing fixture layer ${key}`);
  return structuredClone(layer);
}

function protectionZoneLayer(): LayerRequest {
  return {
    key: 'rail_plan',
    visible: true,
    source_chain_fact_id: 'fact-zone',
    source_id: 'src_places',
    features: [
      {
        feature_id: 'feat_zone',
        metric_key: 'rail_feature',
        provenance: 'public',
        subject: 'gis_feature',
        geometry_kind: 'outline',
        ring: PROTECTION_RING,
        fact_id: 'fact-zone',
      },
    ],
  };
}

function catchmentLayer(): LayerRequest {
  return {
    key: 'health_centres',
    visible: true,
    source_chain_fact_id: 'fact-catchment',
    source_id: 'src_places',
    features: [
      {
        feature_id: 'feat_catchment',
        metric_key: 'health_centre_name',
        provenance: 'public',
        subject: 'gis_feature',
        geometry_kind: 'outline',
        ring: CATCHMENT_RING,
        fact_id: 'fact-catchment',
      },
    ],
  };
}

function carriedSourceLayers(): LayerRequest[] {
  return [
    fixtureLayer('parcels'),
    fixtureLayer('property_prices'),
    fixtureLayer('rail_plan'),
    fixtureLayer('zoning'),
    protectionZoneLayer(),
    catchmentLayer(),
    fixtureLayer('land_prices'),
  ];
}

function captureLayer(layer: LayerRequest) {
  return {
    layer,
    features: layer.features,
    classBreaks: layer.class_breaks,
    notRanked: layer.not_ranked,
    snapshot: structuredClone(layer),
  };
}

function assertCarriedSameObject(outline: AreaOutline): void {
  const layers = carriedSourceLayers();
  const before = layers.map(captureLayer);
  const payload: LayerPayload = {
    layers,
    sources: [],
    gazetteer_points: [],
  };
  const result = filterPublicToOutline(payload, outline, {});
  before.forEach((original, index) => {
    const kept = result.layers[index];
    const { snapshot } = original;
    expect(kept).toBe(original.layer);
    expect(kept?.features).toBe(original.features);
    expect(kept).toStrictEqual(snapshot);
    expect(kept?.visible).toBe(snapshot.visible);
    expect(kept?.source_chain_fact_id).toBe(snapshot.source_chain_fact_id);
    expect(kept?.source_id).toBe(snapshot.source_id);
    expect(kept?.class_breaks).toBe(original.classBreaks);
    expect(kept?.not_ranked).toBe(original.notRanked);
    expect(kept?.filled).toBe(snapshot.filled);
    expect(kept?.forced_type).toBe(snapshot.forced_type);
  });
  const classed = before.find(({ snapshot }) => snapshot.key === 'land_prices');
  expect(classed?.classBreaks).toBeDefined();
  expect(
    result.layers.find((layer) => layer === classed?.layer)?.class_breaks,
  ).toBe(classed?.classBreaks);
}

it('A20 (b): Polygon returns each carried source-geography layer as the same object', () => {
  assertCarriedSameObject(outlines[0]!);
});

it('A20 (b): Circle returns each carried source-geography layer as the same object', () => {
  assertCarriedSameObject(outlines[1]!);
});
