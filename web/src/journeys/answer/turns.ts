/**
 * The turns of the answer page: the question that is shown and the ones
 * before it. All of it stands in the memory of the page and nowhere else: no
 * address, history entry, storage, log or request holds a question, a value
 * or an area.
 */
import type { PlaceCandidate } from '../../api/areas';
import { useSyncExternalStore } from 'react';

import {
  leaveArea,
  holdArea,
  restoreArea,
  type HeldArea,
} from '../../state/area-actions';
import { getArea, subscribeArea } from '../../state/store';
import type { Asked, MapSubject } from './contract';

export type Turn = {
  /** Never used twice: a reply names the turn that it belongs to. */
  id: number;
  asked: Asked;
  named?: PlaceCandidate | null;
  subject: MapSubject | null;
  picked: string | null;
  /** Counts every press, so that the same mark is heard a second time. */
  presses: number;
  /** The sheet room only: the visitor brought the map forward. */
  mapForward: boolean;
  scroll: number;
  /** The control that gets the focus when this turn is shown. */
  focus: string | null;
  area: HeldArea;
  /** The offline list of places stands in the place of the answer. */
  list: boolean;
  /** A part of this turn threw while it was drawn. */
  failed: boolean;
};

export type Turns = {
  past: readonly Turn[];
  present: Turn | null;
  serial: number;
};

/** What the page measures of the turn that is left. */
export type Leaving = { scroll: number; focus: string | null };

/** The opening as the first question left it, with the words of its field. */
export type OpeningPlace = Leaving & { words: string };

const NOTHING: Turns = { past: [], present: null, serial: 0 };

let current: Turns = NOTHING;
let measure: (() => Leaving) | null = null;
/** What stood before the first question: Back from the first answer gives
 * it back. */
let entry: { area: HeldArea; opening: OpeningPlace | null } | null = null;
/** The opening that Back leads to, until it has taken its place again. */
let returned: OpeningPlace | null = null;
/** Back moves the area itself: the turns do not follow that move. */
let moving = false;
const listeners = new Set<() => void>();

function publish(next: Turns): void {
  current = next;
  for (const listener of listeners) listener();
}

/** The id of the area that the area state has accepted, if it holds one. */
export function acceptedAreaId(): string | undefined {
  const area = getArea();
  return area.presented?.showLayers
    ? (area.areaId ?? area.pointAreaId)
    : undefined;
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

function begin(given: Asked, focus: string | null, list = false): void {
  const { past, present, serial } = current;
  if (!present) entry = { area: holdArea(), opening: null };
  // A new named place must be resolved in its own right. Preserve the
  // previous turn for Back rather than inheriting its accepted area.
  const place = given.values.place;
  const changed =
    !!place && place !== 'here' && place !== present?.asked.values.place;
  if (changed && (getArea().presented || getArea().choice)) {
    moving = true;
    try {
      leaveArea();
    } finally {
      moving = false;
    }
  }
  const asked = withAcceptedArea(given);
  publish({
    past: present ? [...past, leave(present)] : past,
    present: {
      id: serial + 1,
      asked,
      named: changed ? null : present?.named,
      subject: null,
      picked: null,
      presses: 0,
      mapForward: false,
      scroll: 0,
      focus,
      area: holdArea(),
      list,
      failed: false,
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

/** The offline list of places takes the place of the answer, as a turn of
 * its own: Back leads to the answer again. False while no answer is held. */
export function openList(): boolean {
  const { present } = current;
  if (present && !present.list) begin(present.asked, null, true);
  return present !== null;
}

/**
 * The former question as a new turn, with its subject, its place and its
 * focus: what an earlier drawing of it still answers changes nothing. Its
 * area comes back only when the newest release answered it; otherwise the
 * question stands without that area, its subject and its pick. From the first
 * answer the opening comes back, with the area that stood before it, and a
 * request on its way ends.
 */
export function back(): void {
  const { past, present, serial } = current;
  if (!present) return;
  const former = past[past.length - 1] ?? null;
  const held = former ? former.area : entry?.area;
  let kept = true;
  moving = true;
  try {
    if (held) kept = restoreArea(held);
  } finally {
    moving = false;
  }
  if (!former) {
    returned = entry?.opening ?? null;
    entry = null;
    publish({ ...NOTHING, serial });
    return;
  }
  publish({
    past: past.slice(0, -1),
    present: {
      ...former,
      ...(kept ? {} : { subject: null, picked: null, named: null }),
      id: serial + 1,
      asked: withAcceptedArea(former.asked),
      area: holdArea(),
      failed: false,
    },
    serial: serial + 1,
  });
}

export function startOver(): void {
  entry = null;
  returned = null;
  if (current !== NOTHING) publish({ ...NOTHING, serial: current.serial });
}

/** The opening tells how the first question left it. */
export function keepOpening(place: OpeningPlace): void {
  if (entry) entry.opening = place;
}

/** The opening that Back leads to takes its place once. */
export function takeOpening(): OpeningPlace | null {
  const place = returned;
  returned = null;
  return place;
}

/** A part of this turn threw while it was drawn. The turn goes on under a
 * new number without its subject and its pick, so its source closes and
 * what the failed drawing still answers changes nothing. */
export function failTurn(id: number): void {
  const { present, serial } = current;
  if (present?.id !== id) return;
  publish({
    ...current,
    present: {
      ...present,
      id: serial + 1,
      subject: null,
      picked: null,
      presses: 0,
      failed: true,
    },
    serial: serial + 1,
  });
}

function change(id: number, part: Partial<Turn>): void {
  const { present } = current;
  if (present?.id !== id) return;
  publish({ ...current, present: { ...present, ...part } });
}

/** Removing a previous area can open a new turn synchronously. Keep the
 * original name on Back and put the new name on that new turn. */
export function setCandidate(
  id: number,
  named: PlaceCandidate,
  changed: boolean,
) {
  if (current.present?.id !== id) return;
  if (changed) leaveArea();
  change(current.present.id, { named });
}

export function setSubject(id: number, subject: MapSubject | null): void {
  change(id, { subject });
}

export function setPicked(id: number, picked: string | null): void {
  const presses = (current.present?.presses ?? 0) + 1;
  change(id, { picked, presses });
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
// The list of places stays until an area is accepted from it.
subscribeArea(() => {
  const { present } = current;
  if (!present || moving) return;
  const areaId = acceptedAreaId();
  const same = present.list
    ? areaId === undefined ||
      getArea().presented === present.area.memory.presented
    : areaId === present.asked.areaId;
  if (same) {
    current = { ...current, present: { ...present, area: holdArea() } };
    return;
  }
  // Back can restart a place read. Its acceptance finishes this turn,
  // without putting another copy of the question on the Back stack.
  const waiting = present.area.memory.choice;
  if (
    areaId &&
    waiting?.phase === 'pending' &&
    waiting.origin === getArea().choice?.origin
  ) {
    const id = current.serial + 1;
    publish({
      ...current,
      serial: id,
      present: {
        ...present,
        id,
        asked: withAcceptedArea(present.asked),
        area: holdArea(),
      },
    });
    return;
  }
  begin(present.asked, null);
});
