import { afterEach, expect, it, vi } from 'vitest';
import {
  areaId,
  feed,
  keys,
  sample,
  type Sample,
} from '../support/place-reads';
import { formatFactValue } from '../../src/facts/formatters';

const api = Object.values(
  import.meta.glob<typeof import('../../src/api/place-reads')>(
    '../../src/api/place-reads.ts',
    { eager: true },
  ),
)[0];
const pair = keys.slice(0, 2);
const nearby = () => api?.loadListedNear(areaId, 'cafes');
const districts = () => api?.loadDistrictCompare(pair, 'cafes');

afterEach(() => vi.unstubAllGlobals());

for (const lang of ['en', 'ar'] as const) {
  it('T1 reads both tools and shared chains in ' + lang, async () => {
    const a = sample();
    const calls = feed(a);
    const read = await nearby();
    expect(read?.places.map((p) => p.id)).toEqual([
      'INVENTED-0',
      'INVENTED-1',
      'INVENTED-2',
    ]);
    expect(read?.count?.date).toBe('2025-03-19');
    expect(calls.mock.calls[0]).toMatchObject([
      '/api/tools/listed_near',
      {
        method: 'POST',
        credentials: 'same-origin',
        redirect: 'error',
        cache: 'no-store',
      },
    ]);
    expect(JSON.parse(String(calls.mock.calls[0]![1].body))).toEqual({
      area_id: areaId,
      kind: 'cafes',
    });
    expect(
      calls.mock.calls.filter(([url]) => url.endsWith('/lineage')),
    ).toHaveLength(3);
    const b = sample({ districts: pair });
    const post = feed(b);
    const comparison = await districts();
    expect(JSON.parse(String(post.mock.calls[0]![1].body))).toEqual({
      districts: pair,
      kind: 'cafes',
    });
    expect(comparison?.districts.map((d) => d.key)).toEqual(pair);
    for (const [answer, data] of [
      [read, a],
      [comparison, b],
    ] as const) {
      for (const fact of data.body.facts) {
        const item = answer?.registry.resolve(fact.fact_id);
        expect(item).toMatchObject({
          status: 'ready',
          binding: { fact },
          display: 'value',
        });
        expect(formatFactValue(fact.value, fact.unit, lang).ok).toBe(true);
      }
    }
    const noKind = feed(sample({ districts: pair, kind: null }));
    expect(
      (await api?.loadDistrictCompare(pair))?.districts[0]?.listed,
    ).toBeNull();
    expect(JSON.parse(String(noKind.mock.calls[0]![1].body))).toEqual({
      districts: pair,
    });
  });
}

it('T1 accepts a shape, the frame corners and a directory with no edition', async () => {
  const set = sample({ drawn: true, size: 2 });
  Object.assign(set.body.payload.entries[1]!, { position: [50.7, 24.4] });
  Object.assign(set.body.payload.entries[2]!, { position: [51.7, 26.2] });
  feed(set);
  expect(
    (await api?.loadListedNear(areaId, 'cafes', false))?.places.map(
      (p) => p.distanceId,
    ),
  ).toEqual([null, null]);
  feed(sample({ undated: true, size: 0 }));
  expect((await nearby())?.count?.date).toBeNull();
  feed(sample({ districts: [] }));
  expect((await districts())?.districts).toEqual([]);
});

function alter(set: Sample, path: string, replacement: unknown) {
  const [head, ...tail] = path.split('.');
  const first = set.body.facts[0]?.fact_id;
  let node = head === 'chain' ? set.chains.get(first) : set.body;
  const last = tail.pop()!;
  for (const key of tail) node = node[key];
  if (replacement === undefined) delete node[last];
  else node[last] = replacement;
}

type Fault = [string, string, unknown, string];
const nearFaults: Fault[] = [
  [
    'extra name segment field',
    'body.payload.entries.1.name_segments.0.other',
    true,
    'segments',
  ],
  [
    'empty source name',
    'body.payload.sources.0.attribution.0.text',
    ' ',
    'segments',
  ],
  [
    'unexpected map credit',
    'body.payload.sources.1',
    sample({ districts: pair }).body.payload.sources[0],
    'credit_set',
  ],
  [
    'hostile nested reference',
    'body.payload.entries.3.name_segments.0.value',
    {},
    'reference',
  ],
  [
    'missing name segment',
    'body.payload.entries.1.name_segments',
    undefined,
    'chain_refused',
  ],
  ['whitespace in period', 'body.facts.0.period', '   ', 'chain_refused'],
  ['missing lineage id', 'body.facts.1.lineage_ref', '', 'chain_refused'],
  [
    'missing geography code',
    'body.facts.1.geography.public_code',
    '',
    'chain_refused',
  ],
  ['missing English label', 'body.facts.1.label_en', '', 'chain_refused'],
  ['invalid suffix', 'body.payload.edition', '2025-03-19.bad', 'edition'],
  ['bad place key', 'body.payload.entries.1.id', 'invalid id', 'place'],
  [
    'invalid credit date',
    'body.payload.sources.0.retrievalDate',
    'bad',
    'credit_fields',
  ],
  [
    'bad credit publisher',
    'body.payload.sources.0.publisher.0.text',
    'Another publisher',
    'credit',
  ],
  [
    'bad credit attribution',
    'body.payload.sources.0.attribution.0.text',
    'Another title',
    'credit',
  ],
  ['malformed hash', 'chain.sources.0.sha256', 'short', 'hash'],
  [
    'reused fact',
    'body.payload.entries.2.fact_id',
    sample().body.facts[2]!.fact_id,
    'fact',
  ],
  ['invalid period of listing', 'body.facts.1.period', '2020', 'listing'],
  ['empty label', 'body.facts.0.label_ar', '', 'chain_refused'],
  ['wrong notice', 'body.facts.0.caveat_keys', [], 'measure'],
  ['unexpected coverage', 'body.facts.0.coverage_keys', ['x'], 'metadata'],
  [
    'wrong reference kind',
    'body.payload.entries.3.name_segments.0.referenceKind',
    'calendar_year',
    'reference',
  ],
  ['malformed retrieval date', 'body.facts.1.value', 'bad', 'listing'],
  [
    'credit has no publisher',
    'body.payload.sources.0.publisher',
    [],
    'segments',
  ],
  ['wrong calculation chain', 'chain.release_id', 'bad', 'binding'],
  ['wrong chain identity', 'chain.lineage.lineageId', 'bad', 'lineage'],
  ['wrong chain class', 'chain.lineage.inputClasses', ['synthetic'], 'lineage'],
  ['unknown presentation', 'chain.binding.presentation', 'change', 'binding'],

  ['wrong tool', 'body.tool', 'district_compare', 'tool'],
  ['engine', 'body.engine', 'unknown', 'tool'],
  ['extra field', 'body.extra', true, 'chain_refused'],
  ['missing call', 'body.call_id', undefined, 'chain_refused'],
  ['blocks', 'body.blocks', [{}], 'tool'],
  ['non-list facts', 'body.facts', {}, 'array'],
  ['wrong status', 'body.status', 'NO_DATA', 'status'],
  ['wrong caveat', 'body.caveat_keys', [], 'status'],
  ['wrong kind', 'body.payload.kind', 'gyms', 'kind'],
  ['categories', 'body.payload.categories', ['cafe'], 'kind'],
  ['invalid day', 'body.payload.edition', '2025-02-30.0', 'edition'],
  ['absent field', 'body.payload.edition', undefined, 'chain_refused'],
  ['empty entries', 'body.payload.entries', [], 'count'],
  ['first slot', 'body.payload.entries.0.entry', 'place', 'count'],
  ['bad count status', 'body.payload.entries.0.status', 'unknown', 'count'],
  ['wrong size', 'body.facts.0.value', 7, 'total'],
  [
    'missing distance',
    'body.payload.entries.1.fact_id',
    undefined,
    'chain_refused',
  ],
  [
    'unbound distance',
    'body.payload.entries.1.fact_id',
    'f_' + 'c'.repeat(32),
    'fact',
  ],
  ['wrong entry', 'body.payload.entries.1.entry', 'other', 'place'],
  ['place status', 'body.payload.entries.1.status', 'NO_DATA', 'place'],
  ['unlisted category', 'body.payload.entries.1.category', 'hotel', 'place'],
  [
    'place id twice',
    'body.payload.entries.2.id',
    'INVENTED-0',
    'duplicate_place',
  ],
  ['place id empty', 'body.payload.entries.1.id', '', 'chain_refused'],
  ['place unknown key', 'body.payload.entries.1.other', 'x', 'chain_refused'],
  ['outside west', 'body.payload.entries.1.position', [50.6, 25], 'position'],
  ['outside east', 'body.payload.entries.1.position', [51.8, 25], 'position'],
  ['outside south', 'body.payload.entries.1.position', [51, 24.3], 'position'],
  ['outside north', 'body.payload.entries.1.position', [51, 26.3], 'position'],
  ['array length', 'body.payload.entries.1.position', [51, 25, 0], 'position'],
  [
    'string longitude',
    'body.payload.entries.1.position',
    ['51', 25],
    'position',
  ],
  [
    'name as plain number',
    'body.payload.entries.1.name_segments.0.text',
    'Cafe 4',
    'segments',
  ],
  ['bad Arabic name', 'body.payload.entries.2.name_ar', [], 'segments'],
  [
    'wrong name reference',
    'body.payload.entries.3.name_segments.0.recordId',
    'INVENTED-1',
    'reference',
  ],
  ['name text disagrees', 'body.facts.5.value', 'INVENTED Cafe 8', 'listing'],
  [
    'name source missing',
    'body.facts.1.geography.public_code',
    'place:elsewhere',
    'listing',
  ],
  ['extra fact field', 'body.facts.1.other', 'x', 'chain_refused'],
  ['public class', 'body.facts.0.input_classes', ['synthetic'], 'metadata'],
  ['other release', 'body.facts.0.release_id', 'other', 'metadata'],
  ['not public', 'body.facts.0.provenance', 'synthetic', 'metadata'],
  ['extra geography', 'body.facts.0.geography.area_id', 'x', 'chain_refused'],
  [
    'unsupported geography',
    'body.facts.0.geography.kind',
    'national',
    'metadata',
  ],
  ['invalid fact id', 'body.facts.0.fact_id', 'other', 'metadata'],
  [
    'distance of another place',
    'body.facts.2.geography.public_code',
    'place:INVENTED-1',
    'geography',
  ],
  [
    'count of another area',
    'body.facts.0.geography.public_code',
    'feature:listed-' + 'b'.repeat(64),
    'geography',
  ],
  [
    'distance of another edition',
    'body.facts.2.period',
    '2024-03-19.0',
    'period',
  ],
  ['distance evidence', 'body.facts.2.evidence_status', 'observed', 'measure'],
  ['distance unit', 'body.facts.2.unit', 'count', 'measure'],
  ['distance negative', 'body.facts.2.value', -1, 'measure'],
  ['distance fractional', 'body.facts.2.value', 1.5, 'measure'],
  ['extra source', 'body.payload.sources.0.other', 'extra', 'chain_refused'],
  ['credit absent', 'body.payload.sources', [], 'credit'],
  ['source title', 'body.payload.sources.0.datasetOrPage', 'other', 'credit'],
  ['cut credit', 'body.payload.sources.0.licenceOrTerms', 'wrong', 'credit'],
  ['cut chain', 'chain.sources.0.sha256', '', 'chain_refused'],
  ['different method', 'chain.lineage.method', 'other', 'lineage'],
  ['version', 'chain.lineage.methodVersion', 'other', 'lineage'],
  ['unbound citation', 'chain.lineage.sourceIds', ['other'], 'lineage'],
  ['other identity', 'chain.fact_id', 'other', 'binding'],
  ['other metric', 'chain.binding.metricKey', 'district_residents', 'binding'],
  [
    'other kind binding',
    'chain.binding.qualifiers.category',
    'gyms',
    'qualifiers',
  ],
  [
    'extra qualifier',
    'chain.binding.qualifiers.unexpected',
    'x',
    'chain_refused',
  ],
  ['wrong table', 'chain.lineage.tableName', 'pub_census_district', 'lineage'],
];
const districtFaults: Fault[] = [
  ['wrong district row', 'body.payload.entries.0.entry', 'place', 'district'],
  ['wrong residents', 'body.facts.0.evidence_status', 'inferred', 'measure'],
  ['district size', 'body.payload.entries.0.members', [], 'total'],

  ['extra kind', 'body.payload.kind', 'cafes', 'chain_refused'],
  ['wrong order', 'body.payload.entries.0.district_key', keys[1], 'order'],
  [
    'missing field',
    'body.payload.entries.1.name_ar',
    undefined,
    'chain_refused',
  ],
  ['digit in name', 'body.payload.entries.0.name_en', 'INVENTED 2', 'district'],
  [
    'extra member field',
    'body.payload.entries.0.members.0.fact_id',
    'x',
    'chain_refused',
  ],
  [
    'same id across districts',
    'body.payload.entries.1.members.0.id',
    'INVENTED-INVENTED-A-0',
    'duplicate_place',
  ],
  ['wrong district count', 'body.facts.1.value', 2, 'total'],
  [
    'wrong district',
    'body.facts.0.geography.public_code',
    'district:INVENTED-B',
    'geography',
  ],
  ['wrong year', 'body.payload.entries.0.residents.period', '2015', 'period'],
  [
    'invalid year',
    'body.payload.entries.0.residents.period',
    'unknown',
    'year',
  ],
  ['bad bar upper', 'body.payload.entries.0.listed.bar', 1001, 'bar'],
  ['bad bar lower', 'body.payload.entries.1.residents.bar', -1, 'bar'],
  ['bad bar type', 'body.payload.entries.0.listed.bar', true, 'bar'],
  ['bad bar fraction', 'body.payload.entries.0.residents.bar', 0.5, 'bar'],
  [
    'missing bar',
    'body.payload.entries.0.residents.bar',
    undefined,
    'chain_refused',
  ],
  [
    'unknown measure status',
    'body.payload.entries.0.residents.status',
    'not_ok',
    'measure_status',
  ],
  [
    'measure unknown field',
    'body.payload.entries.0.listed.period',
    '2023',
    'chain_refused',
  ],
  [
    'inconsistent directory',
    'body.facts.4.period',
    '2026-04-02.0',
    'edition_mismatch',
  ],
];

for (const [label, path, replacement, reason] of [
  ...nearFaults,
  ...districtFaults,
]) {
  it('T1 refuses ' + label, async () => {
    const compare = districtFaults.some(([name]) => name === label);
    const data = sample(compare ? { districts: pair } : {});
    alter(data, path, replacement);
    feed(data);
    await expect(
      Promise.resolve(compare ? districts() : nearby()),
    ).rejects.toThrow(new Error(reason));
  });
}

const special: [string, (data: Sample) => void, string][] = [
  [
    'duplicate fact',
    (d) => d.body.facts.push(d.body.facts[0]!),
    'duplicate_fact',
  ],
  [
    'extra fact',
    (d) =>
      d.body.facts.push({
        ...d.body.facts[0]!,
        fact_id: 'f_' + 'c'.repeat(32),
      }),
    'unused_fact',
  ],
  [
    'credit twice',
    (d) => d.body.payload.sources.push(d.body.payload.sources[0]!),
    'duplicate_source',
  ],
  [
    'wrong origin',
    (d) => {
      d.chains.get(d.body.facts[2]!.fact_id).binding.qualifiers.origin =
        'other';
    },
    'qualifiers',
  ],
  [
    'wrong release summary',
    (d) => {
      d.body.release_id = 'elsewhere';
      d.body.facts.forEach((f) => (f.release_id = 'elsewhere'));
    },
    'release',
  ],
  [
    'wrong release with a published chain',
    (d) => {
      d.body.release_id = 'elsewhere';
      d.body.facts.forEach((f) => (f.release_id = 'elsewhere'));
    },
    'chain_refused',
  ],
  ['missing chain', (d) => d.chains.delete(d.body.facts[0]!.fact_id), 'http'],
  ['missing listing fact', (d) => d.body.facts.splice(1, 1), 'listing'],
  [
    'cut published source',
    (d) => {
      d.chains.get(d.body.facts[1]!.fact_id).lineage.tableName =
        'pub_census_district';
    },
    'source_table',
  ],
  [
    'conflicting chains',
    (d) => {
      d.chains.get(d.body.facts[0]!.fact_id).sources[0].sha256 = 'a'.repeat(64);
    },
    'source_conflict',
  ],
];
for (const [label, change, reason] of special) {
  it('T1 refuses ' + label, async () => {
    const set = sample(label === 'wrong release summary' ? { size: 0 } : {});
    change(set);
    feed(set);
    await expect(Promise.resolve(nearby())).rejects.toThrow(new Error(reason));
  });
}

it('T1 refuses bad requests before transport', async () => {
  const calls = feed(sample());
  for (const input of [
    [],
    [...keys, 'INVENTED-E'],
    [keys[0]!, keys[0]!],
    [''],
  ]) {
    await expect(
      Promise.resolve(api?.loadDistrictCompare(input)),
    ).rejects.toThrow(new Error('districts'));
  }
  await expect(
    Promise.resolve(api?.loadListedNear(areaId, 'unknown' as never)),
  ).rejects.toThrow(new Error('request'));
  await expect(
    Promise.resolve(api?.loadDistrictCompare(pair, 'unknown' as never)),
  ).rejects.toThrow(new Error('request'));
  await expect(
    Promise.resolve(api?.loadListedNear('', 'cafes')),
  ).rejects.toThrow(new Error('area'));
  await expect(
    Promise.resolve(api?.loadListedNear(areaId, undefined as never)),
  ).rejects.toThrow(new Error('request'));
  await expect(
    Promise.resolve(api?.loadDistrictCompare(pair, ['cafes'] as never)),
  ).rejects.toThrow(new Error('request'));
  expect(calls).not.toHaveBeenCalled();
});

it('T1 refuses bad missing-data reasons, hidden members and incomplete district replies', async () => {
  const gap = sample({ absent: true });
  alter(gap, 'body.payload.entries.0.reason_key', 'different');
  feed(gap);
  await expect(Promise.resolve(nearby())).rejects.toThrow(new Error('missing'));
  const mystery = sample({ absent: true, districts: pair });
  alter(mystery, 'body.payload.entries.0.members', [{}]);
  feed(mystery);
  await expect(Promise.resolve(districts())).rejects.toThrow(
    new Error('missing_members'),
  );
  const short = sample({ districts: [keys[0]!] });
  feed(short);
  await expect(Promise.resolve(districts())).rejects.toThrow(
    new Error('district_count'),
  );
  const extra = sample({ absent: true });
  alter(extra, 'body.payload.edition', '2025-03-19.0');
  feed(extra);
  await expect(Promise.resolve(nearby())).rejects.toThrow(
    new Error('missing_directory'),
  );
});

it('T1 refuses an uncredited district even when no census row exists', async () => {
  const single = [keys[2]!];
  const value = sample({ districts: single, kind: null });
  value.body.payload.sources = [];
  feed(value);
  await expect(
    Promise.resolve(api?.loadDistrictCompare(single)),
  ).rejects.toThrow(new Error('district_credit'));
});

it('T1 refuses a blank computed lineage before reading the chain', async () => {
  const set = sample();
  alter(set, 'body.facts.0.lineage_ref', '');
  const calls = feed(set);
  await expect(Promise.resolve(nearby())).rejects.toThrow(
    new Error('chain_refused'),
  );
  expect(calls).toHaveBeenCalledTimes(1);
});
