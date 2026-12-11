/**
 * The map column. With no extract the page draws land and sea and
 * does not construct a map or request a tile.
 */
import { useEffect, useRef, useState } from 'react';

import { text, type Language } from '../i18n';
import { directiveAccepted, type AnswerDirective } from '../brief/catalogue';
import { extractStyle, type BasemapRequest } from './basemap';
import type { MapHandle } from './map-boot';

export type StagePhase =
  'loading' | 'ready' | 'paused' | 'error' | 'asset-absent';

export type MapStarter = (
  container: HTMLElement,
  style: ReturnType<typeof extractStyle>,
) => MapHandle | Promise<MapHandle>;

export function Stage({
  language,
  theme,
  extractUrl,
  paused = false,
  directive = null,
  mapStarter,
  inert = false,
}: {
  language: Language;
  theme: 'dark' | 'light';
  extractUrl: string | null;
  paused?: boolean;
  directive?: AnswerDirective | null;
  mapStarter?: MapStarter;
  inert?: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const requestKey = `${theme}|${language}|${extractUrl ?? ''}`;
  const [result, setResult] = useState<{
    key: string;
    phase: 'loading' | 'ready' | 'error';
  }>({ key: '', phase: 'loading' });
  const live = extractUrl !== null && !paused;
  const phase: StagePhase = !live
    ? extractUrl === null
      ? 'asset-absent'
      : 'paused'
    : result.key === requestKey
      ? result.phase
      : 'loading';
  const bound =
    directive === null
      ? 'none'
      : directiveAccepted(directive.name, directive.fields)
        ? 'unbound'
        : 'rejected';

  useEffect(() => {
    if (extractUrl === null || paused) return;
    const node = host.current;
    if (!node) return;
    let removed = false;
    let handle: MapHandle | undefined;
    const request: BasemapRequest = { theme, language, extractUrl };
    const style = extractStyle(request);
    const begin = mapStarter ?? loadStarter();
    const key = `${theme}|${language}|${extractUrl}`;
    void Promise.resolve()
      .then(() => begin(node, style))
      .then((next) => {
        if (removed) {
          next.remove();
          return;
        }
        handle = next;
        setResult({ key, phase: 'ready' });
      })
      .catch(() => {
        if (!removed) setResult({ key, phase: 'error' });
      });
    return () => {
      removed = true;
      handle?.remove();
    };
  }, [extractUrl, paused, theme, language, mapStarter]);

  if (phase === 'asset-absent') {
    return (
      <section
        className="stage stage-plain"
        lang={language}
        dir="ltr"
        data-state="asset-absent"
        data-directive={bound}
        aria-label={text(language, 'shell.stage')}
        inert={inert ? true : undefined}
      >
        <div className="stage-sea" data-part="sea">
          <span className="visually-hidden">{text(language, 'stage.sea')}</span>
        </div>
        <div className="stage-land" data-part="land">
          <span className="visually-hidden">
            {text(language, 'stage.land')}
          </span>
        </div>
        <MapCredits language={language} />
      </section>
    );
  }

  return (
    <section
      className="stage"
      lang={language}
      dir="ltr"
      data-state={phase}
      data-directive={bound}
      aria-label={text(language, 'shell.stage')}
      inert={inert ? true : undefined}
    >
      <div ref={host} className="stage-host" />
      <p className="stage-status">{text(language, phaseKey(phase))}</p>
      <MapCredits language={language} />
    </section>
  );
}

function MapCredits({ language }: { language: Language }) {
  return (
    <p className="stage-credits" data-part="attribution">
      {text(language, 'stage.attribution')}
    </p>
  );
}

function phaseKey(
  phase: Exclude<StagePhase, 'asset-absent'>,
): 'stage.loading' | 'stage.ready' | 'stage.paused' | 'stage.error' {
  if (phase === 'ready') return 'stage.ready';
  if (phase === 'paused') return 'stage.paused';
  if (phase === 'error') return 'stage.error';
  return 'stage.loading';
}

function loadStarter(): MapStarter {
  return async (container, style) => {
    const boot = await import('./map-boot');
    return boot.startMap(container, style);
  };
}
