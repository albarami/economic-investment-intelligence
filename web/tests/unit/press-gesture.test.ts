// @vitest-environment jsdom
import { Deck } from '@deck.gl/core';
import { afterEach, expect, it, vi } from 'vitest';
import { overlayFor } from '../../src/stage/layers/overlay';

afterEach(() => {
  vi.restoreAllMocks();
});

interface Gesture {
  /** Milliseconds between the press down and the release. */
  held?: number;
  /** Milliseconds that the page needs to look under the pointer. */
  look?: number;
  /** Pixels that the pointer moves before the release. */
  moved?: number;
}

/**
 * The gestures that the installed library reads from one press, with the
 * settings of the overlay that the map mounts and a clock of our own.
 */
function gestures({ held = 20, look = 0, moved = 0 }: Gesture): string[] {
  let now = 1_000_000;
  vi.spyOn(Date, 'now').mockImplementation(() => now);
  const { _props: props } = overlayFor(
    null,
    null,
    undefined,
    true,
  ) as unknown as { _props: object };
  const seen: string[] = [];
  const library = Deck.prototype as unknown as {
    _createEventManager(this: object, root: HTMLElement): { destroy(): void };
  };
  const canvas = document.createElement('canvas');
  document.body.append(canvas);
  const manager = library._createEventManager.call(
    {
      props,
      _onEvent: (event: { type: string }) => seen.push(event.type),
      _onPointerDown: () => {
        now += look;
      },
      _onPointerMove: () => {},
    },
    canvas,
  );
  const send = (target: EventTarget, type: string, x: number, buttons = 1) => {
    const event = new MouseEvent(type, {
      bubbles: true,
      clientX: x,
      clientY: 30,
      buttons,
    });
    target.dispatchEvent(
      Object.assign(event, { pointerId: 1, pointerType: 'mouse' }),
    );
  };
  send(canvas, 'pointerdown', 40);
  now += held;
  if (moved) send(window, 'pointermove', 40 + moved);
  send(window, 'pointerup', 40 + moved, 0);
  manager.destroy();
  canvas.remove();
  return seen;
}

it.each<[string, Gesture]>([
  ['short', {}],
  ['held for a while', { held: 900 }],
  ['over a heavy layer, where the look takes long', { look: 900 }],
  ['with a hand that moves two pixels', { moved: 2 }],
  ['with a hand that moves three pixels', { moved: 3 }],
])('a press is a press: %s', (_, gesture) => {
  expect(gestures(gesture)).toEqual(['click']);
});

it('a pointer that moves with the map is a drag and no press', () => {
  const seen = gestures({ moved: 20 });
  expect(seen).toContain('panstart');
  expect(seen).not.toContain('click');
});
