/** Document 03 mounted Public projections. No ID decoding or provenance defaults. */
import { createRegistry } from '../facts/registry';
import type {
  Fact,
  FactBinding,
  LineageRow,
  RegistryInput,
  ReleaseArtefact,
  ReleaseTable,
  SourceMetadata,
  SourceRow,
} from '../facts/types';

export function closed(
  value: unknown,
  keys: readonly string[],
): Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value))
    throw new Error('chain_refused');
  const row = value as Record<string, unknown>;
  if (
    Object.keys(row).length !== keys.length ||
    keys.some((key) => !Object.hasOwn(row, key))
  )
    throw new Error('chain_refused');
  return row;
}
export function text(value: unknown): string {
  if (typeof value !== 'string' || value.trim() === '')
    throw new Error('chain_refused');
  return value;
}
function list(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new Error('chain_refused');
  return value;
}
function appendConsistent<T>(rows: Map<string, T>, key: string, row: T): void {
  const existing = rows.get(key);
  if (existing && JSON.stringify(existing) !== JSON.stringify(row))
    throw new Error('chain_refused');
  if (!existing) rows.set(key, row);
}

/** The fifteen fields of document 03's fact object, closed. */
export const FACT_KEYS = [
  'fact_id',
  'value',
  'unit',
  'period',
  'geography',
  'provenance',
  'input_classes',
  'evidence_status',
  'reliability',
  'coverage_keys',
  'caveat_keys',
  'label_en',
  'label_ar',
  'lineage_ref',
  'release_id',
] as const;

const SOURCE_KEYS = [
  'sourceId',
  'kind',
  'inputClass',
  'publisher',
  'datasetOrPage',
  'licenceOrTerms',
  'licenceBasis',
  'termsWords',
  'termsReadOn',
  'retrievalDate',
  'sha256',
] as const;

/** The two readers share the closed projection but differ on older terms. */
export function sourceFields(value: unknown) {
  const source = closed(value, SOURCE_KEYS);
  const basis = source.licenceBasis;
  if (
    basis !== 'dataset' &&
    basis !== 'portal_terms' &&
    basis !== 'provider_terms' &&
    basis !== 'owner_decision'
  )
    throw new Error('chain_refused');
  if (
    !['public_dataset', 'public_document', 'reviewed_config'].includes(
      text(source.kind),
    ) ||
    source.inputClass !== 'public'
  )
    throw new Error('chain_refused');
  return {
    sourceId: text(source.sourceId),
    kind: source.kind as SourceMetadata['kind'],
    inputClass: 'public',
    publisher: text(source.publisher),
    datasetOrPage: text(source.datasetOrPage),
    licenceOrTerms: text(source.licenceOrTerms),
    licenceBasis: basis,
    termsWords: source.termsWords,
    termsReadOn: source.termsReadOn,
    retrievalDate: text(source.retrievalDate),
    sha256: text(source.sha256),
  } as const;
}

/** Mounted source credits are recorded text, including an unread date. */
export function sourceRow(value: unknown): SourceRow {
  const source = sourceFields(value);
  return {
    ...source,
    termsWords: text(source.termsWords),
    termsReadOn: text(source.termsReadOn),
  };
}

async function get(path: string): Promise<unknown> {
  const response = await fetch(path, {
    method: 'GET',
    credentials: 'same-origin',
    redirect: 'error',
  });
  if (!response.ok) throw new Error('chain_refused');
  return response.json();
}

function acceptedBasemapUrl(value: unknown): string | null {
  if (value === null) return null;
  if (value === '/tiles/basemap.pmtiles') return value;
  throw new Error('chain_refused');
}

function readRelease(value: unknown): {
  releaseId: string;
  tables: ReleaseTable[];
  artefacts: ReleaseArtefact[];
  basemapUrl: string | null;
} {
  const release = closed(value, [
    'release_id',
    'release_kind',
    'rules_version_id',
    'tables',
    'artefacts',
    'hour_keys',
    'day_keys',
    'month_keys',
    'basemap_url',
  ]);
  const releaseId = text(release.release_id);
  if (release.release_kind !== 'public_only') throw new Error('chain_refused');
  text(release.rules_version_id);
  for (const key of ['hour_keys', 'day_keys', 'month_keys'])
    list(release[key]).forEach(text);
  const tables: ReleaseTable[] = list(release.tables).map((value) => {
    const row = closed(value, ['releaseId', 'tableName']);
    if (row.releaseId !== releaseId) throw new Error('chain_refused');
    return { releaseId, tableName: text(row.tableName) };
  });
  const artefacts: ReleaseArtefact[] = list(release.artefacts).map((value) => {
    const row = closed(value, ['releaseId', 'path', 'sha256']);
    if (row.releaseId !== releaseId || !/^[0-9a-f]{64}$/.test(text(row.sha256)))
      throw new Error('chain_refused');
    return { releaseId, path: text(row.path), sha256: text(row.sha256) };
  });
  return {
    releaseId,
    tables,
    artefacts,
    basemapUrl: acceptedBasemapUrl(release.basemap_url),
  };
}

export function readReleaseSummary(value: unknown) {
  const { releaseId, tables } = readRelease(value);
  return { releaseId, tables };
}

function readLineage(
  value: unknown,
  fact: Fact,
  releaseId: string,
): LineageRow {
  const citation =
    typeof value === 'object' &&
    value !== null &&
    Object.hasOwn(value, 'rowRetrievalDate');
  const row = closed(value, [
    'lineageId',
    'releaseId',
    'tableName',
    'method',
    'methodVersion',
    'sourceIds',
    'inputClasses',
    ...(citation ? ['rowRetrievalDate', 'providerUpdatedOn'] : []),
  ]);
  if (
    row.lineageId !== fact.lineage_ref ||
    row.releaseId !== releaseId ||
    JSON.stringify(row.inputClasses) !== JSON.stringify(['public'])
  )
    throw new Error('chain_refused');
  return {
    factId: fact.fact_id,
    lineageId: text(row.lineageId),
    releaseId,
    tableName: text(row.tableName),
    method: text(row.method),
    methodVersion: text(row.methodVersion),
    sourceIds: list(row.sourceIds).map(text),
    inputClasses: ['public'],
    ...(citation
      ? {
          rowRetrievalDate: text(row.rowRetrievalDate),
          providerUpdatedOn:
            row.providerUpdatedOn === null ? null : text(row.providerUpdatedOn),
        }
      : {}),
  };
}

function readBinding(value: unknown, fact: Fact): FactBinding {
  const companion = closed(value, ['metricKey', 'presentation', 'qualifiers']);
  if (companion.presentation !== 'ordinary') throw new Error('chain_refused');
  const qualifiers = companion.qualifiers;
  if (
    qualifiers === null ||
    typeof qualifiers !== 'object' ||
    Array.isArray(qualifiers)
  )
    throw new Error('chain_refused');
  if (
    Object.entries(qualifiers).some(
      ([key, value]) =>
        !['day_of_week', 'hour', 'age_band', 'sex'].includes(key) ||
        typeof value !== 'string',
    )
  )
    throw new Error('chain_refused');
  return {
    fact,
    metricKey: text(companion.metricKey),
    presentation: 'ordinary',
    qualifiers: qualifiers as FactBinding['qualifiers'],
  };
}

export async function loadRegistryInput(
  facts: readonly Fact[],
  groups?: ReadonlyMap<Fact, { key: string; metricKey: string }>,
): Promise<RegistryInput> {
  const { releaseId, tables } = readReleaseSummary(await get('/api/release'));
  const names = new Set(tables.map((table) => table.tableName));
  const bindings: FactBinding[] = [];
  const bases = new Map<string, LineageRow>();
  const lineages = new Map<string, LineageRow>();
  const sources = new Map<string, SourceRow>();
  const loaded = new Map<
    string,
    { lineage: LineageRow; binding: FactBinding }
  >();
  function addLineage(row: LineageRow) {
    appendConsistent(lineages, row.lineageId + ':' + row.factId, row);
  }
  for (const fact of facts) {
    closed(fact, FACT_KEYS);
    if (
      !/^f_[0-9a-f]{32}$/.test(fact.fact_id) ||
      fact.release_id !== releaseId ||
      fact.provenance !== 'public' ||
      fact.input_classes.length !== 1 ||
      fact.input_classes[0] !== 'public'
    )
      throw new Error('chain_refused');
    const group = groups?.get(fact);
    let entry = group && loaded.get(group.key);
    if (entry) {
      if (entry.lineage.lineageId !== fact.lineage_ref)
        throw new Error('chain_refused');
      addLineage({ ...entry.lineage, factId: fact.fact_id });
    } else {
      const result = await get('/api/facts/' + fact.fact_id + '/lineage');
      const chain = closed(result, [
        'fact_id',
        'release_id',
        'lineage',
        'sources',
        'binding',
      ]);
      if (chain.fact_id !== fact.fact_id || chain.release_id !== releaseId)
        throw new Error('chain_refused');
      const lineage = readLineage(chain.lineage, fact, releaseId);
      if (!names.has(lineage.tableName)) throw new Error('chain_refused');
      // Row-specific dates may differ, but the stored lineage must agree.
      appendConsistent(bases, lineage.lineageId, {
        lineageId: lineage.lineageId,
        releaseId,
        tableName: lineage.tableName,
        method: lineage.method,
        methodVersion: lineage.methodVersion,
        sourceIds: lineage.sourceIds,
        inputClasses: lineage.inputClasses,
      });
      addLineage(lineage);
      for (const value of list(chain.sources)) {
        const source = sourceRow(value);
        appendConsistent(sources, source.sourceId, source);
      }
      const binding = readBinding(chain.binding, fact);
      entry = { lineage, binding };
      if (group) loaded.set(group.key, entry);
    }
    if (group && entry.binding.metricKey !== group.metricKey)
      throw new Error('chain_refused');
    bindings.push({ ...entry.binding, fact });
  }
  const input: RegistryInput = {
    facts: bindings,
    releases: [{ releaseId }],
    tables,
    lineages: [...lineages.values()],
    sources: [...sources.values()],
  };
  const registry = createRegistry(input);
  if (facts.some((fact) => registry.resolve(fact.fact_id).status !== 'ready'))
    throw new Error('chain_refused');
  return input;
}
