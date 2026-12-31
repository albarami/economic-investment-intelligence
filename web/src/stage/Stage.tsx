import { OpeningMarks } from './layers/OpeningMarks';
import {
  AnswerSubjectCredits,
  AnswerSubjectMarks,
  drawnSubject,
} from './layers/answer-subject';
import type { MapSubject } from '../journeys/answer/contract';
import { OpeningCredit, OpeningLegend } from './layers/OpeningCredit';
import type { OpeningPoint, OpeningView } from './layers/opening';
import { FactChip } from '../facts/FactChip';
import { Glyph } from '../atlas/Identity';
/**
 * The map column. With no extract the page draws land and sea and
 * does not construct a map or request a tile.
 */
import {
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactElement,
} from 'react';

import { WebMercatorViewport } from '@deck.gl/core';
import { ScatterplotLayer } from '@deck.gl/layers';
import { direction, text, type Language } from '../i18n';
import { directiveAccepted, type AnswerDirective } from '../brief/catalogue';
import { extractStyle, type BasemapRequest } from './basemap';
import type {
  MapHandle,
  OverlayMount,
  CameraState,
  CameraCommand,
} from './map-boot';
import type { AddressCamera } from '../controls/AddressSearch';
import { portFromHandle } from './live-port';
import { watchGround } from '../journeys/press/ground';
import { publishGround } from './layers/selection';
import {
  publishViewRevision,
  subscribeReset,
  subscribeView,
  registerPort,
  releasePort,
  setFrame,
  usePort,
} from '../state/area-actions';
import type { LayerPayload } from './layers/payload';
import { ClassLegend, GuideUse } from './layers/ClassLegend';
import { GuideCase } from './layers/GuideCases';
import {
  LayerLoadingContext,
  LayerHiddenContext,
  useLargeMap,
} from './layers/large-map';
import { MarkLegend, MissingKey } from './layers/MarkLegend';
import { pageName, SegmentText } from './layers/Segments';
import {
  acceptPayload,
  type DrawModel,
  type DrawnLayer,
} from './layers/refuse';
import {
  DIRECTION_KEYS,
  fcFeatureClass,
  NEUTRAL_FILL_LAYERS,
} from './layers/ramp';
import {
  activeUse,
  forUse,
  landGroupKeys,
  hasGuideRanges,
  subscribeUseChoice,
  useLandUse,
} from './layers/land-use';
import { periodBinding } from './layers/legend-period';
import { subscribeSales } from './layers/property-sales';
import { GuidePrices, LayerPlate, PublicLayers } from './layers/PublicLayers';
import type { FactRegistry } from '../facts/registry';
import {
  parseModes,
  modeFailureReason,
  selectedMode,
  type MapMode,
  type MapModes,
} from './map-modes';
import { requestLocal } from '../api/address-search.mjs';
import { CameraControls, PanIcon } from './CameraControls';
import { MapModeSwitch } from './MapModeSwitch';
import { clockDay, clockTimestamp } from './clock';
import { ClockLight, nightVisible, sunAbove } from './clock-light';
import { ClockScrubber } from './ClockScrubber';
import { Swipe, type ComparisonInput } from './Swipe';
import { useArea } from '../state/store';
import type { AreaOutline } from '../api/areas';
import { ContextRing, contextRingVertices } from '../controls/ContextRing';
import { BuildingsLegend } from './BuildingsLegend';
import { FootprintCredits, HeightCredits } from './HeightCredits';
import { buildingDraw } from './building-draw';
import { heightCreditInputs } from './map-credits';
import { NO_SHADOWS, type BuildingHeightsRead } from './buildings3d';
import { useBuildings } from './use-buildings';

const UNAVAILABLE: MapModes = {
  open: { available: true, reason: null },
  satellite: { available: false, reason: 'network' },
  photoreal: { available: false, reason: 'network', meter: null },
};

export type StagePhase =
  'loading' | 'ready' | 'paused' | 'error' | 'asset-absent';

export type MapStarter = (
  container: HTMLElement,
  style: ReturnType<typeof extractStyle>,
) => MapHandle | Promise<MapHandle>;

/**
 * The layers whose drawn rows change with a choice on the plate: the use of
 * the land, and the period or use of the sales. Each is told by its own list.
 */
const ROW_CHOICES: Readonly<Record<string, typeof subscribeUseChoice>> = {
  land_prices: subscribeUseChoice,
  property_prices: subscribeSales,
};

export function Stage({
  language,
  theme,
  extractUrl,
  paused = false,
  directive = null,
  mapStarter,
  onAddressCamera,
  inert = false,
  layerPayload = null,
  registry = null,
  onOpenChain,
  overlayFactory,
  comparison = null,
  dayBasis,
  canvas = null,
  contextRing = null,
  quiet = false,
  opening,
  subject = null,
  onPickSubject,
  compactControls = false,
  buildingCap,
}: {
  comparison?: ComparisonInput | null;
  dayBasis?: string;
  language: Language;
  theme: 'dark' | 'light';
  extractUrl: string | null;
  paused?: boolean;
  directive?: AnswerDirective | null;
  mapStarter?: MapStarter;
  onAddressCamera?: (camera: AddressCamera | null) => void;
  inert?: boolean;
  layerPayload?: LayerPayload | null;
  registry?: FactRegistry | null;
  onOpenChain?: (factId: string, from?: FactRegistry, layer?: string) => void;
  overlayFactory?: (
    payload: LayerPayload,
    registry: FactRegistry | null,
  ) => OverlayMount;
  canvas?: ReactElement | null;
  /** The resolved outline of the rings directive's distinct wider area. */
  contextRing?: AreaOutline | null;
  quiet?: boolean;
  opening?: OpeningView;
  /** What the map shows for an answer; null leaves the map calm. */
  subject?: MapSubject | null;
  onPickSubject?: (id: string) => void;
  compactControls?: boolean;
  /** The shadow cap (S3-T16); the measured default stands without one. */
  buildingCap?: number;
}) {
  const [reportedModes, setModes] = useState<MapModes>(UNAVAILABLE);
  const loading = useContext(LayerLoadingContext);
  const modes: MapModes = reportedModes;
  // Decision 0225: the clock stands at midday until the visitor sets an hour,
  // and at midnight while the night layer is chosen, whose pixels and key are
  // shown only with the sun down. Reset gives the hour back to this rule.
  const [ownFraction, setOwnFraction] = useState<string | null>(null);
  // The opening draws its single HTML mark without a layer overlay.
  const chosenPayload = quiet ? null : layerPayload;
  const visiblePayload = useContext(LayerHiddenContext) ? null : chosenPayload;
  const nightChosen = !!chosenPayload?.layers.some(
    (layer) => layer.visible && layer.key === 'night_lights',
  );
  const fraction = ownFraction ?? (nightChosen ? '0' : '0.5');
  const currentFraction = useRef('0.5');
  const [requested, setRequested] = useState<MapMode>('open');
  const mode = selectedMode(requested, modes);
  const needsMap = extractUrl !== null || mode !== 'open';
  const [credit, setCredit] = useState({ mode: 'open' as MapMode, text: '' });
  const activeHandle = useRef<MapHandle | null>(null);
  const home = useRef<CameraState | null>(null);
  function move(command: CameraCommand) {
    const handle = activeHandle.current;
    if (command === 'recentre' && home.current && handle?.restoreCamera) {
      handle.restoreCamera(home.current);
    } else handle?.camera?.(command);
  }
  const [clock, setClock] = useState<number | null>(null);
  const applyClock = useCallback((timestamp: number) => {
    activeHandle.current?.setClock?.(timestamp);
    setClock(timestamp);
  }, []);
  useEffect(() => {
    if (ownFraction !== null) return;
    currentFraction.current = fraction;
    const timestamp = clockTimestamp(clockDay(dayBasis), Number(fraction));
    if (timestamp !== null && activeHandle.current) applyClock(timestamp);
  }, [ownFraction, fraction, dayBasis, applyClock]);
  const savedView = useRef<CameraState | null>(null);
  const [resets, setResets] = useState(0);
  useEffect(
    () =>
      subscribeReset(() => {
        setRequested('open');
        setOwnFraction(null);
        setResets((count) => count + 1);
        // While the map restarts, the next one opens at home.
        if (!activeHandle.current) savedView.current = home.current;
      }),
    [],
  );
  const selectedArea = useArea();
  const focusedOutline = useRef(selectedArea.presented?.outline ?? null);
  const drawnOn = useRef<MapHandle | null>(null);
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
  const host = useRef<HTMLDivElement>(null);
  const requestKey = `${theme}|${language}|${extractUrl ?? ''}`;
  const [result, setResult] = useState<{
    key: string;
    phase: 'loading' | 'ready' | 'error';
    handle?: MapHandle;
    mounted?: MountedLayer | null;
  }>({ key: '', phase: 'loading' });
  const live = needsMap && !paused;
  const phase: StagePhase = !live
    ? !needsMap
      ? 'asset-absent'
      : 'paused'
    : result.key === requestKey
      ? result.phase
      : 'loading';
  const renderCamera = (placement: 'opening' | 'rail' | 'panel') => (
    <CameraControls
      key={resets}
      language={language}
      handle={phase === 'ready' ? result.handle : undefined}
      placement={placement}
      move={move}
    />
  );
  const openOnly =
    modes.satellite.reason === 'no_key' &&
    modes.photoreal.reason === 'no_key' &&
    modes.photoreal.meter === null;
  const controlContent = (
    <div className="map-controls" dir={direction(language)}>
      {compactControls && renderCamera('panel')}
      {!quiet && !openOnly ? (
        <>
          <MapModeSwitch
            language={language}
            modes={modes}
            selected={mode}
            onChange={setRequested}
          />
          <FactChip
            variant="operational"
            language={language}
            meter={modes.photoreal.meter}
            reason={modes.photoreal.reason}
          />
        </>
      ) : null}
      {needsMap && !quiet ? (
        <ClockScrubber
          language={language}
          dayBasis={dayBasis}
          fraction={fraction}
          resets={resets}
          onFractionChange={(value) => {
            currentFraction.current = value;
            setOwnFraction(value);
          }}
          onChange={applyClock}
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
  const mountedArea = compactControls && !quiet;
  const legend =
    mountedArea &&
    phase === 'ready' &&
    result.mounted &&
    result.mounted.payload === visiblePayload &&
    result.mounted.registry === registry
      ? result.mounted
      : null;
  const evidence = (
    <LayerChrome
      language={language}
      collapsible={compactControls}
      mapHasGuideKey={legend?.draw.visibleHero === 'land_prices'}
      payload={visiblePayload}
      registry={registry}
      onOpenChain={onOpenChain}
      onOpenLayer={(id, layer) => onOpenChain?.(id, undefined, layer)}
    />
  );
  const mark = opening?.preview ?? opening?.selected;
  const controls = opening ? (
    <>
      {renderCamera('opening')}
      {mark && (
        <OpeningLegend
          key={'legend-' + opening.revision}
          point={mark}
          language={language}
        />
      )}
    </>
  ) : compactControls ? (
    <div className="stage-panels" dir={direction(language)}>
      <details className="map-control-panel" dir={direction(language)}>
        <summary title={text(language, 'map.controls')}>
          <PanIcon />
          <span>{text(language, 'map.controls')}</span>
        </summary>
        {controlContent}
      </details>
      {evidence}
      {renderCamera('rail')}
    </div>
  ) : (
    controlContent
  );
  // The release's structured address lookup only needs a map that can move.
  const camera = phase === 'ready' ? result.handle?.camera : undefined;
  useEffect(() => {
    onAddressCamera?.(camera ? { flyTo: camera } : null);
  }, [camera, onAddressCamera]);
  const accepted =
    directive !== null && directiveAccepted(directive.name, directive.fields);
  // One gate binds the ring, its legend and data-directive="rings" together:
  // an accepted rings directive, a drawable ring and an available port.
  const port = usePort();
  const vertices =
    accepted && directive.name === 'rings'
      ? contextRingVertices(contextRing)
      : null;
  const ring =
    vertices && port ? (
      <ContextRing language={language} vertices={vertices} port={port} />
    ) : null;
  const bound =
    directive === null
      ? 'none'
      : ring
        ? 'rings'
        : accepted
          ? 'unbound'
          : 'rejected';

  // A drawn wider ring is framed with the chosen area inside it.
  const ringOutline = ring ? contextRing : null;
  useEffect(() => {
    const outline = selectedArea.presented?.outline ?? null;
    if (outline === null) {
      focusedOutline.current = null;
      return;
    }
    const framed = ringOutline ?? outline;
    if (phase !== 'ready' || framed === focusedOutline.current) return;
    activeHandle.current?.focusArea?.(framed);
    focusedOutline.current = framed;
  }, [selectedArea.presented?.outline, ringOutline, phase]);

  useEffect(() => {
    if (!needsMap || paused) return;
    const node = host.current;
    if (!node) return;
    let removed = false;
    let handle: MapHandle | undefined;
    const held = {
      token: 0,
      refresh: null as (() => void) | null,
    };
    const request: BasemapRequest = { theme, language, extractUrl };
    const style = extractStyle(request);
    const begin = mapStarter ?? loadStarter();
    const key = requestKey;
    void Promise.resolve()
      .then(() => begin(node, style))
      .then((next) => {
        if (removed) {
          next.remove();
          return;
        }
        handle = next;
        activeHandle.current = next;
        // Rebuilding for a locale or theme in the narrower area scene must not change Home.
        home.current ??= next.cameraState?.() ?? null;
        if (savedView.current) next.restoreCamera?.(savedView.current);
        held.token = registerPort(portFromHandle(next));
        const measure = (): void => {
          const width = node.clientWidth > 0 ? node.clientWidth : 320;
          const height = node.clientHeight > 0 ? node.clientHeight : 320;
          setFrame(width, height);
        };
        measure();
        held.refresh = () => {
          publishViewRevision();
          measure();
        };
        next.bindView(held.refresh);
        const initialClock = clockTimestamp(
          clockDay(dayBasis),
          Number(currentFraction.current),
        );
        if (initialClock !== null) applyClock(initialClock);
        setResult({ key, phase: 'ready', handle: next });
      })
      .catch(() => {
        if (!removed) {
          setResult({ key, phase: 'error' });
          setModes((previous) => ({
            ...previous,
            photoreal: {
              ...previous.photoreal,
              available: false,
              reason: 'renderer_unavailable',
            },
          }));
        }
      });
    return () => {
      removed = true;
      savedView.current = handle?.cameraState?.() ?? savedView.current;
      activeHandle.current = null;
      // A restart can reuse the same handle. Retire its ready state and fill together.
      setResult({ key: '', phase: 'loading' });
      if (held.refresh) handle?.unbindView(held.refresh);
      releasePort(held.token);
      handle?.remove();
    };
  }, [
    extractUrl,
    requestKey,
    needsMap,
    dayBasis,
    applyClock,
    paused,
    theme,
    language,
    mapStarter,
  ]);

  const isLive = useCallback(
    (handle: MapHandle) => activeHandle.current === handle,
    [],
  );
  const buildings = useBuildings({
    isLive,
    handle: result.handle ?? null,
    ready: phase === 'ready' && !opening,
    hidden: !!opening || mode === 'photoreal',
    cap: buildingCap,
  });
  const sunUp = useSunUp(buildings ? result.handle : undefined, clock);
  // One answer on the small window, for the place of the heights note.
  const small = useSmallArea(
    mountedArea,
    mode,
    phase === 'ready' ? opening : undefined,
  );

  // The ground of the opening: one press that no control or mark took.
  const choosing = !!opening;
  useEffect(() => {
    const handle = result.handle;
    if (!handle || phase !== 'ready' || !choosing) return;
    return watchGround(handle, publishGround);
  }, [choosing, phase, result.handle]);

  // Answers replace the overlay on the existing map. Camera, projection and
  // the focused drawing controls survive a new layer payload.
  useEffect(() => {
    const handle = result.handle;
    if (!handle || handle !== activeHandle.current || phase !== 'ready') return;
    const drawn = !!visiblePayload && !!registry;
    if (!drawn && drawnOn.current !== handle) return;
    let current = true;
    let releaseChoice: (() => void) | undefined;
    const style = extractStyle({ theme, language, extractUrl });
    void Promise.resolve()
      .then(() =>
        visiblePayload && registry
          ? overlayFactory
            ? overlayFactory(visiblePayload, registry)
            : loadOverlay(visiblePayload, style, registry)
          : loadEmptyOverlay(style),
      )
      .then((overlay) => {
        if (current && handle === activeHandle.current) {
          handle.mountOverlay(overlay);
          drawnOn.current = drawn ? handle : null;
          const mounted =
            visiblePayload && registry
              ? mountedLayer(visiblePayload, registry, handle)
              : null;
          // The shared clock overlay takes the payload layers by snapshot.
          // Forward the updated snapshot after a choice has rebuilt it.
          if (overlay.getPayloadLayers) {
            const follow = ROW_CHOICES[mounted?.draw.visibleHero ?? ''];
            releaseChoice = follow?.(() => handle.mountOverlay(overlay));
          }
          setResult({ key: requestKey, phase: 'ready', handle, mounted });
        }
      })
      .catch(() => {
        if (current && handle === activeHandle.current)
          setResult({ key: requestKey, phase: 'error' });
      });
    return () => {
      current = false;
      releaseChoice?.();
    };
  }, [
    visiblePayload,
    registry,
    overlayFactory,
    phase,
    requestKey,
    theme,
    language,
    extractUrl,
    result.handle,
  ]);

  useEffect(() => {
    const handle = result.handle;
    if (!handle || handle !== activeHandle.current || phase !== 'ready') return;
    return handle.onSpendMeter?.((meter) => {
      setModes((previous) => ({
        ...previous,
        photoreal: { ...previous.photoreal, meter },
      }));
    });
  }, [phase, requestKey, result.handle]);

  useEffect(() => {
    const handle = result.handle;
    if (!handle || handle !== activeHandle.current || phase !== 'ready') return;
    let current = true;
    void handle
      .setMode?.(mode, (value) => {
        if (current) setCredit({ mode, text: value });
      })
      .catch((error: unknown) => {
        if (current) {
          setRequested('open');
          setModes((previous) => ({
            ...previous,
            [mode]: {
              ...previous[mode],
              available: false,
              reason: modeFailureReason(error),
            },
          }));
        }
      });
    return () => {
      current = false;
    };
  }, [mode, phase, requestKey, result.handle]);

  useEffect(() => {
    const handle = result.handle;
    if (!handle || handle !== activeHandle.current || phase !== 'ready') return;
    const controller = new AbortController();
    const unsubscribe = handle.onModeError?.((failed, reason = 'network') => {
      setRequested('open');
      setModes((previous) => ({
        ...previous,
        [failed]: { ...previous[failed], available: false, reason },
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
              [failed]:
                reason === 'renderer_unavailable' || next[failed].available
                  ? { ...next[failed], available: false, reason }
                  : next[failed],
            });
        })
        .catch(() => undefined);
    });
    return () => {
      controller.abort();
      unsubscribe?.();
    };
  }, [phase, requestKey, result.handle]);

  const loadingLine = loading && (
    <span
      className="layer-loading"
      dir={direction(language)}
      aria-hidden="true"
    />
  );
  if (phase === 'asset-absent') {
    return (
      <section
        className="stage stage-plain"
        lang={language}
        dir="ltr"
        data-state="asset-absent"
        data-layer-loading={loading || undefined}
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
        <p
          className="stage-status"
          role={opening ? 'alert' : undefined}
          aria-live={opening ? undefined : 'polite'}
          dir={direction(language)}
        >
          {text(language, 'stage.error')}
        </p>
        {controls}
        <MapCredits
          mountedArea={mountedArea}
          language={language}
          mode={mode}
          credit={credit.mode === mode ? credit.text : ''}
        />
        {!compactControls && evidence}
        {canvas}
        {ring}
        {loadingLine}
      </section>
    );
  }

  // The words on shadows stand only where the sun casts one.
  const note = buildings ? (
    <BuildingsLegend
      language={language}
      heights={buildings.heights}
      selection={sunUp ? buildings.selection : NO_SHADOWS}
      picked={buildings.picked}
      onOpenChain={(id) => onOpenChain?.(id, buildings.heights.registry)}
    />
  ) : null;
  return (
    <section
      className="stage"
      lang={language}
      dir="ltr"
      data-state={phase}
      data-layer-loading={loading || undefined}
      data-small={small || undefined}
      data-directive={bound}
      aria-label={text(language, 'shell.stage')}
      inert={inert ? true : undefined}
    >
      <div className="map-frame" dir={direction(language)}>
        <div ref={host} className="stage-host" dir="ltr" />
      </div>
      {opening && mark && phase === 'ready' && result.handle && (
        <OpeningMarks
          key={opening.revision}
          onPreviewPress={opening.preview ? opening.pressPreview : undefined}
          point={mark}
          handle={result.handle}
          language={language}
        />
      )}
      {subject && phase === 'ready' && result.handle && (
        <AnswerSubjectMarks
          subject={subject}
          handle={result.handle}
          language={language}
          onPick={onPickSubject}
        />
      )}
      {!compactControls || phase !== 'ready' ? (
        <p
          className="stage-status"
          role={phase === 'error' ? 'alert' : undefined}
          aria-live={phase === 'loading' ? 'polite' : undefined}
          dir={direction(language)}
        >
          {text(language, phaseKey(phase))}
        </p>
      ) : null}
      {controls}
      <MapCredits
        mountedArea={mountedArea}
        language={language}
        mode={mode}
        credit={credit.mode === mode ? credit.text : ''}
        opening={phase === 'ready' ? opening : undefined}
        heights={buildings?.heights ?? null}
        subject={phase === 'ready' ? subject : null}
      />
      {!compactControls && evidence}
      {legend ? (
        <MapDialogButton language={language} legend inert={inert}>
          <ActiveLegend
            mounted={legend}
            language={language}
            clock={clock}
            onOpen={onOpenChain ?? (() => undefined)}
            onOpenLayer={(id, layer) => onOpenChain?.(id, undefined, layer)}
            note={small ? note : null}
          />
        </MapDialogButton>
      ) : (
        small && note
      )}
      {!small && note}
      {canvas}
      {ring}
      {loadingLine}
    </section>
  );
}

interface MountedLayer {
  payload: LayerPayload;
  registry: FactRegistry;
  handle: MapHandle;
  draw: DrawModel;
}

function mountedLayer(
  payload: LayerPayload,
  registry: FactRegistry,
  handle: MapHandle,
): MountedLayer | null {
  const accepted = acceptPayload(payload, registry);
  return accepted.ok
    ? { payload, registry, handle, draw: accepted.draw }
    : null;
}

// Match the overlay's polygon partition. Outlines, missing geometry and
// transparent (unclassed) polygons have no colour to explain.
function hasFill(layer: DrawnLayer): boolean {
  if (layer.hexes.length) return true;
  if (layer.features.some((row) => row.geometry_kind === 'outline'))
    return false;
  return layer.features.some(
    (row) =>
      row.geometry_kind === 'fill' &&
      (row.geometry || row.ring) &&
      fcFeatureClass(row.class_id ?? ''),
  );
}

const FILL_NAMES = {
  zone_electricity_growth: 'layers.hero.name',
  land_prices: 'layers.guide.name',
  night_lights: 'layers.name.night_lights',
  fc_firms_per_tower: 'layers.fc.name',
  property_prices: 'layers.name.property_prices',
} as const;

// Use the same projected light, clock input and horizon as the renderer.
// The view centre can cross the horizon without a change to the clock.
function useNightFill(handle: MapHandle, clock: number | null) {
  const [visible, setVisible] = useState(true);
  useLayoutEffect(() => {
    if (clock === null) return;
    const anchor = new ScatterplotLayer({ id: 'legend-clock' });
    const sun = new ClockLight(clock, (ray) => setVisible(nightVisible(ray)));
    const refresh = () => {
      anchor.context = {
        ...anchor.context,
        viewport: new WebMercatorViewport(handle.centre()),
      };
      sun.getProjectedLight({ layer: anchor });
    };
    refresh();
    handle.bindView(refresh);
    return () => handle.unbindView(refresh);
  }, [handle, clock]);
  return visible;
}

/** Whether the sun of the clock stands above the horizon of the view centre. */
function useSunUp(handle: MapHandle | undefined, clock: number | null) {
  const read = () =>
    !handle || clock === null || sunAbove(clock, handle.centre());
  return useSyncExternalStore(subscribeView, read, read);
}

interface LegendActions {
  language: Language;
  onOpen: (id: string) => void;
}

function ActiveLegend({
  mounted,
  clock,
  language,
  onOpen,
  onOpenLayer,
  note,
}: LegendActions & {
  onOpenLayer: (id: string, layer: string) => void;
  mounted: MountedLayer;
  clock: number | null;
  /** On a small window the heights note is the key's last part (FE-143). */
  note: ReactElement | null;
}) {
  const { draw, payload, registry, handle } = mounted;
  const large = useLargeMap();
  const choice = activeUse(landGroupKeys(draw.layers), useLandUse());
  const night = useNightFill(handle, draw.night ? clock : null);
  const layers = forUse(draw.layers, choice);
  const layer = layers.find((row) => row.key === draw.visibleHero);
  if (draw.night && !night) return note;
  const guide = layer?.key === 'land_prices';
  const ranges = !!layer && hasGuideRanges(layer);
  if (!layer || (!ranges && !hasFill(layer))) {
    const active = layer ?? layers[0];
    // Keep existing inline keys for excluded areas. The other polygon keys
    // share the phone's disclosure with the class scale.
    const compact = !large && !active?.notRanked.length;
    return active &&
      (!compact ||
        active.key === 'zoning' ||
        NEUTRAL_FILL_LAYERS.has(active.key)) ? (
      <MarkLegend
        layer={active}
        compact={compact}
        language={language}
        credits={draw.credits}
        handle={handle}
        note={note}
      />
    ) : (
      note
    );
  }
  const title = text(
    language,
    FILL_NAMES[layer.key as keyof typeof FILL_NAMES],
  );
  const firms =
    layer.key === 'fc_firms_per_tower' ? payload.fc_firms : undefined;
  const group = firms
    ? { group_key: null, breaks: firms.breaks }
    : layer.classBreaks[0];
  const sense = DIRECTION_KEYS.find(
    (key) => key === (draw.night?.direction ?? firms?.direction),
  );
  const district = layer.features.find((row) => row.geometry_kind === 'fill');
  const factId =
    group?.breaks[0]?.fact_id ?? district?.fact_id ?? layer.sourceChainFactId;
  const value = registry.resolve(factId);
  return (
    <section
      className="active-legend"
      data-layer={layer.key}
      aria-label={title}
      dir={direction(language)}
    >
      <strong>{title}</strong>
      {value.status === 'ready' && (
        <FactChip
          variant="reference"
          language={language}
          kind={draw.night ? 'calendar_month' : 'published_text'}
          value={draw.night?.month ?? value.binding.fact.period}
          recordId={draw.night?.month ?? factId}
          {...periodBinding(
            registry,
            factId,
            draw.night?.month ?? value.binding.fact.period,
            onOpen,
          )}
        />
      )}
      {ranges && !group?.breaks.length ? (
        <span data-legend="direction">
          {group?.group_key && (
            <GuideUse name={group.group_key} language={language} />
          )}{' '}
          {text(language, 'layers.guide.onlyRanges')}
        </span>
      ) : (
        <span data-legend="direction">
          {text(language, sense ? `direction.${sense}` : 'stage.scale.order')}
        </span>
      )}
      {guide && <MissingKey layer={layer} language={language} />}
      {layer.key === 'night_lights' && group?.breaks.length ? (
        <span data-legend="unit">
          {text(language, 'unit.radiance_nw_cm2_sr')}
        </span>
      ) : null}
      {group?.breaks.length ? (
        <ClassLegend
          group={group}
          language={language}
          registry={registry}
          onOpenChain={onOpen}
          sayOneValue={!firms}
          hasRanges={ranges}
        />
      ) : (
        district?.fact_id && (
          <FactChip
            variant="compact"
            factId={district.fact_id}
            registry={registry}
            language={language}
            onOpen={onOpen}
          />
        )
      )}
      {draw.night && <span>{text(language, 'layers.night.caveat')}</span>}
      {draw.night && (
        <span data-note="night-blank">
          {text(language, 'layers.night.blank')}
        </span>
      )}
      {!guide && <MissingKey layer={layer} language={language} />}
      {firms && <span>{text(language, 'layers.fc.district')}</span>}
      {firms?.no_data === true && (
        <span>{text(language, 'layers.fc.nodata')}</span>
      )}
      {firms?.coverage_note_keys.includes('zone_without_district') && (
        <span>{text(language, 'layers.fc.zone')}</span>
      )}
      {layer.key === 'zone_electricity_growth' && (
        <span data-legend="scope">{text(language, 'market.sheet.scope')}</span>
      )}
      <details className="legend-more" key={layer.key}>
        <summary>{text(language, 'atlas.legend.more')}</summary>
        {guide && <p>{text(language, 'range.outside')}</p>}
        <button
          type="button"
          onClick={() => onOpenLayer(layer.sourceChainFactId, layer.key)}
        >
          {text(language, 'layers.fc.method')}
        </button>
        <LayerTable
          title={title}
          layer={layer}
          language={language}
          registry={registry}
          onOpen={onOpen}
        />
      </details>
      {note}
    </section>
  );
}

function LayerTable({
  title,
  layer,
  registry,
  language,
  onOpen,
}: LegendActions & {
  title: string;
  layer: DrawnLayer;
  registry: FactRegistry;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        data-action="show-as-table"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {text(language, 'layers.fc.table')}
      </button>
      {open && (
        <table aria-label={title}>
          {layer.classBreaks[0]?.group_key && (
            <caption>
              <GuideUse
                name={layer.classBreaks[0].group_key}
                language={language}
              />
            </caption>
          )}
          <tbody>
            {layer.features.map((feature) => (
              <tr key={feature.feature_id}>
                <th scope="row">
                  <SegmentText
                    language={language}
                    segments={
                      pageName(
                        language,
                        feature.name_segments,
                        layer.key === 'land_prices'
                          ? feature.name_ar
                          : undefined,
                      ) ?? [
                        {
                          kind: 'plain',
                          text:
                            feature.words?.name ??
                            text(language, 'layers.feature.unnamed'),
                        },
                      ]
                    }
                  />
                </th>
                <td>
                  {layer.key === 'land_prices' ? (
                    <GuidePrices
                      feature={feature}
                      language={language}
                      registry={registry}
                      onOpen={onOpen}
                    />
                  ) : (
                    feature.fact_id && (
                      <FactChip
                        variant="value"
                        size="standard"
                        factId={feature.fact_id}
                        registry={registry}
                        language={language}
                        onOpen={onOpen}
                      />
                    )
                  )}
                </td>
              </tr>
            ))}
            {layer.notRanked.map((zone) => (
              <tr key={zone.feature_id}>
                <th scope="row">
                  <SegmentText
                    segments={pageName(
                      language,
                      zone.name_segments,
                      zone.name_ar,
                    )!}
                    language={language}
                  />
                </th>
                <td>
                  {layer.key === 'land_prices' ? (
                    <GuideCase
                      table
                      zone={zone}
                      layer={layer}
                      registry={registry}
                      language={language}
                      onOpen={onOpen}
                    />
                  ) : (
                    text(language, `layers.not_ranked.${zone.reason_key}`)
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function LayerChrome({
  mapHasGuideKey,
  collapsible,
  language,
  payload,
  registry,
  onOpenChain,
  onOpenLayer,
}: {
  onOpenLayer: (id: string, layer: string) => void;
  language: Language;
  collapsible?: boolean;
  mapHasGuideKey: boolean;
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
  const content = (
    <PublicLayers
      mapHasGuideKey={mapHasGuideKey}
      payload={payload}
      language={language}
      registry={registry}
      onOpenChain={onOpenChain ?? (() => undefined)}
      onOpenLayer={onOpenLayer}
    />
  );
  return collapsible ? (
    <details className="layer-inspector" dir={direction(language)}>
      <summary title={text(language, 'layers.choose')}>
        <Glyph name="layers" />
        <span>{text(language, 'layers.choose')}</span>
      </summary>
      {content}
    </details>
  ) : (
    content
  );
}

/**
 * The small window of the mounted area view: the open map, narrower than
 * 768 px or not higher than 500 px. The stage asks once, for the place of
 * the note on building heights; its credits never ask for the window size.
 */
function useSmallArea(
  mountedArea: boolean,
  mode: MapMode,
  opening: OpeningView | undefined,
) {
  const enabled = mountedArea && mode === 'open' && !opening;
  const [small, setSmall] = useState(false);
  useLayoutEffect(() => {
    if (!enabled || !window.matchMedia) return;
    const large = window.matchMedia(
      '(min-width: 768px) and (min-height: 501px)',
    );
    const update = () => setSmall(!large.matches);
    update();
    large.addEventListener('change', update);
    return () => large.removeEventListener('change', update);
  }, [enabled]);
  return enabled && small;
}

/** The key stays inline where it fits. A short map offers the same content
 * in the same kind of keyboard-accessible dialog as the full credits. */
function MapDialogButton({
  language,
  children,
  legend = false,
  inert,
}: {
  language: Language;
  children: ReactElement | ReactElement[];
  legend?: boolean;
  inert?: boolean;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const label = text(language, legend ? 'opening.legend' : 'mapModes.credits');
  useLayoutEffect(() => {
    // A chip can open the source drawer. Suspend the native modal until
    // the shell returns focus to that same chip in the still-mounted key.
    if (inert) dialog.current?.close();
    else if (open) dialog.current?.showModal();
  }, [open, inert]);
  const restoreFocus = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  const close = () => {
    dialog.current?.close();
    // A key can reopen before the native close event. That event can
    // also come from suspending the key behind a source drawer.
    if (legend) restoreFocus();
  };
  return (
    <>
      <button
        type="button"
        ref={trigger}
        className={legend ? 'key-toggle' : undefined}
        dir={direction(language)}
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        {label}
        {legend && <span aria-hidden="true" />}
      </button>
      {legend && !open && children}
      {open && (
        <dialog
          ref={dialog}
          dir={direction(language)}
          aria-label={label}
          // Escape in the source drawer can also send a native cancel to
          // the just-restored key. Only a keydown inside it should close it.
          onCancel={legend ? (event) => event.preventDefault() : undefined}
          onKeyDown={(event) => {
            // AreaOutline listens for Escape on the document.
            if (event.key !== 'Escape') return;
            event.stopPropagation();
            event.preventDefault();
            close();
          }}
          onClose={legend ? undefined : restoreFocus}
        >
          <button type="button" onClick={close}>
            {text(language, 'drawer.close')}
          </button>
          {children}
        </dialog>
      )}
    </>
  );
}

export function MapCredits({
  language,
  mountedArea = false,
  mode = 'open',
  credit = '',
  heights = null,
  opening,
  subject = null,
}: {
  language: Language;
  mountedArea?: boolean;
  mode?: MapMode;
  credit?: string;
  /** The drawn building heights; their fallback credits show while drawn. */
  heights?: BuildingHeightsRead | null;
  opening?: {
    selected: Pick<OpeningPoint, 'source'> | undefined;
    preview?: Pick<OpeningPoint, 'source'>;
  };
  /** The drawn subject of an answer; its credits stand at every size. */
  subject?: MapSubject | null;
}) {
  const mark = opening?.preview ?? opening?.selected;
  // The credits name only the sources of the rows the layers draw (PUB-110).
  // The mounted area view of the open map keeps the basemap line and its
  // licence in the open and the complete list behind one button, on every
  // window (decision 0221 item 2 gives the form).
  const compact = mountedArea && mode === 'open' && !opening;
  const draw = heights ? buildingDraw(heights) : null;
  if (mode === 'photoreal') {
    const view = credit ? (
      <FactChip
        variant="reference"
        kind="published_text"
        value={credit}
        recordId="map-photoreal-credit"
        language={language}
      />
    ) : null;
    const place = {
      className: 'stage-credits',
      'data-part': 'attribution',
      dir: direction(language),
    };
    // The listed points of an answer stay in this view: their credits stand
    // beside its own.
    return subject && drawnSubject(subject) ? (
      <div {...place}>
        <p>{view}</p>
        <AnswerSubjectCredits subject={subject} language={language} />
      </div>
    ) : (
      <p {...place}>{view}</p>
    );
  }
  const base = (
    <p>
      <bdi dir="ltr" lang="en">
        {text(language, 'stage.attribution')}
      </bdi>
      {compact && <span> {text(language, 'stage.mapDataLicence')}</span>}
    </p>
  );
  const buildings =
    heights && draw && (draw.footprints || draw.heights.length > 0) ? (
      <>
        {draw.footprints && (
          <FootprintCredits
            language={language}
            datasets={heights.footprint_datasets}
          />
        )}
        {draw.heights.length > 0 && (
          <HeightCredits
            language={language}
            drawn={draw.heights}
            inputs={heightCreditInputs(heights.sources, heights.height_credits)}
          />
        )}
      </>
    ) : null;
  return (
    <div
      className="stage-credits"
      data-part="attribution"
      data-compact={compact || undefined}
      dir={direction(language)}
    >
      {base}
      {mark && <OpeningCredit source={mark.source} language={language} />}
      {subject && (
        <AnswerSubjectCredits subject={subject} language={language} />
      )}
      {compact && buildings ? (
        <MapDialogButton language={language}>
          {base}
          {buildings}
        </MapDialogButton>
      ) : (
        buildings
      )}
      {mode === 'satellite' && credit ? (
        <details>
          <summary>{text(language, 'mapModes.credits')}</summary>
          <p dir="auto">
            <FactChip
              variant="reference"
              kind="published_text"
              value={credit}
              recordId="map-satellite-credit"
              language={language}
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

async function loadEmptyOverlay(
  style: ReturnType<typeof extractStyle>,
): Promise<OverlayMount> {
  const overlay = await import('./layers/overlay');
  return overlay.overlayFor(
    null,
    overlay.firstLabelLayerId(style),
    undefined,
    true,
  );
}

async function loadOverlay(
  payload: LayerPayload | null,
  style: ReturnType<typeof extractStyle>,
  registry: FactRegistry | null,
): Promise<OverlayMount> {
  const overlay = await import('./layers/overlay');
  return overlay.overlayFor(
    payload,
    overlay.firstLabelLayerId(style),
    registry ?? undefined,
    true,
  );
}

function loadStarter(): MapStarter {
  return async (container, style) => {
    const boot = await import('./map-boot');
    return boot.startMap(container, style);
  };
}
