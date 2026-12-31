import { useEffect, useRef, useState, type ReactElement } from 'react';
import { flushSync } from 'react-dom';
import type {
  MarketAnswer,
  ResidentProgress,
  Retries,
} from '../../../api/market-reads';
import type { Reason } from '../../../api/sheets';
import { datasetName, licenceName } from '../../../facts/source-words';
import { FactChip, type ReferenceKind } from '../../../facts/FactChip';
import type { SourceMetadata } from '../../../facts/types';
import type { FactRegistry } from '../../../facts/registry';
import { direction, text, type Language, type StringKey } from '../../../i18n';
import type { AnswerPartProps } from '../contract';

export type Display = Pick<AnswerPartProps, 'language' | 'onOpen'> & {
  registry: FactRegistry;
  residents?: boolean;
  retries?: Retries;
};
type State = 'loading' | 'failed' | 'missing';
export function Notice({
  language,
  state,
  quiet,
}: {
  language: Language;
  state: State | 'ready' | 'network';
  quiet?: boolean;
}) {
  return (
    <p
      data-market-state={state}
      role="status"
      className={quiet ? 'market-sr' : undefined}
    >
      {text(
        language,
        state === 'network' ? 'mapModes.network' : `market.${state}`,
      )}
    </p>
  );
}

/** Read the initial viewport once, including neighbouring columns on a wide
 * sheet. If layout is unavailable the publication order is already suitable. */
function inView(root: HTMLElement | null) {
  const visible = new Set<string>();
  const port = root?.closest('.brief-column')?.getBoundingClientRect();
  const top = Math.max(0, port?.top ?? 0);
  const bottom = Math.min(
    window.innerHeight,
    port?.bottom ?? window.innerHeight,
  );
  for (const chip of root?.querySelectorAll<HTMLElement>(
    '[data-fact-chip="value"]',
  ) ?? []) {
    const rect = chip.getBoundingClientRect();
    if (rect.bottom > top && rect.top < bottom && chip.dataset.factId)
      visible.add(chip.dataset.factId);
  }
  return visible;
}

/** Each request gets a keyed instance. Language, the sheet width and the theme
 * can all change while it is in flight. A reply cannot cross into a new turn. */
export function Read<T extends { entries: unknown[] }>({
  load,
  language,
  onOpen,
  children,
  residents = false,
}: {
  load: (progress?: ResidentProgress<T>) => Promise<MarketAnswer<T>>;
  children: (payload: T, display: Display) => ReactElement;
  residents?: boolean;
} & Pick<Display, 'language' | 'onOpen'>) {
  const [request] = useState(() => load);
  const [answer, setAnswer] = useState<MarketAnswer<T> | State>('loading');
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let initial = true;
    function show(result: MarketAnswer<T>) {
      if (signal.aborted) return;
      // Commit just the outline synchronously so the next read can see which
      // chips are in view. Successive completions can batch normally.
      if (initial && result.retries) flushSync(() => setAnswer(result));
      else setAnswer(result);
      initial = false;
    }
    function fail() {
      if (signal.aborted) return;
      controller.abort();
      setAnswer('failed');
    }
    if (residents) {
      // Do not start a second tool request for the StrictMode mount probe.
      queueMicrotask(() => {
        if (!signal.aborted)
          request({ signal, show, visible: () => inView(root.current) }).then(
            show,
            fail,
          );
      });
    } else request().then(show, fail);
    return () => controller.abort();
  }, [request, residents]);
  let notice: State | 'ready' | 'network' | undefined;
  let card: ReactElement | undefined;
  if (typeof answer === 'string') notice = answer;
  else if (!answer.payload?.entries.length) notice = 'missing';
  else {
    if (residents)
      notice = !answer.retries
        ? 'ready'
        : answer.retries.size
          ? 'network'
          : 'loading';
    card = children(answer.payload, {
      language,
      onOpen,
      registry: answer.registry,
      residents,
      retries: answer.retries,
    });
  }
  return (
    <div
      ref={root}
      className="market"
      data-residents={residents || undefined}
      lang={language}
      dir={direction(language)}
    >
      {notice && <Notice language={language} state={notice} quiet={!!card} />}
      {card}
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

type SourceEntry =
  | (Extract<Entry, { status: 'OK' }> & { share_fact_id?: string })
  | { status: 'NO_DATA'; reason_key: Reason };

export function canShow(d: Display, id: string) {
  return !d.residents || d.registry.resolve(id).status === 'ready';
}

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
    row?.status === 'OK' && canShow(d, row.fact_id)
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
      retry={d.retries && (d.retries.get(row.fact_id) ?? null)}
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
  // Keep the first checked referrer for each file so its date opens a
  // figure that actually cites it. A share may have a wider source list.
  const credits = new Map<
    string,
    { source: SourceMetadata; row: SourceEntry }
  >();
  for (const row of d.residents ? rows : [entry]) {
    if (row.status !== 'OK') continue;
    for (const id of [row.fact_id, row.share_fact_id]) {
      if (!id) continue;
      const resolved = d.registry.resolve(id);
      if (resolved.status !== 'ready') continue;
      for (const source of resolved.sources) {
        if (!credits.has(source.sourceId))
          credits.set(source.sourceId, {
            source,
            row: id === row.fact_id ? row : { status: 'OK', fact_id: id },
          });
      }
    }
  }
  if (!credits.size) return null;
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
      {[...credits.values()].map(({ source, row }) => (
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
            row={row}
          />
        </p>
      ))}
    </div>
  );
}
