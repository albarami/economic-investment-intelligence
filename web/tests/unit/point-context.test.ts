/**
 * The closed read of a pressed place (S3-T31, S3-T32): every part that the
 * service holds at the spot, in the order that it sent, each gap with its own
 * closed reason, and nothing of the point outside the body of the request.
 * Every point, place and figure is invented.
 */
import { expect, it, vi } from 'vitest';

import {
  GAP_REASONS,
  POINT_CONTEXT_PATH,
  pointGroups,
  postPointContext,
  readPointContext,
  type PointRead,
  type Slot,
} from '../../src/api/point-context';
import {
  RELEASE,
  SPOT,
  areaIdOf,
  hereOf,
  spotAnswer,
} from '../fixtures/pressed-place';

type Row = Record<string, unknown>;
type Held = Extract<PointRead, { kind: 'held' }>;

const AREA = areaIdOf(SPOT, { mode: 'distance', cutoff: 500 });
const REFUSED = { kind: 'refused' };

function held(body: unknown): Held {
  const read = readPointContext(body);
  expect(read.kind).toBe('held');
  return read as Held;
}

function slotOf<K extends Slot['key']>(read: Held, key: K) {
  return read.slots.find((slot) => slot.key === key) as Extract<
    Slot,
    { key: K }
  >;
}

it('T5 reads every part in the order that the service sent', () => {
  const answer = spotAnswer(AREA);
  const read = held(answer.body);
  expect(read.slots.map((slot) => slot.key)).toStrictEqual([
    'building',
    'plot',
    'zoning',
    'places',
    'district',
    'nearest',
    'station',
    'municipality',
  ]);
  expect(read.slots.every((slot) => slot.gap === null)).toBe(true);
});

it('T5 keeps another order of the service and sorts nothing of its own', () => {
  const answer = spotAnswer(AREA);
  hereOf(answer).order = [
    'municipality',
    'station',
    'nearest',
    'land_price',
    'district',
    'places',
    'zoning',
    'plot',
    'building',
    'multiple',
  ] as unknown as Row;
  expect(held(answer.body).slots.map((slot) => slot.key)).toStrictEqual([
    'municipality',
    'station',
    'nearest',
    'district',
    'places',
    'zoning',
    'plot',
    'building',
  ]);
});

it('T5 keeps two directories as two counts, each with its own Fact', () => {
  const answer = spotAnswer(AREA, { places: 4, directories: 2 });
  const places = slotOf(held(answer.body), 'places');
  expect(places.counts.map((count) => count.table)).toStrictEqual([
    'pub_place',
    'pub_place_fsq',
  ]);
  expect(places.counts.map((count) => count.fact.fact_id)).toStrictEqual(
    answer.ids.counts.map((count) => count.fact_id),
  );
  expect(places.items.map((item) => item.distance?.fact_id)).toStrictEqual(
    answer.ids.items.map((item) => item.distance_fact_id),
  );
  expect(places.items.map((item) => item.source.sourceId)).toStrictEqual(
    answer.ids.items.map((item) => item.source_id),
  );
});

it('T5 reads the figures of the plot, the use, the district and the municipality with the Fact of each', () => {
  const answer = spotAnswer(AREA);
  const read = held(answer.body);
  const { ids } = answer;
  const plot = slotOf(read, 'plot').items[0]!;
  expect([plot.area?.fact_id, plot.start?.fact_id, plot.end]).toStrictEqual([
    ids.area,
    ids.start,
    null,
  ]);
  const use = slotOf(read, 'zoning').items[0]!;
  expect(use.fact.fact_id).toBe(ids.use);
  expect(use.words).toStrictEqual({
    zoningCode: 'INVENTED-C2',
    permittedUse: 'INVENTED shops and offices',
    heightRule: 'INVENTED height rule',
  });
  const district = slotOf(read, 'district').areas[0]!;
  expect(slotOf(read, 'district').ground.prices.items).toMatchObject([
    {
      use: 'commercial',
      basis: 'per_ft2',
      fact: { fact_id: ids.price },
      published: { fact_id: ids.published },
    },
  ]);
  expect(district.sales.items).toMatchObject([
    { median: { fact_id: ids.median }, count: { fact_id: ids.deals } },
  ]);
  expect(district.residents).toMatchObject({
    gap: null,
    geography: 'district',
    items: [{ fact_id: ids.census }],
  });
  const municipality = slotOf(read, 'municipality').areas[0]!;
  expect(municipality.licences.fact?.fact_id).toBe(ids.licences);
  expect(municipality.permits.items).toMatchObject([
    { document: 'building_permit', fact: { fact_id: ids.permits } },
  ]);
  expect(municipality.residents.fact?.fact_id).toBe(ids.people);
  expect(slotOf(read, 'nearest').facts.map((f) => f.fact_id)).toStrictEqual([
    ids.centre,
  ]);
  expect(slotOf(read, 'station').facts.map((f) => f.fact_id)).toStrictEqual([
    ids.station,
  ]);
  expect(slotOf(read, 'nearest').names).toStrictEqual([
    {
      name: [{ kind: 'plain', text: 'INVENTED-Clinic' }],
      nameAr: [{ kind: 'plain', text: 'مركز مخترع' }],
    },
  ]);
  expect(slotOf(read, 'station').names).toStrictEqual([
    { name: [{ kind: 'plain', text: 'INVENTED-Halt' }] },
  ]);
});

it('T5 names the metric of each Fact, and one chain serves each table and metric', () => {
  const answer = spotAnswer(AREA, { places: 6 });
  const read = held(answer.body);
  const metric = (id: string) =>
    read.metrics.get(read.facts.find((fact) => fact.fact_id === id)!);
  const { ids } = answer;
  expect([
    metric(ids.area),
    metric(ids.start),
    metric(ids.use),
    metric(ids.price),
    metric(ids.published),
    metric(ids.median),
    metric(ids.deals),
    metric(ids.census),
    metric(ids.licences),
    metric(ids.permits),
    metric(ids.people),
    metric(ids.centre),
    metric(ids.station),
    metric(ids.counts[0]!.fact_id),
    metric(ids.items[0]!.distance_fact_id),
  ]).toStrictEqual([
    'parcel_area',
    'parcel_date',
    'permitted_use',
    'guide_price_class',
    'guide_price_published',
    'district_sale',
    'district_sale_count',
    'census_residents',
    'municipality_licences_active',
    'municipality_permit_documents',
    'municipality_residents',
    'centre_distance',
    'station_distance',
    'places_in_reach',
    'place_straight_distance',
  ]);
  const groups = pointGroups(read);
  const keys = new Set([...groups.values()].map((group) => group.key));
  // Six distances of two directories share two chains; the own rows share none.
  expect(keys.size).toBe(read.facts.length - 2 - 4);
});

/** Every closed gap of every part: the part, its state and its reason. */
const GAPS: [string, string, string][] = [
  ['building', 'none_here', 'no_outline_here'],
  ['building', 'no_coverage', 'outlines_not_released'],
  ['plot', 'none_here', 'no_parcel_here'],
  ['plot', 'no_coverage', 'table_not_released'],
  ['plot', 'no_coverage', 'release_not_mounted'],
  ['plot', 'no_coverage', 'row_withheld'],
  ['plot', 'preparing', 'index_preparing'],
  ['zoning', 'none_here', 'no_zoning_here'],
  ['zoning', 'no_coverage', 'table_not_released'],
  ['zoning', 'no_coverage', 'release_not_mounted'],
  ['zoning', 'no_coverage', 'row_withheld'],
  ['zoning', 'preparing', 'index_preparing'],
  ['places', 'none_here', 'no_listed_place_in_reach'],
  ['places', 'no_coverage', 'table_not_released'],
  ['places', 'no_coverage', 'places_snapshot_absent'],
  ['district', 'none_here', 'no_district_here'],
  ['district', 'no_coverage', 'table_not_released'],
  ['municipality', 'none_here', 'no_municipality_here'],
  ['municipality', 'no_coverage', 'table_not_released'],
  ['nearest', 'no_coverage', 'rows_empty'],
  ['station', 'no_coverage', 'rows_empty'],
];

const EMPTY: Record<string, Row> = {
  building: { places: [], more: false },
  plot: { items: [], withheld: [] },
  zoning: { items: [], withheld: [] },
  places: { counts: [], items: [] },
  district: { areas: [] },
  municipality: { areas: [] },
  nearest: { names: [] },
  station: { names: [] },
};

/** One part of an answer emptied: no key, no Fact and no row of its own. */
function emptied(part: string, state: string, reason: string | null) {
  const answer = spotAnswer(AREA);
  const payload = answer.body.payload as unknown as Row;
  const home =
    part === 'nearest' || part === 'station' ? payload : hereOf(answer);
  home[part] = {
    ...(home[part] as Row),
    state,
    reason,
    keys: [],
    fact_ids: [],
    ...EMPTY[part],
  };
  return answer;
}

it.each(GAPS)(
  'T6 reads the gap of %s in the state %s for the reason %s',
  (part, state, reason) => {
    const read = held(emptied(part, state, reason).body);
    expect(slotOf(read, part as Slot['key']).gap).toStrictEqual({
      state,
      reason,
    });
  },
);

it('T6 knows no reason beside the closed list', () => {
  expect([...GAP_REASONS].sort()).toStrictEqual(
    [
      ...new Set(GAPS.map(([, , reason]) => reason)),
      'no_price_outline_here',
      'price_outlines_meet',
      'no_single_price_here',
      'range_published',
      'no_recorded_sale_here',
      'no_census_row_here',
      'no_licence_row_here',
      'no_permit_row_here',
      'no_population_row_here',
    ].sort(),
  );
});

/** The parts inside the district and the municipality, each with its gaps. */
const INNER: [string, string, string, string, Row][] = [
  ['district', 'prices', 'none_here', 'no_single_price_here', { items: [] }],
  ['district', 'prices', 'none_here', 'range_published', { items: [] }],
  ['district', 'prices', 'no_coverage', 'table_not_released', { items: [] }],
  ['district', 'prices', 'no_coverage', 'row_withheld', { items: [] }],
  ['district', 'sales', 'none_here', 'no_recorded_sale_here', { items: [] }],
  ['district', 'sales', 'no_coverage', 'table_not_released', { items: [] }],
  [
    'district',
    'residents',
    'none_here',
    'no_census_row_here',
    { geography: null, items: [] },
  ],
  [
    'district',
    'residents',
    'no_coverage',
    'table_not_released',
    { geography: null, items: [] },
  ],
  [
    'municipality',
    'licences',
    'none_here',
    'no_licence_row_here',
    { fact_id: null },
  ],
  [
    'municipality',
    'licences',
    'no_coverage',
    'table_not_released',
    { fact_id: null },
  ],
  ['municipality', 'permits', 'none_here', 'no_permit_row_here', { items: [] }],
  [
    'municipality',
    'permits',
    'no_coverage',
    'table_not_released',
    { items: [] },
  ],
  [
    'municipality',
    'residents',
    'none_here',
    'no_population_row_here',
    { fact_id: null },
  ],
  [
    'municipality',
    'residents',
    'no_coverage',
    'table_not_released',
    { fact_id: null },
  ],
];

/** One inner part changed; a part that is emptied names its Facts no more. */
function inner(slot: string, part: string, change: Row) {
  const answer = spotAnswer(AREA);
  if (part === 'prices') {
    Object.assign(
      hereOf(answer).land_price!,
      change,
      Array.isArray(change.items) && !change.items.length
        ? { fact_ids: [] }
        : {},
    );
    return answer;
  }
  const home = hereOf(answer)[slot]!;
  const area = (home.areas as Row[])[0]!;
  const old = area[part] as Row;
  const emptiedPart =
    (Array.isArray(change.items) && change.items.length === 0) ||
    change.fact_id === null;
  if (emptiedPart) {
    const gone = new Set(
      [old, ...((old.items as Row[] | undefined) ?? [])].flatMap((row) =>
        Object.entries(row).flatMap(([key, value]) =>
          key.endsWith('fact_id') && typeof value === 'string' ? [value] : [],
        ),
      ),
    );
    home.fact_ids = (home.fact_ids as string[]).filter((id) => !gone.has(id));
  }
  area[part] = { ...old, ...change };
  return answer;
}

it.each(INNER)(
  'T6 reads the gap of %s %s in the state %s for the reason %s',
  (slot, part, state, reason, rest) => {
    const read = held(inner(slot, part, { state, reason, ...rest }).body);
    const area = slotOf(read, slot as 'district').areas[0] as unknown as Record<
      string,
      { gap: unknown }
    >;
    const gap =
      part === 'prices'
        ? slotOf(read, 'district').ground.prices.gap
        : area[part]!.gap;
    expect(gap).toStrictEqual({ state, reason });
  },
);

it('T6 keeps a good price beside one that could not be read, and says so', () => {
  const withheld = [{ reason_key: 'price_basis_unknown' }];
  const answer = spotAnswer(AREA);
  hereOf(answer).land_price!.withheld = withheld;
  const mixed = slotOf(held(answer.body), 'district').ground.prices;
  expect(mixed.gap).toBeNull();
  expect(mixed.items).toHaveLength(1);
  expect(mixed.withheld).toBe(true);
  const gap = { state: 'no_coverage', reason: 'row_withheld' };
  const alone = held(
    inner('district', 'prices', { ...gap, items: [], withheld }).body,
  );
  expect(slotOf(alone, 'district').ground.prices).toStrictEqual({
    gap,
    items: [],
    withheld: true,
  });
});

it('T6 reads a district without a single guide price as that gap and never as a figure', () => {
  const read = held(
    inner('district', 'prices', {
      state: 'none_here',
      reason: 'no_single_price_here',
      items: [],
    }).body,
  );
  const prices = slotOf(read, 'district').ground.prices;
  expect(prices).toStrictEqual({
    gap: { state: 'none_here', reason: 'no_single_price_here' },
    items: [],
  });
});

it.each([
  ['a state outside the closed list', 'plot', 'withheld', 'no_parcel_here'],
  ['a reason outside the closed list', 'plot', 'none_here', 'no_plot_at_all'],
  ['a reason of another state', 'plot', 'preparing', 'no_parcel_here'],
  ['a reason of another part', 'plot', 'none_here', 'no_zoning_here'],
  ['a gap without a reason', 'zoning', 'none_here', null],
  ['a covered part with a reason', 'places', 'covered', 'table_not_released'],
  ['a preparing building', 'building', 'preparing', 'index_preparing'],
  ['the state of a layer for the centre', 'nearest', 'covered', null],
  ['an unknown reason of the station', 'station', 'no_coverage', 'no_station'],
])('T6 refuses %s', (_name, part, state, reason) => {
  expect(readPointContext(spotAnswer(AREA).body).kind).toBe('held');
  expect(readPointContext(emptied(part, state, reason).body)).toStrictEqual(
    REFUSED,
  );
});

it('T6 refuses every generated reason that the closed list does not hold', () => {
  // A generator over the input space: each closed reason with one letter
  // more, one letter less, in capitals, with a blank, and each as a prefix.
  const made = [...GAP_REASONS].flatMap((reason) => [
    reason + 's',
    reason.slice(1),
    reason.toUpperCase(),
    ' ' + reason,
    reason + ' ',
    reason.split('_')[0]!,
  ]);
  const unknown = made.filter(
    (reason) => !(GAP_REASONS as readonly string[]).includes(reason),
  );
  expect(unknown.length).toBeGreaterThan(100);
  for (const reason of unknown) {
    for (const [part, state] of [
      ['plot', 'none_here'],
      ['plot', 'no_coverage'],
      ['plot', 'preparing'],
    ] as const)
      expect(
        readPointContext(emptied(part, state, reason).body),
        `${state} ${reason}`,
      ).toStrictEqual(REFUSED);
  }
});

it.each([
  [
    'an inner state outside the list',
    'district',
    'prices',
    { state: 'withheld', reason: 'no_single_price_here', items: [] },
  ],
  [
    'an inner reason outside the list',
    'district',
    'prices',
    { state: 'none_here', reason: 'no_price', items: [] },
  ],
  [
    'an inner gap that still has rows',
    'district',
    'sales',
    { state: 'none_here', reason: 'no_recorded_sale_here' },
  ],
  [
    'an unknown kind of building document',
    'municipality',
    'permits',
    {
      items: [
        {
          document_type: 'INVENTED-paper',
          permit_type: 'all',
          fact_id: spotAnswer(AREA).ids.permits,
        },
      ],
    },
  ],
  [
    'another geography of the residents',
    'district',
    'residents',
    { geography: 'municipality' },
  ],
])('T6 refuses %s', (_name, slot, part, change) => {
  expect(readPointContext(inner(slot, part, {}).body).kind).toBe('held');
  expect(readPointContext(inner(slot, part, change).body)).toStrictEqual(
    REFUSED,
  );
});

/** One change of a whole answer: every other value stays valid. */
const CHANGES: [string, (answer: ReturnType<typeof spotAnswer>) => void][] = [
  ['another tool', (a) => ((a.body as Row).tool = 'make_area')],
  ['a foreign key of the answer', (a) => ((a.body as Row).extra = true)],
  ['a status outside the list', (a) => ((a.body as Row).status = 'SUPPRESSED')],
  ['facts that are no list', (a) => ((a.body as Row).facts = {})],
  ['a foreign key of the payload', (a) => ((a.body.payload as Row).extra = 1)],
  [
    'a Fact of another release than the answer',
    (a) => (a.body.facts[0]!.release_id = 'rel_other'),
  ],
  [
    'a payload without the part here',
    (a) => delete (a.body.payload as Row).here,
  ],
  ['a foreign key of the part here', (a) => (hereOf(a).extra = {})],
  [
    'an order with an unknown part',
    (a) => (hereOf(a).order as unknown as string[]).push('extra'),
  ],
  [
    'an order that names a part twice',
    (a) => (hereOf(a).order as unknown as string[]).push('plot'),
  ],
  [
    'an order without a part of the card',
    (a) => (hereOf(a).order as unknown as string[]).splice(4, 1),
  ],
  ['a part without its sources', (a) => delete hereOf(a).plot!.sources],
  ['a foreign key of a part', (a) => (hereOf(a).plot!.extra = 1)],
  [
    'a foreign key of the centre',
    (a) => ((a.body.payload.nearest as Row).items = []),
  ],
  [
    'a centre without its name entry',
    (a) => ((a.body.payload.nearest as Row).names = []),
  ],
  [
    'a name of a station with a foreign key',
    (a) =>
      (((a.body.payload.station as Row).names as Row[])[0]!.tenant =
        'INVENTED'),
  ],
  [
    'a Fact that the answer does not hold',
    (a) =>
      ((hereOf(a).plot!.items as Row[])[0]!.area_fact_id =
        'f_' + '0'.repeat(32)),
  ],
  [
    'a Fact that is named for two figures',
    (a) => ((hereOf(a).plot!.items as Row[])[0]!.start_fact_id = a.ids.area),
  ],
  [
    'a listing with a source that its part does not credit',
    (a) =>
      ((hereOf(a).places!.items as Row[])[0]!.source_id = 'src-invented-else'),
  ],
  [
    'a listing of a table outside the two directories',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.table = 'pub_else'),
  ],
  [
    'a listing with a foreign key',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.tenant = 'INVENTED-tenant'),
  ],
  [
    'a name that is no list of segments',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.name_segments = 'INVENTED'),
  ],
  [
    'a count of a directory that is named twice',
    (a) => {
      const counts = hereOf(a).places!.counts as Row[];
      counts[1]!.table = counts[0]!.table;
    },
  ],
  ['a covered part without a row', (a) => (hereOf(a).plot!.items = [])],
  [
    'words of a use outside the four',
    (a) =>
      (((hereOf(a).zoning!.items as Row[])[0]!.words as Row).permit =
        'INVENTED'),
  ],
  [
    'a basis of a price outside the two',
    (a) =>
      ((hereOf(a).land_price!.items as Row[])[0]!.price_basis = 'per_acre'),
  ],
  [
    'a zone that says ok and holds nothing',
    (a) => ((a.body.payload.zone as Row).outlines = []),
  ],
  [
    'a credit that is no source row',
    (a) => ((hereOf(a).plot!.sources as Row[])[0]!.sourceId = ''),
  ],
  ['a part within that is no record', (a) => (a.body.payload.within = 'x')],
  ['a part multiple that is no list', (a) => (a.body.payload.multiple = {})],
  ['a series that is no list', (a) => (a.body.payload.series = null)],
  [
    'a held part that still carries a reason',
    (a) => (hereOf(a).plot!.reason = 'no_parcel_here'),
  ],
  ['a key of a part that is no text', (a) => (hereOf(a).plot!.keys = [1])],
  [
    'a covered part with no row and no Fact',
    (a) => {
      hereOf(a).plot!.items = [];
      hereOf(a).plot!.fact_ids = [];
    },
  ],
  [
    'an Arabic name that is no list of segments',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.name_ar = 'INVENTED'),
  ],
  [
    'a name without a segment',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.name_segments = []),
  ],
  [
    'a blank key of a district',
    (a) => ((hereOf(a).district!.areas as Row[])[0]!.key = ' '),
  ],
  [
    'a key of a district that is no text',
    (a) => ((hereOf(a).district!.areas as Row[])[0]!.key = 5),
  ],
  [
    'a kind of a listing that is no list of segments',
    (a) => ((hereOf(a).places!.items as Row[])[0]!.kind = 'INVENTED'),
  ],
  [
    'a gap of the licences that keeps its figure',
    (a) => {
      const row = (hereOf(a).municipality!.areas as Row[])[0]!.licences as Row;
      row.state = 'none_here';
      row.reason = 'no_licence_row_here';
    },
  ],
  [
    'words of a use that are no record',
    (a) => ((hereOf(a).zoning!.items as Row[])[0]!.words = 'INVENTED'),
  ],
  [
    'a building whose more is no boolean',
    (a) => (hereOf(a).building!.more = 1),
  ],
  ['a held building without its key', (a) => (hereOf(a).building!.keys = [])],
  [
    'a count of a table outside the two directories',
    (a) => ((hereOf(a).places!.counts as Row[])[0]!.table = 'pub_else'),
  ],
  [
    'a centre that is not covered and keeps its distance',
    (a) => {
      const row = a.body.payload.nearest as Row;
      row.state = 'no_coverage';
      row.reason = 'rows_empty';
    },
  ],
  [
    'a state of the zone outside the list',
    (a) => {
      outlinesOf(a).length = 0;
      (a.body.payload.zone as Row).state = 'maybe';
    },
  ],
  [
    'a shared edge that is no boolean',
    (a) => {
      outlinesOf(a);
      (a.body.payload.zone as Row).shared_edge = 'no';
    },
  ],
  ['an outline of the zone that is no record', (a) => (outlinesOf(a)[0] = 'x')],
  [
    'one outline of the zone twice',
    (a) => {
      const outlines = outlinesOf(a);
      outlines.push(structuredClone(outlines[0]));
    },
  ],
  [
    'an outline of the zone without an identifier',
    (a) => ((outlinesOf(a)[0] as Row).feature_id = ''),
  ],
  [
    'an outline of the zone with a source that the answer does not credit',
    (a) => ((outlinesOf(a)[0] as Row).source_id = 'src-invented-else'),
  ],
  [
    'an outline of the zone without a shape',
    (a) => {
      const outline = outlinesOf(a)[0] as Row;
      delete outline.ring;
      delete outline.geometry;
    },
  ],
  [
    'an outline of the zone whose name is no list of segments',
    (a) => ((outlinesOf(a)[0] as Row).name_segments = 'INVENTED'),
  ],
  [
    'an outline of the zone with another date than its source',
    (a) => ((outlinesOf(a)[0] as Row).retrieval_date = '1999-01-01'),
  ],
  [
    'a part whose withheld is no list',
    (a) => (hereOf(a).plot!.withheld = null),
  ],
];

function outlinesOf(answer: ReturnType<typeof spotAnswer>): unknown[] {
  // The fixture shares its zone between answers: each case changes a copy.
  const zone = structuredClone(answer.body.payload.zone) as Row;
  answer.body.payload.zone = zone as typeof answer.body.payload.zone;
  return zone.outlines as unknown[];
}

it.each(CHANGES)('refuses %s', (_name, change) => {
  const answer = spotAnswer(AREA);
  expect(readPointContext(answer.body).kind).toBe('held');
  change(answer);
  expect(readPointContext(answer.body)).toStrictEqual(REFUSED);
});

it('refuses an answer that did not come with the status of success', () => {
  expect(readPointContext(spotAnswer(AREA).body, 200).kind).toBe('held');
  expect(readPointContext(spotAnswer(AREA).body, 500)).toStrictEqual(REFUSED);
});

it('reads the sea and abroad, and a place without data, each as itself', () => {
  const plain = { ...spotAnswer(AREA).body, facts: [], payload: null };
  expect(readPointContext({ ...plain, status: 'OUT_OF_SCOPE' })).toStrictEqual({
    kind: 'outside',
  });
  expect(readPointContext({ ...plain, status: 'NO_DATA' })).toStrictEqual({
    kind: 'no_data',
  });
  expect(readPointContext({ ...plain, status: 'OK' })).toStrictEqual(REFUSED);
});

function served(body: unknown, status = 200) {
  return vi.fn(async (...sent: [path: string, init: unknown]) => {
    void sent;
    return { status, json: async () => body };
  });
}

it('the identifier travels in the body of the request alone', async () => {
  const answer = spotAnswer(AREA);
  const fetch = served(answer.body);
  const read = await postPointContext(AREA, fetch, RELEASE);
  expect(read.kind).toBe('held');
  expect(fetch.mock.calls).toStrictEqual([
    [
      '/api/tools/point_context',
      {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ area_id: AREA }),
      },
    ],
  ]);
  expect(POINT_CONTEXT_PATH).toBe('/api/tools/point_context');
  expect(POINT_CONTEXT_PATH).not.toContain('ma1');
});

it('an answer of another release than the page is told as changed and read no further', async () => {
  const answer = spotAnswer(AREA, { release: 'rel_other' });
  expect(
    await postPointContext(AREA, served(answer.body), RELEASE),
  ).toStrictEqual({
    kind: 'changed',
  });
  expect(
    (await postPointContext(AREA, served(spotAnswer(AREA).body), RELEASE)).kind,
  ).toBe('held');
});

it.each(['no_price_outline_here', 'price_outlines_meet'])(
  'T10 price gap %s',
  (reason) => {
    const answer = spotAnswer(AREA);
    hereOf(answer).land_price = {
      state: 'none_here',
      reason,
      items: [],
      outlines_disagree: [],
      keys: [],
      sources: [],
      fact_ids: [],
    };
    expect(readPointContext(answer.body).kind).toBe('held');
  },
);
it.each(['unknown', 'old', 'reason', 'district'])(
  'T10 refuses %s price shape',
  (fault) => {
    const answer = spotAnswer(AREA);
    const here = hereOf(answer);
    if (fault === 'district')
      here.land_price!.keys = ['district:INVENTED-wrong'];
    else if (fault === 'old')
      (here.district!.areas as Row[])[0]!.prices = here.land_price ?? {};
    else
      here.land_price = {
        ...here.land_price,
        ...(fault === 'unknown'
          ? { extra: true }
          : {
              state: 'none_here',
              reason: 'no_price',
              items: [],
              fact_ids: [],
            }),
      };
    expect(readPointContext(answer.body).kind).toBe('refused');
  },
);
