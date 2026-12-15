/**
 * Fact bindings and geometry types. A value is never read.
 */
import type { ReferenceKind } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import type { RefusalCode } from './codes';
import {
  FC_DIRECTION_KEYS,
  FC_LEGEND_CLASS_KEYS,
  SCREEN_NOTE_KEYS,
  type FcCardField,
  type FcCompanyRow,
  type FcDirection,
  type FcFirmsSection,
  type FcLegendClass,
  type InvestmentCredits,
  type LayerFeature,
  type LayerPayload,
  type ScreenNoteKey,
  type TextSegment,
} from './payload';
import { rampToken } from './ramp';
import { layerEntry, type LayerEntry } from './registry';

/** A decimal digit of any script, as in `scripts/check-answer.mjs`. */
const PLAIN_DIGIT = /\p{Nd}/u;
const CARD_FIELDS = new Set(['trade_name', 'activity']);
const SYNTHETIC_MARK = 'SYN-';
const REFERENCE_KINDS = [
  'calendar_date',
  'calendar_month',
  'calendar_year',
  'published_text',
] as const satisfies readonly ReferenceKind[];

type SameUnion<Left, Right> = [Left] extends [Right]
  ? [Right] extends [Left]
    ? true
    : false
  : false;

const referenceKindsClosed: SameUnion<
  (typeof REFERENCE_KINDS)[number],
  ReferenceKind
> = true;
void referenceKindsClosed;

export type FcSectionVerdict =
  { ok: true; section: FcFirmsSection } | { ok: false; code: RefusalCode };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isClosedMember<T extends string>(
  keys: readonly T[],
  value: unknown,
): value is T {
  return keys.some((key) => key === value);
}

function optionalString(value: unknown): boolean {
  return value === undefined || typeof value === 'string';
}

function isSegment(value: unknown): value is TextSegment {
  if (!isRecord(value)) return false;
  if (value.kind === 'plain') return typeof value.text === 'string';
  if (value.kind !== 'reference') return false;
  return (
    isClosedMember(REFERENCE_KINDS, value.referenceKind) &&
    typeof value.value === 'string' &&
    typeof value.recordId === 'string'
  );
}

function isCardField(value: unknown): value is FcCardField {
  if (!isRecord(value) || typeof value.key !== 'string') return false;
  if (!optionalString(value.text)) return false;
  if (value.segments === undefined) return true;
  return Array.isArray(value.segments) && value.segments.every(isSegment);
}

function isCompanyRow(value: unknown): value is FcCompanyRow {
  if (!isRecord(value)) return false;
  if (
    typeof value.feature_id !== 'string' ||
    typeof value.row_id !== 'string'
  ) {
    return false;
  }
  if (!Array.isArray(value.fields) || !value.fields.every(isCardField)) {
    return false;
  }
  return (
    optionalString(value.wage_key) &&
    optionalString(value.identifier) &&
    optionalString(value.employee_count) &&
    optionalString(value.attached)
  );
}

function isCompanyList(value: unknown): value is readonly FcCompanyRow[] {
  return Array.isArray(value) && value.every(isCompanyRow);
}

function syntheticText(value: string | undefined): boolean {
  return (value ?? '').startsWith(SYNTHETIC_MARK);
}

function fieldHoldsSynthetic(field: FcCardField): boolean {
  if (syntheticText(field.text)) return true;
  for (const segment of field.segments ?? []) {
    if (segment.kind === 'plain' && syntheticText(segment.text)) return true;
    if (
      segment.kind === 'reference' &&
      (syntheticText(segment.value) || syntheticText(segment.recordId))
    ) {
      return true;
    }
  }
  return false;
}

export function fcCompanyProblem(payload: LayerPayload): RefusalCode | null {
  for (const row of payload.fc_firms?.companies ?? []) {
    if (row.wage_key || row.employee_count || row.attached)
      return 'wage_or_synthetic_id';
    if (syntheticText(row.identifier)) return 'wage_or_synthetic_id';
    for (const field of row.fields) {
      if (!CARD_FIELDS.has(field.key) || fieldHoldsSynthetic(field)) {
        return 'wage_or_synthetic_id';
      }
      const digit =
        (field.text !== undefined && plainHoldsDigit(field.text)) ||
        digitInPlain(field.segments);
      if (digit) return 'numeral_in_plain_segment';
    }
  }
  return null;
}

function refuseSection(code: RefusalCode): FcSectionVerdict {
  return { ok: false, code };
}

export function fcSectionProblem(
  section: unknown,
  registry: FactRegistry | undefined,
  countFacts: readonly { fact_id: string; year: string }[] | undefined,
): FcSectionVerdict | null {
  if (section == null) return null;
  if (!isRecord(section)) return refuseSection('legend_count_unbound');
  if (!isClosedMember(FC_DIRECTION_KEYS, section.direction)) {
    return refuseSection('legend_count_unbound');
  }
  const direction: FcDirection = section.direction;
  if (!Array.isArray(section.coverage_note_keys)) {
    return refuseSection('legend_count_unbound');
  }
  const notes: ScreenNoteKey[] = [];
  for (const note of section.coverage_note_keys) {
    if (!isClosedMember(SCREEN_NOTE_KEYS, note)) {
      return refuseSection('legend_count_unbound');
    }
    notes.push(note);
  }
  if (!Array.isArray(section.breaks)) {
    return refuseSection('night_class_missing');
  }
  const entry = layerEntry('fc_firms_per_tower');
  const tables = (entry?.table ?? '')
    .split(',')
    .map((name) => name.trim())
    .filter((name) => name !== '');
  const breaks: { class_id: FcLegendClass; fact_id: string }[] = [];
  for (const band of section.breaks) {
    if (
      !isRecord(band) ||
      !isClosedMember(FC_LEGEND_CLASS_KEYS, band.class_id)
    ) {
      return refuseSection('night_class_missing');
    }
    if (!rampToken(band.class_id)) return refuseSection('night_class_missing');
    if (typeof band.fact_id !== 'string') {
      return refuseSection('legend_count_unbound');
    }
    if (!registry) return refuseSection('legend_count_unbound');
    const resolved = registry.resolve(band.fact_id);
    if (resolved.status !== 'ready')
      return refuseSection('legend_count_unbound');
    const fact = resolved.binding.fact;
    if (resolved.binding.metricKey !== 'firms_per_tower') {
      return refuseSection('legend_count_unbound');
    }
    if (fact.provenance !== 'public')
      return refuseSection('legend_count_unbound');
    if (fact.unit !== 'count') return refuseSection('legend_count_unbound');
    if (!tables.includes(resolved.table.tableName)) {
      return refuseSection('legend_count_unbound');
    }
    const year = (countFacts ?? []).find((row) => row.fact_id === band.fact_id);
    if (!year) return refuseSection('legend_count_unbound');
    breaks.push({ class_id: band.class_id, fact_id: band.fact_id });
  }
  if (!isCompanyList(section.companies)) {
    return refuseSection('legend_count_unbound');
  }
  const companies = section.companies;
  const closed: FcFirmsSection = {
    direction,
    companies,
    coverage_note_keys: notes,
    breaks,
  };
  if (typeof section.no_data === 'boolean') closed.no_data = section.no_data;
  return { ok: true, section: closed };
}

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

export function fdiReferenceProblem(
  segments: readonly TextSegment[],
  registry: FactRegistry,
): BindingCode | null {
  for (const segment of segments) {
    if (segment.kind !== 'reference') continue;
    const resolved = registry.resolve(segment.recordId);
    if (resolved.status !== 'ready') return 'incomplete_source_chain';
    if (resolved.binding.fact.provenance !== 'public') return 'not_public';
    if (
      resolved.table.tableName !== 'fdi_projects' ||
      resolved.binding.metricKey !== 'fdi_field' ||
      resolved.binding.fact.unit !== segment.referenceKind ||
      resolved.binding.fact.value !== segment.value
    )
      return 'measure_on_named_feature';
  }
  return null;
}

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

/** Acceptance only: a published point must equal its two verified source facts. */
export function publishedFdiPoint(
  feature: LayerFeature,
  registry: FactRegistry | undefined,
): boolean {
  const position =
    feature.position ??
    (feature.geometry?.type === 'Point'
      ? feature.geometry.coordinates
      : undefined);
  if (!registry || !position || !feature.lon_fact_id || !feature.lat_fact_id)
    return false;
  const lon = registry.resolve(feature.lon_fact_id);
  const lat = registry.resolve(feature.lat_fact_id);
  if (lon.status !== 'ready' || lat.status !== 'ready') return false;
  return (
    [lon, lat].every(
      (resolved) =>
        resolved.binding.metricKey === 'fdi_location' &&
        resolved.binding.fact.provenance === 'public' &&
        resolved.table.tableName === 'fdi_projects' &&
        resolved.binding.fact.unit === 'decimal_degree',
    ) &&
    lon.binding.fact.value === position[0] &&
    lat.binding.fact.value === position[1]
  );
}

export function bindingProblem(
  entry: LayerEntry,
  feature: LayerFeature,
  registry: FactRegistry,
): BindingCode | null {
  const fields = Object.values(feature.field_segments ?? {});
  if (feature.announced)
    fields.push([{ ...feature.announced, kind: 'reference' }]);
  for (const segments of fields) {
    const problem = fdiReferenceProblem(segments, registry);
    if (problem) return problem;
  }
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
