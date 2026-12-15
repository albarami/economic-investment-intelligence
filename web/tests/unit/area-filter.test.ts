import { describe, expect, it } from 'vitest';

import responses from '../fixtures/public-layer-responses.json';
import type { AreaOutline } from '../../src/api/areas';
import { filterPublicToOutline } from '../../src/stage/layers/area-filter';
import type {
  LayerFeature,
  LayerPayload,
  LayerRequest,
} from '../../src/stage/layers/payload';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';

const RING = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
  [0, 0],
] as const;

function point(id: string, position?: readonly [number, number]): LayerFeature {
  return {
    feature_id: id,
    metric_key: 'place_listing',
    provenance: 'public',
    subject: 'place',
    geometry_kind: 'point',
    position,
  };
}

function payload(): LayerPayload {
  return {
    layers: [
      {
        key: 'public_places',
        visible: true,
        source_chain_fact_id: 'fact-places',
        source_id: 'src-places',
        features: [
          point('inside', [0.2, 0.2]),
          point('outside', [2, 2]),
          point('unplaced'),
        ],
      },
      {
        key: 'presence',
        visible: true,
        source_chain_fact_id: 'fact-presence',
        source_id: 'src-presence',
        features: [point('kept-outside', [2, 2])],
      },
    ],
    sources: [],
    gazetteer_points: [],
  };
}

describe('public layer filter', () => {
  it('keeps a public feature inside the outline and drops one outside', () => {
    const filtered = filterPublicToOutline(
      payload(),
      {
        type: 'Polygon',
        coordinates: [RING],
      },
      { public_places: ['inside'] },
    );
    const places = filtered.layers.find(
      (layer) => layer.key === 'public_places',
    );
    const presence = filtered.layers.find((layer) => layer.key === 'presence');
    expect(places?.features.map((feature) => feature.feature_id)).toEqual([
      'inside',
    ]);
    expect(presence?.features.map((feature) => feature.feature_id)).toEqual([
      'kept-outside',
    ]);
  });

  it('keeps a public point inside a returned circle and drops one outside', () => {
    const filtered = filterPublicToOutline(
      payload(),
      {
        type: 'Circle',
        coordinates: [0.2, 0.2],
        radius_m: 250,
      },
      { public_places: ['inside'] },
    );
    const places = filtered.layers.find(
      (layer) => layer.key === 'public_places',
    );
    expect(places?.features.map((feature) => feature.feature_id)).toEqual([
      'inside',
    ]);
  });
});

const FIXTURES = responses as unknown as Record<
  string,
  { payload: { layers: LayerRequest[] } }
>;

/** Public point keys the position filter lists. `health_centres` is not one of them. */
const POINT_LAYER_KEYS = [
  'public_places',
  'commercial_points',
  'address_points',
  'landmarks',
  'fdi_projects',
] as const;

const POLYGON: AreaOutline = {
  type: 'Polygon',
  coordinates: [RING],
};

const CIRCLE: AreaOutline = {
  type: 'Circle',
  coordinates: [0.2, 0.2],
  radius_m: 250,
};

function fixtureLayer(key: string): LayerRequest {
  const layer = FIXTURES[key]?.payload.layers[0];
  if (!layer) throw new Error(`missing fixture layer ${key}`);
  return structuredClone(layer);
}

function listedAndUnlisted(layer: LayerRequest): {
  layer: LayerRequest;
  listedId: string;
} {
  const listed = layer.features[0];
  if (!listed) throw new Error(`no feature on ${layer.key}`);
  const unlistedId = `${listed.feature_id}-out`;
  layer.features = [
    { ...listed, position: [0.2, 0.2] },
    { ...listed, feature_id: unlistedId, position: [2, 2] },
  ];
  return { layer, listedId: listed.feature_id };
}

function nonPublicKeys(): string[] {
  return LAYER_ENTRIES.filter(
    (entry) =>
      entry.className !== 'Public' && entry.className !== 'Frame (Public)',
  ).map((entry) => entry.key);
}

function carriedNonPublic(key: string): LayerRequest {
  return {
    key,
    visible: true,
    source_chain_fact_id: 'fact-non-public',
    source_id: 'src-non-public',
    features: [
      {
        feature_id: `${key}-feature`,
        metric_key: 'place_listing',
        provenance: 'simulated',
        subject: 'place',
        geometry_kind: 'point',
        position: [2, 2],
      },
    ],
  };
}

function assertPointMembership(outline: AreaOutline): void {
  const listed = POINT_LAYER_KEYS.map((key) =>
    listedAndUnlisted(fixtureLayer(key)),
  );
  const healthCentres = fixtureLayer('health_centres');
  const healthFeatures = healthCentres.features;
  const healthSnapshot = structuredClone(healthCentres);
  const payload: LayerPayload = {
    layers: [...listed.map((entry) => entry.layer), healthCentres],
    sources: [],
    gazetteer_points: [],
  };
  const membership: Record<string, string[]> = {};
  for (const entry of listed) membership[entry.layer.key] = [entry.listedId];
  const result = filterPublicToOutline(payload, outline, membership);
  listed.forEach((entry, index) => {
    expect(
      result.layers[index]?.features.map((feature) => feature.feature_id),
    ).toEqual([entry.listedId]);
  });
  expect(result.layers[listed.length]).toBe(healthCentres);
  expect(result.layers[listed.length]?.features).toBe(healthFeatures);
  expect(result.layers[listed.length]).toStrictEqual(healthSnapshot);
}

function assertNonPublicIdentity(outline: AreaOutline): void {
  const keys = nonPublicKeys();
  const layers = keys.map((key) => carriedNonPublic(key));
  const before = layers.map((layer) => ({
    layer,
    features: layer.features,
    snapshot: structuredClone(layer),
  }));
  const payload: LayerPayload = {
    layers,
    sources: [],
    gazetteer_points: [],
  };
  const result = filterPublicToOutline(payload, outline, {
    public_places: ['inside'],
  });
  before.forEach(({ layer, features, snapshot }, index) => {
    expect(result.layers[index]).toBe(layer);
    expect(result.layers[index]?.features).toBe(features);
    expect(result.layers[index]).toStrictEqual(snapshot);
    expect(result.layers[index]?.visible).toBe(snapshot.visible);
    expect(result.layers[index]?.source_chain_fact_id).toBe(
      snapshot.source_chain_fact_id,
    );
    expect(result.layers[index]?.source_id).toBe(snapshot.source_id);
  });
}

describe('A20 point membership and non-Public identity', () => {
  it('A20 (a): Polygon keeps each listed point and leaves health_centres the same object', () => {
    assertPointMembership(POLYGON);
  });

  it('A20 (a): Circle keeps each listed point and leaves health_centres the same object', () => {
    assertPointMembership(CIRCLE);
  });

  it('A20 (f): Polygon returns every non-Public layer as the same object', () => {
    expect(nonPublicKeys()).toEqual([
      'presence',
      'crowd_density',
      'traffic',
      'flows',
      'release_units',
    ]);
    assertNonPublicIdentity(POLYGON);
  });

  it('A20 (f): Circle returns every non-Public layer as the same object', () => {
    assertNonPublicIdentity(CIRCLE);
  });
});
