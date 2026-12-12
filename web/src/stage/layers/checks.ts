/**
 * Fact bindings and geometry types. A value is never read.
 */
import type { FactRegistry } from '../../facts/registry';
import type {
  InvestmentCredits,
  LayerFeature,
  LayerPayload,
  TextSegment,
} from './payload';
import { layerEntry, type LayerEntry } from './registry';

const PLAIN_DIGIT = /[0-9\u0660-\u0669\u06F0-\u06F9]/u;

export function plainHoldsDigit(text: string): boolean {
  return PLAIN_DIGIT.test(text);
}

export function digitInPlain(
  segments: readonly TextSegment[] | undefined,
): boolean {
  if (!segments) return false;
  return segments.some(
    (segment) => segment.kind === 'plain' && PLAIN_DIGIT.test(segment.text),
  );
}

export function segmentsBlank(
  segments: readonly TextSegment[] | undefined,
): boolean {
  if (!segments || segments.length === 0) return true;
  return segments.every((segment) =>
    segment.kind === 'plain'
      ? segment.text.trim() === ''
      : segment.value.trim() === '',
  );
}

export function sameSegmentList(
  left: readonly TextSegment[],
  right: readonly TextSegment[],
): boolean {
  if (left.length !== right.length) return false;
  return left.every((item, index) => sameSegment(item, right[index]));
}

function sameSegment(
  left: TextSegment,
  right: TextSegment | undefined,
): boolean {
  if (!right || left.kind !== right.kind) return false;
  if (left.kind === 'plain' && right.kind === 'plain') {
    return left.text === right.text;
  }
  if (left.kind === 'reference' && right.kind === 'reference') {
    return (
      left.referenceKind === right.referenceKind &&
      left.value === right.value &&
      left.recordId === right.recordId
    );
  }
  return false;
}

export function countYearMissing(payload: LayerPayload): boolean {
  const facts = payload.count_facts ?? [];
  if (facts.some((row) => row.year.trim() === '')) return true;
  for (const id of payload.count_fact_ids ?? []) {
    const row = facts.find((item) => item.fact_id === id);
    if (!row || row.year.trim() === '') return true;
  }
  return false;
}

export function creditsReady(credits: InvestmentCredits | undefined): boolean {
  if (!credits) return false;
  return (
    !segmentsBlank(credits.publisher) &&
    !segmentsBlank(credits.gatherer) &&
    credits.read_on.trim() !== '' &&
    credits.dashboard_url.trim() !== ''
  );
}

export type BindingCode =
  'incomplete_source_chain' | 'measure_on_named_feature' | 'not_public';

export function unimplementedReason(
  key: string,
): 'layers.refused.class' | 'layers.refused.writer' | 'layers.refused.pending' {
  const entry = layerEntry(key);
  if (!entry || !entry.className.includes('Public'))
    return 'layers.refused.class';
  if (entry.key === 'company_points' || entry.key === 'firm_density') {
    return 'layers.refused.pending';
  }
  return 'layers.refused.writer';
}

export function geometryDeckType(kind: LayerFeature['geometry_kind']): string {
  if (kind === 'hex') return 'H3HexagonLayer';
  if (kind === 'line') return 'PathLayer';
  if (kind === 'point') return 'ScatterplotLayer';
  return 'GeoJsonLayer';
}

export function bindingProblem(
  entry: LayerEntry,
  feature: LayerFeature,
  registry: FactRegistry,
): BindingCode | null {
  const slots: { id: string; metric: string }[] = [];
  if (feature.fact_id)
    slots.push({ id: feature.fact_id, metric: feature.metric_key });
  if (feature.capex_fact_id)
    slots.push({ id: feature.capex_fact_id, metric: 'fdi_capex' });
  if (feature.jobs_fact_id)
    slots.push({ id: feature.jobs_fact_id, metric: 'fdi_jobs' });
  if (feature.lon_fact_id)
    slots.push({ id: feature.lon_fact_id, metric: 'fdi_location' });
  if (feature.lat_fact_id)
    slots.push({ id: feature.lat_fact_id, metric: 'fdi_location' });
  const tables = entry.table.split(',').map((name) => name.trim());
  for (const slot of slots) {
    const resolved = registry.resolve(slot.id);
    if (resolved.status !== 'ready') return 'incomplete_source_chain';
    if (resolved.binding.metricKey !== slot.metric)
      return 'measure_on_named_feature';
    if (resolved.binding.fact.provenance !== feature.provenance)
      return 'not_public';
    if (!tables.includes(resolved.table.tableName))
      return 'measure_on_named_feature';
  }
  return null;
}

export function chainProblem(
  factId: string,
  registry: FactRegistry,
): 'incomplete_source_chain' | null {
  const resolved = registry.resolve(factId);
  if (resolved.status !== 'ready') return 'incomplete_source_chain';
  return null;
}
