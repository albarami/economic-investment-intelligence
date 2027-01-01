/** Closed entry variants of the publication cards. No client aggregation. */
import {
  activities,
  check,
  load,
  same,
  MONTH,
  municipalities,
  YEAR,
  type Activity,
  type Claims,
  type Municipality,
  type ResidentProgress,
  type Trade,
} from './market-reads';
import { closed, text } from './release';
import type { ComparisonGap } from '../facts/registry';

export const occupations = [
  'clerks',
  'craft_trades',
  'elementary',
  'managers',
  'machine_operators',
  'professionals',
  'service_sales',
  'agriculture_fishery',
  'technicians',
] as const;
export type Occupation = (typeof occupations)[number];
export type Town = Municipality | `SYN-m${Municipality}`;
export type Reason =
  | 'chain_refused'
  | 'source_missing'
  | 'not_published'
  | 'missing_input'
  | 'period_incomplete'
  | 'openings_not_published_for_activity'
  | 'no_shared_month'
  | 'age_groups_unknown'
  | 'table_form_unknown'
  | 'no_workers_published'
  | 'no_earlier_month'
  | 'no_earlier_year'
  | 'size_class_unknown'
  | 'unit_unconfirmed'
  | 'no_denominator'
  | 'workers_differ';

type Entry<R extends Reason = Exclude<Reason, 'source_missing'>> =
  | {
      status: 'OK';
      fact_id: string;
      bar?: number;
      exact_fact_id?: string;
      share_fact_id?: string;
    }
  | { status: 'NO_DATA'; reason_key: R };
type Row = Record<string, unknown>;
type Series = 'issued' | 'cancelled';
type Total = 'issued_total' | 'cancelled_total' | 'cancelled_without_bulk';
export type Change = Entry & {
  activity_code: Activity;
  municipality_code: Town;
} & (
    | {
        kind: 'issued_month' | 'cancelled_month';
        period: string;
        series: Series;
        bulk?: boolean;
      }
    | {
        kind: Total;
        name_ar: string;
        first: string;
        last: string;
        months: string[];
        missing: string[];
        bulk_months?: string[];
        basis: 'shared' | 'cancelled_only';
        series?: Series;
      }
  );
export type Resident = Entry<Reason> & {
  kind: 'country_year' | 'year' | 'municipality' | 'age' | 'age_sex';
  period?: string;
  municipality_code?: Town;
  age_group?: string;
  from_age?: number;
  to_age?: number | null;
  sex?: 'female' | 'male';
};
export type OtherPay = Entry<ComparisonGap> & {
  kind: 'other_table';
  table: 'wage_act';
  period: string;
  occupation?: never;
};
export type Pay =
  | OtherPay
  | (Entry & {
      kind?: 'country' | 'occupation' | 'occupation_year';
      period?: string;
      occupation?: Occupation;
    });
type Changes = { trade: Trade; first: string; last: string; entries: Change[] };
export type Residents = {
  period: string;
  age_period: string;
  sex_period: string;
  /** First year with the very same published count, or empty. */
  age_since: string;
  sex_since: string;
  municipality_code: Town | null;
  entries: Resident[];
};
type Salaries = {
  table: 'wage_occ';
  period: string | null;
  occupation: Occupation | null;
  entries: Pay[];
};

function town(value: unknown): value is Town {
  return (
    typeof value === 'string' &&
    (Object.hasOwn(municipalities, value) || /^SYN-m[1-8]$/.test(value))
  );
}
function year(value: unknown) {
  return typeof value === 'string' && YEAR.test(value);
}
function month(value: unknown) {
  return typeof value === 'string' && MONTH.test(value);
}
function months(value: unknown) {
  return (
    Array.isArray(value) &&
    value.every(month) &&
    new Set(value).size === value.length
  );
}
const absent = 'NO_DATA';
/** A publication can withhold a whole part without naming a period. */
function rows(
  raw: unknown,
  kinds: readonly string[],
  untyped = false,
  dimension?: 'mode' | 'band' | 'venue_key',
) {
  check(Array.isArray(raw) && raw.length, 'entries');
  const seen = new Set<string>();
  return raw.map((r: Row) => {
    check(
      !!r &&
        typeof r === 'object' &&
        !Array.isArray(r) &&
        (kinds.includes(r.kind as string) ||
          (untyped && raw.length === 1 && r.kind === undefined)),
      'kind',
    );
    check(r.status === 'OK' || r.status === absent, 'row_status');
    const key = JSON.stringify([
      r.kind,
      r.period,
      r.municipality_code,
      r.activity_code,
      r.occupation,
      r.age_group,
      r.sex,
      dimension && r[dimension],
    ]);
    check(!seen.has(key), 'duplicate_row');
    seen.add(key);
    return r;
  });
}
function shape(
  r: Row,
  fields: string[],
  reasons: Reason[],
  extras: string[] = [],
) {
  const keys = ['status', ...(r.kind === undefined ? [] : ['kind']), ...fields];
  if (r.status === absent) {
    check(reasons.includes(r.reason_key as Reason), 'reason');
    closed(r, [...keys, 'reason_key']);
  } else {
    closed(r, [...keys, 'fact_id', ...extras]);
    check(
      !extras.includes('bar') ||
        (typeof r.bar === 'number' &&
          Number.isInteger(r.bar) &&
          r.bar >= 0 &&
          r.bar <= 1000),
      'bar',
    );
  }
}

const changeMetrics = {
  issued_total: 'issued_total',
  cancelled_total: 'cancelled_total',
  cancelled_without_bulk: 'cancelled_without_bulk',
  issued_month: 'issued_count',
  cancelled_month: 'cancelled_count',
};
function total(r: Row, span: Row, fields: string[]) {
  const without = r.kind === 'cancelled_without_bulk';
  const uncovered = r.reason_key === 'openings_not_published_for_activity';
  const noPair =
    r.reason_key === 'no_shared_month' && r.basis === 'shared' && !without;
  const hasSeries = !noPair && !uncovered;
  const reasons: Reason[] = ['chain_refused', 'no_shared_month'];
  if (r.kind === 'issued_total' && r.basis === 'cancelled_only')
    reasons.push('openings_not_published_for_activity');
  shape(
    r,
    [
      ...fields,
      'first',
      'last',
      'name_ar',
      'months',
      'missing',
      'basis',
      ...(without ? ['bulk_months'] : []),
      ...(hasSeries ? ['series'] : []),
    ],
    reasons,
  );
  check(
    r.first === span.first &&
      r.last === span.last &&
      typeof r.name_ar === 'string',
    'total',
  );
  check(
    r.basis === 'shared' ||
      (r.basis === 'cancelled_only' &&
        (r.kind !== 'issued_total' || uncovered)),
    'basis',
  );
  check(
    months(r.months) &&
      months(r.missing) &&
      (r.months as string[]).length > 0 ===
        (!uncovered && r.reason_key !== 'no_shared_month'),
    'months',
  );
  check(
    !without || (months(r.bulk_months) && (r.bulk_months as string[]).length),
    'bulk_months',
  );
  return hasSeries;
}
function changes(
  raw: unknown,
  trade: Trade,
  code: Town | undefined,
  claims: Claims,
) {
  const body = closed(raw, ['trade', 'first', 'last', 'entries']);
  check(body.trade === trade, 'trade');
  check(month(body.first) && month(body.last), 'span');
  for (const r of rows(body.entries, Object.keys(changeMetrics))) {
    const kind = r.kind as Change['kind'];
    const issue = kind === 'issued_total' || kind === 'issued_month';
    const monthly = kind === 'issued_month' || kind === 'cancelled_month';
    const activity = r.activity_code as Activity;
    const series = issue ? 'issued' : 'cancelled';
    const place = r.municipality_code;
    check(
      activities[trade].some((a) => a === activity),
      'activity',
    );
    check(
      town(place) && (!code || code === place) && (!monthly || code),
      'selection',
    );
    const fields = ['activity_code', 'municipality_code'];
    let hasSeries = true;
    if (monthly) {
      const marked = !issue && r.reason_key !== 'not_published';
      shape(
        r,
        [...fields, 'period', 'series', ...(marked ? ['bulk'] : [])],
        ['not_published', 'chain_refused'],
        ['bar'],
      );
      check(month(r.period), 'month');
      check(!marked || typeof r.bulk === 'boolean', 'bulk');
    } else hasSeries = total(r, body, fields);
    check(!hasSeries || r.series === series, 'series');
    if (r.status === 'OK')
      claims.push({
        id: text(r.fact_id),
        period: text(monthly ? r.period : body.last),
        table: 'pub_licence_' + series,
        metric: changeMetrics[kind],
        unit: 'count',
        town: place,
        qualifiers: { activity, series },
        caveats: [
          ...(monthly ? [] : ['calculated']),
          'licence_activity_not_firm',
          ...(issue ? ['openings_incomplete'] : []),
        ],
      });
  }
  return body as Changes;
}

const populations = {
  country_year: 'pub_population_municipality',
  year: 'pub_population_municipality',
  municipality: 'pub_population_municipality',
  age: 'pub_population_age',
  age_sex: 'pub_population_age_sex',
};
const residentSourceReasons: Reason[] = ['chain_refused', 'source_missing'];
function age(r: Row, body: Row) {
  const split = r.kind === 'age_sex';
  const ok = r.status === 'OK';
  shape(
    r,
    [
      'period',
      'age_group',
      ...(split ? ['sex'] : []),
      ...(ok ? ['from_age', 'to_age'] : []),
    ],
    residentSourceReasons,
    split ? ['bar'] : ['bar', 'share_fact_id'],
  );
  check(r.period === (split ? body.sex_period : body.age_period), 'age_period');
  check(!split || r.sex === 'male' || r.sex === 'female', 'sex');
  const group =
    typeof r.age_group === 'string' &&
    /^\s*(\d+)\s*(?:[-–—]\s*(\d+)|(\+))?\s*$/.exec(r.age_group);
  check(group, 'age_group');
  // Validate the supplied bounds. Labels on the page are the unmodified publication text.
  check(
    !ok ||
      (Number.isSafeInteger(r.from_age) &&
        r.from_age === Number(group[1]) &&
        r.to_age === (group[3] ? null : Number(group[2] ?? group[1]))),
    'bounds',
  );
}
function survey(r: Row, body: Row, code?: Town) {
  const local = r.kind !== 'country_year';
  const reasons = [...residentSourceReasons];
  if (r.kind === 'year') reasons.push('not_published');
  if (!local) reasons.push('period_incomplete');
  shape(r, local ? ['period', 'municipality_code'] : ['period'], reasons, [
    'bar',
  ]);
  check(!local || town(r.municipality_code), 'municipality');
  check(
    code
      ? r.kind === 'year' && r.municipality_code === code
      : r.kind === 'country_year' ||
          (r.kind === 'municipality' && r.period === body.period),
    'survey',
  );
}
function residents(raw: unknown, code: Town | undefined, claims: Claims) {
  const body = closed(raw, [
    'municipality_code',
    'period',
    'age_period',
    'sex_period',
    'age_since',
    'sex_since',
    'entries',
  ]);
  check(body.municipality_code === (code ?? null), 'selection');
  check(
    [body.period, body.age_period, body.sex_period].every(
      (y) => y === '' || year(y),
    ),
    'years',
  );
  check(
    (
      [
        [body.age_since, body.age_period],
        [body.sex_since, body.sex_period],
      ] as const
    ).every(([since, shown]) => since === '' || (year(since) && year(shown))),
    'since',
  );
  for (const r of rows(body.entries, Object.keys(populations))) {
    const kind = r.kind as Resident['kind'];
    const byAge = kind === 'age' || kind === 'age_sex';
    if (r.period === undefined && r.status === absent) {
      const reasons: Reason[] = ['missing_input', 'table_form_unknown'];
      if (byAge) reasons.push('period_incomplete', 'age_groups_unknown');
      if (kind === 'age') reasons.push('not_published');
      shape(r, [], reasons);
      check(
        byAge
          ? body[kind === 'age' ? 'age_period' : 'sex_period'] === ''
          : kind === (code ? 'year' : 'country_year') && body.period === '',
        'survey',
      );
      continue;
    }
    check(year(r.period), 'year');
    if (byAge) age(r, body);
    else survey(r, body, code);
    if (r.status !== 'OK') continue;
    const period = text(r.period);
    const place = (r.municipality_code ?? code) as Town | undefined;
    const table = populations[kind];
    const qualifiers = {
      ...(byAge ? { age_group: text(r.age_group) } : {}),
      period,
      ...(kind === 'age_sex' ? { sex: text(r.sex) } : {}),
      source_table: table,
    };
    const caveats = [
      ...(byAge || !place ? ['calculated'] : []),
      ...(place ? ['whole_municipality'] : []),
    ];
    const base = {
      table,
      period,
      qualifiers,
      caveats,
      ...(place ? { town: place } : {}),
    };
    claims.push({
      ...base,
      id: text(r.fact_id),
      unit: 'count',
      metric: 'residents_count',
    });
    if (kind === 'age')
      claims.push({
        ...base,
        id: text(r.share_fact_id),
        unit: 'percent',
        metric: 'residents_share',
      });
  }
  return body as Residents;
}

function payRow(r: Row, body: Row, chosen: Occupation | undefined) {
  if (r.kind === 'other_table') {
    shape(
      r,
      ['table', 'period'],
      [
        'not_published',
        'missing_input',
        'workers_differ',
        'table_form_unknown',
        'chain_refused',
      ],
    );
    check(r.table === 'wage_act', 'other_table');
    return;
  }
  const national = r.kind === 'country';
  shape(
    r,
    national ? ['period'] : ['period', 'occupation'],
    [
      'chain_refused',
      'no_workers_published',
      national ? 'period_incomplete' : 'missing_input',
    ],
    ['bar', 'exact_fact_id'],
  );
  check(
    national || occupations.includes(r.occupation as Occupation),
    'occupation',
  );
  check(
    national ||
      (r.kind === 'occupation'
        ? r.period === body.period
        : !!chosen && chosen === r.occupation),
    'occupation_period',
  );
}
function salaries(
  raw: unknown,
  chosen: Occupation | undefined,
  claims: Claims,
) {
  const body = closed(raw, ['period', 'occupation', 'table', 'entries']);
  check(body.table === 'wage_occ', 'pay_table');
  check(body.occupation === (chosen ?? null), 'selection');
  check(body.period === null || year(body.period), 'pay_period');
  const list = rows(
    body.entries,
    ['country', 'occupation', 'occupation_year', 'other_table'],
    true,
  );
  const years = new Set(
    list.filter((r) => r.kind === 'country').map((r) => r.period),
  );
  const other = list.filter((r) => r.kind === 'other_table');
  for (const r of list) {
    if (!r.kind) {
      check(r.status === absent && body.period === null, 'pay_period');
      shape(r, [], ['table_form_unknown', 'missing_input']);
      continue;
    }
    check(year(r.period), 'year');
    payRow(r, body, chosen);
    check(
      r.kind !== 'other_table' ||
        (years.has(r.period) && other.length === years.size),
      'other_year',
    );
    // The selected group in the newest year legitimately appears in both lists.
    const match =
      r.kind === 'occupation_year'
        ? list.find(
            (g) =>
              g.kind === 'occupation' &&
              g.occupation === chosen &&
              g.period === r.period,
          )
        : undefined;
    if (match) {
      check(
        ['status', 'reason_key', 'bar', 'fact_id', 'exact_fact_id'].every(
          (k) => r[k] === match[k],
        ),
        'repeat',
      );
      continue;
    }
    if (r.status !== 'OK') continue;
    const source =
      r.kind === 'other_table' ? ('wage_act' as const) : ('wage_occ' as const);
    const total = source === 'wage_act' ? 'all_activities' : 'all_occupations';
    const base = {
      source,
      table: 'pub_wage_table',
      period: text(r.period),
      qualifiers: {
        breakdown_key: r.occupation ? text(r.occupation) : total,
        table_code: source,
      },
      caveats: ['calculated', 'named_table'],
    };
    claims.push({
      ...base,
      id: text(r.fact_id),
      unit: 'qar_per_month',
      metric: 'pay_monthly_mean',
    });
    if (source === 'wage_occ')
      claims.push({
        ...base,
        id: text(r.exact_fact_id),
        unit: 'count',
        metric: 'pay_paid_workers',
      });
  }
  return body as Salaries;
}

export function loadChanges(trade: Trade, municipality_code?: Town) {
  check(
    typeof trade === 'string' &&
      Object.hasOwn(activities, trade) &&
      (municipality_code === undefined || town(municipality_code)),
    'request',
  );
  return load('licence_changes', { trade, municipality_code }, (raw, claims) =>
    changes(raw, trade, municipality_code, claims),
  );
}
export function loadResidents(
  municipality_code?: Town,
  progress?: ResidentProgress<Residents>,
) {
  check(municipality_code === undefined || town(municipality_code), 'request');
  return load(
    'residents_sheet',
    { municipality_code },
    (raw, claims) => residents(raw, municipality_code, claims),
    progress,
  );
}
export function loadPay(occupation?: Occupation) {
  check(
    occupation === undefined || occupations.includes(occupation),
    'request',
  );
  return load('pay_sheet', { occupation }, (raw, claims) =>
    salaries(raw, occupation, claims),
  );
}

export const modes = ['bus', 'metro', 'tram'] as const;
export type Mode = (typeof modes)[number];
export const sizeActivities = ['551', '561', '562', '563'] as const;
type SizeActivity = (typeof sizeActivities)[number];
const bands = ['under_10', '10_or_more'] as const;
const surveyTable = 'sec_hr_size';
type Gap = Extract<Entry, { status: 'NO_DATA' }> & { kind?: never };
export type Rider = Entry & {
  kind: 'all_modes' | 'mode' | 'month' | 'year' | 'change';
  period: string;
  mode?: Mode | null;
  against?: string;
  flag?: 'far_from_neighbours' | null;
};
export type SizeRow = Entry & {
  kind: 'size' | 'year' | 'per_establishment';
  period: string | null;
  band?: (typeof bands)[number];
  establishments_share_fact_id?: string;
  employees_share_fact_id?: string;
};

function closedSheet(r: Row, empty: boolean) {
  check(r.status === absent && empty, 'closed_sheet');
  shape(r, [], ['missing_input', 'table_form_unknown']);
}

// The wire includes a row even for an unpublished period. Check calendar
// adjacency only, never interpolate values or reconstruct a missing row.
function ordered(list: Row[], monthly: boolean) {
  let prior: string | undefined;
  for (const { period } of list) {
    check(
      typeof period === 'string' && (monthly ? month(period) : year(period)),
      'period_order',
    );
    if (prior) {
      const next = new Date(
        prior + (monthly ? '-01' : '-01-01') + 'T00:00:00Z',
      );
      next.setUTCMonth(next.getUTCMonth() + (monthly ? 1 : 12));
      check(next.toISOString().startsWith(period + '-'), 'period_order');
    }
    prior = period;
  }
}

/** Visit rows may skip a year or month the publisher omitted. */
function rising(list: Row[], monthly: boolean) {
  let prior: string | undefined;
  for (const { period } of list) {
    check(
      typeof period === 'string' && (monthly ? month(period) : year(period)),
      'period_order',
    );
    if (prior) check(period > prior, 'period_order');
    prior = period;
  }
}

const riderMetrics = {
  all_modes: 'transit_users',
  month: 'transit_users',
  mode: 'transit_users',
  year: 'transit_users_year',
  change: 'transit_users_change',
};

function riderRow(r: Row, claims: Claims) {
  const change = r.kind === 'change';
  const total = r.kind === 'all_modes';
  const annual = r.kind === 'year';
  const fields = [
    'period',
    ...(total ? [] : ['mode']),
    ...(change ? ['against'] : []),
  ];
  const reason = change
    ? 'no_earlier_month'
    : total || annual
      ? 'period_incomplete'
      : 'not_published';
  shape(
    r,
    fields,
    ['chain_refused', reason],
    change ? ['flag'] : ['flag', 'bar'],
  );
  if (r.status === absent) return;
  check(r.flag === null || r.flag === 'far_from_neighbours', 'flag');
  claims.push({
    id: text(r.fact_id),
    table: 'pub_transit_monthly',
    source: 'transit_monthly',
    metric: riderMetrics[r.kind as Rider['kind']],
    unit: change ? 'percent' : 'count',
    period: text(r.period),
    qualifiers: { mode: (r.mode ?? 'all') as string },
    caveats: [
      ...(annual || total || change ? ['calculated'] : []),
      ...(r.flag ? [r.flag] : []),
    ],
  });
}

type Riders = {
  mode: Mode | null;
  first: string;
  last: string;
  entries: (Rider | Gap)[];
};
function riders(raw: unknown, mode: Mode | null, claims: Claims) {
  const body = closed(raw, ['mode', 'first', 'last', 'entries']);
  check(body.mode === mode, 'selection');
  const kind = mode ? 'month' : 'all_modes';
  const list = rows(
    body.entries,
    [kind, ...(mode ? [] : ['mode']), 'year', 'change'],
    true,
    'mode',
  );
  if (list[0]!.kind === undefined) {
    closedSheet(list[0]!, body.first === '' && body.last === '');
    return body as Riders;
  }
  for (const r of list) riderRow(r, claims);
  const series = list.filter((r) => r.kind === kind);
  const years = list.filter((r) => r.kind === 'year');
  const split = mode ? [] : modes;
  check(
    series.length &&
      same(
        list.map((r) => r.kind),
        [
          ...series.map(() => kind),
          ...split.map(() => 'mode'),
          ...years.map(() => 'year'),
          'change',
        ],
      ),
    'structure',
  );
  ordered(series, true);
  check(
    month(body.first) &&
      body.first === series[0]!.period &&
      body.last === series.at(-1)!.period,
    'span',
  );
  const calendar = [...new Set(series.map((r) => text(r.period).slice(0, 4)))];
  check(
    same(
      years.map((r) => r.period),
      calendar,
    ),
    'year_order',
  );
  for (const [i, r] of list.entries()) {
    if (r.kind !== 'all_modes')
      check(
        r.mode === (r.kind === 'mode' ? split[i - series.length] : mode),
        'mode',
      );
    if (r.kind === 'mode' || r.kind === 'change')
      check(r.period === body.last, 'last_month');
  }
  const last = text(body.last);
  const against = list.at(-1)!.against;
  check(
    typeof against === 'string' &&
      /^\d{4}-\d\d$/.test(against) &&
      against.slice(4) === last.slice(4) &&
      Number(last.slice(0, 4)) - Number(against.slice(0, 4)) === 1,
    'against',
  );
  return body as Riders;
}

const sizeMetrics = {
  sites: 'size_establishments',
  employees: 'size_employees',
  sitesShare: 'size_establishments_share',
  employeesShare: 'size_employees_share',
  mean: 'size_employees_per_establishment',
};

function sizeRow(r: Row, activity: SizeActivity, claims: Claims) {
  const band = r.kind === 'size';
  const ratio = r.kind === 'per_establishment';
  const extras = band
    ? ['establishments_share_fact_id', 'employees_share_fact_id']
    : [];
  const reasons: Reason[] = [
    'chain_refused',
    'period_incomplete',
    'unit_unconfirmed',
    'no_denominator',
    'size_class_unknown',
  ];
  if (r.kind === 'year') reasons.push('not_published');
  shape(
    r,
    band ? ['period', 'band'] : ['period'],
    reasons,
    ratio ? [] : ['exact_fact_id', 'bar', ...extras],
  );
  if (r.status === absent) return;
  const base = {
    table: 'pub_establishment_size',
    source: surveyTable,
    period: text(r.period),
    qualifiers: {
      activity,
      size_class: band ? text(r.band) : 'all',
      table_code: surveyTable,
    },
  } as const;
  function claim(
    field: string,
    measure: keyof typeof sizeMetrics,
    unit: string,
    calculated = true,
  ) {
    claims.push({
      ...base,
      id: text(r[field]),
      metric: sizeMetrics[measure],
      unit,
      caveats: calculated ? ['calculated', 'named_table'] : ['named_table'],
    });
  }
  if (ratio) claim('fact_id', 'mean', 'ratio');
  else {
    claim('fact_id', 'sites', 'count', !band);
    claim('exact_fact_id', 'employees', 'count', !band);
    if (band) {
      claim('establishments_share_fact_id', 'sitesShare', 'percent');
      claim('employees_share_fact_id', 'employeesShare', 'percent');
    }
  }
}

type Sizes = {
  table_code: typeof surveyTable | null;
  activity: SizeActivity | null;
  period: string | null;
  entries: (SizeRow | Gap)[];
};

/** The server rejects an unknown unit or grouping for the entire pair.
 * Otherwise its bands and ratio refer to the last complete survey year. */
function consistentGaps(list: Row[], years: Row[], period: unknown) {
  const whole = list.find(
    (r) =>
      r.reason_key === 'unit_unconfirmed' ||
      r.reason_key === 'size_class_unknown',
  );
  if (whole)
    return (
      list.every((r) => r.reason_key === whole.reason_key) &&
      (whole.reason_key !== 'size_class_unknown' || period === null)
    );
  if (list.every((r) => r.reason_key === 'chain_refused')) return true;
  const complete = years.filter(
    (r) =>
      r.reason_key !== 'period_incomplete' && r.reason_key !== 'not_published',
  );
  return (
    (complete.at(-1)?.period ?? null) === period &&
    list.every(
      (r) =>
        r.kind === 'year' ||
        (r.reason_key === 'period_incomplete') === (period === null),
    )
  );
}

function sizes(raw: unknown, activity: SizeActivity, claims: Claims) {
  const body = closed(raw, ['table_code', 'activity', 'period', 'entries']);
  const list = rows(
    body.entries,
    ['size', 'year', 'per_establishment'],
    true,
    'band',
  );
  if (list[0]!.kind === undefined) {
    closedSheet(
      list[0]!,
      body.period === null &&
        body.activity === null &&
        body.table_code === null,
    );
    return body as Sizes;
  }
  check(
    body.table_code === surveyTable && body.activity === activity,
    'selection',
  );
  for (const r of list) sizeRow(r, activity, claims);
  const years = list.filter((r) => r.kind === 'year');
  check(
    years.length &&
      same(
        list.map((r) => r.kind),
        ['size', 'size', ...years.map(() => 'year'), 'per_establishment'],
      ),
    'structure',
  );
  check(
    same(
      list.slice(0, 2).map((r) => r.band),
      bands,
    ),
    'band',
  );
  ordered(years, false);
  check(
    (body.period === null
      ? !claims.length
      : years.some((r) => r.period === body.period)) &&
      list.every((r) => r.kind === 'year' || r.period === body.period),
    'size_period',
  );
  check(consistentGaps(list, years, body.period), 'survey_gap');
  return body as Sizes;
}

export function loadRiders(mode?: Mode) {
  check(mode === undefined || modes.includes(mode), 'request');
  return load('transit_sheet', mode ? { mode } : {}, (raw, claims) =>
    riders(raw, mode ?? null, claims),
  );
}
export function loadSizes(activity: SizeActivity) {
  check(sizeActivities.includes(activity), 'request');
  return load(
    'business_size_sheet',
    { table_code: surveyTable, activity },
    (raw, claims) => sizes(raw, activity, claims),
  );
}

export const visitKinds = ['health_centres', 'museums'] as const;
export type VisitKind = (typeof visitKinds)[number];
const visitMetrics = {
  venue: 'venue_visits',
  year: 'venue_visits',
  month: 'venue_visits',
  change: 'venue_visits_change',
};
const visitForms = {
  health_centres: {
    prefix: 'venue:visits_phcc:',
    indicator: 'patient_visits',
    source:
      'visits_phcc/phcc-patient-visits-by-health-center-and-region' as const,
    monthly: false,
  },
  museums: {
    prefix: 'venue:visits_museum:',
    indicator: 'visitors',
    source:
      'visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum' as const,
    monthly: true,
  },
};
const VISIT_KEY = /^venue:[a-z0-9_]+:[1-9][0-9]{0,5}$/;
const VISIT_KEY_MAX = 64;
export type VisitRow = Entry & {
  kind: 'venue' | 'year' | 'month' | 'change';
  period: string;
  venue_key?: string;
  name_en?: string;
  name_ar?: string | null;
  region?: string | null;
  against?: string;
  note: 'name_may_continue' | null;
};
type Visits = {
  kind: VisitKind;
  venue_key: string | null;
  first: string;
  last: string;
  period: string;
  entries: (VisitRow | Gap)[];
};

/** The server's own form of a key, and no longer than it accepts. A key with the
 * word of the other kind is none. */
export function visitKey(kind: VisitKind, value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.length <= VISIT_KEY_MAX &&
    VISIT_KEY.test(value) &&
    visitKinds.every(
      (other) => other === kind || !value.startsWith(visitForms[other].prefix),
    )
  );
}

function visitNote(value: unknown) {
  check(value === null || value === 'name_may_continue', 'note');
}

function visitRow(
  r: Row,
  kind: VisitKind,
  venue: string | null,
  claims: Claims,
) {
  const form = visitForms[kind];
  const listed = r.kind === 'venue';
  const change = r.kind === 'change';
  const fields = listed
    ? ['venue_key', 'name_en', 'name_ar', 'region', 'period', 'note']
    : ['period', 'note', ...(change ? ['against'] : [])];
  const reasons: Reason[] = change
    ? ['chain_refused', 'no_earlier_year']
    : [
        'chain_refused',
        'period_incomplete',
        'not_published',
        'no_earlier_year',
      ];
  shape(r, fields, reasons, change ? [] : ['bar']);
  visitNote(r.note);
  // Without one whole year a museum has months only: the server names no year.
  const yearless =
    form.monthly &&
    r.period === '' &&
    r.status === absent &&
    ((listed && r.reason_key === 'period_incomplete') ||
      (change && r.against === '' && r.reason_key === 'no_earlier_year'));
  check(
    yearless ||
      (listed || change || r.kind === 'year'
        ? year(r.period)
        : month(r.period)),
    'period_order',
  );
  if (listed) {
    check(visitKey(kind, r.venue_key), 'venue_key');
    check(typeof r.name_en === 'string' && r.name_en.trim() !== '', 'name');
    check(
      r.name_ar === null ||
        (typeof r.name_ar === 'string' && r.name_ar.trim() !== ''),
      'name',
    );
    check(
      r.region === null ||
        (typeof r.region === 'string' && r.region.trim() !== ''),
      'region',
    );
  }
  if (change)
    check(
      yearless ||
        (year(r.against) && Number(r.period) - Number(r.against) === 1),
      'against',
    );
  if (r.status === absent) return;
  const place = listed ? text(r.venue_key) : venue!;
  const summed = form.monthly && (listed || r.kind === 'year');
  claims.push({
    id: text(r.fact_id),
    table: 'pub_venue_visits',
    source: form.source,
    metric: visitMetrics[r.kind as VisitRow['kind']],
    unit: change ? 'percent' : 'count',
    period: text(r.period),
    place,
    qualifiers: { indicator: form.indicator },
    caveats: change || summed ? ['calculated'] : [],
  });
}

function visits(
  raw: unknown,
  kind: VisitKind,
  venue: string | null,
  claims: Claims,
) {
  const body = closed(raw, [
    'kind',
    'venue_key',
    'first',
    'last',
    'period',
    'entries',
  ]);
  check(body.kind === kind && body.venue_key === venue, 'selection');
  const listed = venue === null;
  const kinds = listed
    ? ['venue']
    : visitForms[kind].monthly
      ? ['year', 'month', 'change']
      : ['year', 'change'];
  const list = rows(
    body.entries,
    kinds,
    true,
    listed ? 'venue_key' : undefined,
  );
  if (list[0]!.kind === undefined) {
    closedSheet(
      list[0]!,
      body.first === '' && body.last === '' && body.period === '',
    );
    return body as Visits;
  }
  for (const r of list) visitRow(r, kind, venue, claims);
  if (listed) {
    check(
      (body.period === '' || year(body.period)) &&
        list.every((r) => r.kind === 'venue' && r.period === body.period),
      'structure',
    );
    return body as Visits;
  }
  const years = list.filter((r) => r.kind === 'year');
  const months = list.filter((r) => r.kind === 'month');
  check(
    years.length &&
      same(
        list.map((r) => r.kind),
        [...years.map(() => 'year'), ...months.map(() => 'month'), 'change'],
      ) &&
      body.period === '',
    'structure',
  );
  rising(years, false);
  if (months.length) rising(months, true);
  check(!visitForms[kind].monthly || months.length, 'structure');
  check(visitForms[kind].monthly || months.length === 0, 'structure');
  const change = list.at(-1)!;
  check(change.kind === 'change', 'structure');
  return body as Visits;
}

export function loadVisits(kind: VisitKind, venue_key?: string) {
  check(visitKinds.includes(kind), 'request');
  check(venue_key === undefined || visitKey(kind, venue_key), 'request');
  return load(
    'visits_sheet',
    venue_key ? { kind, venue_key } : { kind },
    (raw, claims) => visits(raw, kind, venue_key ?? null, claims),
  );
}
