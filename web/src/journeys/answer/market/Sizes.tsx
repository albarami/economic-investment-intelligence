import { loadSizes, sizeActivities, type SizeRow } from '../../../api/sheets';
import { text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { Read, Sources, type Display } from './Market';
import { Figures, Line, Section, WholeGap, Year } from './Sheet';

function Survey({
  rows,
  period,
  d,
}: {
  rows: SizeRow[];
  period: string | null;
  d: Display;
}) {
  const { language } = d;
  const total = rows.find((r) => r.kind === 'year' && r.period === period)!;
  const bands = rows.filter((r) => r.kind === 'size');
  const years = rows.filter((r) => r.kind === 'year' && r !== total);
  const mean = rows.at(-1)!;
  return (
    <>
      <div className="sheet-headline" data-headline="" data-row="year">
        <div>
          {text(language, 'market.sheet.allSizes')} <Year d={d} row={total} />
        </div>
        <Figures row={total} d={d} />
      </div>
      <div className="sheet-change" data-row="per_establishment">
        <Year row={mean} d={d} />
        <Figures row={mean} d={d} />
      </div>
      <p className="sheet-guide">{text(language, 'market.sheet.sizeGuide')}</p>
      <details data-history="">
        <summary>{text(language, 'market.sheet.sizeDetail')}</summary>
        <div className="market-sheet">
          <Section
            d={d}
            rows={bands}
            title={text(language, 'market.sheet.sizeBands')}
            credit={false}
          >
            {bands.map((r) => (
              <Line key={r.band} row={r} d={d}>
                {text(language, `market.sheet.${r.band!}`)}{' '}
                <Year row={r} d={d} />
              </Line>
            ))}
          </Section>
          <Section
            d={d}
            rows={years}
            title={text(language, 'market.sheet.otherYears')}
            credit={false}
          >
            {years.map((r) => (
              <Line key={r.period} row={r} d={d}>
                <Year row={r} d={d} />
              </Line>
            ))}
          </Section>
        </div>
      </details>
      <Sources d={d} rows={rows} />
    </>
  );
}

export function SizesPart({ asked, language, onAsk, onOpen }: AnswerPartProps) {
  const business = asked.values.business;
  const known =
    business === 'hotel'
      ? '551'
      : business === 'restaurant'
        ? '561'
        : undefined;
  if (business !== undefined && !known)
    return <p data-sheet-lead="">{text(language, 'market.sheet.sizesOnly')}</p>;
  const selected = known ?? sizeActivities.find((a) => a === asked.subject);
  const choices = (
    <div className="sheet-activities">
      {sizeActivities.map((activity) => (
        <button
          key={activity}
          type="button"
          data-choice="size"
          data-focus-key={`activity:${activity}`}
          onClick={() => onAsk({ ...asked, subject: activity })}
        >
          {text(language, `market.sheet.activity${activity}`)}
        </button>
      ))}
    </div>
  );
  return (
    <div className="publication national-sheet">
      <p data-sheet-lead="">{text(language, 'market.sheet.sizesLead')}</p>
      {selected ? (
        <>
          <strong>{text(language, `market.sheet.activity${selected}`)}</strong>
          <Read
            key={selected}
            load={() => loadSizes(selected)}
            language={language}
            onOpen={onOpen}
          >
            {({ entries, period }, d) => {
              const first = entries[0]!;
              if (
                first.status === 'NO_DATA' &&
                !entries.some((r) => r.status === 'OK')
              )
                return <WholeGap row={first} d={d} />;
              return (
                <Survey
                  rows={entries.filter((r) => r.kind !== undefined)}
                  period={period}
                  d={d}
                />
              );
            }}
          </Read>
          {!known && (
            <details>
              <summary>{text(language, 'market.sheet.pickActivity')}</summary>
              {choices}
            </details>
          )}
        </>
      ) : (
        <>
          <strong>{text(language, 'market.sheet.pickActivity')}</strong>
          {choices}
        </>
      )}
    </div>
  );
}
