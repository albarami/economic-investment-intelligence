import { text, type Language, type StringKey } from '../i18n';
import type { Resolution, SourceMetadata } from './types';

type Method =
  | Extract<StringKey, `pick.method.${string}`>
  | 'drawer.estimate'
  | 'drawer.apportion'
  | 'layers.guide.method';
type Ready = Extract<Resolution, { status: 'ready' }>;

// The metric selects the explanation. A table can support several calculations.
const methods: Readonly<Record<string, Method>> = {
  electricity_growth_class: 'pick.method.power',
  ranked_ratio: 'pick.method.power',
  night_lights_radiance: 'pick.method.areaLight',
  radiance_class: 'pick.method.light',
  population_grid_people: 'pick.method.grid',
  venue_busyness_index: 'pick.method.busy',
  district_sale: 'pick.method.sale',
  district_sale_count: 'pick.method.deals',
  guide_price_class: 'pick.method.guide',
  guide_price_low: 'pick.method.guide',
  guide_price_high: 'pick.method.guide',
  guide_price_published: 'pick.method.guide',
  guide_price_low_published: 'pick.method.guide',
  guide_price_high_published: 'pick.method.guide',
  building_permits: 'pick.method.permits',
  municipality_permit_documents: 'pick.method.permits',
  place_listing: 'pick.method.directory',
  listed_place_count: 'pick.method.listed',
  places_in_reach: 'pick.method.places_in_reach',
  place_distance_metres: 'pick.method.straight_line_distance',
  place_straight_distance: 'pick.method.straight_line_distance',
  centre_distance: 'pick.method.straight_line_distance',
  station_distance: 'pick.method.straight_line_distance',
  centres_in_radius: 'pick.method.centres_in_radius',
  rail_feature: 'pick.method.rail',
  health_centre_name: 'pick.method.health',
  permitted_use: 'pick.method.zoning',
  poi_category: 'pick.method.commercial',
  address_zone: 'pick.method.address',
  address_street: 'pick.method.address',
  address_building: 'pick.method.address',
  parcel_area: 'pick.method.parcel',
  plot_state: 'pick.method.parcel',
  landmark_name: 'pick.method.landmark',
  register_company_name: 'pick.method.published_figure',
  register_company_point: 'pick.method.establishment',
  firms_per_tower: 'pick.method.towers',
  fdi_capex: 'pick.method.announced',
  fdi_jobs: 'pick.method.announced',
  fdi_sector: 'pick.method.investment',
  fdi_source_country: 'pick.method.investment',
  fdi_period: 'pick.method.investment',
  fdi_location: 'pick.method.investment',
  fdi_company: 'pick.method.investment',
  fdi_field: 'pick.method.investment',
  fdi_sub_sector: 'pick.method.investment',
  fdi_function: 'pick.method.investment',
  fdi_project_type: 'pick.method.investment',
  fdi_announced: 'pick.method.investment',
  municipality_licences_active: 'pick.method.licences_added',
  customs_import_qar: 'pick.method.imports',
  customs_import_million: 'pick.method.millions',
  active_count: 'pick.method.published_figure',
  issued_count: 'pick.method.issuedMonth',
  issued_total: 'pick.method.issuedTotal',
  cancelled_count: 'pick.method.cancelledMonth',
  cancelled_total: 'pick.method.cancelledTotal',
  cancelled_without_bulk: 'pick.method.withoutBulk',
  residents_count: 'pick.method.residentsCount',
  residents_share: 'pick.method.residentsShare',
  pay_monthly_mean: 'pick.method.monthlyMean',
  pay_paid_workers: 'pick.method.paidWorkers',
  transit_users: 'pick.method.transitMonth',
  transit_users_year: 'pick.method.transitYear',
  transit_users_change: 'pick.method.transitChange',
  size_establishments: 'pick.method.surveySites',
  size_employees: 'pick.method.surveyEmployees',
  size_establishments_share: 'pick.method.surveySiteShare',
  size_employees_share: 'pick.method.surveyEmployeeShare',
  size_employees_per_establishment: 'pick.method.surveyMean',
  venue_visits: 'pick.method.patientVisits',
  venue_visits_change: 'pick.method.patientVisitsChange',
  facilities: 'pick.method.published_figure',
  hotel_adr: 'pick.method.published_figure',
  hotel_occupancy: 'pick.method.published_figure',
  hotel_revpar: 'pick.method.published_figure',
  census_residents: 'pick.method.published_figure',
  district_residents: 'pick.method.published_figure',
  municipality_residents: 'pick.method.published_figure',
  parcel_date: 'pick.method.published_figure',
  building_height_pairs: 'pick.method.pairs',
  building_height_mean_signed_error: 'pick.method.signed',
  building_height_mean_abs_error: 'pick.method.absolute',
  building_height_median_abs_error: 'pick.method.medianError',
};

export function allocationMethod(metric: string): Method {
  return metric === 'building_permits' ? 'drawer.estimate' : 'drawer.apportion';
}

export function methodOf(
  { binding: { metricKey, fact, qualifiers }, lineage }: Ready,
  conversion = false,
  layer?: string,
): Method | undefined {
  if (layer === 'fdi_projects') return 'pick.method.investment';
  if (layer === 'land_prices') return 'pick.method.guideLayer';
  if (layer === 'property_prices') return 'pick.method.saleLayer';
  if (layer === 'construction_pipeline') return 'pick.method.permits';
  if (fact.geography.apportioned_from) return allocationMethod(metricKey);
  if (conversion) return 'layers.guide.method';
  if (
    metricKey === 'guide_price_class' ||
    metricKey === 'guide_price_low' ||
    metricKey === 'guide_price_high'
  ) {
    if (fact.caveat_keys.includes('calculated')) return 'pick.method.convert';
  }
  // The point service uses published_figure as its default, even for sale
  // medians and converted guides. Their metric is more specific.
  if (lineage.methodKey === 'zone_electricity') return 'pick.method.power';
  if (lineage.methodKey && lineage.methodKey !== 'published_figure')
    return `pick.method.${lineage.methodKey}`;
  if (metricKey === 'venue_visits' || metricKey === 'venue_visits_change') {
    const visitors = qualifiers?.indicator === 'visitors';
    if (metricKey === 'venue_visits')
      return visitors
        ? 'pick.method.museumVisitors'
        : 'pick.method.patientVisits';
    return visitors
      ? 'pick.method.museumVisitorsChange'
      : 'pick.method.patientVisitsChange';
  }
  if (Object.hasOwn(methods, metricKey)) return methods[metricKey];
  return undefined;
}

const services = new Map<string, readonly [string, StringKey]>([
  ['gis_municipalities', ['MunicipalityA', 'drawer.municipalAreas']],
  ['gis_districts', ['DistrictsAr', 'drawer.districtAreas']],
  ['gis_locator', ['QARS_Custom_Locator', 'drawer.locator']],
  ['gis_imagery_history', ['gis_imagery_history', 'drawer.imagery']],
  ['gis_landmarks', ['Landmarks', 'layers.name.landmarks']],
  ['gis_zoning', ['Zoning', 'layers.name.zoning']],
  ['gis_address', ['QARS', 'drawer.address']],
  ['gis_poi_comm', ['POIs_COMM', 'drawer.commercial']],
  ['gis_phcc', ['PHCC_LOCATION_2026', 'drawer.centres']],
  ['gis_rail', ['QRAIL_NO_OPERATION', 'drawer.rail']],
  ['gis_parcels', ['CadastrePlots', 'drawer.plots']],
  ['gis_land_price', ['LandPricing2026', 'drawer.land']],
  ['gis_boundaries', ['ZonesA', 'drawer.boundaries']],
  ['gis_context', ['ROADFlowlnA', 'drawer.roads']],
]);
const pages = new Map<string, StringKey>([
  ['bldg_ovt', 'drawer.footprints'],
  ['landmark_heights', 'drawer.landmark'],
  ['bldg_3dglobfp', 'drawer.heights'],
  ['bldg_wsf3d', 'drawer.heights'],
]);

type Publication = Pick<SourceMetadata, 'sourceId' | 'datasetOrPage'>;

export function datasetTitle({ sourceId, datasetOrPage: title }: Publication) {
  // Only the registered Buildings title has interchangeable file parts.
  if (sourceId.split('/')[0] === 'bldg_ovt')
    return title.replace(
      /^(Overture Buildings, release \d{4}-\d{2}-\d{2}\.\d+)(?:, part \d{5}| \(national building inventory and gazetteer\))$/,
      '$1',
    );
  return title;
}

export function datasetName(language: Language, source: Publication) {
  const title = datasetTitle(source);
  const [parent] = source.sourceId.split('/');
  const service = services.get(parent!);
  if (service && title === service[0]) return text(language, service[1]);
  if (/^https?:\/\//i.test(title))
    return text(language, pages.get(parent!) ?? 'drawer.publication');
  return title;
}

const licenceWords = new Map<string, StringKey>([
  ['not_stated', 'drawer.noLicence'],
  ['none-stated', 'drawer.noLicence'],
  ['proprietary', 'drawer.restricted'],
  ...[
    'owner_decision',
    'dataset',
    'portal_terms',
    'provider_terms',
    'publisher-terms',
    'portal-terms',
    'other',
    'pending',
    'unconfirmed',
    'NASA-guidance',
    'publisher terms; owner decision 0026',
  ].map((value) => [value, 'drawer.checkTerms'] as const),
]);
export function licenceWord(value: string) {
  return licenceWords.get(value);
}

export function licenceName(language: Language, value: string) {
  if (value === 'ODbL' || value === 'ODbL-1.0')
    return 'Open Database License 1.0';
  if (value === 'CC-BY-4.0') return 'Creative Commons Attribution 4.0';
  if (value === 'Apache-2.0') return 'Apache License 2.0';
  if (value === 'cc-by-igo') return 'CC BY-IGO';
  const key = licenceWord(value);
  return key ? text(language, key) : value;
}
