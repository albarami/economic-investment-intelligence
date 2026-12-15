/** Invented context values, never provider data. */
import type { ContextPayload } from '../../src/cards/PublicContextCard';
import { createRegistry } from '../../src/facts/registry';
import {
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  twoSourceInput,
} from './facts';

export const contextPayloads: readonly ContextPayload[] = [
  { family: 'night_lights', state: 'ready', factId: factId(0) },
  {
    family: 'venue_busyness',
    state: 'ready',
    factId: factId(1),
    retrievedOn: '2026-01-01',
    providerUpdatedOn: null,
    day: 'monday',
    hour: '9',
  },
  {
    family: 'population_age_sex',
    state: 'ready',
    factId: factId(2),
    ageBand: '20',
    sex: 'female',
  },
];

export function contextInput() {
  const tables = [
    'pub_night_lights',
    'pub_venue_busyness',
    'pub_pop_agesex_grid',
  ];
  const metrics = [
    'night_lights_radiance',
    'venue_busyness_index',
    'population_grid_people',
  ];
  const units = ['radiance_nw_cm2_sr', 'relative_index', 'count'];
  const periods = ['2024-01', '2026-01-01', '2025'];
  const caveats = [
    'night_lights_not_activity',
    'relative_busyness_not_people',
    'grid_cells_summed',
  ];
  const facts = tables.map((table, index) =>
    makeBinding({
      metricKey: metrics[index],
      ...(index === 1
        ? { qualifiers: { day_of_week: 'monday', hour: '9' } }
        : index === 2
          ? { qualifiers: { age_band: '20', sex: 'female' as const } }
          : {}),
      fact: makeFact({
        fact_id: factId(index),
        value: [7, 40, 23][index],
        unit: units[index],
        period: periods[index],
        lineage_ref: `lin_${table}`,
        caveat_keys: [caveats[index] ?? ''],
        geography:
          index === 1
            ? { kind: 'public', public_code: 'place:fixture_venue' }
            : { kind: 'area_shape', area_id: 'fixture_area' },
        label_en: [
          'Night-time radiance',
          'BestTime relative busyness',
          'Population by age and sex',
        ][index],
        label_ar: [
          'الإشعاع الضوئي الليلي',
          'مؤشر الانشغال النسبي من BestTime',
          'السكان حسب العمر والجنس',
        ][index],
      }),
    }),
  );
  const releaseId = facts[0]?.fact.release_id ?? '';
  return {
    facts,
    releases: [{ releaseId }],
    tables: tables.map((tableName) => ({ releaseId, tableName })),
    lineages: tables.map((tableName) =>
      makeLineage({
        lineageId: `lin_${tableName}`,
        tableName,
        ...(tableName === 'pub_venue_busyness'
          ? { rowRetrievalDate: '2026-01-01', providerUpdatedOn: null }
          : {}),
      }),
    ),
    sources: [makeSource()],
  };
}

export function contextRegistry() {
  return createRegistry(contextInput());
}

export function creditedContextInput() {
  const input = contextInput();
  const [dataset, provider] = twoSourceInput().sources;
  const atlas = makeSource({
    ...dataset,
    publisher: 'Atlas Desk 7',
    datasetOrPage: 'Atlas reference sheet',
    licenceOrTerms: 'Atlas licence',
  });
  const lights = makeSource({
    sourceId: 'ntl_blackmarble/fixture-night',
    publisher: 'Night Desk 2',
    datasetOrPage: 'Monthly radiance',
    licenceOrTerms: 'Portal notice',
    licenceBasis: 'portal_terms',
    termsWords:
      'Redistribution is prohibited under clause 9. This restriction applies to the complete collection and to individual extracts, including tables, figures and supporting notes. Retain the full notice with each copy under clause 12.',
    termsReadOn: '2024-03-05',
    sha256: hashId(2),
  });
  const venue = makeSource({
    ...provider,
    sourceId: 'busy_besttime',
    kind: 'public_dataset',
  });
  const grid = makeSource({
    sourceId: 'worldpop_qat_agesex/fixture-grid',
    publisher: 'مكتب الشبكات 3',
    datasetOrPage: 'شبكة السكان',
    licenceOrTerms: 'إشعار الاستخدام',
    licenceBasis: 'owner_decision',
    termsWords: 'يُذكر اسم الناشر عند نقل أي جزء من الجدول وفقًا للبند 5.',
    termsReadOn: '2024-03-08',
    sha256: hashId(3),
  });
  const unread = makeSource({
    sourceId: 'fixture_notes',
    publisher: 'Notes Desk 4',
    datasetOrPage: 'Grid notes',
    licenceOrTerms: 'Portal notice',
    licenceBasis: 'portal_terms',
    termsWords: 'terms to be read',
    termsReadOn: 'pending',
    sha256: hashId(4),
  });
  input.lineages[0]!.sourceIds.push(lights.sourceId);
  input.lineages[1]!.sourceIds.push(venue.sourceId);
  input.lineages[2]!.sourceIds.push(grid.sourceId, unread.sourceId);
  return { ...input, sources: [atlas, venue, lights, grid, unread] };
}
