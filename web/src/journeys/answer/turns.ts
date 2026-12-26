/**
 * The turns of the answer page: the question that is shown and the ones
 * before it. All of it stands in the memory of the page and nowhere else: no
 * address, history entry, storage, log or request holds a question, a value
 * or an area.
 */
import { useSyncExternalStore } from 'react';

import { holdArea, restoreArea, type HeldArea } from '../../state/area-actions';
import { getArea, subscribeArea } from '../../state/store';
import type { Asked, MapSubject } from './contract';

export type Turn = {
  /** Never used twice: a reply names the turn that it belongs to. */
  id: number;
  asked: Asked;
  subject: MapSubject | null;
  picked: string | null;
  /** The sheet room only: the visitor brought the map forward. */
  mapForward: boolean;
  scroll: number;
  /** The control that gets the focus when this turn is shown. */
  focus: string | null;
  area: HeldArea;
};

export type Turns = {
  past: readonly Turn[];
  present: Turn | null;
  serial: number;
};

/** What the page measures of the turn that is left. */
export type Leaving = { scroll: number; focus: string | null };

const NOTHING: Turns = { past: [], present: null, serial: 0 };

let current: Turns = NOTHING;
let measure: (() => Leaving) | null = null;
const listeners = new Set<() => void>();

function publish(next: Turns): void {
  current = next;
  for (const listener of listeners) listener();
}

/** The id of the area that the area state has accepted, if it holds one. */
export function acceptedAreaId(): string | undefined {
  const area = getArea();
  return area.presented?.showLayers ? area.areaId : undefined;
}

function leave(turn: Turn): Turn {
  return { ...turn, ...(measure?.() ?? { scroll: turn.scroll, focus: null }) };
}

/** A question never names another area than the accepted one. */
function withAcceptedArea(given: Asked): Asked {
  const areaId = acceptedAreaId();
  if (areaId === given.areaId) return given;
  const asked = { ...given };
  if (areaId === undefined) delete asked.areaId;
  else asked.areaId = areaId;
  return asked;
}

function begin(given: Asked, focus: string | null): void {
  const { past, present, serial } = current;
  const asked = withAcceptedArea(given);
  publish({
    past: present ? [...past, leave(present)] : past,
    present: {
      id: serial + 1,
      asked,
      subject: null,
      picked: null,
      mapForward: false,
      scroll: 0,
      focus,
      area: holdArea(),
    },
    serial: serial + 1,
  });
}

/** The way in: a question that the opening or the page understood. */
export function ask(asked: Asked): void {
  begin(asked, null);
}

/** A change from inside a turn. A former turn changes nothing. */
export function askFrom(id: number, asked: Asked, focus?: string): void {
  if (current.present?.id !== id) return;
  begin(asked, focus ?? null);
}

/** The former question with its subject, its area, its place and its focus. */
export function back(): void {
  const { past, serial } = current;
  const former = past[past.length - 1] ?? null;
  publish({ past: past.slice(0, -1), present: former, serial });
  if (former) restoreArea(former.area);
}

export function startOver(): void {
  if (current !== NOTHING) publish({ ...NOTHING, serial: current.serial });
}

function change(id: number, part: Partial<Turn>): void {
  const { present } = current;
  if (present?.id !== id) return;
  publish({ ...current, present: { ...present, ...part } });
}

export function setSubject(id: number, subject: MapSubject | null): void {
  change(id, { subject });
}

export function setPicked(id: number, picked: string | null): void {
  change(id, { picked });
}

export function setMapForward(id: number, mapForward: boolean): void {
  change(id, { mapForward });
}

/** The mounted page says how to measure a turn that is left. */
export function watchLeaving(next: (() => Leaving) | null): void {
  measure = next;
}

export function getTurns(): Turns {
  return current;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useTurns(): Turns {
  return useSyncExternalStore(subscribe, getTurns, getTurns);
}

// The area of a question is the accepted one. Another accepted area, or none,
// is a new turn of the same question; anything else stays with this turn.
subscribeArea(() => {
  const { present } = current;
  if (!present) return;
  const areaId = acceptedAreaId();
  if (areaId === present.asked.areaId) {
    current = { ...current, present: { ...present, area: holdArea() } };
    return;
  }
  begin(present.asked, null);
});
