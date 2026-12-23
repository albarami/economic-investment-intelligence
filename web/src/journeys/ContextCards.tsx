/** Select a returned observation; the existing card owns every disclosure level. */
import { useState } from 'react';
import type { PopulationCard } from '../api/public-opening';
import {
  PublicContextCard,
  type ContextPayload,
} from '../cards/PublicContextCard';
import { contextFamilies } from '../cards/public-context-contract';
import { fragmentField } from '../brief/catalogue';
import { FactChip } from '../facts/FactChip';
import type { FactRegistry } from '../facts/registry';
import { text, type Language } from '../i18n';

export interface PopulationChoice {
  sex: PopulationCard['sex'];
  cards?: readonly PopulationCard[] | 'loading' | 'unavailable';
  choose: (sex: PopulationCard['sex']) => void;
}

/** Keep the original age selector stable across category changes. */
function populationObservation(
  total: PopulationCard,
  choice: PopulationChoice,
): ContextPayload | 'loading' | 'unavailable' {
  if (choice.sex === 'none') return total;
  if (typeof choice.cards === 'string') return choice.cards;
  return (
    choice.cards?.find(
      (card) => card.ageBand === total.ageBand && card.sex === choice.sex,
    ) ?? { family: total.family, state: 'no_data', reason: 'missing_input' }
  );
}

export function ContextCards({
  cards,
  population,
  registry,
  language,
  onOpen,
  chosenArea = false,
}: {
  cards: readonly ContextPayload[];
  population?: PopulationChoice;
  registry: FactRegistry;
  language: Language;
  onOpen: (id: string) => void;
  /** The story's area cards are for the chosen area; a named-place card is not. */
  chosenArea?: boolean;
}) {
  const [selection, setSelection] = useState<Record<string, string>>({});
  const [active, setActive] = useState('');
  const available = Object.keys(contextFamilies).filter((family) =>
    cards.some((card) => card.family === family),
  );
  const shown = available.includes(active) ? active : available[0];
  return (
    <>
      <div
        className="context-tabs"
        role="group"
        aria-label={text(language, 'story.cards')}
      >
        {available.map((family) => (
          <button
            type="button"
            key={family}
            data-context-tab={family}
            aria-pressed={shown === family}
            onClick={() => setActive(family)}
          >
            {fragmentField(
              family,
              language === 'ar' ? 'template_ar' : 'template_en',
            )}
          </button>
        ))}
      </div>
      {Object.keys(contextFamilies).map((family) => {
        const options = cards.filter((card) => card.family === family);
        const selected =
          options.find(
            (card) =>
              card.state === 'ready' && card.factId === selection[family],
          ) ?? options[0];
        if (!selected) return null;
        const total =
          selected.family === 'population_age_sex' &&
          selected.state === 'ready' &&
          selected.sex === 'none'
            ? selected
            : null;
        const observation =
          total && population
            ? populationObservation(total, population)
            : selected;
        return (
          <div
            key={family}
            data-context-deck={family}
            hidden={family !== shown}
          >
            {total && population ? (
              <div
                className="context-tabs"
                role="group"
                aria-label={
                  fragmentField(family, `template_${language}`) ?? undefined
                }
              >
                {(['none', 'female', 'male'] as const).map((sex) => (
                  <button
                    type="button"
                    key={sex}
                    aria-pressed={population.sex === sex}
                    onClick={() => population.choose(sex)}
                  >
                    {fragmentField('context_' + sex, `template_${language}`)}
                  </button>
                ))}
              </div>
            ) : null}
            {options.length > 1 ? (
              <details className="context-options">
                <summary>
                  {fragmentField(
                    family,
                    language === 'ar' ? 'template_ar' : 'template_en',
                  )}
                </summary>
                {options.map((option) =>
                  option.state === 'ready' ? (
                    <button
                      type="button"
                      key={option.factId}
                      data-observation={option.factId}
                      aria-pressed={option === selected}
                      onClick={() =>
                        setSelection({ ...selection, [family]: option.factId })
                      }
                    >
                      {option.family === 'population_age_sex' &&
                      option.ageBand ? (
                        <FactChip
                          variant="reference"
                          language={language}
                          kind="published_text"
                          value={option.ageBand}
                          recordId={option.factId}
                        />
                      ) : null}
                      {option.family === 'venue_busyness' ? (
                        <>
                          <span>
                            {fragmentField(
                              'context_' + option.day,
                              language === 'ar' ? 'template_ar' : 'template_en',
                            )}
                          </span>
                          <FactChip
                            variant="reference"
                            language={language}
                            kind="published_text"
                            value={option.hour}
                            recordId={option.factId}
                          />
                        </>
                      ) : null}
                    </button>
                  ) : null,
                )}
              </details>
            ) : null}
            {observation === 'loading' ? (
              <p role="status">{text(language, 'story.loading')}</p>
            ) : observation === 'unavailable' ? (
              <p role="alert">{text(language, 'story.unavailable')}</p>
            ) : (
              <PublicContextCard
                language={language}
                registry={registry}
                payload={observation}
                onOpen={onOpen}
              />
            )}
            {chosenArea && family !== 'venue_busyness' ? (
              <p className="story-caption" data-part="chosen-area">
                {text(language, 'story.chosenArea')}
              </p>
            ) : null}
          </div>
        );
      })}
    </>
  );
}
