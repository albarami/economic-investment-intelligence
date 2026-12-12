/**
 * The map column. With no extract the page draws land and sea and
 * does not construct a map or request a tile.
 */
import { useEffect, useRef, useState } from 'react';

import { text, type Language } from '../i18n';
import { directiveAccepted, type AnswerDirective } from '../brief/catalogue';
import { extractStyle, type BasemapRequest } from './basemap';
import type { MapHandle, OverlayMount } from './map-boot';
import type { LayerPayload } from './layers/payload';
import { LayerPlate, PublicLayers } from './layers/PublicLayers';
import type { FactRegistry } from '../facts/registry';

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
  layerPayload = null,
  registry = null,
  onOpenChain,
  overlayFactory,
}: {
  language: Language;
  theme: 'dark' | 'light';
  extractUrl: string | null;
  paused?: boolean;
  directive?: AnswerDirective | null;
  mapStarter?: MapStarter;
  inert?: boolean;
  layerPayload?: LayerPayload | null;
  registry?: FactRegistry | null;
  onOpenChain?: (factId: string) => void;
  overlayFactory?: (
    payload: LayerPayload,
    registry: FactRegistry | null,
  ) => OverlayMount;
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
      .then(async (next) => {
        if (removed) {
          next.remove();
          return;
        }
        handle = next;
        const facts = registry;
        if (layerPayload && facts) {
          const overlay = overlayFactory
            ? overlayFactory(layerPayload, facts)
            : await loadOverlay(layerPayload, style, facts);
          next.mountOverlay(overlay);
        }
        setResult({ key, phase: 'ready' });
      })
      .catch(() => {
        if (!removed) setResult({ key, phase: 'error' });
      });
    return () => {
      removed = true;
      handle?.remove();
    };
  }, [
    extractUrl,
    paused,
    theme,
    language,
    mapStarter,
    layerPayload,
    overlayFactory,
    registry,
  ]);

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
        <LayerChrome
          language={language}
          payload={layerPayload}
          registry={registry}
          onOpenChain={onOpenChain}
        />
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
      <LayerChrome
        language={language}
        payload={layerPayload}
        registry={registry}
        onOpenChain={onOpenChain}
      />
    </section>
  );
}

function LayerChrome({
  language,
  payload,
  registry,
  onOpenChain,
}: {
  language: Language;
  payload: LayerPayload | null;
  registry: FactRegistry | null;
  onOpenChain?: (factId: string) => void;
}) {
  if (!payload) return null;
  if (!registry) {
    return (
      <LayerPlate language={language}>
        <p data-part="layer-refusal" data-refusal="registry_absent">
          {text(language, 'layers.refused.registry')}
        </p>
      </LayerPlate>
    );
  }
  return (
    <PublicLayers
      payload={payload}
      language={language}
      registry={registry}
      onOpenChain={onOpenChain ?? (() => undefined)}
    />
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

async function loadOverlay(
  payload: LayerPayload,
  style: ReturnType<typeof extractStyle>,
  registry: FactRegistry,
): Promise<OverlayMount> {
  const overlay = await import('./layers/overlay');
  return overlay.overlayFor(
    payload,
    overlay.firstLabelLayerId(style),
    registry,
  );
}

function loadStarter(): MapStarter {
  return async (container, style) => {
    const boot = await import('./map-boot');
    return boot.startMap(container, style);
  };
}
