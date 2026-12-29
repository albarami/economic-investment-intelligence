import { act } from '@testing-library/react';
import { onTestFinished, vi } from 'vitest';
import { createRegistry } from '../../src/facts/registry';
import type { Fact } from '../../src/facts/types';
import type { Language } from '../../src/i18n';
import { overlayFor } from '../../src/stage/layers/overlay';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { mountedStage } from '../unit/drawn-stage';
import land from './land-price-layer.json';
import { middleOf } from './middle-of-map';
import { addRangeFacts, rangeScene } from './guide-ranges';
import { routeInput } from './public-route-registry';

export const guideUses = [
  ['CommercialPrices', 'Shops and offices', 'محلات ومكاتب'],
  ['ResidentialPrices', 'Homes', 'مساكن'],
  ['ResidentialCityCenter', 'Homes in the city centre', 'مساكن في وسط المدينة'],
  ['ResidentialPriceFlats', 'Flats', 'شقق'],
  ['ResidentialPriceVillas', 'Villas', 'فلل'],
  ['invented_use', 'invented_use', 'invented_use'],
] as const;

const eastCode = 'district:INVENTED-district-b';
export const partial = eastCode + ':CommercialPrices';
export const choices = ['ResidentialPrices', 'ResidentialPriceVillas'];

export function guideGaps(available: string[]) {
  return guideUses
    .filter(([use]) => !available.includes(use))
    .map(([use_category]) => ({
      use_category,
      reason_key: available.length
        ? ('no_price_for_this_use' as const)
        : ('no_price_in_release' as const),
    }));
}

/** Adjacent districts. A has every price. B has homes and villas only. */
export function districts(available = choices) {
  const body = structuredClone(land) as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  const layer = body.payload.layers[0]!;
  const [west, , east] = layer.features;
  const ring = [
    [3, 0],
    [6, 0],
    [6, 3],
    [3, 3],
    [3, 0],
  ] as const;
  const facts = [...body.facts];
  body.facts = [];
  layer.features = guideUses.flatMap(([use]) =>
    (available.includes(use) ? [west!, east!] : [west!]).map((source) => {
      const fact = facts[body.facts.length]!;
      const published = facts[body.facts.length + 1]!;
      const id = source === east ? eastCode : 'district:INVENTED-district-a';
      fact.geography.public_code = id;
      published.geography.public_code = id;
      body.facts.push(fact, published);
      return {
        ...source,
        feature_id: 'land:' + use + (source === east ? ':b' : ':a'),
        ring: source === east ? ring : source.ring,
        class_group: use,
        class_id: 'band_low',
        fact_id: fact.fact_id,
        published_price_fact_id: published.fact_id,
      };
    }),
  );
  layer.class_breaks = guideUses.map(([use]) => ({
    group_key: use,
    breaks: [
      {
        class_id: 'band_low',
        fact_id: layer.features.find((f) => f.class_group === use)!.fact_id!,
      },
    ],
  }));
  layer.not_ranked = [
    {
      feature_id: eastCode + ':' + guideGaps(available)[0]!.use_category,
      district_code: eastCode,
      reason_key: 'no_single_price_here',
      available_uses: available,
      use_states: guideGaps(available),
      ring,
      name_segments: east!.name_segments!,
    },
  ];
  const input = routeInput(body);
  return { layerPayload: body.payload, registry: createRegistry(input), input };
}

/** A gap beside the first range and a withheld row beside the second. */
export function splitDistrict() {
  const { layerPayload, input } = districts();
  const { range, metre } = rangeScene();
  addRangeFacts(input, layerPayload, input.facts[0]!.fact);
  for (const { fact } of input.facts)
    if ([metre.low_fact_id, metre.high_fact_id].includes(fact.fact_id))
      fact.geography.public_code = eastCode;
  const layer = layerPayload.layers[0]!;
  const zone = layer.not_ranked![0]!;
  const gaps = guideGaps(choices);
  const first = {
    ...zone,
    use_states: [{ ...range, use_category: 'CommercialPrices' }, gaps[2]!],
  };
  const second = {
    ...zone,
    feature_id: eastCode + ':ResidentialCityCenter',
    ring: zone.ring!.map(([x, y]) => [x! + 6, y!]),
    use_states: [
      { ...metre, use_category: 'ResidentialCityCenter' },
      { ...gaps[3]!, reason_key: 'price_withheld' as const },
    ],
  };
  layer.not_ranked = [first, second];
  return {
    layerPayload,
    input,
    registry: createRegistry(input),
    first,
    second,
    metre,
  };
}

/** Keep the very same clock overlay and let Stage deliver its snapshots. */
export async function guideMap(language: Language, scene = districts()) {
  const centre = middleOf(4, 1);
  const clock = overlayFor(null, null, undefined, true);
  if (!('setPayloadLayers' in clock)) throw Error('clock overlay fixture');
  const view = await mountedStage(language);
  const source = overlayFor(scene.layerPayload, null, scene.registry, true);
  vi.mocked(view.handle.mountOverlay).mockImplementation((incoming) => {
    clock.setPayloadLayers(incoming.getPayloadLayers!());
  });
  clock.onAdd(centre.target);
  vi.spyOn(clock, 'pickObject').mockReturnValue(null);
  onTestFinished(() => {
    clock.onRemove(centre.target);
    source.onRemove(centre.target);
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });
  await view.change({ ...scene, overlayFactory: () => source });
  function press(east = 4) {
    const props = clock._props as unknown as {
      onClick: (info: object) => void;
    };
    act(() => props.onClick({ x: 320, y: 240, coordinate: [east, 1] }));
  }
  return { ...view, clock, press, layer: scene.layerPayload.layers[0]! };
}
