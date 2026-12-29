/**
 * Injected layer payload. The browser does not fetch it.
 * Display decisions arrive already made; this shape holds no score of a place.
 */
import type { SourceGeometry } from './source-geometry';
import type { ReferenceKind } from '../../facts/FactChip';
import type { SourceCreditFields } from '../../facts/types';
import { CLASS_RAMP, DIRECTION_KEYS } from './ramp';

export type TextSegment =
  | { kind: 'plain'; text: string }
  | {
      kind: 'reference';
      referenceKind: ReferenceKind;
      value: string;
      recordId: string;
    };

export type LayerProvenance =
  'public' | 'synthetic' | 'simulated' | 'suppressed';

export type LayerSubject =
  | 'place'
  | 'business'
  | 'building'
  | 'fdi_project'
  | 'gis_feature'
  | 'statistic'
  | 'geometry';

export type GeometryKind = 'point' | 'line' | 'outline' | 'fill' | 'hex';

export interface AttributionSource extends Omit<
  SourceCreditFields,
  'publisher'
> {
  sourceId: string;
  /** Plain segments and reference segments. The browser does not split them. */
  attribution: TextSegment[];
  retrievalDate: string;
  publisher: TextSegment[];
  datasetOrPage: string;
  licenceOrTerms: string;
  /** The source release used by the release build, at its published precision. */
  sourceRelease?: {
    referenceKind: 'calendar_date' | 'calendar_month' | 'calendar_year';
    value: string;
    recordId: string;
  };
  year?: string;
  /** Source categories as typed segments. The browser does not split them. */
  categories?: readonly (readonly TextSegment[])[];
  geographyCode?: string;
}

/** Document 08 payload row: the investment layer's four credit fields. */
export interface InvestmentCredits {
  publisher: TextSegment[];
  gatherer: TextSegment[];
  read_on: string;
  dashboard_url: string;
}

export interface FdiFilterValue {
  sector?: string;
  source_country?: string;
  period?: string;
  stated_location?: string;
}

export type FdiFilterOption =
  | string
  | {
      key: string;
      label: readonly TextSegment[];
    };

export interface LayerFeature {
  feature_id: string;
  metric_key: string;
  provenance: LayerProvenance;
  subject: LayerSubject;
  geometry_kind: GeometryKind;
  display_rule?: 'kept' | 'withheld';
  label_key?: string;
  status_key?: string;
  cell?: string;
  resolution?: 8 | 9;
  draw_native?: boolean;
  class_id?: string;
  class_group?: string;
  place_key?: string | null;
  force_invented_mark?: boolean;
  words?: Record<string, string>;
  /** Closed published FDI fields; digit-bearing text arrives as typed references. */
  field_segments?: Partial<
    Record<import('./fdi').FdiWordField, readonly TextSegment[]>
  >;
  fact_id?: string;
  series?: 'property_sales' | 'residential_unit_sales';
  year?: string;
  month?: string;
  caveat_keys?: string[];
  apportioned_from?: string;
  evidence_status?: 'observed' | 'inferred' | 'still_to_test';
  method_id?: string;
  geography_code?: string;
  identifier?: string;
  omit_mark?: boolean;
  omit_year?: boolean;
  /** Record-level source. Absent means the layer source. */
  source_id?: string;
  capex_fact_id?: string;
  jobs_fact_id?: string;
  deal_count_fact_id?: string;
  price_basis?: 'per_ft2' | 'per_m2';
  published_price_fact_id?: string;
  price_divisor?: string;
  lon_fact_id?: string;
  lat_fact_id?: string;
  /** Typed announced date. A date in `words` stays a plain word and is refused. */
  announced?: {
    referenceKind: 'calendar_year' | 'calendar_month' | 'calendar_date';
    value: string;
    recordId: string;
  };
  /** Visible name when it may hold a digit. Never the feature id. */
  name_segments?: readonly TextSegment[];
  /** The source's own Arabic name of the same row. Absent when the row publishes none. */
  name_ar?: readonly TextSegment[];
  filter?: FdiFilterValue;
  address?: { zone: string; street: string; building: string };
  /** Closed source geometry, mutually exclusive with position/path/ring. */
  geometry?: SourceGeometry;
  /** Supplied point. The browser does not place a feature that lacks one. */
  position?: readonly [number, number];
  /** Supplied line. */
  path?: readonly (readonly [number, number])[];
  /** Supplied polygon ring. */
  ring?: readonly (readonly [number, number])[];
}

export const NOT_RANKED_REASONS = [
  'below_ranking_floor',
  'no_denominator',
  'missing_input',
] as const;
export type GuidePosition = FcLegendClass | 'below' | 'above' | 'unscaled';

export type GuideRange = {
  /** Older guides supplied neither position. New guides supply both. */
  low_position?: GuidePosition;
  high_position?: GuidePosition;
  use_category: string;
  reason_key: 'range_published';
  low_fact_id: string;
  high_fact_id: string;
} & (
  | { price_basis: 'per_m2' }
  | {
      price_basis: 'per_ft2';
      published_low_fact_id: string;
      published_high_fact_id: string;
      price_divisor: string;
    }
);

export type GuideState =
  | GuideRange
  | {
      use_category: string;
      reason_key:
        'price_withheld' | 'no_price_for_this_use' | 'no_price_in_release';
    };

/** Lower first in both languages. Pair each limit only with its own original. */
export function guideLimits(range: GuideRange) {
  const converted = range.price_basis === 'per_ft2';
  return [
    {
      end: 'low',
      id: range.low_fact_id,
      published: converted ? range.published_low_fact_id : undefined,
    },
    {
      end: 'high',
      id: range.high_fact_id,
      published: converted ? range.published_high_fact_id : undefined,
    },
  ] as const;
}

export function guideSlots(range: GuideRange) {
  return guideLimits(range).flatMap(({ end, id, published }) => {
    const metric = 'guide_price_' + end;
    const main = { id, metric, main: true };
    return range.price_basis === 'per_ft2'
      ? [main, { id: published!, metric: metric + '_published', main: false }]
      : [main];
  });
}

export interface NotRankedZone {
  feature_id: string;
  geometry?: Extract<SourceGeometry, { type: 'Polygon' | 'MultiPolygon' }>;
  ring?: readonly (readonly [number, number])[];
  reason_key: (typeof NOT_RANKED_REASONS)[number] | 'no_single_price_here';
  /** Land only. The district owns the facts, feature_id selects one outline. */
  district_code?: string;
  available_uses?: readonly string[];
  use_states?: readonly GuideState[];
  name_segments: readonly TextSegment[];
  name_ar?: readonly TextSegment[];
}
export interface ClassBreak {
  class_id: FcLegendClass;
  fact_id: string;
}
export interface ClassBreakGroup {
  group_key: string | null;
  breaks: readonly ClassBreak[];
}
export const CLASSED_LAYER_KEYS = [
  'night_lights',
  'land_prices',
  'zone_electricity_growth',
] as const;

export interface LayerRequest {
  key: string;
  visible: boolean;
  source_chain_fact_id: string;
  source_id: string;
  features: LayerFeature[];
  not_ranked?: readonly NotRankedZone[];
  months?: string[];
  month?: string;
  area_reason?: 'NO_DATA' | 'multiple_municipalities';
  boundary_method?: string;
  boundaries?: Record<
    string,
    {
      source_id: string;
      sha256: string;
      name_ar: readonly TextSegment[];
    }
  >;
  class_breaks?: readonly ClassBreakGroup[];
  filled?: boolean;
  forced_type?: string;
}

export interface SplitChipInput {
  provenance: LayerProvenance;
  evidence_status: 'observed' | 'inferred' | 'still_to_test';
  source_id: string;
  year: string;
  categories: readonly (readonly TextSegment[])[];
  geography_code: string;
  source_geography: string;
  as_layer?: boolean;
}

export interface NightLegendInput {
  month: string;
  direction: string;
  class_id: string;
  unit: string;
  caveat_key: string;
  hide_acknowledgement?: boolean;
}

export interface FcCardField {
  key: string;
  text?: string;
  segments?: readonly TextSegment[];
}

export interface FcCompanyRow {
  feature_id: string;
  row_id: string;
  fields: readonly FcCardField[];
  wage_key?: string;
  identifier?: string;
  employee_count?: string;
  attached?: string;
}

/**
 * S3-T12 box 12: the card of one register company behind an establishment
 * point. The employee count is Synthetic and lives only in the Protected
 * `register_company_list`; a public_only release holds it as absent, with
 * its reason, and never as a zero (DAT-140).
 */
export const COMPANY_CARD_FIELDS = [
  'name_ar',
  'name_en',
  'establishment_type',
  'establishment_subtype',
  'legal_form',
  'business_type',
  'business_category',
  'classification',
  'registration_status',
  'registration_issue_date',
  'registration_expiry_date',
  'licence_status',
  'licence_issue_date',
  'licence_expiry_date',
  'branches',
  'municipality',
  'zone',
  'lon',
  'lat',
  'registration_number',
  'tax_registered',
  'tax_registration_number',
  'tax_classification_year',
  'tax_type',
  'capital_qar',
  'establishment_nationality',
  'street_number',
  'building_number',
  'establishment_type_ar',
  'establishment_subtype_ar',
  'legal_form_ar',
  'classification_ar',
  'registration_status_ar',
  'licence_status_ar',
  'municipality_ar',
  'district_en',
  'district_ar',
  'block_en',
  'block_ar',
  'establishment_nationality_ar',
  'registered_address',
  'event',
  'notice_expiration_date',
  'registered_cell',
  'source_id',
] as const;

// name_ar and name_en identify the company. Individual and owner names
// stay excluded even if a later contract adds one of these keys.
const COMPANY_PERSON_NAMES = [
  'person_name',
  'person_name_ar',
  'person_name_en',
  'owner_name',
  'owner_name_ar',
  'owner_name_en',
] as const;

export function isCompanyCardKey(key: unknown): key is CompanyCardField['key'] {
  return (
    !COMPANY_PERSON_NAMES.some((name) => name === key) &&
    COMPANY_CARD_FIELDS.some((name) => name === key)
  );
}

export const COMPANY_ABSENT_REASON = 'protected_not_in_public_release';
export interface CompanyEmployeeCount {
  state: 'absent';
  reason_key: typeof COMPANY_ABSENT_REASON;
}
/** Exactly a closed key and its typed segments; no bare text, nothing else. */
export interface CompanyCardField {
  key: (typeof COMPANY_CARD_FIELDS)[number];
  segments: readonly TextSegment[];
}
export interface CompanyCardRow {
  feature_id: string;
  row_id: string;
  fields: readonly CompanyCardField[];
  employee_count: CompanyEmployeeCount;
}

/** The ramp's direction list. The section union is this array's members. */
export const FC_DIRECTION_KEYS = DIRECTION_KEYS;
export type FcDirection = (typeof FC_DIRECTION_KEYS)[number];

/** The five legend class keys. A district count is not one of them. */
export const FC_LEGEND_CLASS_KEYS = [
  'band_low',
  'band_mid_low',
  'band_mid',
  'band_mid_high',
  'band_high',
] as const satisfies readonly (keyof typeof CLASS_RAMP)[];
export type FcLegendClass = (typeof FC_LEGEND_CLASS_KEYS)[number];

/** Screen notes the firms legend may show. Today one key. */
export const SCREEN_NOTE_KEYS = ['zone_without_district'] as const;
export type ScreenNoteKey = (typeof SCREEN_NOTE_KEYS)[number];

type SameMembers<Left, Right> = [Left] extends [Right]
  ? [Right] extends [Left]
    ? true
    : false
  : false;

const legendKeysMatchRamp: SameMembers<FcLegendClass, keyof typeof CLASS_RAMP> =
  true;
void legendKeysMatchRamp;

export interface FcFirmsSection {
  direction: FcDirection;
  companies: readonly FcCompanyRow[];
  coverage_note_keys: readonly ScreenNoteKey[];
  breaks: readonly { class_id: FcLegendClass; fact_id: string }[];
  no_data?: boolean;
}

export interface LayerPayload {
  withheld?: readonly { reason_key: string }[];
  layers: LayerRequest[];
  sources: AttributionSource[];
  gazetteer_points: string[];
  credits?: InvestmentCredits;
  fixture_hero?: 'public' | 'synthetic' | 'simulated';
  company_cards?: readonly CompanyCardRow[];
  company_search?: string;
  filter_key?: string;
  draw_boundaries?: boolean;
  frame_under_source?: boolean;
  omit_listings_note?: boolean;
  count_fact_ids?: string[];
  count_facts?: readonly { fact_id: string; year: string }[];
  count_without_fact?: boolean;
  filter_options?: {
    sector: readonly FdiFilterOption[];
    source_country: readonly FdiFilterOption[];
    period: readonly FdiFilterOption[];
    stated_location: readonly FdiFilterOption[];
  };
  split_chip?: SplitChipInput;
  night?: NightLegendInput;
  fc_firms?: FcFirmsSection;
  visitor_fact_id?: string;
  estimated_people_fact_id?: string;
  selected_feature_id?: string;
  address_numbers?: { zone: string; street: string; building: string };
}
