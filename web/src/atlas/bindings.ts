import { shortfalls } from './shortfalls';
import type { PublicLayerKey } from '../api/public-layer';
import list from '../journeys/map-questions.generated.json' with { type: 'json' };

type Binding = { state: 'filled' | 'later'; read: string; next: string | null };
export const layers = {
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
  'hotel_season',
  'land_prices',
] as const;

const filled = (read: string): Binding => ({
  state: 'filled',
  read,
  next: null,
});
const later = (read: string, next: string): Binding => ({
  state: 'later',
  read,
  next,
});

export function layerQuestion(key: string) {
  return (
    Object.hasOwn(layers, key) &&
    list.questions.some(
      (row) => row.question_key === key && row.state === 'served',
    )
  );
}

/** A question with an answer of its own: a map, or the card of a closed tool. */
export function answered(key: string) {
  return (
    layerQuestion(key) ||
    list.questions.some(
      (row) =>
        row.question_key === key &&
        row.state === 'served' &&
        row.read.startsWith('tool:'),
    )
  );
}

export function nextAvailable(key: string, choices: readonly string[]) {
  return (
    shortfalls.get(key)?.links.find(answered) ??
    choices.find(answered) ??
    examples[0]
  );
}

/** The catalogue owns the question keys. Only a mounted read may replace a later row. */
export const bindings: Readonly<Record<string, Binding>> = {
  ...Object.fromEntries(
    list.questions.map((row) => [
      row.question_key,
      answered(row.question_key)
        ? filled(row.read)
        : later(row.read, nextAvailable(row.question_key, row.next_keys)),
    ]),
  ),
  opening: filled('basemap'),
  explore: filled('map_questions'),
  place: filled('resolve'),
  address: filled('address_search'),
  point: filled('point_context'),
  buildings: filled('building_heights'),
  layers: filled('public_layer'),
  drawing: filled('make_area'),
  area: filled('site_check'),
  source: filled('source_chain'),
  compare: filled('district_compare'),
  districts_listed: filled('district_compare'),
  districts_residents: filled('district_compare'),
  guided: filled('site_check'),
  water: later('zone_water', 'electricity_growth'),
  second_site: filled('point_context'),
};
