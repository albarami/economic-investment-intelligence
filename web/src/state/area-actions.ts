/**
 * Applies a drawing event, then posts the typed body when the person submits.
 */
import type { FetchLike, AreaAnswer, PublicPointIds } from '../api/areas';
import { postMakeArea, postShape } from '../api/areas';
import { loadPointChains, postPointContext } from '../api/point-context';
import {
  assembleDriveBody,
  assemblePinBody,
  assemblePlaceBody,
  assembleShapeBody,
  assembleShapeIdBody,
  driveBodyExact,
  placePreset,
  type AreaMode,
  type PinBody,
  type PlaceBody,
} from '../controls/area-request';
import {
  applyGesture,
  idleSession,
  step,
  type MapPort,
  type SessionEvent,
} from '../controls/draw-session';
import { presentAnswer, type Presented } from '../controls/present';
import { createRegistry } from '../facts/registry';
import { filterPublicToOutline } from '../stage/layers/area-filter';
import { resetUseChoice } from '../stage/layers/land-use';
import { chooseSale } from '../stage/layers/property-sales';
import type { LayerPayload } from '../stage/layers/payload';
import { useSyncExternalStore } from 'react';

import {
  clearArea,
  getArea,
  replaceArea,
  type ChoiceName,
  type PlaceAnswer,
  type PlaceChoice,
  type SecondPlace,
} from './store';

let port: MapPort | null = null;
let portToken = 0;
let fetchImpl: FetchLike | null = null;
let clientOwned = false;
let layers: LayerPayload | null = null;
/** The release of the held payload; null when its shell named none. */
let layersRelease: string | null = null;
/** The newest release that the page has seen, of a layer or of an area. It
 * stays when a payload is withdrawn. */
let newestRelease: string | null = null;
/** What the server said of the presented area: its release and its points. */
let answered: {
  presented: Presented;
  release: string;
  points: PublicPointIds | null;
} | null = null;
let lastDriveBody: unknown = null;
/** The submission on its way: the body of a named place, '' for a drawing. */
let submission: { place: string } | null = null;
let requestGeneration = 0;
let selectedRequest: import('../api/public-opening').SelectedArea | null = null;

export function selectedAreaRequest() {
  return selectedRequest;
}
/** Set by a touch or pen Use pointerup; cleared by that gesture's click. */
let compatibilityClick = false;
const portListeners = new Set<() => void>();
let viewRevision = 0;
const viewListeners = new Set<() => void>();
const resetListeners = new Set<() => void>();

export function registerPort(next: MapPort): number {
  portToken += 1;
  port = next;
  notifyPort();
  return portToken;
}

export function releasePort(token: number): void {
  if (token === 0 || token !== portToken) return;
  port?.restoreGestures();
  port = null;
  portToken = 0;
  notifyPort();
}

export function activePort(): MapPort | null {
  return port;
}

export function usePort(): MapPort | null {
  return useSyncExternalStore(subscribePort, activePort, activePort);
}

function subscribePort(listener: () => void): () => void {
  portListeners.add(listener);
  return () => portListeners.delete(listener);
}

function notifyPort(): void {
  for (const listener of portListeners) listener();
}

export function useViewRevision(): number {
  return useSyncExternalStore(
    subscribeView,
    readViewRevision,
    readViewRevision,
  );
}

function readViewRevision(): number {
  return viewRevision;
}

export function subscribeView(listener: () => void): () => void {
  viewListeners.add(listener);
  return () => viewListeners.delete(listener);
}

/** Follows Reset, also while no map is there to take it. */
export function subscribeReset(listener: () => void): () => void {
  resetListeners.add(listener);
  return () => resetListeners.delete(listener);
}

/** Bumps the overlay after a map camera or resize event. No drawing event. */
export function publishViewRevision(): void {
  viewRevision += 1;
  for (const listener of viewListeners) listener();
}

export function registerFetch(next: FetchLike): void {
  fetchImpl = next;
  clientOwned = false;
}

/** Installs the application client only when nothing is registered yet. */
export function adoptAreaClient(next: FetchLike): boolean {
  if (fetchImpl) return false;
  fetchImpl = next;
  clientOwned = true;
  return true;
}

export function releaseOwnedClient(): void {
  if (!clientOwned) return;
  fetchImpl = null;
  clientOwned = false;
  compatibilityClick = false;
}

export function releaseAreaClient(): void {
  fetchImpl = null;
  clientOwned = false;
  compatibilityClick = false;
}

/** A new pointer gesture on Use. Drops a click arm from an earlier gesture. */
export function beginUsePointer(): void {
  compatibilityClick = false;
}

/**
 * Touch or pen pointerup on Use. Arms the compatibility click, then submits.
 * A mouse pointerup does not submit.
 */
export function submitUsePointer(pointerType: string): void {
  if (pointerType === 'mouse') return;
  compatibilityClick = true;
  void submitArea();
}

/**
 * Click on Use. A touch or pen compatibility click submits only through the
 * pointerup above and never sends a drawing again: a preset pressed between
 * the two stays the last press. Keyboard activation has detail 0 and always
 * submits.
 */
export function submitUseClick(detail: number): void {
  if (detail === 0 || !compatibilityClick) {
    void submitArea();
    return;
  }
  compatibilityClick = false;
}

/** The shell named the held payload as of another release than this answer. */
function otherRelease(presented: Presented | null): boolean {
  return (
    answered?.presented === presented &&
    layersRelease !== null &&
    answered.release !== layersRelease
  );
}

/**
 * The points of the held payload that the server named with this area.
 * Null while no payload is held, and for a payload of another release.
 */
function areaLayers(presented: Presented | null): LayerPayload | null {
  if (!layers || !presented?.showLayers || !presented.outline) return null;
  if (otherRelease(presented)) return null;
  return filterPublicToOutline(
    layers,
    presented.outline,
    answered?.presented === presented ? answered.points : null,
  );
}

/**
 * A layer payload never takes the chosen area away (decision 0224). The
 * area, its answer, its pin and a request on its way stay; the points shown
 * are chosen again from each payload. Only a payload that its shell names
 * as of another release than the answer clears the area.
 */
export function registerLayers(
  next: LayerPayload | null,
  release: string | null = null,
): void {
  if (layers === next) return;
  const wasPermits = layers?.layers[0]?.key === 'construction_pipeline';
  layers = next;
  layersRelease = next ? release : null;
  if (next && release) newestRelease = release;
  const area = getArea();
  // Keep the server's selection through the gap between layer responses.
  // A permit response already contains this exact drawing and its polygons.
  if (
    area.areaId &&
    // Only an outline that the visitor drew is sent with the permits.
    !area.pointAreaId &&
    (next ? next.layers[0]?.key === 'construction_pipeline' : wasPermits)
  ) {
    replaceArea({ ...area, filtered: next });
    return;
  }
  if (otherRelease(area.presented)) {
    requestGeneration += 1;
    answered = null;
    selectedRequest = null;
    replaceArea({
      session: area.session,
      presented: null,
      filtered: null,
      ownPin: null,
    });
    return;
  }
  replaceArea({ ...area, filtered: areaLayers(area.presented) });
}

export function lastPostedDriveBody(): unknown {
  return lastDriveBody;
}

/** A request that was left never comes back and never holds the next one. */
function leaveRequest(): void {
  requestGeneration += 1;
  selectedRequest = null;
  submission = null;
}

/**
 * The visitor's own act leaves the chosen area: another tool, another place,
 * escape (decision 0224 item 3). Its answer, outline, pin, points, request and
 * drawing go together, so nothing of the old area stands beside the new choice.
 */
export function leaveArea(): void {
  discardArea(false);
}

/** An answer of another release than the page's: the choice goes whole. */
function releaseChanged(): void {
  former.length = 0;
  discardArea(true);
}

function discardArea(changed: boolean): void {
  leaveRequest();
  answered = null;
  port?.restoreGestures();
  const { frameWidth, frameHeight } = getArea().session;
  replaceArea({
    ...(changed ? { releaseChanged: true } : {}),
    session: idleSession(frameWidth, frameHeight),
    presented: null,
    filtered: null,
    ownPin: null,
  });
}

/** An accepted area with what the server said of it, kept in memory only. */
export type HeldArea = {
  memory: ReturnType<typeof getArea>;
  request: import('../api/public-opening').SelectedArea | null;
  answered: {
    presented: Presented;
    release: string;
    points: PublicPointIds | null;
  } | null;
};

export function holdArea(): HeldArea {
  return { memory: getArea(), request: selectedRequest, answered };
}

/** Brings a held area back; a request on its way belongs to the area left.
 * An area that another release than the newest one answered does not come
 * back: it is left with its request, and false says so. */
export function restoreArea(held: HeldArea): boolean {
  const { memory } = held;
  const { choice, second } = memory;
  const release =
    held.answered?.presented === memory.presented
      ? held.answered.release
      : choice?.release;
  if (
    (choice && getArea().releaseChanged) ||
    (release?.trim() &&
      ((newestRelease !== null && release !== newestRelease) ||
        (choice && pageRelease !== null && release !== pageRelease)))
  ) {
    if (choice) releaseChanged();
    else leaveArea();
    return false;
  }
  leaveRequest();
  selectedRequest = held.request;
  answered = held.answered;
  port?.restoreGestures();
  const { frameWidth, frameHeight } = getArea().session;
  replaceArea({
    ...memory,
    session: memory.presented
      ? { ...memory.session, frameWidth, frameHeight }
      : idleSession(frameWidth, frameHeight),
    filtered: areaLayers(memory.presented),
  });
  // Only a live read may leave a card waiting. Restart the first before
  // its comparison, or just the comparison if the first was complete.
  if (
    choice &&
    (choice.phase === 'pending' ||
      (choice.phase === 'accepted' && !choice.answer))
  ) {
    void choosePlace(choice.origin, choice.named, choice.presetId, {
      questions: choice.questions,
      second,
    });
  } else if (second?.phase === 'pending') {
    void compareSecond();
  }
  return true;
}

export function dispatch(event: SessionEvent): void {
  const leaves = event.type === 'escape' || event.type === 'select-tool';
  const active = port;
  if (!active) {
    if (leaves) leaveArea();
    return;
  }
  if (leaves) leaveRequest();
  const area: ReturnType<typeof getArea> = leaves
    ? {
        session: getArea().session,
        presented: null,
        filtered: null,
        ownPin: null,
      }
    : getArea();
  const result = step(area.session, event, active);
  if (
    result.session !== area.session &&
    event.type !== 'focus-knob' &&
    event.type !== 'focus-knob-clear' &&
    !leaves
  ) {
    // The drawing on its way is no longer this one: it frees the next press.
    requestGeneration += 1;
    submission = null;
  }
  applyGesture(result.gesture, active);
  replaceArea({ ...area, session: result.session });
}

export function restoreOnUnmount(): void {
  port?.restoreGestures();
}

export function setFrame(width: number, height: number): void {
  if (width < 1 || height < 1) return;
  const area = getArea();
  const fresh =
    area.session.phase === 'idle' && area.session.vertices.length === 0;
  replaceArea({
    ...area,
    session: {
      ...area.session,
      frameWidth: width,
      frameHeight: height,
      crosshairX: fresh ? width / 2 : area.session.crosshairX,
      crosshairY: fresh ? height / 2 : area.session.crosshairY,
    },
  });
}

export async function submitArea(): Promise<void> {
  // The last press counts: only this same drawing waits for its answer.
  if (submission?.place === '') return;
  const active = port;
  const fetchLike = fetchImpl;
  if (!active || !fetchLike) return;
  const own = (submission = { place: '' });
  const generation = ++requestGeneration;
  const session = getArea().session;
  try {
    applyGesture('restore', active);
    if (session.tool === 'polygon') {
      await submitPolygon(fetchLike, generation);
      return;
    }
    await submitPin(fetchLike, generation);
  } catch {
    publish(
      {
        kind: 'refused',
        httpStatus: 422,
        code: 'INVALID_ARGUMENT',
      },
      session,
      generation,
    );
  } finally {
    if (submission === own) submission = null;
  }
}

/** S3-T10's picker supplies only a selected gazetteer key and closed preset id. */
export async function submitPlaceArea(
  placeKey: string,
  presetId: string,
): Promise<void> {
  const body = assemblePlaceBody(placeKey, presetId);
  if (!body) {
    refusePlace(presetId);
    return;
  }
  if (!fetchImpl) return;
  // The last press counts: only the same request again waits for its answer.
  const place = JSON.stringify(body);
  if (submission?.place === place) return;
  const own = (submission = { place });
  const generation = ++requestGeneration;
  const session = placeSession(body.mode, body.cutoff);
  try {
    port?.restoreGestures();
    const answer = await postMakeArea(body, fetchImpl);
    rememberSelection(answer, body, generation);
    publish(answer, session, generation, true);
  } catch {
    publish(
      { kind: 'refused', httpStatus: 422, code: 'INVALID_ARGUMENT' },
      session,
      generation,
      true,
    );
  } finally {
    if (submission === own) submission = null;
  }
}

/** The session of a named place: the pressed size, and no drawing. */
function placeSession(
  mode: AreaMode | null,
  cutoff: number | null,
): ReturnType<typeof getArea>['session'] {
  return {
    ...getArea().session,
    tool: mode === null ? null : mode === 'distance' ? 'radius' : 'travel',
    mode,
    cutoff,
    pin: null,
    vertices: [],
    closed: false,
  };
}

/**
 * The page's own rule refused the key or the size of a press. Nothing is
 * posted, and the panel says what it says of a refusal by the server. The
 * area that stood goes with its request, so an answer still on its way never
 * comes back over the sentence.
 */
function refusePlace(presetId: string): void {
  leaveRequest();
  port?.restoreGestures();
  const preset = placePreset(presetId);
  publish(
    { kind: 'refused', httpStatus: 422, code: 'INVALID_ARGUMENT' },
    placeSession(preset?.mode ?? null, preset?.cutoff ?? null),
    requestGeneration,
    true,
  );
}

function areaWithoutPointId() {
  const area = { ...getArea() };
  delete area.pointAreaId;
  return area;
}

/** The first reach of a new place: 500 m, in sight and open to change. */
export const FIRST_REACH = 'distance-b';
/** The earlier places, each as it was when another place replaced it. */
const former: HeldArea[] = [];
/** The release of the opening's own layers; null while the page names none. */
let pageRelease: string | null = null;

export function registerPageRelease(release: string | null): void {
  pageRelease = release;
}

type Origin = PlaceChoice['origin'];
type Gone = { kind: 'outside' | 'no_data' | 'failed' | 'changed' };

/** The body of a choice: the visitor's own point, or the key as it is. */
function choiceBody(origin: Origin, presetId: string) {
  if (origin.kind === 'key')
    return assemblePlaceBody(origin.placeKey, presetId);
  const preset = placePreset(presetId);
  if (!preset) return null;
  const assembled = assemblePinBody(origin.pin, preset.mode, preset.cutoff);
  return assembled.ok ? assembled.body : null;
}

/** The area of a place: its reach, and the centre that the server accepted. */
async function makePlace(
  body: PinBody | PlaceBody,
  fetchLike: FetchLike,
  release: string | null,
) {
  let answer: AreaAnswer;
  try {
    answer = await postMakeArea(body, fetchLike);
  } catch {
    return { kind: 'failed' } as const;
  }
  if (answer.kind !== 'envelope') return { kind: 'failed' } as const;
  const { envelope } = answer;
  if (release && envelope.release_id !== release)
    return { kind: 'changed' } as const;
  if (envelope.status === 'OUT_OF_SCOPE') return { kind: 'outside' } as const;
  if (envelope.status === 'NO_DATA') return { kind: 'no_data' } as const;
  const centre = envelope.payload?.record.point;
  // A pin stands only on the centre that the server accepted.
  if (envelope.status !== 'OK' || !envelope.payload || !centre)
    return { kind: 'failed' } as const;
  return {
    kind: 'made',
    answer,
    payload: envelope.payload,
    centre,
    release: envelope.release_id,
  } as const;
}

/** What is held at the place, and the source chain of each of its figures. */
async function readPlace(
  areaId: string,
  fetchLike: FetchLike,
  release: string,
): Promise<{ kind: 'held'; answer: PlaceAnswer } | Gone> {
  try {
    const read = await postPointContext(areaId, fetchLike, release);
    if (read.kind !== 'held')
      return { kind: read.kind === 'refused' ? 'failed' : read.kind };
    const registry = createRegistry(await loadPointChains(read));
    return { kind: 'held', answer: { read, registry } };
  } catch {
    return { kind: 'failed' };
  }
}

/**
 * A press on the ground, or the button of a mark. Beside an accepted place
 * it asks nothing yet: it marks the spot and offers the comparison. In every
 * other case it chooses the place.
 */
export function pressPlace(
  origin: Origin,
  named: ChoiceName | null = null,
): void {
  const area = getArea();
  if (area.releaseChanged || area.session.tool !== null) return;
  if (area.choice?.phase === 'accepted' && area.choice.answer) {
    const second: SecondPlace = {
      origin,
      named,
      phase: 'offered',
      centre: null,
      answer: null,
    };
    replaceArea({ ...area, second });
    return;
  }
  former.length = 0;
  void choosePlace(origin, named);
}

/**
 * One accepted place (decision 0218 item 4). The newest act owns the map:
 * what stood before goes at once, and an answer that comes back for an older
 * act is dropped. Sea and abroad leave no pin, no reach and no answer.
 */
export async function choosePlace(
  origin: Origin,
  named: ChoiceName | null = null,
  presetId: string = FIRST_REACH,
  kept: Pick<PlaceChoice, 'questions'> & { second?: SecondPlace | null } = {
    questions: [],
  },
): Promise<void> {
  const fetchLike = fetchImpl;
  const body = choiceBody(origin, presetId);
  if (!body) return;
  leaveRequest();
  const generation = requestGeneration;
  answered = null;
  port?.restoreGestures();
  const { frameWidth, frameHeight } = getArea().session;
  const session: ReturnType<typeof getArea>['session'] = {
    ...idleSession(frameWidth, frameHeight),
    mode: body.mode,
    cutoff: body.cutoff,
  };
  const blank = { session, presented: null, filtered: null, ownPin: null };
  const pending: PlaceChoice = {
    release: getArea().choice?.release ?? pageRelease,
    origin,
    named,
    presetId,
    phase: 'pending',
    centre: null,
    answer: null,
    questions: kept.questions,
  };
  if (!fetchLike) {
    replaceArea({
      ...blank,
      choice: { ...pending, phase: 'failed' },
      second: kept.second ?? null,
    });
    return;
  }
  replaceArea({ ...blank, choice: pending, second: kept.second ?? null });
  const made = await makePlace(body, fetchLike, pending.release);
  if (generation !== requestGeneration) return;
  if (made.kind === 'changed') return releaseChanged();
  if (made.kind !== 'made') {
    replaceArea({
      ...blank,
      choice: { ...pending, phase: made.kind },
      second: getArea().second,
    });
    return;
  }
  rememberSelection(made.answer, body, generation);
  const presented = presentAnswer(made.answer, {
    kind: origin.kind === 'key' ? 'place' : 'pin',
    mode: body.mode,
    cutoff: body.cutoff,
    ownRing: [],
    pin: origin.kind === 'pin' ? origin.pin : null,
  });
  answered = {
    presented,
    release: made.release,
    points: made.payload.point_feature_ids,
  };
  const choice: PlaceChoice = {
    ...pending,
    release: made.release,
    phase: 'accepted',
    centre: made.centre,
  };
  replaceArea({
    session: { ...session, phase: 'submitted' },
    presented,
    filtered: areaLayers(presented),
    // A key never becomes the visitor's own pin.
    ownPin: origin.kind === 'pin' ? origin.pin : null,
    // The answer page keeps only an area that holds its identifier.
    areaId: made.payload.area_id,
    pointAreaId: made.payload.area_id,
    choice,
    second: getArea().second,
  });
  const place = await readPlace(made.payload.area_id, fetchLike, made.release);
  if (generation !== requestGeneration) return;
  if (place.kind === 'changed') return releaseChanged();
  const current = getArea().choice ?? choice;
  if (place.kind !== 'held') {
    selectedRequest = null;
    answered = null;
    replaceArea({
      ...blank,
      choice: { ...current, phase: place.kind },
      second: getArea().second,
    });
    return;
  }
  replaceArea({ ...getArea(), choice: { ...current, answer: place.answer } });
  if (getArea().second?.phase === 'pending') await compareSecond();
}

/**
 * Another reach at the same place: the same point, or the same key. A
 * comparison follows its first place to the new reach; no old reach stays.
 */
export async function chooseReach(presetId: string): Promise<void> {
  const { choice, second } = getArea();
  if (!choice) return;
  const asked: SecondPlace | null =
    second && second.phase !== 'offered'
      ? { ...second, phase: 'pending', centre: null, answer: null }
      : (second ?? null);
  await choosePlace(choice.origin, choice.named, presetId, {
    questions: choice.questions,
    second: asked,
  });
}

/** The same place and the same reach asked again: Retry, and "ask again". */
export function retryPlace(): Promise<void> {
  const { choice } = getArea();
  if (!choice) return Promise.resolve();
  return chooseReach(choice.presetId);
}

/** The card remembers the questions that were asked from it. */
export function keepQuestion(key: string): void {
  const area = getArea();
  if (!area.choice || area.choice.questions.includes(key)) return;
  const questions = [...area.choice.questions, key];
  replaceArea({ ...area, choice: { ...area.choice, questions } });
}

function placeSecond(second: SecondPlace | null): void {
  replaceArea({ ...getArea(), second });
}

/** The second place is asked at the reach of the first, and shown beside it. */
export async function compareSecond(): Promise<void> {
  const { choice, second } = getArea();
  const fetchLike = fetchImpl;
  const body = second && choice && choiceBody(second.origin, choice.presetId);
  if (!choice?.answer || !second || !body) return;
  if (!fetchLike) return placeSecond({ ...second, phase: 'failed' });
  // This pending object belongs to this comparison alone. Cancel, Back
  // and a new choice replace it without interrupting the first place.
  const asked: SecondPlace = {
    ...second,
    phase: 'pending',
    centre: null,
    answer: null,
  };
  placeSecond(asked);
  const made = await makePlace(body, fetchLike, choice.release);
  if (getArea().second !== asked) return;
  const place =
    made.kind === 'made'
      ? await readPlace(made.payload.area_id, fetchLike, made.release)
      : made;
  if (getArea().second !== asked) return;
  if (place.kind === 'changed') return releaseChanged();
  placeSecond(
    place.kind === 'held' && made.kind === 'made'
      ? {
          ...asked,
          phase: 'compared',
          centre: made.centre,
          answer: place.answer,
        }
      : { ...asked, phase: place.kind === 'held' ? 'failed' : place.kind },
  );
}

/** The second place takes the place of the first, which Back brings again. */
export function changeToSecond(): void {
  const area = getArea();
  const { choice, second } = area;
  if (!choice || !second) return;
  former.push({ ...holdArea(), memory: { ...area, second: null } });
  void choosePlace(second.origin, second.named, choice.presetId);
}

/** The first place and its answer stay as they were. */
export function cancelSecond(): void {
  if (!getArea().second) return;
  placeSecond(null);
}

/**
 * One step back: from the comparison to the first place, from a place that
 * replaced another to that earlier place, from the first place to the
 * opening. A choice still on its way is given up in the same step.
 */
export function backPlace(): void {
  const { choice, second } = getArea();
  if (!choice) return;
  if (second && choice.answer) return cancelSecond();
  const earlier = former.pop();
  if (earlier) restoreArea(earlier);
  else leaveArea();
}

async function submitPolygon(
  fetchLike: FetchLike,
  generation: number,
): Promise<void> {
  const session = getArea().session;
  const shaped = assembleShapeBody(session.vertices);
  if (!shaped.ok || !session.closed) {
    replaceArea({
      ...areaWithoutPointId(),
      session: { ...session, phase: 'refused' },
      presented: {
        status: 'INVALID_ARGUMENT',
        caveatKeys: [],
        line: 'strong',
        outline: null,
        ownRing: session.vertices,
        showPin: false,
        showRefusal: true,
        showSummary: true,
        showLayers: false,
        anchorCell: null,
        shapeKind: 'polygon',
        mode: null,
        cutoff: null,
        freeFlow: false,
        sources: [],
      },
      filtered: null,
    });
    return;
  }
  const posted = await postShape(shaped.body, fetchLike);
  if (generation !== requestGeneration) return;
  if (!posted.ok) {
    const envelope: AreaAnswer = {
      kind: 'refused',
      httpStatus: posted.status,
      code: 'shape_refused',
    };
    publish(envelope, session, generation);
    return;
  }
  const envelope = await postMakeArea(
    assembleShapeIdBody(posted.shapeId),
    fetchLike,
  );
  rememberSelection(envelope, assembleShapeIdBody(posted.shapeId), generation);
  publish(envelope, session, generation);
}

async function submitPin(
  fetchLike: FetchLike,
  generation: number,
): Promise<void> {
  const session = getArea().session;
  if (!session.pin || !session.mode || session.cutoff === null) {
    replaceArea({
      ...areaWithoutPointId(),
      session: { ...session, phase: 'refused' },
      presented: {
        status: 'INVALID_ARGUMENT',
        caveatKeys: [],
        line: 'none',
        outline: null,
        ownRing: [],
        showPin: session.pin !== null,
        showRefusal: true,
        showSummary: true,
        showLayers: false,
        anchorCell: null,
        shapeKind:
          session.mode === 'walk'
            ? 'walk'
            : session.mode === 'drive'
              ? 'drive'
              : 'radius',
        mode: session.mode,
        cutoff: session.cutoff,
        freeFlow: false,
        sources: [],
      },
      filtered: null,
    });
    return;
  }
  const assembled = assemblePinBody(session.pin, session.mode, session.cutoff);
  if (!assembled.ok) return;
  if (assembled.body.mode === 'drive' && !driveBodyExact(assembled.body))
    return;
  if (assembled.body.mode === 'drive') {
    lastDriveBody = assembleDriveBody(session.pin, session.cutoff);
  }
  const envelope = await postMakeArea(assembled.body, fetchLike);
  rememberSelection(envelope, assembled.body, generation);
  publish(envelope, session, generation);
}

function rememberSelection(
  answer: AreaAnswer,
  request: import('../api/public-opening').SelectedArea,
  generation: number,
) {
  if (generation !== requestGeneration) return;
  selectedRequest =
    answer.kind === 'envelope' && answer.envelope.status === 'OK'
      ? request
      : null;
}

function publish(
  envelope: AreaAnswer,
  session: ReturnType<typeof getArea>['session'],
  generation: number,
  namedPlace = false,
): void {
  if (generation !== requestGeneration) return;
  const presented = presentAnswer(envelope, {
    kind: namedPlace ? 'place' : session.tool === 'polygon' ? 'polygon' : 'pin',
    mode: session.mode,
    cutoff: session.cutoff,
    ownRing: session.vertices,
    pin: session.pin,
  });
  answered =
    presented.showLayers && envelope.kind === 'envelope'
      ? {
          presented,
          release: envelope.envelope.release_id,
          points: envelope.envelope.payload?.point_feature_ids ?? null,
        }
      : null;
  if (answered) newestRelease = answered.release;
  const filtered = areaLayers(presented);
  replaceArea({
    session: {
      ...session,
      phase: presented.showRefusal ? 'refused' : 'submitted',
    },
    presented,
    ...(presented.showLayers &&
    envelope.kind === 'envelope' &&
    envelope.envelope.payload
      ? presented.shapeKind === 'polygon'
        ? { areaId: envelope.envelope.payload.area_id }
        : { pointAreaId: envelope.envelope.payload.area_id }
      : {}),
    filtered,
    ownPin: session.pin,
  });
}

export function resetArea(): void {
  former.length = 0;
  leaveRequest();
  resetUseChoice();
  chooseSale({});
  lastDriveBody = null;
  compatibilityClick = false;
  port?.restoreGestures();
  for (const listener of resetListeners) listener();
  port?.recentre?.();
  clearArea();
  if (port) {
    replaceArea({
      ...getArea(),
      session: idleSession(
        getArea().session.frameWidth,
        getArea().session.frameHeight,
      ),
    });
  }
}
