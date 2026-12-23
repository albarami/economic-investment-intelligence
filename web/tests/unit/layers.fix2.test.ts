import { describe, expect, it } from 'vitest';
import { getResolution } from 'h3-js';

import {
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from '../fixtures/facts';
import { layerRegistry, layerSourceRow } from '../fixtures/layer-registry';
import {
  CHAIN_ID,
  NIGHT_PARENT,
  SAMPLE_CREDITS,
  basePayload,
  category,
  plain,
} from '../fixtures/layers';
import { createRegistry } from '../../src/facts/registry';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { overlayFor } from '../../src/stage/layers/overlay';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';
import type { LayerFeature } from '../../src/stage/layers/payload';

const ASYNC_ORIGINAL = Symbol.for('asyncPropOriginal');
const ASYNC_RESOLVED = Symbol.for('asyncPropResolved');

type CarriedLayer = {
  id: string;
  constructor: { layerName: string };
  props: Record<string, unknown>;
};

function carriedLayers(overlay: object): CarriedLayer[] {
  const held = overlay as { _props: { layers: CarriedLayer[] } };
  return held._props.layers;
}

function suppliedData(layer: CarriedLayer): unknown {
  const props = layer.props as unknown as Record<symbol, { data?: unknown }>;
  const original = props[ASYNC_ORIGINAL];
  if (original && Object.prototype.hasOwnProperty.call(original, 'data')) {
    return original.data;
  }
  return props[ASYNC_RESOLVED]?.data;
}

const CREDITS = SAMPLE_CREDITS;

function fdiPayload(features: Record<string, unknown>[]) {
  return basePayload({
    layers: [
      {
        key: 'fdi_projects',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_fdi',
        features: features as never,
      },
    ],
    sources: [
      {
        sourceId: 'src_fdi',
        attribution: [plain('Sample investment credit')],
        retrievalDate: '2024-03-14',
        publisher: [plain('Sample Agency')],
        datasetOrPage: 'Sample dashboard',
        licenceOrTerms: 'Terms recorded for this sample',
      },
    ],
    credits: CREDITS,
  });
}

describe('fix pass 2', () => {
  it('F1 excludes an absent-gazetteer project from overlay data', () => {
    const payload = fdiPayload([
      {
        feature_id: 'feat_fdi_aleph',
        metric_key: 'fdi_sector',
        provenance: 'public',
        subject: 'fdi_project',
        geometry_kind: 'point',
        place_key: 'gx_missing',
        position: [51.5, 25.3],
        fact_id: CHAIN_ID,
        year: '2024',
        words: {
          company: 'Sample Announcement House',
          sector: 'Sample sector',
        },
      },
    ]);
    const accepted = acceptPayload(payload);
    expect(accepted.ok).toBe(true);
    if (!accepted.ok) return;
    expect(accepted.draw.fdiListed).toEqual(['feat_fdi_aleph']);
    const layers = carriedLayers(
      overlayFor(
        payload,
        null,
        layerRegistry(
          [{ id: CHAIN_ID, metric: 'fdi_sector', table: 'fdi_projects' }],
          'src_fdi',
        ),
      ),
    );
    const scatter = layers.find(
      (layer) => layer.constructor.layerName === 'ScatterplotLayer',
    );
    const data = (suppliedData(scatter!) ?? []) as {
      position?: readonly number[];
    }[];
    expect(data.some((row) => row.position?.[0] === 51.5)).toBe(false);
  });

  it('F2 draws rail and health centres as separate geometry sublayers', () => {
    const shared = {
      provenance: 'public' as const,
      subject: 'gis_feature' as const,
      fact_id: CHAIN_ID,
    };
    const healthId = factId(1);
    const payload = basePayload({
      layers: [
        {
          key: 'rail_plan',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_places',
          features: [
            {
              ...shared,
              feature_id: 'feat_line',
              metric_key: 'rail_feature',
              geometry_kind: 'line',
              path: [
                [51.5, 25.3],
                [51.6, 25.4],
              ],
            },
            {
              ...shared,
              feature_id: 'feat_station',
              metric_key: 'rail_feature',
              geometry_kind: 'point',
              status_key: 'planned',
              position: [51.55, 25.35],
            },
            {
              ...shared,
              feature_id: 'feat_zone',
              metric_key: 'rail_feature',
              geometry_kind: 'outline',
              ring: [
                [51.5, 25.3],
                [51.6, 25.3],
                [51.6, 25.4],
                [51.5, 25.3],
              ],
            },
          ],
        },
        {
          key: 'health_centres',
          visible: true,
          source_chain_fact_id: healthId,
          source_id: 'src_places',
          features: [
            {
              ...shared,
              fact_id: healthId,
              feature_id: 'feat_centre',
              metric_key: 'health_centre_name',
              geometry_kind: 'point',
              position: [51.4, 25.2],
            },
            {
              ...shared,
              fact_id: healthId,
              feature_id: 'feat_catchment',
              metric_key: 'health_centre_name',
              geometry_kind: 'outline',
              ring: [
                [51.4, 25.2],
                [51.5, 25.2],
                [51.5, 25.3],
                [51.4, 25.2],
              ],
            },
          ],
        },
      ],
    });
    const layers = carriedLayers(
      overlayFor(
        payload,
        null,
        layerRegistry([
          { id: CHAIN_ID, metric: 'rail_feature', table: 'pub_rail_plan' },
          {
            id: healthId,
            metric: 'health_centre_name',
            table: 'pub_health_centre',
          },
        ]),
      ),
    );
    const ids = layers.map((layer) => layer.id).sort();
    expect(ids).toContain('rail_plan:PathLayer');
    expect(ids).toContain('rail_plan:ScatterplotLayer');
    expect(ids).toContain('rail_plan:GeoJsonLayer');
    expect(ids).toContain('health_centres:ScatterplotLayer');
    expect(ids).toContain('health_centres:GeoJsonLayer');
    const outlines = layers.filter((layer) =>
      String(layer.id).endsWith('GeoJsonLayer'),
    );
    for (const outline of outlines) {
      expect(outline.props.filled).toBe(false);
      expect(outline.props.lineWidthMinPixels).toBe(1);
    }
    const banned = acceptPayload(
      basePayload({
        layers: [
          {
            ...basePayload().layers[0]!,
            features: [
              {
                ...basePayload().layers[0]!.features[0]!,
                geometry_kind: 'line',
                path: [
                  [51.5, 25.3],
                  [51.6, 25.4],
                ],
              },
            ],
          },
        ],
      }),
    );
    expect(banned.ok).toBe(false);
    if (!banned.ok) expect(banned.code).toBe('wrong_layer_type');
  });

  it('F3 keeps each parent class and refuses an unknown class or direction', () => {
    const child = '89536bc1ea3ffff';
    const payload = basePayload({
      layers: [
        {
          key: 'night_lights',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_places',
          features: [
            {
              feature_id: 'feat_low',
              metric_key: 'radiance_class',
              provenance: 'public',
              subject: 'statistic',
              geometry_kind: 'hex',
              cell: NIGHT_PARENT,
              resolution: 8,
              fact_id: factId(1),
              class_id: 'band_low',
            },
            {
              feature_id: 'feat_high',
              metric_key: 'radiance_class',
              provenance: 'public',
              subject: 'statistic',
              geometry_kind: 'hex',
              cell: child,
              resolution: 9,
              fact_id: factId(2),
              class_id: 'band_high',
            },
          ],
        },
      ],
      night: {
        month: '2024-03',
        direction: 'higher',
        class_id: 'band_low',
        unit: 'radiance_nw_cm2_sr',
        caveat_key: 'night_lights_not_activity',
      },
    });
    const accepted = acceptPayload(payload);
    expect(accepted.ok).toBe(true);
    if (!accepted.ok) return;
    const hexes = accepted.draw.layers[0]?.hexes ?? [];
    const low = hexes.filter((hex) => hex.factId === factId(1));
    const high = hexes.filter((hex) => hex.factId === factId(2));
    expect(low).toHaveLength(7);
    expect(low.every((hex) => hex.classId === 'band_low')).toBe(true);
    expect(high.every((hex) => hex.classId === 'band_high')).toBe(true);
    expect(hexes.every((hex) => getResolution(hex.cell) === 9)).toBe(true);
    const layers = carriedLayers(
      overlayFor(
        payload,
        null,
        layerRegistry([
          { id: CHAIN_ID, metric: 'radiance_class', table: 'pub_night_lights' },
          {
            id: factId(1),
            metric: 'radiance_class',
            table: 'pub_night_lights',
          },
          {
            id: factId(2),
            metric: 'radiance_class',
            table: 'pub_night_lights',
          },
        ]),
      ),
    );
    const hexLayer = layers.find(
      (layer) => layer.constructor.layerName === 'H3HexagonLayer',
    );
    expect(typeof hexLayer?.props.getFillColor).toBe('function');
    const unknownClass = acceptPayload({
      ...payload,
      night: { ...payload.night!, class_id: 'not_a_class' },
    });
    expect(unknownClass.ok).toBe(false);
    if (!unknownClass.ok) expect(unknownClass.code).toBe('night_class_missing');
    const unknownDirection = acceptPayload({
      ...payload,
      night: { ...payload.night!, direction: 'sideways' },
    });
    expect(unknownDirection.ok).toBe(false);
    if (!unknownDirection.ok)
      expect(unknownDirection.code).toBe('night_direction_missing');
    const native = acceptPayload({
      ...payload,
      layers: [
        {
          ...payload.layers[0]!,
          features: [
            {
              ...payload.layers[0]!.features[1]!,
              cell: NIGHT_PARENT,
              resolution: 9,
            },
          ],
        },
      ],
    });
    expect(native.ok).toBe(false);
    if (!native.ok) expect(native.code).toBe('mixed_resolution');
  });

  it('F5 refuses a synthetic fact behind a public wrapper', () => {
    const registry = createRegistry({
      facts: [
        makeBinding({
          fact: makeFact({
            fact_id: CHAIN_ID,
            provenance: 'synthetic',
            input_classes: ['synthetic'],
          }),
          metricKey: 'place_listing',
        }),
      ],
      releases: [{ releaseId: makeFact().release_id }],
      tables: [{ releaseId: makeFact().release_id, tableName: 'pub_place' }],
      lineages: [
        makeLineage({ tableName: 'pub_place', inputClasses: ['synthetic'] }),
      ],
      sources: [
        makeSource({ kind: 'synthetic_feed', inputClass: 'synthetic' }),
      ],
    });
    const result = acceptPayload(basePayload(), registry as never);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('not_public');
    const mismatched = acceptPayload(
      basePayload(),
      layerRegistry([{ id: CHAIN_ID, metric: 'people', table: 'pub_place' }]),
    );
    expect(mismatched.ok).toBe(false);
    if (!mismatched.ok)
      expect(mismatched.code).toBe('measure_on_named_feature');
    const missing = basePayload();
    missing.layers[0]!.features[0]!.fact_id = 'f_not_in_the_registry_sample';
    const unresolved = acceptPayload(
      missing,
      layerRegistry([
        { id: CHAIN_ID, metric: 'place_listing', table: 'pub_place' },
      ]),
    );
    expect(unresolved.ok).toBe(false);
    if (!unresolved.ok) expect(unresolved.code).toBe('incomplete_source_chain');
    const undated = acceptPayload(
      basePayload(),
      layerRegistry([
        {
          id: CHAIN_ID,
          metric: 'place_listing',
          table: 'pub_place',
          retrievalDate: '',
        },
      ]),
    );
    expect(undated.ok).toBe(false);
    if (!undated.ok) expect(undated.code).toBe('incomplete_source_chain');
    const low = acceptPayload(
      basePayload(),
      layerRegistry([
        { id: CHAIN_ID, metric: 'place_listing', table: 'pub_place', value: 1 },
      ]),
    );
    const high = acceptPayload(
      basePayload(),
      layerRegistry([
        {
          id: CHAIN_ID,
          metric: 'place_listing',
          table: 'pub_place',
          value: 99,
        },
      ]),
    );
    expect(low.ok).toBe(true);
    expect(high.ok).toBe(true);
    const arabic = acceptPayload(
      basePayload({
        sources: [
          {
            ...basePayload().sources[0]!,
            publisher: [plain('Sample \u0661')],
          },
        ],
      }),
    );
    expect(arabic.ok).toBe(false);
    if (!arabic.ok) expect(arabic.code).toBe('numeral_in_plain_segment');
    const numberedChoice = basePayload();
    numberedChoice.filter_options = {
      sector: ['sample_\u0664'],
      source_country: [],
      period: [],
      stated_location: [],
    };
    const choice = acceptPayload(numberedChoice);
    expect(choice.ok).toBe(false);
    if (!choice.ok) expect(choice.code).toBe('numeral_in_plain_segment');
  });

  it('F8 refuses an unknown split source and an altered category', () => {
    const source = {
      ...basePayload().sources[0]!,
      year: '2024',
      categories: [category('group_b'), category('group_a')],
      geographyCode: 'sample_geo',
    };
    const chip = {
      provenance: 'public' as const,
      evidence_status: 'observed' as const,
      source_id: 'src_places',
      year: '2024',
      categories: [category('group_b'), category('group_a')],
      geography_code: 'sample_geo',
      source_geography: 'sample_geo',
    };
    const unknown = acceptPayload(
      basePayload({
        sources: [source as never],
        split_chip: { ...chip, source_id: 'src_missing' },
      }),
    );
    expect(unknown.ok).toBe(false);
    if (!unknown.ok) expect(unknown.code).toBe('split_incomplete');
    const altered = acceptPayload(
      basePayload({
        sources: [source as never],
        split_chip: {
          ...chip,
          categories: [category('group_b'), category('group_c')],
        },
      }),
    );
    expect(altered.ok).toBe(false);
    if (!altered.ok) expect(altered.code).toBe('split_incomplete');
    const kept = acceptPayload(
      basePayload({
        sources: [source as never],
        split_chip: chip,
      }),
    );
    expect(kept.ok).toBe(true);
    if (!kept.ok) return;
    expect(kept.draw.splitCategories).toEqual([
      [plain('group_b')],
      [plain('group_a')],
    ]);
    expect(kept.draw.layers.some((layer) => layer.key === 'split')).toBe(false);
  });

  it('F6 refuses a record bound to an unknown source', () => {
    const payload = basePayload();
    (payload.layers[0]!.features[0] as { source_id?: string }).source_id =
      'src_missing';
    const result = acceptPayload(payload);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('missing_attribution');
  });

  it('F10 refuses each parcel label and a wage metric on its own', () => {
    for (const status of ['approved', 'available', 'vacant', 'for_sale']) {
      const result = acceptPayload(
        basePayload({
          layers: [
            {
              ...basePayload().layers[0]!,
              key: 'parcels',
              features: [
                {
                  feature_id: 'feat_parcel',
                  metric_key: 'plot_state',
                  provenance: 'public',
                  subject: 'gis_feature',
                  geometry_kind: 'outline',
                  status_key: status,
                  fact_id: CHAIN_ID,
                },
              ],
            },
          ],
        }),
      );
      expect(result.ok, status).toBe(false);
      if (!result.ok)
        expect(result.code, status).toBe('parcel_forbidden_label');
    }
    const wage = acceptPayload(
      basePayload({
        layers: [
          {
            ...basePayload().layers[0]!,
            features: [
              {
                ...basePayload().layers[0]!.features[0]!,
                metric_key: 'wage',
                identifier: 'sample-place',
              },
            ],
          },
        ],
      }),
    );
    expect(wage.ok).toBe(false);
    if (!wage.ok) expect(wage.code).toBe('wage_or_synthetic_id');
    expect(
      LAYER_ENTRIES.filter((entry) => !entry.implemented).map(
        (entry) => entry.key,
      ),
    ).toContain('firm_density');
    expect(
      LAYER_ENTRIES.filter((entry) => !entry.implemented).map(
        (entry) => entry.key,
      ),
    ).not.toContain('company_points');
  });

  it('refuses a feature word that holds a digit (lead plant of the feature-word guard)', () => {
    for (const sector of ['Sample sector 7', 'Sample sector \u0663']) {
      const result = acceptPayload(
        fdiPayload([
          {
            feature_id: 'feat_fdi_beth',
            metric_key: 'fdi_sector',
            provenance: 'public',
            subject: 'fdi_project',
            geometry_kind: 'point',
            place_key: 'gx_missing',
            position: [51.5, 25.3],
            fact_id: CHAIN_ID,
            year: '2024',
            words: { company: 'Sample Announcement House', sector },
          },
        ]),
      );
      expect(result.ok, sector).toBe(false);
      if (!result.ok)
        expect(result.code, sector).toBe('numeral_in_plain_segment');
    }
  });
});

const GIS_RING = [
  [51.5, 25.3],
  [51.6, 25.3],
  [51.6, 25.4],
  [51.5, 25.3],
] as const;

interface GisSpec {
  key: string;
  metric: string;
  table: string;
  credit: string;
  feature: Partial<LayerFeature>;
}

const GIS_LAYERS: readonly GisSpec[] = [
  {
    key: 'land_prices',
    metric: 'guide_price_class',
    table: 'pub_land_price',
    credit: 'Sample land price source line',
    feature: { geometry_kind: 'fill', class_id: 'band_low', ring: GIS_RING },
  },
  {
    key: 'rail_plan',
    metric: 'rail_feature',
    table: 'pub_rail_plan',
    credit: 'Sample rail plan source line',
    feature: {
      geometry_kind: 'line',
      path: [
        [51.5, 25.3],
        [51.6, 25.4],
      ],
    },
  },
  {
    key: 'health_centres',
    metric: 'health_centre_name',
    table: 'pub_health_centre',
    credit: 'Sample health centre source line',
    feature: { geometry_kind: 'point', position: [51.4, 25.2] },
  },
  {
    key: 'landmarks',
    metric: 'landmark_name',
    table: 'gazetteer',
    credit: 'Sample landmark source line',
    feature: { geometry_kind: 'point', position: [51.45, 25.25] },
  },
  {
    key: 'zoning',
    metric: 'permitted_use',
    table: 'pub_zoning',
    credit: 'Sample zoning source line',
    feature: { geometry_kind: 'outline', ring: GIS_RING },
  },
  {
    key: 'address_points',
    metric: 'address_zone',
    table: 'pub_address_point',
    credit: 'Sample address point source line',
    feature: { geometry_kind: 'point', position: [51.41, 25.21] },
  },
  {
    key: 'parcels',
    metric: 'parcel_area',
    table: 'pub_parcel',
    credit: 'Sample parcel source line',
    feature: { geometry_kind: 'outline', ring: GIS_RING },
  },
  {
    key: 'commercial_points',
    metric: 'poi_category',
    table: 'pub_poi_comm',
    credit: 'Sample commercial point source line',
    feature: { geometry_kind: 'point', position: [51.42, 25.22] },
  },
];

function gisFeature(
  spec: GisSpec,
  patch: Partial<LayerFeature> = {},
): LayerFeature {
  return {
    feature_id: `feat_${spec.key}`,
    metric_key: spec.metric,
    provenance: 'public',
    subject: 'gis_feature',
    geometry_kind: 'point',
    fact_id: CHAIN_ID,
    ...spec.feature,
    ...patch,
  };
}

function gisPayload(
  spec: GisSpec,
  featurePatch: Partial<LayerFeature> = {},
  attribution: readonly ReturnType<typeof plain>[] | null = null,
) {
  const sourceId = `src_${spec.key}`;
  return basePayload({
    layers: [
      {
        key: spec.key,
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: sourceId,
        features: [gisFeature(spec, featurePatch)],
      },
    ],
    sources: [
      {
        sourceId,
        attribution: attribution ?? [plain(spec.credit)],
        retrievalDate: '2024-03-14',
        publisher: [plain('Sample GIS publisher')],
        datasetOrPage: 'Sample GIS page',
        licenceOrTerms: 'Terms recorded for this sample',
      },
    ],
  });
}

function gisRegistry(spec: GisSpec, table = spec.table) {
  return layerRegistry([
    {
      id: CHAIN_ID,
      metric: spec.metric,
      table,
      value: 'INVENTED',
      sourceIds: [`src_${spec.key}`],
    },
  ]);
}

function expectCode(
  result: ReturnType<typeof acceptPayload>,
  code: string,
  label: string,
) {
  expect(result.ok, label).toBe(false);
  if (!result.ok) expect(result.code, label).toBe(code);
}

const HEALTH = GIS_LAYERS.find((spec) => spec.key === 'health_centres')!;
const LANDMARK = GIS_LAYERS.find((spec) => spec.key === 'landmarks')!;

function healthPayload(
  centre: Partial<LayerFeature> = {},
  catchment: Partial<LayerFeature> = {},
  filled = false,
) {
  const payload = gisPayload(HEALTH);
  const layer = payload.layers[0]!;
  layer.filled = filled;
  layer.features = [
    gisFeature(HEALTH, {
      feature_id: 'feat_centre',
      geometry_kind: 'point',
      position: [51.4, 25.2],
      ...centre,
    }),
    gisFeature(HEALTH, {
      feature_id: 'feat_catchment',
      geometry_kind: 'outline',
      ring: GIS_RING,
      position: undefined,
      ...catchment,
    }),
  ];
  return payload;
}

describe('S3-T12 box 10 (c) health centres and catchments', () => {
  it('S3-T12 box 10 (c): a centre and a catchment from their own source are accepted', () => {
    const result = acceptPayload(healthPayload(), gisRegistry(HEALTH));
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(
      result.draw.layers[0]?.features.map((feature) => feature.feature_id),
    ).toEqual(['feat_centre', 'feat_catchment']);
    expect(result.draw.layers[0]?.sourceIds).toEqual(['src_health_centres']);
  });

  it('S3-T12 box 10 (c): a filled catchment is refused', () => {
    expectCode(
      acceptPayload(healthPayload({}, {}, true)),
      'outline_filled',
      'filled catchment',
    );
  });

  it('S3-T12 box 10 (c): a centre metric outside the entry list is refused', () => {
    expectCode(
      acceptPayload(healthPayload({ metric_key: 'invented_metric' })),
      'measure_on_named_feature',
      'centre metric',
    );
  });

  it('S3-T12 box 10 (c): a catchment metric outside the entry list is refused', () => {
    expectCode(
      acceptPayload(healthPayload({}, { metric_key: 'invented_metric' })),
      'measure_on_named_feature',
      'catchment metric',
    );
  });

  it('S3-T12 box 10 (c): Synthetic provenance on a centre is refused', () => {
    expectCode(
      acceptPayload(healthPayload({ provenance: 'synthetic' })),
      'not_public',
      'synthetic centre',
    );
  });

  it('S3-T12 box 10 (c): Simulated provenance on a catchment is refused', () => {
    expectCode(
      acceptPayload(healthPayload({}, { provenance: 'simulated' })),
      'not_public',
      'simulated catchment',
    );
  });
});

describe('S3-T12 box 10 (d) landmarks', () => {
  it('S3-T12 box 10 (d): a landmark from its own source is accepted', () => {
    const result = acceptPayload(gisPayload(LANDMARK), gisRegistry(LANDMARK));
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.draw.layers[0]?.key).toBe('landmarks');
    expect(result.draw.layers[0]?.attribution).toEqual([
      plain('Sample landmark source line'),
    ]);
  });

  it('S3-T12 box 10 (d): a SYN- identifier is refused', () => {
    expectCode(
      acceptPayload(gisPayload(LANDMARK, { identifier: 'SYN-LM-INVENTED' })),
      'wage_or_synthetic_id',
      'synthetic id',
    );
  });

  it('S3-T12 box 10 (d): a metric outside the entry list is refused', () => {
    expectCode(
      acceptPayload(gisPayload(LANDMARK, { metric_key: 'invented_metric' })),
      'measure_on_named_feature',
      'landmark metric',
    );
  });

  it('S3-T12 box 10 (d): a non-public provenance is refused', () => {
    expectCode(
      acceptPayload(gisPayload(LANDMARK, { provenance: 'synthetic' })),
      'not_public',
      'synthetic landmark',
    );
    expectCode(
      acceptPayload(gisPayload(LANDMARK, { provenance: 'simulated' })),
      'not_public',
      'simulated landmark',
    );
  });
});

describe('S3-T12 box 10 (g) each layer source line', () => {
  it.each(GIS_LAYERS)(
    'S3-T12 box 10 (g): $key refuses a source that is not registered for it',
    (spec) => {
      const own = acceptPayload(gisPayload(spec), gisRegistry(spec));
      expect(own.ok, spec.key).toBe(true);
      const unbound = acceptPayload(
        gisPayload(spec, { source_id: 'src_unregistered' }),
        gisRegistry(spec),
      );
      expectCode(unbound, 'missing_attribution', spec.key);
      const otherTable = acceptPayload(
        gisPayload(spec),
        gisRegistry(spec, 'pub_place'),
      );
      expectCode(otherTable, 'measure_on_named_feature', `${spec.key} table`);
    },
  );

  it.each(GIS_LAYERS)(
    'S3-T12 box 10 (g): $key refuses a removed source line',
    (spec) => {
      expectCode(
        acceptPayload(gisPayload(spec, {}, [])),
        'missing_attribution',
        spec.key,
      );
    },
  );

  it.each(GIS_LAYERS)(
    'S3-T12 box 10 (g): $key refuses blank layer attribution beside a valid feature source',
    (spec) => {
      const layerSource = `src_${spec.key}`;
      const featureSource = `src_explicit_${spec.key}`;
      const registry = g7LayerRegistry(spec, layerSource, featureSource);
      const resolved = registry.resolve(CHAIN_ID);
      expect(resolved.status, `${spec.key} chain`).toBe('ready');
      if (resolved.status !== 'ready') return;
      expect(resolved.table.tableName, `${spec.key} table`).toBe(spec.table);
      expect(resolved.lineage.tableName, `${spec.key} lineage`).toBe(
        spec.table,
      );
      expect(resolved.lineage.sourceIds, `${spec.key} sources`).toEqual([
        layerSource,
        featureSource,
      ]);
      const payload = gisPayload(spec, { source_id: featureSource });
      payload.sources = [
        sourceRow(layerSource, spec.credit),
        sourceRow(featureSource, spec.credit),
      ];
      const accepted = acceptPayload(payload, registry);
      expect(accepted.ok, `${spec.key} accepted`).toBe(true);
      if (!accepted.ok) return;
      expect(
        accepted.draw.layers[0]?.attribution,
        `${spec.key} layer credit`,
      ).toEqual([plain(spec.credit)]);
      expect(
        accepted.draw.layers[0]?.sourceIds,
        `${spec.key} contributing sources`,
      ).toEqual([layerSource, featureSource]);
      expect(
        accepted.draw.layers[0]?.features.map((feature) => feature.source_id),
        `${spec.key} feature source`,
      ).toEqual([featureSource]);
      const featureRow = payload.sources.find(
        (row) => row.sourceId === featureSource,
      );
      expect(featureRow?.attribution, `${spec.key} feature credit`).toEqual([
        plain(spec.credit),
      ]);
      const layerRow = payload.sources.find(
        (row) => row.sourceId === layerSource,
      );
      expect(layerRow?.attribution, `${spec.key} layer row`).toEqual([
        plain(spec.credit),
      ]);
      if (!layerRow) return;
      layerRow.attribution = [];
      expectCode(
        acceptPayload(payload, registry),
        'missing_attribution',
        spec.key,
      );
    },
  );

  it.each([true, false])(
    'checks the layer anchor only when the feature has no fact (has fact %s)',
    (hasFact) => {
      const rail = GIS_LAYERS.find((spec) => spec.key === 'rail_plan')!;
      const other = GIS_LAYERS.find((spec) => spec.key === 'parcels')!;
      const registry = pairedLayerRegistry(rail, other);
      const payload = payloadWithFeatureSource(rail, other, 'src_rail_plan');
      const layer = payload.layers[0]!;
      const feature = layer.features[0]!;
      if (hasFact) layer.source_chain_fact_id = factId(1);
      else delete feature.fact_id;
      expect(acceptPayload(payload, registry).ok).toBe(true);
      feature.source_id = 'src_parcels';
      expect(acceptPayload(payload, registry)).toEqual({
        ok: false,
        code: 'missing_attribution',
      });
    },
  );

  it.each(GIS_LAYERS)(
    'S3-T12 box 10 (g): $key refuses another layer valid source id',
    (spec) => {
      const index = GIS_LAYERS.findIndex((row) => row.key === spec.key);
      const other = GIS_LAYERS[(index + 1) % GIS_LAYERS.length]!;
      const registry = pairedLayerRegistry(spec, other);
      const ownId = `src_${spec.key}`;
      const otherId = `src_${other.key}`;
      const own = acceptPayload(
        payloadWithFeatureSource(spec, other, ownId),
        registry,
      );
      expect(own.ok, `${spec.key} own source`).toBe(true);
      const crossed = acceptPayload(
        payloadWithFeatureSource(spec, other, otherId),
        registry,
      );
      expect(!crossed.ok && crossed.code, spec.key).toBe('missing_attribution');
    },
  );
});

function g7LayerRegistry(
  spec: GisSpec,
  layerSource: string,
  featureSource: string,
) {
  const release = makeFact().release_id;
  const lineageId = 'lin_layer_g7';
  const sourceIds = [layerSource, featureSource];
  return createRegistry({
    facts: [
      makeBinding({
        fact: makeFact({
          fact_id: CHAIN_ID,
          provenance: 'public',
          input_classes: ['public'],
          lineage_ref: lineageId,
          value: 'INVENTED',
          unit: 'count',
          reliability: 'not_applicable',
        }),
        metricKey: spec.metric,
      }),
    ],
    releases: [{ releaseId: release }],
    tables: [{ releaseId: release, tableName: spec.table }],
    lineages: [
      makeLineage({
        lineageId,
        tableName: spec.table,
        inputClasses: ['public'],
        sourceIds,
      }),
    ],
    sources: sourceIds.map((sourceId, index) =>
      makeSource({
        sourceId,
        retrievalDate: '2024-03-14',
        sha256: hashId(index),
        publisher: 'Sample GIS publisher',
        datasetOrPage: spec.credit,
      }),
    ),
  });
}

function sourceRow(sourceId: string, credit: string) {
  return {
    ...layerSourceRow(makeSource({ sourceId })),
    attribution: [plain(credit)],
    retrievalDate: '2024-03-14',
    publisher: [plain('Sample GIS publisher')],
    datasetOrPage: 'Sample GIS page',
    licenceOrTerms: 'Terms recorded for this sample',
  };
}

function payloadWithFeatureSource(
  spec: GisSpec,
  other: GisSpec,
  featureSourceId: string,
) {
  const payload = gisPayload(spec, { source_id: featureSourceId });
  payload.sources = [
    sourceRow(`src_${spec.key}`, spec.credit),
    sourceRow(`src_${other.key}`, other.credit),
  ];
  return payload;
}

function pairedLayerRegistry(spec: GisSpec, other: GisSpec) {
  const release = makeFact().release_id;
  const rows = [
    { spec, id: CHAIN_ID, sourceId: `src_${spec.key}` },
    { spec: other, id: factId(1), sourceId: `src_${other.key}` },
  ];
  return createRegistry({
    facts: rows.map((row, index) =>
      makeBinding({
        fact: makeFact({
          fact_id: row.id,
          provenance: 'public',
          input_classes: ['public'],
          lineage_ref: `lin_layer_${index}`,
          value: 'INVENTED',
          unit: 'count',
          reliability: 'not_applicable',
        }),
        metricKey: row.spec.metric,
      }),
    ),
    releases: [{ releaseId: release }],
    tables: rows.map((row) => ({
      releaseId: release,
      tableName: row.spec.table,
    })),
    lineages: rows.map((row, index) =>
      makeLineage({
        lineageId: `lin_layer_${index}`,
        tableName: row.spec.table,
        inputClasses: ['public'],
        sourceIds: [row.sourceId],
      }),
    ),
    sources: rows.map((row, index) =>
      makeSource({
        sourceId: row.sourceId,
        retrievalDate: '2024-03-14',
        sha256: hashId(index),
        publisher: 'Sample GIS publisher',
        datasetOrPage: row.spec.credit,
      }),
    ),
  });
}

describe('S3-T12 box 10 (h) no estimate, share or score', () => {
  it.each(GIS_LAYERS)(
    'S3-T12 box 10 (h): $key refuses an estimate, a share and a score',
    (spec) => {
      for (const metric of ['fdi_capex', 'fdi_jobs'] as const) {
        expectCode(
          acceptPayload(gisPayload(spec, { metric_key: metric })),
          'announced_estimate_unlabelled',
          `${spec.key} ${metric}`,
        );
      }
      for (const metric of ['share', 'score'] as const) {
        expectCode(
          acceptPayload(gisPayload(spec, { metric_key: metric })),
          'measure_on_named_feature',
          `${spec.key} ${metric}`,
        );
      }
    },
  );
});
