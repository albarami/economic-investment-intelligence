import { questionText } from '../answer/questions';
import { useEffect, useId } from 'react';
import { text, type Language } from '../../i18n';
import { hasDestination } from './routes';
import { groups } from './groups';

type Props = {
  language: Language;
  onChoose: (key: string) => void;
  onClose: () => void;
  onSite: () => void;
  onGuided: () => void;
};

export function Topics({
  language,
  onChoose,
  onClose,
  onSite,
  onGuided,
}: Props) {
  const heading = useId();
  // Language and theme can move focus into the bar while topics stay open.
  useEffect(() => {
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !event.defaultPrevented) onClose();
    }
    document.addEventListener('keydown', escape);
    return () => document.removeEventListener('keydown', escape);
  }, [onClose]);

  function action(key: string) {
    return (
      <button
        key={key}
        type="button"
        data-topic={key}
        onClick={() => onChoose(key)}
      >
        {questionText(key, language)}
      </button>
    );
  }

  return (
    <section role="region" aria-labelledby={heading} className="opening-topics">
      <header>
        <h2 id={heading}>{text(language, 'atlas.top')}</h2>
        <button type="button" autoFocus onClick={onClose}>
          {text(language, 'drawer.close')}
        </button>
      </header>
      <div className="topic-list">
        {groups.map(([title, keys]) => {
          const later = keys.filter((key) => !hasDestination(key));
          return (
            <section key={title} data-group={title}>
              <h3>{text(language, title)}</h3>
              {keys.filter(hasDestination).map(action)}
              {later.length > 0 && (
                <>
                  <h4>{text(language, 'opening.unavailable')}</h4>
                  {later.map(action)}
                </>
              )}
            </section>
          );
        })}
        <button type="button" data-atlas-site="" onClick={onSite}>
          {text(language, 'opening.action.site')}
        </button>
        <button type="button" data-action="guided-story" onClick={onGuided}>
          {text(language, 'opening.guided')}
        </button>
      </div>
    </section>
  );
}
