/**
 * Invented answers for a pressed place (S3-T31, S3-T32): the area of a point
 * or of a key, the point read with what is held at the spot, the Facts of
 * that read and the chain of each. No name, key, figure or position is real.
 */
import type { Fact } from '../../src/facts/types';
import { RELEASE } from './facts';

export { RELEASE };

type Spot = { latitude: number; longitude: number };
type Reach = { mode: string; cutoff: number };
type Row = Record<string, unknown>;

export const SPOT: Spot = { latitude: 0.5, longitude: 0.5 };
export const SECOND_SPOT: Spot = { latitude: 0.7, longitude: 0.3 };
export const THIRD_SPOT: Spot = { latitude: 0.2, longitude: 0.8 };
/** The published position of the invented mark, and its reviewed key. */
export const MARK_SPOT: Spot = { latitude: 0.61, longitude: 0.42 };
export const PLACE_KEY = 'district:INVENTED-quarter';

const envelope = {
  call_id: 'INVENTED-call',
  engine: 'embedded',
  blocks: [],
  caveat_keys: [] as string[],
  release_id: RELEASE,
};

/** An identifier in the form of the service: it holds the point. */
export function areaIdOf(spot: Spot, reach: Reach): string {
  return [
    'ma1',
    'abcdefabcdefabcd',
    reach.mode,
    reach.cutoff,
    'none',
    spot.latitude.toFixed(6),
    spot.longitude.toFixed(6),
  ].join('/');
}

export function credit(table: string, retrievalDate = '2026-01-02') {
  return {
    sourceId: 'src-invented-' + table,
    kind: 'public_dataset',
    inputClass: 'public',
    publisher: 'INVENTED-publisher of ' + table,
    datasetOrPage: 'INVENTED-dataset ' + table,
    licenceOrTerms: 'INVENTED-licence',
    licenceBasis: 'dataset',
    termsWords: 'INVENTED terms',
    termsReadOn: '2026-04-05',
    retrievalDate,
    sha256: 'ab'.repeat(32),
  };
}

/** The area that make_area returns around the centre that it accepted. */
export function madeArea(centre: Spot, reach: Reach, release = RELEASE) {
  const { latitude: lat, longitude: lon } = centre;
  const circle = reach.mode === 'distance';
  return {
    ...envelope,
    release_id: release,
    facts: [],
    tool: 'make_area',
    status: 'OK',
    payload: {
      area_id: areaIdOf(centre, reach),
      outline: circle
        ? { type: 'Circle', coordinates: [lon, lat], radius_m: reach.cutoff }
        : {
            type: 'Polygon',
            coordinates: [
              [
                [lon - 0.01, lat - 0.01],
                [lon + 0.01, lat - 0.01],
                [lon + 0.01, lat + 0.01],
                [lon - 0.01, lat - 0.01],
              ],
            ],
          },
      units: {},
      snap_report: null,
      point_feature_ids: {},
      record: {
        anchor_cell: null,
        traffic: 'free_flow',
        shape: circle ? 'radius' : reach.mode,
        request: {
          point: { latitude: lat.toFixed(6), longitude: lon.toFixed(6) },
        },
      },
      sources: circle ? [] : [credit('roads')],
    },
  };
}

/** A refusal of make_area: the sea or abroad, or no data for the place. */
export function refusedArea(
  status: 'OUT_OF_SCOPE' | 'NO_DATA',
  release = RELEASE,
) {
  return {
    ...envelope,
    release_id: release,
    facts: [],
    tool: 'make_area',
    status,
    payload: null,
  };
}

const METHOD_OF_METRIC: Record<string, string> = {
  centre_distance: 'straight_line_distance',
  station_distance: 'straight_line_distance',
  place_straight_distance: 'straight_line_distance',
  centres_in_radius: 'centres_in_radius',
  places_in_reach: 'places_in_reach',
  ranked_ratio: 'zone_electricity',
  municipality_licences_active: 'licences_added',
};

export function pointFactId(index: number): string {
  return (
    'f_' +
    index.toString(16).padStart(4, '0') +
    'c3d4e5f6a7b8'.repeat(3).slice(0, 28)
  );
}

const plain = (text: string) => [{ kind: 'plain', text }];

/** The Facts of one answer and the chain that the service keeps of each. */
export class Book {
  readonly facts: Fact[] = [];
  readonly chains = new Map<string, Row>();
  readonly tables = new Set<string>();
  private next: number;

  constructor(
    readonly areaId: string,
    first = 1,
    readonly release: string = RELEASE,
  ) {
    this.next = first;
  }

  /** One Fact with the chain of its table; a distance holds the own point. */
  add(
    table: string,
    metric: string,
    value: number | string,
    unit: string,
    period: string,
    more: { feature?: string; own?: boolean; labels?: [string, string] } = {},
  ): string {
    const id = pointFactId(this.next++);
    const method = METHOD_OF_METRIC[metric] ?? 'published_figure';
    const distance = method === 'straight_line_distance';
    const own =
      more.own ??
      (distance ||
        metric.endsWith('_in_reach') ||
        metric === 'centres_in_radius');
    const source = credit(table);
    this.tables.add(table);
    this.facts.push({
      fact_id: id,
      value,
      unit,
      period,
      geography: own
        ? { kind: 'area_shape', area_id: this.areaId }
        : { kind: 'public', public_code: 'INVENTED:' + table },
      provenance: 'public',
      input_classes: distance ? ['public', 'user_input'] : ['public'],
      evidence_status: distance ? 'inferred' : 'observed',
      reliability: distance ? 'not_applicable' : 'standard',
      coverage_keys: [],
      caveat_keys: distance ? ['your_inputs'] : [],
      label_en: more.labels?.[0] ?? 'INVENTED label of ' + metric,
      label_ar: more.labels?.[1] ?? 'تسمية مخترعة',
      lineage_ref: 'lin_' + table,
      release_id: this.release,
    });
    const longer = more.feature !== undefined || metric === 'centres_in_radius';
    this.chains.set(id, {
      fact_id: id,
      release_id: this.release,
      lineage: {
        lineageId: 'lin_' + table,
        releaseId: this.release,
        tableName: table,
        method: 'invented.method.' + table,
        methodVersion: 'v1',
        sourceIds: [source.sourceId],
        inputClasses: ['public'],
      },
      sources: [{ ...source, publisherPage: null }],
      binding: {
        metricKey: metric,
        presentation: 'ordinary',
        qualifiers:
          more.feature === undefined ? {} : { feature_key: more.feature },
        ...(longer
          ? {
              calculation: 'MTH-127',
              calculationVersion: 'MTH-127-v1',
              rowSourceId: source.sourceId,
              rowRetrievalDate: source.retrievalDate,
            }
          : {}),
      },
      method_key: method,
    });
    return id;
  }

  summary(): Row {
    return {
      release_id: this.release,
      release_kind: 'public_only',
      rules_version_id: 'INVENTED-rules',
      tables: [...this.tables].map((tableName) => ({
        releaseId: this.release,
        tableName,
      })),
      artefacts: [],
      hour_keys: [],
      day_keys: [],
      month_keys: [],
      basemap_url: null,
    };
  }
}

function listed(table: string, index: number, arabic = true): Row {
  const key = `${table === 'pub_place' ? 'a' : 'b'}-${index}`;
  return {
    key: 'public_places:INVENTED-' + key,
    table,
    kind: plain('INVENTED-kind'),
    name_segments: plain('INVENTED-listing ' + key),
    ...(arabic ? { name_ar: plain('إدراج مخترع ' + key) } : {}),
    source_id: credit(table).sourceId,
  };
}

function slot(
  state: string,
  reason: string | null,
  keys: string[],
  ids: (string | null)[],
  tables: string[],
  more: Row,
): Row {
  return {
    state,
    reason,
    keys,
    fact_ids: ids.filter((id) => id !== null),
    sources: tables.map((table) => credit(table)),
    ...more,
  };
}

const ZONE = {
  feature_id: 'zone:INVENTED-a',
  name_segments: plain('INVENTED-Quarter'),
  name_ar: plain('حي مخترع'),
  ring: [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.1, 0.1],
  ],
  source_id: credit('zone').sourceId,
  retrieval_date: credit('zone').retrievalDate,
};

type MissingPower = 'missing_input' | 'below_ranking_floor' | 'no_denominator';

function missingPower(zone_key: string, reason: MissingPower) {
  return {
    zone_key,
    state: 'no_multiple',
    reason,
    fact_id: null,
    year_before: null,
    year_after: null,
  };
}

/** Older answers kept the outlines and order with both lists empty. */
export function withoutZoneRows(answer: SpotAnswer) {
  answer.body.payload.multiple = [];
  answer.body.payload.series = [];
}

/** The national order can include zones that do not hold the spot. */
export function powerAt(
  answer: SpotAnswer,
  values: readonly (number | MissingPower)[],
  binding: 'point' | 'layer' = 'point',
) {
  const { zone, multiple, series } = answer.body.payload;
  zone.outlines = [];
  zone.shared_edge = values.length > 1;
  multiple.length = 0;
  series.push('zone:INVENTED-elsewhere');
  return values.map((value, index) => {
    const key = 'zone:INVENTED-' + index;
    zone.outlines.push({
      ...ZONE,
      feature_id: key,
      name_segments: plain('INVENTED-Zone ' + String.fromCharCode(65 + index)),
      name_ar: plain('منطقة تجريبية ' + String.fromCharCode(1576 + index)),
    });
    if (typeof value !== 'number') {
      multiple.push(missingPower(key, value));
      return null;
    }
    const id = answer.book.add(
      'pub_zone_utility',
      'ranked_ratio',
      value,
      'ratio',
      '2025',
      { labels: ['Ranked multiple', 'المضاعف المرتب'] },
    );
    const fact = answer.book.facts.at(-1)!;
    fact.geography.public_code = key;
    fact.caveat_keys.push('calculated', 'activity_proxy_not_population');
    const chain = answer.book.chains.get(id)!;
    const metric = chain.binding as Row;
    if (binding === 'layer') {
      delete chain.method_key;
      metric.metricKey = 'electricity_growth_class';
    } else metric.qualifiers = { utility: 'electricity' };
    multiple.push({
      zone_key: key,
      state: 'ok',
      reason: null,
      fact_id: id,
      year_before: 2021,
      year_after: 2025,
    });
    series.push(key);
    return id;
  });
}

export interface SpotOptions {
  /** How many listed places stand inside the reach; each has a distance. */
  places?: number;
  /** One directory, or both: each with a count of its own. */
  directories?: 1 | 2;
  release?: string;
  /** The number of the first Fact, so that two answers share none. */
  first?: number;
  /** A word that tells the names of two answers apart. */
  mark?: string;
}

/** The point read of a spot where every part is held, with its Facts. */
export function spotAnswer(areaId: string, options: SpotOptions = {}) {
  const {
    places = 3,
    directories = 2,
    release = RELEASE,
    mark = 'one',
  } = options;
  const book = new Book(areaId, options.first ?? 1, release);
  const tables =
    directories === 2 ? ['pub_place', 'pub_place_fsq'] : ['pub_place'];
  const counts = tables.map((table) => ({
    table,
    fact_id: book.add(
      table,
      'places_in_reach',
      places,
      'count',
      'period_not_published',
    ),
  }));
  const items = Array.from({ length: places }, (_, index) => {
    const table = tables[index % tables.length]!;
    const item = listed(table, index);
    return {
      ...item,
      distance_fact_id: book.add(
        table,
        'place_straight_distance',
        40 + index,
        'metres',
        'period_not_published',
      ),
    };
  });
  const area = book.add(
    'pub_parcel',
    'parcel_area',
    1250,
    'square_metre',
    'published',
  );
  const start = book.add(
    'pub_parcel',
    'parcel_date',
    '2019-02-03',
    'calendar_date',
    'published',
  );
  const use = book.add(
    'pub_zoning',
    'permitted_use',
    'INVENTED-C2',
    'published_text',
    'published',
  );
  const price = book.add(
    'pub_land_price',
    'guide_price_class',
    7800,
    'qar_per_m2',
    '2023',
  );
  const published = book.add(
    'pub_land_price',
    'guide_price_published',
    725,
    'qar_per_ft2',
    '2023',
  );
  const median = book.add(
    'pub_property_sale',
    'district_sale',
    2100000,
    'qar',
    '2024',
  );
  const deals = book.add(
    'pub_property_sale',
    'district_sale_count',
    14,
    'count',
    '2024',
  );
  const census = book.add(
    'pub_census_district',
    'census_residents',
    5400,
    'count',
    '2020',
  );
  const licences = book.add(
    'pub_licence_active',
    'municipality_licences_active',
    31200,
    'count',
    '2025-03',
  );
  const permits = book.add(
    'pub_building_permits',
    'municipality_permit_documents',
    77,
    'count',
    '2025-02',
  );
  const people = book.add(
    'pub_population_municipality',
    'municipality_residents',
    990000,
    'count',
    '2020',
  );
  const centre = book.add(
    'pub_health_centre',
    'centre_distance',
    640,
    'metres',
    'period_not_published',
    { feature: 'INVENTED-centre' },
  );
  const station = book.add(
    'pub_rail_plan',
    'station_distance',
    1210,
    'metres',
    '2022',
    { feature: 'INVENTED-station' },
  );
  const here = {
    order: [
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
    ],
    building: {
      ...slot(
        'covered',
        null,
        ['building:INVENTED-' + mark],
        [],
        ['pub_place'],
        {
          caveat_keys: ['listed_by_published_position'],
        },
      ),
      places: [listed('pub_place', 90)],
      more: false,
    },
    plot: slot(
      'covered',
      null,
      ['parcels:INVENTED-plot'],
      [area, start],
      ['pub_parcel'],
      {
        items: [
          {
            key: 'parcels:INVENTED-plot',
            area_fact_id: area,
            start_fact_id: start,
            end_fact_id: null,
          },
        ],
        withheld: [],
      },
    ),
    zoning: slot(
      'covered',
      null,
      ['zoning:INVENTED-C2'],
      [use],
      ['pub_zoning'],
      {
        items: [
          {
            key: 'zoning:INVENTED-C2',
            fact_id: use,
            words: {
              zoning_code: 'INVENTED-C2',
              permitted_use: 'INVENTED shops and offices',
              height_rule: 'INVENTED height rule',
            },
          },
        ],
        withheld: [],
      },
    ),
    places: slot(
      places ? 'covered' : 'none_here',
      places ? null : 'no_listed_place_in_reach',
      items.map((item) => item.key as string),
      [
        ...counts.map((count) => count.fact_id),
        ...items.map((item) => item.distance_fact_id),
      ],
      tables,
      { caveat_keys: ['open_listings_incomplete'], counts, items },
    ),
    land_price: slot(
      'covered',
      null,
      ['district:INVENTED-' + mark],
      [price, published],
      ['pub_land_price'],
      {
        key: 'district:INVENTED-' + mark,
        name_segments: plain('INVENTED-District ' + mark),
        name_ar: plain('منطقة مخترعة ' + mark),
        outlines_disagree: [],
        items: [
          {
            use_category: 'commercial',
            price_basis: 'per_ft2',
            fact_id: price,
            published_fact_id: published,
          },
        ],
      },
    ),
    district: slot(
      'covered',
      null,
      ['district:INVENTED-' + mark],
      [median, deals, census],
      ['pub_property_sale', 'pub_census_district'],
      {
        areas: [
          {
            key: 'district:INVENTED-' + mark,
            name_segments: plain('INVENTED-District ' + mark),
            name_ar: plain('منطقة مخترعة ' + mark),
            sales: {
              state: 'covered',
              reason: null,
              items: [
                {
                  property_type: 'INVENTED-villa',
                  median_fact_id: median,
                  count_fact_id: deals,
                },
              ],
            },
            residents: {
              state: 'covered',
              reason: null,
              geography: 'district',
              items: [{ key: 'district:INVENTED-' + mark, fact_id: census }],
            },
          },
        ],
      },
    ),
    municipality: slot(
      'covered',
      null,
      ['municipality:INVENTED-m'],
      [licences, permits, people],
      [
        'pub_licence_active',
        'pub_building_permits',
        'pub_population_municipality',
      ],
      {
        caveat_keys: ['whole_municipality'],
        areas: [
          {
            key: 'municipality:INVENTED-m',
            name_segments: plain('INVENTED-Municipality'),
            name_ar: plain('بلدية مخترعة'),
            licences: { state: 'covered', reason: null, fact_id: licences },
            permits: {
              state: 'covered',
              reason: null,
              items: [
                {
                  document_type: 'building_permit',
                  permit_type: 'INVENTED new building',
                  fact_id: permits,
                },
              ],
            },
            residents: { state: 'covered', reason: null, fact_id: people },
          },
        ],
      },
    ),
  };
  const body = {
    ...envelope,
    release_id: release,
    caveat_keys: ['your_inputs'],
    facts: book.facts,
    tool: 'point_context',
    status: 'OK',
    payload: {
      zone: { state: 'ok', reason: null, shared_edge: false, outlines: [ZONE] },
      nearest: slot(
        'ok',
        null,
        ['INVENTED-centre'],
        [centre],
        ['pub_health_centre'],
        {
          names: [
            {
              name_segments: plain('INVENTED-Clinic'),
              name_ar: plain('مركز مخترع'),
            },
          ],
        },
      ),
      within: null,
      station: slot(
        'ok',
        null,
        ['INVENTED-station'],
        [station],
        ['pub_rail_plan'],
        { names: [{ name_segments: plain('INVENTED-Halt') }] },
      ),
      multiple: [missingPower(ZONE.feature_id, 'missing_input')] as Row[],
      series: [] as string[],
      sources: [
        credit('pub_health_centre'),
        credit('pub_rail_plan'),
        credit('zone'),
      ],
      here,
    },
  };
  return {
    book,
    body,
    ids: {
      area,
      start,
      use,
      price,
      published,
      median,
      deals,
      census,
      licences,
      permits,
      people,
      centre,
      station,
      counts,
      items,
    },
  };
}

export type SpotAnswer = ReturnType<typeof spotAnswer>;

/** The part `here` of an answer, open for one change of a test. */
export function hereOf(answer: SpotAnswer): Record<string, Row> {
  return answer.body.payload.here as unknown as Record<string, Row>;
}

type Posted = { path: string; body: Row };

/**
 * The invented service of a pressed place: make_area and point_context for
 * the area state, and the two reads of a chain for the page's own fetch. A
 * spot in `sea`, in `empty` or in `broken` is answered as the sea, as a place
 * without data, or with a failure. With `manual` each answer waits until the
 * test lets it go, so that answers can come back in any order.
 */
export function placeService(
  options: {
    sea?: Spot[];
    empty?: Spot[];
    broken?: Spot[];
    manual?: boolean;
    release?: string;
    answer?: (areaId: string, first: number) => SpotAnswer;
  } = {},
) {
  const posted: Posted[] = [];
  const chainPaths: string[] = [];
  const books: Book[] = [];
  const waiting: (() => void)[] = [];
  const state = { ...options, release: options.release ?? RELEASE };
  const at = (list: Spot[] | undefined, spot: Spot) =>
    (list ?? []).some(
      (item) =>
        item.latitude === spot.latitude && item.longitude === spot.longitude,
    );
  const reply = (body: unknown, status = 200) => ({
    status,
    json: async () => body,
  });
  async function fetchLike(path: string, init: { body: string }) {
    const body = JSON.parse(init.body) as Row;
    posted.push({ path, body });
    if (state.manual) await new Promise<void>((go) => waiting.push(go));
    if (path === '/api/tools/make_area') {
      const spot =
        typeof body.place_key === 'string'
          ? MARK_SPOT
          : {
              latitude: body.latitude as number,
              longitude: body.longitude as number,
            };
      const reach = {
        mode: body.mode as string,
        cutoff: body.cutoff as number,
      };
      if (at(state.broken, spot)) return reply({ detail: 'INVENTED' }, 500);
      if (at(state.sea, spot))
        return reply(refusedArea('OUT_OF_SCOPE', state.release));
      if (at(state.empty, spot))
        return reply(refusedArea('NO_DATA', state.release));
      // The service keeps six decimals: the accepted centre is its own.
      const centre = {
        latitude: Number(spot.latitude.toFixed(6)),
        longitude: Number(spot.longitude.toFixed(6)),
      };
      return reply(madeArea(centre, reach, state.release));
    }
    const areaId = body.area_id as string;
    const first = (books.length + 1) * 256;
    const answer =
      state.answer?.(areaId, first) ??
      spotAnswer(areaId, { first, release: state.release });
    books.push(answer.book);
    return reply(answer.body);
  }
  /** The page's own reads of a chain: the summary, and one chain by Fact. */
  async function chainFetch(path: string) {
    chainPaths.push(path);
    const id = /^\/api\/facts\/(.+)\/lineage$/.exec(path)?.[1];
    const tables = [...new Set(books.flatMap((book) => [...book.tables]))];
    const body =
      path === '/api/release'
        ? {
            ...new Book('').summary(),
            release_id: state.release,
            tables: tables.map((tableName) => ({
              releaseId: state.release,
              tableName,
            })),
          }
        : books.map((book) => book.chains.get(id!)).find(Boolean);
    return { ok: body !== undefined, json: async () => body };
  }
  return {
    state,
    posted,
    chainPaths,
    books,
    fetchLike,
    chainFetch,
    /** Lets the answer of the n-th request still waiting go, oldest as 0. */
    letGo(index = 0) {
      waiting.splice(index, 1)[0]?.();
    },
    get waiting() {
      return waiting.length;
    },
  };
}

/** Lets every promise that is ready run, a few rounds deep. */
export async function settle(rounds = 12) {
  for (let round = 0; round < rounds; round += 1)
    await new Promise<void>((done) => setTimeout(done, 0));
}

const EMPTY_PART: Record<string, Row> = {
  building: { places: [], more: false },
  plot: { items: [], withheld: [] },
  zoning: { items: [], withheld: [] },
  places: { counts: [], items: [] },
};

/** One part of the exact spot emptied: no key, no Fact and no row of its own. */
export function emptyPart(
  answer: SpotAnswer,
  part: keyof typeof EMPTY_PART,
  state: string,
  reason: string,
): SpotAnswer {
  const here = hereOf(answer);
  here[part] = {
    ...here[part],
    state,
    reason,
    keys: [],
    fact_ids: [],
    ...EMPTY_PART[part],
  };
  return answer;
}

/** A second use keeps the single price. For the same use the pair replaces it. */
export function addRange(
  answer: SpotAnswer,
  use = 'ResidentialPrices',
  basis: 'per_ft2' | 'per_m2' = 'per_ft2',
  offset = 0,
) {
  const land = hereOf(answer).land_price!;
  const ids = land.fact_ids as string[];
  const items = land.items as Row[];
  if (items[0]?.use_category === use) {
    items.splice(0, 1);
    ids.splice(0, 2);
  }
  const converted = basis === 'per_ft2';
  function end(metric: string, amount: number, published = false) {
    const id = answer.book.add(
      'pub_land_price',
      metric,
      amount + offset,
      published ? 'qar_per_ft2' : 'qar_per_m2',
      '2023',
    );
    const fact = answer.book.facts.at(-1)!;
    fact.geography.public_code = land.key as string;
    if (!published && converted) fact.caveat_keys.push('calculated');
    ids.push(id);
    return id;
  }
  const range = {
    use_category: use,
    price_basis: basis,
    low_fact_id: end('guide_price_low', 4305),
    high_fact_id: end('guide_price_high', 6458),
    published_low_fact_id: converted
      ? end('guide_price_low_published', 400, true)
      : null,
    published_high_fact_id: converted
      ? end('guide_price_high_published', 600, true)
      : null,
  };
  land.ranges = [...((land.ranges as Row[] | undefined) ?? []), range];
  return range;
}
