/** Closed market and population questions. A bar is already scaled by the read. */
import { formatFactValue } from '../facts/formatters';
import { createRegistry, type FactRegistry } from '../facts/registry';
import type {
  Fact,
  FactBinding,
  LineageRow,
  SourceRow,
  ReleaseTable,
} from '../facts/types';
import { sha256 } from './digest';
import { editionFetch } from './edition';
import {
  closed,
  FACT_KEYS,
  readReleaseSummary,
  lineageSource,
  text,
} from './release';

export const activities = {
  medical_equipment: ['4649501', '4773032'],
  food_shops: ['745870'],
  cafes: ['5630111', '1000145'],
  restaurants: ['5610101'],
} as const;
const titles = {
  '4649501': 'التجارة في الاجهزة الطبية',
  '4773032': 'التجارة في المعدات الطبية',
  '745870': 'ادارة وتشغيل متاجر هايبرماركت',
  '5630111': 'تقديم المشروبات الساخنة و الباردة',
  '1000145': 'مقهى (تقديم المشروبات الساخنة)',
  '5610101': 'مطعم',
} as const;
export const municipalities = {
  '1': 'doha',
  '2': 'rayyan',
  '3': 'wakrah',
  '4': 'umm_salal',
  '5': 'daayen',
  '6': 'khor',
  '7': 'shamal',
  '8': 'shahaniya',
} as const;
export type Municipality = keyof typeof municipalities;
export type Trade = keyof typeof activities;
export type Indicator = 'occupancy' | 'adr' | 'revpar';
export type Goods = 'medical_equipment';
export type Activity = keyof typeof titles;
type Available = { status: 'OK'; fact_id: string };
type Absent<R extends string = never> = {
  status: 'NO_DATA';
  reason_key: 'chain_refused' | R;
};
type Amount = (Available & { exact_fact_id: string; bar: number }) | Absent;
export type Year = { period: string } & (
  | ({ kind: 'year' } & Amount)
  | {
      kind: 'partial';
      status: 'NO_DATA';
      reason_key: 'period_incomplete';
      first: string;
      last: string;
    }
);
export type Origin = { period: string } & (
  { kind: 'origin'; origin: string } | { kind: 'others' }
) &
  Amount;
export type Licence = {
  kind: 'licences';
  activity_code: Activity;
  name_ar: string;
  municipality_code: Municipality;
} & (Available | Absent<'not_published'>);
export type Month = { kind: 'month'; period: string; star_class: string } & (
  (Available & { bar: number }) | Absent<'missing_input'>
);
export type Facility = {
  kind: 'facilities';
  period: string;
  municipality_code: Municipality;
  facility_type: 'Hotels' | 'Hotel Apartments';
} & (Available | Absent);
export type Imports = {
  goods: Goods;
  headings: string[];
  period: string;
  entries: (Year | Origin)[];
};
export type Licences = { trade: Trade; period: string; entries: Licence[] };
export type Hotels = { indicator: Indicator; entries: (Facility | Month)[] };
export type Retries = ReadonlyMap<string, () => void>;
export type MarketAnswer<T> = {
  payload: T | null;
  registry: FactRegistry;
  /** Present only while a residents card is waiting for chains. */
  retries?: Retries;
};
export type ResidentProgress<T> = {
  signal: AbortSignal;
  show: (answer: MarketAnswer<T>) => void;
  visible: () => ReadonlySet<string>;
};
type Tool =
  | 'imports_sheet'
  | 'licence_table'
  | 'hotel_sheet'
  | 'licence_changes'
  | 'residents_sheet'
  | 'transit_sheet'
  | 'business_size_sheet'
  | 'visits_sheet'
  | 'pay_sheet';
type Fields = Record<string, unknown>;
export type Claim = {
  id: string;
  period: string;
  unit: string;
  table: string;
  metric: string;
  qualifiers: Record<string, string>;
  town?: string;
  /** A venue key of the visits card; geography is `place:` plus this key. */
  place?: string;
  caveats?: readonly string[];
  /** A release table can cover several publications. */
  source?:
    | 'wage_occ'
    | 'wage_act'
    | 'transit_monthly'
    | 'sec_hr_size'
    | 'visits_phcc/phcc-patient-visits-by-health-center-and-region'
    | 'visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum';
};
export type Claims = Claim[];
export const YEAR = /^[1-9][0-9]{3}$/;
export const MONTH = /^[1-9][0-9]{3}-(0[1-9]|1[0-2])$/;

export function check(ok: unknown, reason: string): asserts ok {
  if (!ok) throw new Error(reason);
}
export function same(a: unknown, b: unknown) {
  return JSON.stringify(a) === JSON.stringify(b);
}

const dimensions = {
  year: ['period'],
  partial: ['period', 'first', 'last'],
  origin: ['period', 'origin'],
  others: ['period'],
  licences: ['activity_code', 'municipality_code', 'name_ar'],
  month: ['period', 'star_class'],
  facilities: ['period', 'municipality_code', 'facility_type'],
};
type Kind = keyof typeof dimensions;

/** Check the exact wire variant before narrowing it for a specific card. */
function rows(raw: unknown, kinds: readonly Kind[]) {
  check(Array.isArray(raw), 'entries');
  const seen = new Set<string>();
  return raw.map((value: Fields) => {
    const kind = value?.kind as Kind;
    check(kinds.includes(kind), 'kind');
    const fields = ['kind', 'status', ...dimensions[kind]];
    check(value.status === 'OK' || value.status === 'NO_DATA', 'row_status');
    if (value.status === 'NO_DATA' || kind === 'partial') {
      closed(value, [...fields, 'reason_key']);
      const valid =
        value.reason_key === 'chain_refused' ||
        (kind === 'licences' && value.reason_key === 'not_published') ||
        (kind === 'month' && value.reason_key === 'missing_input');
      check(kind === 'partial' || valid, 'reason');
    } else {
      const chart = kind !== 'facilities' && kind !== 'licences';
      closed(value, [
        ...fields,
        'fact_id',
        ...(chart ? ['bar'] : []),
        ...(chart && kind !== 'month' ? ['exact_fact_id'] : []),
      ]);
      check(
        !chart ||
          (typeof value.bar === 'number' &&
            Number.isInteger(value.bar) &&
            value.bar >= 0 &&
            value.bar <= 1000),
        'bar',
      );
    }
    const key = JSON.stringify([
      kind === 'partial' ? 'year' : kind,
      value.period,
      value.origin,
      value.activity_code,
      value.municipality_code,
      value.star_class,
      value.facility_type,
    ]);
    check(!seen.has(key), 'duplicate_row');
    seen.add(key);
    return value;
  });
}

function importsPayload(raw: unknown, goods: Goods, claims: Claims): Imports {
  const payload = closed(raw, ['goods', 'period', 'headings', 'entries']);
  check(payload.goods === goods, 'goods');
  check(
    same(payload.headings, ['9018', '9019', '9020', '9021', '9022']),
    'headings',
  );
  const entries = rows(payload.entries, [
    'year',
    'partial',
    'origin',
    'others',
  ]) as (Year | Origin)[];
  const last = entries.filter((row) => row.kind === 'year').at(-1);
  check(payload.period === (last?.period ?? ''), 'last_year');
  for (const row of entries) {
    const { period } = row;
    check(typeof period === 'string' && YEAR.test(period), 'year');
    if (row.kind === 'partial') {
      check(
        row.status === 'NO_DATA' &&
          row.reason_key === 'period_incomplete' &&
          typeof row.first === 'string' &&
          typeof row.last === 'string' &&
          MONTH.test(row.first) &&
          MONTH.test(row.last) &&
          row.first.startsWith(period) &&
          row.last.startsWith(period) &&
          row.first <= row.last,
        'partial',
      );
      continue;
    }
    const qualifiers: Record<string, string> = { goods };
    if (row.kind !== 'year') {
      check(period === payload.period, 'origin_period');
      check(
        row.kind === 'others' ||
          (typeof row.origin === 'string' && /^[A-Z]{3}$/.test(row.origin)),
        'origin',
      );
      qualifiers.origin = row.kind === 'others' ? 'others' : row.origin;
    }
    if (row.status === 'OK') {
      const base = { period, table: 'pub_customs_import' };
      claims.push({
        ...base,
        id: text(row.exact_fact_id),
        metric: 'customs_import_qar',
        unit: 'qar',
        qualifiers,
      });
      claims.push({
        ...base,
        id: text(row.fact_id),
        metric: 'customs_import_million',
        unit: 'qar_million',
        qualifiers: { goods, measure: 'million', ...qualifiers },
      });
    }
  }
  return {
    goods,
    period: payload.period,
    headings: payload.headings as string[],
    entries,
  };
}

function municipality(code: string) {
  check(
    typeof code === 'string' && Object.hasOwn(municipalities, code),
    'municipality',
  );
  return code;
}

function licencePayload(
  raw: unknown,
  trade: Trade,
  selection: Municipality | undefined,
  claims: Claims,
): Licences {
  const payload = closed(raw, ['trade', 'period', 'entries']);
  check(payload.trade === trade, 'trade');
  const entries = rows(payload.entries, ['licences']) as Licence[];
  const period = payload.period;
  check(
    typeof period === 'string' &&
      (MONTH.test(period) ||
        (period === '' &&
          entries.every(
            (r) => r.status === 'NO_DATA' && r.reason_key === 'not_published',
          ))),
    'reference_month',
  );
  for (const row of entries) {
    const code = row.activity_code;
    const town = municipality(row.municipality_code);
    check(!selection || selection === town, 'selection');
    check(
      activities[trade].some((activity) => activity === code),
      'activity',
    );
    check(
      row.name_ar === titles[code] ||
        (row.status === 'NO_DATA' &&
          row.reason_key === 'not_published' &&
          row.name_ar === ''),
      'title',
    );
    if (row.status === 'OK')
      claims.push({
        id: text(row.fact_id),
        period,
        table: 'pub_licence_active',
        metric: 'active_count',
        unit: 'count',
        town,
        qualifiers: { activity: code },
      });
  }
  return { trade, period, entries };
}

function hotelPayload(
  raw: unknown,
  indicator: Indicator,
  claims: Claims,
): Hotels {
  const payload = closed(raw, ['indicator', 'entries']);
  check(payload.indicator === indicator, 'indicator');
  const entries = rows(payload.entries, ['month', 'facilities']) as (
    Month | Facility
  )[];
  let year: string | undefined;
  for (const row of entries) {
    const { period } = row;
    if (row.kind === 'month') {
      check(typeof period === 'string' && MONTH.test(period), 'month');
      check(
        typeof row.star_class === 'string' &&
          row.star_class.trim() !== '' &&
          row.star_class.length <= 120,
        'class',
      );
      if (row.status === 'OK')
        claims.push({
          id: text(row.fact_id),
          period,
          table: 'pub_hotel_monthly',
          metric: 'hotel_' + indicator,
          unit: indicator === 'occupancy' ? 'percent' : 'qar',
          qualifiers: { indicator, star_class: row.star_class },
        });
    } else {
      year ??= period;
      check(
        typeof period === 'string' && YEAR.test(period) && year === period,
        'facility_year',
      );
      check(
        row.facility_type === 'Hotels' ||
          row.facility_type === 'Hotel Apartments',
        'facility',
      );
      const town = municipality(row.municipality_code);
      if (row.status === 'OK')
        claims.push({
          id: text(row.fact_id),
          period,
          table: 'pub_hotels_municipality',
          metric: 'facilities',
          unit: 'count',
          town,
          qualifiers: { facility_type: row.facility_type },
        });
    }
  }
  return { indicator, entries };
}

function validAmount(v: number, { metric, unit }: Claim) {
  if (metric === 'transit_users_change' || metric === 'venue_visits_change')
    return Number.isSafeInteger(v) && v >= -100;
  if (
    [
      'residents_share',
      'size_employees_share',
      'size_establishments_share',
    ].includes(metric) &&
    v > 100
  )
    return false;
  // Public customs amounts and hotel measures have at most two places.
  // Survey shares and employees per establishment are in tenths.
  const tenths =
    unit === 'qar_million' ||
    metric === 'residents_share' ||
    (metric.startsWith('size_') && unit !== 'count');
  return (
    (tenths ? /^\d+(\.\d)?$/ : /^\d+(\.\d{1,2})?$/).test(String(v)) &&
    (!['count', 'qar_per_month'].includes(unit) || Number.isSafeInteger(v))
  );
}

/**
 * DAT-93. The entry binding omits goods, measure, indicator and the "others"
 * qualifier. Verify the full selection on every ID before sharing a table
 * chain. Fields below and the constructed qualifiers are in sorted key order.
 */
function verifyFact(fact: Fact, claim: Claim, releaseId: string) {
  check(fact.release_id === releaseId, 'fact_release');
  check(fact.period === claim.period, 'fact_period');
  check(fact.unit === claim.unit, 'fact_unit');
  const v = fact.value;
  check(
    typeof v === 'number' && Number.isFinite(v) && validAmount(v, claim),
    'fact_value',
  );
  const geography = claim.place
    ? { kind: 'public', public_code: 'place:' + claim.place }
    : claim.town
      ? { kind: 'public', public_code: 'municipality:' + claim.town }
      : { kind: 'national' };
  const geo = fact.geography;
  check(
    geo?.kind === geography.kind &&
      geo.public_code === geography.public_code &&
      Object.keys(geo).length === Object.keys(geography).length,
    'geography',
  );
  const label = (s: string) =>
    typeof s === 'string' && s.trim() !== '' && !/\p{Nd}/u.test(s);
  check(
    fact.provenance === 'public' &&
      same(fact.input_classes, ['public']) &&
      fact.evidence_status === 'observed' &&
      fact.reliability === 'not_applicable' &&
      same(fact.coverage_keys, []) &&
      same(
        fact.caveat_keys,
        claim.caveats ??
          (claim.table === 'pub_customs_import' ? ['calculated'] : []),
      ) &&
      label(fact.label_en) &&
      label(fact.label_ar) &&
      typeof fact.lineage_ref === 'string' &&
      /^lin_[a-z0-9_]+$/.test(fact.lineage_ref),
    'fact_fields',
  );
  const identity = {
    geography,
    metric_key: claim.metric,
    period: claim.period,
    qualifiers: claim.qualifiers,
    release_id: releaseId,
  };
  const id = 'f_' + sha256(JSON.stringify(identity)).slice(0, 32);
  check(claim.id === id, 'identity');
}

type Group = { lineage: LineageRow; sources: SourceRow[] };
const unanswered = Symbol('unanswered');
async function read(
  path: string,
  body?: object,
  signal?: AbortSignal,
  individual = false,
): Promise<unknown> {
  signal?.throwIfAborted();
  const options: RequestInit = body
    ? {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(body),
      }
    : { method: 'GET' };
  const response = await editionFetch(path, {
    ...options,
    ...(signal && { signal }),
    credentials: 'same-origin',
    redirect: 'error',
  }).catch((error: unknown) => {
    // A failed fetch has no response. Edition refusals and errors decoding
    // a response must never qualify for the visitor's retry.
    if (individual && error instanceof TypeError) throw unanswered;
    throw error;
  });
  check(response.ok && (!individual || response.status === 200), 'transport');
  return response.json();
}

/** The server projects only entry fields on a lineage binding. */
function entryFields({
  qualifiers: q,
  period,
  metric,
}: Claim): Record<string, string> {
  if (q.table_code || q.mode) return { ...q, period };
  if (metric === 'venue_visits' || metric === 'venue_visits_change') {
    check(q.indicator, 'binding');
    return { indicator: q.indicator, period };
  }
  if (q.source_table || q.series) return q;
  if (q.origin && q.origin !== 'others') return { origin: q.origin };
  if (q.star_class) return { star_class: q.star_class };
  if (q.activity) return { activity: q.activity };
  if (q.facility_type) return { facility_type: q.facility_type };
  return {};
}

function sameFields(raw: unknown, fields: Record<string, string>) {
  return (
    raw !== null &&
    typeof raw === 'object' &&
    !Array.isArray(raw) &&
    Object.keys(raw).length === Object.keys(fields).length &&
    Object.entries(fields).every(
      ([key, value]) => (raw as Fields)[key] === value,
    )
  );
}

async function groupFor(
  fact: Fact,
  claim: Claim,
  individual = false,
  signal?: AbortSignal,
): Promise<Group> {
  const chain = closed(
    await read(
      '/api/facts/' + claim.id + '/lineage',
      undefined,
      signal,
      individual,
    ),
    ['fact_id', 'release_id', 'binding', 'lineage', 'sources'],
  );
  check(
    chain.fact_id === claim.id && chain.release_id === fact.release_id,
    'chain_identity',
  );
  const binding = closed(chain.binding, [
    'metricKey',
    'presentation',
    'qualifiers',
  ]);
  check(
    binding.metricKey === claim.metric &&
      binding.presentation === 'ordinary' &&
      (claim.caveats
        ? sameFields(binding.qualifiers, entryFields(claim))
        : same(binding.qualifiers, entryFields(claim))),
    'binding',
  );
  const row = closed(chain.lineage, [
    'lineageId',
    'releaseId',
    'tableName',
    'method',
    'methodVersion',
    'inputClasses',
    'sourceIds',
  ]);
  check(
    row.lineageId === fact.lineage_ref &&
      row.releaseId === fact.release_id &&
      row.tableName === claim.table &&
      same(row.inputClasses, ['public']),
    'lineage',
  );
  const sources = Array.isArray(chain.sources)
    ? chain.sources.map(lineageSource)
    : [];
  const sourceIds = Array.isArray(row.sourceIds) ? row.sourceIds.map(text) : [];
  check(!claim.source || same(sourceIds, [claim.source]), 'pay_source');
  check(
    sources.length &&
      sourceIds.length === sources.length &&
      sources.every((source, i) =>
        individual
          ? source.sourceId === sourceIds[i]
          : sourceIds.includes(source.sourceId),
      ) &&
      new Set(sources.map((s) => s.sourceId)).size === sources.length &&
      new Set(sourceIds).size === sourceIds.length &&
      sources.every(
        (source) =>
          /^[0-9a-f]{64}$/.test(source.sha256) &&
          formatFactValue(
            source.retrievalDate,
            'calendar_date',
            'en',
            'reference',
          ).ok,
      ),
    'sources',
  );
  return {
    lineage: {
      lineageId: fact.lineage_ref,
      releaseId: fact.release_id,
      tableName: claim.table,
      method: text(row.method),
      methodVersion: text(row.methodVersion),
      sourceIds,
      inputClasses: ['public'],
    },
    sources,
  };
}

type Progress = {
  signal: AbortSignal;
  visible: () => ReadonlySet<string>;
  show: (registry: FactRegistry, retries: Retries) => void;
};

type Item = { claim: Claim; fact: Fact };
const chainLimit = 4;

/** A retry joins the same queue and consumes one of the same four slots. */
function readEach(
  items: Item[],
  accept: (item: Item, group: Group) => void,
  publish: (retries: Retries) => void,
  progress?: Progress,
) {
  const signal = progress?.signal;
  signal?.throwIfAborted();
  const visible = progress?.visible();
  const queue = [
    ...items.filter(({ claim }) => visible?.has(claim.id)),
    ...items.filter(({ claim }) => !visible?.has(claim.id)),
  ];
  const retries = new Map<string, () => void>();
  let active = 0;
  let stopped = false;
  return new Promise<void>((resolve, reject) => {
    function stop(error: unknown) {
      stopped = true;
      signal?.removeEventListener('abort', leave);
      reject(error);
    }
    function leave() {
      stop(signal?.reason);
    }
    function pump() {
      while (queue.length && active < chainLimit) {
        const item = queue.shift()!;
        active++;
        void request(item).catch(stop);
      }
    }
    async function request(item: Item) {
      try {
        const group = await groupFor(item.fact, item.claim, true, signal);
        if (stopped) return;
        accept(item, group);
      } catch (error) {
        if (stopped) return;
        if (error !== unanswered || !progress) {
          stop(error === unanswered ? new Error('transport') : error);
          return;
        }
        retries.set(item.claim.id, () => {
          if (stopped || !retries.delete(item.claim.id)) return;
          queue.unshift(item);
          publish(new Map(retries));
          pump();
        });
      }
      active--;
      if (!active && !queue.length && !retries.size) {
        signal?.removeEventListener('abort', leave);
        resolve();
      } else {
        publish(new Map(retries));
        pump();
      }
    }
    signal?.addEventListener('abort', leave);
    pump();
  });
}

/** A table may cite different files for different resident figures. All
 * the other lineage fields and every repeated source record must agree. */
function evidence(individual: boolean) {
  const byLineage = new Map<string, LineageRow>();
  const sources = new Map<string, SourceRow>();
  function remember(key: string, group: Group) {
    const lineage = individual
      ? { ...group.lineage, sourceIds: [] }
      : group.lineage;
    const previousLineage = byLineage.get(key);
    check(
      !previousLineage || same(previousLineage, lineage),
      'lineage_conflict',
    );
    byLineage.set(key, lineage);
    for (const source of group.sources) {
      const previous = sources.get(source.sourceId);
      check(!previous || same(previous, source), 'source_conflict');
      sources.set(source.sourceId, source);
    }
  }
  return { sources, remember };
}

async function registryFor(
  raw: unknown[],
  claims: Claims,
  releaseId: string,
  individual: boolean,
  progress?: Progress,
) {
  const byId = new Map<string, Fact>();
  for (const value of raw) {
    const f = closed(value, FACT_KEYS) as unknown as Fact;
    check(!byId.has(f.fact_id), 'duplicate_fact');
    byId.set(f.fact_id, f);
  }
  const facts: FactBinding[] = [];
  const used = new Set<string>();
  function bind(claim: Claim) {
    check(!used.has(claim.id), 'reused_fact');
    used.add(claim.id);
    const fact = byId.get(claim.id);
    check(fact, 'missing_fact');
    verifyFact(fact, claim, releaseId);
    facts.push({
      fact,
      metricKey: claim.metric,
      presentation: 'ordinary',
      ...(claim.metric === 'venue_visits' ||
      claim.metric === 'venue_visits_change'
        ? {
            qualifiers: {
              indicator: claim.qualifiers.indicator,
              period: claim.period,
            },
          }
        : {}),
    });
    return { claim, fact };
  }

  const { sources, remember } = evidence(individual);
  const lineages = new Map<string, LineageRow>();
  function snapshot(tables: ReleaseTable[], partial = false) {
    const bindings = partial
      ? facts.map((binding) =>
          lineages.has(binding.fact.fact_id)
            ? binding
            : { ...binding, loading: true },
        )
      : facts;
    const registry = createRegistry({
      facts: bindings,
      lineages: [...lineages.values()],
      tables,
      sources: [...sources.values()],
      releases: [{ releaseId }],
    });
    check(
      bindings.every(
        ({ fact, loading }) =>
          loading || registry.resolve(fact.fact_id).status === 'ready',
      ),
      'unresolved',
    );
    return registry;
  }

  const items = individual ? claims.map(bind) : [];
  if (individual) {
    check(byId.size === claims.length, 'unused_fact');
    if (items.length) progress?.show(snapshot([], true), new Map());
  }
  const { releaseId: mounted, tables } = readReleaseSummary(
    await read('/api/release', undefined, progress?.signal),
  );
  check(releaseId === mounted, 'mounted_release');
  if (items.length) {
    let current: FactRegistry | undefined;
    await readEach(
      items,
      ({ claim, fact }, group) => {
        remember(fact.lineage_ref, group);
        lineages.set(claim.id, { ...group.lineage, factId: claim.id });
        current = snapshot(tables, true);
      },
      (retries) => progress?.show(current ?? snapshot(tables, true), retries),
      progress,
    );
    return snapshot(tables);
  }

  const groups = new Map<string, Group>();
  for (const claim of claims) {
    const { fact } = bind(claim);
    const chainKey = claim.source
      ? fact.lineage_ref + ':' + claim.source
      : fact.lineage_ref;
    const key =
      claim.source === 'transit_monthly' ||
      claim.source === 'sec_hr_size' ||
      claim.table === 'pub_venue_visits'
        ? claim.id
        : claim.metric + ':' + chainKey;
    let group = groups.get(key);
    if (!group) {
      group = await groupFor(fact, claim);
      remember(chainKey, group);
      groups.set(key, group);
    }
    lineages.set(claim.id, { ...group.lineage, factId: claim.id });
  }
  check(byId.size === claims.length, 'unused_fact');
  return snapshot(tables);
}

export async function load<T extends { entries: unknown[] }>(
  tool: Tool,
  args: object,
  parse: (raw: unknown, claims: Claims) => T,
  progress?: ResidentProgress<T>,
): Promise<MarketAnswer<T>> {
  const response = await read('/api/tools/' + tool, args, progress?.signal);
  const body = closed(response, [
    'tool',
    'status',
    'call_id',
    'release_id',
    'engine',
    'blocks',
    'facts',
    'payload',
    'caveat_keys',
  ]);
  check(
    body.tool === tool &&
      (body.engine === 'embedded' || body.engine === 'postgres') &&
      same(body.blocks, []) &&
      typeof body.call_id === 'string' &&
      body.call_id.trim() !== '' &&
      typeof body.release_id === 'string' &&
      /^[0-9a-f]{64}$/.test(body.release_id) &&
      Array.isArray(body.facts),
    'envelope',
  );
  const claims: Claims = [];
  let payload: T | null = null;
  if (
    tool !== 'business_size_sheet' &&
    body.payload &&
    typeof body.payload === 'object' &&
    Object.keys(body.payload).length === 1 &&
    body.status === 'NO_DATA'
  ) {
    const entries = (body.payload as Fields).entries;
    const only = closed(Array.isArray(entries) ? entries[0] : null, [
      'status',
      'reason_key',
    ]);
    check(
      Array.isArray(entries) &&
        entries.length === 1 &&
        only.status === 'NO_DATA' &&
        only.reason_key === 'missing_input',
      'missing_input',
    );
  } else {
    payload = parse(body.payload, claims);
  }
  check(body.status === (claims.length ? 'OK' : 'NO_DATA'), 'status');
  const missing =
    payload === null ||
    (!claims.length &&
      [
        'imports_sheet',
        'licence_changes',
        'residents_sheet',
        'pay_sheet',
        'transit_sheet',
        'business_size_sheet',
        'visits_sheet',
      ].includes(tool));
  const reason =
    (tool === 'pay_sheet' ||
      tool === 'transit_sheet' ||
      tool === 'business_size_sheet' ||
      tool === 'visits_sheet') &&
    payload !== null &&
    missing
      ? (payload.entries[0] as Fields)?.reason_key
      : 'missing_input';
  check(same(body.caveat_keys, missing ? [reason] : []), 'caveats');
  return {
    payload,
    registry: await registryFor(
      body.facts,
      claims,
      body.release_id,
      tool === 'residents_sheet',
      progress && {
        signal: progress.signal,
        visible: progress.visible,
        show: (registry, retries) =>
          progress.show({
            payload,
            registry: { ...registry, withdrawn: progress.signal },
            retries,
          }),
      },
    ),
  };
}

export function loadImports(goods: Goods) {
  check(goods === 'medical_equipment', 'request');
  return load('imports_sheet', { goods }, (raw, claims) =>
    importsPayload(raw, goods, claims),
  );
}
export function loadLicences(trade: Trade, municipality_code?: Municipality) {
  check(
    typeof trade === 'string' &&
      Object.hasOwn(activities, trade) &&
      (municipality_code === undefined ||
        (typeof municipality_code === 'string' &&
          Object.hasOwn(municipalities, municipality_code))),
    'request',
  );
  return load('licence_table', { trade, municipality_code }, (raw, claims) =>
    licencePayload(raw, trade, municipality_code, claims),
  );
}
export function loadHotels(indicator: Indicator) {
  check(['occupancy', 'adr', 'revpar'].includes(indicator), 'request');
  return load('hotel_sheet', { indicator }, (raw, claims) =>
    hotelPayload(raw, indicator, claims),
  );
}
