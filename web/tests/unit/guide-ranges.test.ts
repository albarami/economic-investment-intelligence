import { expect, it } from 'vitest';
import { splitDistrict } from '../fixtures/guide-districts';
import { createRegistry } from '../../src/facts/registry';
import { acceptPayload } from '../../src/stage/layers/refuse';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { rangeScene, homes, shops } from '../fixtures/guide-ranges';
import { factId } from '../fixtures/facts';
import { plain } from '../fixtures/layers';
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

it('land district names keep the entry closed', () => {
  const { missing, accept } = checked();
  Object.assign(missing, { name_ar: [plain('حي مخترع')] });
  expect(accept()).toMatchObject({ ok: true });
  Object.assign(missing, { other_name: [plain('حي مخترع')] });
  expect(accept()).toEqual(invalid);
});

it('land district names are not admitted on electricity entries', () => {
  const payload = structuredClone(hero.payload) as unknown as LayerPayload;
  expect(answer(payload)).toMatchObject({ ok: true });
  Object.assign(payload.layers[0]!.not_ranked![0]!, {
    name_ar: [plain('حي مخترع')],
  });
  expect(answer(payload)).toEqual(invalid);
});

it.each([
  ['null', null],
  ['non-list', 'حي مخترع'],
  ['empty', []],
  ['null segment', [null]],
  ['blank', [plain('  ')]],
  ['extra field', [{ ...plain('حي مخترع'), extra: true }]],
  [
    'wrong reference',
    [
      {
        kind: 'reference',
        referenceKind: 'calendar_year',
        value: '2025',
        recordId: 'INVENTED',
      },
    ],
  ],
] as const)('land district names refuse %s', (_, name_ar) => {
  const { missing, accept } = checked();
  Object.assign(missing, { name_ar });
  expect(accept()).toEqual(invalid);
});

it.each(['7', '٧', '۷'])(
  'land district names refuse a plain digit %s',
  (digit) => {
    const { missing, accept } = checked();
    Object.assign(missing, { name_ar: [plain('حي مخترع ' + digit)] });
    expect(accept()).toEqual({ ok: false, code: 'numeral_in_plain_segment' });
  },
);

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
  const zone = layer.not_ranked![0]!;
  zone.district_code = 'district:INVENTED-district-x';
  zone.feature_id = zone.district_code + ':' + homes;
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

it('T4 accepts two outlines sharing district prices and geography', () => {
  const { layerPayload, registry } = splitDistrict();
  expect(answer(layerPayload, registry)).toMatchObject({ ok: true });
});

it.each([
  'use on two outlines',
  'use on neither outline',
  'available and missing',
  'different availability',
  'shorter availability',
  'missing district code',
  'empty states',
  'repeated feature',
  'wrong first use',
  'unknown district prefix',
  'empty district',
  'non-string district',
  'state order',
  'mixed absence',
] as const)('T4 refuses %s', (fault) => {
  const { layerPayload, registry, first, second } = splitDistrict();
  const layer = layerPayload.layers[0]!;
  switch (fault) {
    case 'use on two outlines':
      first.use_states.push({
        use_category: 'invented_use',
        reason_key: 'no_price_for_this_use',
      });
      break;
    case 'use on neither outline':
      first.use_states.pop();
      break;
    case 'available and missing':
      first.use_states.splice(1, 0, {
        use_category: 'ResidentialPrices',
        reason_key: 'no_price_for_this_use',
      });
      break;
    case 'different availability':
      second.available_uses = [...second.available_uses!].reverse();
      break;
    case 'shorter availability':
      second.available_uses = second.available_uses!.slice(0, 1);
      break;
    case 'missing district code':
      Reflect.deleteProperty(second, 'district_code');
      break;
    case 'empty states':
      layer.not_ranked = [
        first,
        second,
        {
          ...first,
          feature_id: first.district_code + ':undefined',
          use_states: [],
        },
      ];
      break;
    case 'repeated feature':
      layer.features[0]!.feature_id = second.feature_id;
      break;
    case 'wrong first use':
      first.feature_id = first.district_code + ':ResidentialPriceFlats';
      break;
    case 'unknown district prefix':
    case 'empty district':
    case 'non-string district': {
      const code =
        fault === 'empty district'
          ? 'district:'
          : fault === 'non-string district'
            ? [first.district_code]
            : 'other:invented';
      for (const zone of [first, second]) {
        Object.assign(zone, {
          district_code: code,
          feature_id: code + ':' + zone.use_states[0]!.use_category,
        });
      }
      break;
    }
    case 'state order':
      second.use_states.reverse();
      second.feature_id = second.district_code + ':invented_use';
      break;
    case 'mixed absence':
      Object.assign(second.use_states[1]!, {
        reason_key: 'no_price_in_release',
      });
      break;
  }
  expect(answer(layerPayload, registry)).toEqual(invalid);
});

it('T4 refuses duplicate priced feature ids even without gaps', () => {
  const { layerPayload, registry } = splitDistrict();
  const layer = layerPayload.layers[0]!;
  delete layer.not_ranked;
  expect(answer(layerPayload, registry)).toMatchObject({ ok: true });
  layer.features[1]!.feature_id = layer.features[0]!.feature_id;
  expect(answer(layerPayload, registry)).toEqual(invalid);
});

it('T4 checks absence across outlines even when each one is consistent', () => {
  const { layer, layerPayload, registry, missing } = rangeScene();
  const [first, second] = missing.use_states;
  layer.not_ranked = [
    { ...missing, use_states: [first!] },
    {
      ...missing,
      feature_id: missing.district_code + ':' + homes,
      use_states: [second!],
    },
  ];
  expect(answer(layerPayload, registry)).toMatchObject({ ok: true });
  Object.assign(second!, { reason_key: 'price_withheld' });
  expect(answer(layerPayload, registry)).toEqual(invalid);
});
