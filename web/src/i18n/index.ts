import atlasAr from './parts/atlas.ar.json' with { type: 'json' };
import atlasEn from './parts/atlas.en.json' with { type: 'json' };
import ar from './ar.json' with { type: 'json' };
import en from './en.json' with { type: 'json' };
import answerAr from './parts/answer.ar.json' with { type: 'json' };
import answerEn from './parts/answer.en.json' with { type: 'json' };
import guideAr from './parts/guide.ar.json' with { type: 'json' };
import guideEn from './parts/guide.en.json' with { type: 'json' };
import marketAr from './parts/market.ar.json' with { type: 'json' };
import marketEn from './parts/market.en.json' with { type: 'json' };
import openingAr from './parts/opening.ar.json' with { type: 'json' };
import openingEn from './parts/opening.en.json' with { type: 'json' };
import pickAr from './parts/pick.ar.json' with { type: 'json' };
import pickEn from './parts/pick.en.json' with { type: 'json' };
import placesAr from './parts/places.ar.json' with { type: 'json' };
import placesEn from './parts/places.en.json' with { type: 'json' };
import rangeAr from './parts/range.ar.json' with { type: 'json' };
import rangeEn from './parts/range.en.json' with { type: 'json' };

export type Language = 'en' | 'ar';

/** The words of a part under construction stand in its own two files. The join
 * of the parts moves them into the two main files and removes these. */
const ENGLISH = {
  ...en.strings,
  ...atlasEn.strings,
  ...answerEn.strings,
  ...guideEn.strings,
  ...marketEn.strings,
  ...openingEn.strings,
  ...pickEn.strings,
  ...placesEn.strings,
  ...rangeEn.strings,
};

export type StringKey = keyof typeof ENGLISH;

const TABLES: Readonly<
  Record<Language, Readonly<Partial<Record<StringKey, string>>>>
> = {
  en: ENGLISH,
  ar: {
    ...ar.strings,
    ...atlasAr.strings,
    ...answerAr.strings,
    ...guideAr.strings,
    ...marketAr.strings,
    ...openingAr.strings,
    ...pickAr.strings,
    ...placesAr.strings,
    ...rangeAr.strings,
  },
};

export function direction(language: Language): 'ltr' | 'rtl' {
  return language === 'ar' ? 'rtl' : 'ltr';
}

export function text(language: Language, key: StringKey): string {
  const table = TABLES[language];
  const value = table[key];
  if (typeof value !== 'string') {
    throw new Error(`Missing string ${key}`);
  }
  return value;
}

export function hasText(key: string): key is StringKey {
  return Object.hasOwn(ENGLISH, key);
}

export function unitWord(language: Language, unit: string): string | null {
  const key = `unit.${unit}` as StringKey;
  if (!(key in ENGLISH)) return null;
  return text(language, key);
}

/** Metrics with a more specific unit than a general count of people. */
const COUNT_UNITS: Readonly<Record<string, StringKey>> = {
  transit_users: 'unit.users',
  transit_users_year: 'unit.users',
  size_establishments: 'unit.establishments',
  size_employees: 'unit.employees',
  residents_count: 'unit.residents',
  pay_paid_workers: 'unit.paidWorkers',
  issued_count: 'pick.unit.licences',
  issued_total: 'pick.unit.licences',
  cancelled_count: 'pick.unit.licences',
  cancelled_total: 'pick.unit.licences',
  cancelled_without_bulk: 'pick.unit.licences',
  district_residents: 'unit.residents',
  census_residents: 'unit.residents',
  municipality_residents: 'unit.residents',
  firms_per_tower: 'unit.firms',
  district_sale_count: 'unit.deals',
  building_permits: 'unit.building_permits',
  building_height_pairs: 'unit.buildings',
  places_in_reach: 'pick.unit.places',
  listed_place_count: 'places.entries',
  municipality_licences_active: 'pick.unit.licences',
  municipality_permit_documents: 'pick.unit.documents',
};

export function unitLabel(
  language: Language,
  unit: string,
  metricKey: string,
  indicator?: string,
): string | null {
  // Their row names what is counted before the figure.
  if (
    unit === 'count' &&
    (metricKey === 'active_count' || metricKey === 'facilities')
  )
    return null;
  if (unit === 'count' && metricKey === 'venue_visits') {
    if (indicator === 'patient_visits')
      return text(language, 'unit.patientVisits');
    if (indicator === 'visitors') return text(language, 'unit.visitors');
  }
  if (unit === 'count' && Object.hasOwn(COUNT_UNITS, metricKey))
    return text(language, COUNT_UNITS[metricKey] as StringKey);
  if (unit === 'ratio' && metricKey === 'size_employees_per_establishment')
    return text(language, 'unit.employeesPerSite');
  return unitWord(language, unit);
}

export function reviewMarks(): readonly string[] {
  return Object.values({
    ...ar.review,
    ...atlasAr.review,
    ...answerAr.review,
    ...guideAr.review,
    ...marketAr.review,
    ...openingAr.review,
    ...pickAr.review,
    ...placesAr.review,
    ...rangeAr.review,
  });
}
