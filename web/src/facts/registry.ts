/**
 * Resolves an injected fact to loading, ready or refused.
 * A value is ready only when every source-chain link is present.
 */
import { leastReal } from './least-real';
import type {
  FactBinding,
  HeightSourceRow,
  InputClass,
  LineageRow,
  MissingLink,
  RegistryInput,
  ReleaseTable,
  Resolution,
  SourceCreditFields,
  SourceMetadata,
  SourceKind,
} from './types';

export type {
  FactBinding,
  InputClass,
  LineageRow,
  Provenance,
  RegistryInput,
  ReleaseRecord,
  ReleaseTable,
  SourceKind,
  SourceRow,
} from './types';

export type { Fact, EvidenceStatus, Reliability } from './types';

/** DAT-107. Absent terms are never treated as a licence of their own. */
export const SOURCE_KIND_CLASS: Record<SourceKind, InputClass> = {
  public_dataset: 'public',
  public_document: 'public',
  reviewed_config: 'public',
  synthetic_feed: 'synthetic',
  simulation_output: 'simulated',
};

export type ComparisonGap =
  | 'not_published'
  | 'missing_input'
  | 'workers_differ'
  | 'table_form_unknown'
  | 'chain_refused';

export interface FactRegistry {
  /** A still-loading card can withdraw every chain, including an open one. */
  withdrawn?: AbortSignal;
  /** Only the drawer of a national mean may show the other publication. */
  payComparison?: { nationalId: string; period: string } & (
    { factId: string } | { reason: ComparisonGap }
  );
  resolve(factId: string): Resolution;
  directionReferencers(directionId: string): readonly string[];
}

function blank(value: unknown): boolean {
  return typeof value !== 'string' || value.trim() === '';
}

function refused(missing: MissingLink, row?: SourceMetadata): Resolution {
  if (missing === 'terms_words' && row?.inputClass === 'public')
    return { status: 'refused', missing, sourceId: row.sourceId };
  return { status: 'refused', missing };
}

type AssetInput = Omit<RegistryInput, 'sources'> & {
  sources: readonly HeightSourceRow[];
};

interface ChainInput {
  requireCredit: boolean;
  facts: Map<string, FactBinding>;
  releases: Set<string>;
  tables: Map<string, Map<string, ReleaseTable>>;
  lineages: Map<string, Map<string | undefined, LineageRow>>;
  sources: Map<string, SourceMetadata>;
}

function sourceProblem(
  row: SourceMetadata & SourceCreditFields,
  requireCredit: boolean,
): MissingLink | null {
  const mapped = SOURCE_KIND_CLASS[row.kind];
  if (mapped === undefined || mapped !== row.inputClass) return 'source_kind';
  if (blank(row.publisher)) return 'publisher';
  if (requireCredit) {
    if (blank(row.licenceBasis)) return 'licence_basis';
    if (blank(row.termsWords)) return 'terms_words';
    if (blank(row.termsReadOn)) return 'terms_read_on';
  }
  if (blank(row.datasetOrPage)) return 'dataset_or_page';
  if (blank(row.licenceOrTerms)) return 'licence_or_terms';
  if (blank(row.retrievalDate)) return 'retrieval_date';
  if (blank(row.sha256)) return 'hash';
  return null;
}

function chainOf(
  binding: FactBinding,
  input: ChainInput,
  stack: ReadonlySet<string>,
): Resolution {
  if (binding.loading) return { status: 'loading' };
  if (binding.noData) return { status: 'no_data' };
  const fact = binding.fact;
  if (blank(fact.fact_id) || blank(fact.lineage_ref) || blank(fact.release_id))
    return refused('fact');
  if (input.releases.size === 0) return refused('release');
  if (!input.releases.has(fact.release_id)) return refused('release_identity');
  const rows = input.lineages.get(fact.lineage_ref);
  const lineage = rows?.get(fact.fact_id) ?? rows?.get(undefined);
  if (!lineage) return refused('lineage');
  if (blank(lineage.method)) return refused('method');
  if (blank(lineage.methodVersion)) return refused('method_version');
  if (lineage.releaseId !== fact.release_id) return refused('release_identity');
  if (input.tables.size === 0) return refused('table');
  const tables = input.tables.get(fact.release_id);
  if (!tables) return refused('release_identity');
  const table = tables.get(lineage.tableName);
  if (!table) return refused('table');
  if (blank(table.tableName)) return refused('table');
  if (lineage.sourceIds.length === 0) return refused('source');
  if (lineage.inputClasses.length === 0) return refused('input_class_source');
  if (!classSetsAgree(fact.input_classes, lineage.inputClasses))
    return refused('input_class_source');
  if (fact.provenance !== 'suppressed') {
    const least = leastReal(fact.input_classes);
    if (least.kind === 'refused') return refused('input_class_source');
    if (least.value !== fact.provenance) return refused('input_class_source');
  }
  const sources: SourceMetadata[] = [];
  for (const sourceId of lineage.sourceIds) {
    const row = input.sources.get(sourceId);
    if (!row) return refused('source');
    const problem = sourceProblem(row, input.requireCredit);
    if (problem) return refused(problem, row);
    sources.push(row);
  }
  for (const inputClass of lineage.inputClasses) {
    if (inputClass === 'user_input') continue;
    const held = sources.some((row) => row.inputClass === inputClass);
    if (!held) return refused('input_class_source');
  }
  const companion = companionGap(binding, input, stack);
  if (companion) return refused('companion');
  const display = fact.provenance === 'suppressed' ? 'withheld' : 'value';
  return { status: 'ready', binding, lineage, sources, table, display };
}

function classSetsAgree(
  factClasses: readonly string[],
  lineageClasses: readonly string[],
): boolean {
  if (new Set(factClasses).size !== factClasses.length) return false;
  if (new Set(lineageClasses).size !== lineageClasses.length) return false;
  if (factClasses.length !== lineageClasses.length) return false;
  const left = [...factClasses].sort();
  const right = [...lineageClasses].sort();
  return left.every((item, index) => item === right[index]);
}

function companionGap(
  binding: FactBinding,
  input: ChainInput,
  stack: ReadonlySet<string>,
): boolean {
  const ids = companionIds(binding);
  if (ids === null) return true;
  for (const id of ids) {
    if (stack.has(id)) return true;
    const next = input.facts.get(id);
    if (!next) return true;
    const resolved = chainOf(next, input, new Set([...stack, id]));
    if (resolved.status !== 'ready' || resolved.display !== 'value')
      return true;
  }
  return false;
}

function companionIds(binding: FactBinding): string[] | null {
  if (binding.presentation === 'ordinary' || binding.presentation === 'change')
    return [];
  if (binding.presentation === 'estimated_count') {
    if (!binding.rangeLowId || !binding.rangeHighId) return null;
    return [binding.rangeLowId, binding.rangeHighId];
  }
  if (binding.presentation === 'forecast') {
    if (
      !binding.intervalLowId ||
      !binding.intervalHighId ||
      !binding.backtestErrorId
    )
      return null;
    return [
      binding.intervalLowId,
      binding.intervalHighId,
      binding.backtestErrorId,
    ];
  }
  if (binding.presentation === 'site_estimate') {
    if (!binding.estimateLowId || !binding.estimateHighId) return null;
    return [binding.estimateLowId, binding.estimateHighId];
  }
  if (binding.presentation === 'base_rate') {
    if (!binding.numeratorId || !binding.denominatorId || !binding.periodId)
      return null;
    return [binding.numeratorId, binding.denominatorId, binding.periodId];
  }
  return null;
}

export function createRegistry(input: RegistryInput): FactRegistry {
  return registry(input, true);
}

/** The height reader already checked the credit, including older landmarks. */
export function createHeightRegistry(input: AssetInput): FactRegistry {
  return registry(input, false);
}

/** Keep the first matching row, including a lineage without a fact ID. */
function firstBy<T>(rows: readonly T[], key: (row: T) => string) {
  const index = new Map<string, T>();
  for (const row of rows) {
    const id = key(row);
    if (!index.has(id)) index.set(id, row);
  }
  return index;
}

function firstByPair<T, K>(
  rows: readonly T[],
  outer: (row: T) => string,
  inner: (row: T) => K,
) {
  const index = new Map<string, Map<K, T>>();
  for (const row of rows) {
    const group = outer(row);
    let entries = index.get(group);
    if (!entries) {
      entries = new Map<K, T>();
      index.set(group, entries);
    }
    const id = inner(row);
    if (!entries.has(id)) entries.set(id, row);
  }
  return index;
}

function registry(input: AssetInput, requireCredit: boolean): FactRegistry {
  const unavailable = new Set(input.unavailableFactIds);
  const frozen: ChainInput = {
    requireCredit,
    facts: firstBy(input.facts, (row) => row.fact.fact_id),
    releases: new Set(input.releases.map((row) => row.releaseId)),
    tables: firstByPair(
      input.tables,
      (row) => row.releaseId,
      (row) => row.tableName,
    ),
    lineages: firstByPair(
      input.lineages,
      (row) => row.lineageId,
      (row) => row.factId,
    ),
    sources: firstBy(input.sources, (row) => row.sourceId),
  };
  const directions = new Map<string, string[]>();
  for (const { directionId, fact } of input.facts) {
    if (directionId === undefined) continue;
    const parents = directions.get(directionId) ?? [];
    parents.push(fact.fact_id);
    directions.set(directionId, parents);
  }
  return {
    resolve(factId: string): Resolution {
      if (unavailable.has(factId)) return refused('fact');
      const binding = frozen.facts.get(factId);
      if (!binding) return { status: 'no_data' };
      return chainOf(binding, frozen, new Set([factId]));
    },
    directionReferencers(directionId: string): readonly string[] {
      return directions.get(directionId)?.slice() ?? [];
    },
  };
}

export function readyLineage(resolution: Resolution): LineageRow | null {
  if (resolution.status !== 'ready') return null;
  return resolution.lineage;
}
