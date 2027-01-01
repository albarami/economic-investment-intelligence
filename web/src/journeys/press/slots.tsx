/**
 * The parts of the card of a chosen place, as rows. The card and the
 * comparison show the same rows: published words and figures with their year
 * or date, the geography of each in words, and the source. Nothing here adds,
 * divides, ranks, rounds or compares a figure, and the order is the service's.
 */
import type { ReactElement } from 'react';
import type {
  Gap,
  Listing,
  Slot,
  PriceGround,
  PriceRange,
} from '../../api/point-context';
import { datasetName } from '../../facts/source-words';
import { FactChip, type ReferenceKind } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { figureSources } from '../../facts/SourceChainDrawer';
import type { Fact, SourceMetadata } from '../../facts/types';
import { text, type Language, type StringKey } from '../../i18n';
import { permittedUse } from '../../stage/layers/permitted-use';
import { GuideLimits } from '../../stage/layers/GuideCases';
import { GuideUse } from '../../stage/layers/ClassLegend';
import {
  nameMark,
  pageName,
  PlainRun,
  SegmentText,
} from '../../stage/layers/Segments';
import type { TextSegment } from '../../stage/layers/payload';

export interface Show {
  language: Language;
  /** The chains of this place's own answer, never the page's. */
  registry: FactRegistry;
  onOpen: (factId: string, from?: FactRegistry) => void;
  /** Asks the same place again, where a part is still being prepared. */
  onAgain?: () => void;
  onPrices?: () => void;
}

/** Words or chips; a number never stands here outside a Fact chip. */
export type Shown = ReactElement | string | null;

export interface Row {
  id: string;
  label: Shown;
  value: Shown;
  /** A sentence of this place alone: the other place has no such row. */
  own?: boolean;
}

export interface Part {
  key: Slot['key'];
  /** What the part is, and what it is not. */
  notes: readonly StringKey[];
  rows: readonly Row[];
  sources: readonly SourceMetadata[];
  /** True when the part gives nothing at this spot. */
  empty: boolean;
}

/** A published word. A numeral in it stays one opaque run of its source. */
export function Words({
  value,
  id,
  language,
}: {
  value: string;
  id: string;
  language: Language;
}) {
  return /\p{Nd}/u.test(value) ? (
    <FactChip
      variant="reference"
      kind="published_text"
      value={value}
      recordId={id}
      language={language}
    />
  ) : (
    <PlainRun value={value} language={language} />
  );
}

function Figure({ fact, show }: { fact: Fact; show: Show }) {
  return (
    <FactChip
      variant="value"
      size="standard"
      factId={fact.fact_id}
      registry={show.registry}
      language={show.language}
      onOpen={(id) => show.onOpen(id, show.registry)}
    />
  );
}

const PERIODS: readonly (readonly [RegExp, ReferenceKind])[] = [
  [/^\p{Nd}+$/u, 'calendar_year'],
  [/^\p{Nd}+-\p{Nd}+$/u, 'calendar_month'],
  [/^\p{Nd}+-\p{Nd}+-\p{Nd}+$/u, 'calendar_date'],
];

/** The year, month or date that the Fact itself holds; it opens the source. */
function Period({
  fact,
  show,
  period = fact.period,
}: {
  fact: Fact;
  show: Show;
  period?: string;
}) {
  const kind = PERIODS.find(([shape]) => shape.test(period))?.[1];
  if (!kind || show.registry.resolve(fact.fact_id).status !== 'ready')
    return null;
  return (
    <FactChip
      variant="reference"
      kind={kind}
      value={period}
      recordId={fact.fact_id}
      language={show.language}
      factId={fact.fact_id}
      onOpen={(id) => show.onOpen(id, show.registry)}
    />
  );
}

/** A figure with its own year or date, and its geography in words. */
function measured(fact: Fact, show: Show, where?: string): ReactElement {
  return (
    <>
      <Figure fact={fact} show={show} />
      <Period fact={fact} show={show} />
      {where ? <span className="place-where">{where}</span> : null}
    </>
  );
}

type Name = readonly TextSegment[];

function PublishedName({
  name,
  nameAr,
  language,
}: {
  name: Name;
  nameAr?: Name;
  language: Language;
}) {
  return (
    <bdi {...nameMark(language, nameAr)}>
      <SegmentText
        language={language}
        segments={pageName(language, name, nameAr) ?? []}
      />
    </bdi>
  );
}

/** Each gap in its own words; one still being prepared can be asked again. */
function GapWords({ gap, show }: { gap: Gap; show: Show }) {
  return (
    <span data-gap={gap.reason} data-gap-state={gap.state}>
      {text(show.language, `pick.gap.${gap.reason}`)}
      {gap.reason === 'range_published' && show.onPrices && (
        <button
          type="button"
          data-action="place-prices"
          onClick={show.onPrices}
        >
          {text(show.language, 'pick.pricesMap')}
        </button>
      )}
      {gap.state === 'preparing' && show.onAgain ? (
        <button type="button" data-action="place-again" onClick={show.onAgain}>
          {text(show.language, 'pick.again')}
        </button>
      ) : null}
    </span>
  );
}

function gapRow(id: string, label: Shown, gap: Gap, show: Show): Row {
  return { id, label, value: <GapWords gap={gap} show={show} />, own: true };
}

/** A listing of a directory: its published kind and name, and no tenant. */
function listingRow(id: string, listing: Listing, show: Show): Row {
  const { language } = show;
  return {
    id: `${id}.${listing.table}.${listing.key}`,
    label: (
      <>
        <PublishedName
          name={listing.name}
          nameAr={listing.nameAr}
          language={language}
        />
        <span className="place-kind">
          <SegmentText language={language} segments={listing.kind} />
        </span>
      </>
    ),
    value: listing.distance
      ? measured(listing.distance, show, text(language, 'pick.straight'))
      : null,
    own: true,
  };
}

/** The published name of the district or municipality that holds the spot. */
function named(
  id: string,
  area: { name: Name; nameAr?: Name },
  language: Language,
): Row {
  return {
    id: `${id}.name`,
    label: null,
    value: (
      <strong className="place-area">
        <PublishedName
          name={area.name}
          nameAr={area.nameAr}
          language={language}
        />
      </strong>
    ),
    own: true,
  };
}

function RangePrice({
  item,
  show,
  where,
}: {
  item: PriceRange;
  show: Show;
  where?: string;
}) {
  const { language, registry } = show;
  const limits = item.limits.map(({ end, fact, published }) => ({
    end,
    id: fact.fact_id,
    published: published?.fact_id,
  }));
  // A transport failure can withhold one proof. Keep the pair indivisible.
  if (
    limits.some(
      ({ id, published }) =>
        registry.resolve(id).status !== 'ready' ||
        (published && registry.resolve(published).status !== 'ready'),
    )
  )
    return <>{text(language, 'drawer.missing')}</>;
  return (
    <>
      <strong>{text(language, 'layers.guide.range')}</strong>
      <Period fact={item.limits[0].fact} show={show} />
      {where && <span className="place-where">{where}</span>}
      <GuideLimits
        limits={limits}
        language={language}
        registry={registry}
        table
        onOpen={(id) => show.onOpen(id, registry)}
      />
    </>
  );
}

function priceRows(
  ground: PriceGround,
  cardKey: string | undefined,
  show: Show,
): Row[] {
  const { language } = show;
  const where = text(language, 'pick.district.where');
  const price = text(language, 'pick.district.price');
  const id = 'district.0';
  const rows: Row[] = [];
  const same = ground.district?.key === cardKey;
  if (ground.prices.gap)
    rows.push(gapRow(`${id}.price`, price, ground.prices.gap, show));
  const prices = [...ground.prices.items, ...(ground.prices.ranges ?? [])];
  for (const item of prices)
    rows.push({
      id: `${id}.price.${item.use}.${item.basis}`,
      label: (
        <>
          {price}
          <span className="place-kind">
            <GuideUse name={item.use} language={language} />
          </span>
        </>
      ),
      value:
        'limits' in item ? (
          <RangePrice
            item={item}
            show={show}
            where={same ? where : undefined}
          />
        ) : (
          <>
            {measured(item.fact, show, same ? where : undefined)}
            {item.published ? (
              <span className="place-also">
                {text(language, 'pick.district.published')}{' '}
                <Figure fact={item.published} show={show} />
              </span>
            ) : null}
          </>
        ),
    });
  // Said once: by the gap when no price is left, else beside the good ones.
  if (ground.prices.withheld && !ground.prices.gap)
    rows.push({
      id: `${id}.price.withheld`,
      label: price,
      value: text(language, 'pick.plot.withheld'),
      own: true,
    });

  const sentence = (
    key: 'pick.district.priceFor' | 'pick.district.disagree',
    district: PriceGround['disagree'][number],
  ) => {
    const [before, after] = text(language, key).split('{district}');
    rows.push({
      id: key + '.' + district.key,
      label: null,
      own: true,
      value: (
        <>
          {before}
          <PublishedName
            name={district.name}
            nameAr={district.nameAr}
            language={language}
          />
          {after}
        </>
      ),
    });
  };
  if (prices.length && ground.district && !same)
    sentence('pick.district.priceFor', ground.district);
  for (const district of ground.disagree)
    sentence('pick.district.disagree', district);
  return rows;
}

function districtRows(
  slot: Extract<Slot, { key: 'district' }>,
  show: Show,
): Row[] {
  const { language } = show;
  const where = text(language, 'pick.district.where');
  const guide = priceRows(slot.ground, slot.areas[0]?.key, show);
  if (!slot.areas.length) return guide;
  return slot.areas.flatMap((area, index) => {
    const id = `district.${index}`;
    const sales = text(language, 'pick.district.sales');
    const residents = text(language, 'pick.district.residents');
    const rows: Row[] = [named(id, area, language)];
    if (index === 0) rows.push(...guide);
    if (area.sales.gap)
      rows.push(gapRow(`${id}.sale`, sales, area.sales.gap, show));
    for (const item of area.sales.items)
      rows.push({
        id: `${id}.sale.${item.type}`,
        label: (
          <>
            {sales}
            <span className="place-kind">
              <Words value={item.type} id={item.type} language={language} />
            </span>
          </>
        ),
        value: (
          <>
            <Figure fact={item.count} show={show} />
            <span className="place-also">
              {text(language, 'pick.district.median')}{' '}
              {measured(item.median, show, where)}
            </span>
          </>
        ),
      });
    if (area.residents.gap)
      rows.push(gapRow(`${id}.residents`, residents, area.residents.gap, show));
    area.residents.items.forEach((fact, place) =>
      rows.push({
        id: `${id}.residents.${place}`,
        label: residents,
        value: measured(
          fact,
          show,
          area.residents.geography === 'zone'
            ? text(language, 'pick.district.zone')
            : where,
        ),
      }),
    );
    return rows;
  });
}

function municipalityRows(
  slot: Extract<Slot, { key: 'municipality' }>,
  show: Show,
): Row[] {
  const { language } = show;
  const where = text(language, 'pick.municipality.where');
  return slot.areas.flatMap((area, index) => {
    const id = `municipality.${index}`;
    const licences = text(language, 'pick.municipality.licences');
    const residents = text(language, 'pick.municipality.residents');
    const rows: Row[] = [named(id, area, language)];
    if (area.licences.gap)
      rows.push(gapRow(`${id}.licences`, licences, area.licences.gap, show));
    if (area.licences.fact)
      rows.push({
        id: `${id}.licences.held`,
        label: licences,
        value: measured(area.licences.fact, show, where),
      });
    if (area.permits.gap)
      rows.push(
        gapRow(
          `${id}.permits`,
          text(language, 'pick.permit.building_permit'),
          area.permits.gap,
          show,
        ),
      );
    for (const item of area.permits.items)
      rows.push({
        id: `${id}.permits.${item.document}.${item.permit}`,
        label: (
          <>
            {text(language, `pick.permit.${item.document}`)}
            {item.permit === 'all' ? null : (
              <span className="place-kind">
                <Words
                  value={item.permit}
                  id={item.permit}
                  language={language}
                />
              </span>
            )}
          </>
        ),
        value: measured(item.fact, show, where),
      });
    if (area.residents.gap)
      rows.push(gapRow(`${id}.residents`, residents, area.residents.gap, show));
    if (area.residents.fact)
      rows.push({
        id: `${id}.residents.held`,
        label: residents,
        value: measured(area.residents.fact, show, where),
      });
    return rows;
  });
}

const ZONING_WORDS = [
  ['zoningCode', 'pick.zoning.code'],
  ['permittedUse', 'pick.zoning.use'],
  ['heightRule', 'pick.zoning.height'],
  ['setbackRule', 'pick.zoning.setback'],
] as const;

/** The zone name belongs in its own cell when two places are compared.
 * Electricity is credited from the verified figure, never from the outline. */
function zonePart(slot: Extract<Slot, { key: 'multiple' }>, show: Show): Part {
  const { language, registry } = show;
  const rows: Row[] = [];
  const sources = new Map<string, SourceMetadata>();
  const { zone } = slot;
  if (zone.state !== 'ok')
    rows.push({
      id: 'multiple.gap',
      label: null,
      own: true,
      value: text(language, `pick.zone.${zone.state}`),
    });
  if (zone.sharedEdge)
    rows.push({
      id: 'multiple.border',
      label: null,
      own: true,
      value: text(language, 'pick.zone.border'),
    });
  slot.items.forEach((item, index) => {
    const { outline, fact } = item;
    let reading: Shown;
    if (!fact) reading = text(language, `layers.not_ranked.${item.reason}`);
    else {
      const chain = registry.resolve(fact.fact_id);
      if (chain.status !== 'ready') reading = text(language, 'drawer.missing');
      else {
        for (const source of figureSources(chain))
          sources.set(source.sourceId, source);
        reading = (
          <>
            <Figure fact={fact} show={show} />
            <bdi dir="ltr" className="place-years">
              <Period fact={fact} show={show} period={String(item.before)} />
              {' – '}
              <Period fact={fact} show={show} period={String(item.after)} />
            </bdi>
          </>
        );
      }
    }
    rows.push({
      id: `multiple.${index}`,
      label: text(language, 'pick.zone.whole'),
      value: (
        <>
          <span className="place-near">
            <PublishedName
              name={outline.name}
              nameAr={outline.nameAr}
              language={language}
            />
          </span>
          {reading}
        </>
      ),
    });
  });
  return {
    key: slot.key,
    rows,
    sources: [...sources.values()],
    notes: sources.size ? ['pick.method.zone_electricity'] : [],
    empty: zone.state !== 'ok',
  };
}

function rowsOf(slot: Exclude<Slot, { key: 'multiple' }>, show: Show): Row[] {
  const { language } = show;
  const straight = text(language, 'pick.straight');
  switch (slot.key) {
    case 'building':
      return slot.listings.map((listing) =>
        listingRow('building', listing, show),
      );
    case 'plot':
      return slot.items.flatMap((item, index) =>
        (
          [
            ['area', 'pick.plot.area'],
            ['start', 'pick.plot.start'],
            ['end', 'pick.plot.end'],
          ] as const
        ).flatMap(([field, label]) => {
          const fact = item[field];
          return fact
            ? [
                {
                  id: `plot.${index}.${field}`,
                  label: text(language, label),
                  value: measured(fact, show),
                },
              ]
            : [];
        }),
      );
    case 'zoning':
      return slot.items.flatMap((item, index) => [
        ...ZONING_WORDS.flatMap(([field, label]) => {
          const value =
            field === 'zoningCode'
              ? item.words[field]
              : permittedUse(item.words[field], language)?.value;
          return value
            ? [
                {
                  id: `zoning.${index}.${field}`,
                  label: text(language, label),
                  value: (
                    <Words
                      value={value}
                      id={item.fact.fact_id}
                      language={language}
                    />
                  ),
                },
              ]
            : [];
        }),
        {
          id: `zoning.${index}.record`,
          label: text(language, 'pick.zoning.record'),
          value: <Figure fact={item.fact} show={show} />,
        },
      ]);
    case 'places':
      return [
        ...slot.counts.map(({ table, fact }) => ({
          id: `places.count.${table}`,
          label: (
            <>
              {text(language, 'pick.places.count')}
              <span className="place-kind">
                <Directory fact={fact} show={show} />
              </span>
            </>
          ),
          value: measured(fact, show),
        })),
        ...slot.items.map((listing) => listingRow('places', listing, show)),
      ];
    case 'district':
      return districtRows(slot, show);
    case 'nearest':
    case 'station':
      return slot.facts.map((fact, index) => {
        const own = slot.names[index];
        return {
          id: `${slot.key}.${index}`,
          label: text(language, `pick.${slot.key}.line`),
          // Two places are compared row by row, each with its own nearest one.
          value: (
            <>
              {own ? (
                <span className="place-near">
                  <PublishedName {...own} language={language} />
                </span>
              ) : null}
              {measured(fact, show, straight)}
            </>
          ),
        };
      });
    case 'municipality':
      return municipalityRows(slot, show);
  }
}

/** The directory of a count, by the name that its own source chain gives. */
function Directory({ fact, show }: { fact: Fact; show: Show }) {
  const chain = show.registry.resolve(fact.fact_id);
  const source = chain.status === 'ready' ? chain.sources[0] : undefined;
  return source ? (
    <Words
      value={datasetName(show.language, source)}
      id={source.sourceId}
      language={show.language}
    />
  ) : null;
}

/** What a part is and is not; the same words stand for either place. */
function notesOf(slot: Slot): StringKey[] {
  switch (slot.key) {
    case 'building':
      return slot.listings.length ? ['pick.building.listed'] : [];
    case 'zoning':
      return slot.gap ? [] : ['pick.zoning.note'];
    case 'places':
      return [
        'pick.places.note',
        ...(slot.items.length ? (['pick.places.nearest'] as const) : []),
      ];
    case 'district':
      return slot.areas.some((area) => area.sales.items.length)
        ? ['layers.sales.scope']
        : [];
    case 'station':
      return slot.gap ? [] : ['pick.station.planned'];
    default:
      return [];
  }
}

/** One part of the card, from the slot as the service sent it. */
export function partOf(slot: Slot, show: Show): Part {
  if (slot.key === 'multiple') return zonePart(slot, show);
  const line = (id: string, key: StringKey): Row => ({
    id: `${slot.key}.${id}`,
    label: null,
    value: text(show.language, key),
    own: true,
  });
  const rows = rowsOf(slot, show);
  if (slot.gap) rows.unshift(gapRow(`${slot.key}.gap`, null, slot.gap, show));
  else if (slot.key === 'building')
    rows.unshift(line('held', 'pick.building.held'));
  if (slot.key === 'building' && slot.more)
    rows.push(line('further', 'pick.building.further'));
  // A record that could not be shown is said once, by the gap or by this line.
  if (
    (slot.key === 'plot' || slot.key === 'zoning') &&
    slot.withheld &&
    slot.gap?.reason !== 'row_withheld'
  )
    rows.push(line('withheld', 'pick.plot.withheld'));
  return {
    key: slot.key,
    notes: notesOf(slot),
    rows,
    sources: slot.sources,
    empty: slot.gap !== null,
  };
}

/** Publisher, dataset or page, and the date on which it was retrieved. */
export function Credit({
  sources,
  language,
}: {
  sources: readonly SourceMetadata[];
  language: Language;
}) {
  return sources.map((source) => (
    <p className="place-credit" key={source.sourceId} data-source="">
      <span className="place-label">{text(language, 'pick.source')}</span>{' '}
      <Words
        value={source.publisher}
        id={source.sourceId}
        language={language}
      />
      {' · '}
      <Words
        value={datasetName(language, source)}
        id={source.sourceId}
        language={language}
      />
      {text(language, 'credits.retrieved')}
      <FactChip
        variant="reference"
        kind="calendar_date"
        value={source.retrievalDate}
        recordId={source.sourceId}
        language={language}
      />
    </p>
  ));
}

/** The rows of one part: a sentence of the place alone, or a name and value. */
export function Rows({ rows }: { rows: readonly Row[] }) {
  return rows.map((row) =>
    row.label === null ? (
      <p className="place-line" key={row.id} data-row={row.id}>
        {row.value}
      </p>
    ) : (
      <div className="place-row" key={row.id} data-row={row.id}>
        <span className="place-name">{row.label}</span>
        <span className="place-value">{row.value}</span>
      </div>
    ),
  );
}
