import { loadRiders, modes, type Rider } from '../../../api/sheets';
import { text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { Read, Reference, Sources, type Display } from './Market';
import { Figures, Line, Section, WholeGap, Year } from './Sheet';

function Mark({ row, d }: { row: Rider; d: Display }) {
  if (!row.flag) return null;
  const combined = row.kind === 'year' || row.kind === 'change';
  return (
    <span className="sheet-bulk">
      {text(
        d.language,
        combined ? 'market.sheet.farIncluded' : 'market.sheet.farMonth',
      )}
    </span>
  );
}

function History({
  months,
  years,
  d,
}: {
  months: Rider[];
  years: Rider[];
  d: Display;
}) {
  return (
    <details data-history="">
      <summary>{text(d.language, 'market.sheet.riderHistory')}</summary>
      <p>{text(d.language, 'market.sheet.riderScales')}</p>
      <div className="market-sheet">
        <Section
          d={d}
          rows={months}
          title={text(d.language, 'market.sheet.months')}
          credit={false}
        >
          {months.map((r) => (
            <Line key={r.period} row={r} d={d} extra={<Mark row={r} d={d} />}>
              <Reference value={r.period} row={r} d={d} kind="calendar_month" />
            </Line>
          ))}
        </Section>
        <div>
          <p>{text(d.language, 'market.sheet.ridersYear')}</p>
          <Section
            d={d}
            rows={years}
            title={text(d.language, 'market.years')}
            credit={false}
          >
            {years.map((r) => (
              <Line key={r.period} row={r} d={d} extra={<Mark row={r} d={d} />}>
                <Year row={r} d={d} />
              </Line>
            ))}
          </Section>
        </div>
      </div>
    </details>
  );
}

function RiderFigures({ rows, d }: { rows: Rider[]; d: Display }) {
  const { language } = d;
  const months = rows.filter(
    (r) => r.kind === 'month' || r.kind === 'all_modes',
  );
  const latest = months.at(-1)!;
  const change = rows.at(-1)!;
  const split = rows.filter((r) => r.kind === 'mode');
  return (
    <>
      <div className="sheet-headline" data-headline="" data-row={latest.kind}>
        <div>
          {text(language, `market.sheet.${latest.mode ?? 'allModes'}`)}{' '}
          <Reference
            value={latest.period}
            row={latest}
            d={d}
            kind="calendar_month"
          />
        </div>
        <Figures row={latest} d={d} />
        <Mark row={latest} d={d} />
      </div>
      <div data-row="change" className="sheet-change">
        <span>
          {text(language, 'market.sheet.change')}{' '}
          <Reference
            d={d}
            kind="calendar_month"
            value={change.against!}
            row={change}
          />{' '}
          {text(language, 'market.sheet.to')}{' '}
          <Reference
            d={d}
            kind="calendar_month"
            value={change.period}
            row={change}
          />
        </span>
        <Figures row={change} d={d} />
        <Mark row={change} d={d} />
      </div>
      <Section
        d={d}
        rows={split}
        title={text(language, 'market.sheet.byMode')}
        credit={false}
      >
        {split.map((r) => (
          <Line key={r.mode} row={r} d={d} extra={<Mark row={r} d={d} />}>
            {text(language, `market.sheet.${r.mode!}`)}{' '}
            <Reference value={r.period} row={r} d={d} kind="calendar_month" />
          </Line>
        ))}
      </Section>
      <History
        d={d}
        months={months.slice(0, -1)}
        years={rows.filter((r) => r.kind === 'year')}
      />
      <Sources d={d} rows={rows} />
    </>
  );
}

export function RidersPart({
  asked,
  language,
  onAsk,
  onOpen,
}: AnswerPartProps) {
  const chosen = modes.find((m) => m === asked.subject);
  return (
    <div className="publication national-sheet">
      <p data-sheet-lead="">{text(language, 'market.sheet.ridersLead')}</p>
      <Read
        key={chosen ?? 'all'}
        load={() => loadRiders(chosen)}
        language={language}
        onOpen={onOpen}
      >
        {({ entries }, d) => {
          const first = entries[0]!;
          if (
            first.status === 'NO_DATA' &&
            !entries.some((r) => r.status === 'OK')
          )
            return <WholeGap row={first} d={d} />;
          return (
            <RiderFigures
              rows={entries.filter((r) => r.kind !== undefined)}
              d={d}
            />
          );
        }}
      </Read>
      <div className="sheet-filters">
        <label>
          {text(language, 'market.sheet.mode')}
          <select
            data-choice="mode"
            data-focus-key="mode"
            value={chosen ?? ''}
            onChange={(event) => {
              const next = { ...asked };
              const mode = modes.find((m) => m === event.currentTarget.value);
              if (mode) next.subject = mode;
              else delete next.subject;
              onAsk(next);
            }}
          >
            <option value="">{text(language, 'market.sheet.allModes')}</option>
            {modes.map((m) => (
              <option key={m} value={m}>
                {text(language, `market.sheet.${m}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
