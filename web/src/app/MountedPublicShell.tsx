import { ReadyQuestions } from '../journeys/opening/ResponseChoices';
import { GuidePair } from '../atlas/GuidePair';
import { chooseUse } from '../stage/layers/land-use';
import { useOpeningLayers } from '../stage/layers/opening';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { PlaceCandidate } from '../api/areas';
import { useEditionChanged } from '../api/edition';
import { industrialGuide, planOf } from '../atlas/business-path';
import { LayerMenu, type LayerKey } from '../atlas/LayerMenu';
import { loadPublicLayer } from '../api/public-layer';
import {
  loadBusyness,
  loadPopulationSplit,
  type PopulationCard,
  type SelectedArea,
  listedPlaceKey,
  inputRelease,
  registryForDisplay,
  ReleaseConflict,
  runPublicStory,
  type StoryEvidence,
} from '../api/public-opening';
import type { RegistryInput } from '../facts/registry';
import { text, type Language } from '../i18n';
import type { Asked } from '../journeys/answer/contract';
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
import { acceptPayload } from '../stage/layers/refuse';
import {
  LayerLoadingContext,
  LayerHiddenContext,
  useLargeMap,
} from '../stage/layers/large-map';
import { FactChip } from '../facts/FactChip';
import { SegmentText } from '../stage/layers/Segments';
import {
  backPlace,
  keepQuestion,
  pressPlace,
  leaveArea,
  resetArea,
  selectedAreaRequest,
} from '../state/area-actions';
import { PlaceCard } from '../journeys/press/PlaceCard';
import { useArea } from '../state/store';
import { AnswerShell } from '../shell/AnswerShell';
import { AnswerPage, pickOnMap } from '../journeys/answer/AnswerPage';
import {
  hasAnswer,
  partOf,
  PARTS,
  roomOf,
  type PartTable,
} from '../journeys/answer/parts';
import {
  acceptedAreaId,
  ask,
  setCandidate,
  back,
  openList,
  startOver,
  useTurns,
} from '../journeys/answer/turns';

function requestParam(name: string): string | null {
  const search = globalThis.location?.search;
  if (typeof search !== 'string') return null;
  return new URLSearchParams(search).get(name);
}
export { PUBLIC_LAYERS } from '../atlas/LayerMenu';
type ActiveStory = StoryEvidence & { selection: SelectedArea };
type Split = Awaited<ReturnType<typeof loadPopulationSplit>>;
type Layer = Awaited<ReturnType<typeof loadPublicLayer>>;
type Venue = Awaited<ReturnType<typeof loadBusyness>>;
type Selection = { layer: LayerKey; areaId?: string; month?: string };
type Choice = {
  sex: 'female' | 'male';
  result: Split | 'loading' | 'unavailable';
};

interface Answers {
  // A withdrawn layer has finished loading. A null result is a failed request.
  loaded: { selection: Selection; result: Layer | null | 'withdrawn' } | null;
  story: ActiveStory | null;
  split: Choice | null;
  busyness: Venue | null;
  changed: boolean;
}
const initialAnswers: Answers = {
  loaded: null,
  story: null,
  split: null,
  busyness: null,
  changed: false,
};
type Arrival =
  | { loaded: { selection: Selection; result: Layer } }
  | { story: ActiveStory }
  | { split: Choice & { result: Split } }
  | { busyness: Venue };

function arrivingInput(arrival: Arrival): RegistryInput {
  if ('loaded' in arrival) return arrival.loaded.result.input;
  if ('story' in arrival) return arrival.story.input;
  if ('split' in arrival) return arrival.split.result.input;
  return arrival.busyness.input;
}

/** Commit the reply and withdraw incompatible answers in the same update.
 * A story already left by the visitor does not count as a withdrawal. */
function receive(
  held: Answers,
  arrival: Arrival,
  area: SelectedArea | null,
): Answers {
  const next: Answers = { ...held, ...arrival, changed: false };
  const release = inputRelease(arrivingInput(arrival));
  function older(answer: { input: RegistryInput }) {
    const id = inputRelease(answer.input);
    return release && id && id !== release;
  }
  const layer = next.loaded?.result;
  if (next.loaded && layer && layer !== 'withdrawn' && older(layer)) {
    next.loaded = { selection: next.loaded.selection, result: 'withdrawn' };
    next.changed = true;
  }
  if (held.busyness && older(held.busyness)) {
    // Its drawer may still be open when one venue reply replaces another.
    if (!('busyness' in arrival)) next.busyness = null;
    next.changed = true;
  }
  if (next.story && next.story.selection !== area) {
    next.story = null;
    next.split = null;
  }
  if (next.story && older(next.story)) {
    // A separately verified choice can stand alone, without the old totals,
    // other cards or ring. A refused split never reaches this path.
    next.story =
      'split' in arrival
        ? {
            ...next.story,
            input: arrival.split.result.input,
            cards: arrival.split.result.cards.filter(
              (card) => card.sex === arrival.split.sex,
            ),
            rings: null,
          }
        : null;
    next.split = null;
    next.changed = true;
  }
  return next;
}

export function MountedPublicShell({
  extractUrl,
  answerParts = PARTS,
}: {
  extractUrl: string | null;
  /** Stand-in for a shell test. Production leaves this unset. */
  answerParts?: PartTable;
}) {
  const [language, setLanguage] = useState<Language>(
    requestParam('lang') === 'ar' ? 'ar' : 'en',
  );
  const [theme, setTheme] = useState<Theme>(
    requestParam('theme') === 'dark' ? 'dark' : 'light',
  );
  const [paused, setPaused] = useState(systemReducesMotion);
  const large = useLargeMap();
  useEffect(() => () => startOver(), []);
  const [asked, setAsked] = useState<Asked>();
  const [place, setScene] = useState<'opening' | 'area' | 'layer'>('opening');
  // The scene of an answer stands over the other two while a turn is held.
  // The offline list of places, opened from an answer, is the area scene.
  const { present: held, past } = useTurns();
  const topic = held?.asked.topic;
  const [manual, setManual] = useState<{ id: number; key: LayerKey }>();
  const mapped =
    held && !held.list && !industrialGuide(held.asked, topic)
      ? partOf(answerParts, held.asked.key)?.layer
      : undefined;
  const turn = held?.list || mapped ? null : held;
  const scene = turn ? 'answer' : held || place === 'layer' ? 'area' : place;
  const shopGuide =
    mapped === 'land_prices' &&
    !!held &&
    planOf(held.asked, topic) === 'opening.shop';
  useLayoutEffect(() => {
    if (shopGuide) chooseUse('CommercialPrices');
  }, [shopGuide]);
  const [askKey, setAskKey] = useState(0);
  const opening = useOpeningLayers(scene === 'opening');
  const focusPlace = useRef(false);
  /** The place pressed under the search of the opening; Reset forgets it. */
  const [named, setNamed] = useState<PlaceCandidate | null>(null);
  /** The Guided story's step; null on the question entry's own path. */
  const [guided, setGuided] = useState<number | null>(null);
  const [baseLayer, setLayer] = useState<LayerKey>('zone_electricity_growth');
  const [visibility, setVisibility] = useState<{
    id?: number;
    layer: LayerKey;
    hidden: boolean;
  }>();
  // Accepting a new area reissues the same question with the same values.
  // Back removes the old turn from the stack and starts a fresh choice.
  const sameQuestion =
    visibility?.id === held?.id ||
    (held &&
      past.some(
        (turn) =>
          turn.id === visibility?.id &&
          turn.asked.key === held.asked.key &&
          turn.asked.values === held.asked.values,
      ));
  const override =
    manual &&
    (held?.id === manual.id || (sameQuestion && manual.id === visibility?.id))
      ? manual.key
      : undefined;
  const layer = override ?? mapped ?? baseLayer;
  const change =
    sameQuestion && visibility?.layer === layer ? visibility : undefined;
  const hidden = !!change?.hidden;
  const [month, setMonth] = useState<string>();
  const [answers, setAnswers] = useState(initialAnswers);
  const { loaded, story, split } = answers;
  function accept(arrival: Arrival) {
    const selected = selectedAreaRequest();
    setAnswers((held) => receive(held, arrival, selected));
  }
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
    layer === 'construction_pipeline' &&
    area.presented?.showLayers &&
    !area.pointAreaId
      ? area.areaId
      : undefined;
  // Going back to the same area or month starts a fresh request, not a replay.
  const selection = useMemo(
    () => ({ layer, areaId, month, change }),
    [layer, areaId, month, change],
  );
  const current = loaded?.selection === selection;
  // A district answer still needs the guide's price conversion in its source
  // drawer. The clock still needs the choice of night. Neither redraws the map.
  const keep =
    change &&
    loaded?.selection.layer === layer &&
    (layer === 'night_lights' || (layer === 'land_prices' && layer === mapped));
  const heldLayer =
    (current || keep) && loaded?.result !== 'withdrawn'
      ? (loaded?.result ?? null)
      : null;
  // Keep a refusal visible on phones until the replacement request settles.
  const layerFailed =
    ((!large && !change) || current) && loaded?.result === null;
  useEffect(() => {
    if (scene !== 'area' || hidden) return;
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
        accept({ loaded: { result, selection } });
      })
      .catch(() => {
        if (token !== layerGeneration.current) return;
        setAnswers((held) => ({
          ...held,
          loaded: { result: null, selection },
        }));
      });
    return () => {
      layerGeneration.current += 1;
      request.abort?.();
    };
  }, [selection, scene, hidden]);
  const heldStory =
    story &&
    area.presented?.showLayers &&
    story.selection === selectedAreaRequest()
      ? story
      : null;
  const result = split?.result;
  const storyInput =
    heldStory &&
    (result && typeof result !== 'string' ? result.input : heldStory.input);
  const { registry, refused, changed } = useMemo(
    () =>
      registryForDisplay([
        ...(heldLayer ? [heldLayer.input] : []),
        ...(storyInput ? [storyInput] : []),
        ...(answers.busyness ? [answers.busyness.input] : []),
      ]),
    [heldLayer, storyInput, answers.busyness],
  );
  const mounted = refused ? null : heldLayer;
  const currentStory = refused ? null : heldStory;
  const busyness = refused ? null : answers.busyness;
  const permits =
    layer === 'construction_pipeline' ? mounted?.payload.layers[0] : undefined;
  useLayoutEffect(() => {
    if (currentStory)
      app.current
        ?.querySelector('.public-context-card')
        ?.scrollIntoView?.({ block: 'start' });
  }, [currentStory]);
  function openGazetteer() {
    focusPlace.current = true;
    setAskKey((key) => key + 1);
    // From an answer the list is a turn of its own, and Back leads back.
    if (!openList()) setScene('area');
  }
  // A second press keeps the card heading. Bring its new offer into reach.
  const focusOffer = useRef(false);
  useLayoutEffect(() => {
    if (focusOffer.current && area.second?.phase === 'offered')
      app.current
        ?.querySelector<HTMLButtonElement>('[data-action="second-compare"]')
        ?.focus();
    focusOffer.current = false;
  }, [area.second]);
  function preparePlace() {
    focusOffer.current = !!area.choice?.answer;
    opening?.select(null);
    // A submitted area still owns a drawing tool. An answered pin stays for comparison.
    if (area.presented && !area.choice) leaveArea();
  }
  /** Only the service can supply the position of a reviewed name. */
  function openPlace(place: PlaceCandidate) {
    preparePlace();
    const arabic = place.label_ar.trim()
      ? [{ kind: 'plain' as const, text: place.label_ar }]
      : undefined;
    pressPlace(
      { kind: 'key', placeKey: place.key },
      {
        name: place.label_en.trim()
          ? [{ kind: 'plain', text: place.label_en }]
          : (arabic ?? []),
        nameAr: arabic,
      },
    );
  }
  function closeOpeningPlace() {
    opening?.select(null);
    app.current
      ?.querySelector<HTMLInputElement>('.public-opening input')
      ?.focus();
  }
  function reset() {
    startOver();
    generation.current += 1;
    setAskKey((key) => key + 1);
    opening?.select(null);
    setAsked(undefined);
    setManual(undefined);
    setVisibility(undefined);
    setNamed(null);
    resetArea();
    setMonth(undefined);
    app.current
      ?.querySelectorAll<HTMLDetailsElement>('details[open]')
      .forEach((panel) => {
        panel.open = false;
      });
    setAnswers(initialAnswers);
    setRunning(null);
    setFailed(null);
    setScene('opening');
    setGuided(null);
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
  async function run() {
    const selection = selectedAreaRequest();
    if (!selection) return;
    const token = ++generation.current;
    setRunning(selection);
    setFailed(null);
    setAnswers((held) => ({ ...held, story: null, split: null }));
    try {
      const answer = await runPublicStory(null, language, selection);
      if (token === generation.current && selection === selectedAreaRequest())
        accept({ story: { ...answer, selection } });
    } catch (error) {
      if (token === generation.current && selection === selectedAreaRequest()) {
        if (error instanceof ReleaseConflict)
          setAnswers((held) => ({ ...held, changed: true }));
        else setFailed(selection);
      }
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
      setAnswers((held) => ({ ...held, split: null }));
      return;
    }
    // The same verified response holds both categories for this story.
    if (result && typeof result !== 'string') {
      accept({ split: { sex, result } });
      return;
    }
    setAnswers((held) => ({ ...held, split: { sex, result: 'loading' } }));
    const answer = await loadPopulationSplit(active).catch((error: unknown) =>
      error instanceof ReleaseConflict
        ? ('changed' as const)
        : ('unavailable' as const),
    );
    if (
      token !== generation.current ||
      active.selection !== selectedAreaRequest()
    )
      return;
    setAnswers((held) => {
      // A layer may have withdrawn the story without changing the selected area.
      if (held.story !== active) return held;
      if (answer === 'changed')
        return { ...held, story: null, split: null, changed: true };
      if (answer === 'unavailable')
        return { ...held, split: { sex, result: answer } };
      return receive(
        held,
        { split: { sex, result: answer } },
        active.selection,
      );
    });
  }
  const noLayerData =
    mounted?.status === 'NO_DATA' &&
    mounted.payload.layers.every((row) => row.features.length === 0);
  // Even a successful read can be refused by the map.
  const shown = useMemo(
    () =>
      change &&
      current &&
      mounted &&
      registry &&
      !noLayerData &&
      acceptPayload(mounted.payload, registry).ok,
    [change, current, mounted, registry, noLayerData],
  );
  function setLayerVisible(visible: boolean) {
    setVisibility({
      id: change?.id ?? held?.id,
      layer,
      hidden: !visible,
    });
  }
  function chooseLayer(key: LayerKey) {
    setVisibility(undefined);
    setAnswers((held) => ({ ...held, loaded: null }));
    setMonth(undefined);
    if (held && mapped)
      setManual(key === mapped ? undefined : { id: held.id, key });
    else setLayer(key);
  }
  const layerOnly = held ? !!override : place === 'layer';
  const foldTools = guided === null && (!!mapped || layerOnly);
  const chooser = (
    <LayerMenu
      key="layer"
      compact={foldTools}
      primary={layerOnly}
      language={language}
      layer={layer}
      large={large}
      visibility={hidden ? 'hidden' : shown ? 'shown' : undefined}
      onVisibility={setLayerVisible}
      onChoose={chooseLayer}
    />
  );
  const loading =
    scene === 'area' && !hidden && (!loaded || !current) && !layerFailed;
  const layerStatus = hidden ? null : layerFailed ? (
    <p role="alert">{text(language, 'layers.unavailable')}</p>
  ) : loading ? (
    <p role={change ? undefined : 'status'}>
      {text(language, 'stage.layerLoading')}
    </p>
  ) : noLayerData ? (
    <p role="status">{text(language, 'draw.reason.noData')}</p>
  ) : null;
  const updated =
    useEditionChanged() ||
    !!area.releaseChanged ||
    (opening?.changed ?? (answers.changed || changed));
  const notice = (
    <div className={updated ? 'release-update' : 'visually-hidden'}>
      <span role="status">
        {updated ? text(language, 'opening.updated') : null}
      </span>
      {updated && (
        <button type="button" onClick={() => location.reload()}>
          {text(language, 'opening.reload')}
        </button>
      )}
    </div>
  );
  const page = (
    <div
      className="opening-app mounted-opening atlas"
      data-opening-scene={scene}
      data-loading={opening?.loading || undefined}
      ref={app}
      onKeyDown={(event) => {
        // A source drawer or the terms dialog owns Escape until it closes.
        if (
          event.key !== 'Escape' ||
          event.currentTarget.querySelector('[role="dialog"], dialog[open]')
        )
          return;
        if (opening?.selected) {
          event.preventDefault();
          closeOpeningPlace();
        } else if (opening && area.choice) {
          // Escape gives up a choice on its way, and else goes one step back.
          event.preventDefault();
          backPlace();
        }
      }}
    >
      {/* Keep the camera provider and reset handler while placing the bar
          outside the scroll port and the collapsible sheet. */}
      <div ref={setHeader} />
      <AnswerShell
        language={language}
        theme={theme}
        extractUrl={extractUrl}
        sourceLayers={noLayerData || turn ? null : (mounted?.payload ?? null)}
        turn={turn?.id ?? null}
        room={turn && roomOf(answerParts, turn.asked.key, turn.mapForward)}
        subject={turn?.subject ?? null}
        onPickSubject={turn ? (point) => pickOnMap(turn.id, point) : undefined}
        sourceRelease={mounted ? inputRelease(mounted.input) : null}
        registry={opening?.registry ?? registry}
        opening={opening}
        releaseChanged={updated}
        quiet={scene === 'opening'}
        rings={turn ? null : (currentStory?.rings ?? null)}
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
            {opening
              ? notice
              : header &&
                createPortal(<div inert={inert}>{notice}</div>, header)}
            {opening ? (
              <PublicOpening
                language={language}
                key={askKey}
                former={asked}
                onAsk={(next) => {
                  // A question from a chosen place keeps that place.
                  const areaId = area.choice ? acceptedAreaId() : undefined;
                  const kept = areaId ? { ...next, areaId } : next;
                  if (areaId) keepQuestion(next.key);
                  // The answer page takes the question: Back from its first
                  // answer finds the former question of the opening.
                  if (!hasAnswer(answerParts, next.key)) {
                    setAsked(kept);
                    return false;
                  }
                  ask(kept);
                  return true;
                }}
                opening={opening}
                onOpen={onOpen}
                card={
                  area.choice
                    ? (choose) => (
                        <PlaceCard
                          language={language}
                          onOpen={onOpen}
                          choose={choose}
                        />
                      )
                    : undefined
                }
                onUse={(point) => {
                  const [longitude, latitude] = point.position;
                  preparePlace();
                  pressPlace(
                    { kind: 'pin', pin: { longitude, latitude } },
                    {
                      name: point.feature.name_segments ?? [],
                      nameAr: point.feature.name_ar,
                    },
                  );
                }}
                onClose={closeOpeningPlace}
                onGazetteer={openGazetteer}
                onPlace={openPlace}
                onFound={area.choice ? leaveArea : undefined}
                onStart={(key) => {
                  setVisibility(undefined);
                  setLayer(key);
                  setScene('layer');
                }}
                onGuided={() => {
                  setVisibility(undefined);
                  setGuided(0);
                  setScene('area');
                }}
              />
            ) : turn ? (
              <AnswerPage
                turn={turn}
                topic={topic}
                language={language}
                onOpen={onOpen}
                table={answerParts}
              />
            ) : (
              <>
                {!large && chooser}
                {!large && layerStatus}
                {area.choice && !held && (
                  <button
                    type="button"
                    className="place-return"
                    data-action="back-to-place"
                    onClick={() => {
                      // An answer that stands on the map ends with it.
                      startOver();
                      setScene('opening');
                    }}
                  >
                    {text(language, 'pick.backToPlace')}
                  </button>
                )}
                {held && mapped && !override && (
                  <AnswerPage
                    turn={held}
                    backToPlace={!!area.choice && !past.length}
                    evidence={
                      mapped === 'land_prices' &&
                      mounted &&
                      registry &&
                      !noLayerData ? (
                        <GuidePair
                          payload={mounted.payload}
                          registry={registry}
                          language={language}
                          onOpen={onOpen}
                        />
                      ) : null
                    }
                    topic={topic}
                    language={language}
                    onOpen={onOpen}
                    table={answerParts}
                  />
                )}
                {held && (!mapped || override) && (
                  <div className="answer-bar">
                    <button
                      type="button"
                      data-action="answer-back"
                      onClick={override ? () => setManual(undefined) : back}
                    >
                      {text(language, 'answer.back')}
                    </button>
                  </div>
                )}
                {large && chooser}
                {large && layerStatus}
                {guided !== null ? (
                  <GuidedStory
                    language={language}
                    step={guided}
                    named={held?.named === undefined ? named : held.named}
                    answered={!!currentStory?.cards.length}
                    onStep={setGuided}
                  />
                ) : null}
                <PublicStory
                  besideAnswer={foldTools}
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
                    (refused && !changed) ||
                    (failed !== null &&
                      (failed === 'venue' || failed === selectedAreaRequest()))
                  }
                  onRun={() => {
                    void run();
                  }}
                  onOpen={onOpen}
                  onReset={() => {
                    resetSheet();
                    reset();
                  }}
                  named={held?.named === undefined ? named : held.named}
                  onNamed={(place, different) => {
                    if (held) setCandidate(held.id, place, different);
                    else {
                      if (different) leaveArea();
                      setNamed(place);
                    }
                  }}
                />
                {(!held || held.list || override) && (
                  <ReadyQuestions
                    key={held?.id ?? 'site'}
                    language={language}
                    previous={held?.asked ?? asked}
                    onAsk={ask}
                  />
                )}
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
                                    accept({ busyness: result });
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
        <LayerHiddenContext.Provider value={hidden || (!!change && !current)}>
          {page}
        </LayerHiddenContext.Provider>
      </OpenSales.Provider>
    </LayerLoadingContext.Provider>
  );
}
