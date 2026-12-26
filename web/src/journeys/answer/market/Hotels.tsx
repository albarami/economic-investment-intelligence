import { useState } from 'react';
import {
  loadHotels,
  municipalities,
  type Hotels,
  type Facility,
  type Indicator,
  type Month,
} from '../../../api/market-reads';
import { direction, text, type StringKey } from '../../../i18n';
import { valueWord } from '../questions';
import { SentencePart } from '../SentencePart';
import type { AnswerPartProps } from '../contract';
import { marketChoice, measures } from './choices';
import {
  ChartRow,
  Figure,
  Read,
  Reference,
  Sources,
  type Display,
} from './Market';

const classes = new Map<string, StringKey>([
  ['3 Star Hotels+', 'market.threeStars'],
  ['4 Star Hotels+', 'market.fourStars'],
  ['5 Star Hotels+', 'market.fiveStars'],
  ['Qatar+', 'market.qatar'],
]);

function Series({
  months,
  d,
  all,
}: {
  months: Month[];
  d: Display;
  all: boolean;
}) {
  const star = months[0]!.star_class;
  const name = classes.get(star);
  const rows = all ? months : months.slice(-12);
  return (
    <div className="market-group">
      <table className="market-series">
        <caption>
          {name ? (
            text(d.language, name)
          ) : (
            <Reference d={d} value={star.replace(/\+$/, '')} />
          )}
        </caption>
        <tbody>
          {rows.map((row) => (
            <ChartRow
              d={d}
              key={row.period}
              name={row.period}
              row={row}
              label={
                <Reference
                  kind="calendar_month"
                  d={d}
                  value={row.period}
                  row={row}
                />
              }
            />
          ))}
        </tbody>
      </table>
      <Sources rows={months} d={d} sourceClass={star} />
    </div>
  );
}

function Facilities({ d, rows }: { d: Display; rows: Facility[] }) {
  const { language } = d;
  const first = rows[0];
  if (!first) return <p>{text(language, 'market.noFacilities')}</p>;
  return (
    <div data-part="market-facilities" className="market-group">
      <h3>
        {text(language, 'market.byTown')}{' '}
        <Reference
          kind="calendar_year"
          d={d}
          value={first.period}
          row={rows.find((r) => r.status === 'OK')}
        />
      </h3>
      {[...new Set(rows.map((r) => r.facility_type))].map((type) => {
        const hotel = type === 'Hotels';
        return (
          <table key={type}>
            <caption>
              {text(language, hotel ? 'market.hotels' : 'market.apartments')}
            </caption>
            <tbody>
              {rows
                .filter((r) => r.facility_type === type)
                .map((row) => (
                  <tr key={row.municipality_code}>
                    <th scope="row">
                      {valueWord(
                        'municipality',
                        municipalities[row.municipality_code],
                        language,
                      )}
                    </th>
                    <td>
                      <Figure
                        d={d}
                        row={row}
                        count={
                          hotel ? 'market.hotelCount' : 'market.apartmentCount'
                        }
                      />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        );
      })}
      <Sources rows={rows} d={d} />
    </div>
  );
}

function HotelFigures({ d, payload }: { d: Display; payload: Hotels }) {
  const [all, setAll] = useState(false);
  const { language } = d;
  const months = payload.entries.filter((row) => row.kind === 'month');
  const facilities = payload.entries.filter((row) => row.kind === 'facilities');
  const groups = [...new Set(months.map((row) => row.star_class))].map((star) =>
    months.filter((r) => r.star_class === star),
  );
  return (
    <>
      <p>{text(language, 'market.denial.hotel')}</p>
      {groups.length === 0 && <p>{text(language, 'market.noMonths')}</p>}
      {groups.some((group) => group.length > 12) && (
        <button
          type="button"
          className="market-link"
          aria-expanded={all}
          onClick={() => setAll(!all)}
        >
          {text(language, all ? 'market.latest' : 'market.allMonths')}
        </button>
      )}
      {groups.map((group) => (
        <Series key={group[0]!.star_class} months={group} d={d} all={all} />
      ))}
      <Facilities d={d} rows={facilities} />
    </>
  );
}

export function HotelsPart(props: AnswerPartProps) {
  const { asked, language, onAsk, onOpen } = props;
  const choice = marketChoice(asked);
  const indicator = measures.find((m) => m === choice);
  if (!indicator) return <SentencePart {...props} />;
  const change = (subject: Indicator) => onAsk({ ...asked, subject });
  return (
    <div className="market-column" lang={language} dir={direction(language)}>
      <div
        className="market-measures"
        role="group"
        aria-label={text(language, 'market.measures')}
      >
        {measures.map((measure) => (
          <button
            key={measure}
            type="button"
            aria-pressed={measure === indicator}
            data-focus-key={'market-' + measure}
            onClick={() => {
              if (measure !== indicator) change(measure);
            }}
          >
            {text(language, `market.${measure}`)}
          </button>
        ))}
      </div>
      <Read
        key={indicator}
        load={() => loadHotels(indicator)}
        language={language}
        onOpen={onOpen}
      >
        {(payload, d) => (
          <div className="market-column">
            <HotelFigures d={d} payload={payload} />
          </div>
        )}
      </Read>
    </div>
  );
}
