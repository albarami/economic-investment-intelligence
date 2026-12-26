/**
 * Applies a drawing event, then posts the typed body when the person submits.
 */
import type { FetchLike, AreaAnswer, PublicPointIds } from '../api/areas';
import { postMakeArea, postShape } from '../api/areas';
import {
  assembleDriveBody,
  assemblePinBody,
  assemblePlaceBody,
  assembleShapeBody,
  assembleShapeIdBody,
  driveBodyExact,
  placePreset,
  type AreaMode,
} from '../controls/area-request';
import {
  applyGesture,
  idleSession,
  step,
  type MapPort,
  type SessionEvent,
} from '../controls/draw-session';
import { presentAnswer, type Presented } from '../controls/present';
import { filterPublicToOutline } from '../stage/layers/area-filter';
import { resetUseChoice } from '../stage/layers/land-use';
import { chooseSale } from '../stage/layers/property-sales';
import type { LayerPayload } from '../stage/layers/payload';
import { useSyncExternalStore } from 'react';

import { clearArea, getArea, replaceArea } from './store';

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
  leaveRequest();
  port?.restoreGestures();
  const { frameWidth, frameHeight } = getArea().session;
  replaceArea({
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
  if (
    held.answered?.presented === memory.presented &&
    newestRelease !== null &&
    held.answered.release !== newestRelease
  ) {
    leaveArea();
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

async function submitPolygon(
  fetchLike: FetchLike,
  generation: number,
): Promise<void> {
  const session = getArea().session;
  const shaped = assembleShapeBody(session.vertices);
  if (!shaped.ok || !session.closed) {
    replaceArea({
      ...getArea(),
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
      ...getArea(),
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
    presented.shapeKind === 'polygon' &&
    envelope.kind === 'envelope' &&
    envelope.envelope.payload
      ? { areaId: envelope.envelope.payload.area_id }
      : {}),
    filtered,
    ownPin: session.pin,
  });
}

export function resetArea(): void {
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
