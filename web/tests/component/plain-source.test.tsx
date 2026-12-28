// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PublicContextCard } from '../../src/cards/PublicContextCard';
import { contextFamilies } from '../../src/cards/public-context-contract';
import { FactChip } from '../../src/facts/FactChip';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { SourceCredit } from '../../src/facts/SourceCredit';
import type { RegistryInput } from '../../src/facts/types';
import { text, type Language } from '../../src/i18n';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { FALLBACK_SLOTS } from '../../src/stage/buildings3d';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { guideSlots, type LayerPayload } from '../../src/stage/layers/payload';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';
import permits from '../fixtures/construction-pipeline.json';
import {
  chainCuts,
  completeInput,
  factId,
  hashId,
  makeSource,
  registryFrom,
} from '../fixtures/facts';
import { layerRegistry, layerSourceRow } from '../fixtures/layer-registry';
import { basePayload } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { operationalMeter } from '../fixtures/operational-meter';
import { contextInput, contextPayloads } from '../fixtures/public-context';

afterEach(cleanup);

const example = makeSource({
  licenceBasis: 'owner_decision',
  licenceOrTerms: 'not_stated',
  termsWords: 'Retain this invented notice.',
});
const version = 'internal-version';
const record = 'fea-invented-record';
const outlineMethod = 'invented.boundary';
function figure(metric: string, source = example) {
  const input = completeInput();
  input.facts[0]!.metricKey = metric;
  input.sources = [source];
  Object.assign(input.lineages[0]!, {
    methodVersion: version,
    sourceIds: [source.sourceId],
  });
  return input;
}

function drawer(language: Language, input: RegistryInput, index = 0) {
  return render(
    <SourceChainDrawer
      language={language}
      registry={registryFrom(input)}
      factId={factId(index)}
      onClose={vi.fn()}
    />,
  ).container;
}

function card(language: Language) {
  const input = contextInput();
  input.sources = [example];
  input.lineages[0]!.methodVersion = version;
  const open = vi.fn();
  const root = render(
    <PublicContextCard
      payload={contextPayloads[0]!}
      registry={registryFrom(input)}
      language={language}
      onOpen={open}
    />,
  ).container;
  const button = root.querySelector<HTMLButtonElement>(
    '[data-context-level="evidence"] button',
  )!;
  button.focus();
  expect(document.activeElement).toBe(button);
  fireEvent.click(button);
  return { root, open };
}

function boundary(language: Language) {
  const { payload, registry } = structuredClone(permits) as {
    payload: LayerPayload;
    registry: RegistryInput;
  };
  const layer = payload.layers[0]!;
  layer.boundary_method = outlineMethod;
  payload.sources = registry.sources.map(layerSourceRow);
  const source = registry.sources[1]!;
  layer.boundaries = {
    [payload.selected_feature_id!]: {
      name_ar: [],
      source_id: source.sourceId,
      sha256: source.sha256,
    },
  };
  const root = render(
    <PublicLayers
      language={language}
      registry={registryFrom(registry)}
      payload={payload}
      onOpenChain={vi.fn()}
    />,
  ).container;
  const block = root.querySelector<HTMLDetailsElement>(
    '[data-part="permit-boundary"]',
  )!;
  fireEvent.click(block.querySelector('summary')!);
  expect(block.open).toBe(true);
  return { block, source };
}

function meter(language: Language) {
  const view = render(
    <FactChip
      variant="operational"
      language={language}
      meter={operationalMeter}
      reason={null}
    />,
  );
  fireEvent.click(view.container.querySelector('button')!);
  return view.container;
}

function layer(language: Language, value = record, choices = false) {
  const source = { ...example, sourceId: 'src_places' };
  const other = makeSource({
    sourceId: 'src_second',
    datasetOrPage: 'Second directory',
    publisher: 'Second desk',
  });
  const sources = choices ? [source, other] : [source];
  const payload = basePayload({ sources: sources.map(layerSourceRow) });
  const first = payload.layers[0]!;
  const rows = [0, 1, 2].map((index) => ({
    id: factId(index),
    metric: 'place_listing',
    table: 'pub_place',
    unit: value === record ? 'published_text' : 'calendar_date',
    value,
    sources: choices && index === 2 ? sources : [source],
  }));
  first.features = rows.map(({ id }, index) => ({
    ...first.features[0]!,
    feature_id: 'sample-' + index,
    fact_id: id,
  }));
  const registry = layerRegistry(rows);
  const root = render(
    <AnswerShell
      language={language}
      theme="dark"
      extractUrl={null}
      registry={registry}
      sourceLayers={payload}
    />,
  ).container;
  const opener = root.querySelector<HTMLButtonElement>('[data-scope="layer"]')!;
  opener.focus();
  fireEvent.click(opener);
  return { root, opener };
}

// Include hidden disclosures and every possible referenced description in the text walk.
function visitor(root: Element) {
  const words = [root.textContent];
  for (const element of [root, ...root.querySelectorAll('*')]) {
    for (const attr of [
      'aria-label',
      'aria-description',
      'aria-valuetext',
      'aria-roledescription',
      'title',
      'alt',
      'placeholder',
    ])
      words.push(element.getAttribute(attr));
    for (const attr of ['aria-labelledby', 'aria-describedby'])
      for (const id of element.getAttribute(attr)?.split(/\s+/) ?? [])
        words.push(document.getElementById(id)?.textContent ?? null);
  }
  return words.join(' ');
}

const ranges = guideSlots({
  reason_key: 'range_published',
  use_category: 'sample',
  price_basis: 'per_ft2',
  low_fact_id: 'low',
  high_fact_id: 'high',
  published_low_fact_id: 'first',
  published_high_fact_id: 'last',
  price_divisor: 'sample',
});
const metrics = new Set([
  ...LAYER_ENTRIES.flatMap((row) => row.metricKeys),
  ...Object.values(contextFamilies).map((row) => row.metric),
  ...FALLBACK_SLOTS.map(([, metric]) => metric),
  ...ranges.map((row) => row.metric),
]);

describe.each(['en', 'ar'] as const)('source language %s', (language) => {
  const ar = language === 'ar';
  it('T1 keeps validation data out of all text and accessible names', () => {
    const input = figure('building_permits');
    const point = figure('places_in_reach');
    point.lineages[0]!.methodKey = 'places_in_reach';
    const { block, source } = boundary(language);
    const credit = render(
      <SourceCredit
        language={language}
        recordId="src_alpha"
        credit={{
          publisher: example.publisher,
          licenceBasis: 'dataset',
          termsWords: example.termsWords,
          termsReadOn: example.termsReadOn,
        }}
      />,
    ).container;
    const panels = [
      drawer(language, input),
      drawer(language, point),
      card(language).root,
      block,
      credit,
      meter(language),
      drawer(language, chainCuts().find((x) => x.name === 'hash')!.input),
      layer(language, record, true).root,
    ];
    const hidden = [
      example.sha256,
      source.sha256,
      outlineMethod,
      source.sourceId,
      'pub_building_permits',
      'sample_counts',
      'lin_sample_chain',
      'sample_method',
      version,
      example.sourceId,
      input.releases[0]!.releaseId,
      'pub_night_lights',
      'lin_pub_night_lights',
      'pub_place',
      'src_places',
      'lin_layer_0',
      record,
      'owner_decision',
      'not_stated',
      'dataset',
      'portal_terms',
      'provider_terms',
      'publisher-terms',
      'Budget.meter',
      'EII_PHOTOREAL_PRICE_PER_THOUSAND',
      'SPEND_CEILING_USD',
    ];
    for (const panel of panels) {
      const words = visitor(panel);
      expect(words.trim()).not.toBe('');
      for (const key of hidden) expect(words).not.toContain(key);
    }
  });

  it('T2 keeps the figure, publisher, terms, limits and source actions together', () => {
    const input = figure('places_in_reach');
    input.lineages[0]!.methodKey = 'places_in_reach';
    const point = drawer(language, input);
    expect(point.textContent).toContain(
      text(language, 'pick.method.places_in_reach'),
    );
    const { root, open } = card(language);
    const evidence = root.querySelector('[data-context-level="evidence"]')!;
    const { block, source } = boundary(language);
    expect(block.textContent).toContain(source.termsWords);
    expect(block.textContent).toContain(source.publisher);
    for (const panel of [
      point,
      evidence,
      drawer(language, figure('building_permits')),
      layer(language).root.querySelector('[role="dialog"]')!,
    ]) {
      expect(panel.textContent).toContain(example.publisher);
      expect(panel.textContent).toContain(example.termsWords);
      expect(panel.textContent).toContain(example.datasetOrPage);
      expect(panel.textContent).toContain(
        ar ? 'لم يذكر الناشر ترخيصاً' : 'The publisher states no licence',
      );
      expect(numeralsOutsideChips(panel)).toEqual([]);
    }
    expect(
      root.querySelector('[data-caveat="night_lights_not_activity"]'),
    ).toBeTruthy();
    fireEvent.keyDown(root.querySelector('button[data-fact-chip="value"]')!, {
      key: 'Enter',
    });
    expect(open).toHaveBeenCalledWith(factId(0));
    expect(point.querySelector('[data-part="chip"]')?.textContent).toContain(
      '48',
    );
    expect(point.textContent).toContain(ar ? 'مارس 2024' : 'March 2024');
    const venue = drawer(language, contextInput(), 1);
    expect(venue.textContent).toContain(text(language, 'context.venue'));
    expect(venue.querySelector('.context-meta')?.textContent).toContain('9');
    const population = drawer(language, contextInput(), 2);
    expect(population.querySelector('.context-meta')?.textContent).toContain(
      '20',
    );
    const explanation = meter(language);
    expect(explanation.textContent).toContain(
      text(language, 'operational.journal'),
    );
    expect(explanation.textContent).toContain(ar ? 'نضرب' : 'multiply');
    for (const [sourceId, licenceOrTerms, required] of [
      [
        'places_fsq/copy',
        'Apache-2.0',
        'Copyright 2024 Foursquare Labs, Inc. All rights reserved. Licensed under the Apache License, Version 2.0.',
      ],
      ['ntl_blackmarble', 'NASA-guidance', '10.5067/VIIRS/VNP46A3.002'],
      ['worldpop_qat_agesex', 'CC-BY-4.0', '10.5258/SOTON/WP00841'],
      ['util_elec', 'CC-BY-4.0', 'creativecommons.org/licenses/by/4.0/'],
    ] as const) {
      const panel = drawer(
        language,
        figure('radiance_class', makeSource({ sourceId, licenceOrTerms })),
      );
      expect(panel.textContent).toContain(required);
      expect(numeralsOutsideChips(panel)).toEqual([]);
    }
  });

  it.each(
    chainCuts().filter((x) =>
      ['hash', 'table', 'method', 'method_version'].includes(x.name),
    ),
  )('T3 no figure without $name', ({ input, name }) => {
    const panel = drawer(language, input);
    expect(
      panel.querySelector('[data-missing]')?.getAttribute('data-missing'),
    ).toBe(name);
    expect(panel.querySelector('[data-part="chip"]')).toBeNull();
    expect(panel.querySelector('[data-part="missing"]')?.textContent).toBe(
      ar
        ? 'تعذّر التحقق من المصدر، لذلك لم نعرض الرقم.'
        : 'We could not verify the source, so this figure is unavailable.',
    );
  });
  it('T4 accounts for the closed metric lists', () => {
    for (const metric of metrics) {
      const panel = drawer(language, figure(metric));
      expect(
        panel.querySelector('[data-part="method-words"]')?.textContent,
        metric,
      ).toBeTruthy();
    }
  });
  it('T5 identifies sums, counts, distances, estimates and comparisons', () => {
    const zone = figure('ranked_ratio');
    zone.lineages[0]!.methodKey = 'zone_electricity';
    expect(drawer(language, zone).textContent).toContain(
      ar ? 'نقسم' : 'divide',
    );
    for (const [metric, word] of [
      ['population_grid_people', ar ? 'نجمع' : 'add'],
      ['listed_place_count', ar ? 'نعدّ' : 'count'],
      ['customs_import_qar', ar ? 'نجمع' : 'add'],
      ['district_sale', ar ? 'الوسيط' : 'median'],
      ['electricity_growth_class', ar ? 'نقسم' : 'divide'],
      ['place_distance_metres', ar ? 'مستقيم' : 'straight'],
      ['fdi_capex', ar ? 'تقدير' : 'estimate'],
    ] as const) {
      const method = drawer(language, figure(metric)).querySelector(
        '[data-part="method-words"]',
      )?.textContent;
      expect(method ?? '', metric).toContain(word);
      expect(method).not.toContain(
        text(language, 'pick.method.published_figure'),
      );
    }
  });
  it('T6 distinguishes choices and merges indistinguishable entries', () => {
    const { root } = layer(language, record, true);
    const links = [...root.querySelectorAll('[data-scope="lineage"]')];
    const names = links.map((link) => link.textContent ?? '');
    expect(new Set(names).size).toBe(links.length);
    expect(names).toHaveLength(2);
    for (const name of names) expect(name).not.toContain('pub_place');
    expect(names.join(' ')).toContain('Second directory');
    fireEvent.click(links[1]!);
    expect(root.querySelector('[role="dialog"]')?.textContent).toContain(
      'Second desk',
    );
  });
  it('T7 replaces service codes and addresses only', () => {
    for (const [sourceId, title, expected] of [
      ['gis_address', 'QARS', ar ? 'نقاط العناوين' : 'Address points'],
      [
        'gis_locator',
        'QARS_Custom_Locator',
        ar ? 'دليل العناوين' : 'Address directory',
      ],
      [
        'gis_imagery_history',
        'gis_imagery_history',
        ar ? 'صور سابقة للخريطة' : 'Historical map imagery',
      ],
      [
        'gis_municipalities',
        'MunicipalityA',
        ar ? 'حدود البلديات' : 'Municipal boundaries',
      ],
      [
        'gis_districts',
        'DistrictsAr',
        ar ? 'حدود الأحياء' : 'District boundaries',
      ],
      [
        'gis_land_price',
        'LandPricing2026',
        ar ? 'أسعار الأراضي الاسترشادية' : 'Guide land prices',
      ],
      [
        'gis_parcels',
        'CadastrePlots',
        ar ? 'حدود قطع الأراضي' : 'Land parcel boundaries',
      ],
      [
        'gis_phcc',
        'PHCC_LOCATION_2026',
        ar
          ? 'مواقع مراكز الرعاية الصحية الأولية'
          : 'Primary health centre locations',
      ],
      ['gis_boundaries', 'ZonesA', ar ? 'حدود المناطق' : 'Zone boundaries'],
      ['gis_context', 'ROADFlowlnA', ar ? 'شبكة الطرق' : 'Road network'],
      [
        'gis_rail',
        'QRAIL_NO_OPERATION',
        ar ? 'مسارات السكك الحديدية المخططة' : 'Planned rail routes',
      ],
      [
        'gis_poi_comm',
        'POIs_COMM',
        ar ? 'المواقع التجارية' : 'Commercial locations',
      ],
      [
        'bldg_wsf3d',
        'https://example.invalid/height',
        ar ? 'ارتفاعات المباني' : 'Building heights',
      ],
    ] as const) {
      const source = makeSource({ sourceId, datasetOrPage: title });
      const panel = drawer(language, figure('parcel_area', source));
      expect(visitor(panel)).not.toContain(title);
      expect(visitor(panel)).toContain(expected);
      const published = makeSource({
        sourceId,
        datasetOrPage: 'Publisher’s directory of addresses',
      });
      expect(
        visitor(drawer(language, figure('parcel_area', published))),
      ).toContain(published.datasetOrPage);
    }
    expect(drawer(language, figure('parcel_area')).textContent).toContain(
      example.datasetOrPage,
    );
  });
  it('T8 opens the layer itself once without a sample code or date', () => {
    const repeated = figure('building_permits');
    repeated.sources = Array.from({ length: 10 }, (_, i) =>
      makeSource({
        ...example,
        sourceId: 'invented-period-' + i,
        sha256: hashId(i),
      }),
    );
    repeated.lineages[0]!.sourceIds = repeated.sources.map(
      ({ sourceId }) => sourceId,
    );
    const ready = registryFrom(repeated).resolve(factId(0));
    expect(ready.status === 'ready' && ready.sources.length).toBe(10);
    expect(
      drawer(language, repeated).querySelectorAll('[data-part="source"]'),
    ).toHaveLength(1);
    for (const value of [record, '2024-02-13']) {
      const direct = figure('place_listing');
      Object.assign(direct.facts[0]!.fact, {
        unit: value === record ? 'published_text' : 'calendar_date',
        geography: { kind: 'public', public_code: 'place:' + record },
        value,
      });
      const opened = drawer(language, direct);
      expect(opened.querySelector('[data-part="chip"]')).toBeNull();
      expect(visitor(opened)).not.toContain(record);
      const { root, opener } = layer(language, value);
      const panel = root.querySelector('[role="dialog"]');
      expect(panel?.querySelector('[data-part="label"]')?.textContent).toBe(
        text(language, 'layers.name.public_places'),
      );
      expect(panel!.textContent).toContain(
        text(language, 'layers.listings.incomplete'),
      );
      expect(panel!.querySelector('[data-part="chip"]')).toBeNull();
      expect(visitor(panel!)).not.toContain(value);
      expect(panel!.querySelectorAll('[data-part="source"]')).toHaveLength(1);
      expect(panel!.textContent?.split(example.termsWords)).toHaveLength(2);
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(document.activeElement).toBe(opener);
      cleanup();
    }
  });

  it('T2 keeps the boundary licence address with its attribution', () => {
    const source = makeSource({
      sourceId: 'bnd_hdx',
      licenceOrTerms: 'cc-by-igo',
    });
    const panel = drawer(language, figure('landmark_name', source));
    expect(panel.textContent).toContain('Planning and Statistics Authority');
    expect(panel.textContent).toContain(
      'creativecommons.org/licenses/by/3.0/igo/legalcode',
    );
    expect(numeralsOutsideChips(panel)).toEqual([]);
  });
});
