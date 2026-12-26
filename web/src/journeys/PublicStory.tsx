import { useEffect, useRef, useState } from 'react';
import type { ContextPayload } from '../cards/PublicContextCard';
import { ContextCards, type PopulationChoice } from './ContextCards';
import { Brief } from '../brief/Brief';
import { fragmentField } from '../brief/catalogue';
import { FactChip } from '../facts/FactChip';
import type { FactRegistry } from '../facts/registry';
import { text, type Language } from '../i18n';
import { useArea } from '../state/store';
import {
  leaveArea,
  selectedAreaRequest,
  submitPlaceArea,
} from '../state/area-actions';
import {
  DISTANCE_PRESETS,
  WALK_PRESETS,
  DRIVE_PRESETS,
} from '../controls/presets';
import { CandidateName } from './CandidateName';
import { ResolvePicker } from './ResolvePicker';
import type { PlaceCandidate } from '../api/areas';

export function PublicStory({
  language,
  registry,
  cards,
  population,
  pending,
  failed,
  onRun,
  onOpen,
  onReset,
  named,
  onNamed,
  besideAnswer = false,
}: {
  besideAnswer?: boolean;
  language: Language;
  registry: FactRegistry | null;
  cards: readonly ContextPayload[];
  population?: PopulationChoice;
  pending: boolean;
  failed: boolean;
  onRun: () => void;
  onOpen: (factId: string) => void;
  onReset: () => void;
  /** The place that was pressed under the search of the opening. */
  named?: PlaceCandidate | null;
  onNamed?: (place: PlaceCandidate, changed: boolean) => void;
}) {
  const area = useArea();
  return (
    <section
      className="public-story"
      data-scene="area"
      data-optional={besideAnswer || undefined}
    >
      {!besideAnswer && <h1>{text(language, 'opening.action.site')}</h1>}
      <SitePicker
        besideAnswer={besideAnswer}
        language={language}
        named={named}
        onNamed={onNamed}
        answered={!!cards.length}
      />
      <button
        type="button"
        data-action="story-next"
        disabled={!area.presented?.showLayers || pending}
        onClick={() => {
          if (selectedAreaRequest()) onRun();
        }}
      >
        {text(language, 'story.next')}
      </button>
      {pending ? <p role="status">{text(language, 'story.loading')}</p> : null}
      {failed ? (
        <p role="alert">{text(language, 'story.unavailable')}</p>
      ) : null}
      {registry && cards.length ? (
        <>
          <Brief
            language={language}
            registry={registry}
            draft={null}
            onOpen={onOpen}
          />
          <ContextCards
            language={language}
            registry={registry}
            cards={cards}
            population={population}
            onOpen={onOpen}
            chosenArea
          />
          <p data-fragment="foundation_decision">
            {fragmentField(
              'foundation_decision',
              language === 'ar' ? 'cheapest_test_ar' : 'cheapest_test_en',
            )}
          </p>
        </>
      ) : null}
      <button type="button" data-action="story-reset" onClick={onReset}>
        {text(language, 'opening.reset')}
      </button>
    </section>
  );
}

/** Naming the site and choosing its reach are separate decisions. */
export function SitePicker({
  language,
  named,
  onNamed,
  initialPlace,
  besideAnswer = false,
  answered = false,
}: {
  language: Language;
  named?: PlaceCandidate | null;
  onNamed?: (place: PlaceCandidate, changed: boolean) => void;
  answered?: boolean;
  besideAnswer?: boolean;
  initialPlace?: string;
}) {
  const area = useArea();
  const [chosen, setPlace] = useState<PlaceCandidate | null>(named ?? null);
  const sizes = useRef<HTMLDivElement>(null);
  // That place arrives chosen: its sizes come into view, and the first one
  // takes the focus. No area is asked before a size is pressed.
  useEffect(() => {
    const first = sizes.current?.querySelector('button');
    first?.scrollIntoView?.({ block: 'nearest' });
    first?.focus();
  }, [named]);
  // An area drawn on the map is not the place that was named before it.
  const place =
    area.presented?.showLayers && !area.presented.namedPlace
      ? null
      : onNamed
        ? named
        : chosen;
  return (
    <>
      {' '}
      {place ? (
        <p data-part="place-selected">
          <span className="selection-caption">
            {text(language, 'story.placeLabel')}
          </span>
          <CandidateName language={language} names={place} />
        </p>
      ) : null}
      <details
        className="story-selection"
        key={answered ? 'result' : 'selection'}
        open={!answered && (!besideAnswer || !!place)}
      >
        <summary>
          {text(language, besideAnswer ? 'atlas.siteStep' : 'story.selection')}
        </summary>
        <ResolvePicker
          key={initialPlace}
          initialPlace={place ? undefined : initialPlace}
          language={language}
          kind="place"
          onSelect={(candidate) => {
            if (candidate.kind !== 'place') return;
            // The area and the cards of the place before go with its name.
            const changed = candidate.key !== place?.key;
            if (onNamed) onNamed(candidate, changed);
            else {
              if (changed) leaveArea();
              setPlace(candidate);
            }
          }}
        />
        <p className="story-caption">
          {text(language, 'layers.boundaries.absent')}
        </p>
        {place ? (
          <div className="named-presets" data-part="named-presets" ref={sizes}>
            {[...DISTANCE_PRESETS, ...WALK_PRESETS, ...DRIVE_PRESETS].map(
              (preset) => (
                <button
                  type="button"
                  key={preset.id}
                  data-place-preset={preset.id}
                  onClick={() => {
                    void submitPlaceArea(place.key, preset.id);
                  }}
                >
                  <span>
                    {text(
                      language,
                      preset.mode === 'distance'
                        ? 'draw.radius'
                        : preset.mode === 'walk'
                          ? 'draw.mode.walk'
                          : 'draw.mode.drive',
                    )}
                  </span>
                  <FactChip
                    variant="input"
                    language={language}
                    kind="preset"
                    value={preset.value}
                    unit={preset.unit}
                    recordId={preset.recordId}
                  />
                </button>
              ),
            )}
          </div>
        ) : null}
      </details>
    </>
  );
}
