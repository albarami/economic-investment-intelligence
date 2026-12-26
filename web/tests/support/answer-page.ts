/**
 * What the tests of the answer page share. The modules of the page are found
 * by a glob, so that a tree without them fails at the assertions of a test
 * and not at its import.
 */
import type { Asked, MapSubject } from '../../src/journeys/answer/contract';
import type { Turns } from '../../src/journeys/answer/turns';

type TurnsModule = typeof import('../../src/journeys/answer/turns');

const FOUND = import.meta.glob('../../src/journeys/answer/turns.ts');

const EMPTY: Turns = { past: [], present: null, serial: 0 };

/** The store of the turns; without its module nothing is ever asked. */
export async function loadTurns(): Promise<
  Pick<
    TurnsModule,
    | 'ask'
    | 'askFrom'
    | 'back'
    | 'startOver'
    | 'getTurns'
    | 'setSubject'
    | 'setPicked'
  >
> {
  const load = FOUND['../../src/journeys/answer/turns.ts'];
  if (load) return (await load()) as TurnsModule;
  return {
    ask: () => undefined,
    askFrom: () => undefined,
    back: () => undefined,
    startOver: () => undefined,
    getTurns: () => EMPTY,
    setSubject: () => undefined,
    setPicked: () => undefined,
  };
}

/** A small generator with a seed, so that a walk can be repeated. */
export function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

export function pick<T>(random: () => number, items: readonly T[]): T {
  return items[Math.floor(random() * items.length)] as T;
}

/** Invented keys of the test table, and two keys of the closed list. */
export const WALK_KEYS = [
  'invented_column',
  'invented_sheet',
  'people_by_hour',
  'land_prices',
] as const;

export const WALK_VALUES = {
  business: ['cafe', 'hotel', 'shop'],
  stage: ['starting', 'growing'],
  municipality: ['doha', 'rayyan', 'wakrah'],
  when: ['evening', 'friday', 'ramadan'],
  place: ['here'],
} as const;

export type WalkKind = keyof typeof WALK_VALUES;
export const WALK_KINDS = Object.keys(WALK_VALUES) as WalkKind[];

/** One invented question with some of the closed values. */
export function inventedAsked(random: () => number): Asked {
  const values: Record<string, string> = {};
  for (const kind of WALK_KINDS)
    if (random() < 0.5) values[kind] = pick(random, WALK_VALUES[kind]);
  return { key: pick(random, WALK_KEYS), values };
}

/** The simple model of the history: a stack of questions and the shown one. */
export type Model = { past: Asked[]; present: Asked | null };

export function modelAsk(model: Model, asked: Asked): Model {
  return {
    past: model.present ? [...model.past, model.present] : model.past,
    present: asked,
  };
}

export function modelBack(model: Model): Model {
  if (model.past.length === 0) return { past: [], present: null };
  return {
    past: model.past.slice(0, -1),
    present: model.past[model.past.length - 1] as Asked,
  };
}

export function withValue(asked: Asked, kind: WalkKind, value: string): Asked {
  return { ...asked, values: { ...asked.values, [kind]: value } };
}

export function withoutValue(asked: Asked, kind: WalkKind): Asked {
  const values = { ...asked.values };
  delete values[kind];
  return { ...asked, values };
}

export function inventedSubject(ids: readonly string[]): MapSubject {
  return {
    districts: [],
    listed: ids.map((id, index) => ({
      id,
      position: [51.5 + index / 100, 25.3] as const,
    })),
    selected: null,
    sources: [],
  };
}
