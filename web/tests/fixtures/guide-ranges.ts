import { createRegistry } from '../../src/facts/registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { factId } from './facts';
import land from './land-price-layer.json';
import { routeInput } from './public-route-registry';

export const shops = 'invented_commercial';
export const homes = 'invented_residential';
export const district = (letter: string) =>
  'district:INVENTED-district-' + letter;
export const boundIds = [factId(0), factId(1), factId(2), factId(3)];
export const boundSource = 'INVENTED guide limits';

export function addRangeFacts(
  input: ReturnType<typeof routeInput>,
  payload: LayerPayload,
  template: Fact,
) {
  const sourceId = 'invented-guide-bounds';
  const lineageId = 'lin_invented_bounds';
  input.sources = [
    ...input.sources,
    { ...input.sources[0]!, sourceId, publisher: boundSource },
  ];
  input.lineages = [
    ...input.lineages,
    { ...input.lineages[0]!, lineageId, sourceIds: [sourceId] },
  ];
  payload.sources = [
    ...payload.sources,
    {
      ...payload.sources[0]!,
      sourceId,
      publisher: [{ kind: 'plain', text: boundSource }],
    },
  ];
  function bind(
    i: number,
    metricKey: string,
    value: number,
    letter: string,
    published = false,
  ) {
    const fact: Fact = {
      ...template,
      fact_id: factId(i),
      value,
      geography: { kind: 'public', public_code: district(letter) },
      caveat_keys: published || letter === 'c' ? [] : ['calculated'],
      unit: published ? 'qar_per_ft2' : 'qar_per_m2',
      lineage_ref: lineageId,
    };
    const row = { ...input.facts[0]!, fact, metricKey };
    input.facts = [...input.facts, row];
    return row;
  }
  function foot(i: number, letter: string) {
    return [
      bind(i, 'guide_price_low', 3229, letter),
      bind(i + 1, 'guide_price_high', 4306, letter),
      bind(i + 2, 'guide_price_low_published', 300, letter, true),
      bind(i + 3, 'guide_price_high_published', 400, letter, true),
    ];
  }
  const bounds = foot(0, 'b');
  bind(4, 'guide_price_low', 812.75, 'c');
  bind(5, 'guide_price_high', 990, 'c');
  foot(6, 'l');
  return bounds;
}

export function rangeScene() {
  const body = structuredClone(land) as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  const layer = body.payload.layers[0]!;
  const input = routeInput(body);
  const [low, high, loPub, hiPub] = boundIds;
  const range = {
    use_category: homes,
    reason_key: 'range_published',
    price_basis: 'per_ft2',
    low_fact_id: low!,
    high_fact_id: high!,
    published_low_fact_id: loPub!,
    published_high_fact_id: hiPub!,
    price_divisor: '0.09290304',
  } as const;
  const metre = {
    use_category: homes,
    reason_key: 'range_published',
    price_basis: 'per_m2',
    low_fact_id: factId(4),
    high_fact_id: factId(5),
  } as const;
  const other = {
    use_category: homes,
    reason_key: 'no_price_for_this_use',
  } as const;
  const withheld = {
    use_category: homes,
    reason_key: 'price_withheld',
  } as const;
  const absent = {
    use_category: homes,
    reason_key: 'no_price_in_release',
  } as const;
  const zones = layer.not_ranked!.map((zone, i) => ({
    ...zone,
    use_states: [[range], [metre], [withheld]][i] ?? [other],
  }));
  function extra(
    letter: string,
    first: typeof absent | typeof other,
    second: typeof absent | typeof range,
  ) {
    return {
      ...zones[0]!,
      feature_id: district(letter) + ':' + shops,
      district_code: district(letter),
      name_segments: [
        { kind: 'plain' as const, text: 'INVENTED-district-' + letter },
      ],
      available_uses: [],
      use_states: [{ ...first, use_category: shops }, second],
    };
  }
  const missing = extra('k', absent, absent);
  const alternative = extra('l', other, {
    ...range,
    low_fact_id: factId(6),
    high_fact_id: factId(7),
    published_low_fact_id: factId(8),
    published_high_fact_id: factId(9),
  });
  layer.not_ranked = [...zones, missing, alternative];
  const bounds = addRangeFacts(input, body.payload, body.facts[0]!);
  return {
    layerPayload: body.payload,
    input,
    layer,
    range,
    metre,
    other,
    withheld,
    absent,
    missing,
    bounds,
    registry: createRegistry(input),
  };
}
