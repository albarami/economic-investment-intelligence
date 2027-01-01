/** Invented tool and lineage replies. They use the same shapes as the mounted reads. */
import { createHash, webcrypto } from 'node:crypto';
import { vi } from 'vitest';
import { makeFact, makeLineage, makeSource } from '../fixtures/facts';
import type { Fact } from '../../src/facts/types';

export const areaId = 'INVENTED-area';
const edition = '2025-03-19.0';
const releaseId = makeFact().release_id;
const caveat = 'open_listings_incomplete';
const directory = makeSource({
  sourceId: 'INVENTED-directory',
  sha256: hash('directory'),
});
const census = makeSource({
  sourceId: 'INVENTED-census',
  sha256: hash('census'),
  datasetOrPage: 'Sample census',
});
const borders = makeSource({
  sourceId: 'INVENTED-boundaries',
  sha256: hash('boundaries'),
  datasetOrPage: 'Sample districts',
});
const missing = { status: 'NO_DATA', reason_key: 'missing_input' };
export const keys = ['INVENTED-A', 'INVENTED-B', 'INVENTED-C', 'INVENTED-D'];

function credit({
  sourceId,
  publisher,
  datasetOrPage,
  licenceOrTerms,
  licenceBasis,
  termsWords,
  termsReadOn,
  retrievalDate,
}: typeof directory) {
  return {
    sourceId,
    datasetOrPage,
    licenceOrTerms,
    licenceBasis,
    termsWords,
    termsReadOn,
    retrievalDate,
    publisher: [{ kind: 'plain', text: publisher }],
    attribution: [{ kind: 'plain', text: datasetOrPage }],
  };
}

function hash(value: string) {
  return createHash('sha256').update(value).digest('hex');
}

type Options = {
  size?: number;
  kind?: 'cafes' | 'hotels' | null;
  area?: string;
  drawn?: boolean;
  districts?: string[];
  absent?: boolean;
  undated?: boolean;
};

type Bind = ReturnType<typeof factWriter>;
function factWriter({
  kind,
  tool,
  origin,
  facts,
  chains,
}: {
  kind: Options['kind'];
  tool: string;
  origin: string;
  facts: Fact[];
  chains: Map<string, unknown>;
}) {
  return function bind(
    metricKey: string,
    code: string,
    value: string | number,
    unit: string,
    period: string,
  ) {
    const resident = metricKey === 'district_residents';
    const computed = !resident && metricKey !== 'place_listing';
    const distance = metricKey === 'place_distance_metres';
    const fact_id =
      'f_' +
      hash(
        [metricKey, code, period, kind, distance ? origin : ''].join('.'),
      ).slice(0, 32);
    const lineage_ref = computed
      ? 'lin_pub_place_read_' + hash(metricKey + tool)
      : resident
        ? 'lin_pub_census_district'
        : 'lin_pub_place_fsq';
    const fact = makeFact({
      fact_id,
      lineage_ref,
      value,
      period,
      unit,
      geography: { kind: 'public', public_code: code },
      label_en: 'Invented figure',
      label_ar: 'قيمة مختلقة',
      reliability: 'not_applicable',
      coverage_keys: [],
      caveat_keys: computed ? [caveat] : [],
      evidence_status: distance ? 'inferred' : 'observed',
    });
    facts.push(fact);
    const sources = resident
      ? [census]
      : computed && tool === 'district_compare'
        ? [directory, borders]
        : [directory];
    const lineage = makeLineage({
      lineageId: lineage_ref,
      tableName: resident ? 'pub_census_district' : 'pub_place_fsq',
      sourceIds: sources.map((row) => row.sourceId),
      ...(computed
        ? {
            method: 'eii_product.tools.place_reads.' + tool,
            methodVersion: 'place-reads-v2',
          }
        : {}),
    });
    const qualifiers = computed
      ? { category: kind, ...(distance ? { origin } : {}) }
      : {};
    chains.set(fact_id, {
      fact_id,
      release_id: releaseId,
      lineage,
      sources: sources.map((row) => ({ ...row, publisherPage: null })),
      binding: { metricKey, presentation: 'ordinary', qualifiers },
    });
    return fact_id;
  };
}
function directoryRows(
  bind: Bind,
  period: string,
  categories: string[],
  districts: boolean,
  drawn: boolean,
) {
  return function listing(code: string, total: number) {
    const count = {
      status: 'OK',
      fact_id: bind('listed_place_count', code, total, 'count', period),
    };
    const members = Array.from({ length: total }, (_, i) => {
      const id =
        'INVENTED-' +
        (districts ? code.slice('district:'.length) + '-' : '') +
        i;
      const name = i < 2 ? 'INVENTED Same' : 'INVENTED Cafe ' + i;
      const name_segments =
        i < 2
          ? [{ kind: 'plain', text: name }]
          : [
              {
                kind: 'reference',
                referenceKind: 'published_text',
                value: name,
                recordId: id,
              },
            ];
      bind(
        'place_listing',
        'place:' + id,
        i < 2 ? directory.retrievalDate : name,
        i < 2 ? 'calendar_date' : 'published_text',
        'published',
      );
      return {
        entry: 'place',
        id,
        name_segments,
        name_ar: i === 1 ? [{ kind: 'plain', text: 'مقهى مختلق' }] : null,
        position: [51.4, 25 + (i === 1 ? 0 : i) / 1000],
        category: categories[i % categories.length],
        status: 'OK',
        ...(!districts && !drawn
          ? {
              fact_id: bind(
                'place_distance_metres',
                'place:' + id,
                i === 1 ? 20 : 20 + i,
                'metres',
                period,
              ),
            }
          : {}),
      };
    });
    return { count, members };
  };
}
function districtRow(
  bind: Bind,
  districts: string[],
  kind: Options['kind'],
  absent: boolean,
  listing: ReturnType<typeof directoryRows>,
) {
  return function district(district_key: string) {
    const index = keys.indexOf(district_key);
    const code = 'district:' + district_key;
    const year = index === 1 ? '2015' : '2020';
    const residents =
      index === 2
        ? missing
        : {
            status: 'OK',
            period: year,
            bar: [333, 1000, 0, 0][index],
            fact_id: bind(
              'district_residents',
              code,
              [100, 300, 0, 0][index]!,
              'count',
              year,
            ),
          };
    const result = {
      entry: 'district',
      district_key,
      name_en: district_key,
      name_ar: ['مختلقة ألف', 'مختلقة باء', 'مختلقة جيم', 'مختلقة دال'][index],
      residents,
    };
    if (!kind) return result;
    if (absent) return { ...result, listed: missing, members: [] };
    const { count, members } = listing(code, index + 1);
    return {
      ...result,
      listed: {
        ...count,
        bar: Math.round(
          (1000 * members.length) /
            Math.max(...districts.map((key) => keys.indexOf(key) + 1)),
        ),
      },
      members,
    };
  };
}
export function sample({
  size = 3,
  kind = 'cafes',
  area = areaId,
  drawn = false,
  districts,
  absent = false,
  undated = false,
}: Options = {}) {
  const tool = districts ? 'district_compare' : 'listed_near';
  const origin = hash(area);
  const categories = kind === 'hotels' ? ['hotel'] : ['cafe', 'coffee_shop'];
  const period = undated ? 'published' : edition;
  const facts: Fact[] = [];
  const chains = new Map();
  const tables = ['pub_place_fsq', 'pub_census_district', 'district'];
  const release = {
    release_id: releaseId,
    release_kind: 'public_only',
    rules_version_id: 'invented',
    tables: tables.map((tableName) => ({ releaseId, tableName })),
    artefacts: [],
    hour_keys: [],
    day_keys: [],
    month_keys: [],
    basemap_url: null,
  };
  const bind = factWriter({ kind, tool, origin, facts, chains });
  const listing = directoryRows(bind, period, categories, !!districts, drawn);
  function near() {
    if (absent) return [{ entry: 'count', ...missing }];
    const { count, members } = listing('feature:listed-' + origin, size);
    return [{ entry: 'count', ...count }, ...members];
  }
  const entries = districts
    ? districts.map(districtRow(bind, districts, kind, absent, listing))
    : near();
  const sources = districts
    ? districts.length
      ? [
          borders,
          ...(districts.some((d) => d !== keys[2]) ? [census] : []),
          ...(kind && !absent ? [directory] : []),
        ]
      : []
    : absent
      ? []
      : [directory];
  const payload = {
    entries,
    sources: sources.map(credit),
    ...(districts
      ? {}
      : { edition: absent || undated ? null : edition, kind, categories }),
  };
  const body = {
    tool,
    call_id: 'INVENTED-call',
    release_id: releaseId,
    engine: 'embedded',
    status: facts.length ? 'OK' : 'NO_DATA',
    blocks: [],
    facts,
    payload,
    caveat_keys: facts.length ? [caveat] : [caveat, 'missing_input'],
  };
  return { body, release, chains };
}

export function search(key: string) {
  const candidate = {
    kind: 'place',
    source: 'gazetteer',
    match: 'exact',
    key: 'district:' + key,
    place_kind: 'district',
    label_en: key,
    label_ar: 'مختلقة',
    source_id: borders.sourceId,
    within: null,
  };
  return {
    tool: 'resolve',
    status: 'OK',
    call_id: 'INVENTED-search',
    engine: 'embedded',
    release_id: releaseId,
    blocks: [],
    facts: [],
    caveat_keys: [],
    payload: {
      candidates: [
        candidate,
        {
          ...candidate,
          place_kind: 'zone',
          key: 'zone:z',
          label_en: 'INVENTED Zone',
        },
      ],
      sources: [borders],
    },
  };
}

export type Sample = ReturnType<typeof sample>;
export function feed(
  source:
    | Sample
    | ((
        request: Record<string, string>,
        path: string,
      ) => Sample | Promise<Sample>),
  found = search(keys[2]!),
) {
  vi.stubGlobal('crypto', webcrypto);
  const chains = new Map();
  let release: Sample['release'] | undefined;
  const request = vi.fn(async (path: string, init: RequestInit) => {
    let reply;
    if (path === '/api/tools/resolve') reply = found;
    else if (path.startsWith('/api/tools/')) {
      const value =
        typeof source === 'function'
          ? await source(JSON.parse(String(init.body)), path)
          : source;
      release = value.release;
      for (const [id, row] of value.chains) chains.set(id, row);
      reply = value.body;
    } else if (path === '/api/release') reply = release;
    else reply = chains.get(path.split('/')[3]);
    return {
      ok: !!reply,
      status: reply ? 200 : 500,
      json: async () => structuredClone(reply),
    };
  });
  vi.stubGlobal('fetch', request);
  return request;
}
