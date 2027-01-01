import { loadChanges, type Change } from '../../../api/sheets';
import { text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { marketBusinesses, municipalityOf } from './choices';
import { Read, Reference, Sources, type Display } from './Market';
import { Line, TownPicker, townName } from './Sheet';

const trades = ['cafe', 'restaurant', 'food_shop', 'medical'] as const;

function Months({
  dates,
  d,
  row,
}: {
  dates: string[];
  d: Display;
  row: Change | ((date: string) => Change | undefined);
}) {
  return dates.map((date) => (
    <span className="sheet-month" key={date}>
      <Reference
        value={date}
        kind="calendar_month"
        d={d}
        row={typeof row === 'function' ? row(date) : row}
      />
    </span>
  ));
}

function MonthList({
  row,
  d,
  entries,
}: {
  row: Change;
  d: Display;
  entries: Change[];
}) {
  const { language } = d;
  if ('period' in row)
    return (
      <>
        <Reference d={d} kind="calendar_month" value={row.period} row={row} />
        {row.bulk && (
          <strong className="sheet-bulk">
            {text(language, 'market.sheet.bulk')}
          </strong>
        )}
      </>
    );
  // A month that a total leaves out opens its own count, never that total.
  const own = (date: string) =>
    entries.find(
      (r) =>
        'period' in r &&
        r.series === row.series &&
        r.period === date &&
        r.activity_code === row.activity_code &&
        r.municipality_code === row.municipality_code,
    );
  return (
    <>
      <span className="sheet-span">
        <Reference d={d} kind="calendar_month" value={row.first} row={row} /> –{' '}
        <Reference d={d} kind="calendar_month" value={row.last} row={row} />
      </span>
      {row.basis === 'cancelled_only' && (
        <span>{text(language, 'market.sheet.cancelOnly')}</span>
      )}
      {row.bulk_months && (
        <div className="sheet-bulk">
          {text(language, 'market.sheet.bulk')}{' '}
          <Months dates={row.bulk_months} row={own} d={d} />
        </div>
      )}
      {row.months.length > 0 && (
        <details>
          <summary>{text(language, 'market.sheet.included')}</summary>
          <Months dates={row.months} row={row} d={d} />
        </details>
      )}
      {row.missing.length > 0 && (
        <details>
          <summary>{text(language, 'market.sheet.missing')}</summary>
          <Months dates={row.missing} row={own} d={d} />
        </details>
      )}
    </>
  );
}

function LicenceRows({ entries, d }: { entries: Change[]; d: Display }) {
  const { language } = d;
  const groups = new Map<string, Change[]>();
  for (const row of entries) {
    const group = 'period' in row ? row.series : 'totals';
    const key = [row.activity_code, row.municipality_code, group].join(':');
    const rows = groups.get(key) ?? [];
    rows.push(row);
    groups.set(key, rows);
  }
  return (
    <div className="market-sheet">
      {[...groups].map(([key, rows]) => {
        const first = rows[0]!;
        const place = first.municipality_code;
        const title = 'name_ar' in first && first.name_ar;
        return (
          <div key={key} className="market-group">
            <table className="market-series">
              <caption>
                {townName(place, language) ?? <Reference d={d} value={place} />}{' '}
                · {text(language, `market.activity.${first.activity_code}`)}
                <span>
                  {text(language, 'market.sheet.activity')}{' '}
                  <Reference value={first.activity_code} d={d} row={first} />
                  {title && (
                    <bdi lang="ar" dir="rtl">
                      {' '}
                      · <Reference d={d} value={title} row={first} />
                    </bdi>
                  )}
                </span>
              </caption>
              <tbody>
                {rows.map((row) => (
                  <Line
                    key={row.kind + ('period' in row ? row.period : '')}
                    d={d}
                    row={row}
                  >
                    {text(language, `market.sheet.${row.kind}`)}{' '}
                    <MonthList row={row} d={d} entries={entries} />
                  </Line>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
      {(['issued', 'cancelled'] as const).map((series) => (
        <Sources
          key={series}
          rows={entries.filter((r) => r.series === series)}
          d={d}
        />
      ))}
    </div>
  );
}

export function ChangesPart(props: AnswerPartProps) {
  const { asked, language, onAsk, onOpen } = props;
  const business =
    asked.values.business === 'shop' ? 'food_shop' : asked.values.business;
  const choice = trades.find((key) => key === business);
  const trade = choice && marketBusinesses.licences[choice];
  const town = municipalityOf(asked);
  return (
    <div className="publication">
      <p data-sheet-lead="">
        {text(
          language,
          trade ? 'market.sheet.changeLead' : 'market.sheet.issuePrompt',
        )}
      </p>
      <div className="sheet-filters">
        <label>
          {text(language, 'market.sheet.trade')}
          <select
            data-choice="trade"
            data-focus-key="trade"
            value={choice ?? ''}
            onChange={(event) => {
              const value = trades.find(
                (key) => event.currentTarget.value === key,
              );
              if (value)
                onAsk({
                  ...asked,
                  values: { ...asked.values, business: value },
                });
            }}
          >
            <option value="" disabled>
              {text(language, 'market.sheet.choose')}
            </option>
            {trades.map((key) => (
              <option value={key} key={key}>
                {text(language, `atlas.trade.${key}`)}
              </option>
            ))}
          </select>
        </label>
        <TownPicker props={props} all />
      </div>
      {trade && (
        <Read
          key={trade + ':' + (town ?? '')}
          load={() => loadChanges(trade, town)}
          language={language}
          onOpen={onOpen}
        >
          {({ entries, first, last }, d) => (
            <>
              <p className="market-kicker">
                {text(language, 'market.sheet.time')}{' '}
                <Reference value={first} kind="calendar_month" d={d} /> –{' '}
                <Reference value={last} kind="calendar_month" d={d} />
              </p>
              <p>
                {text(language, 'market.sheet.changeNote')}{' '}
                {!town && text(language, 'market.sheet.monthly')}
              </p>
              <LicenceRows entries={entries} d={d} />
            </>
          )}
        </Read>
      )}
    </div>
  );
}
