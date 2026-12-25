import { useOpeningLayers } from '../stage/layers/opening';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { PlaceCandidate } from '../api/areas';
import { loadPublicLayer, type PublicLayerKey } from '../api/public-layer';
import {
  loadBusyness,
  loadPopulationSplit,
  type PopulationCard,
  type SelectedArea,
  listedPlaceKey,
  mergeInputs,
  runPublicStory,
  type StoryEvidence,
} from '../api/public-opening';
import { createRegistry, type RegistryInput } from '../facts/registry';
import type { ContextPayload } from '../cards/PublicContextCard';
import { text, type Language } from '../i18n';
import { PublicOpening } from '../journeys/PublicOpening';
import { PublicStory } from '../journeys/PublicStory';
import {
  GUIDED_STEPS,
  GuidedStory,
  showGuidedStep,
} from '../journeys/GuidedStory';
import { TopBar, type Theme } from './TopBar';
import { useBarEdge } from './bar-edge';
import { setMotionPaused, systemReducesMotion } from '../state/motion';
import { OpenSales, SaleButtons } from '../stage/layers/PublicLayers';
import { LayerLoadingContext, useLargeMap } from '../stage/layers/large-map';
import { FactChip } from '../facts/FactChip';
import { SegmentText } from '../stage/layers/Segments';
import {
  leaveArea,
  resetArea,
  selectedAreaRequest,
} from '../state/area-actions';
import { useArea } from '../state/store';
import { AnswerShell } from '../shell/AnswerShell';

function requestParam(name: string): string | null {
  const search = globalThis.location?.search;
  if (typeof search !== 'string') return null;
  return new URLSearchParams(search).get(name);
}
export const PUBLIC_LAYERS = [
  'zone_electricity_growth',
  'public_places',
  'night_lights',
  'land_prices',
  'parcels',
  'rail_plan',
  'health_centres',
  'zoning',
  'commercial_points',
  'address_points',
  'landmarks',
  'fdi_projects',
  'property_prices',
  'construction_pipeline',
  'company_points',
  'fc_firms_per_tower',
] as const;
type LayerKey = PublicLayerKey | 'fc_firms_per_tower';
// The first public release has no rows for these layers. Keep existing selections valid.
const EMPTY_LAYERS: ReadonlySet<LayerKey> = new Set([
  'company_points',
  'fc_firms_per_tower',
]);
type ActiveStory = StoryEvidence & { selection: SelectedArea };
type Split = Awaited<ReturnType<typeof loadPopulationSplit>>;

export function MountedPublicShell({
  extractUrl,
}: {
  extractUrl: string | null;
}) {
  const [language, setLanguage] = useState<Language>(
    requestParam('lang') === 'ar' ? 'ar' : 'en',
  );
  const [theme, setTheme] = useState<Theme>(
    requestParam('theme') === 'dark' ? 'dark' : 'light',
  );
  const [paused, setPaused] = useState(systemReducesMotion);
  const large = useLargeMap();
  const [scene, setScene] = useState<'opening' | 'area'>('opening');
  const [askKey, setAskKey] = useState(0);
  const opening = useOpeningLayers(scene === 'opening', askKey);
  const focusPlace = useRef(false);
  /** The place pressed under the search of the opening; Reset forgets it. */
  const [named, setNamed] = useState<PlaceCandidate | null>(null);
  /** The Guided story's step; null on the question entry's own path. */
  const [guided, setGuided] = useState<number | null>(null);
  const [layer, setLayer] = useState<LayerKey>('zone_electricity_growth');
  const [month, setMonth] = useState<string>();
  const [story, setStory] = useState<ActiveStory | null>(null);
  const [split, setSplit] = useState<{
    sex: 'female' | 'male';
    result: Split | 'loading' | 'unavailable';
  } | null>(null);
  const [busyness, setBusyness] = useState<{
    input: RegistryInput;
    cards: ContextPayload[];
  } | null>(null);
  const [running, setRunning] = useState<SelectedArea | null>(null);
  // The area whose story failed, or the card of a venue; null for none.
  const [failed, setFailed] = useState<SelectedArea | 'venue' | null>(null);
  const generation = useRef(0);
  const layerGeneration = useRef(0);
  const app = useRef<HTMLDivElement>(null);
  const [header, setHeader] = useState<HTMLDivElement | null>(null);
  const themeFade = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const area = useArea();
  useBarEdge(app, header, scene, language);
  useEffect(() => {
    setMotionPaused(paused);
  }, [paused]);
  useEffect(() => {
    if (guided !== null && app.current)
      showGuidedStep(app.current, GUIDED_STEPS[guided]!.key);
  }, [guided]);
  useEffect(() => {
    if (focusPlace.current && app.current) {
      focusPlace.current = false;
      showGuidedStep(app.current, 'place');
    }
  }, [askKey]);
  useEffect(
    () => () => {
      clearTimeout(themeFade.current);
      delete document.documentElement.dataset.themeChange;
    },
    [],
  );
  const areaId =
    layer === 'construction_pipeline' && area.presented?.showLayers
      ? area.areaId
      : undefined;
  // Going back to the same area or month starts a fresh request, not a replay.
  const selection = useMemo(
    () => ({ layer, areaId, month }),
    [layer, areaId, month],
  );
  const [loaded, setMounted] = useState<{
    result: Awaited<ReturnType<typeof loadPublicLayer>> | null;
    selection: typeof selection;
  } | null>(null);
  const current = large
    ? loaded?.selection === selection
    : layer !== 'construction_pipeline' ||
      (loaded?.selection.areaId === areaId &&
        loaded?.selection.month === month);
  const mounted = current ? (loaded?.result ?? null) : null;
  // On smaller screens the previous alert stays until the next answer.
  const layerFailed = (!large || current) && loaded?.result === null;
  useEffect(() => {
    if (scene === 'opening') return;
    const token = ++layerGeneration.current;
    const { layer, areaId, month } = selection;
    const request =
      layer === 'construction_pipeline'
        ? loadPublicLayer(layer, {
            ...(areaId ? { area_id: areaId } : {}),
            ...(month ? { month_key: month } : {}),
          })
        : loadPublicLayer(layer);
    void request
      .then((result) => {
        if (token !== layerGeneration.current) return;
        // A server that changed its release while this page was open: the old
        // answer goes before a layer of the new release is drawn beside it.
        const release = result.input.releases[0]?.releaseId;
        setStory((held) =>
          release && held?.input.releases.some((r) => r.releaseId !== release)
            ? null
            : held,
        );
        setMounted({ result, selection });
      })
      .catch(() => {
        if (token !== layerGeneration.current) return;
        setMounted({ result: null, selection });
      });
    return () => {
      layerGeneration.current += 1;
    };
  }, [selection, scene]);
  const permits =
    layer === 'construction_pipeline' ? mounted?.payload.layers[0] : undefined;
  const currentStory =
    story &&
    area.presented?.showLayers &&
    story.selection === selectedAreaRequest()
      ? story
      : null;
  useLayoutEffect(() => {
    if (currentStory)
      app.current
        ?.querySelector('.public-context-card')
        ?.scrollIntoView?.({ block: 'start' });
  }, [currentStory]);
  const result = split?.result;
  const storyInput =
    currentStory &&
    (result && typeof result !== 'string' ? result.input : currentStory.input);
  const input = useMemo(
    () =>
      mergeInputs([
        ...(mounted ? [mounted.input] : []),
        ...(storyInput ? [storyInput] : []),
        ...(busyness ? [busyness.input] : []),
      ]),
    [mounted, storyInput, busyness],
  );
  const registry = useMemo(() => createRegistry(input), [input]);
  function openGazetteer() {
    focusPlace.current = true;
    setAskKey((key) => key + 1);
    setScene('area');
  }
  /** The area scene opens with that place chosen; an area chosen before goes. */
  function openPlace(place: PlaceCandidate) {
    leaveArea();
    setNamed(place);
    setScene('area');
  }
  function reset() {
    generation.current += 1;
    setAskKey((key) => key + 1);
    setNamed(null);
    resetArea();
    setMonth(undefined);
    app.current
      ?.querySelectorAll<HTMLDetailsElement>('details[open]')
      .forEach((panel) => {
        panel.open = false;
      });
    setStory(null);
    setSplit(null);
    setBusyness(null);
    setRunning(null);
    setFailed(null);
    setScene('opening');
    setGuided(null);
    setMounted(null);
    setLayer('zone_electricity_growth');
  }
  /** Sets only lang and theme; path, other parameters and fragment stay. */
  function keepInUrl(nextLanguage: Language, nextTheme: Theme) {
    const address = new URL(location.href);
    address.searchParams.set('lang', nextLanguage);
    address.searchParams.set('theme', nextTheme);
    history.replaceState(history.state, '', address);
  }
  /** DES-17: the theme cross-fades in place, with no reload. */
  function switchTheme(next: Theme) {
    const root = document.documentElement;
    clearTimeout(themeFade.current);
    root.dataset.themeChange = '';
    const fade = parseFloat(
      getComputedStyle(root).getPropertyValue('--eii-dur-scene'),
    );
    themeFade.current = setTimeout(
      () => delete root.dataset.themeChange,
      Number.isFinite(fade) ? fade : 0,
    );
    setTheme(next);
    keepInUrl(language, next);
  }
  async function run(activity: string | null) {
    const selection = selectedAreaRequest();
    if (!selection) return;
    const token = ++generation.current;
    setRunning(selection);
    setFailed(null);
    setStory(null);
    setSplit(null);
    try {
      const answer = await runPublicStory(activity, language, selection);
      if (token === generation.current && selection === selectedAreaRequest())
        setStory({ ...answer, selection });
    } catch {
      if (token === generation.current && selection === selectedAreaRequest())
        setFailed(selection);
    } finally {
      if (token === generation.current) setRunning(null);
    }
  }
  async function choosePopulation(
    active: ActiveStory,
    sex: PopulationCard['sex'],
  ) {
    const token = ++generation.current;
    if (sex === 'none') {
      setSplit(null);
      return;
    }
    // The same verified response holds both categories for this story.
    if (result && typeof result !== 'string') {
      setSplit({ sex, result });
      return;
    }
    setSplit({ sex, result: 'loading' });
    const answer = await loadPopulationSplit(active).catch(
      () => 'unavailable' as const,
    );
    if (
      token === generation.current &&
      active.selection === selectedAreaRequest()
    )
      setSplit({ sex, result: answer });
  }
  const noLayerData =
    mounted?.status === 'NO_DATA' &&
    mounted.payload.layers.every((row) => row.features.length === 0);
  function chooseLayer(key: LayerKey) {
    setMounted(null);
    setMonth(undefined);
    setLayer(key);
  }
  const chooser = (
    <label className="layer-chooser" key="layer">
      {text(language, 'layers.select')}
      <select
        value={layer}
        onChange={(event) => chooseLayer(event.target.value as LayerKey)}
      >
        {PUBLIC_LAYERS.map((key) => (
          <option key={key} value={key} hidden={large && EMPTY_LAYERS.has(key)}>
            {text(language, `layers.name.${key}`)}
          </option>
        ))}
      </select>
    </label>
  );
  const loading = scene === 'area' && !mounted && !layerFailed;
  const layerStatus = layerFailed ? (
    <p role="alert">{text(language, 'layers.unavailable')}</p>
  ) : loading ? (
    <p role="status">{text(language, 'stage.layerLoading')}</p>
  ) : noLayerData ? (
    <p role="status">{text(language, 'draw.reason.noData')}</p>
  ) : null;
  const page = (
    <div
      className="opening-app mounted-opening"
      data-opening-scene={scene}
      data-loading={opening?.loading || undefined}
      ref={app}
    >
      {/* Keep the camera provider and reset handler while placing the bar
          outside the scroll port and the collapsible sheet. */}
      <div ref={setHeader} />
      <AnswerShell
        language={language}
        theme={theme}
        extractUrl={extractUrl}
        sourceLayers={noLayerData ? null : (mounted?.payload ?? null)}
        sourceRelease={mounted?.input.releases[0]?.releaseId ?? null}
        registry={opening?.registry ?? registry}
        opening={opening}
        quiet={scene === 'opening'}
        rings={currentStory?.rings ?? null}
        renderBrief={(onOpen, resetSheet, inert, beside) => (
          <>
            {header &&
              createPortal(
                <TopBar
                  inert={inert}
                  resetFree={beside !== undefined}
                  resetRef={beside}
                  language={language}
                  askKey={askKey}
                  opening={!!opening}
                  onGazetteer={openGazetteer}
                  theme={theme}
                  paused={paused}
                  onTheme={switchTheme}
                  onMotion={() => setPaused((value) => !value)}
                  onLanguage={() => {
                    const next = language === 'en' ? 'ar' : 'en';
                    setLanguage(next);
                    keepInUrl(next, theme);
                  }}
                  onReset={() => {
                    resetSheet();
                    reset();
                  }}
                />,
                header,
              )}
            {opening ? (
              <PublicOpening
                language={language}
                key={askKey}
                opening={opening}
                onGazetteer={openGazetteer}
                onPlace={openPlace}
                onStart={(key) => {
                  setLayer(key);
                  setScene('area');
                }}
                onGuided={() => {
                  setGuided(0);
                  setScene('area');
                }}
              />
            ) : (
              <>
                {large && chooser}
                {large && layerStatus}
                {guided !== null ? (
                  <GuidedStory
                    language={language}
                    step={guided}
                    onStep={setGuided}
                  />
                ) : null}
                <PublicStory
                  language={language}
                  registry={registry}
                  cards={[
                    ...(currentStory?.cards ?? []),
                    ...(busyness?.cards ?? []),
                  ]}
                  population={
                    currentStory
                      ? {
                          sex: split?.sex ?? 'none',
                          cards:
                            typeof result === 'string' ? result : result?.cards,
                          choose: (sex) =>
                            void choosePopulation(currentStory, sex),
                        }
                      : undefined
                  }
                  pending={
                    running !== null && running === selectedAreaRequest()
                  }
                  failed={
                    failed !== null &&
                    (failed === 'venue' || failed === selectedAreaRequest())
                  }
                  onRun={(activity) => {
                    void run(activity);
                  }}
                  onOpen={onOpen}
                  onReset={() => {
                    resetSheet();
                    reset();
                  }}
                  named={named}
                />
                {!large && chooser}
                {permits?.month && permits.months ? (
                  <section data-part="permit-months">
                    <SaleButtons
                      label={text(language, 'layers.fdi.filter.period')}
                      active={permits.month}
                      options={permits.months}
                      select={setMonth}
                      render={(value) => (
                        <FactChip
                          variant="reference"
                          kind="calendar_month"
                          language={language}
                          value={value}
                          recordId={value}
                        />
                      )}
                    />
                    {permits.area_reason ? (
                      <p role="status">
                        {text(
                          language,
                          permits.area_reason === 'multiple_municipalities'
                            ? 'layers.permits.multiple'
                            : 'draw.reason.noData',
                        )}
                      </p>
                    ) : null}
                  </section>
                ) : null}
                {!large && layerStatus}
                {mounted?.payload.layers.flatMap((row) =>
                  row.key === 'public_places' &&
                  mounted.input.tables.some(
                    (table) => table.tableName === 'pub_venue_busyness',
                  )
                    ? row.features
                        .filter((feature) => listedPlaceKey(feature, registry))
                        .map((feature) => (
                          <button
                            type="button"
                            key={feature.feature_id}
                            data-busyness-place={
                              listedPlaceKey(feature, registry) ?? undefined
                            }
                            onClick={() => {
                              const token = generation.current;
                              void loadBusyness(
                                listedPlaceKey(feature, registry)!,
                              )
                                .then((result) => {
                                  if (token === generation.current)
                                    setBusyness(result);
                                })
                                .catch(() => {
                                  if (token === generation.current)
                                    setFailed('venue');
                                });
                            }}
                          >
                            {text(language, 'story.busyness')}
                            <bdi className="busyness-place">
                              <SegmentText
                                language={language}
                                segments={feature.name_segments ?? []}
                              />
                            </bdi>
                          </button>
                        ))
                    : [],
                )}
              </>
            )}
          </>
        )}
      />
    </div>
  );
  return (
    <LayerLoadingContext.Provider value={large && loading}>
      <OpenSales.Provider value={() => chooseLayer('property_prices')}>
        {page}
      </OpenSales.Provider>
    </LayerLoadingContext.Provider>
  );
}
