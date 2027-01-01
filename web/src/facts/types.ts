/** Fact, lineage and source shapes from document 03 section "9. The fact object". */

export type Language = 'en' | 'ar';

export type Provenance = 'public' | 'synthetic' | 'simulated' | 'suppressed';

export type InputClass = 'public' | 'synthetic' | 'simulated' | 'user_input';

export type EvidenceStatus = 'observed' | 'inferred' | 'still_to_test';

export type Reliability = 'standard' | 'low_count' | 'not_applicable';

export type SourceKind =
  | 'public_dataset'
  | 'public_document'
  | 'reviewed_config'
  | 'synthetic_feed'
  | 'simulation_output';

export type GeographyKind =
  'release_units' | 'public' | 'national' | 'user_scenario' | 'area_shape';

export interface Geography {
  kind: GeographyKind;
  unit_ids?: string[];
  public_code?: string;
  area_id?: string;
  apportioned_from?: string;
}

export interface Fact {
  fact_id: string;
  value: number | string | null;
  unit: string;
  period: string;
  geography: Geography;
  provenance: Provenance;
  input_classes: InputClass[];
  evidence_status: EvidenceStatus;
  reliability: Reliability;
  coverage_keys: string[];
  caveat_keys: string[];
  label_en: string;
  label_ar: string;
  lineage_ref: string;
  release_id: string;
}

/** Renderer input. Missing terms stay missing. */
export interface SourceCreditFields {
  publisher: string;
  licenceBasis?:
    'dataset' | 'portal_terms' | 'provider_terms' | 'owner_decision' | null;
  termsWords?: string | null;
  termsReadOn?: string | null;
}

/** Registry metadata. Only a mounted fact lineage supplies publisherPage. */
export interface SourceMetadata {
  publisher: string;
  publisherPage?: string | null;
  sourceId: string;
  kind: SourceKind;
  inputClass: InputClass;
  datasetOrPage: string;
  licenceOrTerms: string;
  retrievalDate: string;
  sha256: string;
}

/** Every mounted lineage source carries all three released credit fields. */
export interface SourceRow extends SourceCreditFields, SourceMetadata {
  licenceBasis: NonNullable<SourceCreditFields['licenceBasis']>;
  termsWords: string;
  termsReadOn: string;
}

/** Only an older landmark citation can lack both terms values. */
export type HeightSourceRow =
  | SourceRow
  | (Omit<SourceRow, 'termsWords' | 'termsReadOn'> & {
      termsWords: null;
      termsReadOn: null;
    });

/** The plain-word method of a figure of the pressed spot, closed. */
export type PointMethodKey =
  | 'published_figure'
  | 'licences_added'
  | 'straight_line_distance'
  | 'places_in_reach'
  | 'centres_in_radius'
  | 'zone_electricity';

export interface LineageRow {
  /** HTTP chain request identity; row citations remain bound to this Fact. */
  factId?: string;
  /** Named by the chain of the pressed spot alone; the code name is `method`. */
  methodKey?: PointMethodKey;
  lineageId: string;
  releaseId: string;
  tableName: string;
  method: string;
  methodVersion: string;
  sourceIds: string[];
  inputClasses: InputClass[];
  /** C37 row citation; the source receipt date remains unchanged. */
  rowRetrievalDate?: string;
  providerUpdatedOn?: string | null;
}

export interface ReleaseArtefact {
  releaseId: string;
  path: string;
  sha256: string;
}

export interface ReleaseRecord {
  releaseId: string;
}

export interface ReleaseTable {
  releaseId: string;
  tableName: string;
}

export type Presentation =
  | 'ordinary'
  | 'estimated_count'
  | 'forecast'
  | 'site_estimate'
  | 'base_rate'
  | 'change';

/** Companion identifiers sit beside the fact. They are not fact properties. */
export interface FactBinding {
  fact: Fact;
  metricKey: string;
  /** Catalogue dimension beside the pinned Fact; omitted means no breakdown. */
  breakdown?: string;
  presentation: Presentation;
  /** Fixed-reader selection identity, carried unchanged beside the Fact. */
  qualifiers?: Readonly<{
    day_of_week?: string;
    hour?: string;
    age_band?: string;
    sex?: 'female' | 'male' | 'none';
    /** The fallback a building-height error statistic measures (C47). */
    height_source?: string;
    /** The one centre or station of a distance of the pressed spot. */
    feature_key?: string;
    /** What a visits figure counts, and the period of its entry. */
    indicator?: string;
    period?: string;
  }>;
  rangeLowId?: string;
  rangeHighId?: string;
  intervalLowId?: string;
  intervalHighId?: string;
  backtestErrorId?: string;
  estimateLowId?: string;
  estimateHighId?: string;
  numeratorId?: string;
  denominatorId?: string;
  periodId?: string;
  stabilityId?: string;
  directionId?: string;
  loading?: boolean;
  noData?: boolean;
}

export interface RegistryInput {
  /** A press returned a fact but its proof request failed. No binding is retained. */
  unavailableFactIds?: readonly string[];
  facts: readonly FactBinding[];
  releases: readonly ReleaseRecord[];
  tables: readonly ReleaseTable[];
  lineages: readonly LineageRow[];
  sources: readonly SourceRow[];
}

export type MissingLink =
  | 'fact'
  | 'release'
  | 'table'
  | 'lineage'
  | 'method'
  | 'method_version'
  | 'source'
  | 'publisher'
  | 'licence_basis'
  | 'terms_words'
  | 'terms_read_on'
  | 'dataset_or_page'
  | 'licence_or_terms'
  | 'retrieval_date'
  | 'hash'
  | 'release_identity'
  | 'input_class_source'
  | 'source_kind'
  | 'companion';

export type ChainDisplay = 'value' | 'withheld';

export type Resolution =
  | { status: 'loading' }
  | { status: 'no_data' }
  | { status: 'refused'; missing: MissingLink; sourceId?: never }
  | { status: 'refused'; missing: 'terms_words'; sourceId: string }
  | {
      status: 'ready';
      binding: FactBinding;
      lineage: LineageRow;
      sources: (SourceRow | SourceMetadata)[];
      table: ReleaseTable;
      display: ChainDisplay;
    };
