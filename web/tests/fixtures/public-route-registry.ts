import { createRegistry } from '../../src/facts/registry';
import type { Fact, RegistryInput } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
export function routeRegistry(body: { facts: Fact[]; payload: LayerPayload }) {
  return createRegistry(routeInput(body));
}
export function routeInput(body: { facts: Fact[]; payload: LayerPayload }) {
  const facts = body.facts;
  const sources = body.payload.sources.map((s) => ({
    sourceId: s.sourceId,
    kind: 'public_dataset' as const,
    inputClass: 'public' as const,
    publisher: 'INVENTED-publisher',
    datasetOrPage: s.datasetOrPage,
    licenceOrTerms: s.licenceOrTerms,
    licenceBasis: 'dataset' as const,
    termsWords: 'INVENTED terms of this receipt',
    termsReadOn: '2026-04-05',
    retrievalDate: s.retrievalDate,
    sha256: 'ab'.repeat(32),
  }));
  const lineages = [...new Set(facts.map((f) => f.lineage_ref))].map((id) => ({
    lineageId: id,
    releaseId: facts[0]!.release_id,
    tableName: id.replace('lin_', ''),
    method: 'invented.read',
    methodVersion: 'v1',
    sourceIds: sources.map((s) => s.sourceId),
    inputClasses: ['public' as const],
  }));
  // Mirrors api/release.py: an announced date or FDI field reference rides as
  // an fdi_field companion even though it matches no named feature.
  const companions = new Map<string, string>();
  for (const layer of body.payload.layers)
    for (const feature of layer.features) {
      if (feature.published_price_fact_id)
        companions.set(
          feature.published_price_fact_id,
          'guide_price_published',
        );
      if (feature.announced)
        companions.set(feature.announced.recordId, 'fdi_field');
      for (const segments of Object.values(feature.field_segments ?? {}))
        for (const segment of segments)
          if (segment.kind === 'reference')
            companions.set(segment.recordId, 'fdi_field');
    }
  const input: RegistryInput = {
    facts: facts.map((f) => ({
      fact: f,
      metricKey:
        companions.get(f.fact_id) ??
        body.payload.layers
          .flatMap((l) => l.features)
          .find((feature) => feature.fact_id === f.fact_id)?.metric_key ??
        'electricity_growth_class',
      presentation: 'ordinary',
    })),
    lineages,
    sources,
    tables: lineages.map((l) => ({
      tableName: l.tableName,
      releaseId: l.releaseId,
    })),
    releases: [{ releaseId: facts[0]!.release_id }],
  };
  return input;
}
