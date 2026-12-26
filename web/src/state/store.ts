/**
 * The area part of the view slice. Reset calls clearArea.
 * Vertices stay in memory. They never reach the address or browser storage.
 */
import { useSyncExternalStore } from 'react';

import type { LayerPayload } from '../stage/layers/payload';
import type { Session } from '../controls/draw-session';
import { idleSession } from '../controls/draw-session';
import type { Presented } from '../controls/present';
import type { PinInput } from '../controls/area-request';
import type { PointRead } from '../api/point-context';
import type { FactRegistry } from '../facts/registry';
import type { TextSegment } from '../stage/layers/payload';

/** The published name of a mark that was chosen; a pressed point has none. */
export interface ChoiceName {
  name: readonly TextSegment[];
  nameAr?: readonly TextSegment[];
}

/** What is held at a place, with the source chains of its figures. */
export interface PlaceAnswer {
  read: Extract<PointRead, { kind: 'held' }>;
  registry: FactRegistry;
}

type PlaceOrigin =
  { kind: 'pin'; pin: PinInput } | { kind: 'key'; placeKey: string };

/**
 * The one place a visitor chose on the opening (decision 0218 item 4). The
 * origin is posted again with each reach: the visitor's own point, or the
 * reviewed key, which never becomes a point here.
 */
export interface PlaceChoice {
  release: string | null;
  origin: PlaceOrigin;
  named: ChoiceName | null;
  presetId: string;
  phase: 'pending' | 'accepted' | 'outside' | 'no_data' | 'failed';
  /** The centre that the server accepted: the one pin stands on it. */
  centre: PinInput | null;
  /** Null while the place is read. */
  answer: PlaceAnswer | null;
  /** The questions asked from the card of this place, newest last. */
  questions: readonly string[];
}

/** A second spot beside an accepted place: offered first, asked on compare. */
export interface SecondPlace {
  origin: PlaceOrigin;
  named: ChoiceName | null;
  phase: 'offered' | 'pending' | 'compared' | 'outside' | 'no_data' | 'failed';
  centre: PinInput | null;
  answer: PlaceAnswer | null;
}

export interface AreaMemory {
  /** An answer of another release than the page's took the choice away. */
  releaseChanged?: boolean;
  session: Session;
  presented: Presented | null;
  areaId?: string;
  /** The pin or named place area ID contains the chosen point and stays in memory only. */
  pointAreaId?: string;
  filtered: LayerPayload | null;
  ownPin: { latitude: number; longitude: number } | null;
  /** Absent for a drawing and for no choice. Memory only, as the vertices. */
  choice?: PlaceChoice | null;
  second?: SecondPlace | null;
}

const listeners = new Set<() => void>();

let current: AreaMemory = emptyMemory();

function emptyMemory(): AreaMemory {
  return {
    session: idleSession(),
    presented: null,
    filtered: null,
    ownPin: null,
  };
}

export function getArea(): AreaMemory {
  return current;
}

export function useArea(): AreaMemory {
  return useSyncExternalStore(subscribeArea, getArea, getArea);
}

export function subscribeArea(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function replaceArea(next: AreaMemory): void {
  current = next;
  for (const listener of listeners) listener();
}

export function clearArea(): void {
  replaceArea(emptyMemory());
}

export function addressSnapshot(state: AreaMemory): {
  mode: string | null;
  cutoff: number | null;
  shapeId: string | null;
} {
  return {
    mode: state.session.mode,
    cutoff: state.session.cutoff,
    shapeId: null,
  };
}

/** Writes nothing. A coordinate payload is refused before any storage call. */
export function guardStorageWrite(
  storage: { setItem(key: string, value: string): void },
  key: string,
  value: string,
): boolean {
  if (holdsCoordinateText(value)) return false;
  storage.setItem(key, value);
  return true;
}

/** An identifier of a pin or of a named place holds its point: `ma1/`. */
export function holdsCoordinateText(value: string): boolean {
  return (
    value.includes('latitude') ||
    value.includes('longitude') ||
    value.includes('vertices') ||
    /\bma1\//.test(value)
  );
}

export function commitView(
  storage: { setItem(key: string, value: string): void },
  location: { search: string },
): { search: string } {
  const snap = addressSnapshot(current);
  void snap;
  void storage;
  return { search: location.search };
}
