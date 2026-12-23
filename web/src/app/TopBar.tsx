/**
 * The look's top bar (S3-T15, ported from web/spikes/look/shell.ts): the
 * wordmark at the inline start, search, display controls, the other language
 * and Reset. The bar follows the language's direction, so Arabic mirrors it.
 */
import { useState } from 'react';
import { direction, text, type Language } from '../i18n';
import { AddressSearch } from '../controls/AddressSearch';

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
  opening?: boolean;
}) {
  const [displayOpen, setDisplayOpen] = useState(false);
  const glyph = paused ? 'play' : 'pause';
  return (
    <header
      className="topbar"
      inert={inert}
      data-part="topbar"
      dir={direction(language)}
      aria-label={text(language, 'topbar.label')}
    >
      {!opening && (
        <>
          <p className="wordmark" lang="en">
            {text(language, 'topbar.wordmark')}
          </p>
          <div data-part="ask-bar">
            <AddressSearch key={askKey} language={language}>
              <button type="button" onClick={onGazetteer}>
                {text(language, 'draw.gazetteerOnly')}
              </button>
            </AddressSearch>
          </div>
        </>
      )}
      <div
        className="display-controls"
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
          {text(language, opening ? 'opening.display' : 'topbar.label')}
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
        lang={language === 'en' ? 'ar' : 'en'}
        onClick={onLanguage}
      >
        {text(language, 'language.switch')}
      </button>
      <button type="button" data-control="reset" onClick={onReset}>
        {text(language, opening ? 'opening.reset' : 'story.reset')}
      </button>
    </header>
  );
}
