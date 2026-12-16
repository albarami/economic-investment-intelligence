/**
 * Resolves an injected fact to loading, ready or refused.
 * A value is ready only when every source-chain link is present.
 */
import { leastReal } from './least-real';
import type {
  FactBinding,
  InputClass,
  LineageRow,
  MissingLink,
  RegistryInput,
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

export interface FactRegistry {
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
  sources: readonly SourceMetadata[];
};

type ChainInput = AssetInput & { requireCredit: boolean };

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
  if (input.releases.length === 0) return refused('release');
  const release = input.releases.find(
    (row) => row.releaseId === fact.release_id && !blank(row.releaseId),
  );
  if (!release) return refused('release_identity');
  const lineage =
    input.lineages.find(
      (row) =>
        row.lineageId === fact.lineage_ref && row.factId === fact.fact_id,
    ) ??
    input.lineages.find(
      (row) => row.lineageId === fact.lineage_ref && row.factId === undefined,
    );
  if (!lineage) return refused('lineage');
  if (blank(lineage.method)) return refused('method');
  if (blank(lineage.methodVersion)) return refused('method_version');
  if (lineage.releaseId !== fact.release_id) return refused('release_identity');
  if (input.tables.length === 0) return refused('table');
  const table = input.tables.find(
    (row) =>
      row.releaseId === fact.release_id && row.tableName === lineage.tableName,
  );
  if (!table) {
    const sameRelease = input.tables.some(
      (row) => row.releaseId === fact.release_id,
    );
    return refused(sameRelease ? 'table' : 'release_identity');
  }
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
    const row = input.sources.find((item) => item.sourceId === sourceId);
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
    const next = input.facts.find((item) => item.fact.fact_id === id);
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

/** Only the independently parsed building-heights asset uses eight fields. */
export function createHeightRegistry(input: AssetInput): FactRegistry {
  return registry(input, false);
}

function registry(input: AssetInput, requireCredit: boolean): FactRegistry {
  const facts = [...input.facts];
  const frozen: ChainInput = {
    requireCredit,
    facts,
    releases: [...input.releases],
    tables: [...input.tables],
    lineages: [...input.lineages],
    sources: [...input.sources],
  };
  return {
    resolve(factId: string): Resolution {
      const binding = frozen.facts.find((item) => item.fact.fact_id === factId);
      if (!binding) return { status: 'no_data' };
      return chainOf(binding, frozen, new Set([factId]));
    },
    directionReferencers(directionId: string): readonly string[] {
      const parents: string[] = [];
      for (const binding of frozen.facts) {
        if (binding.directionId === directionId)
          parents.push(binding.fact.fact_id);
      }
      return parents;
    },
  };
}

export function readyLineage(resolution: Resolution): LineageRow | null {
  if (resolution.status !== 'ready') return null;
  return resolution.lineage;
}
