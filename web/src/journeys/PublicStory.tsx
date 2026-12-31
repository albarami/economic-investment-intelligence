import { useEffect, useId, useRef, useState } from 'react';
import type { Presented } from '../controls/present';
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
  usePort,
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
import { loadPublicLayer } from '../api/public-layer';
import { acceptPayload } from '../stage/layers/refuse';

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
  const map = usePort();
  const reasonId = useId();
  const missing = !area.presented?.showLayers && !pending;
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
        aria-describedby={missing ? reasonId : undefined}
        onClick={() => {
          if (selectedAreaRequest()) onRun();
        }}
      >
        {text(language, 'story.next')}
      </button>
      {missing && (
        <p className="story-reason" id={reasonId}>
          {text(
            language,
            besideAnswer || named || !map ? 'guide.needed' : 'guide.missing',
          )}
        </p>
      )}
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

/** Resolve names carry no coordinates. Only the exact, verified public point
 * can move the map before the visitor chooses a size. */
function useSitePreview(key: string | undefined) {
  const port = usePort();
  const [unplaced, setUnplaced] = useState<string>();
  useEffect(() => {
    if (!key || !port?.preview) return;
    const preview = port.preview;
    const request = loadPublicLayer('landmarks');
    let restore: (() => void) | undefined;
    let current = true;
    void request
      .then(({ payload, registry, status }) => {
        if (!current) return;
        const accepted = status === 'ok' && acceptPayload(payload, registry);
        const point =
          accepted &&
          accepted.ok &&
          accepted.draw.layers
            .find((layer) => layer.key === 'landmarks')
            ?.features.find(
              (feature) =>
                feature.feature_id === 'landmarks:' + key &&
                feature.geometry_kind === 'point',
            );
        if (point && point.position) {
          const [longitude, latitude] = point.position;
          restore = preview({ longitude, latitude });
          setUnplaced(undefined);
        } else setUnplaced(key);
      })
      .catch(() => {
        if (current) setUnplaced(key);
      });
    return () => {
      current = false;
      request.abort();
      restore?.();
    };
  }, [port, key]);
  return !key || key === unplaced;
}

/** The guide and picker must both drop the old name for a drawn area. */
export function sitePlace(
  named: PlaceCandidate | null | undefined,
  presented: Presented | null,
) {
  return presented?.showLayers && !presented.namedPlace ? null : named;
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
  const place = sitePlace(onNamed ? named : chosen, area.presented);
  const needsReach = useSitePreview(
    !area.presented && place?.place_kind === 'landmark' ? place.key : undefined,
  );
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
          <>
            {!area.presented && needsReach && (
              <p role="status">{text(language, 'market.sheet.zoomGap')}</p>
            )}
            <p data-reach-note="">{text(language, 'market.sheet.reach')}</p>
            <strong aria-hidden="true">{text(language, 'input.yours')}</strong>
            <div
              className="named-presets"
              role="group"
              aria-label={text(language, 'input.yours')}
              data-part="named-presets"
              ref={sizes}
            >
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
                      grouped
                      value={preset.value}
                      unit={preset.unit}
                      recordId={preset.recordId}
                    />
                  </button>
                ),
              )}
            </div>
          </>
        ) : null}
      </details>
    </>
  );
}
