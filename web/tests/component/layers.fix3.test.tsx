// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { overlayFor } from '../../src/stage/layers/overlay';
import { Stage } from '../../src/stage/Stage';
import type { MapStarter } from '../../src/stage/Stage';
import { factId } from '../fixtures/facts';
import {
  creditSources,
  layerRegistry,
  layerSourceRow,
  nightRegistry,
  sceneRegistry,
} from '../fixtures/layer-registry';
import { resetUseChoice } from '../../src/stage/layers/land-use';
import {
  CHAIN_ID,
  NIGHT_PARENT,
  SAMPLE_CREDITS,
  basePayload,
  category,
  plain,
} from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { text } from '../../src/i18n';
import type { LayerPayload } from '../../src/stage/layers/payload';
import '../../src/styles/answer.css';

const ANSWER_CSS = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), '../../src/styles/answer.css'),
  'utf8',
);

function applyAnswerCss(): void {
  const style = document.createElement('style');
  style.dataset.answerCss = 'applied';
  style.textContent = ANSWER_CSS;
  document.head.appendChild(style);
}

afterEach(() => {
  cleanup();
});

function nightScene(): LayerPayload {
  return basePayload({
    layers: [
      {
        key: 'night_lights',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_night',
        features: [
          {
            feature_id: 'feat_night',
            metric_key: 'radiance_class',
            provenance: 'public',
            subject: 'statistic',
            geometry_kind: 'hex',
            cell: NIGHT_PARENT,
            resolution: 8,
            fact_id: CHAIN_ID,
            class_id: 'band_high',
          },
        ],
      },
    ],
    sources: [
      {
        sourceId: 'src_night',
        attribution: [plain('Sample night acknowledgement')],
        retrievalDate: '2024-03-14',
        publisher: [
          plain('Sample Night Press'),
          {
            kind: 'reference',
            referenceKind: 'published_text',
            value: '7',
            recordId: 'night-press',
          },
        ],
        datasetOrPage: 'Sample night page',
        licenceOrTerms: 'Terms recorded for this sample',
      },
    ],
    night: {
      month: '2024-03',
      direction: 'higher',
      class_id: 'band_high',
      unit: 'radiance_nw_cm2_sr',
      caveat_key: 'night_lights_not_activity',
    },
  });
}

describe('fix pass 3 screen', () => {
  it('F8 renders the night unit, month, direction, one-class sentence and acknowledgement', () => {
    const view = render(
      <PublicLayers
        payload={nightScene()}
        language="en"
        registry={nightRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const legend = view.container.querySelector('[data-part="night-legend"]');
    expect(
      legend?.querySelector('[data-legend="unit"]')?.textContent,
    ).toContain('nanowatts per square centimetre per steradian');
    expect(
      legend?.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toContain('March');
    expect(
      legend?.querySelector('[data-legend="direction"]')?.textContent,
    ).toBe('higher');
    // This scene holds one class, so the sentence stands for the class word.
    expect(legend?.querySelector('[data-legend="class"]')).toBeNull();
    expect(legend?.textContent).not.toContain('highest');
    expect(
      legend?.querySelector('li[data-class="band_high"]')?.textContent,
    ).toContain(
      'Every value here is the same, so the map shows a single colour.',
    );
    expect(legend?.textContent).toContain('Sample night acknowledgement');
  });

  it('F10 renders the source publisher beside its attribution', () => {
    const view = render(
      <PublicLayers
        payload={nightScene()}
        language="en"
        registry={nightRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const credit = view.container.querySelector('[data-credit="night_lights"]');
    expect(credit?.textContent).toContain('Sample night acknowledgement');
    const publisher = credit?.querySelector(
      '[data-credit-field="source-publisher"]',
    );
    expect(publisher?.textContent).toContain('Sample Night Press');
    expect(
      publisher?.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toContain('7');
    expect(numeralsOutsideChips(credit ?? view.container)).toEqual([]);
  });

  it('F3 opens the chain of an accepted layer before any feature is selected', () => {
    const open = { id: '' };
    const payload = basePayload();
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
    expect(
      view.container.querySelector('[data-part="feature-panel"]'),
    ).toBeNull();
    fireEvent.click(
      view.container.querySelector(
        '[data-action="source-chain"][data-scope="layer"]',
      )!,
    );
    expect(open.id).toBe(CHAIN_ID);
  });

  it('F3 selects a drawn feature from its overlay row and shows the apportionment', () => {
    const payload = basePayload({
      layers: [
        {
          key: 'property_prices',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_places',
          features: [
            {
              feature_id: 'feat_sale',
              metric_key: 'district_sale',
              series: 'property_sales',
              class_group: 'INVENTED-use',
              year: '2025',
              deal_count_fact_id: factId(1),
              provenance: 'public',
              subject: 'statistic',
              geometry_kind: 'fill',
              fact_id: CHAIN_ID,
              apportioned_from: 'sample_parent',
              evidence_status: 'inferred',
              method_id: 'method_apportion_v1',
              geography_code: 'gx_sample_aleph',
              ring: [
                [51.5, 25.3],
                [51.6, 25.3],
                [51.6, 25.4],
                [51.5, 25.3],
              ],
            },
          ],
        },
      ],
    });
    const registry = layerRegistry(
      [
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
      ],
      'src_places',
    );
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    const overlay = overlayFor(payload, null, registry);
    const held = overlay as {
      _props: {
        layers: {
          props: {
            onClick?: (info: { object?: unknown }) => void;
          };
        }[];
      };
    };
    const geo = held._props.layers.find((layer) => layer.props.onClick);
    const props = geo?.props as unknown as Record<
      symbol,
      { data?: { features?: unknown[] } }
    >;
    const original = props?.[Symbol.for('asyncPropOriginal')];
    const resolved = props?.[Symbol.for('asyncPropResolved')];
    const data = original?.data ?? resolved?.data;
    const row = data?.features?.[0];
    act(() => {
      geo?.props.onClick?.({ object: row });
    });
    const panel = view.container.querySelector('[data-part="apportion"]');
    expect(payload.layers[0]?.features[0]).toMatchObject({
      method_id: 'method_apportion_v1',
      geography_code: 'gx_sample_aleph',
    });
    expect(panel?.textContent).not.toContain('method_apportion_v1');
    expect(panel?.textContent).not.toContain('gx_sample_aleph');
    expect(
      panel?.querySelector('[data-record="apportion-method"]')?.textContent,
    ).toBeTruthy();
    expect(numeralsOutsideChips(panel ?? view.container)).toEqual([]);
  });

  it('F5 requires a bound announced date and shows count years and all four filters', () => {
    const payload = basePayload({
      layers: [
        {
          key: 'fdi_projects',
          visible: true,
          source_chain_fact_id: CHAIN_ID,
          source_id: 'src_fdi',
          features: [
            {
              feature_id: 'feat_fdi_aleph',
              metric_key: 'fdi_sector',
              provenance: 'public',
              subject: 'fdi_project',
              geometry_kind: 'point',
              place_key: 'gx_sample_aleph',
              capex_fact_id: factId(2),
              jobs_fact_id: factId(3),
              year: '2024',
              caveat_keys: ['fdi_estimates'],
              words: {
                company: 'Sample Announcement House',
                sector: 'Sample sector',
                source_country: 'Sample land',
                location_text: 'Sample quarter',
                project_key: 'sample_key',
                source_country_iso3: 'SAM',
                sub_sector: 'Sample sub',
                business_function: 'Sample function',
                project_type: 'Sample type',
                capex_unit: 'Sample unit',
                municipality_code: 'sample_muni',
                place_key: 'gx_sample_aleph',
              },
              announced: {
                referenceKind: 'calendar_date',
                value: '2024-03-14',
                recordId: 'announced-date',
              },
              filter: {
                sector: 'sample_sector',
                source_country: 'sample_land',
                period: 'sample_period',
                stated_location: 'sample_quarter',
              },
            } as LayerPayload['layers'][number]['features'][number],
            {
              feature_id: 'feat_fdi_beth',
              metric_key: 'fdi_sector',
              provenance: 'public',
              subject: 'fdi_project',
              geometry_kind: 'point',
              place_key: null,
              year: '2024',
              caveat_keys: ['fdi_estimates'],
              words: { company: 'Sample Other House', sector: 'Other sector' },
              filter: {
                sector: 'other_sector',
                source_country: 'other_land',
                period: 'other_period',
                stated_location: 'other_quarter',
              },
            },
          ],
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
      credits: SAMPLE_CREDITS,
      count_facts: [{ fact_id: CHAIN_ID, year: '2024' }],
      filter_options: {
        sector: ['sample_sector'],
        source_country: ['sample_land'],
        period: ['sample_period'],
        stated_location: ['sample_quarter'],
      },
    });
    expect(acceptPayload(payload, sceneRegistry('src_fdi'))).toMatchObject({
      ok: false,
      code: 'incomplete_source_chain',
    });
    const registry = sceneRegistry('src_fdi', {
      id: 'announced-date',
      metric: 'fdi_field',
      table: 'fdi_projects',
      unit: 'calendar_date',
      value: '2024-03-14',
    });
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    const announced = view.container.querySelector('[data-field="announced"]');
    expect(
      announced?.querySelector(
        'button[data-fact-chip="value"][data-fact-id="announced-date"]',
      )?.textContent,
    ).toContain('2024');
    expect(numeralsOutsideChips(announced ?? view.container)).toEqual([]);
    const count = view.container.querySelector(
      `[data-count-fact="${CHAIN_ID}"]`,
    );
    expect(
      count
        ?.querySelector('[data-fact-chip="reference"]')
        ?.getAttribute('data-record'),
    ).toBe(`${CHAIN_ID}-year`);
    for (const choice of [
      'sample_sector',
      'sample_land',
      'sample_period',
      'sample_quarter',
    ]) {
      fireEvent.click(
        view.container.querySelector(`[data-choice="${choice}"]`)!,
      );
      expect(
        view.container.querySelector('[data-project="feat_fdi_beth"]'),
        choice,
      ).toBeNull();
      expect(
        view.container.querySelector('[data-project="feat_fdi_aleph"]'),
        choice,
      ).toBeTruthy();
      fireEvent.click(
        view.container.querySelector(`[data-choice="${choice}"]`)!,
      );
    }
    expect(view.container.querySelector('[data-filtered-count]')).toBeNull();
    expect(view.container.querySelector('[data-mark="yes"]')).toBeTruthy();
  });

  it('F6 renders a split with its source, year and digit categories inside chips', () => {
    const categories = [
      category('group_b'),
      [
        {
          kind: 'reference' as const,
          referenceKind: 'published_text' as const,
          value: '7',
          recordId: 'cat-west',
        },
      ],
      [
        {
          kind: 'reference' as const,
          referenceKind: 'published_text' as const,
          value: '\u0663',
          recordId: 'cat-indic',
        },
      ],
    ];
    const payload = basePayload({
      sources: [
        {
          ...basePayload().sources[0]!,
          year: '2024',
          categories,
          geographyCode: 'sample_geo',
          publisher: [plain('Sample Split Press')],
        },
      ],
      split_chip: {
        provenance: 'public',
        evidence_status: 'observed',
        source_id: 'src_places',
        year: '2024',
        categories,
        geography_code: 'sample_geo',
        source_geography: 'sample_geo',
      },
    });
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const split = view.container.querySelector('[data-part="split-chip"]');
    expect(split?.textContent).toContain('Sample Split Press');
    expect(split?.textContent).toContain('group_b');
    expect(
      split?.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toContain('2024');
    expect(numeralsOutsideChips(split ?? view.container)).toEqual([]);
    expect(view.container.querySelector('[data-layer="split"]')).toBeNull();
  });

  it('F7 keeps identifier and category numerals inside fact chips', () => {
    const payload = basePayload();
    const feature = payload.layers[0]!.features[0]!;
    feature.feature_id = 'feat_7\u0663';
    (feature as { name_segments?: unknown }).name_segments = [
      {
        kind: 'reference',
        referenceKind: 'published_text',
        value: '7',
        recordId: 'name-west',
      },
      {
        kind: 'reference',
        referenceKind: 'published_text',
        value: '\u0663',
        recordId: 'name-indic',
      },
    ];
    const view = render(
      <PublicLayers
        payload={payload}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    expect(view.container.textContent).not.toContain('feat_7');
    expect(numeralsOutsideChips(view.container)).toEqual([]);
    expect(
      view.container.querySelector('[data-record="name-west"]')?.textContent,
    ).toContain('7');
    expect(
      view.container.querySelector('[data-record="name-indic"]'),
    ).toBeTruthy();
  });

  it('F9 sets Arabic direction on a refusal and places it logically', () => {
    const view = render(
      <PublicLayers
        payload={basePayload({
          layers: [{ ...basePayload().layers[0]!, key: 'presence' }],
        })}
        language="ar"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const plate = view.container.querySelector('[data-part="public-layers"]');
    expect(plate?.getAttribute('dir')).toBe('rtl');
    expect(plate?.getAttribute('lang')).toBe('ar');
    expect(plate?.classList.contains('layer-plate')).toBe(true);
    const refusal = plate?.querySelector('[data-part="layer-refusal"]');
    expect(refusal).toBeTruthy();
    applyAnswerCss();
    const placed = getComputedStyle(plate as Element);
    expect(placed.insetInlineEnd).not.toBe('');
    expect(placed.insetInlineEnd).not.toBe('auto');
  });

  it('F4 shows a refusal and mounts no overlay when the registry is missing', async () => {
    const mounts: unknown[] = [];
    let started = 0;
    const starter: MapStarter = () => {
      started += 1;
      return {
        remove() {
          return undefined;
        },
        mountOverlay(overlay) {
          mounts.push(overlay);
        },
        bind() {},
        unbind() {},
        project() {
          return { x: 0, y: 0 };
        },
        unproject() {
          return { longitude: 0, latitude: 0 };
        },
        suspendGestures() {},
        restoreGestures() {},
        centre() {
          return { longitude: 0, latitude: 0 };
        },
        bindView() {},
        unbindView() {},
      };
    };
    const view = render(
      <Stage
        language="ar"
        theme="light"
        extractUrl="local.pmtiles"
        mapStarter={starter}
        layerPayload={basePayload()}
        registry={null}
      />,
    );
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(started).toBe(1);
    expect(mounts).toEqual([]);
    const refusal = view.container.querySelector(
      '[data-refusal="registry_absent"]',
    );
    expect(refusal).toBeTruthy();
    expect(refusal?.closest('[dir="rtl"]')).toBeTruthy();
    expect(view.container.querySelector('.stage')?.getAttribute('dir')).toBe(
      'ltr',
    );
  });

  it('F4 mounts no geometry when a binding is invalid', async () => {
    const mounts: { layers: unknown[] }[] = [];
    const starter: MapStarter = () => ({
      remove() {
        return undefined;
      },
      mountOverlay(overlay) {
        const held = overlay as { _props?: { layers?: unknown[] } };
        mounts.push({ layers: held._props?.layers ?? [] });
      },
      bind() {},
      unbind() {},
      project() {
        return { x: 0, y: 0 };
      },
      unproject() {
        return { longitude: 0, latitude: 0 };
      },
      suspendGestures() {},
      restoreGestures() {},
      centre() {
        return { longitude: 0, latitude: 0 };
      },
      bindView() {},
      unbindView() {},
    });
    const registry = layerRegistry([
      { id: CHAIN_ID, metric: 'place_listing', table: 'pub_other' },
    ]);
    const view = render(
      <Stage
        language="en"
        theme="light"
        extractUrl="local.pmtiles"
        mapStarter={starter}
        layerPayload={basePayload()}
        registry={registry}
      />,
    );
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(mounts.every((mount) => mount.layers.length === 0)).toBe(true);
    expect(
      view.container.querySelector('[data-refusal="measure_on_named_feature"]'),
    ).toBeTruthy();
  });
});

const GIS = [
  [
    'gis_address',
    'address_points',
    'pub_address_point',
    'address_zone',
    'point',
  ],
  ['gis_parcels', 'parcels', 'pub_parcel', 'parcel_area', 'outline'],
  ['gis_zoning', 'zoning', 'pub_zoning', 'permitted_use', 'outline'],
  ['gis_rail', 'rail_plan', 'pub_rail_plan', 'rail_feature', 'line'],
  [
    'gis_phcc',
    'health_centres',
    'pub_health_centre',
    'health_centre_name',
    'point',
  ],
  [
    'gis_poi_comm',
    'commercial_points',
    'pub_poi_comm',
    'poi_category',
    'point',
  ],
  [
    'gis_land_price',
    'land_prices',
    'pub_land_price',
    'guide_price_class',
    'fill',
  ],
] as const;

const NIGHT_FILE = 'ntl_blackmarble/INVENTED-month';
const GRID_FILE = 'worldpop_qat_agesex/INVENTED-band';

function fileChain() {
  const sources = creditSources('src_night', NIGHT_FILE, GRID_FILE);
  const payload = nightScene();
  payload.sources = sources.map(layerSourceRow);
  const registry = layerRegistry([
    {
      id: CHAIN_ID,
      metric: 'radiance_class',
      table: 'pub_night_lights',
      sources,
    },
  ]);
  return { payload, registry };
}

describe.each(['en', 'ar'] as const)(
  'released layer keys in %s',
  (language) => {
    function mount(
      payload: LayerPayload,
      registry: ReturnType<typeof layerRegistry>,
    ) {
      return render(
        <PublicLayers
          payload={payload}
          registry={registry}
          language={language}
          onOpenChain={() => undefined}
        />,
      ).container;
    }

    it.each(GIS)(
      'shows %s on %s through the shared credit',
      (sourceId, key, table, metric, geometry) => {
        const sources = creditSources(sourceId);
        const payload = basePayload({
          sources: sources.map(layerSourceRow),
          layers: [
            {
              key,
              visible: true,
              source_chain_fact_id: CHAIN_ID,
              source_id: sourceId,
              features: [
                {
                  feature_id: 'feat_invented',
                  fact_id: CHAIN_ID,
                  subject: 'gis_feature',
                  metric_key: metric,
                  geometry_kind: geometry,
                  provenance: 'public',
                  class_id: 'band_low',
                },
              ],
            },
          ],
        });
        const root = mount(
          payload,
          layerRegistry([{ id: CHAIN_ID, table, metric, sources }]),
        );
        const row = root.querySelector('[data-component="source_credit"]');
        expect(
          row?.querySelector('[data-record]')?.getAttribute('data-record'),
        ).toBe(sourceId);
        expect(row?.textContent).toContain(sources[0]!.termsWords);
        expect(row?.textContent).toContain(
          language === 'ar' ? 'تاريخ قراءة الشروط' : 'Terms read on',
        );
        expect(numeralsOutsideChips(root)).toEqual([]);
      },
    );

    it('shows both released file keys from a single feature, even with parents present', () => {
      const { payload, registry } = fileChain();
      payload.sources.unshift(
        ...creditSources('ntl_blackmarble', 'worldpop_qat_agesex').map(
          layerSourceRow,
        ),
      );
      const root = mount(payload, registry);
      const rows = root.querySelectorAll('[data-component="source_credit"]');
      expect(
        [...rows].map((row) =>
          row.querySelector('[data-record]')?.getAttribute('data-record'),
        ),
      ).toEqual(['src_night', NIGHT_FILE, GRID_FILE]);
      expect(numeralsOutsideChips(root)).toEqual([]);
    });

    it.each([NIGHT_FILE, GRID_FILE])(
      'P4 refuses a parent replacing %s',
      (child) => {
        const { payload, registry } = fileChain();
        payload.sources.find((s) => s.sourceId === child)!.sourceId =
          child.split('/')[0]!;
        expect(
          mount(payload, registry)
            .querySelector('[data-part="layer-refusal"]')
            ?.getAttribute('data-refusal'),
        ).toBe('missing_attribution');
      },
    );

    it('names in the night key the source that the layer names, not the first of the sources', () => {
      const { payload, registry } = fileChain();
      const [first, named] = payload.sources;
      payload.layers[0]!.source_id = named!.sourceId;
      const title = (source: typeof named) =>
        source!.attribution
          .map((part) => (part.kind === 'plain' ? part.text : part.value))
          .join('');
      expect(title(named)).not.toBe(title(first));
      expect(named!.retrievalDate).not.toBe(first!.retrievalDate);
      const key = mount(payload, registry).querySelector(
        '[data-part="night-legend"] [data-credit="night_lights"]',
      );
      expect(key?.textContent).toBe(title(named));
      const accepted = acceptPayload(payload, registry);
      expect(accepted.ok && accepted.draw.layers[0]?.retrievalDate).toBe(
        named!.retrievalDate,
      );
    });

    it('limits land-price credit to the active use when the first fact changes', () => {
      const sources = creditSources('gis_land_price', 'src_second_use');
      const features = ['use_a', 'use_b'].map((class_group, index) => ({
        ...basePayload().layers[0]!.features[0]!,
        feature_id: class_group,
        class_group,
        class_id: 'band_low' as const,
        fact_id: factId(index),
        geometry_kind: 'fill' as const,
        subject: 'gis_feature' as const,
        metric_key: 'guide_price_class',
      }));
      const payload = basePayload({
        sources: sources.map(layerSourceRow),
        layers: [
          {
            key: 'land_prices',
            visible: true,
            source_chain_fact_id: CHAIN_ID,
            source_id: 'gis_land_price',
            features,
            class_breaks: features.map(
              ({ class_group, class_id, fact_id }) => ({
                group_key: class_group,
                breaks: [{ class_id, fact_id }],
              }),
            ),
          },
        ],
      });
      const registry = layerRegistry(
        features.map((f, i) => ({
          id: f.fact_id,
          metric: f.metric_key,
          table: 'pub_land_price',
          sources: [sources[i]!],
        })),
      );
      const root = mount(payload, registry);
      const ids = () =>
        [...root.querySelectorAll('[data-credit="land_prices"]')].map((row) =>
          row.getAttribute('data-source'),
        );
      // One class in a use: the sentence, its swatch and the use's own fact.
      const expectOneValue = (index: number) => {
        const legend = root.querySelector('[data-part="land-price-legend"]')!;
        const words = legend.querySelectorAll(
          'li[data-class] > span:not([data-swatch])',
        );
        expect([...words].map((node) => node.textContent)).toEqual([
          text(language, 'stage.scale.single'),
        ]);
        expect(legend.querySelectorAll('[data-swatch]')).toHaveLength(1);
        const chip = legend.querySelector('li[data-class] [data-fact-id]');
        expect(chip?.getAttribute('data-fact-id')).toBe(factId(index));
        expect(chip?.getAttribute('data-state')).toBe('ready');
      };
      try {
        expect(ids()).toEqual(['gis_land_price']);
        expectOneValue(0);
        fireEvent.click(root.querySelector('[data-use="use_b"]')!);
        expect(ids()).toEqual(['src_second_use']);
        expectOneValue(1);
        expect(root.textContent).not.toContain(sources[0]!.termsWords);
      } finally {
        act(resetUseChoice);
      }
    });
  },
);
