/**
 * The map column. With no extract the page draws land and sea and
 * does not construct a map or request a tile.
 */
import { useEffect, useRef, useState } from 'react';

import { direction, text, type Language } from '../i18n';
import { directiveAccepted, type AnswerDirective } from '../brief/catalogue';
import { extractStyle, type BasemapRequest } from './basemap';
import type { MapHandle, OverlayMount } from './map-boot';
import type { LayerPayload } from './layers/payload';
import { LayerPlate, PublicLayers } from './layers/PublicLayers';
import type { FactRegistry } from '../facts/registry';
import { FactChip } from '../facts/FactChip';
import {
  parseModes,
  selectedMode,
  type MapMode,
  type MapModes,
} from './map-modes';
import { requestLocal } from '../api/address-search.mjs';
import { MapModeSwitch } from './MapModeSwitch';
import { clockDay, clockTimestamp } from './clock';
import { ClockScrubber } from './ClockScrubber';
import { Swipe, type ComparisonInput } from './Swipe';

const UNAVAILABLE: MapModes = {
  open: { available: true, reason: null },
  satellite: { available: false, reason: 'network' },
  photoreal: { available: false, reason: 'network' },
};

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
  comparison = null,
  dayBasis,
}: {
  comparison?: ComparisonInput | null;
  dayBasis?: string;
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
  const [reportedModes, setModes] = useState<MapModes>(UNAVAILABLE);
  const modes: MapModes = {
    ...reportedModes,
    photoreal: { available: false, reason: 'renderer_unavailable' },
  };
  const [fraction, setFraction] = useState('0');
  const currentFraction = useRef('0');
  const [requested, setRequested] = useState<MapMode>('open');
  const mode = selectedMode(requested, modes);
  const needsMap = extractUrl !== null || mode !== 'open';
  const [credit, setCredit] = useState({ mode: 'open' as MapMode, text: '' });
  const activeHandle = useRef<MapHandle | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    void requestLocal('/api/map-modes', {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then(async (response) =>
        response.ok ? parseModes(await response.json()) : null,
      )
      .then((value) => {
        if (!controller.signal.aborted) setModes(value ?? UNAVAILABLE);
      })
      .catch(() => {
        if (!controller.signal.aborted) setModes(UNAVAILABLE);
      });
    return () => controller.abort();
  }, []);
  const controls = (
    <div className="map-controls" dir={direction(language)}>
      <MapModeSwitch
        language={language}
        modes={modes}
        selected={mode}
        onChange={setRequested}
      />
      {needsMap ? (
        <ClockScrubber
          language={language}
          dayBasis={dayBasis}
          fraction={fraction}
          onFractionChange={(value) => {
            currentFraction.current = value;
            setFraction(value);
          }}
          onChange={(timestamp) => activeHandle.current?.setClock?.(timestamp)}
        />
      ) : null}
      {comparison && registry ? (
        <Swipe
          language={language}
          comparison={comparison}
          registry={registry}
          onOpen={onOpenChain ?? (() => undefined)}
        />
      ) : null}
    </div>
  );
  const host = useRef<HTMLDivElement>(null);
  const requestKey = `${theme}|${language}|${extractUrl ?? ''}`;
  const [result, setResult] = useState<{
    key: string;
    phase: 'loading' | 'ready' | 'error';
  }>({ key: '', phase: 'loading' });
  const live = needsMap && !paused;
  const phase: StagePhase = !live
    ? !needsMap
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
    if (!needsMap || paused) return;
    const node = host.current;
    if (!node) return;
    let removed = false;
    let handle: MapHandle | undefined;
    const request: BasemapRequest = { theme, language, extractUrl };
    const style = extractStyle(request);
    const begin = mapStarter ?? loadStarter();
    const key = requestKey;
    void Promise.resolve()
      .then(() => begin(node, style))
      .then(async (next) => {
        if (removed) {
          next.remove();
          return;
        }
        handle = next;
        activeHandle.current = next;
        const facts = registry;
        if (layerPayload && facts) {
          const overlay = overlayFactory
            ? overlayFactory(layerPayload, facts)
            : await loadOverlay(layerPayload, style, facts);
          if (removed) return;
          next.mountOverlay(overlay);
        }
        if (removed) return;
        const initialClock = clockTimestamp(
          clockDay(dayBasis),
          Number(currentFraction.current),
        );
        if (initialClock !== null) next.setClock?.(initialClock);
        setResult({ key, phase: 'ready' });
      })
      .catch(() => {
        if (!removed) setResult({ key, phase: 'error' });
      });
    return () => {
      removed = true;
      activeHandle.current = null;
      handle?.remove();
    };
  }, [
    extractUrl,
    requestKey,
    needsMap,
    dayBasis,
    paused,
    theme,
    language,
    mapStarter,
    layerPayload,
    overlayFactory,
    registry,
  ]);

  useEffect(() => {
    const handle = activeHandle.current;
    if (!handle || phase !== 'ready') return;
    let current = true;
    void handle
      .setMode?.(mode, (value) => {
        if (current) setCredit({ mode, text: value });
      })
      .catch(() => {
        if (current) {
          setRequested('open');
          setModes((previous) => ({
            ...previous,
            [mode]: { available: false, reason: 'network' },
          }));
        }
      });
    return () => {
      current = false;
    };
  }, [mode, phase, requestKey]);

  useEffect(() => {
    const handle = activeHandle.current;
    if (!handle || phase !== 'ready') return;
    const controller = new AbortController();
    const unsubscribe = handle.onModeError?.((failed) => {
      setRequested('open');
      setModes((previous) => ({
        ...previous,
        [failed]: { available: false, reason: 'network' },
      }));
      void requestLocal('/api/map-modes', {
        cache: 'no-store',
        signal: controller.signal,
      })
        .then(async (response) =>
          response.ok ? parseModes(await response.json()) : null,
        )
        .then((next) => {
          if (!controller.signal.aborted && next)
            setModes({
              ...next,
              [failed]: next[failed].available
                ? { available: false, reason: 'network' }
                : next[failed],
            });
        })
        .catch(() => undefined);
    });
    return () => {
      controller.abort();
      unsubscribe?.();
    };
  }, [phase, requestKey]);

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
        {controls}
        <MapCredits
          language={language}
          mode={mode}
          credit={credit.mode === mode ? credit.text : ''}
        />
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
      {controls}
      <MapCredits
        language={language}
        mode={mode}
        credit={credit.mode === mode ? credit.text : ''}
      />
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

export function MapCredits({
  language,
  mode = 'open',
  credit = '',
}: {
  language: Language;
  mode?: MapMode;
  credit?: string;
}) {
  if (mode === 'photoreal')
    return (
      <p
        className="stage-credits"
        data-part="attribution"
        dir={direction(language)}
      >
        <span dir="auto">
          <FactChip
            variant="reference"
            language={language}
            kind="published_text"
            value={credit}
            recordId="photoreal-credit"
          />
        </span>
      </p>
    );
  return (
    <div
      className="stage-credits"
      data-part="attribution"
      dir={direction(language)}
    >
      <p>{text(language, 'stage.attribution')}</p>
      {mode === 'satellite' && credit ? (
        <details>
          <summary>{text(language, 'mapModes.credits')}</summary>
          <p dir="auto">
            <FactChip
              variant="reference"
              language={language}
              kind="published_text"
              value={credit}
              recordId="satellite-credit"
            />
          </p>
        </details>
      ) : null}
    </div>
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
    true,
  );
}

function loadStarter(): MapStarter {
  return async (container, style) => {
    const boot = await import('./map-boot');
    return boot.startMap(container, style);
  };
}
