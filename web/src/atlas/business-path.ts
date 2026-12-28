import type { StringKey } from '../i18n';
import type { Asked } from '../journeys/answer/contract';
import { nextKeys, served } from '../journeys/answer/questions';
import type { groups } from '../journeys/opening/groups';
import { examples, hasDestination } from '../journeys/opening/routes';

export type BusinessTopic = (typeof groups)[number][0];
type QuestionKey = (typeof groups)[number][1][number];

// These are questions worth asking for each topic. Whether a question can
// actually be answered belongs to the page's bindings.
const topics = {
  'opening.market': ['imports_by_origin', 'licences', 'foreign_projects'],
  'opening.branch': ['places_nearby', 'residents_by_age', 'land_prices'],
  'opening.shop': ['places_nearby', 'land_prices', 'sale_prices'],
  'opening.selling': ['licences', 'foreign_projects', 'building_permits'],
  'opening.factory': [
    'electricity_growth',
    'building_permits',
    'foreign_projects',
  ],
  'opening.transport': ['planned_rail', 'land_prices'],
  'opening.healthcare': ['health_centres', 'residents_by_age', 'planned_rail'],
  'opening.education': ['residents_by_age', 'planned_rail', 'building_permits'],
  'opening.property': ['building_permits', 'land_prices', 'sale_prices'],
  'opening.hotels': ['hotel_season', 'planned_rail', 'places_nearby'],
  'opening.banking': ['sale_prices', 'foreign_projects'],
  'opening.investing': ['foreign_projects', 'building_permits', 'licences'],
  'opening.client': ['foreign_projects', 'building_permits'],
  'opening.jobs': ['licences', 'foreign_projects'],
  'opening.advertising': ['planned_rail', 'places_nearby'],
} as const satisfies Record<BusinessTopic, readonly QuestionKey[]>;

// A business the visitor names or corrects takes precedence over the topic
// that opened the conversation. A shared question alone implies no trade.
const businesses = new Map<string, BusinessTopic>([
  ['medical', 'opening.market'],
  ['food_shop', 'opening.shop'],
  ['shop', 'opening.shop'],
  ['cafe', 'opening.shop'],
  ['restaurant', 'opening.shop'],
  ['bakery', 'opening.shop'],
  ['showroom', 'opening.shop'],
  ['hotel', 'opening.hotels'],
  ['factory', 'opening.factory'],
  ['carpentry', 'opening.factory'],
  ['depot', 'opening.transport'],
  ['delivery', 'opening.transport'],
  ['pharmacy', 'opening.healthcare'],
  ['clinic', 'opening.healthcare'],
  ['dental', 'opening.healthcare'],
  ['physiotherapy', 'opening.healthcare'],
  ['nursery', 'opening.education'],
  ['school', 'opening.education'],
  ['recruitment', 'opening.jobs'],
]);

export function planOf(asked: Asked, topic?: BusinessTopic) {
  // A value carried into a freshly pressed plan is still on the reading
  // line. It must not select the former plan. A later correction can.
  if (asked.topic && asked.values.business === asked.carriedBusiness)
    return asked.topic;
  return businesses.get(asked.values.business ?? '') ?? topic;
}
export function industrialGuide(asked: Asked, topic?: BusinessTopic) {
  return (
    asked.key === 'land_prices' && planOf(asked, topic) === 'opening.factory'
  );
}

export function businessPath(
  asked: Asked,
  topic?: BusinessTopic,
  available: (key: string) => boolean = hasDestination,
) {
  const context =
    planOf(asked, topic) ??
    (asked.key === 'hotel_season' ? 'opening.hotels' : undefined);
  const medicalLicences =
    asked.key === 'licences' && context === 'opening.market';
  const checks: Record<string, StringKey> = {
    licences: medicalLicences
      ? 'atlas.check.market'
      : 'market.sheet.checkLicence',
    licences_issued_cancelled: 'market.sheet.checkLicence',
    national_pay: 'market.sheet.checkPay',
    municipality_ages: 'market.sheet.checkAges',
  };
  const check: StringKey = context
    ? (`atlas.check.${context.slice('opening.'.length)}` as StringKey)
    : 'atlas.check.scope';
  const related = [
    'licences',
    'licences_issued_cancelled',
    'residents_by_age',
    'pay_and_homes',
    'municipality_ages',
    'national_pay',
  ];
  const candidates = new Set([
    ...(medicalLicences
      ? ['licences_issued_cancelled', 'foreign_projects']
      : related.includes(asked.key)
        ? nextKeys(asked.key)
        : []),
    ...(asked.key === 'people_by_hour'
      ? ['places_nearby', 'planned_rail']
      : []),
    ...(context === 'opening.shop' && asked.key === 'places_nearby'
      ? ['licences']
      : []),
    ...(context ? topics[context] : []),
    ...nextKeys(asked.key),
    ...examples,
  ]);
  candidates.delete(asked.key);
  // A neutral place card has no hotel plan. Do not add one as a filler.
  if (!context) candidates.delete('hotel_season');
  if (context === 'opening.factory') candidates.delete('land_prices');
  const next = [...candidates]
    .filter(available)
    .slice(0, served(asked.key) ? 2 : 1);
  return {
    check: Object.hasOwn(checks, asked.key) ? checks[asked.key]! : check,
    next,
  };
}
