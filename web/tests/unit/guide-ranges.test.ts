import { expect, it } from 'vitest';
import { createRegistry } from '../../src/facts/registry';
import { acceptPayload } from '../../src/stage/layers/refuse';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { rangeScene, homes, shops } from '../fixtures/guide-ranges';
import { factId } from '../fixtures/facts';
import hero from '../fixtures/hero-layer.json';

function answer(...args: Parameters<typeof acceptPayload>) {
  let verdict: ReturnType<typeof acceptPayload>;
  expect(() => {
    verdict = acceptPayload(...args);
  }).not.toThrow();
  return verdict!;
}

function checked() {
  const scene = rangeScene();
  const accept = () => answer(scene.layerPayload, createRegistry(scene.input));
  expect(accept()).toMatchObject({ ok: true });
  return { ...scene, accept };
}
const invalid = { ok: false, code: 'not_ranked_invalid' };
const mismatch = { ok: false, code: 'measure_on_named_feature' };
const unresolved = { ok: false, code: 'incomplete_source_chain' };

it('T5 accepts the complete partition and resolves every range id', () => {
  const { accept, bounds } = checked();
  const good = accept();
  if (good.ok)
    expect(good.draw.layers[0]!.lineages.map((r) => r.factId)).toEqual(
      expect.arrayContaining(bounds.map((b) => b.fact.fact_id)),
    );
});

for (const name of ['range', 'metre', 'other', 'withheld', 'absent'] as const) {
  for (const field of [...Object.keys(rangeScene()[name]), 'extra']) {
    it('T5 checks exact keys ' + name + ' ' + field, () => {
      const scene = checked();
      if (field === 'extra') Object.assign(scene[name], { extra: true });
      else Reflect.deleteProperty(scene[name], field);
      expect(scene.accept()).toEqual(invalid);
    });
  }
}
it.each([
  ['unknown reason', { reason_key: 'unknown' }],
  ['use in both lists', { use_category: shops }],
  ['unknown use', { use_category: 'unknown' }],
  ['invalid divisor', { price_divisor: '1' }],
  ['invalid basis', { price_basis: 'per_unit' }],
  ['empty id', { high_fact_id: ' ' }],
  ['non-string id', { low_fact_id: true }],
  ['one id twice', { high_fact_id: factId(0) }],
  ['reused across districts', { high_fact_id: factId(7) }],
  [
    'reused from a single',
    { low_fact_id: rangeScene().layer.features[0]!.fact_id },
  ],
])('T5 refuses %s', (_, patch) => {
  const { range, accept } = checked();
  Object.assign(range, patch);
  expect(accept()).toEqual(invalid);
});
it.each([
  [
    'neither list',
    [{ use_category: shops, reason_key: 'no_price_in_release' }],
  ],
  ['wrong type', ''],
  ['non-list of the right length', 'xx'],
  ['null item', [null]],
  [
    'out of order',
    [
      { use_category: homes, reason_key: 'no_price_in_release' },
      { use_category: shops, reason_key: 'no_price_in_release' },
    ],
  ],
  [
    'duplicate state',
    Array(2).fill({ use_category: shops, reason_key: 'no_price_in_release' }),
  ],
  [
    'conflicting absence',
    [
      { use_category: shops, reason_key: 'price_withheld' },
      { use_category: homes, reason_key: 'no_price_in_release' },
    ],
  ],
])('T5 refuses a use in %s', (_, states) => {
  const { missing, accept } = checked();
  Object.assign(missing, { use_states: states });
  expect(accept()).toEqual(invalid);
});
it('T5 rejects an unknown reason even without range fields', () => {
  const { withheld, accept } = checked();
  Object.assign(withheld, { reason_key: 'unknown' });
  expect(accept()).toEqual(invalid);
});
it('T5 refuses a missing list', () => {
  const { missing, accept } = checked();
  Reflect.deleteProperty(missing, 'use_states');
  expect(accept()).toEqual(invalid);
});
it('T5 refuses use_states on another layer', () => {
  const payload = structuredClone(hero.payload) as unknown as LayerPayload;
  expect(acceptPayload(payload).ok).toBe(true);
  Object.assign(payload.layers[0]!.not_ranked![0]!, { use_states: [] });
  expect(acceptPayload(payload)).toEqual(invalid);
});
it('T5 requires the range registry and every fact', () => {
  const { accept, layerPayload, range } = checked();
  expect(answer(layerPayload)).toEqual(unresolved);
  Object.assign(range, { low_fact_id: factId(10) });
  expect(accept()).toEqual(unresolved);
});
it.each([0, 1, 2, 3])('T5 checks metric at slot %i', (index) => {
  const { bounds, accept } = checked();
  bounds[index]!.metricKey = bounds[(index + 1) % 4]!.metricKey;
  expect(accept()).toEqual(mismatch);
});
it.each([
  ['wrong unit', 1, { unit: 'qar_per_ft2' }],
  ['published unit', 2, { unit: 'qar_per_m2' }],
  ['calculation missing', 0, { caveat_keys: [] }],
  ['published calculated', 3, { caveat_keys: ['calculated'] }],
  ['missing caveats', 1, { caveat_keys: null }],
  ['empty figure', 1, { value: null }],
  [
    'other place',
    1,
    {
      geography: {
        kind: 'public',
        public_code: 'district:INVENTED-district-a',
      },
    },
  ],
  ['missing place', 0, { geography: null }],
  ['other period', 1, { period: '2024' }],
  ['other lineage', 1, { lineage_ref: 'lin_pub_land_price' }],
] as const)('T5 checks %s', (_, index, patch) => {
  const { bounds, accept } = checked();
  Object.assign(bounds[index]!.fact, patch);
  expect(accept()).toEqual(mismatch);
});
it('T5 binds the limits to this district', () => {
  const { layer, accept } = checked();
  layer.not_ranked![0]!.feature_id = 'district:INVENTED-district-x';
  expect(accept()).toEqual(mismatch);
});
it('T5 checks a different verified release', () => {
  const { bounds, accept, input } = checked();
  const fact = bounds[1]!.fact;
  const releaseId = 'cd'.repeat(32);
  fact.release_id = releaseId;
  input.releases = [...input.releases, { releaseId }];
  input.tables = [...input.tables, { ...input.tables[0]!, releaseId }];
  input.lineages = [
    ...input.lineages,
    { ...input.lineages.at(-1)!, factId: fact.fact_id, releaseId },
  ];
  expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
  expect(accept()).toEqual(mismatch);
});

it.each([
  ['source list', { sourceIds: ['src-invented'] }],
  ['method', { method: 'invented.alternate' }],
  ['version', { methodVersion: 'v2' }],
  ['table', { tableName: 'pub_property_sale' }],
])('T5 checks the bound-specific %s on a resolved lineage', (_, change) => {
  const { input, bounds, accept } = checked();
  const factId = bounds[1]!.fact.fact_id;
  input.tables = [
    ...input.tables,
    { ...input.tables[0]!, tableName: 'pub_property_sale' },
  ];
  input.lineages = [
    ...input.lineages,
    { ...input.lineages.at(-1)!, factId, ...change },
  ];
  expect(createRegistry(input).resolve(factId).status).toBe('ready');
  expect(accept()).toEqual(mismatch);
});

it('T5 refuses an unknown basis without published companions', () => {
  const { metre, accept } = checked();
  Object.assign(metre, { price_basis: 'per_unit' });
  expect(accept()).toEqual(invalid);
});
it('T5 rejects a renamed id even at the right key count', () => {
  const { metre, accept } = checked();
  Object.assign(metre, { maximum: metre.high_fact_id });
  Reflect.deleteProperty(metre, 'high_fact_id');
  expect(accept()).toEqual(invalid);
});
it('T5 never combines an absent district with an available use', () => {
  const { other, accept } = checked();
  Object.assign(other, { reason_key: 'no_price_in_release' });
  expect(accept()).toEqual(invalid);
});
it('T5 refuses a non-public limit', () => {
  const { bounds, accept } = checked();
  bounds[0]!.fact.provenance = 'suppressed';
  expect(accept()).toEqual({ ok: false, code: 'not_public' });
});
it('T5 refuses the wrong geography kind with the right code', () => {
  const { bounds, accept } = checked();
  bounds[0]!.fact.geography.kind = 'national';
  expect(accept()).toEqual(mismatch);
});
it('T5 rejects a non-object at the right state count', () => {
  const { layer, accept } = checked();
  Object.assign(layer.not_ranked![0]!, { use_states: [null] });
  expect(accept()).toEqual(invalid);
});
it('T5 refuses a list attached directly to another layer', () => {
  const payload = structuredClone(hero.payload) as unknown as LayerPayload;
  expect(acceptPayload(payload).ok).toBe(true);
  Object.assign(payload.layers[0]!, { use_states: [] });
  expect(acceptPayload(payload)).toEqual(invalid);
});

it('T5 refuses a different lineage with identical source metadata', () => {
  const { bounds, accept, input } = checked();
  const lineageId = 'lin_invented_alternate';
  input.lineages = [
    ...input.lineages,
    { ...input.lineages.at(-1)!, lineageId },
  ];
  const high = bounds[1]!.fact;
  high.lineage_ref = lineageId;
  expect(createRegistry(input).resolve(high.fact_id).status).toBe('ready');
  expect(accept()).toEqual(mismatch);
});

it('T5 reserves a single price published id for that feature', () => {
  const { range, layer, accept } = checked();
  Object.assign(range, {
    published_high_fact_id: layer.features[0]!.published_price_fact_id,
  });
  expect(accept()).toEqual(invalid);
});

it('T5 requires a resolvable anchor for the guide issue', () => {
  const { layer, accept } = checked();
  layer.source_chain_fact_id = factId(10);
  expect(accept()).toEqual(unresolved);
});

it('T5 requires attribution for a source unique to the limits', () => {
  const { layerPayload, accept } = checked();
  layerPayload.sources = layerPayload.sources.slice(0, -1);
  expect(accept()).toEqual({ ok: false, code: 'missing_attribution' });
});
