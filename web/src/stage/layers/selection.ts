/**
 * One selection for map picking and for the named keyboard controls.
 * The overlay publishes; the plate listens.
 */

type Listener = (featureId: string, move?: boolean) => void;

let listener: Listener | null = null;

export function bindSelection(next: Listener | null): void {
  listener = next;
}

export function publishSelection(featureId: string, move?: boolean): void {
  listener?.(featureId, move);
}

/** The pick in the middle of the map, for the plate's one keyboard control. */
let centre: (() => void) | null = null;

/** The overlay on the map offers its pick; the return takes back only its own. */
export function bindCentre(next: () => void): () => void {
  centre = next;
  return () => {
    if (centre === next) centre = null;
  };
}

export function pressCentre(): void {
  centre?.();
}

type Ground = (at: { x: number; y: number }) => void;

let ground: Ground | null = null;

/** The chooser of the opening listens; the return takes back only its own. */
export function bindGround(next: Ground): () => void {
  ground = next;
  return () => {
    if (ground === next) ground = null;
  };
}

/** One press on ground that no control, drawing or mark took. */
export function publishGround(at: { x: number; y: number }): void {
  ground?.(at);
}
