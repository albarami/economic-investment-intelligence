import { useId } from 'react';
import {
  loadLicences,
  municipalities,
  type Licence,
  type Municipality,
} from '../../../api/market-reads';
import { text } from '../../../i18n';
import { sentenceText, valueWord } from '../questions';
import { SentencePart } from '../SentencePart';
import type { AnswerPartProps } from '../contract';
import { marketChoice, municipalityOf } from './choices';
import { Figure, Read, Reference, Sources, type Display } from './Market';

function Activity({
  rows,
  d,
  choose,
}: {
  rows: Licence[];
  d: Display;
  choose?: (town: Municipality) => void;
}) {
  const id = useId();
  const { language } = d;
  const activity = rows.find((r) => r.name_ar) || rows[0]!;
  const code = activity.activity_code;
  return (
    <div className="market-group">
      <h3 id={id}>
        <bdi lang="ar" dir="rtl">
          {activity.name_ar || text('ar', `market.activity.${code}`)}
        </bdi>
        {language === 'en' && (
          <span className="market-translation">
            {text(language, 'market.translation')} ·{' '}
            {text(language, `market.activity.${code}`)}
          </span>
        )}
      </h3>
      <table aria-labelledby={id}>
        <tbody>
          {rows.map((row) => {
            const town = row.municipality_code;
            const word = valueWord(
              'municipality',
              municipalities[town],
              language,
            );
            return (
              <tr key={town} data-row={town}>
                <th scope="row">
                  {choose ? (
                    <button
                      type="button"
                      className="market-link"
                      data-focus-key={`market-${code}-${town}`}
                      onClick={() => choose(town)}
                    >
                      {word}
                    </button>
                  ) : (
                    word
                  )}
                </th>
                <td>
                  <Figure d={d} row={row} count="market.activeCount" />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function LicencesPart(props: AnswerPartProps) {
  const { asked, language, onAsk, onOpen } = props;
  const trade = marketChoice(asked);
  if (!asked.values.business)
    return (
      <fieldset className="trade-choices">
        <legend>{text(language, 'atlas.trade')}</legend>
        <p>{sentenceText(asked.key, language)}</p>
        {(['cafe', 'restaurant', 'food_shop', 'medical'] as const).map(
          (business) => (
            <button
              type="button"
              data-trade={business}
              key={business}
              onClick={() =>
                onAsk({ ...asked, values: { ...asked.values, business } })
              }
            >
              {text(language, `atlas.trade.${business}`)}
            </button>
          ),
        )}
      </fieldset>
    );
  if (!trade || trade === 'occupancy' || trade === 'adr' || trade === 'revpar')
    return <SentencePart {...props} />;
  const town = municipalityOf(asked);
  function change(code?: Municipality) {
    const values = { ...asked.values };
    if (code) values.municipality = municipalities[code];
    else delete values.municipality;
    onAsk({ ...asked, values });
  }
  return (
    <Read
      key={trade + ':' + (town ?? '')}
      load={() => loadLicences(trade, town)}
      language={language}
      onOpen={onOpen}
    >
      {({ entries, period }, d) => (
        <div className="market-column">
          <p className="market-kicker">{text(language, 'market.active')}</p>
          <p>{text(language, 'market.stock')}</p>
          {trade === 'food_shops' && (
            <p>{text(language, 'market.hypermarketsOnly')}</p>
          )}
          {trade === 'cafes' && (
            <p>{text(language, 'market.cafeActivities')}</p>
          )}
          {period && (
            <p>
              {text(language, 'market.reference')}{' '}
              <Reference
                d={d}
                kind="calendar_month"
                value={period}
                row={entries.find((r) => r.status === 'OK')}
              />
            </p>
          )}
          {town && (
            <button
              type="button"
              className="market-link"
              onClick={() => change()}
            >
              {text(language, 'market.allTowns')}
            </button>
          )}
          {[...new Set(entries.map((r) => r.activity_code))].map((code) => (
            <Activity
              key={code}
              rows={entries.filter((r) => r.activity_code === code)}
              d={d}
              choose={town ? undefined : change}
            />
          ))}
          <p>{text(language, 'market.licenceLimit')}</p>
          <Sources rows={entries} d={d} />
        </div>
      )}
    </Read>
  );
}
