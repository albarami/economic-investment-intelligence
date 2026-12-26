/**
 * The ground of the opening map. One press or tap chooses a point; a drag, a
 * pinch, a wheel zoom and a double press move the map and choose nothing.
 * The map says "click" before it can know that a second press or a move
 * follows, so a press waits a short time and counts only if nothing else
 * came. A press on a control or on a mark never reaches the map at all.
 */
import type { DrawingEvent } from '../../stage/map-boot';

/** The wait that tells one press from a double press and from a move. */
export const SINGLE_PRESS_MS = 500;

/** What the map says when the visitor moves it or presses twice. */
const MOVES = [
  'dblclick',
  'dragstart',
  'zoomstart',
  'rotatestart',
  'pitchstart',
  'movestart',
] as const;

type Listener = (event: DrawingEvent) => void;
export interface GroundTarget {
  bind(type: string, listener: Listener): void;
  unbind(type: string, listener: Listener): void;
}

/** Tells `press` the pixel of each single press; the return ends the watch. */
export function watchGround(
  target: GroundTarget,
  press: (at: { x: number; y: number }) => void,
): () => void {
  let waiting: ReturnType<typeof setTimeout> | null = null;
  const giveUp = () => {
    if (waiting !== null) clearTimeout(waiting);
    waiting = null;
  };
  const click: Listener = ({ x, y }) => {
    // A second press inside the wait is a double press: neither chooses.
    if (waiting !== null) return giveUp();
    waiting = setTimeout(() => {
      waiting = null;
      press({ x, y });
    }, SINGLE_PRESS_MS);
  };
  target.bind('click', click);
  for (const type of MOVES) target.bind(type, giveUp);
  return () => {
    giveUp();
    target.unbind('click', click);
    for (const type of MOVES) target.unbind(type, giveUp);
  };
}
