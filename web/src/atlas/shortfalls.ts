import type { StringKey } from '../i18n';
import type { groups } from '../journeys/opening/groups';

type QuestionKey = (typeof groups)[number][1][number];
type Shortfall = {
  /** Keep the existing question's sentence where it already names the gap. */
  words?: StringKey;
  /** Extra context beside a reviewed sentence, without changing its wording. */
  detail?: StringKey;
  /** Related evidence only. The page checks availability before offering it. */
  links: readonly QuestionKey[];
};

export const shortfalls = new Map<string, Shortfall>([
  [
    'licences_issued_cancelled',
    {
      words: 'atlas.later.licences_issued_cancelled',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  ['people_by_hour', { links: ['places_nearby', 'planned_rail'] }],
  [
    'site_check',
    {
      words: 'atlas.later.site_check',
      links: ['places_nearby', 'building_permits'],
    },
  ],
  [
    'pay_and_homes',
    {
      detail: 'atlas.coverage.pay_and_homes',
      links: [
        'national_pay',
        'residents_by_age',
        'licences',
        'foreign_projects',
      ],
    },
  ],
  [
    'place_ranking',
    {
      words: 'atlas.later.place_ranking',
      links: ['places_nearby', 'residents_by_age', 'planned_rail'],
    },
  ],
  [
    'area_change',
    {
      words: 'atlas.later.area_change',
      links: ['building_permits', 'electricity_growth'],
    },
  ],
  [
    'residents_by_age',
    {
      words: 'atlas.later.residents_by_age',
      links: ['municipality_ages', 'places_nearby', 'planned_rail'],
    },
  ],
  [
    'site_choice',
    {
      words: 'atlas.later.site_choice',
      links: ['residents_by_age', 'places_nearby', 'planned_rail'],
    },
  ],
  [
    'companies',
    {
      detail: 'atlas.coverage.companies',
      links: ['licences', 'foreign_projects'],
    },
  ],
  ['own_file', { links: ['places_nearby', 'building_permits'] }],
  ['tenders', { links: ['foreign_projects'] }],
  ['awards', { detail: 'atlas.coverage.awards', links: ['foreign_projects'] }],
  [
    'events',
    {
      detail: 'atlas.coverage.events',
      links: ['hotel_season', 'planned_rail'],
    },
  ],
  [
    'growth_signals',
    {
      words: 'atlas.later.growth_signals',
      links: ['electricity_growth', 'building_permits'],
    },
  ],
  [
    'places_nearby',
    {
      words: 'atlas.later.places_nearby',
      links: ['licences', 'planned_rail', 'health_centres'],
    },
  ],
  [
    'residents_per_place',
    {
      words: 'atlas.later.residents_per_place',
      links: ['places_nearby', 'residents_by_age', 'health_centres'],
    },
  ],
  [
    'licences',
    {
      words: 'atlas.later.licences',
      links: ['places_nearby', 'foreign_projects'],
    },
  ],
  [
    'licence_density',
    {
      words: 'atlas.later.licence_density',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  [
    'activity_profile',
    {
      words: 'atlas.later.activity_profile',
      links: ['licences', 'foreign_projects'],
    },
  ],
  [
    'setup_steps',
    {
      words: 'atlas.later.setup_steps',
      links: ['licences', 'foreign_projects'],
    },
  ],
  [
    'national_pay',
    {
      words: 'atlas.later.national_pay',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  [
    'citizens_by_sector',
    {
      words: 'atlas.later.citizens_by_sector',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  [
    'hotel_season',
    {
      words: 'atlas.later.hotel_season',
      links: ['places_nearby', 'planned_rail', 'foreign_projects'],
    },
  ],
  [
    'visitor_markets',
    {
      words: 'atlas.later.visitor_markets',
      links: ['hotel_season', 'planned_rail'],
    },
  ],
  [
    'imports_by_origin',
    {
      words: 'atlas.later.imports_by_origin',
      links: ['licences', 'foreign_projects'],
    },
  ],
  [
    'cost_shares',
    {
      words: 'atlas.later.cost_shares',
      links: ['hotel_season', 'electricity_growth'],
    },
  ],
  [
    'bank_credit',
    {
      words: 'atlas.later.bank_credit',
      links: ['foreign_projects', 'licences'],
    },
  ],
  [
    'sector_growth',
    {
      words: 'atlas.later.sector_growth',
      links: ['foreign_projects', 'licences'],
    },
  ],
  [
    'shared_reach',
    {
      words: 'atlas.later.shared_reach',
      links: ['places_nearby', 'planned_rail'],
    },
  ],
  [
    'empty_plots',
    {
      words: 'atlas.later.empty_plots',
      links: ['building_permits', 'land_prices'],
    },
  ],
  [
    'export_page',
    {
      words: 'atlas.later.export_page',
      links: ['licences', 'building_permits'],
    },
  ],
  [
    'sources_shown',
    {
      words: 'atlas.later.sources_shown',
      links: ['licences', 'building_permits'],
    },
  ],
  [
    'industrial_site',
    {
      words: 'atlas.later.industrial_site',
      links: ['electricity_growth', 'foreign_projects'],
    },
  ],
  [
    'import_gap',
    {
      words: 'atlas.later.import_gap',
      links: ['imports_by_origin', 'foreign_projects'],
    },
  ],
  [
    'trade_advantage',
    {
      words: 'atlas.later.trade_advantage',
      links: ['foreign_projects', 'imports_by_origin'],
    },
  ],
  [
    'outlook',
    { words: 'atlas.later.outlook', links: ['hotel_season', 'planned_rail'] },
  ],
  [
    'growth_split',
    {
      words: 'atlas.later.growth_split',
      links: ['licences', 'foreign_projects'],
    },
  ],
  [
    'break_even',
    {
      words: 'atlas.later.break_even',
      links: ['places_nearby', 'licences', 'building_permits'],
    },
  ],
  [
    'revenue_range',
    {
      words: 'atlas.later.revenue_range',
      links: ['places_nearby', 'licences', 'building_permits'],
    },
  ],
  [
    'training_gap',
    {
      words: 'atlas.later.training_gap',
      links: ['licences', 'foreign_projects'],
    },
  ],
  [
    'utility_capacity',
    { words: 'atlas.later.utility_capacity', links: ['electricity_growth'] },
  ],
  [
    'household_purchases',
    {
      words: 'atlas.later.household_purchases',
      links: ['residents_by_age', 'places_nearby', 'building_permits'],
    },
  ],
  [
    'company_revenue',
    {
      words: 'atlas.later.company_revenue',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  [
    'health_cover',
    { words: 'atlas.later.health_cover', links: ['health_centres'] },
  ],
  [
    'hiring',
    {
      words: 'atlas.later.hiring',
      links: ['licences', 'places_nearby', 'foreign_projects'],
    },
  ],
  [
    'plots_for_sale',
    {
      words: 'atlas.later.plots_for_sale',
      links: ['land_prices', 'sale_prices'],
    },
  ],
  [
    'activity_fit',
    {
      words: 'atlas.later.activity_fit',
      links: ['places_nearby', 'licences', 'building_permits'],
    },
  ],
  [
    'reach_drive',
    {
      detail: 'atlas.coverage.reach_drive',
      links: ['places_nearby', 'planned_rail'],
    },
  ],
  [
    'route_time',
    {
      detail: 'atlas.coverage.route_time',
      links: ['places_nearby', 'planned_rail'],
    },
  ],
  [
    'trips_by_origin',
    {
      detail: 'atlas.coverage.trips_by_origin',
      links: ['places_nearby', 'planned_rail'],
    },
  ],
  [
    'rents',
    { detail: 'atlas.coverage.rents', links: ['land_prices', 'sale_prices'] },
  ],
  [
    'school_seats',
    {
      detail: 'atlas.coverage.school_seats',
      links: ['residents_by_age', 'planned_rail'],
    },
  ],
  [
    'next_test',
    { detail: 'atlas.coverage.next_test', links: ['places_nearby'] },
  ],
  ['verdict', { links: ['licences', 'foreign_projects'] }],
  ['withheld_figure', { links: ['building_permits'] }],
]);
