/**
 * Fact registries whose metric, provenance and table match a layer slot.
 * Published field bindings must also match the supplied unit and value.
 * Card references can also bind published strings.
 */
import {
  createRegistry,
  type FactRegistry,
  type Provenance,
  type SourceRow,
} from '../../src/facts/registry';
import { splitSource } from '../../src/facts/SourceCredit';
import type { AttributionSource } from '../../src/stage/layers/payload';
import {
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  twoSourceInput,
} from './facts';

export interface LayerFactSpec {
  id: string;
  metric: string;
  table: string;
  provenance?: Provenance;
  retrievalDate?: string;
  value?: number | string;
  unit?: string;
  sources?: SourceRow[];
  sourceIds?: readonly string[];
}

/** hashId(0) is the default public source; 1 and 2 are the class sources. */
const NEXT_SOURCE_HASH = 3;

function lineageSourceIds(
  row: LayerFactSpec,
  inputClass: 'public' | 'synthetic' | 'simulated',
  sourceId: string,
): string[] {
  if (row.sources) return row.sources.map((s) => s.sourceId);
  if (inputClass !== 'public') return [`src_${inputClass}`];
  return row.sourceIds ? [...new Set(row.sourceIds)] : [sourceId];
}

function extraSources(
  rows: readonly LayerFactSpec[],
  retrieval: string,
  present: ReadonlySet<string>,
) {
  const sources: ReturnType<typeof makeSource>[] = [];
  const listed = new Set(present);
  let hashIndex = NEXT_SOURCE_HASH;
  for (const row of rows) {
    for (const sourceId of row.sourceIds ?? []) {
      if (listed.has(sourceId)) continue;
      listed.add(sourceId);
      sources.push(
        makeSource({
          sourceId,
          retrievalDate: retrieval,
          sha256: hashId(hashIndex),
        }),
      );
      hashIndex += 1;
    }
  }
  return sources;
}

function releaseClass(
  provenance: Provenance | undefined,
): 'public' | 'synthetic' | 'simulated' {
  if (provenance === 'synthetic' || provenance === 'simulated')
    return provenance;
  return 'public';
}

function defaultSource(rows: readonly LayerFactSpec[]): string {
  if (rows[0]?.metric === 'district_sale') return 'src_stat';
  if (rows[0]?.metric === 'register_company_point' && rows[0].unit)
    return 'src_register';
  return 'src_places';
}

export function gisMeasure(key: string) {
  return key === 'land_prices'
    ? { value: 48, unit: 'qar_per_m2' }
    : { value: 'INVENTED', unit: 'count' };
}

export function layerRegistry(
  rows: readonly LayerFactSpec[],
  sourceId = defaultSource(rows),
): FactRegistry {
  const release = makeFact().release_id;
  const dated = rows.find((row) => row.retrievalDate !== undefined);
  const retrieval = dated?.retrievalDate ?? '2024-03-14';
  const classes = new Set(rows.map((row) => releaseClass(row.provenance)));
  const fallback = makeSource({ sourceId, retrievalDate: retrieval });
  const sources = rows.flatMap((row) => row.sources ?? [fallback]);
  if (classes.has('synthetic')) {
    sources.push(
      makeSource({
        sourceId: 'src_synthetic',
        kind: 'synthetic_feed',
        inputClass: 'synthetic',
        publisher: 'Sample synthetic',
        datasetOrPage: 'Sample synthetic page',
        retrievalDate: retrieval,
        sha256: hashId(1),
      }),
    );
  }
  if (classes.has('simulated')) {
    sources.push(
      makeSource({
        sourceId: 'src_simulated',
        kind: 'simulation_output',
        inputClass: 'simulated',
        publisher: 'Sample simulated',
        datasetOrPage: 'Sample simulated page',
        retrievalDate: retrieval,
        sha256: hashId(2),
      }),
    );
  }
  sources.push(
    ...extraSources(
      rows,
      retrieval,
      new Set(sources.map((row) => row.sourceId)),
    ),
  );
  const registry = createRegistry({
    facts: rows.map((row, index) =>
      makeBinding({
        fact: makeFact({
          fact_id: row.id,
          provenance: row.provenance ?? 'public',
          input_classes: [releaseClass(row.provenance)],
          lineage_ref: `lin_layer_${index}`,
          value: row.value ?? 48,
          unit:
            row.unit ??
            (row.metric === 'guide_price_class' ? 'qar_per_m2' : 'count'),
          reliability:
            typeof row.value === 'string' ? 'not_applicable' : 'standard',
        }),
        metricKey: row.metric,
      }),
    ),
    releases: [{ releaseId: release }],
    tables: rows.map((row) => ({ releaseId: release, tableName: row.table })),
    lineages: rows.map((row, index) => {
      const inputClass = releaseClass(row.provenance);
      return makeLineage({
        lineageId: `lin_layer_${index}`,
        tableName: row.table,
        inputClasses: [inputClass],
        sourceIds: lineageSourceIds(row, inputClass, sourceId),
      });
    }),
    sources: [...new Map(sources.map((s) => [s.sourceId, s])).values()],
  });
  if (rows.some((row) => row.sources)) return registry;

  // Older layer scenes predate the credit projection. Keep all registry
  // checks and expose the eight metadata fields only on a ready result.
  return {
    ...registry,
    resolve(id) {
      const result = registry.resolve(id);
      if (result.status !== 'ready') return result;
      return {
        ...result,
        sources: result.sources.map((source) => {
          const { credit, ...metadata } = splitSource(source);
          return { ...metadata, publisher: credit.publisher };
        }),
      };
    },
  };
}

export const sceneFacts: readonly LayerFactSpec[] = [
  { id: factId(0), metric: 'place_listing', table: 'pub_place', value: 3 },
  { id: factId(1), metric: 'poi_category', table: 'pub_poi_comm', value: 9 },
  { id: factId(2), metric: 'fdi_capex', table: 'fdi_projects', value: 12 },
  { id: factId(3), metric: 'fdi_jobs', table: 'fdi_projects', value: 4 },
  { id: factId(4), metric: 'rail_feature', table: 'pub_rail_plan', value: 1 },
];

export function sceneRegistry(
  sourceId?: string,
  ...extra: LayerFactSpec[]
): FactRegistry {
  return layerRegistry([...sceneFacts, ...extra], sourceId);
}

export function creditSources(...ids: string[]): SourceRow[] {
  const samples = twoSourceInput().sources;
  return ids.map((sourceId, index) =>
    makeSource({
      ...(samples[index] ?? {
        publisher: 'دار الأطلس التجريبية',
        datasetOrPage: 'دليل تجريبي',
        sha256: hashId(index),
        licenceBasis: 'owner_decision',
        termsWords: 'terms to be read',
        termsReadOn: 'pending',
      }),
      sourceId,
    }),
  );
}

export function layerSourceRow(source: SourceRow): AttributionSource {
  const { credit, sourceId, datasetOrPage, retrievalDate, licenceOrTerms } =
    splitSource(source);
  return {
    ...credit,
    sourceId,
    datasetOrPage,
    retrievalDate,
    licenceOrTerms,
    publisher: [{ kind: 'plain', text: credit.publisher }],
    attribution: [{ kind: 'plain', text: datasetOrPage }],
  };
}

export function nightRegistry() {
  return layerRegistry(
    [{ id: factId(0), metric: 'radiance_class', table: 'pub_night_lights' }],
    'src_night',
  );
}
