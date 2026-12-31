// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { unimplementedReason } from '../../src/stage/layers/checks';
import { overlayFor } from '../../src/stage/layers/overlay';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import type { LayerFeature } from '../../src/stage/layers/payload';
import { createRegistry } from '../../src/facts/registry';
import {
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from '../fixtures/facts';
import {
  creditSources,
  gisMeasure,
  layerRegistry,
  layerSourceRow,
  sceneRegistry,
} from '../fixtures/layer-registry';
import { numeralsOutsideChips } from '../fixtures/numerals';
import {
  CHAIN_ID,
  SAMPLE_CREDITS,
  basePayload,
  plain,
} from '../fixtures/layers';
import { pressFeature } from '../fixtures/press';
import ar from '../../src/i18n/ar.json';
import en from '../../src/i18n/en.json';

afterEach(() => {
  cleanup();
});

const credits = SAMPLE_CREDITS;

function scene() {
  return basePayload({
    layers: [
      basePayload().layers[0]!,
      {
        key: 'commercial_points',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: [
          {
            feature_id: 'feat_poi',
            metric_key: 'poi_category',
            provenance: 'public',
            subject: 'business',
            geometry_kind: 'point',
            fact_id: factId(1),
          },
        ],
      },
      {
        key: 'fdi_projects',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: [
          {
            feature_id: 'feat_fdi_aleph',
            metric_key: 'fdi_capex',
            provenance: 'public',
            subject: 'fdi_project',
            geometry_kind: 'point',
            place_key: null,
            fact_id: factId(2),
            capex_fact_id: factId(2),
            year: '2024',
            caveat_keys: ['fdi_estimates'],
            words: {
              company: 'Sample Announcement House',
              sector: 'Sample sector',
              source_country: 'Sample land',
              location_text: 'Sample quarter',
            },
          },
        ],
      },
    ],
    credits,
    count_fact_ids: [CHAIN_ID],
    count_facts: [{ fact_id: CHAIN_ID, year: '2024' }],
    visitor_fact_id: CHAIN_ID,
    estimated_people_fact_id: CHAIN_ID,
  });
}

const GIS_RING = [
  [51.5, 25.3],
  [51.6, 25.3],
  [51.6, 25.4],
  [51.5, 25.3],
] as const;

const GIS_SCREEN: readonly {
  key: string;
  metric: string;
  table: string;
  credit: string;
  feature: Partial<LayerFeature>;
}[] = [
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

function gisScreen() {
  return basePayload({
    layers: GIS_SCREEN.map((spec, index) => {
      const fact = factId(index + 1);
      return {
        key: spec.key,
        visible: true,
        source_chain_fact_id: fact,
        source_id: `src_${spec.key}`,
        features: [
          {
            feature_id: `feat_${spec.key}`,
            metric_key: spec.metric,
            provenance: 'public' as const,
            subject: 'gis_feature' as const,
            geometry_kind: 'point' as const,
            fact_id: fact,
            ...spec.feature,
          },
        ],
      };
    }),
    sources: GIS_SCREEN.map((spec) => ({
      sourceId: `src_${spec.key}`,
      attribution: [plain(spec.credit)],
      retrievalDate: '2024-03-14',
      publisher: [plain('Sample GIS publisher')],
      datasetOrPage: 'Sample GIS page',
      licenceOrTerms: 'Terms recorded for this sample',
    })),
  });
}

function gisScreenRegistry() {
  return layerRegistry(
    GIS_SCREEN.map((spec, index) => ({
      id: factId(index + 1),
      metric: spec.metric,
      table: spec.table,
      sourceIds: [`src_${spec.key}`],
      ...gisMeasure(spec.key),
    })),
  );
}

describe('public layer screen', () => {
  it('shows the listings note, FDI card and separate visitor counts', () => {
    const open = { id: '' };
    const view = render(
      <PublicLayers
        payload={scene()}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={(id) => {
          open.id = id;
        }}
      />,
    );
    expect(
      view.container.querySelectorAll('[data-note="listings"]').length,
    ).toBe(1);
    expect(view.container.textContent).toContain(
      'Open listings are incomplete',
    );
    expect(
      view.container
        .querySelector('[data-project="feat_fdi_aleph"]')
        ?.getAttribute('data-mark'),
    ).toBe('no');
    expect(view.container.querySelector('[data-filter="sector"]')).toBeTruthy();
    expect(
      view.container.querySelector('[data-filter="source_country"]'),
    ).toBeTruthy();
    expect(view.container.querySelector('[data-filter="period"]')).toBeTruthy();
    expect(
      view.container.querySelector('[data-filter="stated_location"]'),
    ).toBeTruthy();
    expect(view.container.querySelector('input')).toBeNull();
    expect(view.container.textContent).toContain(
      'includes estimates of publicly announced projects',
    );
    expect(view.container.textContent).toContain(
      'does not capture all investment projects',
    );
    expect(view.container.textContent).toContain('announced estimates');
    expect(
      view.container.querySelector('[data-credit-field="publisher"]')
        ?.textContent,
    ).toBe('Sample Agency');
    expect(
      view.container.querySelector('[data-part="visitor-counts"]'),
    ).toBeTruthy();
    expect(
      view.container.querySelector(
        '[data-part="visitor-counts"] [data-part="estimated-people"]',
      ),
    ).toBeNull();
    // The place has no published name, so no button: a press chooses it.
    pressFeature('feat_place_aleph');
    expect(
      view.container.querySelector('[data-part="places-panel"]'),
    ).toBeTruthy();
    expect(open.id).toBe('');
    fireEvent.click(
      view.container.querySelector('[data-action="source-chain"]')!,
    );
    expect(open.id).toBe(CHAIN_ID);
  });

  it('F12 sets Arabic direction and isolates a published name', () => {
    const view = render(
      <PublicLayers
        payload={scene()}
        language="ar"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    expect(
      view.container
        .querySelector('[data-part="public-layers"]')
        ?.getAttribute('dir'),
    ).toBe('rtl');
    const name = view.container.querySelector('[data-field="company"] bdi');
    expect(name).toBeTruthy();
    expect(name?.textContent).toContain('Sample Announcement House');
  });

  it('F11 keeps a dated credit numeral inside a reference chip', () => {
    const payload = scene();
    payload.sources = [
      {
        ...payload.sources[0]!,
        attribution: [
          plain('Sample credit '),
          {
            kind: 'reference',
            referenceKind: 'calendar_date',
            value: '2024-03-14',
            recordId: 'credit-date',
          },
        ],
      },
    ];
    payload.credits = {
      ...credits,
      publisher: [
        plain('Edition '),
        {
          kind: 'reference',
          referenceKind: 'published_text',
          value: '2',
          recordId: 'edition',
        },
      ],
      gatherer: [
        plain('Sample gatherer '),
        {
          kind: 'reference',
          referenceKind: 'published_text',
          value: '10.1000/sample',
          recordId: 'doi',
        },
      ],
    };
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const regions = view.container.querySelectorAll(
      '[data-credit], [data-credit-field="publisher"], [data-credit-field="gatherer"]',
    );
    expect(regions.length).toBeGreaterThan(0);
    for (const region of regions) {
      const leaves = region.querySelectorAll('*');
      const targets = leaves.length > 0 ? leaves : [region];
      for (const node of targets) {
        if (node.children.length > 0) continue;
        const content = node.textContent ?? '';
        if (!/[0-9\u0660-\u0669\u06F0-\u06F9]/u.test(content)) continue;
        const chip = node.closest('[data-fact-chip]');
        expect(chip?.getAttribute('data-fact-chip'), content).toBe('reference');
      }
    }
  });

  it.each(['en', 'ar'] as const)(
    'F9 shows a catalogue reason for a layer that is not built (%s)',
    (language) => {
      const view = render(
        <PublicLayers
          payload={basePayload({
            layers: [{ ...basePayload().layers[0]!, key: 'presence' }],
          })}
          language={language}
          registry={sceneRegistry()}
          onOpenChain={() => undefined}
        />,
      );
      const reason = view.container.querySelector(
        '[data-part="layer-refusal"]',
      );
      expect(reason?.getAttribute('data-refusal')).toBe('not_implemented');
      if (language === 'en') {
        expect(reason?.textContent).toContain('has no map in this version');
        expect(reason?.textContent).not.toContain('published source');
      } else {
        expect(reason?.textContent).toBe('هذه الطبقة بلا خريطة في هذه النسخة');
        expect(reason?.textContent).not.toContain('مصدر منشور');
      }
      expect(reason?.textContent ?? '').not.toMatch(/S[0-9]-T|OI-/u);
    },
  );

  it('F4 selects a station from the keyboard and shows its source chain', () => {
    const open = { id: '' };
    const payload = basePayload({
      layers: [
        {
          key: 'rail_plan',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_places',
          features: [
            {
              feature_id: 'feat_station',
              metric_key: 'rail_feature',
              provenance: 'public',
              subject: 'gis_feature',
              geometry_kind: 'point',
              status_key: 'planned',
              fact_id: factId(4),
              words: { name: 'Sample Halt' },
            },
          ],
        },
      ],
    });
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={(id) => {
          open.id = id;
        }}
      />,
    );
    const button = view.container.querySelector(
      '[data-feature="feat_station"]',
    );
    expect(button?.getAttribute('aria-label')).toContain('Sample Halt');
    fireEvent.keyDown(button!, { key: 'Enter' });
    expect(
      view.container.querySelector('[data-label="station"]')?.textContent,
    ).toContain('Planned');
    fireEvent.click(
      view.container.querySelector('[data-action="source-chain"]')!,
    );
    expect(open.id).toBe(factId(4));
    expect(view.container.querySelector('[data-part="apportion"]')).toBeNull();
  });

  it('F7 shows capex and jobs together and hides by a supplied sector', () => {
    const payload = scene();
    const feature = payload.layers[2]!.features[0]!;
    feature.words = {
      ...feature.words,
      project_key: 'sample_key',
      company: 'Sample Announcement House',
      source_country: 'Sample land',
      source_country_iso3: 'SAM',
      sector: 'Sample sector',
      sub_sector: 'Sample sub',
      business_function: 'Sample function',
      project_type: 'Sample type',
      capex_unit: 'Sample unit',
      location_text: 'Sample quarter',
      municipality_code: 'sample_muni',
      place_key: 'gx_missing',
    };
    feature.capex_fact_id = factId(2);
    feature.jobs_fact_id = factId(3);
    (feature as { filter?: { sector: string } }).filter = {
      sector: 'sample_sector',
    };
    payload.layers[2]!.features.push({
      ...feature,
      feature_id: 'feat_fdi_beth',
      filter: { sector: 'other_sector' },
    } as (typeof payload.layers)[number]['features'][number]);
    payload.filter_options = {
      sector: ['sample_sector', 'other_sector'],
      source_country: [],
      period: [],
      stated_location: [],
    } as never;
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    expect(
      view.container.querySelector(
        '[data-field="capex_value"] [data-fact-chip]',
      ),
    ).toBeTruthy();
    expect(
      view.container.querySelector('[data-field="jobs"] [data-fact-chip]'),
    ).toBeTruthy();
    expect(
      view.container.querySelectorAll('[data-part="fdi-credits"]').length,
    ).toBeGreaterThanOrEqual(3);
    expect(
      view.container.querySelector('[data-choice="sample_sector"]')
        ?.textContent,
    ).toBe('sample_sector');
    fireEvent.click(
      view.container.querySelector('[data-choice="sample_sector"]')!,
    );
    expect(
      view.container.querySelector('[data-project="feat_fdi_beth"]'),
    ).toBeNull();
    expect(
      view.container.querySelector('[data-project="feat_fdi_aleph"]'),
    ).toBeTruthy();
    expect(view.container.querySelector('[data-filtered-count]')).toBeNull();
  });

  it('F6 shows a record credit only while that source is drawn', () => {
    const overture = makeSource({ sourceId: 'src_ovt' });
    const foursquare = makeSource({ sourceId: 'src_fsq' });
    const registry = layerRegistry([
      {
        id: CHAIN_ID,
        metric: 'place_listing',
        table: 'pub_place',
        sources: [overture],
      },
      {
        id: factId(1),
        metric: 'place_listing',
        table: 'pub_place_fsq',
        sources: [foursquare],
      },
    ]);
    const shared = {
      retrievalDate: '2024-03-14',
      publisher: [plain('Sample Publisher')],
      datasetOrPage: 'Sample places page',
      licenceOrTerms: 'Terms recorded for this sample',
    };
    const both = basePayload({
      layers: [
        {
          key: 'public_places',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_ovt',
          features: [
            {
              feature_id: 'feat_ovt',
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              fact_id: CHAIN_ID,
              source_id: 'src_ovt',
            },
            {
              feature_id: 'feat_fsq',
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              fact_id: factId(1),
              source_id: 'src_fsq',
            },
          ],
        },
      ],
      sources: [
        {
          ...layerSourceRow(overture),
          ...shared,
          attribution: [plain('Sample overture credit')],
        },
        {
          ...layerSourceRow(foursquare),
          ...shared,
          attribution: [plain('Sample foursquare credit')],
          sourceRelease: {
            referenceKind: 'calendar_date',
            value: '2024-06-01',
            recordId: 'fsq-release',
          },
        },
      ],
    });
    const on = render(
      <PublicLayers
        payload={both}
        language="en"
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    expect(on.container.textContent).toContain('Sample overture credit');
    expect(on.container.textContent).toContain('Sample foursquare credit');
    expect(
      on.container.querySelector('[data-record="fsq-release"]'),
    ).toBeTruthy();
    cleanup();
    const overtureOnly = basePayload({
      ...both,
      layers: [
        {
          ...both.layers[0]!,
          features: [both.layers[0]!.features[0]!],
        },
      ],
    });
    const off = render(
      <PublicLayers
        payload={overtureOnly}
        language="en"
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    expect(off.container.textContent).toContain('Sample overture credit');
    expect(off.container.textContent).not.toContain('Sample foursquare credit');
    expect(
      off.container.querySelector('[data-record="fsq-release"]'),
    ).toBeNull();
  });

  it('F9 gives every unbuilt key its own catalogue reason', () => {
    for (const entry of LAYER_ENTRIES.filter((item) => !item.implemented)) {
      const view = render(
        <PublicLayers
          payload={basePayload({
            layers: [{ ...basePayload().layers[0]!, key: entry.key }],
          })}
          language="en"
          registry={sceneRegistry()}
          onOpenChain={() => undefined}
        />,
      );
      const reason = view.container.querySelector(
        '[data-part="layer-refusal"]',
      );
      expect(reason?.textContent, entry.key).toBe(
        en.strings[unimplementedReason(entry.key)],
      );
      expect(reason?.textContent ?? '', entry.key).not.toMatch(/S[0-9]-T|OI-/u);
      cleanup();
    }
  });

  it('F4 map pick opens the same panel as the keyboard control', () => {
    const payload = scene();
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const overlay = overlayFor(payload, null, sceneRegistry());
    const held = overlay as {
      _props: {
        layers: {
          props: {
            onClick?: (info: { object?: { featureId?: string } }) => void;
          };
        }[];
      };
    };
    const pick = held._props.layers.find((layer) => layer.props.onClick);
    act(() => {
      pick?.props.onClick?.({ object: { featureId: 'feat_place_aleph' } });
    });
    expect(
      view.container.querySelector('[data-part="places-panel"]'),
    ).toBeTruthy();
  });

  it('keeps the Arabic model-review marks for layer strings', () => {
    const pendingCompanyKeys = [
      'layers.chain.action',
      'layers.fc.method',
      'layers.name.fdi_projects',
      'layers.apportion.method',
      'layers.fc.zone',
      'layers.fc.district',
      'layers.name.company_points',
      'layers.company.nationality',
      'layers.company.name_ar',
      'layers.company.name_en',
      'layers.company.establishment_type',
      'layers.company.establishment_subtype',
      'layers.company.legal_form',
      'layers.company.business_type',
      'layers.company.business_category',
      'layers.company.classification',
      'layers.company.registration_status',
      'layers.company.registration_issue_date',
      'layers.company.registration_expiry_date',
      'layers.company.licence_status',
      'layers.company.licence_issue_date',
      'layers.company.licence_expiry_date',
      'layers.company.branches',
      'layers.company.municipality',
      'layers.company.zone',
      'layers.company.lon',
      'layers.company.lat',
      'layers.company.registration_number',
      'layers.company.registerRowId',
      'layers.company.tax_registered',
      'layers.company.tax_registration_number',
      'layers.company.tax_classification_year',
      'layers.company.tax_type',
      'layers.company.capital_qar',
      'layers.company.street_number',
      'layers.company.building_number',
      'layers.company.establishment_type_ar',
      'layers.company.establishment_subtype_ar',
      'layers.company.legal_form_ar',
      'layers.company.classification_ar',
      'layers.company.registration_status_ar',
      'layers.company.licence_status_ar',
      'layers.company.municipality_ar',
      'layers.company.district_en',
      'layers.company.district_ar',
      'layers.company.block_en',
      'layers.company.block_ar',
      'layers.company.establishment_nationality_ar',
      'layers.company.registered_address',
      'layers.company.event',
      'layers.company.notice_expiration_date',
      'layers.company.registered_cell',
      'layers.company.source_id',
      'layers.company.employees_absent',
      'layers.sales.series',
      'layers.sales.property',
      'layers.sales.scope',
      'layers.sales.residential',
      'layers.sales.type',
      'layers.sales.unit',
      'layers.sales.month',
      'layers.sales.use',
      'layers.sales.year',
      'layers.sales.price',
      'layers.sales.count',
      'layers.name.construction_pipeline',
      'layers.permits.new',
      'layers.permits.multiple',
      'layers.permits.unpublished',
      'layers.permits.unpublishedDetail',
      'layers.press.hint',
      'layers.press.centre',
      'layers.zoning.unpublished',
      'layers.class.upTo',
      'layers.key.zoomIn',
      'layers.key.property_prices',
      'layers.key.construction_pipeline',
      'layers.sources.more',
      'layers.not_ranked.no_single_price_here',
      'layers.not_ranked.below_ranking_floor',
      'layers.not_ranked.no_denominator',
      'layers.not_ranked.missing_input',
      'layers.not_ranked.name',
      'layers.guide.homes',
      'layers.guide.centre',
      'layers.guide.flats',
      'layers.guide.villas',
      'layers.guide.commercial',
      'layers.guide.converted',
      'layers.guide.published',
      'layers.guide.divisor',
      'layers.guide.method',
      'layers.guide.range',
      'layers.guide.rangeDetail',
      'layers.guide.low',
      'layers.guide.high',
      'layers.guide.checkBounds',
      'layers.guide.other',
      'layers.guide.otherDetail',
      'layers.guide.switchUse',
      'layers.guide.absent',
      'layers.guide.absentDetail',
      'layers.guide.seeSales',
      'layers.guide.unverified',
      'layers.guide.onlyRanges',
      'layers.guide.withheld',
      'layers.guide.issue',
      'layers.guide.available',
      'layers.guide.publishedLimit',
      'layers.price.perMetre',
      'layers.price.perUnit',
      'draw.searchScope',
      'layers.night.blank',
    ] as const;
    for (const key of pendingCompanyKeys)
      expect(ar.review[key], key).toBe('pending-native-review');
    expect(Object.keys(ar.review).sort()).toEqual(
      Object.keys(en.strings).sort(),
    );
    for (const key of Object.keys(en.strings)) {
      if (!key.startsWith('layers.') && key !== 'unit.radiance_nw_cm2_sr')
        continue;
      if (pendingCompanyKeys.some((pending) => pending === key)) continue;
      expect(ar.review[key as keyof typeof ar.review], key).toBe(
        'model-review',
      );
    }
  });

  it('S3-T12 box 10 (g): each GIS layer on shows its own source line', () => {
    const view = render(
      <PublicLayers
        payload={gisScreen()}
        language="en"
        registry={gisScreenRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    expect(
      view.container.querySelector('[data-part="layer-refusal"]'),
    ).toBeNull();
    for (const spec of GIS_SCREEN) {
      const line = view.container.querySelector(`[data-credit="${spec.key}"]`);
      expect(line, spec.key).toBeTruthy();
      expect(line?.getAttribute('data-source'), spec.key).toBe(
        `src_${spec.key}`,
      );
      expect(line?.textContent, spec.key).toContain(spec.credit);
    }
  });

  it.each(GIS_SCREEN)(
    'S3-T12 box 10 (g): $key refuses another layer valid source id',
    (spec) => {
      const index = GIS_SCREEN.findIndex((row) => row.key === spec.key);
      const other = GIS_SCREEN[(index + 1) % GIS_SCREEN.length]!;
      const registry = pairedScreenRegistry(spec, other);
      const view = render(
        <PublicLayers
          payload={screenWithFeatureSource(spec, other, `src_${spec.key}`)}
          language="en"
          registry={registry}
          onOpenChain={() => undefined}
        />,
      );
      expect(
        view.container.querySelector('[data-part="layer-refusal"]'),
        spec.key,
      ).toBeNull();
      const line = view.container.querySelector(`[data-credit="${spec.key}"]`);
      expect(line, spec.key).toBeTruthy();
      expect(line?.getAttribute('data-source'), spec.key).toBe(
        `src_${spec.key}`,
      );
      expect(line?.textContent, spec.key).toContain(spec.credit);
      view.rerender(
        <PublicLayers
          payload={screenWithFeatureSource(spec, other, `src_${other.key}`)}
          language="en"
          registry={registry}
          onOpenChain={() => undefined}
        />,
      );
      expect(
        view.container
          .querySelector('[data-part="layer-refusal"]')
          ?.getAttribute('data-refusal'),
        spec.key,
      ).toBe('missing_attribution');
    },
  );
});

function screenSource(sourceId: string, credit: string) {
  return {
    ...layerSourceRow(makeSource({ sourceId })),
    attribution: [plain(credit)],
    retrievalDate: '2024-03-14',
    publisher: [plain('Sample GIS publisher')],
    datasetOrPage: 'Sample GIS page',
    licenceOrTerms: 'Terms recorded for this sample',
  };
}

function screenWithFeatureSource(
  spec: (typeof GIS_SCREEN)[number],
  other: (typeof GIS_SCREEN)[number],
  featureSourceId: string,
) {
  return basePayload({
    layers: [
      {
        key: spec.key,
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: `src_${spec.key}`,
        features: [
          {
            feature_id: `feat_${spec.key}`,
            metric_key: spec.metric,
            provenance: 'public' as const,
            subject: 'gis_feature' as const,
            geometry_kind: 'point' as const,
            fact_id: CHAIN_ID,
            source_id: featureSourceId,
            ...spec.feature,
          },
        ],
      },
    ],
    sources: [
      screenSource(`src_${spec.key}`, spec.credit),
      screenSource(`src_${other.key}`, other.credit),
    ],
  });
}

function pairedScreenRegistry(
  spec: (typeof GIS_SCREEN)[number],
  other: (typeof GIS_SCREEN)[number],
) {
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
          ...gisMeasure(row.spec.key),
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

function placesChain() {
  const sources = creditSources('src_places', 'places_fsq/copy', 'src_index');
  const payload = basePayload({
    sources: [
      ...sources,
      { ...sources[0]!, sourceId: 'places_fsq', termsWords: 'Parent only' },
    ]
      .reverse()
      .map(layerSourceRow),
  });
  const layer = payload.layers[0]!;
  layer.features.push({
    ...layer.features[0]!,
    feature_id: 'feat_places_ba',
    fact_id: factId(1),
  });
  const registry = layerRegistry([
    {
      id: CHAIN_ID,
      metric: 'place_listing',
      table: 'pub_place',
      sources: sources.slice(0, 2),
    },
    {
      id: factId(1),
      metric: 'place_listing',
      table: 'pub_place_fsq',
      sources: sources.slice(1),
    },
  ]);
  return { payload, registry, sources };
}

describe.each(['en', 'ar'] as const)('drawn layer credit in %s', (language) => {
  function expectRefusal({
    payload,
    registry,
  }: Pick<ReturnType<typeof placesChain>, 'payload' | 'registry'>) {
    const { container } = render(
      <PublicLayers
        payload={payload}
        registry={registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    expect(
      container
        .querySelector('[data-part="layer-refusal"]')
        ?.getAttribute('data-refusal'),
    ).toBe('missing_attribution');
    expect(acceptPayload(payload, registry)).toEqual({
      ok: false,
      code: 'missing_attribution',
    });
  }

  it('opens every real lineage from one layer action before selection', () => {
    const { payload, registry } = placesChain();
    const opened: string[] = [];
    const { container } = render(
      <PublicLayers
        registry={registry}
        payload={payload}
        language={language}
        onOpenChain={(id) => opened.push(id)}
      />,
    );
    const action = container.querySelector('[data-scope="layer"]')!;
    fireEvent.click(action);
    expect(action.getAttribute('aria-expanded')).toBe('true');
    for (const link of container.querySelectorAll('[data-scope="lineage"]'))
      fireEvent.click(link);
    expect(opened).toEqual([CHAIN_ID, factId(1)]);
    fireEvent.click(action);
    expect(action.getAttribute('aria-expanded')).toBe('false');
  });

  it('credits the exact overlapping union once and only while drawn', () => {
    const { payload, registry, sources } = placesChain();
    const props = { registry, language, onOpenChain: () => undefined };
    const { container, rerender } = render(
      <PublicLayers {...props} payload={payload} />,
    );
    const ids = () =>
      [...container.querySelectorAll('[data-credit="public_places"]')].map(
        (row) => row.getAttribute('data-source'),
      );
    expect(ids()).toEqual(['src_places', 'places_fsq/copy', 'src_index']);
    fireEvent.click(container.querySelector('[data-scope="layer"]')!);
    const chain = container.querySelector('[data-part="layer-chain"]')!;
    const credits = chain.querySelectorAll('[data-component="source_credit"]');
    expect(credits).toHaveLength(3);
    for (const [i, source] of sources.entries()) {
      const row = credits[i]!;
      expect(row.closest('[hidden]')).toBeNull();
      const chips = [
        ...row.querySelectorAll(
          '[data-fact-chip="reference"], [data-credit-word]',
        ),
      ];
      expect(
        [...row.querySelectorAll('[data-credit-word]')].map((el) =>
          el.getAttribute('data-credit-word'),
        ),
      ).toEqual(
        source.termsReadOn === 'pending'
          ? ['drawer.unread', 'drawer.noReadDate']
          : [],
      );
      const resolved = registry.resolve(i === 2 ? factId(1) : CHAIN_ID);
      expect(resolved).toMatchObject({
        status: 'ready',
        sources: expect.arrayContaining([source]),
      });
      expect(row.textContent).not.toContain(source.licenceBasis);
      expect(chips.map((chip) => chip.textContent)).toEqual([
        source.publisher,
        source.termsWords === 'terms to be read'
          ? language === 'ar'
            ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
            : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.'
          : source.termsWords,
        (language === 'ar'
          ? [
              '12 يناير 2024',
              '6 فبراير 2024',
              language === 'ar' ? 'لم تُقرأ بعد' : 'Not yet read',
            ]
          : [
              'January 12, 2024',
              'February 6, 2024',
              language === 'ar' ? 'لم تُقرأ بعد' : 'Not yet read',
            ])[i],
      ]);
      for (const chip of chips)
        expect(chip.getAttribute('data-record')).toBe(source.sourceId);
    }
    expect(chain.textContent).toContain(
      language === 'ar' ? '23 أبريل 2024' : 'April 23, 2024',
    );
    expect(numeralsOutsideChips(container)).toEqual([]);
    const layer = payload.layers[0]!;
    rerender(
      <PublicLayers
        {...props}
        payload={{
          ...payload,
          layers: [{ ...layer, features: layer.features.slice(0, 1) }],
        }}
      />,
    );
    expect(ids()).toEqual(['src_places', 'places_fsq/copy']);
    expect(container.textContent).not.toContain('terms to be read');
    rerender(
      <PublicLayers
        {...props}
        payload={{
          ...payload,
          layers: [{ ...layer, features: layer.features.slice(1) }],
        }}
      />,
    );
    expect(ids()).toEqual(['places_fsq/copy', 'src_index']);
    rerender(
      <PublicLayers
        {...props}
        payload={{ ...payload, layers: [{ ...layer, visible: false }] }}
      />,
    );
    expect(ids()).toEqual([]);
    expect(
      container.querySelector('[data-component="source_credit"]'),
    ).toBeNull();
  });

  it('withholds only the contributor whose credit has an unknown property', () => {
    const { payload, registry } = placesChain();
    const copy = payload.sources.find((s) => s.sourceId === 'places_fsq/copy')!;
    Object.assign(copy, { extraCredit: 'Invented' });
    const { container } = render(
      <PublicLayers
        payload={payload}
        registry={registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    fireEvent.click(container.querySelector('[data-scope="layer"]')!);
    const rows = container.querySelectorAll('[data-part="layer-chain"] li');
    expect(
      [...rows].map((row) =>
        row.querySelector('[data-missing]')?.getAttribute('data-missing'),
      ),
    ).toEqual([undefined, 'credit', undefined]);
    expect(
      rows[1]?.querySelector('[data-component="source_credit"]'),
    ).toBeNull();
  });

  it('refuses a partial credit on the firms route', () => {
    const payload = fcPayload();
    payload.sources[0]!.licenceBasis = 'portal_terms';
    expectRefusal({ payload, registry: fcRegistry() });
  });

  it('P1 refuses a missing second-lineage row before drawing any geometry', () => {
    const scene = placesChain();
    const { payload, registry } = scene;
    payload.sources = payload.sources.filter((s) => s.sourceId !== 'src_index');
    expectRefusal(scene);
    expect(overlayFor(payload, null, registry)).toMatchObject({
      _props: { layers: [] },
    });
  });

  it('P1 refuses a whole credit stripped from the only projected row', () => {
    const registry = layerRegistry([
      {
        id: CHAIN_ID,
        metric: 'place_listing',
        table: 'pub_place',
        sources: creditSources('src_places'),
      },
    ]);
    expectRefusal({ payload: basePayload(), registry });
  });

  it.each([
    ['attribution', []],
    ['publisher', []],
    ['licenceBasis', undefined],
    ['licenceBasis', 'unknown'],
    ['termsWords', '   '],
    ['termsWords', 7],
    ['termsReadOn', null],
    ['termsReadOn', '2024-02-31'],
  ] as const)('P1 refuses a contributor with %s = %j', (key, value) => {
    const scene = placesChain();
    const copy = scene.payload.sources.find(
      (s) => s.sourceId === 'places_fsq/copy',
    )!;
    Object.assign(copy, { [key]: value });
    expectRefusal(scene);
  });

  it('P4 refuses the places parent without its exact released copy', () => {
    const scene = placesChain();
    scene.payload.sources = scene.payload.sources.filter(
      (s) => s.sourceId !== 'places_fsq/copy',
    );
    expectRefusal(scene);
  });

  it('marks absent pre-projection terms explicitly, never as retrieval', () => {
    const { container } = render(
      <PublicLayers
        payload={basePayload()}
        registry={sceneRegistry()}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    const missing = container.querySelectorAll(
      '[data-component="source_credit"] [data-missing]',
    );
    expect(
      [...missing].map((node) => node.getAttribute('data-missing')),
    ).toEqual(['licence_basis', 'terms_words', 'terms_read_on']);
  });

  it('collects the additional FDI slots without crediting another layer', () => {
    const payload = scene();
    const sources = creditSources('src_places', 'src_estimate', 'src_jobs');
    payload.sources = sources.map(layerSourceRow);
    payload.layers[2]!.features[0]!.jobs_fact_id = factId(3);
    const registry = layerRegistry([
      {
        id: CHAIN_ID,
        metric: 'place_listing',
        table: 'pub_place',
        sources: sources.slice(0, 1),
      },
      {
        id: factId(1),
        metric: 'poi_category',
        table: 'pub_poi_comm',
        sources: sources.slice(0, 1),
      },
      {
        id: factId(2),
        metric: 'fdi_capex',
        table: 'fdi_projects',
        sources: sources.slice(1, 2),
      },
      {
        id: factId(3),
        metric: 'fdi_jobs',
        table: 'fdi_projects',
        sources: sources.slice(2),
      },
    ]);
    const { container } = render(
      <PublicLayers
        payload={payload}
        registry={registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    const rows = container.querySelectorAll('[data-credit="fdi_projects"]');
    expect([...rows].map((row) => row.getAttribute('data-source'))).toEqual([
      'src_places',
      'src_estimate',
      'src_jobs',
    ]);
    expect(
      container.querySelectorAll('[data-credit="public_places"]'),
    ).toHaveLength(1);
  });
});
