import {
  loadResidents,
  type Resident,
  type Residents,
} from '../../../api/sheets';
import { text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { municipalityOf } from './choices';
import { canShow, Read, Reference, type Display } from './Market';
import { Line, Section, TownPicker, townName, Year } from './Sheet';

function Subject({ row, d }: { row: Resident; d: Display }) {
  const place = row.municipality_code;
  if (place)
    return (
      <>{townName(place, d.language) ?? <Reference d={d} value={place} />}</>
    );
  if (row.age_group)
    return (
      <>
        <bdi dir="ltr">
          <Reference d={d} value={row.age_group} row={row} />
        </bdi>
        {row.sex && <> · {text(d.language, `market.sheet.${row.sex}`)}</>}
      </>
    );
  return row.kind === 'country_year' ? text(d.language, 'market.qatar') : null;
}

/**
 * Shown only when the release compared every cell and found the same figures,
 * and beside a figure of the table whose source is there.
 */
function Repeated({
  since,
  rows,
  d,
}: {
  since: string;
  rows: Resident[];
  d: Display;
}) {
  // The first count whose source is there, and without one the first such share.
  const figures = rows.filter((r) => r.status === 'OK');
  const shown = [
    ...figures.map((r) => r.fact_id),
    ...figures.map((r) => r.share_fact_id),
  ].find((id) => id && canShow(d, id));
  if (!since || !shown) return null;
  return (
    <p className="market-remark" data-repeated-since="">
      {text(d.language, 'market.sheet.repeatedSince')}{' '}
      <Reference
        d={d}
        value={since}
        kind="calendar_year"
        row={{ status: 'OK', fact_id: shown }}
      />
    </p>
  );
}

export function ResidentsPart(props: AnswerPartProps) {
  const { asked, language, onOpen } = props;
  const town = municipalityOf(asked);
  return (
    <div className="publication">
      <p data-sheet-lead="">{text(language, 'market.sheet.independent')}</p>
      <div className="sheet-filters">
        <TownPicker props={props} all={false} />
      </div>
      <Read<Residents>
        key={town ?? 'country'}
        residents
        load={loadResidents.bind(null, town)}
        language={language}
        onOpen={onOpen}
      >
        {({ entries, age_since, sex_since }, d) => (
          <div className="market-sheet">
            {(['survey', 'municipalities', 'age', 'age_sex'] as const).map(
              (section) => {
                const rows = entries.filter((r) =>
                  section === 'survey'
                    ? r.kind === 'country_year' || r.kind === 'year'
                    : section === 'municipalities'
                      ? r.kind === 'municipality'
                      : r.kind === section,
                );
                return (
                  <Section
                    key={section}
                    d={d}
                    rows={rows}
                    title={text(language, `market.sheet.${section}`)}
                    remark={
                      <Repeated
                        since={
                          section === 'age'
                            ? age_since
                            : section === 'age_sex'
                              ? sex_since
                              : ''
                        }
                        rows={rows}
                        d={d}
                      />
                    }
                  >
                    {rows.map((r) => (
                      <Line
                        key={[
                          r.kind,
                          r.period,
                          r.municipality_code,
                          r.age_group,
                          r.sex,
                        ].join(':')}
                        row={r}
                        d={d}
                      >
                        <Subject row={r} d={d} /> <Year row={r} d={d} />
                      </Line>
                    ))}
                  </Section>
                );
              },
            )}
          </div>
        )}
      </Read>
    </div>
  );
}
