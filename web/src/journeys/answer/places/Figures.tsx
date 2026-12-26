import type { PlaceKind, Tally } from '../../../api/place-reads';
import { presetsFor } from '../../../controls/presets';
import { FactChip } from '../../../facts/FactChip';
import { text, type Language } from '../../../i18n';
import { useArea } from '../../../state/store';
import type { Display } from './Rows';

export function Edition({
  count,
  display,
}: {
  count: Tally;
  display: Display;
}) {
  const { language, onOpen } = display;
  return count.date ? (
    <span className="places-edition">
      {text(language, 'places.edition')}{' '}
      <FactChip
        variant="reference"
        kind="calendar_date"
        language={language}
        value={count.date}
        recordId={count.id}
        factId={count.id}
        onOpen={onOpen}
      />
    </span>
  ) : (
    <span>{text(language, 'places.undated')}</span>
  );
}

/** The noun precedes every count. The button takes its accessible name from
 * the noun and the figure, without the chip's generic unit for people. */
export function NumberOf({
  display,
  id,
  kind,
}: {
  display: Display;
  id: string;
  kind?: PlaceKind;
}) {
  const { language, onOpen } = display;
  return (
    <button
      type="button"
      data-tally={kind}
      data-residents={!kind || undefined}
      className="places-count"
      onClick={() => onOpen(id)}
    >
      <span>
        {text(language, kind ? `places.count.${kind}` : 'places.people')}
      </span>
      <FactChip variant="value" size="large" {...display} factId={id} figure />
      <span className="visually-hidden">{text(language, 'chip.open')}</span>
    </button>
  );
}

export function useReach(areaId?: string) {
  const area = useArea();
  return areaId && (area.areaId ?? area.pointAreaId) === areaId
    ? area.presented
    : null;
}

export function Reach({
  areaId,
  language,
}: {
  areaId?: string;
  language: Language;
}) {
  const area = useReach(areaId);
  if (!area) return null;
  if (area.shapeKind === 'polygon')
    return <span>{text(language, 'places.outline')}</span>;
  const preset = presetsFor(
    area.shapeKind === 'radius' ? 'radius' : 'travel',
  ).find((item) => item.mode === area.mode && item.cutoff === area.cutoff);
  return preset ? (
    <span className="places-reach">
      {text(language, `places.${area.shapeKind}`)}{' '}
      <FactChip
        variant="input"
        kind="preset"
        language={language}
        value={preset.value}
        unit={preset.unit}
        recordId={preset.recordId}
      />
    </span>
  ) : null;
}

export function Limits({
  language,
  mode,
  directory = true,
}: {
  language: Language;
  mode: 'near' | 'drawn' | 'listed' | 'residents';
  directory?: boolean;
}) {
  const residents = mode === 'residents';
  return (
    <footer className="places-notes">
      {residents && <p>{text(language, 'places.resLimit')}</p>}
      {directory && <p>{text(language, 'places.limit')}</p>}
      {(mode === 'near' || mode === 'drawn') && (
        <p>
          {text(
            language,
            mode === 'near' ? 'places.distance' : 'places.noDistance',
          )}
        </p>
      )}
      {(mode === 'listed' || residents) && (
        <p>{text(language, 'places.separate')}</p>
      )}
      <p>{text(language, residents ? 'places.countTest' : 'places.test')}</p>
    </footer>
  );
}
