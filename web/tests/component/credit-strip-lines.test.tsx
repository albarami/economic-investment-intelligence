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
    productionYear: '2023',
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
    if (!heights.ok) throw new Error(`fixture: ${heights.reason}`);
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
        ['bldg_3dglobfp'],
        heightCreditInputs(heights.read.sources),
      ),
      // The read holds no year of production, so this credit refuses in place.
      {
        name: 'refused:wsf3d_production_year_invalid',
        words: text(language, 'credits.heights.refused'),
        records: [],
        link: null,
      },
    ]);
    expect(lines.map((line) => shown(line).name)).toEqual([
      'basemap',
      ...FOOTPRINT_LINES,
      'bldg_3dglobfp',
      'refused:wsf3d_production_year_invalid',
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
