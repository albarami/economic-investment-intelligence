/**
 * The closed read of a pressed place (decisions 0218 item 10 and 0238): the
 * zones that hold the point and what the service holds at the spot, in the
 * order that it sent. The browser decides no membership and no order, and it
 * forms no figure; an answer that is not exactly the closed shape is refused.
 * The identifier goes in the POST body alone, never in an address.
 */
import type { Fact, RegistryInput, SourceRow } from '../facts/types';
import { NOT_RANKED_REASONS, type TextSegment } from '../stage/layers/payload';
import { closedRing, type FetchLike } from './areas';
import { closed, loadRegistryInput, sourceRow } from './release';

export const POINT_CONTEXT_PATH = '/api/tools/point_context';

type Row = Record<string, unknown>;
type Ring = readonly (readonly [number, number])[];
/** One part of a zone: its outer ring first, then its holes. */
export type ZonePart = readonly Ring[];
type Name = readonly TextSegment[];

export interface ZoneOutline {
  featureId: string;
  name: Name;
  nameAr?: Name;
  parts: readonly ZonePart[];
  source: SourceRow;
  retrievalDate: string;
}

export interface PointZone {
  state: 'ok' | 'no_zone' | 'no_coverage';
  sharedEdge: boolean;
  outlines: readonly ZoneOutline[];
}

type ZoneReading = { outline: ZoneOutline } & (
  | { fact: Fact; before: number; after: number }
  | { fact: null; reason: (typeof NOT_RANKED_REASONS)[number] }
);

const NOT_RELEASED = 'table_not_released';
const INDEXED = {
  no_coverage: [NOT_RELEASED, 'release_not_mounted', 'row_withheld'],
  preparing: ['index_preparing'],
} as const;
/** Each part with its closed gaps: the state, and the reasons of that state. */
const GAPS = {
  building: {
    none_here: ['no_outline_here'],
    no_coverage: ['outlines_not_released'],
  },
  plot: { none_here: ['no_parcel_here'], ...INDEXED },
  zoning: { none_here: ['no_zoning_here'], ...INDEXED },
  places: {
    none_here: ['no_listed_place_in_reach'],
    no_coverage: [NOT_RELEASED, 'places_snapshot_absent'],
  },
  district: { none_here: ['no_district_here'], no_coverage: [NOT_RELEASED] },
  municipality: {
    none_here: ['no_municipality_here'],
    no_coverage: [NOT_RELEASED],
  },
  nearest: { no_coverage: ['rows_empty'] },
  station: { no_coverage: ['rows_empty'] },
  land_price: {
    none_here: [
      'no_price_outline_here',
      'price_outlines_meet',
      'no_single_price_here',
      'range_published',
    ],
    no_coverage: [NOT_RELEASED, 'row_withheld'],
  },
  sales: { none_here: ['no_recorded_sale_here'], no_coverage: [NOT_RELEASED] },
  census: { none_here: ['no_census_row_here'], no_coverage: [NOT_RELEASED] },
  licences: { none_here: ['no_licence_row_here'], no_coverage: [NOT_RELEASED] },
  permits: { none_here: ['no_permit_row_here'], no_coverage: [NOT_RELEASED] },
  population: {
    none_here: ['no_population_row_here'],
    no_coverage: [NOT_RELEASED],
  },
} as const;
type Part = keyof typeof GAPS;
const GAP_STATES = ['none_here', 'no_coverage', 'preparing'] as const;
export type GapState = (typeof GAP_STATES)[number];
type Reasons<T> = T extends Record<string, readonly (infer R)[]> ? R : never;
export type GapReason = Reasons<(typeof GAPS)[Part]>;
/** Every reason for which a part may say that it holds nothing to show. */
export const GAP_REASONS: readonly GapReason[] = [
  ...new Set(
    Object.values(GAPS).flatMap((states) => Object.values(states).flat()),
  ),
];
export interface Gap {
  state: GapState;
  reason: GapReason;
}

/** One listed place as its directory publishes it: a listing, no tenant. */
export interface Listing {
  key: string;
  table: string;
  kind: Name;
  name: Name;
  nameAr?: Name;
  source: SourceRow;
  distance: Fact | null;
}
interface Held {
  gap: Gap | null;
  sources: readonly SourceRow[];
}
interface Inner {
  gap: Gap | null;
}
interface Named {
  key: string;
  name: Name;
  nameAr?: Name;
}
export interface ZoningWords {
  zoningCode?: string;
  permittedUse?: string;
  heightRule?: string;
  setbackRule?: string;
}
interface PriceLimit {
  end: 'low' | 'high';
  fact: Fact;
  published: Fact | null;
}
export interface PriceRange {
  use: string;
  basis: 'per_ft2' | 'per_m2';
  limits: readonly [PriceLimit, PriceLimit];
}
export interface PriceGround {
  district: Named | null;
  disagree: Named[];
  prices: Inner & {
    ranges?: PriceRange[];
    items: {
      use: string;
      basis: 'per_ft2' | 'per_m2';
      fact: Fact;
      published: Fact | null;
    }[];
    /** A price of this district is held and could not be read. */
    withheld?: boolean;
  };
}
export interface DistrictArea extends Named {
  sales: Inner & { items: { type: string; median: Fact; count: Fact }[] };
  residents: Inner & { geography: 'district' | 'zone' | null; items: Fact[] };
}
export const PERMIT_DOCUMENTS = [
  'building_permit',
  'completion_certificate',
] as const;
export type PermitDocument = (typeof PERMIT_DOCUMENTS)[number];
export interface MunicipalityArea extends Named {
  licences: Inner & { fact: Fact | null };
  permits: Inner & {
    items: { document: PermitDocument; permit: string; fact: Fact }[];
  };
  residents: Inner & { fact: Fact | null };
}
export type Slot = Held &
  (
    | { key: 'building'; listings: Listing[]; more: boolean }
    | {
        key: 'plot';
        items: { area: Fact | null; start: Fact | null; end: Fact | null }[];
        withheld: boolean;
      }
    | {
        key: 'zoning';
        items: { fact: Fact; words: ZoningWords }[];
        withheld: boolean;
      }
    | {
        key: 'places';
        counts: { table: string; fact: Fact }[];
        items: Listing[];
      }
    | { key: 'district'; areas: DistrictArea[]; ground: PriceGround }
    | {
        key: 'nearest' | 'station';
        facts: Fact[];
        /** The published name of each, in the order of the distances. */
        names: (Omit<Named, 'key'> | null)[];
      }
    | { key: 'municipality'; areas: MunicipalityArea[] }
    | { key: 'multiple'; zone: PointZone; items: ZoneReading[] }
  );

export type PointRead =
  | {
      kind: 'held';
      zone: PointZone;
      /** The parts of the card, in the order of the service. */
      slots: Slot[];
      /** The Facts that the card shows, and the metric of each. */
      facts: Fact[];
      metrics: ReadonlyMap<Fact, string>;
    }
  | { kind: 'outside' }
  | { kind: 'no_data' }
  | { kind: 'refused'; reason?: string };

export async function postPointContext(
  areaId: string,
  fetchImpl: FetchLike,
  release?: string,
): Promise<PointRead | { kind: 'changed' }> {
  const response = await fetchImpl(POINT_CONTEXT_PATH, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ area_id: areaId }),
  });
  const value: unknown = await response.json();
  if (
    release !== undefined &&
    response.status === 200 &&
    isRecord(value) &&
    value.tool === 'point_context' &&
    value.release_id !== release
  )
    return { kind: 'changed' };
  return readPointContext(value, response.status);
}

const ENVELOPE = [
  'blocks',
  'call_id',
  'caveat_keys',
  'engine',
  'facts',
  'payload',
  'release_id',
  'status',
  'tool',
];
const PAYLOAD = [
  'zone',
  'nearest',
  'within',
  'station',
  'multiple',
  'series',
  'sources',
  'here',
];
/** The parts in the service's order. Older empty answers may omit multiple. */
const ORDER = [
  'building',
  'plot',
  'zoning',
  'places',
  'land_price',
  'district',
  'nearest',
  'station',
  'municipality',
  'multiple',
] as const;
/** The parts that stand beside the part `here`, not inside it. */
const BESIDE: readonly string[] = ['nearest', 'station', 'multiple'];
const HERE = ['order', ...ORDER.filter((key) => !BESIDE.includes(key))];
const SLOT = ['state', 'reason', 'keys', 'fact_ids', 'sources'];
const PLACE_TABLES = ['pub_place', 'pub_place_fsq'];
/** A distance to one centre or station is bound to its own row: no group. */
const OWN_ROW = ['centre_distance', 'station_distance'];

/** Only fixed codes leave the reader. Never expose rejected data or errors. */
class PointIssue extends Error {}

function invalid(code: string): never {
  throw new PointIssue(code);
}

function checked<T>(code: string, read: () => T): T {
  try {
    return read();
  } catch {
    return invalid(code);
  }
}

function refuse(): never {
  throw new Error('refused');
}

/** Any answer that is not exactly the closed shape is refused, never shown. */
export function readPointContext(value: unknown, httpStatus = 200): PointRead {
  try {
    if (httpStatus !== 200) return { kind: 'refused' };
    const answer = closed(value, ENVELOPE);
    if (answer.tool !== 'point_context' || !Array.isArray(answer.facts))
      return { kind: 'refused' };
    if (answer.payload === null)
      return answer.status === 'OUT_OF_SCOPE'
        ? { kind: 'outside' }
        : answer.status === 'NO_DATA'
          ? { kind: 'no_data' }
          : { kind: 'refused' };
    if (answer.status !== 'OK' && answer.status !== 'NO_DATA')
      return { kind: 'refused' };
    return readHeld(
      closed(answer.payload, PAYLOAD),
      answer.facts,
      answer.release_id,
    );
  } catch (error) {
    if (error instanceof PointIssue)
      return { kind: 'refused', reason: error.message };
    return { kind: 'refused' };
  }
}

/** The Facts of the answer: each is named once, for one figure of the card. */
class Facts {
  readonly metrics = new Map<Fact, string>();
  private readonly held = new Map<string, Fact>();

  constructor(facts: readonly unknown[], release: unknown) {
    for (const fact of facts) {
      if (
        !isRecord(fact) ||
        typeof fact.fact_id !== 'string' ||
        fact.release_id !== release
      )
        refuse();
      this.held.set(fact.fact_id, fact as unknown as Fact);
    }
  }

  take(id: unknown, metric: string): Fact {
    const fact = typeof id === 'string' ? this.held.get(id) : undefined;
    if (!fact || this.metrics.has(fact)) return refuse();
    this.metrics.set(fact, metric);
    return fact;
  }

  maybe(id: unknown, metric: string): Fact | null {
    return id === null ? null : this.take(id, metric);
  }
}

function readHeld(
  payload: Row,
  facts: readonly unknown[],
  release: unknown,
): PointRead {
  const zone = readZone(payload.zone, payload.sources);
  if (
    !zone ||
    !(payload.within === null || isRecord(payload.within)) ||
    !Array.isArray(payload.multiple) ||
    !Array.isArray(payload.series)
  )
    return { kind: 'refused' };
  const here = closed(payload.here, HERE);
  const order = list(here.order);
  if (
    order.length !== new Set(order).size ||
    order.some((key) => !(ORDER as readonly unknown[]).includes(key)) ||
    ORDER.slice(0, -1).some((key) => !order.includes(key))
  )
    return { kind: 'refused' };
  if (zone.outlines.length && !order.includes('multiple'))
    return invalid('zone_order');
  const book = new Facts(facts, release);
  const multiple = readMultiple(zone, payload.multiple, payload.series, book);
  const slots: Slot[] = [];
  for (const key of order as (typeof ORDER)[number][]) {
    if (key === 'land_price') continue;
    if (key === 'multiple') {
      if (multiple) slots.push(multiple);
    } else if (key === 'nearest' || key === 'station')
      slots.push(readNear(key, payload[key], book));
    else slots.push(READERS[key](here[key], book, here.land_price));
  }
  return {
    kind: 'held',
    zone,
    slots,
    facts: [...book.metrics.keys()],
    metrics: book.metrics,
  };
}

/** The state and the reason of one part: covered, or one of its own gaps. */
function readGap(part: Part, row: Row, covered = 'covered'): Gap | null {
  if (row.state === covered) return row.reason === null ? null : refuse();
  const states: Partial<Record<GapState, readonly GapReason[]>> = GAPS[part];
  const state = GAP_STATES.find((item) => item === row.state);
  const reason = state && states[state]?.find((item) => item === row.reason);
  return state && reason ? { state, reason } : refuse();
}

/** The frame of a part: its gap, its credits, and the Facts that it names. */
function frame(
  part: Part,
  value: unknown,
  more: readonly string[],
  covered = 'covered',
) {
  const row = closed(value, [...SLOT, ...more]);
  const sources = new Map(
    list(row.sources).map((item) => {
      const source = sourceRow(item);
      return [source.sourceId, source];
    }),
  );
  if (list(row.keys).some((key) => typeof key !== 'string')) refuse();
  return { row, gap: readGap(part, row, covered), sources };
}

/** A part names exactly the Facts of its figures, and a gap shows no row. */
function sealed(row: Row, gap: Gap | null, facts: (Fact | null)[], rows = 0) {
  const named = facts.flatMap((fact) => (fact ? [fact.fact_id] : [])).sort();
  const listed = [...list(row.fact_ids)].sort();
  if (
    JSON.stringify(named) !== JSON.stringify(listed) ||
    (gap === null) !== rows > 0
  )
    refuse();
}

function names(row: Row): Omit<Named, 'key'> {
  const name = readSegments(row.name_segments);
  const nameAr =
    row.name_ar === undefined ? undefined : readSegments(row.name_ar);
  if (!name || nameAr === null) return refuse();
  return { name, ...(nameAr ? { nameAr } : {}) };
}

function word(value: unknown): string {
  return typeof value === 'string' && value.trim() !== '' ? value : refuse();
}

function readListing(
  value: unknown,
  sources: ReadonlyMap<string, SourceRow>,
  book?: Facts,
): Listing {
  const keys = ['key', 'table', 'kind', 'name_segments', 'source_id'];
  if (book) keys.push('distance_fact_id');
  if (isRecord(value) && Object.hasOwn(value, 'name_ar')) keys.push('name_ar');
  const row = closed(value, keys);
  const kind = readSegments(row.kind);
  const source = sources.get(word(row.source_id));
  if (!kind || !source || !PLACE_TABLES.includes(word(row.table)))
    return refuse();
  return {
    key: word(row.key),
    table: word(row.table),
    kind,
    ...names(row),
    source,
    distance: book
      ? book.take(row.distance_fact_id, 'place_straight_distance')
      : null,
  };
}

function withheld(value: unknown): boolean {
  return (
    list(value).map((item) => word(closed(item, ['reason_key']).reason_key))
      .length > 0
  );
}

function readInner<T>(
  part: Part,
  value: unknown,
  more: readonly string[],
  item: (row: Row) => T,
): Inner & { items: T[]; row: Row } {
  const row = closed(value, ['state', 'reason', 'items', ...more]);
  const gap = readGap(part, row);
  const items = list(row.items).map((found) => item(found as Row));
  if ((gap === null) !== items.length > 0) refuse();
  return { gap, items, row };
}

function readOne(part: Part, value: unknown, metric: string, book: Facts) {
  const row = closed(value, ['state', 'reason', 'fact_id']);
  const gap = readGap(part, row);
  const fact = book.maybe(row.fact_id, metric);
  if ((gap === null) !== (fact !== null)) refuse();
  return { gap, fact };
}

/** Point replies carry the two original IDs or two explicit nulls. */
function readRange(
  value: unknown,
  book: Facts,
  district: string | undefined,
): PriceRange {
  const row = checked('range_shape', () =>
    closed(value, [
      'use_category',
      'price_basis',
      'low_fact_id',
      'high_fact_id',
      'published_low_fact_id',
      'published_high_fact_id',
    ]),
  );
  const use = checked('range_use', () => word(row.use_category));
  const basis = row.price_basis;
  if (basis !== 'per_ft2' && basis !== 'per_m2') return invalid('range_basis');
  const converted = basis === 'per_ft2';
  const limit = (end: 'low' | 'high') => {
    const metric = 'guide_price_' + end;
    const published = row[`published_${end}_fact_id`];
    if (!converted && published !== null) return invalid('range_basis');
    return checked('range_end', () => ({
      end,
      fact: book.take(row[`${end}_fact_id`], metric),
      published: converted ? book.take(published, metric + '_published') : null,
    }));
  };
  const limits = [limit('low'), limit('high')] as const;
  const anchor = limits[0].fact;
  for (const { fact, published } of limits) {
    for (const value of [fact, published]) {
      if (!value) continue;
      const main = value === fact;
      if (
        !Number.isFinite(value.value) ||
        value.unit !== (main ? 'qar_per_m2' : 'qar_per_ft2') ||
        value.geography?.kind !== 'public' ||
        value.geography.public_code !== district ||
        typeof value.period !== 'string' ||
        !/^[1-9]\d{3}$/u.test(value.period) ||
        value.period !== anchor.period ||
        value.lineage_ref !== anchor.lineage_ref ||
        !Array.isArray(value.caveat_keys) ||
        value.caveat_keys.includes('calculated') !== (main && converted)
      )
        return invalid('range_fact');
    }
  }
  return { use, basis, limits };
}

function readPrice(value: unknown, book: Facts) {
  const extra = ['items', 'outlines_disagree'];
  const has = (k: string) => isRecord(value) && Object.hasOwn(value, k);
  if (has('withheld')) extra.push('withheld');
  if (has('ranges')) extra.push('ranges');
  if (has('key')) {
    extra.push('key', 'name_segments');
    if (has('name_ar')) extra.push('name_ar');
  }
  const { row, gap, sources } = frame('land_price', value, extra);
  const district = has('key') ? { key: word(row.key), ...names(row) } : null;
  const keys = list(row.keys);
  if (
    district
      ? keys.length !== 1 || keys[0] !== district.key
      : keys.length !== 0 || !gap
  )
    refuse();
  const disagree = list(row.outlines_disagree).map((entry) => {
    const fields = ['key', 'name_segments'];
    if (isRecord(entry) && Object.hasOwn(entry, 'name_ar'))
      fields.push('name_ar');
    const place = closed(entry, fields);
    return { key: word(place.key), ...names(place) };
  });
  const items = list(row.items).map(
    (found): PriceGround['prices']['items'][number] => {
      const item = closed(found, [
        'use_category',
        'price_basis',
        'fact_id',
        'published_fact_id',
      ]);
      const basis = item.price_basis;
      if (basis !== 'per_ft2' && basis !== 'per_m2') return refuse();
      return {
        use: word(item.use_category),
        basis,
        fact: book.take(item.fact_id, 'guide_price_class'),
        published: book.maybe(item.published_fact_id, 'guide_price_published'),
      };
    },
  );

  const listed = has('ranges') ? row.ranges : [];
  if (!Array.isArray(listed) || (has('ranges') && !listed.length))
    return invalid('ranges_empty');
  const uses = new Set(
    items.map((item) => JSON.stringify([item.use, item.basis])),
  );
  const ranges = listed.map((value) => {
    const range = readRange(value, book, district?.key);
    const key = JSON.stringify([range.use, range.basis]);
    if (uses.has(key)) return invalid('range_duplicate');
    uses.add(key);
    return range;
  });
  const entries = [...items, ...ranges.flatMap((range) => range.limits)];
  const seal = () =>
    sealed(
      row,
      gap,
      entries.flatMap((item) => [item.fact, item.published]),
      entries.length,
    );
  if (ranges.length) checked('range_ids', seal);
  else seal();
  const prices = {
    gap,
    items,
    ...(ranges.length ? { ranges } : {}),
    ...(has('withheld') ? { withheld: withheld(row.withheld) } : {}),
  };
  return { ground: { district, disagree, prices }, credits: sources };
}

function readDistrict(value: unknown, book: Facts): DistrictArea {
  const keys = ['key', 'name_segments', 'sales', 'residents'];
  if (isRecord(value) && Object.hasOwn(value, 'name_ar')) keys.push('name_ar');
  const row = closed(value, keys);
  const sales = readInner('sales', row.sales, [], (found) => {
    const item = closed(found, [
      'property_type',
      'median_fact_id',
      'count_fact_id',
    ]);
    return {
      type: word(item.property_type),
      median: book.take(item.median_fact_id, 'district_sale'),
      count: book.take(item.count_fact_id, 'district_sale_count'),
    };
  });
  const residents = readInner('census', row.residents, ['geography'], (found) =>
    book.take(closed(found, ['key', 'fact_id']).fact_id, 'census_residents'),
  );
  const geography = residents.row.geography;
  if (
    residents.gap
      ? geography !== null
      : geography !== 'district' && geography !== 'zone'
  )
    refuse();
  return {
    key: word(row.key),
    ...names(row),
    sales: { gap: sales.gap, items: sales.items },
    residents: {
      gap: residents.gap,
      geography: geography as 'district' | 'zone' | null,
      items: residents.items,
    },
  };
}

function readMunicipality(value: unknown, book: Facts): MunicipalityArea {
  const keys = ['key', 'name_segments', 'licences', 'permits', 'residents'];
  if (isRecord(value) && Object.hasOwn(value, 'name_ar')) keys.push('name_ar');
  const row = closed(value, keys);
  const permits = readInner('permits', row.permits, [], (found) => {
    const item = closed(found, ['document_type', 'permit_type', 'fact_id']);
    const document = PERMIT_DOCUMENTS.find((key) => key === item.document_type);
    if (!document) return refuse();
    return {
      document,
      permit: word(item.permit_type),
      fact: book.take(item.fact_id, 'municipality_permit_documents'),
    };
  });
  return {
    key: word(row.key),
    ...names(row),
    licences: readOne(
      'licences',
      row.licences,
      'municipality_licences_active',
      book,
    ),
    permits: { gap: permits.gap, items: permits.items },
    residents: readOne(
      'population',
      row.residents,
      'municipality_residents',
      book,
    ),
  };
}

const WORDS: [keyof ZoningWords, string][] = [
  ['zoningCode', 'zoning_code'],
  ['permittedUse', 'permitted_use'],
  ['heightRule', 'height_rule'],
  ['setbackRule', 'setback_rule'],
];

function readWords(value: unknown): ZoningWords {
  if (!isRecord(value)) return refuse();
  const known = WORDS.map(([, name]) => name);
  if (Object.keys(value).some((key) => !known.includes(key))) refuse();
  return Object.fromEntries(
    WORDS.flatMap(([name, key]) =>
      Object.hasOwn(value, key) ? [[name, word(value[key])]] : [],
    ),
  );
}

type SlotKey = Exclude<Slot['key'], 'nearest' | 'station' | 'multiple'>;

const READERS: Record<
  SlotKey,
  (value: unknown, book: Facts, land: unknown) => Slot
> = {
  building(value) {
    const part = frame('building', value, ['caveat_keys', 'places', 'more']);
    const { row, gap, sources } = part;
    const listings = list(row.places).map((item) => readListing(item, sources));
    if (typeof row.more !== 'boolean' || (gap && listings.length)) refuse();
    sealed(row, gap, [], gap ? 0 : 1);
    if ((gap === null) !== list(row.keys).length > 0) refuse();
    return {
      key: 'building',
      gap,
      sources: [...sources.values()],
      listings,
      more: row.more as boolean,
    };
  },
  plot(value, book) {
    const { row, gap, sources } = frame('plot', value, ['items', 'withheld']);
    const items = list(row.items).map((found) => {
      const item = closed(found, [
        'key',
        'area_fact_id',
        'start_fact_id',
        'end_fact_id',
      ]);
      return {
        area: book.maybe(item.area_fact_id, 'parcel_area'),
        start: book.maybe(item.start_fact_id, 'parcel_date'),
        end: book.maybe(item.end_fact_id, 'parcel_date'),
      };
    });
    sealed(
      row,
      gap,
      items.flatMap((item) => [item.area, item.start, item.end]),
      items.length,
    );
    return {
      key: 'plot',
      gap,
      sources: [...sources.values()],
      items,
      withheld: withheld(row.withheld),
    };
  },
  zoning(value, book) {
    const { row, gap, sources } = frame('zoning', value, ['items', 'withheld']);
    const items = list(row.items).map((found) => {
      const item = closed(found, ['key', 'fact_id', 'words']);
      return {
        fact: book.take(item.fact_id, 'permitted_use'),
        words: readWords(item.words),
      };
    });
    sealed(
      row,
      gap,
      items.map((item) => item.fact),
      items.length,
    );
    return {
      key: 'zoning',
      gap,
      sources: [...sources.values()],
      items,
      withheld: withheld(row.withheld),
    };
  },
  places(value, book) {
    const more = ['caveat_keys', 'counts', 'items'];
    const { row, gap, sources } = frame('places', value, more);
    const counts = list(row.counts).map((found) => {
      const item = closed(found, ['table', 'fact_id']);
      if (!PLACE_TABLES.includes(word(item.table))) refuse();
      return {
        table: word(item.table),
        fact: book.take(item.fact_id, 'places_in_reach'),
      };
    });
    // Each directory has a count of its own; the two are never one figure.
    if (new Set(counts.map((count) => count.table)).size !== counts.length)
      refuse();
    const items = list(row.items).map((item) =>
      readListing(item, sources, book),
    );
    sealed(
      row,
      gap,
      [...counts.map((c) => c.fact), ...items.map((i) => i.distance)],
      items.length,
    );
    return {
      key: 'places',
      gap,
      sources: [...sources.values()],
      counts,
      items,
    };
  },
  district(value, book, land) {
    const { row, gap, sources } = frame('district', value, ['areas']);
    const { ground, credits } = readPrice(land, book);
    const areas = list(row.areas).map((item) => readDistrict(item, book));
    sealed(
      row,
      gap,
      areas.flatMap((area) => [
        ...area.sales.items.flatMap((item) => [item.median, item.count]),
        ...area.residents.items,
      ]),
      areas.length,
    );
    return {
      key: 'district',
      gap,
      sources: [...new Map([...credits, ...sources]).values()],
      areas,
      ground,
    };
  },
  municipality(value, book) {
    const more = ['caveat_keys', 'areas'];
    const { row, gap, sources } = frame('municipality', value, more);
    const areas = list(row.areas).map((item) => readMunicipality(item, book));
    sealed(
      row,
      gap,
      areas.flatMap((area) => [
        area.licences.fact,
        ...area.permits.items.map((item) => item.fact),
        area.residents.fact,
      ]),
      areas.length,
    );
    return { key: 'municipality', gap, sources: [...sources.values()], areas };
  },
};

/** The name of one row; null where its source publishes none. */
function ownName(value: unknown): Omit<Named, 'key'> | null {
  const keys = ['name_segments'];
  if (isRecord(value) && Object.hasOwn(value, 'name_ar')) keys.push('name_ar');
  const row = closed(value, keys);
  if (row.name_segments !== null) return names(row);
  if (row.name_ar === undefined) return null;
  const name = readSegments(row.name_ar);
  return name ? { name, nameAr: name } : refuse();
}

/** The nearest health centre or planned station: one distance for each. */
function readNear(
  key: 'nearest' | 'station',
  value: unknown,
  book: Facts,
): Slot {
  const { row, gap, sources } = frame(key, value, ['names'], 'ok');
  const metric = key === 'nearest' ? 'centre_distance' : 'station_distance';
  const facts = list(row.fact_ids).map((id) => book.take(id, metric));
  const named = list(row.names).map(ownName);
  if ((gap === null) !== facts.length > 0 || named.length !== facts.length)
    refuse();
  return { key, gap, sources: [...sources.values()], facts, names: named };
}

function isLimit(metric: string) {
  return (
    metric === 'guide_price_low' ||
    metric === 'guide_price_high' ||
    metric === 'guide_price_low_published' ||
    metric === 'guide_price_high_published'
  );
}

/**
 * One chain for each pair of table and metric, as a layer's Facts share
 * theirs; a distance to a centre or a station keeps the chain of its own row.
 */
export function pointGroups(
  read: Extract<PointRead, { kind: 'held' }>,
): Map<Fact, { key: string; metricKey: string }> {
  const groups = new Map<Fact, { key: string; metricKey: string }>();
  for (const [fact, metricKey] of read.metrics)
    if (!OWN_ROW.includes(metricKey))
      groups.set(fact, {
        // An exchanged pair must fail even on the second use of a guide.
        key: isLimit(metricKey)
          ? fact.fact_id
          : JSON.stringify([fact.lineage_ref, metricKey]),
        metricKey,
      });
  return groups;
}

/** The source chains of one card: few requests, and each chain closed. */
export async function loadPointChains(
  read: Extract<PointRead, { kind: 'held' }>,
): Promise<RegistryInput> {
  const input = await loadRegistryInput(read.facts, pointGroups(read), 'point');
  const tables = new Map(
    input.lineages.map((row) => [row.factId, row.tableName]),
  );
  for (const { fact, metricKey } of input.facts)
    if (isLimit(metricKey) && tables.get(fact.fact_id) !== 'pub_land_price')
      throw new Error('chain_refused');
  return input;
}

/** The countrywide order includes other zones. Only the holding outlines
 * have rows in this answer. Join them by key, never by position. */
function readMultiple(
  zone: PointZone,
  rows: unknown[],
  series: unknown[],
  book: Facts,
): Slot | null {
  if (zone.sharedEdge && zone.outlines.length < 2)
    return invalid('zone_border');
  // Older answers kept the holding outlines but supplied no readings or reasons.
  if (zone.state === 'ok' && rows.length === 0 && series.length === 0)
    return null;
  if (rows.length !== zone.outlines.length) return invalid('zone_rows');
  const ranked = new Set(series);
  if (
    ranked.size !== series.length ||
    series.some((key) => typeof key !== 'string' || !/^zone:\S+$/u.test(key))
  )
    return invalid('zone_series');
  const byKey = new Map(
    rows.map((value) => {
      const row = checked('zone_shape', () =>
        closed(value, [
          'zone_key',
          'state',
          'reason',
          'fact_id',
          'year_before',
          'year_after',
        ]),
      );
      return [row.zone_key, row];
    }),
  );
  const items = zone.outlines.map((outline): ZoneReading => {
    const row = byKey.get(outline.featureId);
    if (!row) return invalid('zone_key');
    if (
      row.state !== 'no_multiple' &&
      (row.state !== 'ok' || row.reason !== null)
    )
      return invalid('zone_state');
    if (ranked.has(outline.featureId) !== (row.state === 'ok'))
      return invalid('zone_membership');
    if (row.state === 'no_multiple') {
      const reason = NOT_RANKED_REASONS.find((key) => key === row.reason);
      if (
        !reason ||
        row.fact_id !== null ||
        row.year_before !== null ||
        row.year_after !== null
      )
        return invalid('zone_absence');
      return { outline, fact: null, reason };
    }
    if (row.year_before !== 2021 || row.year_after !== 2025)
      return invalid('zone_years');
    const fact = checked('zone_fact', () =>
      book.take(row.fact_id, 'ranked_ratio'),
    );
    if (
      fact.unit !== 'ratio' ||
      !Number.isFinite(fact.value) ||
      fact.period !== String(row.year_after) ||
      fact.geography?.kind !== 'public' ||
      fact.geography.public_code !== outline.featureId ||
      !Array.isArray(fact.caveat_keys) ||
      !fact.caveat_keys.includes('activity_proxy_not_population')
    )
      return invalid('zone_fact');
    return { outline, fact, before: row.year_before, after: row.year_after };
  });
  return { key: 'multiple', zone, items, sources: [], gap: null };
}

function readZone(value: unknown, credits: unknown): PointZone | null {
  if (
    !isRecord(value) ||
    (value.state !== 'ok' &&
      value.state !== 'no_zone' &&
      value.state !== 'no_coverage') ||
    typeof value.shared_edge !== 'boolean' ||
    !Array.isArray(value.outlines) ||
    !Array.isArray(credits)
  )
    return null;
  // Holders only with the state that says so, and that state only with holders.
  if ((value.state === 'ok') !== value.outlines.length > 0) return null;
  const sources = new Map<string, SourceRow>();
  for (const item of credits) {
    const row = sourceRow(item);
    sources.set(row.sourceId, row);
  }
  const outlines: ZoneOutline[] = [];
  const seen = new Set<string>();
  for (const item of value.outlines) {
    const outline = readOutline(item, sources);
    if (!outline || seen.has(outline.featureId)) return null;
    seen.add(outline.featureId);
    outlines.push(outline);
  }
  return { state: value.state, sharedEdge: value.shared_edge, outlines };
}

function readOutline(
  value: unknown,
  sources: ReadonlyMap<string, SourceRow>,
): ZoneOutline | null {
  if (!isRecord(value)) return null;
  const source =
    typeof value.source_id === 'string' ? sources.get(value.source_id) : null;
  const parts = readParts(value);
  const name = readSegments(value.name_segments);
  const nameAr =
    value.name_ar === undefined ? undefined : readSegments(value.name_ar);
  if (
    typeof value.feature_id !== 'string' ||
    value.feature_id === '' ||
    !source ||
    !parts ||
    !name ||
    nameAr === null ||
    typeof value.retrieval_date !== 'string' ||
    value.retrieval_date !== source.retrievalDate
  )
    return null;
  return {
    featureId: value.feature_id,
    name,
    ...(nameAr ? { nameAr } : {}),
    parts,
    source,
    retrievalDate: value.retrieval_date,
  };
}

/** A simple ring, or the geometry that keeps every part and every hole. */
function readParts(value: Record<string, unknown>): ZonePart[] | null {
  const geometry = value.geometry;
  const polygons =
    value.ring !== undefined && geometry === undefined
      ? [[value.ring]]
      : !isRecord(geometry) || value.ring !== undefined
        ? null
        : geometry.type === 'Polygon'
          ? [geometry.coordinates]
          : geometry.type === 'MultiPolygon'
            ? geometry.coordinates
            : null;
  if (!Array.isArray(polygons) || polygons.length === 0) return null;
  for (const polygon of polygons)
    if (
      !Array.isArray(polygon) ||
      polygon.length === 0 ||
      !polygon.every(closedRing)
    )
      return null;
  return polygons as ZonePart[];
}

function readSegments(value: unknown): TextSegment[] | null {
  // The service sends a published text as one segment at least.
  if (!Array.isArray(value) || value.length === 0) return null;
  for (const part of value) {
    if (!isRecord(part)) return null;
    const plain = part.kind === 'plain' && typeof part.text === 'string';
    const reference =
      part.kind === 'reference' &&
      typeof part.value === 'string' &&
      typeof part.recordId === 'string' &&
      typeof part.referenceKind === 'string';
    if (!plain && !reference) return null;
  }
  return value as TextSegment[];
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : refuse();
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
