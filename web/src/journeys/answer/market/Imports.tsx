import { Fragment } from 'react';
import {
  loadImports,
  type Imports,
  type Origin,
  type Year,
} from '../../../api/market-reads';
import { text, type Language, type StringKey } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { SentencePart } from '../SentencePart';
import { marketChoice } from './choices';
import {
  ChartRow,
  Figure,
  Read,
  Reference,
  Sources,
  type Display,
} from './Market';

const countries = new Set(
  'ARE AUS AUT BEL BGD BGR BHR BIH BLR BRA CAN CHE CHN CRI CZE DEU DNK DOM EGY ESP EST FIN FRA GBR GEO GRC HKG HRV HUN IDN IND IRL ISL ITA JOR JPN KOR KWT LBN LTU LVA MAR MEX MLT MYS NLD NOR NZL OMN PAK PHL POL PRT ROU RUS SAU SEN SGP SRB SVK SVN SWE THA TUN TUR TWN UKR USA VNM ZAF'.split(
    ' ',
  ),
);
function originName(origin: string, language: Language) {
  return countries.has(origin) ? (
    text(language, `market.origin.${origin}` as StringKey)
  ) : (
    <bdi dir="ltr" lang="en">
      {origin}
    </bdi>
  );
}

function Annual({ d, years }: { d: Display; years: Year[] }) {
  return (
    <table className="market-series">
      <caption>
        {text(d.language, 'market.years')}
        <span>{text(d.language, 'market.millions')}</span>
      </caption>
      <tbody>
        {years.map((row) => (
          <ChartRow
            key={row.period}
            name={row.period}
            row={row}
            d={d}
            label={
              <Reference
                kind="calendar_year"
                value={row.period}
                d={d}
                row={row}
              />
            }
          >
            {row.kind === 'partial' ? (
              <span className="market-gap">
                {text(d.language, 'market.period_incomplete')} ·{' '}
                <Reference d={d} kind="calendar_month" value={row.first} />
                {' – '}
                <Reference d={d} kind="calendar_month" value={row.last} />
              </span>
            ) : undefined}
          </ChartRow>
        ))}
      </tbody>
    </table>
  );
}

function Origins({ d, origins }: { d: Display; origins: Origin[] }) {
  const first = origins[0];
  if (!first) return null;
  return (
    <table className="market-series">
      <caption>
        {text(d.language, 'market.origins')}{' '}
        <Reference
          d={d}
          kind="calendar_year"
          value={first.period}
          row={first}
        />
        <span>{text(d.language, 'market.millions')}</span>
      </caption>
      <tbody>
        {origins.map((row) => {
          const name = row.kind === 'others' ? 'others' : row.origin;
          return (
            <ChartRow
              d={d}
              row={row}
              key={name}
              name={name}
              label={
                row.kind === 'others'
                  ? text(d.language, 'market.others')
                  : originName(row.origin, d.language)
              }
            />
          );
        })}
      </tbody>
    </table>
  );
}

function Sheet({
  payload,
  d,
  props,
}: {
  payload: Imports;
  d: Display;
  props: AnswerPartProps;
}) {
  const { language, asked, onAsk } = props;
  const years = payload.entries.filter(
    (row): row is Year => row.kind === 'year' || row.kind === 'partial',
  );
  const origins = payload.entries.filter(
    (row): row is Origin => row.kind === 'origin' || row.kind === 'others',
  );
  const selected =
    years.find((row) => row.kind === 'year' && row.period === asked.period) ??
    years.find((row) => row.kind === 'year' && row.period === payload.period);
  const next = {
    ...asked,
    key: 'licences',
    values: { ...asked.values, business: asked.values.business ?? 'medical' },
  };
  delete next.subject;
  return (
    <div className="market-sheet">
      <div className="market-intro">
        <p className="market-kicker">{text(language, 'market.country')}</p>
        <h3>{text(language, 'market.imports')}</h3>
        {selected ? (
          <p data-part="market-lead">
            {text(language, 'market.annual')}{' '}
            <Reference
              d={d}
              value={selected.period}
              kind="calendar_year"
              row={selected}
            />
            <span className="market-amount">
              <Figure d={d} row={selected} hero />
            </span>
            {selected.status === 'OK' && text(language, 'market.millions')}
          </p>
        ) : (
          <p>{text(language, 'market.noYear')}</p>
        )}
        <p>
          {text(language, 'market.headings')}{' '}
          {payload.headings.map((heading, i) => (
            <Fragment key={heading}>
              {i > 0 ? ' · ' : null}
              <Reference d={d} value={heading} row={selected} />
            </Fragment>
          ))}
        </p>
        <p>{text(language, 'market.importLimit')}</p>
        <button
          type="button"
          className="market-next"
          data-focus-key="market-trade"
          onClick={() => onAsk(next)}
        >
          {text(language, 'market.who')}
        </button>
        <Sources d={d} rows={payload.entries} />
      </div>
      <Annual d={d} years={years} />
      <Origins d={d} origins={origins} />
    </div>
  );
}

export function ImportsPart(props: AnswerPartProps) {
  const goods = marketChoice(props.asked);
  if (goods !== 'medical_equipment') return <SentencePart {...props} />;
  return (
    <Read
      load={() => loadImports(goods)}
      language={props.language}
      onOpen={props.onOpen}
    >
      {(payload, d) => <Sheet payload={payload} d={d} props={props} />}
    </Read>
  );
}
