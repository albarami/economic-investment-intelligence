import {
  loadPay,
  occupations,
  type OtherPay,
  type Pay,
} from '../../../api/sheets';
import { text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { Read, type Display } from './Market';
import { Line, Section, Year } from './Sheet';

/** Keep the activity publication off the face and out of every other drawer. */
function withEvidence(d: Display, row: Pay, other?: OtherPay): Display {
  if (!other || row.status !== 'OK') return d;
  const both = { nationalId: row.fact_id, period: other.period };
  const comparison =
    other.status === 'OK'
      ? { ...both, factId: other.fact_id }
      : {
          ...both,
          reason: other.reason_key,
        };
  return { ...d, registry: { ...d.registry, payComparison: comparison } };
}

function PayRows({ entries, d }: { entries: Pay[]; d: Display }) {
  const { language } = d;
  const other = new Map(
    entries.filter((r) => r.kind === 'other_table').map((r) => [r.period, r]),
  );
  const groups = entries.filter((r) => r.kind === 'occupation');
  return (
    <div className="market-sheet">
      {(['country', 'occupation', 'occupation_year'] as const).map((kind) => {
        const rows = entries.filter((r) => (r.kind ?? 'country') === kind);
        const title =
          kind === 'country'
            ? 'countryYears'
            : kind === 'occupation'
              ? 'groups'
              : rows[0]?.occupation;
        if (!title) return null;
        return (
          <Section
            key={kind}
            rows={rows}
            d={d}
            title={text(language, `market.sheet.${title}`)}
          >
            {rows.map((row) => {
              const comparison =
                kind === 'country' && row.period
                  ? other.get(row.period)
                  : undefined;
              const display = withEvidence(d, row, comparison);
              const repeated =
                kind === 'occupation_year' &&
                row.status === 'OK' &&
                groups.some(
                  (group) =>
                    group.status === 'OK' && group.fact_id === row.fact_id,
                );
              return (
                <Line
                  key={[kind, row.period, row.occupation].join(':')}
                  row={row}
                  d={display}
                  repeat={repeated}
                  extra={
                    row.status === 'NO_DATA' &&
                    comparison && (
                      <details>
                        <summary>
                          {text(language, 'market.sheet.other')}
                        </summary>
                        {comparison.status === 'NO_DATA' ? (
                          text(
                            language,
                            `market.sheet.${comparison.reason_key}`,
                          )
                        ) : (
                          <button
                            type="button"
                            className="market-link"
                            onClick={() =>
                              d.onOpen(comparison.fact_id, d.registry)
                            }
                          >
                            {text(language, 'market.sheet.yearEvidence')}
                          </button>
                        )}
                      </details>
                    )
                  }
                >
                  {kind === 'occupation' &&
                    row.occupation &&
                    text(language, `market.sheet.${row.occupation}`)}{' '}
                  <Year row={row} d={display} />
                </Line>
              );
            })}
          </Section>
        );
      })}
    </div>
  );
}

export function PayPart({ asked, language, onAsk, onOpen }: AnswerPartProps) {
  const chosen = occupations.find((key) => key === asked.subject);
  return (
    <div className="publication">
      <p className="market-kicker">{text(language, 'market.sheet.payTable')}</p>
      <p data-sheet-lead="">{text(language, 'market.sheet.payLead')}</p>
      <div className="sheet-filters">
        <label>
          {text(language, 'market.sheet.group')}
          <select
            data-choice="occupation"
            data-focus-key="occupation"
            value={chosen ?? ''}
            onChange={(event) => {
              const next = { ...asked };
              const key = occupations.find(
                (k) => k === event.currentTarget.value,
              );
              if (key) next.subject = key;
              else delete next.subject;
              onAsk(next);
            }}
          >
            <option value="">{text(language, 'market.sheet.history')}</option>
            {occupations.map((key) => (
              <option key={key} value={key}>
                {text(language, `market.sheet.${key}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Read
        key={chosen ?? 'country'}
        load={() => loadPay(chosen)}
        language={language}
        onOpen={onOpen}
      >
        {({ entries }, d) => <PayRows entries={entries} d={d} />}
      </Read>
    </div>
  );
}
