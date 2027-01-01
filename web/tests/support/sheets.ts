/** Invented wire variants of the licence, population and pay tool fixtures. */
import { formatFactValue } from '../../src/facts/formatters';
import type { Language } from '../../src/i18n';
import { packet, release } from './market';
import type answers from '../fixtures/sheet-answers.json';

/** Keep the server body and lineage responses together on the offline transport. */
export function recorded({
  body,
  chains,
}: (typeof answers)[keyof typeof answers]) {
  const p = packet(body.tool, body.release_id);
  Object.assign(p.body, body);
  const names = new Set(chains.map((c) => c.lineage.tableName));
  p.summary.tables = [...names].map((tableName) => ({
    tableName,
    releaseId: body.release_id,
  }));
  const byId: Map<string, unknown> = p.chains;
  for (const chain of chains) byId.set(chain.fact_id, chain);
  return p;
}

/** The caption beside a figure in its source panel shows this one period. */
export function captionShows(
  root: ParentNode,
  fact: { fact_id: string; period: string },
  language: Language,
) {
  const kind = fact.period.length === 4 ? 'calendar_year' : 'calendar_month';
  const wanted = formatFactValue(fact.period, kind, language, 'reference');
  const shown = [
    ...root.querySelectorAll(`.context-caption [data-kind="${kind}"]`),
  ].filter((chip) => chip.getAttribute('data-record') === fact.fact_id);
  return (
    wanted.ok &&
    shown.length === 1 &&
    shown[0]!.getAttribute('data-state') === 'ready' &&
    shown[0]!.textContent === wanted.text
  );
}

type Fields = Record<string, unknown>;
export function sheet(tool: string, heading: Fields) {
  const p = packet(tool);
  Object.assign(p.payload, heading);
  const entries = p.entries as Fields[];
  function add(
    table: string,
    metric: string,
    period: string,
    unit: string,
    value: number,
    q: Record<string, string>,
    caveats: string[],
    town?: string,
  ) {
    if (!p.summary.tables.some((item) => item.tableName === table))
      p.summary.tables.push({ tableName: table, releaseId: release });
    const id = p.add(table, metric, period, unit, value, q, town);
    const chain = p.chains.get(id)!;
    Object.assign(p.facts.at(-1)!, { caveat_keys: caveats });
    if (q.table_code) {
      chain.binding.qualifiers.period = period;
      chain.sources[0]!.sourceId = q.table_code;
      chain.sources[0]!.datasetOrPage = 'Sample ' + q.table_code;
      chain.lineage.sourceIds = [q.table_code];
    }
    return id;
  }
  return { ...p, entries, add };
}
export const issued = 'licences_issued_cancelled',
  ages = 'municipality_ages',
  pay = 'national_pay';
export const first = '2023-07',
  last = '2025-06';
const months = Array.from({ length: 24 }, (_, i) =>
  new Date(Date.UTC(2023, 6 + i)).toISOString().slice(0, 7),
);

export function changes(town = '1', trade = 'restaurants') {
  const p = sheet('licence_changes', { trade, first, last });
  const activity = trade === 'restaurants' ? '5610101' : '745870';
  const base = { activity_code: activity, municipality_code: town };
  const total = { ...base, name_ar: '', first, last, basis: 'shared' };
  function add(series: string, metric: string, period: string, n: number) {
    return p.add(
      'pub_licence_' + series,
      metric,
      period,
      'count',
      n,
      { activity, series },
      [
        ...(metric.endsWith('_count') ? [] : ['calculated']),
        'licence_activity_not_firm',
        ...(series === 'issued' ? ['openings_incomplete'] : []),
      ],
      town,
    );
  }
  for (const series of ['issued', 'cancelled']) {
    const kind = series + '_total';
    p.entries.push({
      ...total,
      kind,
      series,
      months: [first, last],
      missing: months.slice(1, -1),
      status: 'OK',
      fact_id: add(series, kind, last, series === 'issued' ? 97 : 14),
    });
  }
  p.entries.push({
    ...total,
    kind: 'cancelled_without_bulk',
    series: 'cancelled',
    months: [first],
    missing: months.slice(1),
    bulk_months: [last],
    status: 'OK',
    fact_id: add('cancelled', 'cancelled_without_bulk', last, 2),
  });
  for (const series of ['issued', 'cancelled']) {
    for (const period of months) {
      const row = { ...base, kind: series + '_month', series, period };
      if (period !== first && period !== last)
        p.entries.push({
          ...row,
          status: 'NO_DATA',
          reason_key: 'not_published',
        });
      else
        p.entries.push({
          ...row,
          ...(series === 'cancelled' ? { bulk: period === last } : {}),
          status: 'OK',
          fact_id: add(
            series,
            series + '_count',
            period,
            series === 'issued'
              ? period === first
                ? 87
                : 10
              : period === first
                ? 2
                : 12,
          ),
          bar: period === first ? 643 : 913,
        });
    }
  }
  return p;
}
export function residents(town?: string) {
  const period = '2025',
    age_period = '2024',
    sex_period = '2023';
  const p = sheet('residents_sheet', {
    municipality_code: town ?? null,
    period,
    age_period,
    sex_period,
    age_since: '',
    sex_since: '',
  });
  function add(kind: string, year: string, code?: string, sex?: string) {
    const age = kind === 'age' || kind === 'age_sex';
    const source_table = age
      ? sex
        ? 'pub_population_age_sex'
        : 'pub_population_age'
      : 'pub_population_municipality';
    const group = age
      ? { age_group: '0 +', from_age: 0, to_age: null, ...(sex ? { sex } : {}) }
      : {};
    const q = {
      source_table,
      period: year,
      ...(age ? { age_group: '0 +' } : {}),
      ...(sex ? { sex } : {}),
    };
    const caveats = [
      ...(age || !code ? ['calculated'] : []),
      ...(code ? ['whole_municipality'] : []),
    ];
    const id = p.add(
      source_table,
      'residents_count',
      year,
      'count',
      sex ? 23 : 46,
      q,
      caveats,
      code,
    );
    const share =
      kind === 'age'
        ? {
            share_fact_id: p.add(
              source_table,
              'residents_share',
              year,
              'percent',
              100,
              q,
              caveats,
              code,
            ),
          }
        : {};
    p.entries.push({
      kind,
      period: year,
      ...group,
      ...(code && !age ? { municipality_code: code } : {}),
      status: 'OK',
      fact_id: id,
      ...share,
      bar: 803,
    });
  }
  if (town) add('year', period, town);
  else {
    add('country_year', period);
    add('municipality', period, '1');
  }
  add('age', age_period, town);
  add('age_sex', sex_period, town, 'female');
  add('age_sex', sex_period, town, 'male');
  return p;
}
export function salaries(occupation: string | null = null, other?: string) {
  const period = '2025';
  const p = sheet('pay_sheet', { table: 'wage_occ', period, occupation });
  function id(
    group: string,
    metric: string,
    unit: string,
    n: number,
    table_code = 'wage_occ',
  ) {
    return p.add(
      'pub_wage_table',
      metric,
      period,
      unit,
      n,
      { table_code, breakdown_key: group },
      ['calculated', 'named_table'],
    );
  }
  const country = 'all_occupations';
  for (const group of [country, 'managers', 'clerks']) {
    const row = {
      kind: group === country ? 'country' : 'occupation',
      ...(group === country ? {} : { occupation: group }),
      period,
      status: 'OK',
      fact_id: id(
        group,
        'pay_monthly_mean',
        'qar_per_month',
        group === 'managers' ? 3770 : 2600,
      ),
      exact_fact_id: id(group, 'pay_paid_workers', 'count', 63),
      bar: 723,
    };
    p.entries.push(row);
  }
  if (occupation) {
    const chosen = p.entries.find((row) => row.occupation === occupation)!;
    p.entries.push({ ...chosen, kind: 'occupation_year' });
  }
  if (other) {
    p.entries.push({
      kind: 'other_table',
      period,
      table: 'wage_act',
      ...(other === 'OK'
        ? {
            status: 'OK',
            fact_id: id(
              'all_activities',
              'pay_monthly_mean',
              'qar_per_month',
              2477,
              'wage_act',
            ),
          }
        : { status: 'NO_DATA', reason_key: other }),
    });
  }
  return p;
}
export function refused(key: string) {
  const p =
    key === pay
      ? sheet('pay_sheet', {
          table: 'wage_occ',
          period: null,
          occupation: null,
        })
      : key === ages
        ? sheet('residents_sheet', {
            period: '',
            age_period: '',
            sex_period: '',
            age_since: '',
            sex_since: '',
            municipality_code: null,
          })
        : sheet('licence_changes', { trade: 'restaurants', first, last });
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = [key === pay ? 'table_form_unknown' : 'missing_input'];
  const status = 'NO_DATA';
  if (key === pay) p.entries.push({ status, reason_key: 'table_form_unknown' });
  else if (key === ages)
    for (const kind of ['country_year', 'age', 'age_sex'])
      p.entries.push({
        kind,
        status,
        reason_key: kind === 'age' ? 'age_groups_unknown' : 'missing_input',
      });
  else
    for (const kind of ['issued_total', 'cancelled_total'])
      p.entries.push({
        kind,
        activity_code: '5610101',
        municipality_code: '1',
        first,
        last,
        name_ar: '',
        months: [],
        missing: months,
        basis: 'shared',
        status,
        reason_key: 'no_shared_month',
      });
  return p;
}
