/**
 * Closed catalogue binding. Unknown keys withdraw the answer.
 * The file is produced by scripts/export_web_catalogue.py.
 */
import generated from './catalogue.generated.json' with { type: 'json' };
import { contextFamilies } from '../cards/public-context-contract';

import type { FactRegistry } from '../facts/registry';
import type { Provenance, Resolution } from '../facts/types';
import {
  factKind,
  subjectAllowsFact,
  companyRankRefusal,
  subjectFactFromMetric,
  type SubjectFact,
} from './subject';

export type { FactKind, SubjectFact } from './subject';

const TOP_KEYS = [
  'claims',
  'components',
  'directives',
  'fragments',
  'questions',
  'version',
] as const;

export type SubjectKind =
  'area' | 'place_public' | 'fdi_project' | 'register_company' | 'scenario';

export interface AnswerSlot {
  name?: string;
  factId: string;
  provenance: Provenance;
  metric: string;
}

export type DirectiveValue = string | boolean | readonly string[];

export interface AnswerDirective {
  name: string;
  fields: Record<string, DirectiveValue>;
}

export interface AnswerDraft {
  catalogueVersion: string;
  accountingPassed: boolean;
  subject: SubjectKind;
  componentKey: string;
  claimKey?: string;
  inList?: boolean;
  props: readonly string[];
  directive: AnswerDirective | null;
  slots: readonly AnswerSlot[];
}

interface FieldSpec {
  name: string;
  kind: string;
  values: string[];
  const: string | boolean | null;
  minimum: number | null;
  maximum: number | null;
}

const FIELD_KINDS = new Set([
  'target',
  'enumeration',
  'identifier',
  'boolean',
  'fact_id',
  'identifier_list',
  'area_ids',
]);

interface DirectiveSpec {
  name: string;
  alternatives: { fields: FieldSpec[] }[];
}

interface FragmentSpec {
  key: string;
  kind: string;
  fields: [string, string][];
}

interface ComponentSpec {
  key: string;
  max_count: number;
  props: string[];
}

interface CatalogueFile {
  version: string;
  claims: unknown[];
  components: ComponentSpec[];
  directives: DirectiveSpec[];
  fragments: FragmentSpec[];
  questions: { key: string; fields: [string, string][] }[];
}

function asCatalogue(value: unknown): CatalogueFile {
  if (!value || typeof value !== 'object') throw new Error('catalogue shape');
  const record = value as Record<string, unknown>;
  const keys = Object.keys(record);
  if (
    keys.length !== TOP_KEYS.length ||
    TOP_KEYS.some((key) => !(key in record))
  )
    throw new Error('catalogue keys');
  if (
    typeof record.version !== 'string' ||
    !/^[0-9a-f]{64}$/.test(record.version)
  )
    throw new Error('catalogue version');
  return record as unknown as CatalogueFile;
}

export const catalogue: CatalogueFile = asCatalogue(generated);

export function fragmentField(key: string, field: string): string | null {
  const fragment = catalogue.fragments.find((item) => item.key === key);
  if (!fragment) return null;
  const pair = fragment.fields.find((row) => row[0] === field);
  return pair ? pair[1] : null;
}

function listOk(value: DirectiveValue, field: FieldSpec): boolean {
  if (!Array.isArray(value)) return false;
  if (value.some((item) => typeof item !== 'string')) return false;
  if (typeof field.minimum === 'number' && value.length < field.minimum)
    return false;
  if (typeof field.maximum === 'number' && value.length > field.maximum)
    return false;
  return true;
}

export function fieldValueAccepted(
  field: FieldSpec,
  value: DirectiveValue | undefined,
): boolean {
  if (value === undefined || !FIELD_KINDS.has(field.kind)) return false;
  if (field.kind === 'boolean') {
    if (typeof value !== 'boolean') return false;
    return field.const === null || value === field.const;
  }
  if (field.kind === 'identifier_list' || field.kind === 'area_ids')
    return listOk(value, field);
  if (typeof value !== 'string' || value.length === 0) return false;
  if (field.kind === 'enumeration') return field.values.includes(value);
  if (field.values.length > 0 && !field.values.includes(value)) return false;
  return typeof field.const !== 'string' || value === field.const;
}

export function directiveAccepted(
  name: string,
  fields: Record<string, DirectiveValue>,
): boolean {
  const spec = catalogue.directives.find((item) => item.name === name);
  if (!spec) return false;
  const given = Object.keys(fields);
  return spec.alternatives.some((alternative) => {
    if (alternative.fields.length !== given.length) return false;
    return alternative.fields.every((field) => {
      if (!given.includes(field.name)) return false;
      return fieldValueAccepted(field, fields[field.name]);
    });
  });
}

export function subjectAllows(
  subject: string,
  factOrProvenance: SubjectFact | Provenance | string,
  metric?: string,
): boolean {
  const fact =
    typeof factOrProvenance === 'string'
      ? subjectFactFromMetric(factOrProvenance, metric ?? '')
      : factOrProvenance;
  return subjectAllowsFact(subject, fact);
}

interface CarriedSlot {
  name: string;
  metric_key: string;
  unit: string;
  geography_role: string;
  period_rule: string;
  allowed_provenance: readonly string[];
  breakdown: string;
}

type Ready = Extract<Resolution, { status: 'ready' }>;

function textList(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) return null;
  if (value.some((item) => typeof item !== 'string')) return null;
  return value as string[];
}

function carriedSlot(value: unknown): CarriedSlot | null {
  if (!value || typeof value !== 'object') return null;
  const row = value as Record<string, unknown>;
  const allowed = textList(row.allowed_provenance);
  if (
    typeof row.name !== 'string' ||
    typeof row.metric_key !== 'string' ||
    typeof row.unit !== 'string' ||
    typeof row.geography_role !== 'string' ||
    typeof row.period_rule !== 'string' ||
    typeof row.breakdown !== 'string' ||
    allowed === null
  )
    return null;
  return {
    name: row.name,
    metric_key: row.metric_key,
    unit: row.unit,
    geography_role: row.geography_role,
    period_rule: row.period_rule,
    allowed_provenance: allowed,
    breakdown: row.breakdown,
  };
}

function carriedSlots(value: unknown): readonly CarriedSlot[] | null {
  if (!value || typeof value !== 'object' || !('slots' in value)) return null;
  const slots = (value as { slots?: unknown }).slots;
  if (!Array.isArray(slots)) return null;
  const parsed: CarriedSlot[] = [];
  for (const item of slots) {
    const slot = carriedSlot(item);
    if (!slot) return null;
    parsed.push(slot);
  }
  return parsed;
}

function claimEntry(key: string): Record<string, unknown> | null {
  const claim = catalogue.claims.find(
    (item) =>
      !!item &&
      typeof item === 'object' &&
      (item as { key?: unknown }).key === key,
  );
  return claim ? (claim as Record<string, unknown>) : null;
}

function claimSlots(claimKey: string): readonly CarriedSlot[] | null {
  return carriedSlots(claimEntry(claimKey));
}

function componentSlots(
  component: ComponentSpec,
): readonly CarriedSlot[] | null | undefined {
  if (!Object.hasOwn(component, 'slots')) return undefined;
  return carriedSlots(component);
}

const RANK_STABILITY_METRIC = 'rank_stability';

function stabilityReady(registry: FactRegistry, parent: Ready): boolean {
  const id = parent.binding.stabilityId;
  if (!id || id === parent.binding.fact.fact_id) return false;
  const companion = registry.resolve(id);
  if (companion.status !== 'ready' || companion.display !== 'value')
    return false;
  if (companion.binding.metricKey !== RANK_STABILITY_METRIC) return false;
  if (companion.binding.fact.unit !== 'rank') return false;
  return true;
}

function subjectOf(
  draft: AnswerDraft,
  registry: FactRegistry,
  resolved: Ready,
  metric: string,
): SubjectFact {
  return {
    provenance: resolved.binding.fact.provenance,
    metric,
    kind: factKind(metric),
    underlyingClass: null,
    inList: draft.inList === true,
    stabilityPresent: stabilityReady(registry, resolved),
  };
}

function readySlot(
  draft: AnswerDraft,
  registry: FactRegistry,
  slot: AnswerSlot,
): Ready | null {
  const resolved = registry.resolve(slot.factId);
  if (resolved.status !== 'ready') return null;
  if (resolved.binding.fact.provenance !== slot.provenance) return null;
  if (resolved.binding.metricKey !== slot.metric) return null;
  if (
    !subjectAllowsFact(
      draft.subject,
      subjectOf(draft, registry, resolved, slot.metric),
    )
  )
    return null;
  return resolved;
}

/** Kept in parity with Python catalogue.schema.PERIOD_PATTERNS. */
export const PERIOD_PATTERNS: Readonly<Record<string, RegExp>> = {
  calendar_date: /^[1-9][0-9]{3}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/,
  calendar_month: /^[1-9][0-9]{3}-(0[1-9]|1[0-2])$/,
  calendar_year: /^[1-9][0-9]{3}$/,
  month_window:
    /^[1-9][0-9]{3}-(0[1-9]|1[0-2])\/[1-9][0-9]{3}-(0[1-9]|1[0-2])$/,
};

export function periodMatches(rule: string, period: unknown): boolean {
  if (!Object.hasOwn(PERIOD_PATTERNS, rule) || typeof period !== 'string')
    return false;
  return PERIOD_PATTERNS[rule]!.exec(period)?.[0] === period;
}

/** Python LINEAGE.fullmatch semantics, including rejection of final newlines. */
function lineageMatches(value: unknown): boolean {
  return (
    typeof value === 'string' && /^lin_[a-z0-9_]+$/.exec(value)?.[0] === value
  );
}

function ruleHolds(rule: CarriedSlot, resolved: Ready): boolean {
  const fact = resolved.binding.fact;
  if (resolved.binding.metricKey !== rule.metric_key) return false;
  if (!lineageMatches(fact.lineage_ref)) return false;
  if (fact.unit !== rule.unit) return false;
  if (fact.geography.kind !== rule.geography_role) return false;
  if (!periodMatches(rule.period_rule, fact.period)) return false;
  const breakdown =
    resolved.binding.breakdown === undefined
      ? 'none'
      : resolved.binding.breakdown;
  if (breakdown !== rule.breakdown) return false;
  return rule.allowed_provenance.includes(fact.provenance);
}

function closedSlots(
  draft: AnswerDraft,
  registry: FactRegistry,
  defined: readonly CarriedSlot[],
  resolve = readySlot,
): boolean {
  if (draft.slots.length !== defined.length) return false;
  const byName = new Map(defined.map((slot) => [slot.name, slot]));
  if (byName.size !== defined.length) return false;
  const seenNames = new Set<string>();
  const seenFacts = new Set<string>();
  for (const slot of draft.slots) {
    if (!slot.name || seenNames.has(slot.name)) return false;
    if (!slot.factId || seenFacts.has(slot.factId)) return false;
    const rule = byName.get(slot.name);
    if (!rule) return false;
    const resolved = resolve(draft, registry, slot);
    if (!resolved || !ruleHolds(rule, resolved)) return false;
    seenNames.add(slot.name);
    seenFacts.add(slot.factId);
  }
  return defined.every((slot) => seenNames.has(slot.name));
}

export function scenarioClaimRefusal(
  draft: AnswerDraft,
  registry: FactRegistry,
): string | null {
  const claim = draft.claimKey ? claimEntry(draft.claimKey) : null;
  if (!claim || claim.subject !== 'scenario' || claim.section !== 'inferred')
    return 'SCENARIO_CLAIM';
  const caveats = textList(claim.required_caveat_keys);
  if (
    !caveats ||
    !['your_inputs', 'scenario_not_forecast'].every((key) =>
      caveats.includes(key),
    )
  )
    return 'SCENARIO_CAVEAT';
  const evidenceReady = draft.slots.every((slot) => {
    const resolved = registry.resolve(slot.factId);
    return (
      resolved.status === 'ready' &&
      resolved.binding.fact.evidence_status !== 'observed'
    );
  });
  return evidenceReady ? null : 'SCENARIO_EVIDENCE';
}

export function answerAccepted(
  draft: AnswerDraft,
  registry: FactRegistry | null,
): boolean {
  // The runtime boundary must stay closed even for a structurally typed caller.
  // Extra model properties never become an accepted display candidate.
  const keys = [
    'catalogueVersion',
    'accountingPassed',
    'subject',
    'componentKey',
    'claimKey',
    'inList',
    'props',
    'directive',
    'slots',
  ];
  if (Object.keys(draft).some((key) => !keys.includes(key))) return false;
  if (registry === null) return false;
  if (
    draft.subject === 'scenario' &&
    scenarioClaimRefusal(draft, registry) !== null
  )
    return false;
  // Context displays require their typed card renderer, which always carries
  // their caveat and selection metadata. Generic Brief slots cannot render them.
  if (
    draft.slots.some((slot) =>
      Object.values(contextFamilies).some(
        (spec) => spec.metric === slot.metric,
      ),
    )
  )
    return false;
  if (draft.catalogueVersion !== catalogue.version) return false;
  if (!draft.accountingPassed) return false;
  const component = catalogue.components.find(
    (item) => item.key === draft.componentKey,
  );
  if (!component) return false;
  if (draft.props.some((prop) => !component.props.includes(prop))) return false;
  if (draft.slots.length > component.max_count) return false;
  if (
    draft.directive &&
    !directiveAccepted(draft.directive.name, draft.directive.fields)
  )
    return false;
  const defined = draft.claimKey
    ? claimSlots(draft.claimKey)
    : componentSlots(component);
  if (defined === null) return false;
  if (defined) return closedSlots(draft, registry, defined);
  return draft.slots.every((slot) => readySlot(draft, registry, slot) !== null);
}

/** Trusted application record bindings; company records never enter a model brief. */
export interface CompanyRankRecord {
  firm_fit_rank: readonly AnswerSlot[];
  rank_stability: readonly AnswerSlot[];
  criteria: readonly { valueId: string; weightId: string }[];
}

export function companyRecordRefusal(
  record: CompanyRankRecord,
  registry: FactRegistry,
): string | null {
  if (!record.rank_stability?.length) return 'COMPANION_MISSING';
  if (
    Object.keys(record).length !== 3 ||
    Object.keys(record).some(
      (key) => !['firm_fit_rank', 'rank_stability', 'criteria'].includes(key),
    )
  )
    return 'RECORD_KEYS';
  for (const key of ['firm_fit_rank', 'rank_stability'] as const) {
    const claim = claimEntry(key);
    if (!claim || claim.subject !== 'register_company')
      return 'RECORD_TEMPLATE';
    const defined = claimSlots(key);
    if (!defined) return 'RECORD_TEMPLATE';
    const draft: AnswerDraft = {
      catalogueVersion: catalogue.version,
      accountingPassed: true,
      subject: 'register_company',
      componentKey: 'register_company_list',
      props: [],
      directive: null,
      slots: record[key],
    };
    for (const slot of record[key]) {
      const resolved = registry.resolve(slot.factId);
      if (
        resolved.status === 'ready' &&
        resolved.display === 'value' &&
        resolved.binding.metricKey === slot.metric &&
        defined.some(
          (rule) => rule.name === slot.name && rule.metric_key === slot.metric,
        )
      ) {
        const metricRefusal = companyRankRefusal(slot.metric);
        if (metricRefusal) return metricRefusal;
        if (resolved.binding.fact.provenance !== 'public')
          return 'SUBJECT_PROVENANCE';
      }
    }
    if (
      !closedSlots(draft, registry, defined, (_draft, reg, slot) => {
        const resolved = reg.resolve(slot.factId);
        if (resolved.status !== 'ready' || resolved.display !== 'value')
          return null;
        return resolved.binding.fact.provenance === slot.provenance &&
          resolved.binding.metricKey === slot.metric
          ? resolved
          : null;
      })
    )
      return 'RECORD_SLOT';
  }
  if (!record.criteria.length) return 'RANK_CRITERIA';
  for (const criterion of record.criteria) {
    for (const identity of [criterion.valueId, criterion.weightId]) {
      const resolved = registry.resolve(identity);
      if (resolved.status !== 'ready' || resolved.display !== 'value')
        return 'RANK_CRITERION_FACT';
      if (!lineageMatches(resolved.binding.fact.lineage_ref))
        return 'RANK_CRITERION_FACT';
      if (resolved.binding.fact.provenance !== 'public')
        return 'RANK_CRITERION_PROVENANCE';
    }
    const weight = registry.resolve(criterion.weightId);
    if (
      weight.status === 'ready' &&
      weight.binding.metricKey !== 'rank_criterion_weight'
    )
      return 'RANK_WEIGHT_METRIC';
    if (weight.status !== 'ready' || weight.binding.fact.unit !== 'ratio')
      return 'RANK_WEIGHT_UNIT';
  }
  return null;
}

export function recordTemplate(
  key: 'firm_fit_rank' | 'rank_stability',
  language: 'en' | 'ar',
): string | null {
  const claim = claimEntry(key);
  if (!claim) return null;
  const fields = (claim as { fields?: [string, string][] }).fields;
  return fields?.find(([name]) => name === `template_${language}`)?.[1] ?? null;
}

const COMPUTED_TEMPLATES = {
  firm_fit_rank: {
    en: 'Rank {rank}.',
    ar: 'الترتيب {rank}.',
  },
  rank_stability: {
    en: 'Rank ranges from {best} to {worst} within the stated weight range. The rank does not change.',
    ar: 'يتراوح الترتيب بين {best} و{worst} ضمن نطاق الوزن المحدد. لا يتغير الترتيب.',
  },
} as const;

export function computedRecordTemplate(
  key: 'firm_fit_rank' | 'rank_stability',
  language: 'en' | 'ar',
): string {
  return COMPUTED_TEMPLATES[key][language];
}

export function computedRecordRefusal(
  record: CompanyRankRecord,
  registry: FactRegistry,
  language: 'en' | 'ar',
): string | null {
  if (!record.rank_stability?.length) return 'COMPANION_MISSING';
  if (
    Object.keys(record).length !== 3 ||
    Object.keys(record).some(
      (key) => !['firm_fit_rank', 'rank_stability', 'criteria'].includes(key),
    )
  )
    return 'RECORD_KEYS';
  if (
    computedRecordTemplate('firm_fit_rank', language).length === 0 ||
    computedRecordTemplate('rank_stability', language).length === 0
  )
    return 'RECORD_TEMPLATE';
  for (const slot of [...record.firm_fit_rank, ...record.rank_stability]) {
    const resolved = registry.resolve(slot.factId);
    if (resolved.status !== 'ready' || resolved.display !== 'value')
      return 'RECORD_SLOT';
    if (resolved.binding.metricKey !== slot.metric) return 'RECORD_SLOT';
    if (resolved.binding.fact.provenance !== 'public')
      return 'SUBJECT_PROVENANCE';
  }
  if (record.criteria.length !== 1) return 'RANK_CRITERIA';
  const criterion = record.criteria[0]!;
  const route = registry.resolve(criterion.valueId);
  if (route.status !== 'ready' || route.display !== 'value')
    return 'RANK_CRITERION_FACT';
  if (
    route.binding.metricKey !== 'free_flow_drive_time' ||
    route.binding.fact.unit !== 'minutes'
  )
    return 'RANK_CRITERION_FACT';
  if (route.binding.fact.provenance !== 'public')
    return 'RANK_CRITERION_PROVENANCE';
  const weight = registry.resolve(criterion.weightId);
  if (weight.status !== 'ready' || weight.display !== 'value')
    return 'RANK_CRITERION_FACT';
  if (weight.binding.metricKey !== 'rank_criterion_weight')
    return 'RANK_WEIGHT_METRIC';
  if (weight.binding.fact.unit !== 'ratio') return 'RANK_WEIGHT_UNIT';
  return null;
}
