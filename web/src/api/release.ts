/** Document 03 mounted Public projections. No ID decoding or provenance defaults. */
import { createRegistry } from '../facts/registry';
import { landingPageAccepted } from '../stage/map-credits';
import { editionFetch } from './edition';
import type {
  Fact,
  FactBinding,
  LineageRow,
  PointMethodKey,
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

/** Only the fact-lineage route carries a publisher page. */
export function lineageSource(value: unknown) {
  const { publisherPage, ...row } = closed(value, [
    ...SOURCE_KEYS,
    'publisherPage',
  ]);
  if (
    publisherPage !== null &&
    (!landingPageAccepted(publisherPage) ||
      /^[a-z]+:\/\/[^/?#]*@/iu.test(publisherPage))
  )
    throw new Error('chain_refused');
  return { ...sourceRow(row), publisherPage };
}

const unavailable = Symbol('point_chain_unavailable');

async function get(
  path: string,
  signal?: AbortSignal,
  pointChain = false,
): Promise<unknown> {
  signal?.throwIfAborted();
  const response = await editionFetch(path, {
    ...(signal && { signal }),
    method: 'GET',
    credentials: 'same-origin',
    redirect: 'error',
  }).catch((error: unknown) => {
    if (pointChain && error instanceof TypeError && !signal?.aborted)
      return null;
    throw error;
  });
  if (pointChain && !response?.ok) return unavailable;
  if (!response?.ok) throw new Error('chain_refused');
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

/** The plain-word method of a figure of the pressed spot: a closed list. */
export const POINT_METHOD_KEYS = [
  'published_figure',
  'licences_added',
  'straight_line_distance',
  'places_in_reach',
  'centres_in_radius',
  'zone_electricity',
] as const satisfies readonly PointMethodKey[];

const CHAIN_KEYS = ['fact_id', 'release_id', 'lineage', 'sources', 'binding'];
const BINDING_KEYS = ['metricKey', 'presentation', 'qualifiers'];
const ROW_KEYS = [
  'calculation',
  'calculationVersion',
  'rowSourceId',
  'rowRetrievalDate',
];
/**
 * The metrics that are bound to their own row: the method of each, and
 * whether the row is the one feature that its qualifier names.
 */
const ROW_METRICS: Readonly<
  Record<string, { method: PointMethodKey; feature: boolean }>
> = {
  centre_distance: { method: 'straight_line_distance', feature: true },
  station_distance: { method: 'straight_line_distance', feature: true },
  centres_in_radius: { method: 'centres_in_radius', feature: false },
};

/** A distance from the own point names that point beside the public rows. */
function ownPoint(classes: readonly string[]): boolean {
  return (
    classes.length === 2 &&
    classes.includes('public') &&
    classes.includes('user_input')
  );
}

function readBinding(
  value: unknown,
  fact: Fact,
  row = false,
  power = false,
): FactBinding {
  const companion = closed(
    value,
    row ? [...BINDING_KEYS, ...ROW_KEYS] : BINDING_KEYS,
  );
  if (companion.presentation !== 'ordinary') throw new Error('chain_refused');
  const qualifiers = companion.qualifiers;
  if (
    qualifiers === null ||
    typeof qualifiers !== 'object' ||
    Array.isArray(qualifiers)
  )
    throw new Error('chain_refused');
  const admitted = row
    ? ['feature_key']
    : ['day_of_week', 'hour', 'age_band', 'sex'];
  if (power) {
    // A layer has no qualifier. A point may name electricity alone.
    if (
      Object.keys(qualifiers).length &&
      (companion.metricKey !== 'ranked_ratio' ||
        closed(qualifiers, ['utility']).utility !== 'electricity')
    )
      throw new Error('chain_refused');
  } else if (
    Object.entries(qualifiers).some(
      ([key, value]) => !admitted.includes(key) || typeof value !== 'string',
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

/**
 * The longer binding of the pressed spot: the calculation and its version,
 * and the dated source of the row itself, which must be one of this chain.
 * A distance names its one feature; the count of centres names none.
 */
function readRowBinding(
  value: unknown,
  fact: Fact,
  method: PointMethodKey | undefined,
  sources: readonly SourceRow[],
): FactBinding {
  const binding = readBinding(value, fact, true);
  const row = value as Record<string, unknown>;
  const metric = ROW_METRICS[binding.metricKey];
  const feature = binding.qualifiers?.feature_key;
  const source = sources.find((item) => item.sourceId === row.rowSourceId);
  if (
    !metric ||
    metric.method !== method ||
    row.calculation !== 'MTH-127' ||
    row.calculationVersion !== 'MTH-127-v1' ||
    (metric.feature
      ? !feature || feature.trim() === ''
      : feature !== undefined) ||
    !source ||
    source.retrievalDate !== row.rowRetrievalDate
  )
    throw new Error('chain_refused');
  return binding;
}

/**
 * The chain of a figure of the pressed spot: the five keys of a layer's
 * chain, or a sixth, `method_key`, of the closed list. A chain that a layer
 * has shown comes with five and is a layer's.
 */
function readPointChain(result: unknown): {
  chain: Record<string, unknown>;
  method?: PointMethodKey;
} {
  if (
    typeof result !== 'object' ||
    result === null ||
    !Object.hasOwn(result, 'method_key')
  )
    return { chain: closed(result, CHAIN_KEYS) };
  const chain = closed(result, [...CHAIN_KEYS, 'method_key']);
  const method = POINT_METHOD_KEYS.find((key) => key === chain.method_key);
  if (!method) throw new Error('chain_refused');
  return { chain, method };
}

/** The same verified C9 Fact can already have been served on the map.
 * Only its point group accepts that layer's metric and absent method. */
function matchesMetric(
  point: boolean,
  expected: string | undefined,
  binding: FactBinding,
  lineage: LineageRow,
) {
  const { metricKey } = binding;
  if (
    point &&
    (expected === 'ranked_ratio' || (!expected && metricKey === 'ranked_ratio'))
  ) {
    return (
      lineage.tableName === 'pub_zone_utility' &&
      ((metricKey === 'ranked_ratio' &&
        lineage.methodKey === 'zone_electricity') ||
        (metricKey === 'electricity_growth_class' &&
          lineage.methodKey === undefined))
    );
  }
  return (
    (!point ||
      (metricKey !== 'electricity_growth_class' &&
        lineage.methodKey !== 'zone_electricity')) &&
    (expected === undefined || metricKey === expected)
  );
}

/** One request per independent chain, scoped to this press. Only transport
 * failures can withhold a group alone. All received proofs are checked together. */
async function pointProofs(
  facts: readonly Fact[],
  key: (fact: Fact) => string,
  signal?: AbortSignal,
) {
  const first = new Map<string, Fact>();
  for (const fact of facts)
    if (!first.has(key(fact))) first.set(key(fact), fact);
  return new Map(
    await Promise.all(
      [...first].map(
        async ([id, fact]) =>
          [
            id,
            await get('/api/facts/' + fact.fact_id + '/lineage', signal, true),
          ] as const,
      ),
    ),
  );
}

/**
 * `read` says what is read: a layer, whose chain has exactly five keys and
 * whose Facts are public alone, or the pressed spot, whose chain may name
 * its method and bind a distance to its own row.
 */
export async function loadRegistryInput(
  facts: readonly Fact[],
  groups?: ReadonlyMap<Fact, { key: string; metricKey: string }>,
  read: 'layer' | 'point' = 'layer',
  signal?: AbortSignal,
): Promise<RegistryInput> {
  const point = read === 'point';
  const { releaseId, tables } = readReleaseSummary(
    await get('/api/release', signal),
  );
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
    const own = point && ownPoint(fact.input_classes);
    if (
      !/^f_[0-9a-f]{32}$/.test(fact.fact_id) ||
      fact.release_id !== releaseId ||
      fact.provenance !== 'public' ||
      !(
        own ||
        (fact.input_classes.length === 1 && fact.input_classes[0] === 'public')
      )
    )
      throw new Error('chain_refused');
  }
  const key = (fact: Fact) => groups?.get(fact)?.key ?? fact.fact_id;
  const proofs = point ? await pointProofs(facts, key, signal) : null;
  for (const fact of facts) {
    const own = point && ownPoint(fact.input_classes);
    const group = groups?.get(fact);
    let entry = group && loaded.get(group.key);
    if (entry) {
      if (entry.lineage.lineageId !== fact.lineage_ref)
        throw new Error('chain_refused');
    } else {
      const result = proofs
        ? proofs.get(key(fact))
        : await get('/api/facts/' + fact.fact_id + '/lineage', signal);
      if (result === unavailable) continue;
      const { chain, method } = point
        ? readPointChain(result)
        : { chain: closed(result, CHAIN_KEYS) };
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
      const rows = list(chain.sources).map(lineageSource);
      for (const source of rows)
        appendConsistent(sources, source.sourceId, source);
      const longer =
        point &&
        typeof chain.binding === 'object' &&
        chain.binding !== null &&
        Object.hasOwn(chain.binding, 'calculation');
      const binding = longer
        ? readRowBinding(chain.binding, fact, method, rows)
        : readBinding(
            chain.binding,
            fact,
            false,
            point && group?.metricKey === 'ranked_ratio',
          );
      // A metric that is bound to its row never comes with the short binding.
      if (method && !longer && ROW_METRICS[binding.metricKey])
        throw new Error('chain_refused');
      entry = {
        lineage: method ? { ...lineage, methodKey: method } : lineage,
        binding,
      };
      if (group) loaded.set(group.key, entry);
    }
    if (!matchesMetric(point, group?.metricKey, entry.binding, entry.lineage))
      throw new Error('chain_refused');
    // Only a straight line from the own point names that point, and always.
    if ((entry.lineage.methodKey === 'straight_line_distance') !== own)
      throw new Error('chain_refused');
    addLineage({
      ...entry.lineage,
      factId: fact.fact_id,
      ...(own ? { inputClasses: ['public', 'user_input'] } : {}),
    });
    bindings.push({ ...entry.binding, fact });
  }
  const input: RegistryInput = {
    facts: bindings,
    ...(proofs && {
      unavailableFactIds: facts
        .filter((fact) => proofs.get(key(fact)) === unavailable)
        .map((fact) => fact.fact_id),
    }),
    releases: [{ releaseId }],
    tables,
    lineages: [...lineages.values()],
    sources: [...sources.values()],
  };
  const registry = createRegistry(input);
  if (
    facts.some(
      (fact) =>
        proofs?.get(key(fact)) !== unavailable &&
        registry.resolve(fact.fact_id).status !== 'ready',
    )
  )
    throw new Error('chain_refused');
  return input;
}
