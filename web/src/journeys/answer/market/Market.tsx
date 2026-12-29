import { useEffect, useState, type ReactElement } from 'react';
import type { MarketAnswer } from '../../../api/market-reads';
import { datasetName, licenceName } from '../../../facts/source-words';
import { FactChip, type ReferenceKind } from '../../../facts/FactChip';
import type { FactRegistry } from '../../../facts/registry';
import { direction, text, type Language, type StringKey } from '../../../i18n';
import type { AnswerPartProps } from '../contract';

export type Display = Pick<AnswerPartProps, 'language' | 'onOpen'> & {
  registry: FactRegistry;
};
type State = 'loading' | 'failed' | 'missing';
export function Notice({
  language,
  state,
}: {
  language: Language;
  state: State;
}) {
  return (
    <p data-market-state={state} role="status">
      {text(language, `market.${state}`)}
    </p>
  );
}

/** Each request gets a keyed instance. Language, the sheet width and the theme
 * can all change while it is in flight. A reply cannot cross into a new turn. */
export function Read<T extends { entries: unknown[] }>({
  load,
  language,
  onOpen,
  children,
}: {
  load: () => Promise<MarketAnswer<T>>;
  children: (payload: T, display: Display) => ReactElement;
} & Pick<Display, 'language' | 'onOpen'>) {
  const [request] = useState(() => load);
  const [answer, setAnswer] = useState<MarketAnswer<T> | State>('loading');
  useEffect(() => {
    let current = true;
    request().then(
      (result) => {
        if (current) setAnswer(result);
      },
      () => {
        if (current) setAnswer('failed');
      },
    );
    return () => {
      current = false;
    };
  }, [request]);
  return (
    <div className="market" lang={language} dir={direction(language)}>
      {typeof answer === 'string' ? (
        <Notice language={language} state={answer} />
      ) : !answer.payload?.entries.length ? (
        <Notice language={language} state="missing" />
      ) : (
        children(answer.payload, {
          language,
          onOpen,
          registry: answer.registry,
        })
      )}
    </div>
  );
}

export type Entry =
  | { status: 'OK'; fact_id: string; exact_fact_id?: string; bar?: number }
  | {
      status: 'NO_DATA';
      reason_key:
        | 'chain_refused'
        | 'not_published'
        | 'missing_input'
        | 'period_incomplete';
    };

type SourceEntry = Extract<Entry, { status: 'OK' }> | { status: 'NO_DATA' };

export function Reference({
  d,
  value,
  kind = 'published_text',
  row,
}: {
  d: Display;
  value: string;
  kind?: ReferenceKind;
  row?: SourceEntry;
}) {
  const { language, onOpen, registry } = d;
  const binding =
    row?.status === 'OK'
      ? {
          factId: row.exact_fact_id ?? row.fact_id,
          onOpen: (id: string) => onOpen(id, registry),
        }
      : {};
  return (
    <FactChip
      variant="reference"
      language={language}
      kind={kind}
      value={value}
      recordId={value}
      {...binding}
    />
  );
}

type FigureProps = {
  d: Display;
  row: Entry;
  count?: StringKey;
  hero?: boolean;
};
export function Figure({ d, row, count, hero }: FigureProps) {
  const { language, registry, onOpen } = d;
  if (row.status === 'NO_DATA')
    return (
      <span className="market-gap">
        {text(language, `market.${row.reason_key}`)}
      </span>
    );
  const open = () => onOpen(row.exact_fact_id ?? row.fact_id, registry);
  const figure = (
    <FactChip
      variant="value"
      factId={row.fact_id}
      registry={registry}
      language={language}
      size={hero ? 'hero' : 'standard'}
      onOpen={open}
      figure={!!count}
    />
  );
  // These counts have a noun before the number in both languages. The
  // unqualified chip's default trailing unit is for population counts.
  return count ? (
    <button type="button" className="market-count" onClick={open}>
      <span>{text(language, count)}</span> {figure}
      <span className="market-sr"> {text(language, 'chip.open')}</span>
    </button>
  ) : (
    figure
  );
}

export function Bar({ length }: { length: number }) {
  return (
    <svg
      className="market-bar"
      viewBox="0 0 1000 10"
      preserveAspectRatio="none"
      aria-hidden="true"
      focusable="false"
    >
      <rect width={length} height="10" />
    </svg>
  );
}

export function ChartRow({
  d,
  row,
  label,
  name,
  children,
}: FigureProps & {
  label: ReactElement | string;
  name: string;
  children?: ReactElement;
}) {
  return (
    <tr data-row={name}>
      <th scope="row">{label}</th>
      <td>
        {children ?? <Figure d={d} row={row} />}
        {row.status === 'OK' && row.bar !== undefined && (
          <Bar length={row.bar} />
        )}
      </td>
    </tr>
  );
}

export function Sources({
  d,
  rows,
  sourceClass,
}: {
  d: Display;
  rows: readonly SourceEntry[];
  sourceClass?: string;
}) {
  const entry = rows.find((r) => r.status === 'OK');
  if (!entry) return null;
  const resolved = d.registry.resolve(entry.fact_id);
  if (resolved.status !== 'ready') return null;
  return (
    <div className="market-sources">
      {sourceClass && (
        <details>
          <summary>{text(d.language, 'market.sourceClass')}</summary>
          <bdi dir="ltr" lang="en">
            <Reference d={d} value={sourceClass} row={entry} />
          </bdi>
        </details>
      )}
      {resolved.sources.map((source) => (
        <p key={source.sourceId}>
          <Reference d={d} value={source.publisher} /> ·{' '}
          <Reference d={d} value={datasetName(d.language, source)} /> ·{' '}
          <Reference
            d={d}
            value={licenceName(d.language, source.licenceOrTerms)}
          />{' '}
          · {text(d.language, 'market.retrieved')}{' '}
          <Reference
            d={d}
            kind="calendar_date"
            value={source.retrievalDate}
            row={entry}
          />
        </p>
      ))}
    </div>
  );
}
