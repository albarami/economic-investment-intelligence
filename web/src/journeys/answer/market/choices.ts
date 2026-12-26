import {
  municipalities,
  type Indicator,
  type Trade,
} from '../../../api/market-reads';
import type { Asked } from '../contract';

export const measures: readonly Indicator[] = ['occupancy', 'adr', 'revpar'];

export const marketBusinesses = {
  imports_by_origin: { medical: 'medical_equipment' },
  licences: {
    medical: 'medical_equipment',
    cafe: 'cafes',
    restaurant: 'restaurants',
    shop: 'food_shops',
    food_shop: 'food_shops',
  },
  hotel_season: { hotel: 'occupancy' },
} as const;

export function municipalityOf(asked: Asked) {
  return (Object.keys(municipalities) as (keyof typeof municipalities)[]).find(
    (code) => municipalities[code] === asked.values.municipality,
  );
}

export function marketChoice({
  key,
  values,
  subject,
}: Asked): Trade | Indicator | null {
  if (key === 'hotel_season') {
    if (values.business !== undefined && values.business !== 'hotel')
      return null;
    return subject === undefined
      ? marketBusinesses.hotel_season.hotel
      : (measures.find((m) => m === subject) ?? null);
  }
  if (key !== 'licences' && key !== 'imports_by_origin') return null;
  if (
    key === 'licences' &&
    values.municipality !== undefined &&
    !municipalityOf({ key, values })
  )
    return null;
  const choices: Readonly<Record<string, Trade>> = marketBusinesses[key];
  // The question on imports names medical equipment itself.
  const business =
    values.business ?? (key === 'imports_by_origin' ? 'medical' : undefined);
  return business && Object.hasOwn(choices, business)
    ? choices[business]!
    : null;
}
