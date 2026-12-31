/** Invented answers on the wire. Node's digest provides a separate DAT-93 oracle. */
import { createHash, webcrypto } from 'node:crypto';
import { vi } from 'vitest';
import { makeFact, makeLineage, makeSource } from '../fixtures/facts';
import type { Fact } from '../../src/facts/types';

type Row = Record<string, string | number>;
export const medicine = 'medical_equipment';
export const devices = 'التجارة في الاجهزة الطبية';
export const equipment = 'التجارة في المعدات الطبية';
export const release = 'ad'.repeat(32);
const customs = 'pub_customs_import';
const licence = 'pub_licence_active';
const months = 'pub_hotel_monthly';
const buildings = 'pub_hotels_municipality';

function chain(
  fact: Fact,
  tableName: string,
  metricKey: string,
  qualifiers: Record<string, string>,
) {
  const releaseId = fact.release_id;
  const sources = [
    makeSource({
      sourceId: tableName,
      sha256: 'af'.repeat(32),
      datasetOrPage: 'Sample ' + tableName,
      publisher: 'Study office',
    }),
  ];
  if (tableName === customs)
    sources.push(
      makeSource({
        sourceId: 'earlier',
        sha256: 'be'.repeat(32),
        datasetOrPage: 'Earlier file',
        retrievalDate: '2023-11-01',
      }),
    );
  return {
    fact_id: fact.fact_id,
    release_id: releaseId,
    binding: { metricKey, presentation: 'ordinary', qualifiers },
    sources: sources.map((row) => ({ ...row, publisherPage: null })),
    lineage: makeLineage({
      lineageId: fact.lineage_ref,
      tableName,
      releaseId,
      sourceIds: sources.map((s) => s.sourceId),
    }),
  };
}

function mountResponses(
  tool: string,
  body: object,
  summary: object,
  chains: Map<string, ReturnType<typeof chain>>,
) {
  vi.stubGlobal('crypto', webcrypto);
  const fetch = vi.fn(async (path: string, init: RequestInit) => {
    const answer =
      path === '/api/tools/' + tool
        ? body
        : path === '/api/release'
          ? summary
          : chains.get(path.split('/')[3] ?? '');
    return {
      status: answer === undefined ? 404 : 200,
      ok:
        answer !== undefined &&
        init.credentials === 'same-origin' &&
        init.redirect === 'error',
      json: async () => structuredClone(answer),
    };
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

export function packet(tool: string, releaseId = release) {
  const entries: Row[] = [];
  const facts: Fact[] = [];
  const payload: Record<string, unknown> & { entries: Row[] } = { entries };
  const body = {
    tool,
    call_id: 'a630eac5-855a-497d-a67c-46b0f5c17f06',
    status: 'OK',
    release_id: releaseId,
    engine: 'embedded',
    blocks: [] as string[],
    facts,
    payload,
    caveat_keys: [] as string[],
  };
  const summary = {
    release_id: releaseId,
    release_kind: 'public_only',
    rules_version_id: 'SYN-rules',
    tables: [customs, licence, months, buildings].map((tableName) => ({
      releaseId,
      tableName,
    })),
    hour_keys: [],
    day_keys: [],
    month_keys: [],
    artefacts: [],
    basemap_url: null,
  };
  const chains = new Map<string, ReturnType<typeof chain>>();
  function add(
    tableName: string,
    metric: string,
    period: string,
    unit: string,
    value: number,
    qualifiers: Record<string, string>,
    code?: string,
  ) {
    const geography = code
      ? { kind: 'public' as const, public_code: 'municipality:' + code }
      : { kind: 'national' as const };
    const identity = {
      geography,
      metric_key: metric,
      period,
      qualifiers,
      release_id: releaseId,
    };
    const keys = [
      ...Object.keys(identity),
      ...Object.keys(geography),
      ...Object.keys(qualifiers),
    ].sort();
    const id =
      'f_' +
      createHash('sha256')
        .update(JSON.stringify(identity, keys))
        .digest('hex')
        .slice(0, 32);
    const fact = makeFact({
      fact_id: id,
      unit,
      value,
      period,
      release_id: releaseId,
      geography,
      label_en: 'Sample measure',
      label_ar: 'مقياس تجريبي',
      reliability: 'not_applicable',
      coverage_keys: [],
      caveat_keys: tableName === customs ? ['calculated'] : [],
      lineage_ref: 'lin_' + tableName,
    });
    facts.push(fact);
    // The binding projects entry fields only, unlike the full identity above.
    const fields = { ...qualifiers };
    delete fields.indicator;
    delete fields.measure;
    delete fields.goods;
    if (fields.origin === 'others') delete fields.origin;
    chains.set(id, chain(fact, tableName, metric, fields));
    return id;
  }
  const mount = () => mountResponses(tool, body, summary, chains);
  return { add, body, entries, facts, payload, chains, summary, mount };
}

export const origins = [
  'USA',
  'DEU',
  'CHN',
  'MEX',
  'GBR',
  'CHE',
  'JPN',
  'FRA',
  'KOR',
  'ZZZ',
];
export function importsPacket(
  countries = origins,
  bars: number[] = [],
  releaseId = release,
) {
  const p = packet('imports_sheet', releaseId);
  Object.assign(p.payload, {
    period: '2024',
    goods: medicine,
    headings: ['9018', '9019', '9020', '9021', '9022'],
  });
  function amount(
    period: string,
    value: number,
    exact: number,
    bar: number,
    origin?: string,
  ) {
    const kind = !origin ? 'year' : origin === 'others' ? 'others' : 'origin';
    const qualifiers = { goods: medicine, ...(origin ? { origin } : {}) };
    p.entries.push({
      kind,
      period,
      status: 'OK',
      bar,
      ...(kind === 'origin' ? { origin: origin! } : {}),
      exact_fact_id: p.add(
        customs,
        'customs_import_qar',
        period,
        'qar',
        exact,
        qualifiers,
      ),
      fact_id: p.add(
        customs,
        'customs_import_million',
        period,
        'qar_million',
        value,
        { ...qualifiers, measure: 'million' },
      ),
    });
  }
  amount('2023', 24.1, 24_121_234.52, 241);
  amount('2024', 100, 100_000_000, 1000);
  p.entries.push({
    kind: 'partial',
    period: '2025',
    first: '2025-02',
    last: '2025-08',
    status: 'NO_DATA',
    reason_key: 'period_incomplete',
  });
  countries.forEach((origin, i) =>
    amount(
      '2024',
      13.5 - i,
      13_500_000 - i * 1_000_000,
      bars[i] ?? 135 - i * 10,
      origin,
    ),
  );
  amount('2024', 10, 10_000_000, 100, 'others');
  return p;
}

export function licencesPacket(
  chosen?: string,
  counts = [1, 2, 7, 15],
  trade = medicine,
) {
  const p = packet('licence_table');
  Object.assign(p.payload, { period: '2024-05', trade });
  const activities: Record<string, string[][]> = {
    medical_equipment: [
      ['4649501', devices],
      ['4773032', equipment],
    ],
    cafes: [
      ['5630111', 'تقديم المشروبات الساخنة و الباردة'],
      ['1000145', 'مقهى (تقديم المشروبات الساخنة)'],
    ],
    food_shops: [['745870', 'ادارة وتشغيل متاجر هايبرماركت']],
    restaurants: [['5610101', 'مطعم']],
  };
  for (const [activity_code, name_ar] of activities[trade]!) {
    for (const code of chosen ? [chosen] : ['1', '2', '3', '4', '5']) {
      const row = {
        kind: 'licences',
        activity_code: activity_code!,
        name_ar: name_ar!,
        municipality_code: code,
      };
      const value = counts[Number(code) - 1];
      p.entries.push(
        value === undefined
          ? { ...row, status: 'NO_DATA', reason_key: 'not_published' }
          : {
              ...row,
              status: 'OK',
              fact_id: p.add(
                licence,
                'active_count',
                '2024-05',
                'count',
                activity_code === '4773032' ? value + 20 : value,
                { activity: activity_code! },
                code,
              ),
            },
      );
    }
  }
  return p;
}

export function hotelsPacket(indicator = 'occupancy', releaseId = release) {
  const p = packet('hotel_sheet', releaseId);
  p.payload.indicator = indicator;
  for (const star_class of ['3 Star Hotels+', '5 Star Hotels+']) {
    for (const period of [
      '2023-12',
      ...Array.from(
        { length: 12 },
        (_, i) => '2024-' + String(i + 1).padStart(2, '0'),
      ),
    ]) {
      const row = { kind: 'month', star_class, period };
      if (period === '2024-02' && star_class === '3 Star Hotels+') {
        p.entries.push({
          ...row,
          status: 'NO_DATA',
          reason_key: 'missing_input',
        });
      } else {
        const high = star_class === '5 Star Hotels+';
        const value =
          indicator === 'occupancy' ? (high ? 78.5 : 43) : high ? 290 : 145;
        p.entries.push({
          ...row,
          status: 'OK',
          bar:
            indicator === 'occupancy' ? (high ? 785 : 430) : high ? 1000 : 500,
          fact_id: p.add(
            months,
            'hotel_' + indicator,
            period,
            indicator === 'occupancy' ? 'percent' : 'qar',
            value,
            { star_class, indicator },
          ),
        });
      }
    }
  }
  for (const facility_type of ['Hotel Apartments', 'Hotels']) {
    p.entries.push({
      kind: 'facilities',
      period: '2023',
      municipality_code: '2',
      facility_type,
      status: 'OK',
      fact_id: p.add(
        buildings,
        'facilities',
        '2023',
        'count',
        facility_type === 'Hotels' ? 12 : 4,
        { facility_type },
        '2',
      ),
    });
  }
  return p;
}

export function missingPacket(tool: string) {
  const p = packet(tool);
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = ['missing_input'];
  p.entries.push({ status: 'NO_DATA', reason_key: 'missing_input' });
  return p;
}

export type Packet = ReturnType<typeof packet>;

export function withhold(p: Packet, index: number) {
  const row = p.entries[index]!;
  for (const key of ['fact_id', 'exact_fact_id']) {
    const i = p.facts.findIndex((f) => f.fact_id === row[key]);
    if (i !== -1) p.facts.splice(i, 1);
    delete row[key];
  }
  delete row.bar;
  row.status = 'NO_DATA';
  row.reason_key = 'chain_refused';
}
