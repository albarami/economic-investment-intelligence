/** Closed projections of the two place reads. Every displayed slot consumes
 * one fact. Directory membership and order are the server's decisions. */
import { formatFactValue } from '../facts/formatters';
import { createRegistry } from '../facts/registry';
import type { Fact, FactBinding, LineageRow, SourceRow } from '../facts/types';
import { arabicNameProblem, plainHoldsDigit } from '../stage/layers/checks';
import type { AttributionSource, TextSegment } from '../stage/layers/payload';
import { segmentWords } from '../stage/layers/published-name';
import {
  closed,
  FACT_KEYS,
  loadRegistryInput,
  sourceRow,
  text,
} from './release';

export const categories = {
  cafes: ['cafe', 'coffee_shop'],
  restaurants: ['restaurant', 'fast_food_restaurant'],
  food_shops: ['food_and_beverage_store', 'convenience_store', 'superstore'],
  hotels: ['hotel'],
  clothes_shops: ['fashion_and_apparel_store'],
  shopping_malls: ['shopping_mall'],
  banks: ['bank_or_credit_union'],
  pharmacies: ['pharmacy_and_drug_store'],
  gyms: ['gym'],
} as const;

export type PlaceKind = keyof typeof categories;
export type Category = (typeof categories)[PlaceKind][number];
export type Place = {
  id: string;
  name: TextSegment[];
  arabic?: TextSegment[];
  position: readonly [number, number];
  category: Category;
  listingId: string;
  distanceId: string | null;
};
export type Tally = { id: string; date: string | null };
export type District = {
  key: string;
  nameEn: string;
  nameAr: string;
  residents: { id: string; year: string; bar: number } | null;
  listed: (Tally & { bar: number }) | null;
  places: Place[];
};
type Tool = 'listed_near' | 'district_compare';
type Metric =
  | 'place_listing'
  | 'listed_place_count'
  | 'place_distance_metres'
  | 'district_residents';
const caveat = 'open_listings_incomplete';

function check(condition: unknown, reason: string): asserts condition {
  if (!condition) throw new Error(reason);
}

function list(value: unknown): unknown[] {
  check(Array.isArray(value), 'array');
  return value;
}

function same(value: unknown, wanted: readonly string[]) {
  return (
    Array.isArray(value) &&
    value.length === wanted.length &&
    wanted.every((key, index) => key === value[index])
  );
}

function dateOf(period: string) {
  if (period === 'published') return null;
  const date = period.split('.')[0]!;
  check(
    /^\d{4}-\d\d-\d\d(?:\.\d+)?$/.test(period) &&
      formatFactValue(date, 'calendar_date', 'en').ok,
    'edition',
  );
  return date;
}

/** One whole field, in the shape returned by public_layers.segments. */
function segments(value: unknown, id: string, published = true): TextSegment[] {
  const part = Array.isArray(value) ? value[0] : null;
  if (part?.kind === 'reference') {
    check(
      part.recordId === id &&
        part.referenceKind === 'published_text' &&
        (!published || formatFactValue(part.value, 'published_text', 'en').ok),
      'reference',
    );
  }
  check(
    Array.isArray(value) && value.length === 1 && !arabicNameProblem(value),
    'segments',
  );
  return value;
}

function position(value: unknown): readonly [number, number] {
  // The inclusive country frame of the Public data pack.
  check(
    Array.isArray(value) &&
      value.length === 2 &&
      Number.isFinite(value[0]) &&
      value[0] >= 50.7 &&
      value[0] <= 51.7 &&
      Number.isFinite(value[1]) &&
      value[1] >= 24.4 &&
      value[1] <= 26.2,
    'position',
  );
  return [value[0], value[1]];
}

function credit(value: unknown): AttributionSource {
  const row = closed(value, [
    'sourceId',
    'attribution',
    'publisher',
    'datasetOrPage',
    'licenceOrTerms',
    'licenceBasis',
    'termsWords',
    'termsReadOn',
    'retrievalDate',
  ]);
  const sourceId = text(row.sourceId);
  const basis = text(row.licenceBasis);
  check(
    ['dataset', 'portal_terms', 'provider_terms', 'owner_decision'].includes(
      basis,
    ) && formatFactValue(text(row.retrievalDate), 'calendar_date', 'en').ok,
    'credit_fields',
  );
  return {
    sourceId,
    attribution: segments(row.attribution, sourceId, false),
    publisher: segments(row.publisher, sourceId, false),
    datasetOrPage: text(row.datasetOrPage),
    licenceOrTerms: text(row.licenceOrTerms),
    licenceBasis: basis as SourceRow['licenceBasis'],
    termsWords: text(row.termsWords),
    termsReadOn: text(row.termsReadOn),
    retrievalDate: text(row.retrievalDate),
  };
}

function checkCredits(sources: AttributionSource[], rows: SourceRow[]) {
  const byId = new Map(sources.map((source) => [source.sourceId, source]));
  check(byId.size === sources.length, 'duplicate_source');
  for (const row of rows) {
    const item = byId.get(row.sourceId);
    check(
      item &&
        segmentWords(item.publisher) === row.publisher &&
        segmentWords(item.attribution) === row.datasetOrPage &&
        item.datasetOrPage === row.datasetOrPage &&
        item.licenceOrTerms === row.licenceOrTerms &&
        item.licenceBasis === row.licenceBasis &&
        item.termsWords === row.termsWords &&
        item.termsReadOn === row.termsReadOn &&
        item.retrievalDate === row.retrievalDate,
      'credit',
    );
  }
}

function publicFact(raw: unknown, release: string): Fact {
  const row = closed(raw, FACT_KEYS);
  const geo = closed(row.geography, ['kind', 'public_code']);
  text(geo.public_code);
  text(row.period);
  text(row.lineage_ref);
  text(row.label_ar);
  text(row.label_en);
  check(
    /^f_[0-9a-f]{32}$/.test(text(row.fact_id)) &&
      row.release_id === release &&
      geo.kind === 'public' &&
      row.provenance === 'public' &&
      same(row.input_classes, ['public']) &&
      same(row.coverage_keys, []) &&
      row.reliability === 'not_applicable',
    'metadata',
  );
  return row as unknown as Fact;
}

async function request(
  path: string,
  body?: object,
  signal?: AbortSignal,
): Promise<unknown> {
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET',
    credentials: 'same-origin',
    redirect: 'error',
    cache: 'no-store',
    signal,
    ...(body
      ? {
          body: JSON.stringify(body),
          headers: { 'content-type': 'application/json' },
        }
      : {}),
  });
  check(response.ok, 'http');
  return response.json();
}

async function card(
  tool: Tool,
  body: { kind?: PlaceKind },
  signal?: AbortSignal,
) {
  check(
    (tool === 'district_compare' && body.kind === undefined) ||
      (typeof body.kind === 'string' && Object.hasOwn(categories, body.kind)),
    'request',
  );
  const value = await request('/api/tools/' + tool, body, signal);
  const row = closed(value, [
    'tool',
    'call_id',
    'engine',
    'status',
    'release_id',
    'blocks',
    'facts',
    'payload',
    'caveat_keys',
  ]);
  check(
    row.tool === tool &&
      text(row.call_id) &&
      (row.engine === 'embedded' || row.engine === 'postgres') &&
      same(row.blocks, []),
    'tool',
  );
  const release = text(row.release_id);
  const facts = list(row.facts).map((item) => publicFact(item, release));
  check(
    facts.length
      ? row.status === 'OK' && same(row.caveat_keys, [caveat])
      : row.status === 'NO_DATA' &&
          same(row.caveat_keys, [caveat, 'missing_input']),
    'status',
  );
  const payload = closed(
    row.payload,
    tool === 'listed_near'
      ? ['entries', 'sources', 'kind', 'categories', 'edition']
      : ['entries', 'sources'],
  );
  const evidence = new Evidence(facts, release, tool, body.kind, signal);
  const sources = list(payload.sources).map(credit);
  return { payload, entries: list(payload.entries), evidence, sources };
}

type Calculation = { fact: Fact; metricKey: Metric };
type ReadContext = {
  release: string;
  tool: Tool;
  kind: PlaceKind | undefined;
  origin?: string;
  signal?: AbortSignal;
};

/** The ordinary reader deliberately rejects category and origin. Only the
 * two computed metrics here take them, on the versioned place method. */
async function calculation(
  { fact, metricKey }: Calculation,
  context: ReadContext,
) {
  const { release, tool, kind, origin, signal } = context;
  const reply = await request(
    '/api/facts/' + fact.fact_id + '/lineage',
    undefined,
    signal,
  );
  const chain = closed(reply, [
    'fact_id',
    'release_id',
    'binding',
    'lineage',
    'sources',
  ]);
  const binding = closed(chain.binding, [
    'metricKey',
    'presentation',
    'qualifiers',
  ]);
  check(
    chain.fact_id === fact.fact_id &&
      chain.release_id === release &&
      binding.metricKey === metricKey &&
      binding.presentation === 'ordinary',
    'binding',
  );
  const distance = metricKey === 'place_distance_metres';
  const qualifiers = closed(
    binding.qualifiers,
    distance ? ['category', 'origin'] : ['category'],
  );
  check(
    qualifiers.category === kind && (!distance || qualifiers.origin === origin),
    'qualifiers',
  );
  const row = closed(chain.lineage, [
    'lineageId',
    'releaseId',
    'tableName',
    'method',
    'methodVersion',
    'sourceIds',
    'inputClasses',
  ]);
  const sources = list(chain.sources).map(sourceRow);
  const ids = sources.map((source) => source.sourceId);
  check(
    row.lineageId === fact.lineage_ref &&
      row.releaseId === release &&
      row.tableName === 'pub_place' &&
      row.method === 'eii_product.tools.place_reads.' + tool &&
      row.methodVersion === 'place-reads-v1' &&
      same(row.inputClasses, ['public']) &&
      ids.length &&
      new Set(ids).size === ids.length &&
      same(row.sourceIds, ids),
    'lineage',
  );
  return { sources, lineage: row as unknown as LineageRow, qualifiers };
}

/** Load each distinct chain once within this answer. Nothing survives a turn. */
async function registryFor(
  used: Map<Fact, Metric>,
  context: ReadContext,
  credits: AttributionSource[],
) {
  const groups = new Map<Fact, { key: string; metricKey: Metric }>();
  const computed = new Map<string, Calculation[]>();
  for (const [fact, metricKey] of used) {
    const key = JSON.stringify([fact.lineage_ref, metricKey]);
    if (metricKey === 'place_listing' || metricKey === 'district_residents') {
      groups.set(fact, { key, metricKey });
    } else {
      const members = computed.get(key) ?? [];
      members.push({ fact, metricKey });
      computed.set(key, members);
    }
  }
  const input = await loadRegistryInput([...groups.keys()], groups);
  check(input.releases[0]?.releaseId === context.release, 'release');
  const rows = [...input.sources];
  const facts: FactBinding[] = [...input.facts];
  const lineages = [...input.lineages];
  for (const members of computed.values()) {
    const chain = await calculation(members[0]!, context);
    rows.push(...chain.sources);
    for (const { fact, metricKey } of members) {
      facts.push({
        fact,
        metricKey,
        presentation: 'ordinary',
        qualifiers: chain.qualifiers,
      });
      lineages.push({ ...chain.lineage, factId: fact.fact_id });
    }
  }
  const sources = new Map<string, SourceRow>();
  for (const source of rows) {
    check(/^[a-f0-9]{64}$/.test(source.sha256), 'hash');
    const prior = sources.get(source.sourceId);
    check(
      !prior || JSON.stringify(prior) === JSON.stringify(source),
      'source_conflict',
    );
    sources.set(source.sourceId, source);
  }
  const all = [...sources.values()];
  checkCredits(credits, all);
  // District geometry also has its own credits when no measure is available.
  check(
    context.tool !== 'listed_near' || credits.length === all.length,
    'credit_set',
  );
  const registry = createRegistry({ ...input, sources: all, facts, lineages });
  for (const { fact, metricKey, qualifiers } of facts) {
    const item = registry.resolve(fact.fact_id);
    const table =
      metricKey === 'district_residents' ? 'pub_census_district' : 'pub_place';
    check(
      item.status === 'ready' &&
        item.display === 'value' &&
        item.table.tableName === table &&
        (!groups.has(fact) || !Object.keys(qualifiers ?? {}).length),
      'source_table',
    );
  }
  return registry;
}

class Evidence {
  private remaining = new Map<string, Fact>();
  private used = new Map<Fact, Metric>();
  private names = new Map<string, Fact>();
  private ids = new Set<string>();
  readonly context: ReadContext;

  constructor(
    facts: Fact[],
    release: string,
    tool: Tool,
    kind?: PlaceKind,
    signal?: AbortSignal,
  ) {
    this.context = { release, tool, kind, signal };
    for (const fact of facts) {
      check(!this.remaining.has(fact.fact_id), 'duplicate_fact');
      this.remaining.set(fact.fact_id, fact);
      if (fact.unit === 'published_text' || fact.unit === 'calendar_date')
        this.names.set(fact.geography.public_code!, fact);
    }
  }

  private take(id: unknown, metric: Metric) {
    const fact = this.remaining.get(text(id));
    check(fact, 'fact');
    this.remaining.delete(fact.fact_id);
    this.used.set(fact, metric);
    return fact;
  }

  measure(id: unknown, metric: Metric, code: string, period?: string) {
    const fact = this.take(id, metric);
    const distance = metric === 'place_distance_metres';
    check(fact.geography.public_code === code, 'geography');
    check(period === undefined || fact.period === period, 'period');
    check(
      fact.unit === (distance ? 'metres' : 'count') &&
        typeof fact.value === 'number' &&
        Number.isSafeInteger(fact.value) &&
        fact.value >= 0 &&
        fact.evidence_status === (distance ? 'inferred' : 'observed') &&
        same(fact.caveat_keys, metric === 'district_residents' ? [] : [caveat]),
      'measure',
    );
    return fact;
  }

  count(id: unknown, code: string, size: number, period?: string) {
    const fact = this.measure(id, 'listed_place_count', code, period);
    check(fact.value === size, 'total');
    return { id: fact.fact_id, date: dateOf(fact.period), period: fact.period };
  }

  place(raw: unknown, kind: PlaceKind, distancePeriod?: string): Place {
    const row = closed(raw, [
      'entry',
      'id',
      'name_segments',
      'name_ar',
      'category',
      'position',
      'status',
      ...(distancePeriod ? ['fact_id'] : []),
    ]);
    const id = text(row.id);
    check(
      row.entry === 'place' &&
        row.status === 'OK' &&
        /^[A-Za-z0-9][A-Za-z0-9-]*$/.test(id) &&
        categories[kind].some((category) => category === row.category),
      'place',
    );
    check(!this.ids.has(id), 'duplicate_place');
    this.ids.add(id);
    const code = 'place:' + id;
    const name = segments(row.name_segments, id);
    const arabic = row.name_ar === null ? undefined : segments(row.name_ar, id);
    const listing = this.names.get(code);
    check(
      listing &&
        listing.evidence_status === 'observed' &&
        listing.period === 'published' &&
        same(listing.caveat_keys, []) &&
        formatFactValue(listing.value, listing.unit, 'en').ok &&
        (name[0]?.kind === 'reference'
          ? listing.unit === 'published_text' && listing.value === name[0].value
          : listing.unit === 'calendar_date'),
      'listing',
    );
    this.take(listing.fact_id, 'place_listing');
    const distanceId = distancePeriod
      ? this.measure(row.fact_id, 'place_distance_metres', code, distancePeriod)
          .fact_id
      : null;
    return {
      id,
      name,
      arabic,
      position: position(row.position),
      category: row.category as Category,
      listingId: listing.fact_id,
      distanceId,
    };
  }

  registry(sources: AttributionSource[]) {
    check(!this.remaining.size, 'unused_fact');
    return registryFor(this.used, this.context, sources);
  }
}

function absent(raw: unknown) {
  return (
    typeof raw === 'object' &&
    raw !== null &&
    'status' in raw &&
    raw.status === 'NO_DATA'
  );
}

function missing(raw: unknown, count = false) {
  const row = closed(raw, [
    'status',
    'reason_key',
    ...(count ? ['entry'] : []),
  ]);
  check(
    row.reason_key === 'missing_input' && (!count || row.entry === 'count'),
    'missing',
  );
}

async function areaOrigin(areaId: string) {
  const bytes = await crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(areaId),
  );
  return Array.from(new Uint8Array(bytes), (byte) =>
    byte.toString(16).padStart(2, '0'),
  ).join('');
}

export async function loadListedNear(
  areaId: string,
  kind: PlaceKind,
  point = true,
  signal?: AbortSignal,
) {
  check(typeof areaId === 'string' && areaId.trim(), 'area');
  const body = { kind, area_id: areaId };
  const { evidence, payload, entries, sources } = await card(
    'listed_near',
    body,
    signal,
  );
  check(
    payload.kind === kind && same(payload.categories, categories[kind]),
    'kind',
  );
  const [first, ...members] = entries;
  check(first, 'count');
  let count: Tally | null = null;
  let places: Place[] = [];
  if (absent(first)) {
    missing(first, true);
    check(
      !members.length && payload.edition === null && !sources.length,
      'missing_directory',
    );
  } else {
    const row = closed(first, ['entry', 'status', 'fact_id']);
    check(row.entry === 'count' && row.status === 'OK', 'count');
    const period =
      payload.edition === null ? 'published' : text(payload.edition);
    dateOf(period);
    const origin = await areaOrigin(areaId);
    evidence.context.origin = origin;
    count = evidence.count(
      row.fact_id,
      'feature:listed-' + origin,
      members.length,
      period,
    );
    places = members.map((member) =>
      evidence.place(member, kind, point ? period : undefined),
    );
  }
  return { count, places, sources, registry: await evidence.registry(sources) };
}

function bar(raw: unknown, census: boolean) {
  const row = closed(raw, [
    'status',
    'fact_id',
    'bar',
    ...(census ? ['period'] : []),
  ]);
  check(row.status === 'OK', 'measure_status');
  check(
    typeof row.bar === 'number' &&
      Number.isInteger(row.bar) &&
      row.bar >= 0 &&
      row.bar <= 1000,
    'bar',
  );
  return { id: row.fact_id, period: row.period, bar: row.bar };
}

function census(raw: unknown, code: string, evidence: Evidence) {
  if (absent(raw)) {
    missing(raw);
    return null;
  }
  const { id, period, bar: length } = bar(raw, true);
  const year = text(period);
  check(formatFactValue(year, 'calendar_year', 'en').ok, 'year');
  const fact = evidence.measure(id, 'district_residents', code, year);
  return { id: fact.fact_id, year, bar: length };
}

function district(
  raw: unknown,
  key: string,
  evidence: Evidence,
  kind?: PlaceKind,
) {
  const row = closed(raw, [
    'entry',
    'district_key',
    'name_en',
    'name_ar',
    'residents',
    ...(kind ? ['listed', 'members'] : []),
  ]);
  check(row.district_key === key, 'order');
  const nameEn = text(row.name_en);
  const nameAr = text(row.name_ar);
  check(
    row.entry === 'district' &&
      !plainHoldsDigit(nameEn) &&
      !plainHoldsDigit(nameAr),
    'district',
  );
  const code = 'district:' + key;
  const residents = census(row.residents, code, evidence);
  const base = { key, nameEn, nameAr, residents, listed: null, places: [] };
  if (!kind) return base;
  const members = list(row.members);
  if (absent(row.listed)) {
    missing(row.listed);
    check(!members.length, 'missing_members');
    return base;
  }
  const { id, bar: length } = bar(row.listed, false);
  const listed = { ...evidence.count(id, code, members.length), bar: length };
  return {
    ...base,
    listed,
    places: members.map((member) => evidence.place(member, kind)),
  };
}

export async function loadDistrictCompare(
  keys: readonly string[],
  kind?: PlaceKind,
  signal?: AbortSignal,
) {
  check(
    Array.isArray(keys) &&
      keys.length >= 1 &&
      keys.length <= 4 &&
      keys.every((key) => typeof key === 'string' && key.trim()) &&
      new Set(keys).size === keys.length,
    'districts',
  );
  const body = { districts: keys, ...(kind === undefined ? {} : { kind }) };
  const { evidence, entries, sources } = await card(
    'district_compare',
    body,
    signal,
  );
  check(
    entries.length === keys.length || (!entries.length && !sources.length),
    'district_count',
  );
  check(!entries.length || sources.length > 0, 'district_credit');
  const districts = entries.map((entry, index) =>
    district(entry, keys[index]!, evidence, kind),
  );
  check(
    districts.every((d) => d.listed?.period === districts[0]?.listed?.period),
    'edition_mismatch',
  );
  return { districts, sources, registry: await evidence.registry(sources) };
}
