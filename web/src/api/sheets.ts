/** Closed entry variants of the three publication cards. No client aggregation. */
import {
  activities,
  check,
  load,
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
function rows(raw: unknown, kinds: readonly string[], untyped = false) {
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
    'entries',
  ]);
  check(body.municipality_code === (code ?? null), 'selection');
  check(
    [body.period, body.age_period, body.sex_period].every(
      (y) => y === '' || year(y),
    ),
    'years',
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
