// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import ts from 'typescript';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PublicContextCard } from '../../src/cards/PublicContextCard';
import { contextFamilies } from '../../src/cards/public-context-contract';
import { FactChip } from '../../src/facts/FactChip';
import { formatFactValue } from '../../src/facts/formatters';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { SourceCredit } from '../../src/facts/SourceCredit';
import type { RegistryInput } from '../../src/facts/types';
import * as i18n from '../../src/i18n';
import type { Language } from '../../src/i18n';
import arabic from '../../src/i18n/ar.json';
import english from '../../src/i18n/en.json';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { FALLBACK_SLOTS } from '../../src/stage/buildings3d';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { guideSlots, type LayerPayload } from '../../src/stage/layers/payload';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';
import permits from '../fixtures/construction-pipeline.json';
import { originInput } from '../fixtures/audience-origin';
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

const { text } = i18n;
const example = makeSource({
  licenceBasis: 'owner_decision',
  licenceOrTerms: 'not_stated',
  termsWords: 'Retain this invented notice.',
});
const version = 'internal-version';
const record = 'fea-invented-record';
const outlineMethod = 'invented.boundary';
function figure(metric: string, source = example, indicator?: string) {
  const input = completeInput();
  input.facts[0]!.metricKey = metric;
  if (indicator) input.facts[0]!.qualifiers = { indicator, period: '2024' };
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
  return openLayer(language, layerRegistry(rows), payload);
}

function openLayer(
  language: Language,
  registry: ReturnType<typeof layerRegistry>,
  payload: LayerPayload,
) {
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
  expect(
    root
      .querySelector('[data-part="layer-refusal"]')
      ?.getAttribute('data-refusal'),
  ).toBeUndefined();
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

function panel(
  language: Language,
  input: RegistryInput,
  key: string,
  primary?: string,
) {
  const props = { layer: key, primary };
  const { container } = render(
    <SourceChainDrawer
      {...props}
      language={language}
      registry={registryFrom(input)}
      factId={factId(0)}
      onClose={vi.fn()}
    />,
  );
  expect(numeralsOutsideChips(container)).toEqual([]);
  const words = visitor(container);
  for (const code of [
    'sample_counts',
    'sample_method',
    version,
    'lin_sample_chain',
    ...input.sources.flatMap((s) => [s.sourceId, s.sha256]),
  ])
    expect(words).not.toContain(code);
  return container;
}

function openFigure(
  language: Language,
  input: RegistryInput,
  sourceLayers: LayerPayload | null,
) {
  const registry = registryFrom(input);
  const view = render(
    <AnswerShell
      language={language}
      theme="light"
      extractUrl={null}
      registry={registry}
      sourceLayers={sourceLayers}
      renderBrief={(open) => (
        <FactChip
          variant="value"
          size="standard"
          factId={factId(0)}
          registry={registry}
          language={language}
          onOpen={open}
        />
      )}
    />,
  );
  fireEvent.click(
    view.container.querySelector('.brief-column button[data-fact-id]')!,
  );
  const root = view.container.querySelector('[role="dialog"]')!;
  return { root, unmount: view.unmount };
}

function supplied(metric: string, ...sources: ReturnType<typeof makeSource>[]) {
  const input = figure(metric);
  input.sources = sources;
  input.lineages[0]!.sourceIds = sources.map((s) => s.sourceId);
  return input;
}

const mapList = makeSource({
  sourceId: 'gis_landmarks',
  publisher: 'Sample Survey Office',
  datasetOrPage: 'Landmarks',
  licenceOrTerms: 'not_stated',
  termsWords: '© جميع الحقوق محفوظة 2024 @ CGIS Qatar',
});
const sheet = makeSource({
  sourceId: 'bldg_ovt/part-00301',
  datasetOrPage: 'Overture Buildings, release 2024-02-01.0, part 00301',
  licenceOrTerms: 'ODbL',
});
const nextSheet = {
  ...sheet,
  sourceId: 'bldg_ovt/part-00302',
  datasetOrPage: 'Overture Buildings, release 2024-02-01.0, part 00302',
  licenceOrTerms: 'ODbL-1.0',
};
function landmarks(language: Language, source = mapList, primary?: string) {
  const input = supplied('landmark_name', sheet, nextSheet, source);
  input.facts[0]!.fact.period = 'published';
  return panel(language, input, 'landmarks', primary);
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
// Read each claim at its binding, including the indexed licence counts and
// the prefix applied to each hotel indicator. T4 also reports unknown forms.
function cardMetrics(file: string) {
  const source = ts.createSourceFile(
    file,
    readFileSync(file, 'utf8'),
    ts.ScriptTarget.Latest,
  );
  function names(value: ts.Node): string[] {
    if (ts.isStringLiteralLike(value)) return [value.text];
    if (ts.isElementAccessExpression(value)) {
      const key = value.expression.getText(source);
      const map = source.statements
        .filter(ts.isVariableStatement)
        .flatMap((s) => s.declarationList.declarations)
        .find((d) => d.name.getText(source) === key)?.initializer;
      if (map && ts.isObjectLiteralExpression(map))
        return map.properties.flatMap((p) =>
          names(ts.isPropertyAssignment(p) ? p.initializer : p),
        );
    }
    if (
      ts.isBinaryExpression(value) &&
      value.operatorToken.kind === ts.SyntaxKind.PlusToken &&
      ts.isStringLiteral(value.left) &&
      value.right.getText(source) === 'indicator'
    ) {
      const prefix = value.left.text;
      const type = source.statements
        .filter(ts.isTypeAliasDeclaration)
        .find((d) => d.name.text === 'Indicator')?.type;
      if (type && ts.isUnionTypeNode(type))
        return type.types
          .flatMap((t) => names(ts.isLiteralTypeNode(t) ? t.literal : t))
          .map((key) => prefix + key);
    }
    return expect.fail(
      file + ' unknown metric binding ' + value.getText(source),
    );
  }
  const keys: string[] = [];
  function visit(node: ts.Node) {
    if (
      (ts.isPropertyAssignment(node) ||
        ts.isShorthandPropertyAssignment(node)) &&
      (ts.isIdentifier(node.name) || ts.isStringLiteral(node.name)) &&
      node.name.text === 'metric'
    )
      keys.push(
        ...names(ts.isPropertyAssignment(node) ? node.initializer : node),
      );
    ts.forEachChild(node, visit);
  }
  visit(source);
  expect(keys, file).not.toHaveLength(0);
  return keys;
}

const metrics = [
  ...LAYER_ENTRIES.flatMap((row) => row.metricKeys),
  ...Object.values(contextFamilies).map((row) => row.metric),
  ...FALLBACK_SLOTS.map(([, metric]) => metric),
  ...ranges.map((row) => row.metric),
];

it('keeps both publisher link keys pending Arabic review', () => {
  for (const catalogue of [english, arabic])
    expect(catalogue.strings['credits.newTab']).toBeTruthy();
  expect(arabic.review).toMatchObject({
    'credits.landingPage': 'pending-native-review',
    'credits.newTab': 'pending-native-review',
  });
});

describe.each(['en', 'ar'] as const)('source language %s', (language) => {
  const ar = language === 'ar';
  it('speaks the new tab wording supplied by the catalogue', () => {
    const tab = ar ? 'تنبيه تجريبي' : 'Sample tab notice';
    const lookup = vi
      .spyOn(i18n, 'text')
      .mockImplementation((lang, key) =>
        lang === language && key === 'credits.newTab' ? tab : text(lang, key),
      );
    try {
      const input = figure('parcel_area', {
        ...example,
        publisherPage: 'https://publisher.invalid/guide',
      });
      const panel = drawer(language, input);
      const words = text(language, 'credits.landingPage');
      expect(
        within(panel).queryByRole('link', {
          name: [words, example.datasetOrPage, tab].join(' '),
        }),
      ).not.toBeNull();
    } finally {
      lookup.mockRestore();
    }
  });

  it('T7 opens the named dataset in a new tab without a referrer', () => {
    const page = 'https://publisher.invalid/guide';
    const input = figure('parcel_area', { ...example, publisherPage: page });
    const panel = drawer(language, input);
    const row = panel.querySelector('[data-part="source"]')!;
    expect(row.querySelectorAll('a')).toHaveLength(1);
    const words = ar
      ? 'صفحة الناشر لهذه البيانات'
      : 'Publisher’s page for this data';
    const tab = ar ? 'تُفتح في علامة تبويب جديدة' : 'Opens in a new tab';
    const link = within(row as HTMLElement).getByRole('link');
    expect(link.querySelector('span:not(.visually-hidden)')?.textContent).toBe(
      words,
    );
    expect(link.querySelector('.visually-hidden')?.textContent).toBe(tab);
    expect(
      within(row as HTMLElement).getByRole('link', {
        name: [words, 'Sample page of counts', tab].join(' '),
      }),
    ).toBe(link);
    expect(link.textContent).toContain(words);
    expect(link.previousElementSibling?.textContent).toContain(
      example.datasetOrPage,
    );
    expect(link.getAttribute('href')).toBe(page);
    expect(link.getAttribute('target')).toBe('_blank');
    expect(link.getAttribute('rel')?.split(' ')).toEqual(
      expect.arrayContaining(['noopener', 'noreferrer']),
    );
    expect(link.closest('[dir]')?.getAttribute('dir')).toBe(
      language === 'ar' ? 'rtl' : 'ltr',
    );
    expect(row.textContent).not.toContain(page);
    link.focus();
    expect(document.activeElement).toBe(link);
  });

  it('T7 leaves no gap for a null page', () => {
    const panel = drawer(
      language,
      figure('parcel_area', { ...example, publisherPage: null }),
    );
    const row = panel.querySelector('[data-part="source"]')!;
    expect(row.querySelector('a, [data-missing]')).toBeNull();
    const ordinary = drawer(language, figure('parcel_area'));
    expect(row.innerHTML).toEqual(
      ordinary.querySelector('[data-part="source"]')!.innerHTML,
    );
  });

  it('T8 keeps equal credits on different pages separate', () => {
    const pages = [
      'https://publisher.invalid/a',
      'https://publisher.invalid/b',
    ];
    const input = figure('parcel_area');
    input.sources = [...pages, pages[0]!].map((publisherPage, index) => ({
      ...example,
      sourceId: 'invented/' + index,
      publisherPage,
    }));
    input.lineages[0]!.sourceIds = input.sources.map((row) => row.sourceId);
    const panel = drawer(language, input);
    expect(panel.querySelectorAll('[data-part="source"]')).toHaveLength(2);
    expect(
      [...panel.querySelectorAll('[data-part="source"] a')].map((a) =>
        a.getAttribute('href'),
      ),
    ).toEqual(pages);
  });

  it('N1 mirrors the browser contracts for layer and brief panels', () => {
    for (const input of [completeInput(), originInput(true, false)]) {
      const root = drawer(language, input);
      for (const part of ['label', 'source', 'coverage', 'caveat'])
        expect(
          root.querySelector(`[data-part="${part}"]`)?.textContent,
        ).toMatch(/\S/);
      expect(
        root.querySelector('[data-part="method"]')?.getAttribute('data-method'),
      ).toMatch(/\S/);
      expect(root.querySelector('[data-part="reliability"]')).toBeNull();
    }
    const source = makeSource({
      sourceId: 'src_places',
      retrievalDate: '2026-01-02',
      termsReadOn: '2026-04-05',
    });
    for (const [key, metric, table] of [
      ['public_places', 'place_listing', 'pub_place'],
      ['fdi_projects', 'fdi_capex', 'fdi_projects'],
    ] as const) {
      const id = factId(0);
      const registry = layerRegistry([
        { id, metric, table, sources: [source] },
      ]);
      const resolved = registry.resolve(id);
      if (resolved.status !== 'ready') throw Error(resolved.status);
      const { lineage } = resolved;
      expect(lineage.tableName).toBe(table);
      expect(lineage.method).toMatch(/\S/);
      expect(lineage.methodVersion).toMatch(/\S/);
      const { container } = render(
        <SourceChainDrawer
          language={language}
          factId={id}
          registry={registry}
          layer={key}
          onClose={vi.fn()}
        />,
      );
      expect(container.querySelector('[data-part="table"]')).toBeNull();
      const method = container.querySelector('[data-part="method"]')!;
      expect(method.getAttribute('data-method')).toBe(lineage.method);
      expect(method.querySelector('[data-fact-chip="reference"]')).toBeNull();
      for (const code of [table, lineage.method, lineage.methodVersion])
        expect(visitor(container)).not.toContain(code);
      const rows = container.querySelectorAll('[data-part="source"]');
      expect(rows).toHaveLength(1);
      const dates = rows[0]!.querySelectorAll('[data-kind="calendar_date"]');
      expect(dates).toHaveLength(2);
      for (const [key, value] of [
        ['drawer.retrieved', source.retrievalDate],
        ['drawer.termsReadOn', source.termsReadOn],
      ] as const) {
        const expected = formatFactValue(value, 'calendar_date', language);
        if (!expected.ok) throw Error(value);
        const date = [...dates].find(
          (chip) =>
            chip.closest('.chain-pair')?.querySelector('.chain-label')
              ?.textContent === text(language, key),
        );
        expect(date?.getAttribute('data-record')).toBe(source.sourceId);
        expect(date?.textContent).toBe(expected.text);
      }
      expect(numeralsOutsideChips(container)).toEqual([]);
    }
  });

  it('N2 shows the small-count warning for a low count', () => {
    const input = completeInput();
    input.facts[0]!.fact.reliability = 'low_count';
    const root = drawer(language, input);
    expect(root.querySelector('[data-part="reliability"]')?.textContent).toBe(
      ar ? 'عدد صغير' : 'Small count',
    );
  });

  it('N3 combines parts and licence aliases, with the release intact', () => {
    const root = landmarks(language);
    expect(root.querySelectorAll('[data-part="source"]')).toHaveLength(2);
    expect(visitor(root)).toContain('Overture Buildings, release 2024-02-01.0');
    expect(visitor(root)).not.toMatch(/part 0030|ODbL-1\.0|not_stated/);
    expect(visitor(root)).toContain('Open Database License 1.0');
    expect(visitor(root)).toContain('© OpenStreetMap contributors.');
    expect(
      root.textContent?.split(text(language, 'drawer.noEndorsement')),
    ).toHaveLength(2);
    const parent = {
      ...sheet,
      sourceId: 'bldg_ovt',
      datasetOrPage:
        'Overture Buildings, release 2024-02-01.0 (national building inventory and gazetteer)',
    };
    const both = panel(
      language,
      supplied('landmark_name', parent, nextSheet),
      'landmarks',
    );
    expect(both.querySelectorAll('[data-part="source"]')).toHaveLength(1);
  });

  it('N4 keeps different datasets and terms of one publisher separate', () => {
    const other = makeSource({
      sourceId: 'src_other',
      datasetOrPage: 'Sample annex',
      termsWords: 'Do not copy.',
    });
    for (const change of [
      other,
      { ...sheet, sourceId: other.sourceId, termsWords: other.termsWords },
      { ...sheet, sourceId: other.sourceId, licenceOrTerms: 'CC-BY-4.0' },
      {
        ...sheet,
        sourceId: other.sourceId,
        datasetOrPage: other.datasetOrPage,
      },
      { ...nextSheet, termsWords: other.termsWords },
      { ...nextSheet, termsReadOn: '2024-02-02' },
      { ...nextSheet, retrievalDate: '2024-03-15' },
      { ...nextSheet, licenceOrTerms: 'CC-BY-4.0' },
      { ...nextSheet, licenceBasis: 'owner_decision' as const },
      { ...nextSheet, datasetOrPage: sheet.datasetOrPage + ' extra' },
      { ...nextSheet, datasetOrPage: 'Other ' + sheet.datasetOrPage },
      {
        ...nextSheet,
        datasetOrPage: 'Overture Buildings, release 2024-02-01.0, part 0030',
      },
      {
        ...nextSheet,
        datasetOrPage: nextSheet.datasetOrPage.replace('2024', '2023'),
      },
    ]) {
      const root = panel(
        language,
        supplied('landmark_name', sheet, change),
        'landmarks',
      );
      const rows = root.querySelectorAll('[data-part="source"]');
      expect(rows, change.datasetOrPage).toHaveLength(2);
      expect(rows[1]?.textContent).toContain(change.termsWords);
    }
  });

  it('N5 leads with the named list publisher and the rights it reserves', () => {
    const root = landmarks(language, mapList, mapList.sourceId);
    const summary = root.querySelector('[data-part="publishers"]');
    expect(summary?.textContent ?? '').toContain(mapList.publisher);
    expect(summary!.textContent!.split(sheet.publisher)).toHaveLength(2);
    expect(summary!.textContent!.indexOf(mapList.publisher)).toBeLessThan(
      summary!.textContent!.indexOf(sheet.publisher),
    );
    expect(summary!.textContent).toContain(text(language, 'drawer.noLicence'));
    const rights = ar ? 'جميع الحقوق محفوظة' : 'All rights reserved';
    expect(summary!.textContent).toContain(rights);
    expect(summary!.querySelectorAll('strong')).toHaveLength(1);
    expect(
      summary!.querySelector('strong')?.parentElement?.textContent,
    ).toContain(mapList.publisher);
    const list = root.querySelector('[data-part="why"]')!;
    expect(list.firstElementChild?.textContent).toContain(mapList.termsWords);
    expect(
      summary!.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const unknown = landmarks(language, {
      ...mapList,
      termsWords: 'Other terms.',
    });
    const neutral = unknown.querySelector('[data-part="publishers"]')!;
    expect(neutral.textContent).not.toContain(rights);
    expect(neutral.textContent).toContain(sheet.publisher);
    expect(neutral.textContent).toContain(mapList.publisher);
    expect(
      unknown.querySelector('[data-part="source"]')?.textContent,
    ).toContain(sheet.publisher);
  });

  it('N4 does not combine distinct publication addresses with the same label', () => {
    const root = panel(
      language,
      supplied(
        'landmark_name',
        { ...sheet, datasetOrPage: 'https://example.invalid/one' },
        { ...nextSheet, datasetOrPage: 'https://example.invalid/two' },
      ),
      'landmarks',
    );
    expect(root.querySelectorAll('[data-part="source"]')).toHaveLength(2);
  });

  it('N5 takes the list from the matching feature even when the layer defaults to the first credit', () => {
    const border = makeSource({
      sourceId: 'bnd_hdx',
      publisher: 'Sample boundary office',
      datasetOrPage: 'Boundary atlas',
    });
    const sources = [sheet, nextSheet, border, mapList];
    const payload = basePayload({
      sources: sources
        .map(layerSourceRow)
        .map((row) => ({ ...row, attribution: row.publisher })),
    });
    const first = payload.layers[0]!;
    first.key = 'landmarks';
    first.source_id = sheet.sourceId;
    Object.assign(first.features[0]!, {
      metric_key: 'landmark_name',
      subject: 'gis_feature',
      position: [51.45, 25.25],
      source_id: mapList.sourceId,
    });
    const registry = layerRegistry([
      {
        id: factId(0),
        metric: 'landmark_name',
        table: 'gazetteer',
        unit: 'calendar_date',
        value: '2024-03-14',
        sources,
      },
    ]);
    const { root } = openLayer(language, registry, payload);
    const dialog = root.querySelector('[role="dialog"]')!;
    const names = dialog.querySelectorAll(
      '[data-part="publishers"] [data-record]',
    );
    expect(Array.from(names, (el) => el.textContent)).toEqual([
      mapList.publisher,
      sheet.publisher,
      border.publisher,
    ]);
    expect(dialog.querySelector('[data-part="source"]')?.textContent).toContain(
      mapList.termsWords,
    );
    expect(visitor(dialog)).not.toMatch(
      /gis_landmarks|bldg_ovt|bnd_hdx|not_stated|part 0030/,
    );
    expect(numeralsOutsideChips(dialog)).toEqual([]);
  });

  it('N5 limits the reserved rights line to the exact list and terms', () => {
    for (const source of [
      { ...mapList, sourceId: 'src_another' },
      { ...mapList, licenceOrTerms: 'CC-BY-4.0' },
      { ...mapList, termsWords: mapList.termsWords + ' Other terms.' },
    ]) {
      const summary = landmarks(
        language,
        source,
        source.sourceId,
      ).querySelector('[data-part="publishers"]');
      expect(summary?.textContent ?? '').toContain(source.publisher);
      expect(summary?.textContent).not.toContain(
        text(language, 'drawer.reserved'),
      );
    }
  });

  it('N6 uses the period of the layer and never a placeholder or a sample year', () => {
    for (const [key, metric, period, shown] of [
      ['land_prices', 'guide_price_class', '2026', '2026'],
      [
        'night_lights',
        'radiance_class',
        '2024-03',
        ar ? 'مارس 2024' : 'March 2024',
      ],
      ['construction_pipeline', 'building_permits', '2024-03', '2024-03'],
      ['property_prices', 'district_sale', '2023-Q2', '2023-Q2'],
      ['landmarks', 'landmark_name', 'published', null],
      ['fdi_projects', 'fdi_capex', '2024', null],
      ['zone_electricity_growth', 'electricity_growth_class', 'undated', null],
    ] as const) {
      const input = figure(metric);
      input.facts[0]!.fact.period = period;
      const root = panel(language, input, key);
      const caption = root.querySelector('[data-part="period"]');
      expect(caption?.textContent ?? null, key).toBe(shown);
      expect(visitor(root)).not.toMatch(/undated|sample_method/);
    }
  });

  it('N6 names the matching district and guide use only when supplied', () => {
    const input = figure('guide_price_class');
    input.facts[0]!.fact.geography = {
      kind: 'public',
      public_code: 'district:sample-east',
    };
    const payload = basePayload();
    const guide = payload.layers[0]!;
    guide.key = 'land_prices';
    const row = {
      ...guide.features[0]!,
      metric_key: 'guide_price_class',
      name_segments: [{ kind: 'plain' as const, text: 'Sample East' }],
      name_ar: [{ kind: 'plain' as const, text: 'الحي الشرقي التجريبي' }],
      class_group: 'CommercialPrices',
    };
    guide.features = [
      {
        ...row,
        fact_id: factId(1),
        name_segments: [{ kind: 'plain', text: 'Wrong district' }],
        name_ar: [],
        class_group: 'ResidentialPrices',
      },
      row,
    ];
    const expected = ar ? 'الحي الشرقي التجريبي' : 'Sample East';
    for (const sourceLayers of [payload, null]) {
      const { root, unmount } = openFigure(language, input, sourceLayers);
      const words = visitor(root);
      expect(words.includes(expected)).toBe(!!sourceLayers);
      expect(words.includes(text(language, 'layers.guide.commercial'))).toBe(
        !!sourceLayers,
      );
      expect(words).not.toMatch(
        /sample-east|CommercialPrices|Wrong district|ResidentialPrices/,
      );
      if (sourceLayers)
        expect(words).not.toContain(text(language, 'drawer.district'));
      expect(numeralsOutsideChips(root)).toEqual([]);
      unmount();
    }
    row.fact_id = factId(2);
    const { root } = openFigure(language, input, payload);
    expect(visitor(root)).toContain(text(language, 'drawer.district'));
    expect(visitor(root)).not.toContain(expected);
    expect(visitor(root)).not.toContain(
      text(language, 'layers.guide.commercial'),
    );
  });

  it('C10 credits only electricity for the verified two-year calculation', () => {
    const power = makeSource({
      sourceId: 'util_elec',
      datasetOrPage: 'Sample electricity',
    });
    const water = makeSource({
      sourceId: 'util_water',
      datasetOrPage: 'Sample water',
    });
    const input = supplied('electricity_growth_class', power, water);
    const fact = input.facts[0]!.fact;
    fact.period = '2025';
    input.tables[0]!.tableName = input.lineages[0]!.tableName =
      'pub_zone_utility';
    const root = panel(language, input, 'zone_electricity_growth');
    expect(
      root.querySelector('[data-part="period"]')?.textContent ?? '',
    ).toMatch(/2021.+2025/);
    const single = drawer(language, input);
    expect(single.querySelector('.context-caption')?.textContent).toMatch(
      /2021.+2025/,
    );
    expect(visitor(single)).not.toContain(water.datasetOrPage);
    expect(numeralsOutsideChips(single)).toEqual([]);
    expect(visitor(root)).toContain(power.datasetOrPage);
    expect(visitor(root)).not.toContain(water.datasetOrPage);
    expect(registryFrom(input).resolve(factId(0))).toMatchObject({
      sources: [power, water],
    });
    fact.period = '2023';
    const other = panel(language, input, 'zone_electricity_growth');
    expect(other.querySelector('[data-part="period"]')?.textContent).toBe(
      '2023',
    );
    fact.period = '2025';
    input.facts[0]!.metricKey = 'water_usage';
    expect(
      visitor(panel(language, input, 'zone_electricity_growth')),
    ).toContain(water.datasetOrPage);
    input.facts[0]!.metricKey = 'ranked_ratio';
    expect(
      visitor(panel(language, input, 'zone_electricity_growth')),
    ).not.toContain(water.datasetOrPage);
    input.lineages[0]!.sourceIds = [water.sourceId];
    expect(
      visitor(panel(language, input, 'zone_electricity_growth')),
    ).toContain(water.datasetOrPage);
    input.lineages[0]!.sourceIds = [power.sourceId, water.sourceId];
    input.tables[0]!.tableName = input.lineages[0]!.tableName = 'sample_counts';
    expect(
      visitor(panel(language, input, 'zone_electricity_growth')),
    ).toContain(water.datasetOrPage);
  });

  it('N7 matches the figure and layer titles to their openers', () => {
    const title = ar ? 'المصدر والشروط' : 'Source and terms';
    const { root, opener } = layer(language);
    const button = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        language={language}
        registry={registryFrom(completeInput())}
        onOpen={vi.fn()}
      />,
    ).container.querySelector('button')!;
    for (const container of [root, drawer(language, completeInput())]) {
      const heading = container.querySelector('h2[id="source-chain-title"]')!;
      expect(heading.textContent).toBe(title);
      expect(heading.getAttribute('lang')).toBe(language);
      expect(heading.getAttribute('dir')).toBe(ar ? 'rtl' : 'ltr');
    }
    expect(opener.textContent).toContain(title);
    expect(button.getAttribute('aria-label')).toContain(title);
    expect(text(language, 'layers.fc.method')).toBe(title);
  });

  it('N8 dates an unsuccessful attempt and distinguishes undated terms', () => {
    const source = makeSource({ termsWords: 'terms to be read' });
    const panel = drawer(language, figure('places_in_reach', source));
    const failed = ar
      ? 'تعذّر علينا قراءة شروط الناشر في آخر محاولة، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
      : 'We could not read the publisher’s terms at our last attempt, so we cannot say what reuse they allow.';
    expect(visitor(panel)).toContain(failed);
    const date = panel.querySelector('[data-kind="calendar_date"]')!;
    expect(date.closest('.chain-pair')?.textContent).toContain(
      ar ? 'تاريخ آخر محاولة' : 'Last attempt',
    );
    expect(visitor(panel)).not.toContain(text(language, 'drawer.termsReadOn'));
    const undated = drawer(
      language,
      figure('places_in_reach', { ...source, termsReadOn: 'pending' }),
    );
    expect(visitor(undated)).toContain(
      ar
        ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
        : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.',
    );
    for (const root of [undated, panel]) {
      expect(visitor(root)).not.toContain('terms to be read');
      expect(visitor(root)).not.toContain('pending');
      expect(numeralsOutsideChips(root)).toEqual([]);
    }
  });

  it('C3 C4 keeps a published quarter and omits empty paragraphs', () => {
    const input = figure('district_sale');
    Object.assign(input.facts[0]!.fact, {
      period: '2024-Q3',
      coverage_keys: [],
      caveat_keys: ['calculated'],
    });
    const root = drawer(language, input);
    expect(visitor(root)).toContain('2024-Q3');
    expect(
      root.querySelector('[data-part="coverage"], [data-part="caveat"]'),
    ).toBeNull();
    expect(numeralsOutsideChips(root)).toEqual([]);
    const sales = panel(language, input, 'property_prices');
    expect(visitor(sales)).toContain(ar ? 'كل حي' : 'each district');
  });

  it('C6 C8 shows readable licence names, a separate address and NASA acknowledgement', () => {
    const source = makeSource({
      sourceId: 'ntl_blackmarble/fixture',
      licenceOrTerms: 'CC-BY-4.0',
    });
    const root = drawer(language, figure('radiance_class', source));
    expect(visitor(root)).toContain('Creative Commons Attribution 4.0');
    expect(visitor(root)).toContain(ar ? 'عنوان الترخيص' : 'Licence address');
    expect(visitor(root)).toContain('NASA is acknowledged as the source.');
    expect(visitor(root)).not.toContain(source.licenceOrTerms);
    expect(numeralsOutsideChips(root)).toEqual([]);
  });

  it('C21 distinguishes waiting and no data from verification failure', () => {
    for (const status of ['loading', 'noData'] as const) {
      const input = completeInput();
      input.facts[0]![status] = true;
      const root = drawer(language, input);
      expect(root.querySelector('[data-part="missing"]')?.textContent).toBe(
        text(language, `chip.${status}`),
      );
    }
  });

  it('N4 preserves near matches outside the registered title and family', () => {
    for (const source of [
      { ...sheet, datasetOrPage: 'Other ' + sheet.datasetOrPage },
      { ...sheet, datasetOrPage: sheet.datasetOrPage + ' extra' },
      { ...sheet, sourceId: 'other_bldg_ovt' },
    ]) {
      const root = panel(
        language,
        supplied('landmark_name', source),
        'landmarks',
      );
      expect(visitor(root)).toContain(source.datasetOrPage);
    }
  });

  it('N5 refuses an extra credit field in the summary as in the list', () => {
    const invalidPart = { ...nextSheet, extraCredit: 'INVENTED' };
    const duplicate = panel(
      language,
      supplied('landmark_name', sheet, invalidPart),
      'landmarks',
    );
    expect(
      duplicate.querySelector('[data-missing="credit"]')?.textContent,
    ).toBe(text(language, 'drawer.link.credit'));
    const invalid = { ...mapList, extraCredit: 'INVENTED' };
    const root = landmarks(language, invalid, invalid.sourceId);
    expect(root.querySelector('[data-missing="credit"]')?.textContent).toBe(
      text(language, 'drawer.link.credit'),
    );
    const summary = root.querySelector('[data-part="publishers"]')!;
    expect(summary?.textContent ?? '').toContain(sheet.publisher);
    expect(summary.textContent).not.toContain(mapList.publisher);
    expect(summary.textContent).not.toContain(
      text(language, 'drawer.reserved'),
    );
  });

  it('N6 follows a sale count to its own district and published use', () => {
    const input = figure('district_sale_count');
    const payload = basePayload();
    const sales = payload.layers[0]!;
    sales.key = 'property_prices';
    for (const monthly of [true, false]) {
      Object.assign(sales.features[0]!, {
        fact_id: factId(1),
        deal_count_fact_id: factId(0),
        metric_key: 'district_sale',
        series: monthly ? 'residential_unit_sales' : 'property_sales',
        class_group: monthly ? 'residential_unit' : 'Retail',
        name_segments: [{ kind: 'plain', text: 'Sample South' }],
      });
      const { root, unmount } = openFigure(language, input, payload);
      const words = visitor(root);
      expect(words).toContain('Sample South');
      expect(words).toContain(
        monthly ? text(language, 'layers.sales.unit') : 'Retail',
      );
      expect(words).not.toMatch(
        /residential_unit|property_sales|district_sale/,
      );
      expect(numeralsOutsideChips(root)).toEqual([]);
      unmount();
    }
  });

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
    const all = new Set([
      ...metrics,
      ...cardMetrics('src/api/market-reads.ts'),
      ...cardMetrics('src/api/sheets.ts'),
    ]);
    for (const metric of all) {
      const panel = drawer(language, figure(metric));
      expect
        .soft(
          panel.querySelector('[data-part="method-words"]')?.textContent,
          metric,
        )
        .toBeTruthy();
    }
  });
  it.each([
    [
      'issued_count',
      ['source gives', 'licences issued'],
      ['ينشر المصدر', 'الرخص الصادرة'],
    ],
    [
      'issued_total',
      ['add up', 'both issued and cancelled'],
      ['نجمع', 'الصادرة وعدد الرخص الملغاة معًا'],
    ],
    [
      'cancelled_count',
      ['source gives', 'licences cancelled'],
      ['ينشر المصدر', 'الرخص الملغاة'],
    ],
    [
      'cancelled_total',
      [
        'add cancellations',
        'also report licences issued',
        'only cancellations for this activity',
      ],
      [
        'نجمع',
        'الصادرة والملغاة معًا',
        'لم ينشر المصدر لهذا النشاط إلا أعداد الرخص الملغاة',
      ],
    ],
    [
      'cancelled_without_bulk',
      [
        'recalculate the cancellation total',
        'without months',
        'unusually high across Qatar',
      ],
      [
        'نعيد حساب مجموع الإلغاءات',
        'استبعاد الأشهر',
        'على مستوى قطر',
        'غير معتاد',
      ],
    ],
    [
      'residents_count',
      [
        'each municipality’s count as published',
        'for Qatar we add those counts',
        'overall or by age group',
      ],
      [
        'عدد سكان كل بلدية كما نُشر',
        'على مستوى قطر نجمع هذه الأعداد',
        'لكل الأعمار أو لفئة عمرية محددة',
      ],
    ],
    [
      'residents_share',
      ['divide', 'all ages in the same table'],
      ['نقسم', 'كل الأعمار في الجدول نفسه'],
    ],
    [
      'pay_monthly_mean',
      ['total monthly pay', 'number of paid workers', 'individual’s pay'],
      ['مجموع الأجور الشهرية', 'عدد العاملين بأجر', 'أجر الفرد'],
    ],
    [
      'pay_paid_workers',
      ['add the published counts', 'paid workers included'],
      ['نجمع الأعداد المنشورة', 'للعاملين بأجر'],
    ],
    [
      'transit_users',
      ['monthly count', 'across Qatar', 'add'],
      ['العدد الشهري', 'قطر', 'نجمع'],
    ],
    [
      'transit_users_year',
      ['monthly counts', 'calendar year'],
      ['الأعداد الشهرية', 'السنة الميلادية'],
    ],
    [
      'transit_users_change',
      [
        'relative change',
        'same month',
        'previous year',
        'earlier count as the base',
      ],
      ['التغير المئوي', 'الشهر نفسه', 'السنة السابقة'],
    ],
    [
      'size_establishments',
      ['sites', 'size group'],
      ['مواقع العمل', 'فئة حجم'],
    ],
    ['size_employees', ['employees', 'size group'], ['الموظفين', 'فئة حجم']],
    [
      'size_establishments_share',
      ['divide', 'all establishments', 'same activity'],
      ['نقسم', 'المنشآت', 'النشاط نفسه'],
    ],
    [
      'size_employees_share',
      ['divide', 'all employees', 'same activity'],
      ['نقسم', 'الموظفين', 'النشاط نفسه'],
    ],
    [
      'size_employees_per_establishment',
      ['divide', 'employees', 'establishments'],
      ['نقسم', 'الموظفين', 'المنشآت'],
    ],
  ] as const)('explains %s in its source panel', (metric, enWords, arWords) => {
    const method = drawer(language, figure(metric)).querySelector(
      '[data-part="method-words"]',
    )?.textContent;
    for (const word of ar ? arWords : enWords)
      expect(method ?? '', metric).toContain(word);
    expect(method).not.toContain(
      text(language, 'pick.method.published_figure'),
    );
  });
  it.each([
    [
      'venue_visits',
      'patient_visits',
      ['patient visits', 'health centre', 'year'],
      ['زيارات المرضى', 'مركز صحي', 'السنة'],
    ],
    [
      'venue_visits',
      'visitors',
      ['visitors', 'museum', 'twelve', 'month'],
      ['الزوار', 'المتحف', 'اثني عشر', 'شهر'],
    ],
    [
      'venue_visits_change',
      'patient_visits',
      ['relative change', 'year before', 'patient visits'],
      ['التغير المئوي', 'السنة السابقة', 'زيارات المرضى'],
    ],
    [
      'venue_visits_change',
      'visitors',
      ['relative change', 'year before', 'visitors'],
      ['التغير المئوي', 'السنة السابقة', 'الزوار'],
    ],
  ] as const)(
    'T9 explains %s for %s in its source panel',
    (metric, indicator, enWords, arWords) => {
      const method = drawer(
        language,
        figure(metric, example, indicator),
      ).querySelector('[data-part="method-words"]')?.textContent;
      for (const word of ar ? arWords : enWords)
        expect(method ?? '', metric + indicator).toContain(word);
      expect(method).not.toContain(
        text(language, 'pick.method.published_figure'),
      );
    },
  );
  it('distinguishes one municipality from Qatar for residents', () => {
    const input = figure('residents_count');
    const fact = input.facts[0]!.fact;
    fact.geography = { kind: 'public', public_code: 'municipality:sample' };
    fact.period = '2024';
    fact.caveat_keys = ['whole_municipality'];
    const { root } = openFigure(language, input, null);
    const method = root.querySelector('[data-part="method-words"]');
    expect(method?.textContent).toContain(
      ar ? 'عدد سكان كل بلدية كما نُشر' : 'municipality’s count as published',
    );
    expect(method?.textContent).toContain(
      ar ? 'على مستوى قطر نجمع هذه الأعداد' : 'for Qatar we add those counts',
    );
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
