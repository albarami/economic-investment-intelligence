import type { ReactElement } from 'react';
import { municipalities } from '../../../api/market-reads';
import type {
  Change,
  Pay,
  Resident,
  Rider,
  SizeRow,
  Town,
  VisitRow,
} from '../../../api/sheets';
import { text, type Language } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { valueWord } from '../questions';
import { municipalityOf } from './choices';
import {
  Bar,
  canShow,
  Figure,
  Reference,
  Sources,
  type Display,
} from './Market';

type Publication =
  | Change
  | Pay
  | Resident
  | Rider
  | SizeRow
  | VisitRow
  | (Extract<VisitRow, { status: 'NO_DATA' }> & { kind?: never });

/** A whole refusal has just one explanation, even if every period is withheld. */
export function WholeGap({
  d,
  row,
}: {
  d: Display;
  row: Extract<Publication, { status: 'NO_DATA' }>;
}) {
  return (
    <p className="market-gap" role="status">
      {text(d.language, `market.sheet.${row.reason_key}`)}
    </p>
  );
}

export function townName(code: Town, language: Language) {
  return Object.hasOwn(municipalities, code)
    ? valueWord(
        'municipality',
        municipalities[code as keyof typeof municipalities],
        language,
      )
    : null;
}

export function TownPicker({
  props,
  all,
}: {
  props: AnswerPartProps;
  all: boolean;
}) {
  const { asked, onAsk, language } = props;
  return (
    <label>
      {text(language, 'market.sheet.town')}
      <select
        data-choice="municipality"
        data-focus-key="town"
        value={municipalityOf(asked) ?? ''}
        onChange={(event) => {
          const code = event.currentTarget.value;
          const values = { ...asked.values };
          if (Object.hasOwn(municipalities, code))
            values.municipality =
              municipalities[code as keyof typeof municipalities];
          else delete values.municipality;
          onAsk({ ...asked, values });
        }}
      >
        <option value="">
          {text(language, all ? 'market.allTowns' : 'market.qatar')}
        </option>
        {(Object.keys(municipalities) as (keyof typeof municipalities)[]).map(
          (code) => (
            <option key={code} value={code}>
              {townName(code, language)}
            </option>
          ),
        )}
      </select>
    </label>
  );
}

/** Put both measures under the same row heading. A worker count is a
 * separate fact, unlike the full-precision amount behind an imports chip. */
export function Figures({
  d,
  row,
  repeat,
}: {
  d: Display;
  row: Publication;
  repeat?: boolean;
}) {
  if (row.status === 'NO_DATA')
    return (
      <span className="market-gap">
        {text(d.language, `market.sheet.${row.reason_key}`)}
        {row.reason_key === 'missing_input' &&
          (row.kind === 'occupation' || row.kind === 'occupation_year') && (
            <> {text(d.language, 'market.sheet.payGap')}</>
          )}
      </span>
    );
  if (repeat) return <span>{text(d.language, 'market.sheet.repeat')}</span>;
  const second = row.share_fact_id ?? row.exact_fact_id;
  return (
    <>
      <Figure d={d} row={{ status: 'OK', fact_id: row.fact_id }} />
      {row.kind === 'size' && row.establishments_share_fact_id && (
        <Figure
          d={d}
          row={{ status: 'OK', fact_id: row.establishments_share_fact_id }}
        />
      )}
      {second && (
        <div className="sheet-secondary">
          <Figure d={d} row={{ status: 'OK', fact_id: second }} />
          {row.kind === 'size' && row.employees_share_fact_id && (
            <Figure
              d={d}
              row={{ status: 'OK', fact_id: row.employees_share_fact_id }}
            />
          )}
        </div>
      )}
      {row.bar !== undefined && canShow(d, row.fact_id) && (
        <Bar length={row.bar} />
      )}
    </>
  );
}

export function Line({
  d,
  row,
  children,
  repeat,
  extra,
}: {
  d: Display;
  row: Publication;
  children: ReactElement | (ReactElement | string | false | undefined)[];
  repeat?: boolean;
  extra?: ReactElement | false;
}) {
  return (
    <tr data-row={row.kind ?? 'unavailable'}>
      <th scope="row">{children}</th>
      <td>
        <Figures d={d} row={row} repeat={repeat} />
        {extra}
      </td>
    </tr>
  );
}

export function Year({
  d,
  row,
}: {
  d: Display;
  row: Resident | Pay | SizeRow | Rider | VisitRow;
}) {
  return row.period ? (
    <Reference
      d={d}
      value={row.period}
      kind="calendar_year"
      row={row.status === 'OK' ? { status: 'OK', fact_id: row.fact_id } : row}
    />
  ) : null;
}

export function Section({
  d,
  rows,
  title,
  children,
  credit = true,
  remark,
}: {
  d: Display;
  rows: Publication[];
  title: string;
  children: ReactElement[];
  credit?: boolean;
  remark?: ReactElement | null;
}) {
  if (!rows.length) return null;
  return (
    <div className="market-group">
      <table className="market-series">
        <caption>{title}</caption>
        <tbody>{children}</tbody>
      </table>
      {remark}
      {credit &&
        (d.residents && rows.some((row) => row.status === 'OK') ? (
          <div className="resident-credits">
            <Sources d={d} rows={rows} />
          </div>
        ) : (
          <Sources d={d} rows={rows} />
        ))}
    </div>
  );
}
