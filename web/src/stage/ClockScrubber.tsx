/** Direct input has no playback, including when reduced motion is requested. */
import { useState } from 'react';

import { FactChip } from '../facts/FactChip';
import { direction, text, type Language } from '../i18n';
import { clockDay, clockTimestamp } from './clock';

export function ClockScrubber({
  language,
  dayBasis,
  fraction,
  resets = 0,
  onFractionChange,
  onChange,
}: {
  language: Language;
  dayBasis?: string;
  fraction: string;
  /** How often the page was reset: a reset takes unfinished text away. */
  resets?: number;
  onFractionChange: (fraction: string) => void;
  onChange: (timestamp: number) => void;
}) {
  const day = clockDay(dayBasis);
  // Text that is no hour stays in the field alone: it is not an hour that the
  // visitor set, and the map, the slider and the night layer do not follow it.
  const [draft, setDraft] = useState<string | null>(null);
  const basis = `${resets} ${fraction}`;
  const [shown, setShown] = useState(basis);
  if (shown !== basis) {
    setShown(basis);
    setDraft(null);
  }
  const change = (value: string) => {
    const timestamp =
      value.trim() === '' ? null : clockTimestamp(day, Number(value));
    if (timestamp === null) {
      setDraft(value);
      return;
    }
    setDraft(null);
    onFractionChange(value);
    onChange(timestamp);
  };
  return (
    <section
      className="clock-control"
      data-clock
      data-animation="none"
      dir={direction(language)}
      aria-label={text(language, 'clock.label')}
    >
      <p>{text(language, 'clock.label')}</p>
      <FactChip
        variant="reference"
        language={language}
        kind="calendar_date"
        value={day}
        recordId={day}
      />
      <input
        type="range"
        min="0"
        max="1"
        step="any"
        value={fraction}
        aria-label={text(language, 'clock.label')}
        onChange={(event) => change(event.target.value)}
      />
      <p>{text(language, 'clock.input')}</p>
      <FactChip
        variant="input"
        language={language}
        value={draft ?? fraction}
        onChange={change}
        presets={[]}
      />
    </section>
  );
}
