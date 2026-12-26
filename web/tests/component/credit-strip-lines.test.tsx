// @vitest-environment jsdom
// S3-T10: the credit strip of the map draws every credit it owes as one
// paragraph of running text, in the order the credits are owed, with no
// credit behind a press, in a closed part or cut short (FE-139, PUB-110).
// The sets here are the longest the building credits can give: every dataset
// with a notice of its own, and both fallback heights. The owed words come
// from the credit functions themselves, so a new wording moves both sides,
// and a line that is not drawn, or is drawn otherwise, moves one. jsdom lays
// nothing out: a browser must still measure the height of the strip and that
// each line is in view (web/tests/audit/building-credits.mjs).
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { formatFactValue } from '../../src/facts/formatters';
import { text, type Language } from '../../src/i18n';
import { BuildingsLegend } from '../../src/stage/BuildingsLegend';
import { readBuildingHeights } from '../../src/stage/buildings3d';
import { FootprintCredits, HeightCredits } from '../../src/stage/HeightCredits';
import type { TextSegment } from '../../src/stage/layers/payload';
import {
  footprintCredits,
  heightCreditInputs,
  heightCredits,
  type HeightCreditInputs,
} from '../../src/stage/map-credits';
import { MapCredits } from '../../src/stage/Stage';
import { heightsBody } from '../fixtures/building-heights';
import { numeralsOutsideChips } from '../fixtures/numerals';

afterEach(cleanup);

const LANGUAGES = ['en', 'ar'] as const;

/**
 * Every dataset name the footprint credits know: the dataset names of the
 * public attribution table of document 04, not in their sorted order. Two
 * have no notice of their own; each of the other four adds one line.
 */
const DATASETS = [
  'USGS Lidar',
  'OpenStreetMap',
  'Microsoft ML Buildings',
  'unconfirmed',
  'Instituto Geográfico Nacional (España)',
  'Google Open Buildings',
];

/** The footprint lines of that set, in the order they are owed. */
const FOOTPRINT_LINES = [
  'footprints-ovt',
  'footprints-licence',
  'footprints-osm',
  'footprint:Google Open Buildings',
  'footprint:Instituto Geográfico Nacional (España)',
  'footprint:Microsoft ML Buildings',
  'footprint:USGS Lidar',
];

/** Invented credit inputs that let both fallback heights show their credit. */
const BOTH_HEIGHTS: HeightCreditInputs = {
  bldg_3dglobfp: { retrievalDate: '2026-11-15', recordId: 'SYN-rec-globfp' },
  bldg_wsf3d: {
    retrievalDate: '2026-11-15',
    recordId: 'SYN-rec-wsf3d',
    editionYear: '2023',
    landingPage: 'https://wsf3d-landing.invalid/',
  },
};

interface Line {
  name: string;
  words: string;
  records: (string | null)[];
  link: string | null;
}

/** One child of the strip: its name, its words, its record ids and its link. */
function shown(line: Element): Line {
  const refused =
    line.getAttribute('data-height-credit-refused') ??
    line.getAttribute('data-footprint-credit-refused');
  return {
    name:
      line.getAttribute('data-credit') ??
      (refused ? `refused:${refused}` : 'basemap'),
    words: line.textContent ?? '',
    records: [...line.querySelectorAll('[data-fact-chip="reference"]')].map(
      (chip) => chip.getAttribute('data-record'),
    ),
    link: line.querySelector('a')?.getAttribute('href') ?? null,
  };
}

/** What one credit owes: its words, a numeral as its own chip writes it. */
function owed(
  language: Language,
  name: string,
  segments: readonly TextSegment[],
  link?: string,
): Line {
  const words = segments
    .map((segment) => {
      if (segment.kind === 'plain') return segment.text;
      const written = formatFactValue(
        segment.value,
        segment.referenceKind,
        language,
        'reference',
      );
      if (!written.ok) throw new Error(`fixture: ${name} holds a bad value`);
      return written.text;
    })
    .join('');
  return {
    name,
    words: link ? `${words} ${text(language, 'credits.landingPage')}` : words,
    records: segments.flatMap((segment) =>
      segment.kind === 'reference' ? [segment.recordId] : [],
    ),
    link: link ?? null,
  };
}

/** The footprint credits owed for the whole dataset list. */
function owedFootprints(language: Language): Line[] {
  const credits = footprintCredits(language, DATASETS);
  if (credits.kind !== 'credits') throw new Error('fixture: footprints');
  return credits.lines.map((line) => owed(language, line.id, line.segments));
}

/** The height credits owed by the drawn fallback sources. */
function owedHeights(
  language: Language,
  drawn: readonly ('bldg_3dglobfp' | 'bldg_wsf3d')[],
  inputs: HeightCreditInputs,
): Line[] {
  const credits = heightCredits(language, drawn, inputs);
  expect(credits.kind).toBe('credits');
  if (credits.kind !== 'credits') throw new Error('fixture: heights');
  return credits.lines.map((line) =>
    owed(language, line.sourceId, line.segments, line.link),
  );
}

/** Every line is a paragraph in the open: nothing closed, held or pressed. */
function expectInTheOpen(root: Element, lines: readonly Element[]) {
  for (const line of lines) {
    expect(line.localName, line.outerHTML).toBe('p');
    expect(
      line.closest('details, [hidden], [inert], [aria-hidden="true"]'),
      line.outerHTML,
    ).toBeNull();
    expect((line.textContent ?? '').trim(), line.outerHTML).not.toBe('');
  }
  expect(root.querySelector('details, summary, button, [hidden]')).toBeNull();
  expect(numeralsOutsideChips(root)).toEqual([]);
}

for (const language of LANGUAGES) {
  const explanation =
    language === 'en'
      ? 'The year in this credit is the year in which the publisher released this edition. The publisher names no year of production.'
      : 'السنة المذكورة في بيان المصدر هي سنة إصدار الناشر لهذه النسخة. ولا يذكر الناشر سنة الإنتاج.';

  it(`credits the edition year in a reference chip with its link (${language})`, () => {
    const { container } = render(
      <HeightCredits
        language={language}
        drawn={['bldg_wsf3d']}
        inputs={BOTH_HEIGHTS}
      />,
    );
    const line = container.querySelector('[data-credit="bldg_wsf3d"]');
    expect(line).not.toBeNull();
    expect(line?.textContent).toContain(
      language === 'en'
        ? 'Copyright DLR, edition released in 2023'
        : 'حقوق النشر DLR، صدرت هذه النسخة سنة 2023',
    );
    expect(
      line?.querySelector(
        '[data-fact-chip="reference"][data-kind="calendar_year"][data-record="SYN-rec-wsf3d"]',
      )?.textContent,
    ).toBe('2023');
    expect(line?.querySelector('a')?.getAttribute('href')).toBe(
      'https://wsf3d-landing.invalid/',
    );
    expect(numeralsOutsideChips(container)).toEqual([]);
  });

  it.each(['complete', 'older'])(
    `limits the edition note to credited WSF evidence (${language}, %s)`,
    (state) => {
      const body = heightsBody();
      if (state === 'older') body.height_credits = [];
      const result = readBuildingHeights(body);
      expect(result.ok).toBe(true);
      if (!result.ok) return;
      const { read } = result;
      const { container } = render(
        <>
          <MapCredits language={language} heights={read} />
          <BuildingsLegend
            language={language}
            heights={read}
            selection={{ casting: [], limited: false }}
            picked={read.buildings.find((row) => row.height_source === 'wsf3d')}
            onOpenChain={() => undefined}
          />
        </>,
      );
      const refused = container.querySelector('[data-height-credit-refused]');
      if (state === 'older') {
        expect(refused?.getAttribute('data-height-credit-refused')).toBe(
          'wsf3d_edition_year_invalid',
        );
        expect(refused?.textContent).toBe(
          text(language, 'credits.heights.refused'),
        );
        expect(
          container.querySelector('[data-credit="bldg_wsf3d"]'),
        ).toBeNull();
      } else {
        expect(refused).toBeNull();
        expect(
          container
            .querySelector('[data-credit="bldg_wsf3d"] a')
            ?.getAttribute('href'),
        ).toBe('https://settlement.invalid/SYN/edition');
      }
      for (const part of ['fallback-panel', 'building-evidence']) {
        const section = container.querySelector(
          `[data-part="${part}"] [data-fallback="wsf3d"]`,
        );
        expect(section).not.toBeNull();
        const notes = [...section!.querySelectorAll('p')].map(
          (p) => p.textContent,
        );
        expect(notes).toEqual(state === 'complete' ? [explanation] : []);
      }
      for (const other of ['3dglobfp', 'floor_count']) {
        expect(
          container.querySelector(`[data-fallback="${other}"]`)?.textContent,
        ).not.toContain(explanation);
      }
    },
  );

  it(`draws the longest credit set the page can mount, every line in the open and in its order (${language})`, () => {
    const body = heightsBody();
    const wsf = body.buildings.find((row) => row.height_source === 'wsf3d')!;
    body.buildings.push({
      ...structuredClone(wsf),
      building_key: 'SYN-B-0007',
      height_source: '3dglobfp',
    });
    body.footprint_datasets = [...DATASETS];
    const heights = readBuildingHeights(body);
    expect(heights.ok).toBe(true);
    if (!heights.ok) return;
    const view = render(
      <MapCredits language={language} heights={heights.read} />,
    );
    const strip = view.container.querySelector('[data-part="attribution"]')!;
    expect(strip.classList.contains('stage-credits')).toBe(true);
    const lines = [...strip.children];
    expect(lines.map(shown)).toEqual([
      {
        name: 'basemap',
        words: text(language, 'stage.attribution'),
        records: [],
        link: null,
      },
      ...owedFootprints(language),
      ...owedHeights(
        language,
        ['bldg_3dglobfp', 'bldg_wsf3d'],
        heightCreditInputs(heights.read.sources, heights.read.height_credits),
      ),
    ]);
    expect(lines.map((line) => shown(line).name)).toEqual([
      'basemap',
      ...FOOTPRINT_LINES,
      'bldg_3dglobfp',
      'bldg_wsf3d',
    ]);
    expectInTheOpen(strip, lines);
  });

  it(`draws the longest credit set the credit functions can give, the last line with its link (${language})`, () => {
    const view = render(
      <div data-part="attribution">
        <FootprintCredits language={language} datasets={DATASETS} />
        <HeightCredits
          language={language}
          drawn={['bldg_3dglobfp', 'bldg_wsf3d']}
          inputs={BOTH_HEIGHTS}
        />
      </div>,
    );
    const strip = view.container.querySelector('[data-part="attribution"]')!;
    const lines = [...strip.children];
    expect(lines.map(shown)).toEqual([
      ...owedFootprints(language),
      ...owedHeights(language, ['bldg_3dglobfp', 'bldg_wsf3d'], BOTH_HEIGHTS),
    ]);
    expect(lines.map((line) => shown(line).name)).toEqual([
      ...FOOTPRINT_LINES,
      'bldg_3dglobfp',
      'bldg_wsf3d',
    ]);
    const last = shown(lines[lines.length - 1]!);
    expect(last.link).toBe('https://wsf3d-landing.invalid/');
    expect(last.records).toContain('SYN-rec-wsf3d');
    expectInTheOpen(strip, lines);
  });
}
