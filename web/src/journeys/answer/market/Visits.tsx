import {
  loadVisits,
  visitKey,
  visitKinds,
  type VisitKind,
  type VisitRow,
} from '../../../api/sheets';
import { direction, text, type Language } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { Read, Reference, Sources, type Display } from './Market';
import { Figures, Line, Section, WholeGap, Year } from './Sheet';

const LIST_SHOWN = 5;
const MEDICAL = new Set(['clinic', 'pharmacy', 'medical']);
const heldNames = new Map<string, VisitRow>();

/** The subject is a kind, or a kind and the venue that was opened. */
function chosen({ subject = '', values }: AnswerPartProps['asked']): {
  kind: VisitKind;
  venue?: string;
} {
  const named = visitKinds.find(
    (kind) => subject === kind || subject.startsWith(`${kind}/`),
  );
  if (!named)
    return {
      kind: MEDICAL.has(values.business ?? '') ? 'health_centres' : 'museums',
    };
  const venue = subject.slice(named.length + 1);
  return visitKey(named, venue) ? { kind: named, venue } : { kind: named };
}

async function loadVisitCard(kind: VisitKind, venue?: string) {
  if (venue) {
    const list = await loadVisits(kind);
    for (const row of list.payload?.entries ?? [])
      if ('venue_key' in row && typeof row.venue_key === 'string')
        heldNames.set(row.venue_key, row as VisitRow);
  }
  return loadVisits(kind, venue);
}

function venueName(row: VisitRow, language: Language) {
  if (language === 'en' || row.name_ar)
    return {
      text: language === 'en' ? row.name_en! : row.name_ar!,
      lang: language,
    };
  return { text: row.name_en!, lang: 'en' as const, dir: 'ltr' as const };
}

function Name({ row, language }: { row: VisitRow; language: Language }) {
  const named = venueName(row, language);
  return (
    <span lang={named.lang} dir={named.dir}>
      {named.text}
    </span>
  );
}

function Note({ row, language }: { row: VisitRow; language: Language }) {
  if (row.note !== 'name_may_continue') return null;
  return (
    <span className="sheet-guide">
      {text(language, 'market.sheet.nameNote')}
    </span>
  );
}

function KindButtons({
  asked,
  language,
  onAsk,
  kind,
}: Pick<AnswerPartProps, 'asked' | 'language' | 'onAsk'> & {
  kind: VisitKind;
}) {
  return (
    <div className="sheet-kinds">
      {visitKinds.map((choice) => (
        <button
          key={choice}
          type="button"
          data-choice="kind"
          data-focus-key={`kind:${choice}`}
          aria-pressed={choice === kind}
          onClick={() => onAsk({ ...asked, subject: choice })}
        >
          {text(
            language,
            choice === 'museums'
              ? 'market.sheet.museums'
              : 'market.sheet.healthCentres',
          )}
        </button>
      ))}
    </div>
  );
}

function VenueLine({
  row,
  d,
  onOpenVenue,
}: {
  row: VisitRow;
  d: Display;
  onOpenVenue: (key: string) => void;
}) {
  return (
    <Line
      d={d}
      row={row}
      extra={
        row.note === 'name_may_continue' ? (
          <Note row={row} language={d.language} />
        ) : (
          false
        )
      }
    >
      <button
        type="button"
        className="sheet-venue"
        onClick={() => onOpenVenue(row.venue_key!)}
      >
        <Name row={row} language={d.language} />
      </button>
    </Line>
  );
}

function VisitList({
  rows,
  period,
  d,
  onOpenVenue,
}: {
  rows: VisitRow[];
  period: string;
  d: Display;
  onOpenVenue: (key: string) => void;
}) {
  const shown = rows.slice(0, LIST_SHOWN);
  const rest = rows.slice(LIST_SHOWN);
  for (const row of rows) if (row.venue_key) heldNames.set(row.venue_key, row);
  return (
    <>
      <p>
        <Reference d={d} value={period} kind="calendar_year" />
      </p>
      <Section
        d={d}
        rows={shown}
        title={text(d.language, 'market.sheet.visitVenues')}
        credit={false}
      >
        {shown.map((row) => (
          <VenueLine
            key={row.venue_key}
            row={row}
            d={d}
            onOpenVenue={onOpenVenue}
          />
        ))}
      </Section>
      {rest.length > 0 && (
        <details data-history="">
          <summary>{text(d.language, 'market.sheet.visitRest')}</summary>
          <Section
            d={d}
            rows={rest}
            title={text(d.language, 'market.sheet.visitRest')}
            credit={false}
          >
            {rest.map((row) => (
              <VenueLine
                key={row.venue_key}
                row={row}
                d={d}
                onOpenVenue={onOpenVenue}
              />
            ))}
          </Section>
        </details>
      )}
      <Sources d={d} rows={rows} />
    </>
  );
}

function VisitVenue({
  rows,
  d,
  language,
  venue,
  onBack,
}: {
  rows: VisitRow[];
  d: Display;
  language: Language;
  venue: string;
  onBack: () => void;
}) {
  const years = rows.filter((row) => row.kind === 'year');
  const months = rows.filter((row) => row.kind === 'month');
  const newest =
    [...years].reverse().find((row) => row.status === 'OK') ?? years.at(-1)!;
  const change = rows.find((row) => row.kind === 'change')!;
  const named = rows.find((row) => row.name_en) ?? heldNames.get(venue);
  return (
    <>
      {named && (
        <p>
          <Name row={named} language={language} />
        </p>
      )}
      <Note row={newest} language={language} />
      <div className="sheet-headline" data-headline="" data-row="year">
        <div>
          <Year d={d} row={newest} />
        </div>
        <Figures row={newest} d={d} />
      </div>
      <div data-row="change" className="sheet-change">
        <span>
          {text(language, 'market.sheet.change')}{' '}
          <Reference
            d={d}
            kind="calendar_year"
            value={change.against!}
            row={change}
          />{' '}
          {text(language, 'market.sheet.to')}{' '}
          <Reference
            d={d}
            kind="calendar_year"
            value={change.period}
            row={change}
          />
        </span>
        <Figures row={change} d={d} />
      </div>
      <details data-history="">
        <summary>
          {text(
            language,
            months.length > 0
              ? 'market.sheet.visitHistory'
              : 'market.sheet.visitYears',
          )}
        </summary>
        <div className="market-sheet">
          <Section
            d={d}
            rows={years}
            title={text(language, 'market.years')}
            credit={false}
          >
            {years.map((row) => (
              <Line key={row.period} row={row} d={d}>
                <Year row={row} d={d} />
              </Line>
            ))}
          </Section>
          {months.length > 0 && (
            <Section
              d={d}
              rows={months}
              title={text(language, 'market.sheet.months')}
              credit={false}
            >
              {months.map((row) => (
                <Line key={row.period} row={row} d={d}>
                  <Reference
                    value={row.period}
                    row={row}
                    d={d}
                    kind="calendar_month"
                  />
                </Line>
              ))}
            </Section>
          )}
        </div>
      </details>
      <button type="button" data-action="visits-back" onClick={onBack}>
        {text(language, 'market.sheet.visitsBack')}
      </button>
      <Sources d={d} rows={rows} />
    </>
  );
}

export function VisitsPart({
  asked,
  language,
  onAsk,
  onOpen,
}: AnswerPartProps) {
  const { kind, venue } = chosen(asked);
  const lead =
    kind === 'museums'
      ? 'market.sheet.museumsLead'
      : 'market.sheet.centresLead';
  return (
    <div
      className="publication national-sheet"
      lang={language}
      dir={direction(language)}
    >
      <KindButtons
        asked={asked}
        language={language}
        onAsk={onAsk}
        kind={kind}
      />
      <p data-sheet-lead="">{text(language, lead)}</p>
      <p>{text(language, 'market.sheet.visitsNotPeople')}</p>
      <Read
        key={`${kind}:${venue ?? ''}`}
        load={() => loadVisitCard(kind, venue)}
        language={language}
        onOpen={onOpen}
      >
        {({ entries, period }, d) => {
          const first = entries[0]!;
          if (
            first.status === 'NO_DATA' &&
            !entries.some((row) => row.status === 'OK')
          )
            return <WholeGap row={first} d={d} />;
          const rows = entries.filter((row) => row.kind !== undefined);
          if (!venue)
            return (
              <VisitList
                rows={rows}
                period={period}
                d={d}
                onOpenVenue={(key) =>
                  onAsk({ ...asked, subject: `${kind}/${key}` })
                }
              />
            );
          return (
            <VisitVenue
              rows={rows}
              d={d}
              language={language}
              venue={venue}
              onBack={() => onAsk({ ...asked, subject: kind })}
            />
          );
        }}
      </Read>
    </div>
  );
}
