import type { PublicLayerKey } from '../../api/public-layer';
import list from '../map-questions.generated.json' with { type: 'json' };

const layers = {
  electricity_growth: 'zone_electricity_growth',
  health_centres: 'health_centres',
  planned_rail: 'rail_plan',
  land_prices: 'land_prices',
  sale_prices: 'property_prices',
  building_permits: 'construction_pipeline',
  foreign_projects: 'fdi_projects',
} as const satisfies Record<string, PublicLayerKey>;

export const examples = [
  'electricity_growth',
  'foreign_projects',
  'land_prices',
] as const satisfies readonly (keyof typeof layers)[];

const catalogue = new Map(list.questions.map((row) => [row.question_key, row]));

/** Keys come only from the matcher, the topic groups or the catalogue itself. */
export function question(key: string) {
  return catalogue.get(key)!;
}

export function hasDestination(key: string) {
  return question(key).state === 'served' && Object.hasOwn(layers, key);
}

export function destination(key: string) {
  if (hasDestination(key)) {
    return {
      kind: 'layer',
      layer: layers[key as keyof typeof layers],
    } as const;
  }
  const row = question(key);
  return {
    kind: 'sentence',
    words: list.sentences[row.read as keyof typeof list.sentences],
    next: row.next_keys.find(hasDestination) ?? examples[0],
  } as const;
}
