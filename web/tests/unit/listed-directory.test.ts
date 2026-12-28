import { afterEach, expect, it, vi } from 'vitest';
import { loadDistrictCompare, loadListedNear } from '../../src/api/place-reads';
import { feed, type Sample } from '../support/place-reads';
import replies from '../fixtures/listed-directory.json';

afterEach(() => vi.unstubAllGlobals());

const keys = ['INVENTED-district-a', 'INVENTED-district-b'];
const read = () => loadListedNear(replies.shown.area, 'cafes');

function replay(
  pair: (typeof replies)[keyof typeof replies],
  tool: 'listed_near' | 'district_compare',
) {
  const { body, chains } = pair[tool];
  const copy = structuredClone({
    body,
    chains: new Map(Object.entries(chains)),
    release: pair.release,
  }) as unknown as Sample;
  feed(copy);
  return copy;
}

it('T10 accepts the served listings and district counts', async () => {
  replay(replies.shown, 'listed_near');
  const near = await read();
  expect(near.count?.date).toBe('2026-03-21');
  expect(near.sources.map((s) => s.sourceId)).toEqual(['src-invented-zones']);
  expect(near.places.map((p) => p.id)).toEqual([
    'INVENTED-plain',
    'cafebeefdeadbeefabcdfeda',
  ]);
  expect(near.places.every((p) => p.arabic === undefined)).toBe(true);
  replay(replies.shown, 'district_compare');
  const result = await loadDistrictCompare(keys, 'cafes');
  expect(result.districts.map((d) => d.places.map((p) => p.id))).toEqual([
    near.places.map((p) => p.id),
    [],
  ]);
  expect(result.districts.map((d) => d.listed?.date)).toEqual([
    '2026-03-21',
    '2026-03-21',
  ]);
});

it.each([
  [
    'calculation table',
    'listed_place_count',
    'tableName',
    'pub_place',
    'lineage',
  ],
  ['listing table', 'place_listing', 'tableName', 'pub_place', 'source_table'],
  [
    'version',
    'listed_place_count',
    'methodVersion',
    'place-reads-v1',
    'lineage',
  ],
])(
  'T10 refuses a first-directory %s',
  async (_, metric, field, value, reason) => {
    const copy = replay(replies.shown, 'listed_near');
    const item = [...copy.chains.values()].find(
      (c) => c.binding.metricKey === metric,
    );
    item.lineage[field] = value;
    await expect(read()).rejects.toThrow(new Error(reason));
  },
);

it('T10 refuses an extra near credit', async () => {
  const copy = replay(replies.shown, 'listed_near');
  copy.body.payload.sources.push({
    ...copy.body.payload.sources[0]!,
    sourceId: 'INVENTED-extra',
  });
  await expect(read()).rejects.toThrow(new Error('credit_set'));
});

it('T10 refuses a count different from membership', async () => {
  const copy = replay(replies.shown, 'listed_near');
  copy.body.facts.find((f) => f.unit === 'count')!.value = 6;
  await expect(read()).rejects.toThrow(new Error('total'));
});

for (const form of ['withheld', 'absent'] as const) {
  it('T10 reads both served tools when the directory is ' + form, async () => {
    const pair = replies[form];
    replay(pair, 'listed_near');
    const near = await loadListedNear(pair.area, 'cafes');
    expect(near.count).toBeNull();
    expect(near.places).toEqual([]);
    expect(near.sources).toEqual([]);
    replay(pair, 'district_compare');
    const compared = await loadDistrictCompare(keys, 'cafes');
    expect(compared.districts.map((d) => d.listed)).toEqual([null, null]);
    expect(compared.districts.map((d) => d.places)).toEqual([[], []]);
  });
}
