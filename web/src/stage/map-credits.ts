/**
 * PUB-110 map credits: the building-height credits of 3D-GloBFP and WSF 3D
 * while a fallback height from them is drawn, and the GIS centre's source line
 * while an imagery-history view is on. Wording is document 04's attribution
 * table; every numeral is a reference chip segment, never plain text.
 */
import { formatFactValue } from '../facts/formatters';
import { text, type Language } from '../i18n';
import { digitInPlain, segmentsBlank } from './layers/checks';
import type { TextSegment } from './layers/payload';
import type { SourceMetadata } from '../facts/types';

export type HeightSource =
  'recorded' | 'floor_count' | 'bldg_3dglobfp' | 'bldg_wsf3d';
export type FallbackHeightSource = 'bldg_3dglobfp' | 'bldg_wsf3d';

/** Reviewed WSF edition metadata from the fixed heights read. */
export interface HeightCredit {
  source: 'wsf3d';
  edition_year: string;
  landing_page: string;
}

export interface HeightCreditInput {
  retrievalDate: string;
  recordId: string;
  /** WSF 3D only: the year the publisher released the edition. */
  editionYear?: string;
  /** WSF 3D only: the recorded landing page (document 04, `bldg_wsf3d`). */
  landingPage?: string;
}
export type HeightCreditInputs = Partial<
  Record<FallbackHeightSource, HeightCreditInput>
>;

export type HeightCreditReason =
  | 'globfp_credit_absent'
  | 'wsf3d_credit_absent'
  | 'height_retrieval_date_invalid'
  | 'wsf3d_edition_year_invalid'
  | 'wsf3d_landing_page_invalid';

type HeightPart = TextSegment | [TextSegment, TextSegment];

export interface HeightCreditLine {
  sourceId: FallbackHeightSource;
  parts: HeightPart[];
  segments: TextSegment[];
  /** The landing page the credit must link to, where document 04 asks one. */
  link?: string;
}
export type HeightCredits =
  | { kind: 'credits'; lines: HeightCreditLine[] }
  | { kind: 'refused'; reason: HeightCreditReason };

/** The release's recorded `gis_*` attribution (document 04 wording, filled). */
export interface GisSourceLineInput {
  attribution: readonly TextSegment[];
  retrievalDate: string;
  recordId: string;
}
export type GisSourceLine =
  | { kind: 'line'; segments: TextSegment[] }
  | {
      kind: 'refused';
      reason:
        | 'gis_source_line_absent'
        | 'gis_retrieval_date_invalid'
        | 'gis_numeral_outside_chip'
        | 'gis_reference_invalid';
    };
const FALLBACKS: readonly FallbackHeightSource[] = [
  'bldg_3dglobfp',
  'bldg_wsf3d',
];
/** Name and licence tokens of document 04 that hold numerals. */
const GLOBFP_NAME = '3D-GloBFP';
const GLOBFP_YEAR = '2024';
const WSF_NAME = 'WSF 3D';
const LICENCE_VERSION = '4.0';

/** True only where the Fact chip's own calendar validation accepts the value. */
export function calendarAccepted(
  value: string,
  unit: 'calendar_date' | 'calendar_year',
): boolean {
  return formatFactValue(value, unit, 'en', 'reference').ok;
}

/** A recorded landing page: an absolute HTTPS address only. */
export function landingPageAccepted(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^[a-z]+:\/\/[^/\s\\][^\s\\]*$/iu.test(value) &&
    URL.canParse(value) &&
    new URL(value).protocol === 'https:' &&
    new URL(value).port !== '0'
  );
}

function plain(value: string): TextSegment {
  return { kind: 'plain', text: value };
}

function token(value: string, recordId: string): TextSegment {
  return {
    kind: 'reference',
    referenceKind: 'published_text',
    value,
    recordId,
  };
}

function date(value: string, recordId: string): TextSegment {
  return { kind: 'reference', referenceKind: 'calendar_date', value, recordId };
}

// Keep the translated prefix and its punctuation in the page direction.
// Only the trailing Latin label and its reference form a left-to-right pair.
function labelled(label: string, value: TextSegment): HeightPart[] {
  const start = label.search(/\p{Script=Latin}[\p{Script=Latin}. ]*$/u);
  return [plain(label.slice(0, start)), [plain(label.slice(start)), value]];
}

function heightLine(...parts: HeightPart[]) {
  return { parts, segments: parts.flat() };
}

function globfpLine(language: Language, input: HeightCreditInput) {
  const id = input.recordId;
  return heightLine(
    plain(text(language, 'credits.heights.lead')),
    token(GLOBFP_NAME, id),
    ...labelled(
      text(language, 'credits.globfp.author'),
      token(GLOBFP_YEAR, id),
    ),
    ...labelled(text(language, 'credits.licence'), token(LICENCE_VERSION, id)),
    plain(text(language, 'credits.retrieved')),
    date(input.retrievalDate, id),
    plain(text(language, 'credits.heights.estimates')),
  );
}

function wsfLine(language: Language, input: HeightCreditInput, year: string) {
  const id = input.recordId;
  return heightLine(
    plain(text(language, 'credits.heights.lead')),
    token(WSF_NAME, id),
    ...labelled(
      text(language, 'credits.wsf3d.publisher'),
      token(LICENCE_VERSION, id),
    ),
    plain(text(language, 'credits.retrieved')),
    date(input.retrievalDate, id),
    plain(text(language, 'credits.heights.estimates')),
    plain(text(language, 'credits.wsf3d.copyright')),
    {
      kind: 'reference',
      referenceKind: 'calendar_year',
      value: year,
      recordId: id,
    },
  );
}

/** The credits owed by the drawn height sources, or the reason none may draw. */
export function heightCredits(
  language: Language,
  drawn: readonly HeightSource[],
  inputs: HeightCreditInputs,
): HeightCredits {
  const lines: HeightCreditLine[] = [];
  for (const sourceId of FALLBACKS.filter((id) => drawn.includes(id))) {
    const input = inputs[sourceId];
    if (!input) {
      return {
        kind: 'refused',
        reason:
          sourceId === 'bldg_3dglobfp'
            ? 'globfp_credit_absent'
            : 'wsf3d_credit_absent',
      };
    }
    if (!calendarAccepted(input.retrievalDate, 'calendar_date')) {
      return { kind: 'refused', reason: 'height_retrieval_date_invalid' };
    }
    if (sourceId === 'bldg_3dglobfp') {
      lines.push({ sourceId, ...globfpLine(language, input) });
      continue;
    }
    const year = input.editionYear ?? '';
    if (!calendarAccepted(year, 'calendar_year')) {
      return { kind: 'refused', reason: 'wsf3d_edition_year_invalid' };
    }
    if (!landingPageAccepted(input.landingPage)) {
      return { kind: 'refused', reason: 'wsf3d_landing_page_invalid' };
    }
    lines.push({
      sourceId,
      ...wsfLine(language, input, year),
      link: input.landingPage,
    });
  }
  return { kind: 'credits', lines };
}

/** The GIS centre's source line: its recorded attribution and retrieval date. */
export function gisSourceLine(input: GisSourceLineInput): GisSourceLine {
  if (segmentsBlank(input.attribution)) {
    return { kind: 'refused', reason: 'gis_source_line_absent' };
  }
  if (!calendarAccepted(input.retrievalDate, 'calendar_date')) {
    return { kind: 'refused', reason: 'gis_retrieval_date_invalid' };
  }
  if (digitInPlain(input.attribution)) {
    return { kind: 'refused', reason: 'gis_numeral_outside_chip' };
  }
  const chipFails = (segment: TextSegment) =>
    segment.kind === 'reference' &&
    !formatFactValue(segment.value, segment.referenceKind, 'en', 'reference')
      .ok;
  if (input.attribution.some(chipFails)) {
    return { kind: 'refused', reason: 'gis_reference_invalid' };
  }
  return {
    kind: 'line',
    segments: [...input.attribution, date(input.retrievalDate, input.recordId)],
  };
}

/**
 * The credit inputs of the fallback heights from the read's own source rows:
 * each fallback's rows share one retrieval date, or its date is refused.
 * WSF has a single registry key or a named part. Only it takes the edition.
 */
export function heightCreditInputs(
  sources: readonly SourceMetadata[],
  credits: readonly HeightCredit[] = [],
): HeightCreditInputs {
  const inputs: HeightCreditInputs = {};
  for (const sourceId of FALLBACKS) {
    const dates = new Set(
      sources
        .filter(
          (row) =>
            row.sourceId.startsWith(sourceId + '/') ||
            (sourceId === 'bldg_wsf3d' && row.sourceId === sourceId),
        )
        .map((row) => row.retrievalDate),
    );
    const [only, ...others] = [...dates];
    if (only === undefined) continue;
    const input: HeightCreditInput = {
      retrievalDate: others.length === 0 ? only : '',
      recordId: sourceId,
    };
    if (sourceId === 'bldg_wsf3d' && credits[0]) {
      input.editionYear = credits[0].edition_year;
      input.landingPage = credits[0].landing_page;
    }
    inputs[sourceId] = input;
  }
  return inputs;
}

/** The fallback height sources the drawn buildings take their heights from. */
export function drawnHeightSources(
  rows: readonly { height_source: string }[],
): HeightSource[] {
  const drawn = new Set(rows.map((row) => row.height_source));
  return FALLBACKS.filter((id) => drawn.has(id.slice('bldg_'.length)));
}

/**
 * The rows that may draw: a row whose fallback height has no valid credit is
 * not drawn (PUB-110), and the other rows draw unchanged. Credit validity does
 * not depend on the language; English only selects the wording checked.
 */
export function creditedBuildings<T extends { height_source: string }>(
  rows: readonly T[],
  inputs: HeightCreditInputs,
): T[] {
  const refused = new Set(
    FALLBACKS.filter(
      (id) => heightCredits('en', [id], inputs).kind === 'refused',
    ).map((id) => id.slice('bldg_'.length)),
  );
  return rows.filter((row) => !refused.has(row.height_source));
}

/**
 * The recorded notices of document 04's ODbL row for `bldg_ovt`, by the
 * record-level dataset name the building inventory counts (decision 0077).
 * `null`: the dataset is credited by the theme lines alone. Every notice is
 * the publisher's own text and renders as one reference chip.
 */
const FOOTPRINT_NOTICES: Readonly<Record<string, string | null>> = {
  OpenStreetMap: null,
  unconfirmed: null,
  'Microsoft ML Buildings':
    'Global ML Building Footprints. Licensed by Microsoft under the Open Database License.',
  'Google Open Buildings': 'Google Open Buildings. Available under CC BY 4.0.',
  'USGS Lidar': 'USGS 3D Elevation Program Digital Elevation Program.',
  'Instituto Geográfico Nacional (España)':
    'Work derived from BTN 2024 ign.es. Available under CC BY 4.0',
};
const OVERTURE_CREDIT = 'Overture Maps Foundation, overturemaps.org.';
const THEME_LICENCE = 'License for theme: ODbL';
const OSM_CREDIT =
  '© OpenStreetMap contributors. Available under the Open Database License.';
const FOOTPRINT_RECORD = 'bldg_ovt';

export interface FootprintCreditLine {
  id: string;
  segments: TextSegment[];
}
export type FootprintCredits =
  | { kind: 'credits'; lines: FootprintCreditLine[] }
  | { kind: 'refused'; reason: 'footprint_contributor_unlisted' };

function footprintLine(
  language: Language,
  id: string,
  notice: string,
): FootprintCreditLine {
  return {
    id,
    segments: [
      plain(text(language, 'credits.footprints.lead')),
      token(notice, FOOTPRINT_RECORD),
    ],
  };
}

/**
 * Overture, ODbL and the recorded contributor notices while canonical
 * footprints draw (PUB-110). A dataset without a recorded notice refuses
 * the whole credit, and then no footprint may draw.
 */
export function footprintCredits(
  language: Language,
  datasets: readonly string[],
): FootprintCredits {
  if (
    datasets.length === 0 ||
    datasets.some((name) => !Object.hasOwn(FOOTPRINT_NOTICES, name))
  )
    return { kind: 'refused', reason: 'footprint_contributor_unlisted' };
  const lines = [
    footprintLine(language, 'footprints-ovt', OVERTURE_CREDIT),
    footprintLine(language, 'footprints-licence', THEME_LICENCE),
    // The OpenStreetMap copyright link is owed: the read records no address
    // for it, and the page names no third-party host of its own.
    footprintLine(language, 'footprints-osm', OSM_CREDIT),
  ];
  for (const name of [...datasets].sort()) {
    const notice = FOOTPRINT_NOTICES[name];
    if (notice)
      lines.push(footprintLine(language, 'footprint:' + name, notice));
  }
  return { kind: 'credits', lines };
}
