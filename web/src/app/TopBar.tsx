/**
 * The look's top bar (S3-T15, ported from web/spikes/look/shell.ts): the
 * wordmark at the inline start, search, display controls, the other language
 * and Reset. The bar follows the language's direction, so Arabic mirrors it.
 */
import { Glyph, Identity } from '../atlas/Identity';
import { useContext, useId, useState, type Ref } from 'react';
import { direction, text, type Language } from '../i18n';
import { AddressCameraContext, AddressSearch } from '../controls/AddressSearch';

export type Theme = 'dark' | 'light';

/** Outline glyphs on the look's 24 px grid (DES-45), drawn beside a word. */
const MOTION_GLYPH = {
  pause: 'M9 6v12M15 6v12',
  play: 'M8 5.5v13l10.5-6.5z',
} as const;

export function TopBar({
  language,
  theme,
  paused,
  onTheme,
  onMotion,
  onLanguage,
  onReset,
  onGazetteer,
  askKey,
  inert,
  resetFree,
  resetRef,
  opening,
}: {
  language: Language;
  theme: Theme;
  paused: boolean;
  onTheme: (theme: Theme) => void;
  onMotion: () => void;
  onLanguage: () => void;
  onReset: () => void;
  onGazetteer: () => void;
  askKey: number;
  inert?: boolean;
  /** Laptop and wall: Reset stays live while the open drawer holds the rest. */
  resetFree?: boolean;
  resetRef?: Ref<HTMLButtonElement>;
  opening?: boolean;
}) {
  const [displayOpen, setDisplayOpen] = useState(false);
  const id = useId();
  const scopeId = useContext(AddressCameraContext) ? undefined : id;
  const glyph = paused ? 'play' : 'pause';
  // With Reset free each other part is held alone; otherwise the whole bar is.
  const held = inert && resetFree ? true : undefined;
  return (
    <>
      {opening && <Identity language={language} inert={inert} />}
      <header
        className="topbar"
        inert={inert && !resetFree}
        data-part="topbar"
        dir={direction(language)}
        aria-label={text(language, 'topbar.label')}
      >
        {!opening && (
          <>
            <Identity language={language} inert={held} />
            <div data-part="ask-bar" inert={held}>
              <AddressSearch key={askKey} language={language}>
                <button
                  type="button"
                  aria-describedby={scopeId}
                  data-control="gazetteer"
                  onClick={onGazetteer}
                >
                  {text(language, 'atlas.list')}
                </button>
              </AddressSearch>
              {scopeId && (
                <span id={scopeId} hidden>
                  {text(language, 'atlas.scope')}
                </span>
              )}
            </div>
          </>
        )}
        <div
          className="display-controls"
          inert={held}
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget))
              setDisplayOpen(false);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape' && displayOpen) {
              event.stopPropagation();
              setDisplayOpen(false);
              event.currentTarget.querySelector('button')?.focus();
            }
          }}
        >
          <button
            type="button"
            className="display-toggle"
            aria-expanded={displayOpen}
            onClick={() => setDisplayOpen(!displayOpen)}
          >
            <Glyph name="sun" />
            <span>
              {text(language, opening ? 'opening.display' : 'topbar.label')}
            </span>
          </button>
          <div className="display-options">
            <div
              className="segmented"
              role="group"
              aria-label={text(language, 'theme.label')}
            >
              {(['dark', 'light'] as const).map((value) => (
                <button
                  type="button"
                  key={value}
                  data-control={`theme-${value}`}
                  aria-pressed={theme === value}
                  onClick={() => onTheme(value)}
                >
                  {text(language, `theme.${value}`)}
                </button>
              ))}
            </div>
            <button
              type="button"
              data-control="motion"
              aria-pressed={paused}
              onClick={onMotion}
            >
              <svg
                className="control-glyph"
                data-glyph={glyph}
                viewBox="0 0 24 24"
                aria-hidden="true"
                focusable="false"
              >
                <path d={MOTION_GLYPH[glyph]} />
              </svg>
              <span>
                {text(language, paused ? 'motion.resume' : 'motion.pause')}
              </span>
            </button>
          </div>
        </div>
        <button
          type="button"
          data-control="language"
          data-action="language"
          inert={held}
          lang={language === 'en' ? 'ar' : 'en'}
          onClick={onLanguage}
        >
          {text(language, 'language.switch')}
        </button>
        <button
          type="button"
          data-control="reset"
          ref={resetRef}
          onClick={(event) => {
            // Pressed beside the open drawer, Reset keeps the focus in view.
            if (held) event.currentTarget.focus();
            onReset();
          }}
        >
          {text(language, opening ? 'opening.reset' : 'story.reset')}
        </button>
      </header>
    </>
  );
}
