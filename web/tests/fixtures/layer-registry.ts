/**
 * Fact registries whose metric, provenance and table match a layer slot.
 * Published field bindings must also match the supplied unit and value.
 * Card references can also bind published strings.
 */
import {
  createRegistry,
  type FactRegistry,
  type Provenance,
} from '../../src/facts/registry';
import {
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from './facts';

export interface LayerFactSpec {
  id: string;
  metric: string;
  table: string;
  provenance?: Provenance;
  retrievalDate?: string;
  value?: number | string;
  unit?: string;
}

function releaseClass(
  provenance: Provenance | undefined,
): 'public' | 'synthetic' | 'simulated' {
  if (provenance === 'synthetic' || provenance === 'simulated')
    return provenance;
  return 'public';
}

function sourceIdFor(inputClass: 'public' | 'synthetic' | 'simulated'): string {
  return inputClass === 'public' ? 'src_alpha' : `src_${inputClass}`;
}

export function layerRegistry(rows: readonly LayerFactSpec[]): FactRegistry {
  const release = makeFact().release_id;
  const dated = rows.find((row) => row.retrievalDate !== undefined);
  const retrieval = dated ? dated.retrievalDate : '2024-03-14';
  const classes = new Set(rows.map((row) => releaseClass(row.provenance)));
  const sources = [
    makeSource({
      retrievalDate: retrieval,
    }),
  ];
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
  return createRegistry({
    facts: rows.map((row, index) =>
      makeBinding({
        fact: makeFact({
          fact_id: row.id,
          provenance: row.provenance ?? 'public',
          input_classes: [releaseClass(row.provenance)],
          lineage_ref: `lin_layer_${index}`,
          value: row.value ?? 48,
          unit: row.unit ?? 'count',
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
        sourceIds: [sourceIdFor(inputClass)],
      });
    }),
    sources,
  });
}

export function sceneRegistry(...extra: LayerFactSpec[]): FactRegistry {
  return layerRegistry([
    { id: factId(0), metric: 'place_listing', table: 'pub_place', value: 3 },
    { id: factId(1), metric: 'poi_category', table: 'pub_poi_comm', value: 9 },
    { id: factId(2), metric: 'fdi_capex', table: 'fdi_projects', value: 12 },
    { id: factId(3), metric: 'fdi_jobs', table: 'fdi_projects', value: 4 },
    { id: factId(4), metric: 'rail_feature', table: 'pub_rail_plan', value: 1 },
    ...extra,
  ]);
}
