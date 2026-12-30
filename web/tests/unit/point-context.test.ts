/**
 * The closed read of a pressed place (S3-T31, S3-T32): every part that the
 * service holds at the spot, in the order that it sent, each gap with its own
 * closed reason, and nothing of the point outside the body of the request.
 * Every point, place and figure is invented.
 */
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createRegistry } from '../../src/facts/registry';
import { partOf, Rows } from '../../src/journeys/press/slots';
import { expect, it, vi } from 'vitest';

import {
  GAP_REASONS,
  loadPointChains,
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
  addRange,
  placeService,
  powerAt,
  areaIdOf,
  hereOf,
  spotAnswer,
  withoutZoneRows,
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
    'multiple',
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
    'multiple',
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

it.each(['per_ft2', 'per_m2'] as const)(
  'T1 reads a range alone with only the ends published for %s',
  (basis) => {
    const answer = spotAnswer(AREA);
    const range = addRange(answer, 'commercial', basis);
    const read = readPointContext(answer.body);
    expect(read.kind).toBe('held');
    if (read.kind !== 'held') return;
    const prices = slotOf(read, 'district').ground.prices;
    expect(prices.items).toEqual([]);
    expect(prices.ranges[0]).toMatchObject({ use: 'commercial', basis });
    expect(
      read.facts.flatMap((fact) => {
        const metric = read.metrics.get(fact)!;
        return metric.startsWith('guide_price_')
          ? [[fact.fact_id, metric]]
          : [];
      }),
    ).toEqual(
      basis === 'per_m2'
        ? [
            [range.low_fact_id, 'guide_price_low'],
            [range.high_fact_id, 'guide_price_high'],
          ]
        : [
            [range.low_fact_id, 'guide_price_low'],
            [range.published_low_fact_id, 'guide_price_low_published'],
            [range.high_fact_id, 'guide_price_high'],
            [range.published_high_fact_id, 'guide_price_high_published'],
          ],
    );
  },
);
it('T1 keeps a range beside a single and a withheld use, and accepts the old shape', () => {
  const answer = spotAnswer(AREA);
  const old = held(answer.body);
  expect(slotOf(old, 'district').ground.prices.items[0]?.fact.fact_id).toBe(
    answer.ids.price,
  );
  const range = addRange(answer);
  hereOf(answer).land_price!.withheld = [{ reason_key: 'row_withheld' }];
  const read = readPointContext(answer.body);
  expect(read.kind).toBe('held');
  if (read.kind !== 'held') return;
  expect(slotOf(read, 'district').ground.prices).toMatchObject({
    withheld: true,
    items: [{ use: 'commercial' }],
    ranges: [{ use: range.use_category, basis: range.price_basis }],
  });
});

type PriceCase = { land: Row; range: Row; high: Row; published: Row };
function priceCase(basis: 'per_ft2' | 'per_m2' = 'per_ft2') {
  const answer = spotAnswer(AREA);
  const range = addRange(answer, 'ResidentialPrices', basis);
  const find = (id: string | null) =>
    answer.book.facts.find((f) => f.fact_id === id);
  return {
    answer,
    range,
    land: hereOf(answer).land_price!,
    high: find(range.high_fact_id)!,
    published: find(range.published_high_fact_id)!,
  };
}

it('T1 refuses a one-ended range even when the list agrees with it', () => {
  const { answer, range, land } = priceCase('per_m2');
  const control = readPointContext(answer.body);
  expect((land.fact_ids as string[]).pop()).toBe(range.high_fact_id);
  Object.assign(range, { high_fact_id: null });
  expect(readPointContext(answer.body)).toEqual({
    kind: 'refused',
    reason: 'range_end',
  });
  expect(control.kind).toBe('held');
});

it.each([2023, '0000'] as const)(
  'T1 refuses an invalid common year %s even when both ends agree',
  (period) => {
    const { answer, range } = priceCase('per_m2');
    const control = readPointContext(answer.body);
    for (const fact of answer.book.facts)
      if ([range.low_fact_id, range.high_fact_id].includes(fact.fact_id))
        Object.assign(fact, { period });
    expect(readPointContext(answer.body)).toEqual({
      kind: 'refused',
      reason: 'range_fact',
    });
    expect(control.kind).toBe('held');
  },
);

const priceFaults: [string, string, (c: PriceCase) => void][] = [
  ['not a list', 'ranges_empty', ({ land }) => (land.ranges = null)],
  ['empty list', 'ranges_empty', ({ land }) => (land.ranges = [])],
  ['unknown field', 'range_shape', ({ range }) => (range.extra = true)],
  [
    'missing high field',
    'range_shape',
    ({ range }) => delete range.high_fact_id,
  ],
  [
    'unknown basis',
    'range_basis',
    ({ range }) => (range.price_basis = 'per_acre'),
  ],
  ['no use', 'range_use', ({ range }) => (range.use_category = ' ')],
  [
    'same use twice',
    'range_duplicate',
    ({ range }) => (range.use_category = 'commercial'),
  ],
  ['no lower end', 'range_end', ({ range }) => (range.low_fact_id = null)],
  ['no upper end', 'range_end', ({ range }) => (range.high_fact_id = null)],
  [
    'one end twice',
    'range_end',
    ({ range }) => (range.high_fact_id = range.low_fact_id),
  ],
  [
    'unlisted high',
    'range_ids',
    ({ land }) => (land.fact_ids as string[]).splice(3, 1),
  ],
  [
    'missing published low',
    'range_end',
    ({ range }) => (range.published_low_fact_id = null),
  ],
  [
    'missing published high',
    'range_end',
    ({ range }) => (range.published_high_fact_id = null),
  ],
  ['wrong main unit', 'range_fact', ({ high }) => (high.unit = 'qar_per_ft2')],
  [
    'wrong published unit',
    'range_fact',
    ({ published }) => (published.unit = 'qar_per_m2'),
  ],
  [
    'wrong published caveat',
    'range_fact',
    ({ published }) => (published.caveat_keys = ['calculated']),
  ],
  ['no value', 'range_fact', ({ high }) => (high.value = null)],
  ['missing conversion', 'range_fact', ({ high }) => (high.caveat_keys = [])],
  [
    'other district',
    'range_fact',
    ({ high }) =>
      (high.geography = {
        kind: 'public',
        public_code: 'district:INVENTED-away',
      }),
  ],
  [
    'other geography',
    'range_fact',
    ({ high }) => ((high.geography as Row).kind = 'national'),
  ],
  ['unknown issue', 'range_fact', ({ high }) => (high.period = 'unknown')],
  ['invalid caveats', 'range_fact', ({ high }) => (high.caveat_keys = null)],
  ['other period', 'range_fact', ({ high }) => (high.period = '2024')],
  [
    'published period',
    'range_fact',
    ({ published }) => (published.period = '2022'),
  ],
  [
    'other source',
    'range_fact',
    ({ published }) => (published.lineage_ref = 'lin_pub_parcel'),
  ],
];
it.each(priceFaults)('T1 refuses %s', (_, reason, change) => {
  const c = priceCase();
  const control = readPointContext(c.answer.body);
  change(c);
  expect(readPointContext(c.answer.body)).toEqual({ kind: 'refused', reason });
  expect(control.kind).toBe('held');
});

it.each(['published_low_fact_id', 'published_high_fact_id'] as const)(
  'T1 refuses %s for a metre pair',
  (field) => {
    const { answer, range } = priceCase('per_m2');
    const control = readPointContext(answer.body);
    range[field] = answer.ids.published;
    expect(readPointContext(answer.body)).toEqual({
      kind: 'refused',
      reason: 'range_basis',
    });
    expect(control.kind).toBe('held');
  },
);

it.each(['metre', 'foot', 'later pair', 'other table'] as const)(
  'T1 refuses exchanged end bindings or the wrong table for %s',
  async (fault) => {
    const service = placeService();
    const answer = spotAnswer(AREA);
    if (fault === 'later pair') addRange(answer);
    const range = addRange(answer, 'ResidentialPriceVillas');
    service.books.push(answer.book);
    vi.stubGlobal('fetch', service.chainFetch);
    try {
      const read = readPointContext(answer.body);
      expect(read.kind).toBe('held');
      if (read.kind !== 'held') return;
      await expect(loadPointChains(read)).resolves.toBeDefined();
      if (fault === 'other table') {
        for (const id of hereOf(answer).land_price!.fact_ids as string[]) {
          (answer.book.chains.get(id)!.lineage as Row).tableName = 'pub_parcel';
        }
      } else if (fault === 'foot') {
        [range.published_low_fact_id, range.published_high_fact_id] = [
          range.published_high_fact_id,
          range.published_low_fact_id,
        ];
      } else {
        [range.low_fact_id, range.high_fact_id] = [
          range.high_fact_id,
          range.low_fact_id,
        ];
      }
      await expect(loadPointChains(held(answer.body))).rejects.toThrow(
        /^chain_refused$/,
      );
    } finally {
      vi.unstubAllGlobals();
    }
  },
);
it.each(['missing_input', 'no_denominator', 'below_ranking_floor'] as const)(
  'T4 keeps each zone on a shared border, including %s',
  (reason) => {
    const answer = spotAnswer(AREA);
    const [first, , last] = powerAt(answer, [1.2, reason, 1.8]);
    answer.body.payload.multiple.reverse();
    const read = held(answer.body);
    const slot = slotOf(read, 'multiple');
    expect(slot?.items).toMatchObject([
      {
        outline: { featureId: 'zone:INVENTED-0' },
        fact: { fact_id: first },
        before: 2021,
        after: 2025,
      },
      { outline: { featureId: 'zone:INVENTED-1' }, fact: null, reason },
      {
        outline: { featureId: 'zone:INVENTED-2' },
        fact: { fact_id: last },
        before: 2021,
        after: 2025,
      },
    ]);
    expect(read.metrics.get(slot.items[0]!.fact!)).toBe('ranked_ratio');
  },
);

it.each(['no_zone', 'no_coverage'] as const)(
  'T4 accepts empty lists with %s',
  (state) => {
    const answer = spotAnswer(AREA);
    const payload = answer.body.payload;
    Object.assign(payload.zone, { state, outlines: [] });
    payload.multiple = [];
    expect(slotOf(held(answer.body), 'multiple')).toMatchObject({
      items: [],
      zone: { state },
    });
    payload.series.push('zone:INVENTED-away');
    expect(readPointContext(answer.body).kind).toBe('held');
    payload.here.order.pop();
    expect(readPointContext(answer.body).kind).toBe('held');
  },
);

it.each([1, 2, 3])(
  'T1 keeps the older answer with no zone rows (outline count %i)',
  (count) => {
    const answer = spotAnswer(AREA);
    const gaps = Array.from({ length: count }, () => 'missing_input' as const);
    powerAt(answer, gaps);
    const current = held(answer.body);
    expect(current.zone.outlines).toHaveLength(count);
    withoutZoneRows(answer);
    const read = readPointContext(answer.body);
    expect(read.kind, read.kind === 'refused' ? read.reason : '').toBe('held');
    expect(read).toStrictEqual({
      ...current,
      slots: current.slots.filter((slot) => slot.key !== 'multiple'),
    });
  },
);

const emptyZoneFaults: [string, string, (p: ZoneCase['payload']) => void][] = [
  [
    'one series entry',
    'zone_rows',
    (p) => p.series.push(p.zone.outlines[0]!.feature_id),
  ],
  [
    'one outline on a shared edge',
    'zone_border',
    (p) => (p.zone.shared_edge = true),
  ],
  ['no order entry', 'zone_order', (p) => p.here.order.pop()],
];

it.each(emptyZoneFaults)(
  'T2 refuses empty zone rows with %s',
  (_, reason, change) => {
    const answer = spotAnswer(AREA);
    withoutZoneRows(answer);
    change(answer.body.payload);
    expect(readPointContext(answer.body)).toEqual({ kind: 'refused', reason });
  },
);

it('T2 refuses just one row for two outlines even with an empty series', () => {
  const answer = spotAnswer(AREA);
  powerAt(answer, ['missing_input', 'missing_input']);
  answer.body.payload.series = [];
  expect(readPointContext(answer.body).kind).toBe('held');
  answer.body.payload.multiple.pop();
  expect(readPointContext(answer.body)).toEqual({
    kind: 'refused',
    reason: 'zone_rows',
  });
});

function zoneCase(missing = false) {
  const answer = spotAnswer(AREA);
  const [id] = powerAt(answer, [missing ? 'missing_input' : 1.2]);
  const payload = answer.body.payload;
  return {
    payload,
    answer,
    row: payload.multiple[0]!,
    fact: answer.book.facts.find((f) => f.fact_id === id)!,
  };
}
type ZoneCase = ReturnType<typeof zoneCase>;
const powerFaults: [string, string, (c: ZoneCase) => void][] = [
  [
    'missing order entry',
    'zone_order',
    ({ payload }) => payload.here.order.pop(),
  ],
  ['no row', 'zone_rows', ({ payload }) => payload.multiple.pop()],
  ['empty series', 'zone_membership', ({ payload }) => (payload.series = [])],
  [
    'duplicate row',
    'zone_rows',
    ({ payload, row }) => payload.multiple.push({ ...row }),
  ],
  ['unknown field', 'zone_shape', ({ row }) => (row.extra = false)],
  ['missing field', 'zone_shape', ({ row }) => delete row.year_before],
  [
    'unknown zone',
    'zone_key',
    ({ row }) => (row.zone_key = 'zone:INVENTED-away'),
  ],
  ['unknown state', 'zone_state', ({ row }) => (row.state = 'unknown')],
  [
    'reason with a figure',
    'zone_state',
    ({ row }) => (row.reason = 'missing_input'),
  ],
  [
    'non-boundary single',
    'zone_border',
    ({ payload }) => (payload.zone.shared_edge = true),
  ],
  ['missing figure', 'zone_fact', ({ row }) => (row.fact_id = null)],
  ['missing first year', 'zone_years', ({ row }) => (row.year_before = null)],
  ['wrong first year', 'zone_years', ({ row }) => (row.year_before = 2020)],
  ['wrong last year', 'zone_years', ({ row }) => (row.year_after = 2024)],
  ['last year as text', 'zone_years', ({ row }) => (row.year_after = '2025')],
  ['wrong unit', 'zone_fact', ({ fact }) => (fact.unit = 'percent')],
  ['wrong fact period', 'zone_fact', ({ fact }) => (fact.period = '2024')],
  [
    'another zone’s figure',
    'zone_fact',
    ({ fact }) => (fact.geography.public_code = 'zone:INVENTED-away'),
  ],
  [
    'wrong geography',
    'zone_fact',
    ({ fact }) => (fact.geography.kind = 'national'),
  ],
  ['no number', 'zone_fact', ({ fact }) => (fact.value = null)],
  [
    'missing caveat',
    'zone_fact',
    ({ fact }) => (fact.caveat_keys = ['calculated']),
  ],
  [
    'series object',
    'zone_series',
    ({ payload }) =>
      (payload.series as unknown[]).push({ zone_key: 'zone:INVENTED-x' }),
  ],
  [
    'repeated key',
    'zone_series',
    ({ payload }) => payload.series.push(payload.series[0]!),
  ],
  [
    'invalid zone key',
    'zone_series',
    ({ payload }) => payload.series.push('district:INVENTED-x'),
  ],
  ['empty key', 'zone_series', ({ payload }) => payload.series.push('zone:')],
  [
    'absent from series',
    'zone_membership',
    ({ payload }) => payload.series.pop(),
  ],
];

it.each(powerFaults)('T4 refuses %s', (_, reason, change) => {
  const c = zoneCase();
  expect(readPointContext(c.answer.body).kind).toBe('held');
  change(c);
  expect(readPointContext(c.answer.body)).toEqual({ kind: 'refused', reason });
});

it.each([
  ['fact_id', 'invented'],
  ['reason', 'unknown'],
  ['reason', null],
  ['year_before', 2021],
  ['year_after', 2025],
] as const)('T4 refuses %s = %s without a figure', (key, value) => {
  const { answer, row } = zoneCase(true);
  expect(readPointContext(answer.body).kind).toBe('held');
  row[key] = value;
  expect(readPointContext(answer.body)).toEqual({
    kind: 'refused',
    reason: 'zone_absence',
  });
});

it('T4 refuses an excluded zone in the series', () => {
  const { answer, row, payload } = zoneCase(true);
  payload.series.push(row.zone_key as string);
  expect(readPointContext(answer.body)).toEqual({
    kind: 'refused',
    reason: 'zone_membership',
  });
});

it('T4 refuses a repeated holding zone even when the row count matches', () => {
  const a = spotAnswer(AREA);
  powerAt(a, ['missing_input', 'missing_input']);
  const rows = a.body.payload.multiple;
  rows[1]!.zone_key = rows[0]!.zone_key;
  expect(readPointContext(a.body)).toEqual({
    kind: 'refused',
    reason: 'zone_key',
  });
});

it('T7 every generated price and zone value occurs once in its own named row', async () => {
  // Exhaust the choices of publication units for two uses, border and gaps.
  const bases = ['per_ft2', 'per_m2'] as const;
  const service = placeService();
  vi.stubGlobal('fetch', service.chainFetch);
  try {
    for (const first of bases)
      for (const second of bases)
        for (const zones of [
          [1.3],
          [1.4, 2.1],
          ['missing_input', 1.7, 2.8],
        ] as const) {
          const answer = spotAnswer(AREA);
          const pairs = [
            addRange(answer, 'INVENTED-Shops', first),
            addRange(answer, 'INVENTED-Homes', second, 20),
          ];
          const ids = powerAt(answer, zones);
          answer.body.payload.multiple.reverse();
          service.books.splice(0, service.books.length, answer.book);
          const read = readPointContext(answer.body);
          expect(read.kind).toBe('held');
          if (read.kind !== 'held') return;
          const registry = createRegistry(await loadPointChains(read));
          const show = { registry, language: 'en', onOpen: vi.fn() } as const;
          const rows = read.slots.flatMap((s) => partOf(s, show).rows);
          const table = rows.map((row) =>
            renderToStaticMarkup(createElement(Rows, { rows: [row] })),
          );
          const shown = table.flatMap((line) =>
            [
              ...line.matchAll(
                /data-fact-chip="value" data-fact-id="([^"]+)"/gu,
              ),
            ].map((match) => match[1]),
          );
          expect(shown.sort()).toEqual(read.facts.map((f) => f.fact_id).sort());
          const check = (id: string, label: string) => {
            const matches = table.filter((line) =>
              line.includes('data-fact-id="' + id + '"'),
            );
            expect(matches).toHaveLength(1);
            expect(matches[0]).toContain(label);
          };
          for (const pair of pairs) {
            for (const id of [
              pair.low_fact_id,
              pair.high_fact_id,
              pair.published_low_fact_id,
              pair.published_high_fact_id,
            ])
              if (id) check(id, pair.use_category);
          }
          ids.forEach((id, i) => {
            if (id)
              check(
                id,
                answer.body.payload.zone.outlines[i]!.name_segments[0]!.text,
              );
          });
        }
  } finally {
    vi.unstubAllGlobals();
  }
});
